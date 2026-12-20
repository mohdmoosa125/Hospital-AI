import os

BASE = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1").rstrip("/")
MODEL = os.getenv("OPENROUTER_MODEL", "")
FALLBACK = os.getenv("OPENROUTER_FALLBACK_MODEL", "")
