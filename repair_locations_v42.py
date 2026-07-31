"""NewsMap Japan Ver.4.2 位置情報修復ツール。

既存DBをバックアップした後、全記事のタイトル・概要から位置を再判定する。
判定不能の記事は座標を空にし、誤ったピンへ混入させない。
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
import shutil
import sqlite3

from location.detector import LocationDetector

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "data" / "newsmap.db"


def main() -> None:
    if not DB_PATH.exists():
        raise FileNotFoundError(f"DBが見つかりません: {DB_PATH}")

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup = DB_PATH.with_name(f"newsmap_before_v42_location_fix_{stamp}.db")
    shutil.copy2(DB_PATH, backup)

    detector = LocationDetector()
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row

    rows = connection.execute(
        "SELECT id, title, summary FROM news ORDER BY id"
    ).fetchall()

    changed = 0
    mapped = 0
    unknown = 0
    try:
        for row in rows:
            result = detector.detect_from_article(
                title=row["title"] or "",
                summary=row["summary"] or "",
            )

            if result is None:
                values = ("", "", "", None, None, "unknown", 0.0, row["id"])
                unknown += 1
            else:
                municipality = (
                    result.get("display_municipality")
                    or result.get("municipality", "")
                )
                address = "".join(
                    part
                    for part in (
                        result.get("prefecture", ""),
                        municipality,
                        result.get("station_name", ""),
                    )
                    if part
                )
                values = (
                    result.get("prefecture", ""),
                    municipality,
                    address,
                    result.get("latitude"),
                    result.get("longitude"),
                    result.get("location_source", "unknown"),
                    float(result.get("location_confidence", 0.0) or 0.0),
                    row["id"],
                )
                mapped += 1

            connection.execute(
                """
                UPDATE news
                   SET prefecture = ?, municipality = ?, address = ?,
                       latitude = ?, longitude = ?, location_source = ?,
                       location_confidence = ?
                 WHERE id = ?
                """,
                values,
            )
            changed += 1

        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()

    print("位置情報の修復が完了しました。")
    print(f"バックアップ: {backup.name}")
    print(f"処理件数: {changed}")
    print(f"位置判定済み: {mapped}")
    print(f"位置不明: {unknown}")


if __name__ == "__main__":
    main()
