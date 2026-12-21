"""Production-ready OpenRouter Gateway configuration."""

from __future__ import annotations

import os

DEFAULT_BASE_URL = "https://openrouter.ai/api/v1"


def get_base_url() -> str:
    return os.getenv("OPENROUTER_BASE_URL", DEFAULT_BASE_URL).rstrip("/")


def get_api_key() -> str:
    return os.getenv("OPENROUTER_API_KEY", "").strip()


def get_primary_model() -> str:
    return os.getenv("OPENROUTER_MODEL", "").strip()


def get_fallback_model() -> str:
    return os.getenv("OPENROUTER_FALLBACK_MODEL", "").strip()


def get_temperature() -> float:
    try:
        return float(os.getenv("OPENROUTER_TEMPERATURE", "0.1"))
    except ValueError:
        return 0.1


def get_max_tokens() -> int:
    try:
        return int(os.getenv("OPENROUTER_MAX_TOKENS", "512"))
    except ValueError:
        return 512


def get_timeout_seconds() -> float:
    try:
        return float(os.getenv("OPENROUTER_TIMEOUT_SECONDS", "15"))
    except ValueError:
        return 15.0


# Backward-compatible module attributes
BASE = get_base_url()
MODEL = get_primary_model()
FALLBACK = get_fallback_model()
