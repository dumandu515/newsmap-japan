from fetchers.manager import FetchManager
from services.article_service import ArticleService


def main():
    manager = FetchManager()
    service = ArticleService()

    articles = manager.fetch_all()
    normalized_articles = service.normalize(articles)

    print(f"取得件数: {len(normalized_articles)}件")
    print("-" * 60)

    for index, article in enumerate(normalized_articles[:10], start=1):
        print(f"{index}. {article['title']}")
        print(f"   URL: {article['url']}")
        print(f"   公開日時: {article['published']}")
        print(f"   取得元: {article['source']}")
        print("-" * 60)


if __name__ == "__main__":
    main()