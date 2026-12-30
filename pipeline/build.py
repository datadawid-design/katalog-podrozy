"""Cotygodniowe odświeżenie katalogu. Uruchamiane przez GitHub Actions, bez AI i bez Perplexity.

Każde źródło działa niezależnie: jeśli jedno zawiedzie, zostają jego poprzednie dane z datą,
a status trafia do pliku i na stronę.
"""
import math
import os
import sys
from datetime import date, datetime, timezone
from xml.sax.saxutils import escape

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import climate  # noqa: E402
import deals  # noqa: E402
import eurostat  # noqa: E402
import rainbow  # noqa: E402
import ryanair  # noqa: E402
from common import CACHE, CONFIG, DATA, ROOT, age_days, load_json, now_iso, save_json  # noqa: E402

HISTORY_WEEKS = 52


def source_step(status, name, fn, previous, max_age_days=None):
    """Uruchamia źródło; przy błędzie zwraca poprzednie dane i zapisuje status."""
    started = now_iso()
    try:
        if max_age_days is not None and previous and age_days(previous.get("_fetched")) < max_age_days:
            status[name] = {"ok": True, "cached": True, "fetched": previous.get("_fetched")}
            return previous
        data = fn()
        data["_fetched"] = started
        status[name] = {"ok": True, "cached": False, "fetched": started}
        return data
    except Exception as e:  # noqa: BLE001
        status[name] = {"ok": False, "error": f"{type(e).__name__}: {e}"[:300], "fetched": (previous or {}).get("_fetched"), "attempted": started}
        return previous or {}


def score_rainbow(offers, dest_ids_by_country, curated_names):
    if not offers:
        return []
    ppn = [o["price_per_night"] for o in offers if o.get("price_per_night")]
    lo, hi = (min(ppn), max(ppn)) if ppn else (0, 1)
    out = []
    for o in offers:
        rating = o.get("rating")
        r_norm = (rating / 6) if rating else 0.5
        if o.get("price_per_night") and hi > lo:
            p_norm = 1 - (math.log(o["price_per_night"]) - math.log(lo)) / (math.log(hi) - math.log(lo))
        else:
            p_norm = 0.5
        name = o["hotel"].lower()
        curated = any(c in name or name in c for c in curated_names)
        in_catalog = any(k.lower() in o["location"].lower() for k in dest_ids_by_country)
        s = 0.35 * r_norm + 0.25 * p_norm + 0.12 * ("hotel-elite" in o["tags"]) + 0.10 * ("rodzinny" in o["tags"]) \
            + 0.10 * in_catalog + 0.08 * curated
        notes = []
        if not rating:
            notes.append("brak ocen klientów")
        elif o.get("rating_count", 0) < 5:
            notes.append(f"tylko {o['rating_count']} ocen")
        if curated:
            notes.append("hotel z kuratorowanej listy")
        out.append(dict(o, score=round(100 * s), curated=curated, in_catalog=in_catalog, notes=notes))
    return sorted(out, key=lambda x: (-x["score"], x["price_total"]))


def best_per_hotel(offers, limit=60):
    best = {}
    for o in offers:
        k = o["hotel_id"]
        if k not in best or (o["score"], -o["price_total"]) > (best[k]["score"], -best[k]["price_total"]):
            best[k] = o
    others = {}
    for o in offers:
        others.setdefault(o["hotel_id"], []).append({"start": o["start"], "nights": o["nights"], "price_total": o["price_total"], "url": o["url"]})
    res = []
    for k, o in best.items():
        alts = sorted(others[k], key=lambda x: x["price_total"])[:6]
        res.append(dict(o, dates=alts))
    return sorted(res, key=lambda x: (-x["score"], x["price_total"]))[:limit]


def update_history(hist, today, rb_offers, fares):
    hist = hist or {"weeks": [], "rainbow": {}, "ryanair": {}}
    d = today.isoformat()
    if d not in hist["weeks"]:
        hist["weeks"].append(d)
    hist["weeks"] = hist["weeks"][-HISTORY_WEEKS:]
    for o in rb_offers:
        series = hist["rainbow"].setdefault(o["hotel_id"], [])
        series[:] = [p for p in series if p[0] != d] + [[d, o["price_total"]]]
        series[:] = series[-HISTORY_WEEKS:]
    for dest, months in (fares or {}).items():
        for m, f in months.items():
            series = hist["ryanair"].setdefault(dest, {}).setdefault(m, [])
            series[:] = [p for p in series if p[0] != d] + [[d, f["adult_rt"]]]
            series[:] = series[-HISTORY_WEEKS:]
    # Sprzątanie miesięcy, które już minęły.
    cur = today.strftime("%Y-%m")
    for dest in list(hist["ryanair"]):
        for m in list(hist["ryanair"][dest]):
            if m < cur:
                del hist["ryanair"][dest][m]
    return hist


def trend(series):
    """Zwraca (zmiana % do poprzedniego tygodnia, czy to minimum z historii, liczba tygodni w historii)."""
    if not series:
        return None
    vals = [p[1] for p in series]
    last = vals[-1]
    prev = vals[-2] if len(vals) > 1 else None
    chg = round(100 * (last - prev) / prev, 1) if prev else None
    return {"change_pct": chg, "is_min": last <= min(vals), "weeks": len(vals), "min": min(vals), "max": max(vals)}


def write_feed(path, items, site_url):
    rows = []
    for it in items[:40]:
        rows.append(
            f"<item><title>{escape(it['title'])}</title><link>{escape(it['link'])}</link>"
            f"<guid isPermaLink=\"false\">{escape(it['guid'])}</guid><pubDate>{it['pub']}</pubDate>"
            f"<description>{escape(it['desc'])}</description></item>")
    xml = ("<?xml version=\"1.0\" encoding=\"UTF-8\"?><rss version=\"2.0\"><channel>"
           "<title>Katalog podróży: zmiany tygodnia</title>"
           f"<link>{escape(site_url)}</link><description>Spadki cen i nowe okazje z wylotem z Gdańska</description>"
           + "".join(rows) + "</channel></rss>")
    with open(path, "w", encoding="utf-8") as f:
        f.write(xml)


def main(today=None, offline=False):
    today = today or date.today()
    profile = load_json(os.path.join(CONFIG, "profile.json"))
    cur = load_json(os.path.join(CONFIG, "destinations.json"))
    dests = cur["destinations"]
    prev = load_json(os.path.join(DATA, "catalog.json"), {}) or {}
    raw_path = os.path.join(ROOT, "cache", "raw.json")
    prev_raw = load_json(raw_path, {}) or {}
    status = {}

    if offline:
        raw = prev_raw
    else:
        raw = {}
        raw["rainbow"] = source_step(status, "Rainbow", lambda: rainbow.run(profile), prev_raw.get("rainbow"))
        raw["ryanair"] = source_step(status, "Ryanair", lambda: ryanair.run(profile, today=today, airports=sorted({f["to"] for d in dests for f in d.get("flights", []) if f.get("from") == profile["home_airport"] and "Ryanair" in f.get("airline", "")})), prev_raw.get("ryanair"))
        raw["deals"] = source_step(status, "Okazje RSS", lambda: deals.run(dests, (prev_raw.get("deals") or {}).get("items")), prev_raw.get("deals"))
        raw["climate"] = source_step(
            status, "Open-Meteo",
            lambda: {"by_dest": climate.normals_many(dests, today=today)},
            prev_raw.get("climate"), max_age_days=180)
        raw["eurostat"] = source_step(
            status, "Eurostat",
            lambda: {"intensity": eurostat.intensity([d.get("nuts3") for d in dests]),
                     "seasonality": eurostat.seasonality([d.get("season_geo") for d in dests])},
            prev_raw.get("eurostat"), max_age_days=30)
        # Jeśli klimat jest z cache, ale doszły nowe kierunki, dociągnij brakujące.
        cl = raw.get("climate") or {}
        missing = [d for d in dests if d["id"] not in (cl.get("by_dest") or {})]
        if missing:
            try:
                for d in missing:
                    cl.setdefault("by_dest", {})[d["id"]] = climate.normals(d["lat"], d["lon"], today=today)
                raw["climate"] = cl
            except Exception as e:  # noqa: BLE001
                status["Open-Meteo"] = {"ok": False, "error": str(e)[:200]}

    rb = raw.get("rainbow") or {}
    fares = (raw.get("ryanair") or {}).get("fares") or {}
    match_words = sorted({w for d in dests for w in d.get("rainbow_match", [])})
    curated_names = [h["name"].lower().split(" (")[0] for d in dests for h in d["hotels"]]
    scored = score_rainbow(rb.get("home") or [], match_words, curated_names)
    top = best_per_hotel(scored)
    bargains = rainbow.alt_bargains(rb.get("home") or [], rb.get("alt") or [], profile["alt_rule"])

    hist = update_history(load_json(os.path.join(DATA, "history.json")), today, top, fares)
    for o in top:
        o["trend"] = trend(hist["rainbow"].get(o["hotel_id"]))

    eu = raw.get("eurostat") or {}
    inten = eu.get("intensity") or {}
    seas = eu.get("seasonality") or {}
    clim = (raw.get("climate") or {}).get("by_dest") or {}
    out_dests = []
    for d in dests:
        airports = sorted({f["to"] for f in d.get("flights", []) if f.get("from") == profile["home_airport"]})
        months = {}
        for a in airports:
            for m, f in (fares.get(a) or {}).items():
                if m not in months or f["family_est"] < months[m]["family_est"]:
                    months[m] = dict(f, airport=a, trend=trend((hist["ryanair"].get(a) or {}).get(m)))
        rb_match = [o for o in top if any(k.lower() in o["location"].lower() for k in d.get("rainbow_match", []))]
        out_dests.append(dict(
            d,
            climate=clim.get(d["id"]),
            crowd=inten.get(d.get("nuts3")) if d.get("nuts3") else None,
            season=seas.get(d.get("season_geo")) if d.get("season_geo") else None,
            fares=dict(sorted(months.items())),
            rainbow=[{"hotel": o["hotel"], "price_total": o["price_total"], "nights": o["nights"], "start": o["start"], "url": o["url"], "score": o["score"]} for o in rb_match[:4]],
            image=f"img/{d['id']}.webp",
        ))

    # Kanał zmian tygodnia (RSS dla czytnika, poza Perplexity).
    feed = []
    pub = datetime.now(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S +0000")
    for o in top:
        t = o.get("trend") or {}
        if t.get("change_pct") is not None and t["change_pct"] <= -8:
            feed.append({"title": f"Spadek {t['change_pct']}%: {o['hotel']} ({o['location']})", "link": o["url"],
                         "guid": f"rb-{o['hotel_id']}-{today}", "pub": pub,
                         "desc": f"{o['price_total']} zł za rodzinę, {o['nights']} nocy od {o['start']}, wylot z Gdańska."})
    for it in ((raw.get("deals") or {}).get("items") or [])[:15]:
        if "gdansk" in it.get("tags", []) or "biznes" in it.get("tags", []):
            feed.append({"title": f"[{it['source']}] {it['title']}", "link": it["link"], "guid": it["link"], "pub": pub, "desc": it.get("summary", "")})
    site_url = os.environ.get("SITE_URL", "https://datadawid-design.github.io/katalog-podrozy/")
    write_feed(os.path.join(ROOT, "docs", "feed.xml"), feed, site_url)

    catalog = {
        "generated": now_iso(),
        "next_refresh": "co tydzień w poniedziałek ok. 5:00 (zimą) lub 6:00 (latem)",
        "status": status or prev.get("status", {}),
        "profile": {k: profile[k] for k in ("home_airport", "alt_airports", "alt_rule", "preferences")},
        "child_birth_month": profile["travellers"]["child_birth_month"],
        "destinations": out_dests,
        "rainbow": {"offers": top, "alt_bargains": bargains[:12], "excluded_adults_only": rb.get("excluded_adults_only", 0),
                    "total_scanned": len(rb.get("home") or [])},
        "deals": ((raw.get("deals") or {}).get("items") or [])[:60],
        "ig_signals": cur.get("ig_signals", []),
        "excluded": cur.get("excluded", []),
        "business": cur.get("business", {}),
        "checked_curated": cur.get("checked"),
    }
    save_json(raw_path, raw, compact=True)
    save_json(os.path.join(DATA, "history.json"), hist, compact=True)
    save_json(os.path.join(DATA, "catalog.json"), catalog, compact=True)
    os.makedirs(CACHE, exist_ok=True)
    print(f"OK: {len(out_dests)} kierunków, {len(top)} hoteli Rainbow, {sum(len(v) for v in fares.values())} cen Ryanair, "
          f"{len(catalog['deals'])} okazji. Status: " + ", ".join(f"{k}={'ok' if v.get('ok') else 'BŁĄD'}" for k, v in status.items()))
    return catalog


if __name__ == "__main__":
    main(offline="--offline" in sys.argv)
