# Tooling TypeScript (para `T30`)

Lo decidido por ADR-0044 (pnpm, Node 26 LTS, ESLint con `no-restricted-imports`, Vitest, Playwright, cliente OpenAPI, Zod) se aplica en `T30`; la configuración de reglas concreta de este archivo es recomendación, y cualquier paquete adicional es una dependencia que requiere aprobación.

## ESLint base

```js
// eslint.config.mjs
import tseslint from "typescript-eslint";
import reactHooks from "eslint-plugin-react-hooks";
import jsxA11y from "eslint-plugin-jsx-a11y";

export default tseslint.config(
  ...tseslint.configs.strictTypeChecked,
  ...tseslint.configs.stylisticTypeChecked,
  reactHooks.configs.flat.recommended,          // rules-of-hooks, exhaustive-deps y reglas del Compiler
  jsxA11y.flatConfigs.recommended,
  {
    languageOptions: { parserOptions: { projectService: true } },
    rules: {
      "max-lines": ["error", { max: 1000, skipBlankLines: true, skipComments: true }],
      "max-lines-per-function": ["warn", { max: 80, skipBlankLines: true, skipComments: true }],
      "max-params": ["error", 4],
      "max-depth": ["error", 3],
      "@typescript-eslint/consistent-type-definitions": ["error", "type"],
      "@typescript-eslint/switch-exhaustiveness-check": "error",
      "@typescript-eslint/no-floating-promises": "error",
      "@typescript-eslint/no-misused-promises": "error",
      "@typescript-eslint/no-explicit-any": "error",
      "@typescript-eslint/only-throw-error": "error",
      "no-restricted-imports": ["error", {
        patterns: [{ group: ["**/generated/*"], message: "Importá el cliente desde shared/api, no los tipos generados sueltos." }],
      }],
    },
  },
  { ignores: ["src/shared/api/generated/**", "dist/**"] },
);
```

La forma exacta depende de las versiones de ESLint y de los plugins que fije `T30`; verificala al crear el proyecto. Complejidad cognitiva (`eslint-plugin-sonarjs`) sólo si se aprueba el plugin; mientras tanto, `max-depth` y revisión.

## Scripts y CI

```jsonc
// package.json (extracto)
{
  "scripts": {
    "typecheck": "tsc --noEmit",
    "lint": "eslint .",
    "test": "<runner unitario elegido>",
    "e2e": "playwright test",
    "api:types": "openapi-typescript ../../contracts/openapi/vaaet-api-v1.json -o src/shared/api/generated/vaaet-api-v1.ts"
  }
}
```

Job de CI de `vaaet-app/web` (filtro de rutas propio, ver skill de monorepo): instalación congelada → `api:types` + `git diff --exit-code` (drift) → `typecheck` → `lint` → tests → `vite build` → Playwright.
