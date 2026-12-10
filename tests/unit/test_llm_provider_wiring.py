"""Unit tests for provider-specific LLM request wiring."""

from __future__ import annotations

import os
import sys
import types

import pytest

from aiminer.core.settings import (
    PROVIDER_API_KEY_ENV,
    _provider_base_url_env,
    build_settings,
    provider_api_key,
)


@pytest.fixture
def clean_env(monkeypatch):
    for names in PROVIDER_API_KEY_ENV.values():
        for name in names:
            monkeypatch.delenv(name, raising=False)
    monkeypatch.delenv("OPENCODE_API_KEY", raising=False)
    for name in (
        "LLM_BASE_URL",
        "OPENAI_BASE_URL",
        "OPENCODE_GO_BASE_URL",
        "OPENCODE_BASE_URL",
        "AIMINER_LLM_PROVIDER",
        "AIMINER_LLM_MODEL",
        "AIMINER_LLM_REASONING_EFFORT",
    ):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_opencode_go_accepts_pi_style_api_key_env(clean_env):
    """`OPENCODE_API_KEY` is the key name pi and the gateway document."""
    clean_env.setenv("OPENCODE_API_KEY", "oc_sk_pi_key")
    assert provider_api_key("opencode-go") == "oc_sk_pi_key"
    assert provider_api_key("opencode") == "oc_sk_pi_key"


def test_opencode_go_dedicated_key_wins_over_shared_alias(clean_env):
    clean_env.setenv("OPENCODE_API_KEY", "shared")
    clean_env.setenv("OPENCODE_GO_API_KEY", "dedicated")
    assert provider_api_key("opencode-go") == "dedicated"


def test_opencode_base_url_does_not_inherit_openai_gateway(clean_env):
    """A nilcloud/OpenAI gateway URL must not be used for opencode-go."""
    clean_env.setenv("OPENAI_BASE_URL", "https://api.nilcloud.link/v1")
    clean_env.setenv(
        "OPENCODE_GO_BASE_URL", "https://opencode.ai/inference/go/openai/v1"
    )

    assert (
        _provider_base_url_env("opencode-go")
        == "https://opencode.ai/inference/go/openai/v1"
    )
    assert _provider_base_url_env("openai") == "https://api.nilcloud.link/v1"
    assert _provider_base_url_env("deepseek") is None


def test_build_settings_resolves_opencode_go_target(clean_env):
    clean_env.setenv("OPENCODE_API_KEY", "oc_sk_pi_key")
    clean_env.setenv("OPENAI_BASE_URL", "https://api.nilcloud.link/v1")
    clean_env.setenv(
        "OPENCODE_GO_BASE_URL", "https://opencode.ai/inference/go/openai/v1"
    )
    clean_env.setenv("AIMINER_LLM_PROVIDER", "opencode-go")
    clean_env.setenv("AIMINER_LLM_MODEL", "deepseek-v4.1-flash")
    clean_env.setenv("AIMINER_LLM_REASONING_EFFORT", "high")

    settings = build_settings(
        {
            "mode": "ricequant",
            "data_backend": "local",
            "local_data_path": "/tmp/aiminer-local-data",
        }
    )

    assert settings.llm_provider == "opencode-go"
    assert settings.llm_model == "deepseek-v4.1-flash"
    assert settings.llm_base_url == (
        "https://opencode.ai/inference/go/openai/v1"
    )
    assert settings.llm_reasoning_effort == "high"


def test_provider_default_headers_include_opencode_session(monkeypatch):
    from aiminer.core.llm import provider_default_headers

    headers = provider_default_headers("opencode-go")
    assert headers.get("x-opencode-session")

    monkeypatch.setenv("OPENCODE_SESSION_ID", "pinned-session")
    assert provider_default_headers("opencode") == {
        "x-opencode-session": "pinned-session"
    }
    assert provider_default_headers("deepseek") == {}


def test_opencode_session_id_is_stable_within_process(monkeypatch):
    from aiminer.core import llm as llm_module

    monkeypatch.delenv("OPENCODE_SESSION_ID", raising=False)
    monkeypatch.setattr(llm_module, "_OPENCODE_SESSION_FALLBACK", None)
    first = llm_module.opencode_session_id()
    second = llm_module.opencode_session_id()
    assert first == second
    assert first.startswith("aiminer-")


@pytest.mark.parametrize(
    "provider, effort, expected",
    [
        ("opencode-go", "high", {"reasoning_effort": "high"}),
        ("openai", "low", {"reasoning_effort": "low"}),
        ("deepseek", "high", None),
        ("opencode-go", "off", None),
        ("opencode-go", None, None),
    ],
)
def test_reasoning_effort_payload(provider, effort, expected):
    from aiminer.core.llm import _reasoning_effort_payload

    assert _reasoning_effort_payload(provider, effort) == expected


def test_get_llm_wires_headers_and_reasoning_effort(clean_env):
    from aiminer.core.llm import get_llm

    clean_env.setenv("OPENCODE_API_KEY", "oc_sk_pi_key")
    llm = get_llm(
        model_name="deepseek-v4.1-flash",
        provider="opencode-go",
        base_url="https://opencode.ai/inference/go/openai/v1",
        reasoning_effort="high",
    )

    assert llm.openai_api_base == "https://opencode.ai/inference/go/openai/v1"
    assert llm.default_headers.get("x-opencode-session")
    assert llm.extra_body == {"reasoning_effort": "high"}


def test_get_llm_keeps_plain_providers_untouched(clean_env):
    from aiminer.core.llm import get_llm

    clean_env.setenv("DEEPSEEK_API_KEY", "ds-key")
    llm = get_llm(
        model_name="deepseek-v4.1-flash",
        provider="deepseek",
        reasoning_effort="high",
    )

    assert not getattr(llm, "default_headers", None)
    assert getattr(llm, "extra_body", None) in (None, {})


def test_hermetic_fixture_isolates_ambient_config():
    """Hermetic tests must not inherit the developer shell configuration."""
    for name in (
        "AIMINER_LLM_PROVIDER",
        "AIMINER_LLM_MODEL",
        "AIMINER_DATA_BACKEND",
        "OPENCODE_API_KEY",
        "OPENAI_BASE_URL",
    ):
        assert name not in os.environ, f"ambient {name} leaked into the test"
    assert os.environ["AIMINER_DISABLE_CHROMA"] == "1"
    assert os.environ["AIMINER_COST_BPS"] == "5.0"


def test_embedding_device_degrades_to_cpu_without_cuda(monkeypatch):
    from aiminer.core import embeddings

    assert embeddings.resolve_embedding_device(False) == "cpu"

    fake_torch = types.SimpleNamespace(
        cuda=types.SimpleNamespace(is_available=lambda: False)
    )
    monkeypatch.setitem(sys.modules, "torch", fake_torch)
    assert embeddings.resolve_embedding_device(True) == "cpu"

    monkeypatch.setitem(
        sys.modules,
        "torch",
        types.SimpleNamespace(cuda=types.SimpleNamespace(is_available=lambda: True)),
    )
    assert embeddings.resolve_embedding_device(True) == "cuda"
