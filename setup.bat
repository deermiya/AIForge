@echo off
setlocal EnableExtensions
cd /d "%~dp0"

echo ============================================================
echo   AIForge Setup (Windows)
echo ============================================================
echo.

where uv >nul 2>nul
if %ERRORLEVEL%==0 (
    echo [1/3] Found uv. Creating/updating .venv and installing AIForge...
    if not exist ".venv\Scripts\python.exe" (
        uv venv
        if errorlevel 1 goto :fail
    )
    uv pip install -e .
    if errorlevel 1 goto :fail
    goto :check_ffmpeg
)

where python >nul 2>nul
if %ERRORLEVEL%==0 (
    echo [1/3] Found python. Creating/updating .venv and installing AIForge...
    if not exist ".venv\Scripts\python.exe" (
        python -m venv .venv
        if errorlevel 1 goto :fail
    )
    ".venv\Scripts\python.exe" -m pip install -e .
    if errorlevel 1 goto :fail
    goto :check_ffmpeg
)

echo [ERROR] Neither uv nor python was found in PATH.
echo Please install Python 3.10 - 3.14 first: https://www.python.org/downloads/
pause
exit /b 1

:check_ffmpeg
echo.
echo [2/3] Checking optional ffmpeg for MP4 screen recording...
where ffmpeg >nul 2>nul
if %ERRORLEVEL%==0 (
    echo   OK: ffmpeg is available in PATH.
) else (
    echo   [NOTE] ffmpeg not found in PATH. Basic Illustrator drawing works without it.
    echo   To enable MP4 screen recording in replay_spec / aiforge-replay, run:
    echo     winget install Gyan.FFmpeg
)

echo.
echo [3/3] Paste the snippet below into your MCP client config
echo       (Claude Desktop / Cursor / Antigravity mcp_config.json):
echo.
".venv\Scripts\python.exe" -c "import json, pathlib; exe = str((pathlib.Path('.venv') / 'Scripts' / 'aiforge.exe').resolve()); print(json.dumps({'mcpServers': {'aiforge': {'command': exe}}}, indent=2, ensure_ascii=False))"
echo.
echo Setup complete. Make sure Adobe Illustrator is installed before connecting.
pause
exit /b 0

:fail
echo.
echo [ERROR] Setup failed. Check Python version (3.10 - 3.14) and network access.
pause
exit /b 1
