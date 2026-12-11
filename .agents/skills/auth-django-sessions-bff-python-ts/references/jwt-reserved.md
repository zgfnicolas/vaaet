# JWT reservado (no se implementa hasta su disparador)

[ADR-0049](../../../../docs/adr/0049-django-ninja-react-spa-and-django-sessions.md) §10 reserva el JWT. El diseño completo de claves, claims y refresh está en [ADR-0048](../../../../docs/adr/0048-hybrid-asymmetric-jwt-and-rotating-refresh.md) §1–§3, que queda como referencia. Al activarlo, abrí un ADR que precise qué variante se adopta, reactivá `T58` (rotación de claves) y pedí aprobación para PyJWT (`PyJWT[crypto]`).

## Reglas comunes

- EdDSA (Ed25519), `kid` y `typ: at+jwt`. Nunca HS256, `none` ni el `alg` del token: allowlist.
- JWKS público en `GET /.well-known/jwks.json` con las claves `next`, `active` y `retiring`.
- Tabla `signing_keys` (propuesta: de **Alembic**, no de Django; la fija el ADR que active el disparador) con estados `next` → `active` → `retiring` → `retired` y `compromised`; la API sólo la lee, la identidad administrativa la escribe.
- Privada en SSM o archivo local, nunca en Git, base, imagen ni logs.
- `sub` es el UUID del usuario; sin email ni datos personales en el payload.
- El navegador sigue con la sesión de Django: nunca recibe un JWT.

## Variante A: JWT internos emitidos desde la sesión

Disparador: el primer servicio interno consumido por HTTP.

```python
# accounts/internal_tokens.py — forma orientativa
import hashlib, time, uuid
import jwt


def mint_internal_token(request, *, audience: str, scope: list[str]) -> str:
    now = int(time.time())
    claims = {
        "iss": settings.public_origin, "sub": str(request.user.pk), "aud": audience,
        "iat": now, "nbf": now, "exp": now + 120, "jti": str(uuid.uuid4()),
        "role": request.user.role, "scope": " ".join(scope),
        "sid": hashlib.sha256(request.session.session_key.encode()).hexdigest()[:32],   # nunca la key real
    }
    return jwt.encode(claims, signing.active_private_key(), algorithm="EdDSA",
                      headers={"kid": signing.active_kid(), "typ": "at+jwt"})
```

- Se emite **por llamada**, sólo con una sesión válida, y se envía en `Authorization: Bearer` hacia el servicio.
- El servicio valida firma, `iss`, `aud` (su propio nombre), `exp`, `nbf` y `typ`, con el JWKS cacheado y recarga ante `kid` desconocido.
- Revocar la sesión corta el acceso en ≤ 2 min.
- Llamadas con timeout explícito, fuera de toda transacción, con allowlist de servicios; nunca un proxy genérico por path.

## Variante B: tokens de un proveedor OIDC

Disparador: SSO con Keycloak, Cognito u otro proveedor cuyos tokens exija una API.

- Login con un backend OIDC de Django (Authorization Code + PKCE); `access_token`, `refresh_token` y `expires_at` se guardan **en la sesión del servidor**.
- Antes de usar el access, si vence en menos de 60 s, se renueva con un lock por sesión (advisory lock de PostgreSQL mientras no haya Redis) para que dos requests no usen el mismo refresh.
- Si la renovación falla (`invalid_grant`), se borra la sesión y se responde `401`.
- La cookie de sesión pasa a `SameSite=Lax` (ADR-0049 §11); CSRF y `Origin` siguen protegiendo las mutaciones.

## Clientes que no son navegador

Disparador: el primer cliente móvil o CLI.

- Access de 10 min y refresh opaco de 256 bits, hasheado, rotado en cada uso por familias, con detección de reutilización que revoca la familia completa (ADR-0048 §3).
- Las tablas `refresh_token_families` y `refresh_tokens` serían de Alembic, referenciando el UUID del usuario sin FK hacia `vaaet_web`.
- En el dispositivo: Keychain, Keystore o el keyring del sistema; nunca archivos de texto.
