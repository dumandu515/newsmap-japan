from __future__ import annotations

from datetime import datetime, timedelta, timezone
import re

from flask import Flask, jsonify, render_template, request

from config import APP_DEBUG, APP_HOST, APP_PORT
from database.database import get_connection
from init_db import create_tables
from realtime_state import get_state

app = Flask(__name__)

EMERGENCY_KEYWORDS = (
    "地震", "津波", "台風", "豪雨", "大雨", "洪水", "氾濫", "土砂崩れ",
    "噴火", "避難指示", "特別警報", "火災", "殺人", "強盗", "発砲", "刃物",
)
IMPORTANT_KEYWORDS = EMERGENCY_KEYWORDS + (
    "事故", "逮捕", "不審者", "行方不明", "停電", "運休", "通行止め",
    "詐欺", "暴行", "傷害", "窃盗", "救助", "遭難", "交通規制",
)
NORMAL_CATEGORIES = ("災害", "事故", "事件", "交通", "イベント")


@app.before_request
def ensure_database() -> None:
    create_tables(silent=True)


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/health")
def health():
    return jsonify({"status": "ok", "message": "NewsMap Japan API is running"})




@app.route("/api/realtime-status")
def realtime_status():
    """Return the in-process realtime updater state.

    When the app is started with ``python app.py``, the state remains disabled.
    When it is started with ``python run_realtime.py``, the scheduler updates it.
    """
    return jsonify(get_state())


@app.route("/api/stats")
def stats():
    with get_connection() as connection:
        news_count = connection.execute(
            "SELECT COUNT(*) AS count FROM news WHERE is_visible = 1"
        ).fetchone()["count"]
        mapped_count = connection.execute(
            """SELECT COUNT(*) AS count FROM news WHERE is_visible = 1
               AND latitude IS NOT NULL AND longitude IS NOT NULL"""
        ).fetchone()["count"]
        source_count = connection.execute(
            "SELECT COUNT(*) AS count FROM sources WHERE is_active = 1"
        ).fetchone()["count"]
        latest = connection.execute(
            "SELECT completed_at, started_at, status FROM update_logs ORDER BY id DESC LIMIT 1"
        ).fetchone()
    return jsonify({
        "news_count": news_count,
        "mapped_news_count": mapped_count,
        "active_source_count": source_count,
        "last_update": dict(latest) if latest else None,
    })


def _float_arg(name: str):
    value = request.args.get(name)
    return None if value in (None, "") else float(value)


def _keyword_clause(keywords: tuple[str, ...]) -> tuple[str, list[str]]:
    parts = []
    params: list[str] = []
    for keyword in keywords:
        parts.append("(title LIKE ? OR summary LIKE ?)")
        pattern = f"%{keyword}%"
        params.extend([pattern, pattern])
    return "(" + " OR ".join(parts) + ")", params


def _auto_summary(title: str | None, summary: str | None) -> list[str]:
    """外部APIを使わない日本語向け抽出型3行要約。"""
    title_text = (title or "").strip()
    source = re.sub(r"\s+", " ", (summary or "").strip())
    if not source:
        return [title_text] if title_text else []

    sentences = [part.strip(" ・") for part in re.split(r"(?<=[。！？!?])\s*|[\n\r]+", source) if part.strip(" ・")]
    lines: list[str] = []
    for sentence in sentences:
        if sentence == title_text or sentence in lines:
            continue
        if len(sentence) > 72:
            sentence = sentence[:69].rstrip() + "…"
        lines.append(sentence)
        if len(lines) == 3:
            break

    if not lines and source:
        lines.append(source[:69].rstrip() + ("…" if len(source) > 69 else ""))
    return lines


@app.route("/api/news")
def news():
    keyword = request.args.get("q", "").strip()
    prefecture = request.args.get("prefecture", "").strip()
    categories = [c.strip() for c in request.args.getlist("category") if c.strip()]
    importance = request.args.get("importance", "normal").strip()
    mapped_only = request.args.get("mapped_only", "0") == "1"

    try:
        limit = min(max(int(request.args.get("limit", 300)), 1), 1000)
        offset = max(int(request.args.get("offset", 0)), 0)
        days = min(max(int(request.args.get("days", 0)), 0), 3650)
        north, south = _float_arg("north"), _float_arg("south")
        east, west = _float_arg("east"), _float_arg("west")
    except ValueError:
        return jsonify({"error": "検索条件の数値が正しくありません。"}), 400

    bounds_values = (north, south, east, west)
    has_any_bound = any(value is not None for value in bounds_values)
    has_all_bounds = all(value is not None for value in bounds_values)
    if has_any_bound and not has_all_bounds:
        return jsonify({"error": "地図範囲はnorth/south/east/westをすべて指定してください。"}), 400
    if has_all_bounds and (south > north or west > east):
        return jsonify({"error": "地図範囲の指定が正しくありません。"}), 400

    where = ["is_visible = 1"]
    params: list[object] = []
    if keyword:
        where.append("(title LIKE ? OR summary LIKE ? OR address LIKE ? OR municipality LIKE ?)")
        pattern = f"%{keyword}%"
        params.extend([pattern] * 4)
    if prefecture:
        where.append("prefecture = ?")
        params.append(prefecture)
    if categories:
        placeholders = ",".join("?" for _ in categories)
        where.append(f"category IN ({placeholders})")
        params.extend(categories)

    if importance == "emergency":
        clause, values = _keyword_clause(EMERGENCY_KEYWORDS)
        where.append(clause)
        params.extend(values)
    elif importance == "important":
        clause, values = _keyword_clause(IMPORTANT_KEYWORDS)
        where.append(clause)
        params.extend(values)
    elif importance == "normal":
        placeholders = ",".join("?" for _ in NORMAL_CATEGORIES)
        where.append(f"category IN ({placeholders})")
        params.extend(NORMAL_CATEGORIES)
    elif importance != "all":
        return jsonify({"error": "表示レベルが正しくありません。"}), 400

    if mapped_only or has_all_bounds:
        where.append("latitude IS NOT NULL AND longitude IS NOT NULL")
    if days:
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        where.append("datetime(fetched_at) >= datetime(?)")
        params.append(cutoff.strftime("%Y-%m-%d %H:%M:%S"))
    if has_all_bounds:
        where.extend(["latitude BETWEEN ? AND ?", "longitude BETWEEN ? AND ?"])
        params.extend([south, north, west, east])

    where_sql = " AND ".join(where)
    with get_connection() as connection:
        total = connection.execute(
            f"SELECT COUNT(*) AS count FROM news WHERE {where_sql}", params
        ).fetchone()["count"]
        rows = connection.execute(
            f"""SELECT id, title, summary, article_url, source_name,
                       prefecture, municipality, address, latitude, longitude,
                       category, published_at, fetched_at,
                       location_source, location_confidence
                FROM news WHERE {where_sql}
                ORDER BY datetime(fetched_at) DESC, id DESC
                LIMIT ? OFFSET ?""",
            [*params, limit, offset],
        ).fetchall()
    items = [dict(row) for row in rows]
    for item in items:
        item["auto_summary"] = _auto_summary(item.get("title"), item.get("summary"))
    return jsonify({"items": items, "total": total, "limit": limit,
                    "offset": offset, "has_more": offset + len(items) < total})


@app.route("/api/filters")
def filters():
    with get_connection() as connection:
        prefectures = [row["prefecture"] for row in connection.execute(
            """SELECT DISTINCT prefecture FROM news
               WHERE is_visible = 1 AND prefecture <> '' ORDER BY prefecture"""
        ).fetchall()]
        categories = [row["category"] for row in connection.execute(
            """SELECT category, COUNT(*) AS count FROM news WHERE is_visible = 1
               GROUP BY category ORDER BY count DESC, category"""
        ).fetchall()]
    preferred = ["災害", "事故", "事件", "交通", "イベント", "その他"]
    ordered = [c for c in preferred if c in categories]
    ordered.extend(c for c in categories if c not in ordered)
    return jsonify({"prefectures": prefectures, "categories": ordered})



@app.route("/api/dashboard")
def dashboard():
    """発表用の統計ダッシュボードデータを返す。"""
    now = datetime.now(timezone.utc)
    today_cutoff = now - timedelta(hours=24)
    week_cutoff = now - timedelta(days=7)
    with get_connection() as connection:
        today_count = connection.execute(
            "SELECT COUNT(*) AS count FROM news WHERE is_visible = 1 AND datetime(fetched_at) >= datetime(?)",
            (today_cutoff.strftime("%Y-%m-%d %H:%M:%S"),),
        ).fetchone()["count"]
        week_count = connection.execute(
            "SELECT COUNT(*) AS count FROM news WHERE is_visible = 1 AND datetime(fetched_at) >= datetime(?)",
            (week_cutoff.strftime("%Y-%m-%d %H:%M:%S"),),
        ).fetchone()["count"]
        mapped_count = connection.execute(
            "SELECT COUNT(*) AS count FROM news WHERE is_visible = 1 AND latitude IS NOT NULL AND longitude IS NOT NULL"
        ).fetchone()["count"]
        total_count = connection.execute(
            "SELECT COUNT(*) AS count FROM news WHERE is_visible = 1"
        ).fetchone()["count"]
        categories = connection.execute(
            """SELECT category, COUNT(*) AS count FROM news
                 WHERE is_visible = 1 AND datetime(fetched_at) >= datetime(?)
                 GROUP BY category ORDER BY count DESC, category""",
            (week_cutoff.strftime("%Y-%m-%d %H:%M:%S"),),
        ).fetchall()
        prefectures = connection.execute(
            """SELECT prefecture, COUNT(*) AS count FROM news
                 WHERE is_visible = 1 AND prefecture <> ''
                   AND datetime(fetched_at) >= datetime(?)
                 GROUP BY prefecture ORDER BY count DESC, prefecture LIMIT 5""",
            (week_cutoff.strftime("%Y-%m-%d %H:%M:%S"),),
        ).fetchall()
    mapped_rate = round(mapped_count * 100 / total_count, 1) if total_count else 0.0
    return jsonify({
        "today_count": today_count,
        "week_count": week_count,
        "mapped_rate": mapped_rate,
        "categories": [dict(row) for row in categories],
        "prefectures": [dict(row) for row in prefectures],
    })


@app.route("/api/rankings")
def rankings():
    """指定期間の市区町村別ニュース件数上位を返す。"""
    try:
        days = min(max(int(request.args.get("days", 7)), 1), 365)
        limit = min(max(int(request.args.get("limit", 8)), 1), 20)
    except ValueError:
        return jsonify({"error": "days/limitは整数で指定してください。"}), 400

    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    with get_connection() as connection:
        rows = connection.execute(
            """SELECT prefecture, municipality, address, COUNT(*) AS count
                 FROM news
                WHERE is_visible = 1
                  AND latitude IS NOT NULL AND longitude IS NOT NULL
                  AND municipality <> ''
                  AND datetime(fetched_at) >= datetime(?)
                GROUP BY prefecture, municipality, address
                ORDER BY count DESC, prefecture, municipality
                LIMIT ?""",
            (cutoff.strftime("%Y-%m-%d %H:%M:%S"), limit),
        ).fetchall()
    return jsonify({"days": days, "items": [dict(row) for row in rows]})


if __name__ == "__main__":
    create_tables()
    app.run(host=APP_HOST, port=APP_PORT, debug=APP_DEBUG)
