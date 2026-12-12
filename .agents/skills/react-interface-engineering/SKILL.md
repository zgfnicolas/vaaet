---
name: react-interface-engineering
description: Diseñar, implementar y revisar vaaet-app/web, la SPA React 19 de VAAET (Vite, React Router, TanStack Query, TypeScript estricto, React Compiler, Tailwind, pnpm, Node 26; bloqueada hasta T30) según ADR-0049 §8 — render puro, dueño y ubicación de cada estado (local, URL, servidor con TanStack Query, SSE con un único dueño), Effects sólo para sistemas externos, formularios con Actions, composición y APIs de componentes con uniones discriminadas, estructura app → features/<dominio> → shared/{ui,api,lib} con límites verificados por ESLint, cliente openapi-fetch generado con adaptador Problem/Result que agrega X-CSRFToken y maneja 401 → /login con next validado y 403 → sin permiso, guardas por permiso de /auth/me como UX, estados loading/empty/error/sin permiso/success, Suspense y Error Boundaries, ECharts cargado de forma diferida, HUD de canvas < 16 ms por frame, accesibilidad WCAG 2.2 AA, seguridad del cliente (sin tokens en JS, HTML sanitizado, URLs validadas), AGPL visible, y pruebas con Vitest, Testing Library, MSW y Playwright con axe. Indica qué no aplica (Server Components, Next.js, Server Actions, SSR, store global, refresh de tokens). Usala siempre que se cree o revise un componente, hook, ruta, formulario, query, mutación, guarda, cliente de API, SSE o estructura de features de vaaet-app/web, o se prepare T30, T31, T37, SPEC-09 o SPEC-10, aunque no se diga "React".
---

# Ingeniería de la SPA React de VAAET

Guía operativa para agentes, derivada de SKL-REACT-UI-001 v2.0 y adaptada a [ADR-0049](../../../docs/adr/0049-django-ninja-react-spa-and-django-sessions.md) §8 y a [`docs/design.md`](../../../docs/design.md). Si discrepan, mandan ellos.

Prioridades: correctitud → accesibilidad → predictibilidad → mantenibilidad → UX → performance → simplicidad.

Skills relacionadas: `typescript-engineering` (tipos, HUD, SSE), `js-project-configuration` (pnpm, Vite, Node, variables), `tailwind-shadcn-design-system` (estilos y primitivos), `semantic-html-seo-a11y` (semántica y WCAG), `ux-laws-react` (UX), `auth-django-sessions-bff-python-ts` (sesión y CSRF), `api-engineering-python-ts` (contrato), `critical-path-testing` (qué probar).

## 0. Estado y condiciones de uso

- `vaaet-app/web` **no existe** hasta `T30`; no crees archivos ahí antes (hook `PreToolUse`).
- Contexto fijo: Vite SPA con React Router · datos del servidor con TanStack Query · sin store global · primitivos propios sobre `docs/design.md` (shadcn/Radix sólo si se aprueba) · React Compiler activado · comentarios en español rioplatense formal.
- Dependencias decididas para `T30`: React 19, Vite, React Router, TanStack Query, TypeScript, Tailwind, ECharts, Zod, `openapi-typescript` + `openapi-fetch`, Vitest, Testing Library, MSW, Playwright, `@axe-core/playwright`, ESLint con `eslint-plugin-react-hooks` y `eslint-plugin-jsx-a11y`. **Cualquier otra** (React Hook Form, nuqs, Zustand, TanStack Virtual, DOMPurify, `react-error-boundary`, dependency-cruiser) requiere aprobación y registro de licencia.

## 1. Reglas duras

- Render puro: sin mutar nada externo, sin fetch, storage, timers ni analytics durante el render.
- Un dueño por dato mutable; lo derivable se calcula en render, nunca se sincroniza con un Effect.
- Effects sólo para sincronizar con un sistema externo (SSE, canvas, video, observers), con cleanup.
- `react-hooks` recommended sin reglas desactivadas salvo comentario justificado; `exhaustive-deps` no se silencia.
- Componentes a nivel de módulo; `key` estable.
- Estados imposibles excluidos por tipos (uniones discriminadas, `variant` en lugar de booleanos combinables).
- Datos externos (SSE, URL, storage) entran como `unknown` y se validan con Zod; las respuestas HTTP ya vienen tipadas por el cliente generado.
- Elementos nativos antes que ARIA; todo flujo crítico operable con teclado.
- **La UI no es autorización**: ocultar un botón es UX; la API responde `403`.
- **Sin credenciales en JS**: la sesión es una cookie `HttpOnly`; JS sólo lee la cookie CSRF. Nada en `localStorage` salvo preferencias no sensibles (tema).
- `Accident` nunca se infiere en la UI: sólo se muestra si la API lo trae validado por una persona (`RN-05`).

## 2. Estructura (ADR-0049 §8)

```
vaaet-app/web/src/
├── app/                    # main.tsx, providers (QueryClient, router), rutas, layout, guardas
├── features/
│   └── <dominio>/          # monitor, hitl, alerts, sources, analytics, ml, governance, auth, account
│       ├── api.ts          # queries y mutaciones de TanStack Query sobre shared/api
│       ├── model.ts        # tipos, mappers DTO → view model (sólo si aportan)
│       ├── ui/             # componentes de la feature
│       └── index.ts        # API pública mínima
└── shared/
    ├── ui/                 # primitivos del design system (docs/design.md)
    ├── api/                # cliente generado + adaptador (Problem, Result, CSRF, 401/403)
    │   └── generated/      # openapi-typescript, versionado, nunca editado a mano
    └── lib/                # formato de números y fechas, tiempo, validación de next
```

- Reglas de imports con ESLint `no-restricted-imports` (o `import/no-restricted-paths`): `app` → `features` → `shared`; una feature importa otra sólo por su `index.ts`; `shared` no importa `features`; nada fuera de `shared/api` importa `generated/`.
- Una feature simple es una carpeta con dos archivos; nada de `domain/application/infrastructure`.
- Sin barrels recursivos ni `shared/utils.ts` como basurero.

## 3. Dónde vive cada estado

| Tipo | Ejemplos en VAAET | Dónde |
|---|---|---|
| Derivado | conteos, filtros aplicados, labels de estado | Calculado en render |
| Efímero de UI | drawer abierto, HUD visible, borrador | `useState` en el componente que lo usa |
| Local complejo | formulario de reglas de alerta (tipo del catálogo, umbral, destino por nombre; ADR-0054), formulario de destinos (URL de sólo escritura: nunca se guarda en el caché de TanStack Query ni se precarga; ADR-0055), revisión HITL | `useReducer` con unión de acciones |
| Navegable | filtros, orden, cursor, pestaña, rango de fechas | URL (`useSearchParams`), validada con Zod al leer |
| Del servidor | fuentes, ventanas, alertas, métricas, `/me` | TanStack Query |
| En vivo | eventos SSE del monitor | Un hook con un único dueño que actualiza la caché de Query o un ring buffer en `ref` |
| Sesión de presentación | usuario y permisos de `/me` | Query `["me"]` leída por un hook `usePermissions` |
| Preferencia persistente | tema | `localStorage` vía `useSyncExternalStore`, validada al leer |

Store global (Zustand, Redux): **no**, hasta un segundo consumidor real con problema de ownership y aprobación.

```ts
// Filtros en la URL: compartibles y sobreviven al refresh
const [params, setParams] = useSearchParams();
const state = TrafficStateFilter.catch("all").parse(params.get("state"));
function changeState(next: TrafficStateFilterValue) {
  setParams(prev => { const p = new URLSearchParams(prev); p.set("state", next); p.delete("cursor"); return p; });
}
```

## 4. Capa de datos

```ts
// shared/api/client.ts — forma orientativa
import createClient, { type Middleware } from "openapi-fetch";
import type { paths } from "./generated/vaaet-api-v1";
import { readCsrfCookie } from "./csrf";

const csrf: Middleware = {
  onRequest({ request }) {
    if (!["GET", "HEAD", "OPTIONS"].includes(request.method)) {
      request.headers.set("X-CSRFToken", readCsrfCookie());
    }
    return request;
  },
};

export const api = createClient<paths>({ baseUrl: "/", credentials: "same-origin" });
api.use(csrf);
```

```ts
// shared/api/result.ts — todo error HTTP se convierte en Problem (RFC 9457)
export type ApiResult<T> = { ok: true; value: T } | { ok: false; problem: Problem };
```

Mapeo de errores a UX:

| Status | UX |
|---|---|
| `401` | Limpiar la caché de Query y navegar a `/login?next=<ruta>`; `next` sólo si es relativo propio (empieza con `/`, no con `//`, sin esquema). Sin reintentos |
| `403` | Vista «Acceso restringido» sin datos; tampoco se reintenta, ni siquiera un `403` de CSRF: el adaptador lee la cookie CSRF vigente en cada mutación, así que un `403` de CSRF es un bug a corregir, no un caso a reintentar. `403 password_change_required` lleva a `/account` |
| `404` | Vista de no encontrado |
| `409` | Mensaje accionable («el ítem cambió, recargá») |
| `422` | Errores por campo desde `errors[]` del Problem |
| `5xx`, timeout | Error boundary de la ruta con reintento; nunca el `detail` interno |

- Arranque: `GET /api/v1/auth/csrf` y luego la query `["me"]`; las rutas privadas esperan a `me`.
- Rutas de `docs/design.md` §9, cada una guardada por su permiso (sólo UX): además de las operativas, `/account` (toda sesión válida: sesiones propias y cambio de contraseña; también la pantalla obligatoria ante `password_change_required`) y `/admin/governance` (`governance:view`, sólo lectura). Cuentas y roles ajenos se gestionan en la Consola `/ops/`, fuera de la SPA (ADR-0051 §2–§3).
- `queryKey` con todos los parámetros que cambian la respuesta; invalidación explícita tras cada mutación.
- Mapper DTO → view model sólo cuando la pantalla no debe seguir la forma del contrato (labels y colores de `TrafficStatePill`).
- Fidelidad numérica: se muestra lo que manda la API con `font-mono tabular-nums` y formato explícito; no se redondea para decidir nada.

## 5. Effects y SSE

| Situación | Solución |
|---|---|
| Valor calculable desde props o estado | Calcular en render |
| Respuesta a un clic o envío | Handler o Action |
| Resetear estado al cambiar de entidad | `key={windowId}` |
| Suscripción a una fuente externa (tema, online) | `useSyncExternalStore` |
| Datos del servidor | TanStack Query |
| SSE del monitor | Un `useEffect` con `EventSource`, cleanup que lo cierra, eventos validados con Zod, reanudación con `Last-Event-ID` |
| Lógica no reactiva dentro de un Effect | `useEffectEvent` |
| Canvas del HUD | `ref` + `requestAnimationFrame`; nada de `setState` por cuadro (`typescript-engineering` §6) |

- `session_expired` en el SSE: invalidar `["me"]`, que devuelve `401` y lleva a login.
- Strict Mode monta dos veces en desarrollo: si el SSE se abre dos veces sin cerrarse, falta el cleanup.

## 6. Formularios

- Pocos campos y validación al enviar: formulario nativo no controlado + `useActionState` y `useFormStatus`; ante error, devolver los valores para no perder lo escrito.
- Validación en el cliente sólo para feedback; la API es la autoridad.
- Errores de campo con `aria-invalid` y `aria-describedby`; resumen de error con `role="alert"`; foco al primer campo inválido.
- UI optimista sólo para operaciones reversibles y de éxito probable. **Nunca** en validaciones HITL, `Accident`, cierre de demo ni cambios de reglas.
- Login: sin autocompletado deshabilitado, `autocomplete="username"`/`"current-password"`, mensaje genérico ante `401`.

## 7. Componentes

- Jerarquía: primitivos de `shared/ui` → componentes de feature → pantallas. Un componente pasa a `shared/` cuando dos features lo usan con la misma semántica.
- `ref` como prop (sin `forwardRef`); extender `ComponentProps<"button">` hereda atributos nativos y ARIA.
- Variantes como unión; callbacks con datos del dominio (`onValidate(windowId)`).
- Composición (`children`) antes que props de configuración.
- Estados de vista como unión: `loading` (skeleton con la geometría final), `empty`, `error` con reintento, `forbidden`, `success`.
- Combobox, menú, diálogo: no se reimplementan; primitivos accesibles aprobados.
- Hooks propios sólo si usan otros hooks; una función sin hooks es una función.

## 8. Suspense, errores y rendimiento

- Error Boundary por ruta y alrededor de widgets aislables (gráficos, video); los errores de handlers y mutaciones se manejan con estado explícito.
- `createRoot` con `onUncaughtError`/`onCaughtError` que loguean sin PII; no hay SDK de terceros.
- React Compiler activo: sin `useMemo`/`useCallback`/`memo` rituales; sólo con evidencia del Profiler.
- **ECharts** con `lazy()` + `Suspense` y un fallback que reserva el alto; importar sólo los módulos usados.
- HUD: alternar (tecla `H`) en **< 16 ms** sin pausar el video (`SPEC-10`).
- Tablas con paginación keyset del backend; virtualización sólo con un problema medido y dependencia aprobada.
- `<Activity mode="hidden">` puede conservar pestañas del tablero; no lo uses para el video en vivo (seguiría consumiendo SSE).
- Sin analytics ni tag managers.

## 9. Accesibilidad

- `<button>` para acciones, `<a href>`/`<Link>` para navegar, `<label>` por control, `<table>` para datos.
- Foco gestionado en diálogos y al cambiar de ruta (al `<h1>`); títulos únicos por página.
- Mensajes asíncronos en una live region montada desde el inicio.
- Color nunca como único significado (estados de tránsito con texto e ícono); `prefers-reduced-motion`.
- WCAG 2.2 AA (`docs/design.md` §1); axe en E2E. Detalle: `semantic-html-seo-a11y`.

## 10. Seguridad del cliente

- React escapa el texto; `dangerouslySetInnerHTML` no se usa (si apareciera, sólo con HTML sanitizado y aprobación).
- URLs dinámicas (`href`, `src`, `next`) validadas: protocolo y destino.
- Variables `VITE_*` son públicas: nunca secretos.
- La CSP la emite Caddy; no agregues scripts inline ni orígenes externos.
- Logs sin contraseñas, tokens CSRF, cookies ni PII.
- **AGPL visible**: aviso y enlace al código en `/login`, `/compliance` y el pie (ADR-0022).

## 11. Pruebas (criterios de `SPEC-09`/`T31`)

| Nivel | Herramienta | Qué cubre |
|---|---|---|
| Unit | Vitest | Mapa ruta × permiso igual a `roles.md` §5, mappers, formato de números y fechas, parseo de SSE y de la URL, `problemToState`, validación de `next` |
| Componente | Testing Library + user-event + MSW | Estados loading/empty/error/forbidden/success, formularios que conservan lo escrito, teclado, `X-CSRFToken` en mutaciones |
| E2E | Playwright contra la API real o un stub del OpenAPI | Login correcto y fallido, logout, guardas para los 6 roles, `401` → `/login`, `403`, sesión vencida en SSE, tema, `360×800` y `1280×800`, AGPL visible |
| Accesibilidad | axe en Playwright + teclado | Foco visible, labels, contraste |
| Seguridad | Playwright llamando a la API directo | Un rol sin permiso recibe `403` también fuera de la UI |

- Queries por rol y nombre (`getByRole`) antes que `getByTestId`; asincronía con `findBy*`.
- Mockear sólo la red (MSW); no mockear hooks propios ni hijos.

## 12. Lo que no aplica hoy

| Receta genérica | Por qué no |
|---|---|
| Next.js, Server Components, Server Actions, SSR, `proxy.ts` | SPA estática servida por Caddy (ADR-0049 §8) |
| Refresh de tokens, Web Locks, reintento ante `401` | Sesión de Django; si vence, login |
| `"use client"`, `server-only`, `import "server-only"` | No hay servidor de React |
| SEO, metadata para buscadores | Aplicación privada con `noindex` |
| Store global por defecto | TanStack Query + URL + estado local alcanzan |

## 13. Antipatrones

Estado derivado sincronizado con Effects · estado del servidor copiado a `useState` · filtros fuera de la URL · fetch en Effect en lugar de Query · Effects para reaccionar a clics · `exhaustive-deps` silenciado · Effects sin cleanup (SSE abierto dos veces) · `setState` por cuadro en el HUD · componentes dentro de componentes · índices como `key` · booleanos contradictorios en props · imports internos entre features · importar `generated/` fuera de `shared/api` · mutación sin `X-CSRFToken` · token o datos de sesión en `localStorage` · `next` sin validar · reintentos ante `401`/`403` · UI optimista en HITL o `Accident` · ECharts en el bundle inicial · memoización ritual con el Compiler · `div` interactivo · ARIA para tapar HTML incorrecto · `data-testid` como primera opción · confiar en la UI como autorización · dependencias sin aprobación.

## 14. Antes de construir una pantalla

¿Qué permiso la habilita y qué pasa con `403`? · ¿Qué endpoints usa y con qué `queryKey`? · ¿Qué estado va a la URL? · ¿Cuáles son sus estados loading/empty/error/forbidden/success? · ¿Recibe SSE y quién es el dueño? · ¿Qué mutaciones hace y qué invalida? · ¿Es operable con teclado y legible a 360 px? · ¿Qué se prueba con MSW y qué en E2E?
