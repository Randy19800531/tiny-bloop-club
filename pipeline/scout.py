"""Trend scout: finds what kids' short videos are most viewed RIGHT NOW (views per day over the last
two weeks, made-for-kids only) and turns that into generic, original THEMES.
Only topics and formats are borrowed - never titles, characters, songs, or footage."""
import json
import re
from datetime import datetime, timedelta

import requests

from . import vocab
from .common import DATA, TRENDS_FILE, claude, extract_json, load_json, log, now, save_json
from .safety import denied_terms

YT = "https://www.googleapis.com/youtube/v3"


def _seconds(iso):
    m = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return 10 ** 6
    h, mi, s = (int(x or 0) for x in m.groups())
    return h * 3600 + mi * 60 + s


def parse_videos(items, top_n, now_dt=None):
    """Turn videos.list items into ranked rows. Pure function, unit-tested offline."""
    now_dt = now_dt or now()
    rows, loose = [], []
    for v in items:
        dur = _seconds(v.get("contentDetails", {}).get("duration"))
        if dur > 61:
            continue
        try:
            pub = datetime.fromisoformat(v["snippet"]["publishedAt"].replace("Z", "+00:00"))
        except (KeyError, ValueError):
            continue
        views = int(v.get("statistics", {}).get("viewCount", 0))
        age = max(0.5, (now_dt - pub).total_seconds() / 86400)
        row = {"title": v["snippet"].get("title", ""), "views": views, "views_per_day": round(views / age),
               "age_days": round(age, 1), "seconds": dur}
        loose.append(row)
        if v.get("status", {}).get("madeForKids") is True:
            rows.append(row)
    chosen = rows or loose
    chosen.sort(key=lambda r: r["views_per_day"], reverse=True)
    return chosen[:top_n]


def fetch_popular(cfg, key):
    t = cfg["trends"]
    after = (now() - timedelta(days=t["lookback_days"])).strftime("%Y-%m-%dT%H:%M:%SZ")
    qs = t["queries"]
    start = now().timetuple().tm_yday % len(qs)
    queries = [qs[(start + i) % len(qs)] for i in range(min(4, len(qs)))]   # rotate daily; ~400 quota units
    ids = []
    for q in queries:
        r = requests.get(f"{YT}/search", timeout=30, params={
            "part": "id", "q": q, "type": "video", "videoDuration": "short", "order": "viewCount",
            "publishedAfter": after, "regionCode": cfg["channel"]["region"], "relevanceLanguage": "en",
            "safeSearch": "strict", "maxResults": 20, "key": key})
        r.raise_for_status()
        ids += [i["id"]["videoId"] for i in r.json().get("items", []) if i.get("id", {}).get("videoId")]
    ids = list(dict.fromkeys(ids))[:50]
    if not ids:
        raise RuntimeError("search returned no videos")
    r = requests.get(f"{YT}/videos", timeout=30, params={
        "part": "snippet,statistics,contentDetails,status", "id": ",".join(ids), "key": key})
    r.raise_for_status()
    return parse_videos(r.json().get("items", []), t["top_n"])


DIGEST_SYSTEM = f"""You analyse which educational short videos for children aged 4-6 are currently most popular.
You receive titles and views-per-day of popular videos. Produce 6-8 GENERIC theme ideas that capture the topic and \
teaching format behind what is trending, so we can make our OWN original videos.
Hard rules:
- NEVER include any brand, character, channel, song, or person name that appears in the titles.
- Each theme must be makeable using ONLY these picture icons: {', '.join(vocab.ICONS)} and these colours: \
{', '.join(vocab.COLORS)}. Map trending subjects to the closest available icons (e.g. a dinosaur trend can become \
'big and small friends' using duck/fish/cat).
- Each theme must be calm, positive and educational (counting, colours, shapes, patterns, opposites, simple songs).
Reply with JSON only: an array of {{"theme": "...", "why": "...", "format": "count|color|compare|pattern|show|sing"}}"""


def digest(rows, cfg):
    payload = [{"title": r["title"], "views_per_day": r["views_per_day"]} for r in rows]
    reply = claude(DIGEST_SYSTEM, json.dumps(payload, ensure_ascii=False), cfg["ai"]["model"],
                   max_tokens=1500, temperature=0.4)
    themes = extract_json(reply)
    clean = []
    for th in themes:
        if isinstance(th, dict) and th.get("theme") and not denied_terms([th["theme"], th.get("why", "")]):
            clean.append({"theme": th["theme"][:90], "why": th.get("why", "")[:200],
                          "format": th.get("format", "show")})
    if not clean:
        raise RuntimeError("no usable themes after filtering")
    return clean


def get_trends(cfg, force=False, offline=False):
    import os
    cached = load_json(TRENDS_FILE, None)
    if cached and not force:
        try:
            age = now() - datetime.fromisoformat(cached["fetched"])
            if age < timedelta(days=cfg["trends"]["refresh_days"]) and cached.get("themes"):
                return cached["themes"]
        except (KeyError, ValueError):
            pass
    key = os.environ.get("YOUTUBE_API_KEY")
    if not offline and key:
        try:
            rows = fetch_popular(cfg, key)
            themes = digest(rows, cfg)
            save_json(TRENDS_FILE, {"fetched": now().isoformat(), "source": "youtube", "themes": themes,
                                    "top_views_per_day": [r["views_per_day"] for r in rows[:10]]})
            log.info("trend scan ok: %d themes from %d popular videos", len(themes), len(rows))
            return themes
        except Exception as e:  # noqa: BLE001
            log.warning("trend scan failed (%s); falling back", e)
    elif not key:
        log.warning("YOUTUBE_API_KEY not set; using cached/evergreen themes")
    if cached and cached.get("themes"):
        return cached["themes"]
    return load_json(DATA / "seed_themes.json", [])
