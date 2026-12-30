"""Okazje z kanałów RSS serwisów promocji lotniczych i wakacyjnych.

Filtrujemy wpisy: wylot z Gdańska, klasa biznes, kierunki z katalogu. Nic nie jest zgadywane:
wpis trafia do katalogu z oryginalnym tytułem i linkiem.
"""
import html
import re
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

from common import fetch

FEEDS = [
    {"name": "Fly4free", "url": "https://www.fly4free.pl/feed/"},
    {"name": "Wakacyjni Piraci", "url": "https://www.wakacyjnipiraci.pl/feed"},
]

GDN = re.compile(r"\bGda[nń]sk\w*|\bGDN\b|Trójmiast\w*|Rębiechow\w*", re.I)
BUSINESS = re.compile(r"\bbiznes\w*|\bbusiness\b|klas[aęy] biznes|premium economy|first class|pierwsz[aej] klas", re.I)
LUX = re.compile(r"5\*|pięciogwiazd\w*|luksus\w*|butik\w*|boutique|\bvill[ai]\b|willi?\b", re.I)


def strip(s):
    s = re.sub(r"<[^>]+>", " ", s or "")
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def parse(xml_bytes, source):
    root = ET.fromstring(xml_bytes)
    out = []
    for it in root.iter("item"):
        title = strip(it.findtext("title"))
        link = (it.findtext("link") or "").strip()
        desc = strip(it.findtext("description"))[:400]
        pub = it.findtext("pubDate")
        try:
            pub_iso = parsedate_to_datetime(pub).isoformat() if pub else None
        except (TypeError, ValueError):
            pub_iso = None
        cats = [strip(c.text) for c in it.findall("category") if c.text]
        out.append({"source": source, "title": title, "link": link, "summary": desc, "published": pub_iso, "categories": cats})
    return out


def tag(item, dest_words):
    text = " ".join([item["title"], item["summary"], " ".join(item["categories"])])
    tags = []
    if GDN.search(text):
        tags.append("gdansk")
    if BUSINESS.search(text):
        tags.append("biznes")
    if LUX.search(text):
        tags.append("luksus")
    hits = sorted({d for d, rx in dest_words.items() if rx.search(text)})
    if hits:
        tags.append("kierunek")
    return tags, hits


def build_dest_words(destinations):
    words = {
        "chania": r"Kret\w*|Chani\w*", "pafos": r"Cypr\w*|Paf\w*|Larnak\w*", "apulia": r"Apuli\w*|Bari\b|Brindisi",
        "sycylia": r"Sycyli\w*|Palerm\w*|Katani\w*", "toskania": r"Toskani\w*|Piz[aey]\b|Florencj\w*|Umbri\w*",
        "garda": r"Gard[aąy]\b|Weron\w*|Bergam\w*", "majorka": r"Majork\w*|Palm[aąy] de", "korfu": r"Korfu",
        "gozo": r"Malt[aąy]\b|Malcie|Gozo", "douro": r"Porto\b|Douro", "taghazout": r"Agadir\w*|Marok\w*",
        "teneryfa": r"Teneryf\w*|Kanar\w*", "bornholm": r"Bornholm\w*", "oman": r"Oman\w*|Szardż\w*|Dubaj\w*|Emirat\w*",
        "seszele": r"Seszel\w*",
    }
    ids = {d["id"] for d in destinations}
    return {k: re.compile(v, re.I) for k, v in words.items() if k in ids}


def run(destinations, previous=None, keep_days=70):
    from common import age_days
    dest_words = build_dest_words(destinations)
    items, errors = [], []
    for f in FEEDS:
        try:
            items.extend(parse(fetch(f["url"]), f["name"]))
        except Exception as e:  # noqa: BLE001
            errors.append(f"{f['name']}: {e}")
    merged = {i["link"]: i for i in (previous or []) if age_days(i.get("published")) <= keep_days}
    for i in items:
        tags, hits = tag(i, dest_words)
        relevant = ("gdansk" in tags) or ("biznes" in tags) or (hits and "luksus" in tags)
        if not relevant:
            continue
        i["tags"], i["destinations"] = tags, hits
        merged[i["link"]] = i
    out = sorted(merged.values(), key=lambda x: x.get("published") or "", reverse=True)
    return {"items": out[:120], "errors": errors, "scanned": len(items)}
