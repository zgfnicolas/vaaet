---
name: js-project-configuration
description: Configurar y revisar la toolchain JavaScript/TypeScript de VAAET — hoy sólo vaaet-app/web (Next.js App Router, bloqueado hasta T30) — de forma reproducible y con supply chain endurecida: pnpm como único gestor y Node 26 LTS (ADR-0044 §7 y §10, SPEC-14), .nvmrc = 26, packageManager exacto, engines/devEngines, pnpm-lock.yaml en vaaet-app/web sin workspace JS raíz, configuración de pnpm 11 en pnpm-workspace.yaml (allowBuilds, strictDepBuilds, minimumReleaseAge, blockExoticSubdeps), pnpm install --frozen-lockfile en CI, lockfile-lint y pnpm audit como propuestas, variables de entorno validadas con Zod y separación build-time/runtime (NEXT_PUBLIC_ nunca secreto, build once deploy many por digest), Renovate/Dependabot con cooldown, imagen Next standalone y apagado ordenado. Usala siempre que se toque package.json, pnpm-lock.yaml, pnpm-workspace.yaml, .npmrc, .nvmrc, next.config, .env de la web o un workflow que instala Node, se agregue o actualice una dependencia JS, se prepare T30 o el job web de CI, o se discuta npm, pnpm, Node, lockfiles, install scripts o variables NEXT_PUBLIC_, aunque no se diga "configuración".
---

# Configuración de proyectos JS/TS en VAAET

Guía operativa para agentes, derivada de SKL-JS-CONFIG-001 y adaptada al repo. No reemplaza a `AGENTS.md`, [ADR-0044](../../../docs/adr/0044-internal-layered-modular-architecture.md) §7 y §10, `docs/stack.md`, `docs/design.md` ni a los issues `SPEC-14` (#120), `SPEC-09` (#54) y `T30` (#87): ante conflicto, mandan ellos.

**Principio rector:** un clon limpio + `pnpm install --frozen-lockfile` producen el mismo árbol, el mismo build y la misma imagen en la laptop, en CI y en la demo. Prioridades: reproducibilidad → seguridad de la supply chain → correctitud → simplicidad → velocidad.

Skills hermanas: `typescript-engineering` (tsconfig, ESLint, tipos), `layered-architecture-python-ts` (`app/` → `features/` → `components/ui`/`lib`), `docker-production-containers` (imagen `web`), `python-project-configuration` (contraparte uv).

## 0. Estado y condiciones de uso

- **No existe código JS/TS en el repo.** `vaaet-app/` está bloqueado por el hook `PreToolUse` hasta `T30` (web) y `T20` (api). No crees `package.json`, lockfiles ni configuración antes de que ese ticket esté habilitado; sí podés usar esta skill para escribir o revisar el **plan** de `T30`.
- **Decidido** (no se rediscute sin ADR): **pnpm** como único gestor (no npm, yarn ni bun), **Node 26 LTS**, `.nvmrc` = 26, `packageManager` y `engines` en `package.json`, `pnpm-lock.yaml` **dentro de `vaaet-app/web`**, `pnpm install --frozen-lockfile` en CI, **sin workspace JS raíz** ni Turborepo/Nx mientras haya una sola app TS (`monorepo-architecture-python-ts`).
- **Dependencias decididas** (ADR-0044 §7): Next.js, React, TypeScript, Tailwind, ECharts, Zod (sólo eventos SSE y entradas no tipadas; esta skill trata las variables de entorno como entrada no tipada, §6), `openapi-typescript` + `openapi-fetch`, Vitest, Playwright, ESLint. Versiones exactas fijadas al hacer el scaffold. **Cualquier otra dependencia, incluidas herramientas de CI como `lockfile-lint`, requiere aprobación** y registro en [`docs/governance/third-party-licenses.md`](../../../docs/governance/third-party-licenses.md) (compatibilidad con `AGPL-3.0-only`).
- La sección de npm 12 de la guía original no aplica. Si alguien propone npm, la respuesta es ADR-0044 §10.

### Formato de entrega

Archivos completos y comentados sólo donde hay una decisión: `vaaet-app/web/package.json` (scripts, `packageManager`, `engines`, `devEngines`), `pnpm-workspace.yaml`, `.npmrc` (sólo si hay registry/auth), `.nvmrc`, `.env.example`, `src/lib/env.ts` (o la ruta que fije `T30`), job de CI y, si fue aprobado, `renovate.json`/`dependabot.yml`. Cada desviación con su motivo y qué comandos corriste de verdad.

## 1. Runtime y gestor

| Línea | Estado (dic. 2026) | Uso en VAAET |
|---|---|---|
| Node 26.x | Active LTS (EOL abril de 2029) | **única** versión de desarrollo, CI e imagen |
| Node 24.x | Maintenance (EOL abril de 2028) | no se usa |
| Node 27.x | Current desde abril de 2027 | sólo un job de compatibilidad no bloqueante, si se aprueba |

```text
# vaaet-app/web/.nvmrc — fuente única (setup-node, nvm, fnm y mise la leen)
26
```

```jsonc
// vaaet-app/web/package.json (extracto)
{
  "private": true,
  "packageManager": "pnpm@11.x.y",                       // versión EXACTA vigente al hacer T30
  "engines": { "node": ">=26 <27" },
  "devEngines": {
    "runtime":        { "name": "node", "version": ">=26 <27", "onFail": "error" },
    "packageManager": { "name": "pnpm", "version": ">=11",    "onFail": "error" }
  }
}
```

- `.nvmrc` dice `26` (ADR); si `T30` decide fijar el patch (`26.x.y`) para que local, CI e imagen coincidan, es una precisión razonable: proponela y alineá la etiqueta de la imagen base.
- Corepack ya no viene con Node ≥ 25: en CI se instala pnpm con `pnpm/action-setup` (lee `packageManager`); en local, instalador oficial, mise o Volta.
- Next compila TypeScript con su propio pipeline: el *type stripping* de Node no aplica a `web` (ver `typescript-engineering`).

## 2. Reglas duras

1. **Un solo lockfile** (`vaaet-app/web/pnpm-lock.yaml`), versionado, nunca editado a mano; ni `package-lock.json` ni `yarn.lock` en ningún lado.
2. **Instalación congelada** en CI y Docker: `pnpm install --frozen-lockfile`.
3. **Install scripts por allowlist** (`allowBuilds`) con `strictDepBuilds: true`; el diff de la allowlist se revisa como el del lockfile.
4. **Cooldown activo** (`minimumReleaseAge`) y bots con el mismo plazo o mayor; excepciones sólo para fixes de seguridad, documentadas en el PR.
5. **Sin dependencias Git, URL ni tarball** (`blockExoticSubdeps: true`).
6. **Entorno validado al arrancar**; ningún secreto en `NEXT_PUBLIC_*`, en el bundle, en logs ni en la imagen. La web no maneja credenciales en JavaScript: el access JWT y el refresh viajan en cookies `HttpOnly` emitidas por la API (ADR-0048) y la web sólo habla con `/api/v1` del mismo origen.
7. **Artefacto de producción** Next `standalone`, sin devDependencies, no-root y promovido por digest (`docker-production-containers`).

## 3. Política pnpm 11

En pnpm 11 toda la configuración va en `pnpm-workspace.yaml`, aunque haya un solo paquete; `.npmrc` queda sólo para registry y auth (hoy no hay registry privado, así que no hace falta).

```yaml
# vaaet-app/web/pnpm-workspace.yaml
# Proyecto único: sin `packages:` de monorepo (no hay workspace JS raíz, ADR-0044 §10).

savePrefix: ""               # versiones directas exactas; los upgrades son explícitos
engineStrict: true
strictPeerDependencies: true

# Supply chain — verificar nombres y defaults contra la release de pnpm fijada
minimumReleaseAge: 4320      # minutos (3 días); el default de pnpm 11 es 1440
blockExoticSubdeps: true     # transitivas sólo desde el registry
strictDepBuilds: true        # build no aprobado = error
allowBuilds:                 # completar con `pnpm approve-builds` tras revisar cada script
  # sharp: true              # optimización de imágenes de Next, si se usa
  # esbuild: true            # si lo trae Vitest/Vite
```

- `pnpm approve-builds` en local, revisando qué ejecuta cada script; nunca aprobar todo de una.
- `onlyBuiltDependencies` es la sintaxis de pnpm 10: no la uses. Tampoco pongas settings en el campo `pnpm` de `package.json`.
- `pnpm audit --fix` puede agregar entradas a `minimumReleaseAgeExclude`: revisá ese diff.
- Overrides sólo para una transitiva vulnerable, con comentario YAML `# CVE/motivo; quitar cuando …; fecha; responsable`. Revisión mensual.
- `catalog:` no aporta mientras haya un solo paquete; se considera cuando aparezca un segundo paquete TS, junto con el ADR de workspace (`monorepo-architecture-python-ts`).

## 4. Supply chain por capas

| Capa | Control | Estado |
|---|---|---|
| Resolución | `minimumReleaseAge` + bot con igual plazo | parte del scaffold `T30` |
| Fuentes | `blockExoticSubdeps`; sólo registry npmjs | default de pnpm 11 |
| Instalación | `allowBuilds` + `strictDepBuilds` | default de pnpm 11, allowlist en `T30` |
| Lockfile | `--frozen-lockfile` + revisión de diff | decidido |
| Lockfile (hosts, integrity) | `lockfile-lint` u otra verificación de hosts/`integrity` | *propuesta*; `lockfile-lint` históricamente sólo soporta npm y yarn: verificá soporte de `pnpm-lock.yaml` antes de proponerlo o descartalo |
| Vulnerabilidades | `pnpm audit --prod --audit-level high` | *propuesta*, como señal; nunca `--fix` automático |
| Acciones de CI | `uses: …@<sha>` | *propuesta* (hoy el repo fija por tag) |
| Superficie | pocas dependencias; `knip` para las sin uso | *propuesta* |

`audit` detecta advisories conocidos, no malware nuevo: el cooldown y la allowlist son las defensas reales.

**Bots** (no existe ninguno hoy): Renovate o Dependabot (`package-ecosystem: npm` con `directory: /vaaet-app/web`, que Dependabot usa también para pnpm) con cooldown ≥ `minimumReleaseAge`, minor/patch agrupados, majors manuales y Next/React en un grupo propio. Automerge sólo con CI verde completo y nunca en majors. Un bot único para Python y JS es preferible; se decide junto con `python-project-configuration` §4.

## 5. Scripts como API de la web

```jsonc
"scripts": {
  "dev": "next dev",
  "build": "next build",
  "start": "node .next/standalone/server.js",
  "typecheck": "tsc --noEmit",
  "lint": "eslint . --max-warnings=0",       // `next lint` ya no existe en Next 16
  "test": "vitest run",
  "test:e2e": "playwright test",
  "gen:api": "openapi-typescript ../../contracts/openapi/vaaet-api-v1.json -o src/lib/api/generated/vaaet-api-v1.d.ts",
  "check": "pnpm typecheck && pnpm lint && pnpm test"
}
```

- Sin `npx` ni `pnpm dlx` en scripts para binarios locales; sin dependencias globales implícitas.
- El cliente generado desde OpenAPI no se edita a mano; CI verifica que no haya drift (`gen:api` + `git diff --exit-code`).
- Hooks locales (lefthook/Husky) sólo si se aprueban; CI es la autoridad.

## 6. Entorno: build-time vs runtime

| Clase | Ejemplo | Dónde se lee |
|---|---|---|
| Privada, runtime | URL interna de `api` para el BFF, nivel de log | código de servidor (`process.env`), validado con Zod al arrancar |
| Pública, build-time | ninguna prevista | `NEXT_PUBLIC_*` se hornea en `next build` |

- **Build once, deploy many**: la imagen se construye una vez en CI y se promueve por digest (demo AWS). Nada que cambie por entorno va en `NEXT_PUBLIC_*`; si el cliente necesita un valor de runtime, se lee en el servidor y se pasa como prop.
- La web consume `/api/v1` del **mismo origen** y la sesión es una cookie `HttpOnly`: no hay tokens, claves ni DSN que la web deba conocer.

```ts
// src/lib/env.ts — sólo servidor
import { z } from "zod";

const EnvSchema = z.object({
  NODE_ENV: z.enum(["development", "test", "production"]),
  VAAET_API_INTERNAL_URL: z.url({ protocol: /^https?$/ }),   // nombre a confirmar en T30/T39 (ver nota abajo)
  LOG_LEVEL: z.enum(["debug", "info", "warn", "error"]).default("info"),
});
export type Env = z.infer<typeof EnvSchema>;

export function parseEnv(source: Record<string, string | undefined>): Env {
  const result = EnvSchema.safeParse(source);
  if (!result.success) {
    // nombres de variables y motivo, nunca valores
    const problems = result.error.issues.map((i) => `${i.path.join(".")}: ${i.message}`).join("; ");
    throw new Error(`Configuración inválida: ${problems}`);
  }
  return result.data;
}
```

- **Nombre de la URL interna de la API sin fijar**: `docker-production-containers` usa `VAAET_API_INTERNAL_URL` y `typescript-engineering` usa `VAAET_API_URL`. Unificalo en `T30`/`T39` (y en ambas skills) en lugar de agregar un tercer nombre.
- En Zod 4 se usa `z.url()`, no `z.string().url()`.
- Desarrollo: `.env.local` (Next lo lee de forma nativa) o `node --env-file-if-exists`; sin `dotenv`. `.env*` ignorado salvo `.env.example`, con comentario por variable (pública/privada, build/runtime, obligatoria).
- Loguear sólo un resumen; nunca `process.env`.

## 7. CI (GitHub Actions)

Se agrega en `T30` un job `web` al `ci.yml` existente, filtrado por `vaaet-app/web/**`:

```yaml
  web:
    runs-on: ubuntu-latest
    defaults:
      run:
        working-directory: vaaet-app/web
    steps:
      - uses: actions/checkout@v4                       # propuesta: fijar por SHA
      - uses: pnpm/action-setup@v4                      # lee packageManager; verificar major vigente
        with:
          package_json_file: vaaet-app/web/package.json
      - uses: actions/setup-node@v4
        with:
          node-version-file: vaaet-app/web/.nvmrc
          cache: pnpm
          cache-dependency-path: vaaet-app/web/pnpm-lock.yaml
      - run: pnpm install --frozen-lockfile
      - run: pnpm typecheck
      - run: pnpm lint
      - run: pnpm test
      - run: pnpm build
      # - run: pnpm audit --prod --audit-level high    # propuesta
```

Cachear el store de pnpm, nunca `node_modules`. Playwright E2E en su propio job (navegadores cacheados) cuando exista la API para levantar.

## 8. Imagen y ciclo de vida

- `next.config.ts` con `output: "standalone"`; Dockerfile multi-stage con `pnpm install --frozen-lockfile`, `pnpm build` y copia de `.next/standalone`, `.next/static` y `public` a `node:26-bookworm-slim` por digest, `USER node`. Detalle en `docker-production-containers`; no lo dupliques.
- PID 1 con `init: true` en Compose y `CMD` en forma exec, para que `SIGTERM` llegue a `server.js` y el contenedor termine dentro del `stop_grace_period`.
- Errores no controlados: el proceso termina y Compose lo reinicia; no se sigue vivo tras `uncaughtException`.
- La web no se publica como librería en npm.

## 9. Antipatrones

Crear algo en `vaaet-app/web` antes de `T30` · npm, yarn o bun · `package-lock.json` junto a `pnpm-lock.yaml` · workspace JS en la raíz sin ADR · `pnpm install` sin `--frozen-lockfile` en CI · Node distinto de 26 · `packageManager` sin versión exacta · esperar Corepack en Node ≥ 25 · settings de pnpm 11 en `.npmrc` o en `package.json` · `onlyBuiltDependencies` · aprobar todos los builds sin revisar · sin cooldown o bot con cooldown menor · dependencias Git/URL · `audit --fix` automático · dependencias fuera de la lista decidida sin aprobación · `zod` en devDependencies · tipos de la API escritos a mano · secretos o URLs por entorno en `NEXT_PUBLIC_*` · tokens de sesión en JavaScript · `process.env` logueado · `dotenv` por inercia · `npx` en scripts · `next lint` · imagen sin digest o como root · toolchain en la imagen de producción.

## 10. Definition of Done

- `.nvmrc` = 26, `engines`/`devEngines` coherentes, `packageManager` exacto, un solo lockfile en `vaaet-app/web`.
- `pnpm-workspace.yaml` con allowlist revisada, `strictDepBuilds`, cooldown y bloqueo de fuentes exóticas.
- Job `web` en CI: install congelado → typecheck → lint → test → build; propuestas de §4 sólo si fueron aprobadas.
- `.env.example` completo; entorno validado al arrancar con test del esquema; nada secreto en bundles ni imágenes.
- Licencias registradas, `CHANGELOG.md` bajo `## [Sin publicar]` y documentación sincronizada.
