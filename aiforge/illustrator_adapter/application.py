"""Adobe Illustrator COM connection management."""

from typing import Any

from loguru import logger

from aiforge.illustrator_adapter.utils import retry_on_illustrator_error


class IllustratorApp:
    """Singleton wrapper around Illustrator.Application."""

    _instance = None
    _app = None

    def __new__(cls):
        """Return one process-wide Illustrator connection."""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self) -> None:
        """Connect lazily on first construction."""
        if self._app is None:
            self._connect()

    def _connect(self) -> None:
        """Connect to Illustrator through Windows COM."""
        try:
            import win32com.client

            logger.info("Connecting to Adobe Illustrator...")
            self._app = win32com.client.Dispatch("Illustrator.Application")
            logger.info("Successfully connected to Adobe Illustrator")
        except Exception as exc:
            self._app = None
            raise ConnectionError(f"Could not connect to Adobe Illustrator: {exc}") from exc

    @property
    def app(self):
        """Return the COM application object."""
        if self._app is None:
            self._connect()
        return self._app

    @retry_on_illustrator_error(max_attempts=3, base_wait=1.0)
    def execute_javascript(self, script: str) -> Any:
        """Execute ExtendScript with Illustrator's DoJavaScript method."""
        if not script or not script.strip():
            raise ValueError("Script cannot be empty")
        return self.app.DoJavaScript(script)

    def has_active_document(self) -> bool:
        """Return whether Illustrator has an open document."""
        try:
            return self.app.Documents.Count > 0
        except Exception:
            return False

    def get_active_document(self):
        """Return the current document or None."""
        return self.app.ActiveDocument if self.has_active_document() else None

    def get_illustrator_version(self) -> str:
        """Return Illustrator's version string."""
        try:
            return str(self.app.Version)
        except Exception:
            return "Unknown"
