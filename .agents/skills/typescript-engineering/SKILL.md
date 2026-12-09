---
name: typescript-engineering
description: Escribir, revisar y refactorizar el TypeScript de VAAET — el frontend vaaet-app/web en Next.js (App Router, TS estricto, Tailwind) planificado en SPEC-09/SPEC-10 como Frontend/BFF liviano que sólo consume /api/v1 y SSE — de forma profesional y concisa. Cubre tsconfig estricto para un proyecto compilado por Next (bundler, no type stripping), type vs interface, cliente generado desde OpenAPI en lugar de tipos a mano, uniones discriminadas para RFC 9457, estados de fuentes y eventos SSE con exhaustividad never, branded types para IDs, errores con cause y Result para fallas esperables de UI, Server vs Client Components, access JWT y refresh en cookies HttpOnly sin credenciales en JavaScript (ADR-0048), guardas por permiso sólo como UX, Bandeja HITL ciega, Canvas HUD a < 16 ms con requestAnimationFrame y estructuras O(1) por frame, SSE con reconexión y buffers acotados, tamaño y complejidad, y tooling (ESLint typescript-eslint, Playwright) con qué está decidido y qué requiere aprobación. Usala siempre que se escriba o revise .ts/.tsx, se diseñe una pantalla, hook, componente, cliente HTTP, manejo de SSE o canvas, se elija tsconfig/ESLint/librería JS, o se prepare trabajo de SPEC-09/SPEC-10, aunque no se diga "TypeScript".
---

# Ingeniería TypeScript en VAAET

Guía operativa para agentes. No reemplaza a `AGENTS.md`, ADR-0037, ADR-0040, `docs/application-architecture.md`, `docs/design.md` ni `docs/roles.md`; el stack canónico está en `docs/stack.md` y la estrategia de pruebas en `docs/testing.md`. Ante conflicto, mandan ellos. `SPEC-xx` y `Txx` son GitHub Issues (`gh issue view <n>`).

Prioridades: correctitud → seguridad → legibilidad → simplicidad → mantenibilidad → rendimiento medido → concisión.

## 0. Estado y condiciones de uso

- **Hoy no existe TypeScript en el repo.** `vaaet-app/` está reservado: no se crea código, `package.json` ni scaffolding hasta que el ticket de SPEC-09 lo habilite (`.claude/rules/app-boundary.md`; el hook `PreToolUse` bloquea la ruta). Si te piden código TS antes, detenete y pedí el ticket.
- Esta skill sirve ya para **revisar propuestas, redactar tickets y diseñar** el frontend; las reglas de §1–§12 aplican desde el primer commit de `vaaet-app/web`.
- Decidido en `docs/adr/0044-internal-layered-modular-architecture.md` §7 y §10: Node 26 LTS, pnpm, capas `app/` → `features/<dominio>/` → `components/ui/` y `lib/` (sin imports entre features), cliente `openapi-typescript` + `openapi-fetch`, Zod sólo para SSE y entradas no tipadas, Vitest, Playwright, ECharts. Las versiones exactas de Next, React y TypeScript se fijan en el lockfile al hacer el scaffold (`T30`). Cualquier otra dependencia requiere aprobación.

Antes de escribir, determiná: pantalla y rol(es) de `docs/design.md`; si es Server o Client Component; qué endpoint de `/api/v1` o canal SSE consume; tamaño de los datos (cajas por frame, filas de tablas, puntos de series).

## 1. Qué hace y qué no hace el frontend

ADR-0040 fija a Next.js como **Frontend/BFF liviano de UI**. De ahí salen reglas duras:

| Hace | No hace |
|---|---|
| SSR, enrutado, layout, tema, gráficos ECharts, `<canvas>` HUD, formularios | acceder a PostgreSQL, DVC, R2, Drive, rutas de artefactos o módulos Python |
| reenviar la cookie del access al backend desde Server Components para leer | lógica de negocio, SQL, umbrales, cálculo de estados o de features |
| ocultar navegación según el rol recibido del backend | ser la autoridad de autorización (el backend valida cada request) |
| mostrar errores RFC 9457 del backend | inventar códigos o mensajes de error de dominio |

Consecuencias prácticas: el estado de circulación (`Normal`, `Reduced`, `Congested`, `Accident`) llega del backend y la UI sólo lo presenta; `Accident` nunca se propone automáticamente en la UI (`RN-05`); la Bandeja HITL no debe recibir ni guardar la clase o probabilidades del MLP antes del `POST` de la decisión (el backend lo garantiza, y la UI no agrega campos que lo filtren por otro camino, como logs, `data-*` o caché del cliente).

## 2. tsconfig para un proyecto Next

Next compila con su bundler (SWC/Turbopack), no con type stripping de Node. Base recomendada, no decidida: exige TypeScript ≥ 5.8 (por `erasableSyntaxOnly`) y se ajusta al `tsconfig` que genere la versión de Next que fije el ticket de SPEC-09:

```jsonc
{
  "compilerOptions": {
    "target": "es2022",
    "lib": ["dom", "dom.iterable", "es2024"],
    "module": "esnext",
    "moduleResolution": "bundler",
    "jsx": "preserve",
    "strict": true,
    "noUncheckedIndexedAccess": true,
    "exactOptionalPropertyTypes": true,
    "noImplicitOverride": true,
    "noImplicitReturns": true,
    "noFallthroughCasesInSwitch": true,
    "noPropertyAccessFromIndexSignature": true,
    "verbatimModuleSyntax": true,
    "isolatedModules": true,
    "erasableSyntaxOnly": true,
    "noEmit": true,
    "skipLibCheck": true,
    "plugins": [{ "name": "next" }],
    "paths": { "@/*": ["./src/*"] }
  }
}
```

- `erasableSyntaxOnly` no es obligatorio para Next, pero lo mantenemos: prohíbe `enum`, `namespace` con runtime y parameter properties, que no aportan nada acá y complican compartir código con herramientas Node.
- `exactOptionalPropertyTypes` choca a veces con tipos de librerías; si un caso lo exige, resolvelo localmente, no apagando el flag.
- `noEmit`; el typecheck en CI es `tsc --noEmit` (o `next build`, que también lo corre). Node 26 LTS (`.nvmrc` y `engines`) y versión de TS fijada en el lockfile de `T30`.

## 3. Tipos

### 3.1 `type` vs `interface`

Regla del proyecto: `type` por defecto; `interface` sólo cuando algo se extiende o lo implementa una clase. Se verifica con `@typescript-eslint/consistent-type-definitions: ["error", "type"]`. Consistencia pesa más que la elección.

### 3.2 Los tipos del backend se generan, no se escriben

La fuente de verdad del contrato HTTP es el OpenAPI que exporta FastAPI (skill `monorepo-architecture-python-ts`, §contratos; ubicación recomendada `contracts/openapi/vaaet-api-v1.json`). Recomendación: `openapi-typescript` para generar tipos y `openapi-fetch` como cliente fino; la decisión es del ticket de SPEC-09. Reglas:

- Prohibido copiar a mano un tipo de respuesta de la API. Si falta en el OpenAPI, se arregla en el backend.
- Los archivos generados no se editan; CI regenera y falla ante drift.
- Los tipos generados son sólo de compilación. Validá en runtime lo que llega por canales no tipados por el cliente: eventos SSE, `localStorage`, parámetros de URL. Con una librería de esquemas (Zod/Valibot, dependencia a aprobar) o con un parser manual chico si son pocos casos.

### 3.3 Uniones discriminadas y exhaustividad

```ts
export function assertNever(value: never, message = "Caso no contemplado"): never {
  throw new Error(`${message}: ${JSON.stringify(value)}`);
}

type StreamEvent =
  | { readonly type: "frame_overlay"; readonly frameIndex: number; readonly boxes: readonly Box[] }
  | { readonly type: "window_closed"; readonly windowStart: string; readonly state: TrafficState; readonly confidence: number }
  | { readonly type: "alert"; readonly alertId: AlertId; readonly severity: Severity };

function handle(event: StreamEvent): void {
  switch (event.type) {
    case "frame_overlay": return hud.push(event);
    case "window_closed": return panel.update(event);
    case "alert": return alerts.prepend(event);
    default: return assertNever(event);   // un evento nuevo rompe el typecheck
  }
}
```

Los nombres reales de eventos y campos salen del contrato SSE de SPEC-07; el ejemplo es ilustrativo. Además, `@typescript-eslint/switch-exhaustiveness-check` en error.

### 3.4 Constantes, `satisfies` y branded types

```ts
export const TRAFFIC_STATE_TONE = {
  Normal: "success",
  Reduced: "warning",
  Congested: "danger",
  Accident: "critical",
} as const satisfies Record<TrafficState, Tone>;   // falta o sobra un estado → error
```

- Uniones de string + objetos `as const` en lugar de `enum`.
- Branded types sólo para IDs que se confunden en la misma firma (`SourceId`, `ContinuityId`, `WindowId`); se crean en un único punto (el adaptador del cliente), no con `as` repartidos.
- `readonly` en props y parámetros; `toSorted`/`toReversed`/`with` en lugar de mutar; `structuredClone` si hace falta copia profunda.
- `any` prohibido; `as` sólo localizado y con comentario de por qué el compilador no puede inferirlo.

## 4. Errores

- El backend responde errores RFC 9457. Modelalos como una unión a partir del tipo generado y un único `parseProblem(response)` en el cliente.
- Fallas esperables de UI (validación de formulario, 403, 409 al guardar una decisión HITL ya registrada, sesión expirada) → `Result` en el retorno del cliente o estado de formulario; la pantalla decide qué mostrar.
- Fallas inesperadas (red caída, 5xx, bug) → `throw` con `cause` y las atrapa el `error.tsx` del segmento. Un `401` se maneja en un único lugar: renovar una vez y, si falla, `/login`.
- Mensajes al usuario en español, sin trazas ni detalles internos; el `detail` del backend ya viene saneado.
- `catch` sólo para traducir, recuperar o limpiar; nunca vacío; preservar `cause`.

```ts
export type ApiResult<T> =
  | { readonly ok: true; readonly value: T }
  | { readonly ok: false; readonly problem: Problem };
```

## 5. Componentes, estado y sesión

- **Server Components por defecto**; `"use client"` sólo donde hay interacción, canvas, SSE o estado del navegador. Nunca importes en un Client Component un módulo que lea la cookie o variables privadas (usá `server-only`).
- Sesión: access JWT EdDSA y refresh opaco rotado, ambos en cookies `HttpOnly`, `Secure`, `SameSite=Strict` emitidas por la API (ADR-0048). Las guardas usan los permisos de `/api/v1/auth/me`. El JavaScript del navegador nunca lee ni guarda tokens (ni `localStorage` ni estado). Las mutaciones van del navegador directo a `/api/v1` con `credentials: "same-origin"`, nunca por Server Actions ni Route Handlers que reenvíen (ADR-0048 §4). Ante un `401`: un único `POST /api/v1/auth/refresh` serializado entre pestañas y un reintento; si falla, `/login`.
- Variables `NEXT_PUBLIC_*` son públicas: sólo la URL base de la API y flags no sensibles.
- Guardas de rol (6 roles de `docs/roles.md`) en `middleware`/layout para UX: redirigen o muestran `403 Acceso restringido`. La autorización real es del backend; un test E2E verifica que un rol sin permiso recibe 403 también llamando a la API directamente.
- Estado: servidor como fuente de verdad; estado local mínimo; sin store global hasta que haya un segundo consumidor real.
- Funciones puras (formateo, escalas, mapeos de evento a dibujo) en módulos `.ts` sin React, testeables sin DOM.

Patrones de cliente HTTP, SSE y canvas en `references/nextjs-bff.md`.

## 6. Rendimiento: Canvas HUD, SSE y tablas

Requisito de SPEC-10: alternar el HUD (interruptor o tecla `H`) en < 16 ms sin pausar el video.

- Dibujá en `requestAnimationFrame`, leyendo el último overlay desde un `ref`; los eventos SSE escriben en el ref, **no** en estado de React (un `setState` por frame re-renderiza el árbol a 30 Hz).
- Alternar el HUD cambia visibilidad del canvas (o limpia y deja de dibujar); no desmonta el video ni el canvas.
- Por frame: O(cajas). Índices `Map<TrackId, ...>`, nada de `find`/`includes` dentro del loop de dibujo, y sin crear objetos por caja si se puede evitar.
- Buffers acotados: un ring buffer de overlays por frame y un tope de alertas en memoria; nada que crezca sin límite durante una sesión larga de monitoreo.
- Sincronización video ↔ overlay por `frameIndex`/tiempo del video, no por hora de llegada del evento.
- Tablas grandes (historial, ventanas): paginación del backend; virtualización sólo si se mide el problema.
- Gráficos: unidad, período, filtros, definición de `contracts/metrics.yml`, frescura y separación **observado vs estimado** (`docs/analytics-architecture.md`); tabla alternativa accesible.

Patrones O(n²) en TS: `find` dentro de `map` → `Map` previo; `reduce` con spread del acumulador → `new Map(...)`; `includes` en loop → `Set`; `shift()` en colas → índice de lectura. Medí con el profiler del navegador antes de optimizar.

## 7. Asincronía

- `AbortController` en todo `fetch` iniciado desde un efecto y en el `EventSource`; cerrar en el cleanup de `useEffect`.
- Timeouts con `AbortSignal.timeout(ms)` combinados con `AbortSignal.any` (verificá soporte del navegador objetivo).
- Nada de `array.forEach(async ...)`; `Promise.all` para independientes, `allSettled` para parciales.
- `@typescript-eslint/no-floating-promises` y `no-misused-promises` en error.
- SSE: reconexión con backoff acotado e indicador visible (`LIVE` / reconectando); al reconectar, pedí el estado actual en lugar de reproducir todo lo perdido.

## 8. Estructura y tamaño

```
vaaet-app/web/src/
├── app/                 # rutas App Router por pantalla de docs/design.md
├── components/ui/       # primitivos del design system (SPEC-09)
├── features/<dominio>/  # monitor, hitl, alerts, sources, analytics, ml, admin: componentes + hooks + lógica pura
├── lib/api/             # cliente generado + adaptador (Problem, Result, branding, 401)
└── lib/                 # utilidades transversales de verdad (formato, tiempo)
```

- Por feature, no por tipo técnico global; sin barrels que reexporten todo; sin ciclos.
- Límites: archivo ≤ 400 líneas (objetivo) / 1000 (máx.); función o componente ≤ 40 / 80 líneas; ≤ 3 parámetros posicionales (después, un objeto de opciones); anidamiento ≤ 3; complejidad cognitiva ≤ 15. ESLint los verifica (`max-lines`, `max-params`, `max-depth`, y `sonarjs/cognitive-complexity` si se aprueba el plugin).
- Partí por responsabilidad: tipos/esquemas, lógica pura, hooks, presentación.

## 9. Estilo

- `const` por defecto; sin `var`; funciones nombradas para módulo, flechas para callbacks chicos.
- Objetos de opciones en lugar de booleanos posicionales.
- Fechas: el backend envía UTC ISO-8601; formateá con `Intl.DateTimeFormat("es-AR", { timeZone })` usando la zona que fije el contrato, nunca la del navegador por accidente. Números con `Intl.NumberFormat("es-AR")` y `tabular-nums` (`docs/design.md`).
- Identificadores en inglés; comentarios en español rioplatense formal, sólo para el porqué. Textos de UI en español.
- Sin `console.log` en código entregado; errores reportados por el borde.

## 10. Tests

- E2E con Playwright (elegido en el issue de SPEC-09, #54; todavía no figura en `docs/testing.md`, que se actualiza cuando el ticket lo implemente): login, guardas por rol, tema, teclado, responsive, `/compliance`, HUD con tecla `H`, HITL sin sesgo. Contra el backend real o un stub derivado del OpenAPI.
- Lógica pura (formateo, mapeo de eventos, escalas del canvas) con tests unitarios sin DOM; el runner (Vitest u otro) se decide en el ticket.
- Accesibilidad: axe en E2E sobre cada pantalla (ver skill `production-readiness-audit`).
- No testear clases CSS internas; testear comportamiento observable.

## 11. Tooling

| Herramienta | Estado |
|---|---|
| Next.js App Router + TS estricto + Tailwind | decidido (`docs/stack.md`, ADR-0040; Tailwind en SPEC-09) |
| Playwright (E2E + axe) y Vitest (lógica pura) | decidido (ADR-0044 §7, `docs/testing.md`) |
| ESLint con `typescript-eslint` `strictTypeChecked` | recomendado; config base en `references/tooling.md` |
| Generador OpenAPI (`openapi-typescript` + `openapi-fetch`) | decidido (ADR-0044 §7) |
| Zod para SSE y entradas no tipadas | decidido (ADR-0044 §7); no Valibot |
| `eslint-plugin-sonarjs`, `knip`, `dependency-cruiser`, Biome | propuestas; sólo con un problema medido |
| pnpm + Node 26 LTS, `pnpm-lock.yaml` en `vaaet-app/web` | decidido (ADR-0044 §10); `pnpm install --frozen-lockfile` en CI; no npm ni yarn |
| ESLint `no-restricted-imports` para las capas | decidido (ADR-0044 §12) |
| `p-limit`, Piscina, `worker_threads` | no aplican: el frontend no hace trabajo masivo ni CPU pesado |

## 12. Antipatrones específicos

Código en `vaaet-app/` sin ticket · tipos de la API escritos a mano · lógica de estados, umbrales o features en el frontend · proponer `Accident` automáticamente · exponer la salida del MLP en la Bandeja HITL antes del `POST` · token en `localStorage` o accesible desde JS · confiar en las guardas de rol del frontend como seguridad · `setState` por frame de video · `find`/`includes` dentro del loop de dibujo · buffers SSE sin tope · `EventSource` o `fetch` sin cleanup · `any` o `as` para callar errores · `enum` · `switch` sin `never` · `forEach(async)` · promesas flotantes · barrels globales · `NEXT_PUBLIC_` con datos sensibles · fechas en la zona del navegador sin querer · gráficos sin unidad, definición ni separación observado/estimado · `console.log` en producción.

## 13. Definition of Done

Complementa (no reemplaza) las convenciones y la validación de `AGENTS.md`.

- `tsc --noEmit`, lint, tests unitarios y Playwright aplicables en verde; cliente regenerado sin drift.
- 0 `any`; `as` localizados; uniones con `never`; tipos de API generados.
- Sin acceso a infraestructura desde el frontend; autorización verificada también del lado del backend.
- HUD y SSE con cleanup, buffers acotados y costo O(cajas) por frame.
- Accesibilidad y tokens de `docs/design.md` respetados; textos en español.
- `CHANGELOG.md` bajo `## [Sin publicar]` y docs afectadas sincronizadas.

## Referencias del skill

- `references/nextjs-bff.md` — cliente HTTP con `Problem`/`Result`, sesión, SSE con reconexión y Canvas HUD con `requestAnimationFrame`.
- `references/tooling.md` — ESLint base, scripts de CI y chequeo de drift del OpenAPI.
