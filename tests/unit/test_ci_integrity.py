from __future__ import annotations

import importlib.util
from pathlib import Path
import shutil
import subprocess
import sys

import pytest
from scripts.verify_ci_matrix import (
    check_ci_workflows,
    check_pytest_collection,
    check_syntax,
    run_full_matrix,
)


def test_ci_workflow_integrity():
    repo_root = Path(__file__).resolve().parent.parent.parent
    assert check_ci_workflows(repo_root) is True


def test_syntax_check_integrity():
    repo_root = Path(__file__).resolve().parent.parent.parent
    assert check_syntax(repo_root) is True


def test_run_full_matrix_quick():
    if shutil.which("ruff") is None and importlib.util.find_spec("ruff") is None:
        pytest.skip("ruff is not installed; the CI job installs it explicitly")
    repo_root = Path(__file__).resolve().parent.parent.parent
    assert run_full_matrix(repo_root, quick=True) == 0


def test_pytest_collection_integrity():
    repo_root = Path(__file__).resolve().parent.parent.parent
    assert check_pytest_collection(repo_root) is True


def test_async_test_plugin_is_a_declared_dependency():
    """pytest.ini runs under --strict-markers, so the plugin that registers the
    `asyncio` marker has to be installed by every supported install path.

    CI installs requirements.txt while developers use ``.[test]``; a divergence
    used to abort collection on the very first async test module.
    """
    repo_root = Path(__file__).resolve().parent.parent.parent
    requirements = (repo_root / "requirements.txt").read_text(encoding="utf-8")
    pyproject = (repo_root / "pyproject.toml").read_text(encoding="utf-8")
    pytest_ini = (repo_root / "pytest.ini").read_text(encoding="utf-8")

    assert "pytest-asyncio" in requirements
    test_extra = pyproject.split("test = [", 1)[1].split("]", 1)[0]
    assert "pytest-asyncio" in test_extra
    # Only meaningful together with the plugin.
    if "asyncio_default_fixture_loop_scope" in pytest_ini:
        assert importlib.util.find_spec("pytest_asyncio") is not None


def test_async_marker_is_registered():
    """An async test module must not be rejected by --strict-markers.

    Asks pytest itself for the marker registry so the check follows whatever
    pytest version the environment provides instead of poking at internals.
    """
    repo_root = Path(__file__).resolve().parent.parent.parent
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "--markers"],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        check=False,
    )
    assert "@pytest.mark.asyncio" in result.stdout, (
        "pytest-asyncio is missing, so --strict-markers rejects async tests:\n"
        + result.stdout[-500:]
        + result.stderr[-500:]
    )


def test_credential_gated_jobs_do_not_run_without_secrets():
    """`workflow_dispatch` must not go red just because no secrets are set.

    Job-level `if` cannot read `secrets`, so the workflow probes them into a
    `has_rq` output that the credential-hungry job consumes via `needs`.
    """
    repo_root = Path(__file__).resolve().parent.parent.parent
    workflow = (repo_root / ".github" / "workflows" / "ci.yml").read_text(
        encoding="utf-8"
    )
    assert "credentials-probe:" in workflow
    assert "has_rq: ${{ steps.check.outputs.has_rq }}" in workflow

    external = workflow.split("backend-external:", 1)[1].split("\n  backend-native:", 1)[0]
    assert "needs: credentials-probe" in external
    assert "needs.credentials-probe.outputs.has_rq == 'true'" in external, (
        "backend-external would run (and fail) on a dispatch without secrets"
    )
