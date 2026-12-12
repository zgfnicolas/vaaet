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

**Fuente de video**:
Origen configurado de un **Stream de monitoreo** que la aplicación observa a través de exactamente un **Conector**.
_Evitar_: Cámara (para la configuración), canal, feed

**Gestor de Fuentes de Video**:
Pantalla y servicio de la aplicación donde quien gestiona fuentes da de alta, controla y archiva las **Fuentes de video** y sus clips, sin importar el **Conector**.
_Evitar_: VideoSourcePort (es el nombre técnico de la interfaz), administrador de cámaras

**Conector**:
Forma intercambiable en que una **Fuente de video** entrega su video a la aplicación; existen tres: **Conector Replay**, **Conector de Carga de clips** y **Conector RTSP/HLS**.
_Evitar_: Adaptador de cámara, driver, integración

**Conector Replay**:
**Conector** que reproduce en bucle determinista clips autorizados con sus trazas y **Estados de circulación** ya calculados.
_Evitar_: Canal Replay, Replay 24/7, Replay de Clips Autorizados, Simulador

**Conector de Carga de clips**:
**Conector** que analiza bajo demanda un clip corto subido por una persona autorizada, que declara tener derecho a usar el video.
_Evitar_: Carga manual, upload de video

**Conector RTSP/HLS**:
**Conector** que ingiere una cámara autorizada en segmentos cerrados de un minuto. Sus credenciales nunca se muestran: quien gestiona fuentes ve sólo su **URL visible**.
_Evitar_: Vivo crudo, streaming directo, scraping

**URL visible**:
Dirección de una cámara sin credenciales ni ruta: sólo protocolo, host y puerto. Es lo único que la aplicación muestra de una cámara.
_Evitar_: URL pública, URL redactada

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
Señal preventiva que marca cada **Ventana operativa** en congestión mientras persisten anomalías cinemáticas compatibles con una obstrucción, pendiente de revisión por una persona; su comienzo dispara una sola **Alerta**.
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
Selección al azar, uniforme y reproducible, de **Ventanas operativas** que el **Triage prioritario** no encoló, revisadas sin exposición previa a la salida automática para la **Auditoría de errores silenciosos**.
_Evitar_: Muestreo de alta certeza, muestreo ad hoc, validación oportunista, fuente del holdout

**Auditoría de errores silenciosos**:
Medición del desacuerdo entre el modelo y las personas revisoras en las ventanas del **Muestreo ciego**, que estima cuánto se equivoca el modelo cuando no se muestra dudoso.
_Evitar_: Holdout, evaluación del candidato

**Bandeja HITL**:
Espacio de trabajo de la aplicación donde una persona revisora recibe las ventanas del **Triage prioritario** y del **Muestreo ciego** y registra sus **Etiquetas validadas**.
_Evitar_: Cola de errores, inbox de revisión

**Buffer móvil**:
Últimos minutos de video de una fuente RTSP/HLS que se conservan para la vista en vivo y el contexto de revisión; lo que sale del buffer se descarta salvo que la **Bandeja HITL** lo haya elegido.
_Evitar_: Grabación continua, DVR

**Evidencia vencida**:
Ventana reservada para la **Bandeja HITL** cuyo video se borró al cumplirse el tope de espera sin validarse; deja de mostrarse y cuenta como sin respuesta.
_Evitar_: Ventana perdida, revisión caducada

**Reserva de revisión**:
Marca que el worker pone a una ventana al cerrarla, por triage o por sorteo ciego, para conservar su video hasta que una persona la revise en la **Bandeja HITL**.
_Evitar_: Retención HITL, hold

**Reserva pendiente**:
**Reserva de revisión** que todavía no se validó, no venció y conserva su video; sólo estas se pueden revisar y cuentan como trabajo pendiente. Una que pierde su video sin validarse cuenta como sin respuesta, igual que la **Evidencia vencida**.
_Evitar_: Ventana en cola

**Sesión de revisión**:
Unidad de trabajo sellada del laboratorio en la que una persona revisa un lote de ventanas y cuyas decisiones se recuperan sólo dentro de esa misma unidad.
_Evitar_: Sesión (a secas), sesión de acceso

**Pseudónimo de revisión**:
Identificador estable y no personal con el que se registra quién emitió cada **Etiqueta validada**, asignado por el sistema a cada **Usuario**.
_Evitar_: Email del revisor, nombre del revisor, id de usuario

## Alertas

**Regla de alerta**:
Condición configurada sobre las señales de la aplicación (por ejemplo, un **Candidato de incidente** o congestión sostenida) con su severidad y su ventana anti-spam.
_Evitar_: Alarma, trigger, notificación (para la configuración)

**Alerta**:
Aviso emitido cuando se cumple una **Regla de alerta**, visible en vivo y, opcionalmente, enviado a un **Destino de alertas**.
_Evitar_: Notificación de accidente, incidente confirmado

**Catálogo de alertas**:
Lista cerrada de los tipos de **Alerta** que el sistema puede emitir, cada uno con su audiencia y su severidad.
_Evitar_: Condición libre, alerta personalizada

**Destino de alertas**:
Canal externo con nombre propio al que una **Regla de alerta** envía sus avisos, uno por audiencia. Sólo `super_admin` lo da de alta o lo cambia; quien configura reglas lo elige por nombre sin ver su dirección.
_Evitar_: Webhook (para el canal), suscripción

**Ciclo de vigilancia**:
Revisión periódica que detecta las **Alertas** que no nacen de un evento puntual (un accidente confirmado, datos desactualizados, una Bandeja acumulada o la deriva del modelo) y envía las pendientes.
_Evitar_: Cron, scheduler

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

**Revisión activa del modelo**:
Versión exacta e inmutable del modelo que la aplicación usa en un despliegue, cambiada sólo por una **Promoción de modelo** seguida de un nuevo despliegue.
_Evitar_: latest, modelo actual, versión en producción (sin revisión exacta)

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
Período autenticado de un **Usuario** en un navegador, que termina por cierre propio, por inactividad, por vencimiento absoluto, por revocación, por cambio de contraseña o de **Rol**, o por desactivación de la cuenta, y que deja de valer en ese mismo momento.
_Evitar_: Sesión (a secas, que se confunde con la **Sesión de revisión**), token, login

**Consola `/ops/`**:
Espacio de administración de cuentas, roles y sesiones ajenas, reservado a quien gestiona usuarios y separado de la interfaz operativa.
_Evitar_: Admin (se confunde con el **Rol** `admin`), panel de usuarios

## Laboratorio y base de datos

**Analista de laboratorio**:
Persona que procesa clips autorizados y revisa salidas en los notebooks del laboratorio, fuera de la aplicación web.
_Evitar_: Operador (se confunde con el **Rol** `operator`), analista de video

**Comprobante de persistencia**:
Registro que prueba que un lote de datos o una decisión humana quedó guardado completo y verificado; sin él, nada entra al entrenamiento ni al catálogo de revisión.
_Evitar_: Recibo, log de guardado

**Continuidad**:
Tramo ininterrumpido de una misma vista de cámara, dentro del cual el historial temporal del análisis es válido; un cambio de vista, un hueco largo o una URL nueva abren otra.
_Evitar_: Sesión de video, stream id

**Identidad administrativa**:
Única credencial de base de datos autorizada a crear o modificar estructuras y a provisionar credenciales, usada sólo fuera de los notebooks y de la aplicación en ejecución.
_Evitar_: Admin DB, administrador PostgreSQL, superusuario
