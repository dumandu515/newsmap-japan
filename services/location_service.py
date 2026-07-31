from typing import Any, Dict, Iterable, List

from location.detector import LocationDetector


class LocationService:
    """記事に位置情報を付与するサービス。"""

    def __init__(self, detector: LocationDetector | None = None) -> None:
        self.detector = detector or LocationDetector()

    def enrich_article(self, article: Dict[str, Any]) -> Dict[str, Any]:
        enriched = dict(article)

        result = self.detector.detect_from_article(
            title=article.get("title", ""),
            summary=article.get("summary", ""),
            body=article.get("body", ""),
        )

        if result is None:
            enriched.update(
                {
                    "prefecture": "",
                    "municipality": "",
                    "address": "",
                    "latitude": None,
                    "longitude": None,
                    "location_source": "unknown",
                    "location_confidence": 0.0,
                }
            )
            return enriched

        municipality = result.get("display_municipality") or result.get(
            "municipality", ""
        )
        address_parts = [
            result.get("prefecture", ""),
            municipality,
            result.get("station_name", ""),
        ]

        enriched.update(
            {
                "prefecture": result.get("prefecture", ""),
                "municipality": municipality,
                "address": "".join(part for part in address_parts if part),
                "latitude": result.get("latitude"),
                "longitude": result.get("longitude"),
                "location_source": result.get("location_source", "unknown"),
                "location_confidence": result.get("location_confidence", 0.0),
                "matched_text": result.get("matched_text", ""),
                "detected_from": result.get("detected_from", ""),
            }
        )
        return enriched

    def enrich_articles(
        self, articles: Iterable[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        return [self.enrich_article(article) for article in articles]
