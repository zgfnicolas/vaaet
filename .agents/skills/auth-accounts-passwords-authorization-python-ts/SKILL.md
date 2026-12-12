---
name: auth-accounts-passwords-authorization-python-ts
description: Diseñar, implementar, probar y revisar cuentas, contraseñas y autorización de VAAET según ADR-0049 §5–§7 y ADR-0046 §3 — User propio de Django (AUTH_USER_MODEL accounts.User en el esquema vaaet_web, id UUID, email único sin distinguir mayúsculas como login, role con CHECK sobre los 6 roles de ADR-0040, is_active, is_staff derivado del rol), cuentas creadas por super_admin en el admin de Django /ops/ (sin autorregistro, email ni proveedor externo, sin endpoints /api/v1/users), Argon2 como primer PASSWORD_HASHERS con rehash y validadores de Django, política NIST SP 800-63B-4 (mínimo 15, ADR-0051), login sin enumeración y bloqueo con django-axes (5 fallos → 15 min por cuenta en la demo, cuenta + IP en producción), cambio de rol, desactivación o reset que borran todas las sesiones en la misma transacción, autorización por permisos (StrEnum Permission y mapeo rol → permisos en vaaet_api.platform, roles.md §5 como única fuente, sin Group ni permisos por modelo de Django), require(Permission.X) con fallo cerrado, privado por defecto verificado por test, 401/403/404, campos no asignables, roles SQL de mínimo privilegio como segunda barrera y Bandeja HITL ciega como autorización de campos. Cubre el ciclo de vida decidido en ADR-0051 §1 (primer super_admin por bootstrap_super_admin, reset con must_change_password y 403 password_change_required, último super_admin protegido, pseudónimo generado, cuentas que no se borran) y qué diseños genéricos no aplican (multi-tenant, RLS, ReBAC, OIDC, verificación por email). Usala siempre que se toque User, login, contraseñas, bloqueo por fallos, axes, el admin /ops/, el catálogo Permission, require(), roles.md §5, /auth/me o guardas por permiso, se agregue un endpoint nuevo a vaaet_api, o se discutan roles, permisos, RBAC/ABAC, autorización por objeto o cuentas, aunque no se diga "autorización".
---

# Cuentas, contraseñas y autorización en VAAET

Guía operativa para agentes, derivada de SKL-AUTH-ACCOUNTS-AUTHZ-001 y recortada a lo que VAAET decidió. No reemplaza a [ADR-0049](../../../docs/adr/0049-django-ninja-react-spa-and-django-sessions.md) §5–§7, [ADR-0046](../../../docs/adr/0046-stateful-opaque-sessions-and-permission-catalog.md) §3, ADR-0040, [`roles.md`](../../../docs/roles.md) (§2–§6), [`data-model.md`](../../../docs/data-model.md), [`business-rules.md`](../../../docs/business-rules.md) ni a los issues `SPEC-06` (#51), `T20` (#77) y `T37` (#94): ante conflicto, mandan ellos.

Prioridades: integridad del acceso → seguridad → privacidad → correctitud → UX → rendimiento.

Skill hermana: `auth-django-sessions-bff-python-ts` (sesión, cookies, CSRF, `Origin`, revocación). Relacionadas: `django-web-architecture-patterns-python`, `layered-architecture-python-ts`, `postgresql-engineering`, `production-readiness-audit`.

## 0. Estado y condiciones de uso

- **Decidido, no implementado.** `vaaet-app/` está bloqueado hasta `T20`/`T30`. El modelo `User` y sus migraciones de Django (esquema `vaaet_web`) son de `T20`; **no** hay tabla `users` en Alembic ni en `T12`.
- Fijado por ADR: los 6 roles, un rol por usuario, permisos como catálogo en código, `require(Permission.X)` en cada endpoint, Argon2, respuesta genérica y bloqueo de 5 fallos → 15 min, gestión de usuarios en el admin `/ops/`. **Cambiar un rol, un permiso o el mapeo requiere ADR** y actualizar `roles.md` §5 en el mismo PR.
- Dependencias pendientes de aprobación en `T20`: `argon2-cffi` (backend de `Argon2PasswordHasher`) y `django-axes`. Registro en `docs/governance/third-party-licenses.md`.

### Qué se adoptó de un diseño genérico y qué no

| Tema genérico | En VAAET |
|---|---|
| Cuentas propias | ✅ las crea `super_admin` en `/ops/`; sin autorregistro ni API de usuarios |
| Verificación de email, reset por email | ❌ no hay envío de correos; reset por `super_admin` con contraseña temporal (§2) |
| Identidades federadas `(iss, sub)` | ❌ hoy; costura OIDC en ADR-0049 §11 |
| `Group` y permisos por modelo de Django | ❌ no expresan `hitl:review` o `governance:view` y duplicarían `roles.md` §5 |
| Tenants, memberships | ❌ un despliegue, un rol por usuario |
| `security_version` | ❌ innecesaria: revocar es borrar las sesiones, que se leen de la base en cada request |
| Bloqueo por IP | ❌ en la demo (por cuenta); ✅ cuenta + IP como requisito previo a producción |
| RLS | ❌ la segunda barrera son los roles SQL por engine (§6) |
| ReBAC, OpenFGA, Cerbos, Casbin | ❌ no hay recursos compartidos entre usuarios |
| MFA, passkeys | ❌ en la demo; obligatoria para `super_admin` y `admin` si se adopta `django-allauth` o lo exige producción |

## 1. Reglas duras

1. **`User` propio desde la primera migración** (`AUTH_USER_MODEL = "accounts.User"`): cambiarlo después exige migrar datos y FKs del framework.
2. **Argon2** primero en `PASSWORD_HASHERS`; Django re-hashea en el login si cambian los parámetros. Medí el tiempo en la instancia demo (CPU compartida con inferencia): ~100–300 ms sin degradar el worker.
3. **Login sin enumeración**: misma respuesta (`401` genérico) para email inexistente, contraseña incorrecta, cuenta desactivada y cuenta bloqueada. `ModelBackend` ya ejecuta el hasher cuando el usuario no existe; no lo reemplaces por un backend que corte antes.
4. **Bloqueo** con `django-axes`: 5 fallos → 15 min; un éxito reinicia el contador. Por cuenta en la demo (`AXES_LOCKOUT_PARAMETERS = ["username"]`), por cuenta + IP en producción. La respuesta de bloqueo es el mismo `401` genérico, no la página de axes.
5. **Normalización**: email con `strip()` y minúsculas (en el manager y en el login). Sin truncar contraseñas.
6. **Contraseñas fuera de todo log**, error, respuesta, `repr` o traza. En los schemas de Ninja, `SecretStr`.
7. **Autorización en la API, en cada endpoint, por permiso** (`require(Permission.X)`), nunca por rol ni por `is_staff`. Las guardas de la SPA son UX.
8. **Privado por defecto**: toda ruta exige sesión válida salvo la allowlist (`GET /auth/csrf`, `POST /auth/login`, `GET /api/v1/health` y `GET /meta/compliance`), verificada por test. `POST /auth/logout` exige sesión válida y CSRF (ADR-0049 §6, ADR-0051 §2).
9. **Campos no asignables** por la API: `role`, `is_active`, `is_staff`, `is_superuser`, `password`. Sólo el admin `/ops/` cambia `role` e `is_active`, y siempre a través de `accounts.services`.
10. **Cambio de rol, desactivación o reset**: actualizar y borrar **todas** las sesiones del usuario en la misma transacción.
11. **Mínimo privilegio en la base**: el ORM usa `vaaet_web_role`; cada dominio usa el engine de su rol SQL; nunca el administrativo (`RN-12`).

## 2. Ciclo de vida de las cuentas (decidido en ADR-0051 §1)

| Tema | Decisión | Por qué importa |
|---|---|---|
| **Política de contraseñas** | NIST SP 800-63B-4: mínimo **15** caracteres (no hay MFA), aceptar ≥ 64, sin composición ni expiración, lista de bloqueo (`CommonPasswordValidator` + validador propio con «vaaet», el email y el pseudónimo), permitir pegar | sin MFA, la contraseña es el único factor |
| **Alta del primer `super_admin`** | `manage.py bootstrap_super_admin`, idempotente, ejecutado por `db-migrate` tras las migraciones; lee email y contraseña de un secreto (SSM en la demo) y no hace nada si ya existe un `super_admin` activo; `createsuperuser` sólo en `dev` | nunca un usuario por defecto con contraseña conocida |
| **Cambio de la propia contraseña** | `POST /api/v1/auth/password` con la actual; `update_session_auth_hash` (rota la sesión actual) y borrar las demás en la misma transacción; errores en `422` por campo (ADR-0051 §2) | también limpia `must_change_password` |
| **Reset por `super_admin`** | contraseña temporal en `/ops/`, `must_change_password = true` y borrado de todas las sesiones; hasta cambiarla, la API responde `403 password_change_required` salvo `auth/me`, `auth/password` y `auth/logout` | no hay correo para un reset clásico |
| **Último `super_admin`** | el service rechaza desactivar, degradar o borrar al último `super_admin` activo y que uno se desactive a sí mismo (`select_for_update` sobre los activos; `/ops/` pasa por el mismo service) | evita dejar el sistema sin administración |
| **Pseudónimo de revisión** | lo genera el sistema al crear la cuenta: `rev-` + 8 caracteres base32 al azar; único, no editable y un `CHECK` rechaza `@` | `reviewer_id` sin PII (ADR-0049 §5) |
| **Baja** | las cuentas no se borran, se desactivan; el admin no ofrece borrar | el `reviewer_id` de cada validación siempre resuelve a una cuenta |

## 3. Modelo

```python
# accounts/models.py (extracto) — forma orientativa para T20
import base64
import secrets
import uuid
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager
from django.db import models
from django.db.models.functions import Lower


def new_pseudonym() -> str:
    """Pseudónimo de revisión: rev- + 8 caracteres base32 en minúsculas (ADR-0051 §1)."""
    return "rev-" + base64.b32encode(secrets.token_bytes(5)).decode().lower()


class Role(models.TextChoices):
    SUPER_ADMIN = "super_admin"
    ADMIN = "admin"
    OPERATOR = "operator"
    HITL_REVIEWER = "hitl_reviewer"
    DATA_ENGINEER = "data_engineer"
    ML_ENGINEER = "ml_engineer"


class User(AbstractBaseUser):
    """Cuenta de la aplicación. Sin username ni PermissionsMixin: los permisos salen del rol."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(max_length=254)
    role = models.CharField(max_length=32, choices=Role)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)          # derivado: sólo super_admin entra a /ops/
    reviewer_pseudonym = models.CharField(max_length=16, editable=False, default=new_pseudonym)  # "rev-" + 8 base32
    must_change_password = models.BooleanField(default=False)  # reset por super_admin (ADR-0051 §1)
    created_at = models.DateTimeField(auto_now_add=True)

    USERNAME_FIELD = "email"
    objects = UserManager()                                # normaliza el email y valida el rol

    class Meta:
        db_table = "user"
        constraints = [
            models.UniqueConstraint(Lower("email"), name="uq_user_email_ci"),
            models.CheckConstraint(condition=models.Q(role__in=Role.values), name="ck_user_role"),
            models.UniqueConstraint(fields=["reviewer_pseudonym"], name="uq_user_reviewer_pseudonym"),
            models.CheckConstraint(condition=~models.Q(reviewer_pseudonym="") & ~models.Q(reviewer_pseudonym__contains="@"),
                                   name="ck_user_reviewer_pseudonym"),
            models.CheckConstraint(condition=models.Q(is_staff=False) | models.Q(role=Role.SUPER_ADMIN),
                                   name="ck_user_staff_is_super_admin"),
        ]
```

- Sin `PermissionsMixin`: el admin necesita `has_perm`/`has_module_perms`, que se implementan sobre `Permission.USERS_MANAGE` para `super_admin` y devuelven `False` para el resto.
- La validación de la política (longitud, lista de bloqueo) usa `AUTH_PASSWORD_VALIDATORS` y se ejecuta en el `service`; los errores se traducen a `422` RFC 9457 **sin** repetir la contraseña.

## 4. Login

El flujo de sesión está en `auth-django-sessions-bff-python-ts` §3. Lo propio de cuentas:

- `authenticate(request, username=email, password=...)` con `AxesStandaloneBackend` primero y `ModelBackend` después.
- Cuentas inactivas: `ModelBackend` las rechaza; la respuesta es la misma que para una contraseña mala.
- El motivo real (`unknown_email`, `bad_password`, `locked`, `inactive`) va sólo al log interno.
- Mientras la cuenta está bloqueada, un intento no extiende el bloqueo (`AXES_RESET_COOL_OFF_ON_FAILURE_DURING_LOCKOUT = False`, verificalo en la versión instalada). Riesgo aceptado: un tercero puede bloquear una cuenta durante 15 min.

## 5. Autorización

### 5.1 Catálogo y mapeo

```python
# vaaet_api/platform/security.py — sin Django en la parte del catálogo
from enum import StrEnum


class Permission(StrEnum):
    MONITOR_VIEW = "monitor:view"
    HITL_REVIEW = "hitl:review"
    ANALYTICS_READ = "analytics:read"
    MEDALLION_OPERATE = "medallion:operate"
    ML_AUDIT = "ml:audit"
    ALERTS_CONFIGURE = "alerts:configure"
    ALERT_DESTINATIONS_MANAGE = "alert_destinations:manage"  # sólo super_admin; cambios con reautenticación de 5 min (ADR-0055 §1)
    # POST /api/v1/auth/reauthenticate: 204 o 403 reauthentication_failed (nunca 401), mismo bloqueo de django-axes.
    MODEL_VIEW = "model:view"
    SOURCES_MANAGE = "sources:manage"
    MEDIA_DELETE_ACCIDENT = "media:delete_accident"  # sólo super_admin: borrar el video de una ventana Accident efectiva (ADR-0061 §3)
    USERS_MANAGE = "users:manage"
    GOVERNANCE_VIEW = "governance:view"


ROLE_PERMISSIONS: dict[str, frozenset[Permission]] = {...}  # copia exacta de roles.md §5
```

- La **única fuente** es `roles.md` §5; un test parsea esa tabla y compara con `ROLE_PERMISSIONS` en ambos sentidos.
- Agregar un permiso = actualizar `roles.md` §5, el enum, el mapeo y la matriz de tests en el mismo PR, y un ADR si cambia qué puede hacer un rol.

### 5.2 Exigir permisos

```python
def require(request: HttpRequest, permission: Permission) -> Actor:
    """Falla cerrado: 401 sin sesión válida, 403 sin permiso o con rol desconocido."""
    user = request.user
    if not user.is_authenticated:
        raise NotAuthenticated()
    if permission not in ROLE_PERMISSIONS.get(user.role, frozenset()):
        raise Forbidden(permission)
    return Actor(user_id=user.pk, role=user.role)
```

- La sesión y el usuario se leen de la base en cada request: un cambio de rol o una desactivación rigen en el siguiente request, sin variantes «comprobadas» ni riesgo de permisos viejos.
- `401` = sin sesión válida; `403` = sin el permiso (o CSRF/`Origin` inválidos); `404` = recurso ajeno cuya existencia no debe revelarse (la sesión de otro usuario en `DELETE /auth/sessions/{id}`).
- Los recursos de VAAET son globales al despliegue: la autorización es por **permiso**. La excepción con dueño son las sesiones propias. Si aparece un recurso con dueño, la política por objeto va en el `service`, filtrando **en la query**.

### 5.3 Privado por defecto

```python
PUBLIC_ROUTES = {
    ("GET", "/api/v1/auth/csrf"), ("POST", "/api/v1/auth/login"),
    ("GET", "/api/v1/health"), ("GET", "/api/v1/meta/compliance"),
}


def test_every_non_public_route_requires_session(client, api_routes) -> None:
    for method, path in api_routes:                   # recorrido de las rutas registradas en NinjaAPI
        if (method, path) in PUBLIC_ROUTES:
            continue
        response = client.generic(method, sample_path(path), HTTP_ORIGIN=PUBLIC_ORIGIN)
        assert response.status_code in (401, 403), (method, path)   # 403 si el CSRF corta antes
```

- La exposición de la UI de docs de Ninja (`/api/v1/docs`) en `demo` **no está decidida**: el contrato ya vive en `contracts/openapi/`. Desactivala (`docs_url=None`) o agregala a la allowlist sólo con la decisión de `T20`.
- Un test estructural verifica que todo endpoint no público llama a `require(...)` o exige sesión.

### 5.4 Autorización de campos: Bandeja HITL ciega

`hitl:review` no alcanza: la respuesta de la cola **no** incluye la predicción del MLP hasta registrar la validación (Triage prioritario y Muestreo ciego, `SPEC-06`). El schema de salida no tiene el campo, y un test lo verifica. `Accident` exige además nota y contexto revisado (`RN-05`).

### 5.5 Admin `/ops/`

- `AdminSite.has_permission` exige `request.user.is_active` y `Permission.USERS_MANAGE` en su rol.
- Sólo `User` y `Session` registrados. Formularios sin `password` en claro; el reset usa una acción que llama a `accounts.services`.
- Las acciones de cambio de rol, desactivación y reset borran las sesiones (regla 10) y registran el evento en el log del admin.

## 6. Segunda barrera: roles SQL

En lugar de RLS, el ORM usa `vaaet_web_role` (sólo `vaaet_web`) y cada dominio usa el engine de su rol SQL (`roles.md` §3, ADR-0044 §8). Aunque un endpoint tenga un bug de autorización, no puede escribir donde su rol no tiene `GRANT`. No agregues RLS sin ADR.

## 7. Pruebas (criterios de `T20` y `SPEC-06`)

| Caso | Esperado |
|---|---|
| Enumeración | email inexistente, contraseña mala, cuenta bloqueada y desactivada → mismo cuerpo y código, tiempo comparable |
| Bloqueo | 5 fallos → bloqueada 15 min; éxito reinicia el contador |
| Rehash | hash con parámetros viejos → actualizado tras un login exitoso |
| Política | 64+ caracteres con espacios y emojis → aceptada; menos de 15, común, «vaaet», email o pseudónimo → `422` por campo sin eco |
| Reset | tras el reset, todo endpoint salvo `auth/me`, `auth/password` y `auth/logout` → `403 password_change_required`; cambiarla limpia la marca |
| Primer `super_admin` | `bootstrap_super_admin` dos veces → un solo `super_admin` |
| Pseudónimo | generado, no editable, sin `@` |
| Matriz | cada endpoint × 6 roles: `401` sin sesión, `403` sin permiso, `2xx` con permiso |
| Mapeo | `ROLE_PERMISSIONS` == `roles.md` §5 |
| Privado por defecto | test de §5.3 |
| Admin | sólo `super_admin` entra a `/ops/`; otros roles con `is_staff` forzado no pasan por el `CHECK` |
| Escalada | ningún schema de la API acepta `role`, `is_active` ni `is_staff` |
| Cambio de rol | la sesión del usuario deja de valer en el siguiente request |
| HITL ciega | la cola no expone la predicción antes del `POST` |
| Último `super_admin` | desactivarlo, degradarlo o desactivarse a sí mismo, también desde `/ops/` → error de validación |

## 8. Antipatrones

Exigir roles en lugar de permisos · usar `is_staff` o `is_superuser` como permiso de la API · `Group` o permisos por modelo como segunda fuente · catálogo distinto de `roles.md` §5 · `PermissionsMixin` "por las dudas" · cambiar `AUTH_USER_MODEL` después de la primera migración · backend de login que corta antes de ejecutar el hasher · página de bloqueo de axes en lugar del `401` genérico · mensajes distintos para bloqueada, inexistente o contraseña mala · reglas de composición o expiración periódica · contraseña en logs o en errores `422` · `role` o `is_active` asignables desde la API · lógica de negocio en `ModelAdmin` · usuario por defecto con contraseña conocida · `403` que revela un recurso ajeno · el rol administrativo desde la API · agregar tenants, RLS, Redis u OIDC sin ADR.

## 9. Definition of Done

- `User` según §3 en `vaaet_web`, con migración de Django y pruebas en PostgreSQL 17.
- Argon2 con parámetros medidos y rehash; login sin enumeración; axes configurado y probado.
- Ciclo de vida de §2 (ADR-0051 §1) implementado y probado (ACC-01 de `docs/testing.md`).
- `Permission` y `ROLE_PERMISSIONS` idénticos a `roles.md` §5, con test; `require()` en cada endpoint; privado por defecto con test; matriz `401`/`403` por rol.
- Cambio de rol, desactivación y reset borran todas las sesiones en la misma transacción.
- `argon2-cffi` y `django-axes` aprobados y registrados; `CHANGELOG.md` bajo `## [Sin publicar]`.
