"""Both factor engines must accept the same operator call shapes.

An expression that passes `validate_factor_expression` is run by whichever
engine is selected, so an operator must not accept an argument in one engine
and raise `TypeError` in the other (e.g. `GroupNeutral(x, 'sector')`).
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

ENGINE_DIR = Path(__file__).resolve().parents[2] / "src" / "aiminer" / "core"


def _signature(node: ast.AST):
    """(min_args, max_args) for a def/lambda, or None for *args / **kwargs."""
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        args = node.args
    elif isinstance(node, ast.Lambda):
        args = node.args
    else:
        return None
    if args.vararg is not None:
        return None
    required = len(args.args) - len(args.defaults)
    optional = len(args.args)
    if args.kwonlyargs:
        optional += len(args.kwonlyargs)
    return required, optional


def _top_level_ops(path: Path) -> dict[str, tuple[int, int]]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    ops: dict[str, tuple[int, int]] = {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            sig = _signature(node)
            if sig:
                ops[node.name] = sig
        elif isinstance(node, ast.Assign) and isinstance(node.value, ast.Lambda):
            sig = _signature(node.value)
            if not sig:
                continue
            for target in node.targets:
                if isinstance(target, ast.Name):
                    ops[target.id] = sig
    return ops


def _nested_ops(path: Path, outer: str) -> dict[str, tuple[int, int]]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    ops: dict[str, tuple[int, int]] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == outer:
            for child in ast.walk(node):
                if isinstance(child, ast.FunctionDef):
                    sig = _signature(child)
                    if sig:
                        ops[child.name] = sig
            break
    return ops


@pytest.fixture(scope="module")
def pandas_ops():
    return _nested_ops(ENGINE_DIR / "alphaeval" / "rq_eval.py", "compute_factors")


@pytest.fixture(scope="module")
def polars_ops():
    return _top_level_ops(ENGINE_DIR / "alphaeval" / "polars_engine.py")


def test_shared_operators_have_the_same_call_shape(pandas_ops, polars_ops):
    mismatches = []
    for name in sorted(set(pandas_ops) & set(polars_ops)):
        if pandas_ops[name] != polars_ops[name]:
            mismatches.append(
                f"{name}: pandas{pandas_ops[name]} vs "
                f"polars{polars_ops[name]}"
            )
    assert not mismatches, (
        "operator signatures diverge between engines:\n" + "\n".join(mismatches)
    )


def test_groupneutral_and_percentile_accept_the_documented_arguments(
    polars_ops,
):
    # Both forms appear in prompts/tests: GroupNeutral(x, 'sector') and
    # Percentile(x, 80).
    assert polars_ops["GroupNeutral"][1] >= 2
    assert polars_ops["Percentile"][1] >= 2
