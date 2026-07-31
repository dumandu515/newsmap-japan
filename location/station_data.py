import json
from pathlib import Path


JSON_PATH = (
    Path(__file__).resolve().parent
    / "stations.json"
)


def load_stations():
    """
    stations.jsonを読み込む。
    """

    if not JSON_PATH.exists():
        raise FileNotFoundError(
            "stations.jsonが見つかりません。\n"
            f"確認場所: {JSON_PATH}"
        )

    with JSON_PATH.open(
        "r",
        encoding="utf-8",
    ) as file:
        data = json.load(file)

    stations = data.get(
        "stations",
        [],
    )

    if not stations:
        raise ValueError(
            "stations.jsonに駅データがありません。"
        )

    return stations


STATIONS = load_stations()


def get_all_stations():
    return STATIONS


def get_station_statistics():
    located_count = sum(
        1
        for station in STATIONS
        if station.get("prefecture")
        and station.get("municipality")
    )

    return {
        "record_count": len(STATIONS),
        "located_count": located_count,
        "unlocated_count": (
            len(STATIONS)
            - located_count
        ),
    }