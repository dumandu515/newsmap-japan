from fetchers.google_news import GoogleNewsFetcher


class FetchManager:

    def fetch_all(self):

        articles = []

        google = GoogleNewsFetcher()

        articles.extend(
            google.fetch()
        )

        return articles