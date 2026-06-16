from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any, Callable

from .actions import execute_actions
from .config import receivers_by_name
from .models import ActionResult, Alert, Decision
from .storage import SQLiteAlertStore


class AlertProcessor:
    def __init__(self, store: SQLiteAlertStore, config_provider: Callable[[], dict[str, Any]]) -> None:
        self.store = store
        self.config_provider = config_provider

    def process(self, alerts: list[Alert]) -> list[Decision]:
        return [self.process_one(alert) for alert in alerts]

    def process_one(self, alert: Alert) -> Decision:
        config = self.config_provider()
        dedup_window = int(config.get("dedup_window_seconds") or 300)
        stored, duplicate = self.store.upsert_alert(alert, dedup_window_seconds=dedup_window)

        silenced = _is_silenced(alert, config.get("silences", []))
        matched_rules = _matched_rules(alert, config.get("rules", []))
        actions_config: list[dict[str, Any]] = []
        if not duplicate and not silenced:
            if matched_rules:
                for rule in matched_rules:
                    actions_config.extend(rule.get("actions", []))
            else:
                actions_config.extend(config.get("default_actions", []))

        action_results: list[ActionResult] = execute_actions(
            alert,
            actions_config,
            receivers_by_name(config),
            allow_commands=os.getenv("ALERT_AGENT_ENABLE_COMMANDS", "").lower() == "true",
        )
        return Decision(
            alert_id=str(stored["id"]),
            fingerprint=alert.fingerprint,
            status=alert.status,
            severity=alert.severity,
            duplicate=duplicate,
            silenced=silenced,
            matched_rules=[str(rule.get("name") or "unnamed") for rule in matched_rules],
            actions=action_results,
        )


def _matched_rules(alert: Alert, rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    matched: list[dict[str, Any]] = []
    for rule in rules:
        if isinstance(rule, dict) and _match(alert, rule.get("match", {})):
            matched.append(rule)
    return matched


def _is_silenced(alert: Alert, silences: list[dict[str, Any]]) -> bool:
    for silence in silences:
        if not isinstance(silence, dict):
            continue
        active_until = silence.get("active_until")
        if active_until and _parse_datetime(str(active_until)) < datetime.now(timezone.utc):
            continue
        if _match(alert, silence.get("match", {})):
            return True
    return False


def _match(alert: Alert, criteria: dict[str, Any]) -> bool:
    if not criteria:
        return True

    checks = {
        "provider": alert.provider,
        "source": alert.source,
        "product": alert.product,
        "status": alert.status,
        "severity": alert.severity,
        "region": alert.region,
        "metric": alert.metric,
        "resource_id": alert.resource_id,
    }
    for key, actual in checks.items():
        if key in criteria and not _equals(actual, criteria[key]):
            return False

    for key, actual in {"status_in": alert.status, "severity_in": alert.severity, "source_in": alert.source}.items():
        if key in criteria and not _in(actual, criteria[key]):
            return False

    if "metric_contains" in criteria and not _contains(alert.metric, criteria["metric_contains"]):
        return False
    if "title_contains" in criteria and not _contains(alert.title, criteria["title_contains"]):
        return False
    if "source_contains" in criteria and not _contains(alert.source, criteria["source_contains"]):
        return False

    label_equals = criteria.get("label_equals")
    if isinstance(label_equals, dict):
        for key, expected in label_equals.items():
            if not _equals(alert.labels.get(key), expected):
                return False

    return True


def _equals(actual: Any, expected: Any) -> bool:
    return str(actual or "").lower() == str(expected or "").lower()


def _in(actual: Any, expected_values: Any) -> bool:
    if not isinstance(expected_values, list):
        expected_values = [expected_values]
    return str(actual or "").lower() in {str(item).lower() for item in expected_values}


def _contains(actual: Any, expected: Any) -> bool:
    return str(expected or "").lower() in str(actual or "").lower()


def _parse_datetime(value: str) -> datetime:
    normalized = value.replace("Z", "+00:00")
    parsed = datetime.fromisoformat(normalized)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)
