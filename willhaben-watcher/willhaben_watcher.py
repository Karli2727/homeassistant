#!/usr/bin/env python3
"""Flexibler Willhaben-Watcher für Pi-Nexus mit Steuerung über Home-Assistant-Helper."""

import argparse
from datetime import datetime, timedelta, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_HA_BASE_URL = "http://127.0.0.1:8123/api"
DEFAULT_NOTIFY_SERVICE = "notify/mobile_app_karl_s_s26"
BASE_SEARCH_URL = "https://www.willhaben.at/iad/kaufen-und-verkaufen/marktplatz"
LOCK_PATH = Path("/tmp/willhaben_watcher.lock")
MAX_LOG_BYTES = 512 * 1024
TRIM_LOG_BYTES = 100 * 1024
MAX_SEEN_IDS = 300
MAX_PUSHED_IDS = 500
MAX_RECENT_NEW = 60
MAX_RECENT_REJECTED = 50
MAX_DETAIL_CHECKS_PER_RUN = 8
QUERY_TTL_DAYS = 14
DEFAULT_FEED_JSON_PATH = Path("/home/pi/homeassistant/www/willhaben_feed.json")
DEFAULT_TRIAGE_JSON_PATH = Path("/home/pi/homeassistant/www/willhaben_triage.json")

try:
    import deal_agent
except ImportError:
    deal_agent = None

try:
    import ebay_client
except ImportError:
    ebay_client = None

HTTP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "de-AT,de;q=0.9,en;q=0.8",
}


def load_config() -> dict[str, str]:
    """Lädt Konfiguration aus .env neben dem Skript und os.environ."""
    cfg: dict[str, str] = {}
    env_file = Path(__file__).with_name(".env")
    if env_file.exists():
        for raw_line in env_file.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            cfg[key.strip()] = val.strip().strip('"').strip("'")

    for key in (
        "HA_BASE_URL",
        "HA_TOKEN",
        "NOTIFY_SERVICE",
        "GEMINI_API_KEY",
        "GEMINI_MODEL",
        "EBAY_CLIENT_ID",
        "EBAY_CLIENT_SECRET",
        "EBAY_INTERVAL_MIN",
    ):
        if key in os.environ and os.environ[key]:
            cfg[key] = os.environ[key]

    cfg.setdefault("HA_BASE_URL", DEFAULT_HA_BASE_URL)
    cfg.setdefault("NOTIFY_SERVICE", DEFAULT_NOTIFY_SERVICE)
    cfg.setdefault("GEMINI_MODEL", "gemini-2.5-flash")
    cfg.setdefault("EBAY_INTERVAL_MIN", "10")
    return cfg


def rotate_log(log_path: Path) -> None:
    """Kürzt watcher.log auf die letzten ~100 KB, sobald sie > 512 KB ist."""
    try:
        if not log_path.exists() or log_path.stat().st_size <= MAX_LOG_BYTES:
            return
        data = log_path.read_bytes()[-TRIM_LOG_BYTES:]
        nl = data.find(b"\n")
        if nl != -1:
            data = data[nl + 1 :]
        log_path.write_bytes(data)
    except OSError:
        pass


def ha_request(
    base_url: str, token: str, path: str, payload: dict | None = None, method: str | None = None
) -> dict:
    """Führt einen Home-Assistant-API-Request aus."""
    url = f"{base_url.rstrip('/')}/{path.lstrip('/')}"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
    }
    data = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=15) as resp:
        raw = resp.read().decode("utf-8")
        return json.loads(raw) if raw.strip() else {}


def parse_price_number(val: str) -> float | None:
    """Parst Preisstrings wie '250', '250.50' oder '250,50'."""
    try:
        return float(val.replace(",", "."))
    except ValueError:
        return None


def parse_query(raw: str) -> dict | None:
    """Parst einen flexiblen Suchstring oder eine komplette Willhaben-URL."""
    if not raw:
        return None
    cleaned = raw.strip()
    if not cleaned or cleaned.lower() in ("unknown", "unavailable", "none"):
        return None

    norm_key = re.sub(r"\s+", " ", cleaned).lower()

    # Optionale KI-Kriterienregel nach "||" abtrennen
    ai_rule = ""
    if "||" in cleaned:
        cleaned, ai_rule_raw = cleaned.split("||", 1)
        cleaned = cleaned.strip()
        ai_rule = ai_rule_raw.strip()
        if not cleaned:
            return None

    # Modus A: Komplette Willhaben-URL (optional mit "| -wort1 -wort2")
    if cleaned.startswith(("http://", "https://")):
        url_part = cleaned
        excludes: list[str] = []
        if "|" in cleaned:
            left, right = cleaned.split("|", 1)
            url_part = left.strip()
            excludes = [m.lower() for m in re.findall(r"(?:^|\s)-([^\s]+)", right)]

        parts = urllib.parse.urlsplit(url_part)
        if "willhaben.at" not in parts.netloc.lower():
            return None

        params = [
            (k, v)
            for k, v in urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
            if k not in ("sort", "rows")
        ]
        params.extend([("sort", "1"), ("rows", "30")])
        search_url = urllib.parse.urlunsplit(
            (parts.scheme, parts.netloc, parts.path, urllib.parse.urlencode(params), "")
        )

        kw_val = next((v for k, v in params if k == "keyword" and v.strip()), "")
        min_price = next(
            (parse_price_number(v) for k, v in params if k == "PRICE_FROM" and v.strip()), None
        )
        max_price = next(
            (parse_price_number(v) for k, v in params if k == "PRICE_TO" and v.strip()), None
        )

        if kw_val:
            label = kw_val.strip()
        else:
            segs = [s for s in parts.path.split("/") if s and s != "iad"]
            label = segs[-1].replace("-", " ").title() if segs else "Willhaben-URL"
        if len(label) > 50:
            label = label[:47] + "..."

        return {
            "raw": raw.strip(),
            "norm_key": norm_key,
            "label": label,
            "search_url": search_url,
            "excludes": excludes,
            "min_price": min_price,
            "max_price": max_price,
            "ai_rule": ai_rule,
            "evaluator": "",
            "min_score": 7,
        }

    # Modus B: Smart-Keyword-Syntax
    excludes = [m.lower() for m in re.findall(r"(?:^|\s)-([^\s]+)", cleaned)]
    rest = re.sub(r"(?:^|\s)-[^\s]+", " ", cleaned)

    min_price: float | None = None
    max_price: float | None = None

    range_match = re.search(r"(?:^|\s)(\d+)\s*(?:-|\.\.)\s*(\d+)(?:\s*(?:€|eur))?(?=\s|$)", rest, re.IGNORECASE)
    if range_match:
        p1, p2 = float(range_match.group(1)), float(range_match.group(2))
        min_price, max_price = min(p1, p2), max(p1, p2)
        rest = rest[: range_match.start()] + " " + rest[range_match.end() :]
    else:
        max_match = re.search(
            r"(?:<=|<|max\.?|bis)\s*(\d+(?:[.,]\d+)?)\s*(?:€|eur)?", rest, re.IGNORECASE
        )
        if max_match:
            max_price = parse_price_number(max_match.group(1))
            rest = rest[: max_match.start()] + " " + rest[max_match.end() :]

        min_match = re.search(
            r"(?:>=|>|min\.?|ab)\s*(\d+(?:[.,]\d+)?)\s*(?:€|eur)?", rest, re.IGNORECASE
        )
        if min_match:
            min_price = parse_price_number(min_match.group(1))
            rest = rest[: min_match.start()] + " " + rest[min_match.end() :]

    keyword = re.sub(r"\s+", " ", rest).strip()
    if not keyword:
        return None

    query_params: list[tuple[str, str]] = [
        ("keyword", keyword),
        ("sort", "1"),
        ("rows", "30"),
    ]
    if min_price is not None:
        query_params.append(("PRICE_FROM", str(int(min_price))))
    if max_price is not None:
        query_params.append(("PRICE_TO", str(int(max_price))))

    search_url = f"{BASE_SEARCH_URL}?{urllib.parse.urlencode(query_params)}"
    label_full = re.sub(r"\s+", " ", cleaned)
    label = label_full if len(label_full) <= 50 else label_full[:47] + "..."

    return {
        "raw": raw.strip(),
        "norm_key": norm_key,
        "label": label,
        "search_url": search_url,
        "excludes": excludes,
        "min_price": min_price,
        "max_price": max_price,
        "ai_rule": ai_rule,
        "evaluator": "",
        "min_score": 7,
    }


def load_deal_profiles(profiles_file: Path, cfg: dict[str, str] | None = None) -> list[tuple[str, dict]]:
    """Lädt aktive Deal-Profile (Willhaben + optional eBay) aus deal_profiles.json."""
    if not profiles_file.exists():
        return []
    try:
        raw_list = json.loads(profiles_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Warnung: deal_profiles.json nicht lesbar: {exc}", file=sys.stderr)
        return []
    if not isinstance(raw_list, list):
        return []
    ebay_ready = bool(
        cfg and ebay_client and cfg.get("EBAY_CLIENT_ID") and cfg.get("EBAY_CLIENT_SECRET")
    )
    result: list[tuple[str, dict]] = []
    ebay_idx = 0
    for idx, entry in enumerate(raw_list, 1):
        if not isinstance(entry, dict) or not entry.get("enabled", True):
            continue
        base_parsed = parse_query(str(entry.get("query") or ""))
        if not base_parsed:
            continue
        base_label = str(entry.get("label") or base_parsed["label"]).strip()
        ai_rule = str(entry.get("ai_rule") or base_parsed.get("ai_rule") or "").strip()
        evaluator = str(entry.get("evaluator") or "").strip()
        min_score = int(entry.get("min_score") or 7)
        prof_id = str(entry.get("id") or f"p{idx}").strip()
        sources = entry.get("sources") or ["willhaben"]
        if isinstance(sources, str):
            sources = [sources]
        sources_low = [str(s).strip().lower() for s in sources]

        if "willhaben" in sources_low:
            p_wh = dict(base_parsed)
            p_wh["source"] = "willhaben"
            p_wh["label"] = base_label
            p_wh["ai_rule"] = ai_rule
            p_wh["evaluator"] = evaluator
            p_wh["min_score"] = min_score
            p_wh["norm_key"] = f"profile:{prof_id}:{base_parsed['norm_key']}"
            result.append((f"P{idx}", p_wh))

        if "ebay" in sources_low and ebay_ready:
            ebay_idx += 1
            p_eb = dict(base_parsed)
            p_eb["source"] = "ebay"
            p_eb["label"] = f"eBay: {base_label}"
            p_eb["ai_rule"] = ai_rule
            p_eb["evaluator"] = evaluator
            p_eb["min_score"] = min_score
            if entry.get("ebay_keyword"):
                p_eb["ebay_keyword"] = str(entry["ebay_keyword"]).strip()
            p_eb["norm_key"] = f"ebay_profile:{prof_id}:{base_parsed['norm_key']}"
            result.append((f"E{ebay_idx}", p_eb))
    return result


def _first(attrs: dict[str, list], key: str, default: str = "") -> str:
    vals = attrs.get(key) or []
    return str(vals[0]).strip() if vals else default


def fetch_willhaben_ads(query: dict) -> tuple[int, list[dict]]:
    """Lädt Willhaben-Suchseite und extrahiert Inserate aus __NEXT_DATA__."""
    req = urllib.request.Request(query["search_url"], headers=HTTP_HEADERS)
    with urllib.request.urlopen(req, timeout=20) as resp:
        html = resp.read().decode("utf-8", errors="replace")

    match = re.search(
        r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', html, re.S
    )
    if not match:
        raise RuntimeError("Willhaben __NEXT_DATA__ nicht gefunden (mögliche Blockade).")

    data = json.loads(match.group(1))
    sr = data.get("props", {}).get("pageProps", {}).get("searchResult")
    if not isinstance(sr, dict):
        raise RuntimeError("searchResult in __NEXT_DATA__ fehlt.")

    rows_found = int(sr.get("rowsFound") or 0)
    raw_ads = sr.get("advertSummaryList", {}).get("advertSummary", []) or []

    excludes: list[str] = query.get("excludes") or []
    min_price: float | None = query.get("min_price")
    max_price: float | None = query.get("max_price")

    ads: list[dict] = []
    for ad in raw_ads:
        ad_id = str(ad.get("id") or "").strip()
        if not ad_id:
            continue

        attrs = {
            item["name"]: item.get("values") or []
            for item in (ad.get("attributes", {}).get("attribute") or [])
            if item.get("name")
        }

        title = _first(attrs, "HEADING") or str(ad.get("description") or "").strip() or "Inserat"
        body = _first(attrs, "BODY_DYN")

        price_raw = _first(attrs, "PRICE/AMOUNT")
        price_num = parse_price_number(price_raw) if price_raw else None
        price_display = _first(attrs, "PRICE_FOR_DISPLAY")
        if not price_display:
            if price_num is not None:
                price_display = f"€ {int(price_num)}" if price_num.is_integer() else f"€ {price_num:.2f}"
            else:
                price_display = "Preis a. A."

        postcode = _first(attrs, "POSTCODE")
        loc = _first(attrs, "LOCATION")
        if postcode and loc:
            location = loc if loc.startswith(postcode) else f"{postcode} {loc}"
        else:
            location = loc or postcode or "Österreich"

        seo_url = _first(attrs, "SEO_URL").lstrip("/")
        ad_url = f"https://www.willhaben.at/iad/{seo_url}" if seo_url else query["search_url"]

        image = _first(attrs, "MMO")
        if image and not image.startswith("http"):
            image = f"https://cache.willhaben.at/mmo/{image.lstrip('/')}"

        published = _first(attrs, "PUBLISHED_String")

        # Client-Filter: Ausschlusswörter & Preisgrenzen
        if excludes:
            haystack = f"{title} {body}".lower()
            if any(ex in haystack for ex in excludes):
                continue

        if price_num is not None:
            if max_price is not None and price_num > max_price:
                continue
            if min_price is not None and price_num < min_price:
                continue

        ads.append(
            {
                "id": ad_id,
                "title": title,
                "price_display": price_display,
                "price_num": price_num,
                "location": location,
                "url": ad_url,
                "image": image,
                "published": published,
            }
        )

    return rows_found, ads


def load_state(state_file: Path) -> dict:
    """Lädt seen_ads.json oder gibt eine leere Struktur zurück."""
    if not state_file.exists():
        return {"queries": {}, "pushed_ids": [], "recent_new": [], "recent_rejected": []}
    try:
        data = json.loads(state_file.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data.setdefault("queries", {})
            data.setdefault("pushed_ids", [])
            data.setdefault("recent_new", [])
            data.setdefault("recent_rejected", [])
            return data
    except (OSError, json.JSONDecodeError):
        pass
    return {"queries": {}, "pushed_ids": [], "recent_new": [], "recent_rejected": []}


def save_state(state_file: Path, state: dict) -> None:
    """Speichert den State atomar in seen_ads.json."""
    state_file.parent.mkdir(parents=True, exist_ok=True)
    tmp_file = state_file.with_suffix(".tmp")
    tmp_file.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp_file.replace(state_file)


def prune_old_queries(state: dict, now_utc: datetime) -> None:
    """Entfernt Suchaufträge aus dem State, die länger als 14 Tage ungenutzt sind."""
    cutoff = now_utc - timedelta(days=QUERY_TTL_DAYS)
    queries = state.get("queries", {})
    to_delete = []
    for key, entry in queries.items():
        ts_raw = entry.get("last_used")
        if not ts_raw:
            continue
        try:
            ts = datetime.fromisoformat(ts_raw)
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            if ts < cutoff:
                to_delete.append(key)
        except ValueError:
            pass
    for key in to_delete:
        queries.pop(key, None)


def send_notifications(
    cfg: dict[str, str], query: dict, new_ads: list[dict], notify_on_single: bool = True
) -> None:
    """Sendet Rich-Push-Benachrichtigungen für neue Treffer über Home Assistant."""
    if not new_ads:
        return
    service_path = f"services/{cfg['NOTIFY_SERVICE'].lstrip('/')}"
    label = query["label"]

    if len(new_ads) <= 3 and notify_on_single:
        for ad in new_ads:
            data_block = {
                "url": ad["url"],
                "clickAction": ad["url"],
                "ttl": 0,
                "priority": "high",
                "importance": "high",
                "channel": "Willhaben",
                "group": "willhaben_watcher",
                "tag": f"willhaben_{ad['id']}",
            }
            if ad.get("image"):
                data_block["image"] = ad["image"]

            ev = ad.get("deal_eval")
            is_ebay = ad.get("source") == "ebay" or query.get("source") == "ebay"
            src_prefix = "eBay " if is_ebay else ""
            if isinstance(ev, dict):
                icon = "🔥" if ev.get("verdict") == "KAUFEN" else "👀"
                title_text = f"{icon} {src_prefix}{ev.get('verdict')} ({ev.get('score')}/10) – {label}"
                lines = [
                    ad["title"],
                    f"{ad['price_display']} · {ad['location']}"
                    + (f" · {ev['specs']}" if ev.get("specs") else ""),
                ]
                reason_line = ev.get("reason") or ""
                if ev.get("market_hint"):
                    reason_line = f"{reason_line} ({ev['market_hint']})" if reason_line else ev["market_hint"]
                if reason_line:
                    lines.append(reason_line)
                if ev.get("red_flags"):
                    lines.append("⚠ " + ", ".join(ev["red_flags"]))
                msg_text = "\n".join(lines)
            else:
                title_text = f"{'eBay' if is_ebay else 'Willhaben'}: {label}"
                msg_text = f"{ad['title']}\n{ad['price_display']} · {ad['location']}"

            payload = {
                "title": title_text,
                "message": msg_text,
                "data": data_block,
            }
            ha_request(cfg["HA_BASE_URL"], cfg["HA_TOKEN"], service_path, payload=payload)
        return

    # Bündeln bei > 3 Treffern in einem Lauf
    lines = [f"• {ad['title']} ({ad['price_display']})" for ad in new_ads[:3]]
    if len(new_ads) > 3:
        lines.append(f"… und {len(new_ads) - 3} weitere")
    first_img = next((ad["image"] for ad in new_ads if ad.get("image")), "")
    data_block = {
        "url": query["search_url"],
        "clickAction": query["search_url"],
        "ttl": 0,
        "priority": "high",
        "importance": "high",
        "channel": "Willhaben",
        "group": "willhaben_watcher",
        "tag": f"willhaben_batch_{abs(hash(query['norm_key'])) % 100000}",
    }
    if first_img:
        data_block["image"] = first_img

    payload = {
        "title": f"Willhaben: {len(new_ads)} neue Treffer ({label})",
        "message": "\n".join(lines),
        "data": data_block,
    }
    ha_request(cfg["HA_BASE_URL"], cfg["HA_TOKEN"], service_path, payload=payload)


def derive_ad_id(entry: dict) -> str:
    """Liefert eine stabile, eindeutig erkennbare Inserats-ID."""
    raw_id = str(entry.get("id") or "").strip()
    if raw_id:
        return raw_id
    url = str(entry.get("url") or "").strip()
    if url:
        m_wh = re.search(r"-(\d{6,14})/?(?:\?.*)?$", url)
        if m_wh:
            return m_wh.group(1)
        m_eb = re.search(r"/itm/(?:[^/]+/)?(\d{9,15})(?:\?|$)", url)
        if m_eb:
            return f"ebay_{m_eb.group(1)}"
        digest = hashlib.sha1(url.encode("utf-8")).hexdigest()[:12]
        return f"url_{digest}"
    fallback = f"{entry.get('title', '')}|{entry.get('price', '')}|{entry.get('found_at', '')}"
    return f"item_{hashlib.sha1(fallback.encode('utf-8')).hexdigest()[:12]}"


def derive_source(entry: dict) -> str:
    """Erkennt ob ein Eintrag von eBay oder Willhaben stammt."""
    src = str(entry.get("source") or "").strip().lower()
    if src in ("ebay", "willhaben"):
        return src
    raw_id = str(entry.get("id") or "").lower()
    url = str(entry.get("url") or "").lower()
    label = str(entry.get("search_label") or entry.get("label") or "").lower()
    if raw_id.startswith("ebay_") or "ebay." in url or label.startswith("ebay:"):
        return "ebay"
    return "willhaben"


def derive_category(label: str, evaluator: str = "") -> str:
    """Mappt Evaluator oder Label sauber auf die Inbox-Kategorien."""
    ev = (evaluator or "").strip().lower()
    if ev == "thinkcentre_tiny":
        return "PC"
    if ev == "dnp_printer":
        return "DNP"
    if ev == "canon_camera":
        return "Kamera"
    if ev == "card_printer":
        return "Karten"
    if ev == "fineart_printer":
        return "Kunstdruck"
    lbl = (label or "").lower()
    if any(k in lbl for k in ("thinkcentre", "m720", "m920", "m70q", "m80q", "m90q", "m75q", "tiny", "cpu", "i5-")):
        return "PC"
    if any(k in lbl for k in ("dnp", "rx1", "ds620", "ds820", "ds40", "ds80")):
        return "DNP"
    if any(k in lbl for k in ("canon eos", "eos ", "100d", "200d", "1300d", "2000d")):
        return "Kamera"
    if any(k in lbl for k in ("zebra", "evolis", "primacy", "kartendrucker", "zc100", "zc300", "hdp5000")):
        return "Karten"
    if any(k in lbl for k in ("surecolor", "imageprograf", "surelab", "fine-art", "drylab", "sc-p", "pro-")):
        return "Kunstdruck"
    return "Manuell"


def load_triage(triage_path: Path = DEFAULT_TRIAGE_JSON_PATH) -> dict:
    """Lädt willhaben_triage.json fehlertolerant."""
    empty = {"dismissed": [], "starred": [], "updated_at": ""}
    if not triage_path.exists():
        return empty
    try:
        data = json.loads(triage_path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return {
                "dismissed": [str(x) for x in (data.get("dismissed") or []) if x],
                "starred": [str(x) for x in (data.get("starred") or []) if x],
                "updated_at": str(data.get("updated_at") or ""),
            }
    except (OSError, json.JSONDecodeError):
        pass
    return empty


def normalize_feed_items(items: list[dict]) -> list[dict]:
    """Ergänzt fehlende UI-Felder auch rückwirkend für ältere seen_ads.json-Einträge."""
    result: list[dict] = []
    for raw in items:
        if not isinstance(raw, dict):
            continue
        item = dict(raw)
        item["id"] = derive_ad_id(item)
        item["source"] = derive_source(item)
        label = str(item.get("search_label") or item.get("label") or "")
        item["category"] = str(item.get("category") or derive_category(label))
        item.setdefault("image", "")
        item.setdefault("specs", "")
        item.setdefault("market_hint", "")
        item.setdefault("location", "")
        rf = item.get("red_flags")
        item["red_flags"] = [str(x) for x in rf] if isinstance(rf, list) else []
        result.append(item)
    return result


def write_feed_json(feed_path: Path, payload: dict) -> None:
    """Schreibt den vollständigen UI-Feed atomar nach www/willhaben_feed.json."""
    try:
        if not feed_path.parent.exists():
            return
        tmp = feed_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        try:
            os.chmod(tmp, 0o644)
        except OSError:
            pass
        tmp.replace(feed_path)
    except OSError as exc:
        print(f"Warnung: Konnte {feed_path} nicht schreiben: {exc}", file=sys.stderr)


def update_ha_sensor(
    cfg: dict[str, str],
    state_text: str,
    last_check: str,
    active_count: int,
    searches: list[dict],
    recent_new: list[dict],
    recent_rejected: list[dict] | None = None,
    profiles_count: int = 0,
    inbox_open: int | None = None,
) -> None:
    """Aktualisiert sensor.willhaben_watcher in Home Assistant (kompakt, Details in willhaben_feed.json)."""
    slim_searches = [
        {
            **s,
            "top_ads": (s.get("top_ads") or [])[:2],
        }
        for s in searches
    ]
    attrs = {
        "friendly_name": "Willhaben-Watcher",
        "icon": "mdi:tag-search-outline",
        "last_check": last_check,
        "active_count": active_count,
        "profiles_count": profiles_count,
        "ai_gemini_active": bool(cfg.get("GEMINI_API_KEY")),
        "ebay_active": bool(ebay_client and cfg.get("EBAY_CLIENT_ID") and cfg.get("EBAY_CLIENT_SECRET")),
        "searches": slim_searches,
        "recent_new": recent_new[:20],
        "recent_rejected": (recent_rejected or [])[:15],
    }
    if inbox_open is not None:
        attrs["inbox_open"] = inbox_open
    payload = {
        "state": state_text,
        "attributes": attrs,
    }
    ha_request(
        cfg["HA_BASE_URL"],
        cfg["HA_TOKEN"],
        "states/sensor.willhaben_watcher",
        payload=payload,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Flexibler Willhaben-Watcher")
    parser.add_argument(
        "--state-file",
        type=Path,
        default=Path(__file__).with_name("seen_ads.json"),
        help="Pfad zur JSON-Datei für gesehene Inserate",
    )
    parser.add_argument(
        "--notify-on-init",
        action="store_true",
        help="Auch bei erstmaliger Suche sofort Benachrichtigungen senden",
    )
    parser.add_argument(
        "--profiles-file",
        type=Path,
        default=Path(__file__).with_name("deal_profiles.json"),
        help="Pfad zur deal_profiles.json für dauerhafte Deal-Agent-Profile",
    )
    parser.add_argument(
        "--test-agent",
        action="store_true",
        help="Im Dry-Run aktuelle Top-Inserate live durch den Deal-Agenten bewerten",
    )
    parser.add_argument(
        "--force-ebay",
        action="store_true",
        help="eBay-Abruf sofort ausführen (ignoriert den 10-Minuten-Takt)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Nur testen/ausgeben, keinen State schreiben, keinen Sensor/Push senden",
    )
    args = parser.parse_args()

    rotate_log(Path(__file__).with_name("watcher.log"))

    lock_fp = LOCK_PATH.open("w")
    try:
        fcntl.flock(lock_fp.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("Willhaben-Watcher läuft bereits (Lock aktiv).")
        return 0

    cfg = load_config()
    if not cfg.get("HA_TOKEN"):
        print("Fehler: HA_TOKEN fehlt in .env oder Umgebung.", file=sys.stderr)
        return 1

    now_local = datetime.now()
    now_utc = datetime.now(timezone.utc)
    last_check_str = now_local.strftime("%d.%m.%Y %H:%M")

    state = load_state(args.state_file)
    prune_old_queries(state, now_utc)

    active_state = ha_request(
        cfg["HA_BASE_URL"], cfg["HA_TOKEN"], "states/input_boolean.willhaben_watcher_aktiv"
    ).get("state", "off")

    if active_state != "on" and not args.dry_run:
        print("Willhaben-Watcher ist in HA pausiert.")
        update_ha_sensor(
            cfg,
            "Pausiert",
            last_check_str,
            0,
            [],
            state.get("recent_new", []),
            state.get("recent_rejected", []),
            0,
        )
        return 0

    parsed_slots: list[tuple[str, dict]] = []
    for slot in range(1, 6):
        raw_val = ha_request(
            cfg["HA_BASE_URL"], cfg["HA_TOKEN"], f"states/input_text.willhaben_suche_{slot}"
        ).get("state", "")
        parsed = parse_query(raw_val)
        if parsed:
            parsed_slots.append((str(slot), parsed))

    deal_profiles = load_deal_profiles(args.profiles_file, cfg)
    parsed_slots.extend(deal_profiles)

    try:
        ebay_interval_min = max(2, int(cfg.get("EBAY_INTERVAL_MIN") or 10))
    except ValueError:
        ebay_interval_min = 10
    ebay_due = bool(args.force_ebay or args.test_agent)
    if not ebay_due:
        last_ebay_raw = str(state.get("last_ebay_check") or "")
        if not last_ebay_raw:
            ebay_due = True
        else:
            try:
                last_ebay_dt = datetime.fromisoformat(last_ebay_raw)
                if last_ebay_dt.tzinfo is None:
                    last_ebay_dt = last_ebay_dt.replace(tzinfo=timezone.utc)
                ebay_due = (now_utc - last_ebay_dt).total_seconds() >= ebay_interval_min * 60
            except ValueError:
                ebay_due = True
    ebay_ran_this_cycle = False

    if not parsed_slots:
        print("Keine aktiven Willhaben-Suchaufträge eingetragen.")
        if not args.dry_run:
            update_ha_sensor(
                cfg,
                "Keine Suchen",
                last_check_str,
                0,
                [],
                state.get("recent_new", []),
                state.get("recent_rejected", []),
                len(deal_profiles),
            )
        return 0

    searches_attr: list[dict] = []
    errors = 0
    detail_checks_used = 0
    pushed_list: list[str] = list(state.get("pushed_ids") or [])
    pushed_set: set[str] = set(pushed_list)
    new_pushed_this_run: list[str] = []

    for idx, (slot, query) in enumerate(parsed_slots):
        is_ebay = query.get("source") == "ebay"
        if is_ebay and not ebay_due:
            searches_attr.append(
                {
                    "slot": slot,
                    "label": query["label"],
                    "query": query["raw"],
                    "source": "ebay",
                    "category": derive_category(query["label"], query.get("evaluator") or ""),
                    "search_url": query["search_url"],
                    "total_found": 0,
                    "new_count": 0,
                    "status": f"Wartet ({ebay_interval_min}-Min.-Takt)",
                    "top_ads": [],
                }
            )
            continue

        if idx > 0:
            time.sleep(0.4 if is_ebay else 1.5)

        norm_key = query["norm_key"]
        try:
            if is_ebay:
                ebay_ran_this_cycle = True
                rows_found, ads = ebay_client.fetch_ebay_ads(
                    query, cfg["EBAY_CLIENT_ID"], cfg["EBAY_CLIENT_SECRET"]
                )
            else:
                rows_found, ads = fetch_willhaben_ads(query)
        except Exception as exc:
            errors += 1
            print(f"[Slot {slot}] Fehler bei '{query['label']}': {exc}", file=sys.stderr)
            searches_attr.append(
                {
                    "slot": slot,
                    "label": query["label"],
                    "query": query["raw"],
                    "source": "ebay" if is_ebay else "willhaben",
                    "category": derive_category(query["label"], query.get("evaluator") or ""),
                    "search_url": query["search_url"],
                    "total_found": 0,
                    "new_count": 0,
                    "status": f"Fehler: {exc}",
                    "top_ads": [],
                }
            )
            continue

        current_ids = [ad["id"] for ad in ads]
        seen_entry = state["queries"].get(norm_key)

        if seen_entry is None:
            # Erst-Initialisierung (Baseline): speichert auch [] bei 0 Treffern!
            new_ads = ads if args.notify_on_init else []
            updated_ids = current_ids[:MAX_SEEN_IDS]
            status_text = "Initialisiert" if not args.notify_on_init else f"{len(new_ads)} neu (Init)"
            print(
                f"[Slot {slot}] '{query['label']}' initialisiert "
                f"({len(ads)} gefilterte Treffer, {rows_found} gesamt)."
            )
        else:
            seen_list = list(seen_entry.get("seen_ids") or [])
            seen_set = set(seen_list)
            new_ads = [ad for ad in ads if ad["id"] not in seen_set]
            new_ids = [ad["id"] for ad in new_ads]
            merged_ids = new_ids + [i for i in seen_list if i not in set(new_ids)]
            updated_ids = merged_ids[:MAX_SEEN_IDS]
            status_text = f"{len(new_ads)} neu" if new_ads else "Keine neuen Inserate"
            print(
                f"[Slot {slot}] '{query['label']}': {status_text} "
                f"({len(ads)} aktiv / {rows_found} gesamt)."
            )

        if args.dry_run:
            if args.test_agent and deal_agent and (query.get("evaluator") or query.get("ai_rule")):
                print(f"  [Deal-Agent Live-Test für '{query['label']}']")
                for ad in ads[:5]:
                    if ad.get("prefetched_detail"):
                        det = ad["prefetched_detail"]
                    else:
                        time.sleep(0.6)
                        det = deal_agent.fetch_ad_details(ad["url"], HTTP_HEADERS)
                    ev = deal_agent.evaluate_ad(ad, det, query, cfg)
                    if ev:
                        pl = " [eBay]" if is_ebay else (" [PL]" if det.get("paylivery") else "")
                        print(
                            f"    [{ev['score']:>2}/10 {ev['verdict']:<6}] {ad['price_display']:<18}{pl} | "
                            f"{ad['title'][:52]} | {ev['reason']}"
                        )
            else:
                for ad in ads[:5]:
                    print(
                        f"  - {ad['title']} | {ad['price_display']} | {ad['location']} | {ad['url']}"
                    )
        else:
            approved_ads: list[dict] = []
            rejected_count = 0
            use_agent = bool(deal_agent and (query.get("evaluator") or query.get("ai_rule")))
            for ad in new_ads:
                if ad["id"] in pushed_set:
                    continue
                if use_agent and (ad.get("prefetched_detail") or detail_checks_used < MAX_DETAIL_CHECKS_PER_RUN):
                    if ad.get("prefetched_detail"):
                        det = ad["prefetched_detail"]
                    else:
                        if detail_checks_used > 0:
                            time.sleep(0.6)
                        detail_checks_used += 1
                        det = deal_agent.fetch_ad_details(ad["url"], HTTP_HEADERS)
                    ev = deal_agent.evaluate_ad(ad, det, query, cfg)
                    if ev is not None:
                        ad["deal_eval"] = ev
                        if ev["interesting"]:
                            approved_ads.append(ad)
                        else:
                            rejected_count += 1
                            state["recent_rejected"].insert(
                                0,
                                {
                                    "id": derive_ad_id(ad),
                                    "source": "ebay" if is_ebay else "willhaben",
                                    "category": derive_category(query["label"], query.get("evaluator") or ""),
                                    "found_at": last_check_str,
                                    "search_label": query["label"],
                                    "title": ad["title"],
                                    "price": ad["price_display"],
                                    "location": ad.get("location", ""),
                                    "image": ad.get("image", ""),
                                    "score": ev["score"],
                                    "reason": ev["reason"],
                                    "url": ad["url"],
                                },
                            )
                            print(
                                f"  [SKIP {ev['score']}/10] {ad['title'][:60]} ({ad['price_display']}) -> {ev['reason']}"
                            )
                        pushed_set.add(ad["id"])
                        new_pushed_this_run.append(ad["id"])
                        continue
                approved_ads.append(ad)
                pushed_set.add(ad["id"])
                new_pushed_this_run.append(ad["id"])

            if rejected_count and not approved_ads:
                status_text = f"{rejected_count} aussortiert"
            elif rejected_count and approved_ads:
                status_text = f"{len(approved_ads)} Deal(s), {rejected_count} aussortiert"

            if approved_ads:
                send_notifications(cfg, query, approved_ads)
                for ad in reversed(approved_ads):
                    ev = ad.get("deal_eval") or {}
                    state["recent_new"].insert(
                        0,
                        {
                            "id": derive_ad_id(ad),
                            "source": "ebay" if is_ebay else "willhaben",
                            "category": derive_category(query["label"], query.get("evaluator") or ""),
                            "found_at": last_check_str,
                            "search_label": query["label"],
                            "title": ad["title"],
                            "price": ad["price_display"],
                            "location": ad["location"],
                            "url": ad["url"],
                            "image": ad.get("image", ""),
                            "score": ev.get("score"),
                            "verdict": ev.get("verdict"),
                            "reason": ev.get("reason"),
                            "specs": ev.get("specs", ""),
                            "market_hint": ev.get("market_hint", ""),
                            "red_flags": ev.get("red_flags") or [],
                        },
                    )
                state["recent_new"] = state["recent_new"][:MAX_RECENT_NEW]
            state["recent_rejected"] = state["recent_rejected"][:MAX_RECENT_REJECTED]

            state["queries"][norm_key] = {
                "seen_ids": updated_ids,
                "last_used": now_utc.isoformat(timespec="seconds"),
            }

        top_ads = [
            {
                "id": derive_ad_id(ad),
                "title": ad["title"],
                "price": ad["price_display"],
                "location": ad["location"],
                "url": ad["url"],
                "image": ad.get("image", ""),
                "published": ad["published"],
            }
            for ad in ads[:3]
        ]

        searches_attr.append(
            {
                "slot": slot,
                "label": query["label"],
                "query": query["raw"],
                "source": "ebay" if is_ebay else "willhaben",
                "category": derive_category(query["label"], query.get("evaluator") or ""),
                "search_url": query["search_url"],
                "total_found": rows_found,
                "new_count": len(new_ads),
                "status": status_text,
                "top_ads": top_ads,
            }
        )

    if not args.dry_run:
        if ebay_ran_this_cycle:
            state["last_ebay_check"] = now_utc.isoformat(timespec="seconds")
        if new_pushed_this_run:
            merged_pushed = new_pushed_this_run + [i for i in pushed_list if i not in set(new_pushed_this_run)]
            state["pushed_ids"] = merged_pushed[:MAX_PUSHED_IDS]
        save_state(args.state_file, state)
        if errors == len(parsed_slots):
            sensor_state = "Fehler"
        else:
            sensor_state = f"{len(parsed_slots)} aktiv"
        triage = load_triage(DEFAULT_TRIAGE_JSON_PATH)
        dismissed_set = set(triage.get("dismissed") or [])
        recent_new_norm = normalize_feed_items(state.get("recent_new", []))[:MAX_RECENT_NEW]
        recent_rej_norm = normalize_feed_items(state.get("recent_rejected", []))[:MAX_RECENT_REJECTED]
        inbox_open = sum(1 for item in recent_new_norm if item["id"] not in dismissed_set)
        feed_payload = {
            "generated_at": last_check_str,
            "generated_iso": now_utc.isoformat(timespec="seconds"),
            "state": sensor_state,
            "active_count": len(parsed_slots),
            "profiles_count": len(deal_profiles),
            "ai_gemini_active": bool(cfg.get("GEMINI_API_KEY")),
            "ebay_active": bool(ebay_client and cfg.get("EBAY_CLIENT_ID") and cfg.get("EBAY_CLIENT_SECRET")),
            "inbox_open": inbox_open,
            "recent_new": recent_new_norm,
            "recent_rejected": recent_rej_norm,
            "searches": searches_attr,
        }
        write_feed_json(DEFAULT_FEED_JSON_PATH, feed_payload)
        update_ha_sensor(
            cfg,
            sensor_state,
            last_check_str,
            len(parsed_slots),
            searches_attr,
            recent_new_norm,
            recent_rej_norm,
            len(deal_profiles),
            inbox_open=inbox_open,
        )

    return 1 if errors == len(parsed_slots) else 0


if __name__ == "__main__":
    sys.exit(main())
