# Sistema de diseño UX/UI — VAAET (`docs/design.md`)

Estado: **Normativo para `vaaet-app/web`** · Última actualización: 2026-12-12

Este documento fija el lenguaje visual, los tokens de diseño, la accesibilidad, el catálogo de componentes y el inventario completo de pantallas de la SPA React de VAAET ([ADR-0049](adr/0049-django-ninja-react-spa-and-django-sessions.md)). La estética se inspira en **Vercel / Geist Design System**: interfaz técnica monocromática de altísimo contraste, bordes finos (`1px`), tipografía precisa con números tabulares y color reservado exclusivamente para semántica operativa (estados de tráfico, alertas, calidad de datos y acciones críticas).

Para arquitectura funcional y endpoints consultá [application-architecture.md](application-architecture.md); para el vocabulario de producto consultá [GLOSSARY.md](../GLOSSARY.md).

---

## 1. Principios de diseño

1. **Claridad técnica sobre decoración**: superficies limpias sin gradientes estridentes ni sombras pesadas; la jerarquía se construye con contraste tipográfico, espaciado generoso y bordes `1px`.
2. **Color estrictamente semántico**: fuera de los tres **Estados de circulación** (`Normal`, `Reduced`, `Congested`) y las dos señales de incidente (**Candidato de incidente** y **Accidente confirmado**), alertas y gráficas certificadas, toda la interfaz es escala de grises neutra (`#000` / `#FFF`).
3. **Datos siempre auditables**: toda tarjeta de KPI o gráfico expone unidad, período, dirección favorable (`↑`/`↓`), antigüedad/frescura (`gold`) y distinción explícita entre **observado** y **estimado/simulado** (nunca depender sólo del color: combinar ícono + texto).
4. **Mobile-first y accesibilidad WCAG 2.2 AA**: navegación usable en pantallas de `360px` y por teclado completo, foco visible siempre y nunca tapado por la topbar *sticky* (2.4.11), objetivos táctiles de al menos `24px` (`44px` en acciones críticas, 2.5.8), alternativa sin arrastre (2.5.7), ayuda en el mismo lugar en todas las pantallas (3.2.6), sin pedir dos veces el mismo dato en un flujo (3.3.7), inicio de sesión que permite pegar y gestores de contraseñas (3.3.8) y respeto estricto a `prefers-reduced-motion`.

---

## 2. Tipografía

### 2.1 Familias tipográficas (paquete `geist` autoalojado en el build de Vite, sin CDN de fuentes)

| Rol | Familia principal | Fallback | Uso |
|---|---|---|---|
| **UI / Títulos / Cuerpo** | `Geist` (`--font-sans`) | `Inter`, `system-ui`, `-apple-system`, `sans-serif` | Navegación, encabezados, etiquetas, textos descriptivos, botones y formularios |
| **Datos / Código / Telemetría** | `Geist Mono` (`--font-mono`) | `ui-monospace`, `SFMono-Regular`, `Menlo`, `monospace` | Valores de KPI, velocidades (`km/h`), conteos, `timestamps` UTC/AR, `model_revision`, `continuity_id`, UUIDs, reglas `JSONB` y badges numéricos |

**Regla numérica obligatoria**: todo valor numérico en tarjetas, tablas, ejes y HUD aplica `font-variant-numeric: tabular-nums` (`tabular-nums`) para evitar saltos horizontales al actualizar en vivo por SSE.

### 2.2 Escala tipográfica

| Token | Tamaño (`rem` / `px`) | `line-height` | `letter-spacing` | Peso | Uso |
|---|---|---|---|---|---|
| `text-display` | `1.875rem` (`30px`) | `2.25rem` (`36px`) | `-0.03em` | `600` | Título principal de pantalla en desktop |
| `text-h1` | `1.5rem` (`24px`) | `2rem` (`32px`) | `-0.025em` | `600` | Encabezado de página en móvil / secciones mayores |
| `text-h2` | `1.125rem` (`18px`) | `1.625rem` (`26px`) | `-0.02em` | `600` | Títulos de tarjetas y subsecciones |
| `text-h3` | `0.9375rem` (`15px`) | `1.375rem` (`22px`) | `-0.01em` | `500` | Encabezados de panel lateral y grupos de formulario |
| `text-body` | `0.875rem` (`14px`) | `1.375rem` (`22px`) | `0` | `400` | Texto estándar de interfaz y celdas de tabla |
| `text-sm` | `0.8125rem` (`13px`) | `1.25rem` (`20px`) | `0` | `400` / `500` | Metadatos, subtítulos, botones secundarios |
| `text-xs` | `0.75rem` (`12px`) | `1rem` (`16px`) | `0.01em` | `500` | Badges, cabeceras de columna (`uppercase`), timestamps, pies legales |
| `text-kpi` | `1.75rem` (`28px`) | `2rem` (`32px`) | `-0.03em` | `600` | Cifra principal en `MetricCard` (`font-mono tabular-nums`) |

---

## 3. Tokens de color (Tema Claro y Tema Oscuro)

El tema se controla mediante `data-theme="light" | "dark"` (persistido en preferencia de usuario con soporte automático `system`), usando variables CSS en `:root` y `[data-theme="dark"]` mapeadas a Tailwind CSS.

### 3.1 Superficies, bordes y texto (paleta neutra Vercel)

| Token CSS | Light Mode | Dark Mode | Propósito |
|---|---|---|---|
| `--bg-canvas` | `#FAFAFA` | `#000000` | Fondo general de la aplicación |
| `--bg-surface` | `#FFFFFF` | `#0A0A0A` | Tarjetas, tablas, modales, barra lateral |
| `--bg-subtle` | `#F4F4F5` | `#111111` | Hover de filas, fondos de código, inputs inactivos, headers de tabla |
| `--bg-elevated` | `#FFFFFF` | `#161616` | Popovers, dropdowns, tooltips y drawers |
| `--border-default` | `#EAEAEA` | `#262626` | Bordes hairline `1px` estándar de tarjetas y separadores |
| `--border-hover` | `#D4D4D4` | `#404040` | Bordes en estado `hover` y controles activos |
| `--border-strong` | `#A3A3A3` | `#525252` | Foco de inputs, separadores estructurales |
| `--text-primary` | `#171717` | `#EDEDED` | Títulos, valores KPI, texto principal (contraste > 12:1) |
| `--text-secondary` | `#666666` | `#A1A1AA` | Subtítulos, descripciones, unidades, labels de eje |
| `--text-muted` | `#8F8F8F` | `#71717A` | Placeholders, timestamps secundarios, elementos deshabilitados |
| `--accent-primary` | `#000000` | `#FFFFFF` | Botón primario (CTA) estilo Vercel |
| `--accent-primary-fg` | `#FFFFFF` | `#000000` | Texto sobre botón primario |
| `--accent-interactive` | `#0070F3` | `#3291FF` | Enlaces de acción, pestaña activa, anillo de foco, serie principal en gráficos |

### 3.2 Semántica del dominio de tránsito y sistema

| Estado / Semántica | Light (Texto / Fondo suave / Borde) | Dark (Texto / Fondo suave / Borde) | Ícono acompañante |
|---|---|---|---|
| **Normal (`0`) / Éxito** | `#0E7C42` / `#ECFDF3` / `#A7F3D0` | `#4ADE80` / `#052E16` / `#166534` | `CheckCircle2` |
| **Reduced (`1`) / Advertencia** | `#B45309` / `#FFFBEB` / `#FDE68A` | `#FBBF24` / `#2E1A04` / `#92400E` | `AlertTriangle` |
| **Congested (`2`) / Alerta alta** | `#C2410C` / `#FFF7ED` / `#FDBA74` | `#FB923C` / `#2E1205` / `#9A3412` | `Flame` |
| **Candidato de incidente** | `#BE123C` / `#FFF1F2` / `#FECDD3` | `#FB7185` / `#330812` / `#9F1239` | `ShieldAlert` (pulso sutil) |
| **Accidente confirmado (`3`)** | `#991B1B` / `#FEF2F2` / `#FCA5A5` | `#F87171` / `#3B0A0A` / `#B91C1C` | `OctagonAlert` |
| **Información / Abstención / Neutral** | `#0369A1` / `#F0F9FF` / `#BAE6FD` | `#38BDF8` / `#082F49` / `#075985` | `Info` / `HelpCircle` |

### 3.3 Paleta para gráficos (ECharts, daltónico-segura)
- **Serie observada principal**: `#0070F3` (Light) / `#3291FF` (Dark) — línea continua `2px`.
- **Serie estimada / esperada (STL / pronóstico)**: `#71717A` — línea discontinua `dashed` + banda de intervalo semitransparente (`opacity: 0.14`).
- **Categorías / clusters**: `#0070F3`, `#10B981`, `#F59E0B`, `#8B5CF6`, `#EC4899` (máximo 5 series simultáneas; grilla en `--border-default`).

---

## 4. Estados interactivos obligatorios

Todo componente interactivo (botón, input, selector, fila clicable, pestaña, interruptor HUD) implementa los 7 estados sin excepción:

| Estado | Comportamiento visual |
|---|---|
| `default` | Superficie y borde según token base (`--bg-surface` / `--border-default`). |
| `hover` | Transición de `150ms`: en CTA primario atenúa contraste (`#262626` en light / `#D4D4D4` en dark); en botones secundarios y filas cambia a `--bg-subtle` y `--border-hover`. |
| `active` / `pressed` | Oscurecimiento/aclaramiento leve de superficie (`--bg-subtle` + borde `--border-strong`) y `scale(0.99)` sólo en botones. |
| `focus-visible` | Anillo exterior obligatorio de `2px` en `--accent-interactive` con `outline-offset: 2px` (nunca `outline: none` sin reemplazo). |
| `disabled` | `opacity: 0.45`, `cursor: not-allowed`, sin efecto hover ni eventos de puntero. |
| `loading` | Botón conserva su ancho fijo mostrando spinner `14px` + texto contextual; bloques de datos muestran `Skeleton` rectangular en `--bg-subtle` con pulso suave. |
| `error` | Borde `1px` en color `Accidente confirmado`, mensaje inline con ícono `AlertCircle` debajo del campo o banner RFC 9457 con botón de reintento. |

---

## 5. Bordes, radios, espaciados y tamaños

- **Bordes**: siempre `1px solid` (`hairline`); divisores internos de tabla `1px solid var(--border-default)`. Sombras reservadas únicamente a popovers/modales (`0 8px 30px rgba(0,0,0,0.08)` en light; borde `--border-hover` + `rgba(0,0,0,0.5)` en dark).
- **Radios de borde**:
  - `radius-sm`: `6px` (botones pequeños, badges, tooltips, inputs compactos)
  - `radius-md`: `8px` (botones estándar, inputs, items de menú)
  - `radius-lg`: `12px` (tarjetas `Card`, modales, contenedor `<video>` + `<canvas>`)
  - `radius-full`: `9999px` (pills de estado de tráfico, avatares, switch HUD)
- **Sistema de espaciado (escala de `4px`)**: `4`, `8`, `12`, `16`, `20`, `24`, `32`, `48`, `64px`.
  - Padding interno de `Card`: `16px` en móvil, `20px`–`24px` en desktop.
  - Gap entre tarjetas en grillas: `16px`.
  - Contenedor máximo de contenido: `max-w-[1440px] mx-auto`.
- **Tamaños estándar de controles**:
  - Botones / Inputs: `sm = 32px`, `md = 36px` (default), `lg = 40px` (mínimo `44px` de área táctil en móvil para acciones críticas).
  - Topbar: `56px` fija (`sticky top-0 backdrop-blur-md`).
  - Sidebar en desktop: `240px` (colapsable a `64px` en tablet).

---

## 6. Diseño Mobile-First y Responsive

La interfaz se diseña primero para **`360px–639px`** y se expande progresivamente:

| Breakpoint | Ancho | Adaptación estructural |
|---|---|---|
| Base (móvil) | `< 640px` | 1 columna; navegación vía botón menú + Drawer lateral o barra inferior para acciones frecuentes; reproductor de video `100%` de ancho `aspect-video`; tablas transformadas en tarjetas apiladas con scroll horizontal opcional para matrices. |
| `sm` | `>= 640px` | Grillas de KPIs en 2 columnas; filtros en barra horizontal con wrap limpio. |
| `md` | `>= 768px` | Sidebar colapsable (`64px`), Bandeja HITL en 2 paneles apilados, gráficos a ancho completo. |
| `lg` | `>= 1024px` | Sidebar fija (`240px`); Monitoreo en split `8/4` (Video `<canvas>` + panel de telemetría/alertas); Bandeja HITL en split `7/5` (video `±2 min` + formulario ciego). |
| `xl` / `2xl` | `>= 1280px` | Grillas de 4 KPIs por fila y comparación lado a lado de gráficos ROLAP/minería hasta `1440px`. |

---

## 7. Íconos, SVGs, animaciones y medios (Video / `<canvas>` / Imágenes)

### 7.1 Íconos y SVGs
- **Librería única**: `lucide-react` con `strokeWidth={1.5}` consistente (`14px` en badges, `16px` en botones/tablas, `20px` en navegación).
- **SVGs propios**:
  - Isotipo minimalista geométrico de **VAAET** (monocromático, `currentColor`, `24x24` y `32x32`, sin gradientes complejos).
  - Ilustraciones geométricas de líneas finas (`1px`, `--border-hover`) para estados vacíos (*«Sin ventanas pendientes en Bandeja HITL»*, *«Sin alertas activas»*).

### 7.2 Animaciones y microinteracciones
- **Curva estándar**: `cubic-bezier(0.2, 0, 0, 1)`; duraciones `120ms` (hover/toggle), `180ms` (dropdown/modal), `240ms` (drawer).
- **Indicadores en vivo**: punto `6px` con pulso suave (`2s infinite`) junto a `LIVE` (conexión SSE activa) y en **Candidato de incidente** activo.
- **Accesibilidad obligatoria**: bajo `@media (prefers-reduced-motion: reduce)` se desactivan transiciones de desplazamiento y pulsos animados, dejando cambios instantáneos de opacidad/color.

### 7.3 Video H.264, `<canvas>` HUD e imágenes
- **Contenedor de video**: `aspect-video` (`16:9`), fondo `#000000`, borde `1px solid var(--border-default)`, radio `12px`, `overflow-hidden`.
- **Capa `<canvas>` (Superposición visual HUD)**: posicionada absolutamente (`inset-0 w-full h-full pointer-events-none`) sincronizada por `timestamp_ms` con `requestAnimationFrame`:
  - Cajas limpias de `1.5px` por clase vehicular (`car`: `#38BDF8`, `truck`: `#F59E0B`, `bus`: `#A855F7`, `motorcycle`: `#22C55E`, `bicycle`: `#EC4899`) con etiqueta superior compacta en `Geist Mono 11px` sobre pastilla oscura `rgba(0,0,0,0.72)`.
  - Pastilla HUD flotante en esquina superior izquierda con el último **Estado de circulación** de la **Ventana operativa** cerrada, velocidad media y contador vehicular.
  - Botón **Superposición visual (HUD)** (`Switch` + atajo de teclado `H`) alterna visibilidad del `<canvas>` en `< 16ms` sin recargar el `<video>`.
- **Imágenes / miniaturas**: en la Bandeja HITL sólo se muestran fotogramas autorizados del recorte temporal (`±2 min`), que Caddy sirve en `/media/*` después de validar la **Sesión de acceso** y `hitl:review` ([ADR-0051](adr/0051-accounts-http-surface-sessions-and-media-for-vaaet-app.md) §5); nunca se indexan ni exponen URLs públicas sin control de acceso.

---

## 8. Catálogo de componentes reutilizables

| Componente | Responsabilidad clave |
|---|---|
| `AppShell` | Topbar (`56px`) con selector de tema claro/oscuro, indicador SSE, badge de rol activo y footer legal AGPL-3.0 + atribución Ultralytics + enlace al tag fuente. |
| `TrafficStatePill` | Badge semántico (`Normal`, `Reduced`, `Congested`, `Candidato de incidente`, `Accidente confirmado`) con ícono + texto + contraste AA. |
| `MetricCard` | Tarjeta KPI vinculada a `contracts/metrics.yml`: valor `Geist Mono`, delta, flecha de dirección favorable, tooltip con definición del catálogo y badge de frescura (`gold`). |
| `VideoHudPlayer` | Reproductor H.264 + `<canvas>` HUD, toggle `H`, selector de fuente activa, barra de calidad de señal SSE y fallback claro ante reconexión. |
| `HitlBlindReviewCard` | Panel de revisión HITL que **oculta clase y probabilidades del MLP hasta el `POST`** de la **Etiqueta validada**, exige `notes` + check de contexto para `3: Accidente confirmado` y revela la comparación post-envío. |
| `AnalyticsChartCard` | Contenedor ECharts con cabecera de metadatos (`data_version`, frescura, filtros), rótulo **Observado** vs. **Estimado**, botón **Ver como tabla** (accesibilidad) y descarga controlada. |
| `DataTable` | Tabla densa estilo Vercel (`40px` altura de fila, `tabular-nums`, paginación keyset, ordenamiento, estado vacío y modo tarjetas en `< 640px`). |
| `AlertRuleEditor` | Editor tipado de reglas: selector del tipo (los 8 del **Catálogo de alertas**, ADR-0054), umbral, severidad, *cooldown* anti-spam y selector del **Destino de alertas** por nombre (la URL no se ve ni se edita; los destinos inactivos aparecen deshabilitados), más la prueba de Webhook redactado (`POST /api/v1/alerts/rules/{id}/test`, que deja un evento `pending` para el worker). |
| `AlertDestinationForm` | Alta y edición de un **Destino de alertas** (sólo `alert_destinations:manage`): nombre, proveedor y URL como campo de sólo escritura (`type="password"`, `autocomplete="off"`); en edición se muestra la pista pública del proveedor (id del bot y `chat_id`, id del webhook o ids de Slack) y la URL se reemplaza entera o se deja igual. Cambiar el nombre o el proveedor pide reenviar la URL. Guardar, desactivar o activar pide la contraseña si la última confirmación tiene más de 5 min (`reauthentication_required`). El formulario valida el host contra el proveedor antes del request (el servidor vuelve a validar) y muestra el error RFC 9457 del servidor. Acciones «Probar destino» y «Desactivar» con confirmación (ADR-0055). |

---

## 9. Inventario completo de pantallas (`vaaet-app/web`)

| # | Ruta de la SPA | Pantalla | Permiso (roles en [`roles.md`](roles.md) §5) | Bloques principales |
|---|---|---|---|---|
| 1 | `/login` | Inicio de sesión | Público | Tarjeta centrada minimalista, email + contraseña (pegar permitido), un único error genérico ante credenciales inválidas o cuenta bloqueada, errores RFC 9457, aviso legal AGPL-3.0 y aviso de privacidad breve (responsable, finalidad, datos de sesión, retención —`ip` y `user_agent` hasta 8 h después del último uso y, en la demo, nunca más de 7 días—, derechos y contacto; enlazado desde `/compliance`) |
| 2 | `/monitor` | Monitoreo en vivo *(home operativa)* | `monitor:view` (todos los roles) | `VideoHudPlayer` con toggle HUD, estado de la última **Ventana operativa**, telemetría en vivo (velocidad, volumen, pesados, calidad) y feed de alertas SSE |
| 3 | `/alerts` | Centro de alertas y reglas | `monitor:view` (lectura) · `alerts:configure` (reglas globales) · `alert_destinations:manage` (pestaña «Destinos») | Historial filtrable de alertas, estado de *cooldown*, `AlertRuleEditor` (tipo del catálogo, umbral y destino); pestaña «Destinos» con `AlertDestinationForm` |
| 4 | `/hitl` | Bandeja HITL (Revisión humana) | `hitl:review` | Pestañas **Triage prioritario** y **Muestreo ciego**, reproductor de contexto `±2 min`, telemetría objetiva y `HitlBlindReviewCard`; sólo muestra ventanas reservadas con medios e indica «contexto parcial» cuando falta parte del ±2 min (ADR-0058); una ventana con «contexto parcial» se puede confirmar como `Accident` con aviso visible, con la nota obligatoria y la declaración de qué parte del contexto faltó, y una presentada vence a los 15 min ([ADR-0061](adr/0061-review-media-state-and-operational-robustness-for-vaaet-app.md) §4 y §9) |
| 5 | `/sources` | Gestor de Fuentes de Video y Clips | `sources:manage` | Listado de conectores `VideoSourcePort` (**Conector Replay**, **Conector de Carga de clips** con progreso del job por SSE, **Conector RTSP/HLS**), botones Start/Stop y estado `continuity_id`; el alta de una fuente RTSP/HLS recibe la URL completa como campo de sólo escritura (`type="password"`) y una casilla obligatoria «Tengo autorización para usar esta cámara»; después muestra sólo la **URL visible** (esquema, host y puerto); cambiar la URL es «Reemplazar URL» (se reenvía entera); el alta y el reemplazo piden la contraseña ante `reauthentication_required`; una fuente en `source_undecryptable` pide recargarla; los rechazos de red (`422`) explican la regla sin repetir la URL (ADR-0056); la subida de clips exige la casilla «Tengo derecho a usar este video», junto a los avisos legales; si RTSP/HLS está deshabilitado en el entorno, la opción no aparece y las fuentes existentes se marcan «deshabilitada en este entorno» (ADR-0057); cada clip y cada fuente ofrecen «Borrar video» (pide la contraseña, avisa si hay ventanas pendientes en la Bandeja y muestra «Borrando…» hasta que el worker termina) y, sin medios, «Video no disponible» con sus resultados ([ADR-0058](adr/0058-media-storage-and-retention.md)); ofrece sólo los tipos que devuelve `GET /api/v1/sources/kinds` y permite archivar una fuente, que deja de listarse por defecto ([ADR-0060](adr/0060-capture-lifecycles-and-review-state-for-vaaet-app.md) §5) |
| 6 | `/analytics` | Data Warehousing, ROLAP y Minería Vial | `analytics:read` | **Salud Medallón** (versión `gold`, frescura, conteos en **Cuarentena de datos**, botón corrida manual / rollback y cambio de estado de la cuarentena con `medallion:operate`), explorador ROLAP (`ROLLUP`/`CUBE` desde `metrics.yml`) y gráficos de minería clásica (STL+MAD, `Isolation Forest`, Clustering+ARI+PCA, Cadenas de Markov) |
| 7 | `/ml` | Rendimiento, Deriva y Ciclo de Modelos | `ml:audit`; la tarjeta **Revisión activa del modelo** también con `model:view` (`admin`) | Tarjeta **Revisión activa del modelo**, KPIs certificados (`F1-macro`, `Normal↔Congested`, `ECE`, `Kappa`, falsos/100 h), monitor de **Deriva de covariables** (PSI/KS por feature), chequeo estratificado de Paradoja de Simpson, progreso de **Memoria proxy decreciente** (`300/300/100`), revisiones conocidas por la base (`dim_model_bundle` y las `model_revision` registradas; la API no lee `vaaet-registry`) y acción **Registrar Corte de reentrenamiento** |
| 8 | `/admin/governance` | Gobernanza de la demo | `governance:view` (`super_admin`) | Panel de sólo lectura: checklist AGPL-3.0, tag publicado, revisión activa del modelo y salud de los servicios. Apagar la demo es una operación de la CLI. Las cuentas, los roles y las sesiones ajenas se gestionan en la **Consola `/ops/`** (ADR-0049 §7), fuera del design system |
| 9 | `/compliance` | Licencia AGPL-3.0 y Atribuciones | Público | Tag Git público exacto, enlace al repositorio fuente, licencia `AGPL-3.0-only`, atribución Ultralytics y resumen del inventario de activos aprobados |
| 10 | `/account` | Mi cuenta | Toda sesión válida | Sesiones propias con «cerrar» y cambio de contraseña; también es la pantalla obligatoria tras un reset (`password_change_required`) ([ADR-0051](adr/0051-accounts-http-surface-sessions-and-media-for-vaaet-app.md) §2) |

**Indexación**: ninguna ruta se indexa, tampoco las públicas (`/login`, `/compliance`): todas llevan `noindex` y `robots.txt` bloquea el rastreo. AGPL exige acceso al código desde la interfaz, no presencia en buscadores, y la demo es temporal. Las rutas privadas se protegen con sesión, no con `noindex`.
