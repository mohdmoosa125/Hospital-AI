"""Exponential backoff retry manager for polite web acquisition."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Callable, TypeVar

T = TypeVar("T")
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RetryConfig:
    max_retries: int = 3
    backoff_base_seconds: float = 1.0
    max_backoff_seconds: float = 16.0
    retry_status_codes: tuple[int, ...] = (429, 500, 502, 503, 504)


def retry_call(
    fn: Callable[[], T],
    *,
    config: RetryConfig | None = None,
    retry_on: tuple[type[BaseException], ...] = (Exception,),
    label: str = "operation",
) -> T:
    cfg = config or RetryConfig()
    last_exc: BaseException | None = None
    for attempt in range(cfg.max_retries + 1):
        try:
            return fn()
        except retry_on as exc:
            last_exc = exc
            if attempt >= cfg.max_retries:
                break
            delay = min(cfg.max_backoff_seconds, cfg.backoff_base_seconds * (2 ** attempt))
            logger.warning("Retry %d/%d for %s after error: %s (sleep %.1fs)", attempt + 1, cfg.max_retries, label, exc, delay)
            time.sleep(delay)
    assert last_exc is not None
    raise last_exc
