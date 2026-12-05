"""AIForge MCP server entry point."""

import sys
from pathlib import Path

from loguru import logger
from mcp.server.fastmcp import FastMCP

from aiforge.app import __app_name__, __version__
from aiforge.registry import discover_and_register_prompts, discover_and_register_tools

_PROJECT_DIR = Path(__file__).resolve().parent.parent


def setup_logging() -> None:
    """Configure stderr and rotating file logs."""
    logger.remove()
    logger.add(
        sys.stderr,
        level="INFO",
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <level>{message}</level>",
    )
    logger.add(
        _PROJECT_DIR / "aiforge_debug.log",
        level="DEBUG",
        format="{time:YYYY-MM-DD HH:mm:ss} | <level>{level: <8}</level> | {name}:{function}:{line} - {message}",
        rotation="10 MB",
        retention="7 days",
    )


def run() -> None:
    """Run the stdio MCP server."""
    setup_logging()
    logger.info(f"Starting {__app_name__} v{__version__}")
    mcp = FastMCP(__app_name__)
    tool_names = discover_and_register_tools(mcp)
    logger.info(f"Registered {len(tool_names)} tools: {', '.join(sorted(tool_names))}")
    prompt_names = discover_and_register_prompts(mcp)
    logger.info(f"Registered {len(prompt_names)} prompts: {', '.join(sorted(prompt_names))}")
    logger.info("AIForge MCP Server is ready")
    mcp.run(transport="stdio")


if __name__ == "__main__":
    run()
