"""Wspólne narzędzia: HTTP z ponowieniami, czas, zapis JSON. Tylko biblioteka standardowa."""
import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, "config")
DATA = os.path.join(ROOT, "docs", "data")
CACHE = os.path.join(ROOT, "cache")
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36 katalog-podrozy/1.0"


def now_iso():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _request(url, data=None, headers=None, timeout=40):
    h = {"User-Agent": UA, "Accept": "application/json, text/xml, */*", "Accept-Language": "pl-PL,pl;q=0.9,en;q=0.8"}
    if headers:
        h.update(headers)
    body = None
    if data is not None:
        body = json.dumps(data).encode("utf-8")
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def fetch(url, data=None, headers=None, retries=3, timeout=40, pause=1.5):
    """Pobiera URL z ponowieniami i rosnącą przerwą. Zwraca bajty albo rzuca ostatni błąd."""
    last = None
    for i in range(retries):
        try:
            return _request(url, data=data, headers=headers, timeout=timeout)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:  # noqa: PERF203
            last = e
            code = getattr(e, "code", None)
            if code in (400, 401, 403, 404):
                break
            wait = pause * (2 ** i)
            if code == 429:
                ra = getattr(e, "headers", None)
                ra = ra.get("Retry-After") if ra else None
                wait = max(wait * 4, float(ra) if ra and str(ra).isdigit() else 20)
            time.sleep(wait)
    raise last


def fetch_json(url, data=None, **kw):
    return json.loads(fetch(url, data=data, **kw).decode("utf-8"))


def load_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def save_json(path, obj, compact=False):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        if compact:
            json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
        else:
            json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def age_days(iso):
    if not iso:
        return 10**6
    try:
        t = datetime.fromisoformat(iso)
    except ValueError:
        return 10**6
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - t).total_seconds() / 86400
