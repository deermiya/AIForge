"""Shared MCP tool decorators."""

import functools
import traceback
from collections.abc import Callable
from typing import Any

from loguru import logger


def log_tool_call(func: Callable) -> Callable:
    """Log tool invocation and result status."""
    @functools.wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        logger.info(f"Tool called: {func.__name__}")
        result = func(*args, **kwargs)
        if isinstance(result, dict) and "success" in result:
            logger.info(f"Tool {func.__name__} {'SUCCESS' if result['success'] else 'FAILED'}")
        return result

    return wrapper


def debug_tool(func: Callable) -> Callable:
    """Convert uncaught errors to a stable MCP response."""
    @functools.wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> dict:
        try:
            result = func(*args, **kwargs)
            return result if isinstance(result, dict) else {"success": True, "result": result}
        except Exception as exc:
            logger.error(f"Tool {func.__name__} failed: {exc}")
            return {
                "success": False,
                "error": str(exc),
                "detailed_error": traceback.format_exc(),
            }

    return wrapper
