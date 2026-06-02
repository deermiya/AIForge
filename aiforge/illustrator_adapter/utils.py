"""Illustrator adapter utilities."""

import functools
from collections.abc import Callable
from typing import Any

from loguru import logger
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential


def retry_on_illustrator_error(max_attempts: int = 3, base_wait: float = 1.0) -> Callable:
    """Retry transient Illustrator COM failures."""
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        @retry(
            retry=retry_if_exception_type((ConnectionError, TimeoutError, RuntimeError)),
            stop=stop_after_attempt(max_attempts),
            wait=wait_exponential(multiplier=base_wait, min=base_wait, max=10),
            reraise=True,
        )
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            try:
                return func(*args, **kwargs)
            except Exception as exc:
                logger.warning(f"Illustrator operation {func.__name__} failed, will retry: {exc}")
                raise

        return wrapper

    return decorator


def js_escape_string(text: str) -> str:
    """Escape a value for a double-quoted ExtendScript string."""
    return text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "\\r")
