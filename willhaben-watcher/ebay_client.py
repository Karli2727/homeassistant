#!/usr/bin/env python3
"""Offizielle eBay Browse API Anbindung (EBAY_DE mit AT-Versandkosten nach 3033)."""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path
import time
import urllib.error
import urllib.parse
import urllib.request

TOKEN_URL = "https://api.ebay.com/identity/v1/oauth2/token"
SEARCH_URL = "https://api.ebay.com/buy/browse/v1/item_summary/search"
DEFAULT_SCOPE = "https://api.ebay.com/oauth/api_scope"
DEFAULT_CACHE_PATH = Path("/tmp/ebay_oauth_token.json")

EU_COUNTRIES = {
    "AT", "DE", "NL", "BE", "FR", "IT", "ES", "PL", "CZ", "SK", "HU", "SI", "HR",
    "DK", "SE", "FI", "IE", "PT", "LU", "RO", "BG", "GR", "EE", "LV", "LT", "CY", "MT",
}


def get_access_token(
    client_id: str,
    client_secret: str,
    cache_path: Path = DEFAULT_CACHE_PATH,
    timeout: int = 15,
) -> str:
    """Holt ein OAuth2-Client-Credentials-Token (mit lokalem Datei-Cache)."""
    if not client_id or not client_secret:
        raise ValueError("EBAY_CLIENT_ID oder EBAY_CLIENT_SECRET fehlt.")

    now = time.time()
    try:
        if cache_path.exists():
            cached = json.loads(cache_path.read_text(encoding="utf-8"))
            if cached.get("access_token") and float(cached.get("expires_at", 0)) > now + 300:
                return str(cached["access_token"])
    except (OSError, ValueError, json.JSONDecodeError):
        pass

    auth_raw = f"{client_id}:{client_secret}".encode("utf-8")
    auth_b64 = base64.b64encode(auth_raw).decode("ascii")
    body = urllib.parse.urlencode(
        {"grant_type": "client_credentials", "scope": DEFAULT_SCOPE}
    ).encode("utf-8")

    req = urllib.request.Request(
        TOKEN_URL,
        data=body,
        headers={
            "Authorization": f"Basic {auth_b64}",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    token = str(data.get("access_token") or "")
    expires_in = int(data.get("expires_in") or 7200)
    if not token:
        raise RuntimeError(f"Kein access_token in eBay OAuth-Antwort: {data}")

    try:
        tmp = cache_path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps({"access_token": token, "expires_at": now + expires_in}),
            encoding="utf-8",
        )
        os.chmod(tmp, 0o600)
        tmp.replace(cache_path)
    except OSError:
        pass

    return token


def _extract_keyword(query: dict) -> str:
    kw = str(query.get("ebay_keyword") or "").strip()
    if kw:
        return kw
    search_url = str(query.get("search_url") or "")
    if search_url:
        qs = urllib.parse.parse_qs(urllib.parse.urlsplit(search_url).query)
        vals = qs.get("keyword") or []
        if vals and vals[0].strip():
            return vals[0].strip()
    return str(query.get("label") or "").strip()


def _to_eur(price_obj: dict | None) -> float | None:
    if not isinstance(price_obj, dict):
        return None
    val = price_obj.get("value")
    cur = str(price_obj.get("currency") or "").upper()
    if val is not None and cur == "EUR":
        try:
            return float(val)
        except (TypeError, ValueError):
            pass
    c_val = price_obj.get("convertedFromValue")
    c_cur = str(price_obj.get("convertedFromCurrency") or "").upper()
    if c_val is not None and cur == "EUR":
        try:
            return float(val)
        except (TypeError, ValueError):
            pass
    if c_val is not None and c_cur == "EUR":
        try:
            return float(c_val)
        except (TypeError, ValueError):
            pass
    return None


def fetch_ebay_ads(
    query: dict,
    client_id: str,
    client_secret: str,
    timeout: int = 15,
) -> tuple[int, list[dict]]:
    """Sucht auf EBAY_DE (inkl. Versandkosten nach 3033 AT, Sofort-Kaufen, ohne Defekt)."""
    keyword = _extract_keyword(query)
    if not keyword:
        return 0, []

    token = get_access_token(client_id, client_secret, timeout=timeout)
    max_price = query.get("max_price")
    min_price = query.get("min_price")

    p_from = int(min_price) if min_price is not None else 20
    price_filter = (
        f"price:[{p_from}..{int(max_price)}]"
        if max_price is not None
        else f"price:[{p_from}..]"
    )

    filters = [
        "deliveryCountry:AT",
        "buyingOptions:{FIXED_PRICE}",
        "priceCurrency:EUR",
        "conditions:{1000|1500|2000|2500|3000|4000|5000}",
        price_filter,
    ]
    params = urllib.parse.urlencode(
        {
            "q": keyword,
            "sort": "newlyListed",
            "limit": "25",
            "filter": ",".join(filters),
        }
    )
    req = urllib.request.Request(
        f"{SEARCH_URL}?{params}",
        headers={
            "Authorization": f"Bearer {token}",
            "X-EBAY-C-MARKETPLACE-ID": "EBAY_DE",
            "X-EBAY-C-ENDUSERCTX": "contextualLocation=country%3DAT%2Czip%3D3033",
            "Accept": "application/json",
            "Accept-Language": "de-DE,de;q=0.9",
        },
        method="GET",
    )

    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    total = int(data.get("total") or 0)
    summaries = data.get("itemSummaries") or []
    excludes: list[str] = query.get("excludes") or []

    ads: list[dict] = []
    for item in summaries:
        item_id = str(item.get("itemId") or "").strip()
        title = str(item.get("title") or "").strip()
        if not item_id or not title:
            continue

        item_price = _to_eur(item.get("price"))
        if item_price is None:
            continue

        ship_cost: float | None = None
        ship_opts = item.get("shippingOptions") or []
        if isinstance(ship_opts, list) and ship_opts:
            opt0 = ship_opts[0] if isinstance(ship_opts[0], dict) else {}
            sc = _to_eur(opt0.get("shippingCost"))
            if sc is not None:
                ship_cost = sc

        total_price = item_price + (ship_cost if ship_cost is not None else 0.0)
        if max_price is not None and total_price > float(max_price) + 15.0:
            continue

        if ship_cost is None:
            price_display = f"€ {int(round(item_price))}"
        elif ship_cost <= 0.01:
            price_display = f"€ {int(round(total_price))} (Gratisvers.)"
        else:
            price_display = f"€ {int(round(total_price))} (inkl. € {int(round(ship_cost))} Vers.)"

        short_desc = str(item.get("shortDescription") or "").strip()
        condition = str(item.get("condition") or "").strip()
        if excludes:
            haystack = f"{title} {short_desc}".lower()
            if any(ex in haystack for ex in excludes):
                continue

        loc_obj = item.get("itemLocation") if isinstance(item.get("itemLocation"), dict) else {}
        country = str(loc_obj.get("country") or "").upper().strip()
        postal = str(loc_obj.get("postalCode") or "").strip()
        location = f"{postal} {country}".strip() if (postal or country) else "eBay"

        seller_obj = item.get("seller") if isinstance(item.get("seller"), dict) else {}
        fb_pct = seller_obj.get("feedbackPercentage")
        seller_name = str(seller_obj.get("username") or "").strip()
        seller_type = f"eBay ({seller_name}, {fb_pct}%)" if seller_name and fb_pct else "eBay"

        img_obj = item.get("image") if isinstance(item.get("image"), dict) else {}
        img_url = str(img_obj.get("imageUrl") or "")
        ad_url = str(item.get("itemWebUrl") or "")
        published = str(item.get("itemCreationDate") or "")

        prefetched_detail = {
            "description": "\n".join([x for x in (condition, short_desc) if x]).strip(),
            "paylivery": True,
            "paylivery_price": ship_cost,
            "buy_now": True,
            "country": country,
            "district": country,
            "seller_type": seller_type,
            "source": "ebay",
            "fetched": True,
        }

        ads.append(
            {
                "id": f"ebay_{item_id}",
                "source": "ebay",
                "title": title,
                "price_display": price_display,
                "price_num": total_price,
                "location": location,
                "url": ad_url,
                "image": img_url,
                "published": published,
                "prefetched_detail": prefetched_detail,
            }
        )

    return total, ads
