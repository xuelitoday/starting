from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

APP_ROOT = Path(__file__).resolve().parent.parent


@dataclass
class DeepSeekConfig:
    api_key: str = ""
    base_url: str = "https://api.deepseek.com"
    model: str = "deepseek-v4-flash"
    timeout_seconds: int = 45
    thinking: str = ""


class DeepSeekError(RuntimeError):
    pass


def load_deepseek_config() -> DeepSeekConfig:
    env = _read_env_file(APP_ROOT / ".env")
    return DeepSeekConfig(
        api_key=os.getenv("DEEPSEEK_API_KEY") or env.get("DEEPSEEK_API_KEY", ""),
        base_url=os.getenv("DEEPSEEK_BASE_URL") or env.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
        model=os.getenv("DEEPSEEK_MODEL") or env.get("DEEPSEEK_MODEL", "deepseek-v4-flash"),
        timeout_seconds=int(os.getenv("DEEPSEEK_TIMEOUT_SECONDS") or env.get("DEEPSEEK_TIMEOUT_SECONDS", "45")),
        thinking=os.getenv("DEEPSEEK_THINKING") or env.get("DEEPSEEK_THINKING", ""),
    )


def save_deepseek_config(config: DeepSeekConfig) -> None:
    path = APP_ROOT / ".env"
    values = _read_env_file(path)
    values.update(
        {
            "DEEPSEEK_API_KEY": config.api_key,
            "DEEPSEEK_BASE_URL": config.base_url,
            "DEEPSEEK_MODEL": config.model,
            "DEEPSEEK_TIMEOUT_SECONDS": str(config.timeout_seconds),
        }
    )
    if config.thinking:
        values["DEEPSEEK_THINKING"] = config.thinking
    _write_env_file(path, values)


def chat_completion(messages: list[dict[str, str]], config: DeepSeekConfig | None = None) -> dict[str, Any]:
    config = config or load_deepseek_config()
    if not config.api_key:
        raise DeepSeekError("DeepSeek API Key 未配置")

    payload: dict[str, Any] = {
        "model": config.model,
        "messages": messages,
        "temperature": 0.2,
        "max_tokens": 1800,
    }
    if config.thinking in {"enabled", "disabled"}:
        payload["thinking"] = {"type": config.thinking}

    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        _chat_endpoint(config.base_url),
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {config.api_key}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=config.timeout_seconds) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise DeepSeekError(f"DeepSeek HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise DeepSeekError(f"DeepSeek 连接失败: {exc.reason}") from exc
    except TimeoutError as exc:
        raise DeepSeekError("DeepSeek 请求超时") from exc


def extract_text(response: dict[str, Any]) -> str:
    choices = response.get("choices")
    if not choices:
        raise DeepSeekError("DeepSeek 响应中没有 choices")
    message = choices[0].get("message") or {}
    content = message.get("content")
    if not content:
        raise DeepSeekError("DeepSeek 响应中没有文本内容")
    return str(content)


def analyze_alert_messages(alert: dict[str, Any], host: dict[str, Any] | None = None) -> list[dict[str, str]]:
    context = {
        "alert": _compact_alert(alert),
        "host": host or {},
    }
    return [
        {
            "role": "system",
            "content": (
                "你是资深 SRE 告警值班助手。基于用户提供的告警 JSON 做研判，"
                "不要编造未提供的监控数据。回答使用中文，结构固定为："
                "1. 影响判断 2. 可能原因 3. 排查步骤 4. 处理建议 5. 自动化建议 6. 升级条件。"
            ),
        },
        {
            "role": "user",
            "content": "请分析这条阿里云告警，并给出值班处理建议：\n" + json.dumps(context, ensure_ascii=False, indent=2),
        },
    ]


def ingestion_advice_messages(integrations: dict[str, Any], question: str = "") -> list[dict[str, str]]:
    return [
        {
            "role": "system",
            "content": (
                "你是云监控告警接入顾问。根据本地 Agent 已暴露的 Webhook、规则和接收器，"
                "给出清晰的阿里云接入步骤、字段映射建议和验证方法。不要要求用户泄露账号密码或 AccessKey。"
            ),
        },
        {
            "role": "user",
            "content": (
                "当前 Agent 接入信息：\n"
                + json.dumps(integrations, ensure_ascii=False, indent=2)
                + "\n\n用户问题："
                + (question or "请生成云监控和 SLS 的接入方案。")
            ),
        },
    ]


def general_chat_messages(user_text: str, selected_alert: dict[str, Any] | None = None) -> list[dict[str, str]]:
    context = ""
    if selected_alert:
        context = "\n\n当前选中告警：\n" + json.dumps(_compact_alert(selected_alert), ensure_ascii=False, indent=2)
    return [
        {
            "role": "system",
            "content": (
                "你是告警处理 Agent 的桌面助手，只回答和阿里云告警接入、分析、排障、规则设计相关的问题。"
                "涉及高风险操作时先说明风险和验证步骤。"
            ),
        },
        {"role": "user", "content": user_text + context},
    ]


def _chat_endpoint(base_url: str) -> str:
    normalized = base_url.rstrip("/")
    if normalized.endswith("/chat/completions"):
        return normalized
    return normalized + "/chat/completions"


def _compact_alert(alert: dict[str, Any]) -> dict[str, Any]:
    keys = [
        "id",
        "source",
        "status",
        "severity",
        "title",
        "description",
        "product",
        "region",
        "resource_id",
        "resource_name",
        "metric",
        "starts_at",
        "last_seen",
        "occurrences",
        "labels",
        "annotations",
    ]
    return {key: alert.get(key) for key in keys if key in alert}


def _read_env_file(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def _write_env_file(path: Path, values: dict[str, str]) -> None:
    existing_lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    remaining = dict(values)
    output: list[str] = []
    for line in existing_lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            output.append(line)
            continue
        key = stripped.split("=", 1)[0].strip()
        if key in remaining:
            output.append(f"{key}={remaining.pop(key)}")
        else:
            output.append(line)
    for key, value in remaining.items():
        output.append(f"{key}={value}")
    path.write_text("\n".join(output) + "\n", encoding="utf-8")
