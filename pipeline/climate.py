"""Klimat miesiąc po miesiącu z archiwum Open-Meteo (ERA5), średnia z ostatnich 10 pełnych lat.

Normy klimatyczne zmieniają się powoli, więc liczymy je raz na 180 dni i trzymamy w cache.
"""
from collections import defaultdict
from datetime import date

from common import fetch_json

API = "https://archive-api.open-meteo.com/v1/archive"


def normals(lat, lon, years=8, today=None):
    today = today or date.today()
    end_y = today.year - 1
    start_y = end_y - years + 1
    url = (f"{API}?latitude={lat}&longitude={lon}&start_date={start_y}-01-01&end_date={end_y}-12-31"
           f"&daily=temperature_2m_max,temperature_2m_min,precipitation_sum,sunshine_duration&timezone=auto")
    d = fetch_json(url, timeout=90)
    return summarize(d["daily"], years)


def normals_many(dests, today=None, pause=3.0):
    """Liczy normy dla wielu kierunków z przerwami, żeby nie przekroczyć limitu darmowego API."""
    import time
    out = {}
    for d in dests:
        out[d["id"]] = normals(d["lat"], d["lon"], today=today)
        time.sleep(pause)
    return out


def summarize(daily, years):
    acc = defaultdict(lambda: {"tmax": [], "tmin": [], "rain_days": 0, "sun": [], "n": 0})
    for i, t in enumerate(daily["time"]):
        m = int(t[5:7])
        a = acc[m]
        tx, tn = daily["temperature_2m_max"][i], daily["temperature_2m_min"][i]
        if tx is not None:
            a["tmax"].append(tx)
        if tn is not None:
            a["tmin"].append(tn)
        p = daily["precipitation_sum"][i]
        if p is not None and p >= 1.0:
            a["rain_days"] += 1
        s = (daily.get("sunshine_duration") or [None] * len(daily["time"]))[i]
        if s is not None:
            a["sun"].append(s / 3600)
        a["n"] += 1
    out = {}
    for m in range(1, 13):
        a = acc[m]
        if not a["tmax"]:
            continue
        out[str(m)] = {
            "tmax": round(sum(a["tmax"]) / len(a["tmax"]), 1),
            "tmin": round(sum(a["tmin"]) / len(a["tmin"]), 1) if a["tmin"] else None,
            "rain_days": round(a["rain_days"] / years, 1),
            "sun_h": round(sum(a["sun"]) / len(a["sun"]), 1) if a["sun"] else None,
        }
    return out


def comfort(tmax):
    """Ocena komfortu dla rodziny z 2-latkiem: 22–28°C idealnie, upał i chłód obniżają ocenę (0–1)."""
    if tmax is None:
        return None
    if 22 <= tmax <= 28:
        return 1.0
    if tmax < 22:
        return max(0.0, 1 - (22 - tmax) / 10)
    return max(0.0, 1 - (tmax - 28) / 6)
