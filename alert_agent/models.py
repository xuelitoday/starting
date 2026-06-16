from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def stable_hash(value: Any, length: int = 20) -> str:
    encoded = json.dumps(value, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()[:length]


@dataclass
class Alert:
    provider: str
    source: str
    status: str
    severity: str
    title: str
    description: str = ""
    product: str | None = None
    region: str | None = None
    resource_id: str | None = None
    resource_name: str | None = None
    metric: str | None = None
    starts_at: str = field(default_factory=utcnow)
    ends_at: str | None = None
    labels: dict[str, Any] = field(default_factory=dict)
    annotations: dict[str, Any] = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict)
    received_at: str = field(default_factory=utcnow)
    fingerprint: str = ""
    id: str = ""

    def __post_init__(self) -> None:
        self.status = normalize_status_value(self.status)
        self.severity = normalize_severity_value(self.severity)
        self.title = self.title or "Untitled alert"
        if not self.fingerprint:
            self.fingerprint = self._fingerprint()
        if not self.id:
            event_id = first_present(
                self.raw,
                "id",
                "traceId",
                "transId",
                "alert_instance_id",
                "alertInstanceId",
                "incident_id",
                "incidentId",
            )
            self.id = stable_hash([self.fingerprint, event_id or self.starts_at or self.received_at], length=16)

    def _fingerprint(self) -> str:
        rule_id = first_present(self.raw, "ruleId", "rule_id", "alert_rule_id", "alertRuleId")
        identity = {
            "provider": self.provider,
            "source": self.source,
            "product": self.product,
            "region": self.region,
            "resource_id": self.resource_id,
            "resource_name": self.resource_name,
            "metric": self.metric,
            "title": self.title,
            "rule_id": rule_id or self.labels.get("rule_id"),
        }
        return stable_hash(identity)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "provider": self.provider,
            "source": self.source,
            "status": self.status,
            "severity": self.severity,
            "title": self.title,
            "description": self.description,
            "product": self.product,
            "region": self.region,
            "resource_id": self.resource_id,
            "resource_name": self.resource_name,
            "metric": self.metric,
            "starts_at": self.starts_at,
            "ends_at": self.ends_at,
            "labels": self.labels,
            "annotations": self.annotations,
            "raw": self.raw,
            "received_at": self.received_at,
            "fingerprint": self.fingerprint,
        }


@dataclass
class ActionResult:
    name: str
    action_type: str
    status: str
    detail: str = ""

    def to_dict(self) -> dict[str, str]:
        return {
            "name": self.name,
            "type": self.action_type,
            "status": self.status,
            "detail": self.detail,
        }


@dataclass
class Decision:
    alert_id: str
    fingerprint: str
    status: str
    severity: str
    duplicate: bool
    silenced: bool
    matched_rules: list[str]
    actions: list[ActionResult]

    def to_dict(self) -> dict[str, Any]:
        return {
            "alert_id": self.alert_id,
            "fingerprint": self.fingerprint,
            "status": self.status,
            "severity": self.severity,
            "duplicate": self.duplicate,
            "silenced": self.silenced,
            "matched_rules": self.matched_rules,
            "actions": [action.to_dict() for action in self.actions],
        }


def normalize_status_value(value: Any) -> str:
    text = str(value or "").strip().lower()
    if text in {"ok", "resolved", "resolve", "recover", "recovered", "recovery", "恢复", "恢复通知"}:
        return "resolved"
    if text in {"alert", "alarm", "firing", "triggered", "problem", "warning", "critical", "报警", "触发告警"}:
        return "firing"
    if text in {"insufficient_data", "nodata", "no_data", "unknown"}:
        return "firing"
    return text or "firing"


def normalize_severity_value(value: Any) -> str:
    text = str(value or "").strip().lower()
    if text in {"critical", "crit", "fatal", "p0", "p1", "sev0", "sev1", "严重"}:
        return "critical"
    if text in {"warn", "warning", "p2", "sev2", "medium", "major", "警告"}:
        return "warning"
    if text in {"info", "notice", "p3", "p4", "low", "minor", "信息"}:
        return "info"
    return text or "unknown"


def first_present(mapping: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        value = mapping.get(key)
        if value not in (None, ""):
            return value
    return None
