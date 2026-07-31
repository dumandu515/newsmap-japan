from __future__ import annotations

from datetime import datetime, timezone
from threading import Lock
from typing import Any, Dict

_lock = Lock()
_state: Dict[str, Any] = {
    "enabled": False,
    "running": False,
    "interval_minutes": 15,
    "last_started_at": None,
    "last_completed_at": None,
    "last_result": None,
    "last_error": None,
    "next_update_at": None,
}


def update_state(**values: Any) -> None:
    with _lock:
        _state.update(values)


def get_state() -> Dict[str, Any]:
    with _lock:
        return dict(_state)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()
