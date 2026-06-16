@echo off
setlocal

cd /d "%~dp0.."

if not exist "data" mkdir "data"

set ALERT_AGENT_TOKEN=change-me

".venv\Scripts\python.exe" -m uvicorn alert_agent.main:app --host 0.0.0.0 --port 8080 >> "data\alert-agent.out.log" 2>> "data\alert-agent.err.log"
