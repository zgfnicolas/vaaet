---
name: semantic-html-seo-a11y
description: Implementar y revisar HTML semántico, accesibilidad WCAG 2.2 AA (baseline de docs/design.md) y la política de indexación de vaaet-app/web (SPA React con Vite, ADR-0049; bloqueado hasta T30) — landmarks, un h1, encabezados, enlaces vs botones, formularios accesibles, patrones APG (diálogo, drawer, tabs, combobox, tabla de datos), live regions para SSE y alertas, video con canvas HUD y gráficos ECharts con alternativa en tabla, foco en cambios de ruta, status HTTP reales emitidos por la API (404, 403, 401 → /login) y traducidos a vistas por la SPA, y una app privada que no se indexa: noindex en todo (incluidas /login y /compliance, por decisión), autenticación en lo privado, robots.txt que bloquea todo, sin sitemap ni datos estructurados. Indica qué no aplica (slugs con historial, facetas, hreflang, rich results, migraciones SEO) y sus disparadores. Usala siempre que se escriba o revise markup, un componente interactivo, un formulario, metadata, robots, status de una ruta o una auditoría de accesibilidad de vaaet-app/web, aunque no se diga "accesibilidad" o "SEO".
---

# HTML semántico, accesibilidad e indexación en `vaaet-app/web`

Guía operativa para agentes, derivada de SKL-WEB-SEO-A11Y-001 v2.0 y adaptada al repo. No reemplaza a [`docs/design.md`](../../../docs/design.md) (baseline de accesibilidad y componentes), [ADR-0022](../../../docs/adr/0022-agpl-public-demo-path.md) (visibilidad de `/compliance`), [ADR-0046](../../../docs/adr/0046-stateful-opaque-sessions-and-permission-catalog.md) §3, [ADR-0049](../../../docs/adr/0049-django-ninja-react-spa-and-django-sessions.md) ni a `SPEC-09` (#54), `T30` (#87) y `T31` (#88).

Prioridades: correctitud → accesibilidad → contenido → privacidad de rutas → rendimiento. En VAAET el SEO es casi todo **no indexar**.

Skills hermanas: `ux-laws-react` (comportamiento y feedback), `tailwind-shadcn-design-system` (foco, targets y estados visuales), `react-interface-engineering` (rutas, estados de vista, guardas), `web-compliance-readiness` (AGPL y privacidad).

## 0. Contexto fijo

| Aspecto | Valor |
|---|---|
| Páginas públicas | `/login` y `/compliance` (`design.md` §9) |
| Indexación deseada | **Ninguna**, tampoco `/compliance` (`design.md` §9, decidido el 2026-12-08: AGPL exige acceso al código desde la interfaz, no indexación; una demo temporal en plan Free no debe atraer bots ni quedar indexada tras el teardown). El enlace a la demo puede ir en el README |
| Idioma | Sólo `es-AR`; sin i18n ni `hreflang` (`SPEC-09`) |
| URLs | Rutas fijas por pantalla y recursos por id (`/monitor` con la fuente en la URL; la forma exacta se fija en `T32`); no hay contenido editorial con slugs |
| Baseline de accesibilidad | WCAG 2.2 AA (`design.md` §1, principio 4) |
| Marco legal | Ley 26.653 (Argentina) aplica al sector público y entidades alcanzadas: si VAAET se despliega para un organismo público, pasa a ser obligatoria ⚖️ |

## 1. Reglas duras

- Elemento nativo primero: `<a href>` navega, `<button>` ejecuta, `<label>` nombra, `<table>` para datos tabulares. ARIA sólo sin semántica nativa, y entonces con todo el comportamiento de teclado del patrón APG.
- `<html lang="es-AR">`; un `<main>`; un `<h1>` por página; encabezados sin saltos al bajar.
- Todo control con nombre accesible, operable por teclado, foco visible y no tapado.
- **Contenido privado → autenticación** (la API devuelve `401`/`403`), nunca sólo `robots.txt` o `noindex`.
- Status reales: recurso inexistente → `404`; sin sesión → redirección a `/login`; sin permiso → vista `403` (status `403` cuando la ruta lo pueda emitir). Nunca `200` con "no encontrado".
- Fuera de producción (desarrollo, ensayos): `X-Robots-Tag: noindex, nofollow` en todo.
- El aviso `AGPL-3.0-only`, el enlace al tag fuente y la atribución a Ultralytics son contenido visible y accesible en `/login`, `/compliance` y el pie del `AppShell` (no en una imagen, no sólo en un tooltip).

## 2. Semántica del `AppShell` y las pantallas

```tsx
<body>
  <a href="#contenido" className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2">
    Saltar al contenido principal
  </a>
  <header>{/* topbar 56 px: tema, indicador LIVE, rol activo */}</header>
  <nav aria-label="Principal">{/* ítems por permiso; el activo con aria-current="page" */}</nav>
  <main id="contenido" tabIndex={-1}>
    <h1>Monitoreo en vivo</h1>
    {/* secciones con aria-labelledby cuando son regiones con nombre */}
  </main>
  <footer>{/* AGPL-3.0-only · enlace al tag · atribución Ultralytics */}</footer>
</body>
```

- En móvil la navegación va en un `Drawer`: mismo `<nav aria-label="Principal">`, botón disparador con `aria-expanded` y `aria-controls`.
- Varias `nav` → nombres distintos ("Principal", "Pestañas de la Bandeja HITL").
- `<section>` sólo con nombre accesible; no como wrapper de layout.
- Componentes reutilizables reciben el nivel de encabezado por prop (`<Card headingLevel={2}>`).
- Orden del DOM = orden visual = orden de foco (cuidado con el split `8/4` y `7/5` de `design.md` §6).
- `tabindex` sólo `0` o `-1`.

## 3. Criterios WCAG con impacto directo en VAAET

| Criterio | Dónde aplica |
|---|---|
| 1.1.1 Alternativas | Isotipo SVG con `aria-label` o `title`; íconos decorativos `aria-hidden`; miniaturas HITL con `alt` que describe el recorte |
| 1.2 Medios | Video de tránsito sin audio: no requiere subtítulos; el HUD es complemento y lo esencial está en texto en el panel |
| 1.3.1 Info y relaciones | `DataTable` con `<table>`, `<th scope>`, `<caption>`; en modo tarjetas (`< 640px`), lista con pares término/valor (`<dl>`) |
| 1.3.5 Propósito | `autocomplete="username"`/`"current-password"` en `/login` |
| 1.4.1 Color | `TrafficStatePill` y alertas: ícono + texto siempre |
| 1.4.3 / 1.4.11 Contraste | Tokens de `design.md` verificados en ambos temas; foco y bordes de controles ≥ 3:1 |
| 1.4.10 Reflow | `360px` sin scroll horizontal, salvo matrices de confusión y tablas anchas permitidas |
| 1.4.13 Hover/foco | Tooltip de definición en `MetricCard`: descartable con `Esc`, recorrible y persistente |
| 2.1.1 / 2.1.4 Teclado y atajos | Todo operable; atajos de una tecla (`H`, etiquetas HITL) inactivos dentro de inputs y desactivables |
| 2.2.1 Tiempo | Sesión de 60 min por inactividad y 8 h absolutas (ADR-0049 §4): avisar antes de vencer o, al menos, preservar lo escrito y explicar el reingreso |
| 2.2.2 Pausar | Pulso de `LIVE` y de Candidato de incidente: se detiene con `prefers-reduced-motion`; el video tiene pausa |
| 2.4.2 Títulos | `document.title` único por pantalla (React 19 `<title>` en el componente de la ruta) (`"Bandeja HITL · VAAET"`) |
| 2.4.7 / 2.4.11 (2.2) Foco | Visible y no tapado por la topbar sticky (`scroll-padding-top`) |
| 2.5.7 (2.2) Arrastre | Si se agrega reordenamiento o recorte con arrastre, alternativa con botones |
| 2.5.8 (2.2) Target | ≥ 24 px; 44 px en acciones críticas táctiles (`design.md` §5) |
| 3.3.1 / 3.3.3 Errores | Problem RFC 9457 traducido a mensaje con qué y cómo corregir |
| 3.3.8 (2.2) Autenticación | Permitir pegar y gestores de contraseñas; sin CAPTCHA cognitivo |
| 4.1.2 Nombre/rol/valor | Switch HUD con `role="switch"` + `aria-checked` (o `<button aria-pressed>`) sincronizados |
| 4.1.3 Mensajes de estado | SSE, guardado HITL y jobs con `role="status"`; alertas críticas con `role="alert"` |

## 4. Componentes interactivos

- **Modal**: `<dialog>` con `showModal()` o la primitiva headless que se apruebe; título asociado, foco inicial dentro, `Esc`, retorno del foco, fondo inerte.
- **Drawer** de navegación: mismo contrato que el modal en móvil.
- **Tabs** (HITL, analytics): patrón APG (`role="tablist"`, flechas) o enlaces con `aria-current` si cada pestaña es una URL; preferí URLs.
- **Select / combobox**: `<select>` nativo cuando alcanza; combobox con búsqueda sólo con primitiva probada.
- **Toast**: región `role="status"` persistente; nunca único portador de un error accionable.
- **Live regions**: el contenedor existe desde la carga y cambia su texto; no anunciar cada evento SSE.
- **Gráficos ECharts**: el `<canvas>` del gráfico lleva `role="img"` + `aria-label` con el resumen; botón "Ver como tabla" con la tabla de datos real (`design.md` §8 `AnalyticsChartCard`).
- **Video + canvas HUD**: el `<canvas>` es decorativo para lectores de pantalla (`aria-hidden="true"`) porque la información esencial está en el panel textual; los controles del video son accesibles por teclado.
- `aria-hidden` nunca sobre algo enfocable; para sacar un área de la interacción, `inert`.
- Sin overlays de accesibilidad.
- Cambio de ruta: una SPA no anuncia la navegación por sí sola; actualizá el título y mové el foco al `<h1>` (o anunciá el título en una live region) en cada cambio de ruta.

## 5. Status HTTP en una SPA

La SPA es estática: Caddy devuelve `index.html` con `200` para toda ruta de la aplicación (fallback, ADR-0049 §8). Los status reales los emite la **API**; la SPA los traduce a vistas accesibles.

| Situación | Respuesta |
|---|---|
| Ruta privada sin sesión | `/api/v1/auth/me` → `401`; la SPA navega a `/login?next=…` (sólo rutas relativas propias) |
| Sesión vencida o revocada | `401` de la API (o `session_expired` en el SSE) → `/login` |
| Rol sin permiso | La API responde `403`; la SPA muestra "Acceso restringido" sin datos |
| Recurso inexistente (`/monitor/123`) | La API responde `404`; la SPA muestra la vista de no encontrado con su `<h1>` y título |
| Error inesperado | Error boundary de la ruta con reintento |

- Verificá los status con requests reales a la API (Playwright `request.get`), y las vistas con el navegador.
- Rutas de la SPA inexistentes (`/no-existe`): vista 404 del router; el `200` del HTML es aceptable porque la app no se indexa (§6).

## 6. Indexación

```text
# vaaet-app/web/public/robots.txt — app privada: no se rastrea nada salvo decisión
User-agent: *
Disallow: /
```

```html
<!-- index.html -->
<meta name="robots" content="noindex, nofollow" />
```

- Rutas privadas: `noindex` **y** autenticación. `noindex` sólo funciona si el bot puede leer la página; la protección real es la sesión.
- `/compliance` y `/login`: también `noindex` (§0). Indexarlas exige revisar esa decisión y, en una SPA, probablemente prerenderizarlas.
- `X-Robots-Tag: noindex, nofollow` en todas las respuestas desde Caddy (cubre assets, `/api/` y `/ops/`).
- Sin sitemap, sin Open Graph y sin JSON-LD mientras no haya páginas indexables.
- Crawlers de IA: la política por defecto es la misma (no rastrear la app). Documentala si cambia.
- Frames de video y miniaturas: sólo con sesión, nunca URLs públicas (`design.md` §7.3).

## 7. Pruebas

```ts
// e2e/a11y-status.spec.ts — forma orientativa
import { test, expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

test("ruta privada sin sesión lleva a /login con next", async ({ page }) => {
  await page.goto("/monitor");
  await expect(page).toHaveURL(/\/login\?next=%2Fmonitor$/);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
});

test("la API devuelve 404 real para una fuente inexistente", async ({ request }) => {
  await loginWithApi(request, "operator");
  const r = await request.get("/api/v1/sources/no-existe");
  expect(r.status()).toBe(404);
});

test("/login sin violaciones A/AA detectables", async ({ page }) => {
  await page.goto("/login");
  const { violations } = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]).analyze();
  expect(violations).toEqual([]);
});
```

- Además: un `h1` por pantalla, `lang="es-AR"`, `noindex` presente en todas las rutas (incluidas `/login` y `/compliance`), AGPL visible en `/login`, `/compliance` y pie.
- `@axe-core/playwright` y `eslint-plugin-jsx-a11y` están aprobados para `T30` (ADR-0049 §8, ADR-0051 §8); se registran en `third-party-licenses.md` al agregarlos.
- Manual por release: teclado, lector de pantalla, zoom 200 %, `360px`, `forced-colors`, reduced motion. Lo automático detecta una fracción: no prueba conformidad.

## 8. Lo que no aplica hoy

| Patrón | Por qué no | Disparador |
|---|---|---|
| Slugs con historial y redirects 308 | Recursos por id, sin contenido editorial | Páginas públicas de contenido (informes publicados, blog) |
| Sitemap, canonical, Open Graph, JSON-LD | Nada indexable | Indexar `/compliance` u otra página pública |
| Paginación y facetas indexables | Tablas privadas | — |
| `hreflang`, i18n | Sólo `es-AR` | Otro idioma (fuera de alcance de `SPEC-09`) |
| Search Console, CWV de campo | Sin tráfico público | Página pública con tráfico |
| Migraciones de URL | — | Renombrar rutas públicas |

## 9. Antipatrones

Todo con `div` · `div onClick` / `role="button"` sin teclado · `<button>` que navega · varios `h1` · encabezados por tamaño visual · `section` como wrapper · `aria-label` distinto del texto visible · `aria-hidden` sobre algo enfocable · live region montada con el mensaje · un anuncio por evento SSE · foco tapado por la topbar · estado sólo por color · placeholder como label · tooltip como único lugar de una definición · gráfico sin tabla alternativa · canvas HUD como única fuente de información · soft 404 · `notFound()` detrás de `loading.tsx` sin verificar el status · privacidad confiada a `robots.txt` · miniaturas o frames con URL pública · AGPL sólo en una imagen.

## 10. Definition of Done

- Landmarks, skip link, un `h1`, títulos únicos, orden de foco correcto.
- Componentes con patrón APG o nativos; live regions correctas; gráficos con tabla; HUD con equivalente textual.
- Status reales de la API verificados por request; rutas privadas con autenticación y `noindex`; `/login` y `/compliance` con `noindex`.
- axe sin violaciones en flujos críticos (`/login`, `/monitor`, `/hitl`, `/admin/governance`) y pruebas manuales declaradas.
