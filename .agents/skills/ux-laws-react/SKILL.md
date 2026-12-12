---
name: ux-laws-react
description: Aplicar leyes de UX, Gestalt, carga cognitiva, heurísticas de Nielsen y WCAG al diseño e implementación de las pantallas de vaaet-app/web (SPA React 19 con Vite, ADR-0049; bloqueado hasta T30) — consolas operativas de monitoreo en vivo, Bandeja HITL ciega, alertas, fuentes, tableros ROLAP/ML y administración, para 6 roles con uso frecuente y experto — jerarquía con una acción primaria, estado en la URL, feedback inmediato y estados completos (carga, vacío, sin resultados, error RFC 9457, sin permiso, parcial, desactualizado, reconectando), formularios con labels y errores asociados, protección proporcional en acciones de alto impacto (confirmar Accidente, revocar sesiones, cambiar roles, borrar fuentes), atajos de teclado (H para el HUD), observado vs estimado, frescura de datos, español rioplatense formal con voseo y formatos es-AR, sin dark patterns. Usala siempre que se diseñe, implemente o revise una pantalla, flujo, formulario, tabla, diálogo, toast o mensaje de vaaet-app/web, o se prepare SPEC-09/SPEC-10, aunque no se diga "UX".
---

# Leyes de UX aplicadas a `vaaet-app/web`

Guía operativa para agentes, derivada de SKL-UX-PSYCH-001 v2.0 y adaptada al repo. Las pantallas, roles, componentes y tokens están en [`docs/design.md`](../../../docs/design.md) (§8 componentes, §9 pantallas) y [`docs/roles.md`](../../../docs/roles.md); las reglas de negocio en [`docs/business-rules.md`](../../../docs/business-rules.md). Ante conflicto, mandan ellos y los issues `SPEC-09` (#54) y `SPEC-10`.

Prioridades: claridad → accesibilidad → predictibilidad → feedback → eficiencia → estética.

Skills hermanas: `tailwind-shadcn-design-system` (cómo se ve), `semantic-html-seo-a11y` (semántica y WCAG en detalle), `react-interface-engineering` (datos, mutaciones, estados por ruta, INP y skeletons), `typescript-engineering` (HUD y SSE).

## 0. Quiénes usan VAAET (no lo re-derives)

| Rol | Tarea principal | Implicancia de UX |
|---|---|---|
| `operator` | Vigilar `/monitor` y `/alerts` durante turnos largos | Estado visible de un vistazo, alertas sin fatiga, modo oscuro para salas de monitoreo, nada de modales que interrumpan |
| `hitl_reviewer` | Revisar ventanas en `/hitl`, muchas por sesión | Flujo de teclado rápido, revisión **ciega** (la predicción no se muestra hasta enviar), contexto visible (video ±2 min) |
| `admin` / `super_admin` | Fuentes, reglas, usuarios, sesiones | Acciones de alto impacto con protección proporcional |
| `data_engineer` / `ml_engineer` | Tableros `/analytics` y `/ml` | Datos auditables: unidad, período, frescura, observado vs estimado, "Ver como tabla" |

Son usuarios **expertos y frecuentes**, en escritorio y también en celular (`360px`). Optimizá para eficiencia repetida sin castigar al que recién empieza.

## 1. Reglas duras

- HTML semántico: `<button>` acciona, `<Link>`/`<a>` navega, `<label>` real, `<fieldset>`/`<legend>` para grupos, encabezados en orden.
- Todo control con nombre accesible, operable por teclado, foco visible y no tapado por la topbar sticky.
- Toda operación async: acuse inmediato y estados explícitos; los mensajes de estado se anuncian (`role="status"` montado desde el inicio, `role="alert"` para errores).
- Estado navegable en la URL: filtros, pestañas (`/hitl?tab=triage`), cursor de paginación, fuente seleccionada. Atrás, recargar y compartir funcionan.
- **Una** acción primaria visualmente dominante por vista (`intent="primary"`).
- Protección proporcional al riesgo (§6). La UI **nunca** confirma `Accident` de forma automática ni sugiere la clase al revisor antes del envío (`RN-05`, muestreo ciego).
- Lenguaje: español rioplatense formal con voseo en instrucciones ("Revisá", "Confirmá"), vocabulario de [`GLOSSARY.md`](../../../GLOSSARY.md) (Ventana operativa, Estado de circulación, Candidato de incidente…), nunca enums crudos (`CONGESTED`, `decision_abstained`).
- Formatos `es-AR` con `Intl` (números `1.234,5`, fechas y horas con zona explícita, ver `typescript-engineering` §9).
- Sin dark patterns (§9).

## 2. Cómo usar las "leyes"

Son hipótesis, no fórmulas. Las más útiles en VAAET:

| Principio | Dónde pesa |
|---|---|
| Reconocimiento > recuerdo | HITL: el video, la ventana y el contexto quedan visibles mientras se etiqueta; nada que recordar de la pantalla anterior |
| Jakob / convenciones | Tablas, filtros y navegación como en cualquier consola técnica (estética Vercel); íconos `lucide` con su significado convencional |
| Hick + carga cognitiva | Alertas agrupadas por severidad y fuente; filtros progresivos en `/analytics` |
| Fitts | Botones de etiqueta HITL grandes y agrupados; acción destructiva lejos de la frecuente |
| Gestalt (proximidad, región) | Escala de 4 px de `design.md` §5: poco espacio dentro de un campo, más entre grupos; cards sólo cuando el espacio no alcanza |
| Von Restorff | Color sólo para semántica operativa: si todo destaca, la alerta crítica se pierde |
| Doherty → INP | Acuse en el mismo frame; HUD < 16 ms; INP ≤ 200 ms |
| Peak-end | Cierre claro al enviar una revisión: qué se guardó y la comparación revelada |

## 3. Feedback, carga y estados

| Duración esperada | Indicador |
|---|---|
| < ~300 ms | Ninguno (spinner diferido) |
| ~0,3–2 s | `Skeleton` con la geometría final |
| > 2 s conocida | Progreso determinado (upload de clip con bytes reales) |
| > 10 s (job de análisis) | `202` + recurso de job: estado `queued` / `running` / `succeeded` / `failed` con progreso por SSE y posibilidad de seguir trabajando |

Estados obligatorios por pantalla (los mapea `react-interface-engineering` §4):

- **Carga**, **vacío de primer uso** (con `EmptyState` que enseña: "Todavía no hay fuentes. Agregá una desde…"), **sin resultados por filtros** (con "Limpiar filtros"), **error** (`ErrorBanner` con el `title` del Problem RFC 9457 y reintento), **sin permiso** (`403` claro, sin datos), **parcial** (una tarjeta del tablero falla y el resto sigue) y **desactualizado**.
- Propios de VAAET:
  - **En vivo / reconectando**: indicador `LIVE` con punto pulsante; al perder SSE, "Reconectando…" y el último estado con su antigüedad ("hace 2 min"). Nunca se inventa un estado.
  - **Frescura**: cada KPI y gráfico muestra versión `gold` y antigüedad (`design.md` §1, principio 3).
  - **Observado vs estimado**: rótulo con texto e ícono, no sólo línea punteada.
  - **Abstención**: `decision_abstained` se muestra como "Sin decisión (abstención)" con `HelpCircle`, no como error.

```tsx
// Región de estado montada desde el primer render (si se monta con el mensaje, no se anuncia)
<p role="status" aria-live="polite" className="sr-only">{statusMessage}</p>
```

- Un toast nunca es el único lugar de un error que requiere acción; se repite en la página.
- Nada de progreso falso ni animaciones para "parecer rápido".

## 4. Formularios

- Label visible siempre; el placeholder es un ejemplo. `autoComplete` correcto (`username`, `current-password`, `new-password`).
- Validar al salir del campo o al enviar, no en cada tecla. Al enviar con errores: resumen arriba con enlaces y foco en el primer campo inválido.
- Errores del servidor: `422` → por campo desde `errors[]` del Problem; `409` → mensaje accionable ("La regla cambió mientras editabas. Recargá para ver la versión actual").
- No deshabilites el submit sin explicar qué falta; mientras está pendiente, `aria-disabled` + "Guardando…".
- Login: permitir pegar y gestores de contraseñas; el error no revela si la cuenta existe (`auth-accounts-passwords-authorization-python-ts`).
- Postel: aceptar entradas razonables (espacios, mayúsculas) y normalizar; mostrar la forma canónica.
- `AlertDestinationForm` (sólo `super_admin`, ADR-0055): URL como campo de sólo escritura con `type="password"`; en edición, la pista pública del proveedor y la opción explícita «Reemplazar URL»; guardar, desactivar o activar pide la contraseña si el servidor responde `reauthentication_required`; «Desactivar» confirma y avisa cuántas reglas dejan de enviar por chat.
- Formulario de fuente RTSP/HLS en `/sources` (ADR-0056): URL completa como campo de sólo escritura con `type="password"` y casilla obligatoria de autorización; después del alta se muestra sólo la URL visible (esquema, host y puerto), sólo a quien gestiona fuentes; «Reemplazar URL» pide la contraseña si el servidor responde `reauthentication_required`; un rechazo de red explica la regla («dirección interna no permitida») sin repetir la URL. Si el entorno lo deshabilita (demo AWS, ADR-0057), la opción RTSP/HLS no aparece.
- Subida de clips: casilla obligatoria «Tengo derecho a usar este video» antes de habilitar el envío (ADR-0057 §2).
- Clip o fuente sin medios (ADR-0058): «Video no disponible» en lugar del reproductor, con los resultados visibles; «Borrar video» pide la contraseña, avisa si hay ventanas pendientes en la Bandeja y muestra «Borrando…» hasta que el worker termina. En la Bandeja, «contexto parcial» cuando falta parte del ±2 min.
- Archivar una fuente (ADR-0060 §5) es definitivo: confirmación con el nombre de la fuente y aviso de que no se puede volver a arrancar; las archivadas no se listan por defecto. Las alertas del Replay muestran la marca «demostración».
- `AlertRuleEditor`: tipo del **Catálogo de alertas** (ADR-0054 §1), umbral tipado y **Destino de alertas** elegido por nombre en el selector (se envía `destination_id`), sin URL visible ni editable; `cooldown_seconds` con mínimo visible (60 s); prueba de webhook redactada.

## 5. Bandeja HITL (flujo crítico)

- **Ciega**: la clase y probabilidades del MLP están ocultas hasta el `POST` de la Etiqueta validada (`design.md` §8 `HitlBlindReviewCard`); después se revela la comparación (peak-end).
- Teclado primero: atajos documentados y visibles (`Kbd`) para cada etiqueta, siguiente ítem y reproducir/pausar; los atajos de una sola tecla no disparan dentro de inputs y se pueden desactivar (WCAG 2.1.4).
- `3: Accidente confirmado` exige `notes` + check de contexto antes de habilitar el envío, con la consecuencia explicada en texto; no hay atajo de una tecla que lo confirme sin ese paso.
- Pestañas **Triage prioritario** / **Muestreo ciego** en la URL; al enviar, foco al siguiente ítem y anuncio "Revisión guardada".
- Cola vacía: `EmptyState` "Sin ventanas pendientes en Bandeja HITL".
- Una ventana queda apartada 15 min para quien la abrió (ADR-0061 §4): si otra persona ya la validó o el plazo venció y se presentó a otra, el `409` se muestra como «Esta ventana ya no está disponible» y se pasa a la siguiente, sin perder la nota escrita.
- «Contexto parcial» no bloquea confirmar `Accident`: el aviso es visible junto al check de contexto, la nota sigue siendo obligatoria y un campo pide declarar qué parte del contexto faltó (ADR-0061 §9, `RN-05`).
- Nada de `useOptimistic` en la revisión: se confirma con la respuesta del servidor.

## 6. Acciones de alto impacto

| Acción | Riesgo | Patrón |
|---|---|---|
| Silenciar o reconocer una alerta | Reversible | Ejecutar + "Deshacer" visible el tiempo suficiente |
| Desactivar una regla de alerta | Reversible | Ejecutar + "Deshacer"; estado visible en la tabla |
| Cerrar una sesión propia o ajena, cambiar rol, desactivar usuario | Revoca acceso inmediato | Diálogo con verbo explícito ("Revocar 3 sesiones de …"), foco inicial en Cancelar |
| Borrar una fuente de video o clip | Irreversible | Diálogo con consecuencias en texto; confirmación tipeada del nombre si borra historial |
| Confirmar `Accidente confirmado` (HITL) | Alto impacto en datos de entrenamiento | Notas + check de contexto obligatorios (§5) |
| Rollback OLAP, apagado de demo | Operación de despliegue | Confirmación tipeada + explicación; sólo roles habilitados |

Los diálogos tienen título, descripción, `Esc`, foco atrapado y retorno al disparador (`tailwind-shadcn-design-system` §0 sobre la librería headless).

## 7. Navegación, expertos y en vivo

- `AppShell`: navegación filtrada por permisos, ítem activo con `aria-current="page"`, título único por página.
- Atajos: `H` alterna el HUD en < 16 ms sin pausar el video (`SPEC-10`); documentar todos los atajos en una ayuda accesible desde el mismo lugar en todas las pantallas (WCAG 3.2.6). Una paleta de comandos (`⌘K`) es propuesta, con dependencia a aprobar.
- Alertas en vivo: agrupar repeticiones respetando el *cooldown*; anunciar sólo las de severidad alta con `role="alert"`; el resto, `role="status"` o sólo visual. Evitá la fatiga: no conviertas cada evento SSE en un toast.
- Tablas (`DataTable`): orden y filtros en la URL, paginación keyset ("Más antiguas" / "Más recientes", sin número total si la API no lo da), filas de 40 px, modo tarjetas en `< 640px`.
- Gráficos: "Ver como tabla", unidad, período, filtros y definición del catálogo `contracts/metrics.yml` en el tooltip de `MetricCard`.

## 8. Accesibilidad

Baseline del repo: **WCAG 2.2 AA** (`design.md` §1, principio 4), incluidos los criterios nuevos de 2.2 (foco no tapado 2.4.11, arrastre 2.5.7, tamaño de target 2.5.8, ayuda consistente 3.2.6, entrada redundante 3.3.7, autenticación accesible 3.3.8). Detalle operativo en `semantic-html-seo-a11y` §3.

- Foco visible y no tapado (`scroll-padding-top`), modales correctos, mensajes de estado anunciados, color nunca único, reflow a `320px`, zoom 200 %, `prefers-reduced-motion`, `forced-colors`.
- Video del monitor: controles accesibles por teclado; el HUD es información complementaria y lo esencial (estado de la ventana, conteo, velocidad) también está en texto en el panel lateral.
- Cambio de ruta o de paso: foco al `<h1>`.

## 9. Ética

Sin dark patterns: sin urgencia falsa, sin defaults engañosos, sin botones de rechazo camuflados, sin preguntas con doble negación. En VAAET el riesgo real es **sesgar al revisor HITL** (mostrar la predicción, destacar una etiqueta, ordenar opciones según el modelo): está prohibido por el diseño ciego.

## 10. Validación

- Automatizada (decidida): Playwright + axe por pantalla y en ambos temas; Vitest para lógica pura (labels, formatos, mapa de permisos); Testing Library, MSW y `eslint-plugin-jsx-a11y` también aprobados para `T30` (ADR-0051 §8). Storybook requiere aprobación.
- Manual por release: solo teclado, lector de pantalla (NVDA + Firefox o VoiceOver + Safari), zoom 200 %, `360px` en un celular real. Lo no ejecutado se reporta como pendiente, nunca como hecho.
- Con usuarios: pruebas por tarea con al menos un operador y un revisor HITL (≈5 participantes por ronda si es posible), midiendo éxito, errores y tiempo por revisión.

## 11. Antipatrones

`<div onClick>` · `router.push` para navegar · filtros fuera de la URL · varias acciones primarias · enums crudos o jerga técnica · mezclar tú/vos · formatos no locales · spinner para 100 ms · skeleton con otra geometría · errores sólo en toasts · región `aria-live` montada con el mensaje · toast por cada evento SSE · predicción visible antes de enviar la revisión · atajo de una tecla que confirma Accidente · acciones irreversibles sin diálogo · placeholder como label · validar en cada tecla · submit deshabilitado sin explicación · color como único significado · hover-only · probar sólo con mouse en escritorio.

## 12. Definition of Done (por pantalla)

- Propósito y acción primaria reconocibles; vocabulario del glosario; voseo formal consistente.
- Estado en la URL; Atrás y recargar funcionan.
- Todos los estados de §3 implementados, incluidos en vivo/reconectando, frescura y abstención.
- Formularios con labels, autocomplete, errores asociados y foco al primer error.
- Protección proporcional en acciones de alto impacto; HITL ciego.
- axe sin violaciones en ambos temas; prueba de teclado; pendientes manuales declarados.
