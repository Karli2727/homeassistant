#!/usr/bin/env python3
"""Überwacht Neuzugänge und eine Vormerk-Watchlist der Virtuellen Bücherei Wien (Onleihe 2.0)."""

import argparse
import html as html_lib
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

from gemini_curator import curate_books

NEW_ARRIVALS_URL = "https://www.onleihe.com/wien/frontend/newMediaList,0-0-0-106-0-0-0-0-0-0-0.html"
BASE_URL = "https://www.onleihe.com/wien/frontend/"

ICON_LABELS = {
    "ic_ebook": "E-Book",
    "ic_eaudio": "Hörbuch",
    "ic_epaper": "ePaper",
    "ic_emagazine": "eMagazine",
    "ic_evideo": "Video",
    "ic_emusic": "Musik",
}


def http_get(url: str) -> str:
    """Lädt eine HTML-Seite mit Browser-User-Agent."""
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read().decode("utf-8", "ignore")


def http_post_json(url: str, payload: dict) -> None:
    """Sendet ein JSON-Payload per HTTP POST an einen Home-Assistant-Webhook."""
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        resp.read()


def fetch_new_arrivals() -> list[dict]:
    """Liest die aktuellen Neuzugänge von onleihe.com/wien aus."""
    raw = http_get(NEW_ARRIVALS_URL)
    parts = raw.split('<div class="card ')
    items = []
    seen_in_page: set[str] = set()

    for part in parts[1:]:
        m_url = re.search(r'href="(mediaInfo,0-0-(\d+)-[^"]+)"', part)
        m_title = re.search(r"test-id='cardTitle'>(.*?)</h3>", part, re.S)
        if not m_url or not m_title:
            continue

        prod_id = m_url.group(2)
        if prod_id in seen_in_page:
            continue
        seen_in_page.add(prod_id)

        m_author = re.search(r'title="Details"\s*>([^<]+)</a></small>', part)
        m_icon = re.search(r'test-id="(ic_[a-z]+)"', part)
        icon = m_icon.group(1) if m_icon else ""

        items.append(
            {
                "id": prod_id,
                "title": html_lib.unescape(re.sub(r"<[^>]+>", "", m_title.group(1))).strip(),
                "author": html_lib.unescape(m_author.group(1)).strip() if m_author else "",
                "media_label": ICON_LABELS.get(icon, "Medium"),
                "url": BASE_URL + m_url.group(1),
            }
        )

    if not items:
        raise RuntimeError("Keine Neuzugänge auf onleihe.com/wien gefunden (HTML-Struktur prüfen).")
    return items


def check_media_status(url: str) -> dict:
    """Prüft auf einer Onleihe-2.0-mediaInfo-Seite, ob ein Titel ausleihbar oder vormerkbar ist."""
    raw = http_get(url)
    m_title = re.search(r"test-id='cardTitle'>(.*?)</h3>", raw, re.S)
    title = (
        html_lib.unescape(re.sub(r"<[^>]+>", "", m_title.group(1))).strip()
        if m_title
        else url
    )

    m_ex = re.search(r'class="exemplar-count[^"]*">.*?(\d+)\s*Exemplare', raw, re.S)
    m_av = re.search(r'class="availability-count[^"]*">.*?(\d+)\s*Verfügbar', raw, re.S)

    exemplars = int(m_ex.group(1)) if m_ex else 0
    available = int(m_av.group(1)) if m_av else 0
    max_res_reached = "Die maximale Anzahl an Vormerkungen wurde für diesen Titel erreicht." in raw

    if available > 0:
        status = "available"
    elif exemplars > 0 and not max_res_reached:
        status = "reservable"
    else:
        status = "blocked"

    return {
        "url": url,
        "title": title,
        "exemplars": exemplars,
        "available": available,
        "max_res_reached": max_res_reached,
        "status": status,
    }


def load_json(path: Path, default: dict | list) -> dict | list:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, data: dict | list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def format_arrivals_notification(new_items: list[dict]) -> dict:
    count = len(new_items)
    title = (
        f"Onleihe Wien: {count} neues Buch"
        if count == 1
        else f"Onleihe Wien: {count} neue Bücher"
    )
    lines = [
        f"[{it['media_label']}] {it['title']}"
        + (f" ({it['author']})" if it["author"] else "")
        for it in new_items[:5]
    ]
    if count > 5:
        lines.append(f"... und {count - 5} weitere")

    message = "\n".join(lines)
    curation = curate_books(new_items, region_label="Onleihe Wien")
    if curation:
        message = f"{message}\n\n{curation}"

    return {
        "title": title,
        "message": message,
        "count": count,
        "url": NEW_ARRIVALS_URL,
        "items": new_items,
    }


def run_arrivals(state_file: Path, webhook_url: str, notify_on_init: bool, dry_run: bool) -> int:
    items = fetch_new_arrivals()
    current_ids = {it["id"] for it in items}
    state = load_json(state_file, {})
    seen_ids = set(state.get("seen_ids", [])) if state else None

    if seen_ids is None:
        if not dry_run:
            save_json(state_file, {"seen_ids": sorted(current_ids)})
        if not notify_on_init:
            print(f"[Wien Neuzugänge] Initialisiert mit {len(current_ids)} Titeln.")
            return 0
        new_items = items
    else:
        new_items = [it for it in items if it["id"] not in seen_ids]

    if not new_items:
        print("[Wien Neuzugänge] Keine neuen Titel.")
        return 0

    payload = format_arrivals_notification(new_items)
    print(f"{payload['title']}\n{payload['message']}")
    if dry_run:
        return 0
    if webhook_url:
        http_post_json(webhook_url, payload)
    save_json(state_file, {"seen_ids": sorted((seen_ids or set()) | current_ids)})
    return 0


def run_watchlist(
    watchlist_file: Path,
    state_file: Path,
    webhook_url: str,
    dry_run: bool,
) -> int:
    entries = load_json(watchlist_file, [])
    if not entries:
        print("[Wien Watchlist] Keine Einträge in watchlist_wien.json.")
        return 0

    prev_state: dict = load_json(state_file, {})
    new_state: dict = dict(prev_state)

    for entry in entries:
        url = entry["url"] if isinstance(entry, dict) else str(entry)
        info = check_media_status(url)
        status = info["status"]
        last_status = prev_state.get(url)
        new_state[url] = status

        print(
            f"[Wien Watchlist] {info['title']}: status={status} "
            f"(Exemplare={info['exemplars']}, Verfügbar={info['available']}, max_res={info['max_res_reached']})"
        )

        if status in ("available", "reservable") and last_status != status:
            action_txt = (
                "jetzt sofort ausleihbar" if status == "available" else "jetzt vormerkbar"
            )
            payload = {
                "title": f"Onleihe Wien: {info['title']} {action_txt}!",
                "message": (
                    f"{info['title']} ist {action_txt} "
                    f"(Exemplare: {info['exemplars']}, Verfügbar: {info['available']}).\n{url}"
                ),
                "url": url,
            }
            if not dry_run and webhook_url:
                http_post_json(webhook_url, payload)

    if not dry_run:
        save_json(state_file, new_state)
    return 0


def main() -> int:
    base_dir = Path(__file__).parent
    parser = argparse.ArgumentParser(description="Onleihe Wien Neuzugänge & Watchlist Watcher")
    parser.add_argument(
        "--mode",
        choices=["arrivals", "watchlist", "both"],
        default="both",
        help="Welcher Check ausgeführt werden soll",
    )
    parser.add_argument(
        "--arrivals-state",
        type=Path,
        default=base_dir / "seen_books_wien.json",
    )
    parser.add_argument(
        "--watchlist-file",
        type=Path,
        default=base_dir / "watchlist_wien.json",
    )
    parser.add_argument(
        "--watchlist-state",
        type=Path,
        default=base_dir / "watchlist_wien_state.json",
    )
    parser.add_argument("--webhook-url", default="")
    parser.add_argument("--notify-on-init", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    if args.mode in ("arrivals", "both"):
        run_arrivals(args.arrivals_state, args.webhook_url, args.notify_on_init, args.dry_run)
    if args.mode in ("watchlist", "both"):
        run_watchlist(args.watchlist_file, args.watchlist_state, args.webhook_url, args.dry_run)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (urllib.error.URLError, KeyError, RuntimeError) as exc:
        print(f"Fehler beim Onleihe-Wien-Check: {exc}", file=sys.stderr)
        sys.exit(1)
