import os

from config import DATA_DIR
from database.database import get_connection


def create_tables(silent: bool = False):
    os.makedirs(DATA_DIR, exist_ok=True)

    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS sources (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            source_type TEXT NOT NULL,
            base_url TEXT,
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS news (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_id INTEGER,
            title TEXT NOT NULL,
            summary TEXT NOT NULL DEFAULT '',
            article_url TEXT NOT NULL UNIQUE,
            source_name TEXT NOT NULL DEFAULT '',
            prefecture TEXT NOT NULL DEFAULT '',
            municipality TEXT NOT NULL DEFAULT '',
            address TEXT NOT NULL DEFAULT '',
            latitude REAL,
            longitude REAL,
            category TEXT NOT NULL DEFAULT 'その他',
            published_at TEXT,
            fetched_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            location_source TEXT NOT NULL DEFAULT 'unknown',
            location_confidence REAL NOT NULL DEFAULT 0,
            is_visible INTEGER NOT NULL DEFAULT 1,

            FOREIGN KEY (source_id)
                REFERENCES sources(id)
                ON DELETE SET NULL
        )
        """
    )

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS geocode_cache (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            query TEXT NOT NULL UNIQUE,
            prefecture TEXT NOT NULL DEFAULT '',
            municipality TEXT NOT NULL DEFAULT '',
            address TEXT NOT NULL DEFAULT '',
            latitude REAL,
            longitude REAL,
            status TEXT NOT NULL DEFAULT 'success',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS update_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            started_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            completed_at TEXT,
            status TEXT NOT NULL DEFAULT 'running',
            source_name TEXT NOT NULL DEFAULT '',
            fetched_count INTEGER NOT NULL DEFAULT 0,
            inserted_count INTEGER NOT NULL DEFAULT 0,
            updated_count INTEGER NOT NULL DEFAULT 0,
            skipped_count INTEGER NOT NULL DEFAULT 0,
            failed_count INTEGER NOT NULL DEFAULT 0,
            error_message TEXT NOT NULL DEFAULT ''
        )
        """
    )

    cursor.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_news_prefecture
        ON news(prefecture)
        """
    )

    cursor.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_news_category
        ON news(category)
        """
    )

    cursor.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_news_published_at
        ON news(published_at)
        """
    )

    cursor.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_news_location
        ON news(latitude, longitude)
        """
    )

    cursor.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_news_visible_date
        ON news(is_visible, published_at, fetched_at)
        """
    )

    cursor.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_news_filter_combo
        ON news(is_visible, prefecture, category)
        """
    )

    cursor.execute(
        """
        INSERT OR IGNORE INTO sources (
            name,
            source_type,
            base_url
        )
        VALUES (
            'Google News',
            'rss',
            'https://news.google.com/'
        )
        """
    )

    connection.commit()
    connection.close()

    if not silent:
        print("データベースの初期化が完了しました。")


if __name__ == "__main__":
    create_tables()