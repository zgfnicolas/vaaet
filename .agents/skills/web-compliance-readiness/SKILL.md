---
name: web-compliance-readiness
description: Preparar y auditar como release gate el cumplimiento legal, de licencias y de privacidad de la demo pública de VAAET (vaaet-app/web + API en AWS temporal, AGPL-3.0-only) — checklist AGPL de ADR-0022 y verificador T40 (enlace al tag fuente, licencia y atribución Ultralytics visibles antes de subir un video, inventario de activos con procedencia), licencias de terceros, Ley 25.326 (Argentina) sobre cuentas, sesiones con ip/user_agent, auditoría, notas HITL y videos de vía pública (sin material SISE público, sin lectura de patentes ni rostros), retención y borrado con el teardown, inventario de hosts de terceros y CSP sin trackers, claims de rendimiento del modelo respaldados por métricas certificadas, transparencia de IA (estimado vs observado, Accident sólo humano), indexación y evidencia no sensible. Indica qué no aplica (banner de cookies, Consent Mode, GPC, analytics, pixels, pagos, botón de baja, DMCA/DSA, AI Act art. 50) y sus disparadores. No es asesoramiento legal: marca con ⚖️ lo que requiere revisión jurídica. Usala siempre que se prepare o revise un release o la demo, se agregue un SDK, script o host externo, se toquen datos personales, retención, uploads, textos legales o /compliance, o se prepare T40, T51, SPEC-11 o SPEC-13, aunque no se diga "compliance".
---

# Cumplimiento de la demo pública de VAAET

Guía operativa para agentes, derivada de SKL-WEB-COMPLIANCE-001 v2.0 y adaptada al repo. **No es asesoramiento legal**: todo lo marcado ⚖️ se lista como pregunta concreta para quien corresponda (cátedra, institución o asesor). No reemplaza a [ADR-0022](../../../docs/adr/0022-agpl-public-demo-path.md), el [checklist AGPL](../../../docs/governance/agpl-demo-release-checklist.md), [`third-party-licenses.md`](../../../docs/governance/third-party-licenses.md), el [runbook AWS temporal](../../../docs/operations/aws-temporary-demo-runbook.md), [ADR-0043](../../../docs/adr/0043-aws-demo-provisioning-with-cli-sdk-and-free-plan.md), [ADR-0046](../../../docs/adr/0046-stateful-opaque-sessions-and-permission-catalog.md) §3, [ADR-0049](../../../docs/adr/0049-django-ninja-react-spa-and-django-sessions.md) ni a `RN-14`: ante conflicto, mandan ellos.

Regla rectora: **lo que construimos = lo que publicamos = lo que la interfaz dice = lo que hacemos con los datos.** Una diferencia material bloquea la demo.

Prioridades: licencias (AGPL/Ultralytics) → privacidad → veracidad de lo que se afirma → transparencia del modelo → accesibilidad → indexación.

Skills hermanas: `aws-demo-cloudformation-boto3` (deploy y teardown), `cicd-github-actions` (imágenes por digest, gates), `semantic-html-seo-a11y` (indexación y accesibilidad), `auth-django-sessions-bff-python-ts` (cookies y datos de sesión), `react-interface-engineering` (aviso AGPL en la UI), `production-readiness-audit`.

## 0. Contexto fijo (no lo re-derives)

| Variable | Valor en VAAET |
|---|---|
| Titular / jurisdicción | Proyecto académico en Argentina (cátedra LSI) ⚖️ confirmar responsable legal de la demo |
| Usuarios | Cuentas creadas por `super_admin` para la cátedra y operadores de la demo; sin registro abierto |
| Modelo | Sin cobro, sin marketplace, sin publicidad |
| Menores | No previstos |
| Datos | Cuentas (usuario/email, hash Argon2id), sesiones (`ip`, `user_agent`), auditoría, notas HITL, telemetría por minuto, videos de vía pública |
| Tracking | **Ninguno**: sin analytics, pixels, session replay ni A/B |
| IA | Detector YOLO + MLP de estados de tránsito; sin chatbot ni contenido generado |
| Uploads | Clips de video subidos por `admin`/`super_admin` (≤ 200 MB, ≤ 120 s), no contenido de público general |
| Despliegue | EC2 temporal (≤ 7 días), imágenes públicas en GHCR, todo se destruye con el stack |
| Licencia | `AGPL-3.0-only` para todo el código servido; Ultralytics YOLO por la vía pública (`RN-14`) |

## 1. Reglas duras

- **Gate AGPL** (ADR-0022, `T40`): sin checklist completo, sin filas `Pendiente` en el inventario de activos y sin tag público inmutable, no hay deploy. `deploy` de `T51` lo verifica.
- La interfaz muestra el **enlace al código del tag**, la **licencia `AGPL-3.0-only`** y la **atribución a Ultralytics** en `/login`, `/compliance` y el pie, **antes** de que un usuario suba un video (checklist §4).
- Ningún material de cámaras **SISE** ni dato HITL real como muestra pública (Ley 25.326, ADR-0037); videos de demo **sintéticos, redaccionados o con permiso** registrado en el inventario; los clips subidos en ejecución son una clase aprobada con declaración de derechos, sin redistribución y borrados con el teardown (ADR-0057 §2).
- **Sin terceros en el navegador**: cero scripts, fuentes o pixels de otros orígenes. Las fuentes Geist se autoalojan en el build de la SPA y se sirven desde el propio origen. Un host externo nuevo es un cambio de cumplimiento (§3).
- Datos personales con finalidad, retención y borrado definidos (§4); `ip` y `user_agent` de las sesiones se borran con la sesión: al cerrar sesión, al revocarla o en la primera purga posterior a su vencimiento (el login purga como máximo una vez por hora, ADR-0049 §4); todo se destruye con el stack de la demo.
- Logs y evidencia **sin** secretos, DSN, tokens, cookies, contenido de video ni identificador de cuenta AWS (runbook).
- Toda afirmación cuantitativa sobre el modelo (README, `/ml`, presentaciones) sale de métricas certificadas y reproducibles (§5).
- Rutas privadas protegidas por sesión, no por `robots.txt` (`semantic-html-seo-a11y` §6).

## 2. Licencias y procedencia

| Control | Dónde vive | Verificación |
|---|---|---|
| Checklist de la demo | [`agpl-demo-release-checklist.md`](../../../docs/governance/agpl-demo-release-checklist.md) | Completado por demo, sin pendientes |
| Licencias de dependencias | [`third-party-licenses.md`](../../../docs/governance/third-party-licenses.md) | Toda dependencia nueva (Python o JS) registrada y compatible con AGPL-3.0 antes de agregarla |
| Inventario de activos (YOLO, bundle, videos) | Tabla §3 del checklist | Versión/checksum, procedencia, licencia, redistribuible |
| Imágenes publicadas | GHCR público, etiquetas OCI `source` y `licenses` (`T53`) | Digest registrado; sin pesos YOLO dentro |
| Atribución visible | `AppShell`, `/login`, `/compliance`, `GET /api/v1/meta/compliance` | Test E2E de presencia |

- Pesos YOLO: términos upstream verificados antes de publicar; se descargan en runtime.
- Si alguna vez se usa licencia Ultralytics Enterprise, la evidencia vive **fuera de Git** (`AGENTS.md`).

## 3. Hosts de terceros y CSP

En VAAET el inventario de "vendors" es chico y conviene mantenerlo explícito:

| Tercero | Quién lo usa | Datos | Navegador |
|---|---|---|---|
| GitHub (GHCR) | Instancia, al descargar imágenes | Ninguno personal | No |
| AWS (EC2, SSM, CloudFormation) | Infraestructura de la demo | Todo lo de la demo, en la cuenta propia | No |
| Cloudflare R2 / S3 (registro de modelos) | `model-init` | Ninguno personal | No |
| Ultralytics / origen de pesos YOLO | Descarga en runtime | Ninguno personal | No |
| Let's Encrypt u otra CA (Caddy) | Emisión del certificado | Nombre de host | No |
| Destinos de webhooks de alertas | worker (`T23`, ADR-0051 §6; hosts permitidos, ADR-0054 §5; URL cargada por `super_admin` y cifrada, ADR-0055) | Payload de alerta (sin video) | No |
| Cámaras RTSP/HLS autorizadas | worker (`T26`; deshabilitado en la demo AWS, ADR-0057; credenciales cifradas y red validada, ADR-0056) | Sólo las credenciales de la cámara; se recibe video. El alta exige declarar la autorización de uso | No |

- **Propuesta**: llevar esta tabla a un archivo versionado (por ejemplo `docs/governance/third-party-services.md`) y validarla en CI. Crear una carpeta `compliance/` con YAML y scripts es más de lo que la demo necesita; proponelo sólo si aparecen trackers o más servicios.
- **CSP** (la fija `SPEC-11` en Caddy, ADR-0049 §8): `default-src 'self'`; `script-src 'self'` con hash para el script del tema (la SPA es estática: no hay nonce por request); `connect-src 'self'` (SSE y API same-origin); `img-src 'self' data:`; `media-src 'self'`; `frame-ancestors 'none'`. Sin hosts externos. Si un PR necesita uno, primero se agrega a la tabla y se justifica.
- Test E2E: recorrer `/login`, `/compliance` y una pantalla autenticada y verificar que **ninguna request sale de origen propio**.

```ts
// e2e/third-party.spec.ts — forma orientativa
test("el navegador no contacta orígenes de terceros", async ({ page, baseURL }) => {
  const external: string[] = [];
  page.on("request", (r) => { if (new URL(r.url()).origin !== new URL(baseURL!).origin) external.push(r.url()); });
  for (const path of ["/login", "/compliance"]) await page.goto(path);
  await loginAs(page, "operator");
  await page.goto("/monitor");
  expect(external).toEqual([]);
});
```

## 4. Privacidad (Ley 25.326) ⚖️

| Dato | Finalidad | Retención | Borrado |
|---|---|---|---|
| Cuenta (email, rol, hash, Pseudónimo de revisión) | Acceso, RBAC y trazabilidad HITL | Mientras dure la demo; las cuentas se desactivan, no se borran, para que cada validación siga resolviendo (ADR-0051 §1) | Desactivación por `super_admin`; todo se destruye con el stack |
| Sesiones de Django (`ip`, `user_agent`, tiempos) | Que el usuario reconozca sus sesiones; auditoría | Se borran con la sesión o, como máximo, en la siguiente purga; en la demo, nunca más de 7 días (ADR-0051 §4) | Borrado de la fila y purga desde el login (ADR-0049 §4) |
| Registro de la Consola `/ops/` (`LogEntry`) y comprobantes HITL | Trazabilidad de cambios de cuentas y de validaciones | La de la demo | Con el stack; no hay tabla de auditoría de acciones propia (ADR-0051 §7) |
| Notas y etiquetas HITL | Ground truth y reentrenamiento | Según el protocolo de anotación | Nunca públicas; no se suben a la demo datos HITL reales |
| Videos y clips | Análisis | La de la demo | Con el stack; sin snapshots ni copias (runbook) |
| Telemetría por minuto | Estados y tableros | La de la demo | Con el stack |

- Videos de vía pública pueden mostrar personas y patentes aunque VAAET **no** las lea (`docs/prd.md` excluye lectura de patentes y reconocimiento facial): por eso sólo clips sintéticos, redaccionados, con permiso o subidos con declaración de derechos (ADR-0057) en la demo, y miniaturas HITL sólo con sesión.
- **Criterios** (técnicos, no un dictamen legal; los normativos están en `docs/design.md` §9 y ADR-0051):
  - **Aviso de privacidad breve en `/login`** (`design.md` §9), enlazado desde `/compliance`: responsable, finalidad (acceso y auditoría), datos (usuario, IP y navegador de la sesión), retención, cómo pedir acceso, rectificación o supresión, y contacto. Criterio de aceptación de `T31` (#88).
  - **Minimizar datos** para que las preguntas abiertas casi no apliquen: sólo cuentas de la cátedra y operadores de la demo, y clips sin personas ni patentes identificables.
  - **Clips de la demo** (criterio a volcar en el inventario del checklist AGPL y en el runbook al preparar `T51`), en este orden de preferencia: (1) grabados por el proyecto a distancia, sin primeros planos de personas ni patentes legibles; (2) con licencia que permita redistribuirlos; (3) con rostros y patentes difuminados. Cada clip se registra en el inventario del checklist AGPL; nunca material SISE.
  - **Auditoría de acciones**: no hay tabla propia en la demo (ADR-0051 §7); alcanzan el `LogEntry` de `/ops/` y los comprobantes HITL. Una tabla con su retención se decide con el disparador «producción».
- **Preguntas ⚖️ pendientes**, a consultar con la cátedra o la institución antes de una demo con usuarios externos:
  1. ¿Las bases de la demo requieren inscripción ante la AAIP, dado su carácter académico y temporal?
  2. ¿Qué permiso documentado alcanza para un clip de vía pública grabado por el proyecto, si se usara uno con personas o patentes visibles?
- Derechos (acceso, rectificación, supresión): con pocas cuentas, el canal es el contacto del responsable y la acción del `super_admin`; documentarlo en el aviso. Plazos de referencia de la ley: acceso 10 días corridos, rectificación/supresión 5 días hábiles ⚖️.
- Incidente de seguridad: detener la demo, retirar el acceso público (runbook, cierre de §«Evidencia de cierre»), rotar credenciales, registrar evidencia no sensible y evaluar notificación ⚖️.
- Sin cookies no esenciales (criterio técnico ⚖️): las cookies de sesión y CSRF (`__Host-vaaet_session` y `__Host-vaaet_csrf`, ADR-0049) son estrictamente necesarias y el tema se guarda en `localStorage` como preferencia funcional. En este estado no hay banner de consentimiento; agregar cualquier tracker lo cambia (§8).

## 5. Veracidad y transparencia del modelo

- **Claims**: cifras como F1-macro, Kappa, ECE o "falsos por 100 h" se publican sólo si salen de la evaluación certificada sobre el holdout congelado (read-only, `RN-08`), con revisión del modelo (`model_revision`) y fecha. Sin "preciso al 99 %" sin respaldo.
- **Estimado vs observado**: la UI rotula lo estimado, pronosticado o simulado con texto e ícono (`design.md` §1, principio 3).
- **Accidente**: la interfaz nunca presenta un accidente como detectado automáticamente; `Accident` exige validación humana con nota y contexto (`RN-05`). "Candidato de incidente" es una señal, no un hecho.
- **Abstención** visible como tal, no escondida.
- **AI Act (UE)**: no aplica a una demo académica en Argentina sin usuarios en la UE. Si VAAET se ofreciera en la UE, la gestión de tránsito vial podría caer en la categoría de **alto riesgo** (anexo III, infraestructura crítica) ⚖️: es disparador de ADR, no tarea de esta skill. El art. 50 (chatbots, contenido sintético) no aplica.

## 6. Uploads

- Sólo `admin`/`super_admin` suben clips; límites de 200 MB y 120 s; tipo validado en la API; sin archivos arbitrarios.
- Antes del primer upload, los avisos AGPL están visibles (checklist §4).
- Procedencia del clip registrada en el inventario si se usa en la demo; ningún clip SISE.
- No hay UGC público: notice-and-takedown, DMCA y DSA no aplican (§8).

## 7. Release gate de la demo

| Gate | Tipo | Bloquea si |
|---|---|---|
| Checklist AGPL completo, inventario sin pendientes, tag público inmutable | Verificador `T40` + `deploy` de `T51` | Falta algo |
| Imágenes por digest desde el tag, con etiquetas OCI | CI `T53` | Digest no registrado o imagen de otro commit |
| Avisos AGPL/Ultralytics visibles en `/login`, `/compliance` y pie | E2E | Ausentes |
| Sin requests a terceros desde el navegador | E2E (§3) | Hay un origen externo |
| Rutas privadas con autenticación y `noindex` | E2E (`semantic-html-seo-a11y`) | Ruta privada accesible o indexable |
| Clips de demo sintéticos, redaccionados, con permiso o subidos con declaración de derechos (ADR-0057) | Humano | Procedencia desconocida o clip subido sin declaración |
| Aviso de privacidad en `/login` y `/compliance` | E2E | Ausente |
| Preguntas ⚖️ pendientes de §4 respondidas | Responsable de la demo | Sin respuesta y con usuarios externos |
| Runbook con responsable y hora límite de teardown | Humano | Sin responsable |
| Evidencia de cierre no sensible | Humano + `verify-teardown` | Recursos remanentes |

Disparadores de revisión: dependencia o script nuevo en la web · host externo nuevo · nuevo tipo de dato personal · registro abierto de usuarios · demo más larga que 7 días o permanente · usuarios fuera de Argentina · uploads de terceros · cualquier afirmación pública nueva sobre el modelo.

## 8. Lo que no aplica hoy (criterio técnico ⚖️, a confirmar)

| Tema genérico | Por qué no | Disparador |
|---|---|---|
| Banner de cookies, Consent Mode v2, GPC, registro de consentimientos | Sin trackers ni cookies no esenciales | Agregar analytics, replay, pixels o terceros en el navegador |
| Taxonomía de eventos, UTMs, GA4 | Sin analytics | Ídem (y requiere aprobación de dependencia) |
| Terms con clickwrap y aceptación versionada | Cuentas internas creadas por `super_admin` ⚖️ | Registro abierto o usuarios externos con cuenta propia |
| Ley 24.240 (botón de arrepentimiento y de baja), precios, suscripciones | Sin contratación ni cobro | Cobro |
| FTC, endorsements, reviews | Sin marketing ni reseñas | — |
| AI Act art. 50 | Sin chatbot ni contenido sintético | Generación de contenido o asistente conversacional |
| DMCA, DSA, notice-and-takedown | Sin UGC público | Uploads de público general |
| App Store / Play, privacy manifests | Sin apps móviles | — |
| Search Console, sitemap | Nada indexable | Indexar `/compliance` |

## 9. Antipatrones

Desplegar con filas `Pendiente` en el inventario · AGPL sólo en el README · aviso AGPL después del upload · videos SISE o datos HITL reales en la demo · fuentes o scripts desde CDNs de terceros · "agrego analytics rápido" sin revisión · logs con payloads, URLs firmadas o contenido de video · evidencia con ID de cuenta AWS · `ip`/`user_agent` sin purga · métricas del modelo sin revisión ni fecha · presentar "Candidato de incidente" como accidente · privacidad confiada a `robots.txt` · banner de cookies innecesario que entrena a aceptar · copiar políticas genéricas de otros sitios · tratar esta skill como asesoramiento legal.

## 10. Definition of Done de una demo

- Checklist AGPL y verificador `T40` aprobados; tag público inmutable; imágenes por digest.
- Avisos AGPL y de privacidad visibles antes del primer upload; `/compliance` consumiendo `GET /api/v1/meta/compliance`.
- Sin terceros en el navegador (E2E en verde); CSP sin hosts externos.
- Tabla de datos personales con retención y borrado; preguntas ⚖️ pendientes respondidas o demo sólo con usuarios internos.
- Claims del modelo trazables a la evaluación certificada.
- Runbook con responsable; teardown y `verify-teardown` ejecutados y evidencia no sensible registrada. Lo manual no ejecutado se reporta como pendiente.
