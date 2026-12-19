#!/usr/bin/env python3
"""Hybrid Deal-Agent für Willhaben-Watcher (deterministische Regeln + optional Gemini Flash)."""

from __future__ import annotations

import html
import json
import re
import urllib.error
import urllib.request

DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"

# --- Regex-Definitionen (ThinkCentre Tiny & LGA1151v2 CPUs) ---
RE_WANTED = re.compile(
    r"(?:^\s*(?:suche|gesucht|ankauf|kaufe\s+an|wir\s+suchen|bin\s+auf\s+der\s+suche)\b"
    r"|\b(?:suche\s+lenovo|suche\s+thinkcentre|ankauf\s+von|kaufe\s+ihr)\b)",
    re.IGNORECASE,
)

RE_ACCESSORY = re.compile(
    r"\b(?:antenne|wlan[\s-]*antenne|dipol[\s-]*antenne|netzteil|ladegerät|ladegeraet|"
    r"vesa|halterung|bracket|mount|tio\s*2[247]|tiny[\s-]*in[\s-]*one|nur\s+monitor|"
    r"bildschirm|tastatur|kabel|caddy|hdd[\s-]*rahmen|dvd[\s-]*laufwerk|laufwerk|"
    r"leergehäuse|leergehaeuse|nur\s+gehäuse|nur\s+gehaeuse|ram[\s-]*riegel|"
    r"arbeitsspeicher\s+ddr|lüfter|luefter|kühler|kuehler|heatsink|mainboard\s+nur|"
    r"ersatzteil|io[\s-]*shield|blenden?|riser[\s-]*card|pcie[\s-]*riser|"
    r"add[\s-]*on|punch[\s-]*out|rack\s+1he|10\s*zoll\s+rack)\b",
    re.IGNORECASE,
)

RE_DEFECT = re.compile(
    r"\b(?:defekt|kaputt|bastler|für\s+bastler|fuer\s+bastler|bastlergerät|bastlergeraet|"
    r"ohne\s+funktion|startet\s+nicht|kein\s+bild|bios[\s-]*passwort|bios[\s-]*lock|"
    r"computrace|absolute\s+persistence|wasserschaden|totalschaden|ungetestet)\b",
    re.IGNORECASE,
)

RE_OLD_MODEL = re.compile(
    r"\b(?:m53|m72e?|m73|m83|m92p?|m93p?|m600|m625q?|m630e?|m700|m710q?|m715q?|m900|m910q?|m910x)\b",
    re.IGNORECASE,
)

RE_OLD_CPU = re.compile(
    r"\b(?:celeron|athlon|amd\s*a[4689]|amd\s*a1[02]|"
    r"i[357][\s-]*[234567]\d{3}\w?)\b",
    re.IGNORECASE,
)

RE_WEAK_CPU = re.compile(
    r"\b(?:"
    r"celeron|pentium(?:\s+gold)?|g[567]400t?|athlon|amd\s*a(?:[4689]|1[02])"
    r"|(?:core\s*)?i3(?:[\s-]*\d{4,5}\w?)?"
    r"|ryzen\s*3(?:\s*pro)?(?:\s*\d{4}ge?)?"
    r")\b",
    re.IGNORECASE,
)

RE_STRONG_CPU_ANY = re.compile(
    r"\b(?:"
    r"(?:core\s*)?i[57][\s-]*(?:[89]\d{3}|1[0-4]\d{3})\w?"
    r"|ryzen\s*[57]\s*(?:pro\s*)?(?:2400|3400|4650|4750|5650|5750|5600|5700|8[567]\d\d)\w*"
    r")\b",
    re.IGNORECASE,
)

RE_MODEL_GEN12_PLUS = re.compile(
    r"\b(?:m70q|m80q|m90q)\s*(?:gen\s*[345]|-\s*[345])\b"
    r"|\b(?:p350|p360|p3\s*tiny)\b"
    r"|\bi[57][\s-]*(?:12|13|14)\d{3}t?\b",
    re.IGNORECASE,
)

RE_MODEL_GEN10_11 = re.compile(
    r"\b(?:m70q|m80q|m90q)(?:\s*(?:gen\s*[12]|-\s*[12]))?\b"
    r"|\bp340\s*tiny\b"
    r"|\bi[57][\s-]*(?:10|11)\d{3}t?\b",
    re.IGNORECASE,
)

RE_MODEL_GEN8_9 = re.compile(
    r"\b(?:m720q|m920q|m920x|p330\s*tiny|m720|m920)\b"
    r"|\bi[57][\s-]*[89]\d{3}t?\b",
    re.IGNORECASE,
)

RE_CPU_GEN8_9_STRONG = re.compile(
    r"\b(i5[\s-]*8[456]00t?|i5[\s-]*9[456]00t?|i7[\s-]*8700t?|i7[\s-]*9700t?)\b",
    re.IGNORECASE,
)

RE_CPU_GEN10_11 = re.compile(
    r"\b(i5[\s-]*10[456]00t?|i5[\s-]*11[456]00t?|i7[\s-]*10700t?|i7[\s-]*11700t?)\b",
    re.IGNORECASE,
)

RE_CPU_GEN12_PLUS = re.compile(
    r"\b(i5[\s-]*1[234][456]00t?|i7[\s-]*1[234]700t?)\b",
    re.IGNORECASE,
)

RE_RYZEN_M75Q_G2 = re.compile(
    r"\bm75q\s*(?:gen\s*2|-\s*2)\b"
    r"|\bryzen\s*[57]\s*(?:pro\s*)?(?:4650|4750|5650|5750|5600|5700)ge?\b",
    re.IGNORECASE,
)

RE_RYZEN_M75Q_G1 = re.compile(
    r"\bm75q(?:\s*(?:gen\s*1|-\s*1))?\b"
    r"|\bryzen\s*5\s*(?:pro\s*)?(?:2400|3400)ge?\b",
    re.IGNORECASE,
)

RE_CPU_ONLY_T = re.compile(
    r"\b(i5[\s-]*8400t|i5[\s-]*8500t|i5[\s-]*9400t|i5[\s-]*9500t|i7[\s-]*8700t|i7[\s-]*9700t)\b",
    re.IGNORECASE,
)

RE_RAM = re.compile(r"\b(4|8|12|16|24|32|64)\s*gb\s*(?:ddr\d\s*)?(?:ram|arbeitsspeicher|speicher)\b|\b(8|16|32|64)\s*gb\b", re.IGNORECASE)
RE_SSD = re.compile(r"\b(128|240|250|256|480|500|512)\s*gb\s*(?:m\.?2|nvme|ssd)\b|\b(1|2)\s*tb\s*(?:m\.?2|nvme|ssd)\b", re.IGNORECASE)


def _strip_html(raw_html: str) -> str:
    if not raw_html:
        return ""
    text = re.sub(r"(?i)<br\s*/?>|</p>|</li>", "\n", raw_html)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def fetch_ad_details(ad_url: str, headers: dict[str, str], timeout: int = 15) -> dict:
    """Lädt vollständige Beschreibung, PayLivery-Status, Versandpreis, Bezirk & Verkäufertyp."""
    fallback = {
        "description": "",
        "paylivery": False,
        "paylivery_price": None,
        "buy_now": False,
        "district": "",
        "seller_type": "Unbekannt",
        "fetched": False,
    }
    if not ad_url or not ad_url.startswith("http"):
        return fallback
    try:
        req = urllib.request.Request(ad_url, headers=headers)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            page = resp.read().decode("utf-8", errors="replace")
        m = re.search(
            r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', page, re.S
        )
        if not m:
            return fallback
        data = json.loads(m.group(1))
        ad_det = data.get("props", {}).get("pageProps", {}).get("advertDetails") or {}
        if not isinstance(ad_det, dict):
            return fallback

        attrs = {
            item["name"]: item.get("values") or []
            for item in (ad_det.get("attributes", {}).get("attribute") or [])
            if item.get("name")
        }
        raw_desc = ""
        for k in ("DESCRIPTION", "BODY_DYN", "BODY"):
            vals = attrs.get(k) or []
            if vals and str(vals[0]).strip():
                raw_desc = str(vals[0])
                break
        description = _strip_html(raw_desc)

        district_vals = attrs.get("LOCATION/ADDRESS_3") or []
        district = str(district_vals[0]).strip() if district_vals else ""

        p2pp = ad_det.get("p2ppOptions")
        paylivery = False
        paylivery_price: float | None = None
        buy_now = False
        if isinstance(p2pp, dict):
            delivery_opts = p2pp.get("deliveryOptions") or []
            if isinstance(delivery_opts, list) and len(delivery_opts) > 0:
                paylivery = True
                opt0 = delivery_opts[0] if isinstance(delivery_opts[0], dict) else {}
                disp = opt0.get("displayPrice") if isinstance(opt0.get("displayPrice"), dict) else {}
                raw_p = disp.get("price") if disp.get("price") is not None else opt0.get("price")
                if raw_p is not None:
                    try:
                        paylivery_price = float(raw_p)
                    except (TypeError, ValueError):
                        paylivery_price = None
            buy_info = p2pp.get("buyNowInformationDto")
            if isinstance(buy_info, dict):
                buy_now = bool(buy_info.get("isBuyNowAd"))

        org = ad_det.get("organisationDetails")
        seller_type = "Händler" if (isinstance(org, dict) and org.get("orgName")) else "Privat"

        return {
            "description": description[:4000],
            "paylivery": paylivery,
            "paylivery_price": paylivery_price,
            "buy_now": buy_now,
            "district": district,
            "seller_type": seller_type,
            "fetched": True,
        }
    except Exception:
        return fallback


def _extract_ram_ssd(text: str) -> tuple[int, int]:
    """Gibt (ram_gb, ssd_gb) best-effort aus dem Text zurück."""
    ram_gb = 0
    for m in RE_RAM.finditer(text):
        g = m.group(1) or m.group(2)
        if g:
            val = int(g)
            if val in (4, 8, 12, 16, 24, 32, 64) and val > ram_gb:
                ram_gb = val
    ssd_gb = 0
    for m in RE_SSD.finditer(text):
        if m.group(1):
            ssd_gb = max(ssd_gb, int(m.group(1)))
        elif m.group(2):
            ssd_gb = max(ssd_gb, int(m.group(2)) * 1000)
    return ram_gb, ssd_gb


def _is_nearby_at(location: str) -> bool:
    m = re.match(r"^\s*(\d{4})\b", location or "")
    if not m:
        return False
    plz = int(m.group(1))
    return 1000 <= plz <= 3999


def _build_result(
    interesting: bool,
    score: int,
    verdict: str,
    reason: str,
    specs: str = "",
    market_hint: str = "",
    red_flags: list[str] | None = None,
    source: str = "rules",
) -> dict:
    s = max(1, min(10, int(round(score))))
    return {
        "interesting": bool(interesting),
        "score": s,
        "verdict": verdict,
        "reason": reason,
        "specs": specs,
        "market_hint": market_hint,
        "red_flags": red_flags or [],
        "source": source,
    }


RE_PICKUP_ONLY = re.compile(
    r"\b(nur\s+(?:selbst)?abholung|kein\s+versand|keine?\s+versendung|"
    r"versand\s+nicht\s+m[öo]glich|ausschlie[ßs]lich\s+abholung)\b",
    re.IGNORECASE,
)


EU_COUNTRIES = {
    "AT", "DE", "NL", "BE", "FR", "IT", "ES", "PL", "CZ", "SK", "HU", "SI", "HR",
    "DK", "SE", "FI", "IE", "PT", "LU", "RO", "BG", "GR", "EE", "LV", "LT", "CY", "MT",
}


def _apply_shipping_and_location(
    res: dict, ad: dict, detail: dict, raw_score: float, min_score: int = 7
) -> dict:
    """Wendet PayLivery- / eBay- & Standort-Logik einheitlich auf alle Evaluatoren an."""
    if not res.get("interesting"):
        return res

    title = str(ad.get("title") or "")
    desc = str(detail.get("description") or "")
    full_text = f"{title}\n{desc}"
    location = str(ad.get("location") or "")
    paylivery = bool(detail.get("paylivery"))
    paylivery_price = detail.get("paylivery_price")
    nearby = _is_nearby_at(location)
    pickup_only = bool(RE_PICKUP_ONLY.search(full_text))

    specs_list = [
        s.strip()
        for s in str(res.get("specs") or "").split("·")
        if s.strip() and "paylivery" not in s.lower() and "käuferschutz" not in s.lower()
    ]
    red_flags = list(res.get("red_flags") or [])

    # eBay-Sonderbehandlung: Zoll-Filter (nur EU) + eBay Käuferschutz Badge
    if ad.get("source") == "ebay" or detail.get("source") == "ebay":
        country = str(detail.get("country") or "").upper().strip()
        if country and country not in EU_COUNTRIES:
            res["interesting"] = False
            res["verdict"] = "SKIP"
            res["score"] = min(2, int(res.get("score") or 2))
            res["reason"] = f"Standort {country} (außerhalb EU / Zoll)"
            res["specs"] = " · ".join(specs_list)
            res["red_flags"] = red_flags
            return res
        badge = f"🛡️ eBay Käuferschutz ({country})" if country else "🛡️ eBay Käuferschutz"
        specs_list.append(badge)
        res["specs"] = " · ".join(specs_list)
        return res

    if paylivery:
        if isinstance(paylivery_price, (int, float)) and paylivery_price > 0:
            p_str = f"{paylivery_price:.2f}".replace(".", ",")
            specs_list.append(f"📦 PayLivery (ab € {p_str})")
        else:
            specs_list.append("📦 PayLivery")
        res["specs"] = " · ".join(specs_list)
        return res

    if nearby:
        specs_list.append("🚗 Abholung Nähe")
        res["specs"] = " · ".join(specs_list)
        return res

    # Weit weg (PLZ >= 4000) ohne PayLivery
    if pickup_only:
        res["interesting"] = False
        res["verdict"] = "SKIP"
        res["score"] = min(3, int(res.get("score") or 3))
        res["reason"] = f"{res.get('reason', '')} – weit weg & nur Abholung".strip(" –")
        res["specs"] = " · ".join(specs_list)
        res["red_flags"] = red_flags
        return res

    if raw_score >= 8.5:
        res["interesting"] = True
        res["verdict"] = "PRÜFEN"
        res["score"] = max(min_score, min(8, int(round(raw_score)) - 1))
        rf_msg = "Kein PayLivery – kurz wegen Aktivierung anfragen"
        if rf_msg not in red_flags:
            red_flags.append(rf_msg)
        res["specs"] = " · ".join(specs_list)
        res["red_flags"] = red_flags
        return res

    res["interesting"] = False
    res["verdict"] = "SKIP"
    res["score"] = min(5, int(res.get("score") or 5))
    res["reason"] = f"{res.get('reason', '')} – weit weg ohne PayLivery".strip(" –")
    res["specs"] = " · ".join(specs_list)
    res["red_flags"] = red_flags
    return res


def evaluate_thinkcentre_tiny(ad: dict, detail: dict, profile: dict | None = None) -> dict:
    """Deterministische Bewertung für Lenovo ThinkCentre Tiny (ab Intel 8. Gen / Ryzen M75q)."""
    title = str(ad.get("title") or "").strip()
    desc = str(detail.get("description") or "").strip()
    full_text = f"{title}\n{desc}"
    title_low = title.lower()
    price = ad.get("price_num")

    # 1. Sofort-Ausschlüsse
    if RE_WANTED.search(title):
        return _build_result(False, 1, "SKIP", "Gesuch/Ankauf – kein Verkaufsangebot")

    has_pc_hint_title = bool(
        re.search(
            r"\b(thinkcentre|trinkcenter|tiny|mini[\s-]*pc|m720\w*|m920\w*|m70q\w*|m80q\w*|m90q\w*|m75q\w*|p330|p340|p350|p360)\b",
            title_low,
        )
    )
    if not has_pc_hint_title:
        return _build_result(False, 2, "SKIP", "Kein ThinkCentre/Mini-PC im Titel – wahrscheinlich Einzel-CPU")

    has_pc_model_in_title = bool(
        RE_MODEL_GEN12_PLUS.search(title)
        or RE_MODEL_GEN10_11.search(title)
        or RE_MODEL_GEN8_9.search(title)
        or RE_RYZEN_M75Q_G2.search(title)
        or RE_RYZEN_M75Q_G1.search(title)
    )
    if RE_ACCESSORY.search(title):
        is_bundle = bool(
            has_pc_model_in_title
            and re.search(r"\b(mini[\s-]*pc|pc)\b", title_low)
            and not re.search(
                r"\b(lüfter|luefter|kühler|kuehler|heatsink|netzteil|ladegerät|ladegeraet|"
                r"antenne|halterung|bracket|vesa|tio\s*2[247]|tiny[\s-]*in[\s-]*one|"
                r"blende|kabel|ersatzteil|leergehäuse|leergehaeuse|mainboard|riser)\b",
                title_low,
            )
        )
        if not is_bundle:
            return _build_result(False, 1, "SKIP", "Zubehör/Monitor – kein Mini-PC")
    if price is not None and price < 55:
        return _build_result(False, 1, "SKIP", f"Preis € {int(price)} zu niedrig (wahrscheinlich Zubehör/Platzhalter)")

    # Einzel-CPU ohne ThinkCentre-/Mini-PC-Hinweis nicht als Mini-PC bewerten
    if re.search(r"\b(cpu|prozessor)\b", title_low) and not re.search(
        r"\b(thinkcentre|trinkcenter|m720|m920|m70q|m80q|m90q|m75q|p330|p340|p350|mini[\s-]*pc)\b",
        title_low,
    ):
        return _build_result(False, 3, "SKIP", "Einzel-CPU (über CPU-Profil abgedeckt)")

    if RE_DEFECT.search(title) or re.search(
        r"\b(defekt|bastler|startet\s+nicht|kein\s+bild|bios[\s-]*passwort|bios[\s-]*lock|computrace|wasserschaden)\b",
        desc,
        re.IGNORECASE,
    ):
        return _build_result(False, 1, "SKIP", "Defekt, Bastler oder BIOS-Sperre")

    # Altes Modell eindeutig im Titel
    old_mod_m = RE_OLD_MODEL.search(title)
    if old_mod_m:
        return _build_result(False, 1, "SKIP", f"Zu altes/schwaches Modell ({old_mod_m.group(0).upper()})")

    # Alte/schwache CPU im Titel (nur wenn kein moderneres Modell als Ziel-Upgrade-Basis)
    old_cpu_m = RE_OLD_CPU.search(title)
    if old_cpu_m:
        return _build_result(False, 1, "SKIP", f"Alte CPU ({old_cpu_m.group(0)}) – mind. 8. Gen nötig")

    weak_title = RE_WEAK_CPU.search(title)
    if weak_title and not RE_STRONG_CPU_ANY.search(title):
        return _build_result(
            False,
            2,
            "SKIP",
            f"Schwache CPU ({weak_title.group(0)}) – gesucht wird fertiger i5/i7/Ryzen 5+",
        )

    weak_desc = RE_WEAK_CPU.search(desc)
    if (
        weak_desc
        and not RE_STRONG_CPU_ANY.search(full_text)
        and not re.search(r"\b(?:core\s*)?i[57]\b|\bryzen\s*[57]\b", title, re.IGNORECASE)
    ):
        return _build_result(
            False,
            2,
            "SKIP",
            f"Schwache CPU im Text ({weak_desc.group(0)}) – gesucht wird fertiger i5/i7/Ryzen 5+",
        )

    # 2. RAM / SSD / Flags
    ram_gb, ssd_gb = _extract_ram_ssd(full_text)
    spec_parts = []
    red_flags: list[str] = []

    no_psu = bool(re.search(r"\bohne\s+netzteil\b|\bkein\s+netzteil\b", full_text, re.IGNORECASE))
    no_ssd = bool(re.search(r"\bohne\s+(?:ssd|festplatte|nvme|hdd)\b|\bkeine\s+(?:ssd|festplatte)\b", full_text, re.IGNORECASE))
    no_ram = bool(re.search(r"\bohne\s+(?:ram|arbeitsspeicher)\b|\bkein\s+ram\b", full_text, re.IGNORECASE))
    if no_psu:
        red_flags.append("ohne Netzteil")
    if no_ssd:
        red_flags.append("ohne SSD")
    if no_ram:
        red_flags.append("ohne RAM")

    if ram_gb:
        spec_parts.append(f"{ram_gb} GB RAM")
    if ssd_gb:
        spec_parts.append(f"{ssd_gb // 1000} TB SSD" if ssd_gb >= 1000 else f"{ssd_gb} GB SSD")

    if price is None:
        return _build_result(False, 4, "SKIP", "Kein Preis angegeben")

    # 3. Modellklasse & Zielpreis-Matrix
    tier_name = ""
    market_hint = ""
    base_score = 0.0
    verdict = "SKIP"
    reason = ""

    # Gen 12/13/14
    if RE_MODEL_GEN12_PLUS.search(title) or RE_CPU_GEN12_PLUS.search(title) or (
        not has_pc_model_in_title and RE_MODEL_GEN12_PLUS.search(desc)
    ):
        tier_name = "Gen 12–14"
        market_hint = "Markt ~280–360 €"
        m_cpu = RE_CPU_GEN12_PLUS.search(full_text)
        if m_cpu:
            spec_parts.insert(0, m_cpu.group(1).upper())
        if price <= 230:
            base_score, verdict, reason = 9.5, "KAUFEN", f"Top-Deal {tier_name}"
        elif price <= 270:
            base_score, verdict, reason = 8.0, "KAUFEN", f"Sehr guter Preis für {tier_name}"
        elif price <= 300:
            base_score, verdict, reason = 7.0, "PRÜFEN", f"Fairer Preis für {tier_name}"
        else:
            return _build_result(False, 5, "SKIP", f"Über Zielpreis (€ {int(price)}, Ziel ≤ 270 € für {tier_name})", " · ".join(spec_parts), market_hint, red_flags)

    # Gen 10/11
    elif RE_MODEL_GEN10_11.search(title) or RE_CPU_GEN10_11.search(title):
        tier_name = "Gen 10/11"
        market_hint = "Markt ~200–250 €"
        m_cpu = RE_CPU_GEN10_11.search(full_text)
        if m_cpu:
            spec_parts.insert(0, m_cpu.group(1).upper())
        if price <= 160:
            base_score, verdict, reason = 9.5, "KAUFEN", f"Top-Deal {tier_name}"
        elif price <= 200:
            base_score, verdict, reason = 8.0, "KAUFEN", f"Sehr guter Preis für {tier_name}"
        elif price <= 215 and ram_gb >= 16:
            base_score, verdict, reason = 7.0, "PRÜFEN", f"Fairer Preis für {tier_name} (16 GB)"
        else:
            return _build_result(False, 5, "SKIP", f"Über Zielpreis (€ {int(price)}, Ziel ≤ 200–215 € für {tier_name})", " · ".join(spec_parts), market_hint, red_flags)

    # AMD Ryzen M75q Gen 2
    elif RE_RYZEN_M75Q_G2.search(title) or RE_RYZEN_M75Q_G2.search(desc):
        tier_name = "M75q Gen 2 (Ryzen)"
        market_hint = "Markt ~210–270 €"
        if price <= 165:
            base_score, verdict, reason = 9.5, "KAUFEN", f"Top-Deal {tier_name}"
        elif price <= 205:
            base_score, verdict, reason = 8.0, "KAUFEN", f"Sehr guter Preis für {tier_name}"
        elif price <= 225:
            base_score, verdict, reason = 7.0, "PRÜFEN", f"Fairer Preis für {tier_name}"
        else:
            return _build_result(False, 5, "SKIP", f"Über Zielpreis (€ {int(price)}, Ziel ≤ 205 € für {tier_name})", " · ".join(spec_parts), market_hint, red_flags)

    # AMD Ryzen M75q Gen 1
    elif RE_RYZEN_M75Q_G1.search(title):
        tier_name = "M75q Gen 1 (Ryzen 3000GE)"
        market_hint = "Markt ~150–190 €"
        if price <= 120:
            base_score, verdict, reason = 8.5, "KAUFEN", f"Günstiger {tier_name}"
        elif price <= 145:
            base_score, verdict, reason = 7.0, "PRÜFEN", f"Fairer {tier_name}"
        else:
            return _build_result(False, 4, "SKIP", f"Über Zielpreis (€ {int(price)}, Ziel ≤ 145 € für {tier_name})", " · ".join(spec_parts), market_hint, red_flags)

    # Gen 8/9 (M720q / M920q / M920x / P330)
    elif RE_MODEL_GEN8_9.search(title) or RE_CPU_GEN8_9_STRONG.search(title):
        tier_name = "Gen 8/9 (M720q/M920q)"
        market_hint = "Markt ~145–190 €"
        # Check CPU in full_text
        if RE_OLD_CPU.search(full_text) and not RE_CPU_GEN8_9_STRONG.search(full_text):
            return _build_result(False, 2, "SKIP", "Alte CPU im Beschreibungstext")

        strong_cpu = RE_CPU_GEN8_9_STRONG.search(full_text)

        if strong_cpu:
            cpu_label = strong_cpu.group(1).upper()
            spec_parts.insert(0, cpu_label)
            if price <= 120:
                base_score, verdict, reason = 9.5, "KAUFEN", f"Schnäppchen {tier_name} ({cpu_label})"
            elif price <= 150:
                base_score, verdict, reason = 8.0, "KAUFEN", f"Sehr guter Preis {tier_name} ({cpu_label})"
            elif price <= 165 and ram_gb >= 16:
                base_score, verdict, reason = 7.0, "PRÜFEN", f"Fairer Preis {tier_name} ({cpu_label}, 16 GB)"
            else:
                return _build_result(False, 5, "SKIP", f"Über Zielpreis (€ {int(price)}, Ziel ≤ 150–165 € für {tier_name})", " · ".join(spec_parts), market_hint, red_flags)
        else:
            if price <= 120:
                base_score, verdict, reason = 7.0, "PRÜFEN", f"Günstiger {tier_name} – CPU im Inserat prüfen"
            else:
                return _build_result(False, 4, "SKIP", f"Unklare CPU und € {int(price)} > 120 €", " · ".join(spec_parts), market_hint, red_flags)
    else:
        return _build_result(False, 2, "SKIP", "Kein passendes ThinkCentre Tiny ab 8. Gen erkannt")

    # 4. Modifikatoren (RAM, SSD, fehlende Teile; Versand/Standort zentral)
    adj = 0.0
    if ram_gb >= 16:
        adj += 0.5
    if ssd_gb >= 500:
        adj += 0.5
    if no_psu:
        adj -= 1.0
    if no_ssd:
        adj -= 0.5
    if no_ram:
        adj -= 0.5

    raw_score = base_score + adj
    final_score = max(1, min(10, int(round(raw_score))))
    min_score = int((profile or {}).get("min_score", 7))
    if final_score < min_score:
        return _build_result(
            False,
            final_score,
            "SKIP",
            f"{reason} (Abzug wegen {', '.join(red_flags) if red_flags else 'Ausstattung'})",
            " · ".join(spec_parts),
            market_hint,
            red_flags,
        )

    if final_score >= 8:
        verdict = "KAUFEN"
    res = _build_result(
        True,
        final_score,
        verdict,
        reason,
        " · ".join(spec_parts),
        market_hint,
        red_flags,
    )
    return _apply_shipping_and_location(res, ad, detail, raw_score, min_score)


def evaluate_cpu_lga1151v2(ad: dict, detail: dict, profile: dict | None = None) -> dict:
    """Deterministische Bewertung für 35W-CPUs (i5-8400T/8500T/9500T, i7-8700T/9700T)."""
    title = str(ad.get("title") or "").strip()
    desc = str(detail.get("description") or "").strip()
    full_text = f"{title}\n{desc}"
    price = ad.get("price_num")
    paylivery = bool(detail.get("paylivery"))

    if RE_WANTED.search(title):
        return _build_result(False, 1, "SKIP", "Gesuch – kein Verkaufsangebot")
    if RE_DEFECT.search(full_text):
        return _build_result(False, 1, "SKIP", "Defekt/ungetestet")
    if re.search(r"\b(engineering\s*sample|es\s*cpu|qs\s*cpu)\b", full_text, re.IGNORECASE):
        return _build_result(False, 1, "SKIP", "Engineering Sample (ES/QS)")

    # Komplette PCs gehören in die Mini-PC-Regel, nicht in den Einzel-CPU-Check
    if re.search(r"\b(mini[\s-]*pc|thinkcentre|optiplex|prodesk|elitedesk|ssd|nvme)\b", title, re.IGNORECASE):
        return _build_result(False, 3, "SKIP", "Komplett-PC statt Einzel-CPU")

    m = RE_CPU_ONLY_T.search(full_text)
    if not m:
        return _build_result(False, 2, "SKIP", "Keine 35W-T-CPU (8./9. Gen) erkannt")
    if price is None:
        return _build_result(False, 4, "SKIP", "Kein Preis angegeben")

    cpu = m.group(1).upper().replace(" ", "-")
    red_flags: list[str] = []
    if re.search(r"\bi[57][\s-]*(?:8500|9500|8700|9700)(?!t)\b", title, re.IGNORECASE):
        red_flags.append("65W-Version prüfen")

    if any(x in cpu for x in ("8700T", "9700T")):
        market_hint = "Markt ~95–130 €"
        if price <= 95:
            score, verdict, reason = 9, "KAUFEN", f"Top-Preis für {cpu}"
        elif price <= 115:
            score, verdict, reason = 8, "KAUFEN", f"Guter Preis für {cpu}"
        else:
            return _build_result(False, 5, "SKIP", f"Über Zielpreis (€ {int(price)}, Ziel ≤ 115 €)", cpu, market_hint, red_flags)
    elif "9500T" in cpu:
        market_hint = "Markt ~60–85 €"
        if price <= 65:
            score, verdict, reason = 9, "KAUFEN", f"Top-Preis für {cpu}"
        elif price <= 80:
            score, verdict, reason = 8, "KAUFEN", f"Guter Preis für {cpu}"
        else:
            return _build_result(False, 5, "SKIP", f"Über Zielpreis (€ {int(price)}, Ziel ≤ 80 €)", cpu, market_hint, red_flags)
    else:
        market_hint = "Markt ~50–75 €"
        if price <= 55:
            score, verdict, reason = 9, "KAUFEN", f"Top-Preis für {cpu}"
        elif price <= 70:
            score, verdict, reason = 8, "KAUFEN", f"Guter Preis für {cpu}"
        else:
            return _build_result(False, 5, "SKIP", f"Über Zielpreis (€ {int(price)}, Ziel ≤ 70 €)", cpu, market_hint, red_flags)

    raw_score = float(score)
    min_score = int((profile or {}).get("min_score", 7))
    res = _build_result(
        True,
        score,
        verdict,
        reason,
        cpu,
        market_hint,
        red_flags,
    )
    return _apply_shipping_and_location(res, ad, detail, raw_score, min_score)


def evaluate_dnp_printer(ad: dict, detail: dict, profile: dict | None = None) -> dict:
    """Deterministische Bewertung für DNP Fotodrucker (DS-RX1/DS620/DS40/QW410) & RX1-Mediasets."""
    title = str(ad.get("title") or "").strip()
    desc = str(detail.get("description") or "").strip()
    full_text = f"{title}\n{desc}"
    title_low = title.lower()
    price = ad.get("price_num")
    min_score = int((profile or {}).get("min_score", 7))

    if RE_WANTED.search(title):
        return _build_result(False, 1, "SKIP", "Gesuch/Ankauf – kein Verkaufsangebot")
    if re.search(r"\b(denon|freewheel|schraubkranz|papierauffang|wcm\s*2)\b", title_low):
        return _build_result(False, 1, "SKIP", "Kein DNP-Fotodrucker (Fremdartikel/Zubehör)")
    if re.search(r"\b(mieten|vermietung|verleih|buchen|gratis\s+test|tagespreis|pro\s+tag)\b", title_low):
        return _build_result(False, 1, "SKIP", "Vermietung/Werbung – kein Verkauf")
    if RE_DEFECT.search(title) or re.search(
        r"\b(defekt|bastler|papierstau\s+dauerhaft|totalschaden|druckkopf\s+defekt|ungetestet)\b",
        desc,
        re.IGNORECASE,
    ):
        return _build_result(False, 1, "SKIP", "Defekt/Bastler/ungetestet")

    has_media_kw = bool(
        re.search(r"\b(media(?:set)?|farbband|ribbon|verbrauchsmaterial|material|perforiert|gelocht|profi\s+drucke|mengenrabatt)\b", title_low)
        or (
            re.search(r"\b(papier|fotopapier|rollen|10\s*x\s*15|15\s*x\s*20|15\s*x\s*23|6\s*x\s*8|6\s*x\s*9|4\s*x\s*6|\d+\s*drucke)\b", title_low)
            and not re.search(r"\b(fotodrucker|printer)\b", title_low)
        )
    )

    if re.search(
        r"\b(wcm\s*plus|airprint|abdeckung|ständer|staender|standfuss|cover|flightcase|"
        r"auffangschale|scrap\s*box|tray|papierhalter|spindel|adapter)\b",
        title_low,
    ):
        return _build_result(False, 1, "SKIP", "DNP-Zubehör (kein Drucker/Mediaset)")
    if re.search(r"\b(koffer|tasche)\b", title_low) and not re.search(
        r"\b(inkl\.?\s+koffer|inkl\.?\s+case|mit\s+koffer|fotobox|photobox)\b", title_low
    ):
        return _build_result(False, 1, "SKIP", "DNP-Zubehör (Koffer/Tasche)")

    if price is None:
        return _build_result(False, 4, "SKIP", "Kein Preis angegeben")

    # Kategorie A: Mediaset / Papier / Material
    if has_media_kw:
        is_rx1 = bool(re.search(r"\brx1(?:hs)?\b", full_text, re.IGNORECASE))
        is_other_dnp = bool(re.search(r"\b(ds[\s-]*620|ds[\s-]*40|ds[\s-]*80|ds[\s-]*820|qw[\s-]*410)\b", title_low))
        if is_other_dnp and not is_rx1:
            return _build_result(False, 2, "SKIP", "Mediaset für anderes DNP-Modell (kein RX1)")
        if is_rx1:
            market_hint = "Markt ~160–170 €"
            if price <= 90:
                score, verdict, reason = 9.5, "KAUFEN", "Top-Deal DNP RX1 Mediaset"
            elif price <= 115:
                score, verdict, reason = 8.0, "KAUFEN", "Günstiges DNP RX1 Mediaset"
            else:
                return _build_result(False, 5, "SKIP", f"RX1 Mediaset über Zielpreis (€ {int(price)}, Ziel ≤ 115 €)", market_hint=market_hint)
            res = _build_result(True, score, verdict, reason, "RX1 Mediaset", market_hint)
            return _apply_shipping_and_location(res, ad, detail, score, min_score)
        return _build_result(False, 2, "SKIP", "DNP-Verbrauchsmaterial ohne RX1-Bezug")

    # Kategorie B: DNP Fotodrucker oder Komplett-Fotobox mit DNP
    spec_parts: list[str] = []
    red_flags: list[str] = []
    incl_paper = bool(re.search(r"\b(inkl\.?\s*(?:papier|media|rolle)|mit\s+(?:papier|media|restrolle|rolle))\b", full_text, re.IGNORECASE))
    if incl_paper:
        spec_parts.append("inkl. Papier")

    if re.search(r"\b(ds[\s-]*rx1(?:hs)?|rx1(?:hs)?)\b", title_low):
        spec_parts.insert(0, "DNP DS-RX1")
        market_hint = "Neupreis ~630–710 € netto"
        if price <= 380:
            score, verdict, reason = 9.5, "KAUFEN", "No-Brainer DNP DS-RX1"
        elif price <= 450:
            score, verdict, reason = 8.0, "KAUFEN", "Sehr guter Preis für DNP DS-RX1"
        elif price <= 520 and incl_paper:
            score, verdict, reason = 7.0, "PRÜFEN", "Fairer DS-RX1 inkl. Papier"
        else:
            return _build_result(False, 5, "SKIP", f"Über Zielpreis (€ {int(price)}, Ziel ≤ 450 € bzw. 520 € inkl. Papier)", " · ".join(spec_parts), market_hint)
    elif re.search(r"\b(ds[\s-]*620a?|qw[\s-]*410|ds[\s-]*820)\b", title_low):
        m = re.search(r"\b(ds[\s-]*620a?|qw[\s-]*410|ds[\s-]*820)\b", title_low)
        model_lbl = m.group(1).upper().replace(" ", "") if m else "DNP"
        spec_parts.insert(0, model_lbl)
        market_hint = "Neupreis ~950–1050 €"
        if price <= 480:
            score, verdict, reason = 9.5, "KAUFEN", f"No-Brainer {model_lbl}"
        elif price <= 580:
            score, verdict, reason = 8.0, "KAUFEN", f"Sehr guter Preis für {model_lbl}"
        else:
            return _build_result(False, 5, "SKIP", f"Über Zielpreis (€ {int(price)}, Ziel ≤ 580 €)", " · ".join(spec_parts), market_hint)
    elif re.search(r"\bds[\s-]*40\b", title_low):
        spec_parts.insert(0, "DNP DS40")
        market_hint = "Markt ~350–450 € (Auslaufmodell)"
        if price <= 360:
            score, verdict, reason = 9.0, "KAUFEN", "Günstiger DNP DS40 (Nebendrucker)"
        elif price <= 450:
            score, verdict, reason = 7.5, "PRÜFEN", "DNP DS40 Nebendrucker-Option"
            red_flags.append("DS40 Auslaufmodell – Gesamtzähler/Prints erfragen!")
        else:
            return _build_result(False, 5, "SKIP", f"DS40 über Zielpreis (€ {int(price)}, Ziel ≤ 450 €)", " · ".join(spec_parts), market_hint)
    elif re.search(r"\b(fotobox|photobox)\b", title_low) and re.search(r"\bdnp\b", full_text, re.IGNORECASE):
        spec_parts.insert(0, "Fotobox + DNP")
        if price <= 750:
            score, verdict, reason = 8.0, "PRÜFEN", "Fotobox-Komplettpaket mit DNP"
            market_hint = "Einzel-RX1 neu ~630–710 € netto"
        else:
            return _build_result(False, 5, "SKIP", f"Fotobox-Paket über Zielpreis (€ {int(price)}, Ziel ≤ 750 €)", " · ".join(spec_parts))
    else:
        return _build_result(False, 2, "SKIP", "Kein DNP-Drucker oder RX1-Mediaset im Titel")

    raw_score = score + (0.5 if incl_paper else 0.0)
    final_score = max(1, min(10, int(round(raw_score))))
    if final_score < min_score:
        return _build_result(False, final_score, "SKIP", reason, " · ".join(spec_parts), market_hint, red_flags)
    # DS40 bei > 360 EUR bleibt bewusst "PRÜFEN" (erst Zählerstand klären!)
    if re.search(r"\bds[\s-]*40\b", title_low) and price > 360:
        verdict = "PRÜFEN"
    res = _build_result(True, final_score, verdict, reason, " · ".join(spec_parts), market_hint, red_flags)
    return _apply_shipping_and_location(res, ad, detail, raw_score, min_score)


RE_CANON_EOS_MODEL = re.compile(
    r"\beos\s*(100|200|250|1000|1100|1200|1300|2000|4000|600|650|700|750|760|800|850)\s*d\b"
    r"|\beos\s*(m50|r50|r100)\b",
    re.IGNORECASE,
)


def evaluate_canon_camera(ad: dict, detail: dict, profile: dict | None = None) -> dict:
    """Deterministische Bewertung für EDSDK-kompatible Canon EOS Fotobox-Kameras."""
    title = str(ad.get("title") or "").strip()
    desc = str(detail.get("description") or "").strip()
    full_text = f"{title}\n{desc}"
    title_low = title.lower()
    price = ad.get("price_num")
    location = str(ad.get("location") or "")
    paylivery = bool(detail.get("paylivery"))

    if RE_WANTED.search(title):
        return _build_result(False, 1, "SKIP", "Gesuch/Ankauf – kein Verkaufsangebot")

    m_mod = RE_CANON_EOS_MODEL.search(title)
    if not m_mod:
        return _build_result(False, 1, "SKIP", "Kein Canon EOS Kamera-Body im Titel (Objektiv/Zubehör)")

    model_key = (f"{m_mod.group(1)}D" if m_mod.group(1) else m_mod.group(2)).upper()

    if model_key == "4000D":
        return _build_result(False, 1, "SKIP", "EOS 4000D – Plastikbajonett & kein Mittenkontakt")

    if re.search(
        r"\b(nur\s+tasche|akku|akkus|ladeger[äa]t|netzteil|fernausl[öo]ser|dummy[\s-]*akku|"
        r"tragegurt|handbuch|leerkarton|ovp\s+ohne|nur\s+ovp|nur\s+karton|patona|"
        r"hard\s+case|camera\s+case|camera\s+bag|tripod|stativ|adapterring|kompatibel\s+mit)\b",
        title_low,
    ):
        return _build_result(False, 1, "SKIP", "Kamera-Zubehör – kein Body")
    if price is not None and price < 55:
        return _build_result(False, 1, "SKIP", f"Preis € {int(price)} zu niedrig (wahrscheinlich Zubehör)")

    if RE_DEFECT.search(title) or re.search(
        r"\b(defekt|bastler|err\s*01|err\s*20|err\s*99|verschluss\s+defekt|spiegel\s+defekt|display\s+defekt|wasserschaden)\b",
        full_text,
        re.IGNORECASE,
    ):
        return _build_result(False, 1, "SKIP", "Defekt/Bastler/Error-Code")

    if price is None:
        return _build_result(False, 4, "SKIP", "Kein Preis angegeben")

    has_lens = bool(
        re.search(r"\b(18[\s-]*55|18[\s-]*135|18[\s-]*250|24\s*mm|35\s*mm|40\s*mm|50\s*mm|objektiv|kit|mit\s+zwei\s+objektiven)\b", full_text, re.IGNORECASE)
    )
    red_flags: list[str] = []
    if model_key == "2000D":
        red_flags.append("Blitzschuh ggf. ohne Mittenkontakt (Godox TTL-Trigger prüfen)")
    if re.search(r"\bohne\s+akku\b|\bkein\s+akku\b", full_text, re.IGNORECASE):
        red_flags.append("ohne Akku")
    if re.search(r"\bohne\s+ladeger[äa]t\b|\bkein\s+ladeger[äa]t\b", full_text, re.IGNORECASE):
        red_flags.append("ohne Ladegerät")
    if re.search(r"kratzer\s+auf\s+(?:der\s+)?linse|objektiv\s+weist\s+kratzer\s+auf", full_text, re.IGNORECASE):
        red_flags.append("Kratzer am Objektiv")

    spec_parts = [f"EOS {model_key}"]
    if has_lens:
        spec_parts.append("inkl. Objektiv")

    score = 0.0
    verdict = "SKIP"
    reason = ""
    market_hint = ""

    if model_key in ("200D", "250D"):
        market_hint = "Markt ~260–340 €"
        if price <= 210:
            score, verdict, reason = 9.5, "KAUFEN", f"Schnäppchen EOS {model_key} (Dual Pixel AF)"
        elif price <= 240:
            score, verdict, reason = 8.0, "KAUFEN", f"Sehr guter Preis EOS {model_key}"
        elif price <= 265 and has_lens:
            score, verdict, reason = 7.0, "PRÜFEN", f"Fairer Preis EOS {model_key} Kit"
        else:
            return _build_result(False, 5, "SKIP", f"Über Zielpreis (€ {int(price)}, Ziel ≤ 240–265 €)", " · ".join(spec_parts), market_hint, red_flags)
    elif model_key == "100D":
        market_hint = "Markt ~150–210 €"
        if price <= 125:
            score, verdict, reason = 9.5, "KAUFEN", "Schnäppchen EOS 100D (ultrakompakt)"
        elif price <= 150:
            score, verdict, reason = 8.0, "KAUFEN", "Guter Preis EOS 100D"
        elif price <= 165 and has_lens:
            score, verdict, reason = 7.0, "PRÜFEN", "Fairer Preis EOS 100D Kit"
        else:
            return _build_result(False, 5, "SKIP", f"Über Zielpreis (€ {int(price)}, Ziel ≤ 150–165 €)", " · ".join(spec_parts), market_hint, red_flags)
    elif model_key == "1300D":
        market_hint = "Markt ~120–170 €"
        if price <= 105:
            score, verdict, reason = 9.5, "KAUFEN", "Schnäppchen EOS 1300D"
        elif price <= 115:
            score, verdict, reason = 8.0, "KAUFEN", "Guter Preis EOS 1300D"
        elif price <= 135 and has_lens:
            score, verdict, reason = 7.0, "PRÜFEN", "Fairer Preis EOS 1300D Kit"
        else:
            return _build_result(False, 5, "SKIP", f"Über Zielpreis (€ {int(price)}, Ziel ≤ 115–135 €)", " · ".join(spec_parts), market_hint, red_flags)
    elif model_key == "2000D":
        market_hint = "Markt ~180–250 €"
        if price <= 150:
            score, verdict, reason = 9.0, "KAUFEN", "Schnäppchen EOS 2000D (24 MP)"
        elif price <= 175:
            score, verdict, reason = 8.0, "KAUFEN", "Guter Preis EOS 2000D"
        elif price <= 195 and has_lens:
            score, verdict, reason = 7.0, "PRÜFEN", "Fairer Preis EOS 2000D Kit"
        else:
            return _build_result(False, 5, "SKIP", f"Über Zielpreis (€ {int(price)}, Ziel ≤ 175–195 €)", " · ".join(spec_parts), market_hint, red_flags)
    elif model_key in ("600D", "650D"):
        market_hint = "Markt ~120–180 €"
        if price <= 135:
            score, verdict, reason = 8.5, "KAUFEN", f"Guter Preis EOS {model_key}"
        elif price <= 155 and has_lens:
            score, verdict, reason = 7.0, "PRÜFEN", f"Fairer Preis EOS {model_key} Kit"
        else:
            return _build_result(False, 5, "SKIP", f"Über Zielpreis (€ {int(price)}, Ziel ≤ 135 €)", " · ".join(spec_parts), market_hint, red_flags)
    elif model_key in ("700D", "750D", "760D", "800D", "850D"):
        market_hint = "Markt ~180–260 €"
        if price <= 185:
            score, verdict, reason = 9.0, "KAUFEN", f"Guter Preis EOS {model_key}"
        elif price <= 215 and has_lens:
            score, verdict, reason = 7.0, "PRÜFEN", f"Fairer Preis EOS {model_key} Kit"
        else:
            return _build_result(False, 5, "SKIP", f"Über Zielpreis (€ {int(price)}, Ziel ≤ 185 €)", " · ".join(spec_parts), market_hint, red_flags)
    elif model_key in ("1000D", "1100D", "1200D"):
        market_hint = "Markt ~60–110 €"
        if price <= 75:
            score, verdict, reason = 9.0, "KAUFEN", f"Sehr günstige Ersatz-EOS {model_key}"
        elif price <= 95 and has_lens:
            score, verdict, reason = 7.5, "PRÜFEN", f"Fairer Preis EOS {model_key} Kit"
        else:
            return _build_result(False, 4, "SKIP", f"Über Zielpreis (€ {int(price)}, Ziel ≤ 75–95 €)", " · ".join(spec_parts), market_hint, red_flags)
    elif model_key in ("M50", "R50", "R100"):
        market_hint = "Markt ~300–450 €"
        if price <= 290:
            score, verdict, reason = 9.0, "KAUFEN", f"Schnäppchen EOS {model_key}"
        elif price <= 340 and has_lens:
            score, verdict, reason = 7.0, "PRÜFEN", f"Fairer Preis EOS {model_key} Kit"
        else:
            return _build_result(False, 5, "SKIP", f"Über Zielpreis (€ {int(price)}, Ziel ≤ 290 €)", " · ".join(spec_parts), market_hint, red_flags)
    else:
        return _build_result(False, 2, "SKIP", f"Nicht bewertetes Modell ({model_key})")

    if has_lens:
        score += 0.5
    if any("ohne Akku" in rf or "ohne Ladegerät" in rf or "Kratzer" in rf for rf in red_flags):
        score -= 1.0

    raw_score = score
    final_score = max(1, min(10, int(round(raw_score))))
    min_score = int((profile or {}).get("min_score", 7))
    if final_score < min_score:
        return _build_result(
            False,
            final_score,
            "SKIP",
            f"{reason} (Abzug: {', '.join(red_flags)})",
            " · ".join(spec_parts),
            market_hint,
            red_flags,
        )
    if final_score >= 8:
        verdict = "KAUFEN"
    res = _build_result(True, final_score, verdict, reason, " · ".join(spec_parts), market_hint, red_flags)
    return _apply_shipping_and_location(res, ad, detail, raw_score, min_score)


def evaluate_with_gemini(
    ad: dict,
    detail: dict,
    prompt_rule: str,
    api_key: str,
    model: str = DEFAULT_GEMINI_MODEL,
    timeout: int = 15,
) -> dict | None:
    """Bewertet ein Inserat per Gemini REST API (JSON-Output). None bei Fehler/fehlendem Key."""
    if not api_key or not prompt_rule:
        return None

    desc = (detail.get("description") or "")[:2500]
    prompt = (
        "Du bist ein knallharter österreichischer Hardware- & Willhaben-Einkaufsberater.\n"
        f"Suchkriterium des Käufers: {prompt_rule}\n\n"
        "Inserat:\n"
        f"- Titel: {ad.get('title', '')}\n"
        f"- Preis: {ad.get('price_display', '')}\n"
        f"- Ort: {ad.get('location', '')}\n"
        f"- PayLivery: {'Ja' if detail.get('paylivery') else 'Nein/Unbekannt'}\n"
        f"- Verkäufer: {detail.get('seller_type', 'Unbekannt')}\n"
        f"- Beschreibung:\n{desc}\n\n"
        "Antworte AUSSCHLIESSLICH als JSON mit den Schlüsseln:\n"
        '{"interesting": bool, "score": 1-10, "verdict": "KAUFEN"|"PRÜFEN"|"SKIP", '
        '"reason": "max. 140 Zeichen auf Deutsch", "market_hint": "z.B. Markt ~150 €", '
        '"red_flags": ["kurz"]}'
    )

    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.1,
            "responseMimeType": "application/json",
        },
    }
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model}:generateContent?key={api_key}"
    )
    req = urllib.request.Request(
        url,
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
        text = raw["candidates"][0]["content"]["parts"][0]["text"]
        parsed = json.loads(text)
        score = max(1, min(10, int(parsed.get("score", 5))))
        verdict = str(parsed.get("verdict") or ("KAUFEN" if score >= 8 else "PRÜFEN" if score >= 7 else "SKIP")).upper()
        if verdict not in ("KAUFEN", "PRÜFEN", "SKIP"):
            verdict = "PRÜFEN" if score >= 7 else "SKIP"
        return _build_result(
            bool(parsed.get("interesting", score >= 7)),
            score,
            verdict,
            str(parsed.get("reason") or "").strip()[:180],
            market_hint=str(parsed.get("market_hint") or "").strip()[:60],
            red_flags=[str(x)[:50] for x in (parsed.get("red_flags") or [])[:4]],
            source="gemini",
        )
    except Exception:
        return None


def evaluate_ad(ad: dict, detail: dict, query: dict, cfg: dict) -> dict | None:
    """Wählt den passenden Evaluator (Regel-Engine und/oder Gemini Flash)."""
    evaluator = str(query.get("evaluator") or "").strip().lower()
    ai_rule = str(query.get("ai_rule") or "").strip()
    api_key = str(cfg.get("GEMINI_API_KEY") or "").strip()
    model = str(cfg.get("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL).strip()
    min_score = int(query.get("min_score") or 7)

    if evaluator == "thinkcentre_tiny":
        res = evaluate_thinkcentre_tiny(ad, detail, query)
        if api_key and ai_rule and res["score"] >= 6:
            ai_res = evaluate_with_gemini(ad, detail, ai_rule, api_key, model)
            if ai_res:
                ai_res["specs"] = res.get("specs", "")
                if not ai_res.get("market_hint"):
                    ai_res["market_hint"] = res.get("market_hint", "")
                ai_res["interesting"] = ai_res["interesting"] and ai_res["score"] >= min_score
                return ai_res
        res["interesting"] = res["interesting"] and res["score"] >= min_score
        return res

    if evaluator == "cpu_lga1151v2":
        res = evaluate_cpu_lga1151v2(ad, detail, query)
        if api_key and ai_rule and res["score"] >= 6:
            ai_res = evaluate_with_gemini(ad, detail, ai_rule, api_key, model)
            if ai_res:
                ai_res["specs"] = res.get("specs", "")
                ai_res["interesting"] = ai_res["interesting"] and ai_res["score"] >= min_score
                return ai_res
        res["interesting"] = res["interesting"] and res["score"] >= min_score
        return res

    if evaluator == "dnp_printer":
        res = evaluate_dnp_printer(ad, detail, query)
        if api_key and ai_rule and res["score"] >= 6:
            ai_res = evaluate_with_gemini(ad, detail, ai_rule, api_key, model)
            if ai_res:
                ai_res["specs"] = res.get("specs", "")
                if not ai_res.get("market_hint"):
                    ai_res["market_hint"] = res.get("market_hint", "")
                ai_res["interesting"] = ai_res["interesting"] and ai_res["score"] >= min_score
                return ai_res
        res["interesting"] = res["interesting"] and res["score"] >= min_score
        return res

    if evaluator == "canon_camera":
        res = evaluate_canon_camera(ad, detail, query)
        if api_key and ai_rule and res["score"] >= 6:
            ai_res = evaluate_with_gemini(ad, detail, ai_rule, api_key, model)
            if ai_res:
                ai_res["specs"] = res.get("specs", "")
                if not ai_res.get("market_hint"):
                    ai_res["market_hint"] = res.get("market_hint", "")
                ai_res["interesting"] = ai_res["interesting"] and ai_res["score"] >= min_score
                return ai_res
        res["interesting"] = res["interesting"] and res["score"] >= min_score
        return res

    if ai_rule:
        if api_key:
            ai_res = evaluate_with_gemini(ad, detail, ai_rule, api_key, model)
            if ai_res:
                ai_res["interesting"] = ai_res["interesting"] and ai_res["score"] >= min_score
                return ai_res
        return _build_result(
            True,
            7,
            "PRÜFEN",
            "KI-Key nicht gesetzt/offline – ungefiltert durchgeleitet",
            source="fallback",
        )

    # Keine KI-/Regel-Bewertung gewünscht (klassisches Verhalten)
    return None
