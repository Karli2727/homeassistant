#!/usr/bin/env python3
"""Kuratiert Onleihe-Neuzugänge optional über die Gemini Flash API."""

import json
import os
import urllib.error
import urllib.request
from pathlib import Path

GEMINI_MODEL = "gemini-2.5-flash"
GEMINI_URL = (
    f"https://generativelanguage.googleapis.com/v1beta/models/"
    f"{GEMINI_MODEL}:generateContent"
)


def load_api_key(key_file: Path | None = None) -> str:
    """Liest den Gemini-API-Key aus ENV oder aus gemini.key neben dem Skript."""
    env_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if env_key:
        return env_key
    target = key_file or Path(__file__).with_name("gemini.key")
    if target.exists():
        return target.read_text(encoding="utf-8").strip()
    return ""


def curate_books(items: list[dict], region_label: str = "Onleihe", key_file: Path | None = None) -> str:
    """Gibt eine knappe literarische Einschätzung zu neuen Titeln zurück (oder '' bei Fehler/fehlendem Key)."""
    api_key = load_api_key(key_file)
    if not api_key or not items:
        return ""

    lines = []
    for it in items[:25]:
        author = f" ({it['author']})" if it.get("author") else ""
        lines.append(f"- [{it.get('media_label', 'Medium')}] {it['title']}{author}")

    prompt = (
        f"Du bist ein belesener Literaturkurator. Hier sind neue Titel in der {region_label}:\n"
        + "\n".join(lines)
        + "\n\nGib eine sehr knappe Einschätzung für eine Handy-Push-Nachricht (max. 450 Zeichen, reiner Text ohne Markdown-Sternchen):\n"
        "1. Literarisch wertvoll: Nenne nur wirklich bemerkenswerte Titel (Feuilleton, Literaturpreise, bekannte Autoren) mit 2-5 Worten Begründung.\n"
        "2. Rasch sichern: Welche davon dürften sofort vergriffen sein und sollte man gleich ausleihen/vormerken?\n"
        "Falls kein Titel literarisch herausragt, schreib das ehrlich in einem kurzen Satz."
    )

    body = json.dumps(
        {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.3, "maxOutputTokens": 250},
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        f"{GEMINI_URL}?key={api_key}",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        candidates = data.get("candidates", [])
        if not candidates:
            return ""
        parts = candidates[0].get("content", {}).get("parts", [])
        text = "".join(p.get("text", "") for p in parts).strip()
        return text
    except (urllib.error.URLError, KeyError, ValueError, TimeoutError):
        return ""
