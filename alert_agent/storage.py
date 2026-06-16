from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from .models import Alert, utcnow


class SQLiteAlertStore:
    def __init__(self, path: str) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def upsert_alert(self, alert: Alert, *, dedup_window_seconds: int) -> tuple[dict[str, Any], bool]:
        now = utcnow()
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT * FROM alerts WHERE fingerprint = ? ORDER BY last_seen DESC LIMIT 1",
                (alert.fingerprint,),
            ).fetchone()

            duplicate = False
            if existing:
                last_seen = _parse_datetime(existing["last_seen"])
                duplicate = (
                    existing["status"] == alert.status
                    and (datetime.now(timezone.utc) - last_seen).total_seconds() < dedup_window_seconds
                )

            if existing and (duplicate or alert.status == "resolved" or existing["status"] != "resolved"):
                conn.execute(
                    """
                    UPDATE alerts
                    SET status = ?, severity = ?, title = ?, description = ?, product = ?, region = ?,
                        resource_id = ?, resource_name = ?, metric = ?, ends_at = ?,
                        labels_json = ?, annotations_json = ?, raw_json = ?,
                        last_seen = ?, occurrences = occurrences + 1
                    WHERE id = ?
                    """,
                    (
                        alert.status,
                        alert.severity,
                        alert.title,
                        alert.description,
                        alert.product,
                        alert.region,
                        alert.resource_id,
                        alert.resource_name,
                        alert.metric,
                        alert.ends_at,
                        _json(alert.labels),
                        _json(alert.annotations),
                        _json(alert.raw),
                        now,
                        existing["id"],
                    ),
                )
                row_id = existing["id"]
            else:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO alerts (
                        id, fingerprint, provider, source, status, severity, title, description,
                        product, region, resource_id, resource_name, metric, starts_at, ends_at,
                        labels_json, annotations_json, raw_json, first_seen, last_seen, occurrences
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        alert.id,
                        alert.fingerprint,
                        alert.provider,
                        alert.source,
                        alert.status,
                        alert.severity,
                        alert.title,
                        alert.description,
                        alert.product,
                        alert.region,
                        alert.resource_id,
                        alert.resource_name,
                        alert.metric,
                        alert.starts_at,
                        alert.ends_at,
                        _json(alert.labels),
                        _json(alert.annotations),
                        _json(alert.raw),
                        now,
                        now,
                        1,
                    ),
                )
                row_id = alert.id

            stored = conn.execute("SELECT * FROM alerts WHERE id = ?", (row_id,)).fetchone()
            return _row_to_dict(stored), duplicate

    def list_alerts(self, *, status: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 500))
        with self._connect() as conn:
            if status:
                rows = conn.execute(
                    "SELECT * FROM alerts WHERE status = ? ORDER BY last_seen DESC LIMIT ?",
                    (status, limit),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM alerts ORDER BY last_seen DESC LIMIT ?", (limit,)).fetchall()
        return [_row_to_dict(row) for row in rows]

    def stats(self) -> dict[str, Any]:
        with self._connect() as conn:
            summary = conn.execute(
                """
                SELECT
                    COUNT(*) AS total,
                    SUM(CASE WHEN status = 'firing' THEN 1 ELSE 0 END) AS firing,
                    SUM(CASE WHEN status = 'resolved' THEN 1 ELSE 0 END) AS resolved,
                    SUM(CASE WHEN severity = 'critical' THEN 1 ELSE 0 END) AS critical,
                    SUM(CASE WHEN severity = 'warning' THEN 1 ELSE 0 END) AS warning,
                    SUM(CASE WHEN acknowledged_at IS NOT NULL THEN 1 ELSE 0 END) AS acknowledged,
                    SUM(occurrences) AS occurrences,
                    MAX(last_seen) AS last_seen
                FROM alerts
                """
            ).fetchone()
            hosts = conn.execute(
                """
                SELECT COUNT(*) AS total
                FROM (
                    SELECT COALESCE(NULLIF(resource_id, ''), NULLIF(resource_name, ''), fingerprint) AS host_key
                    FROM alerts
                    GROUP BY host_key
                )
                """
            ).fetchone()
            by_source = conn.execute(
                """
                SELECT source, COUNT(*) AS total
                FROM alerts
                GROUP BY source
                ORDER BY total DESC
                """
            ).fetchall()
            by_product = conn.execute(
                """
                SELECT COALESCE(NULLIF(product, ''), 'unknown') AS product, COUNT(*) AS total
                FROM alerts
                GROUP BY COALESCE(NULLIF(product, ''), 'unknown')
                ORDER BY total DESC
                """
            ).fetchall()
        data = dict(summary) if summary else {}
        return {
            "total_alerts": int(data.get("total") or 0),
            "firing_alerts": int(data.get("firing") or 0),
            "resolved_alerts": int(data.get("resolved") or 0),
            "critical_alerts": int(data.get("critical") or 0),
            "warning_alerts": int(data.get("warning") or 0),
            "acknowledged_alerts": int(data.get("acknowledged") or 0),
            "occurrences": int(data.get("occurrences") or 0),
            "hosts": int(hosts["total"] if hosts else 0),
            "last_seen": data.get("last_seen"),
            "by_source": [dict(row) for row in by_source],
            "by_product": [dict(row) for row in by_product],
        }

    def list_hosts(self, *, limit: int = 200) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 500))
        with self._connect() as conn:
            rows = conn.execute(
                """
                WITH ranked AS (
                    SELECT
                        COALESCE(NULLIF(resource_id, ''), NULLIF(resource_name, ''), fingerprint) AS host_key,
                        resource_id,
                        resource_name,
                        product,
                        region,
                        source,
                        status,
                        severity,
                        title,
                        last_seen,
                        occurrences,
                        ROW_NUMBER() OVER (
                            PARTITION BY COALESCE(NULLIF(resource_id, ''), NULLIF(resource_name, ''), fingerprint)
                            ORDER BY last_seen DESC
                        ) AS row_number
                    FROM alerts
                )
                SELECT
                    host_key,
                    MAX(CASE WHEN row_number = 1 THEN resource_id END) AS resource_id,
                    MAX(CASE WHEN row_number = 1 THEN resource_name END) AS resource_name,
                    MAX(CASE WHEN row_number = 1 THEN product END) AS product,
                    MAX(CASE WHEN row_number = 1 THEN region END) AS region,
                    MAX(CASE WHEN row_number = 1 THEN source END) AS source,
                    MAX(CASE WHEN row_number = 1 THEN title END) AS last_title,
                    MAX(last_seen) AS last_seen,
                    COUNT(*) AS alert_count,
                    SUM(occurrences) AS occurrences,
                    SUM(CASE WHEN status = 'firing' THEN 1 ELSE 0 END) AS active_alerts,
                    SUM(CASE WHEN status = 'firing' AND severity = 'critical' THEN 1 ELSE 0 END) AS critical_alerts,
                    SUM(CASE WHEN status = 'firing' AND severity = 'warning' THEN 1 ELSE 0 END) AS warning_alerts,
                    SUM(CASE WHEN status = 'resolved' THEN 1 ELSE 0 END) AS resolved_alerts
                FROM ranked
                GROUP BY host_key
                ORDER BY active_alerts DESC, critical_alerts DESC, last_seen DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        hosts = []
        for row in rows:
            data = dict(row)
            critical = int(data.get("critical_alerts") or 0)
            active = int(data.get("active_alerts") or 0)
            if critical:
                state = "critical"
            elif active:
                state = "warning"
            else:
                state = "healthy"
            hosts.append(
                {
                    **data,
                    "display_name": data.get("resource_name") or data.get("resource_id") or data["host_key"],
                    "state": state,
                }
            )
        return hosts

    def get_alert(self, alert_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM alerts WHERE id = ?", (alert_id,)).fetchone()
        return _row_to_dict(row) if row else None

    def ack_alert(self, alert_id: str, *, by: str, note: str = "") -> dict[str, Any] | None:
        now = utcnow()
        with self._connect() as conn:
            conn.execute(
                "UPDATE alerts SET acknowledged_by = ?, acknowledged_at = ?, ack_note = ? WHERE id = ?",
                (by, now, note, alert_id),
            )
            row = conn.execute("SELECT * FROM alerts WHERE id = ?", (alert_id,)).fetchone()
        return _row_to_dict(row) if row else None

    def resolve_alert(self, alert_id: str, *, note: str = "") -> dict[str, Any] | None:
        now = utcnow()
        with self._connect() as conn:
            conn.execute(
                "UPDATE alerts SET status = 'resolved', ends_at = ?, resolve_note = ?, last_seen = ? WHERE id = ?",
                (now, note, now, alert_id),
            )
            row = conn.execute("SELECT * FROM alerts WHERE id = ?", (alert_id,)).fetchone()
        return _row_to_dict(row) if row else None

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS alerts (
                    id TEXT PRIMARY KEY,
                    fingerprint TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    source TEXT NOT NULL,
                    status TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    title TEXT NOT NULL,
                    description TEXT,
                    product TEXT,
                    region TEXT,
                    resource_id TEXT,
                    resource_name TEXT,
                    metric TEXT,
                    starts_at TEXT,
                    ends_at TEXT,
                    labels_json TEXT NOT NULL,
                    annotations_json TEXT NOT NULL,
                    raw_json TEXT NOT NULL,
                    first_seen TEXT NOT NULL,
                    last_seen TEXT NOT NULL,
                    occurrences INTEGER NOT NULL DEFAULT 1,
                    acknowledged_by TEXT,
                    acknowledged_at TEXT,
                    ack_note TEXT,
                    resolve_note TEXT
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_alerts_fingerprint ON alerts(fingerprint)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_alerts_status_last_seen ON alerts(status, last_seen)")


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    data["labels"] = json.loads(data.pop("labels_json") or "{}")
    data["annotations"] = json.loads(data.pop("annotations_json") or "{}")
    data["raw"] = json.loads(data.pop("raw_json") or "{}")
    return data


def _parse_datetime(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)
