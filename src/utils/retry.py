"""
Generic retry decorator with exponential back-off.
"""
from __future__ import annotations

import functools
import time
from typing import Callable, Tuple, Type

from src.utils.logger import get_logger

logger = get_logger(__name__)


def retry(
    max_attempts: int = 3,
    backoff: float = 2.0,
    exceptions: Tuple[Type[Exception], ...] = (Exception,),
    reraise: bool = True,
) -> Callable:
    """
    Decorator that retries the wrapped function up to *max_attempts* times.

    Args:
        max_attempts: Total number of attempts (including first try).
        backoff:      Multiplier for wait time between attempts (seconds).
        exceptions:   Tuple of exception types that trigger a retry.
        reraise:      Re-raise the last exception when all retries exhausted.
    """
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            last_exc: Exception | None = None
            for attempt in range(1, max_attempts + 1):
                try:
                    return func(*args, **kwargs)
                except exceptions as exc:
                    last_exc = exc
                    wait = backoff ** (attempt - 1)
                    logger.warning(
                        "Attempt %d/%d failed for '%s': %s. Retrying in %.1fs…",
                        attempt, max_attempts, func.__qualname__, exc, wait,
                        extra={"attempt": attempt, "max_attempts": max_attempts, "wait_seconds": wait},
                    )
                    if attempt < max_attempts:
                        time.sleep(wait)
            if reraise and last_exc:
                raise last_exc
            return None
        return wrapper
    return decorator
