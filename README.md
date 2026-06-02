# AIForge

AIForge is a Model Context Protocol (MCP) server for AI-driven Adobe Illustrator
automation on Windows. It exposes a small set of flexible tools and lets the AI
generate ExtendScript for vector editing tasks.

## Features

| Tool | Purpose |
| --- | --- |
| `execute_script` | Run arbitrary Illustrator ExtendScript |
| `execute_batch` | Run multiple snippets in one COM call |
| `get_session_info` | Inspect the Illustrator version and active document |
| `get_document_structure` | Inspect layers and artboards |
| `capture_preview` | Export the active artboard as a base64 PNG |

## Requirements

- Windows
- Python 3.10 to 3.14
- Adobe Illustrator installed

## Install

```powershell
cd D:\AI\MCP\AIForge
pip install -e .
```

## MCP Client Configuration

```json
{
  "mcpServers": {
    "aiforge": {
      "command": "aiforge"
    }
  }
}
```

## Architecture

```text
AI client
  -> MCP stdio server
  -> five core tools
  -> Illustrator COM adapter
  -> Illustrator.Application + ExtendScript
  -> Adobe Illustrator
```

## Example

Ask the AI client:

```text
Create an Illustrator document with a 1080x1080 artboard, draw a blue circle,
add the title "AIForge", then capture a preview.
```

The client can call `execute_script` with generated ExtendScript and use
`capture_preview` to inspect the rendered result.

## Development

```powershell
pip install -e .
pip install pytest ruff
pytest
ruff check .
```

The unit tests do not require Illustrator. A live integration suite can be
added separately for Illustrator-specific COM behavior.
