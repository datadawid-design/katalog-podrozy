"""Gotowe oferty Rainbow (r.pl): hotele Elite, Premium i Światowe marki z wylotem z Gdańska.

Używa tych samych zapytań, które wysyła strona r.pl w przeglądarce. Ceny są za całą rodzinę
(2 dorosłych + dziecko), dla dat urodzenia z config/profile.json.
"""
from common import fetch_json

SEARCH = "https://r.pl/api/wyszukiwarka/v5.0/wyszukaj"
DETAILS = "https://r.pl/api/bloczki/v5.0/pobierz-bloczki"
SEGMENTS = ["hotel-elite", "hotel-premium", "swiatowe-marki"]
ADULTS_ONLY = "dla-doroslych"
MIN_NIGHTS = 5


def _search(attrs, births, page=1, limit=100):
    body = {
        "Sortowanie": "cena-asc", "CzyWeekendowka": False, "OfertySortowanie": None,
        "PowrotNaInneLotnisko": False, "Strona": page, "Limit": limit,
        "Atrybuty": attrs, "DatyUrodzenia": births, "LiczbaPokoi": 1, "CzyPotwierdzone": None,
    }
    return fetch_json(SEARCH, data=body)


def _details(items):
    out = []
    for i in range(0, len(items), 40):
        out.extend(fetch_json(DETAILS, data={"Parametry": items[i:i + 40]}) or [])
    return out


def _collect(airport, births, segment):
    attrs = {"AtrybutCharakterystyka": [segment], "Miasta": [airport], "TypTransportu": ["AIR", "dreamliner"]}
    first = _search(attrs, births)
    items = list(first.get("Wynik") or [])
    total = first.get("Count") or 0
    page = 2
    while len(items) < total and page <= 5:
        more = _search(attrs, births, page=page).get("Wynik") or []
        if not more:
            break
        items.extend(more)
        page += 1
    return items


def adults_only_hotels(airport, births):
    attrs = {"AtrybutCharakterystyka": [ADULTS_ONLY], "Miasta": [airport], "TypTransportu": ["AIR", "dreamliner"]}
    res = _search(attrs, births).get("Wynik") or []
    return {str(x.get("KluczGrupy", "")).split("_")[0] for x in res}


def normalize(b, segment, airport):
    info = b.get("BazoweInformacje") or {}
    price = (b.get("Cena") or {})
    rating = (b.get("Ocena") or {})
    nights = info.get("LiczbaNocy") or 0
    total = price.get("Cena")
    url = info.get("OfertaUrl") or ""
    return {
        "id": f"rpl-{info.get('HotelId')}-{info.get('ProduktId')}",
        "hotel_id": str(info.get("HotelId")),
        "source": "Rainbow",
        "segment": segment,
        "airport": airport,
        "hotel": (info.get("NazwaHoteluWWW") or info.get("OfertaNazwa") or "").strip(),
        "location": info.get("Lokalizacje") or "",
        "country": (info.get("Panstwa") or [""])[0],
        "stars": info.get("GwiazdkiHotelu"),
        "start": (b.get("TerminWyjazdu") or "")[:10],
        "nights": nights,
        "price_total": total,
        "price_before": price.get("CenaPrzedPromocja"),
        "price_omnibus": price.get("CenaOmnibus"),
        "price_per_night": round(total / nights) if total and nights else None,
        "seats_left": price.get("WolneMiejsca"),
        "board": [w.get("Nazwa") for w in (b.get("Wyzywienia") or [])],
        "rating": round(rating.get("Ocena"), 2) if rating.get("Ocena") else None,
        "rating_count": rating.get("IloscOcen") or 0,
        "tags": list(b.get("AtrybutyCharakterystyka") or []),
        "flags": [f.get("Nazwa") for f in (b.get("Fiszki") or []) if f.get("Nazwa")],
        "photo": (b.get("Zdjecia") or [None])[0],
        "url": ("https://r.pl" + url) if url.startswith("/") else url,
    }


def run(profile):
    births = profile["rainbow_birth_dates"]
    home = profile["home_airport"]
    result = {"home": [], "alt": [], "excluded_adults_only": 0}
    blocked = adults_only_hotels(home, births)
    seen = set()
    for seg in SEGMENTS:
        items = _collect(home, births, seg)
        for b in _details(items):
            o = normalize(b, seg, home)
            if o["nights"] < MIN_NIGHTS or not o["price_total"]:
                continue
            if o["hotel_id"] in blocked or ADULTS_ONLY in o["tags"]:
                result["excluded_adults_only"] += 1
                continue
            if o["id"] in seen:
                continue
            seen.add(o["id"])
            result["home"].append(o)
    # Inne lotniska: tylko do porównania tych samych hoteli.
    for alt in profile.get("alt_airports", []):
        for seg in SEGMENTS:
            items = _collect(alt, births, seg)
            for b in _details(items):
                o = normalize(b, seg, alt)
                if o["nights"] >= MIN_NIGHTS and o["price_total"]:
                    result["alt"].append(o)
    return result


def alt_bargains(home, alt, rule):
    """Zwraca oferty z innego lotniska, które są bardzo korzystne względem tego samego hotelu z GDN."""
    best_home = {}
    for o in home:
        k = o["hotel_id"]
        if k not in best_home or o["price_total"] < best_home[k]["price_total"]:
            best_home[k] = o
    out = {}
    for o in alt:
        h = best_home.get(o["hotel_id"])
        if not h or o["nights"] != h["nights"]:
            continue
        saving = h["price_total"] - o["price_total"]
        pct = 100 * saving / h["price_total"]
        if pct >= rule["min_saving_pct"] and saving >= rule["min_saving_pln"]:
            o = dict(o, saving_pln=round(saving), saving_pct=round(pct, 1), vs_home_price=h["price_total"],
                     vs_home_start=h["start"], vs_home_url=h["url"])
            k = o["hotel_id"]
            if k not in out or o["saving_pln"] > out[k]["saving_pln"]:
                out[k] = o
    return sorted(out.values(), key=lambda x: -x["saving_pln"])
