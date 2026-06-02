"""Unit tests that do not require Adobe Illustrator."""

import sys
from types import SimpleNamespace


class MockMCP:
    """Minimal FastMCP-compatible test double."""

    def __init__(self):
        self.tools = {}

    def tool(self, name, description):
        """Store registered tool metadata."""
        def decorator(func):
            self.tools[name] = {"func": func, "description": description}
            return func

        return decorator


def test_register_tool():
    """Registry exposes a function with the requested name."""
    from aiforge.registry import register_tool

    mcp = MockMCP()

    def sample_tool():
        """Sample description."""
        return {"success": True}

    assert register_tool(mcp, sample_tool, "sample") == "sample"
    assert mcp.tools["sample"]["func"] is sample_tool


def test_discover_core_tools():
    """Automatic discovery registers the five public tools."""
    from aiforge.registry import discover_and_register_tools

    mcp = MockMCP()
    assert set(discover_and_register_tools(mcp)) == {
        "execute_script",
        "execute_batch",
        "get_session_info",
        "get_document_structure",
        "capture_preview",
    }


def test_js_escape_string():
    """ExtendScript string escaping handles paths and newlines."""
    from aiforge.illustrator_adapter.utils import js_escape_string

    assert js_escape_string('C:\\work\\"draft"\n') == 'C:\\\\work\\\\\\"draft\\"\\n'


def test_extendscript_json_stringify_polyfill():
    """ExtendScript tools can serialize results without a native JSON object."""
    from aiforge.illustrator_adapter.utils import EXTENDSCRIPT_JSON_STRINGIFY

    assert "function _aiforgeStringify" in EXTENDSCRIPT_JSON_STRINGIFY
    assert "JSON.stringify" not in EXTENDSCRIPT_JSON_STRINGIFY


def test_illustrator_app_dispatch(monkeypatch):
    """Adapter dispatches Illustrator.Application and executes scripts."""
    from aiforge.illustrator_adapter.application import IllustratorApp

    fake_app = SimpleNamespace(
        Documents=SimpleNamespace(Count=1),
        ActiveDocument=object(),
        Version="30.0",
        DoJavaScript=lambda script: f"ran:{script}",
    )
    fake_client = SimpleNamespace(Dispatch=lambda program_id: fake_app if program_id == "Illustrator.Application" else None)
    monkeypatch.setitem(sys.modules, "win32com", SimpleNamespace(client=fake_client))
    monkeypatch.setitem(sys.modules, "win32com.client", fake_client)

    IllustratorApp._instance = None
    IllustratorApp._app = None
    illustrator = IllustratorApp()

    assert illustrator.get_illustrator_version() == "30.0"
    assert illustrator.has_active_document() is True
    assert illustrator.get_active_document() is fake_app.ActiveDocument
    assert illustrator.execute_javascript("1 + 1;") == "ran:1 + 1;"

    IllustratorApp._instance = None
    IllustratorApp._app = None


def test_debug_tool_returns_error_dict():
    """Unexpected tool failures become stable MCP responses."""
    from aiforge.decorators import debug_tool

    @debug_tool
    def fails():
        raise ValueError("expected")

    result = fails()
    assert result["success"] is False
    assert result["error"] == "expected"
    assert "detailed_error" in result
