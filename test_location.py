from location.city_data import get_statistics
from location.detector import LocationDetector


def show_result(title, result):
    print("-" * 70)
    print(f"タイトル: {title}")

    if result is None:
        print(
            "判定結果: "
            "場所を検出できませんでした。"
        )
        return

    print(
        f"都道府県: "
        f"{result['prefecture']}"
    )

    print(
        f"市区町村: "
        f"{result['municipality']}"
    )

    print(
        f"行政区: "
        f"{result['ward']}"
    )

    print(
        f"表示名: "
        f"{result['display_municipality']}"
    )

    print(
        f"緯度: "
        f"{result['latitude']}"
    )

    print(
        f"経度: "
        f"{result['longitude']}"
    )

    print(
        f"判定方法: "
        f"{result['location_source']}"
    )

    print(
        f"信頼度: "
        f"{result['location_confidence']}"
    )

    print(
        f"一致文字: "
        f"{result['matched_text']}"
    )


def main():
    statistics = get_statistics()

    print("全国市区町村データ")
    print(
        f"都道府県数: "
        f"{statistics['prefecture_count']}"
    )
    print(
        f"総登録件数: "
        f"{statistics['record_count']}"
    )
    print(
        f"行政区件数: "
        f"{statistics['ward_count']}"
    )

    detector = LocationDetector()

    test_titles = [
        "福岡市で大型イベント開催へ",
        "福岡市博多区で交通事故",
        "博多区の住宅で火災",
        "北九州市小倉北区で大雨",
        "札幌市中央区で雪の影響",
        "仙台市青葉区で新施設開業",
        "横浜市でイベント開催",
        "長崎県佐世保市で事故",
        "東京都で新制度開始",
        "博多駅周辺で交通規制",
        "全国的に気温が上昇",
    ]

    for title in test_titles:
        result = detector.detect(title)

        show_result(
            title,
            result,
        )


if __name__ == "__main__":
    main()