import sys
import traceback

from database.news_repository import NewsRepository
from fetchers.manager import FetchManager
from init_db import create_tables
from services.article_service import ArticleService
from services.location_service import LocationService


NEWS_RETENTION_DAYS = 7


def main() -> int:
    source_name = "Google News"
    repository = NewsRepository()
    log_id = 0
    fetched_count = 0

    try:
        create_tables()
        log_id = repository.start_update_log(source_name)
        print("ニュース更新を開始します。")
        fetched_articles = FetchManager().fetch_all()
        fetched_count = len(fetched_articles)
        print(f"取得件数: {fetched_count}件")

        normalized_articles = ArticleService().normalize(fetched_articles)
        print(f"整形後件数: {len(normalized_articles)}件")
        enriched_articles = LocationService().enrich_articles(normalized_articles)
        located_count = sum(
            1 for article in enriched_articles if article.get("latitude") is not None
        )
        print(f"位置検出件数: {located_count}件")

        result = repository.save_articles(enriched_articles)
        deleted_count = repository.delete_old_articles(NEWS_RETENTION_DAYS)

        repository.finish_update_log(
            log_id,
            status="success",
            fetched_count=fetched_count,
            inserted_count=result["inserted_count"],
            skipped_count=result["skipped_count"],
            failed_count=result["failed_count"],
        )
        print("-" * 50)
        print(f"新規保存件数: {result['inserted_count']}件")
        print(f"重複スキップ件数: {result['skipped_count']}件")
        print(f"保存失敗件数: {result['failed_count']}件")
        print(
            f"{NEWS_RETENTION_DAYS}日より古いニュースの削除件数: "
            f"{deleted_count}件"
        )
        print("ニュース更新が完了しました。")
        return 0
    except Exception as error:
        if log_id:
            repository.finish_update_log(
                log_id,
                status="failed",
                fetched_count=fetched_count,
                failed_count=1,
                error_message=f"{type(error).__name__}: {error}",
            )

        print("ニュース更新中にエラーが発生しました。", file=sys.stderr)
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
