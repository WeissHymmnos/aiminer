"""Embedding backend resolution.

Chat-only providers (deepseek, mimo, groq, ...) must not inherit the OpenAI /
gptsapi embedding endpoint — that combination 401s on upsert.
"""

from __future__ import annotations

import os
from typing import Any

from loguru import logger

LOCAL_BGE = "BAAI/bge-large-zh-v1.5"
LOCAL_QWEN = "Qwen/Qwen3-Embedding-4B"
# Chat-only providers: no /v1/embeddings. Do not fall through to gptsapi.
_CHAT_ONLY_PROVIDERS = frozenset(
    {"deepseek", "mimo", "groq", "openrouter", "lmstudio", "codex"}
)

EMBEDDING_API_DEFAULTS: dict[str, dict[str, str]] = {
    "kimi": {
        "model_name": "embedding-2",
        "api_base": "https://api.moonshot.cn/v1",
    },
    "qwen": {
        "model_name": "text-embedding-v3",
        "api_base": "https://dashscope.aliyuncs.com/compatible-mode/v1",
    },
    "claude": {
        "model_name": "text-embedding-3-small",
        "api_base": "https://api.gptsapi.net/v1",
    },
    "glm": {
        "model_name": "embedding-3",
        "api_base": "https://open.bigmodel.cn/api/paas/v4",
    },
    "openai": {
        "model_name": "text-embedding-3-large",
        "api_base": os.getenv("OPENAI_BASE_URL")
        or "https://api.gptsapi.net/v1",
    },
    "ollama": {
        "model_name": "nomic-embed-text",
        "api_base": os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1"),
    },
    "vllm": {
        "model_name": "BAAI/bge-large-zh-v1.5",
        "api_base": os.getenv("VLLM_BASE_URL", "http://localhost:8000/v1"),
    },
}


def resolve_embedding_device(use_gpu: bool = False) -> str:
    """Return ``"cuda"`` only when a GPU really is usable.

    ``use_gpu`` is user configuration: requesting it on a CPU-only host must
    degrade to ``"cpu"`` instead of failing while loading the model.
    """
    if not use_gpu:
        return "cpu"
    try:
        import torch
    except Exception:
        logger.warning("use_gpu requested but torch is unavailable; using cpu")
        return "cpu"
    try:
        available = bool(torch.cuda.is_available())
    except Exception:
        available = False
    if not available:
        logger.warning("use_gpu requested but CUDA is unavailable; using cpu")
        return "cpu"
    return "cuda"


_BASE_URL_ENV = {
    "openai": "OPENAI_BASE_URL",
    "ollama": "OLLAMA_BASE_URL",
    "vllm": "VLLM_BASE_URL",
}


def _use_forced_local(embedding_provider: str | None) -> bool:
    if (embedding_provider or "").strip().lower() == "local":
        return True
    # Accept 1/true/yes/on like every other boolean env in the project;
    # `== "true"` silently ignored USE_LOCAL_EMBEDDING=1.
    return os.getenv("USE_LOCAL_EMBEDDING", "false").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


def resolve_embedding_backend(
    embedding_provider: str | None = None,
) -> dict[str, Any]:
    """Chat-only providers use a local SentenceTransformer instead of gptsapi."""
    if _use_forced_local(embedding_provider):
        tag = LOCAL_QWEN.replace("/", "_")
        return {
            "mode": "local",
            "provider": "local",
            "model_name": LOCAL_QWEN,
            "model_tag": tag,
            "api_key": None,
            "api_base": None,
        }

    requested = (embedding_provider or "").strip().lower()
    if requested in _CHAT_ONLY_PROVIDERS:
        logger.warning(
            "Provider {!r} has no embeddings endpoint; using local {}",
            requested,
            LOCAL_BGE,
        )
        return {
            "mode": "local",
            "provider": requested,
            "model_name": LOCAL_BGE,
            "model_tag": "bge-large",
            "api_key": None,
            "api_base": None,
        }

    try:
        from aiminer.core.llm import get_llm_config

        cfg = get_llm_config(provider=embedding_provider)
    except ValueError:
        logger.warning(
            "No embedding API key/provider; using local {}", LOCAL_BGE
        )
        return {
            "mode": "local",
            "provider": "local",
            "model_name": LOCAL_BGE,
            "model_tag": "bge-large",
            "api_key": None,
            "api_base": None,
        }

    provider = str(cfg["provider"])
    defaults = EMBEDDING_API_DEFAULTS.get(provider)
    if defaults is None:
        logger.warning(
            "Provider {!r} has no embeddings endpoint; using local {}",
            provider,
            LOCAL_BGE,
        )
        return {
            "mode": "local",
            "provider": provider,
            "model_name": LOCAL_BGE,
            "model_tag": "bge-large",
            "api_key": None,
            "api_base": None,
        }

    model_name = defaults["model_name"]
    # Resolve the base URL now, not at import time: `.env` may be loaded after
    # this module is imported, which silently ignored OPENAI_BASE_URL et al.
    api_base = defaults["api_base"]
    env_var = _BASE_URL_ENV.get(provider)
    if env_var:
        override = (os.getenv(env_var) or "").strip()
        if override:
            api_base = override
    return {
        "mode": "api",
        "provider": provider,
        "model_name": model_name,
        "model_tag": f"{provider}_{model_name.replace('/', '_')}",
        "api_key": cfg["api_key"],
        "api_base": api_base,
    }
