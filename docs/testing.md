# Plan de pruebas — VAAET

## Contexto

VAAET es un monorepo con `vaaet-core==0.2.2` (import `vaaet`) y
`vaaet-persistence==0.3.3` (import `vaaet_persistence`) y
`vaaet-ml==4.9.3` (import `vaaet_ml`). [ADR-0021](adr/0021-portable-core-and-ml-laboratory-boundary.md)
define los límites; las reglas para agentes están en
[AGENTS.md](../AGENTS.md). Este plan cubre
validación automática y evidencia manual; no reemplaza contratos de datos,
bundles o licencias.

La estrategia es proporcional al riesgo: una prueba de caracterización o
regresión cubre cada rama nueva de un módulo materialmente modificado. La
cobertura se puede consultar con `pytest-cov`, pero no bloquea CI con un
porcentaje global. Los tests no descargan pesos, no requieren GPU, Drive, DVC
remoto, videos privados ni credenciales personales.

## Objetivos

- Preservar los contratos del core: visión, telemetría, 19 features, estados,
  bundle v3 e inferencia manifest-first.
- Verificar el modo opcional de vistas calibradas: plan continuo, referencias
  geométricas válidas, reinicio por transición y descarte de minutos mixtos,
  sin alterar el modo legado de una vista.
- Mantener aisladas las capas: PostgreSQL bajo `vaaet_persistence`; datos,
  entrenamiento, evaluación, Colab, DVC y utilidades bajo `vaaet_ml`.
- Comprobar que los cuatro notebooks sean orquestadores delgados y sintácticamente
  válidos.
- Detectar regresiones de estructura, documentación, licencias y límites de
  componentes antes de integrar cambios.

## Estrategia

| Nivel | Propiedad | Ubicación principal |
| --- | --- | --- |
| Unitario y contractual | Core portable, paquetes del pipeline, bundle e inferencia | `vaaet-core/tests/` |
| Unitario y de integración local | Datos, entrenamiento, evaluación y runtime del laboratorio | `vaaet-ml/tests/` |
| PostgreSQL | Migraciones, roles, grants y contratos reales | `vaaet-persistence/tests/integration/` y compatibilidad ML con PostgreSQL 17 en CI |
| Repositorio | Imports separados, contexto de agentes, notebooks, enlaces, licencias y layout | `vaaet-ml/tests/repository/` |
| Notebook | Flujo lineal, configuración y nombres entre celdas | auditor, `ast.parse()` y Ruff `F821` |
| Sintaxis | Código Python de paquetes, scripts y migraciones | `compileall` |

Los notebooks activos (vigentes hasta `SPEC-02`, que los reemplaza por los cinco
notebooks `01_`..`05_` de ADR-0044) son adquisición, entrenamiento, inferencia y evaluación
Champion--Challenger. Sólo los tres primeros son workflows operacionales;
evaluación es read-only y no crea `pipeline_run` ni persiste datos.

## Matriz de cambio y suites

| Cambio | Suites obligatorias | Invariante principal |
| --- | --- | --- |
| `vaaet-core` | Ruff, Pyright, pytest core y compileall | 19 features, bundle v3 manifest-first y `Accident` sólo humano |
| Visión o `VideoViewPlan` | Suite core con fakes de detector, reloj y writer | orden, reinicio por transición y descarte de minutos mixtos |
| Detector, perfil de ejecución o precisión | Suite core con modelo falso (salida idéntica) y control de equivalencia manual en Colab/AWS (`needs-human`) | `RN-15`: misma variante y umbrales; detecciones, 19 features y estados dentro de tolerancia |
| `vaaet-ml/src` | Ruff, Pyright, pytest ML sin `postgres` y compileall | locks, snapshots, HITL, holdouts, gates humanos y diagnósticos redactados |
| PostgreSQL/Alembic/roles | Suite de persistencia e integración `postgres` | migraciones, grants, mínimo privilegio e idempotencia en PostgreSQL 17 desechable |
| DVC o `vaaet-registry` | Suite pertinente y job DVC | configuración neutral, manifiesto antes de DVC y ausencia de red en CI |
| Notebook | Auditor, AST, Ruff `F821`, paridad y suite ML | Run All lineal, configuración única y sin outputs ni nombres ocultos |
| CI, contexto o docs | Tests de repositorio, enlaces y diff check | límites core--ML--app y comandos vigentes |
| Capas e imports (vigente en `vaaet-core`, `vaaet-persistence` y `vaaet-ml`) | `lint-imports` por componente y test de `import vaaet.inference` sin OpenCV | contratos de capas de [ADR-0044](adr/0044-internal-layered-modular-architecture.md) |
| `vaaet-app/api` *(planificado, `SPEC-06`..`SPEC-08`)* | Ruff, Pyright (`standard` con `django-stubs` en la app; `strict` en services y `platform`), pytest con `pytest-django` y el `TestClient` de Ninja sobre fakes; integración `postgres` contra PostgreSQL 17 desechable; `lint-imports` (apps sin imports cruzados, worker sin Django) | RFC 9457 con mapeo exhaustivo de excepciones, `403` por permiso para los 6 roles y mapeo rol → permisos igual a `roles.md`, sesiones de Django (revocación inmediata, vencimientos por inactividad y absoluto, id nuevo en cada login, CSRF + `Origin` y bloqueo tras 5 fallos), `manifest-first` al arrancar, `Accident` sólo humano y Bandeja HITL ciega |
| Worker y SSE *(planificado, `SPEC-07`)* | pytest del worker con `vaaet-core` falso y PostgreSQL desechable | `FOR UPDATE SKIP LOCKED` sin doble toma, concurrencia 1, recuperación de jobs sin latido y reanudación SSE con `Last-Event-ID` |
| Contrato OpenAPI *(planificado)* | Export `python -m vaaet_api.openapi_export` + regeneración del cliente TS en CI | sin *drift* entre `contracts/openapi/vaaet-api-v1.json`, el cliente generado y la API |
| `vaaet-app/web` *(planificado, `SPEC-09`/`SPEC-10`)* | `pnpm lint` (ESLint con `no-restricted-imports`), `pnpm typecheck`, Vitest con Testing Library y MSW, Playwright (E2E + axe) | capas `app` → `features` → `shared`, sin credenciales accesibles desde JavaScript (sólo el token CSRF), guardas por permiso sólo como UX, HUD < 16 ms por frame |
| `infra/aws/` *(planificado, `SPEC-13`)* | `cfn-lint` sobre la plantilla y pytest con clientes boto3 simulados (`botocore.stub.Stubber`), sin red ni credenciales; ejecución real en AWS manual (`needs-human`) | puerto 22 cerrado, IMDSv2, volumen cifrado, sin secretos en `user-data` y barrido de cierre sin remanentes |

Los unitarios usan fixtures, `tmp_path`, `monkeypatch` y adaptadores falsos
para filesystem, reloj, modelos, Drive, DVC, SQLAlchemy y widgets. Un mock
aisla el borde externo; no reimplementa la lógica bajo prueba.

## Inventario crítico

Comportamientos P0/P1 con su fuente de verdad (oráculo), las capas que aportan evidencia y los tests que hoy los cubren. Un comportamiento figura como cubierto recién cuando su test se vio fallar ante el defecto que debe detectar (prueba de sensibilidad); este inventario todavía no registra ninguna, así que todos están pendientes de auditar. Los marcados con un ticket se prueban cuando ese ticket se implementa. Rutas: `core/` = `vaaet-core/tests/`, `per/` = `vaaet-persistence/tests/`, `ml/` = `vaaet-ml/tests/`. Cómo auditar y ampliar el inventario: skill [`critical-path-testing`](../.agents/skills/critical-path-testing/SKILL.md).

| ID | Comportamiento | Prioridad | Oráculo | Capas | Tests actuales (a auditar) |
|---|---|---|---|---|---|
| FEAT-01 | Las 19 `FEATURE_COLS` mantienen nombre, orden y semántica | P0 | `RN-04`, `contracts/` | contrato | `core/contracts/` |
| BUN-01 | El bundle v3 se valida por manifiesto **antes** de deserializar; uno inválido no carga | P0 | `RN-06`, `docs/ml/model-artifact-contract.md` | unit + contrato | `core/unit/test_inference_bundle.py`, `core/contracts/test_artifacts.py` |
| STA-01 | `Accident` nunca sale del modelo ni de la política automática | P0 | `RN-05` | unit | `core/unit/test_traffic_state.py` |
| HITL-01 | Sin auto-ground-truth: una etiqueta exige evidencia verificada y decisión humana | P0 | `RN-09`..`RN-11`, ADR-0031/0034/0036 | unit + integración `postgres` | `ml/unit/test_review_*.py`, `ml/unit/test_hitl_catalog*.py`, `per/unit/test_review_persistence.py` |
| SEED-01 | Separación `SEED_BOOTSTRAP` / `HITL_RETRAINING` y holdout humano congelado | P0 | `RN-07`, ADR-0017/0018 | unit | `ml/unit/test_human_holdout.py`, `ml/unit/test_holdout_contract_storage.py` |
| EVAL-01 | La evaluación Champion–Challenger es read-only: no crea `pipeline_run` ni escribe | P0 | `RN-08` | repositorio (hoy sólo estático) | `ml/repository/test_notebook_parity.py::test_evaluation_notebook_is_read_only_and_uses_shared_services` (revisa el notebook; falta un test de comportamiento que verifique que la evaluación no escribe) |
| PER-01 | Cada escritura registra su comprobante en la misma transacción; repetirla no duplica | P0 | `RN-13`, ADR-0030/0032/0033 | unit + integración `postgres` | `per/integration/test_postgres_contract.py` (postgres), `per/unit/test_receipts.py` (unit) |
| PER-02 | Las features se guardan como `DOUBLE PRECISION` sin pérdida (float64) | P0 | `RN-13` | integración `postgres` | `per/integration/test_postgres_contract.py`, `ml/integration/test_postgres_schema.py` |
| ROLE-01 | Cada rol SQL sólo escribe lo que le corresponde (`insufficient_privilege` en el resto) | P0 | `RN-12`, `docs/roles.md`, `provision-roles.sql` | integración `postgres` | `per/integration/test_postgres_contract.py` |
| CONT-01 | `continuity_id` y `model_revision` son inmutables | P0 | `RN-02`, `RN-07` | unit + integración | `core/unit/test_continuity.py` |
| VIS-01 | Reinicio por transición de vista y descarte de minutos mixtos | P1 | `docs/testing.md` | unit con fakes | `core/unit/test_view_plan.py`, `core/unit/test_vision_pipeline.py` |
| AUTH-01 *(T20+)* | Matriz rol → permiso de los 6 roles: `403` sin permiso, `401` sin sesión válida; bloqueo tras 5 fallos de login; credenciales inválidas y cuenta bloqueada responden el mismo `401 invalid_credentials`; la Consola `/ops/` exige `users:manage`; un permiso sin acción o una acción sin permiso hacen fallar el test del catálogo | P0 | `docs/roles.md` §4–§5, ADR-0046 §3, ADR-0049 §5 y §7, ADR-0051 §1–§3 | integración API | — |
| SES-01 *(T20+)* | Una sesión vencida (60 min de inactividad u 8 h absolutas) o borrada deja de servir en el siguiente request, también en el heartbeat SSE (`session_expired`); el login cambia el id de sesión; logout es idempotente (`204`) y borra la cookie; cambiar el rol, desactivar la cuenta o resetear la contraseña borra todas las sesiones del usuario; cambiar la propia contraseña (`POST /api/v1/auth/password`, con la actual correcta) mantiene la sesión actual con id nuevo y borra las demás | P0 | ADR-0049 §4–§6 | integración API + `postgres` | — |
| CSRF-01 *(T20+)* | Login, logout y toda mutación sin token CSRF, con token inválido, sin `Origin` o con `Origin` ajeno → `403`; la cookie de sesión lleva `HttpOnly`, `Secure`, `SameSite=Strict` y el prefijo `__Host-` en `demo`, y la de CSRF (`__Host-vaaet_csrf`, `Path=/`, sin `Domain`) es legible por JS pero `Secure` y `SameSite=Strict`; no hay cabeceras CORS | P0 | ADR-0049 §4 | integración API | — |
| SES-02 *(T20+, T31)* | `GET /api/v1/auth/sessions` lista sólo las sesiones propias y `DELETE` sólo cierra propias (otra → `404`); revocar desde `/ops/` cierra las sesiones de esa cuenta; ante un `401` la SPA vuelve a `/login` con un `next` relativo validado | P0 | ADR-0049 §4, §6–§8 | integración API + E2E | — |
| WEB-01 *(T20+)* | Frontera `vaaet_web`: `vaaet_web_role` sólo opera en `vaaet_web` y `vaaet_app_runtime_role` no lee ni escribe ahí; ninguna migración Alembic declara FK hacia `vaaet_web`; sólo `accounts` define modelos de Django; el runtime de la API y el worker no cargan `VAAET_ADMIN_DB_*` | P0 | ADR-0049 §2–§3, `RN-12`, `docs/roles.md` | integración `postgres` + estructura | — |
| LOAD-01 *(T20)* | Con el perfil demo, SSE abiertos y requests concurrentes, las vistas síncronas no se bloquean entre sí ni demoran el heartbeat de 15 s | P1 | ADR-0049 §1 y Consecuencias | carga local | — |
| SES-03 *(T20+)* | Una sesión autenticada sin las marcas de login de `log_in` se cierra (falla cerrado), y el login de `/ops/` deja una sesión con las mismas marcas que el de la SPA | P0 | ADR-0049 §4 y §7 | integración API | — |
| HITL-03 *(T22+)* | Una validación hecha desde la web registra como `reviewer_id` el `reviewer_pseudonym` del usuario, nunca su email, nombre ni UUID | P0 | ADR-0049 §5, ADR-0051 §1, `docs/data-model.md` §6 | integración API + `postgres` | — |
| HITL-02 *(T22+)* | Bandeja ciega: la predicción no se expone antes de la decisión; `Accident` exige nota y contexto | P0 | ADR-0044 §9, `RN-05` | integración API + E2E | — |
| JOB-01 *(SPEC-07)* | Un job no se toma dos veces (`FOR UPDATE SKIP LOCKED`) y se recupera sin latido | P0 | `docs/testing.md` | integración `postgres` con dos conexiones | — |
| ACC-01 *(T20+)* | Política de contraseñas (rechaza menos de 15 caracteres, comunes, «vaaet», email y pseudónimo; acepta 64); `bootstrap_super_admin` no crea un segundo `super_admin`; no se puede desactivar, degradar ni borrar al último `super_admin` activo ni desactivarse a sí mismo, tampoco desde `/ops/`; tras un reset, todo endpoint salvo `auth/me`, `auth/password` y `auth/logout` responde `403 password_change_required`; el pseudónimo se genera (`rev-` + 8 base32), no se edita y no admite `@`; las cuentas no se borran; `POST /auth/password` con errores → `422` por campo | P0 | ADR-0051 §1–§2 | integración API + `postgres` | — |
| SSE-01 *(T24+)* | Un único stream `GET /api/v1/events`: un topic sin permiso → `403` antes de abrir; con `Last-Event-ID` se reemiten los eventos posteriores de los topics pedidos y, si el id salió del buffer, se emite `resync`; la sesión se comprueba cada 15 s aunque lleguen eventos continuos; el stream abierto renueva `last_activity` como máximo una vez por minuto y el tope de 8 h sigue | P0 | ADR-0051 §4–§5 | integración API | — |
| MEDIA-01 *(`media-check` en T20; consumido en T24 y T34; Caddy en T24 y T39)* | `/media/*` sin sesión → `401`, sin el permiso del recurso (`monitor:view` o `hitl:review`) → `403`, con ambos → `200`/`206` con `Range`; Django no sirve el archivo | P0 | ADR-0051 §5 | integración API + E2E con Caddy | — |
| HITL-04 *(T22, T25, T26)* | El sorteo ciego del worker elige sólo ventanas no priorizadas, con probabilidad uniforme y semilla registrada en `review_holds` (misma semilla, misma reserva); cada presentación queda una sola vez en `vaaet_ops.hitl_sample` y cada validación web guarda `review_mode` y `review_source = 'web'`. La Bandeja no filtra los clips del holdout; esa exclusión la prueba el lote de `03_` (`T63`, ADR-0053 §1) | P0 | ADR-0052 | unit + integración `postgres` | — |
| ALERT-01 *(T23+)* | El webhook lo envía el worker con hasta 3 intentos y tope de 30 s, deja `delivery_status` y nunca incluye URLs firmadas, secretos ni video; la prueba de una regla deja un evento `is_test` `pending` (`202`) | P1 | ADR-0051 §6, ADR-0054 | unit + integración | — |
| ALERT-02 *(T12, T23)* | `alert_type` fuera de los 8 del catálogo se rechaza (`CHECK` en la base y `422` en la API); el editor no ofrece otros tipos | P1 | ADR-0054 §1 | integración | — |
| ALERT-03 *(T23)* | La plantilla de `incident_candidate` nunca contiene «accidente» y ningún mensaje lleva imágenes, video, notas HITL ni el pseudónimo | P0 | `RN-05`, ADR-0054 §2 | unit | — |
| ALERT-04 *(T25)* | El **Ciclo de vigilancia** es idempotente: dos corridas sobre la misma condición dejan un solo evento por `dedup_key`; con un job en curso, el ciclo espera | P1 | ADR-0054 §3, §4 | integración | — |
| ALERT-05 *(T23)* | Sólo se envía a `api.telegram.org`, `discord.com` o `hooks.slack.com` por `https` y puerto 443; se rechazan `https://discord.com@otro-host`, otros puertos y cualquier redirección; ninguna respuesta de la API, log ni excepción contiene la URL de un destino; el proveedor declarado coincide con el host | P0 | ADR-0054 §5, ADR-0055 §5 | unit + integración | — |
| ALERT-06 *(T12, T13)* | Las funciones del **Ciclo de vigilancia** no son ejecutables por `PUBLIC` ni por otros roles, devuelven sólo los campos mínimos (sin probabilidades, notas, pseudónimo ni `prediction_id`) y `vaaet_olap_watch_role` no puede hacer `SELECT` sobre ninguna tabla de `postgres-olap` | P0 | ADR-0054 §4, `RN-12` | integración PostgreSQL 17 | — |
| ALERT-07 *(T25)* | Sin `drift_reference` en el bundle o con muestra del día insuficiente, `model_drift` no emite alerta ni arma una referencia alternativa | P1 | ADR-0047, ADR-0054 §3 | unit | — |
| ALERT-08 *(T20, T23, T25)* | La URL de un destino se guarda cifrada: la API, con sólo la clave pública, no puede descifrarla y no arranca si recibe una privada; el worker rechaza un texto cifrado copiado de otra fila (nombre o proveedor distintos) y lo marca `failed` sin abortar el ciclo; ninguna respuesta (ni a `super_admin`), `422` (sin `input` ni `ctx`), log, excepción de envío, evento SSE ni `NOTIFY` la contiene; la pista nunca incluye caracteres del token; un `PUT` que cambia `name` o `provider` sin `url` responde `422` | P0 | ADR-0055 §1, §2 y §4 | unit + integración | — |
| ALERT-09 *(T20, T23)* | Sólo `alert_destinations:manage` (`super_admin`) usa los endpoints de destinos; `admin` recibe `403` y sólo accede a `GET …/destinations/options`; crear, editar, desactivar o activar sin reautenticación en los últimos 5 min responde `403` `reauthentication_required`, y `POST /api/v1/auth/reauthenticate` responde `204` o `403 reauthentication_failed` (igual con contraseña incorrecta y con bloqueo de `django-axes`), exige CSRF y `Origin`, y el login y el cambio de contraseña también fijan `reauthenticated_at` | P0 | ADR-0055 §1, roles.md §5 | integración | — |
| ALERT-10 *(T12, T23, T25)* | Cada acción sobre un destino (`create`, `update`, `deactivate`, `activate`, `test`, `rotate`) deja una fila en `secret_changes` (`subject_type = 'alert_destination'`) sin la URL; `UPDATE`, `DELETE` y `TRUNCATE` sobre esa tabla fallan con `vaaet_app_runtime_role`; un destino referenciado no se borra (`RESTRICT`); con destino inactivo, el evento pasa a `skipped` | P0 | ADR-0055 §3 y §5, ADR-0056 §6 | integración PostgreSQL 17 | — |
| ALERT-11 *(T12, T23)* | «Probar destino» crea un evento `is_test` con `destination_id` y sin regla ni tipo (el `CHECK` rechaza ese caso si `is_test` es falso); una segunda prueba al mismo destino en menos de 1 min responde `429` y con destino inactivo `409` | P1 | ADR-0055 §6 | integración PostgreSQL 17 | — |
| ALERT-12 *(T25)* | `rotate-secrets-key --to` re-cifra todas las filas de destinos y fuentes con la clave elegida, no pisa un `PUT` concurrente (`WHERE key_id = :old`), es idempotente y reanudable, espera el advisory lock mientras el **Ciclo de vigilancia** omite sus vueltas, registra `rotate` y termina con código distinto de cero si queda una fila con la clave vieja | P0 | ADR-0055 §7, ADR-0056 §6 | integración PostgreSQL 17 | — |
| JOB-02 *(T25)* | Un usuario con 2 jobs `queued` o `running` recibe `429` en el tercer upload; `GET /api/v1/jobs/{id}` exige `sources:manage` | P1 | ADR-0051 §5 | integración API | — |
| CAM-01 *(T24, T26)* | La URL completa de una fuente RTSP/HLS se guarda cifrada y ninguna respuesta, `422` (descarta `input` y `ctx`), log, evento SSE ni error de OpenCV o FFmpeg la contiene; la URL visible es sólo esquema, host y puerto (una ruta con token, como `/live/<token>/index.m3u8`, no aparece en la web, los logs ni `secret_changes`) y sólo se devuelve con `sources:manage`; el worker marca `source_undecryptable` ante un cifrado de otra fila; crear o reemplazar la URL sin reautenticación reciente responde `403 reauthentication_required` | P0 | ADR-0056 §1 a §3 | unit + integración | — |
| CAM-02 *(T24, T26)* | La validación de la aplicación rechaza `127.0.0.1`, `0x7f.1`, `2130706433`, `::1`, `::ffff:127.0.0.1`, `0.0.0.0`, `169.254.169.254`, `fd00:ec2::254`, `100.100.100.200`, `198.18.0.1`, `64:ff9b::a9fe:a9fe`, `2002:7f00:1::`, `2001:0:7f00:1::`, `fc00::1`, una IP de `docker0` o de las subredes `edge`, `data` y `egress`, `http` hacia una IP pública, un host de YouTube y un nombre que resuelve a varias IP con una bloqueada; acepta `192.168.1.20` y una IP pública con `rtsp`; RTSP se abre por TCP con `protocol_whitelist` limitado | P0 | ADR-0056 §4 | unit | — |
| CAM-03 *(T12, T24, T26)* | Cada alta o reemplazo de URL deja una fila `video_source` en `secret_changes` (con la declaración de autorización en el alta) sin la URL completa ni la ruta; el `CHECK` rechaza texto cifrado en fuentes Replay o de Carga de clips y lo exige en `rtsp_hls`; un `PATCH` que cambia `kind` responde `422`; reemplazar la URL de una fuente en marcha rota el `continuity_id` | P1 | ADR-0056 §2, §3 y §6, `RN-02` | integración PostgreSQL 17 | — |
| CAM-04 *(T50, T54)* | En la demo AWS, desde la red `egress`, el worker no alcanza RFC1918, link-local, CGNAT ni la IP del host (reglas `DOCKER-USER`), aunque FFmpeg resuelva o redirija por su cuenta, pero sí resuelve nombres por el DNS de la VPC; las reglas sobreviven a un reinicio del host y de Docker; `api`, `olap-runner` y `db-migrate` no tienen salida a internet | P0 | ADR-0056 §4 y §5 | manual en la demo AWS (no se reporta como ejecutada sin evidencia) | — |
| DEMO-01 *(T24, T26, T33, T40)* | Con `VAAET_ENABLE_RTSP_HLS=false` (perfil `demo`), crear, reemplazar o arrancar una fuente RTSP/HLS responde `422 source_kind_disabled`, el worker no toma sus ventanas y la web no ofrece la opción; Replay y Carga de clips siguen disponibles | P0 | ADR-0057 §1 | integración + E2E | — |
| DEMO-02 *(T12, T25, T33)* | Subir un clip sin la declaración de derechos responde `422 rights_attestation_required` y no deja fila de job ni archivo en el volumen; con ella, el job guarda `rights_attested_by` y `rights_attested_at` | P1 | ADR-0057 §2 | integración PostgreSQL 17 | — |
| MEDIA-05 *(T25)* | Tras un job de clip, bien o mal, no queda el upload temporal; si el clip ya es H.264 compatible, el video servido no se recodifica | P1 | ADR-0058 §1 | integración | — |
| MEDIA-06 *(T12, T22, T25, T39)* | La limpieza borra los medios vencidos, conserva los de ventanas pendientes hasta el tope y los de un `Accident` validado sin plazo, registra `media_deleted_at` y `media_deleted_reason`, la Bandeja deja de mostrar ventanas sin medios y la auditoría ciega las cuenta como sin respuesta; la telemetría queda intacta | P0 | ADR-0058 §3 | integración PostgreSQL 17 | — |
| MEDIA-07 *(T26)* | Una fuente RTSP/HLS borra cada segmento al salir del buffer de 10 min (`buffer_evicted`), salvo los de ventanas reservadas, que se copian con su contexto antes de salir; con un corte de la fuente, la Bandeja muestra «contexto parcial» | P1 | ADR-0058 §1 y §2 | integración | — |
| MEDIA-08 *(T24, T25, T33)* | `DELETE /api/v1/jobs/{id}/media` y `DELETE /api/v1/sources/{id}/media` exigen reautenticación, responden `202` y el worker borra; `409 media_pending_review` sin confirmar con ventanas pendientes y `409 job_running` con el job en curso; `/media/*` borrado responde `404` | P1 | ADR-0058 §5 | integración + E2E | — |
| MEDIA-09 *(T12, T22, T25, T26)* | Al cerrar una ventana, el worker reserva las que cumplen el triage y sortea las ciegas con la semilla registrada; la Bandeja sólo elige entre reservadas mediante `ops.review_inbox_candidates()`, que no devuelve semilla ni etiquetas, y `vaaet_reviewer_role` no puede leer `review_holds`; `ops.review_hold_status()` informa al worker validación, `Accident`, medios y vencimiento sin abrir `vaaet_feedback` | P0 | ADR-0058 §2, ADR-0052 | integración PostgreSQL 17 | — |
| OPS-01 *(T26)* | FFmpeg graba segmentos de 60 s sin interrupciones mientras el worker procesa; un segmento que sale del buffer sin procesarse pasa a `expired` y rota el `continuity_id`; detener o archivar la fuente pasa sus jobs en cola a `cancelled` | P0 | ADR-0060 §1 y §5, `RN-02`, `RN-03` | integración | — |
| OPS-02 *(T12, T25)* | `ops.purge_operational_rows()` borra eventos en estado final (por `created_at`) y luego jobs terminados (por `finished_at`) con más de `VAAET_OPS_RETENTION_DAYS`; un job con reserva o referenciado por un evento vivo no se borra; no toca telemetría, validaciones, comprobantes, `review_holds`, `hitl_sample`, `media_deletions` ni `secret_changes`; `PUBLIC` no puede ejecutarla y `vaaet_app_runtime_role` no puede hacer `DELETE` directo | P0 | ADR-0060 §5 | integración PostgreSQL 17 | — |
| OPS-03 *(T12, T24, T25)* | Cada borrado manual de video deja una fila en `media_deletions`; `UPDATE`, `DELETE` y `TRUNCATE` sobre esa tabla fallan para todo rol de aplicación; borrar el video de un `Accident` validado sin `super_admin` responde `403` | P0 | ADR-0060 §3, `RN-16` | integración PostgreSQL 17 | — |
| OPS-04 *(T12, T23, T25)* | Un evento sin webhook (`job_failed`) nace `skipped` y nunca queda `pending`; `destination_id` nulo sólo se acepta en reglas `job_failed` | P1 | ADR-0060 §5 | integración PostgreSQL 17 | — |
| OPS-05 *(T20, T40)* | Sin `VAAET_ENABLE_RTSP_HLS`, RTSP/HLS está deshabilitado; la API no arranca con el perfil `demo` y la variable en `true` | P0 | ADR-0060 §6 | unit | — |
| OPS-06 *(T24)* | El Conector Replay no escribe `traffic_predictions`, no crea reservas y sus alertas sólo salen por SSE con la marca «demostración», sin filas en `alert_events` ni envío a destinos | P1 | ADR-0060 §7 | integración | — |
| OPS-07 *(T12, T25, T26)* | Cada reserva registra en `hold_media` el resultado de su copia; tras matar el worker antes de copiar, al arrancar reanuda la copia y el buffer no expulsó esos segmentos | P0 | ADR-0061 §1, `RN-16` | integración | — |
| OPS-08 *(T12, T22, T25)* | Una reserva sin medios no aparece en la Bandeja, no cuenta en `hitl_backlog` y cuenta como sin respuesta; la carpeta de un clip con una ventana `Accident` y otra vencida se conserva | P0 | ADR-0061 §2 | integración PostgreSQL 17 | — |
| OPS-09 *(T20, T24, T25)* | Sin `media:delete_accident`, borrar el video de un job con una ventana `Accident` efectiva responde `403` y el borrado por fuente la omite; un `Accident` corregido vuelve a la retención normal | P0 | ADR-0061 §3, `RN-16` | integración | — |
| OPS-10 *(T12, T20, T22)* | Dos revisores que piden ventana a la vez nunca reciben la misma (`ops.claim_review_window()` con lock por ventana) ni dentro de los 15 min; validar una ventana ya validada o presentada a otra persona responde `409 review_window_taken`; `media-check` sobre `hitl/` responde `403` a quien no tiene la última presentación | P0 | ADR-0061 §4, `RN-05` | integración | — |
| OPS-11 *(T12, T23, T25)* | Tras un reinicio, cada tarea del Ciclo de vigilancia corre según `watch_state` sin repetirse; `dedup_key` sigue `{alert_type}:{sujeto}:{balde}`; tras 3 días de caída no se emiten alertas de más de 24 h | P1 | ADR-0061 §5 | integración PostgreSQL 17 | — |
| OPS-12 *(T12, T23)* | Existe una única regla `job_failed`, sin destino y no borrable; una regla de otro tipo sin destino se rechaza | P1 | ADR-0061 §7 | integración PostgreSQL 17 | — |
| OPS-13 *(T25, T26)* | Un job `running` huérfano por reinicio se reencola sin consumir intento y sin duplicar telemetría; en los 15 min posteriores no disparan `stale_data` ni `hitl_backlog` | P0 | ADR-0061 §8 | integración | — |
| OPS-14 *(T24, T25)* | `GET /api/v1/jobs` lista los jobs de la persona; `POST /api/v1/jobs/{id}/cancel` pasa un `queued` a `cancelled` y responde `409` en otro estado; cada borrado deja una fila de pedido y otra de resultado en `media_deletions`; la API nunca invoca la purga | P1 | ADR-0061 §10 y §11 | integración | — |
| MED-01 *(T27)* | `POST /analytics/runs` y `…/rollback` sólo encolan (`202`) y devuelven `409` con un pedido igual pendiente; `PATCH /analytics/quarantine/{id}` exige `medallion:operate` y sólo admite `pending` → `fixed`/`discarded` | P1 | ADR-0044 §6, ADR-0051 §3 y §5 | integración API + `postgres` | — |
| AGPL-01 *(T31; verificador en T40)* | Aviso AGPL, enlace al tag y atribución Ultralytics visibles antes del primer upload | P0 | ADR-0022, `RN-14` | E2E | — |

RN-08 (evaluación *read-only*) no tiene todavía un test de comportamiento: es el primer candidato para reforzar la suite.

## Ejecución local

Desde la raíz, instalar el core antes del laboratorio y elegir los extras del
workflow. No existe un paquete instalable raíz.

> **Vigente hasta `T55`** (`SPEC-14`). Después rige el workspace **uv** de
> [ADR-0044](adr/0044-internal-layered-modular-architecture.md) §10:
> `uv sync --locked --all-packages` más los extras, y cada comando con `uv run`
> (`uv run ruff …`, `uv run pyright …`, `uv run pytest …`). El frontend usa
> `pnpm install --frozen-lockfile` sobre Node 26 LTS.

```bash
python -m pip install -e "./vaaet-core[vision,inference,dev]"
python -m pip install -e "./vaaet-persistence[admin,dev]"
python -m pip install -e "./vaaet-ml[training,evaluation,visualization,database,dev]"
python -m pip check
```

Luego, desde cada componente:

```bash
# vaaet-core/
ruff check src tests
lint-imports
pyright --project ../pyrightconfig.json
pytest tests -v --tb=short
python -m compileall -q src tests

# vaaet-persistence/
ruff check src tests
lint-imports
pyright src
pytest tests -v --tb=short -m "not postgres"
python -m compileall -q src tests

# vaaet-ml/
ruff check src tests scripts
lint-imports
pyright --project ../pyrightconfig.json
pytest tests -v --tb=short -m "not postgres"
python -m compileall -q src tests scripts
ruff check notebooks --select F821
python scripts/audit_notebooks.py notebooks
```

También se deben compilar con `ast.parse()` las celdas de los cuatro notebooks,
resolver enlaces Markdown y ejecutar `git diff --check`.

Para cambios del registro, instalar además `dvc`, `dvc-gdrive` y `dvc-s3` desde
los extras de ML. `dvc doctor`, `dvc status` y las pruebas de `vaaet-registry`
no autentican ni transfieren artefactos.

## CI y evidencia manual

GitHub Actions ejecuta la matriz Python 3.10--3.13 (3.12--3.13 desde `T62` (#147) de [ADR-0050](adr/0050-python-3-12-baseline-for-the-monorepo.md)) de core, persistencia y ML, tipado,
instalaciones mínimas aisladas, integración del workspace, PostgreSQL, enlaces,
calidad de repositorio y DVC. La calidad de repositorio revisa
`git diff --check` en el rango completo de cada evento. El auditor de notebooks se ejecuta desde `vaaet-ml/scripts/audit_notebooks.py` y los cambios en `.agents/`, `.claude/` y `.codex/` también activan CI. DVC se invoca desde la raíz con
`vaaet-ml[dvc,dvc-gdrive,dvc-s3,dev]`, sin autenticarse ni transferir datos.

Un fallo determinista de contrato, lint, tipo o test se corrige; no se reintenta
para ocultarlo ni se convierte en `skip` o `xfail` sin una decisión explícita.
Un fallo PostgreSQL se reproduce únicamente contra la base efímera gobernada.
Las verificaciones externas pendientes no se declaran exitosas mediante mocks.

La evidencia local no sustituye las comprobaciones manuales en Colab: GPU,
Google Drive, DVC remoto, descarga/ejecución YOLO y PostgreSQL con Secrets.
Antes de usar cinemática calibrada fuera del laboratorio, medir referencias
conocidas en cada perfil y registrar el error de un clip con transición
planificada; sólo una comparación posterior con radar o GPS puede cuantificar
un MAE de velocidad.
Una futura demo web debe completar además los requisitos de
[ADR-0022](adr/0022-agpl-public-demo-path.md) y el
[checklist AGPL](governance/agpl-demo-release-checklist.md).
