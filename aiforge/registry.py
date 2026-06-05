"""MCP tool and prompt discovery and registration."""

import importlib
import pkgutil
from collections.abc import Callable
from pathlib import Path

from loguru import logger
from mcp.server.fastmcp import FastMCP


def register_tool(mcp: FastMCP, func: Callable, name: str | None = None) -> str:
    """Register one tool and return its public name."""
    tool_name = name or func.__name__
    mcp.tool(name=tool_name, description=(func.__doc__ or f"Tool: {tool_name}").strip())(func)
    logger.debug(f"Registered tool: {tool_name}")
    return tool_name


def register_prompt(mcp: FastMCP, func: Callable, name: str | None = None) -> str:
    """Register one prompt and return its public name."""
    prompt_name = name or func.__name__
    mcp.prompt(name=prompt_name, description=(func.__doc__ or f"Prompt: {prompt_name}").strip())(func)
    logger.debug(f"Registered prompt: {prompt_name}")
    return prompt_name


def discover_and_register_tools(mcp: FastMCP) -> list[str]:
    """Import each tools module and invoke its register function."""
    import aiforge.tools as tools_pkg

    registered_tools = []
    tools_path = Path(tools_pkg.__file__).parent
    for module_info in pkgutil.iter_modules([str(tools_path)]):
        if module_info.name.startswith("_"):
            continue
        module_name = f"aiforge.tools.{module_info.name}"
        try:
            module = importlib.import_module(module_name)
            if hasattr(module, "register"):
                registered_tools.extend(module.register(mcp))
        except Exception as exc:
            logger.error(f"Failed to register tools from {module_name}: {exc}")
    return registered_tools


def discover_and_register_prompts(mcp: FastMCP) -> list[str]:
    """Import each prompt module and invoke its register function."""
    try:
        import aiforge.prompts as prompts_pkg
    except ImportError:
        logger.warning("No prompts package found in aiforge")
        return []

    registered_prompts = []
    prompts_path = Path(prompts_pkg.__file__).parent
    for module_info in pkgutil.iter_modules([str(prompts_path)]):
        if module_info.name.startswith("_"):
            continue
        module_name = f"aiforge.prompts.{module_info.name}"
        try:
            module = importlib.import_module(module_name)
            if hasattr(module, "register"):
                registered_prompts.extend(module.register(mcp))
        except Exception as exc:
            logger.error(f"Failed to register prompts from {module_name}: {exc}")
    return registered_prompts
