from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


DEFAULT_CONFIG: dict[str, Any] = {
    "dedup_window_seconds": 300,
    "receivers": [{"name": "console", "type": "console"}],
    "default_actions": [{"type": "notify", "receiver": "console"}],
    "silences": [],
    "rules": [],
}


class ConfigReloader:
    def __init__(self, path: str | os.PathLike[str]) -> None:
        self.path = Path(path)
        self._mtime: float | None = None
        self._config: dict[str, Any] = DEFAULT_CONFIG.copy()

    def get(self) -> dict[str, Any]:
        if not self.path.exists():
            self._config = DEFAULT_CONFIG.copy()
            return self._config

        mtime = self.path.stat().st_mtime
        if self._mtime != mtime:
            self._config = load_config(self.path)
            self._mtime = mtime
        return self._config


def load_config(path: str | os.PathLike[str]) -> dict[str, Any]:
    with Path(path).open("r", encoding="utf-8") as handle:
        loaded = json.load(handle)
    if not isinstance(loaded, dict):
        raise ValueError("rules config must be a JSON object")

    merged = {**DEFAULT_CONFIG, **loaded}
    merged["receivers"] = [_expand_env(receiver) for receiver in merged.get("receivers", [])]
    merged["rules"] = [_expand_env(rule) for rule in merged.get("rules", [])]
    merged["default_actions"] = [_expand_env(action) for action in merged.get("default_actions", [])]
    merged["silences"] = [_expand_env(silence) for silence in merged.get("silences", [])]
    return merged


def receivers_by_name(config: dict[str, Any]) -> dict[str, dict[str, Any]]:
    receivers: dict[str, dict[str, Any]] = {}
    for receiver in config.get("receivers", []):
        if isinstance(receiver, dict) and receiver.get("name"):
            receivers[str(receiver["name"])] = receiver
    return receivers


def _expand_env(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _expand_env(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_expand_env(item) for item in value]
    if not isinstance(value, str):
        return value
    if not (value.startswith("${") and value.endswith("}")):
        return value

    body = value[2:-1]
    if ":" in body:
        name, default = body.split(":", 1)
    else:
        name, default = body, ""
    return os.getenv(name, default)
