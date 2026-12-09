---
name: nextjs-frontend-engineering
description: Diseñar, implementar, revisar y operar vaaet-app/web (Next.js 16 App Router, React 19.2, TypeScript estricto, Tailwind; bloqueado hasta T30) como frontend/BFF liviano frente a vaaet_api — estructura de ADR-0044 §7 (app → features/<dominio> → components/ui y lib, una feature no importa otra), quién llama a la API (Server Components con la cookie reenviada, navegador same-origin a /api/v1, Route Handlers sólo con motivo), cliente generado openapi-fetch en lib/api con Problem/Result y 401 centralizado, Zod sólo para SSE y entradas no tipadas, mutaciones sólo desde el navegador con el chequeo de Origin y la renovación por refresh de ADR-0048 (sin Server Actions hacia la API, bloqueo entre pestañas con Web Locks, un único reintento ante 401), estado en la URL, estados de carga/vacío/error/sin permiso/éxito, guardas por permiso de /auth/me como UX, proxy.ts (ex middleware) que sólo verifica la cookie del access y excluye /.well-known/jwks.json, AGPL visible, seguridad específica de Next/RSC, observabilidad con logs a stdout, pruebas con Vitest y Playwright, imagen standalone de una instancia. Usala siempre que se cree o revise una ruta, layout, página, componente, Server Action, Route Handler, proxy.ts, cliente de API, formulario o guarda de vaaet-app/web, o se prepare T30, T31, SPEC-09 o SPEC-10, aunque no se diga "Next".
---

# Ingeniería del frontend Next.js de VAAET

Guía operativa para agentes, derivada de SKL-NEXT-FRONTEND-001 v2.0 y adaptada al repo. No reemplaza a [ADR-0040](../../../docs/adr/0040-unified-fastapi-backend-rbac-6-roles-and-5-notebooks.md), [ADR-0044](../../../docs/adr/0044-internal-layered-modular-architecture.md) §7, [ADR-0046](../../../docs/adr/0046-stateful-opaque-sessions-and-permission-catalog.md) §3, [ADR-0048](../../../docs/adr/0048-hybrid-asymmetric-jwt-and-rotating-refresh.md), [ADR-0022](../../../docs/adr/0022-agpl-public-demo-path.md), [`docs/design.md`](../../../docs/design.md), [`docs/roles.md`](../../../docs/roles.md) §5 ni a `SPEC-09` (#54), `SPEC-10`, `T30` (#87) y `T31` (#88): ante conflicto, mandan ellos.

Prioridades: correctitud → seguridad → accesibilidad → UX → rendimiento → mantenibilidad → simplicidad.

Reparto con las skills hermanas (no dupliques su contenido):

| Tema | Skill |
|---|---|
| Lenguaje TS, tipos, `Result`, SSE y canvas HUD | `typescript-engineering` (y su `references/nextjs-bff.md`) |
| Estrategia de rendering por ruta, caché, hidratación, INP | `web-rendering-architecture-react-next` |
| pnpm, Node 26, `package.json`, env, bots | `js-project-configuration` |
| Cookies, tokens, renovación, `Origin`, permisos | `auth-hybrid-jwt-refresh-python-ts`, `auth-accounts-passwords-authorization-python-ts` |
| Contrato `/api/v1`, RFC 9457, paginación | `api-engineering-python-ts` |
| Tokens visuales, 7 estados, primitivos | `docs/design.md` + `tailwind-shadcn-design-system` (shadcn/Radix sólo con aprobación) |
| UX, feedback, formularios, HITL ciego | `ux-laws-react` |
| Semántica, WCAG, status e indexación | `semantic-html-seo-a11y` |
| AGPL, privacidad y terceros en el navegador | `web-compliance-readiness` |
| Imagen y Compose | `docker-production-containers` |

## 0. Estado y condiciones de uso

- `vaaet-app/web` **no existe** hasta `T30`; no crees archivos ahí antes (hook `PreToolUse`, `.claude/rules/app-boundary.md`). Antes de `T30`, usá esta guía para planificar.
- Versiones de Next, React y TypeScript: las que fije el lockfile de `T30`. Verificá la versión real antes de usar una API (`proxy.ts`, `updateTag`, `refresh`, `PageProps<>` son de Next 16).
- **Naming**: Next 16 renombró `middleware.ts` a `proxy.ts` (runtime Node). Los issues y ADR-0044 dicen "middleware" en sentido conceptual; en código usá `proxy.ts`.
- Dependencias decididas (ADR-0044 §7): Next, React, TypeScript, Tailwind, `lucide-react`, Geist vía `next/font`, ECharts, Zod, `openapi-typescript` + `openapi-fetch`, Vitest, Playwright (+ axe), ESLint. **Cualquier otra** (TanStack Query, SWR, MSW, Testing Library, Zustand, Sentry, OpenTelemetry, shadcn/Radix) requiere aprobación.
- Interfaz sólo en español rioplatense formal; sin i18n (`SPEC-09`, fuera de alcance).

## 1. Reglas duras

- **El frontend representa reglas; la API las decide.** Estados de tránsito, permisos, cola HITL, `Accident` (sólo humano, `RN-05`), umbrales: los decide `vaaet_api`. Cero acceso a PostgreSQL, DVC o R2 desde Next (ADR-0040).
- Server Components por defecto; `"use client"` sólo en islas con interacción real (ver `web-rendering-architecture-react-next` §3).
- Toda llamada a la API pasa por `lib/api` (cliente generado + adaptador). Nada de `fetch` disperso ni tipos de la API escritos a mano; sólo `lib/api` importa `lib/api/generated`.
- **Validación**: las respuestas de la API están tipadas por el contrato y el gate de drift de CI (regenerar y `git diff --exit-code`); Zod se usa para lo que **no** tiene tipo garantizado: eventos SSE, `searchParams`, `FormData`, variables de entorno y `localStorage`. No sumes Zod sobre cada respuesta de la API salvo decisión explícita: duplicaría el contrato.
- Las cookies del access y del refresh (ADR-0048) nunca se leen desde JS del navegador ni se guardan en estado. Next sólo **reenvía** la del access desde Server Components; la del refresh nunca le llega (`Path=/api/v1/auth/refresh`).
- `proxy.ts` y las guardas de la UI son **UX**, no seguridad: la API rechaza con `401`/`403` igual.
- Ningún secreto en el cliente; ninguna variable `NEXT_PUBLIC_*` prevista.
- Cada ruta que consume la API contempla **carga, vacío, error, sin permiso y éxito** (`SPEC-09`, historia 8).
- El aviso `AGPL-3.0-only`, el enlace al tag fuente y la atribución a Ultralytics se ven en `/login`, `/compliance` y el pie del `AppShell` (ADR-0022, `T31`).
- Lint (`eslint .`, no `next lint`), `tsc --noEmit`, tests y `next build` en CI.

## 2. Quién llama a la API

```
Navegador ── HTML/RSC ──► Next (servidor) ── URL interna + cookie reenviada ──► vaaet_api
    │                                                                             ▲
    └──────── same-origin /api/v1 (Caddy en demo, rewrites en dev) ──────────────┘
```

| Caso | Camino | Motivo |
|---|---|---|
| Lectura para renderizar una página | Server Component → `lib/api` (servidor) → URL interna | Sin JS extra, streaming, cookie reenviada |
| Mutación (login, revisión HITL, reglas de alerta, fuentes) | Navegador → `/api/v1` same-origin (ADR-0048 §4) | Ver §6: `Origin` y renovación del access |
| Eventos en vivo | Navegador → `EventSource` same-origin a `/api/v1/.../events` | SSE no pasa por Next |
| Upload de clips (≤ 200 MB) | Navegador → `/api/v1` same-origin | No proxyar 200 MB a través de Next |
| Descarga o streaming de medios | Navegador → API/Caddy | Ídem |
| Route Handler (`app/api/**/route.ts`) | Sólo con motivo concreto (por ejemplo, un endpoint que Next necesita exponer); hoy ninguno previsto | `/api/*` lo enruta Caddy a FastAPI: un Route Handler bajo `/api` colisiona con ese prefijo |

- Los Server Components no se llaman a sí mismos por HTTP vía Route Handlers.
- Nada de colas, workers ni lógica de dominio en Next.

## 3. Estructura (ADR-0044 §7)

```
vaaet-app/web/src/
├── app/
│   ├── (public)/login/ · (public)/compliance/
│   ├── (app)/layout.tsx              # AppShell: /auth/me, navegación por permisos
│   ├── (app)/monitor/[sourceId]/ · alerts/ · sources/ · hitl/ · analytics/ · ml/ · admin/
│   ├── forbidden/ (o 403) · not-found.tsx · error.tsx · global-error.tsx
│   └── layout.tsx                    # html, tema sin FOUC, fuentes
├── features/<dominio>/               # monitor, hitl, alerts, sources, analytics, ml, admin
│   ├── components/ · hooks/ · model.ts (view models, labels)
├── components/ui/                    # primitivos de docs/design.md (Button … ErrorBanner, AppShell)
├── lib/
│   ├── api/  generated/ · client.server.ts · client.browser.ts · problem.ts
│   ├── auth/ session.server.ts (me, guardas) · permissions.ts (mapa ruta × permiso)
│   ├── env.ts (server-only) · format/ (fechas, números tabular)
└── proxy.ts
```

- `app/` compone; la lógica vive en `features/`; `components/ui` no conoce dominios.
- ESLint `no-restricted-imports` hace cumplir: `app` → `features` → `components/ui`/`lib`; una feature no importa otra; nada fuera de `lib/api` importa `generated`.
- `import "server-only"` en `client.server.ts`, `session.server.ts` y `env.ts`; `import "client-only"` en módulos con APIs del navegador.
- Mapa central declarativo **ruta × permiso** (`lib/auth/permissions.ts`) usado por `proxy.ts` (si aplica), el `AppShell` y las páginas. Compara permisos (`hitl:review`, `sources:manage`…) de `roles.md` §5, no roles.

## 4. Capa de datos

```ts
// lib/api/client.server.ts — forma orientativa
import "server-only";
import { cookies } from "next/headers";
import { cache } from "react";
import { redirect, notFound } from "next/navigation";
import createClient from "openapi-fetch";
import type { paths } from "./generated/vaaet-api-v1";
import { env } from "@/lib/env";
import { toProblem, type ApiResult } from "./problem";

async function serverClient() {
  const access = (await cookies()).get(ACCESS_COOKIE);   // sólo la cookie del access; nunca se parsea
  const cookie = access ? `${access.name}=${access.value}` : "";
  return createClient<paths>({
    baseUrl: env.VAAET_API_INTERNAL_URL,             // nombre pendiente: ver §9
    headers: cookie ? { cookie } : {},
  });
}

export const getMe = cache(async () => {             // una vez por request
  const api = await serverClient();
  const { data, error, response } = await api.GET("/api/v1/auth/me", {
    signal: AbortSignal.timeout(5_000),
  });
  if (response.status === 401) redirect("/login");
  if (error) throw toProblem(error, response);       // 5xx → error boundary
  return data;
});

export function orNotFound<T>(r: ApiResult<T>): T {
  if (r.ok) return r.value;
  if (r.problem.status === 404) notFound();
  throw r.problem;
}
```

Mapeo de errores a UX (RFC 9457, `ErrorBanner`):

| Status | UX |
|---|---|
| `401` | Servidor: redirigir **una vez** a la ruta cliente de renovación con `next` relativo validado. Navegador: `refreshSession()` (Web Locks) y un reintento. Si falla, `/login` (ADR-0048 §4) |
| `403` | Vista "Acceso restringido" sin filtrar datos; no disfrazar de `404` salvo que la API ya lo haga |
| `404` | `notFound()` |
| `409` | Mensaje accionable ("el ítem cambió, recargá") |
| `422` | Errores por campo desde `errors[]` del Problem |
| `5xx`, timeout | Error boundary del segmento con reintento; nunca el stack ni el `detail` interno |

- Lecturas independientes con `Promise.all`; secciones lentas en `<Suspense>`.
- DTO → view model en `features/<dominio>/model.ts` cuando la pantalla no debe seguir la forma del contrato (labels de estado, colores semánticos de `TrafficStatePill`).
- Fidelidad numérica: lo que la API manda como número se muestra con `font-mono tabular-nums` y formato explícito; no redondees para "decidir" nada.

## 5. Caché

- **Datos por usuario, por rol y HITL: nunca en caché compartida.** Render dinámico; `React.cache` sólo deduplica dentro de una request.
- Datos públicos (`/compliance`): candidato a `"use cache"` si `cacheComponents` se activa en `T30`; dentro de una función cacheada no se leen `cookies()` ni `headers()`.
- No hay `revalidateTag` desde el backend ni Route Handler de revalidación: no hay datos cacheados que invalidar. Tras una mutación propia: `router.refresh()` en el cliente.
- Detalle por ruta: `web-rendering-architecture-react-next` §3.

## 6. Mutaciones y `Origin`

**Decidido en ADR-0048 §4**: Next **no hace mutaciones desde el servidor**. Toda mutación sale del navegador hacia `/api/v1` del mismo origen, desde un Client Component con `client.browser.ts` (`credentials: "same-origin"`), con `useActionState`/`useTransition` para el estado pendiente y los errores. Motivos:

- la API rechaza con `403` toda mutación autenticada por cookie sin `Origin` del mismo origen, y el `fetch` de Node de una Server Action no lo agrega;
- la cookie del refresh (`Path=/api/v1/auth/refresh`) nunca llega a Next, así que una Server Action no puede renovar un access vencido.

Costo aceptado: sin mejora progresiva sin JavaScript en los formularios. **Nunca** se resuelve relajando el chequeo de la API ni reenviando un `Origin` fabricado desde el servidor. Cambiarlo exige enmendar ADR-0048.

```ts
// features/alerts/components/cooldown-form.tsx — forma orientativa
"use client";
import { useActionState } from "react";
import { useRouter } from "next/navigation";
import { z } from "zod";
import { browserApi } from "@/lib/api/client.browser";   // 401 → refreshSession() y un reintento

const Input = z.object({
  ruleId: z.coerce.number().int().positive(),
  cooldownSeconds: z.coerce.number().int().min(60).max(86_400),   // la API valida igual
});

type State =
  | { status: "idle" } | { status: "success" }
  | { status: "error"; fieldErrors?: Record<string, string[]>; formError?: string };

export function CooldownForm({ ruleId }: { ruleId: number }) {
  const router = useRouter();
  const [state, submit, pending] = useActionState(async (_: State, form: FormData): Promise<State> => {
    const parsed = Input.safeParse({ ...Object.fromEntries(form), ruleId });
    if (!parsed.success) return { status: "error", fieldErrors: z.flattenError(parsed.error).fieldErrors };
    const r = await browserApi.patchRule(parsed.data);
    if (!r.ok) return problemToState(r.problem);       // 401 tras reintento → /login; 403/409/422 → mensaje
    router.refresh();
    return { status: "success" };
  }, { status: "idle" });
  // …
}
```

- La identidad sale siempre de la cookie que el navegador envía a la API, nunca de un `userId`, rol o permiso del formulario.
- No hay Server Actions que llamen a la API (ni para leer ni para mutar). Si alguna vez se usan para estado puramente local de Next, no tocan `/api/v1`.
- Doble envío: botón con `aria-disabled` mientras está pendiente. La API prefiere claves naturales a `Idempotency-Key` (`api-engineering-python-ts` §6); no inventes headers fuera del contrato.
- `useOptimistic` sólo en operaciones reversibles de bajo riesgo (preferencias de UI). **Nunca** en revisiones HITL, confirmación de `Accident`, permisos ni cambios de fuentes.
- Formularios: `label` asociado, errores con `aria-describedby`, `role="alert"` para el error general, foco al primer error.

## 7. Estado y navegación

| Estado | Dónde |
|---|---|
| Filtros, orden, cursor de paginación, pestañas compartibles | URL (`searchParams` validados con Zod en el servidor) |
| Datos del backend | Server Components; en vivo, el hook SSE con un único dueño |
| UI local (modal, drawer, borrador) | `useState`/`useReducer` |
| Tema | `localStorage` + `data-theme` (sin FOUC) y Context mínimo |
| Store global | No, hasta que haya un segundo consumidor real y aprobación |

- `<Link>` para navegar; `router.push/replace` como consecuencia de una acción. `?next=` en `/login` sólo acepta rutas relativas propias (sin `//`, sin esquema): evita open redirect.
- `error.tsx` por segmento + `global-error.tsx`; `not-found.tsx`; títulos únicos por página con `metadata` (los usa el anunciador de rutas para lectores de pantalla).

## 8. Sesión en el frontend

```ts
// proxy.ts — redirección optimista; la seguridad está en la API
import { NextResponse, type NextRequest } from "next/server";

export function proxy(req: NextRequest) {
  if (!req.cookies.has(ACCESS_COOKIE)) {      // "__Host-vaaet_at" en demo, "vaaet_at" en dev
    const login = new URL("/login", req.url);
    login.searchParams.set("next", req.nextUrl.pathname + req.nextUrl.search);
    return NextResponse.redirect(login);
  }
  return NextResponse.next();
}
export const config = {
  matcher: [
    "/((?!(?:login|session/refresh|compliance|api|[.]well-known)(?:/|$)|_next/|favicon[.]ico$|robots[.]txt$|sitemap[.]xml$).*)",
  ],
};
```

- `proxy.ts` sólo mira **presencia** de la cookie. La validez, el rol y los permisos salen de `GET /api/v1/auth/me` en el layout privado (`getMe`).
- Filtrar por permiso en `proxy.ts` exigiría llamar a la API en cada navegación: preferí hacerlo en el layout/página con `getMe` y el mapa de §3.
- `session/refresh` es la ruta cliente de renovación: hace `refreshSession()` y vuelve al `next` validado como ruta relativa del mismo origen, o va a `/login`. Antes de reabrir un `EventSource`, renová.
- Logout: el navegador llama a `POST /api/v1/auth/logout` (revoca en el servidor aunque el access haya vencido, `T31`) y redirige a `/login`.

## 9. Seguridad específica de Next

- Parches de Next/React al día (CVE-2025-55182 y el programa de releases de seguridad de Next); detalle en `web-rendering-architecture-react-next` §8.
- Env de servidor validado con Zod al arrancar (`js-project-configuration` §6). **Nombre pendiente**: `VAAET_API_INTERNAL_URL` (`docker-production-containers`) vs `VAAET_API_URL` (`typescript-engineering`); unificalo en `T30`/`T39` sin crear un tercero.
- `dangerouslySetInnerHTML` prohibido salvo HTML confiable o sanitizado; URLs que vienen de datos (enlaces a fuentes, al tag) validadas `https:` o relativas.
- CSP: la política y los headers los coordina Caddy/Next en `SPEC-11`; con nonces el render se vuelve dinámico (ya lo es en las rutas privadas). El script del tema entra por nonce o hash.
- Si alguna vez se usan Server Actions (no para la API, §6) y hay varias réplicas, fijá `NEXT_SERVER_ACTIONS_ENCRYPTION_KEY` igual en todas (secreto de runtime, no `NEXT_PUBLIC`).
- Con Server Actions y una sola instancia, la clave de cifrado de acciones cambia por build; si alguna vez hay varias réplicas, fijá `NEXT_SERVER_ACTIONS_ENCRYPTION_KEY` igual en todas (secreto de runtime, no `NEXT_PUBLIC`).

## 10. Observabilidad y despliegue

- `instrumentation.ts` con `onRequestError` que loguea a stdout en JSON (ruta, `routeType`, `digest`), sin cookies ni cuerpos. Sin Sentry/OTel hasta que se aprueben.
- El `digest` del error boundary se muestra como referencia de soporte.
- Imagen `output: "standalone"`, `node server.js`, usuario no root, **una instancia** detrás de Caddy (`docker-production-containers`). Health propio liviano si Compose lo necesita.

## 11. Pruebas (criterios de `SPEC-09`/`T31`)

| Nivel | Herramienta | Qué cubre |
|---|---|---|
| Unit | Vitest | `permissions.ts` (mapa ruta × permiso igual a `roles.md` §5), mappers, formateo de fechas/números, parseo de SSE y de `searchParams`, `problemToState`, validación de `?next=` |
| E2E | Playwright contra la API real de `SPEC-06` o un servidor stub del OpenAPI | Login OK y fallido (Problem sin trazas), logout que revoca, guardas para los 6 roles, `403`/`404`, `401` → `/login`, tema persistido, `prefers-reduced-motion`, `360×800` y `1280×800` sin scroll horizontal, AGPL visible |
| Accesibilidad | axe en Playwright + teclado | Foco visible, labels, contraste WCAG 2.2 AA (`design.md` §1, principio 4) |
| Seguridad | Playwright llamando a la API directo | Un rol sin permiso recibe `403` también fuera de la UI |

- Estados adversos obligatorios: API lenta, vacía, `401`, `403`, `404`, `409`, `422`, `500` y timeout.
- Componentes React con Testing Library o simulación de la API con MSW: sólo si se aprueban las dependencias.

## 12. Antipatrones

`"use client"` en toda la app · `fetch` disperso o tipos de la API a mano · Zod sobre cada respuesta duplicando el contrato · lógica de dominio o decisiones de estado en el frontend · Route Handlers bajo `/api` o como capa de servicios · leer o guardar tokens o cookies de autenticación en JS · Server Actions que llaman a la API · más de un refresh en vuelo entre pestañas · roles en lugar de permisos en las guardas · `proxy.ts` como única protección · relajar el chequeo de `Origin` · `useOptimistic` en HITL o `Accident` · subir clips a través de Next · open redirect en `?next=` · providers en el root sin necesidad · store global sin segundo consumidor · `next lint` · dependencias fuera de la lista sin aprobación · ocultar el aviso AGPL · sólo happy path.

## 13. Antes de construir una pantalla

¿Qué feature es y qué decide la API? · ¿Qué se renderiza en el servidor y qué isla necesita cliente? · ¿Qué permiso de `roles.md` §5 la habilita? · ¿Quién llama a la API (§2) y cómo pasa el `Origin` si muta? · ¿Qué vive en la URL? · ¿Qué pasa con `401`, `403`, `404`, `409`, `422`, `500`, timeout y vacío? · ¿Qué se puede mostrar antes (streaming)? · ¿Cuánto JS agrega (ECharts, canvas)? · ¿Es accesible con teclado y en `360px`? · ¿Tiene título? · ¿Qué llega al navegador? · ¿Cómo se prueba?
