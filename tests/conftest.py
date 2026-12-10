import os
from pathlib import Path
import sys

import pytest

# Hermetic defaults for unit tests in clean/CI environments.
HERMETIC_ENV_DEFAULTS = {
    "OPENAI_API_KEY": "mock-openai-key-for-hermetic-unit-tests",
    "AIMINER_DISABLE_CHROMA": "1",
    "AIMINER_COST_BPS": "5.0",
}

for _name, _value in HERMETIC_ENV_DEFAULTS.items():
    os.environ.setdefault(_name, _value)

# Ambient configuration that a developer shell, .env-driven runtime, or CI
# secret store may export. These must never change the outcome of a hermetic
# test: a local run with AIMINER_LLM_PROVIDER=openai in the shell previously
# produced 80 spurious failures in tests/unit/test_parameter_matrix.py.
AMBIENT_ENV_PREFIXES = ("AIMINER_",)
AMBIENT_ENV_NAMES = (
    # Provider credentials
    "OPENAI_API_KEY",
    "OpenAI_KEY",
    "ANTHROPIC_API_KEY",
    "ClaudeCode_KEY",
    "DEEPSEEK_API_KEY",
    "KIMI_API_KEY",
    "LLM_KEY",
    "QWEN_API_KEY",
    "ZHIPU_API_KEY",
    "GLM_KEY",
    "MIMO_API_KEY",
    "XIAOMI_API_KEY",
    "XIAOMIMIMO_API_KEY",
    "OPENROUTER_API_KEY",
    "OPENCODE_API_KEY",
    "OPENCODE_GO_API_KEY",
    "OPENCODE_ZEN_API_KEY",
    "OPENCODE_SESSION_ID",
    "OXALPHA_KEY",
    "GROQ_API_KEY",
    "OLLAMA_API_KEY",
    "VLLM_API_KEY",
    "LMSTUDIO_API_KEY",
    "LM_STUDIO_API_KEY",
    # Provider base URLs
    "LLM_BASE_URL",
    "OPENAI_BASE_URL",
    "MIMO_BASE_URL",
    "OPENCODE_GO_BASE_URL",
    "OPENCODE_BASE_URL",
    "OLLAMA_BASE_URL",
    "VLLM_BASE_URL",
    "LMSTUDIO_BASE_URL",
    "LM_STUDIO_BASE_URL",
    # Vendor credentials that unit tests must not depend on
    "RQ_TOKEN",
    "RQ_USER",
    "RQ_PASS",
)


def _is_ambient_config(name: str) -> bool:
    if name in AMBIENT_ENV_NAMES:
        return True
    return any(name.startswith(prefix) for prefix in AMBIENT_ENV_PREFIXES)


@pytest.fixture(autouse=True)
def hermetic_environment(request, monkeypatch):
    """Isolate tests from ambient credentials and runtime configuration.

    Opt out with ``AIMINER_TEST_ALLOW_AMBIENT_ENV=1`` when a test really needs
    the developer/CI environment (for example a live-provider smoke run).
    """
    if os.getenv("AIMINER_TEST_ALLOW_AMBIENT_ENV") == "1":
        return
    if request.node.get_closest_marker("external") or request.node.get_closest_marker(
        "native"
    ):
        return

    for name in list(os.environ):
        if _is_ambient_config(name):
            monkeypatch.delenv(name, raising=False)
    for name, value in HERMETIC_ENV_DEFAULTS.items():
        monkeypatch.setenv(name, value)
    # Results/logs isolation stays opt-in per test: the suite mostly isolates
    # by chdir(tmp_path), and forcing env-level paths here fights that pattern.
    monkeypatch.setenv("MPLBACKEND", "Agg")


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
for p in (SRC, ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))


def pytest_collection_modifyitems(items):
    for item in items:
        parts = set(Path(str(item.fspath)).parts)
        if "unit" in parts:
            item.add_marker(pytest.mark.unit)
        elif "integration" in parts:
            item.add_marker(pytest.mark.integration)
