# VAAET — Análisis Vehicular y Estados de Tráfico

Contexto de visión artificial, aprendizaje automático y revisión humana para transformar video vehicular del Puente General Manuel Belgrano en telemetría por minuto, estados conservadores de circulación y evidencia auditable.

## Monitoreo y video

**Stream de monitoreo**:
Secuencia continua de cuadros de video de un tramo vial utilizada para observación visual y extracción progresiva de movimiento vehicular.
_Evitar_: Vivo crudo, feed en tiempo real, transmisión de inferencia

**Superposición visual (HUD)**:
Capa gráfica opcional que presenta detecciones vehiculares, métricas instantáneas y el último **Estado de circulación** sobre el **Stream de monitoreo** sin alterar la imagen original.
_Evitar_: Etiquetas del video, video quemado, labels en pantalla

**Ventana operativa**:
Intervalo cerrado y continuo de sesenta segundos de observación homogénea sobre el cual se consolida la telemetría y se emite un **Estado de circulación**.
_Evitar_: Frame clasificado, estado instantáneo, muestra suelta

## Detección vehicular

**Variante de referencia del detector**:
Única configuración de modelo de detección vehicular autorizada por defecto para producir la telemetría de cualquier **Ventana operativa**, de modo que las observaciones resulten comparables entre clips, entornos y revisiones.
_Evitar_: Modelo según duración, mejor modelo disponible, detector automático

**Perfil de ejecución**:
Forma de ejecutar el detector en un entorno de hardware determinado que modifica únicamente la velocidad y el consumo de recursos, nunca qué vehículos se detectan más allá de la tolerancia del **Control de equivalencia**.
_Evitar_: Modo rápido, versión liviana del modelo, configuración del entorno

**Control de equivalencia**:
Comparación obligatoria entre una ejecución de referencia y una ejecución candidata sobre los mismos clips aprobados que demuestra que una optimización no altera detecciones, telemetría ni **Estados de circulación** fuera de tolerancias declaradas.
_Evitar_: Prueba de velocidad, benchmark, validación a ojo

## Clasificación y supervisión humana (HITL)

**Estado de circulación**:
Condición macroscópica automática del flujo vehicular en una **Ventana operativa**, restringida exclusivamente a flujo normal, flujo reducido o congestión.
_Evitar_: Predicción de accidente, clase cruda

**Candidato de incidente**:
Señal preventiva emitida sobre una **Ventana operativa** en congestión cuando persisten anomalías cinemáticas compatibles con una obstrucción, pendiente de revisión por una persona.
_Evitar_: Posible accidente automático, alerta de choque

**Etiqueta validada**:
Juicio emitido por una persona revisora sobre una **Ventana operativa** que establece la verdad de referencia para auditoría y reentrenamiento supervisado.
_Evitar_: Etiqueta automática, ground truth del modelo, feedback suelto

**Accidente confirmado**:
**Etiqueta validada** exclusiva de una persona revisora que certifica un siniestro o bloqueo vial tras inspeccionar el contexto temporal previo y posterior con justificación escrita.
_Evitar_: Clase 3 del modelo, accidente detectado

**Triage prioritario**:
Modalidad de revisión humana que encola una **Ventana operativa** por baja certeza, abstención o **Candidato de incidente**, ocultando el juicio del modelo hasta que la persona registra su **Etiqueta validada**.
_Evitar_: Confirmación guiada, revisión sesgada, cola de errores

**Muestreo ciego**:
Selección aleatoria de **Ventanas operativas** rutinarias revisadas sin exposición previa a la salida automática para auditar errores silenciosos y sostener el conjunto reservado de prueba.
_Evitar_: Muestreo ad hoc, validación oportunista

## Ciclo de vida del modelo y fiabilidad

**Deriva de covariables**:
Desplazamiento estadístico entre la distribución de las variables observadas en operación y la distribución con la que fue entrenado el modelo vigente.
_Evitar_: Caída del modelo, ruido de cámara

**Corte de reentrenamiento**:
Hito deliberado registrado por ingeniería ante evidencia de **Deriva de covariables** o acumulación suficiente de **Etiquetas validadas** que congela las entradas para entrenar un nuevo candidato en el laboratorio.
_Evitar_: Reentrenamiento continuo automático, corrida nocturna ciega

**Promoción de modelo**:
Decisión humana formal que habilita un candidato auditado para operar como referencia productiva tras superar todas las compuertas de calidad, seguridad y calibración sobre el conjunto reservado.
_Evitar_: Auto-despliegue, actualización silenciosa de pesos

**Conjunto reservado (Holdout)**:
Subconjunto inmutable y versionado de clips reales completos con **Etiquetas validadas**, excluido estrictamente del entrenamiento para comparar modelos en igualdad de condiciones.
_Evitar_: Test suelto, partición reciclada, validación mezclada

**Memoria proxy decreciente**:
Mecanismo de transición supervisada que reduce progresivamente por clase el peso de las etiquetas automáticas iniciales a medida que se incorporan **Etiquetas validadas** en entrenamiento.
_Evitar_: Mezcla fija de reglas, pseudo-etiquetado permanente

**Registro de modelos**:
Catálogo inmutable y versionado que gobierna el ciclo de vida, verificación, auditoría y **Promoción de modelo** entre etapas piloto, candidato y producción sobre almacenamiento de objetos estándar.
_Evitar_: Carpeta de Drive con pesos, archivo `latest`, respaldo manual de modelos

**Instantánea inmutable de entrenamiento**:
Fotografía congelada y verificable de las observaciones usadas para entrenar una versión certificada, archivada con huella criptográfica para garantizar reproducibilidad exacta sin reconvertir copias operacionales.
_Evitar_: Backup convertido a CSV, export manual de tablas

## Analítica, Data Warehousing y calidad de datos

**Capa Medallón**:
Organización progresiva de la calidad analítica en tres niveles: ingesta cruda inmutable (Bronce), datos limpios y conciliados (Plata) y modelo dimensional certificado para consumo (Oro).
_Evitar_: Tablas sueltas de BI, vistas ad hoc sobre OLTP

**Cuarentena de datos**:
Registro aislado donde se desvían con causa explícita los registros que violan reglas de validez o integridad, separando errores técnicos de valores extremos reales del tránsito.
_Evitar_: Borrado silencioso, limpieza destructiva

**Publicación atómica**:
Mecanismo de intercambio en una única transacción que expone simultáneamente todas las tablas de consumo de una versión validada sólo después de aprobar las compuertas críticas de calidad.
_Evitar_: Actualización parcial, carga en caliente sobre tableros

**Catálogo de métricas**:
Fuente única y versionada que define la fórmula, unidad, grano, responsable, meta y dirección favorable de cada indicador consumido por tableros y reportes.
_Evitar_: Fórmulas repetidas en frontend, KPIs sin dueño

## Acceso a la aplicación

**Usuario**:
Persona con una cuenta propia en la aplicación web, creada por un `super_admin`, que tiene exactamente un **Rol**.
_Evitar_: Cuenta compartida, operador genérico, revisor (para la cuenta)

**Rol**:
Perfil operativo fijo de un **Usuario** (`super_admin`, `admin`, `operator`, `hitl_reviewer`, `data_engineer` o `ml_engineer`) que determina qué **Permisos** tiene.
_Evitar_: Grupo, nivel de acceso, rol SQL (para el perfil de la persona)

**Permiso**:
Capacidad nombrada para ejecutar una acción de la aplicación, como revisar la Bandeja HITL o gestionar fuentes, que se concede a través del **Rol** y nunca directamente al **Usuario**.
_Evitar_: Rol (para la acción), privilegio

**Sesión de acceso**:
Período autenticado de un **Usuario** en un navegador, que termina por cierre, por inactividad, por vencimiento o porque un `super_admin` la revoca, y que deja de valer en ese mismo momento.
_Evitar_: Sesión (a secas, que se confunde con la sesión de revisión HITL), token, login
