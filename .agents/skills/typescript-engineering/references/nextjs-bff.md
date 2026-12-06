# Patrones Next.js/BFF para `vaaet-app/web`

Ilustrativos: los nombres de endpoints, eventos y campos los fija el OpenAPI de SPEC-06/07. Aplican cuando SPEC-09 habilite el código.

## Cliente HTTP con `Problem` y `Result`

```ts
// lib/api/client.ts — único punto que conoce fetch, Problem y 401
import "server-only";
import createClient from "openapi-fetch";
import type { paths, components } from "./generated/vaaet-api-v1";

export type Problem = components["schemas"]["Problem"];
export type ApiResult<T> =
  | { readonly ok: true; readonly value: T }
  | { readonly ok: false; readonly problem: Problem };

export function apiFor(cookieHeader: string) {
  return createClient<paths>({
    baseUrl: process.env.VAAET_API_URL,          // privada, sólo servidor
    headers: { cookie: cookieHeader },
    signal: AbortSignal.timeout(5_000),
  });
}
```

- Si una pantalla también llama desde el navegador, el cliente de navegador va en otro módulo sin `server-only`, con `credentials: "include"` y la URL pública.
- El manejo de `401` (redirigir a `/login`) vive en un único helper, no en cada pantalla.

## Sesión

- El backend emite la cookie `HttpOnly` `vaaet_session` con un token opaco (sesión con estado, ADR-0046; no hay JWT). El frontend nunca la lee desde JS.
- `middleware.ts` puede verificar la presencia de la cookie para redirigir rápido; el rol y los **permisos** para navegación salen de `GET /api/v1/auth/me`. Las guardas comparan permisos (`hitl:review`, `sources:manage`, …), no roles.
- Un `401` significa sesión vencida o revocada: se redirige a `/login`. No hay refresh token ni reintento automático.

## SSE con reconexión y cleanup

```ts
"use client";
export function useStreamEvents(sourceId: SourceId, onEvent: (e: StreamEvent) => void) {
  const handler = useRef(onEvent);
  handler.current = onEvent;

  useEffect(() => {
    const source = new EventSource(`/api/v1/sources/${encodeURIComponent(sourceId)}/events`, {
      withCredentials: true,
    });
    source.onmessage = (message) => {
      const parsed = parseStreamEvent(message.data);   // validación runtime: el payload no está tipado
      if (parsed.ok) handler.current(parsed.value);
    };
    return () => source.close();
  }, [sourceId]);
}
```

`EventSource` reintenta solo; para backoff propio o headers, usá `fetch` con `ReadableStream` y `AbortController`. Exponé el estado de conexión (`LIVE`/reconectando) a la UI.

## Canvas HUD

```ts
"use client";
export function useHud(canvas: RefObject<HTMLCanvasElement>, video: RefObject<HTMLVideoElement>) {
  const overlays = useRef(new FrameRing<FrameOverlay>(256));   // tope fijo
  const visible = useRef(true);

  useEffect(() => {
    let raf = 0;
    const draw = () => {
      const ctx = canvas.current?.getContext("2d");
      const v = video.current;
      if (ctx && v) {
        ctx.clearRect(0, 0, ctx.canvas.width, ctx.canvas.height);
        if (visible.current) {
          const overlay = overlays.current.at(frameIndexFor(v.currentTime));
          if (overlay) drawBoxes(ctx, overlay.boxes);   // O(cajas)
        }
      }
      raf = requestAnimationFrame(draw);
    };
    raf = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(raf);
  }, [canvas, video]);

  return {
    push: (o: FrameOverlay) => overlays.current.put(o.frameIndex, o),
    toggle: () => { visible.current = !visible.current; },   // < 16 ms: sin re-render
  };
}
```

- `drawBoxes`, `frameIndexFor` y `FrameRing` son módulos puros testeables sin DOM.
- Escalá coordenadas una vez por cambio de tamaño (`ResizeObserver`), no por caja.
- Colores por clase vehicular desde los tokens de `docs/design.md`, no hardcodeados.
