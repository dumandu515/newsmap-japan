"""既存記事のカテゴリ再判定と、完全に近い見出しの重複非表示化。DBバックアップ付き。"""
from pathlib import Path
from datetime import datetime
import shutil

from database.database import get_connection
from services.article_service import ArticleService

service = ArticleService()
with get_connection() as connection:
    db_path = Path(connection.execute("PRAGMA database_list").fetchone()[2])
backup = db_path.with_name(f"{db_path.stem}_before_v34_{datetime.now():%Y%m%d_%H%M%S}{db_path.suffix}")
shutil.copy2(db_path, backup)
print(f"バックアップ: {backup}")

updated = hidden = 0
seen = set()
with get_connection() as connection:
    rows = connection.execute("SELECT id, title, summary FROM news WHERE is_visible = 1 ORDER BY id DESC").fetchall()
    for row in rows:
        category = service.detect_category(f"{row['title']} {row['summary'] or ''}")
        connection.execute("UPDATE news SET category = ? WHERE id = ?", (category, row["id"]))
        updated += 1
        key = service.duplicate_key(row["title"])
        if len(key) >= 18 and key in seen:
            connection.execute("UPDATE news SET is_visible = 0 WHERE id = ?", (row["id"],))
            hidden += 1
        elif len(key) >= 18:
            seen.add(key)
    connection.commit()
print(f"カテゴリ再判定: {updated}件")
print(f"重複を非表示: {hidden}件（削除はしていません）")
