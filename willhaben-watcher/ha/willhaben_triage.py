#!/usr/bin/env python3
"""Speichert Triage-Entscheidungen (dismiss/restore/star/unstar) für die HA Deal-Inbox."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys

TRIAGE_PATH = Path("/config/www/willhaben_triage.json")
ALLOWED_ACTIONS = {"dismiss", "restore", "star", "unstar", "dismiss_many", "clear_dismissed"}
ID_PATTERN = re.compile(r"^[A-Za-z0-9_|:. -]{1,120}$")
MAX_DISMISSED = 1000
MAX_STARRED = 500


def load_triage(path: Path) -> dict:
    if not path.exists():
        return {"dismissed": [], "starred": [], "updated_at": ""}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return {
                "dismissed": [str(x) for x in (data.get("dismissed") or []) if x],
                "starred": [str(x) for x in (data.get("starred") or []) if x],
                "updated_at": str(data.get("updated_at") or ""),
            }
    except (OSError, json.JSONDecodeError):
        pass
    return {"dismissed": [], "starred": [], "updated_at": ""}


def save_triage(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        os.chmod(tmp, 0o664)
    except OSError:
        pass
    tmp.replace(path)
    try:
        os.chmod(path, 0o664)
    except OSError:
        pass


def parse_ids(raw_ids: str) -> list[str]:
    ids: list[str] = []
    for part in (raw_ids or "").split(","):
        val = part.strip()
        if not val:
            continue
        if not ID_PATTERN.match(val):
            raise ValueError(f"Ungültige ID: {val!r}")
        if val not in ids:
            ids.append(val)
    return ids


def main() -> int:
    parser = argparse.ArgumentParser(description="Willhaben Deal-Inbox Triage")
    parser.add_argument("--action", required=True, help="Aktion")
    parser.add_argument("--ids", default="", help="Kommagetrennte Inserats-IDs")
    parser.add_argument("--path", type=Path, default=TRIAGE_PATH, help="Pfad zu willhaben_triage.json")
    args = parser.parse_args()

    action = args.action.strip().lower()
    if action not in ALLOWED_ACTIONS:
        print(f"Fehler: Unbekannte Aktion '{action}'", file=sys.stderr)
        return 1

    try:
        ids = parse_ids(args.ids)
    except ValueError as exc:
        print(f"Fehler: {exc}", file=sys.stderr)
        return 1

    data = load_triage(args.path)
    dismissed: list[str] = list(data["dismissed"])
    starred: list[str] = list(data["starred"])

    if action in ("dismiss", "dismiss_many"):
        dismissed_set = set(dismissed)
        for item_id in ids:
            if item_id not in dismissed_set:
                dismissed.insert(0, item_id)
                dismissed_set.add(item_id)
        dismissed = dismissed[:MAX_DISMISSED]
    elif action == "restore":
        remove_set = set(ids)
        dismissed = [x for x in dismissed if x not in remove_set]
    elif action == "star":
        starred_set = set(starred)
        for item_id in ids:
            if item_id not in starred_set:
                starred.insert(0, item_id)
                starred_set.add(item_id)
        starred = starred[:MAX_STARRED]
    elif action == "unstar":
        remove_set = set(ids)
        starred = [x for x in starred if x not in remove_set]
    elif action == "clear_dismissed":
        dismissed = []

    data["dismissed"] = dismissed
    data["starred"] = starred
    data["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    save_triage(args.path, data)
    return 0


if __name__ == "__main__":
    sys.exit(main())
