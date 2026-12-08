---
name: tailwind-shadcn-design-system
description: Implementar, revisar y mantener el design system de vaaet-app/web (bloqueado hasta T30) con Tailwind CSS v4 a partir de docs/design.md (estética Vercel/Geist, tokens --bg-*/--border-*/--text-*/--accent-* y semánticos de tránsito, tema por data-theme="light"|"dark" sin FOUC, 7 estados interactivos, bordes 1px, escala 4px, radios 6/8/12/full, lucide strokeWidth 1.5, Geist Mono tabular-nums) — @theme inline que mapea los tokens del documento, cascade layers, clases estáticamente detectables, variantes de estado (focus-visible, aria-*, data-*, user-invalid, motion-reduce, forced-colors, pointer-coarse), container queries, primitivos de components/ui (Button, Input, Select, Card, TrafficStatePill, MetricCard, DataTable, Modal, Drawer, Toast, Skeleton, EmptyState, ErrorBanner, AppShell) sin lógica de feature ni margen externo. shadcn/ui, Radix/Base UI, CVA, clsx, tailwind-merge y tw-animate-css NO están aprobados: la skill explica cuándo y cómo proponerlos. Usala siempre que se escriban clases, se cree o modifique un primitivo, se toque el theme, globals.css, tailwind, colores, tema oscuro o estados visuales, o se prepare T30/SPEC-09/SPEC-10, aunque no se diga "Tailwind".
---

# Design system de `vaaet-app/web` con Tailwind v4

Guía operativa para agentes, derivada de SKL-FE-TW-001 v3.0 y adaptada al repo. **La fuente de verdad visual es [`docs/design.md`](../../../docs/design.md)** (normativo): tokens, estados, tamaños, componentes y pantallas salen de ahí. Esta skill dice *cómo* implementarlo con Tailwind; ante conflicto, mandan `docs/design.md`, [ADR-0044](../../../docs/adr/0044-internal-layered-modular-architecture.md) §7 y `T30` (#87).

Prioridades: correctitud → accesibilidad → consistencia con `design.md` → reutilización → simplicidad.

Skills hermanas: `ux-laws-react` (comportamiento, feedback, formularios), `semantic-html-seo-a11y` (semántica y WCAG), `nextjs-frontend-engineering` (estructura y capas), `web-rendering-architecture-react-next` (tema sin FOUC, hidratación), `js-project-configuration` (dependencias).

## 0. Estado y decisiones

- `vaaet-app/web` no existe hasta `T30`; no crees archivos antes.
- **Decidido**: Tailwind CSS (versión exacta en el lockfile de `T30`; v4 es lo esperado), `lucide-react`, Geist/Geist Mono con `next/font`, ECharts.
- **No decidido ni aprobado** (cada uno es una dependencia nueva, con registro en `docs/governance/third-party-licenses.md`):

| Pieza | Para qué serviría | Recomendación |
|---|---|---|
| Base UI (o Radix) | Comportamiento accesible de `Modal`, `Drawer`, `Select`, `Tooltip`, `Tabs`, `Popover` (foco atrapado, Esc, inert, teclado APG) | **Propuesta de la skill, pendiente de aprobación en `T30`: Base UI directo**, sin estilos y sólo para esos componentes; el resto se hace con HTML + Tailwind. Radix queda como alternativa si se prefiere madurez. Una sola librería. Aprobación formal y registro de licencia (MIT) en `T30` |
| shadcn/ui (código copiado) | Punto de partida de primitivos | **No recomendado**: sus tokens (`--background`, `--primary`, `.dark`) no coinciden con `design.md` y habría que adaptarlo todo |
| `class-variance-authority` | Variantes con combinatoria real | Sólo si `Button` termina con muchas combinaciones; si no, mapas `as const satisfies Record<…>` |
| `clsx` / `tailwind-merge` (`cn`) | Unir clases condicionales | `clsx` o un helper propio de una línea; **sin `tailwind-merge`**: los primitivos no aceptan colores por `className` (§5) |
| `tw-animate-css` | Animaciones de entrada/salida | **No**: `design.md` §7.2 fija pocas transiciones; CSS propio alcanza |
| Prettier + `prettier-plugin-tailwindcss`, lint de clases | Orden y validez de clases | Recomendable; se decide junto con ESLint en `T30` |

Mientras `T30` no apruebe la librería, los ejemplos de esta guía usan Tailwind y CSS puros (o `<dialog>` nativo para diálogos).

## 1. Reglas duras

- Tokens con los **nombres de `design.md`**. Un color, radio o espaciado que no esté en el documento se agrega primero al documento (PR de docs), después al CSS.
- Color **sólo semántico** (`design.md` §1, principio 2): la interfaz es gris neutra; los colores de §3.2 son para estados de tránsito, alertas y calidad de datos, siempre con **ícono + texto**.
- Clases estáticamente detectables: nunca `bg-${estado}`; mapas a strings completos o variables CSS.
- CSS propio dentro de `@layer base` o `@layer components`; CSS de terceros importado en una layer.
- Foco: anillo de `2px` en `--accent-interactive` con `outline-offset: 2px` (`design.md` §4) que **sobreviva a `forced-colors`** (usar `outline`, no sólo `box-shadow`/`ring`).
- Los 7 estados (`default`, `hover`, `active`, `focus-visible`, `disabled`, `loading`, `error`) en todo control interactivo.
- `prefers-reduced-motion`: sin pulsos ni desplazamientos (§7.2 del documento).
- Primitivos en `components/ui`: sin lógica de feature, sin margen externo, con variantes semánticas (`intent="primary"`), no `className` con colores para casos ordinarios.
- HTML semántico primero: Tailwind nunca justifica un `<div>` en lugar de `<button>`, `<a>` o `<table>`.

## 2. Theme: `design.md` → Tailwind v4

```css
/* src/styles/theme.css — forma orientativa; valores = docs/design.md §3 y §5 */
@custom-variant dark (&:where([data-theme="dark"], [data-theme="dark"] *));

:root {
  --bg-canvas: #FAFAFA;   --bg-surface: #FFFFFF;  --bg-subtle: #F4F4F5;  --bg-elevated: #FFFFFF;
  --border-default: #EAEAEA; --border-hover: #D4D4D4; --border-strong: #A3A3A3;
  --text-primary: #171717; --text-secondary: #666666; --text-muted: #8F8F8F;
  --accent-primary: #000000; --accent-primary-fg: #FFFFFF; --accent-interactive: #0070F3;
  /* Semánticos de tránsito: texto / fondo suave / borde por estado (design.md §3.2) */
  --state-normal: #0E7C42;  --state-normal-bg: #ECFDF3;  --state-normal-border: #A7F3D0;
  /* … reduced, congested, incident, accident, info … */
}

[data-theme="dark"] {
  --bg-canvas: #000000;   --bg-surface: #0A0A0A;  --bg-subtle: #111111;  --bg-elevated: #161616;
  --border-default: #262626; --border-hover: #404040; --border-strong: #525252;
  --text-primary: #EDEDED; --text-secondary: #A1A1AA; --text-muted: #71717A;
  --accent-primary: #FFFFFF; --accent-primary-fg: #000000; --accent-interactive: #3291FF;
  --state-normal: #4ADE80;  --state-normal-bg: #052E16;  --state-normal-border: #166534;
  /* … */
}

@theme inline {
  --color-canvas: var(--bg-canvas);
  --color-surface: var(--bg-surface);
  --color-subtle: var(--bg-subtle);
  --color-elevated: var(--bg-elevated);
  --color-border: var(--border-default);
  --color-border-hover: var(--border-hover);
  --color-border-strong: var(--border-strong);
  --color-fg: var(--text-primary);
  --color-fg-secondary: var(--text-secondary);
  --color-fg-muted: var(--text-muted);
  --color-accent: var(--accent-primary);
  --color-accent-fg: var(--accent-primary-fg);
  --color-interactive: var(--accent-interactive);
  --color-state-normal: var(--state-normal);
  --color-state-normal-bg: var(--state-normal-bg);
  /* … */
  --radius-sm: 6px; --radius-md: 8px; --radius-lg: 12px;
  --font-sans: var(--font-geist-sans);
  --font-mono: var(--font-geist-mono);
  --ease-standard: cubic-bezier(0.2, 0, 0, 1);
}

@theme { --color-*: initial; }          /* sin la paleta por defecto: sólo tokens del documento */

@layer base {
  * { border-color: var(--border-default); }   /* v4: el borde por defecto es currentColor */
  body { background: var(--bg-canvas); color: var(--text-primary); }
  @media (prefers-reduced-motion: reduce) {
    *, ::before, ::after { animation: none !important; transition-duration: 0.01ms !important; }
  }
}
```

- `@theme inline` porque los tokens referencian variables que cambian por `data-theme`; sin `inline`, el tema oscuro no se aplica en subárboles.
- El tema oscuro se resuelve **por tokens**: `dark:` sólo para excepciones puntuales.
- El nombre de las utilities (`bg-surface`, `text-fg-secondary`, `border-border-hover`) se fija en `T30` y se documenta en `design.md`; no inventes alias por pantalla.
- **Sin FOUC**: script inline mínimo en `<head>` que fija `data-theme` (preferencia guardada o `system`) antes de pintar; `suppressHydrationWarning` sólo en `<html>` (`web-rendering-architecture-react-next` §6).
- Contraste: `design.md` fija WCAG 2.2 AA; verificá cada par texto/fondo (4,5:1) y bordes de controles y foco (3:1) en ambos temas. Ojo con `--text-muted` sobre `--bg-subtle`: usarlo sólo para texto no esencial o deshabilitado.

## 3. Estados con variantes (antes que JavaScript)

| Estado de `design.md` §4 | Tailwind |
|---|---|
| `hover` (150 ms) | `hover:bg-subtle hover:border-border-hover transition-colors duration-150` |
| `active` | `active:bg-subtle active:border-border-strong active:scale-[0.99]` (sólo botones) |
| `focus-visible` | `focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-interactive` |
| `disabled` | `disabled:opacity-45 disabled:cursor-not-allowed disabled:pointer-events-none` + `aria-disabled:` equivalente |
| `loading` | `aria-busy:` + spinner de 14 px y ancho fijo (sin salto de layout) |
| `error` | `aria-invalid:border-state-accident` + mensaje con `AlertCircle`; `user-invalid:` para validación nativa |
| Abierto/cerrado (Drawer, Modal, Select) | `aria-expanded:`, `open:`, o `data-[state=open]:` si se aprueba una librería headless |
| Touch | `pointer-coarse:min-h-11` (44 px en acciones críticas, `design.md` §5) |
| Alto contraste | `forced-colors:` para indicadores que dependen de color de fondo |

```tsx
// components/ui/traffic-state-pill.tsx — mapa completo, detectable y tipado
const STATE_CLASS = {
  normal:    "text-state-normal bg-state-normal-bg border-state-normal-border",
  reduced:   "text-state-reduced bg-state-reduced-bg border-state-reduced-border",
  congested: "text-state-congested bg-state-congested-bg border-state-congested-border",
  incident:  "text-state-incident bg-state-incident-bg border-state-incident-border",
  accident:  "text-state-accident bg-state-accident-bg border-state-accident-border",
} as const satisfies Record<TrafficStateKey, string>;

const STATE_ICON = { normal: CheckCircle2, reduced: AlertTriangle, congested: Flame,
                     incident: ShieldAlert, accident: OctagonAlert } as const;

export function TrafficStatePill({ state, label }: Readonly<{ state: TrafficStateKey; label: string }>) {
  const Icon = STATE_ICON[state];
  return (
    <span className={`inline-flex items-center gap-1 rounded-full border px-2 text-xs ${STATE_CLASS[state]}`}>
      <Icon aria-hidden="true" size={14} strokeWidth={1.5} />
      {label}   {/* texto siempre: el color nunca es el único portador de significado */}
    </span>
  );
}
```

- `accident` = **Accidente confirmado** (sólo humano, `RN-05`); `incident` = **Candidato de incidente**. No los confundas en labels ni en colores.
- El pulso de `incident` y del indicador `LIVE` lleva `motion-reduce:animate-none`.

## 4. Layout y responsive

- Mobile-first (`design.md` §6): base `< 640px`, `sm`, `md`, `lg`, `xl`; breakpoints de Tailwind por defecto salvo que el documento fije otros.
- Layout intrínseco (`flex`/`grid` + `gap`, no `space-*`), `min-w-0` para truncar en flex.
- **Container queries** para primitivos que viven en contextos de distinto ancho (`MetricCard` en grilla de 4 o en panel lateral, `DataTable` → modo tarjetas).
- Contenedor `max-w-[1440px] mx-auto` como token o utilidad única, no repetido.
- `tabular-nums font-mono` en todo valor numérico (KPI, velocidades, conteos, timestamps).
- Sin scroll horizontal a `360px` salvo matrices y tablas explícitamente permitidas.

## 5. Primitivos (`components/ui`)

- Catálogo de `T30`: `Button`, `Input`, `Select`, `Card`, `TrafficStatePill`, `MetricCard`, `DataTable`, `Modal`, `Drawer`, `Toast`, `Skeleton`, `EmptyState`, `ErrorBanner`, más `AppShell` (`design.md` §8). Los compuestos de dominio (`VideoHudPlayer`, `HitlBlindReviewCard`, `AnalyticsChartCard`, `AlertRuleEditor`) van en `features/<dominio>`, no en `components/ui`.
- API chica y semántica: `intent` (`primary` | `secondary` | `ghost` | `danger`), `size` (`sm` 32 px | `md` 36 px | `lg` 40 px), `loading`. **Una sola** `intent="primary"` por vista.
- `type="button"` por defecto en `Button`.
- Un link con aspecto de botón sigue siendo `<Link>`/`<a>` (exportá las clases del botón como función o mapa).
- Sin margen externo; el padre define `gap`.
- `className` sólo para ajustes de layout del contexto; los primitivos críticos (`ErrorBanner`, `TrafficStatePill`) no aceptan colores por `className`.
- Si se aprueba shadcn: el código copiado es propio; cada cambio sobre el original se documenta y las actualizaciones se hacen en rama con `git diff`.

## 6. Rendimiento y animación

- Transiciones explícitas (`transition-colors`, `transition-opacity`), nunca `transition-all` por reflejo; duraciones 120/180/240 ms y curva estándar del documento.
- Animar `transform`/`opacity`; el canvas HUD no usa transiciones CSS.
- Escala de `z-index` como tokens (`--z-sticky` para la topbar de 56 px, `--z-drawer`, `--z-modal`, `--z-toast`), no `z-[9999]`.
- `scroll-padding-top` igual al alto de la topbar sticky para que el foco no quede tapado.

## 7. Pruebas

- Playwright (decidido): capturas por primitivo × estado × tema en contenedor fijo (`toHaveScreenshot`) y axe por página. Storybook/Chromatic requieren aprobación.
- Probar ambos temas, `forced-colors`, `prefers-reduced-motion`, zoom 200 %, `360px` y textos largos.

## 8. Antipatrones

Tokens con nombres distintos de `design.md` · colores fuera de la semántica del documento · `bg-${x}` · CSS sin `@layer` · `@theme` sin `inline` para tokens por tema · `dark:` en cada color · foco sólo con `ring` o `outline: none` sin reemplazo · estado sólo por color · pulsos sin `motion-reduce` · varias acciones primarias · `components/ui` con lógica de dominio · `<div onClick>` · `transition-all` · `z-[9999]` · agregar shadcn, Radix, CVA o `tailwind-merge` sin aprobación · mezclar Radix y Base UI · editar primitivos copiados sin documentar.

## 9. Definition of Done

- Tokens = `design.md` (nombres y valores), `@theme inline`, sin paleta por defecto; ambos temas sin FOUC.
- 7 estados en cada control; foco visible también en `forced-colors`; `motion-reduce` respetado.
- Color semántico con ícono + texto; `tabular-nums` en números.
- Primitivos sin lógica de feature ni margen externo; variantes semánticas; una acción primaria por vista.
- Capturas y axe en Playwright en verde; dependencias nuevas aprobadas y registradas.
