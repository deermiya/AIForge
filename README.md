# AIForge

[English](README_EN.md) | 简体中文

基于 MCP 协议（Model Context Protocol）的 Adobe Illustrator AI 自动化工具，支持 **Windows（COM / pywin32）** 与 **macOS（AppleScript）**。

AIForge 通过声明式 `DesignSpec` 结构化矢量渲染、原生可编辑 SVG 导入、结构与视觉闭环校验、底层 ExtendScript 直出，以及带透明点击穿透层和 MP4 录屏的**多光标集群回放（Multi-Cursor Swarm Replay）**，打通 AI 客户端与 Adobe Illustrator 的完整链路。

## 效果展示

### 6 路集群鼠标在 Illustrator 中实时分波绘制（`replay_spec`）

![Multi-Cursor Swarm Replay in Adobe Illustrator](docs/assets/multi_cursor_replay_demo.gif)

### AI 生成的科研全矢量配图（`render_spec` → Illustrator 导出）

**1. *Nature* 风格五子图光电协同处理器配图（933 个全矢量对象：3D 光学平台、双凸透镜渐变、亚光子点阵、WDM 光谱梳与误差棒曲线）**

![5-Panel Optical-FPGA Scientific Figure](docs/assets/nature_photonics_showcase.png)

**2. 异构 FPGA 神经信号处理系统架构图（分层模块、数据流总线与延迟对比柱状图）**

![Heterogeneous FPGA Architecture Figure](docs/assets/fpga_architecture_showcase.png)

## 为什么需要 AIForge？

AI 客户端本身无法直接控制 Adobe Illustrator。连接 AIForge 后，AI 可以：
- 使用 `render_spec` 一次验证并渲染含渐变、箭头、圆角矩形、多边形、图层与原生文本框的结构化设计图（自动翻转 Top-Left 坐标系到 Illustrator Y 轴）。
- 使用 `inspect_objects` + `capture_preview` 读取对象真实包围盒、字体、颜色与高分辨率截图，形成“结构 + 视觉”闭环自纠。
- 使用 `import_svg_as_editable` 将任意 SVG 导入为原生可编辑矢量路径，使用 `execute_script` / `execute_batch` 补足长尾 ExtendScript 能力。
- 使用 `replay_spec` 或独立 CLI `aiforge-replay`，在交互桌面上以 `3x2` 等空间网格和 6 路虚拟集群光标分波绘制，并由 `ffmpeg` 录制整窗 MP4 演示视频。

## 核心工具（9 个）

| 工具 | 用途 |
| --- | --- |
| `render_spec` | 校验 `DesignSpec` JSON 并编译为严格 ES3 ExtendScript 渲染进 Illustrator，返回对象名注册表 |
| `replay_spec` | 以多光标空间分波模式（集群鼠标）在 Illustrator 中实时绘制，支持透明叠加层与 MP4 录屏 |
| `inspect_objects` | 按名称或批量回读 `PageItem` 的真实 `bounds`、填充/描边颜色、透明度及字体/内容 |
| `import_svg_as_editable` | 将 SVG 字符串或文件导入目标图层、自动定位缩放并拆组为可编辑矢量路径 |
| `execute_script` | 在 Illustrator 中执行任意 ES3 ExtendScript（支持分级超时、前台聚焦与防覆盖护栏） |
| `execute_batch` | 单次桥接调用执行多段脚本，逐段返回结果 |
| `get_session_info` | 获取平台桥接类型、Illustrator 版本、运行状态和当前文档概况 |
| `get_document_structure` | 列出所有图层（可见性、锁定状态、元素数）与画板（坐标、尺寸） |
| `capture_preview` | 将当前活动画板导出为 base64 PNG，供 AI 视觉检查 |

### 常用参数说明

**`capture_preview`**

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `max_width` | `1920` | PNG 最大宽度（像素），超出按比例缩放 |

**`replay_spec`**

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `spec` / `spec_path` | — | 内联 `DesignSpec` 字典/JSON 字符串，或 JSON 文件路径 |
| `grid` | `"3x2"` | 空间分块网格（`COLSxROWS`） |
| `num_cursors` | `cols * rows` | 虚拟集群光标数量 |
| `wave_delay_ms` | `350` | 波次间隔毫秒数 |
| `region` | 自动拟合画板 | 可选 `[x, y, width, height]` 叠加层区域 |
| `enable_overlay` | `True` | 是否显示 Windows 点击穿透透明集群鼠标层 |
| `record_path` | `None` | 可选 MP4 输出路径（需 `ffmpeg`，自动抓取完整 Illustrator 窗口） |
| `overwrite_recording` | `False` | 是否允许覆盖已存在的 MP4 文件 |

## 提示词模板（Prompts）

| 提示词 | 用途 |
| --- | --- |
| `ai-image-analyzer` | 指引 AI 客户端结合视觉能力分析参考图或论文配图，输出可直接交给 `render_spec` / `replay_spec` 执行的 `DesignSpec` JSON 规格书 |

服务启动时会自动扫描 `aiforge/prompts/` 并注册。在 Claude Desktop、Cursor 或 Antigravity 中选中或直接提及 `ai-image-analyzer` 即可加载规则。

## 环境要求

- **操作系统**：Windows（COM `pywin32`）或 macOS（AppleScript）
- **Python**：3.10 – 3.14
- **宿主软件**：已安装 Adobe Illustrator
- **可选录屏依赖**：`ffmpeg`（用于 `replay_spec` / `aiforge-replay --record` 导出 MP4，Windows 可用 `winget install Gyan.FFmpeg` 安装）

## 安装与交付上手

### Windows 一键安装（推荐给接收方）

双击运行仓库根目录的 [`setup.bat`](setup.bat)：
1. 自动检测 `uv` 或 `python`，创建 `.venv` 并以可编辑模式安装 AIForge 依赖；
2. 检查本机是否已有 `ffmpeg`；
3. 直接在终端打印出带绝对路径 `.venv\Scripts\aiforge.exe` 的 `mcp_config.json` 片段，复制粘贴即可，无需手动折腾 `PATH`。

### 手动安装

```powershell
pip install -e .
```

或使用 `uv`：

```powershell
uv venv
uv pip install -e .
```

## MCP 客户端配置

在 Claude Desktop、Cursor 或 Antigravity 的 MCP 配置文件（如 `~/.gemini/config/mcp_config.json`）中添加：

```json
{
  "mcpServers": {
    "aiforge": {
      "command": "D:\\path\\to\\AIForge\\.venv\\Scripts\\aiforge.exe"
    }
  }
}
```

如果 `aiforge` 已加入系统 `PATH`，也可以直接简写为 `"command": "aiforge"`（见 [`claude_desktop_config.example.json`](claude_desktop_config.example.json)）。

> **提示**：如未全局安装，也可使用 `python -m aiforge.server` 并通过 `env.PYTHONPATH` 指向仓库根目录启动。

## 独立集群回放 CLI（`aiforge-replay`）

不经过 MCP 客户端也可直接在交互桌面终端运行集群鼠标绘制与录屏：

```powershell
aiforge-replay output\sci_fpga_architecture_spec.json --grid 3x2 --cursors 6 --delay 350 --record output\sci_replay.mp4 --overwrite
```

常用参数：`--grid`、`--cursors`、`--delay`、`--region`、`--record-region`、`--record`、`--overwrite`、`--no-overlay`。

## 架构

```
AI 客户端（Claude Desktop / Cursor / Antigravity）
  └─> MCP stdio 服务器 (aiforge, 9 Tools + Prompts)
        ├─> 平台桥接层 (WinCOMBridge / MacOSAScriptBridge + ES3 护栏)
        │     └─> Adobe Illustrator (ExtendScript)
        └─> 集群回放引擎 (SpatialChunkPlanner + MultiCursorOverlay + FFmpegRecorder)
              └─> 分波绘制 + 透明多光标层 + 整窗 MP4 录制
```

## 使用示例

对 AI 客户端说：

```text
在 Illustrator 里用 render_spec 画一张科研系统架构图，
调用 inspect_objects 和 capture_preview 检查排版，
再用 replay_spec 以 3x2 集群鼠标模式录制演示视频到 output/demo.mp4。
```

## 本地开发与测试

```powershell
uv venv
uv pip install -e . pytest ruff
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe check_prompts.py
```

## 版本历史

### v0.3.0
- 新增跨平台桥接抽象（Windows COM + macOS AppleScript）、分级超时（`normal` 30s / `heavy` 120s）及防覆盖/防丢弃护栏。
- 新增结构化 `DesignSpec` 引擎与原生 ES3 编译器（`render_spec`、`inspect_objects`、`import_svg_as_editable`），支持 UTF-8 BOM 与 ASCII `\uXXXX` 安全转义以兼容中文及希腊数学符号。
- 新增多光标集群回放与录屏模块（`replay_spec` MCP 工具 + `aiforge-replay` CLI），支持 Per-Monitor DPI 适配、整窗录屏与画板比例拟合，并新增 [`setup.bat`](setup.bat) 一键部署脚本。

### v0.2.0
- 新增 MCP Prompts 动态扫描注册机制与 `ai-image-analyzer` 提示词模板。

### v0.1.0
- 首次发布，暴露 5 个基础工具（`execute_script`、`execute_batch`、`get_session_info`、`get_document_structure`、`capture_preview`）。
