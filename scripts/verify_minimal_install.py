#!/usr/bin/env python3
"""Verify that a minimal install (`pip install -e .`) can import the core.

Rationale: declaring a package under an optional extra while importing it at
module scope on a mandatory path produces the worst kind of dependency bug - a
fresh machine installs successfully and then crashes on `import aiminer.manager`.
This script simulates such an environment by blocking every optional dependency
through a meta-path finder, then importing the core modules one by one.

Usage:
    PYTHONPATH=src python scripts/verify_minimal_install.py
    PYTHONPATH=src python scripts/verify_minimal_install.py --list
    PYTHONPATH=src python scripts/verify_minimal_install.py --json
"""

from __future__ import annotations

import argparse
import importlib
import json
import pathlib
import sys

# Distribution name -> import name, where they differ.
IMPORT_ALIASES = {
    "python-dotenv": "dotenv",
    "sentence-transformers": "sentence_transformers",
    "textual-plotext": "textual_plotext",
    "pyqlib": "qlib",
    "langchain-community": "langchain_community",
    "langchain-chroma": "langchain_chroma",
    "langchain-anthropic": "langchain_anthropic",
    "langchain-openai": "langchain_openai",
    "langchain-core": "langchain_core",
}

# Fallback used when pyproject.toml is unavailable (e.g. installed wheel).
FALLBACK_BLOCKED_ROOTS = {
    "anthropic",
    "chromadb",
    "cvxpy",
    "fastapi",
    "langchain",
    "langgraph",
    "matplotlib",
    "openai",
    "psutil",
    "qlib",
    "rqdatac",
    "sentence_transformers",
    "textual",
    "textual_plotext",
    "tiktoken",
    "torch",
    "uvicorn",
}


def _normalize_dependency(spec: str) -> str:
    name = spec
    for sep in ("[", " ", "=", ">", "<", "~", "!"):
        name = name.split(sep)[0]
    return IMPORT_ALIASES.get(name.strip().lower(), name.strip().lower())


def load_blocked_roots(repo_root: pathlib.Path | None = None) -> set[str]:
    """Every import root that a `pip install -e .` environment would lack.

    Derived from `[project.optional-dependencies]` so the audit can never drift
    from the declared extras; falls back to a static list when the source tree
    (and therefore pyproject.toml) is not available.
    """
    root = repo_root or pathlib.Path(__file__).resolve().parents[1]
    pyproject = root / "pyproject.toml"
    if not pyproject.is_file():
        return set(FALLBACK_BLOCKED_ROOTS)
    try:
        try:
            import tomllib
        except ModuleNotFoundError:  # Python 3.10
            import tomli as tomllib

        data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
        extras = data["project"].get("optional-dependencies", {})
    except Exception as exc:  # noqa: BLE001 - fall back, never crash the gate
        print(f"[warn] cannot read {pyproject}: {exc}", file=sys.stderr)
        return set(FALLBACK_BLOCKED_ROOTS)

    blocked: set[str] = set()
    for extra, specs in extras.items():
        if extra in {"all", "test"}:
            continue
        for spec in specs:
            if spec.startswith("aiminer"):
                continue
            blocked.add(_normalize_dependency(spec))
    # `sentence-transformers` drags torch in; block it explicitly as well.
    blocked.add("torch")
    blocked.discard("aiminer")
    return blocked


BLOCKED_ROOTS = load_blocked_roots()

# Modules that must import with core dependencies only. Keep in sync when new
# core modules are added (the unit test below also guards the static side).
CORE_MODULES = (
    "aiminer.core.settings",
    "aiminer.core.runtime",
    "aiminer.core.logging_setup",
    "aiminer.core.exceptions",
    "aiminer.core.data_contract",
    "aiminer.core.futures_exec",
    "aiminer.core.strategy",
    "aiminer.core.manual_runner",
    "aiminer.core.evaluator_factory",
    "aiminer.core.alphaeval.expr_validator",
    "aiminer.core.alphaeval.holdout",
    "aiminer.core.alphaeval.market_impact",
    "aiminer.core.alphaeval.local_eval",
    "aiminer.core.alphaeval.rq_eval",
    "aiminer.core.alphaeval.noise_proc",
    "aiminer.selector",
    "aiminer.persistence",
    "aiminer.crossover",
    "aiminer.scheduler",
    "aiminer.manager",
)


class _Blocker:
    def __init__(self, blocked: set[str]) -> None:
        self.blocked = blocked

    def find_spec(self, name, path=None, target=None):  # noqa: D401,ANN001
        root = name.split(".")[0]
        if root in self.blocked:
            raise ImportError(f"blocked optional dependency: {root}")
        return None


def audit(blocked: set[str]) -> list[dict[str, str]]:
    sys.meta_path.insert(0, _Blocker(blocked))
    for name in list(sys.modules):
        if name.split(".")[0] in blocked:
            del sys.modules[name]

    failures: list[dict[str, str]] = []
    for module in CORE_MODULES:
        try:
            importlib.import_module(module)
        except Exception as exc:  # noqa: BLE001 - report everything
            failures.append(
                {
                    "module": module,
                    "error": type(exc).__name__,
                    "detail": str(exc)[:200],
                }
            )
    return failures


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--list",
        action="store_true",
        help="print the audited modules and the blocked roots, then exit",
    )
    parser.add_argument(
        "--json", action="store_true", help="machine-readable output"
    )
    args = parser.parse_args(argv)

    if args.list:
        print("blocked optional roots:")
        for name in sorted(BLOCKED_ROOTS):
            print(f"  - {name}")
        print("\ncore modules:")
        for name in CORE_MODULES:
            print(f"  - {name}")
        return 0

    failures = audit(set(BLOCKED_ROOTS))
    if args.json:
        print(
            json.dumps(
                {
                    "checked": len(CORE_MODULES),
                    "failures": failures,
                    "ok": not failures,
                },
                indent=2,
            )
        )
        return 0 if not failures else 1

    print(
        "=== minimal-install import audit "
        "(only core dependencies available) ==="
    )
    if not failures:
        print(f"[SUCCESS] {len(CORE_MODULES)} core modules imported cleanly.")
        return 0
    print(f"[FAILURE] {len(failures)}/{len(CORE_MODULES)} module(s) failed:")
    for item in failures:
        print(f"  - {item['module']}: {item['error']}: {item['detail']}")
    print(
        "\nFix: move the offending package into `[project].dependencies` in "
        "pyproject.toml, or import it lazily inside the function that needs it."
    )
    return 1


if __name__ == "__main__":
    repo_root = pathlib.Path(__file__).resolve().parents[1]
    src = str(repo_root / "src")
    if src not in sys.path:
        sys.path.insert(0, src)
    sys.exit(main())
