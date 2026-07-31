import re
from typing import Any, Dict, List, Optional

from location.city_data import (
    get_all_municipalities,
    get_prefecture_names,
)
from location.station_data import get_all_stations


class LocationDetector:
    """
    ニュースタイトルや本文から場所を推定するクラス。

    判定優先順位:
    1. 駅名
    2. 市区町村・行政区
    3. 都道府県
    """

    STATION_CONFIDENCE = 0.98
    MUNICIPALITY_CONFIDENCE = 0.95
    PREFECTURE_CONFIDENCE = 0.60

    def __init__(self) -> None:
        self.municipalities = get_all_municipalities()
        self.stations = get_all_stations()
        self.prefecture_names = get_prefecture_names()

        self.station_candidates = self._build_station_candidates()
        self.municipality_candidates = self._build_municipality_candidates()
        self.prefecture_coordinates = self._build_prefecture_coordinates()

    @staticmethod
    def normalize_text(text: Any) -> str:
        if text is None:
            return ""

        normalized = str(text)
        normalized = normalized.replace("\u3000", " ")
        normalized = re.sub(r"\s+", " ", normalized)
        return normalized.strip()

    @staticmethod
    def _safe_text(value: Any) -> str:
        if value is None:
            return ""
        return str(value).strip()

    def _build_station_candidates(self) -> List[Dict[str, Any]]:
        candidates: List[Dict[str, Any]] = []
        seen = set()

        for station in self.stations:
            station_name = self._safe_text(station.get("station_name"))
            prefecture = self._safe_text(station.get("prefecture"))
            municipality = self._safe_text(station.get("municipality"))
            ward = self._safe_text(station.get("ward"))
            operator = self._safe_text(station.get("operator"))
            line_name = self._safe_text(station.get("line_name"))

            # 駅名は必ず「駅」付きの表記だけを照合する。
            # 裸の駅名（例: 「福岡」「朝日」）を許可すると、
            # 「福岡県」「朝日新聞」などを別地域の駅として誤判定するため。
            raw_search_names = station.get("search_names", [])
            if not isinstance(raw_search_names, list):
                raw_search_names = []

            search_names = []
            for raw_name in raw_search_names:
                raw_name = self._safe_text(raw_name)
                if not raw_name:
                    continue
                if raw_name.endswith("駅"):
                    search_names.append(raw_name)

            if station_name:
                station_name_with_suffix = (
                    station_name
                    if station_name.endswith("駅")
                    else f"{station_name}駅"
                )
                search_names.append(station_name_with_suffix)

            for search_name in search_names:
                search_name = self._safe_text(search_name)

                if not search_name:
                    continue

                key = (
                    search_name,
                    station_name,
                    prefecture,
                    municipality,
                    ward,
                    operator,
                    line_name,
                    station.get("latitude"),
                    station.get("longitude"),
                )

                if key in seen:
                    continue

                seen.add(key)

                candidates.append(
                    {
                        "search_name": search_name,
                        "station_name": station_name,
                        "prefecture": prefecture,
                        "municipality": municipality,
                        "ward": ward,
                        "operator": operator,
                        "line_name": line_name,
                        "latitude": station.get("latitude"),
                        "longitude": station.get("longitude"),
                    }
                )

        candidates.sort(
            key=lambda item: len(item["search_name"]),
            reverse=True,
        )
        return candidates

    def _build_municipality_candidates(self) -> List[Dict[str, Any]]:
        candidates: List[Dict[str, Any]] = []
        seen = set()

        for record in self.municipalities:
            prefecture = self._safe_text(record.get("prefecture"))
            municipality = self._safe_text(record.get("municipality"))
            ward = self._safe_text(record.get("ward"))

            search_names = record.get("search_names", [])
            if not isinstance(search_names, list):
                search_names = []

            generated_names = list(search_names)

            if municipality:
                generated_names.append(municipality)

            if municipality and ward:
                generated_names.extend(
                    [
                        f"{municipality}{ward}",
                        f"{municipality} {ward}",
                        ward,
                    ]
                )

            for search_name in generated_names:
                search_name = self._safe_text(search_name)

                if not search_name:
                    continue

                key = (
                    search_name,
                    prefecture,
                    municipality,
                    ward,
                )

                if key in seen:
                    continue

                seen.add(key)

                candidates.append(
                    {
                        "search_name": search_name,
                        "prefecture": prefecture,
                        "municipality": municipality,
                        "ward": ward,
                        "latitude": record.get("latitude"),
                        "longitude": record.get("longitude"),
                    }
                )

        candidates.sort(
            key=lambda item: len(item["search_name"]),
            reverse=True,
        )
        return candidates

    def _build_prefecture_coordinates(self) -> Dict[str, Dict[str, Any]]:
        coordinates: Dict[str, Dict[str, Any]] = {}

        for record in self.municipalities:
            prefecture = self._safe_text(record.get("prefecture"))

            if not prefecture or prefecture in coordinates:
                continue

            coordinates[prefecture] = {
                "latitude": record.get("latitude"),
                "longitude": record.get("longitude"),
            }

        return coordinates

    @staticmethod
    def _context_score(
        text: str,
        prefecture: str,
        municipality: str,
        ward: str,
    ) -> int:
        score = 0

        if prefecture and prefecture in text:
            score += 100

        if municipality and municipality in text:
            score += 80

        if ward and ward in text:
            score += 40

        if municipality and ward:
            if f"{municipality}{ward}" in text:
                score += 120
            if f"{municipality} {ward}" in text:
                score += 120

        return score

    def _explicit_prefectures(self, text: str) -> set[str]:
        """本文中に都道府県名が明記されている場合、その集合を返す。"""
        return {name for name in self.prefecture_names if name in text}

    def detect_station(self, text: str) -> Optional[Dict[str, Any]]:
        matches: List[Dict[str, Any]] = []
        explicit_prefectures = self._explicit_prefectures(text)

        for candidate in self.station_candidates:
            # 都道府県が明記された記事を別県の同名駅へ割り当てない。
            if (
                explicit_prefectures
                and candidate["prefecture"]
                and candidate["prefecture"] not in explicit_prefectures
            ):
                continue
            search_name = candidate["search_name"]

            if search_name not in text:
                continue

            score = self._context_score(
                text=text,
                prefecture=candidate["prefecture"],
                municipality=candidate["municipality"],
                ward=candidate["ward"],
            )
            score += len(search_name)

            matches.append({**candidate, "_score": score})

        if not matches:
            return None

        matches.sort(
            key=lambda item: (
                item["_score"],
                len(item["search_name"]),
                bool(item["prefecture"]),
                bool(item["municipality"]),
            ),
            reverse=True,
        )

        best = matches[0]
        display_municipality = best["municipality"]

        if best["ward"]:
            display_municipality = f"{best['municipality']}{best['ward']}"

        confidence = self.STATION_CONFIDENCE
        if not best["prefecture"] or not best["municipality"]:
            confidence = 0.85

        return {
            "prefecture": best["prefecture"],
            "municipality": best["municipality"],
            "ward": best["ward"],
            "display_municipality": display_municipality,
            "station_name": best["station_name"],
            "operator": best["operator"],
            "line_name": best["line_name"],
            "latitude": best["latitude"],
            "longitude": best["longitude"],
            "location_source": "station_name",
            "location_confidence": confidence,
            "matched_text": best["search_name"],
        }

    def detect_municipality(self, text: str) -> Optional[Dict[str, Any]]:
        matches: List[Dict[str, Any]] = []
        explicit_prefectures = self._explicit_prefectures(text)

        for candidate in self.municipality_candidates:
            # 都道府県が明記されている場合は、その都道府県内だけを候補にする。
            if (
                explicit_prefectures
                and candidate["prefecture"]
                and candidate["prefecture"] not in explicit_prefectures
            ):
                continue
            search_name = candidate["search_name"]

            if search_name not in text:
                continue

            score = self._context_score(
                text=text,
                prefecture=candidate["prefecture"],
                municipality=candidate["municipality"],
                ward=candidate["ward"],
            )
            score += len(search_name)

            matches.append({**candidate, "_score": score})

        if not matches:
            return None

        matches.sort(
            key=lambda item: (
                item["_score"],
                len(item["search_name"]),
                bool(item["ward"]),
            ),
            reverse=True,
        )

        best = matches[0]
        display_municipality = best["municipality"]

        if best["ward"]:
            display_municipality = f"{best['municipality']}{best['ward']}"

        confidence = self.MUNICIPALITY_CONFIDENCE

        if (
            best["ward"]
            and best["search_name"] == best["ward"]
            and best["_score"] <= len(best["search_name"]) + 40
        ):
            confidence = 0.75

        return {
            "prefecture": best["prefecture"],
            "municipality": best["municipality"],
            "ward": best["ward"],
            "display_municipality": display_municipality,
            "station_name": "",
            "operator": "",
            "line_name": "",
            "latitude": best["latitude"],
            "longitude": best["longitude"],
            "location_source": "municipality_name",
            "location_confidence": confidence,
            "matched_text": best["search_name"],
        }

    def detect_prefecture(self, text: str) -> Optional[Dict[str, Any]]:
        matches = [
            prefecture
            for prefecture in self.prefecture_names
            if prefecture in text
        ]

        if not matches:
            return None

        matches.sort(key=len, reverse=True)
        prefecture = matches[0]
        coordinates = self.prefecture_coordinates.get(prefecture, {})

        return {
            "prefecture": prefecture,
            "municipality": "",
            "ward": "",
            "display_municipality": "",
            "station_name": "",
            "operator": "",
            "line_name": "",
            "latitude": coordinates.get("latitude"),
            "longitude": coordinates.get("longitude"),
            "location_source": "prefecture_name",
            "location_confidence": self.PREFECTURE_CONFIDENCE,
            "matched_text": prefecture,
        }

    def detect(self, text: Any) -> Optional[Dict[str, Any]]:
        normalized_text = self.normalize_text(text)

        if not normalized_text:
            return None

        station_result = self.detect_station(normalized_text)
        if station_result is not None:
            return station_result

        municipality_result = self.detect_municipality(normalized_text)
        if municipality_result is not None:
            return municipality_result

        return self.detect_prefecture(normalized_text)

    def detect_from_article(
        self,
        title: Any,
        summary: Any = "",
        body: Any = "",
    ) -> Optional[Dict[str, Any]]:
        title_text = self.normalize_text(title)

        if title_text:
            result = self.detect(title_text)
            if result is not None:
                result["detected_from"] = "title"
                return result

        summary_text = self.normalize_text(summary)

        if summary_text:
            result = self.detect(summary_text)
            if result is not None:
                result["detected_from"] = "summary"
                result["location_confidence"] = round(
                    result["location_confidence"] * 0.95,
                    2,
                )
                return result

        body_text = self.normalize_text(body)

        if body_text:
            result = self.detect(body_text[:5000])
            if result is not None:
                result["detected_from"] = "body"
                result["location_confidence"] = round(
                    result["location_confidence"] * 0.90,
                    2,
                )
                return result

        return None