---
name: web-rendering-architecture-react-next
description: Decidir, implementar y revisar la estrategia de rendering y performance de vaaet-app/web (Next.js 16 App Router, React 19.2, bloqueado hasta T30) — tabla por ruta (/login, /compliance, /monitor, /alerts, /sources, /hitl, /analytics, /ml, /admin) con generación, caché, entrega, interactividad y fallback para una app privada autenticada servida por una sola instancia standalone detrás de Caddy, sin CDN ni SEO salvo /compliance; Server Components por defecto con islas "use client" (canvas HUD, SSE, ECharts, filtros); cacheComponents/"use cache" sólo para datos públicos y nunca para datos por usuario o HITL; streaming con Suspense y skeletons de geometría final; hydration mismatches (fechas, zona horaria, tema sin FOUC); waterfalls; INP del HUD < 16 ms; Cache-Control private/no-store; seguridad de RSC/Server Actions y parches (CVE-2025-55182); medición en laboratorio con Playwright. Indica qué no aplica (CDN, ISR por webhook, edge, cache handler compartido, Astro/SPA) y sus disparadores. Usala siempre que se elija cómo renderizar una ruta o componente, se agregue Suspense, loading.tsx, "use cache", "use client", next/dynamic, se diagnostique lentitud, parpadeo o mismatch, o se toque T30, T31, SPEC-09 o SPEC-10, aunque no se diga "rendering".
---

# Arquitectura de rendering y performance de `vaaet-app/web`

Guía operativa para agentes, derivada de SKL-FE-ARCH-002 v3.0 y adaptada al repo. No reemplaza a [ADR-0044](../../../docs/adr/0044-internal-layered-modular-architecture.md) §7 y §9, [ADR-0046](../../../docs/adr/0046-stateful-opaque-sessions-and-permission-catalog.md) §3, [ADR-0048](../../../docs/adr/0048-hybrid-asymmetric-jwt-and-rotating-refresh.md), [`docs/design.md`](../../../docs/design.md), [`application-architecture.md`](../../../docs/application-architecture.md) ni a `SPEC-09` (#54), `SPEC-10`, `T30` (#87) y `T31` (#88): ante conflicto, mandan ellos.

Prioridades: correctitud → seguridad → UX operativa (monitoreo y HITL) → accesibilidad → rendimiento → simplicidad.

Skills hermanas: `nextjs-frontend-engineering` (estructura, capa de datos, mutaciones), `typescript-engineering` (lenguaje, SSE y canvas en `references/nextjs-bff.md`), `js-project-configuration` (toolchain, env), `auth-hybrid-jwt-refresh-python-ts` (cookies, renovación y `Origin`), `api-engineering-python-ts` (contrato, SSE del backend), `docker-production-containers` (imagen `standalone`, Caddy).

## 0. Estado y condiciones de uso

- `vaaet-app/web` **no existe** hasta `T30`. Antes, esta skill sólo sirve para planificar o revisar documentos; no crees archivos ahí (`AGENTS.md`, hook `PreToolUse`).
- Baseline esperado: Next.js 16 App Router, React 19.2, TypeScript estricto, Node 26 LTS, pnpm. Las versiones exactas se fijan en el lockfile de `T30`; verificá la versión real antes de usar una API de esta guía.
- **`cacheComponents` no está decidido.** Activarlo cambia el modelo (todo dinámico salvo `"use cache"`, acceso a `cookies()` fuera de `<Suspense>` falla el build). Decidilo en `T30` y dejalo escrito en el PR; esta guía da el código para ambos modelos cuando difieren.
- Cualquier librería que no esté en la lista de ADR-0044 §7 (`@tanstack/react-virtual`, `web-vitals`, Lighthouse CI, `@next/bundle-analyzer`, `size-limit`, MSW, etc.) **requiere aprobación** y registro en `docs/governance/third-party-licenses.md`.

## 1. Contexto fijo de VAAET (no lo re-derives)

| Eje | Valor en VAAET | Consecuencia |
|---|---|---|
| Contenido | Privado y autenticado, salvo `/login` y `/compliance` | Casi todo es dinámico por request; no hay contenido compartido cacheable entre usuarios |
| SEO | Sin indexación (app interna/demo); `/compliance` es pública pero no busca ranking | `noindex` en rutas privadas no es control de acceso; no optimices para buscadores |
| Hosting | Una instancia Next `standalone` detrás de Caddy en una EC2 (perfil `demo`); `rewrites` en desarrollo | Sin CDN ni edge; la caché de Next es local y alcanza; no hay cache handler compartido |
| Datos | API FastAPI en el mismo host (`/api/v1`, same-origin); la API ya tiene LRU de 300 s para ROLAP | No agregues una segunda caché de datos en Next; el render va donde están los datos (mismo host) |
| Frescura | Monitoreo en vivo por SSE (HUD con latencia de un segmento, ~60 s); HITL y alertas por request | Datos en vivo = cliente (SSE); el servidor renderiza el shell y el estado inicial |
| Interactividad | Alta en `/monitor` (video + canvas + SSE) y `/hitl`; media en tablas y tableros | Islas cliente grandes pero acotadas; el resto Server Components |
| Usuarios | Pocos (cátedra y operadores de la demo), escritorio y móvil `360px` | Sin datos de campo representativos (CrUX vacío); medición en laboratorio |

## 2. Reglas duras

- Estrategia explícita por ruta o subárbol (§3); nada de "todo CSR" ni "todo SSR" por dogma.
- **Ningún dato por usuario, por rol o de HITL en una caché compartida** (`"use cache"` sin `: private`, `fetch` con `force-cache`, `Cache-Control: public`). La Bandeja HITL tiene muestreo ciego (ADR-0044 §9, `VAAET_HITL_BLIND_RATE`): una caché filtrada puede mostrarle la predicción al revisor.
- `"use client"` en las hojas: `MonitorPlayer`, `HudCanvas`, `LiveIndicator`, filtros, formularios, gráficos ECharts. Nunca en `layout.tsx` ni en páginas enteras.
- Props servidor → cliente: DTO mínimos ya mapeados; nunca la respuesta completa de la API si el componente usa tres campos. Lo que cruza la frontera llega al navegador.
- Módulos que leen la cookie o la URL interna de la API llevan `import "server-only"`.
- Fetches independientes en paralelo; un dato lento nunca bloquea el `AppShell` (layouts sin `await` de datos lentos).
- Sin hydration mismatches conocidos; `suppressHydrationWarning` sólo en `<html>` (tema) o en un texto puntual de fecha.
- Next y React con el último parche de seguridad (§8). RSC es superficie de ataque del servidor aunque no haya Server Actions.
- Respuestas autenticadas: `Cache-Control: private, no-cache` o `no-store`; un test lo verifica (§9).

## 3. Tabla de estrategia por ruta (propuesta para `T30`/`T31`/`SPEC-10`)

| Ruta | Generación | Caché | Entrega | Interactividad | Fallback |
|---|---|---|---|---|---|
| `/login` | Estática (shell) | Asset estático | HTML completo | Formulario (funciona sin JS si la mutación lo permite, ver `nextjs-frontend-engineering` §6) | Error RFC 9457 en `ErrorBanner` |
| `/compliance` | Server Component; datos de `GET /api/v1/meta/compliance` | Público: candidato a `"use cache"` con `cacheLife("hours")` si `cacheComponents` está activo; el tag y la licencia cambian sólo con un deploy | Streaming del bloque de datos | Ninguna | Si la API no responde, mostrar licencia `AGPL-3.0-only` y enlace al repo embebidos en build, nunca una página vacía (requisito de ADR-0022) |
| `AppShell` (layout privado) | Server Component | Sin caché compartida; `/auth/me` deduplicado por request con `React.cache` | Shell inmediato; navegación filtrada por permisos | Drawer móvil, toggle de tema (islas) | `401` → `/login`; `/auth/me` caído → error boundary del segmento |
| `/monitor/[sourceId]` | Server Component para metadatos de la fuente; isla cliente para video + canvas + SSE | Ninguna (estado vivo) | Shell + `<Suspense>` del panel de estado inicial | Alta: `HudCanvas`, `useStreamEvents` | SSE caído → indicador `Reconectando` y último estado con marca de antigüedad; nunca un estado inventado |
| `/alerts`, `/sources` | Dinámica por request | Ninguna en Next | Tabla en `<Suspense>` con skeleton de filas | Filtros en la URL; acciones puntuales | Error local de la tabla con reintento |
| `/hitl` | Dinámica por request | **`no-store`** | Ítem siguiente en `<Suspense>` | Formulario de revisión | Cola vacía → `EmptyState`; conflicto `409` → recargar el ítem |
| `/analytics`, `/ml` | Dinámica por request (la API cachea ROLAP 300 s) | Ninguna en Next | Cada tarjeta/gráfico en su `<Suspense>` por unidad de significado | ECharts en islas cargadas con `next/dynamic` | Tarjeta con error propio; el resto del tablero sigue |
| `/admin/*` | Dinámica por request | Ninguna | Página completa | Formularios | `403` claro |

- La tabla es propuesta: los tickets fijan rutas y permisos. Cambiala en el mismo PR que cambia una ruta.
- Mejora de *frescura* de datos que no son en vivo: después de una mutación propia se refresca (`router.refresh()` o `refresh()` en una Server Action); no hay `revalidateTag` porque no hay datos cacheados que invalidar.

## 4. Server/Client, Suspense y streaming

- Composición: un Client Component recibe Server Components como `children` (por ejemplo, el `Drawer` cliente envuelve la navegación renderizada en el servidor).
- Boundaries por unidad de significado (estado de la fuente, tabla de alertas, cada KPI), no por componente; evitá el efecto "palomitas".
- Skeletons con la geometría final (filas de `DataTable` con su alto, `MetricCard` con su tamaño, contenedor del video con `aspect-ratio`) → CLS ≈ 0. `docs/design.md` define `Skeleton`.
- `loading.tsx` envuelve la página entera y el status ya sale `200`: para rutas con recurso por id (`/monitor/[sourceId]`), resolvé la existencia **antes** del límite para que `notFound()` dé un `404` real.
- `error.tsx` por segmento para fallas inesperadas (con `reset()`); los errores esperables (`403`, `404`, `409`, `422`) se manejan en la página o en la capa de datos, no con boundaries.
- `useSearchParams` en un Client Component dentro de una ruta estática exige un `<Suspense>` alrededor.
- Navegación: `useTransition` mantiene la vista anterior al cambiar filtros; `<Link prefetch={false}>` en listados largos de alertas o fuentes.

```tsx
// app/(app)/monitor/[sourceId]/page.tsx — forma orientativa
import { Suspense } from "react";
import { notFound } from "next/navigation";

export default async function MonitorPage({ params }: { params: Promise<{ sourceId: string }> }) {
  const { sourceId } = await params;
  const source = await getSource(sourceId);          // capa de datos server-only; 404 → null
  if (!source) notFound();                           // antes de cualquier streaming
  return (
    <MonitorLayout title={source.name}>
      <MonitorPlayer sourceId={source.id} streamUrl={source.playbackUrl} />  {/* "use client" */}
      <Suspense fallback={<StatusPanelSkeleton />}>
        <InitialStatus sourceId={source.id} />       {/* Server Component: último minuto persistido */}
      </Suspense>
    </MonitorLayout>
  );
}
```

## 5. Datos sin waterfalls

- `Promise.all` para lecturas independientes; empezar la promesa arriba y consumirla abajo con `use()` dentro de `<Suspense>` cuando el dato es lento.
- `/auth/me` se pide una vez por request (`React.cache`) y alimenta el `AppShell` y las guardas; no lo repitas por componente.
- Si una sección es lenta porque la consulta lo es, el arreglo va en la API o en PostgreSQL (`postgresql-engineering`), no en una caché de Next que oculte el problema.

## 6. Hidratación

| Causa típica en VAAET | Solución |
|---|---|
| Timestamps de telemetría y alertas formateados con la zona del servidor vs. la del navegador | `Intl.DateTimeFormat` con `timeZone` y `locale` explícitos (`es-AR`), iguales en ambos lados. **La zona de visualización no está decidida** (UTC vs. `America/Argentina/Buenos_Aires`): fijala en `T30` y usala en un único helper de `lib` |
| Tema claro/oscuro (requisito sin FOUC de `SPEC-09`) | Script inline mínimo en `<head>` que setea `data-theme` antes de pintar + `suppressHydrationWarning` sólo en `<html>`. Si usás CSP con nonce o hash, ese script entra en la política |
| `Date.now()`, "hace N minutos", frescura de `MetricCard` | Calcular en el servidor y pasar como prop, o renderizar en el cliente después de montar |
| `matchMedia`, `localStorage`, `prefers-reduced-motion` en render | `useSyncExternalStore` con `getServerSnapshot`, o leer en un efecto |
| IDs para `aria-*` | `useId` |
| HTML inválido (tablas mal anidadas en `DataTable`) | Corregir el markup |

## 7. JavaScript, INP y el HUD

- Requisito de `SPEC-10`: alternar el HUD (interruptor o tecla `H`) en **< 16 ms** sin pausar el video. Las reglas de dibujo (rAF, refs, ring buffer, nada de `setState` por cuadro) están en `typescript-engineering` §6 y `references/nextjs-bff.md`; no las dupliques.
- ECharts es pesado: importalo con `next/dynamic` y un `loading` que reserve el alto del gráfico, sólo en las rutas que grafican. Importá los módulos de ECharts que se usan, no el paquete completo, si la versión lo permite.
- React Compiler: habilitarlo se decide en `T30`. Sin él, `useMemo`/`useCallback` sólo con evidencia del profiler.
- Tablas: paginación keyset del backend (`DataTable`); virtualización sólo si se mide un problema, y con dependencia aprobada.
- Fuentes Geist y Geist Mono con `next/font` (self-hosted, `display: swap`); nada de fuentes externas.
- Sin terceros: no hay analytics ni tag managers. Agregar cualquiera es decisión de producto y de licencias.
- `<Activity mode="hidden">` puede conservar el estado de pestañas del tablero; no lo uses para el video en vivo (seguiría consumiendo SSE).

## 8. Seguridad de la frontera servidor–cliente

- **Parches**: React Server Components tuvo una vulnerabilidad crítica de ejecución remota en diciembre de 2025 (CVE-2025-55182) que afectaba aunque no se usaran Server Actions y sólo se mitigaba actualizando. Política propuesta: Next y React en el último parche; severidad crítica en ≤ 48 h, con bot de dependencias y cooldown según `js-project-configuration` §4 (el cooldown no aplica a un parche de seguridad crítico verificado).
- Server Actions y Route Handlers son endpoints públicos: autenticación (cookie reenviada), autorización en la API y validación de input en cada uno (`nextjs-frontend-engineering` §6).
- `NEXT_PUBLIC_*`: ninguna prevista. La web no tiene secretos que conocer.
- JSON-LD no aplica. Si se inyecta estado propio en un `<script>`, escapá `<`.
- `robots.ts` con `disallow` para rutas privadas es higiene, no control de acceso.

## 9. Caché HTTP y medición

| Recurso | Header |
|---|---|
| `/_next/static/*` (con hash) | `public, max-age=31536000, immutable` (Next lo pone solo) |
| HTML y RSC de rutas autenticadas | `private, no-cache` (permite bfcache) |
| `/hitl` y cualquier respuesta con datos de revisión | `no-store` |
| `/compliance` | Puede ser `public` con `max-age` corto; nunca con datos de sesión |

- Caddy no cachea respuestas: no hay riesgo de *cache poisoning* RSC/HTML mientras no se agregue un CDN. Agregarlo es disparador (§11).
- **Test obligatorio** (Playwright o Vitest contra `next start`): las rutas autenticadas no devuelven `public` ni `s-maxage`.
- Medición: sin tráfico real, los Core Web Vitals de campo no son representativos. Usá **Playwright** (ya decidido) en `360×800` y `1280×800` con CPU limitada para detectar regresiones de LCP, CLS y del toggle del HUD; umbrales "good" de referencia: LCP ≤ 2,5 s, INP ≤ 200 ms, CLS ≤ 0,1. RUM propio (`useReportWebVitals` → endpoint) exigiría un endpoint nuevo en la API: propuesta, no requisito.
- `Server-Timing` en la API (no en Next) muestra si domina la base o el render.

## 10. Lo que no aplica hoy

| Patrón | Por qué no | Disparador para reconsiderar |
|---|---|---|
| CDN, `s-maxage`, `stale-if-error`, `Vary` para RSC | Una instancia detrás de Caddy, sin CDN | Poner Cloudflare/CloudFront delante (ADR) |
| ISR / `revalidateTag` por webhook | No hay CMS ni contenido público cambiante | Contenido público editable |
| `"use cache: remote"`, cache handler compartido, `deploymentId` | Una sola instancia | Más de una réplica de `web` |
| Edge runtime, regiones | Datos y app en el mismo host | Usuarios en otra región con latencia medida |
| Speculation Rules, prerender | App privada con datos sensibles y acciones con efectos | — |
| Astro/islands, SPA Vite, Qwik | Framework decidido (ADR-0044 §7) | ADR nuevo |
| `next/image` con `remotePatterns` | Sin imágenes remotas previstas (isotipo SVG local) | Miniaturas de clips servidas por la API |

## 11. Disparadores para un ADR o una decisión explícita

Activar `cacheComponents` · agregar un CDN o una segunda réplica de `web` · cachear cualquier dato autenticado en Next · agregar RUM o un endpoint de métricas del navegador · agregar una dependencia de performance o testing fuera de la lista · cambiar la topología same-origin · servir video o miniaturas desde Next en lugar de la API/Caddy.

## 12. Antipatrones

`"use client"` en layouts o páginas · datos por usuario o HITL en `"use cache"` o `force-cache` · `cookies()` dentro de una función cacheada · `await` de datos lentos en el layout · fetch dinámico fuera de `<Suspense>` con `cacheComponents` · `loading.tsx` en rutas que necesitan `404` real · skeletons con otra geometría · fechas sin zona explícita · `suppressHydrationWarning` global · `setState` por cuadro en el HUD · ECharts importado completo en el bundle inicial · segunda caché de datos que duplica la LRU de la API · `public` en HTML autenticado · Next/React sin parches · optimizar sin medir · traer recetas de CDN/edge/multi-réplica a una instancia única.

## 13. Definition of Done

- Tabla de §3 actualizada para las rutas tocadas.
- Server Components por defecto, islas mínimas, `server-only` donde corresponde, DTO mínimos.
- Sin waterfalls; layouts sin datos lentos; `<Suspense>` con skeleton de geometría final; `404` resuelto antes del streaming.
- Sin mismatches: fechas con zona y locale explícitos; tema sin FOUC.
- Ningún dato autenticado en caché compartida; test de `Cache-Control` en verde.
- HUD < 16 ms verificado en Playwright; ECharts cargado bajo demanda.
- Next/React en el último parche; dependencias nuevas aprobadas.
- No se reportan mediciones manuales (dispositivo real, red móvil) como ejecutadas si no lo fueron.
