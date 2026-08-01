import sqlite3
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, Optional

from database.database import get_connection
from services.article_service import ArticleService


class NewsRepository:
    """ニュース・取得元・更新ログに関するDB操作をまとめる。"""

    def get_source_id(self, source_name: str) -> Optional[int]:
        with get_connection() as connection:
            row = connection.execute(
                "SELECT id FROM sources WHERE name = ? AND is_active = 1",
                (source_name,),
            ).fetchone()
        return int(row["id"]) if row else None

    def start_update_log(self, source_name: str) -> int:
        with get_connection() as connection:
            cursor = connection.execute(
                """
                INSERT INTO update_logs (source_name, status)
                VALUES (?, 'running')
                """,
                (source_name,),
            )
            return int(cursor.lastrowid)

    def finish_update_log(
        self,
        log_id: int,
        *,
        status: str,
        fetched_count: int = 0,
        inserted_count: int = 0,
        updated_count: int = 0,
        skipped_count: int = 0,
        failed_count: int = 0,
        error_message: str = "",
    ) -> None:
        completed_at = datetime.now(timezone.utc).isoformat()
        with get_connection() as connection:
            connection.execute(
                """
                UPDATE update_logs
                   SET completed_at = ?,
                       status = ?,
                       fetched_count = ?,
                       inserted_count = ?,
                       updated_count = ?,
                       skipped_count = ?,
                       failed_count = ?,
                       error_message = ?
                 WHERE id = ?
                """,
                (
                    completed_at,
                    status,
                    fetched_count,
                    inserted_count,
                    updated_count,
                    skipped_count,
                    failed_count,
                    error_message[:2000],
                    log_id,
                ),
            )

    def save_articles(self, articles: Iterable[Dict[str, Any]]) -> Dict[str, int]:
        inserted_count = 0
        skipped_count = 0
        failed_count = 0
        connection = get_connection()
        try:
            # 直近14日分を一度だけ読み込み、記事ごとのDB全件検索を避ける。
            recent_rows = connection.execute(
                """SELECT title FROM news
                   WHERE is_visible = 1
                     AND datetime(fetched_at) >= datetime('now', '-14 days')
                   ORDER BY id DESC LIMIT 5000"""
            ).fetchall()
            existing_title_keys = {
                ArticleService.duplicate_key(row["title"])
                for row in recent_rows
                if len(ArticleService.duplicate_key(row["title"])) >= 18
            }
            for article in articles:
                source_name = article.get("source", "Google News")
                source_id = self._get_source_id_with_connection(
                    connection, source_name
                )
                try:
                    # URLが異なる転載記事でも、見出しが実質同一なら重複保存しない。
                    title = str(article.get("title", ""))
                    duplicate_key = ArticleService.duplicate_key(title)
                    if len(duplicate_key) >= 18 and duplicate_key in existing_title_keys:
                        skipped_count += 1
                        continue
                    connection.execute(
                        """
                        INSERT INTO news (
                            source_id,
                            title,
                            summary,
                            article_url,
                            source_name,
                            prefecture,
                            municipality,
                            address,
                            latitude,
                            longitude,
                            category,
                            published_at,
                            location_source,
                            location_confidence,
                            is_visible
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
                        """,
                        (
                            source_id,
                            article.get("title", ""),
                            article.get("summary", ""),
                            article.get("url", ""),
                            source_name,
                            article.get("prefecture", ""),
                            article.get("municipality", ""),
                            article.get("address", ""),
                            article.get("latitude"),
                            article.get("longitude"),
                            article.get("category", "その他"),
                            article.get("published", ""),
                            article.get("location_source", "unknown"),
                            float(article.get("location_confidence", 0) or 0),
                        ),
                    )
                    inserted_count += 1
                    if len(duplicate_key) >= 18:
                        existing_title_keys.add(duplicate_key)
                except sqlite3.IntegrityError as error:
                    if "UNIQUE constraint failed" in str(error):
                        skipped_count += 1
                    else:
                        failed_count += 1
                except (KeyError, TypeError, ValueError):
                    failed_count += 1
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

        return {
            "inserted_count": inserted_count,
            "skipped_count": skipped_count,
            "failed_count": failed_count,
        }

    def delete_old_articles(self, retention_days: int = 7) -> int:
        """保存期間を超えたニュースを公開日時基準で物理削除する。"""
        if retention_days < 1:
            raise ValueError("retention_days must be at least 1")

        date_modifier = f"-{retention_days} days"

        with get_connection() as connection:
            cursor = connection.execute(
                """
                DELETE FROM news
                WHERE (
                    datetime(published_at) IS NOT NULL
                    AND datetime(published_at) < datetime('now', ?)
                )
                OR (
                    datetime(published_at) IS NULL
                    AND datetime(fetched_at) < datetime('now', ?)
                )
                """,
                (date_modifier, date_modifier),
            )
            return max(cursor.rowcount, 0)

    @staticmethod
    def _get_source_id_with_connection(
        connection: sqlite3.Connection,
        source_name: str,
    ) -> Optional[int]:
        row = connection.execute(
            "SELECT id FROM sources WHERE name = ? AND is_active = 1",
            (source_name,),
        ).fetchone()

        if row:
            return int(row["id"])
        cursor = connection.execute(
            """
            INSERT OR IGNORE INTO sources (name, source_type, base_url)
            VALUES (?, 'rss', '')
            """,
            (source_name,),
        )

        if cursor.lastrowid:
            return int(cursor.lastrowid)

        row = connection.execute(
            "SELECT id FROM sources WHERE name = ?",
            (source_name,),
        ).fetchone()
        return int(row["id"]) if row else None
