---
name: auth-accounts-passwords-authorization-python-ts
description: Diseñar, implementar, probar y revisar cuentas, contraseñas y autorización de VAAET — cuentas propias creadas por super_admin (sin autorregistro, email ni proveedor externo), tabla users con role CHECK sobre los 6 roles de ADR-0040, índice único sobre lower(email), failed_login_count y locked_until, Argon2id con rehash, política de contraseñas NIST SP 800-63B-4 como propuesta para T20, login sin enumeración con hash ficticio y bloqueo de 5 fallos → 15 min, cambio de contraseña con rotación de la familia de refresh, cambio de rol y desactivación con security_version++ y revocación (ADR-0048), autorización por permisos (StrEnum Permission y mapeo rol → permisos en vaaet_api.core.security, roles.md §5 como única fuente), require(Permission.X) con fallo cerrado, privado por defecto verificado por test, 401/403/404, campos no asignables, roles SQL de mínimo privilegio como segunda barrera y Bandeja HITL ciega como autorización de campos. Señala los huecos sin decidir (política de contraseñas, alta del primer super_admin, cambio y reset de contraseña, último super_admin, librería Argon2) y qué diseños genéricos no aplican (multi-tenant, MongoDB, Redis, RLS, ReBAC, OIDC, verificación por email). Usala siempre que se toque users, login, contraseñas, bloqueo por fallos, el CRUD de /api/v1/users, el catálogo Permission, require(), roles.md §5, /auth/me o guardas por permiso, se agregue un endpoint nuevo a vaaet_api, o se discutan roles, permisos, RBAC/ABAC, autorización por objeto o cuentas, aunque no se diga "autorización".
---

# Cuentas, contraseñas y autorización en VAAET

Guía operativa para agentes, derivada de SKL-AUTH-ACCOUNTS-AUTHZ-001 y recortada a lo que VAAET decidió. No reemplaza a [ADR-0046](../../../docs/adr/0046-stateful-opaque-sessions-and-permission-catalog.md) (§3 y la viñeta «Login» de §1, vigentes), [ADR-0048](../../../docs/adr/0048-hybrid-asymmetric-jwt-and-rotating-refresh.md), ADR-0040, [`roles.md`](../../../docs/roles.md) (§2–§6), [`data-model.md`](../../../docs/data-model.md), [`business-rules.md`](../../../docs/business-rules.md) ni a los issues `SPEC-04` (#49), `SPEC-06` (#51), `T12` (#69), `T20` (#77) y `T37` (#94): ante conflicto, mandan ellos.

Prioridades: integridad del acceso → seguridad → privacidad → correctitud → UX → rendimiento.

Skill hermana: `auth-hybrid-jwt-refresh-python-ts` (access JWT, refresh, cookies, revocación, `Origin`). Relacionadas: `layered-architecture-python-ts`, `postgresql-engineering`, `python-engineering`, `production-readiness-audit`.

## 0. Estado y condiciones de uso

- **Decidido, no implementado.** `vaaet-app/` está bloqueado hasta `T20`/`T30`. Las tablas y repositorios son de `T12` (migración Alembic con plan aprobado); la API, de `T20`; la pantalla `/admin/users`, de `T37`.
- Están fijados por ADR: los 6 roles, un rol por usuario, permisos como catálogo en código, `require(Permission.X)` en cada endpoint, Argon2id, respuesta genérica con hash ficticio y el bloqueo de 5 fallos → 15 min. **Cambiar un rol, un permiso o el mapeo requiere ADR** y actualizar `roles.md` §5 en el mismo PR.
- La librería de Argon2 (`argon2-cffi`, `pwdlib`…) **todavía no está elegida**: es una dependencia nueva para `T20`. Requiere aprobación y registro en `docs/governance/third-party-licenses.md`.

### Qué se adoptó de un diseño genérico y qué no

| Tema genérico | En VAAET |
|---|---|
| Cuentas propias | ✅ las crea `super_admin` (`users:manage`); no hay autorregistro |
| Verificación de email, reset por email, cambio de email con token | ❌ no hay envío de correos; ver huecos en §2 |
| Identidades federadas `(iss, sub)` | ❌ sin proveedor externo (costura OIDC de ADR-0048 §8; disparadores en la skill híbrida, §9) |
| `citext` para email | ❌ índice único sobre `lower(email)` (`T12`) |
| Tenants, memberships, roles por tenant | ❌ un despliegue, un rol por usuario |
| Tablas `roles` / `role_permissions` | ❌ descartadas: roles por `CHECK`, permisos en código (ADR-0046, opción 4; ratificado por ADR-0048) |
| `security_version` | ✅ en `users` (ADR-0048 §3): se incrementa al cambiar rol o contraseña, desactivar o restablecer, y además se revocan las familias |
| Rate limiting por IP en Redis/Postgres/Mongo | ❌ fuera de la demo; requisito previo a producción (ADR-0048 §7); sólo bloqueo por cuenta |
| RLS | ❌ la segunda barrera son los roles SQL por engine (§6) |
| ReBAC, OpenFGA, Cerbos, Casbin | ❌ no hay recursos compartidos entre usuarios |
| MFA, passkeys | ❌ fuera de alcance |

## 1. Reglas duras

1. **Argon2id** con, como mínimo, los parámetros de OWASP (`m = 19 MiB`, `t = 2`, `p = 1`), en formato PHC, y **rehash** en el siguiente login exitoso si los parámetros cambiaron. Medí el tiempo en la instancia demo (CPU compartida con inferencia): apuntá a ~100–300 ms sin degradar el worker.
2. **Login sin enumeración**: misma respuesta (`401` genérico), mismo código y tiempo equivalente para email inexistente, contraseña incorrecta, cuenta desactivada y cuenta bloqueada. Si no hay hash que verificar, se verifica contra un **hash ficticio** precomputado al arrancar.
3. **Bloqueo por cuenta**: 5 fallos consecutivos → `locked_until = now() + 15 min`; un login exitoso reinicia el contador. El incremento es **atómico** (`UPDATE … RETURNING`), nunca leer-modificar-escribir.
4. **Normalización**: email con `strip()` y minúsculas antes de buscar; contraseña con Unicode **NFKC** antes de hashear y de verificar. Sin truncar.
5. **Contraseñas fuera de todo log**, error, respuesta, `repr` o traza. En Pydantic, `SecretStr`.
6. **Autorización en la API, en cada endpoint, por permiso** (`require(Permission.X)`), nunca por rol. Las guardas de la web son sólo UX.
7. **Privado por defecto**: toda ruta exige un access válido salvo una allowlist explícita (`POST /auth/login`, `POST /auth/refresh`, `POST /auth/logout`, `GET /.well-known/jwks.json`, health y `GET /meta/compliance`) verificada por test. La ruta de health figura como `/health` en ADR-0044 §5 y como `/api/v1/health` en `T20`: usá la que se unifique en `T20`.
8. **Campos no asignables**: `role`, `is_active`, `failed_login_count`, `locked_until` y `password_hash` nunca se aceptan en esquemas de entrada salvo en los endpoints de `users:manage` que los cambian a propósito (y `password_hash` jamás).
9. **Cambio de rol o desactivación**: `security_version++` y revocación de todas las familias del usuario en la misma transacción (ADR-0048 §5; skill híbrida, §3).
10. **Mínimo privilegio en la base**: cada dominio usa el engine de su rol SQL (`vaaet_app_runtime_role` para `auth`, `vaaet_reviewer_role` para HITL…); nunca el administrativo (`RN-12`).

## 2. Huecos sin decidir: preguntá antes de implementar

Ningún documento normativo los fija. Proponelos en el plan de `T20` con su motivo y esperá aprobación; no los inventes en el código:

| Hueco | Propuesta razonable | Por qué importa |
|---|---|---|
| **Política de contraseñas** | NIST SP 800-63B-4: mínimo **15** caracteres (no hay MFA), aceptar ≥ 64, sin reglas de composición, sin expiración periódica, lista de bloqueo local (comunes + contexto: "vaaet", email del usuario), permitir pegar | sin MFA, la contraseña es el único factor |
| **Contraseñas filtradas** | lista local versionada antes que la API de Have I Been Pwned (k-anonymity) | HIBP agrega una llamada saliente y un tercero; es dependencia operativa |
| **Alta del primer `super_admin`** | comando de un solo uso (CLI del api o `db-migrate`) que lee la contraseña de un secreto montado y se niega si ya existe un `super_admin` | sin esto la demo no tiene cómo entrar; nunca un usuario por defecto con contraseña conocida |
| **Cambio de la propia contraseña** | `POST /api/v1/auth/password` con la contraseña actual; `security_version++`, revoca las demás familias y crea una nueva para la actual (ADR-0048 §5) | ADR-0048 define el efecto pero no lista el endpoint en §6 |
| **Reset por `super_admin`** | `users:manage` fija una contraseña temporal y marca cambio obligatorio en el siguiente login, o la cuenta queda bloqueada hasta que el usuario la cambie | no hay correo para un reset clásico |
| **Último `super_admin`** | impedir desactivar o degradar al último `super_admin` activo, y que un `super_admin` se degrade a sí mismo sin otro activo | evita dejar el sistema sin administración |
| **Borrado de cuentas** | desactivar en lugar de borrar; las validaciones HITL usan el pseudónimo `reviewer_id`, no el usuario | conservar trazabilidad sin PII extra |
| **Rate limit por IP en `/auth/login`** | fuera de la demo; requisito previo a producción (ADR-0048 §7) | `production-readiness-audit` lo menciona: si se quiere, va con un ADR nuevo, no como ajuste |

## 3. Contraseñas

```python
"""Hash y verificación de contraseñas (ADR-0046 §1 «Login», vigente por ADR-0048 §7). Librería a confirmar en T20."""

import unicodedata

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

_HASHER = PasswordHasher(time_cost=2, memory_cost=19_456, parallelism=1)  # Argon2id por defecto
_DUMMY_HASH = _HASHER.hash("vaaet-dummy-password-for-timing-only")


def _normalize(plain: str) -> str:
    return unicodedata.normalize("NFKC", plain)


def hash_password(plain: str) -> str:
    return _HASHER.hash(_normalize(plain))


def verify_password(stored_hash: str | None, plain: str) -> tuple[bool, bool]:
    """Devuelve (válida, necesita_rehash). Sin hash, verifica contra el ficticio y falla."""
    try:
        _HASHER.verify(stored_hash or _DUMMY_HASH, _normalize(plain))
    except (VerificationError, InvalidHashError):
        return False, False
    if stored_hash is None:
        return False, False
    return True, _HASHER.check_needs_rehash(stored_hash)
```

- `VerificationError` cubre `VerifyMismatchError`; no captures `Exception`.
- Validación de la política (longitud, lista de bloqueo) en el `service`, con errores de dominio que el handler único traduce a `422` RFC 9457 **sin** repetir la contraseña.

## 4. Login

```python
def verify_credentials(conn: Connection, email: str, password: str, now: datetime) -> UserRecord:
    user = find_user_by_email(conn, email.strip().lower())           # vaaet_persistence
    ok, needs_rehash = verify_password(user.password_hash if user else None, password)
    blocked = user is None or not user.is_active or (user.locked_until is not None and user.locked_until > now)
    if not ok or blocked:
        if user is not None and not blocked:
            register_failed_login(conn, user.id, now)                 # atómico: 5 → locked_until = now + 15 min
        raise InvalidCredentials()                                    # siempre el mismo 401 genérico
    reset_failed_logins(conn, user.id)
    if needs_rehash:
        update_password_hash(conn, user.id, hash_password(password))
    return user
```

- La verificación Argon2 corre **siempre**, también para cuentas bloqueadas o inexistentes, para que el tiempo no delate el estado.
- Mientras la cuenta está bloqueada, un intento no extiende el bloqueo (evita que un tercero la mantenga bloqueada indefinidamente con un intento cada 14 min). Si preferís extenderlo, es una decisión del plan.
- El motivo real (`unknown_email`, `bad_password`, `locked`, `inactive`) va sólo al log interno, nunca a la respuesta.

## 5. Autorización

### 5.1 Catálogo y mapeo

```python
# vaaet_api/core/security.py
from enum import StrEnum


class Permission(StrEnum):
    MONITOR_VIEW = "monitor:view"
    HITL_REVIEW = "hitl:review"
    ANALYTICS_READ = "analytics:read"
    MEDALLION_OPERATE = "medallion:operate"
    ML_AUDIT = "ml:audit"
    ALERTS_CONFIGURE = "alerts:configure"
    MODEL_VIEW = "model:view"
    SOURCES_MANAGE = "sources:manage"
    USERS_MANAGE = "users:manage"
    DEMO_SHUTDOWN = "demo:shutdown"


ROLE_PERMISSIONS: dict[str, frozenset[Permission]] = {...}  # copia exacta de roles.md §5
```

- La **única fuente** del catálogo es `roles.md` §5; el código es su espejo. Un test parsea esa tabla y compara con `ROLE_PERMISSIONS` en ambos sentidos.
- Agregar un permiso para un endpoint nuevo = actualizar `roles.md` §5, el enum, el mapeo y la matriz de tests en el mismo PR, y probablemente un ADR si cambia qué puede hacer un rol.

### 5.2 Exigir permisos

```python
CRITICAL = frozenset({Permission.USERS_MANAGE, Permission.DEMO_SHUTDOWN,
                      Permission.MEDALLION_OPERATE, Permission.HITL_REVIEW})


def require(permission: Permission, *, mutating: bool = False) -> Callable[..., Principal]:
    """Lecturas: rol del access. Mutaciones y permisos críticos: rol comprobado contra users (ADR-0048 §5)."""
    checked = mutating or permission in CRITICAL
    source = current_principal_checked if checked else current_principal   # skill híbrida, references §3

    def dependency(principal: Annotated[Principal, Depends(source)]) -> Principal:
        if permission not in ROLE_PERMISSIONS.get(principal.role, frozenset()):   # rol desconocido → 403
            raise Forbidden(permission)                       # 403 problem+json; fallo cerrado
        return principal
    return dependency
```

- En lecturas no críticas, el rol sale del claim `role` del access: un rol rebajado sigue valiendo hasta que el access vence (riesgo aceptado de ADR-0048 §5). En mutaciones y permisos críticos, `current_principal_checked` exige que `role` y `ver` coincidan con `users`. Marcá `mutating=True` en todo `POST`/`PUT`/`PATCH`/`DELETE`; un test estructural lo verifica.
- Los permisos nunca viajan en el token: se derivan del rol con `ROLE_PERMISSIONS`.
- `401` = no hay access válido; `403` = access válido sin el permiso; `404` = el recurso existe pero no es del principal y su existencia no debe revelarse (por ejemplo, la familia de otro usuario en `DELETE /auth/sessions/{id}`).
- Los recursos de VAAET (fuentes, alertas, telemetría, cubos) son globales al despliegue: la autorización es por **permiso**, no por dueño. Las excepciones con dueño son las sesiones (familias de refresh) propias. Si aparece un recurso con dueño, la política por objeto se evalúa en el `service`, con el recurso cargado y filtrado **en la query**.

### 5.3 Privado por defecto

```python
HEALTH_PATH = "/api/v1/health"  # o "/health": se unifica en T20
PUBLIC_ROUTES = {
    ("POST", "/api/v1/auth/login"), ("POST", "/api/v1/auth/refresh"), ("POST", "/api/v1/auth/logout"),
    ("GET", "/.well-known/jwks.json"), ("GET", HEALTH_PATH), ("GET", "/api/v1/meta/compliance"),
}  # refresh y logout validan su propia credencial (ADR-0048 §6)


def test_every_non_public_route_requires_access(client: TestClient, app: FastAPI) -> None:
    for route in app.routes:
        for method in getattr(route, "methods", set()) - {"HEAD", "OPTIONS"}:
            if (method, route.path) in PUBLIC_ROUTES:
                continue
            response = client.request(method, sample_path(route.path), headers={"Origin": PUBLIC_ORIGIN})
            assert response.status_code == 401, (method, route.path)
```

FastAPI publica por defecto `/docs`, `/redoc` y `/openapi.json`, y este test los encontraría. Que sean públicos o no **no está decidido**: el contrato ya vive versionado en `contracts/openapi/` y la demo es AGPL, pero exponer la UI interactiva en `demo` es una decisión de `T20` (desactivarlos con `docs_url=None`/`openapi_url=None` o agregarlos a la allowlist). No los agregues a `PUBLIC_ROUTES` sin esa decisión.

Complementalo con tests estructurales: todo endpoint no público declara un `require(...)` o `current_principal` (las sesiones propias y `/auth/me` sólo necesitan un access válido), y todo `POST`/`PUT`/`PATCH`/`DELETE` usa la variante comprobada (`require(..., mutating=True)` o `current_principal_checked`).

### 5.4 Autorización de campos: Bandeja HITL ciega

`hitl:review` no alcanza: la respuesta de la cola **no** incluye la predicción del MLP hasta que la validación se registró (Triage prioritario y Muestreo ciego, `SPEC-06`). Es autorización a nivel de campo y se prueba igual que un permiso: el esquema de salida de la cola no tiene el campo, y un test lo verifica. `Accident` exige además nota y contexto revisado (`RN-05`).

## 6. Segunda barrera: roles SQL

En lugar de RLS, cada dominio usa un engine con un rol SQL de mínimo privilegio (`roles.md` §3, ADR-0044 §8). Aunque un endpoint tenga un bug de autorización, no puede escribir donde su rol no tiene `GRANT`. Pruebas negativas de permisos contra PostgreSQL real son criterio de `T12`. No agregues RLS sin ADR.

## 7. Pruebas (criterios de `T20` y `SPEC-06`)

| Caso | Esperado |
|---|---|
| Enumeración | email inexistente, contraseña mala, cuenta bloqueada y desactivada → mismo cuerpo y código, tiempo comparable |
| Bloqueo | 5 fallos → bloqueada 15 min; éxito reinicia el contador; concurrencia no pierde incrementos |
| Rehash | hash con parámetros viejos → actualizado tras un login exitoso |
| Política (si se aprueba) | 64+ caracteres con espacios y emojis → aceptada; corta o en lista de bloqueo → `422` sin eco |
| Matriz | cada endpoint × 6 roles: `401` sin access, `403` sin permiso, `2xx` con permiso |
| Mapeo | `ROLE_PERMISSIONS` == `roles.md` §5 |
| Privado por defecto | test de §5.3 |
| Escalada | un no `super_admin` no puede cambiar roles; ningún esquema acepta `role` fuera de `users:manage` |
| Cambio de rol | refresh del usuario → `401`; mutaciones y rutas críticas con el access viejo → `401`; lecturas no críticas → válidas hasta `exp` |
| HITL ciega | la cola no expone la predicción antes del `POST` |
| Último `super_admin` (si se aprueba) | desactivarlo o degradarlo → `409`/`422` |

## 8. Antipatrones

Exigir roles en lugar de permisos · catálogo distinto de `roles.md` §5 · tablas de roles o permisos editables · permisos guardados en el token o en la cookie · `require()` de una mutación sin `mutating=True` · autorización sólo en la web o en el middleware de Next · ruta nueva sin `require` · bcrypt, PBKDF2 o SHA para contraseñas · comparar hashes con `==` a mano · no verificar cuando el usuario no existe · mensajes distintos para bloqueada, inexistente o contraseña mala · contador de fallos leído y escrito en dos pasos · reglas de composición o expiración periódica · contraseña en logs o en errores `422` · `role` o `is_active` asignables por cualquier endpoint · usuario por defecto con contraseña conocida · `403` que revela que existe un recurso ajeno · usar el rol administrativo desde la API · agregar tenants, RLS, Redis u OIDC sin ADR.

## 9. Definition of Done

- `users` según `T12` (`role` con `CHECK`, `lower(email)` único, bloqueo por fallos, `security_version`), con repositorio y pruebas en PostgreSQL 17.
- Argon2id con parámetros medidos y rehash; login sin enumeración con hash ficticio y bloqueo atómico.
- Huecos de §2 resueltos en el plan de `T20` y reflejados en la documentación que corresponda.
- `Permission` y `ROLE_PERMISSIONS` idénticos a `roles.md` §5, con test; `require()` en cada endpoint; privado por defecto con test; matriz `401`/`403` por rol.
- Cambio de rol, desactivación y cambio de contraseña incrementan `security_version` y revocan familias según ADR-0048 §5.
- Librería Argon2 aprobada y registrada; `CHANGELOG.md` bajo `## [Sin publicar]`.
