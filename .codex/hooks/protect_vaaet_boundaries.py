#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 VAAET Contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Hook PreToolUse de OpenAI Codex para proteger secretos, fronteras y migraciones."""

from __future__ import annotations

import json
import re
import shlex
import sys
from pathlib import PurePosixPath
from typing import Any

WRITE_TOOLS = frozenset({"Edit", "Write", "MultiEdit", "NotebookEdit", "apply_patch"})
SHELL_TOOLS = frozenset({"Bash", "shell", "shell_command", "exec_command"})
PATH_KEYS = ("file_path", "notebook_path", "path")
PATCH_HEADER_RE = re.compile(
    r"^\*\*\*\s+(?:Add File|Update File|Delete File|Move to):\s*(.+)$",
    re.MULTILINE,
)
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
PRIVATE_DATA_SEGMENT = "vaaet-ml/data/private"
SETTINGS_REL_PATH = "vaaet-core/src/vaaet/settings.py"
MUTATION_RE = re.compile(
    r"(?:^|[\s;|&]+)(?:rm|mv|cp|tee|touch|mkdir|truncate|chmod|chown)\b|\bsed\s+-i|>>?"
)


def _normalize_path(raw_path: str) -> str:
    """Normaliza separadores POSIX y recorta prefijos relativos redundantes."""
    norm = raw_path.strip().replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    return norm


def _is_private_data_path(norm: str) -> bool:
    """Detecta rutas dentro de vaaet-ml/data/private/."""
    return f"/{PRIVATE_DATA_SEGMENT}/" in f"/{norm}/"


def _is_secret_path(raw_path: str) -> bool:
    """Determina si una ruta apunta a secretos, certificados o datos privados."""
    norm = _normalize_path(raw_path)
    if not norm:
        return False
    posix = PurePosixPath(norm)
    name = posix.name
    if name == ".env.example":
        return False
    if name == ".env" or name.startswith(".env."):
        return True
    if "secrets" in posix.parts or _is_private_data_path(norm):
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


def _extract_patch_paths(patch_text: str) -> list[str]:
    """Extrae rutas afectadas desde encabezados apply_patch de Codex."""
    return [match.strip() for match in PATCH_HEADER_RE.findall(patch_text) if match.strip()]


def _extract_paths(tool_name: str, tool_input: Any) -> list[str]:
    """Extrae rutas desde tool_input (diccionario o texto de apply_patch)."""
    if isinstance(tool_input, str):
        return _extract_patch_paths(tool_input) if tool_name == "apply_patch" else []
    if not isinstance(tool_input, dict):
        return []
    paths: list[str] = []
    for key in PATH_KEYS:
        value = tool_input.get(key)
        if isinstance(value, str) and value.strip():
            paths.append(value)
    if tool_name == "apply_patch":
        for key in ("patch", "input"):
            patch_val = tool_input.get(key)
            if isinstance(patch_val, str):
                paths.extend(_extract_patch_paths(patch_val))
    return paths


def _extract_command(tool_input: Any) -> str:
    """Obtiene el comando shell desde tool_input."""
    if not isinstance(tool_input, dict):
        return ""
    for key in ("command", "cmd"):
        value = tool_input.get(key)
        if isinstance(value, str) and value.strip():
            return value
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
    for segment in re.split(r"(?:&&|\|\||;|\|)", command):
        tokens = _tokenize_command(segment)
        if not tokens or tokens[0] != "rm":
            continue
        short_flags = "".join(t[1:] for t in tokens[1:] if t.startswith("-") and not t.startswith("--"))
        has_r = "r" in short_flags or "R" in short_flags or "--recursive" in tokens
        has_f = "f" in short_flags or "--force" in tokens
        if has_r and has_f:
            return True
    return False


def _check_write_path(path: str) -> str | None:
    """Valida reglas de escritura sobre migraciones, vaaet-app/ y binarios ML."""
    if _is_published_migration(path):
        return f"Prohibido modificar migración Alembic publicada: {path} (RN-12)."
    if _is_forbidden_vaaet_app_target(path):
        return f"vaaet-app/ está reservado; prohibido crear o editar {path}."
    if PurePosixPath(_normalize_path(path)).name.endswith(ML_BINARY_SUFFIXES):
        return f"Prohibido escribir o versionar binarios ML: {path}."
    return None


def _check_shell_mutations(command: str, tokens: list[str]) -> str | None:
    """Bloquea staging de binarios ML y mutaciones sobre fronteras o settings.py."""
    if re.search(r"\b(?:git\s+add|git\s+stage|dvc\s+add)\b", command):
        for token in tokens:
            if _normalize_path(token).endswith(ML_BINARY_SUFFIXES):
                return (
                    "Prohibido agregar binarios ML (.pt/.keras/.joblib/.h5) "
                    "al control de versiones."
                )
    if not MUTATION_RE.search(command):
        return None
    for token in tokens:
        if reason := _check_write_path(token):
            return reason
        if _is_settings_path(token):
            return (
                f"Para modificar {SETTINGS_REL_PATH} usá edición controlada con "
                "aprobación explícita en lugar de comandos shell."
            )
    return None


def _evaluate_shell(command: str) -> str | None:
    """Evalúa comandos shell contra secretos, fronteras, sudo, rm -rf y settings."""
    if not command.strip():
        return None
    if re.search(r"(?:^|[;&|]+\s*)sudo\b", command):
        return "Prohibido ejecutar comandos con sudo."
    if _has_recursive_force_rm(command):
        return "Prohibido ejecutar rm recursivo y forzado (-rf)."

    tokens = _tokenize_command(command)
    for token in tokens:
        if _is_secret_path(token):
            return f"Acceso denegado a archivo sensible o secreto: {token}."
    return _check_shell_mutations(command, tokens)


def evaluate_payload(payload: dict[str, Any]) -> str | None:
    """Devuelve motivo de bloqueo o None si la llamada PreToolUse está permitida."""
    tool_name = str(payload.get("tool_name", "")).strip()
    tool_input = payload.get("tool_input")
    paths = _extract_paths(tool_name, tool_input)

    for path in paths:
        if _is_secret_path(path):
            return f"Acceso denegado a archivo sensible o secreto: {path}."

    if tool_name in WRITE_TOOLS:
        for path in paths:
            if reason := _check_write_path(path):
                return reason

    if tool_name in SHELL_TOOLS:
        return _evaluate_shell(_extract_command(tool_input))
    return None


def main() -> int:
    """Lee evento PreToolUse por stdin; retorna 2 al bloquear o 0 al permitir."""
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError as exc:
        print(f"Payload JSON inválido en hook PreToolUse: {exc}.", file=sys.stderr)
        return 2

    if not isinstance(payload, dict):
        print("Payload JSON inesperado en hook PreToolUse (se esperaba objeto).", file=sys.stderr)
        return 2

    if reason := evaluate_payload(payload):
        print(reason, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
