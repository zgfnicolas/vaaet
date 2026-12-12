# Plan: credenciales de las cámaras RTSP/HLS

Estado: **Aprobado; fases 1 a 4 completadas; dos vueltas de revisión (Q98–Q102) aplicadas; issues republicados** · Fecha: 2026-12-12

El **Conector RTSP/HLS** (`T26`, #83) se conecta a cámaras autenticadas, pero ningún documento define dónde se guardan sus credenciales ni a qué redes puede conectarse el worker. Este plan cierra ese hueco reutilizando el cifrado de ADR-0055. Toca esquema, privilegios, seguridad de red y la frontera entre API y worker, así que la decisión va en un ADR nuevo (ADR-0056) y se ejecuta una fase por vez, con revisión humana al terminar cada una.

## Decisiones

| # | Decisión |
|---|---|
| Q88 | Las credenciales de una cámara las cargan quienes tienen `sources:manage` (`admin` y `super_admin`), sin permiso nuevo. Crear o cambiar una fuente RTSP/HLS con credenciales exige reautenticación reciente (5 min, ADR-0055 §1) |
| Q89 | Se cifra la **URL completa** de la fuente RTSP/HLS (incluye usuario y contraseña, o un token en la query de HLS) con el mismo sobre sellado de ADR-0055, ligado a la fila: JSON `{source_id, kind, url}`. Sólo el worker la descifra, en memoria, al conectar |
| Q90 | Se usa el mismo par de claves que los **Destinos de alertas**: mismo `key_id` y mismos archivos montados. `rotate-destination-key` pasa a re-cifrar destinos y fuentes (se renombra `rotate-secrets-key`) |
| Q91 | La web muestra una **URL visible** sin secretos: esquema, host, puerto y ruta, sin usuario, contraseña ni query. Las credenciales son de sólo escritura: para cambiarlas se reenvía la URL entera; cambiar host, puerto o esquema exige reenviarla *(superada en parte por Q99: la URL visible no lleva ruta; y por Q101: cualquier cambio exige reenviarla)* |
| Q92 | Red permitida: se resuelve el DNS y se valida **cada IP** al guardar y en cada conexión o reconexión, y se conecta a la IP validada. Se bloquean loopback, link-local (incluido `169.254.169.254`), multicast, las subredes de las redes de Compose (fijadas en `docker-compose.yml`) y los nombres de sus servicios. Se permiten los rangos privados (cámaras en LAN) y las direcciones públicas *(superada por Q98: no se fija la IP ni se bloquea por nombre de servicio; la garantía es el filtro de red)* |
| Q93 | Esquemas permitidos: `rtsp`, `rtsps` y `https` (HLS). `http` sólo para HLS en una LAN privada. Se mantiene el bloqueo de YouTube (ADR-0037). Las redirecciones HTTP de HLS se validan con la misma regla de red o se rechazan *(superada en parte por Q98: las redirecciones que siga FFmpeg las cubre el filtro de red)* |
| Q94 | La URL con credenciales nunca aparece en respuestas, errores RFC 9457 (el `422` sin `input`), logs, eventos SSE, `NOTIFY` ni en el texto de error de OpenCV o FFmpeg: se registra sólo `source_id`, la URL visible y un código genérico *(el `422` descarta `input` y `ctx`)* |
| Q95 | La auditoría de fuentes usa la tabla append-only de ADR-0055, generalizada: `vaaet_app.secret_changes`, con `subject_type` (`alert_destination` o `video_source`) y acciones `create`, `update`, `deactivate`, `activate`, `test` y `rotate`. Reemplaza a `alert_destination_changes` antes de que exista *(para fuentes, sólo `create`, `update` y `rotate`; ADR-0056 §6)* |
| Q96 | Las fuentes Replay y de Carga de clips no llevan credenciales: la columna cifrada queda nula y un `CHECK` la exige sólo para `kind = 'rtsp_hls'` |
| Q97 | Hallado en la fase 2: la red `data` es `internal: true` y el worker necesita salida para cámaras y webhooks. El worker suma una red `egress`; la API no. Se fijan las subredes de `edge`, `data` y `egress` |
| Q98 | Revisión: red con dos barreras. Validación en la aplicación (lista cerrada con `is_global` más excepciones LAN, sin `fd00:ec2::/32`; RTSP por TCP; `protocol_whitelist`) y filtro `DOCKER-USER` en la demo AWS (`T50`), que garantiza lo que FFmpeg no permite controlar |
| Q99 | La URL visible es sólo esquema, host y puerto, y sólo la ven quienes tienen `sources:manage`; ni logs ni auditoría guardan la ruta |
| Q100 | El alta de una cámara exige la casilla «Tengo autorización para usar esta cámara», auditada; se bloquean explícitamente los hosts de YouTube |
| Q101 | Revisión, sin decisión de producto: cualquier cambio de URL exige reenviarla; `kind` inmutable; `source_id` UUID generado por la API; `source_undecryptable`; reemplazar la URL rota el `continuity_id`; `secret_changes` polimórfica sin FK; tabla de redes de Compose en el ADR |
| Q102 | Segunda revisión: la barrera de red usa `DOCKER-USER` para lo reenviado e `INPUT` para el propio host, exceptúa el DNS de la VPC y persiste como unidad systemd; la red `data` queda fuera del filtro como riesgo aceptado; rotar el `continuity_id` al reemplazar la URL es una decisión que extiende `RN-02` (confirmada el 2026-12-12, ADR-0057 §3) |

## Fase 1 — ADR

- [x] ADR-0056 «Credenciales y red de las cámaras RTSP/HLS» (Q88–Q96). Precisa ADR-0055 (claves, rotación y auditoría compartidas) y la sección de `T26` en `docs/application-architecture.md` §3.
- [x] Filas y notas de estado en `docs/adr/README.md` (0055).

## Fase 2 — Documentos

- [x] `docs/application-architecture.md` §3 y §7: credenciales cifradas, URL visible, regla de red y reautenticación.
- [x] `docs/data-model.md`: columnas de `video_sources` y `secret_changes`, en lugar de `alert_destination_changes`.
- [x] `docs/roles.md` §5: `sources:manage` incluye cargar credenciales, con reautenticación.
- [x] `docs/design.md`: formulario de fuente RTSP/HLS con la URL de sólo escritura.
- [x] `docs/testing.md`: SSRF (loopback, metadatos, subred de Compose, cambio de DNS en la reconexión), URL nunca devuelta ni logueada, rotación compartida.
- [x] Runbook AWS y `docs/stack.md` si cambian las redes de Compose.
- [x] `GLOSSARY.md` y `CHANGELOG.md`.

## Fase 3 — Skills

- [x] `api-engineering-python-ts`, `django-web-architecture-patterns-python`, `docker-production-containers` (subredes fijas), `observability-reliability-python-ts`, `ux-laws-react`, `web-compliance-readiness` y `python-engineering/references/api-edge.md`. La skill de YOLO no abre el stream, así que no cambia.

## Fase 4 — Issues (se muestra el diff antes de publicar)

- [x] `SPEC-07` (#52), `T12` (#69: columnas y `secret_changes`), `T23` (#80: auditoría generalizada), `T24` (#81: API de fuentes), `T25` (#82: rotación compartida), `T26` (#83: descifrado y red), `T33` (#90: formulario), `T37` (#94: E2E), `T39` (#96: subredes fijas) y, tras la revisión, `T50` (#111, de `SPEC-13`: reglas de salida).

Al terminar cada fase me detengo para que la revises.
