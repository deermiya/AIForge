"""Illustrator adapter utilities."""

import functools
from collections.abc import Callable
from typing import Any

from loguru import logger
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

EXTENDSCRIPT_JSON_STRINGIFY = r"""
function _aiforgeStringify(value) {
    if (value === null) return "null";
    var type = typeof value;
    if (type === "string") {
        return '"' + value.replace(/\\/g, "\\\\")
            .replace(/"/g, '\\"')
            .replace(/\r/g, "\\r")
            .replace(/\n/g, "\\n")
            .replace(/\t/g, "\\t") + '"';
    }
    if (type === "number" || type === "boolean") return String(value);
    if (value instanceof Array) {
        var items = [];
        for (var i = 0; i < value.length; i++) {
            items.push(_aiforgeStringify(value[i]));
        }
        return "[" + items.join(",") + "]";
    }
    if (type === "object") {
        var properties = [];
        for (var key in value) {
            if (value.hasOwnProperty(key) && typeof value[key] !== "undefined") {
                properties.push(_aiforgeStringify(key) + ":" + _aiforgeStringify(value[key]));
            }
        }
        return "{" + properties.join(",") + "}";
    }
    return "null";
}
"""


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
