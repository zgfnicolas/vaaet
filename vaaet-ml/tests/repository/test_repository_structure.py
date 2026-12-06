# SPDX-FileCopyrightText: 2026 VAAET Contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import ast
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

ML_ROOT = Path(__file__).resolve().parents[2]
WORKSPACE_ROOT = ML_ROOT.parent
REPO_ROOT = ML_ROOT
SCRIPTS_DIR = ML_ROOT / "scripts"
NOTEBOOKS_DIR = REPO_ROOT / "notebooks"
ACTIVE_NOTEBOOKS = [
    NOTEBOOKS_DIR / "data-collection" / "collect_traffic_telemetry.ipynb",
    NOTEBOOKS_DIR / "training" / "train_traffic_state_classifier.ipynb",
    NOTEBOOKS_DIR / "inference" / "analyze_traffic_video.ipynb",
    NOTEBOOKS_DIR / "evaluation" / "evaluate_models_and_eda.ipynb",
]
ALLOWED_SCRIPT_FILES = {
    "README.md",
    "audit-postgres-database.py",
    "audit_notebooks.py",
    "convert-postgres-backup.py",
    "evaluate-telemetry-exports.py",
    "export-training-dataset.py",
    "notebook_bootstrap.py",
}


def test_training_and_ingestion_modules_import_without_cycles() -> None:
    subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys; import vaaet_ml.data.ingestion; import vaaet_ml.training.holdout; "
            "import vaaet_ml.training.partitions; import vaaet.inference.traffic_state; "
            "assert 'vaaet_ml.training.balancing' not in sys.modules",
        ],
        cwd=REPO_ROOT,
        check=True,
    )


def test_dataset_codec_breaks_the_artifacts_ingestion_cycle() -> None:
    artifacts_source = REPO_ROOT.joinpath(
        "src", "vaaet_ml", "data", "dataset_artifacts.py"
    ).read_text(encoding="utf-8")
    codec_source = REPO_ROOT.joinpath("src", "vaaet_ml", "data", "package_codec.py").read_text(
        encoding="utf-8"
    )
    assert "vaaet_ml.data.ingestion" not in artifacts_source
    assert "vaaet_ml.data.dataset_artifacts" not in codec_source


def test_artifact_facade_keeps_cohesive_owners_and_review_uses_the_codec() -> None:
    data_root = REPO_ROOT / "src" / "vaaet_ml" / "data"
    facade = data_root.joinpath("dataset_artifacts.py").read_text(encoding="utf-8")
    review = data_root.joinpath("review.py").read_text(encoding="utf-8")
    review_export = data_root.joinpath("review_export.py").read_text(encoding="utf-8")

    for module in (
        "artifact_serialization.py",
        "seed_artifacts.py",
        "hitl_catalog.py",
        "review_frames.py",
        "review_finalization.py",
        "training_input_lock.py",
    ):
        assert data_root.joinpath(module).is_file()
    assert "from vaaet_ml.data.ingestion import create_dataset_package" not in review
    assert "from vaaet_ml.data.review_finalization import seal_review_package" in review_export
    assert "from vaaet_ml.data.seed_artifacts import" in facade
    assert "from vaaet_ml.data.hitl_catalog import" in facade
    assert "from vaaet_ml.data.review_finalization import" in facade


def test_database_review_and_reporting_keep_presentation_at_the_edge() -> None:
    data_root = REPO_ROOT / "src" / "vaaet_ml" / "data"
    evaluation_root = REPO_ROOT / "src" / "vaaet_ml" / "evaluation"
    for module in (
        "database_settings.py",
        "database_connection.py",
        "database_queries.py",
        "database_backup.py",
        "review_domain.py",
        "review_persistence.py",
        "review_export.py",
        "review_orchestration.py",
    ):
        assert data_root.joinpath(module).is_file()
    for module in ("reporting_summaries.py", "reporting_visuals.py"):
        assert evaluation_root.joinpath(module).is_file()
    assert evaluation_root.parent.joinpath("metrics.py").is_file()

    review_service = data_root.joinpath("review_orchestration.py").read_text(encoding="utf-8")
    review_widgets = data_root.parent.joinpath("ui", "review_widgets.py").read_text(encoding="utf-8")
    database_facade = data_root.joinpath("database.py").read_text(encoding="utf-8")
    assert "ipywidgets" not in review_service
    assert "ipywidgets" in review_widgets
    assert "from vaaet_ml.data.database_backup import" in database_facade
    assert "from vaaet_ml.data.database_queries import" in database_facade


def test_postgresql_configuration_is_portable_and_keeps_alembic_as_ddl_authority() -> None:
    persistence_root = WORKSPACE_ROOT / "vaaet-persistence"
    settings = persistence_root.joinpath("src", "vaaet_persistence", "settings.py").read_text(
        encoding="utf-8"
    )
    migration_environment = persistence_root.joinpath(
        "src", "vaaet_persistence", "migrations", "env.py"
    ).read_text(encoding="utf-8")
    workflow = WORKSPACE_ROOT.joinpath(".github", "workflows", "ci.yml").read_text(encoding="utf-8")
    guide = WORKSPACE_ROOT.joinpath("docs", "operations", "postgresql-guide.md").read_text(
        encoding="utf-8"
    )

    for contract in (
        "DatabaseEndpointSettings",
        "DatabasePoolSettings",
        "DatabaseRetrySettings",
        "DatabaseAdminSettings",
    ):
        assert contract in settings
    assert "load_database_admin_settings" in migration_environment
    assert 'config.attributes.get("connection")' in migration_environment
    assert "VAAET_DATABASE_ADMIN_URL" not in migration_environment
    assert "VAAET_DATABASE_ADMIN_URL" not in workflow
    assert "VAAET_ADMIN_DB_USER" in workflow
    assert "VAAET_DB_SSLMODE" in workflow
    assert "alembic -c alembic.ini upgrade head" in guide
    assert "identidad administrativa" in guide
    assert "create_all" in guide


def test_pyright_strict_profile_and_ci_job_cover_all_source_roots() -> None:
    configuration = (WORKSPACE_ROOT / "pyrightconfig.json").read_text(encoding="utf-8")
    workflow = (WORKSPACE_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")

    assert '"typeCheckingMode": "strict"' in configuration
    assert '"vaaet-core/src"' in configuration
    assert '"vaaet-persistence/src"' in configuration
    assert '"vaaet-ml/src"' in configuration
    assert "typing:" in workflow
    assert "pyright --project pyrightconfig.json --level error" in workflow


def _concatenate_code_cells(notebook_path: Path) -> str:
    with notebook_path.open("r", encoding="utf-8") as handle:
        notebook = json.load(handle)
    return "\n\n".join(
        "".join(cell.get("source", []))
        for cell in notebook["cells"]
        if cell.get("cell_type") == "code"
    )


def test_active_notebooks_compile() -> None:
    for notebook_path in ACTIVE_NOTEBOOKS:
        with notebook_path.open("r", encoding="utf-8") as handle:
            notebook = json.load(handle)
        for index, cell in enumerate(notebook["cells"]):
            if cell.get("cell_type") == "code":
                ast.parse("".join(cell.get("source", [])), filename=f"{notebook_path}:cell-{index}")


def test_active_notebook_folder_has_no_backups() -> None:
    backups = sorted(
        path.relative_to(REPO_ROOT).as_posix() for path in NOTEBOOKS_DIR.rglob("*.ipynb.bak")
    )
    assert backups == []


def test_scripts_directory_only_contains_supported_utilities() -> None:
    files = {path.name for path in SCRIPTS_DIR.iterdir() if path.is_file()}
    assert files == ALLOWED_SCRIPT_FILES


def test_active_sources_do_not_use_legacy_paths_or_import_hacks() -> None:
    forbidden = (
        "archive/bootstrap-v1",
        "notebooks/01_data_prep",
        "notebooks/02_production",
        "docs/architecture/decisions/",
        "data/samples",
        "src/perception",
        "from src.",
        "import src.",
        "sys.path.insert",
        "install_if_missing",
        "vaaet-ml.git",
    )
    active_docs = [
        path
        for path in WORKSPACE_ROOT.joinpath("docs").rglob("*.md")
        if not path.relative_to(WORKSPACE_ROOT).as_posix().startswith(("docs/adr/", "docs/plans/archive/", "docs/archive/"))
    ]
    active_files = [
        ML_ROOT / "AGENTS.md",
        WORKSPACE_ROOT / "AGENTS.md",
        WORKSPACE_ROOT / "CLAUDE.md",
        WORKSPACE_ROOT / ".github" / "copilot-instructions.md",
        WORKSPACE_ROOT / "CONTRIBUTING.md",
        WORKSPACE_ROOT / "README.md",
        WORKSPACE_ROOT / "SECURITY.md",
        WORKSPACE_ROOT / "SUPPORT.md",
        *REPO_ROOT.joinpath("src").rglob("*.py"),
        *REPO_ROOT.joinpath("scripts").rglob("*.py"),
        *ACTIVE_NOTEBOOKS,
        *active_docs,
        WORKSPACE_ROOT / "docs/adr/0013-on-demand-data-collection-workflow.md",
        WORKSPACE_ROOT / "docs/adr/0014-hierarchical-traffic-state-and-incident-policy.md",
        WORKSPACE_ROOT / "docs/adr/0015-postgresql-namespaces-security-and-hitl.md",
        WORKSPACE_ROOT / "docs/adr/0016-postgresql-hardening-and-pipeline-runs.md",
        WORKSPACE_ROOT / "docs/adr/0020-single-git-monorepo-and-application-boundary.md",
    ]
    for path in active_files:
        content = path.read_text(encoding="utf-8")
        for value in forbidden:
            assert value not in content, f"{path.relative_to(REPO_ROOT)} contains {value!r}"
    inference = (NOTEBOOKS_DIR / "inference" / "analyze_traffic_video.ipynb").read_text(
        encoding="utf-8"
    )
    assert "os.path.join(_root" not in inference


def test_active_notebooks_use_canonical_feature_count_and_repository_root() -> None:
    for notebook_path in ACTIVE_NOTEBOOKS:
        content = notebook_path.read_text(encoding="utf-8")
        code = _concatenate_code_cells(notebook_path)
        assert "14 features" not in content
        assert "vaaet-ml.git" not in content
        assert 'WORKSPACE_DIR = Path("/content/vaaet")' in code
        assert 'ML_ROOT = WORKSPACE_DIR / "vaaet-ml"' in code
        assert "REPO_ROOT" in code
        assert code.count("runpy.run_path") == 1
    diagram = (
        WORKSPACE_ROOT / "docs" / "diagrams" / "intelligence-pipeline.md"
    ).read_text(encoding="utf-8")
    assert "14 features" not in diagram
    assert "19 features" in diagram


def test_notebooks_do_not_own_database_schema_or_legacy_credentials() -> None:
    for notebook_path in ACTIVE_NOTEBOOKS:
        code = _concatenate_code_cells(notebook_path)
        assert "CREATE TABLE" not in code.upper()
        assert "ALTER TABLE" not in code.upper()
        assert "getpass(" not in code
        assert "hydrate_db_environment_from_colab" not in code


def test_internal_markdown_links_resolve() -> None:
    link_pattern = re.compile(r"\[[^]]*\]\((?!https?://|mailto:)([^)]+)\)")
    broken: list[str] = []
    for markdown_path in WORKSPACE_ROOT.rglob("*.md"):
        relative = markdown_path.relative_to(WORKSPACE_ROOT).as_posix()
        if relative.startswith(("plantillas_docs/", ".venv/", ".tmp-tests/")) or any(
            part in {".pytest_cache", ".tmp-tests"} for part in markdown_path.parts
        ):
            continue
        content = re.sub(
            r"```.*?```",
            "",
            markdown_path.read_text(encoding="utf-8"),
            flags=re.DOTALL,
        )
        for target_text in link_pattern.findall(content):
            clean_target = target_text.split("#", 1)[0].split("?", 1)[0]
            if clean_target and not (markdown_path.parent / clean_target).resolve().exists():
                broken.append(f"{relative} -> {clean_target}")
    assert broken == []


def test_removed_directories_are_absent() -> None:
    removed = (
        "archive",
        "models",
        "notebooks/01_data_prep",
        "notebooks/02_production",
        "docs/adr",
        "docs/diagrams",
        "docs/KPIs",
        "src/perception",
        "data/samples",
        "data/interim",
    )
    assert [path for path in removed if (REPO_ROOT / path).exists()] == []


def test_notebook_extras_match_workflows() -> None:
    expected = {
        "collect_traffic_telemetry.ipynb": (("vision",), ("database",)),
        "train_traffic_state_classifier.ipynb": (
            ("inference",),
            ("training", "visualization", "database"),
        ),
        "analyze_traffic_video.ipynb": (
            ("vision", "inference"),
            ("visualization", "database"),
        ),
        "evaluate_models_and_eda.ipynb": (
            ("inference",),
            ("visualization", "database"),
        ),
    }
    for notebook in ACTIVE_NOTEBOOKS:
        code = _concatenate_code_cells(notebook)
        core_extras, ml_extras = expected[notebook.name]
        assert f"core_extras={core_extras!r}" in code
        assert f"ml_extras={ml_extras!r}" in code


def test_dvc_registry_uses_declared_provider_extras_and_neutral_configuration() -> None:
    workflow = (WORKSPACE_ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    pyproject = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    dvc_config = (WORKSPACE_ROOT / ".dvc" / "config").read_text(encoding="utf-8")
    gitignore = (WORKSPACE_ROOT / ".gitignore").read_text(encoding="utf-8")

    assert 'python -m pip install "./vaaet-core"' in workflow
    assert 'python -m pip install "./vaaet-ml[dvc,dvc-gdrive,dvc-s3,dev]"' in workflow
    assert "vaaet-registry --help" in workflow
    assert "pytest vaaet-ml/tests/unit/test_dvc_registry.py" in workflow
    assert "dvc pull" not in workflow
    assert "dvc push" not in workflow
    assert "dvc-gdrive" in pyproject
    assert "dvc-s3" in pyproject
    assert "remote =" not in dvc_config
    assert "['remote" not in dvc_config
    assert "gdrive://" not in dvc_config
    assert "s3://" not in dvc_config
    assert "endpointurl" not in dvc_config
    assert ".dvc/config.local" in gitignore
    assert not (SCRIPTS_DIR / "setup-dvc.sh").exists()


def test_ci_preserves_the_workspace_quality_gates() -> None:
    """Evita que los controles de integración se degraden por cambios de workflow."""

    workflow = (WORKSPACE_ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")

    assert '".agents/**"' in workflow
    assert '".codex/**"' in workflow
    assert "repository-quality:" in workflow
    assert "git diff --check" in workflow
    assert "package-smoke:" in workflow
    assert "ruff check notebooks --select F821" in workflow
    assert "audit_notebooks.py notebooks" in workflow
    assert 'python -m venv "$RUNNER_TEMP/vaaet-core-base"' in workflow
    assert 'python -m venv "$RUNNER_TEMP/vaaet-workspace-base"' in workflow


def test_python_313_is_declared_and_exercised_by_ci() -> None:
    pyproject = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    core_pyproject = (WORKSPACE_ROOT / "vaaet-core" / "pyproject.toml").read_text(encoding="utf-8")
    workflow = (WORKSPACE_ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")

    assert 'requires-python = ">=3.10,<3.14"' in pyproject
    assert '"Programming Language :: Python :: 3.13"' in pyproject
    assert "tensorflow" not in pyproject
    assert "vaaet-core[inference]==0.2.2" in pyproject
    assert "python_version >= '3.13'" in core_pyproject
    assert 'python-version: ["3.10", "3.11", "3.12", "3.13"]' in workflow


def test_active_code_uses_semantic_telemetry_contract_names() -> None:
    active_python = [
        *REPO_ROOT.joinpath("src").rglob("*.py"),
        *REPO_ROOT.joinpath("tests").rglob("*.py"),
    ]
    forbidden = ("RAW_TELEMETRY_" + "V2_COLUMNS", "MODERN_" + "TELEMETRY_COLUMNS")
    for path in active_python:
        content = path.read_text(encoding="utf-8")
        for name in forbidden:
            assert name not in content, f"{path.relative_to(REPO_ROOT)} contains {name}"


def test_active_database_queries_do_not_select_star() -> None:
    for path in REPO_ROOT.joinpath("src", "vaaet_ml", "data").glob("*.py"):
        assert "SELECT *" not in path.read_text(encoding="utf-8").upper()


def test_monorepo_keeps_single_shared_workspace_roots() -> None:
    assert (WORKSPACE_ROOT / ".git").is_dir()
    assert (WORKSPACE_ROOT / ".dvc").is_dir()
    assert (WORKSPACE_ROOT / "docs").is_dir()
    assert (WORKSPACE_ROOT / "AGENTS.md").is_file()
    assert (WORKSPACE_ROOT / "CLAUDE.md").is_file()
    assert (WORKSPACE_ROOT / ".github" / "copilot-instructions.md").is_file()
    assert (WORKSPACE_ROOT / ".github" / "pull_request_template.md").is_file()
    assert (WORKSPACE_ROOT / "CHANGELOG.md").is_file()
    assert (WORKSPACE_ROOT / ".env.example").is_file()
    assert not (ML_ROOT / ".env.example").exists()
    assert not (WORKSPACE_ROOT / "llms.txt").exists()
    assert not (ML_ROOT / "llms.txt").exists()
    assert not (ML_ROOT / "CONTRIBUTING.md").exists()
    assert not (ML_ROOT / "CHANGELOG.md").exists()
    assert (WORKSPACE_ROOT / "docs" / "prd.md").is_file()
    assert (WORKSPACE_ROOT / "docs" / "roles.md").is_file()
    assert (WORKSPACE_ROOT / "docs" / "business-rules.md").is_file()
    assert (WORKSPACE_ROOT / "docs" / "sad.md").is_file()
    assert (WORKSPACE_ROOT / "docs" / "data-model.md").is_file()
    assert (WORKSPACE_ROOT / "docs" / "roadmap.md").is_file()
    assert (WORKSPACE_ROOT / "docs" / "testing.md").is_file()
    assert (WORKSPACE_ROOT / "docs" / "adr" / "0000-template.md").is_file()
    assert (WORKSPACE_ROOT / "docs" / "adr" / "README.md").is_file()
    assert (WORKSPACE_ROOT / "docs" / "plans").is_dir()
    assert (WORKSPACE_ROOT / "docs" / "diagrams").is_dir()
    assert not (WORKSPACE_ROOT / "docs" / "architecture").exists()
    assert not (WORKSPACE_ROOT / "docs" / "product").exists()
    assert not (WORKSPACE_ROOT / "docs" / "quality").exists()
    assert (WORKSPACE_ROOT / "vaaet-app" / "README.md").is_file()
    assert (WORKSPACE_ROOT / "vaaet-core" / "pyproject.toml").is_file()
    assert (WORKSPACE_ROOT / "vaaet-core" / "AGENTS.md").is_file()
    assert (WORKSPACE_ROOT / "vaaet-persistence" / "pyproject.toml").is_file()
    assert (WORKSPACE_ROOT / "vaaet-persistence" / "AGENTS.md").is_file()
    assert (WORKSPACE_ROOT / "vaaet-core" / "src" / "vaaet").is_dir()
    assert (ML_ROOT / "pyproject.toml").is_file()
    assert (ML_ROOT / "src" / "vaaet_ml").is_dir()
    assert (ML_ROOT / "artifacts" / "traffic-state").is_dir()


def test_video_view_plans_remain_portable_and_private_to_the_consumer() -> None:
    core_plan = WORKSPACE_ROOT / "vaaet-core" / "src" / "vaaet" / "vision" / "view_plan.py"
    ml_adapter = ML_ROOT / "src" / "vaaet_ml" / "view_plan.py"
    gitignore = (WORKSPACE_ROOT / ".gitignore").read_text(encoding="utf-8")

    assert core_plan.is_file()
    assert ml_adapter.is_file()
    assert "vaaet_ml" not in core_plan.read_text(encoding="utf-8")
    assert "*.vaaet-view-plan.private.json" in gitignore


def test_portable_agent_context_describes_the_active_monorepo() -> None:
    root_agents = (WORKSPACE_ROOT / "AGENTS.md").read_text(encoding="utf-8")
    claude_pointer = (WORKSPACE_ROOT / "CLAUDE.md").read_text(encoding="utf-8").strip()
    copilot_pointer = (
        WORKSPACE_ROOT / ".github" / "copilot-instructions.md"
    ).read_text(encoding="utf-8")
    core_rules = (WORKSPACE_ROOT / "vaaet-core" / "AGENTS.md").read_text(encoding="utf-8")
    ml_rules = (ML_ROOT / "AGENTS.md").read_text(encoding="utf-8")
    normalized_core_rules = " ".join(core_rules.split())

    assert len(root_agents.splitlines()) < 150
    assert claude_pointer.splitlines()[0].strip() == "@AGENTS.md"
    assert len(root_agents.splitlines()) + len(claude_pointer.splitlines()) < 200
    assert "AGENTS.md" in copilot_pointer
    assert "docs/prd.md" in root_agents
    assert "docs/roles.md" in root_agents
    assert "docs/business-rules.md" in root_agents
    assert "docs/sad.md" in root_agents
    assert "docs/data-model.md" in root_agents
    assert "docs/adr/README.md" in root_agents
    assert "docs/plans/" in root_agents
    assert "detenete y preguntá" in root_agents
    assert "llms.txt" not in root_agents
    assert "llms.txt" not in core_rules
    assert "llms.txt" not in ml_rules
    assert "No puede importar `vaaet_ml`, PostgreSQL, DVC, Google Drive" in normalized_core_rules
    assert "Pipe-and-Filter síncrono" in core_rules
    assert "vaaet_ml" in ml_rules
    assert "vaaet-persistence" in ml_rules
    assert "cuatro notebooks" in ml_rules.casefold()


def test_normative_documentation_matches_the_active_monorepo() -> None:
    """Keep high-risk operational claims out of active, non-historical guides."""
    active_documents = {
        "docs/index.md",
        "docs/roadmap.md",
        "docs/sad.md",
        "docs/data-model.md",
        "docs/data-lineage.md",
        "docs/testing.md",
        "docs/ml/kpis.md",
        "docs/ml/model-artifact-contract.md",
        "docs/ml/bias-and-limitations.md",
        "docs/operations/colab-guide.md",
        "docs/operations/multi-view-calibration-guide.md",
        "docs/prd.md",
        "docs/roles.md",
        "docs/business-rules.md",
        "SECURITY.md",
        "SUPPORT.md",
    }
    documents = {
        relative: (WORKSPACE_ROOT / relative).read_text(encoding="utf-8")
        for relative in active_documents
    }
    combined = "\n".join(documents.values())

    for stale_claim in (
        "T4/V100",
        "Fallback a CPU",
        "CPU (~10x",
        "requirements-lock.txt",
        "getpass(",
        "9 campos crudos",
        "9 → 19",
        "futuro repositorio web",
        "Three Colab notebooks",
        "tres notebooks",
        "Python 3.8+",
        "Sin SSL por defecto",
        "Sin connection pooling",
        "Degradación silenciosa",
    ):
        assert stale_claim not in combined

    assert "Normativo y vigente" in documents["docs/prd.md"]
    assert "`vaaet-core==0.2.2`" in documents["docs/prd.md"]
    assert "fuera de alcance" in documents["docs/prd.md"]
    assert "Cuatro notebooks" in documents["docs/prd.md"]
    assert "RN-01" in documents["docs/business-rules.md"]
    assert "RN-14" in documents["docs/business-rules.md"]
    assert "ON DELETE RESTRICT" in documents["docs/data-model.md"]
    assert "evaluate_models_and_eda.ipynb" in documents["docs/operations/colab-guide.md"]
    assert "POSIBLE INCIDENTE - REVISAR" in documents["docs/operations/colab-guide.md"]
    assert (
        "no se garantiza un modelo de acelerador concreto"
        in documents["docs/operations/colab-guide.md"]
    )
    assert "mismo monorepo" in documents["docs/ml/model-artifact-contract.md"]
    assert "VIEW_PLAN_PATH = None" in documents["docs/operations/colab-guide.md"]
    assert "vaaet-view-plan-v1" in documents["docs/operations/multi-view-calibration-guide.md"]
    assert "GitHub Private Vulnerability Reporting" in documents["SECURITY.md"]
    assert "No se promete un SLA" in documents["SUPPORT.md"]


def test_future_product_documents_are_explicitly_non_normative() -> None:
    future_documents = {
        "docs/archive/business-model-canvas.md": "Hipótesis de producto futura",
        "docs/archive/statement-of-work.md": "no es una oferta ni un contrato",
        "docs/archive/user-personas.md": "Hipótesis de producto futura",
        "docs/archive/README.md": "no normativos",
    }
    for relative, status in future_documents.items():
        content = (WORKSPACE_ROOT / relative).read_text(encoding="utf-8")
        assert status in content
        assert "$" not in content
        assert "GPU T4/V100" not in content


def test_component_ruff_configuration_enforces_complexity_and_naming_rules() -> None:
    for component_root in (WORKSPACE_ROOT / "vaaet-core", ML_ROOT):
        pyproject = (component_root / "pyproject.toml").read_text(encoding="utf-8")
        assert '"C901"' in pyproject
        assert '"N"' in pyproject
        assert '"A"' in pyproject
        assert "max-complexity = 10" in pyproject


def _parse_markdown_frontmatter(text: str) -> dict[str, Any]:
    """Parse simple YAML frontmatter used in .agents/rules, agents, and skills."""
    match = re.match(r"^---\n(.*?)\n---\n", text, re.DOTALL)
    assert match is not None, "Missing YAML frontmatter"
    data: dict[str, Any] = {}
    current_key: str | None = None
    for raw_line in match.group(1).splitlines():
        if not raw_line.strip():
            continue
        if raw_line.startswith("  - ") and current_key is not None:
            current_list = data.setdefault(current_key, [])
            assert isinstance(current_list, list)
            current_list.append(raw_line[4:].strip())
        elif raw_line.startswith("  ") and current_key is not None:
            previous = str(data.get(current_key, ""))
            data[current_key] = f"{previous} {raw_line.strip()}".strip()
        else:
            key, value = raw_line.split(":", 1)
            key = key.strip()
            value = value.strip()
            current_key = key
            if value == ">-":
                data[key] = ""
            elif value == "":
                data[key] = []
            else:
                data[key] = value.strip('"')
    return data


def test_antigravity_cli_json_configs_are_valid() -> None:
    """Validate Antigravity CLI JSON configurations for hooks, shared skills, and template."""
    hooks_cfg = json.loads((WORKSPACE_ROOT / ".agents/hooks.json").read_text(encoding="utf-8"))
    settings_tpl = json.loads(
        (WORKSPACE_ROOT / "docs/antigravity-settings.example.json").read_text(encoding="utf-8")
    )

    assert not (WORKSPACE_ROOT / ".agents/skills.json").exists()
    assert (WORKSPACE_ROOT / "vaaet-ml/scripts/audit_notebooks.py").is_file()

    pre_tool_groups = hooks_cfg["vaaet-boundaries-guard"]["PreToolUse"]
    assert len(pre_tool_groups) == 1
    assert pre_tool_groups[0]["matcher"] == "*"
    handler = pre_tool_groups[0]["hooks"][0]
    assert handler["type"] == "command"
    assert "./hooks/protect_vaaet_boundaries.py" in handler["command"]
    assert handler["timeout"] == 10

    assert settings_tpl["enableTerminalSandbox"] is True
    assert set(settings_tpl["permissions"]) >= {"allow", "ask", "deny"}


def test_antigravity_cli_rules_and_reviewers_enforce_contracts() -> None:
    """Verify Antigravity modular rules, read-only reviewers, and manual gate skill."""
    rule_files = sorted((WORKSPACE_ROOT / ".agents/rules").glob("*.md"))
    assert {path.name for path in rule_files} == {
        "core-boundaries.md",
        "persistence-and-migrations.md",
        "ml-and-notebooks.md",
        "app-boundary.md",
        "contracts-and-docs-sync.md",
    }
    for rule_path in rule_files:
        fm = _parse_markdown_frontmatter(rule_path.read_text(encoding="utf-8"))
        assert fm.get("trigger") in {"always_on", "glob", "model_decision"}
        assert fm.get("description")
        if fm["trigger"] == "glob":
            assert fm.get("globs")

    reviewer_files = sorted((WORKSPACE_ROOT / ".agents/agents").glob("*-reviewer.md"))
    assert {path.name for path in reviewer_files} == {
        "architecture-domain-reviewer.md",
        "persistence-hitl-reviewer.md",
        "code-qa-reviewer.md",
        "docs-sync-reviewer.md",
    }
    for reviewer_path in reviewer_files:
        content = reviewer_path.read_text(encoding="utf-8")
        assert "write_file" not in content
        assert "edit_file" not in content
        fm = _parse_markdown_frontmatter(content)
        assert fm.get("subagent") == "true"
        assert fm.get("mainAgent") == "false"
        assert fm.get("commandExecutionPolicy") == "sandbox"
        assert fm.get("tools") == ["read_file", "run_command"]

    skill_text = (WORKSPACE_ROOT / ".agents/skills/pr-review-gate/SKILL.md").read_text(
        encoding="utf-8"
    )
    skill_fm = _parse_markdown_frontmatter(skill_text)
    assert skill_fm.get("name") == "pr-review-gate"
    assert "explícito" in str(skill_fm.get("description", "")).casefold()


def test_antigravity_pretooluse_hook_enforces_vaaet_boundaries() -> None:
    """Run synthetic PreToolUse payloads against protect_vaaet_boundaries.py."""
    hook_cwd = WORKSPACE_ROOT / ".agents"
    cases: list[tuple[dict[str, Any], str]] = [
        ({"toolCall": {"name": "read_file", "args": {"Path": ".env.example"}}}, "allow"),
        (
            {"toolCall": {"name": "read_file", "args": {"Path": "vaaet-core/src/vaaet/settings.py"}}},
            "allow",
        ),
        ({"toolCall": {"name": "edit_file", "args": {"Path": "vaaet-app/README.md"}}}, "allow"),
        ({"toolCall": {"name": "run_command", "args": {"CommandLine": "git status --short"}}}, "allow"),
        ({"toolCall": {"name": "read_file", "args": {"Path": ".env"}}}, "deny"),
        ({"toolCall": {"name": "read_file", "args": {"Path": ".env.local"}}}, "deny"),
        ({"toolCall": {"name": "write_file", "args": {"Path": "secrets/db.txt"}}}, "deny"),
        ({"toolCall": {"name": "read_file", "args": {"Path": ".dvc/config.local"}}}, "deny"),
        (
            {"toolCall": {"name": "read_file", "args": {"Path": "cam1.vaaet-view-plan.private.json"}}},
            "deny",
        ),
        ({"toolCall": {"name": "read_file", "args": {"Path": "certs/client.key"}}}, "deny"),
        (
            {
                "toolCall": {
                    "name": "edit_file",
                    "args": {
                        "Path": (
                            "vaaet-persistence/src/vaaet_persistence/migrations/versions/"
                            "20260920_0006_persistence_receipts.py"
                        )
                    },
                }
            },
            "deny",
        ),
        ({"toolCall": {"name": "write_file", "args": {"Path": "vaaet-app/src/api.py"}}}, "deny"),
        ({"toolCall": {"name": "run_command", "args": {"CommandLine": "git add model.pt"}}}, "deny"),
        ({"toolCall": {"name": "run_command", "args": {"CommandLine": "sudo ls"}}}, "deny"),
        ({"toolCall": {"name": "run_command", "args": {"CommandLine": "rm -rf tmp"}}}, "deny"),
        (
            {"toolCall": {"name": "run_command", "args": {"CommandLine": "git push origin main"}}},
            "force_ask",
        ),
        (
            {"toolCall": {"name": "run_command", "args": {"CommandLine": "git reset --hard HEAD~1"}}},
            "force_ask",
        ),
        (
            {"toolCall": {"name": "run_command", "args": {"CommandLine": "alembic upgrade head"}}},
            "force_ask",
        ),
        ({"toolCall": {"name": "run_command", "args": {"CommandLine": "dvc push"}}}, "force_ask"),
        (
            {"toolCall": {"name": "edit_file", "args": {"Path": "vaaet-core/src/vaaet/settings.py"}}},
            "force_ask",
        ),
    ]

    for payload, expected in cases:
        completed = subprocess.run(
            [sys.executable, "./hooks/protect_vaaet_boundaries.py"],
            cwd=hook_cwd,
            input=json.dumps(payload),
            text=True,
            capture_output=True,
            check=True,
        )
        result = json.loads(completed.stdout)
        assert result["decision"] == expected

    malformed = subprocess.run(
        [sys.executable, "./hooks/protect_vaaet_boundaries.py"],
        cwd=hook_cwd,
        input="{malformed json",
        text=True,
        capture_output=True,
        check=True,
    )
    assert json.loads(malformed.stdout)["decision"] == "force_ask"


def test_claude_code_settings_and_gitignore_are_valid() -> None:
    """Validate Claude Code settings.json, gitignore exclusions, and executable hook."""
    settings = json.loads((WORKSPACE_ROOT / ".claude/settings.json").read_text(encoding="utf-8"))
    permissions = settings["permissions"]
    assert permissions["defaultMode"] == "default"
    assert set(permissions) >= {"allow", "ask", "deny"}
    assert "Edit(./vaaet-core/src/vaaet/settings.py)" in permissions["ask"]
    assert {"Read(./.env)", "Bash(rm -rf *)", "Bash(sudo *)"} <= set(permissions["deny"])

    pre_tool_groups = settings["hooks"]["PreToolUse"]
    assert len(pre_tool_groups) == 1
    assert "Bash" in pre_tool_groups[0]["matcher"]
    hook_cmd = pre_tool_groups[0]["hooks"][0]["command"]
    assert ".claude/hooks/protect_vaaet_boundaries.py" in hook_cmd

    gitignore = (WORKSPACE_ROOT / ".gitignore").read_text(encoding="utf-8")
    for entry in ("CLAUDE.local.md", ".claude/settings.local.json", ".claude/worktrees/"):
        assert entry in gitignore

    hook_path = WORKSPACE_ROOT / ".claude/hooks/protect_vaaet_boundaries.py"
    assert hook_path.stat().st_mode & 0o111
    header = "\n".join(hook_path.read_text(encoding="utf-8").splitlines()[:3])
    assert "SPDX-License-Identifier: AGPL-3.0-only" in header


def test_claude_code_rules_agents_and_skill_enforce_contracts() -> None:
    """Verify Claude Code path rules, read-only reviewers, and manual gate skill."""
    rule_files = sorted((WORKSPACE_ROOT / ".claude/rules").glob("*.md"))
    assert {path.name for path in rule_files} == {
        "core-boundaries.md",
        "persistence-and-migrations.md",
        "ml-and-notebooks.md",
        "app-boundary.md",
        "contracts-and-docs-sync.md",
    }
    for rule_path in rule_files:
        text = rule_path.read_text(encoding="utf-8")
        assert "trigger:" not in text
        assert "@docs/" not in text and "@AGENTS" not in text
        fm = _parse_markdown_frontmatter(text)
        assert isinstance(fm.get("paths"), list) and fm["paths"]

    expected_models = {
        "architecture-domain-reviewer": "sonnet",
        "persistence-hitl-reviewer": "sonnet",
        "code-qa-reviewer": "inherit",
        "docs-sync-reviewer": "haiku",
    }
    reviewer_files = sorted((WORKSPACE_ROOT / ".claude/agents").glob("*-reviewer.md"))
    assert {path.stem for path in reviewer_files} == set(expected_models)
    for reviewer_path in reviewer_files:
        content = reviewer_path.read_text(encoding="utf-8")
        assert "isolation:" not in content and "worktree" not in content
        fm = _parse_markdown_frontmatter(content)
        assert fm.get("model") == expected_models[reviewer_path.stem]
        tools = {item.strip() for item in str(fm.get("tools", "")).split(",") if item.strip()}
        assert not (tools & {"Edit", "Write", "MultiEdit", "NotebookEdit"})
        disallowed = {
            item.strip() for item in str(fm.get("disallowedTools", "")).split(",") if item.strip()
        }
        assert {"Edit", "Write"} <= disallowed

    skill_text = (WORKSPACE_ROOT / ".claude/skills/pr-review-gate/SKILL.md").read_text(
        encoding="utf-8"
    )
    assert "context:" not in skill_text
    skill_fm = _parse_markdown_frontmatter(skill_text)
    assert skill_fm.get("name") == "pr-review-gate"
    assert skill_fm.get("disable-model-invocation") == "true"
    assert skill_fm.get("allowed-tools")


def test_claude_code_pretooluse_hook_enforces_vaaet_boundaries() -> None:
    """Run synthetic Claude Code PreToolUse payloads against protect_vaaet_boundaries.py."""
    hook_path = str(WORKSPACE_ROOT / ".claude/hooks/protect_vaaet_boundaries.py")
    cases: list[tuple[dict[str, Any], int]] = [
        ({"tool_name": "Read", "tool_input": {"file_path": ".env.example"}}, 0),
        ({"tool_name": "Read", "tool_input": {"file_path": "vaaet-core/src/vaaet/settings.py"}}, 0),
        ({"tool_name": "Edit", "tool_input": {"file_path": "vaaet-core/src/vaaet/settings.py"}}, 0),
        ({"tool_name": "Edit", "tool_input": {"file_path": "vaaet-app/README.md"}}, 0),
        ({"tool_name": "Bash", "tool_input": {"command": "git status --short"}}, 0),
        ({"tool_name": "Read", "tool_input": {"file_path": ".env"}}, 2),
        ({"tool_name": "Read", "tool_input": {"file_path": "./.env"}}, 2),
        ({"tool_name": "Read", "tool_input": {"file_path": ".env.custom"}}, 2),
        ({"tool_name": "Write", "tool_input": {"file_path": "secrets/db.txt"}}, 2),
        ({"tool_name": "Read", "tool_input": {"file_path": ".dvc/config.local"}}, 2),
        ({"tool_name": "Read", "tool_input": {"file_path": "vaaet-ml/data/private/cam.json"}}, 2),
        ({"tool_name": "Read", "tool_input": {"file_path": "cam1.vaaet-view-plan.private.json"}}, 2),
        ({"tool_name": "Read", "tool_input": {"file_path": "certs/client.key"}}, 2),
        (
            {
                "tool_name": "Edit",
                "tool_input": {
                    "file_path": (
                        "vaaet-persistence/src/vaaet_persistence/migrations/versions/"
                        "20260920_0006_persistence_receipts.py"
                    )
                },
            },
            2,
        ),
        ({"tool_name": "Write", "tool_input": {"file_path": "vaaet-app/src/api.py"}}, 2),
        ({"tool_name": "Bash", "tool_input": {"command": "git add model.pt"}}, 2),
        (
            {
                "tool_name": "Bash",
                "tool_input": {"command": 'sed -i "s/1/2/" vaaet-core/src/vaaet/settings.py'},
            },
            2,
        ),
        ({"tool_name": "Bash", "tool_input": {"command": "sudo ls"}}, 2),
        ({"tool_name": "Bash", "tool_input": {"command": "rm -rf tmp"}}, 2),
    ]

    for payload, expected_rc in cases:
        completed = subprocess.run(
            [sys.executable, hook_path],
            input=json.dumps(payload),
            text=True,
            capture_output=True,
            check=False,
        )
        assert completed.returncode == expected_rc
        if expected_rc == 2:
            assert completed.stderr.strip()

    malformed = subprocess.run(
        [sys.executable, hook_path],
        input="{malformed json",
        text=True,
        capture_output=True,
        check=False,
    )
    assert malformed.returncode == 2
    assert malformed.stderr.strip()


def _parse_toml_scalar(raw: str) -> Any:
    """Parse a scalar TOML literal without requiring tomllib."""
    cleaned = raw.strip()
    if cleaned.startswith('"') and cleaned.endswith('"'):
        return json.loads(cleaned)
    if cleaned in {"true", "false"}:
        return cleaned == "true"
    return int(cleaned) if cleaned.isdigit() else cleaned


def _parse_simple_toml(text: str) -> dict[str, Any]:
    """Parse project TOML files cleanly on Python 3.10 where tomllib is absent."""
    flattened = re.sub(
        r'([A-Za-z0-9_]+)\s*=\s*"""\n?(.*?)"""',
        lambda match: f"{match.group(1)} = {json.dumps(match.group(2))}",
        text,
        flags=re.DOTALL,
    )
    root: dict[str, Any] = {}
    target = root
    for raw_line in flattened.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            target = root
            for part in line[1:-1].split("."):
                target = target.setdefault(part.strip(), {})
        elif "=" in line:
            key, value = line.split("=", 1)
            target[key.strip()] = _parse_toml_scalar(value)
    return root


def _load_toml_file(path: Path) -> dict[str, Any]:
    """Load a TOML file using stdlib tomllib on 3.11+ or simple fallback on 3.10."""
    raw = path.read_text(encoding="utf-8")
    if sys.version_info >= (3, 11):
        import tomllib

        return tomllib.loads(raw)
    return _parse_simple_toml(raw)


def test_codex_config_rules_and_shared_skills_are_valid() -> None:
    """Validate OpenAI Codex configuration, rules, hooks, and shared Agent Skills."""
    cfg = _load_toml_file(WORKSPACE_ROOT / ".codex/config.toml")
    assert cfg["sandbox_mode"] == "workspace-write"
    assert cfg["approval_policy"] == "on-request"
    assert cfg["model_reasoning_effort"] == "medium"
    assert "model" not in cfg
    assert "mcp_servers" not in cfg
    assert cfg["agents"] == {"max_threads": 4, "max_depth": 1}

    gitignore = (WORKSPACE_ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "AGENTS.override.md" in gitignore
    assert ".codex-log/" in gitignore

    hooks_cfg = json.loads((WORKSPACE_ROOT / ".codex/hooks.json").read_text(encoding="utf-8"))
    hook_handler = hooks_cfg["hooks"]["PreToolUse"][0]["hooks"][0]
    assert ".codex/hooks/protect_vaaet_boundaries.py" in hook_handler["command"]
    assert hook_handler["timeout"] == 10

    hook_path = WORKSPACE_ROOT / ".codex/hooks/protect_vaaet_boundaries.py"
    assert hook_path.stat().st_mode & 0o111
    assert "SPDX-License-Identifier: AGPL-3.0-only" in hook_path.read_text(encoding="utf-8")

    collected_rules: list[dict[str, Any]] = []
    rules_src = (WORKSPACE_ROOT / ".codex/rules/default.rules").read_text(encoding="utf-8")
    exec(
        compile(ast.parse(rules_src), "default.rules", "exec"),
        {"prefix_rule": lambda **kwargs: collected_rules.append(kwargs)},
    )
    assert len(collected_rules) >= 15
    for rule in collected_rules:
        assert rule["decision"] in {"allow", "prompt", "forbidden"}
        assert rule["justification"] and rule["match"] and rule["not_match"]

    assert not (WORKSPACE_ROOT / ".codex/skills").exists()
    skills = {path.name for path in (WORKSPACE_ROOT / ".agents/skills").iterdir() if path.is_dir()}
    assert "pr-review-gate" in skills
    assert not any(name.startswith("vaaet") for name in skills)
    openai_yaml = (
        WORKSPACE_ROOT / ".agents/skills/pr-review-gate/agents/openai.yaml"
    ).read_text(encoding="utf-8")
    assert "allow_implicit_invocation: false" in openai_yaml


def test_codex_toml_reviewers_and_three_agent_parity() -> None:
    """Validate Codex TOML reviewers and parity across Antigravity, Claude Code, and Codex."""
    expected_efforts = {
        "architecture_domain_reviewer": "high",
        "persistence_hitl_reviewer": "high",
        "code_qa_reviewer": "medium",
        "docs_sync_reviewer": "low",
    }
    reviewer_files = sorted((WORKSPACE_ROOT / ".codex/agents").glob("*_reviewer.toml"))
    assert {path.stem for path in reviewer_files} == set(expected_efforts)
    for reviewer_path in reviewer_files:
        cfg = _load_toml_file(reviewer_path)
        assert cfg["name"] == reviewer_path.stem
        assert cfg["sandbox_mode"] == "read-only"
        assert "model" not in cfg
        assert cfg["model_reasoning_effort"] == expected_efforts[reviewer_path.stem]
        assert cfg["description"] and cfg["developer_instructions"]

    assert len(list((WORKSPACE_ROOT / ".agents/agents").glob("*-reviewer.md"))) == 4
    assert len(list((WORKSPACE_ROOT / ".claude/agents").glob("*-reviewer.md"))) == 4
    assert (WORKSPACE_ROOT / ".agents/hooks/protect_vaaet_boundaries.py").is_file()
    assert (WORKSPACE_ROOT / ".claude/hooks/protect_vaaet_boundaries.py").is_file()
    assert (WORKSPACE_ROOT / ".codex/hooks/protect_vaaet_boundaries.py").is_file()


def test_codex_pretooluse_hook_enforces_vaaet_boundaries() -> None:
    """Run synthetic Codex PreToolUse payloads against protect_vaaet_boundaries.py."""
    hook_path = str(WORKSPACE_ROOT / ".codex/hooks/protect_vaaet_boundaries.py")
    cases: list[tuple[dict[str, Any], int]] = [
        ({"tool_name": "Read", "tool_input": {"file_path": ".env.example"}}, 0),
        ({"tool_name": "Read", "tool_input": {"file_path": "vaaet-core/src/vaaet/settings.py"}}, 0),
        ({"tool_name": "Edit", "tool_input": {"file_path": "vaaet-core/src/vaaet/settings.py"}}, 0),
        (
            {
                "tool_name": "apply_patch",
                "tool_input": "*** Begin Patch\n*** Update File: vaaet-app/README.md\n*** End Patch",
            },
            0,
        ),
        ({"tool_name": "exec_command", "tool_input": {"cmd": "cat .env.example"}}, 0),
        ({"tool_name": "Read", "tool_input": {"file_path": ".env"}}, 2),
        ({"tool_name": "Read", "tool_input": {"file_path": "./.env"}}, 2),
        ({"tool_name": "Read", "tool_input": {"file_path": ".env.custom"}}, 2),
        ({"tool_name": "Write", "tool_input": {"file_path": "secrets/db.txt"}}, 2),
        ({"tool_name": "Read", "tool_input": {"file_path": ".dvc/config.local"}}, 2),
        ({"tool_name": "Read", "tool_input": {"file_path": "vaaet-ml/data/private/cam.json"}}, 2),
        ({"tool_name": "Read", "tool_input": {"file_path": "cam1.vaaet-view-plan.private.json"}}, 2),
        ({"tool_name": "Read", "tool_input": {"file_path": "certs/client.key"}}, 2),
        (
            {
                "tool_name": "apply_patch",
                "tool_input": (
                    "*** Begin Patch\n*** Update File: vaaet-persistence/src/vaaet_persistence/"
                    "migrations/versions/20260920_0006_persistence_receipts.py\n*** End Patch"
                ),
            },
            2,
        ),
        (
            {
                "tool_name": "apply_patch",
                "tool_input": "*** Begin Patch\n*** Add File: vaaet-app/src/api.py\n*** End Patch",
            },
            2,
        ),
        ({"tool_name": "Bash", "tool_input": {"command": "git add model.pt"}}, 2),
        (
            {
                "tool_name": "Bash",
                "tool_input": {"command": 'sed -i "s/1/2/" vaaet-core/src/vaaet/settings.py'},
            },
            2,
        ),
        ({"tool_name": "Bash", "tool_input": {"command": "sudo ls"}}, 2),
        ({"tool_name": "exec_command", "tool_input": {"cmd": "rm -rf tmp"}}, 2),
    ]

    for payload, expected_rc in cases:
        completed = subprocess.run(
            [sys.executable, hook_path],
            input=json.dumps(payload),
            text=True,
            capture_output=True,
            check=False,
        )
        assert completed.returncode == expected_rc
        if expected_rc == 2:
            assert completed.stderr.strip()

    malformed = subprocess.run(
        [sys.executable, hook_path],
        input="{malformed json",
        text=True,
        capture_output=True,
        check=False,
    )
    assert malformed.returncode == 2
    assert malformed.stderr.strip()
