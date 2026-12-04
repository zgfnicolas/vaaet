# ADR-0037 — Frontera `vaaet-app`, `VideoSourcePort` sin scraping de YouTube y HUD desacoplado en `<canvas>`

- Estado: aceptada
- Fecha: 2026-12-04
- Decisor: Facundo Nicolás González
- Complementa: ADR-0021, ADR-0022 y ADR-0028

## Contexto

La evolución hacia `vaaet-app` requiere exponer monitoreo vehicular con posibilidad de activar y desactivar la **Superposición visual (HUD)** en vivo, alertas configurables, bandeja de revisión humana (HITL) y analítica estadística, contemplando además una demostración temporal de hasta una semana en AWS bajo recursos acotados.

Durante el diseño surgieron cuatro restricciones críticas:

1. Extraer transmisiones 24/7 de terceros desde YouTube mediante scraping (`yt-dlp`/HLS) infringe los Términos de Servicio de YouTube, sufre bloqueos anti-bot en direcciones IP de datacenters (AWS) y colisiona con la prohibición de emplear material de cámaras SISE como muestra pública web (Ley 25.326 y runbook AGPL). Asimismo, YouTube Data API v3 sólo entrega metadatos JSON y no existe transporte UDP crudo desde dicha plataforma.
2. En `vaaet-core`, `analyze_video()` exigía archivos locales finitos y grababa códec `mp4v` quemando cajas y texto en los píxeles, lo que impide alternar la capa visual en el navegador y carece de soporte nativo uniforme en `<video>` HTML5.
3. Ejecutar `ultralytics` (YOLO11) + TensorFlow/Keras (MLP) + OpenCV en vivo sobre instancias gratuitas de 1 GB RAM provoca terminación por falta de memoria (*OOM*) y latencia inviable en 1 vCPU (~1–2 FPS).
4. La persona revisora en bandeja HITL no debe sufrir sesgo de confirmación viendo las probabilidades del modelo antes de emitir su **Etiqueta validada**.

## Opciones consideradas

1. **Arquitectura desacoplada sobre FastAPI (`/api/v1` + SSE) y Next.js, con `VideoSourcePort` dual (Replay determinista 24/7 + Worker asíncrono acotado), emisión síncrona de trazas por cuadro en `vaaet-core` y renderizado de HUD en `<canvas>` sobre video H.264 limpio** *(elegida)*.
2. Scrapear en vivo el canal de YouTube desde FastAPI mediante WebSockets/UDP quemando las detecciones con OpenCV en tiempo real sobre una instancia Free Tier.
3. Duplicar la lógica de visión o inferencia dentro del servidor web sin pasar por `vaaet-core` ni `vaaet-persistence`.

## Decisión

- `vaaet-app` se divide en un frontend **Next.js** y un backend **FastAPI** comunicados exclusivamente mediante un contrato HTTP/REST versionado (`/api/v1/...`) y **Server-Sent Events (SSE)** unidireccional para estados, alertas y metadatos de superposición. El navegador nunca accede a PostgreSQL, DVC, Cloudflare R2, Google Drive ni rutas de artefactos.
- El backend instala únicamente `vaaet-core` y `vaaet-persistence` (nunca `vaaet-ml`), valida todo bundle v3 *manifest-first* antes de deserializarlo (`RN-06`) y opera con identidades PostgreSQL propias de mínimo privilegio.
- Se introduce el puerto de adquisición **`VideoSourcePort`** con dos adaptadores autorizados y cero scraping de YouTube en la nube:
  1. **Simulador / Replay continuo determinista**: reproduce en bucle clips aprobados/redaccionados en H.264 limpio sincronizando por SSE las trazas por cuadro (`FrameOverlay`) y los estados por minuto previamente generados con `vaaet-core`, garantizando 30 FPS fluidos y consumo mínimo en la demo temporal AWS bajo vía pública `AGPL-3.0-only` (`ADR-0022`).
  2. **Worker asíncrono para clips cortos y micro-lotes RTSP/HLS autorizados**: procesa bajo demanda clips acotados (1–2 min en demo) o segmentos cerrados de 60 s en laboratorio/entorno autorizado invocando `vaaet-core` de forma síncrona.
- `vaaet-core` preserva su pipeline *Pipe-and-Filter* estrictamente síncrono (`RN-03`) y la consolidación por **Ventana operativa** completa de 60 s (`RN-01`), incorporando la exportación opcional de coordenadas estructuradas por cuadro sin quemar píxeles cuando el consumidor requiere `<canvas>` interactivo.
- La bandeja HITL web implementa **Triage prioritario** (ocultando la salida del MLP hasta que el revisor envía su **Etiqueta validada** con contexto `±2 min`) y **Muestreo ciego** (5–10 %), sin disparar reentrenamientos ni promociones automáticas.

## Motivos

- Elimina riesgos legales, bloqueos de IP en AWS y caídas por *Out-Of-Memory* durante demostraciones académicas acotadas.
- Permite encender y apagar la **Superposición visual (HUD)** con latencia cero en el cliente sobre un único flujo de video H.264 limpio.
- Preserva intactas las reglas `RN-01`..`RN-14` y la separación estricta entre serving (`vaaet-app`) y laboratorio de 4 notebooks (`vaaet-ml`).

## Consecuencias

- (+) Monitoreo fluido, reproducible y auditable con dos únicos entornos Docker Compose (`dev` local + extensión Colab en VS Code, y `demo` efímero en AWS).
- (+) Actualización requerida en el checklist AGPL para reflejar que el runtime de `vaaet-app` incorpora `vaaet-persistence` bajo rol propio sin exponer PostgreSQL al cliente (`ADR-0028`).
- (−) El canal continuo en la demo AWS reproduce material pre-autorizado sincronizado y acota la inferencia pesada en vivo a ejecuciones bajo demanda o hardware con recursos dimensionados.
