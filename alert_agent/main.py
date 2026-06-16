from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import ConfigReloader
from .parsers import AlertParseError, parse_aliyun_request
from .processor import AlertProcessor
from .storage import SQLiteAlertStore
from .stock_agent import (
    StockAgentError,
    analyze_stock_agent_request,
    list_stock_decisions,
    review_stock_decision,
    stock_agent_status,
    stock_decision_scorecard,
)

APP_ROOT = Path(__file__).resolve().parent.parent

try:
    from dotenv import load_dotenv

    load_dotenv(APP_ROOT / ".env")
except Exception:
    pass


def _project_path(value: str, default: str) -> str:
    raw = value or default
    path = Path(raw)
    if path.is_absolute():
        return str(path)
    return str(APP_ROOT / path)


store = SQLiteAlertStore(_project_path(os.getenv("ALERT_AGENT_DB", ""), "data/alerts.db"))
config = ConfigReloader(_project_path(os.getenv("ALERT_AGENT_RULES", ""), "config/rules.json"))
processor = AlertProcessor(store, config.get)

app = FastAPI(title="Aliyun Alert Agent", version="0.1.0")
UI_ROOT = APP_ROOT / "ui"
if UI_ROOT.exists():
    app.mount("/assets", StaticFiles(directory=str(UI_ROOT)), name="assets")


@app.get("/")
def dashboard() -> FileResponse:
    index = UI_ROOT / "index.html"
    if not index.exists():
        raise HTTPException(status_code=404, detail="dashboard not found")
    return FileResponse(index)


@app.get("/stock-agent")
def stock_agent_dashboard() -> FileResponse:
    index = UI_ROOT / "stock-agent.html"
    if not index.exists():
        raise HTTPException(status_code=404, detail="stock agent dashboard not found")
    return FileResponse(index)


@app.get("/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "service": "aliyun-alert-agent"}


@app.get("/api/stock-agent/status")
def api_stock_agent_status() -> dict[str, Any]:
    return stock_agent_status()


@app.post("/api/stock-agent/analyze")
async def api_stock_agent_analyze(request: Request) -> dict[str, Any]:
    payload = await _optional_json(request)
    try:
        return analyze_stock_agent_request(payload)
    except StockAgentError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/api/stock-agent/decisions")
def api_stock_decisions(code: str | None = None, limit: int = 50) -> dict[str, Any]:
    return list_stock_decisions(code=code, limit=limit)


@app.get("/api/stock-agent/scorecard")
def api_stock_scorecard() -> dict[str, Any]:
    return stock_decision_scorecard()


@app.post("/api/stock-agent/decisions/{decision_id}/review")
async def api_review_decision(decision_id: str, request: Request) -> dict[str, Any]:
    payload = await _optional_json(request)
    outcome = str(payload.get("outcome") or "").strip()
    if outcome not in ("correct", "wrong", "partial"):
        raise HTTPException(status_code=400, detail="outcome must be correct / wrong / partial")
    try:
        return review_stock_decision(decision_id, outcome=outcome, note=str(payload.get("note") or ""))
    except StockAgentError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/webhooks/aliyun")
async def aliyun_webhook(request: Request) -> JSONResponse:
    return await _handle_aliyun_webhook(request, "auto")


@app.post("/webhooks/aliyun/cloudmonitor/threshold")
async def cloudmonitor_threshold(request: Request) -> JSONResponse:
    return await _handle_aliyun_webhook(request, "cloudmonitor_threshold")


@app.post("/webhooks/aliyun/cloudmonitor/event")
async def cloudmonitor_event(request: Request) -> JSONResponse:
    return await _handle_aliyun_webhook(request, "cloudmonitor_event")


@app.post("/webhooks/aliyun/sls")
async def sls(request: Request) -> JSONResponse:
    return await _handle_aliyun_webhook(request, "sls")


@app.get("/alerts")
def list_alerts(status: str | None = None, limit: int = 50) -> dict[str, Any]:
    return {"items": store.list_alerts(status=status, limit=limit)}


@app.get("/api/alerts")
def api_list_alerts(status: str | None = None, limit: int = 100) -> dict[str, Any]:
    return {"items": store.list_alerts(status=status, limit=limit)}


@app.get("/api/stats")
def api_stats() -> dict[str, Any]:
    return store.stats()


@app.get("/api/hosts")
def api_hosts(limit: int = 200) -> dict[str, Any]:
    return {"items": store.list_hosts(limit=limit)}


@app.get("/api/integrations")
def api_integrations(request: Request) -> dict[str, Any]:
    current_config = config.get()
    token_required = bool(os.getenv("ALERT_AGENT_TOKEN", ""))
    base_url = str(request.base_url).rstrip("/")
    receivers = []
    for receiver in current_config.get("receivers", []):
        if not isinstance(receiver, dict):
            continue
        url = receiver.get("url") or os.getenv(str(receiver.get("url_env") or ""), "")
        receivers.append(
            {
                "name": receiver.get("name"),
                "type": receiver.get("type", "webhook"),
                "configured": bool(url) or receiver.get("type") == "console",
                "url_env": receiver.get("url_env"),
            }
        )

    paths = [
        {
            "name": "统一入口",
            "path": "/webhooks/aliyun",
            "accepts": ["云监控阈值", "云监控系统事件", "SLS", "Alertmanager"],
        },
        {
            "name": "云监控阈值",
            "path": "/webhooks/aliyun/cloudmonitor/threshold",
            "accepts": ["application/x-www-form-urlencoded"],
        },
        {
            "name": "云监控事件",
            "path": "/webhooks/aliyun/cloudmonitor/event",
            "accepts": ["application/json"],
        },
        {
            "name": "日志服务 SLS",
            "path": "/webhooks/aliyun/sls",
            "accepts": ["application/json", "EventBridge"],
        },
    ]
    return {
        "base_url": base_url,
        "token_required": token_required,
        "paths": [{**item, "url": f"{base_url}{item['path']}"} for item in paths],
        "receivers": receivers,
        "rules": [rule.get("name", "unnamed") for rule in current_config.get("rules", []) if isinstance(rule, dict)],
        "silences": [
            silence.get("name", "unnamed") for silence in current_config.get("silences", []) if isinstance(silence, dict)
        ],
    }


@app.get("/alerts/{alert_id}")
def get_alert(alert_id: str) -> dict[str, Any]:
    alert = store.get_alert(alert_id)
    if not alert:
        raise HTTPException(status_code=404, detail="alert not found")
    return alert


@app.get("/api/alerts/{alert_id}")
def api_get_alert(alert_id: str) -> dict[str, Any]:
    return get_alert(alert_id)


@app.post("/alerts/{alert_id}/ack")
async def ack_alert(alert_id: str, request: Request) -> dict[str, Any]:
    payload = await _optional_json(request)
    updated = store.ack_alert(alert_id, by=str(payload.get("by") or "api"), note=str(payload.get("note") or ""))
    if not updated:
        raise HTTPException(status_code=404, detail="alert not found")
    return updated


@app.post("/api/alerts/{alert_id}/ack")
async def api_ack_alert(alert_id: str, request: Request) -> dict[str, Any]:
    return await ack_alert(alert_id, request)


@app.post("/alerts/{alert_id}/resolve")
async def resolve_alert(alert_id: str, request: Request) -> dict[str, Any]:
    payload = await _optional_json(request)
    updated = store.resolve_alert(alert_id, note=str(payload.get("note") or "manual resolve"))
    if not updated:
        raise HTTPException(status_code=404, detail="alert not found")
    return updated


@app.post("/api/alerts/{alert_id}/resolve")
async def api_resolve_alert(alert_id: str, request: Request) -> dict[str, Any]:
    return await resolve_alert(alert_id, request)


async def _handle_aliyun_webhook(request: Request, source_hint: str) -> JSONResponse:
    _authorize(request)
    body = await request.body()
    content_type = request.headers.get("content-type", "")
    try:
        alerts = parse_aliyun_request(content_type, body, source_hint=source_hint)
    except AlertParseError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    decisions = processor.process(alerts)
    return JSONResponse(
        status_code=200,
        content={
            "accepted": len(alerts),
            "decisions": [decision.to_dict() for decision in decisions],
        },
    )


def _authorize(request: Request) -> None:
    expected = os.getenv("ALERT_AGENT_TOKEN", "")
    if not expected:
        return

    provided = (
        request.headers.get("x-alert-agent-token")
        or request.query_params.get("token")
        or request.headers.get("authorization", "").removeprefix("Bearer ").strip()
    )
    if provided != expected:
        raise HTTPException(status_code=401, detail="invalid alert agent token")


async def _optional_json(request: Request) -> dict[str, Any]:
    body = await request.body()
    if not body:
        return {}
    try:
        payload = await request.json()
    except Exception:
        return {}
    return payload if isinstance(payload, dict) else {}
