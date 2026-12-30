"""Twarde dane o tłumach z Eurostatu.

1. Natężenie turystyki: noclegi turystów w roku / liczba mieszkańców regionu (NUTS 3).
2. Sezonowość: udział danego miesiąca w rocznych noclegach w kraju (tour_occ_nim).
Dla krajów spoza UE (Maroko, Oman, Seszele) danych nie ma i tak to pokazujemy.
"""
from common import fetch_json

BASE = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/"


def _latest_by_geo(d):
    geo = d["dimension"]["geo"]["category"]["index"]
    times = sorted(d["dimension"]["time"]["category"]["index"].items(), key=lambda kv: kv[1])
    n = len(times)
    vals = d.get("value") or {}
    out = {}
    for g, gi in geo.items():
        for t, ti in reversed(times):
            v = vals.get(str(gi * n + ti))
            if v is not None:
                out[g] = {"value": v, "year": t}
                break
    return out


def intensity(nuts3_codes):
    codes = [c for c in nuts3_codes if c]
    if not codes:
        return {}
    q = "&".join(f"geo={c}" for c in codes)
    nights = fetch_json(f"{BASE}tour_occ_nin2?{q}&unit=NR&nace_r2=I551-I553&c_resid=TOTAL&sinceTimePeriod=2021", timeout=90)
    pop = fetch_json(f"{BASE}demo_r_pjangrp3?{q}&sex=T&age=TOTAL&unit=NR&sinceTimePeriod=2021", timeout=90)
    n, p = _latest_by_geo(nights), _latest_by_geo(pop)
    labels = nights["dimension"]["geo"]["category"].get("label", {})
    out = {}
    for c in codes:
        if c in n and c in p and p[c]["value"]:
            out[c] = {
                "label": labels.get(c, c),
                "nights": n[c]["value"], "nights_year": n[c]["year"],
                "population": p[c]["value"], "population_year": p[c]["year"],
                "per_resident": round(n[c]["value"] / p[c]["value"], 1),
            }
    return out


def seasonality(countries):
    out = {}
    for cc in sorted({c for c in countries if c}):
        d = fetch_json(f"{BASE}tour_occ_nim?geo={cc}&unit=NR&nace_r2=I551-I553&c_resid=TOTAL&sinceTimePeriod=2023-01", timeout=90)
        times = d["dimension"]["time"]["category"]["index"]
        vals = d.get("value") or {}
        by_year = {}
        for t, i in times.items():
            v = vals.get(str(i))
            if v is None:
                continue
            y, m = t.split("-")
            by_year.setdefault(y, {})[int(m)] = v
        full = [y for y, ms in by_year.items() if len(ms) == 12]
        if not full:
            continue
        y = max(full)
        tot = sum(by_year[y].values())
        out[cc] = {"year": y, "share": {str(m): round(100 * v / tot, 1) for m, v in sorted(by_year[y].items())}}
    return out
