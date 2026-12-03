#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 VAAET Contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Hook PreToolUse para proteger secretos, fronteras del monorepo y migraciones."""

from __future__ import annotations

import json
import re
import shlex
import sys
from pathlib import PurePosixPath
from typing import Any

WRITE_TOOLS = frozenset(
    {
        "write_file",
        "write_to_file",
        "edit_file",
        "replace_file_content",
        "multi_replace_file_content",
        "delete_file",
    }
)
COMMAND_TOOLS = frozenset({"run_command", "run_terminal_command"})
PATH_ARG_KEYS = (
    "Path",
    "path",
    "TargetFile",
    "AbsolutePath",
    "file_path",
    "SearchPath",
    "SearchDirectory",
    "DirectoryPath",
)
COMMAND_ARG_KEYS = ("CommandLine", "command", "Command")

PUBLISHED_MIGRATION_PREFIXES = (
    "20260804_0001",
    "20260806_0002",
    "20260905_0003",
    "20260909_0004",
    "20260911_0005",
    "20260920_0006",
)
ML_BINARY_SUFFIXES = (".pt", ".keras", ".joblib", ".h5")
SECRET_SUFFIXES = (".vaaet-view-plan.private.json", ".pem", ".key")
MUTATION_RE = re.compile(
    r"(?:^|[\s;|&]+)(?:rm|mv|cp|tee|touch|mkdir|truncate|chmod|chown)\b|\bsed\s+-i|>>?"
)
SETTINGS_REL_PATH = "vaaet-core/src/vaaet/settings.py"


def _result(decision: str, reason: str = "") -> dict[str, str]:
    """Construye la respuesta JSON esperada por Antigravity CLI."""
    if not reason:
        return {"decision": decision}
    return {"decision": decision, "reason": reason}


def _normalize_path(raw_path: str) -> str:
    """Normaliza separadores POSIX y recorta prefijos relativos redundantes."""
    norm = raw_path.strip().replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    return norm


def _is_secret_path(raw_path: str) -> bool:
    """Determina si una ruta apunta a secretos, credenciales o artefactos privados."""
    norm = _normalize_path(raw_path)
    if not norm:
        return False
    posix = PurePosixPath(norm)
    name = posix.name
    if name == ".env.example":
        return False
    if name == ".env" or name.startswith(".env."):
        return True
    if "secrets" in posix.parts:
        return True
    if norm == ".dvc/config.local" or norm.endswith("/.dvc/config.local"):
        return True
    return name.endswith(SECRET_SUFFIXES)


def _is_published_migration(raw_path: str) -> bool:
    """Detecta migraciones Alembic publicadas (0001-0006) que son inmutables."""
    name = PurePosixPath(_normalize_path(raw_path)).name
    return name.endswith(".py") and name.startswith(PUBLISHED_MIGRATION_PREFIXES)


def _is_forbidden_vaaet_app_target(raw_path: str) -> bool:
    """Detecta escrituras dentro de vaaet-app/ fuera de vaaet-app/README.md."""
    norm = _normalize_path(raw_path)
    posix = PurePosixPath(norm)
    if "vaaet-app" not in posix.parts:
        return False
    return not (norm == "vaaet-app/README.md" or norm.endswith("/vaaet-app/README.md"))


def _is_settings_path(raw_path: str) -> bool:
    """Identifica el módulo sensible de configuración en vaaet-core."""
    norm = _normalize_path(raw_path)
    return norm == SETTINGS_REL_PATH or norm.endswith(f"/{SETTINGS_REL_PATH}")


def _extract_paths(args: dict[str, Any]) -> list[str]:
    """Extrae posibles rutas desde los argumentos de una herramienta."""
    paths: list[str] = []
    for key in PATH_ARG_KEYS:
        value = args.get(key)
        if isinstance(value, str) and value.strip():
            paths.append(value)
    return paths


def _extract_command(args: dict[str, Any]) -> str:
    """Obtiene la línea de comandos desde los argumentos de run_command."""
    for key in COMMAND_ARG_KEYS:
        value = args.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _tokenize_command(command: str) -> list[str]:
    """Tokeniza comandos de shell de forma tolerante a comillas sin cerrar."""
    try:
        tokens = shlex.split(command)
    except ValueError:
        tokens = command.split()
    expanded: list[str] = []
    for token in tokens:
        for piece in re.split(r"[=<>]", token):
            cleaned = piece.strip("\"'`;,&|")
            if cleaned:
                expanded.append(cleaned)
    return expanded


def _has_recursive_force_rm(command: str) -> bool:
    """Detecta invocaciones destructivas de rm recursivo y forzado."""
    segments = re.split(r"(?:&&|\|\||;|\|)", command)
    for segment in segments:
        tokens = _tokenize_command(segment)
        if not tokens or tokens[0] != "rm":
            continue
        short_flags = "".join(t[1:] for t in tokens[1:] if t.startswith("-") and not t.startswith("--"))
        has_r = "r" in short_flags or "R" in short_flags or "--recursive" in tokens
        has_f = "f" in short_flags or "--force" in tokens
        if has_r and has_f:
            return True
    return False


def _evaluate_write_path(path: str) -> dict[str, str] | None:
    """Evalúa reglas de escritura/edición sobre una ruta concreta."""
    if _is_published_migration(path):
        return _result("deny", f"Prohibido modificar migración Alembic publicada: {path} (RN-12).")
    if _is_forbidden_vaaet_app_target(path):
        return _result("deny", f"vaaet-app/ está reservado; prohibido crear o editar {path}.")
    if PurePosixPath(_normalize_path(path)).name.endswith(ML_BINARY_SUFFIXES):
        return _result("deny", f"Prohibido versionar o escribir binarios ML: {path}.")
    if _is_settings_path(path):
        return _result("force_ask", f"Editar {SETTINGS_REL_PATH} requiere confirmación explícita.")
    return None


def _check_command_secrets(tokens: list[str]) -> dict[str, str] | None:
    """Bloquea acceso por comando a rutas de secretos o certificados."""
    for token in tokens:
        if _is_secret_path(token):
            return _result("deny", f"Acceso denegado a archivo sensible o secreto: {token}.")
    return None


def _check_command_boundaries(command: str, tokens: list[str]) -> dict[str, str] | None:
    """Bloquea mutaciones prohibidas, binarios ML en staging, sudo y rm -rf."""
    if re.search(r"(?:^|[;&|]+\s*)sudo\b", command):
        return _result("deny", "Prohibido ejecutar comandos con sudo.")
    if _has_recursive_force_rm(command):
        return _result("deny", "Prohibido ejecutar rm recursivo y forzado (-rf).")
    if re.search(r"\b(?:git\s+add|git\s+stage|dvc\s+add)\b", command):
        if any(_normalize_path(tok).endswith(ML_BINARY_SUFFIXES) for tok in tokens):
            return _result("deny", "Prohibido agregar binarios ML (.pt/.keras/.joblib/.h5) al control de versiones.")
    if MUTATION_RE.search(command):
        for tok in tokens:
            decision = _evaluate_write_path(tok)
            if decision and decision["decision"] == "deny":
                return decision
    return None


def _check_command_force_ask(command: str, tokens: list[str]) -> dict[str, str] | None:
    """Exige confirmación explícita para comandos sensibles de Git, Alembic, DVC y settings."""
    if re.search(r"\bgit\s+(?:-\S+\s+)*push\b", command):
        return _result("force_ask", "git push requiere confirmación humana explícita.")
    if re.search(r"\bgit\b.*\breset\b.*\s--hard\b", command):
        return _result("force_ask", "git reset --hard requiere confirmación humana explícita.")
    if re.search(r"(?:^|[;&|]+\s*)(?:alembic\b|python[0-9.]*\s+-m\s+alembic\b)", command):
        return _result("force_ask", "Los comandos Alembic requieren confirmación humana explícita.")
    if re.search(r"\bdvc\s+(?:push|remote)\b", command):
        return _result("force_ask", "Comandos dvc push / dvc remote requieren confirmación humana explícita.")
    if MUTATION_RE.search(command) and any(_is_settings_path(tok) for tok in tokens):
        return _result("force_ask", f"Modificar {SETTINGS_REL_PATH} requiere confirmación explícita.")
    return None


def evaluate_command(command: str) -> dict[str, str]:
    """Evalúa un comando de terminal contra las guardas del repositorio."""
    if not command:
        return _result("allow")
    tokens = _tokenize_command(command)
    for check in (
        _check_command_secrets(tokens),
        _check_command_boundaries(command, tokens),
        _check_command_force_ask(command, tokens),
    ):
        if check is not None:
            return check
    return _result("allow")


def evaluate_payload(payload: dict[str, Any]) -> dict[str, str]:
    """Evalúa el payload JSON PreToolUse y devuelve allow, deny o force_ask."""
    tool_call = payload.get("toolCall")
    if not isinstance(tool_call, dict):
        return _result("allow")
    tool_name = str(tool_call.get("name", "")).strip()
    args = tool_call.get("args")
    if not isinstance(args, dict):
        return _result("allow")

    for path in _extract_paths(args):
        if _is_secret_path(path):
            return _result("deny", f"Acceso denegado a archivo sensible o secreto: {path}.")

    if tool_name in WRITE_TOOLS:
        for path in _extract_paths(args):
            decision = _evaluate_write_path(path)
            if decision is not None:
                return decision

    if tool_name in COMMAND_TOOLS:
        return evaluate_command(_extract_command(args))

    return _result("allow")


def main() -> int:
    """Lee un evento PreToolUse desde stdin e imprime la decisión JSON en stdout."""
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError as exc:
        output = _result("force_ask", f"Payload JSON inválido en hook PreToolUse: {exc}.")
        print(json.dumps(output, ensure_ascii=False))
        return 0

    decision = evaluate_payload(payload if isinstance(payload, dict) else {})
    print(json.dumps(decision, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
