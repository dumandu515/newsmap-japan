"""既存ニュースに位置情報とカテゴリを再付与する補助スクリプト。"""
from database.database import get_connection
from init_db import create_tables
from services.article_service import ArticleService
from services.location_service import LocationService


def main() -> None:
    create_tables()
    article_service = ArticleService()
    location_service = LocationService()

    with get_connection() as connection:
        rows = connection.execute(
            "SELECT id, title, summary, category FROM news"
        ).fetchall()

        updated = 0
        located = 0
        for row in rows:
            article = {
                "title": row["title"],
                "summary": row["summary"],
                "body": "",
            }
            location = location_service.enrich_article(article)
            category = article_service.detect_category(
                f"{row['title']} {row['summary']}"
            )
            connection.execute(
                """
                UPDATE news
                   SET prefecture = ?, municipality = ?, address = ?,
                       latitude = ?, longitude = ?, category = ?,
                       location_source = ?, location_confidence = ?
                 WHERE id = ?
                """,
                (
                    location.get("prefecture", ""),
                    location.get("municipality", ""),
                    location.get("address", ""),
                    location.get("latitude"),
                    location.get("longitude"),
                    category,
                    location.get("location_source", "unknown"),
                    location.get("location_confidence", 0.0),
                    row["id"],
                ),
            )
            updated += 1
            if location.get("latitude") is not None:
                located += 1

    print(f"再判定完了: {updated}件（位置検出: {located}件）")


if __name__ == "__main__":
    main()
