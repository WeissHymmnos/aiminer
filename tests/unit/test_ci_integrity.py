from __future__ import annotations

import importlib.util
from pathlib import Path
import shutil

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
