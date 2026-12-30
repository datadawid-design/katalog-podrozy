"""Najtańsze loty w obie strony Ryanair z Gdańska, miesiąc po miesiącu (publiczne API wyszukiwarki taryf)."""
from datetime import date, timedelta

from common import fetch_json

ROUND = "https://services-api.ryanair.com/farfnd/v4/roundTripFares"
ROUTES = "https://www.ryanair.com/api/views/locate/searchWidget/routes/pl/airport/{iata}"


def month_starts(today, n=12):
    y, m = today.year, today.month
    out = []
    for _ in range(n):
        out.append(date(y, m, 1))
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return out


def month_end(d):
    nxt = date(d.year + (d.month == 12), 1 if d.month == 12 else d.month + 1, 1)
    return nxt - timedelta(days=1)


def child_age_years(birth_month, on):
    y, m = (int(x) for x in birth_month.split("-"))
    months = (on.year - y) * 12 + (on.month - m)
    return months / 12


def booking_link(origin, dest, out_d, in_d, birth_month):
    age = child_age_years(birth_month, date.fromisoformat(out_d))
    kids = "children=1&infants=0" if age >= 2 else "children=0&infants=1"
    return (f"https://www.ryanair.com/pl/pl/trip/flights/select?adults=2&teens=0&{kids}"
            f"&dateOut={out_d}&dateIn={in_d}&isReturn=true&originIata={origin}&destinationIata={dest}")


def routes(origin):
    data = fetch_json(ROUTES.format(iata=origin))
    return sorted({r["arrivalAirport"]["code"] for r in data})


def run(profile, today=None, months=12, dur=(5, 10), airports=None, pause=0.4):
    """airports: lista lotnisk z katalogu, dla których pytamy osobno (zbiorcze zapytanie zwraca tylko część tras)."""
    import time
    today = today or date.today()
    origin = profile["home_airport"]
    birth = profile["travellers"]["child_birth_month"]
    fares = {}
    errors = []
    for ms in month_starts(today, months):
        start = max(ms, today + timedelta(days=2))
        end = month_end(ms)
        if start > end:
            continue
        base = (f"{ROUND}?departureAirportIataCode={origin}&outboundDepartureDateFrom={start}"
               f"&outboundDepartureDateTo={end}&inboundDepartureDateFrom={start + timedelta(days=dur[0])}"
               f"&inboundDepartureDateTo={end + timedelta(days=dur[1])}&durationFrom={dur[0]}&durationTo={dur[1]}"
               f"&currency=PLN&market=pl-pl&adultPaxCount=1")
        found = []
        for a in [None] + list(airports or []):
            url = base + (f"&arrivalAirportIataCode={a}" if a else "")
            try:
                found.extend(fetch_json(url).get("fares") or [])
            except Exception as e:  # noqa: BLE001
                errors.append(f"{ms:%Y-%m} {a or 'wszystkie'}: {e}")
            time.sleep(pause)
        for f in found:
            ob, ib = f["outbound"], f["inbound"]
            dest = ob["arrivalAirport"]["iataCode"]
            adult = f["summary"]["price"]["value"]
            out_d, in_d = ob["departureDate"][:10], ib["departureDate"][:10]
            age = child_age_years(birth, date.fromisoformat(out_d))
            seats = 3 if age >= 2 else 2
            prev = fares.get(dest, {}).get(f"{ms:%Y-%m}")
            if prev and prev["adult_rt"] <= adult:
                continue
            fares.setdefault(dest, {})[f"{ms:%Y-%m}"] = {
                "adult_rt": round(adult, 2),
                "family_est": round(adult * seats),
                "seats_priced": seats,
                "child_infant": age < 2,
                "out": ob["departureDate"], "in": ib["departureDate"],
                "city": ob["arrivalAirport"].get("city", {}).get("name") or ob["arrivalAirport"].get("name"),
                "country": ob["arrivalAirport"].get("countryName"),
                "link": booking_link(origin, dest, out_d, in_d, birth),
            }
    return {"origin": origin, "fares": fares, "errors": errors, "duration_nights": list(dur)}
