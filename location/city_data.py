import json
from pathlib import Path


JSON_PATH = (
    Path(__file__).resolve().parent
    / "municipalities.json"
)


def load_municipalities():
    """
    municipalities.jsonを読み込む。
    """

    if not JSON_PATH.exists():
        raise FileNotFoundError(
            "municipalities.jsonが見つかりません。\n"
            f"確認場所: {JSON_PATH}"
        )

    with JSON_PATH.open(
        "r",
        encoding="utf-8",
    ) as file:
        data = json.load(file)

    municipalities = data.get(
        "municipalities",
        [],
    )

    if not municipalities:
        raise ValueError(
            "municipalities.jsonに"
            "市区町村データがありません。"
        )

    return municipalities


MUNICIPALITIES = load_municipalities()


def get_all_municipalities():
    """
    全市区町村データを返す。
    """

    return MUNICIPALITIES


def get_prefecture_names():
    """
    47都道府県名を返す。
    """

    prefectures = {
        record["prefecture"]
        for record in MUNICIPALITIES
        if record.get("prefecture")
    }

    return sorted(prefectures)


def find_municipality(
    prefecture,
    municipality,
    ward="",
):
    """
    都道府県・市区町村・行政区から
    対象データを検索する。
    """

    for record in MUNICIPALITIES:
        if (
            record.get("prefecture")
            == prefecture
            and record.get("municipality")
            == municipality
            and record.get("ward", "")
            == ward
        ):
            return record.copy()

    return None


def get_statistics():
    """
    市区町村データの件数を返す。
    """

    prefectures = get_prefecture_names()

    ward_count = sum(
        1
        for record in MUNICIPALITIES
        if record.get("ward")
    )

    return {
        "prefecture_count": len(prefectures),
        "record_count": len(MUNICIPALITIES),
        "ward_count": ward_count,
    }