# ADR-0056 — Credenciales y red de las cámaras RTSP/HLS

- Estado: Aceptada (implementación pendiente desde `SPEC-07` (`T12`, `T23`, `T24`, `T25`, `T26`, `T33` y `T37`), `SPEC-11` (`T39`) y `SPEC-13` (`T50`); el estado vigente lo define [`README.md`](README.md))
- Fecha: 2026-12-12
- Decisor: Facundo Nicolás González
- Complementa: ADR-0037 (sin YouTube en la nube), ADR-0040 y ADR-0044 §6 (Conector RTSP/HLS por ventanas de 60 s en el worker), y `RN-02` (§3).
- Precisa ADR-0043: el user-data de la plantilla instala además las reglas de salida de §4.
- Precisa, sin modificar el archivo, ADR-0055:
  - §1: la reautenticación reciente también rige para `admin` al cambiar credenciales de cámaras;
  - §2 y §7: el mismo par de claves y la misma rotación cubren las fuentes; el comando pasa a llamarse `rotate-secrets-key`;
  - §3: la auditoría `alert_destination_changes` se generaliza como `secret_changes` antes de implementarse.
- Define la topología de redes de Compose (`SPEC-11`, `T39`), que hasta ahora sólo describía la skill de Docker (§5).

## Contexto

El **Conector RTSP/HLS** (`T26`) se conecta a cámaras autenticadas: la URL suele llevar usuario y contraseña (`rtsp://usuario:clave@host/stream`) o, en HLS, un token en la ruta o en la query. `T26` sólo exigía no registrar esas credenciales en logs. Ningún documento definía dónde se guardan, quién las ve ni a qué redes puede conectarse el worker.

Ese último punto es un riesgo de SSRF: quien carga una fuente podría apuntar el worker a servicios internos (`postgres-oltp`, el host, contenedores vecinos o los metadatos de AWS). Validar sólo en la aplicación no alcanza, porque OpenCV y FFmpeg vuelven a resolver el DNS, siguen redirecciones y, en HLS, bajan listas y segmentos de otros hosts. El plan está en [`2026-12-12-camera-credentials-plan.md`](../plans/2026-12-12-camera-credentials-plan.md).

## Opciones consideradas

1. **Cifrar la URL completa con el sobre sellado de ADR-0055; validar la red en la aplicación como primera barrera y filtrarla a nivel de red como garantía** *(elegida)*.
2. Guardar la URL en claro y sólo ocultarla en respuestas y logs. Se descartó porque deja las credenciales legibles en la base y en los backups.
3. Un permiso nuevo, sólo para `super_admin`, para cargar credenciales. Se descartó porque obligaría a `super_admin` a intervenir en cada cámara.
4. Un par de claves propio para cámaras. Se descartó porque duplica montaje, respaldo y rotación.
5. Un cliente HLS propio con IP fijada y cada redirección validada. Se descartó por ahora: es código delicado y RTSP seguiría dependiendo de FFmpeg.
6. Sólo RTSP, sin HLS. Se descartó porque muchas cámaras públicas de tránsito son HLS.
7. Sin restricción de red. Se descartó porque deja abierto el SSRF.

## Decisión

### 1. Quién y cuándo

- Las credenciales las cargan quienes tienen `sources:manage` (`admin` y `super_admin`). No hay permiso nuevo.
- Crear una fuente RTSP/HLS o reemplazar su URL exige reautenticación en los últimos 5 minutos (ADR-0055 §1, `403 reauthentication_required`). Esto rige también para `admin`; el endpoint de reautenticación ya está abierto a toda sesión válida.
- Al crear una fuente RTSP/HLS, quien la carga marca obligatoriamente «Tengo autorización para usar esta cámara». La declaración queda en `secret_changes` con su autor y fecha.

### 2. Qué se cifra

- Se cifra la **URL completa** de la fuente, con usuario, contraseña, ruta y query.
- El `source_id` es un UUID que genera la API antes de cifrar. El texto cifrado es un JSON canónico `{"source_id", "kind", "url"}`, cifrado con el mismo `SealedBox`, el mismo par de claves y el mismo `key_id` que los **Destinos de alertas** (ADR-0055 §2).
- Sólo el worker la descifra, en memoria, al conectar. Antes de usarla verifica que `source_id` y `kind` coincidan con la fila. Si no puede descifrarla o no coinciden, la fuente queda en error `source_undecryptable` y la web pide recargar la URL.
- La API cifra con la clave pública y no puede descifrar.
- `kind` es inmutable: un `PATCH` que lo cambia responde `422`. Las fuentes Replay y de Carga de clips no llevan credenciales; un `CHECK` exige el texto cifrado sólo si `kind = 'rtsp_hls'`.

### 3. Qué se ve

- La **URL visible** es derivada y de sólo lectura: esquema, host y puerto, **sin ruta**, usuario, contraseña ni query. Por ejemplo, `rtsp://192.168.1.20:554`.
- Se muestra sólo a quien tiene `sources:manage`. El resto de los roles ve el nombre de la fuente.
- La URL completa es de sólo escritura: ninguna respuesta la devuelve. **Cualquier cambio de la URL exige reenviarla entera**, porque la API no puede descifrar la anterior. Así, además, las credenciales viejas nunca viajan a un host nuevo.
- Reemplazar la URL de una fuente en marcha corta la sesión del conector y rota el `continuity_id`. Es una decisión de este ADR que extiende `RN-02` (que rota por hueco > 90 s o cambio de vista): una URL nueva puede ser otra cámara, y mezclar su historia con la anterior contaminaría la ventana móvil de features.
- La URL completa no aparece en respuestas, errores RFC 9457 (el `422` descarta `input` y `ctx`), logs, eventos SSE ni `NOTIFY`. Tampoco en el texto de error de OpenCV o FFmpeg. Los logs y la auditoría registran sólo `source_id`, la URL visible y un código genérico; nunca la ruta.

### 4. Red: dos barreras

**Primera barrera, en la aplicación.** Al guardar (API) y al conectar o reconectar (worker):

- **Esquemas:** `rtsp`, `rtsps` y `https` (HLS). `http` sólo para HLS hacia una IP de la LAN.
- **Hosts bloqueados:** `youtube.com`, `youtu.be`, `googlevideo.com` y `ytimg.com`, con sus subdominios (ADR-0037).
- **Host:** se rechazan las formas numéricas no canónicas (decimal, octal o hexadecimal). El DNS se resuelve con `getaddrinfo` y se validan **todas** las IP devueltas; las IPv4 mapeadas en IPv6 se normalizan antes.
- **Lista cerrada de permitidos:**
  - IP con `ipaddress.ip_address(x).is_global`, excepto los prefijos con una IPv4 embebida (NAT64 `64:ff9b::/96`, 6to4 `2002::/16` y Teredo `2001::/32`);
  - como excepción LAN, `10/8`, `172.16/12`, `192.168/16` y `fd00::/8`, menos `fd00:ec2::/32` (metadatos IPv6 de AWS), menos las subredes de Compose y el bridge `docker0`.

  Todo lo demás se rechaza: loopback, link-local, `0.0.0.0/8`, CGNAT `100.64/10`, `198.18/15`, multicast, broadcast y reservados.
- **FFmpeg:** RTSP se fuerza por TCP (`rtsp_transport=tcp`) y `protocol_whitelist` se limita a `rtsp`, `rtsps`, `tcp`, `tls`, `https`, `http`, `hls` y `crypto`.
- **Lo que esta barrera no garantiza.** FFmpeg vuelve a resolver el DNS, sigue redirecciones y baja segmentos HLS de otros hosts. La validación en la aplicación reduce errores y abuso evidente; la garantía la da la segunda barrera.

**Segunda barrera, en la red.**

- En la demo AWS, la plantilla (`T50`) instala las reglas como una unidad systemd (`After=docker.service`, `PartOf=docker.service`), así se reaplican tras cada reinicio del host o de Docker; usan `iptables` sobre el backend nftables de Amazon Linux 2023:
  - **`DOCKER-USER`** (tráfico reenviado desde la subred `egress`): sólo se permiten IP públicas. Se descartan RFC1918, link-local, CGNAT y loopback, con una sola excepción: el resolver DNS de la VPC (`169.254.169.253` y la IP base de la VPC + 2, puerto 53 UDP/TCP), sin el cual el worker no resuelve nombres.
  - **`INPUT`** (tráfico hacia el propio host): se descarta todo lo que llega desde la subred `egress`, incluida la IP del gateway del bridge. `DOCKER-USER` no lo cubre, porque sólo actúa sobre el tráfico reenviado.
- El runbook verifica las reglas después de cada `start` (`CAM-04`).
- IMDSv2 con límite de saltos 1 (ADR-0043) impide además que un contenedor obtenga credenciales de los metadatos.
- En desarrollo local (Docker Desktop) no hay `DOCKER-USER` garantizado: rige sólo la primera barrera, y la LAN queda permitida. Se acepta porque la demo pública es la única exposición real.

### 5. Redes de Compose

| Red | Servicios | Salida a internet |
|---|---|---|
| `edge` | `caddy` ↔ `api` | no |
| `data` (`internal: true`) | `api`, `worker`, `olap-runner`, `db-migrate` ↔ `postgres-*` | no |
| `egress` | sólo `worker` (cámaras y webhooks) | sí, con el filtro de §4 |
| red propia de `model-init` | `model-init` (R2/S3) | sí; no se comparte con el worker |

- `api`, `olap-runner` y `db-migrate` no tienen salida a internet.
- Las subredes de `edge`, `data` y `egress` se fijan con `ipam` en `docker-compose.yml`, y `egress` lleva `enable_ipv6: false`.

### 6. Auditoría y rotación compartidas

- La auditoría de ADR-0055 §3 se generaliza como `vaaet_app.secret_changes`. Es polimórfica: `subject_type` (`alert_destination` o `video_source`) y `subject_id`, sin FK.
- Registra quién, cuándo, la acción, el nombre y la pista o URL visible; nunca la URL completa ni la ruta. Para fuentes, las acciones son `create` (con la declaración de autorización) y `update`; Start y Stop no se auditan acá.
- Es append-only con las mismas garantías de ADR-0055 §3: `REVOKE UPDATE, DELETE, TRUNCATE` y un trigger.
- `python -m vaaet_api.worker rotate-secrets-key --to <key_id>` re-cifra destinos y fuentes con el orden, el lock y las garantías de ADR-0055 §7, y registra un `rotate` por fila. Durante la rotación el worker acepta las dos claves, así que una reconexión a mitad de camino funciona.

## Motivos

- Reutilizar el sobre sellado da a las cámaras la misma protección que a los destinos, sin claves nuevas.
- Dos barreras declaran con honestidad qué cubre cada una: la aplicación filtra lo evidente y da buenos errores; la red garantiza el resto en la demo pública, aunque FFmpeg resuelva o redirija por su cuenta.
- Mostrar sólo esquema, host y puerto, y sólo a gestores, evita filtrar tokens que algunas cámaras ponen en la ruta.
- Mantener `sources:manage` evita que cada cámara nueva dependa de `super_admin`; la declaración de autorización deja constancia de quién afirmó tenerla.

## Consecuencias

- (+) Las credenciales de cámaras no quedan legibles en la base ni en los backups, y nunca vuelven al navegador.
- (+) Un solo par de claves, una auditoría y un comando de rotación para todos los secretos que cargan las personas.
- (−) **Riesgo residual aceptado.** Quien tiene `sources:manage` puede apuntar el worker a cualquier host público que hable RTSP o HTTPS y, en desarrollo local, a la LAN. El worker sólo lee video, pero puede sondear puertos. La declaración de autorización y la auditoría lo hacen visible.
- (−) Con `egress`, un worker comprometido tiene salida a internet, que antes no tenía: podría exfiltrar lo que tiene a mano (la clave privada y sus credenciales de base). El filtro de red lo limita a IP públicas, no a destinos conocidos.
- (−) La red `data` no pasa por el filtro: si FFmpeg siguiera una redirección hacia `api` o `postgres-*` por esa red, sólo la frena la primera barrera. Se acepta, porque el worker ya tiene acceso legítimo a esas bases con sus propias credenciales y FFmpeg sólo intentaría leer video.
- (−) Hay que mantener las reglas de la demo sincronizadas con las subredes de Compose y con el resolver de la VPC.
- (−) Perder la clave privada deja las fuentes en `source_undecryptable` y obliga a recargar sus URLs.
