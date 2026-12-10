from __future__ import annotations

from pathlib import Path
import sys
from unittest.mock import patch

import pytest


def test_aiminer_package_is_importable():
    import aiminer

    assert hasattr(aiminer, "__version__")
    assert aiminer.__version__ == "0.1.0"


def test_core_submodules_are_importable():
    from aiminer.core import constants, evaluator_factory, interfaces, settings

    assert hasattr(settings, "AiminerSettings")
    assert hasattr(evaluator_factory, "build_evaluator")
    assert hasattr(interfaces, "BacktestBackend")
    assert hasattr(interfaces, "VectorStore")
    assert hasattr(constants, "IC_ACCEPT_THRESHOLD")


def test_agent_submodules_are_importable():
    from aiminer.agents import (
        eval_agent,
        factor_agent,
        idea_agent,
        strategy_agent,
    )

    assert hasattr(idea_agent, "IdeaAgent")
    assert hasattr(factor_agent, "FactorAgent")
    assert hasattr(eval_agent, "EvalAgent")
    assert hasattr(strategy_agent, "StrategyAgent")


def test_workflow_submodules_are_importable():
    from aiminer.app_workflow import graph, state

    assert hasattr(graph, "build_workflow")
    assert hasattr(state, "AlphaMinerState")


def test_schemas_are_importable():
    from aiminer.schemas import messages

    assert hasattr(messages, "HypothesisOutput")
    assert hasattr(messages, "ReflexiveReviewOutput")


def test_entry_point_modules_are_importable():
    from aiminer import api, main, manager, sub_agent

    assert hasattr(manager, "main")
    assert hasattr(main, "main")
    assert hasattr(api, "main")
    assert hasattr(sub_agent, "AlphaResearcher")


def test_tui_entry_point_is_importable():
    pytest.importorskip(
        "textual", reason="the tui extra is not installed in this environment"
    )

    from aiminer import tui

    assert hasattr(tui, "main")


def test_manager_argparse_does_not_run_without_args():
    from aiminer.manager import main as manager_main

    with pytest.raises(SystemExit):
        manager_main()


def test_manager_argparse_accepts_minimal_args():
    from aiminer.manager import PortfolioManager
    from aiminer.manager import main as manager_main

    with patch.object(PortfolioManager, "run_swarm") as mock_run:
        with patch("multiprocessing.set_start_method"):
            manager_main(["--iterations", "1", "--roles", "test"])

    mock_run.assert_called_once()


def test_main_argparse_does_not_run_without_args():
    from aiminer.main import main as main_main

    with pytest.raises(SystemExit):
        main_main()


def test_main_argparse_accepts_help():
    from aiminer.main import main as main_main

    with patch.object(sys, "argv", ["aiminer", "--help"]):
        with pytest.raises(SystemExit):
            main_main()


def test_api_app_is_callable():
    from aiminer.api import app

    assert app is not None
    assert callable(app)


def test_tui_app_class_exists():
    pytest.importorskip(
        "textual", reason="the tui extra is not installed in this environment"
    )

    from aiminer.tui import TUIApp

    assert TUIApp is not None


def test_sub_agent_uses_injected_settings():
    from aiminer.core.settings import AiminerSettings
    from aiminer.sub_agent import AlphaResearcher

    settings = AiminerSettings(max_iterations=2, evaluation_mode="ricequant")
    agent = AlphaResearcher(
        role_prompt="test",
        max_iterations=3,
        settings=settings,
    )
    assert agent.settings is settings
    assert agent.max_iterations == 2


def test_hybrid_knowledge_uses_injected_settings():
    from aiminer.core.hybrid_knowledge import HybridKnowledge
    from aiminer.core.settings import AiminerSettings

    settings = AiminerSettings(rebuild_rag=True, embedding_provider="local")
    with patch("aiminer.core.hybrid_knowledge.RAGModule") as mock_rag:
        with patch("aiminer.core.hybrid_knowledge.LLMWiki") as mock_wiki:
            hk = HybridKnowledge(settings=settings)

    assert hk.settings is settings
    mock_rag.assert_called_once()
    mock_wiki.assert_called_once()


def test_rag_module_uses_injected_settings():
    from aiminer.core.rag import RAGModule
    from aiminer.core.settings import AiminerSettings

    settings = AiminerSettings(data_dir="/tmp/data")
    rag = RAGModule(
        db_dir="/tmp/chroma",
        docs_dir="/tmp/docs",
        settings=settings,
    )
    assert rag.settings is settings


def test_evaluator_factory_return_annotated_with_backtest_backend():
    import inspect

    from aiminer.core.evaluator_factory import build_evaluator

    sig = inspect.signature(build_evaluator)
    assert sig.return_annotation == "BacktestBackend"


def test_pyproject_src_layout_is_configured():
    root = Path(__file__).resolve().parents[2]
    pyproject = root / "pyproject.toml"
    assert pyproject.exists()

    text = pyproject.read_text(encoding="utf-8")
    assert 'name = "aiminer"' in text
    assert "[project.scripts]" in text
    assert 'aiminer = "aiminer.main:main"' in text
    assert 'aiminer-manager = "aiminer.manager:main"' in text
    assert 'aiminer-tui = "aiminer.tui:main"' in text
    assert 'aiminer-api = "aiminer.api:main"' in text
    assert 'package-dir = {"" = "src"}' in text


def test_tui_stylesheet_is_bundled_with_the_package():
    pytest.importorskip("textual")
    from aiminer.tui import TUIApp, resolve_tui_css_path

    css_path = resolve_tui_css_path()
    assert css_path is not None, "the bundled tui.tcss must be resolvable"
    assert Path(css_path).name == "tui.tcss"
    assert Path(css_path).is_file()
    assert Path(TUIApp.CSS_PATH).is_file()


def test_tui_css_override_warns_and_falls_back(monkeypatch, capsys):
    pytest.importorskip("textual")
    from aiminer import tui

    monkeypatch.setenv("AIMINER_TUI_CSS", "/nonexistent/custom.tcss")
    resolved = tui.resolve_tui_css_path()
    assert resolved is not None and resolved.endswith("tui.tcss")
    assert "does not exist" in capsys.readouterr().err


@pytest.mark.asyncio
async def test_tui_app_boots_headless():
    pytest.importorskip("textual")
    from aiminer.tui import TUIApp

    app = TUIApp()
    async with app.run_test() as pilot:
        await pilot.pause()
        assert app.is_running
        assert app.stylesheet is not None


def test_optional_qlib_processors_are_importable_without_qlib():
    """`noise_proc` must not require the qlib extra just to be imported."""
    import numpy as np
    import pandas as pd

    from aiminer.core.alphaeval import noise_proc

    frame = pd.DataFrame({"raw": [1.0, 2.0, 3.0]})
    for cls in (noise_proc.NoiseInjection, noise_proc.NoiseInjection_t):
        processor = cls(var=0.0001)
        out = processor(frame)
        assert list(out.columns) == ["raw"]
        assert np.allclose(out["raw"].values, frame["raw"].values, rtol=0.2)


def test_core_dependencies_cover_module_level_imports():
    """Anything imported at module scope by the core runtime must be declared.

    Regression guard for the class of bug where `pip install -e .` succeeds but
    `import aiminer.manager` fails because an "optional extra" (scipy,
    matplotlib) is used on a mandatory import path.
    """
    import ast
    import pathlib
    import sys

    try:
        import tomllib
    except ModuleNotFoundError:  # Python 3.10
        import tomli as tomllib

    root = pathlib.Path(__file__).resolve().parents[2]
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    declared = {
        dep.split("=")[0].split(">")[0].split("<")[0].strip().lower()
        for dep in project["project"]["dependencies"]
    }
    aliases = {
        "python-dotenv": "dotenv",
        "typing_extensions": "typing_extensions",
    }
    declared_imports = set(declared)
    declared_imports |= {aliases[name] for name in declared if name in aliases}

    # Single source of truth: the same list the runtime audit imports.
    from scripts.verify_minimal_install import CORE_MODULES as CORE_MODULE_NAMES

    CORE_MODULES = tuple(
        f"src/{name.replace('.', '/')}.py" for name in CORE_MODULE_NAMES
    )
    stdlib = set(sys.stdlib_module_names)
    # Optional-by-design: these modules are allowed to require an extra.
    OPTIONAL = {"langchain", "langchain_core", "langchain_openai", "langgraph",
                "chromadb", "sentence_transformers", "textual", "cvxpy",
                "fastapi", "rqdatac", "qlib", "torch", "anthropic", "openai"}
    missing: dict[str, set[str]] = {}
    for rel in CORE_MODULES:
        tree = ast.parse((root / rel).read_text(encoding="utf-8"))
        for node in tree.body:
            mods: list[str] = []
            if isinstance(node, ast.Import):
                mods = [alias.name.split(".")[0] for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
                mods = [node.module.split(".")[0]]
            for mod in mods:
                if (
                    mod in stdlib
                    or mod == "aiminer"
                    or mod in declared_imports
                    or mod in OPTIONAL
                ):
                    continue
                missing.setdefault(rel, set()).add(mod)

    assert missing == {}, f"undeclared core imports: {missing}"


def test_manual_runner_imports_without_matplotlib():
    """Chart rendering needs matplotlib; importing the module must not."""
    from pathlib import Path
    import subprocess
    import sys

    root = Path(__file__).resolve().parents[2]
    code = (
        "import sys\n"
        "class B:\n"
        "    def find_spec(self, name, path=None, target=None):\n"
        "        if name.split('.')[0] in {'matplotlib'}:\n"
        "            raise ImportError('blocked matplotlib')\n"
        "        return None\n"
        "sys.meta_path.insert(0, B())\n"
        "for m in list(sys.modules):\n"
        "    if m.split('.')[0] == 'matplotlib':\n"
        "        del sys.modules[m]\n"
        "import aiminer.core.manual_runner as mr\n"
        "assert hasattr(mr, 'save_equity_curve')\n"
        "print('ok')\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(root),
        capture_output=True,
        text=True,
        env={"PYTHONPATH": str(root / "src"), "PATH": "/usr/bin:/bin"},
    )
    assert result.returncode == 0, result.stderr[-800:]
    assert "ok" in result.stdout


def test_minimal_install_audit_script_passes():
    """`scripts/verify_minimal_install.py` is a CI gate; keep it green."""
    from pathlib import Path
    import subprocess
    import sys

    root = Path(__file__).resolve().parents[2]
    result = subprocess.run(
        [
            sys.executable,
            str(root / "scripts" / "verify_minimal_install.py"),
        ],
        cwd=str(root),
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout[-1500:] + result.stderr[-500:]
    assert "[SUCCESS]" in result.stdout


def test_minimal_install_audit_flags_a_planted_violation(tmp_path):
    """The audit must actually fail when a core module needs an extra."""
    from pathlib import Path
    import subprocess
    import sys

    root = Path(__file__).resolve().parents[2]
    script = Path(
        "scripts"
    ) / "verify_minimal_install.py"
    code = (
        "import importlib, sys\n"
        "sys.path.insert(0, %r)\n"
        "import scripts.verify_minimal_install as gate\n"
        "gate.CORE_MODULES = ('aiminer.core.strategy',)\n"
        "gate.BLOCKED_ROOTS.add('numpy')\n"
        "sys.exit(gate.main(['--json']))\n" % str(root / "src")
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(root),
        capture_output=True,
        text=True,
    )
    assert result.returncode == 1, result.stdout[-800:]
    assert "blocked optional dependency: numpy" in result.stdout


def test_minimal_install_blocker_list_tracks_pyproject_extras():
    """The blocked-roots list must be derived from pyproject, not hand-kept."""
    from pathlib import Path

    try:
        import tomllib
    except ModuleNotFoundError:  # Python 3.10
        import tomli as tomllib

    from scripts.verify_minimal_install import (
        BLOCKED_ROOTS,
        _normalize_dependency,
        load_blocked_roots,
    )

    root = Path(__file__).resolve().parents[2]
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    extras = project["project"].get("optional-dependencies", {})

    expected = {"torch"}
    for extra, specs in extras.items():
        if extra in {"all", "test"}:
            continue
        for spec in specs:
            if spec.startswith("aiminer"):
                continue
            expected.add(_normalize_dependency(spec))

    missing = expected - set(BLOCKED_ROOTS)
    assert missing == set(), f"extras not blocked by the audit: {missing}"
    # Derived from the source tree, so it must match a fresh load.
    assert set(BLOCKED_ROOTS) == load_blocked_roots(root)
    assert "psutil" in BLOCKED_ROOTS
