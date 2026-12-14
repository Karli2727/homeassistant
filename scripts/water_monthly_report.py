#!/usr/bin/env python3
"""
Wasser-Monatsanalyse, 5-Jahres-Pegel-/Niederschlagsvergleich & Tränker-Leck-Wächter.

Liest direkt aus Home Assistant Long-Term Statistics (home-assistant_v2.db, read-only),
kombiniert sie mit lokalen GeoSphere Austria Niederschlagsdaten (SPARTACUS 1km + INCA 1h)
sowie der lokalen HmIP-SWO-PL Wetterstation und publiziert das fertige Dashboard-Payload
an `sensor.wasser_monatsanalyse` in Home Assistant.
"""

from __future__ import annotations

import datetime
import json
import os
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.request
from collections import defaultdict
from pathlib import Path
from typing import Any

# --- Konfiguration ------------------------------------------------------------
LAT = 48.12450739883211
LON = 15.925261974334719
CISTERN_LITERS_PER_PCT = 51.2  # Kalibriert aus 200 reinen Entnahmestunden (Median)

DB_PATH = Path(os.environ.get("HA_DB_PATH", "/home/pi/homeassistant/home-assistant_v2.db"))
CACHE_PATH = Path(os.environ.get("WATER_CACHE_PATH", "/home/pi/homeassistant/water_precip_cache.json"))
HA_BASE_URL = os.environ.get("HA_BASE_URL", "http://127.0.0.1:8123/api")

GEO_SPARTACUS_URL = "https://dataset.api.hub.geosphere.at/v1/timeseries/historical/spartacus-v2-1d-1km"
GEO_INCA_URL = "https://dataset.api.hub.geosphere.at/v1/timeseries/historical/inca-v1-1h-1km"
OPENMETEO_ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
OPENMETEO_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

MONTH_NAMES_DE = {
    1: "Jänner",
    2: "Februar",
    3: "März",
    4: "April",
    5: "Mai",
    6: "Juni",
    7: "Juli",
    8: "August",
    9: "September",
    10: "Oktober",
    11: "November",
    12: "Dezember",
}
MONTH_SHORT_DE = {
    1: "Jän", 2: "Feb", 3: "Mär", 4: "Apr", 5: "Mai", 6: "Jun",
    7: "Jul", 8: "Aug", 9: "Sep", 10: "Okt", 11: "Nov", 12: "Dez",
}

KNOWN_ANNOTATIONS: dict[str, str] = {
    "2025-09": "⚠️ Tränker-Leck + FF",
    "2025-10": "⚠️ Tränker-Leck + FF",
    "2025-11": "⚠️ Tränker-Leck + FF",
    "2025-12": "⚠️ Leck/FF bis 13.12.",
}


def load_ha_token() -> str:
    """Lädt das HA Long-Lived Token aus ENV oder bestehenden Pi-Skripten."""
    tok = os.environ.get("HA_TOKEN", "").strip()
    if tok:
        return tok
    for candidate in ("/home/pi/mcp-server/health_check.py", "/home/pi/scripts/pharos_monitor_oben.py"):
        p = Path(candidate)
        if not p.exists():
            continue
        txt = p.read_text(encoding="utf-8", errors="ignore")
        m = re.search(r'"HA_TOKEN"\s*,\s*"([^"]+)"', txt)
        if m:
            return m.group(1)
        m2 = re.search(r'DEFAULT_HA_TOKEN\s*=\s*"([^"]+)"', txt)
        if m2:
            return m2.group(1)
    raise RuntimeError("HA_TOKEN nicht gefunden (ENV oder /home/pi/mcp-server/health_check.py).")


def ha_request(method: str, endpoint: str, token: str, payload: dict[str, Any] | None = None) -> Any:
    """Führt einen HTTP-Request gegen die Home Assistant REST API aus."""
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        f"{HA_BASE_URL}/{endpoint.lstrip('/')}",
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        raw = resp.read().decode("utf-8")
        return json.loads(raw) if raw else {}


def fetch_json(url: str, timeout: int = 20) -> Any:
    """Lädt JSON von einer externen HTTP/HTTPS-URL."""
    req = urllib.request.Request(url, headers={"User-Agent": "KleinPi-WaterMonitor/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def load_or_refresh_precip_cache(today: datetime.date, token: str) -> dict[str, Any]:
    """
    Lädt /home/pi/homeassistant/water_precip_cache.json und aktualisiert GeoSphere + HmIP-Livewerte.
    Historische Jahre werden einmalig gecacht; aktuelle Tage werden alle 3 Stunden aktualisiert.
    """
    cache: dict[str, Any] = {
        "geosphere_daily": {},   # YYYY-MM-DD -> float mm
        "openmeteo_daily": {},   # YYYY-MM-DD -> float mm (Fallback)
        "hmip_daily": {},        # YYYY-MM-DD -> float mm (from wettersensor_today_rain / live)
        "hmip_total_baseline": {},  # month -> {"start_val": float, "start_date": str, "last_val": float}
        "last_geo_hist_sync": 0,
        "last_geo_live_sync": 0,
    }
    if CACHE_PATH.exists():
        try:
            loaded = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                cache.update(loaded)
        except Exception:
            pass

    now_ts = int(time.time())
    yesterday_str = (today - datetime.timedelta(days=1)).isoformat()
    today_str = today.isoformat()

    # 1. GeoSphere SPARTACUS (2021-01-01 bis gestern) - einmal täglich bzw. initial komplett
    need_hist = (
        not cache["geosphere_daily"]
        or (now_ts - int(cache.get("last_geo_hist_sync", 0)) > 21600)
    )
    if need_hist:
        # Wenn Basisjahre 2021..vorjahr bereits voll, nur letztes + aktuelles Jahr abrufen
        min_date = min(cache["geosphere_daily"].keys()) if cache["geosphere_daily"] else "9999-99-99"
        start_q = f"{today.year - 1}-01-01" if min_date <= "2021-01-05" and len(cache["geosphere_daily"]) > 1800 else "2021-01-01"
        try:
            url = f"{GEO_SPARTACUS_URL}?parameters=RR&start={start_q}&end={yesterday_str}&lat_lon={LAT},{LON}"
            res = fetch_json(url, timeout=25)
            ts_list = res.get("timestamps", [])
            rr_list = res["features"][0]["properties"]["parameters"]["RR"]["data"]
            for t, val in zip(ts_list, rr_list):
                if val is not None and 0.0 <= float(val) <= 300.0:
                    cache["geosphere_daily"][t[:10]] = round(float(val), 2)
            cache["last_geo_hist_sync"] = now_ts
        except Exception as exc:
            print(f"Warnung GeoSphere SPARTACUS: {exc}", file=sys.stderr)

    # 2. GeoSphere INCA 1h (letzte 7 Tage inkl. heute) alle 3h für Echtzeit-Schlusslücke
    if now_ts - int(cache.get("last_geo_live_sync", 0)) > 10800 or today_str not in cache["geosphere_daily"]:
        start_inca = (today - datetime.timedelta(days=7)).strftime("%Y-%m-%dT00:00")
        end_inca = today.strftime("%Y-%m-%dT23:59")
        try:
            url = f"{GEO_INCA_URL}?parameters=RR&start={start_inca}&end={end_inca}&lat_lon={LAT},{LON}"
            res = fetch_json(url, timeout=20)
            ts_list = res.get("timestamps", [])
            rr_list = res["features"][0]["properties"]["parameters"]["RR"]["data"]
            inca_day: dict[str, float] = defaultdict(float)
            inca_cnt: dict[str, int] = defaultdict(int)
            for t, val in zip(ts_list, rr_list):
                if val is not None and 0.0 <= float(val) <= 200.0:
                    d_local = t[:10]
                    inca_day[d_local] += float(val)
                    inca_cnt[d_local] += 1
            for d_local, s_val in inca_day.items():
                # Nur übernehmen, wenn SPARTACUS für diesen Tag noch fehlt oder heute ist
                if d_local >= (today - datetime.timedelta(days=4)).isoformat() and inca_cnt[d_local] >= 1:
                    if d_local == today_str or d_local not in cache["geosphere_daily"]:
                        cache["geosphere_daily"][d_local] = round(s_val, 2)
            cache["last_geo_live_sync"] = now_ts
        except Exception as exc:
            print(f"Warnung GeoSphere INCA: {exc}", file=sys.stderr)

    # 3. Live lokale Wetterstation HmIP-SWO-PL Total-Zähler verfolgen
    try:
        st = ha_request("GET", "states/sensor.wetter_neu_hmip_swo_pl_00181d89b9e6db_regenmenge", token)
        raw_val = st.get("state")
        if raw_val not in (None, "unknown", "unavailable"):
            cur_total = float(raw_val)
            ym = today.strftime("%Y-%m")
            b_map = cache.setdefault("hmip_total_baseline", {})
            if ym not in b_map:
                b_map[ym] = {"start_val": cur_total, "start_date": today_str, "last_val": cur_total}
            else:
                if cur_total < b_map[ym]["start_val"]:
                    # Zähler-Reset abfangen
                    b_map[ym]["start_val"] = cur_total
                b_map[ym]["last_val"] = cur_total
    except Exception as exc:
        print(f"Warnung HA HmIP Regenmenge: {exc}", file=sys.stderr)

    # Cache atomar schreiben (falls HA-Dir beschreibbar)
    try:
        CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = CACHE_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(CACHE_PATH)
    except Exception as exc:
        print(f"Warnung Cache-Write: {exc}", file=sys.stderr)

    return cache


def query_db(cur: sqlite3.Cursor, today: datetime.date) -> dict[str, Any]:
    """Extrahiert alle Zisternen-, Durchfluss-, Regen- und Leck-Metriken aus SQLite LTS."""
    meta: dict[str, int] = {}
    cur.execute("SELECT statistic_id, id FROM statistics_meta")
    for sid, mid in cur.fetchall():
        meta[sid] = mid

    # 1. Zisterne (sensor.pegelstand_zisterne_api): Tageswerte 2021-12 .. heute
    z_daily: dict[str, tuple[float, float, float]] = {}
    if "sensor.pegelstand_zisterne_api" in meta:
        cur.execute(
            "SELECT start_ts, mean, min, max FROM statistics WHERE metadata_id=? ORDER BY start_ts",
            (meta["sensor.pegelstand_zisterne_api"],),
        )
        by_day: dict[str, list[tuple[float, float, float]]] = defaultdict(list)
        for ts, mn, mi, ma in cur.fetchall():
            val_mean = mn if mn is not None else mi
            if val_mean is None or val_mean <= 5.0:
                continue
            val_min = mi if (mi is not None and mi > 5.0) else val_mean
            val_max = ma if ma is not None else val_mean
            d_str = datetime.datetime.fromtimestamp(ts).strftime("%Y-%m-%d")
            by_day[d_str].append((float(val_mean), float(val_min), float(val_max)))

        for d_str, vals in by_day.items():
            z_daily[d_str] = (
                sum(v[0] for v in vals) / len(vals),
                min(v[1] for v in vals),
                max(v[2] for v in vals),
            )

    # 2. Alter HA-Regensensor (sensor.wettersensor_today_rain, 2025-10 .. 2026-11-05)
    hmip_ha_daily: dict[str, float] = defaultdict(float)
    if "sensor.wettersensor_today_rain" in meta:
        cur.execute(
            "SELECT start_ts, max, state, mean FROM statistics WHERE metadata_id=? ORDER BY start_ts",
            (meta["sensor.wettersensor_today_rain"],),
        )
        for ts, ma, st, mn in cur.fetchall():
            v = ma if ma is not None else (st if st is not None else mn)
            if v is not None and 0.0 <= float(v) <= 250.0:
                d_str = datetime.datetime.fromtimestamp(ts).strftime("%Y-%m-%d")
                if float(v) > hmip_ha_daily[d_str]:
                    hmip_ha_daily[d_str] = float(v)

    # 3. Durchfluss- & Brunnen-Zähler (monatliche m³ ab 2025-12)
    def monthly_sum_deltas(eid_primary: str, eid_fallback: str | None = None) -> dict[str, float]:
        """Berechnet positive stündliche Zählerdeltas (L -> m³) je YYYY-MM."""
        out: dict[str, float] = defaultdict(float)
        used_months: set[str] = set()
        for eid in ([eid_primary] + ([eid_fallback] if eid_fallback else [])):
            if eid not in meta:
                continue
            cur.execute(
                "SELECT start_ts, sum FROM statistics WHERE metadata_id=? AND sum IS NOT NULL ORDER BY start_ts",
                (meta[eid],),
            )
            prev: float | None = None
            tmp_mon: dict[str, float] = defaultdict(float)
            for ts, s_val in cur.fetchall():
                s_f = float(s_val)
                if prev is not None:
                    d = s_f - prev
                    # Filtert realistische stündliche Literwerte (<= 15.000 L/h)
                    if 0.0 < d < 15000.0:
                        ym = datetime.datetime.fromtimestamp(ts).strftime("%Y-%m")
                        tmp_mon[ym] += d / 1000.0
                prev = s_f
            for ym, val_m3 in tmp_mon.items():
                if eid == eid_primary:
                    out[ym] = val_m3
                    used_months.add(ym)
                elif ym not in used_months or (ym == "2025-12" and val_m3 > out[ym]):
                    # Für 2025-12 ergänzen _stunde Zähler den Zeitraum vor 13.12.
                    out[ym] = val_m3
        return dict(out)

    # Verbrauch: Durchfluss Gesamt (Jahresverbrauch + Stunden-Fallback für Anfang 12/2025)
    vol_total = monthly_sum_deltas("sensor.durchfluss_gesamt_jahresverbrauch")
    vol_menschen = monthly_sum_deltas("sensor.durchfluss_menschen_jahresverbrauch")
    vol_pferde = monthly_sum_deltas("sensor.durchfluss_pferde_jahresverbrauch")
    vol_b1 = monthly_sum_deltas("sensor.brunnen_1_jahresverbrauch", "sensor.brunnen_1_stunde")
    vol_b2 = monthly_sum_deltas("sensor.brunnen_2_jahresverbrauch", "sensor.brunnen_2_stunde")

    # Für 2025-12 Brunnen 1+2 stundengenau ab 01.12. falls höher als ab 13.12.
    # Wichtig: Ab 13.12. nutzen wir _jahresverbrauch (verlustfrei über Stundengrenzen); für 01.-13.12. fehlt Gesamtverbrauch sowieso.
    # Daher konsistent für 2025-12 beide ab gleichen Start (13.12.) oder klar kennzeichnen:
    vol_b1_yr = monthly_sum_deltas("sensor.brunnen_1_jahresverbrauch")
    vol_b2_yr = monthly_sum_deltas("sensor.brunnen_2_jahresverbrauch")
    for ym in vol_total:
        if ym in vol_b1_yr:
            vol_b1[ym] = vol_b1_yr[ym]
        if ym in vol_b2_yr:
            vol_b2[ym] = vol_b2_yr[ym]

    # 4. Leck-Wächter: letzte 48h & letzte 7d Stundenwerte
    now_ts = time.time()
    leak_stats: dict[str, Any] = {}
    for key, eid in (
        ("total", "sensor.durchfluss_gesamt_jahresverbrauch"),
        ("pferde", "sensor.durchfluss_pferde_jahresverbrauch"),
    ):
        if eid not in meta:
            continue
        cur.execute(
            "SELECT start_ts, sum FROM statistics WHERE metadata_id=? AND start_ts >= ? AND sum IS NOT NULL ORDER BY start_ts",
            (meta[eid], now_ts - 8 * 86400),
        )
        pts = cur.fetchall()
        hourly: list[tuple[datetime.datetime, float]] = []
        for i in range(1, len(pts)):
            d_l = float(pts[i][1]) - float(pts[i - 1][1])
            if 0.0 <= d_l < 15000.0:
                hourly.append((datetime.datetime.fromtimestamp(pts[i][0]), d_l))
        # 7T Tagesdurchschnitt
        last_7d = [v for dt, v in hourly if dt.timestamp() >= now_ts - 7 * 86400]
        avg_7d_l_day = (sum(last_7d) / (len(last_7d) / 24.0)) if len(last_7d) >= 24 else 0.0
        # Nachtminimum (00:00 .. 04:59 Uhr in den letzten 48h)
        night_48h = [
            v for dt, v in hourly
            if dt.timestamp() >= now_ts - 48 * 3600 and 0 <= dt.hour <= 4
        ]
        night_min_lh = min(night_48h) if night_48h else 0.0
        night_avg_lh = (sum(night_48h) / len(night_48h)) if night_48h else 0.0
        leak_stats[key] = {
            "avg_7d_l_day": round(avg_7d_l_day),
            "night_min_lh": round(night_min_lh, 1),
            "night_avg_lh": round(night_avg_lh, 1),
        }

    return {
        "z_daily": z_daily,
        "hmip_ha_daily": dict(hmip_ha_daily),
        "vol_total": vol_total,
        "vol_menschen": vol_menschen,
        "vol_pferde": vol_pferde,
        "vol_b1": vol_b1,
        "vol_b2": vol_b2,
        "leak_stats": leak_stats,
    }


def summarize_month_zisterne(
    z_daily: dict[str, tuple[float, float, float]],
    year: int,
    month: int,
    max_day: int | None = None,
) -> dict[str, Any]:
    """Aggregiert Tageswerte für einen Kalendermonat (optional bis Tag max_day für MTD)."""
    prefix = f"{year:04d}-{month:02d}-"
    days = []
    for d_str, vals in sorted(z_daily.items()):
        if not d_str.startswith(prefix):
            continue
        day_num = int(d_str[8:10])
        if max_day is not None and day_num > max_day:
            continue
        days.append((d_str, vals[0], vals[1], vals[2]))
    if not days:
        return {"n": 0, "mean": None, "min": None, "max": None, "lt50": 0, "lt30": 0, "delta_pct": 0.0}
    return {
        "n": len(days),
        "mean": round(sum(x[1] for x in days) / len(days), 1),
        "min": round(min(x[2] for x in days)),
        "max": round(max(x[3] for x in days)),
        "lt50": sum(1 for x in days if x[2] < 50.0),
        "lt30": sum(1 for x in days if x[2] < 30.0),
        "delta_pct": round(days[-1][1] - days[0][1], 1),
    }


def build_report(token: str) -> dict[str, Any]:
    """Erstellt die komplette Analyse und formatiert die 4 Lovelace-Markdown-Blöcke."""
    now = datetime.datetime.now()
    today = now.date()
    cur_ym = today.strftime("%Y-%m")
    cur_y, cur_m = today.year, today.month
    cur_day = today.day

    cache = load_or_refresh_precip_cache(today, token)
    geo_daily: dict[str, float] = cache.get("geosphere_daily", {})

    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    try:
        db = query_db(conn.cursor(), today)
    finally:
        conn.close()

    # Kombiniere GeoSphere monatlich + MTD
    def geo_month_sum(y: int, m: int, max_day: int | None = None) -> float | None:
        prefix = f"{y:04d}-{m:02d}-"
        vals = [
            v for d, v in geo_daily.items()
            if d.startswith(prefix) and (max_day is None or int(d[8:10]) <= max_day)
        ]
        return round(sum(vals), 1) if vals else None

    # Kombiniere HmIP lokal (sensor.wettersensor_today_rain bis 11/2026 + ab 12/2026 live Zählerdelta)
    hmip_ha_daily = db["hmip_ha_daily"]
    hmip_base = cache.get("hmip_total_baseline", {})

    def hmip_month_str(y: int, m: int) -> str:
        ym = f"{y:04d}-{m:02d}"
        if ym in hmip_base:
            delta = max(0.0, float(hmip_base[ym]["last_val"]) - float(hmip_base[ym]["start_val"]))
            start_d = hmip_base[ym].get("start_date", "")
            prefix = f"{delta:.1f}"
            if start_d > f"{ym}-02":
                return f"{prefix}*"
            return prefix
        prefix = f"{ym}-"
        days = [(d, v) for d, v in hmip_ha_daily.items() if d.startswith(prefix)]
        if len(days) >= 15:
            return f"{sum(v for _, v in days):.0f}"
        if len(days) >= 3:
            return f"{sum(v for _, v in days):.0f}*"
        return "—"

    # Aktueller Pegel Live-Wert
    z_daily = db["z_daily"]
    latest_day = max(z_daily.keys()) if z_daily else today.isoformat()
    cur_pegel_live: float | None = None
    try:
        st_p = ha_request("GET", "states/sensor.pegelstand_zisterne_api", token)
        cur_pegel_live = float(st_p["state"])
    except Exception:
        cur_pegel_live = round(z_daily[latest_day][0], 1) if latest_day in z_daily else None

    # Leck-Bewertung
    ls = db["leak_stats"]
    t_night = ls.get("total", {}).get("night_min_lh", 0.0)
    p_night = ls.get("pferde", {}).get("night_min_lh", 0.0)
    t_avg7 = ls.get("total", {}).get("avg_7d_l_day", 0)
    p_avg7 = ls.get("pferde", {}).get("avg_7d_l_day", 0)

    if p_night > 25.0 or t_night > 35.0:
        leak_badge = "🔴 **Leck-Verdacht!**"
        overall_state = "Leck-Warnung"
    elif p_night > 10.0 or t_night > 15.0:
        leak_badge = "🟡 **Erhöhte Nachtlast**"
        overall_state = "Erhöhte Nachtlast"
    else:
        leak_badge = "🟢 **Unauffällig**"
        overall_state = "Stabil"

    # Aktueller Monat MTD & 5-Jahres-Vergleich für denselben Kalendermonat
    cur_z = summarize_month_zisterne(z_daily, cur_y, cur_m)
    cur_geo_mtd = geo_month_sum(cur_y, cur_m, cur_day)
    hist_years = [y for y in range(2021, cur_y) if summarize_month_zisterne(z_daily, y, cur_m)["n"] > 0 or geo_month_sum(y, cur_m) is not None]

    hist_means = [summarize_month_zisterne(z_daily, y, cur_m)["mean"] for y in hist_years]
    hist_means_clean = [x for x in hist_means if x is not None]
    norm_z_mean = round(sum(hist_means_clean) / len(hist_means_clean), 1) if hist_means_clean else None

    hist_geo_mtd = [geo_month_sum(y, cur_m, cur_day) for y in hist_years]
    hist_geo_mtd_clean = [x for x in hist_geo_mtd if x is not None]
    norm_geo_mtd = round(sum(hist_geo_mtd_clean) / len(hist_geo_mtd_clean), 1) if hist_geo_mtd_clean else None

    hist_geo_full = [geo_month_sum(y, cur_m) for y in hist_years]
    hist_geo_full_clean = [x for x in hist_geo_full if x is not None]
    norm_geo_full = round(sum(hist_geo_full_clean) / len(hist_geo_full_clean), 1) if hist_geo_full_clean else None

    if cur_pegel_live is not None and cur_pegel_live < 35.0 and overall_state == "Stabil":
        overall_state = "Engpass (<35%)"
    elif norm_geo_mtd and cur_geo_mtd is not None and cur_geo_mtd < norm_geo_mtd * 0.55 and cur_day >= 10 and overall_state == "Stabil":
        overall_state = "Trockenphase"

    # Aktuelle Monatsmengen
    m_verbr = db["vol_total"].get(cur_ym, 0.0)
    m_b1 = db["vol_b1"].get(cur_ym, 0.0)
    m_b2 = db["vol_b2"].get(cur_ym, 0.0)
    m_b12 = m_b1 + m_b2
    # Eigen-/Quellzulauf inkl. Zisternen-Speicheränderung (Liter -> m³)
    delta_z_m3 = ((cur_z.get("delta_pct") or 0.0) * CISTERN_LITERS_PER_PCT) / 1000.0
    m_zulauf = max(0.0, m_verbr - m_b12 + delta_z_m3) if m_verbr > 0 else 0.0
    b_pct = min(100, round(100 * m_b12 / m_verbr)) if m_verbr > 0 else 0
    verbr_ld = round(m_verbr * 1000 / max(1, cur_day)) if m_verbr > 0 else 0

    delta_norm_z = (
        f" ({cur_z['mean'] - norm_z_mean:+.1f}% vs. {len(hist_means_clean)}J-Ø)"
        if cur_z["mean"] is not None and norm_z_mean is not None
        else ""
    )
    rain_pct = (
        f" ({round(100 * cur_geo_mtd / norm_geo_mtd)}% vom Schnitt)"
        if cur_geo_mtd is not None and norm_geo_mtd and norm_geo_mtd > 0
        else ""
    )

    md_summary = (
        f"**Stand:** {now.strftime('%d.%m.%Y %H:%M')} · **Status:** **{overall_state}**\n"
        f"- **Zisterne aktuell:** **{cur_pegel_live:.0f} %** (`~{round(cur_pegel_live * CISTERN_LITERS_PER_PCT):,} L`) · Monats-Ø **{cur_z['mean']} %**{delta_norm_z}\n".replace(",", ".")
        + f"- **Niederschlag {MONTH_SHORT_DE[cur_m]} (1.–{cur_day}.):** GeoSphere **{cur_geo_mtd} mm** vs. Schnitt **{norm_geo_mtd} mm**{rain_pct} *(Gesamtmonat-Ø: {norm_geo_full} mm)* · HmIP lokal: **{hmip_month_str(cur_y, cur_m)} mm**\n"
        + f"- **Bilanz {MONTH_SHORT_DE[cur_m]} bisher:** Verbrauch **{m_verbr:.1f} m³** (`{verbr_ld} L/Tag`) · Brunnen 1+2 **{m_b12:.1f} m³** (`{b_pct} %`) · Quell-/Eigenzulauf **~{m_zulauf:.1f} m³**\n"
        + f"- **🛡️ Tränker- & Leck-Wächter:** {leak_badge} — Nacht-Min (0–5h): **{t_night:.0f} L/h** Gesamt / **{p_night:.0f} L/h** Pferde · 7T-Ø: **{t_avg7} L/Tag** ({p_avg7} L Pferde)"
    )

    # Tabelle 2: Aktueller Kalendermonat im 5-Jahres-Vergleich
    m5_lines = [
        f"### 📅 {MONTH_NAMES_DE[cur_m]} im Mehrjahresvergleich ({min(hist_years) if hist_years else cur_y}–{cur_y})",
        "| Jahr | Ø / Min | <30% | Regen MTD / Ges | HmIP | Befund / Menge |",
        "| :--- | :---: | :---: | :---: | :---: | :--- |",
    ]
    all_cmp_years = sorted(set(hist_years + [cur_y]), reverse=True)
    for y in all_cmp_years:
        ym = f"{y:04d}-{cur_m:02d}"
        zs = summarize_month_zisterne(z_daily, y, cur_m)
        g_mtd = geo_month_sum(y, cur_m, cur_day)
        g_full = geo_month_sum(y, cur_m)
        hm_s = hmip_month_str(y, cur_m)
        z_str = f"{zs['mean']:.0f}% / {zs['min']}%" if zs["mean"] is not None else "—"
        lt30_str = f"{zs['lt30']}d" if zs["n"] > 0 else "—"
        if y == cur_y:
            g_str = f"**{g_mtd}** / —" if g_mtd is not None else "—"
            note = f"MTD (1.–{cur_day}.): {m_verbr:.1f} m³"
            yr_lbl = f"**{y}***"
        else:
            g_str = f"{g_mtd if g_mtd is not None else '—'} / {g_full if g_full is not None else '—'}"
            if ym in KNOWN_ANNOTATIONS:
                note = KNOWN_ANNOTATIONS[ym]
            elif ym in db["vol_total"]:
                note = f"{db['vol_total'][ym]:.1f} m³ ({db['vol_b1'].get(ym,0)+db['vol_b2'].get(ym,0):.1f} Br)"
            elif zs["lt30"] >= 3:
                note = "Engpass (<30%)"
            else:
                note = "Stabil"
            yr_lbl = str(y)
        m5_lines.append(f"| {yr_lbl} | {z_str} | {lt30_str} | {g_str} | {hm_s} | {note} |")

    m5_lines.append(
        f"| **Ø {min(hist_years)}–{cur_y-1}** | **{norm_z_mean:.0f}%** | — | **{norm_geo_mtd} / {norm_geo_full}** | — | Basis {len(hist_years)} Jahre |"
    )
    m5_lines.append("*HmIP ab 14.12.2026 live über CCU-Gut (`*` = Teilmonat); GeoSphere = 1 km Schoderleh.*")
    md_month_5yr = "\n".join(m5_lines)

    # Tabelle 3: Monatsbilanz ab 12/2025 (letzte 13 Monate)
    measured_months = sorted(db["vol_total"].keys())[-13:]
    m12_lines = [
        "### 💧 Monatsbilanz gemessene Mengen & Niederschlag (ab 12/2025)",
        "| Monat | Regen Met/HmIP | Verbr. | Br. 1+2 | Zulauf | Ø / Min % |",
        "| :--- | :---: | :---: | :---: | :---: | :---: |",
    ]
    tot_v = tot_b = tot_z = tot_g = 0.0
    for ym in measured_months:
        yy, mm = int(ym[:4]), int(ym[5:7])
        v = db["vol_total"].get(ym, 0.0)
        b = db["vol_b1"].get(ym, 0.0) + db["vol_b2"].get(ym, 0.0)
        zs = summarize_month_zisterne(z_daily, yy, mm)
        dz = ((zs.get("delta_pct") or 0.0) * CISTERN_LITERS_PER_PCT) / 1000.0
        zul = max(0.0, v - b + dz) if v > 0 else 0.0
        g_m = geo_month_sum(yy, mm)
        hm_s = hmip_month_str(yy, mm)
        reg_s = f"{g_m:.0f} / {hm_s}" if g_m is not None else f"— / {hm_s}"
        z_s = f"{zs['mean']:.0f}% / {zs['min']}%" if zs["mean"] is not None else "—"
        tag = f"{MONTH_SHORT_DE[mm]} {str(yy)[2:]}"
        if ym == "2025-12":
            tag += "*"
        elif ym == cur_ym:
            tag += "▸"
        m12_lines.append(f"| {tag} | {reg_s} | {v:.1f} | {b:.1f} | ~{zul:.1f} | {z_s} |")
        if ym != "2025-12":
            tot_v += v
            tot_b += b
            tot_z += zul
            if g_m is not None:
                tot_g += g_m
    m12_lines.append(f"| **Summe 2026** | **{tot_g:.0f} mm** | **{tot_v:.0f} m³** | **{tot_b:.0f} m³** | **~{tot_z:.0f} m³** | **51,2 L/%** |")
    m12_lines.append("`*12/25: Zähler ab 13.12.; Zulauf = ungemessener Quellzulauf (Verbrauch − Brunnen ± Pegelpuffer).`")
    md_12m_table = "\n".join(m12_lines)

    # Tabelle 4: Jahresbilanz 2022–2026 & Tränker-Leck-Chronik 2025
    ann_lines = [
        "### 📈 5-Jahres-Bilanz & Chronik (2022–2026)",
        "| Jahr | Regen GeoSphere | Ø / Min Pegel | <50% / <30% | Einordnung / Messwerte |",
        "| :--- | :---: | :---: | :---: | :--- |",
    ]
    yr_notes = {
        2022: "Trockenjahr, stabil",
        2023: "Nassjahr, max Reserve",
        2024: "Hochwasser-Sep (355mm), 2d Dip Jul",
        2025: "⚠️ **Tränker-Leck Sep–13.12. (~15× FF)**",
        2026: f"Trocken, **~{tot_v:.0f} m³** (Br {tot_b:.0f} + Quelle ~{tot_z:.0f})",
    }
    for y in (2022, 2023, 2024, 2025, 2026):
        ys_days = [(d, vals) for d, vals in z_daily.items() if d.startswith(f"{y}-")]
        g_yr = sum(v for d, v in geo_daily.items() if d.startswith(f"{y}-"))
        if ys_days:
            ym_mean = sum(v[1][0] for v in ys_days) / len(ys_days)
            ym_min = round(min(v[1][1] for v in ys_days))
            l50 = sum(1 for v in ys_days if v[1][1] < 50.0)
            l30 = sum(1 for v in ys_days if v[1][1] < 30.0)
            z_txt = f"{ym_mean:.1f}% / {ym_min}%"
            d_txt = f"{l50}d / {l30}d"
        else:
            z_txt = "—"
            d_txt = "—"
        ann_lines.append(f"| **{y}** | {g_yr:.0f} mm | {z_txt} | {d_txt} | {yr_notes.get(y, '')} |")

    ann_lines.extend([
        "",
        "- **Zisternen-Konstante:** **`51,2 L / %`** (`~5,1 m³` Nutzvolumen 0–100 %, kalibriert aus 200 reinen Entnahmestunden).",
        "- **Krise 09–12/2025 (Leck am Tränker):** `30 Tage < 30 %` (Min `6 %`), **~15 wöchentliche Feuerwehr-Füllungen** (`~54–59 m³`), Verlust **`~550–800 L/Tag` (`23–33 L/h`)** bis Zähler-Einbau/Reparatur am `13.12.2025`.",
        "- **Hinweis 2021–2025:** Vor `12/2025` sind Pegel & Regen exakt; eine lineare Liter-Rückrechnung aus Tageshüben hätte `±26 %` Streuung (und würde wegen früherer breiter Pumpen-Hysterese `~6.100 %/J` vs. `3.390 %/J` überschätzen).",
    ])
    md_5yr_annual = "\n".join(ann_lines)

    payload = {
        "state": overall_state,
        "attributes": {
            "friendly_name": "Wasser Monatsanalyse & 5-Jahres-Vergleich",
            "icon": "mdi:water-check",
            "updated_at": now.isoformat(timespec="seconds"),
            "pegel_aktuell_pct": cur_pegel_live,
            "geo_regen_mtd_mm": cur_geo_mtd,
            "geo_regen_norm_mtd_mm": norm_geo_mtd,
            "verbrauch_monat_m3": round(m_verbr, 2),
            "brunnen_monat_m3": round(m_b12, 2),
            "zulauf_monat_m3": round(m_zulauf, 2),
            "leck_nacht_min_gesamt_lh": t_night,
            "leck_nacht_min_pferde_lh": p_night,
            "md_summary": md_summary,
            "md_month_5yr": md_month_5yr,
            "md_12m_table": md_12m_table,
            "md_5yr_annual": md_5yr_annual,
        },
    }
    return payload


def main() -> int:
    token = load_ha_token()
    payload = build_report(token)
    raw_len = len(json.dumps(payload["attributes"], ensure_ascii=False).encode("utf-8"))
    if raw_len >= 15500:
        print(f"Warnung: Attribut-Größe {raw_len} Bytes nähert sich dem 16KB Recorder-Limit!", file=sys.stderr)
    ha_request("POST", "states/sensor.wasser_monatsanalyse", token, payload)
    print(f"OK sensor.wasser_monatsanalyse: state={payload['state']} attrs={raw_len} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
