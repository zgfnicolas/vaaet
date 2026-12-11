# Patrones de la SPA para `vaaet-app/web`

Ilustrativos: los nombres de endpoints, eventos y campos los fija el OpenAPI de SPEC-06/07. Aplican cuando `T30` habilite el código. Estructura y estado: `react-interface-engineering`; sesión y CSRF: `auth-django-sessions-bff-python-ts`.

## Cliente HTTP con `Problem` y `Result`

```ts
// shared/api/client.ts — único punto que conoce fetch, Problem, CSRF y 401
import createClient, { type Middleware } from "openapi-fetch";
import type { paths, components } from "./generated/vaaet-api-v1";
import { readCookie } from "../lib/cookies";

export type Problem = components["schemas"]["Problem"];
export type ApiResult<T> =
  | { readonly ok: true; readonly value: T }
  | { readonly ok: false; readonly problem: Problem };

const CSRF_COOKIE = import.meta.env.DEV ? "vaaet_csrf" : "__Host-vaaet_csrf";
const SAFE = new Set(["GET", "HEAD", "OPTIONS"]);

const csrf: Middleware = {
  onRequest({ request }) {
    if (!SAFE.has(request.method)) request.headers.set("X-CSRFToken", readCookie(CSRF_COOKIE) ?? "");
    return request;
  },
};

export const api = createClient<paths>({ baseUrl: "/", credentials: "same-origin" });
api.use(csrf);
```

- Rutas relativas (`/api/v1/...`): mismo origen, sin CORS. En desarrollo, el proxy de Vite envía `/api` y `/ops` a Django.
- El manejo de `401` y `403` vive en un único lugar (el `QueryCache`/`MutationCache` de TanStack Query o un middleware del cliente), no en cada pantalla: `401` → limpiar la caché y navegar a `/login?next=<ruta>`; `403` → vista de sin permiso. Sin reintentos.

## Sesión

- El backend emite la cookie de sesión `HttpOnly` y la cookie CSRF legible (ADR-0049 §4). El JavaScript sólo lee la cookie CSRF; nunca ve el id de sesión.
- Arranque: `GET /api/v1/auth/csrf` y la query `["me"]` con usuario, rol y permisos. Las guardas comparan permisos (`hitl:review`, `sources:manage`, …), no roles.
- Tras el login, Django rota el token CSRF: el cliente lo vuelve a leer de la cookie en cada mutación, nunca lo cachea en memoria.
- `next` sólo se acepta si es una ruta relativa propia:

```ts
export function safeNext(raw: string | null): string {
  return raw && raw.startsWith("/") && !raw.startsWith("//") && !raw.includes("\\") ? raw : "/";
}
```

## SSE con reconexión y cleanup

```ts
// Un único stream por pestaña con los topics que la pantalla necesita (ADR-0051 §5).
export function useStreamEvents(sourceId: SourceId, onEvent: (e: StreamEvent) => void) {
  const handle = useEffectEvent(onEvent);
  const queryClient = useQueryClient();

  useEffect(() => {
    const topics = [`overlay:${sourceId}`, "alerts"].map(encodeURIComponent).join(",");
    const source = new EventSource(`/api/v1/events?topics=${topics}`);
    source.onmessage = (message) => {
      const parsed = StreamEvent.safeParse(JSON.parse(message.data));   // Zod: el payload no está tipado
      if (parsed.success) handle(parsed.data);
    };
    source.addEventListener("session_expired", () => {
      source.close();
      void queryClient.invalidateQueries({ queryKey: ["me"] });         // devuelve 401 → login
    });
    source.addEventListener("resync", () => {
      void queryClient.invalidateQueries({ queryKey: ["sources", sourceId] }); // el id salió del buffer: estado por REST
    });
    return () => source.close();
  }, [sourceId, queryClient]);
}
```

`EventSource` del mismo origen envía la cookie y reintenta solo con `Last-Event-ID`; para backoff propio, usá `fetch` con `ReadableStream` y `AbortController`. Exponé el estado de conexión (`LIVE`/reconectando) a la UI.

## Canvas HUD

```ts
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
