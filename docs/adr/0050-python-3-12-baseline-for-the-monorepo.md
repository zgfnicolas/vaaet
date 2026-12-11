# ADR-0050 — Python 3.12–3.13 como base de todo el monorepo

- Estado: Aceptada (implementación pendiente en un ticket de `SPEC-14`; el estado vigente lo define [`README.md`](README.md))
- Fecha: 2026-12-10
- Decisor: Facundo Nicolás González
- Complementa: ADR-0044 §10 (workspace uv) y ADR-0049 §1 (Django 6.x)
- Precisa o reemplaza en parte, sin modificar los ADR anteriores:
  - ADR-0044 §10, viñeta «CI prueba 3.10–3.13»: pasa a 3.12–3.13;
  - `RNF-01` de [`docs/prd.md`](../prd.md): la portabilidad deja de incluir Python 3.10 y 3.11.

## Contexto

El workspace uv de ADR-0044 §10 resuelve **un único `uv.lock`** para todos sus miembros, y uv exige que cada versión de Python de la matriz de CI satisfaga el `requires-python` de **todos** los miembros a la vez. ADR-0049 sumó `vaaet-app/api` con Django 6.x, que exige Python ≥ 3.12. Con `vaaet-core`, `vaaet-persistence` y `vaaet-ml` declarando 3.10–3.13, la matriz de CI 3.10–3.13 deja de resolverse en cuanto la API entra al workspace.

Hechos del entorno:

- Python 3.10 dejó de recibir parches de seguridad en octubre de 2026; 3.11 los recibe hasta octubre de 2027.
- Google Colab, el único entorno de ejecución del laboratorio, corre Python 3.12.
- `.python-version` ya fija 3.12 para desarrollo.

## Opciones consideradas

1. **Subir todo el monorepo a 3.12–3.13** *(elegida)*.
2. Sacar `vaaet-app/api` del workspace con su propio `uv.lock`: descartada porque pierde la versión única por dependencia que justificó `SPEC-14` y duplica la resolución de `vaaet-core`.
3. Usar Django 5.2 LTS, que acepta 3.10: descartada porque elige un framework más viejo sólo para sostener un Python sin soporte.

## Decisión

- `requires-python = ">=3.12,<3.14"` en `vaaet-core`, `vaaet-persistence`, `vaaet-ml` y `vaaet-app/api`.
- CI prueba 3.12 y 3.13 con `uv sync --locked --python 3.x`; `.python-version` sigue en 3.12.
- `RNF-01` pasa a «Python 3.12–3.13»; las demás condiciones de portabilidad no cambian.
- La reapertura a 3.14 se decide cuando Colab y las dependencias de visión e inferencia (PyTorch, TensorFlow, Ultralytics) la soporten.
- La implementación (`requires-python`, matriz de CI y reglas de compatibilidad de las skills) va en un ticket propio bajo `SPEC-14`, antes o junto con `T55`.

## Motivos

- Mantiene un solo `uv.lock` para todo el repo.
- Ningún entorno real del proyecto usa 3.10 ni 3.11.
- Habilita sintaxis y tipado de 3.12 (`type` aliases, genéricos PEP 695) sin capas de compatibilidad.

## Consecuencias

- (+) La matriz de CI se reduce a dos versiones y coincide con la de la API.
- (+) Se eliminan las ramas de compatibilidad para 3.10/3.11.
- (−) Quien use el core fuera de Colab con 3.10 o 3.11 debe actualizar Python.
- (−) Hay que verificar que los wheels de las dependencias de visión e inferencia existan para 3.12 y 3.13 al implementar.
