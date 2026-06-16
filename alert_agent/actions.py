from __future__ import annotations

import json
import logging
import os
import subprocess
import urllib.error
import urllib.request
from typing import Any

from .models import ActionResult, Alert

LOGGER = logging.getLogger(__name__)


def execute_actions(
    alert: Alert,
    actions: list[dict[str, Any]],
    receivers: dict[str, dict[str, Any]],
    *,
    allow_commands: bool = False,
) -> list[ActionResult]:
    results: list[ActionResult] = []
    for index, action in enumerate(actions):
        action_type = str(action.get("type", "notify")).lower()
        name = str(action.get("name") or action.get("receiver") or f"{action_type}-{index + 1}")
        try:
            if action_type == "notify":
                results.append(_notify(alert, action, receivers, name))
            elif action_type == "webhook":
                results.append(_webhook(alert, action, name))
            elif action_type == "tag":
                results.append(ActionResult(name=name, action_type=action_type, status="ok", detail="tags attached"))
            elif action_type == "command":
                results.append(_command(alert, action, name, allow_commands=allow_commands))
            else:
                results.append(ActionResult(name=name, action_type=action_type, status="skipped", detail="unknown action type"))
        except Exception as exc:  # pragma: no cover - defensive boundary
            LOGGER.exception("action failed: %s", action)
            results.append(ActionResult(name=name, action_type=action_type, status="error", detail=str(exc)))
    return results


def _notify(alert: Alert, action: dict[str, Any], receivers: dict[str, dict[str, Any]], name: str) -> ActionResult:
    receiver_name = str(action.get("receiver") or "default-webhook")
    receiver = receivers.get(receiver_name)
    if not receiver:
        return ActionResult(name=name, action_type="notify", status="skipped", detail=f"receiver not found: {receiver_name}")

    receiver_type = str(receiver.get("type", "webhook")).lower()
    if receiver_type == "console":
        LOGGER.warning("alert %s %s %s", alert.severity, alert.status, alert.title)
        return ActionResult(name=name, action_type="notify", status="ok", detail="logged to console")

    if receiver_type != "webhook":
        return ActionResult(name=name, action_type="notify", status="skipped", detail=f"unsupported receiver type: {receiver_type}")

    merged = {**receiver, **{k: v for k, v in action.items() if k not in {"type", "receiver"}}}
    return _webhook(alert, merged, name)


def _webhook(alert: Alert, config: dict[str, Any], name: str) -> ActionResult:
    url = _resolve_url(config)
    if not url:
        return ActionResult(name=name, action_type="webhook", status="skipped", detail="webhook url is empty")

    payload = {
        "alert": alert.to_dict(),
        "summary": f"[{alert.severity.upper()}][{alert.status}] {alert.title}",
    }
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json", **dict(config.get("headers") or {})}
    timeout = float(config.get("timeout_seconds") or 4)
    request = urllib.request.Request(url=url, data=body, headers=headers, method=str(config.get("method") or "POST"))

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return ActionResult(
                name=name,
                action_type="webhook",
                status="ok" if 200 <= response.status < 300 else "error",
                detail=f"http {response.status}",
            )
    except urllib.error.HTTPError as exc:
        return ActionResult(name=name, action_type="webhook", status="error", detail=f"http {exc.code}")
    except urllib.error.URLError as exc:
        return ActionResult(name=name, action_type="webhook", status="error", detail=str(exc.reason))


def _command(alert: Alert, action: dict[str, Any], name: str, *, allow_commands: bool) -> ActionResult:
    if not allow_commands:
        return ActionResult(name=name, action_type="command", status="skipped", detail="commands disabled")

    args = action.get("args")
    if not isinstance(args, list) or not args or not all(isinstance(item, str) for item in args):
        return ActionResult(name=name, action_type="command", status="error", detail="command args must be a string list")

    timeout = int(action.get("timeout_seconds") or 20)
    completed = subprocess.run(
        args,
        input=json.dumps(alert.to_dict(), ensure_ascii=False),
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    detail = (completed.stdout or completed.stderr or "").strip()
    if len(detail) > 500:
        detail = detail[:500] + "..."
    return ActionResult(
        name=name,
        action_type="command",
        status="ok" if completed.returncode == 0 else "error",
        detail=detail or f"exit {completed.returncode}",
    )


def _resolve_url(config: dict[str, Any]) -> str:
    if config.get("url"):
        return str(config["url"])
    env_name = config.get("url_env")
    if env_name:
        return os.getenv(str(env_name), "")
    return ""
