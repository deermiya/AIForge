# AIForge

基于 MCP 协议的 Adobe Illustrator AI 自动化工具。

AIForge 不为每个绘图动作单独封装工具，而是让 AI 生成 ExtendScript，通过 Windows COM 发送给 Illustrator 执行。

## 为什么需要 AIForge？

AI 客户端本身不能直接控制 Adobe Illustrator。AIForge 补上了这条链路：它接收 MCP 工具调用，通过 Windows COM 将 AI 生成的 ExtendScript 发送给 Illustrator 执行，再将运行结果返回给 AI 客户端。

连接 AIForge 后，AI 客户端可以创建文档、绘制和编辑矢量图形、管理图层与画板、添加文字、检查文档结构、保存 `.ai` 源文件，以及导出 PNG 等预览图片。

## 核心工具

| 工具 | 用途 |
| --- | --- |
| `execute_script` | 在 Illustrator 中执行任意 ExtendScript |
| `execute_batch` | 单次 COM 调用执行多段脚本，每段结果单独返回 |
| `get_session_info` | 获取 Illustrator 版本、连接状态和当前文档概况 |
| `get_document_structure` | 列出所有图层（可见性、锁定状态、元素数量）和画板（坐标、尺寸） |
| `capture_preview` | 将当前画板导出为 base64 PNG，供 AI 视觉检查 |

### `capture_preview` 参数

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `max_width` | `1920` | PNG 最大宽度（像素），超出时按比例缩放 |

## 提示词模板 (Prompts)

AIForge 还提供了内置的 Prompt 模板，帮助大模型更智能地分析图像并自动化还原 Illustrator 画布。

| 提示词 | 用途 |
|------|---------|
| `ai-image-analyzer` | 指引 AI 客户端（利用其自身的 Vision 视觉能力）分析矢量图形或海报参考图，并生成一套可被 AIForge 执行的 Illustrator 矢量重建规格书（JSON）。 |

### 如何使用 Prompts
Prompts 会在服务启动时自动注册。在支持 MCP Prompt 协议的客户端（如 Claude Desktop 或 Cursor Agent 模式）中：
1. **Claude Desktop**：点击输入框左侧的 Prompts 列表，选择 `ai-image-analyzer` 将规则载入上下文。
2. **Cursor / Agent 助手**：直接使用自然语言命令（例如：*“使用 ai-image-analyzer 分析这张图并在 Illustrator 中重建”*），Agent 会自动读取该模板。

如果没有 AIForge MCP server，AI 仍然可以生成 SVG 或 ExtendScript 代码，但无法直接操作 Illustrator。

## 环境要求

- Windows
- Python 3.10 – 3.14
- 已安装 Adobe Illustrator
- `pywin32`（自动安装）

## 安装

```powershell
pip install -e .
```

或使用 `uv`：

```powershell
uv venv
uv pip install -e .
```

## MCP 客户端配置

将以下内容添加到你的 MCP 客户端配置文件（如 Claude Desktop）：

```json
{
  "mcpServers": {
    "aiforge": {
      "command": "aiforge"
    }
  }
}
```

完整示例见 [`claude_desktop_config.example.json`](claude_desktop_config.example.json)。

## 架构

```
AI 客户端
  └─> MCP stdio 服务器 (aiforge)
        └─> 五个核心工具 & 提示词模板
              └─> Illustrator COM 适配器 (pywin32)
                    └─> Illustrator.Application + ExtendScript
                          └─> Adobe Illustrator
```

## 示例

对 AI 客户端说：

```
在 Illustrator 里创建一个 1080×1080 的画板，
画一个蓝色圆形，添加标题 "AIForge"，然后截图给我看。
```

AI 会调用 `execute_script` 执行生成的 ExtendScript，再调用 `capture_preview` 查看渲染结果。

## 本地开发

```powershell
uv venv
uv pip install -e . pytest ruff
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
```

## 版本历史

### v0.2.0

新增 MCP Prompts（提示词模板）机制。引入 `ai-image-analyzer` 提示词模板，供 AI 客户端自动进行设计图像分析与 Illustrator 矢量重建。支持在 `aiforge/prompts/` 目录下动态扫描与自动注册自定义 Prompt。

### v0.1.0

首次发布。暴露 5 个核心工具（`execute_script`、`execute_batch`、`get_session_info`、`get_document_structure`、`capture_preview`），通过 Windows COM/ExtendScript 极简控制 Illustrator。
 