import json
import sys
import tempfile
import zipfile
from pathlib import Path

import geopandas as gpd
import pandas as pd


BASE_DIR = Path(__file__).resolve().parent.parent

RAILWAY_SOURCE_DIR = (
    BASE_DIR
    / "data_sources"
    / "railway"
)

ADMIN_SOURCE_DIR = (
    BASE_DIR
    / "data_sources"
    / "administrative_area"
)

OUTPUT_PATH = (
    BASE_DIR
    / "location"
    / "stations.json"
)


def find_zip(source_dir, data_name):
    zip_files = sorted(source_dir.glob("*.zip"))

    if not zip_files:
        raise FileNotFoundError(
            f"{data_name}のZIPファイルがありません。\n"
            f"確認場所: {source_dir}"
        )

    return zip_files[0]


def extract_zip(zip_path, output_dir):
    with zipfile.ZipFile(zip_path) as archive:
        archive.extractall(output_dir)


def find_administrative_shapefile(directory):
    shapefiles = list(directory.rglob("*.shp"))

    if not shapefiles:
        raise FileNotFoundError(
            "行政区域ZIP内にshpファイルがありません。"
        )

    for shapefile in shapefiles:
        if "n03" in shapefile.name.lower():
            return shapefile

    return shapefiles[0]


def find_station_shapefile(directory):
    shapefiles = list(directory.rglob("*.shp"))

    if not shapefiles:
        raise FileNotFoundError(
            "鉄道ZIP内にshpファイルがありません。"
        )

    # ファイル名にStationが含まれるものを優先
    for shapefile in shapefiles:
        if "station" in shapefile.name.lower():
            return shapefile

    # 駅名列を持つファイルを探す
    for shapefile in shapefiles:
        try:
            sample = gpd.read_file(
                shapefile,
                rows=3,
            )

            possible_columns = {
                "N02_005",
                "N02_011",
                "station_name",
                "駅名",
            }

            if possible_columns.intersection(
                sample.columns
            ):
                return shapefile

        except Exception:
            continue

    raise FileNotFoundError(
        "駅データのshpファイルを特定できません。"
    )


def clean_value(value):
    if value is None:
        return ""

    if pd.isna(value):
        return ""

    text = str(value).strip()

    if text.lower() == "nan":
        return ""

    return text


def find_column(columns, candidates):
    for candidate in candidates:
        if candidate in columns:
            return candidate

    return None


def convert_to_point(geometry):
    """
    駅の形状を代表地点へ変換する。
    """

    if geometry is None:
        return None

    if geometry.is_empty:
        return None

    if geometry.geom_type == "Point":
        return geometry

    return geometry.representative_point()


def create_station_points(station_gdf):
    """
    駅データをポイント形式に変換する。
    """

    station_name_column = find_column(
        station_gdf.columns,
        [
            "N02_005",
            "N02_011",
            "station_name",
            "駅名",
        ],
    )

    operator_column = find_column(
        station_gdf.columns,
        [
            "N02_003",
            "N02_009",
            "operator",
            "事業者名",
        ],
    )

    line_name_column = find_column(
        station_gdf.columns,
        [
            "N02_004",
            "N02_010",
            "line_name",
            "路線名",
        ],
    )

    if station_name_column is None:
        print(
            "駅データの列名:",
            list(station_gdf.columns),
        )

        raise ValueError(
            "駅名の列を特定できませんでした。"
        )

    records = []

    for _, row in station_gdf.iterrows():
        station_name = clean_value(
            row[station_name_column]
        )

        if not station_name:
            continue

        point = convert_to_point(
            row.geometry
        )

        if point is None:
            continue

        operator = ""

        if operator_column is not None:
            operator = clean_value(
                row[operator_column]
            )

        line_name = ""

        if line_name_column is not None:
            line_name = clean_value(
                row[line_name_column]
            )

        records.append(
            {
                "station_name": station_name,
                "operator": operator,
                "line_name": line_name,
                "geometry": point,
            }
        )

    return gpd.GeoDataFrame(
        records,
        geometry="geometry",
        crs="EPSG:4326",
    )


def prepare_administrative_areas(admin_gdf):
    """
    行政区域データから必要な列を取り出す。
    """

    required_columns = {
        "N03_001",
        "N03_004",
        "N03_005",
        "geometry",
    }

    missing_columns = (
        required_columns
        - set(admin_gdf.columns)
    )

    if missing_columns:
        raise ValueError(
            "行政区域データに必要な列がありません: "
            + ", ".join(sorted(missing_columns))
        )

    columns = [
        "N03_001",
        "N03_004",
        "N03_005",
        "geometry",
    ]

    if "N03_007" in admin_gdf.columns:
        columns.insert(3, "N03_007")

    return admin_gdf[columns].copy()


def attach_administrative_areas(
    station_points,
    administrative_areas,
):
    """
    駅の座標と行政区域を空間結合する。
    """

    joined = gpd.sjoin(
        station_points,
        administrative_areas,
        how="left",
        predicate="within",
    )

    return joined


def build_output_records(joined_gdf):
    records = []

    for _, row in joined_gdf.iterrows():
        station_name = clean_value(
            row.get("station_name")
        )

        if not station_name:
            continue

        prefecture = clean_value(
            row.get("N03_001")
        )

        municipality = clean_value(
            row.get("N03_004")
        )

        ward = clean_value(
            row.get("N03_005")
        )

        municipality_code = clean_value(
            row.get("N03_007")
        )

        station_search_name = station_name

        if not station_search_name.endswith("駅"):
            station_search_name = (
                f"{station_search_name}駅"
            )

        search_names = [
            station_search_name,
        ]

        # 元データ側に「駅」が付いている場合にも対応
        if station_name != station_search_name:
            search_names.append(
                station_name
            )

        records.append(
            {
                "station_name": station_name,
                "operator": clean_value(
                    row.get("operator")
                ),
                "line_name": clean_value(
                    row.get("line_name")
                ),
                "prefecture": prefecture,
                "municipality": municipality,
                "ward": ward,
                "municipality_code": municipality_code,
                "latitude": round(
                    float(row.geometry.y),
                    6,
                ),
                "longitude": round(
                    float(row.geometry.x),
                    6,
                ),
                "search_names": list(
                    dict.fromkeys(search_names)
                ),
            }
        )

    return records


def remove_duplicates(records):
    """
    同じ駅・路線・座標の重複を取り除く。
    """

    unique_records = {}

    for record in records:
        key = (
            record["station_name"],
            record["operator"],
            record["line_name"],
            record["latitude"],
            record["longitude"],
        )

        unique_records[key] = record

    return list(unique_records.values())


def generate():
    RAILWAY_SOURCE_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    ADMIN_SOURCE_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    OUTPUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    railway_zip = find_zip(
        RAILWAY_SOURCE_DIR,
        "鉄道データ",
    )

    admin_zip = find_zip(
        ADMIN_SOURCE_DIR,
        "行政区域データ",
    )

    print(
        f"鉄道データ: {railway_zip.name}"
    )

    print(
        f"行政区域データ: {admin_zip.name}"
    )

    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)

        railway_temp = (
            temp_path
            / "railway"
        )

        admin_temp = (
            temp_path
            / "administrative_area"
        )

        railway_temp.mkdir()
        admin_temp.mkdir()

        extract_zip(
            railway_zip,
            railway_temp,
        )

        extract_zip(
            admin_zip,
            admin_temp,
        )

        station_shapefile = (
            find_station_shapefile(
                railway_temp
            )
        )

        admin_shapefile = (
            find_administrative_shapefile(
                admin_temp
            )
        )

        print(
            "駅データ読み込み中: "
            f"{station_shapefile.name}"
        )

        station_gdf = gpd.read_file(
            station_shapefile
        )

        print(
            "行政区域読み込み中: "
            f"{admin_shapefile.name}"
        )

        admin_gdf = gpd.read_file(
            admin_shapefile
        )

        if station_gdf.crs is None:
            raise ValueError(
                "駅データに座標系情報がありません。"
            )

        if admin_gdf.crs is None:
            raise ValueError(
                "行政区域データに座標系情報がありません。"
            )

        station_gdf = station_gdf.to_crs(
            epsg=4326
        )

        admin_gdf = admin_gdf.to_crs(
            epsg=4326
        )

        station_points = (
            create_station_points(
                station_gdf
            )
        )

        administrative_areas = (
            prepare_administrative_areas(
                admin_gdf
            )
        )

        print(
            "駅と市区町村を結び付けています。"
        )

        joined_gdf = (
            attach_administrative_areas(
                station_points,
                administrative_areas,
            )
        )

        records = build_output_records(
            joined_gdf
        )

    records = remove_duplicates(
        records
    )

    records.sort(
        key=lambda item: (
            item["prefecture"],
            item["municipality"],
            item["ward"],
            item["station_name"],
            item["operator"],
            item["line_name"],
        )
    )

    located_count = sum(
        1
        for record in records
        if record["prefecture"]
        and record["municipality"]
    )

    unlocated_count = (
        len(records)
        - located_count
    )

    output = {
        "metadata": {
            "dataset": (
                "国土数値情報 鉄道データ"
            ),
            "reference_year": "2025",
            "record_count": len(records),
            "located_count": located_count,
            "unlocated_count": unlocated_count,
        },
        "stations": records,
    }

    with OUTPUT_PATH.open(
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(
            output,
            file,
            ensure_ascii=False,
            indent=2,
        )

    print("-" * 60)
    print("駅データを生成しました。")
    print(
        f"総登録件数: {len(records)}"
    )
    print(
        f"市区町村判定済み: {located_count}"
    )
    print(
        f"市区町村未判定: {unlocated_count}"
    )
    print(
        f"保存先: {OUTPUT_PATH}"
    )


def main():
    try:
        generate()

    except Exception as error:
        print("-" * 60)
        print("生成に失敗しました。")
        print(
            f"{type(error).__name__}: "
            f"{error}"
        )
        sys.exit(1)


if __name__ == "__main__":
    main()