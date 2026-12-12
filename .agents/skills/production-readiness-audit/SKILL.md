---
name: production-readiness-audit
description: Auditar si VAAET (vaaet-app/api Django + Django Ninja + vaaet-app/web SPA React servida por Caddy + Docker Compose + demo AWS) está listo para exponerse — antes del ensayo y de cada presentación de la demo pública AGPL-3.0, al cerrar SPEC-11/SPEC-13, antes de un tag de release o en revisiones periódicas. Cubre inventario, gates automáticos en CI, reglas de negocio RN-xx como integridad de datos, seguridad (Argon2, sesión de Django en cookie HttpOnly con CSRF y Origin, SECRET_KEY fuera de Git, admin /ops/ sólo super_admin, permisos de 6 roles, RFC 9457, secretos), licencia y activos (checklist AGPL, atribución Ultralytics, cero material SISE), privacidad de video, accesibilidad WCAG, performance del perfil demo-cpu, operación (teardown, costo cero, TLS sslip.io, SSE) y un informe con hallazgos P0–P3, evidencia, dueño y retest, más veredicto GO/NO GO. Usala siempre que se pregunte si algo "está listo", "se puede mostrar", "se puede taggear/desplegar", se pida revisar la demo, el checklist AGPL o el runbook AWS, aunque no se diga "auditoría".
---

# Auditoría de preparación para producción — VAAET

Es un proceso de **verificación**, no de implementación. Encontrás, clasificás y probás; las correcciones se hacen en tickets aparte con su gate de regresión.

Prioridades: Seguridad → Integridad de datos y reglas RN-xx → Cumplimiento de licencia → Flujos críticos → Accesibilidad → Performance → Presentación.

## 0. Contexto fijo del proyecto

| Variable | Valor en VAAET |
|---|---|
| Tipo | aplicación web interna de monitoreo + HITL, expuesta públicamente como **demo académica** (no SaaS, sin pagos, sin email transaccional, sin trackers) |
| Entornos | `dev` (Docker Compose local) y `demo` (EC2 única, cuenta AWS plan Free, ventana ≤ 7 días, encendido manual) — `docs/stack.md` |
| Audiencia | cátedra LSI: docente evaluador y 1–2 personas más |
| Datos | telemetría de tránsito, validaciones HITL, cuentas de 6 roles; video de vía pública (posibles patentes/personas) |
| Jurisdicción | Argentina (Ley 25.326 de datos personales); la demo no usa material privado SISE |
| Gates normativos | [checklist AGPL](../../../docs/governance/agpl-demo-release-checklist.md), [runbook AWS](../../../docs/operations/aws-temporary-demo-runbook.md), `ADR-0022`, `ADR-0043`, `RN-01`..`RN-17` |
| Flujos críticos | login → `/monitor` (Replay + SSE + HUD) → `/hitl` (validación ciega, `Accident` con nota) → `/analytics` y `/ml` → `/compliance` |

Determiná sólo lo que varía: **commit/tag auditado, entorno y gate** (`ensayo T54`, `presentación`, `release vX.Y.Z`, `cierre de spec`, `revisión periódica`).

## 1. Reglas de la auditoría

- Auditá un **commit o tag concreto** en un entorno equivalente al de la demo (mismo `docker-compose.yml` y perfil). Sin commit fijo, los resultados no son repetibles.
- **Nunca reportes como ejecutado algo que no corriste.** Validaciones de Colab, GPU, AWS real, TLS, navegadores o lectores de pantalla quedan como `needs-human` con el procedimiento para hacerlas. Esto es regla del proyecto, no cortesía.
- Todo lo automatizable termina como gate en CI; lo manual, como ítem del checklist con evidencia.
- Un secreto filtrado está comprometido: se revoca y rota (SSM Parameter Store, roles SQL, credenciales R2; para sesiones, borrarlas; para la `SECRET_KEY` de Django, rotarla sin fallback y borrar todas las sesiones según el runbook), no sólo se borra del árbol. La historia de Git también cuenta.
- La evidencia que guardes no lleva identificador de cuenta AWS, DSN, IP privadas, URLs firmadas, secretos ni contenido de video.
- Dominios que no aplican se marcan **N/A con motivo** (p. ej. "pagos: no existen"), no se omiten en silencio ni se inflan con controles genéricos.

## 2. Severidad

| Severidad | Criterio en VAAET | Ejemplos |
|---|---|---|
| **P0 bloqueante** | compromiso de cuentas o datos, violación de `RN-05`/`RN-06`/`RN-14`, incumplimiento AGPL, riesgo de cargos reales, flujo crítico roto | secreto en imagen o bundle JS; `api` arranca con bundle sin validar; `Accident` asignado automáticamente; endpoint HITL sin authz; demo sin enlace al tag fuente; peso YOLO no redistribuible; cuenta AWS fuera del plan Free; video SISE publicado |
| **P1 crítico** | debe corregirse antes de mostrar salvo aceptación firmada | `GET /hitl/queue` filtra `confidence` o `traffic_state` (sesgo de confirmación; invariante HITL ciego de SPEC-06 y `docs/application-architecture.md` §5); matriz RBAC sin pruebas negativas; errores 500 con traza o SQL; PostgreSQL publicado en el host; puerto 22 abierto; IMDSv2 opcional; `teardown` sin `verify-teardown` probado |
| **P2 alto** | degrada calidad, accesibilidad u operación | violaciones axe A/AA; RAM pico sin margen en `demo-cpu`; SSE que se corta detrás de Caddy; 404 con status 200; logs con payloads de video |
| **P3 mejora** | pulido | textos, favicon, tiempos de carga no críticos |

Veredicto: **NO GO** con cualquier P0, cualquier P1 de seguridad/licencia abierto o un flujo crítico roto. P1 restantes y P2 → **GO con riesgos aceptados** sólo con aceptación explícita de la persona responsable (Facundo) registrada en el informe. P3 → backlog.

Madurez por control (opcional, útil en revisiones periódicas): 0 ausente · 1 parcial · 2 manual/frágil · 3 correcto · 4 automatizado en CI. Objetivo: seguridad, integridad y licencia = 4.

## 3. Metodología

1. **Inventario** del commit auditado: endpoints `/api/v1` y su rol mínimo (`docs/application-architecture.md` §7), pantallas y su rol, servicios de Compose y puertos publicados, variables de entorno y secretos esperados (`.env.example`), activos del checklist AGPL, recursos del stack CloudFormation.
2. **Gates automáticos** (§4): corré los que existen y reportá su salida real; los que faltan son hallazgos de madurez.
3. **Revisión por dominio** (§5), empezando por seguridad, integridad y licencia.
4. **Pruebas de falla** en flujos críticos (red cortada, sesión vencida, bundle corrupto, PostgreSQL caído).
5. **Clasificación** P0–P3 con evidencia reproducible.
6. **Informe** (§6) y veredicto.
7. Remediación en tickets → retest → gate de regresión → cierre.

## 4. Gates automáticos

Existentes (por componente, ver `AGENTS.md`): `ruff`, `pyright`, `pytest` (con `-m postgres` en PG 17 donde aplique), `compileall`, auditoría de notebooks, enlaces Markdown y `git diff --check`. Previstos por specs: `tsc --noEmit`, lint y `vite build` (SPEC-09), Playwright para los 6 roles (T37), smoke en frío de Compose (T39), verificador AGPL (T40), `cfn-lint` y tests con `Stubber` (SPEC-13).

Propuestas de gates adicionales (herramientas nuevas → requieren aprobación; detalle y ejemplos en `references/gates.md`):

| Gate | Qué atrapa | Severidad que previene |
|---|---|---|
| escaneo de secretos (gitleaks) en historia y en imágenes | claves (incluida la `SECRET_KEY` de Django), DSN, tokens | P0 |
| SCA (osv-scanner / pip-audit / `pnpm audit`) | CVEs en dependencias | P0–P1 |
| secretos y source maps en `dist/` de la SPA | claves en el bundle del cliente | P0 |
| matriz RBAC negativa generada desde el mapa ruta × rol | `401/403` faltantes | P1 |
| contrato HITL ciego: el JSON de `queue` no contiene campos del MLP | sesgo de confirmación | P1 |
| headers de seguridad y 404 real (Playwright) | HSTS, CSP, `nosniff`, `X-Powered-By` | P2 |
| axe WCAG A/AA en pantallas clave | accesibilidad | P2 |
| placeholders (`lorem ipsum`, `example.com`, `TODO:` en UI) | contenido de prueba visible | P3 |

## 5. Checklist por dominio

### 5.1 Seguridad
- Contraseñas con **Argon2** y bloqueo tras 5 fallos (`django-axes`); sesión de Django en `__Host-vaaet_session` (`HttpOnly`, `Secure`, `SameSite=Strict`) y CSRF en `__Host-vaaet_csrf` más `Origin` en toda mutación, sin CORS, en `demo` (ADR-0049 §4); logout, cambio de rol y desactivación borran las sesiones y el siguiente request y el heartbeat SSE lo notan; vencimientos de 60 min de inactividad y 8 h absolutos. La `SECRET_KEY` vive en SSM y se monta como archivo, nunca en la imagen, el repo, variables de entorno ni la base. `/ops/` sólo admite `super_admin`. `manage.py check --deploy` sin advertencias. El bloqueo por cuenta + IP es requisito previo a producción (ADR-0049 §5).
- RBAC de 6 roles con **fallo cerrado** (`403` por defecto) en cada endpoint; matriz positiva y negativa probada (SPEC-06). Autorización por objeto donde hay recursos por usuario.
- Errores **RFC 9457** redactados: sin trazas, SQL, rutas internas ni nombres de tabla.
- Cada operación usa el **rol SQL de mínimo privilegio** de [`docs/roles.md`](../../../docs/roles.md) (p. ej. `vaaet_reviewer_role` para HITL, `vaaet_inference_role` para el worker, `vaaet_olap_reader_role` para la capa semántica, `vaaet_web_role` para el ORM de Django y `vaaet_app_runtime_role` para fuentes, alertas y jobs); nunca superuser (`RN-12`).
- Uploads de clips: tamaño y duración acotados, tipo validado en el servidor, nombres generados por el servidor, nada servido desde el directorio de upload.
- Webhooks de alertas: payload redactado (sin DSN, URLs firmadas, imágenes), timeouts cortos, sin reintentos infinitos.
- Abuso: bloqueo por cuenta de `django-axes` en el login y máximo 2 jobs pendientes por usuario en la carga de clips, con `429` (ADR-0051 §5); el rate limit por IP es requisito previo a producción, no de la demo.
- Imágenes sin root, sin secretos, base fijada; `.dockerignore` excluye `.env`, videos y cachés.
- Superficie de red de la demo: sólo 443 y 80 (ACME/redirección); sin 22; PostgreSQL no publicado; IMDSv2 con hop limit 1.

### 5.2 Integridad de datos y reglas de negocio
- `api` no arranca si `VAAET_MODEL_REVISION` es `latest`, no existe o el manifiesto/checksums no validan (`RN-06`, fail-fast).
- `Accident` nunca es automático; confirmarlo exige nota no vacía y `incident_context_reviewed=true` (`RN-05`) en API **y** UI.
- Validaciones HITL *append-only* con comprobante transaccional (`RN-13`); las correcciones encadenan por `supersedes_validation_id` y sólo las cadenas resueltas cuentan (`RN-09`); un comprobante de auditoría pendiente bloquea (`RN-10`). Contrastá la redacción exacta en `docs/business-rules.md` antes de citar una RN en un hallazgo.
- Doble envío de una validación o de un clip no duplica filas (idempotencia en servidor, no sólo botón deshabilitado).
- Fidelidad `float64` de las 19 features de punta a punta (`RN-13`); publicación OLAP atómica con rollback (ADR-0039).
- Evaluación *read-only* (`RN-08`): ningún endpoint ni notebook de evaluación escribe.

### 5.3 Licencia y activos (bloqueante)
- Checklist AGPL **sin filas `Pendiente`**; tag público inmutable; árbol limpio.
- Enlace visible al tag fuente, `AGPL-3.0-only` y atribución a Ultralytics en `AppShell`, `/login` y `/compliance`, **antes** de que alguien suba un video.
- `GET /api/v1/meta/compliance` devuelve tag y licencia coherentes con las imágenes desplegadas (digest ↔ tag, T53).
- Cero material SISE, datos HITL reales o videos privados en Git, imágenes, demo o evidencia.
- Imágenes sin pesos YOLO ni bundles (se descargan/materializan en runtime).

### 5.4 Privacidad
- Clips de la demo sintéticos, redaccionados o con permiso registrado en el inventario; los clips subidos en ejecución, como clase aprobada con declaración de derechos (ADR-0057).
- Logs con identificadores de trabajo, tiempos y estados; nunca payloads, video, secretos ni datos personales.
- Retención: todo dato de la demo desaparece con el stack (sin snapshots ni backups, ADR-0043).
- Sin trackers ni analytics de terceros: las cookies son de sesión (esenciales), no requieren banner de consentimiento. Si alguien agrega un tracker, se reabre este punto.
- No es asesoramiento legal: dudas sobre video de vía pública y Ley 25.326 se escalan a una persona.

### 5.5 Flujos críticos y fallas
- Recorrido completo por rol en Compose `dev` (T37) y una vez en la demo real (T54, `needs-human`).
- SSE: reconexión tras corte, indicador `LIVE` veraz, funciona detrás de Caddy (sin buffering).
- Fallas simuladas: PostgreSQL caído (`/api/v1/health` lo refleja), bundle corrupto (no arranca), sesión vencida a mitad de una validación (no se pierde lo escrito), upload cortado.
- Estados de UI: cargando/éxito/error con mensaje derivado del RFC 9457, no "Something went wrong".

### 5.6 Accesibilidad y dispositivos
- WCAG 2.2 AA (`docs/design.md` §1, principio 4; criterio de SPEC-09): foco visible, teclado completo, contraste en temas claro y oscuro, `prefers-reduced-motion`, `TrafficStatePill` con ícono + texto (no sólo color).
- Sin desborde horizontal en `360×800` y `1280×800`.
- Navegadores: los que use la audiencia real (como mínimo Chromium y Firefox de escritorio); declarar el supuesto.

### 5.7 Performance (perfil `demo-cpu`)
- RAM pico y tiempo de un clip de duración máxima medidos en el ensayo (`m7i-flex.large`, 8 GB) con margen frente a los límites de Compose.
- Replay sirve H.264 pre-analizado sin saturar CPU; el worker procesa un clip a la vez.
- Primera carga de `/monitor` razonable en una conexión de aula; el HUD no bloquea el hilo principal.

### 5.8 Operación de la demo
- `preflight` aprobado antes de crear recursos; cuenta en plan Free; sin Organizations ni Identity Center.
- Certificado emitido en el ensayo (sslip.io + Caddy, ZeroSSL de respaldo) y persistido en volumen.
- Encendido y apagado manual por presentación; saldo de créditos revisado en consola (sin Cost Explorer).
- Acceso administrativo sólo por Session Manager.
- Cierre: `teardown` + `verify-teardown` sin remanentes, usuario IAM revocado, cuenta cerrada, evidencia no sensible adjunta.
- Rollback de modelo = cambiar `VAAET_MODEL_REVISION`; rollback de app = digest anterior.

### 5.9 No aplica (declarar N/A)
Pagos, email transaccional (SPF/DKIM/DMARC), SEO, sitemap, Search Console, Open Graph, consentimiento de trackers, analytics de producto, backups/RPO de largo plazo. Si la demo se vuelve permanente (fuera de alcance hoy), estos puntos se reevalúan.

## 6. Informe

Usá exactamente esta estructura (en español rioplatense formal). Guardalo donde indique la persona (p. ej. comentario del ticket del ensayo); no lo versiones si contiene datos sensibles.

```markdown
# Informe de preparación — VAAET @ <tag|commit> — <AAAA-MM-DD>
Gate: <ensayo T54 | presentación | release vX.Y.Z | cierre SPEC-xx | revisión periódica>
Entorno: <dev Compose | demo AWS>   Auditor: <nombre/agente>
Veredicto: GO | GO con riesgos aceptados | NO GO
Resumen: P0 n · P1 n · P2 n · P3 n
Verificaciones no ejecutadas (needs-human): <lista con procedimiento>

## Hallazgo SEC-001 — <título corto>   [P0]
- Control: <regla o RN-xx/ADR que se incumple>
- Estado actual: <qué pasa hoy>
- Evidencia: <comando, archivo:línea o captura reproducible; sin secretos>
- Riesgo: <consecuencia concreta>
- Remediación: <qué hacer; si es un secreto: revocar y rotar>
- Dueño / fecha: <persona> · <AAAA-MM-DD>
- Retest: <cómo se verifica> + <gate de CI que evita la regresión, si es automatizable>

## Madurez por dominio (opcional)
| Dominio | Madurez 0–4 | Nota |

## N/A declarados
| Dominio | Motivo |
```

Prefijos de ID: `SEC` seguridad, `INT` integridad/RN, `LIC` licencia, `PRV` privacidad, `FLW` flujos, `A11Y`, `PERF`, `OPS`.

Nada se cierra sin retest; un P0 no se cierra sin gate de regresión cuando es automatizable.

## 7. Antipatrones

"Funciona en mi máquina" · auditar sin tag fijo · reportar como verificado algo que no corrió · cerrar un secreto filtrado sin rotarlo · deshabilitar el botón como única defensa contra el doble envío · revelar la predicción del MLP antes de la validación humana · `Accident` sugerido por defecto en la UI · checklist AGPL con "lo completo después" · 404 con status 200 · errores con trazas · logs con video o payloads · teardown sin barrido · inflar el informe con controles genéricos que no aplican · todos los hallazgos con la misma prioridad.
