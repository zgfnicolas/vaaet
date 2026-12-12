# ADR-0057 — Fuentes de video habilitadas en la demo AWS

- Estado: Aceptada (implementación pendiente desde `SPEC-07` (`T12`, `T24`, `T25`, `T33` y `T37`) y `SPEC-11` (`T40`); el estado vigente lo define [`README.md`](README.md))
- Fecha: 2026-12-12
- Decisor: Facundo Nicolás González
- Precisa, sin modificar los archivos:
  - `RN-14`, ADR-0022 y el checklist de publicación AGPL: los clips subidos en ejecución son una clase de activo aprobada con las condiciones de §2.
  - ADR-0043 §3: «cargado sólo con clips aprobados o sintéticos» incluye esa clase.
  - ADR-0051 §5: suma `GET /api/v1/sources/kinds` y los códigos de §1 y §2.
  - ADR-0056: agrega la habilitación por entorno del Conector RTSP/HLS, que ADR-0056 no fijaba (§1).
- Confirma como decisiones dos supuestos previos (§3).

## Contexto

`docs/application-architecture.md` §3 declara el **Conector Replay** como predeterminado en la demo AWS, pero ningún documento dice si allí están habilitados la **Carga de clips** y el **Conector RTSP/HLS**. La intención es que la demo muestre el video de ejemplo en bucle y que, para probar la app, se suban clips desde la PC.

`RN-14` y el [checklist de publicación AGPL](../governance/agpl-demo-release-checklist.md) exigen que la demo pública use sólo activos aprobados e inventariados, y ADR-0043 §3 limita la base a «clips aprobados o sintéticos». Un clip subido durante la demo no pasa por esa revisión previa. Habilitar RTSP/HLS en un entorno público abre una superficie de SSRF que la demo no necesita. El plan está en [`2026-12-12-demo-video-sources-plan.md`](../plans/2026-12-12-demo-video-sources-plan.md).

## Opciones consideradas

1. **Replay y Carga de clips en la demo; RTSP/HLS deshabilitado por configuración; clips subidos como clase de activo aprobada con declaración de derechos** *(elegida)*.
2. RTSP/HLS habilitado en la demo con la protección de ADR-0056. Se descartó porque expone más superficie en un entorno público sin una necesidad de la demo.
3. Sólo clips de un catálogo aprobado que trae el despliegue, o sin subida en la demo. Se descartó porque no permite probar la app con otros videos.
4. Revisión de cada clip por `super_admin` antes de procesarlo. Se descartó porque cada prueba exigiría un paso manual.

## Decisión

### 1. Fuentes por entorno

| Entorno | Replay | Carga de clips | RTSP/HLS |
|---|---|---|---|
| Demo AWS (perfil `demo`) | habilitado, predeterminado | habilitada | deshabilitado |
| Desarrollo local | habilitado | habilitada | habilitado |

- La habilitación de RTSP/HLS la controla `VAAET_ENABLE_RTSP_HLS` (por defecto `true`), que el perfil `demo` fija en `false`.
- Con RTSP/HLS deshabilitado:
  - la API rechaza crear o reemplazar esas fuentes con `422` y `code = "source_kind_disabled"`;
  - la web no ofrece la opción: la obtiene de `GET /api/v1/sources/kinds` (`sources:manage`), que devuelve los tipos de fuente habilitados en el entorno;
  - una fuente RTSP/HLS que ya existía sigue en la lista marcada «deshabilitada en este entorno», en sólo lectura: arrancarla con `POST /api/v1/sources/{id}/control` responde `422 source_kind_disabled` y el worker no toma sus ventanas. Si se vuelve a habilitar, funciona como antes.
- La red `egress` del worker y su filtro (ADR-0056 §4 y §5) siguen en la demo, porque los Destinos de alertas (ADR-0055) están habilitados y el worker envía sus webhooks.

### 2. Clips subidos en la demo

- `admin` y `super_admin` (`sources:manage`) pueden subir clips desde la PC, con los límites vigentes: hasta 200 MB y 120 s, y como máximo 2 jobs pendientes por usuario (ADR-0044, ADR-0051 §5).
- Al subir, marcan obligatoriamente «Tengo derecho a usar este video». La casilla aparece junto a los avisos legales, el enlace a la fuente y el enlace a la licencia, antes del envío (checklist AGPL §4). Sin la declaración, la API responde `422` con `code = "rights_attestation_required"`.
- El job guarda quién lo declaró y cuándo: `rights_attested_by` (UUID del usuario, sin clave foránea hacia `vaaet_web`, como toda referencia a personas desde Alembic) y `rights_attested_at`. Un `CHECK` los exige en los jobs de clips subidos.
- **Clase de activo aprobada.** El inventario del checklist AGPL suma la fila «Clips subidos en ejecución», aprobada como clase y no clip por clip, con estas condiciones:
  - sólo los suben `admin` y `super_admin`, con la declaración auditada de cada clip;
  - el clip y sus cuadros derivados los ven las personas con sesión y `monitor:view` (ADR-0051), dentro de la audiencia acotada de la demo (ADR-0043); la declaración cubre ese uso;
  - no se redistribuyen: no hay descarga pública ni copia fuera de la instancia;
  - viven en el volumen cifrado de la instancia y se borran con el teardown (ADR-0043); no hay baja individual antes del teardown.

### 3. Supuestos confirmados

No son decisiones nuevas: deja constancia de que dejaron de ser supuestos revisables.

- **Destinos de alertas** (ADR-0055 §6 y plan de destinos, Q87):
  - una prueba de destino por minuto como máximo;
  - `key_id` de 8 bytes del SHA-256 de la clave pública;
  - nombre de destino de hasta 40 caracteres, con `^[a-z0-9_]+$`.
- **Continuidad** (ADR-0056 §3): reemplazar la URL de una cámara en marcha siempre rota el `continuity_id`, aunque sea la misma cámara con otras credenciales.

## Motivos

- La demo muestra el sistema con el Replay y deja probarlo con otros videos, que es lo que se necesita.
- Deshabilitar RTSP/HLS en un entorno público elimina el vector de SSRF por cámaras sin perder la decisión de ADR-0056 para otros entornos. Los webhooks de alertas siguen expuestos al riesgo que declara ADR-0056.
- Aprobar los clips subidos como clase, con condiciones verificables, mantiene `RN-14` sin un paso manual por clip, y la declaración deja constancia de quién afirmó poder usar cada video.

## Consecuencias

- (+) Menos superficie en la demo pública: el worker sólo sale a internet para enviar los webhooks de alertas.
- (+) Se puede probar la app con otros videos sin un catálogo previo.
- (−) La demo no muestra el Conector RTSP/HLS; para verlo hay que correr el entorno local.
- (−) La declaración de derechos es de buena fe: no verifica el contenido del video.
- (−) Un clip subido por error sólo se borra con el teardown.
