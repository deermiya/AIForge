# AIForge

基于 MCP 协议的 Adobe Illustrator AI 自动化工具。

AIForge 不为每个绘图动作单独封装工具，而是让 AI 生成 ExtendScript，
通过 Windows COM 发送给 Illustrator 执行。

## 核心工具

| 工具 | 用途 |
| --- | --- |
| `execute_script` | 在 Illustrator 中执行任意 ExtendScript |
| `execute_batch` | 单次 COM 调用执行多段脚本 |
| `get_session_info` | 获取 Illustrator 版本和当前文档概况 |
| `get_document_structure` | 获取当前文档的图层和画板 |
| `capture_preview` | 将当前画板导出为 base64 PNG，供 AI 视觉检查 |

## 安装

```powershell
cd D:\AI\MCP\AIForge
pip install -e .
```

## MCP 客户端配置

```json
{
  "mcpServers": {
    "aiforge": {
      "command": "aiforge"
    }
  }
}
```

## 本地开发

```powershell
uv venv
uv pip install -e . pytest ruff
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
```

当前单元测试不依赖 Illustrator。涉及真实 COM 调用、画板导出和复杂矢量操作的
集成测试，需要在已安装 Illustrator 的 Windows 环境中单独运行。
