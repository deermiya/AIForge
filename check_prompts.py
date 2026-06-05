#=============================================================    
# module name : check_prompts.py                                    
# author      : Chmy                                       
# create time : 2026-06-05
# description : AIForge MCP Prompts registration checker
#=============================================================    
"""Script to verify that Prompts are correctly registered with the AIForge MCP server."""

import sys
import io

# Force UTF-8 encoding for standard output and error on Windows
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

from loguru import logger
from mcp.server.fastmcp import FastMCP

# Setup logging to console
logger.remove()
logger.add(
    sys.stdout,
    level="DEBUG",
    format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | {message}"
)

def main():
    print("=" * 60)
    print("AIForge - MCP Prompts 注册检查")
    print("=" * 60)
    
    print("\n📦 创建 MCP 服务器实例...")
    try:
        mcp = FastMCP("AIForge-Test")
        print("   ✓ MCP 服务器创建成功")
    except Exception as e:
        print(f"   ✗ MCP 服务器创建失败: {e}")
        return

    print("\n🔍 发现并注册 Prompts...")
    try:
        from aiforge.registry import discover_and_register_prompts
        registered_prompts = discover_and_register_prompts(mcp)
        print(f"   ✓ 成功注册 {len(registered_prompts)} 个 Prompts")
    except Exception as e:
        print(f"   ✗ Prompts 注册失败: {e}")
        return

    print("\n📋 Prompt 列表:")
    print("-" * 60)
    if registered_prompts:
        for prompt in registered_prompts:
            print(f"  ✓ {prompt}")
    else:
        print("  ⚠ 没有注册任何 Prompt")
    print("-" * 60)

    if "ai-image-analyzer" in registered_prompts:
        print("\n✅ 测试成功：'ai-image-analyzer' 已成功注册！\n")
    else:
        print("\n❌ 测试失败：未能注册 'ai-image-analyzer'。\n")

if __name__ == "__main__":
    main()
