"""Testy pipeline'u (tylko biblioteka standardowa): python -m unittest discover -s tests"""
import json
import os
import sys
import unittest
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))

import build  # noqa: E402
import climate  # noqa: E402
import deals  # noqa: E402
import rainbow  # noqa: E402
import ryanair  # noqa: E402

RSS = b"""<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel>
<item><title>Bilety z Gda&#324;ska na Kret&#281; za 199 PLN</title><link>https://example.org/a</link>
<description>&lt;p&gt;Loty do Chanii&lt;/p&gt;</description><pubDate>Tue, 29 Dec 2026 10:00:00 +0100</pubDate><category>Grecja</category></item>
<item><title>Klasa biznes do Dubaju od 3999 PLN</title><link>https://example.org/b</link>
<description>Butikowy hotel 5*</description><pubDate>bad date</pubDate></item>
</channel></rss>"""


def offer(hid, price, nights=7, rating=5.5, count=20, tags=("hotel-elite",), loc="Grecja: Kreta - Chania", hotel="Hotel A"):
    return {"hotel_id": hid, "price_total": price, "nights": nights, "price_per_night": price / nights, "rating": rating,
            "rating_count": count, "tags": list(tags), "location": loc, "hotel": hotel, "start": "2027-05-01", "url": "u" + hid}


class Deals(unittest.TestCase):
    def test_parse_and_tag(self):
        items = deals.parse(RSS, "Test")
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]["summary"], "Loty do Chanii")
        self.assertIsNotNone(items[0]["published"])
        self.assertIsNone(items[1]["published"])
        words = deals.build_dest_words([{"id": "chania"}, {"id": "oman"}])
        tags, hits = deals.tag(items[0], words)
        self.assertIn("gdansk", tags)
        self.assertEqual(hits, ["chania"])
        tags, hits = deals.tag(items[1], words)
        self.assertIn("biznes", tags)
        self.assertIn("luksus", tags)
        self.assertEqual(hits, ["oman"])


class Ryanair(unittest.TestCase):
    def test_child_age_and_link(self):
        self.assertLess(ryanair.child_age_years("2025-08", date(2027, 7, 31)), 2)
        self.assertGreaterEqual(ryanair.child_age_years("2025-08", date(2027, 8, 1)), 2)
        self.assertIn("infants=1", ryanair.booking_link("GDN", "PFO", "2027-04-01", "2027-04-08", "2025-08"))
        self.assertIn("children=1", ryanair.booking_link("GDN", "PFO", "2027-09-01", "2027-09-08", "2025-08"))

    def test_month_end(self):
        self.assertEqual(ryanair.month_end(date(2027, 2, 1)), date(2027, 2, 28))
        self.assertEqual(ryanair.month_end(date(2026, 12, 5)), date(2026, 12, 31))


class Rainbow(unittest.TestCase):
    def test_normalize(self):
        b = {"BazoweInformacje": {"HotelId": 7, "ProduktId": "x", "LiczbaNocy": 7, "OfertaUrl": "/oferta", "NazwaHoteluWWW": " H ",
                                  "Panstwa": ["Grecja"]}, "Cena": {"Cena": 7000}, "Ocena": {"Ocena": 5.456, "IloscOcen": 3},
             "TerminWyjazdu": "2027-05-01T00:00:00"}
        o = rainbow.normalize(b, "hotel-elite", "GDN")
        self.assertEqual(o["price_per_night"], 1000)
        self.assertEqual(o["url"], "https://r.pl/oferta")
        self.assertEqual(o["hotel"], "H")
        self.assertEqual(o["start"], "2027-05-01")
        self.assertEqual(o["rating"], 5.46)

    def test_alt_bargains_rule(self):
        home = [offer("1", 10000), offer("2", 10000)]
        alt = [offer("1", 7000), offer("2", 9000), offer("1", 6000, nights=10)]
        res = rainbow.alt_bargains(home, alt, {"min_saving_pct": 25, "min_saving_pln": 1500})
        self.assertEqual([r["hotel_id"] for r in res], ["1"])
        self.assertEqual(res[0]["saving_pln"], 3000)


class Build(unittest.TestCase):
    def test_score_and_best(self):
        offs = build.score_rainbow([offer("1", 7000), offer("1", 9000), offer("2", 20000, rating=None, count=0, tags=())],
                                   ["Kreta"], ["hotel a"])
        self.assertTrue(all(0 <= o["score"] <= 100 for o in offs))
        self.assertIn("brak ocen klientów", offs[-1]["notes"])
        best = build.best_per_hotel(offs)
        self.assertEqual(len(best), 2)
        self.assertEqual(best[0]["price_total"], 7000)
        self.assertEqual(len(best[0]["dates"]), 2)

    def test_history_and_trend(self):
        h = None
        for wk, p in [(date(2026, 12, 23), 1000), (date(2026, 12, 30), 900), (date(2026, 12, 30), 800)]:
            h = build.update_history(h, wk, [offer("1", p)], {"pafos": {"2026-11": {"adult_rt": 1}, "2027-04": {"adult_rt": p}}})
        self.assertEqual(h["weeks"], ["2026-12-23", "2026-12-30"])
        self.assertEqual(h["rainbow"]["1"], [["2026-12-23", 1000], ["2026-12-30", 800]])
        self.assertNotIn("2026-11", h["ryanair"]["pafos"])
        t = build.trend(h["rainbow"]["1"])
        self.assertEqual(t["change_pct"], -20.0)
        self.assertTrue(t["is_min"])
        self.assertIsNone(build.trend([]))


class Climate(unittest.TestCase):
    def test_comfort(self):
        self.assertEqual(climate.comfort(25), 1.0)
        self.assertAlmostEqual(climate.comfort(17), 0.5)
        self.assertEqual(climate.comfort(40), 0.0)
        self.assertIsNone(climate.comfort(None))

    def test_summarize(self):
        daily = {"time": ["2020-01-01", "2020-01-02", "2021-01-01"], "temperature_2m_max": [10, 12, None],
                 "temperature_2m_min": [5, 7, 3], "precipitation_sum": [0, 2.0, 1.0], "sunshine_duration": [3600, 7200, None]}
        s = climate.summarize(daily, 2)
        self.assertEqual(s["1"]["tmax"], 11.0)
        self.assertEqual(s["1"]["rain_days"], 1.0)
        self.assertEqual(s["1"]["sun_h"], 1.5)


class Config(unittest.TestCase):
    """Każdy fakt w kuratorowanych danych ma źródło (URL) albo jawny brak (null)."""

    @classmethod
    def setUpClass(cls):
        with open(os.path.join(ROOT, "config", "destinations.json"), encoding="utf-8") as f:
            cls.cfg = json.load(f)

    def test_ids_unique_and_images(self):
        ids = [d["id"] for d in self.cfg["destinations"]]
        self.assertEqual(len(ids), len(set(ids)))
        for i in ids:
            self.assertTrue(os.path.exists(os.path.join(ROOT, "docs", "img", f"{i}.webp")), i)

    def test_facts_have_sources(self):
        def walk(node, path):
            if isinstance(node, dict):
                if "t" in node and "src" in node:
                    src = node["src"]
                    self.assertTrue(src is None or str(src).startswith("https://"), f"{path}: {src}")
                for k, v in node.items():
                    walk(v, f"{path}.{k}")
            elif isinstance(node, list):
                for i, v in enumerate(node):
                    walk(v, f"{path}[{i}]")
        walk(self.cfg, "cfg")

    def test_hotels_fields(self):
        for d in self.cfg["destinations"]:
            self.assertTrue(d["hotels"], d["id"])
            self.assertTrue(-90 <= d["lat"] <= 90 and -180 <= d["lon"] <= 180)
            self.assertIn("pewnosc", d["ocena"])
            for h in d["hotels"]:
                for k in ("name", "url", "facts", "dogs", "separate_bedroom", "toddler_care"):
                    self.assertIn(k, h, f"{d['id']}/{h.get('name')}: {k}")
                self.assertTrue(h["url"].startswith("https://"))
                for f in h["facts"]:
                    self.assertTrue(f.get("src"), f"{h['name']}: fakt bez źródła")

    def test_no_personal_data(self):
        files = [os.path.join(ROOT, "config", n) for n in ("profile.json", "destinations.json")]
        files += [os.path.join(ROOT, "docs", n) for n in ("index.html", "app.js", "feed.xml", "data/catalog.json")]
        for fp in files:
            if os.path.exists(fp):
                with open(fp, encoding="utf-8") as f:
                    self.assertNotRegex(f.read(), r"@gmail|\bIga\b|Dawid|05\.08\.2025|2025-08-05", fp)


class Catalog(unittest.TestCase):
    """Walidacja wygenerowanego pliku, który czyta strona."""

    def test_catalog(self):
        p = os.path.join(ROOT, "docs", "data", "catalog.json")
        if not os.path.exists(p):
            self.skipTest("brak catalog.json")
        with open(p, encoding="utf-8") as f:
            c = json.load(f)
        for k in ("generated", "status", "destinations", "rainbow", "deals"):
            self.assertIn(k, c)
        self.assertNotIn("_raw", c)
        self.assertGreaterEqual(len(c["destinations"]), 10)
        for o in c["rainbow"]["offers"] if isinstance(c["rainbow"], dict) else c["rainbow"]:
            self.assertTrue(o["url"].startswith("https://r.pl"))
            self.assertGreater(o["price_total"], 0)
        self.assertLess(os.path.getsize(p), 1_500_000)


if __name__ == "__main__":
    unittest.main()
