# AIForge

AIForge is a Model Context Protocol (MCP) server that lets AI clients automate Adobe Illustrator on Windows. Instead of wrapping every drawing action as a separate tool, AIForge lets the AI generate ExtendScript and sends it to Illustrator through Windows COM.

## Why AIForge?

An AI client cannot control Adobe Illustrator directly. AIForge provides the missing bridge: it receives MCP tool calls, sends generated ExtendScript to Illustrator through Windows COM, and returns execution results to the client.

With AIForge connected, an AI client can create documents, draw and edit vector artwork, manage layers and artboards, add text, inspect document structure, save `.ai` source files, and export rendered images such as PNG previews.

## Tools

| Tool | Description |
| --- | --- |
| `execute_script` | Run arbitrary ExtendScript in Illustrator |
| `execute_batch` | Run multiple snippets in one COM call; each result is reported individually |
| `get_session_info` | Get Illustrator version, connection status, and active document overview |
| `get_document_structure` | List all layers (visibility, lock state, item count) and artboards (bounds, size) |
| `capture_preview` | Export the active artboard as a base64 PNG for visual inspection |

### `capture_preview` parameters

| Parameter | Default | Description |
| --- | --- | --- |
| `max_width` | `1920` | Maximum PNG width in pixels; larger artboards are scaled proportionally |

## Prompts

AIForge provides built-in Prompt templates that guide AI agents to analyze images and reconstruct layouts in Illustrator automatically.

| Prompt | Description |
|------|---------|
| `ai-image-analyzer` | Guides the AI client (using its own Vision capabilities) to analyze a vector graphic or design poster and output a structured Illustrator reconstruction specification (JSON) that can be directly executed via AIForge. |

### Using Prompts
Prompts are registered automatically on startup. In compatible clients (such as Claude Desktop or Cursor in Agent mode):
1. **Claude Desktop**: Select the `ai-image-analyzer` prompt from the Prompts list in the client interface to load the template into the context.
2. **Cursor / coding agents**: Command the agent naturally (e.g. *"Use the ai-image-analyzer prompt to reconstruct this screenshot"*). The agent will dynamically fetch and apply the prompt.

## Requirements

- Windows
- Python 3.10 – 3.14
- Adobe Illustrator installed
- `pywin32` (installed automatically)

## Install

```powershell
pip install -e .
```

Or with `uv`:

```powershell
uv venv
uv pip install -e .
```

## MCP Client Configuration

Add the following to your MCP client config (e.g. Claude Desktop):

```json
{
  "mcpServers": {
    "aiforge": {
      "command": "aiforge"
    }
  }
}
```

A full example is provided in [`claude_desktop_config.example.json`](claude_desktop_config.example.json).

## Architecture

```
AI client
  └─> MCP stdio server (aiforge)
        └─> five core tools & prompt templates
              └─> Illustrator COM adapter (pywin32)
                    └─> Illustrator.Application + ExtendScript
                          └─> Adobe Illustrator
```

## Example

Ask the AI client:

```
Create an Illustrator document with a 1080×1080 artboard,
draw a blue circle, add the title "AIForge", then capture a preview.
```

The AI calls `execute_script` with generated ExtendScript, then calls `capture_preview` to inspect the rendered result visually.

## Development

```powershell
uv venv
uv pip install -e . pytest ruff
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
```

## Version History

### v0.2.0

Added MCP Prompts support. Introduced `ai-image-analyzer` prompt template for automatic design analysis and Illustrator vector reconstruction. Added dynamic auto-registration for custom prompts under `aiforge/prompts/`.

### v0.1.0

Initial release. Exposes 5 core tools (`execute_script`, `execute_batch`, `get_session_info`, `get_document_structure`, `capture_preview`) to control Adobe Illustrator via Windows COM/ExtendScript.


 