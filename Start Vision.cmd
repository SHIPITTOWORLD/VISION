@echo off
cd /d "%~dp0"
where uv >nul 2>&1
if errorlevel 1 (
  echo Install uv first with winget install astral-sh.uv, then open this file again.
  pause
  exit /b 1
)
uv run --locked --no-dev vision
if errorlevel 1 pause
