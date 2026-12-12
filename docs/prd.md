# PRD — VAAET (Video Advanced Analysis of Traffic)

Versión del laboratorio: `vaaet-core==0.2.2` · `vaaet-persistence==0.3.3` · `vaaet-ml==4.9.3`

Estado: **Normativo y vigente** · Última actualización: 2026-12-12 · Responsable: Facundo Nicolás González

---

## 1. Visión

Convertir grabaciones de tránsito vehicular en telemetría reproducible por minuto, estados conservadores de circulación y evidencia auditable por una persona para apoyar el análisis vial sin automatizar decisiones críticas.

## 2. Problema

El análisis manual de videos de tránsito (caso de estudio: Puente General Manuel Belgrano) es lento, subjetivo y difícil de reproducir entre sesiones. Por otro lado, clasificar incidentes de forma automática o mezclar experimentos sin control de versiones genera falsos positivos, deriva silenciosa de datos y falta de trazabilidad sobre qué modelo produjo cada resultado.

## 3. Público objetivo

- **Analista de laboratorio**: ejecuta recolección o inferencia batch en Google Colab sobre clips MP4 autorizados para obtener video anotado, telemetría y alertas de posible incidente.
- **Investigador ML**: entrena modelos semilla o reentrena con validación humana, audita drift y compara Champion vs. Challenger sobre holdouts congelados.
- **Revisor HITL**: valida o corrige predicciones del modelo mediante un paquete sellado, siendo la única autoridad para confirmar `Accident`.
- **Administrador PostgreSQL**: aplica migraciones Alembic y provisiona roles de mínimo privilegio fuera de los notebooks.

Detalle completo de capacidades y restricciones en [roles y permisos](roles.md).

## 4. Propuesta de valor

- **Pipeline reproducible**: transforma video MP4 en 19 features contractuales (`FEATURE_COLS`) con paridad exacta entre entrenamiento y serving.
- **Conservadurismo operacional**: el MLP aprende únicamente `Normal`, `Reduced` y `Congested`; cualquier posible incidente requiere confirmación humana (`Accident` nunca es automático).
- **Portabilidad y separación de responsabilidades**: core de percepción/inferencia sin dependencias de infraestructura (`vaaet-core`), persistencia PostgreSQL compartida (`vaaet-persistence`) y laboratorio batch (`vaaet-ml`).
- **Trazabilidad completa**: bundles validados *manifest-first*, *input locks*, comprobantes transaccionales y validación humana *append-only*.

## 5. Alcance

### Incluido en la etapa actual (laboratorio batch)

- Detección YOLO 11 (`car`, `truck`, `bus`, `motorcycle`, `bicycle`), tracking SORT, velocidad *physics-first* y estado estacionario conservador sobre clips MP4 finitos.
- Plan opcional `VideoViewPlan` para segmentos multi-vista offline calibrados localmente, con reinicio de estado y descarte de minutos mixtos.
- Telemetría v3 por minutos completos (descartando tramo final parcial), video anotado con HUD público o técnico y métricas de ejecución.
- Ingeniería de 19 features, MLP de tres salidas, política temporal de estados y bundle v3 validado por checksums antes de deserializar.
- **Cuatro notebooks** ejecutables en Google Colab: recolección, entrenamiento (`SEED_BOOTSTRAP` y `HITL_RETRAINING`), inferencia y evaluación Champion--Challenger *read-only*.
- Persistencia PostgreSQL opcional (`vaaet_raw`, `vaaet_ml`, `vaaet_feedback`, `vaaet_ops`), exportación/recuperación de sesiones HITL y registro de bundles con DVC.

### Quedan fuera de la etapa actual

Los puntos marcados como *planificado* están aprobados por ADR y se implementan en las specs indicadas ([roadmap](roadmap.md)); el resto queda fuera de alcance.

- API HTTP, Web App y frontend: *planificado* en `SPEC-06`..`SPEC-10` ([ADR-0037](adr/0037-web-app-boundary-video-source-port-and-canvas-hud.md), [ADR-0040](adr/0040-unified-fastapi-backend-rbac-6-roles-and-5-notebooks.md), [ADR-0049](adr/0049-django-ninja-react-spa-and-django-sessions.md)); `vaaet-app/` permanece reservado hasta entonces.
- Worker de jobs con cola persistida en PostgreSQL y concurrencia 1: *planificado* en `SPEC-07` ([ADR-0044](adr/0044-internal-layered-modular-architecture.md)). Cualquier otra cola o worker queda fuera de alcance.
- Serving web en producción (requiere alcance aprobado, contrato HTTP y cumplimiento de la vía AGPL-3.0 o licencia Ultralytics Enterprise).
- Procesamiento en streaming continuo cuadro a cuadro o multi-cámara simultánea. La ingesta RTSP/HLS autorizada, con segmentos de 60 s que FFmpeg graba como proceso hijo y el worker procesa en orden ([ADR-0060](adr/0060-capture-lifecycles-and-review-state-for-vaaet-app.md) §1), con credenciales cifradas y red filtrada ([ADR-0056](adr/0056-camera-credentials-and-network-policy-for-rtsp-hls.md)), está *planificada* en `SPEC-07` (ADR-0040, ADR-0044).
- Detección automática de cambios de cámara/zoom, lectura de patentes o reconocimiento facial.
- Predicción de tráfico futuro y envío automático de alertas a servicios de emergencia.

## 6. Historias de usuario

| ID | Como... | Quiero... | Para... | Prioridad |
|---|---|---|---|---|
| HU-01 | operador | ejecutar recolección o inferencia sobre un video MP4 | obtener telemetría v3 por minuto y video anotado | Alta |
| HU-02 | operador | clasificar minutos completos con un bundle validado | conocer el estado estable (`Normal`, `Reduced`, `Congested`) y posibles alertas | Alta |
| HU-03 | operador | declarar un `VideoViewPlan` calibrado en un clip offline | analizar tramos con distinta vista/zoom sin mezclar geometrías | Media |
| HU-04 | investigador ML | entrenar un modelo semilla o reentrenar con feedback HITL | generar un bundle v3 reproducible con *input lock* | Alta |
| HU-05 | investigador ML | comparar Champion y Challenger en el notebook de evaluación | decidir una promoción humana sobre un holdout congelado | Alta |
| HU-06 | revisor HITL | revisar predicciones exportadas y registrar validaciones | generar ground truth auditable y confirmar si hubo `Accident` | Alta |
| HU-07 | operador / investigador | habilitar persistencia PostgreSQL por perfil | guardar corridas, telemetría y validaciones de forma idempotente | Media |
| HU-08 | cada rol de `vaaet-app` | recibir en el chat de mi equipo sólo las alertas del **Catálogo de alertas** que me tocan | actuar a tiempo sin abrir la web ni recibir ruido | Media |

### Criterios de aceptación

**HU-01 — Procesamiento de video y procedencia temporal**
- Dado un clip MP4 en un workflow de visión en Colab, cuando falta GPU asignada, entonces el *preflight* falla antes de ejecutar la etapa costosa sin hacer fallback silencioso a CPU.
- Dado un archivo nombrado `bridge_YYYY-MM-DD_HH-MM-SS_to_HH-MM-SS.mp4`, cuando se procesa, entonces se extrae la ventana temporal exacta; si el nombre es libre, se usa la hora de procesamiento con advertencia de trazabilidad menor.
- Dado un clip con un minuto final incompleto, cuando cierra la ventana, entonces sólo se emiten filas por minutos completos.

**HU-02 — Clasificación conservadora**
- Dado un bundle v3, cuando se intenta cargar para inferencia, entonces se validan manifiesto y checksums antes de deserializar `.keras` o `.joblib`.
- Dado un minuto clasificado automáticamente, cuando el modelo o la regla detectan un posible incidente, entonces el estado público emitido sigue siendo `Congested` y la marca de revisión señala posible incidente sin publicar `Accident`.

**HU-03 — Segmentos multi-vista calibrados**
- Dado un `VideoViewPlan` válido, cuando ocurre una transición de segmento o un hueco superior a 90 s, entonces se reinicia `continuity_id` y estado temporal y se descarta cualquier minuto mixto.

**HU-04 — Entrenamiento reproducible**
- Dado un entrenamiento `SEED_BOOTSTRAP` o `HITL_RETRAINING`, cuando finaliza, entonces genera el bundle de 4 archivos (`traffic_classifier.keras`, `feature_scaler.joblib`, `label_mapping.joblib`, `model-manifest.json`), *training input lock* y `model_revision` SHA-256 sin tocar el holdout humano congelado.

**HU-05 — Evaluación read-only**
- Dado el notebook de evaluación Champion--Challenger, cuando se ejecuta, entonces calcula métricas emparejadas y drift sin crear un `pipeline_run`, escribir en PostgreSQL ni promover automáticamente ningún modelo.

**HU-06 — Revisión humana HITL**
- Dado un paquete de revisión sellado, cuando una persona valida predicciones, entonces sólo se acepta `Accident` (`3`) si incluye nota no vacía y confirmación explícita de revisión del contexto temporal.
- Dado un intento de reentrenamiento supervisado, cuando existen auditorías de validación pendientes o conflictivas, entonces el sistema bloquea su consumo hasta verificar comprobantes y cadena terminal única.

**HU-07 — Persistencia PostgreSQL opcional**
- Dado un fallo de conexión o ausencia de credenciales PostgreSQL, cuando corre adquisición o inferencia, entonces el workflow preserva los outputs locales (CSV/video) e informa explícitamente que no hubo persistencia.

**HU-08 — Alertas por audiencia** *(planificado, `SPEC-06`/`SPEC-07`, ADR-0054, ADR-0055)*
- Dado un **Candidato de incidente**, cuando se dispara su regla, entonces los destinos de `operator` (`operacion`) y de `hitl_reviewer` (`revision`) reciben «posible incidente, requiere validación humana», sin la palabra «accidente», sin imágenes y con enlace a la web (`RN-05`).
- Dado un `hitl_reviewer` que confirma `Accident`, cuando se guarda la validación, entonces el destino de `operator` y `admin` (`operacion`) recibe la alerta `accident_confirmed` sin el pseudónimo de quien revisó.
- Dado un `super_admin` que carga la URL de un canal de Telegram en la pestaña «Destinos», cuando guarda, entonces la web le pide confirmar su contraseña si pasaron más de 5 minutos, muestra sólo proveedor, nombre y el id del bot con el `chat_id`, y ninguna respuesta posterior devuelve la URL; un `admin` puede elegir ese destino en una regla pero no verlo ni editarlo.
- Dada una misma condición repetida dentro del *cooldown*, cuando el ciclo la vuelve a evaluar, entonces no se emite otro evento ni otro mensaje.

## 7. Requisitos no funcionales

| ID | Categoría | Requisito |
|---|---|---|
| RNF-01 | Portabilidad | Python 3.12–3.13 ([ADR-0050](adr/0050-python-3-12-baseline-for-the-monorepo.md); hasta `T62`, el código y CI todavía admiten 3.10–3.13); `vaaet-core` no importa `vaaet_ml`, PostgreSQL, DVC, Colab ni Drive; `vaaet-persistence` sólo depende del core base. |
| RNF-02 | Precisión numérica | Las medidas continuas, features y probabilidades preservan `float64` (`DOUBLE PRECISION` en PostgreSQL) sin redondeo silencioso en registros nuevos. |
| RNF-03 | Fiabilidad y orden | La visión ejecuta un pipeline Pipe-and-Filter síncrono y ordenado; ante error de decodificación termina de forma segura conservando resultados ya materializados. |
| RNF-04 | Seguridad y secretos | Credenciales en Colab Secrets o `.env` local (nunca `getpass` ni en Git); TLS `verify-full` recomendado; `pipeline_runs` redacta categorías de error sin DSN ni contraseñas. |
| RNF-05 | Mínimo privilegio | Cada workflow usa su propio rol DB; Alembic corre únicamente desde la identidad administrativa fuera de notebooks. |
| RNF-06 | Trazabilidad | Cero binarios `.pt`, `.keras` o `.joblib` en Git; bundles versionados en unidad atómica por DVC (`vaaet-registry`) y comprobantes transaccionales en DB. |
| RNF-07 | Licenciamiento | Repositorio bajo `AGPL-3.0-only`; cualquier demo o serving futuro con YOLO sigue la vía pública AGPL o licencia Ultralytics Enterprise verificada fuera de Git. |

## 8. Métricas de éxito y límites actuales

Los objetivos numéricos dependen de contar con *ground truth* real y un *holdout* humano representativo; **no representan métricas ya demostradas en producción**.

| Métrica | Objetivo / Invariante | Estado |
|---|---|---|
| Estados `Accident` automáticos | `0` (invariante estricta) | Vigente y verificado por contrato y DB |
| F1-macro del clasificador | `>= 0.88` sobre holdout humano apto | Gate de promoción pendiente de holdout productivo |
| F1 de detección vehicular | `0.97` | Objetivo pendiente de benchmark etiquetado |
| MAE de velocidad | `< 5 km/h` | Objetivo pendiente de ground truth (radar/GPS) |

Detalle de medición y limitaciones conocidas en [KPIs](ml/kpis.md) y [sesgos y limitaciones](ml/bias-and-limitations.md).

## 9. Supuestos, riesgos y preguntas abiertas

- **Runtime GPU en Colab**: Colab Free/Pro no garantiza tipo de acelerador ni duración de sesión; los clips largos deben segmentarse para materializar outputs parciales.
- **Datos históricos iniciales**: los ~2.068 registros históricos sirven sólo para *bootstrap* piloto y no acreditan calidad de producción.
- **Reglas del dominio y arquitectura**: ver [reglas de negocio](business-rules.md), [arquitectura de software](sad.md) y [modelo de datos](data-model.md).
- **Evolución de `vaaet-app/`**: el stack y el contrato HTTP (`/api/v1`, OpenAPI) están decididos ([ADR-0049](adr/0049-django-ninja-react-spa-and-django-sessions.md), [ADR-0051](adr/0051-accounts-http-surface-sessions-and-media-for-vaaet-app.md)); el código se habilita desde `T20` y `T30`. Sigue abierto el financiamiento de infraestructura más allá de la demo temporal.
