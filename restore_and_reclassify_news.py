from database.database import get_connection
from services.article_service import ArticleService


def main() -> None:
    service = ArticleService()
    with get_connection() as connection:
        rows = connection.execute("SELECT id, title, summary, category, is_visible FROM news").fetchall()
        changed = 0
        restored = 0
        for row in rows:
            new_category = service.detect_category(f"{row['title']} {row['summary']}")
            if new_category != row["category"] or row["is_visible"] != 1:
                connection.execute(
                    "UPDATE news SET category = ?, is_visible = 1 WHERE id = ?",
                    (new_category, row["id"]),
                )
                changed += new_category != row["category"]
                restored += row["is_visible"] != 1
    print(f"カテゴリ再判定: {changed}件")
    print(f"再表示: {restored}件")
    print("完了しました。『その他』は削除せず、画面では初期OFFになります。")


if __name__ == "__main__":
    main()
