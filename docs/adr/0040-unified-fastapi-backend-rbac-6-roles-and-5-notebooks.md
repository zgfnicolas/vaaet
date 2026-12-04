# ADR-0040 — Backend único modular en FastAPI, RBAC de 6 roles y laboratorio de 5 notebooks pedagógicos

- Estado: aceptada
- Fecha: 2026-12-04
- Decisor: Facundo Nicolás González
- Complementa: ADR-0021, ADR-0028 y ADR-0037

## Contexto

Tras aprobar la frontera de `vaaet-app` (`ADR-0037`), surgieron tres decisiones estructurales con alto costo de reversión sobre la organización de servicios, permisos y laboratorio ML:

1. Repartir la lógica de negocio entre Next.js API Routes (TypeScript) y FastAPI (Python) obligaría a duplicar autenticación, reglas de autorización, acceso a `vaaet-persistence`, validación de contratos y suites de pruebas.
2. Un esquema de sólo 4 roles mezclaba administración global con operación diaria, y agrupaba responsabilidades distintas de ingeniería de datos (pipelines Medallón, cuarentena, ROLAP) con ingeniería de IA/ML (calibración, deriva y **Corte de reentrenamiento**).
3. El notebook actual de entrenamiento (`train_traffic_state_classifier.ipynb`, 44 celdas) combina en un mismo archivo el *bootstrap* semilla de única vez (`SEED_BOOTSTRAP` sobre CSV crudo) con el reentrenamiento recurrente supervisado por humanos (`HITL_RETRAINING` sobre base de datos), generando complejidad innecesaria y dificultando su lectura e interpretación.

## Opciones consideradas

1. **Next.js exclusivamente como Frontend/BFF liviano + Backend único modular en FastAPI, RBAC granular de 6 roles, `VideoSourcePort` con 3 conectores y laboratorio de 5 notebooks pedagógicos ultradelgados (< 15–20 celdas)** *(elegida)*.
2. Arquitectura híbrida con backend de negocio en Next.js + microservicio de inferencia en FastAPI, manteniendo 4 roles y 4 notebooks con doble modo en entrenamiento.
3. Unificar toda la interfaz y laboratorio dentro de notebooks sin aplicación web separada (descartada por los requisitos de monitoreo, alertas, HITL y analítica).

## Decisión

- **Backend único en FastAPI + Frontend Next.js**: Next.js cubre únicamente interfaz de usuario, enrutado SSR, visualizaciones interactivas (ECharts/Vega-Lite), `<canvas>` HUD y manejo liviano de sesión HTTP-only. Toda la lógica de negocio, autenticación, RBAC, streaming SSE, **Bandeja HITL**, alertas, capa semántica ROLAP y ejecución de `vaaet-core` vive en un único servicio modular FastAPI (`/api/v1`, errores RFC 9457) organizado por dominios (`auth`, `streams`, `hitl`, `alerts`, `analytics`, `ml_ops`).
- **RBAC granular de 6 perfiles**: se definen `super_admin`, `admin`, `operator`, `hitl_reviewer`, `data_engineer` y `ml_engineer`, cada uno mapeado a vistas, endpoints y roles PostgreSQL de mínimo privilegio.
- **Gestor uniforme de fuentes de video (`VideoSourcePort`)**: la Web App expone a `super_admin`/`admin` una interfaz general que opera tres adaptadores intercambiables sin scraping de YouTube en la nube: (1) Replay de clips autorizados 24/7, (2) Carga manual de clips acotados para Worker asíncrono y (3) Conexión RTSP/HLS autenticada segmentada en ventanas cerradas de 60 s.
- **Separación del laboratorio en 5 notebooks pedagógicos delgados** (ejecutables por igual en Google Colab Web y en VS Code con la extensión oficial `Google.colab`):
  1. `collect_traffic_telemetry.ipynb` (recolección de video → telemetría cruda);
  2. `train_seed_bootstrap.ipynb` (entrenamiento semilla de única vez sobre CSV crudo + *weak supervision* → modelo `pilot`);
  3. `retrain_hitl_classifier.ipynb` (notebook principal recurrente: consume el **Corte de reentrenamiento** ya validado por humanos en la Web App, sin pedir feedback interactivo, aplica **Memoria proxy decreciente** por clase y muestra EDA + tablero ejecutivo de OKRs/KPIs + semáforo de gates);
  4. `analyze_traffic_video.ipynb` (inferencia batch de laboratorio);
  5. `evaluate_models_and_eda.ipynb` (tribunal independiente *read-only* `RN-08` para comparación emparejada $1..N$ con *storytelling* comparativo y verificación de Paradoja de Simpson).
- **Estándar obligatorio de notebooks**: cada notebook se mantiene por debajo de ~15–20 celdas, delegando toda la lógica dura a `vaaet-ml/src/` y documentando cada celda en lenguaje coloquial claro junto con una guía explícita de interpretación de cada gráfico, variable, OKR y KPI.

## Motivos

- Elimina la duplicación entre TypeScript y Python manteniendo alta cohesión y bajo acoplamiento.
- Aísla claramente las responsabilidades de `hitl_reviewer` (en la Web App), `data_engineer` (calidad/Medallón/ROLAP) y `ml_engineer` (rendimiento, deriva y reentrenamiento controlado).
- Reduce la fricción cognitiva de los notebooks al separar el flujo excepcional de *bootstrap* del flujo operativo recurrente HITL.

## Consecuencias

- (+) Un solo contrato OpenAPI/RFC 9457, una sola capa de autenticación y reutilización directa de `vaaet-core` y `vaaet-persistence[analytics]`.
- (+) Notebooks más legibles, auditables y portables entre Colab Web y VS Code.
- (−) Exige actualizar las pruebas de estructura del repositorio (`test_repository_structure.py`) y `AGENTS.md` en la Fase 0 cuando se materialice el quinto notebook (`train_seed_bootstrap.ipynb` + `retrain_hitl_classifier.ipynb`).
