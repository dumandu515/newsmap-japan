from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app import app
from config import APP_HOST, APP_PORT
from init_db import create_tables
from realtime_state import update_state, utc_now_iso

BASE_DIR = Path(__file__).resolve().parent
UPDATE_INTERVAL_MINUTES = max(int(os.getenv("NEWS_UPDATE_INTERVAL_MINUTES", "15")), 5)
UPDATE_TIMEOUT_SECONDS = max(int(os.getenv("NEWS_UPDATE_TIMEOUT_SECONDS", "1200")), 60)
RUN_INITIAL_UPDATE = os.getenv("NEWS_RUN_INITIAL_UPDATE", "1") != "0"

_update_lock = threading.Lock()
_stop_event = threading.Event()


def _next_time_iso() -> str:
    return (datetime.now(timezone.utc) + timedelta(minutes=UPDATE_INTERVAL_MINUTES)).isoformat()


def run_update() -> None:
    if not _update_lock.acquire(blocking=False):
        return

    update_state(
        enabled=True,
        running=True,
        interval_minutes=UPDATE_INTERVAL_MINUTES,
        last_started_at=utc_now_iso(),
        last_error=None,
    )

    try:
        completed = subprocess.run(
            [sys.executable, "update_news.py"],
            cwd=BASE_DIR,
            capture_output=True,
            text=True,
            timeout=UPDATE_TIMEOUT_SECONDS,
            check=False,
        )
        output = (completed.stdout or "").strip()
        error_output = (completed.stderr or "").strip()

        update_state(
            running=False,
            last_completed_at=utc_now_iso(),
            last_result="success" if completed.returncode == 0 else "failed",
            last_error=None if completed.returncode == 0 else (error_output or output or "更新に失敗しました。")[-1000:],
            next_update_at=_next_time_iso(),
        )
        if output:
            print(output)
        if error_output:
            print(error_output, file=sys.stderr)
    except subprocess.TimeoutExpired:
        update_state(
            running=False,
            last_completed_at=utc_now_iso(),
            last_result="timeout",
            last_error=f"更新処理が{UPDATE_TIMEOUT_SECONDS}秒を超えたため終了しました。",
            next_update_at=_next_time_iso(),
        )
    except Exception as error:
        update_state(
            running=False,
            last_completed_at=utc_now_iso(),
            last_result="failed",
            last_error=f"{type(error).__name__}: {error}",
            next_update_at=_next_time_iso(),
        )
    finally:
        _update_lock.release()


def scheduler_loop() -> None:
    update_state(
        enabled=True,
        interval_minutes=UPDATE_INTERVAL_MINUTES,
        next_update_at=utc_now_iso() if RUN_INITIAL_UPDATE else _next_time_iso(),
    )

    if RUN_INITIAL_UPDATE:
        run_update()

    while not _stop_event.wait(UPDATE_INTERVAL_MINUTES * 60):
        run_update()


if __name__ == "__main__":
    create_tables()
    scheduler = threading.Thread(target=scheduler_loop, name="news-updater", daemon=True)
    scheduler.start()

    print(f"NewsMap Japan Ver.3 を起動します: http://127.0.0.1:{APP_PORT}")
    print(f"ニュース自動取得間隔: {UPDATE_INTERVAL_MINUTES}分")
    app.run(host=APP_HOST, port=APP_PORT, debug=False, use_reloader=False, threaded=True)
