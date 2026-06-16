from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any
from urllib.parse import parse_qs

from .models import Alert, first_present, normalize_severity_value, normalize_status_value


class AlertParseError(ValueError):
    pass


def parse_aliyun_request(content_type: str, body: bytes, *, source_hint: str = "auto") -> list[Alert]:
    if not body:
        raise AlertParseError("empty request body")

    content_type_lower = content_type.lower()
    if "application/x-www-form-urlencoded" in content_type_lower or source_hint == "cloudmonitor_threshold":
        form = {key: values[-1] for key, values in parse_qs(body.decode("utf-8", errors="replace")).items()}
        if not form:
            raise AlertParseError("empty form body")
        return [parse_cloudmonitor_threshold(form)]

    try:
        payload = json.loads(body.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise AlertParseError(f"invalid json body: {exc.msg}") from exc

    return parse_json_payload(payload, source_hint=source_hint)


def parse_json_payload(payload: Any, *, source_hint: str = "auto") -> list[Alert]:
    if isinstance(payload, list):
        alerts: list[Alert] = []
        for item in payload:
            alerts.extend(parse_json_payload(item, source_hint=source_hint))
        return alerts
    if not isinstance(payload, dict):
        raise AlertParseError("json body must be an object or array")

    if _looks_like_alertmanager(payload):
        return [_parse_alertmanager_alert(payload, item) for item in payload.get("alerts", [])]

    if source_hint == "cloudmonitor_event" or _looks_like_cloudmonitor_event(payload):
        return [parse_cloudmonitor_event(payload)]

    if source_hint == "sls" or _looks_like_eventbridge(payload) or _looks_like_sls(payload):
        return [parse_sls_alert(payload)]

    if "alertState" in payload and "alertName" in payload:
        return [parse_cloudmonitor_threshold(payload)]

    return [parse_generic_aliyun_alert(payload)]


def parse_cloudmonitor_threshold(data: dict[str, Any]) -> Alert:
    dimensions = parse_dimensions(first_present(data, "dimensions", "Dimensions"))
    metric = str(first_present(data, "metricName", "rawMetricName", "metric", "MetricName") or "")
    status = normalize_status_value(first_present(data, "alertState", "status", "Status") or "ALERT")
    severity = normalize_severity_value(first_present(data, "triggerLevel", "preTriggerLevel", "level") or "unknown")
    resource_id = str(
        first_present(data, "resourceId", "instanceId")
        or dimensions.get("instanceId")
        or dimensions.get("resourceId")
        or ""
    ) or None

    labels = _drop_empty(
        {
            "rule_id": first_present(data, "ruleId", "rule_id"),
            "trans_id": first_present(data, "transId", "trans_id"),
            "group_id": first_present(data, "groupId", "group_id"),
            "user_id": first_present(data, "userId", "user_id"),
            **{f"dimension_{key}": value for key, value in dimensions.items()},
        }
    )
    annotations = _drop_empty(
        {
            "expression": first_present(data, "expression", "Expression"),
            "current_value": first_present(data, "curValue", "currentValue"),
            "unit": data.get("unit"),
            "last_time": first_present(data, "lastTime", "duration"),
            "region_name": data.get("regionName"),
            "product_group_name": data.get("productGroupName"),
        }
    )
    title = str(first_present(data, "alertName", "ruleName", "name") or f"{metric or 'Metric'} threshold alert")
    description = _join_description(
        [
            f"metric={metric}" if metric else "",
            f"expression={annotations.get('expression')}" if annotations.get("expression") else "",
            f"current={annotations.get('current_value')}{annotations.get('unit', '')}"
            if annotations.get("current_value")
            else "",
            f"resource={resource_id or data.get('instanceName') or ''}".rstrip("="),
        ]
    )
    return Alert(
        provider="aliyun",
        source="aliyun.cloudmonitor.threshold",
        status=status,
        severity=severity,
        title=title,
        description=description,
        product=str(first_present(data, "metricProject", "namespace") or "") or None,
        region=str(first_present(data, "regionId", "region") or "") or None,
        resource_id=resource_id,
        resource_name=str(first_present(data, "instanceName", "resourceName") or "") or None,
        metric=metric or None,
        starts_at=parse_time(first_present(data, "timestamp", "time", "startTime")),
        ends_at=parse_time(first_present(data, "endTime")) if status == "resolved" else None,
        labels=labels,
        annotations=annotations,
        raw=dict(data),
    )


def parse_cloudmonitor_event(data: dict[str, Any]) -> Alert:
    content = data.get("content") if isinstance(data.get("content"), dict) else {}
    event_type = str(first_present(data, "eventType", "type") or "")
    status_text = str(first_present(data, "alertState", "alertStatus") or "")
    status = normalize_status_value(status_text) if status_text else "firing"
    if "resolved" in event_type.lower():
        status = "resolved"

    title = str(first_present(data, "ruleName", "name", "eventName") or event_type or "CloudMonitor event")
    labels = _drop_empty(
        {
            "event_id": first_present(data, "id", "traceId"),
            "trace_id": data.get("traceId"),
            "event_type": event_type,
            "group_id": data.get("groupId"),
            "user_id": data.get("userId"),
        }
    )
    annotations = _drop_empty({"content": content, "event_status": data.get("status"), "version": data.get("ver")})
    resource_id = str(first_present(data, "resourceId") or content.get("resourceId") or "") or None
    resource_name = str(first_present(data, "instanceName") or content.get("instanceName") or "") or None
    return Alert(
        provider="aliyun",
        source="aliyun.cloudmonitor.event",
        status=status,
        severity=normalize_severity_value(first_present(data, "level", "severity")),
        title=title,
        description=_join_description([event_type, str(data.get("status") or ""), str(content.get("state") or "")]),
        product=str(first_present(data, "product", "productName") or "") or None,
        region=str(first_present(data, "regionId", "region") or "") or None,
        resource_id=resource_id,
        resource_name=resource_name,
        metric=None,
        starts_at=parse_time(first_present(data, "eventTime", "time")),
        ends_at=None,
        labels=labels,
        annotations=annotations,
        raw=dict(data),
    )


def parse_sls_alert(data: dict[str, Any]) -> Alert:
    if _looks_like_eventbridge(data):
        event_data = data.get("data") if isinstance(data.get("data"), dict) else {}
        event_type = str(data.get("type") or "")
        status = "resolved" if "resolved" in event_type.lower() else "firing"
        base = {**event_data, "_eventbridge": data}
        source = str(data.get("source") or "acs.sls.alert")
        title = str(first_present(event_data, "alert_name", "alertName", "title", "name") or data.get("subject") or "SLS alert")
        starts_at = parse_time(first_present(data, "time", "alert_time", "fire_time"))
    else:
        base = data
        source = "aliyun.sls"
        status = normalize_status_value(first_present(data, "status", "alert_status", "alertStatus", "state") or "firing")
        title = str(first_present(data, "alert_name", "alertName", "title", "name") or "SLS alert")
        starts_at = parse_time(first_present(data, "alert_time", "fire_time", "startsAt", "start_time"))

    labels = _coerce_dict(base.get("labels"))
    annotations = _coerce_dict(base.get("annotations"))
    annotations.update(
        _drop_empty(
            {
                "condition": first_present(base, "condition", "fire_condition"),
                "query_url": first_present(base, "query_url", "queryUrl"),
                "dashboard_url": first_present(base, "dashboard_url", "dashboardUrl"),
                "results": base.get("results"),
            }
        )
    )
    project = first_present(base, "project", "project_name", "Project")
    logstore = first_present(base, "logstore", "logstore_name", "Logstore")
    resource_id = str(first_present(base, "resource_id", "resourceId") or "/".join(str(x) for x in [project, logstore] if x) or "") or None

    return Alert(
        provider="aliyun",
        source=source,
        status=status,
        severity=normalize_severity_value(first_present(base, "severity", "level", "priority")),
        title=title,
        description=str(first_present(base, "message", "desc", "description") or annotations.get("summary") or ""),
        product="sls",
        region=str(first_present(base, "region", "regionId") or "") or None,
        resource_id=resource_id,
        resource_name=str(first_present(base, "resource_name", "resourceName") or "") or None,
        metric=str(first_present(base, "metric", "metricName") or "") or None,
        starts_at=starts_at,
        ends_at=parse_time(first_present(base, "resolve_time", "endsAt", "end_time")) if status == "resolved" else None,
        labels={str(key): value for key, value in labels.items()},
        annotations=annotations,
        raw=dict(data),
    )


def parse_generic_aliyun_alert(data: dict[str, Any]) -> Alert:
    status = normalize_status_value(first_present(data, "status", "alertState", "alertStatus", "state") or "firing")
    labels = _coerce_dict(data.get("labels"))
    annotations = _coerce_dict(data.get("annotations"))
    return Alert(
        provider="aliyun",
        source=str(first_present(data, "source", "provider") or "aliyun.generic"),
        status=status,
        severity=normalize_severity_value(first_present(data, "severity", "level", "priority")),
        title=str(first_present(data, "title", "alertName", "name", "ruleName") or "Aliyun alert"),
        description=str(first_present(data, "description", "message", "desc") or ""),
        product=str(first_present(data, "product", "metricProject", "namespace") or "") or None,
        region=str(first_present(data, "region", "regionId") or "") or None,
        resource_id=str(first_present(data, "resourceId", "resource_id", "instanceId") or "") or None,
        resource_name=str(first_present(data, "resourceName", "instanceName") or "") or None,
        metric=str(first_present(data, "metricName", "metric") or "") or None,
        starts_at=parse_time(first_present(data, "startsAt", "startTime", "time", "timestamp")),
        ends_at=parse_time(first_present(data, "endsAt", "endTime")) if status == "resolved" else None,
        labels={str(key): value for key, value in labels.items()},
        annotations=annotations,
        raw=dict(data),
    )


def _parse_alertmanager_alert(payload: dict[str, Any], item: dict[str, Any]) -> Alert:
    labels = {**_coerce_dict(payload.get("commonLabels")), **_coerce_dict(item.get("labels"))}
    annotations = {**_coerce_dict(payload.get("commonAnnotations")), **_coerce_dict(item.get("annotations"))}
    status = normalize_status_value(item.get("status") or payload.get("status") or "firing")
    return Alert(
        provider="aliyun",
        source="aliyun.prometheus.alertmanager",
        status=status,
        severity=normalize_severity_value(labels.get("severity") or labels.get("level")),
        title=str(labels.get("alertname") or annotations.get("summary") or "Prometheus alert"),
        description=str(annotations.get("description") or annotations.get("message") or ""),
        product="prometheus",
        region=str(labels.get("region") or labels.get("regionId") or "") or None,
        resource_id=str(labels.get("instance") or labels.get("pod") or labels.get("host") or "") or None,
        resource_name=str(labels.get("job") or "") or None,
        metric=str(labels.get("__name__") or labels.get("metric") or "") or None,
        starts_at=parse_time(item.get("startsAt")),
        ends_at=parse_time(item.get("endsAt")) if status == "resolved" else None,
        labels=labels,
        annotations=annotations,
        raw={**payload, "_alert": item},
    )


def parse_dimensions(value: Any) -> dict[str, str]:
    if isinstance(value, dict):
        return {str(key): str(item) for key, item in value.items()}
    text = str(value or "").strip()
    if not text:
        return {}
    if text.startswith("{") and text.endswith("}"):
        inner = text[1:-1].strip()
    else:
        inner = text
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return {str(key): str(item) for key, item in parsed.items()}
    except json.JSONDecodeError:
        pass
    result: dict[str, str] = {}
    for part in re.split(r"\s*,\s*", inner):
        if "=" in part:
            key, item = part.split("=", 1)
            result[key.strip()] = item.strip()
    return result


def parse_time(value: Any) -> str:
    if value in (None, ""):
        return datetime.now(timezone.utc).isoformat(timespec="seconds")
    if isinstance(value, (int, float)) or str(value).isdigit():
        number = int(value)
        if number > 9_999_999_999:
            number = number // 1000
        return datetime.fromtimestamp(number, tz=timezone.utc).isoformat(timespec="seconds")

    text = str(value)
    for fmt in ("%Y%m%dT%H%M%S.%f%z", "%Y%m%dT%H%M%S%z"):
        try:
            return datetime.strptime(text, fmt).astimezone(timezone.utc).isoformat(timespec="seconds")
        except ValueError:
            continue
    return text


def _looks_like_alertmanager(payload: dict[str, Any]) -> bool:
    return isinstance(payload.get("alerts"), list)


def _looks_like_cloudmonitor_event(payload: dict[str, Any]) -> bool:
    return bool({"eventType", "content", "eventTime"} & set(payload)) and bool({"product", "resourceId", "ruleName"} & set(payload))


def _looks_like_eventbridge(payload: dict[str, Any]) -> bool:
    return payload.get("specversion") == "1.0" and "data" in payload and "source" in payload


def _looks_like_sls(payload: dict[str, Any]) -> bool:
    keys = set(payload)
    return bool({"alert_name", "alertName", "project", "logstore", "aliuid"} & keys)


def _coerce_dict(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return dict(value)
    return {}


def _drop_empty(value: dict[str, Any]) -> dict[str, Any]:
    return {str(key): item for key, item in value.items() if item not in (None, "", {}, [])}


def _join_description(parts: list[str]) -> str:
    return "; ".join(part for part in parts if part)
