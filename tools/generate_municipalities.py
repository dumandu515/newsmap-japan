import json
import sys
import tempfile
import zipfile
from pathlib import Path

import geopandas as gpd


BASE_DIR = Path(__file__).resolve().parent.parent

SOURCE_DIR = (
    BASE_DIR
    / "data_sources"
    / "administrative_area"
)

OUTPUT_PATH = (
    BASE_DIR
    / "location"
    / "municipalities.json"
)


def find_source_zip():
    zip_files = sorted(SOURCE_DIR.glob("*.zip"))

    if not zip_files:
        raise FileNotFoundError(
            "行政区域データのZIPがありません。\n"
            f"保存先: {SOURCE_DIR}"
        )

    return zip_files[0]


def find_shapefile(directory):
    shapefiles = list(directory.rglob("*.shp"))

    if not shapefiles:
        raise FileNotFoundError(
            "ZIP内にshpファイルがありません。"
        )

    for shapefile in shapefiles:
        if "n03" in shapefile.name.lower():
            return shapefile

    return shapefiles[0]


def clean_value(value):
    if value is None:
        return ""

    text = str(value).strip()

    if text.lower() == "nan":
        return ""

    return text


def create_search_names(municipality, ward):
    names = []

    if municipality and ward:
        names.extend(
            [
                f"{municipality}{ward}",
                f"{municipality} {ward}",
                ward,
            ]
        )
    elif municipality:
        names.append(municipality)

    return list(dict.fromkeys(names))


def build_regular_municipalities(gdf):
    records = []

    regular_rows = gdf[
        gdf["N03_005"].isna()
        | (
            gdf["N03_005"]
            .astype(str)
            .str.strip()
            == ""
        )
    ].copy()

    grouped = regular_rows.dissolve(
        by=[
            "N03_001",
            "N03_004",
            "N03_007",
        ],
        as_index=False,
    )

    for _, row in grouped.iterrows():
        prefecture = clean_value(row["N03_001"])
        municipality = clean_value(row["N03_004"])
        municipality_code = clean_value(row["N03_007"])

        if not prefecture or not municipality:
            continue

        point = row.geometry.representative_point()

        records.append(
            {
                "prefecture": prefecture,
                "municipality": municipality,
                "ward": "",
                "municipality_code": municipality_code,
                "latitude": round(float(point.y), 6),
                "longitude": round(float(point.x), 6),
                "search_names": create_search_names(
                    municipality,
                    "",
                ),
            }
        )

    return records


def build_designated_cities(gdf):
    records = []

    ward_rows = gdf[
        gdf["N03_005"].notna()
        & (
            gdf["N03_005"]
            .astype(str)
            .str.strip()
            != ""
        )
    ].copy()

    grouped = ward_rows.dissolve(
        by=[
            "N03_001",
            "N03_004",
        ],
        as_index=False,
    )

    for _, row in grouped.iterrows():
        prefecture = clean_value(row["N03_001"])
        municipality = clean_value(row["N03_004"])

        if not prefecture or not municipality:
            continue

        point = row.geometry.representative_point()

        records.append(
            {
                "prefecture": prefecture,
                "municipality": municipality,
                "ward": "",
                "municipality_code": "",
                "latitude": round(float(point.y), 6),
                "longitude": round(float(point.x), 6),
                "search_names": [municipality],
            }
        )

    return records


def build_designated_city_wards(gdf):
    records = []

    ward_rows = gdf[
        gdf["N03_005"].notna()
        & (
            gdf["N03_005"]
            .astype(str)
            .str.strip()
            != ""
        )
    ].copy()

    grouped = ward_rows.dissolve(
        by=[
            "N03_001",
            "N03_004",
            "N03_005",
            "N03_007",
        ],
        as_index=False,
    )

    for _, row in grouped.iterrows():
        prefecture = clean_value(row["N03_001"])
        municipality = clean_value(row["N03_004"])
        ward = clean_value(row["N03_005"])
        municipality_code = clean_value(row["N03_007"])

        if not prefecture or not municipality or not ward:
            continue

        point = row.geometry.representative_point()

        records.append(
            {
                "prefecture": prefecture,
                "municipality": municipality,
                "ward": ward,
                "municipality_code": municipality_code,
                "latitude": round(float(point.y), 6),
                "longitude": round(float(point.x), 6),
                "search_names": create_search_names(
                    municipality,
                    ward,
                ),
            }
        )

    return records


def remove_duplicates(records):
    unique_records = {}

    for record in records:
        key = (
            record["prefecture"],
            record["municipality"],
            record["ward"],
        )

        unique_records[key] = record

    return list(unique_records.values())


def generate():
    SOURCE_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    OUTPUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    source_zip = find_source_zip()

    print(f"使用ファイル: {source_zip.name}")

    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)

        with zipfile.ZipFile(source_zip) as archive:
            archive.extractall(temp_path)

        shapefile = find_shapefile(temp_path)

        print(f"読み込み中: {shapefile.name}")

        gdf = gpd.read_file(shapefile)

        required_columns = {
            "N03_001",
            "N03_004",
            "N03_005",
            "N03_007",
            "geometry",
        }

        missing_columns = (
            required_columns
            - set(gdf.columns)
        )

        if missing_columns:
            raise ValueError(
                "必要な列がありません: "
                + ", ".join(sorted(missing_columns))
            )

        if gdf.crs is None:
            raise ValueError(
                "座標系情報がありません。"
            )

        gdf = gdf.to_crs(epsg=4326)

        records = []

        records.extend(
            build_regular_municipalities(gdf)
        )

        records.extend(
            build_designated_cities(gdf)
        )

        records.extend(
            build_designated_city_wards(gdf)
        )

        records = remove_duplicates(records)

        records.sort(
            key=lambda item: (
                item["prefecture"],
                item["municipality"],
                item["ward"],
            )
        )

        output = {
            "metadata": {
                "record_count": len(records),
            },
            "municipalities": records,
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

    prefectures = {
        record["prefecture"]
        for record in records
    }

    ward_count = sum(
        1
        for record in records
        if record["ward"]
    )

    print("-" * 60)
    print("市区町村データを生成しました。")
    print(f"都道府県数: {len(prefectures)}")
    print(f"総登録件数: {len(records)}")
    print(f"行政区件数: {ward_count}")
    print(f"保存先: {OUTPUT_PATH}")


def main():
    try:
        generate()

    except Exception as error:
        print("-" * 60)
        print("生成に失敗しました。")
        print(error)
        sys.exit(1)


if __name__ == "__main__":
    main()