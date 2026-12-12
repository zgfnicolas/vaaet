# Plan: fuentes de video habilitadas en la demo AWS

Estado: **Aprobado; fases 1 a 4 completadas; correcciones de revisión (Q108–Q109) aplicadas, issues republicados** · Fecha: 2026-12-12

La documentación declara el **Conector Replay** como predeterminado en la demo AWS, pero no dice si la **Carga de clips** y el **Conector RTSP/HLS** están habilitados allí. Además, ADR-0043 limita la base de la demo a «clips aprobados o sintéticos», lo que choca con subir un clip propio desde la PC. Este plan lo fija en un ADR nuevo (ADR-0057) y cierra dos decisiones que habían quedado como supuestos. Se ejecuta una fase por vez, con revisión humana al terminar cada una.

## Decisiones

| # | Decisión |
|---|---|
| Q103 | En la demo AWS, las fuentes habilitadas son el **Conector Replay** (predeterminado) y la **Carga de clips**. El **Conector RTSP/HLS** queda deshabilitado por configuración (`VAAET_ENABLE_RTSP_HLS=false` en el perfil `demo`); la API rechaza crear esas fuentes y la web no ofrece la opción. ADR-0056 sigue vigente para cuando se habilite |
| Q104 | En la demo, `admin` y `super_admin` pueden subir clips desde la PC para probar la app. Al subirlo marcan «Tengo derecho a usar este video», que queda registrado en el job (quién y cuándo). Los clips y sus resultados se borran con el teardown de la demo. Precisa ADR-0043 §3: «aprobados» incluye los clips subidos con esa declaración |
| Q105 | Se confirman como decisiones los supuestos de Q87 (plan de destinos): una prueba de destino por minuto, `key_id` de 8 bytes del SHA-256 de la clave pública y nombre de destino de hasta 40 caracteres (`^[a-z0-9_]+$`) |
| Q106 | Se confirma la decisión de ADR-0056 §3: reemplazar la URL de una cámara en marcha siempre rota el `continuity_id` |
| Q107 | Hallado en la fase 4: la web obtiene los tipos de fuente habilitados de `GET /api/v1/sources/kinds` (`sources:manage`) |
| Q108 | Revisión: los clips subidos son una clase de activo aprobada en el checklist AGPL (precisa `RN-14`): sólo `admin`/`super_admin`, declaración auditada, sin redistribución, volumen cifrado y borrado con el teardown; la casilla va junto a los avisos legales; `422 rights_attestation_required` |
| Q109 | Revisión: una fuente RTSP/HLS existente con el flag en `false` queda visible e inactiva (arrancarla da `422 source_kind_disabled` y el worker no toma sus ventanas); `VAAET_ENABLE_RTSP_HLS` vale `true` por defecto; `rights_attested_by` es UUID sin FK |

## Fase 1 — ADR

- [x] ADR-0057 «Fuentes de video habilitadas en la demo AWS» (Q103–Q106). Precisa ADR-0043 §3 y ADR-0056 (habilitación por entorno).
- [x] Filas y notas de estado en `docs/adr/README.md` (0043 y 0056); Q87 y Q101/Q102 marcados como confirmados en sus planes.

## Fase 2 — Documentos

- [x] `docs/application-architecture.md` §3: fuentes por entorno.
- [x] `docs/data-model.md`: declaración de derechos en `analysis_jobs`.
- [x] `docs/design.md`: casilla en la subida de clips; opción RTSP/HLS oculta cuando está deshabilitada.
- [x] `docs/testing.md`: rechazo de RTSP/HLS deshabilitado y declaración obligatoria en la subida.
- [x] Runbook AWS: fuentes de la demo y borrado de clips con el teardown.
- [x] `GLOSSARY.md`, `docs/index.md` y `CHANGELOG.md`.

## Fase 3 — Skills

- [x] `api-engineering-python-ts`, `docker-production-containers` (variable del perfil `demo`), `ux-laws-react` y `web-compliance-readiness`.

## Fase 4 — Issues (se muestra el diff antes de publicar)

- [x] `T12` (#69: columnas de la declaración), `T24` (#81: rechazo de RTSP/HLS deshabilitado), `T25` (#82: declaración en la subida), `T33` (#90: casilla y opción oculta), `T37` (#94: E2E), `T40` (#97: variable en el perfil `demo`) y `SPEC-07` (#52).

Al terminar cada fase me detengo para que la revises.
