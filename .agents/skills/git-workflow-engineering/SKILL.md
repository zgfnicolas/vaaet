---
name: git-workflow-engineering
description: Operar el flujo Git de VAAET — Git Flow con develop por defecto, PR de ticket a develop con Squash and merge, release/vX.Y.Z a main con merge commit, tag anotado vX.Y.Z sobre main que dispara release.yml, PR de sincronización main → develop con merge commit para devolver el CHANGELOG cerrado, y hotfix/vX.Y.Z — con nombres de rama ASCII ligados a tickets (t31, spec-09), Conventional Commits en español rioplatense formal (tipos y footers en inglés), CHANGELOG bajo [Sin publicar], configuración multiplataforma (Windows con core.symlinks=false y los enlaces de .claude/skills), hooks y su réplica en CI, recuperación y diagnóstico. Usala siempre que se cree una rama, se escriba un commit o título de PR, se prepare un release, hotfix o sincronización, se resuelva un conflicto de CHANGELOG, se toque .gitattributes/.editorconfig/plantilla de commit, o haya que deshacer algo en Git, aunque no se diga "workflow".
---

# Flujo Git de VAAET

Guía operativa para agentes, derivada de SKL-DEV-GIT-001 v2.0 y adaptada al repo. No reemplaza a [`CONTRIBUTING.md`](../../../CONTRIBUTING.md) §"Flujo de trabajo entre ramas", [`AGENTS.md`](../../../AGENTS.md) ni a [`.github/workflows/release.yml`](../../../.github/workflows/release.yml): ante conflicto, mandan ellos.

Principio: el flujo existe para que cada línea de `main` sea rastreable hasta su ticket y su entrada del `CHANGELOG.md`. Si una regla no reduce riesgo ni mejora trazabilidad, sobra.

Skills hermanas: `github-repository-governance` (rulesets, settings, seguridad de la plataforma), `github-cli-agentic` (cómo se ejecuta todo con `gh`), `cicd-github-actions` (pipelines), `pr-review-gate` y `pr` (revisión y cuerpo del PR).

## 0. Decisiones fijas (no las re-preguntes)

| Variable | Valor en VAAET |
|---|---|
| Idioma | Commits, PRs y CHANGELOG en **español rioplatense formal** (voseo imperativo: `agregá`, `corregí`, `documentá`). Tipos (`feat`, `fix`…), footers (`Refs:`, `Closes`, `BREAKING CHANGE:`, `Co-Authored-By:`) y prefijos de rama, en inglés. Código e identificadores en inglés (`AGENTS.md`) |
| Workflow | **Git Flow adaptado**: `main` (lo publicado) + `develop` (integración, rama por defecto) |
| Colaboración | Mantenedor único + agentes; repositorio público; sin contribuidores externos con escritura |
| Deploy | Manual y temporal (demo AWS, ADR-0043); el tag `vX.Y.Z` publica el GitHub Release |
| Versiones | Una sola en uso; SemVer con `CHANGELOG.md` escrito a mano (Keep a Changelog) |
| SO | Windows (Git Bash) + Linux en CI |

¿Por qué Git Flow y no GitHub Flow? Porque `main` debe reflejar sólo versiones cerradas con su sección del `CHANGELOG.md` (el tag público de `main` es el que exige el gate AGPL de la demo, ADR-0022), mientras `develop` integra tickets a diario. No agregues ramas permanentes nuevas.

## 1. Reglas duras

- Nunca push directo, *force push* ni borrado sobre `main` o `develop`: todo entra por PR con CI en verde (rulesets `protect-main` y `protect-develop`).
- Los agentes no hacen commit, push, tag ni merge sin confirmación explícita del usuario (`AGENTS.md`, límites).
- Una dirección de flujo: `ticket → develop → release/* → main → develop`. Nada se arregla "en `main`" sin volver a `develop`.
- Cada PR que cambia comportamiento observable o documentación normativa agrega su entrada en `CHANGELOG.md` bajo `## [Sin publicar]`.
- Un tag `v*` no se mueve ni se borra (ruleset `protect-immutable-tags`); un error se corrige con una versión nueva.
- Ningún secreto, `.env`, DSN, video ni binario `.pt`/`.keras`/`.joblib`/`.h5` entra al índice. Un secreto commiteado se **rota**, no sólo se borra.
- Historia publicada no se reescribe: en ramas compartidas, `git revert`.

## 2. Ramas

| Rama | Desde | Hacia | Merge | Vida |
|---|---|---|---|---|
| Ticket: prefijos de [`CONTRIBUTING.md`](../../../CONTRIBUTING.md) (`feat/`, `fix/`, `docs/`, `refactor/`, `test/`, `perf/`, `ci/`, `build/`, `chore/`) | `develop` | `develop` | **Squash and merge** | Un ticket; se borra al mergear (automático) |
| `release/vX.Y.Z` | `develop` | `main` | **Create a merge commit** | Hasta el tag |
| `sync/vX.Y.Z-main-to-develop` | `main` (sólo si hay conflicto, §5) | `develop` | **Create a merge commit** | Hasta el merge |
| `hotfix/vX.Y.Z` | `main` (el tag vigente) | `main`, luego sync a `develop` | **Create a merge commit** | Hasta el tag |

Nombre: `<tipo>/<ticket>-<descripcion-kebab>`, minúsculas, ASCII, sin tildes ni ñ, ≤ 60 caracteres. El ticket es el identificador del roadmap en minúsculas cuando existe (`feat/t31-appshell-login`, `docs/spec-09-wcag-22`); si no hay ticket, sólo la descripción (`chore/skills-git-github-gh`).

```sh
# Patrón de referencia (para un futuro check en CI; hoy no se valida automáticamente)
'^(main|develop|(feat|fix|docs|refactor|test|perf|ci|build|chore)/[a-z0-9]+(-[a-z0-9]+)*|(release|hotfix)/v[0-9]+\.[0-9]+\.[0-9]+|sync/v[0-9]+\.[0-9]+\.[0-9]+-main-to-develop)$'
```

Una rama de ticket con más de una semana sin mergear es una alerta: dividí el ticket.

## 3. Commits y títulos de PR

```
<tipo>(<scope opcional>)<!>: <verbo en voseo formal> <resultado concreto>

<cuerpo opcional: por qué, riesgos, migración>

Refs: #88
BREAKING CHANGE: <qué deja de funcionar y cómo migrar>
Co-Authored-By: <agente> <noreply@…>
```

- Tipos: `feat`, `fix`, `perf`, `refactor`, `test`, `docs`, `build`, `ci`, `chore`, `style`, `revert`.
- Scopes: los de [`.git-commit-template.txt`](../../../.git-commit-template.txt) (`core`, `persistence`, `ml`, `api`, `web`, `infra`, `docs`, `ci`, `skills`, `deps`, `release`, entre otros).
- Asunto ≤ 72 caracteres, sin punto final. Ejemplos reales: `docs(roles): otorgá model:view a ml_engineer`, `refactor(ml): separá métricas y widgets…`.
- Con Squash and merge, **el título del PR es el commit de `develop`**: escribilo con la misma convención; GitHub agrega ` (#N)`.
- Footers: `Refs: #N` en el commit; `Closes #N` en el cuerpo del PR cierra el issue al mergear en `develop` (rama por defecto).
- La plantilla local es [`.git-commit-template.txt`](../../../.git-commit-template.txt): `git config commit.template .git-commit-template.txt`.
- No mezcles en un PR formateo masivo con cambios de lógica.

## 4. Ciclo de un ticket

```sh
git switch develop && git pull --ff-only
git switch -c feat/t31-appshell-login
# … cambios + validación del componente (AGENTS.md §Comandos) + CHANGELOG [Sin publicar] …
git add <archivos> && git commit -F <mensaje>   # con confirmación del usuario
git push -u origin HEAD             # con confirmación del usuario
gh pr create --base develop --title "feat(web): …" --body-file <archivo>
```

Antes de abrir el PR: `/pr-review-gate` o los revisores de `.claude/agents/`. Para actualizar una rama propia: `git fetch && git rebase origin/develop` y `git push --force-with-lease --force-if-includes` (nunca sobre ramas ajenas; como todo push, con confirmación del usuario).

## 5. Release, sincronización y hotfix

Resumen operativo; el procedimiento canónico es [`CONTRIBUTING.md`](../../../CONTRIBUTING.md) §"Flujo de trabajo entre ramas".

**Release `vX.Y.Z`**

1. `git switch develop && git pull --ff-only && git switch -c release/vX.Y.Z`.
2. En `CHANGELOG.md`: renombrá `## [Sin publicar]` a `## [X.Y.Z] - AAAA-MM-DD`, abrí un `## [Sin publicar]` vacío arriba (el archivo no usa enlaces de comparación). Ajustá versiones de paquetes si corresponde.
3. Commit `chore(release): prepará vX.Y.Z`, PR `release/vX.Y.Z → main`, **Create a merge commit**.
4. Sobre el merge commit de `main`: `git switch main && git pull --ff-only && git tag -a vX.Y.Z -m "Release vX.Y.Z" && git push origin vX.Y.Z`. `release.yml` verifica que el tag esté en `main`, que exista `## [X.Y.Z]` con contenido y publica el GitHub Release.

**Sincronización `main → develop`** (siempre tras un release o hotfix)

- Sin conflicto: PR con base `develop` y head `main`, **Create a merge commit**.
- Con conflicto (típico: `## [Sin publicar]` de `develop` recibió entradas nuevas durante el release): `main` está protegida, así que no podés resolver en el head. Creá `sync/vX.Y.Z-main-to-develop` desde `main`, ejecutá `git merge origin/develop`, resolvé dejando las entradas nuevas bajo `## [Sin publicar]` y la sección `## [X.Y.Z]` intacta, y abrí el PR a `develop` con merge commit.

**Hotfix `vX.Y.Z`**: `hotfix/vX.Y.Z` desde `main` → fix + entrada `## [X.Y.Z]` → PR a `main` (merge commit) → tag → sincronización a `develop` como arriba.

Comprobación posterior: `git log --oneline --graph -15 origin/main origin/develop` y `gh release view vX.Y.Z`.

## 6. Configuración multiplataforma

- [`.gitattributes`](../../../.gitattributes) manda: `* text=auto eol=lf` y binarios marcados. Dejá `core.autocrlf=false`. Si agregás scripts `.ps1`/`.bat`, sumá `eol=crlf`.
- [`.editorconfig`](../../../.editorconfig) fija UTF-8, LF y sangrías (4 en Python).
- **Enlaces de `.claude/skills/`** son symlinks Git (modo `120000`) hacia `../../.agents/skills/<nombre>`. En Windows con `core.symlinks=false`, `ln -s` copia el directorio y rompe el modo. Registrá cada enlace así:

  ```sh
  s=<nombre>
  printf '%s' "../../.agents/skills/$s" > ".claude/skills/$s"
  h=$(printf '%s' "../../.agents/skills/$s" | git hash-object -w --stdin)
  git update-index --add --cacheinfo "120000,$h,.claude/skills/$s"
  ```

  Verificá con `git ls-files -s .claude/skills/$s` (debe empezar con `120000`).
- Nombres que difieren sólo en mayúsculas o inválidos en Windows (`con`, `aux`, `:`): prohibidos.
- Windows: `git config --global core.longpaths true`.

Configuración personal recomendada (no se versiona): `pull.ff=only`, `fetch.prune=true`, `push.autoSetupRemote=true`, `rebase.autoSquash=true`, `rebase.updateRefs=true`, `merge.conflictStyle=zdiff3`, `rerere.enabled=true`, `diff.algorithm=histogram`, `init.defaultBranch=main`.

## 7. Hooks y su réplica en CI

Hoy no hay hooks de Git versionados: las barreras son los hooks `PreToolUse` de los agentes (`.claude/hooks/`, `.codex/hooks/`), los rulesets y el CI. Propuestas, cada una con aprobación (agregan herramientas):

| Control | Local (propuesta) | CI |
|---|---|---|
| Ruff, espacios, conflictos | `pre-commit` con `ruff-pre-commit` y `pre-commit-hooks` | Ya existe (`repository-quality`, jobs por componente) |
| Secretos | `gitleaks` en `pre-commit` | Sin `gitleaks` local; del lado de GitHub, *secret scanning* + *push protection* activados desde 2026-12-08 (ver `github-repository-governance`) |
| Formato del commit | `conventional-pre-commit` en `commit-msg` | Propuesta: validar el **título del PR** (es el commit con squash) |
| Nombre de rama | — | Propuesta: patrón de §2 |

Un hook nunca es la única barrera: `--no-verify` lo saltea.

## 8. Recuperación (chuleta)

| Situación | Comando |
|---|---|
| Sacar del stage | `git restore --staged <ruta>` |
| Corregir el último commit **local** | `git commit --amend` |
| Deshacer el último commit local manteniendo cambios | `git reset --soft HEAD~1` (Claude Code pide confirmación para todo `git reset`) |
| Deshacer algo ya en `develop`/`main` | PR con `git revert <sha>` |
| Commit perdido tras reset/rebase | `git reflog` → `git switch -c rescate <sha>` |
| Abortar rebase o merge | `git rebase --abort` / `git merge --abort` |
| Trabajar un hotfix sin tocar tu rama | `git worktree add ../vaaet-hotfix hotfix/vX.Y.Z` |
| Encontrar la regresión | `git bisect start; git bisect bad; git bisect good vX.Y.Z; git bisect run <script>` |
| Limpiar ramas locales mergeadas | `git fetch --prune && git branch --merged develop` (revisá la lista antes de borrar) |

Antes de algo destructivo: `git status` y `git log --oneline --graph -15`. Un agente no ejecuta `reset --hard`, `push --force` ni borrado de ramas remotas sin confirmación.

## 9. Antipatrones

Ramas por persona o por ambiente · tickets de semanas · `release/*` que recibe features · arreglar en `main` sin sincronizar · resolver conflictos de sync empujando a `main` · títulos de PR fuera de la convención (quedan en `develop`) · tipos o footers traducidos (`característica:`, `Referencias:`) · commits `wip`, `update`, `final2` · tag sobre un commit que no está en `main` · mover un tag · `ln -s` en Windows para `.claude/skills` · secretos "borrados" sin rotar · confiar sólo en hooks.

## 10. Definition of Done

- Rama con nombre válido desde la base correcta; PR con título convencional, plantilla completa y `Closes #N`.
- `CHANGELOG.md` actualizado; validación del componente ejecutada; revisores en verde.
- Release: sección `## [X.Y.Z]` cerrada, PR a `main` con merge commit, tag anotado, Release publicado y PR de sincronización a `develop` mergeado.
