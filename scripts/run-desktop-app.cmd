@echo off
setlocal

cd /d "%~dp0.."

if not exist ".venv\Scripts\pythonw.exe" (
  echo Missing .venv. Please run: .venv\Scripts\python.exe -m pip install -r requirements.txt
  pause
  exit /b 1
)

start "Alert Agent Desktop" ".venv\Scripts\pythonw.exe" -m alert_agent.desktop
