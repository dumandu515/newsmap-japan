const JAPAN_BOUNDS = L.latLngBounds([20.0, 122.0], [46.5, 154.0]);
const INITIAL_LIMIT = 600;
const API_LOAD_MORE_LIMIT = 200;
const FAVORITE_STORAGE_KEY = "newsmap-favorite-prefecture";
const LIST_INITIAL_COUNT = 20;
const LIST_STEP = 20;
const SCREEN_REFRESH_MS = 60_000;
const DEFAULT_CATEGORIES = new Set(["災害", "事故", "事件", "交通", "イベント"]);
const JAPAN_PREFECTURES = [
    "北海道", "青森県", "岩手県", "宮城県", "秋田県", "山形県", "福島県",
    "茨城県", "栃木県", "群馬県", "埼玉県", "千葉県", "東京都", "神奈川県",
    "新潟県", "富山県", "石川県", "福井県", "山梨県", "長野県", "岐阜県",
    "静岡県", "愛知県", "三重県", "滋賀県", "京都府", "大阪府", "兵庫県",
    "奈良県", "和歌山県", "鳥取県", "島根県", "岡山県", "広島県", "山口県",
    "徳島県", "香川県", "愛媛県", "高知県", "福岡県", "佐賀県", "長崎県",
    "熊本県", "大分県", "宮崎県", "鹿児島県", "沖縄県"
];


const CATEGORY_META = {
    "災害": { pin: "pin-disaster", color: "#dc2626" },
    "事故": { pin: "pin-accident", color: "#f97316" },
    "事件": { pin: "pin-crime", color: "#7c3aed" },
    "交通": { pin: "pin-transport", color: "#2563eb" },
    "イベント": { pin: "pin-event", color: "#16a34a" },
    "その他": { pin: "pin-other", color: "#64748b" },
};

const map = L.map("map", {
    center: [36.2048, 138.2529], zoom: 5, minZoom: 5, maxZoom: 17,
    maxBounds: JAPAN_BOUNDS, maxBoundsViscosity: 1.0, preferCanvas: true,
});

L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
}).addTo(map);

const markerCluster = L.markerClusterGroup({
    animate: false,
    animateAddingMarkers: false,
    showCoverageOnHover: false,
    maxClusterRadius: 42,
    spiderfyOnMaxZoom: false,
    disableClusteringAtZoom: 16,
    zoomToBoundsOnClick: true,
    removeOutsideVisibleBounds: true,
    chunkedLoading: true,
    chunkInterval: 100,
    chunkDelay: 20,
});
map.addLayer(markerCluster);

const heatLayer = typeof L.heatLayer === "function"
    ? L.heatLayer([], {
        radius: 28,
        blur: 22,
        maxZoom: 12,
        minOpacity: 0.35,
    })
    : null;

const state = {
    rawItems: [],
    items: [],
    markers: new Map(),
    mappedStoryCount: 0,
    debounceTimer: null,
    mapTimer: null,
    total: 0,
    apiHasMore: false,
    loading: false,
    fittedInitialBounds: false,
    visibleListCount: LIST_INITIAL_COUNT,
    lastNewestId: null,
    screenRefreshTimer: null,
    mapMode: "pins",
    heatPoints: [],
    currentLocationMarker: null,
    currentLocationAccuracy: null,
    popupOpen: false,
    pendingBoundsRefresh: false,
    mapReloadPauseUntil: 0,
};

const elements = {
    status: document.getElementById("api-status"),
    realtimeStatus: document.getElementById("realtime-status"),
    liveMessage: document.getElementById("live-message"),
    nextUpdate: document.getElementById("next-update"),
    manualRefresh: document.getElementById("manual-refresh-button"),
    newsCount: document.getElementById("news-count"),
    mappedCount: document.getElementById("mapped-count"),
    sourceCount: document.getElementById("source-count"),
    lastUpdate: document.getElementById("last-update"),
    search: document.getElementById("search-input"),
    prefecture: document.getElementById("prefecture-select"),
    favoritePrefecture: document.getElementById("favorite-prefecture-select"),
    categoryOptions: document.getElementById("category-options"),
    days: document.getElementById("days-select"),
    mappedOnly: document.getElementById("mapped-only"),
    boundsOnly: document.getElementById("bounds-only"),
    reset: document.getElementById("reset-button"),
    list: document.getElementById("news-list"),
    loading: document.getElementById("loading"),
    empty: document.getElementById("empty-state"),
    resultCount: document.getElementById("result-count"),
    mapCount: document.getElementById("map-count"),
    currentLocation: document.getElementById("current-location-button"),
    loadMore: document.getElementById("load-more-button"),
    newNotice: document.getElementById("new-news-notice"),
    newNoticeText: document.getElementById("new-news-notice-text"),
    newNoticeClose: document.getElementById("new-news-notice-close"),
    ranking: document.getElementById("location-ranking"),
};

function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>'"]/g, char => ({
        "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#39;", '"': "&quot;",
    })[char]);
}

function formatDate(value) {
    if (!value) return "日時不明";
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return value;
    return new Intl.DateTimeFormat("ja-JP", {
        month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit",
    }).format(date);
}

function isNewArticle(item) {
    const value = item.published_at || item.fetched_at;
    if (!value) return false;
    const timestamp = new Date(value).getTime();
    return Number.isFinite(timestamp) && Date.now() - timestamp <= 24 * 60 * 60 * 1000;
}

function formatClock(value) {
    if (!value) return "未定";
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return "未定";
    return new Intl.DateTimeFormat("ja-JP", {
        hour: "2-digit", minute: "2-digit", second: "2-digit",
    }).format(date);
}

async function fetchJson(url) {
    const response = await fetch(url, { cache: "no-store" });
    if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        throw new Error(body.error || `APIエラー: ${response.status}`);
    }
    return response.json();
}

async function loadRankings() {
    if (!elements.ranking) return;
    try {
        const data = await fetchJson("/api/rankings?days=7&limit=8");
        elements.ranking.innerHTML = data.items.length
            ? data.items.map(item => {
                const name = item.address || `${item.prefecture || ""}${item.municipality || ""}` || "場所不明";
                return `<li><button type="button" data-ranking-query="${escapeHtml(item.municipality || item.prefecture || "")}"><span>${escapeHtml(name)}</span><strong>${Number(item.count).toLocaleString("ja-JP")}件</strong></button></li>`;
            }).join("")
            : "<li>対象期間のニュースがありません</li>";
        elements.ranking.querySelectorAll("button[data-ranking-query]").forEach(button => {
            button.addEventListener("click", () => {
                elements.search.value = button.dataset.rankingQuery || "";
                loadNews();
            });
        });
    } catch (error) {
        console.error("ランキング取得エラー", error);
        elements.ranking.innerHTML = "<li>ランキングを取得できませんでした</li>";
    }
}

async function loadStatus() {
    try {
        // 3つのAPIを個別に扱い、リアルタイム状態APIだけが失敗しても
        // 統計カード全体が「-」のままにならないようにする。
        const [healthResult, statsResult, realtimeResult] = await Promise.allSettled([
            fetchJson("/api/health"),
            fetchJson("/api/stats"),
            fetchJson("/api/realtime-status"),
        ]);

        if (healthResult.status !== "fulfilled") throw healthResult.reason;
        if (statsResult.status !== "fulfilled") throw statsResult.reason;

        const health = healthResult.value;
        const stats = statsResult.value;
        const realtime = realtimeResult.status === "fulfilled"
            ? realtimeResult.value
            : { enabled: false, running: false };

        elements.status.textContent = health.status === "ok" ? "API 接続中" : "API 異常";
        elements.status.className = `api-badge ${health.status === "ok" ? "ok" : "error"}`;
        elements.newsCount.textContent = stats.news_count.toLocaleString("ja-JP");
        elements.mappedCount.textContent = stats.mapped_news_count.toLocaleString("ja-JP");
        elements.sourceCount.textContent = stats.active_source_count.toLocaleString("ja-JP");

        const update = stats.last_update;
        elements.lastUpdate.textContent = update
            ? `${formatDate(update.completed_at || update.started_at)}（${update.status}）`
            : "未実行";

        if (realtime.enabled) {
            elements.realtimeStatus.className = `live-badge ${realtime.running ? "updating" : "live"}`;
            elements.realtimeStatus.textContent = realtime.running ? "● ニュース更新中" : "● LIVE 自動更新 ON";
            elements.liveMessage.textContent = realtime.running
                ? "Google Newsから新着ニュースを取得しています"
                : `${realtime.interval_minutes}分ごとにニュースを自動取得しています`;
            elements.nextUpdate.textContent = realtime.running
                ? "完了後、地図へ自動反映します"
                : `次回取得予定 ${formatClock(realtime.next_update_at)}／画面確認は60秒ごと`;
        } else {
            elements.realtimeStatus.className = "live-badge paused";
            elements.realtimeStatus.textContent = "自動取得 OFF";
            elements.liveMessage.textContent = "通常起動中です";
            elements.nextUpdate.textContent = "リアルタイム起動には run_realtime.py を使用してください";
        }
    } catch (error) {
        console.error(error);
        elements.status.textContent = "API 接続エラー";
        elements.status.className = "api-badge error";
        elements.realtimeStatus.className = "live-badge paused";
        elements.realtimeStatus.textContent = "状態取得エラー";
    }
}

function categoryMeta(category) {
    return CATEGORY_META[category] || CATEGORY_META["その他"];
}

function readStoredFavorite() {
    try {
        return localStorage.getItem(FAVORITE_STORAGE_KEY) || "";
    } catch (error) {
        console.warn("お気に入り県を読み込めませんでした。", error);
        return "";
    }
}

function storeFavorite(value) {
    try {
        if (value) {
            localStorage.setItem(FAVORITE_STORAGE_KEY, value);
        } else {
            localStorage.removeItem(FAVORITE_STORAGE_KEY);
        }
    } catch (error) {
        console.warn("お気に入り県を保存できませんでした。", error);
    }
}

async function loadFilters() {
    // 都道府県はAPIの成否に関係なく47都道府県を必ず表示する。
    if (elements.prefecture) {
        elements.prefecture.innerHTML = '<option value="">すべての都道府県</option>';
        for (const name of JAPAN_PREFECTURES) {
            elements.prefecture.insertAdjacentHTML(
                "beforeend",
                `<option value="${escapeHtml(name)}">${escapeHtml(name)}</option>`,
            );
        }
    }

    if (elements.favoritePrefecture) {
        elements.favoritePrefecture.innerHTML = '<option value="">設定なし</option>';
        for (const name of JAPAN_PREFECTURES) {
            elements.favoritePrefecture.insertAdjacentHTML(
                "beforeend",
                `<option value="${escapeHtml(name)}">${escapeHtml(name)}</option>`,
            );
        }
        const savedFavorite = readStoredFavorite();
        if (JAPAN_PREFECTURES.includes(savedFavorite)) {
            elements.favoritePrefecture.value = savedFavorite;
        }
        elements.favoritePrefecture.classList.toggle(
            "has-favorite",
            Boolean(elements.favoritePrefecture.value),
        );
    }

    let categories = [...DEFAULT_CATEGORIES, "その他"];
    try {
        const data = await fetchJson("/api/filters");
        if (Array.isArray(data.categories) && data.categories.length > 0) {
            categories = data.categories;
        }
    } catch (error) {
        console.error("フィルタ情報の取得に失敗しました。固定一覧を使用します。", error);
    }

    if (elements.categoryOptions) {
        elements.categoryOptions.innerHTML = "";
        for (const name of categories) {
            const checked = DEFAULT_CATEGORIES.has(name) ? "checked" : "";
            const meta = categoryMeta(name);
            elements.categoryOptions.insertAdjacentHTML("beforeend", `
                <label class="category-chip">
                    <input type="checkbox" name="category" value="${escapeHtml(name)}" ${checked}>
                    <span class="category-dot" style="background:${meta.color}"></span>${escapeHtml(name)}
                </label>`);
        }
        elements.categoryOptions.addEventListener("change", () => loadNews());
    }
}

function selectedCategories() {
    return [...elements.categoryOptions.querySelectorAll('input[name="category"]:checked')]
        .map(input => input.value);
}

function selectedImportance() {
    return document.querySelector('input[name="importance"]:checked')?.value || "normal";
}

function currentQuery({ limit = INITIAL_LIMIT, offset = 0 } = {}) {
    const params = new URLSearchParams({ limit: String(limit), offset: String(offset) });
    if (elements.search.value.trim()) params.set("q", elements.search.value.trim());
    if (elements.prefecture.value) params.set("prefecture", elements.prefecture.value);
    if (elements.favoritePrefecture?.value) {
        params.set("favorite_prefecture", elements.favoritePrefecture.value);
    }
    for (const category of selectedCategories()) params.append("category", category);
    params.set("importance", selectedImportance());
    if (elements.days.value !== "0") params.set("days", elements.days.value);
    if (elements.mappedOnly.checked) params.set("mapped_only", "1");
    if (elements.boundsOnly.checked) {
        const bounds = map.getBounds();
        params.set("north", bounds.getNorth().toFixed(6));
        params.set("south", bounds.getSouth().toFixed(6));
        params.set("east", bounds.getEast().toFixed(6));
        params.set("west", bounds.getWest().toFixed(6));
        params.set("mapped_only", "1");
    }
    return params;
}

function normalizeStoryTitle(value) {
    let text = String(value || "").normalize("NFKC").toLowerCase();
    // 末尾の媒体名だけを除き、数字表現と記号の差を吸収する。
    text = text.replace(/\s+[-–—｜|]\s+[^-–—｜|]{1,50}$/u, "");
    text = text.replace(/\d+/g, "0");
    text = text.replace(/[\s　!！?？。、,，・:：;；"'“”‘’()（）\[\]【】<>＜＞…‥⇒→←]/g, "");
    return text;
}

function storyBigrams(value) {
    const result = new Set();
    for (let index = 0; index < value.length - 1; index += 1) {
        result.add(value.slice(index, index + 2));
    }
    return result;
}

function storyTitleSimilarity(leftTitle, rightTitle) {
    const left = normalizeStoryTitle(leftTitle);
    const right = normalizeStoryTitle(rightTitle);
    if (!left || !right) return 0;
    if (left === right) return 1;

    const shorter = left.length <= right.length ? left : right;
    const longer = left.length > right.length ? left : right;
    if (shorter.length >= 20 && longer.includes(shorter)) {
        return Math.max(0.82, shorter.length / longer.length);
    }

    const leftSet = storyBigrams(left);
    const rightSet = storyBigrams(right);
    if (!leftSet.size || !rightSet.size) return 0;
    let shared = 0;
    for (const gram of leftSet) {
        if (rightSet.has(gram)) shared += 1;
    }
    return (2 * shared) / (leftSet.size + rightSet.size);
}

function storyTimestamp(item) {
    const value = item.published_at || item.fetched_at;
    const timestamp = value ? new Date(value).getTime() : NaN;
    return Number.isFinite(timestamp) ? timestamp : null;
}

function storyTimesAreClose(left, right) {
    const leftTime = storyTimestamp(left);
    const rightTime = storyTimestamp(right);
    if (leftTime === null || rightTime === null) return true;
    return Math.abs(leftTime - rightTime) <= 36 * 60 * 60 * 1000;
}

function storyLocationKey(item) {
    const prefecture = String(item.prefecture || "").trim();
    const municipality = String(item.municipality || "").trim();
    const address = String(item.address || "").trim();
    // 市区町村が分かる記事は市区町村単位、分からない記事は県単位で候補を分ける。
    return municipality
        ? `${prefecture}|${municipality}`
        : `${prefecture}|${address || "位置不明"}`;
}

function articlesDescribeSameStory(left, right) {
    if (String(left.category || "") !== String(right.category || "")) return false;
    if (storyLocationKey(left) !== storyLocationKey(right)) return false;
    if (!storyTimesAreClose(left, right)) return false;

    const hasMunicipality = Boolean(left.municipality && right.municipality);
    const threshold = hasMunicipality ? 0.52 : 0.72;
    return storyTitleSimilarity(left.title, right.title) >= threshold;
}

function groupRelatedArticles(items) {
    const buckets = new Map();
    const groups = [];

    for (const item of items) {
        const bucketKey = `${storyLocationKey(item)}|${String(item.category || "その他")}`;
        if (!buckets.has(bucketKey)) buckets.set(bucketKey, []);
        const candidateGroups = buckets.get(bucketKey);

        // 代表記事だけでなく、既に入った関連記事とも比較して表現違いを連鎖的にまとめる。
        let matchedGroup = null;
        for (const group of candidateGroups) {
            if (group.articles.some(article => articlesDescribeSameStory(article, item))) {
                matchedGroup = group;
                break;
            }
        }

        if (matchedGroup) {
            matchedGroup.articles.push(item);
        } else {
            const group = { representative: item, articles: [item] };
            candidateGroups.push(group);
            groups.push(group);
        }
    }

    return groups.map(group => {
        const related = [...group.articles].sort((left, right) => {
            const leftTime = storyTimestamp(left) || 0;
            const rightTime = storyTimestamp(right) || 0;
            return rightTime - leftTime || Number(right.id) - Number(left.id);
        });
        const representative = related[0] || group.representative;
        return {
            ...representative,
            related_count: related.length,
            related_articles: related.map(article => ({
                id: article.id,
                title: article.title,
                article_url: article.article_url,
                source_name: article.source_name,
                published_at: article.published_at,
                fetched_at: article.fetched_at,
                category: article.category,
            })),
            member_ids: related.map(article => article.id),
        };
    });
}

function popupHtml(item) {
    const related = Array.isArray(item.related_articles) ? item.related_articles : [];
    if (related.length > 1) {
        const visibleItems = related.slice(0, 6);
        const links = visibleItems.map(article => `
            <li class="group-popup-item">
                <span>${escapeHtml(article.source_name || "ニュース")}・${escapeHtml(formatDate(article.published_at || article.fetched_at))}</span>
                <a href="${escapeHtml(article.article_url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(article.title)}</a>
            </li>`).join("");
        const remaining = related.length - visibleItems.length;
        return `<div class="popup-content grouped-popup">
            <strong>${escapeHtml(item.title)}</strong>
            <p>📍 ${escapeHtml(item.address || item.prefecture || "場所不明")}</p>
            <p><b>関連記事 ${related.length}件</b></p>
            <ul>${links}</ul>
            ${remaining > 0 ? `<p class="group-popup-more">ほか${remaining}件</p>` : ""}
        </div>`;
    }

    return `<div class="popup-content">
        <strong>${escapeHtml(item.title)}</strong>
        <p>${escapeHtml(item.address || item.prefecture || "場所不明")}</p>
        <p>${escapeHtml(item.category)}・${escapeHtml(formatDate(item.published_at))}</p>
        <a href="${escapeHtml(item.article_url)}" target="_blank" rel="noopener noreferrer">記事を開く →</a>
    </div>`;
}

function groupedPopupHtml(items) {
    const first = items[0];
    const location = first.address || first.prefecture || "場所不明";
    const visibleItems = items.slice(0, 8);
    const links = visibleItems.map(item => {
        const relatedCount = Number(item.related_count) || 1;
        const relatedLabel = relatedCount > 1 ? `・関連記事${relatedCount}件` : "";
        return `
        <li class="group-popup-item">
            <span>${escapeHtml(item.category)}・${escapeHtml(formatDate(item.published_at))}${escapeHtml(relatedLabel)}</span>
            <a href="${escapeHtml(item.article_url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(item.title)}</a>
        </li>`;
    }).join("");
    const remaining = items.length - visibleItems.length;

    return `<div class="popup-content grouped-popup">
        <strong>📍 ${escapeHtml(location)}（${items.length}件の出来事）</strong>
        <ul>${links}</ul>
        ${remaining > 0 ? `<p class="group-popup-more">ほか${remaining}件は下のニュース一覧から確認できます</p>` : ""}
    </div>`;
}

function coordinateGroupKey(item) {
    // 同じ代表座標に保存された記事を1本のピンへまとめる。
    // 小数第5位まで丸めるため、約1m以内の誤差も同じ地点として扱う。
    return `${Number(item.latitude).toFixed(5)},${Number(item.longitude).toFixed(5)}`;
}

function markerIcon(category) {
    const meta = categoryMeta(category);
    return L.divIcon({
        className: "news-pin-wrapper",
        html: `<span class="news-pin ${meta.pin}" aria-hidden="true"></span>`,
        iconSize: [30, 30], iconAnchor: [15, 29], popupAnchor: [0, -26],
    });
}

function groupedMarkerIcon(category, count) {
    const meta = categoryMeta(category);
    return L.divIcon({
        className: "news-pin-wrapper grouped-pin-wrapper",
        html: `<span class="news-pin ${meta.pin}" aria-hidden="true"></span><span class="grouped-pin-count">${count > 99 ? "99+" : count}</span>`,
        iconSize: [38, 38], iconAnchor: [15, 29], popupAnchor: [0, -27],
    });
}

function focusNews(id) {
    document.querySelectorAll(".news-item.active").forEach(node => node.classList.remove("active"));
    document.querySelector(`[data-news-id="${id}"]`)?.classList.add("active");
    const marker = state.markers.get(id);
    if (marker) {
        if (state.mapMode === "heat") {
            state.mapMode = "pins";
            const pinsRadio = document.querySelector('input[name="map-mode"][value="pins"]');
            if (pinsRadio) pinsRadio.checked = true;
            applyMapMode();
        }
        markerCluster.zoomToShowLayer(marker, () => {
            map.setView(marker.getLatLng(), Math.max(map.getZoom(), 13));
            marker.openPopup();
        });
    }
}

function createNewsCard(item) {
    const hasLocation = Number.isFinite(item.latitude) && Number.isFinite(item.longitude);
    const location = item.address || item.prefecture || "位置情報なし";
    const meta = categoryMeta(item.category);
    const autoSummaryLines = Array.isArray(item.auto_summary) ? item.auto_summary.filter(Boolean).slice(0, 3) : [];
    const autoSummary = autoSummaryLines.length
        ? `<div class="auto-summary"><strong>自動要約（ローカル処理）</strong><ul>${autoSummaryLines.map(line => `<li>${escapeHtml(line)}</li>`).join("")}</ul></div>`
        : "";
    // 自動要約と元概要を同時に並べず、同じ内容が二重に見えないようにする。
    const summary = !autoSummaryLines.length && item.summary
        ? `<div class="summary-wrap">
               <p class="news-summary is-collapsed">${escapeHtml(item.summary)}</p>
               <button class="summary-toggle" type="button" aria-expanded="false">概要をもっと見る</button>
           </div>`
        : "";
    const relatedArticles = Array.isArray(item.related_articles) ? item.related_articles : [];
    const relatedCount = Number(item.related_count) || relatedArticles.length || 1;
    const relatedBadge = relatedCount > 1
        ? `<span class="related-badge">関連記事 ${relatedCount}件</span>`
        : "";
    const relatedPanel = relatedCount > 1
        ? `<div class="related-wrap">
               <button class="related-toggle" type="button" aria-expanded="false">関連記事を見る（${relatedCount}件）</button>
               <div class="related-articles" hidden>
                   <ul>${relatedArticles.map(article => `
                       <li class="related-article-item">
                           <span>${escapeHtml(article.source_name || "ニュース")}・${escapeHtml(formatDate(article.published_at || article.fetched_at))}</span>
                           <a href="${escapeHtml(article.article_url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(article.title)}</a>
                       </li>`).join("")}</ul>
               </div>
           </div>`
        : "";

    return `<article class="news-item" data-news-id="${item.id}" tabindex="0">
        <div class="news-meta">
            <span class="category-badge"><span class="category-dot" style="background:${meta.color}"></span>${escapeHtml(item.category)}</span>
            ${isNewArticle(item) ? '<span class="new-badge">NEW</span>' : ''}
            ${relatedBadge}
            <span>${escapeHtml(formatDate(item.published_at))}</span>
            <span>${escapeHtml(item.source_name)}</span>
        </div>
        <h3>${escapeHtml(item.title)}</h3>
        ${autoSummary}
        ${summary}
        <p class="news-location">${hasLocation ? "📍" : "○"} ${escapeHtml(location)}</p>
        ${relatedPanel}
        <a class="news-link" href="${escapeHtml(item.article_url)}" target="_blank" rel="noopener noreferrer">${relatedCount > 1 ? "代表記事を読む" : "元記事を読む"}</a>
    </article>`;
}

function bindVisibleCards() {
    elements.list.querySelectorAll(".news-item:not([data-bound])").forEach(card => {
        card.dataset.bound = "1";
        const id = Number(card.dataset.newsId);

        card.addEventListener("click", event => {
            if (event.target.closest("button, a")) return;
            focusNews(id);
        });
        card.addEventListener("keydown", event => {
            if ((event.key === "Enter" || event.key === " ") && !event.target.closest("button, a")) {
                focusNews(id);
            }
        });

        const toggle = card.querySelector(".summary-toggle");
        const summary = card.querySelector(".news-summary");
        if (toggle && summary) {
            toggle.addEventListener("click", event => {
                event.stopPropagation();
                const expanded = toggle.getAttribute("aria-expanded") === "true";
                toggle.setAttribute("aria-expanded", String(!expanded));
                summary.classList.toggle("is-collapsed", expanded);
                toggle.textContent = expanded ? "概要をもっと見る" : "概要を閉じる";
            });
        }

        const relatedToggle = card.querySelector(".related-toggle");
        const relatedPanel = card.querySelector(".related-articles");
        if (relatedToggle && relatedPanel) {
            relatedToggle.addEventListener("click", event => {
                event.stopPropagation();
                const expanded = relatedToggle.getAttribute("aria-expanded") === "true";
                relatedToggle.setAttribute("aria-expanded", String(!expanded));
                relatedPanel.hidden = expanded;
                const count = card.querySelectorAll(".related-article-item").length;
                relatedToggle.textContent = expanded ? `関連記事を見る（${count}件）` : "関連記事を閉じる";
            });
        }
    });
}

function renderNewsList() {
    const visible = state.items.slice(0, state.visibleListCount);
    elements.list.innerHTML = visible.map(createNewsCard).join("");
    bindVisibleCards();

    const canRevealLocal = state.visibleListCount < state.items.length;
    elements.loadMore.hidden = !(canRevealLocal || state.apiHasMore);
    elements.loadMore.textContent = canRevealLocal ? "さらに20件見る" : "さらにニュースを取得";
}

function rebuildMarkers(items) {
    // Safariで地図アニメーション中にクラスターを更新すると例外が出るため停止してから再構築する。
    map.stop();
    markerCluster.clearLayers();
    state.markers.clear();
    state.mappedStoryCount = 0;
    state.heatPoints = [];
    const markerBatch = [];
    const groups = new Map();

    for (const item of items) {
        const hasLocation = Number.isFinite(item.latitude) && Number.isFinite(item.longitude);
        if (!hasLocation) continue;
        state.heatPoints.push([item.latitude, item.longitude, 1]);
        state.mappedStoryCount += 1;
        const key = coordinateGroupKey(item);
        if (!groups.has(key)) groups.set(key, []);
        groups.get(key).push(item);
    }

    for (const groupItems of groups.values()) {
        // APIは新しい順なので、先頭記事のカテゴリを代表色にする。
        const first = groupItems[0];
        const isGrouped = groupItems.length > 1;
        const icon = isGrouped
            ? groupedMarkerIcon(first.category, groupItems.length)
            : markerIcon(first.category);
        const popup = isGrouped ? groupedPopupHtml(groupItems) : popupHtml(first);

        const marker = L.marker([first.latitude, first.longitude], { icon }).bindPopup(popup, {
            maxWidth: isGrouped || Number(first.related_count) > 1 ? 360 : 280,
        });

        marker.on("click", () => {
            // ポップアップの自動パンで moveend が発生しても、
            // 表示範囲フィルターが直ちに再取得してポップアップを消さないようにする。
            pauseBoundsReload(1400);
            document.querySelectorAll(".news-item.active").forEach(node => node.classList.remove("active"));
            document.querySelector(`[data-news-id="${first.id}"]`)?.classList.add("active");
        });

        for (const item of groupItems) {
            const memberIds = Array.isArray(item.member_ids) && item.member_ids.length ? item.member_ids : [item.id];
            for (const memberId of memberIds) state.markers.set(memberId, marker);
        }
        markerBatch.push(marker);
    }

    if (markerBatch.length) markerCluster.addLayers(markerBatch);
    if (heatLayer) heatLayer.setLatLngs(state.heatPoints);
    applyMapMode();
}

function applyMapMode() {
    const wantsHeat = state.mapMode === "heat" && heatLayer;
    if (wantsHeat) {
        if (map.hasLayer(markerCluster)) map.removeLayer(markerCluster);
        if (!map.hasLayer(heatLayer)) heatLayer.addTo(map);
    } else {
        if (heatLayer && map.hasLayer(heatLayer)) map.removeLayer(heatLayer);
        if (!map.hasLayer(markerCluster)) map.addLayer(markerCluster);
    }
    if (elements.mapCount) {
        const suffix = wantsHeat ? "件を密度表示" : "件表示";
        elements.mapCount.textContent = `${state.mappedStoryCount.toLocaleString("ja-JP")}${suffix}`;
    }
}

function updateCounts() {
    elements.resultCount.textContent = `${state.total.toLocaleString("ja-JP")}記事中 ${Math.min(state.visibleListCount, state.items.length).toLocaleString("ja-JP")}件の出来事を表示`;
    applyMapMode();
    elements.empty.hidden = state.items.length !== 0;
}

async function loadNews({ appendApi = false, silent = false } = {}) {
    if (state.loading) return;
    state.loading = true;
    if (!silent) elements.loading.hidden = false;
    elements.empty.hidden = true;
    elements.loadMore.disabled = true;

    const offset = appendApi ? state.rawItems.length : 0;
    const limit = appendApi ? API_LOAD_MORE_LIMIT : INITIAL_LIMIT;

    try {
        const data = await fetchJson(`/api/news?${currentQuery({ limit, offset }).toString()}`);
        if (appendApi) {
            const knownIds = new Set(state.rawItems.map(item => item.id));
            state.rawItems.push(...data.items.filter(item => !knownIds.has(item.id)));
        } else {
            const previousNewestId = state.lastNewestId;
            state.rawItems = data.items;
            state.visibleListCount = LIST_INITIAL_COUNT;
            state.lastNewestId = data.items[0]?.id ?? null;

            if (silent && previousNewestId && state.lastNewestId && previousNewestId !== state.lastNewestId) {
                const previousIndex = data.items.findIndex(item => item.id === previousNewestId);
                const newCount = previousIndex >= 0 ? previousIndex : 1;
                elements.liveMessage.textContent = "新着ニュースを地図へ反映しました";
                elements.realtimeStatus.textContent = "● 新着反映済み";
                if (elements.newNotice && elements.newNoticeText) {
                    elements.newNoticeText.textContent = `新しいニュースを${newCount}件反映しました`;
                    elements.newNotice.hidden = false;
                }
                setTimeout(() => loadStatus(), 2500);
            }
        }

        state.items = groupRelatedArticles(state.rawItems);
        state.total = data.total;
        state.apiHasMore = data.has_more;
        rebuildMarkers(state.items);
        renderNewsList();
        updateCounts();

        if (!appendApi && !state.fittedInitialBounds && !elements.boundsOnly.checked && state.mappedStoryCount > 0) {
            const bounds = markerCluster.getBounds();
            if (bounds.isValid()) {
                state.fittedInitialBounds = true;
                map.fitBounds(bounds, { padding: [30, 30], maxZoom: 8 });
            }
        }
    } catch (error) {
        console.error(error);
        if (!silent) {
            elements.list.innerHTML = `<div class="state-message">${escapeHtml(error.message || "ニュースの取得に失敗しました。")}</div>`;
        }
    } finally {
        state.loading = false;
        elements.loading.hidden = true;
        elements.loadMore.disabled = false;
    }
}

async function revealMore() {
    if (state.visibleListCount < state.items.length) {
        state.visibleListCount = Math.min(state.visibleListCount + LIST_STEP, state.items.length);
        renderNewsList();
        updateCounts();
        return;
    }

    if (state.apiHasMore) {
        const previousVisible = state.visibleListCount;
        await loadNews({ appendApi: true });
        state.visibleListCount = Math.min(previousVisible + LIST_STEP, state.items.length);
        renderNewsList();
        updateCounts();
    }
}

function showCurrentLocation() {
    if (!elements.currentLocation) return;
    if (!("geolocation" in navigator)) {
        alert("この端末では現在地機能を利用できません。");
        return;
    }

    const originalText = elements.currentLocation.innerHTML;
    elements.currentLocation.disabled = true;
    elements.currentLocation.innerHTML = "<span aria-hidden=\"true\">…</span> 取得中";

    navigator.geolocation.getCurrentPosition(
        position => {
            const latlng = L.latLng(position.coords.latitude, position.coords.longitude);
            const accuracy = Math.max(Number(position.coords.accuracy) || 0, 20);

            if (!JAPAN_BOUNDS.contains(latlng)) {
                alert("現在地が日本の表示範囲外です。");
                return;
            }

            if (state.currentLocationMarker) map.removeLayer(state.currentLocationMarker);
            if (state.currentLocationAccuracy) map.removeLayer(state.currentLocationAccuracy);

            state.currentLocationAccuracy = L.circle(latlng, {
                radius: accuracy,
                color: "#1e5eff",
                weight: 1,
                fillColor: "#1e5eff",
                fillOpacity: 0.12,
                interactive: false,
            }).addTo(map);

            state.currentLocationMarker = L.circleMarker(latlng, {
                radius: 8,
                color: "#ffffff",
                weight: 3,
                fillColor: "#1e5eff",
                fillOpacity: 1,
            }).addTo(map).bindPopup(`現在地<br><small>精度：約${Math.round(accuracy)}m</small>`);

            map.setView(latlng, 14, { animate: true });
            state.currentLocationMarker.openPopup();
            elements.currentLocation.disabled = false;
            elements.currentLocation.innerHTML = originalText;
        },
        error => {
            const messages = {
                1: "現在地の利用が許可されていません。ブラウザの位置情報設定を確認してください。",
                2: "現在地を取得できませんでした。電波状況を確認してください。",
                3: "現在地の取得がタイムアウトしました。もう一度お試しください。",
            };
            alert(messages[error.code] || "現在地を取得できませんでした。");
            elements.currentLocation.disabled = false;
            elements.currentLocation.innerHTML = originalText;
        },
        { enableHighAccuracy: true, timeout: 12000, maximumAge: 60000 },
    );

    // 成功・失敗のどちらでもボタンを戻す。
    const restoreButton = () => {
        elements.currentLocation.disabled = false;
        elements.currentLocation.innerHTML = originalText;
    };
    const timer = setInterval(() => {
        if (!elements.currentLocation.disabled) {
            clearInterval(timer);
            return;
        }
    }, 1000);
    setTimeout(restoreButton, 12500);
}

function scheduleLoad() {
    clearTimeout(state.debounceTimer);
    state.debounceTimer = setTimeout(() => loadNews(), 350);
}

function pauseBoundsReload(milliseconds = 1200) {
    state.mapReloadPauseUntil = Math.max(
        state.mapReloadPauseUntil,
        Date.now() + milliseconds,
    );
    clearTimeout(state.mapTimer);
}

function scheduleMapLoad() {
    if (!elements.boundsOnly || !elements.boundsOnly.checked) return;

    // ピンのポップアップ表示中は、地図の自動パンで発生した moveend を保留する。
    // ここでマーカーを再構築すると、開いたニュース一覧が一瞬で閉じてしまう。
    if (state.popupOpen) {
        state.pendingBoundsRefresh = true;
        clearTimeout(state.mapTimer);
        return;
    }

    const remainingPause = Math.max(0, state.mapReloadPauseUntil - Date.now());
    clearTimeout(state.mapTimer);
    state.mapTimer = setTimeout(() => {
        if (state.popupOpen) {
            state.pendingBoundsRefresh = true;
            return;
        }
        if (state.loading) {
            state.pendingBoundsRefresh = true;
            state.mapTimer = setTimeout(scheduleMapLoad, 500);
            return;
        }
        if (Date.now() < state.mapReloadPauseUntil) {
            scheduleMapLoad();
            return;
        }
        state.pendingBoundsRefresh = false;
        loadNews();
    }, Math.max(450, remainingPause + 80));
}

function startScreenRefresh() {
    clearInterval(state.screenRefreshTimer);
    state.screenRefreshTimer = setInterval(async () => {
        if (document.hidden || state.loading) return;
        // 読んでいるポップアップを60秒更新で閉じない。
        const tasks = [loadStatus()];
        if (!state.popupOpen) tasks.push(loadNews({ silent: true }));
        await Promise.allSettled(tasks);
    }, SCREEN_REFRESH_MS);
}

elements.search?.addEventListener("input", scheduleLoad);
elements.prefecture?.addEventListener("change", () => loadNews());
elements.favoritePrefecture?.addEventListener("change", () => {
    const value = elements.favoritePrefecture.value;
    storeFavorite(value);
    elements.favoritePrefecture.classList.toggle("has-favorite", Boolean(value));
    state.fittedInitialBounds = false;
    loadNews();
});
elements.days?.addEventListener("change", () => loadNews());
elements.mappedOnly?.addEventListener("change", () => loadNews());
elements.boundsOnly?.addEventListener("change", () => loadNews());
elements.loadMore?.addEventListener("click", revealMore);
elements.currentLocation?.addEventListener("click", showCurrentLocation);
elements.manualRefresh?.addEventListener("click", async () => {
    elements.manualRefresh.disabled = true;
    elements.manualRefresh.textContent = "更新中...";
    await Promise.allSettled([loadStatus(), loadRankings(), loadNews()]);
    elements.manualRefresh.disabled = false;
    elements.manualRefresh.textContent = "画面を今すぐ更新";
});
document.querySelectorAll('input[name="importance"]').forEach(input => input.addEventListener("change", () => loadNews()));
markerCluster.on("clusterclick", () => {
    // クラスターを押した直後のズームでは、アニメーション終了まで再取得を待つ。
    pauseBoundsReload(1400);
});

map.on("popupopen", () => {
    state.popupOpen = true;
    clearTimeout(state.mapTimer);
});

map.on("popupclose", () => {
    state.popupOpen = false;
    if (state.pendingBoundsRefresh && elements.boundsOnly?.checked) {
        state.pendingBoundsRefresh = false;
        scheduleMapLoad();
    }
});

map.on("moveend", scheduleMapLoad);
document.querySelectorAll('input[name="map-mode"]').forEach(input => {
    input.addEventListener("change", () => {
        state.mapMode = input.value === "heat" ? "heat" : "pins";
        if (state.mapMode === "heat" && !heatLayer) {
            console.warn("Leaflet.heatを読み込めなかったため、ピン表示を継続します。");
            state.mapMode = "pins";
            document.querySelector('input[name="map-mode"][value="pins"]')?.click();
            return;
        }
        applyMapMode();
    });
});

elements.reset?.addEventListener("click", () => {
    elements.search.value = "";
    elements.prefecture.value = "";
    elements.days.value = "7";
    elements.mappedOnly.checked = false;
    if (elements.boundsOnly) elements.boundsOnly.checked = false;
    const normalImportance = document.querySelector('input[name="importance"][value="normal"]');
    if (normalImportance) normalImportance.checked = true;
    elements.categoryOptions.querySelectorAll('input[name="category"]').forEach(input => {
        input.checked = DEFAULT_CATEGORIES.has(input.value);
    });
    state.fittedInitialBounds = false;
    map.setView([36.2048, 138.2529], 5);
    loadNews();
});

document.addEventListener("visibilitychange", () => {
    if (!document.hidden) Promise.allSettled([loadStatus(), loadNews({ silent: true })]);
});

if (elements.newNoticeClose && elements.newNotice) {
    elements.newNoticeClose.addEventListener("click", () => {
        elements.newNotice.hidden = true;
    });
}

(async function initialize() {
    await Promise.allSettled([loadStatus(), loadFilters()]);
    await Promise.allSettled([loadNews(), loadRankings()]);
    startScreenRefresh();
})();
