import re
from html import unescape
from typing import Any, Dict, Iterable, List


class ArticleService:
    """記事を整形し、カテゴリを誤判定しにくいスコア方式で判定する。"""

    CATEGORY_KEYWORDS = {
        "災害": {
            "地震": 8, "震度": 8, "津波": 9, "台風": 7, "豪雨": 7,
            "大雨": 6, "洪水": 8, "浸水": 6, "冠水": 6, "土砂災害": 9,
            "土砂崩れ": 9, "噴火": 9, "避難指示": 10, "避難勧告": 9,
            "特別警報": 10, "警戒アラート": 8, "熱中症警戒": 8,
            "線状降水帯": 9, "河川氾濫": 9, "停電": 6, "断水": 7,
            "火山": 6, "竜巻": 8,
        },
        "交通": {
            "運休": 8, "遅延": 7, "運転見合わせ": 9, "見合わせ": 7,
            "交通規制": 8, "通行止め": 9, "渋滞": 7, "不通": 8,
            "ダイヤ乱れ": 8, "欠航": 8, "迂回": 5, "道路規制": 8,
            "新幹線": 3, "鉄道": 3, "JR": 3, "空港": 2,
        },
        "事故": {
            "交通事故": 9, "死亡事故": 10, "ひき逃げ": 10, "衝突": 8,
            "追突": 8, "接触事故": 8, "転落": 7, "脱線": 9,
            "水難": 8, "遭難": 8, "救助": 5, "火災": 9, "炎上": 6,
            "爆発": 9, "けが": 4, "負傷": 5, "事故": 6,
        },
        "事件": {
            "逮捕": 8, "容疑": 7, "強盗": 10, "殺人": 10, "詐欺": 8,
            "盗難": 7, "不審者": 8, "暴行": 9, "傷害": 9, "窃盗": 8,
            "放火": 10, "侵入": 7, "脅迫": 8, "拳銃": 10, "刃物": 9,
            "行方不明": 8, "検挙": 7, "送検": 7, "誘拐": 10,
            "強制捜査": 8, "家宅捜索": 8, "事件": 5,
        },
        "イベント": {
            "花火大会": 9, "祭り": 7, "フェス": 7, "ライブ": 5,
            "イベント": 6, "開業": 5, "オープン": 4, "展覧会": 6,
            "展示会": 6, "公演": 6, "マルシェ": 7, "ライトアップ": 7,
            "イルミネーション": 7, "開催": 2,
        },
        "政治": {"選挙": 8, "議会": 5, "知事": 3, "市長": 3, "法案": 6},
        "経済": {"株価": 8, "決算": 6, "倒産": 8, "賃上げ": 6, "値上げ": 6},
        "スポーツ": {"試合": 4, "優勝": 7, "選手": 3, "サッカー": 5, "野球": 5, "バスケ": 5, "卓球": 5},
    }

    # 単語だけでは誤分類しやすい代表例。
    NEGATIVE_CONTEXT = {
        "事故": ("無事故", "事故防止", "事故を防ぐ"),
        "事件": ("事件を振り返る", "未解決事件特集"),
        "イベント": ("イベント中止",),
    }

    @staticmethod
    def _clean_text(value: Any) -> str:
        text = unescape(str(value or ""))
        text = re.sub(r"<[^>]+>", " ", text)
        return re.sub(r"\s+", " ", text).strip()

    @staticmethod
    def duplicate_key(title: str) -> str:
        """配信元表記だけ違う同一見出しを安全寄りにまとめるキー。"""
        value = ArticleService._clean_text(title).lower()
        value = re.sub(r"\s+[-–—｜|]\s+[^-–—｜|]{1,40}$", "", value)
        value = re.sub(r"[\s　]+", "", value)
        value = re.sub(r"[!！?？。、,・:：\"'“”‘’()（）\[\]【】]", "", value)
        return value

    def normalize(self, articles: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
        normalized_articles: List[Dict[str, Any]] = []
        seen_urls = set()
        seen_titles = set()
        for article in articles:
            title = self._clean_text(article.get("title"))
            url = str(article.get("url") or "").strip()
            if not title or not url or url in seen_urls:
                continue
            title_key = self.duplicate_key(title)
            if len(title_key) >= 18 and title_key in seen_titles:
                continue
            seen_urls.add(url)
            if len(title_key) >= 18:
                seen_titles.add(title_key)
            summary = self._clean_text(article.get("summary"))
            body = self._clean_text(article.get("body"))
            category = self.detect_category(f"{title} {summary} {body[:1000]}")
            normalized_articles.append({
                "title": title,
                "summary": summary,
                "body": body,
                "url": url,
                "published": str(article.get("published") or "").strip(),
                "source": str(article.get("source") or "Google News").strip(),
                "category": category,
            })
        return normalized_articles

    def detect_category(self, text: str) -> str:
        normalized = self._clean_text(text)
        scores = {category: 0 for category in self.CATEGORY_KEYWORDS}
        for category, weighted_keywords in self.CATEGORY_KEYWORDS.items():
            for keyword, weight in weighted_keywords.items():
                if keyword in normalized:
                    scores[category] += weight
            for phrase in self.NEGATIVE_CONTEXT.get(category, ()):
                if phrase in normalized:
                    scores[category] -= 5

        best_category, best_score = max(scores.items(), key=lambda pair: pair[1])
        return best_category if best_score >= 5 else "その他"
