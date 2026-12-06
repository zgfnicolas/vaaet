# Gates propuestos para la preparación de la demo

> Las herramientas marcadas como nuevas requieren aprobación explícita antes de entrar al repo (AGENTS.md, "Límites"). Fijá acciones de terceros por SHA en el workflow real.

## Escaneo de secretos

```yaml
- uses: actions/checkout@<sha>
  with: { fetch-depth: 0 }            # toda la historia: un secreto borrado sigue filtrado
- run: gitleaks detect --redact --no-banner   # herramienta nueva
```

Sobre imágenes ya construidas (T39/T53): escaneá el filesystem de la imagen (`docker save` + gitleaks, o un escáner de imágenes aprobado). Buscá además `.env`, `*.pem`, `*.pt`, `*.keras`, `*.joblib`, `*.h5`.

## Dependencias (SCA)

- Python: `pip-audit` o `osv-scanner scan -r .` sobre cada componente instalado.
- Web: `npm audit --omit=dev --audit-level=high` (o el equivalente del gestor elegido).
- Un CVE crítico explotable en el camino de la demo es P0; sin camino de explotación, P2 con justificación.

## Bundle del cliente (Next.js)

```bash
cd vaaet-app/web && next build
! grep -rEn "BEGIN [A-Z ]*PRIVATE KEY|AKIA[0-9A-Z]{16}|postgres(ql)?://|JWT_SECRET|sk_live_" .next/static \
  || { echo "Secreto en el bundle del cliente"; exit 1; }
! find .next/static -name '*.map' | grep -q . || { echo "Source maps públicos"; exit 1; }
```

Ninguna variable `NEXT_PUBLIC_*` puede contener credenciales: todo lo `NEXT_PUBLIC_` termina en el navegador.

## Matriz RBAC negativa (pytest + httpx)

Generá los casos desde una única tabla ruta × roles permitidos (la misma que usa el backend), no a mano por test:

```python
# Esquema ilustrativo; los nombres reales salen de SPEC-06.
import pytest

ROLES = ("super_admin", "admin", "operator", "hitl_reviewer", "data_engineer", "ml_engineer")
ENDPOINTS = {  # método, ruta -> roles permitidos
    ("GET", "/api/v1/hitl/queue?mode=priority"): {"hitl_reviewer"},
    ("POST", "/api/v1/analytics/rollback"): {"data_engineer", "super_admin"},
}

@pytest.mark.parametrize(("endpoint", "role"), [(e, r) for e in ENDPOINTS for r in ROLES])
async def test_rbac_matrix(client_for_role, endpoint, role):
    method, path = endpoint
    response = await client_for_role(role).request(method, path)
    if role in ENDPOINTS[endpoint]:
        assert response.status_code not in (401, 403)
    else:
        assert response.status_code == 403
        assert response.headers["content-type"].startswith("application/problem+json")
```

Agregá el caso sin sesión (`401`) para cada endpoint no público.

## Contrato HITL ciego

```python
FORBIDDEN = {"traffic_state", "state_label", "confidence", "probability_margin", "accident_rule_triggered"}

def _keys(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from _keys(v)
    elif isinstance(obj, list):
        for item in obj:
            yield from _keys(item)

async def test_queue_never_reveals_model_output(reviewer_client):
    body = (await reviewer_client.get("/api/v1/hitl/queue?mode=priority")).json()
    assert FORBIDDEN.isdisjoint(set(_keys(body)))
```

## Headers, 404 y accesibilidad (Playwright)

```ts
test("headers de seguridad", async ({ request }) => {
  const h = (await request.get("/")).headers();
  expect(h["strict-transport-security"]).toContain("max-age=");
  expect(h["content-security-policy"]).toBeTruthy();
  expect(h["x-content-type-options"]).toBe("nosniff");
  expect(h["x-powered-by"]).toBeUndefined();
});

test("404 real", async ({ page }) => {
  const res = await page.goto("/no-existe-xyz");
  expect(res?.status()).toBe(404);
});

test("/compliance accesible y con aviso AGPL", async ({ page }) => {
  await page.goto("/compliance");
  await expect(page.getByText("AGPL-3.0-only")).toBeVisible();
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze();
  expect(results.violations).toEqual([]);
});
```

En la demo, HSTS lo agrega Caddy: verificá los headers contra la URL real en el ensayo (`needs-human`), no sólo contra `next dev`.

## Placeholders en la UI

```bash
! grep -rEni "lorem ipsum|example\.com|test@test|TODO:|FIXME" vaaet-app/web/src vaaet-app/web/public \
  || { echo "Contenido de prueba en la UI"; exit 1; }
```

## Demo AWS

Gates de SPEC-13: `cfn-lint` sin errores, tests estructurales de la plantilla (sin puerto 22, IMDSv2 hop 1, volumen cifrado, rol acotado, tags) y tests con `botocore.stub.Stubber` de `preflight`, `deploy` (rechazo sin tag/AGPL) y `verify-teardown` (detecta remanentes). Ver la skill `aws-demo-cloudformation-boto3`.
