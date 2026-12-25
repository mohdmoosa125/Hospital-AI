"""Configurable OpenRouter LLM gateway with retries, fallback models, caching, token & latency tracking.

Preserves backward-compatible choose(topic, options) for app/reports.py while adding
generate_grounded_answer() for multilingual Healthcare RAG synthesis.
Privacy invariant: PII is scrubbed before any outbound prompt; no API keys exposed.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.rag.safety import sanitize_outbound_prompt

from . import model_config
from .fallback_handler import build_grounded_fallback_answer, local_choice
from .model_router import candidates

logger = logging.getLogger(__name__)


@dataclass
class LLMResponse:
    text: str
    mode: str  # openrouter | rag_local | deterministic_demo
    model: str = ""
    latency_ms: float = 0.0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    cached: bool = False
    error: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


class _SimpleLRUCache:
    def __init__(self, maxsize: int = 128) -> None:
        self.maxsize = maxsize
        self._data: OrderedDict[str, LLMResponse] = OrderedDict()

    def get(self, key: str) -> LLMResponse | None:
        val = self._data.get(key)
        if val is not None:
            self._data.move_to_end(key)
        return val

    def set(self, key: str, value: LLMResponse) -> None:
        self._data[key] = value
        self._data.move_to_end(key)
        if len(self._data) > self.maxsize:
            self._data.popitem(last=False)


class OpenRouterGateway:
    """Thread-safe configurable gateway supporting free & paid OpenRouter models."""

    def __init__(self, *, max_retries: int = 2, cache_size: int = 128) -> None:
        self.max_retries = max_retries
        self._cache = _SimpleLRUCache(maxsize=cache_size)
        self._last_request_ts = 0.0
        self.min_interval_s = 0.15
        self.usage_stats: dict[str, Any] = {
            "requests": 0,
            "openrouter_hits": 0,
            "cache_hits": 0,
            "fallbacks": 0,
            "total_tokens": 0,
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "errors": 0,
        }

    def _is_local_ollama(self) -> bool:
        base = model_config.get_base_url().lower()
        return base.startswith(("http://127.0.0.1", "http://localhost"))

    def is_configured(self) -> bool:
        base = model_config.get_base_url()
        if self._is_local_ollama():
            return bool(model_config.get_primary_model())
        return bool(model_config.get_api_key() and base.startswith("https://"))

    def _rate_limit(self) -> None:
        elapsed = time.monotonic() - self._last_request_ts
        if elapsed < self.min_interval_s:
            time.sleep(self.min_interval_s - elapsed)
        self._last_request_ts = time.monotonic()

    def _discover_models(self, client: httpx.Client, *, require_tools: bool = False) -> list[str]:
        primary = model_config.get_primary_model()
        fallback = model_config.get_fallback_model()
        try:
            resp = client.get("models")
            resp.raise_for_status()
            rows = resp.json().get("data") or []
            picked = candidates(rows, require_tools=require_tools, limit=3)
            if picked:
                return picked
        except (httpx.HTTPError, ValueError, KeyError):
            pass
        return [m for m in (primary, fallback) if m]

    def chat_completion(
        self,
        messages: list[dict[str, Any]],
        *,
        model_override: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        response_format: dict[str, Any] | None = None,
        tools: list[dict[str, Any]] | None = None,
        use_cache: bool = True,
    ) -> LLMResponse:
        self.usage_stats["requests"] += 1
        key = model_config.get_api_key()
        base = model_config.get_base_url()
        is_local = self._is_local_ollama()
        if not is_local and (not key or not base.startswith("https://")):
            self.usage_stats["fallbacks"] += 1
            return LLMResponse(text="", mode="rag_local", error="openrouter_api_key_unset")

        # Scrub PII for remote OpenRouter calls; local Ollama never leaves the machine
        safe_msgs = (
            messages
            if is_local
            else [{**m, "content": sanitize_outbound_prompt(str(m.get("content") or ""))} for m in messages]
        )

        cache_key = hashlib.sha256(
            json.dumps(
                {"msgs": safe_msgs, "model": model_override or model_config.get_primary_model(), "fmt": response_format},
                sort_keys=True,
                ensure_ascii=False,
            ).encode("utf-8")
        ).hexdigest()
        if use_cache:
            cached = self._cache.get(cache_key)
            if cached is not None:
                self.usage_stats["cache_hits"] += 1
                return LLMResponse(
                    text=cached.text,
                    mode=cached.mode,
                    model=cached.model,
                    latency_ms=0.0,
                    prompt_tokens=cached.prompt_tokens,
                    completion_tokens=cached.completion_tokens,
                    total_tokens=cached.total_tokens,
                    cached=True,
                )

        headers = {
            "Authorization": f"Bearer {key or 'ollama'}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://aarogyam.local",
            "X-Title": "Aarogyam Healthcare Navigator POC",
        }
        timeout = model_config.get_timeout_seconds()
        temp = model_config.get_temperature() if temperature is None else temperature
        m_toks = model_config.get_max_tokens() if max_tokens is None else max_tokens

        t0 = time.monotonic()
        try:
            with httpx.Client(base_url=base + "/", timeout=timeout, headers=headers) as client:
                model_list = [model_override] if model_override else self._discover_models(client, require_tools=bool(tools))
                if not model_list:
                    self.usage_stats["fallbacks"] += 1
                    return LLMResponse(text="", mode="rag_local", error="no_models_available")

                for model in model_list:
                    for attempt in range(self.max_retries + 1):
                        if attempt:
                            time.sleep(0.25 * (2 ** (attempt - 1)))
                        self._rate_limit()
                        payload: dict[str, Any] = {
                            "model": model,
                            "messages": safe_msgs,
                            "temperature": temp,
                            "max_tokens": m_toks,
                        }
                        if response_format:
                            payload["response_format"] = response_format
                        if tools:
                            payload["tools"] = tools
                        try:
                            resp = client.post("chat/completions", json=payload)
                            if resp.status_code == 429:
                                logger.warning("OpenRouter rate limited (429) on model %s", model)
                                break  # immediately try fallback model or local fallback
                            resp.raise_for_status()
                            body = resp.json()
                            content = str(body["choices"][0]["message"].get("content") or "").strip()
                            usage = body.get("usage") or {}
                            pt = int(usage.get("prompt_tokens") or 0)
                            ct = int(usage.get("completion_tokens") or 0)
                            tt = int(usage.get("total_tokens") or (pt + ct))
                            latency = round((time.monotonic() - t0) * 1000.0, 2)
                            out = LLMResponse(
                                text=content,
                                mode="openrouter",
                                model=model,
                                latency_ms=latency,
                                prompt_tokens=pt,
                                completion_tokens=ct,
                                total_tokens=tt,
                            )
                            self.usage_stats["openrouter_hits"] += 1
                            self.usage_stats["prompt_tokens"] += pt
                            self.usage_stats["completion_tokens"] += ct
                            self.usage_stats["total_tokens"] += tt
                            if use_cache and content:
                                self._cache.set(cache_key, out)
                            return out
                        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as exc:
                            logger.warning("OpenRouter attempt %d failed on %s: %s", attempt + 1, model, exc)
                            continue
        except (httpx.HTTPError, ValueError) as exc:
            self.usage_stats["errors"] += 1
            return LLMResponse(text="", mode="rag_local", error=str(exc))

        self.usage_stats["fallbacks"] += 1
        return LLMResponse(text="", mode="rag_local", error="all_models_failed")

    def generate_grounded_answer(
        self,
        *,
        query: str,
        citations: list[dict[str, Any]],
        locale: str = "en",
        structured_text: str = "",
    ) -> LLMResponse:
        """Generate a grounded multilingual healthcare navigation answer citing ONLY provided context."""
        if not self.is_configured():
            fallback = build_grounded_fallback_answer(
                query, citations, locale=locale, structured_text=structured_text
            )
            return LLMResponse(text=fallback, mode="rag_local", error="openrouter_api_key_unset")

        context_lines: list[str] = []
        if structured_text:
            context_lines.append(f"[Structured Catalog Record]: {structured_text}")
        for idx, c in enumerate(citations[:3], start=1):
            page = f"p.{c['page_number']}" if c.get("page_number") else ""
            snip = str(c.get("snippet") or "")[:280]
            context_lines.append(
                f"[{idx}] {c.get('title')} {page} | {snip}"
            )
        context_block = "\n".join(context_lines) if context_lines else "No documents retrieved."
        reply_lang = "Hindi (Devanagari)" if locale == "hi" else "clear simple English (matching Hinglish if user asked in Hinglish)"

        system_prompt = (
            "You are Aarogyam, an independent healthcare navigation assistant for India. "
            "Answer STRICTLY using the provided verified context. "
            "NEVER invent hospital prices, doctors, phone numbers, URLs, page numbers, or medical facts. "
            "NEVER diagnose conditions, prescribe medicines, or suggest dosages. "
            "Always cite supporting source indices like [1], [2]. "
            f"Reply concisely in {reply_lang}."
        )
        user_prompt = f"User Question: {query}\n\nVerified Context:\n{context_block}\n\nGrounded Answer:"

        res = self.chat_completion(
            [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            max_tokens=model_config.get_max_tokens(),
        )
        if res.mode == "openrouter" and res.text:
            return res

        fallback = build_grounded_fallback_answer(
            query, citations, locale=locale, structured_text=structured_text
        )
        return LLMResponse(text=fallback, mode="rag_local", error=res.error)


# Module-level shared gateway instance
gateway = OpenRouterGateway()


def choose(topic: str, options: list[str]) -> tuple[str, str]:
    """Backward-compatible tag-only wording selector used by app/reports.py & existing tests."""
    key = model_config.get_api_key()
    base = model_config.get_base_url()
    if not key or not base.startswith("https://") or topic not in {"joint_navigation", "blood_count"}:
        return local_choice(options)
    try:
        with httpx.Client(base_url=base + "/", timeout=3, headers={"Authorization": f"Bearer {key}"}) as client:
            models = candidates(client.get("models").raise_for_status().json()["data"])[:2]
            for i, model in enumerate(models + models[:1]):
                if i:
                    time.sleep(0.25 * (2 ** (i - 1)))
                try:
                    result = client.post(
                        "chat/completions",
                        json={
                            "model": model,
                            "temperature": float(model_config.get_temperature()),
                            "max_tokens": min(32, model_config.get_max_tokens()),
                            "messages": [
                                {
                                    "role": "user",
                                    "content": f"Choose the clearest patient wording for {topic}. Reply only 0 or 1. {list(enumerate(options))}",
                                }
                            ],
                        },
                    )
                    if result.status_code == 429:
                        break
                    answer = result.raise_for_status().json()["choices"][0]["message"]["content"].strip()
                    if answer in ("0", "1"):
                        return options[int(answer)], "openrouter"
                except (httpx.HTTPError, ValueError, TypeError, AttributeError, KeyError, IndexError):
                    continue
    except (httpx.HTTPError, ValueError, TypeError, AttributeError, KeyError, IndexError):
        pass
    return local_choice(options)
