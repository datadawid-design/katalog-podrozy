# Katalog podróży z Gdańska

Statyczna strona z ofertami podróży dla rodziny 2+1 (dziecko urodzone 08.2025) z opcjonalnym psem (whippet). Strona: https://datadawid-design.github.io/katalog-podrozy/

## Jak to działa

- Co tydzień w poniedziałek o 04:00 UTC GitHub Actions uruchamia `pipeline/build.py` (Python, tylko biblioteka standardowa). Nie używa AI ani Perplexity, więc nie zużywa tokenów.
- Wynik trafia do `docs/data/catalog.json`, `docs/data/history.json` (52 tygodnie cen) i `docs/feed.xml` (RSS ze zmianami). GitHub Pages serwuje katalog `docs/`.
- Każde źródło działa osobno. Jeśli któreś zawiedzie, zostają poprzednie dane z datą, a strona pokazuje status źródła.
- Ręczne odświeżenie: zakładka Actions → „Cotygodniowe odświeżenie katalogu” → Run workflow.

## Źródła danych

| Źródło | Co daje | Automatycznie |
|---|---|---|
| Rainbow (r.pl, publiczne API wyszukiwarki) | gotowe oferty z wylotem z GDN, hotele Elite/Premium/Światowe marki, ceny dla 2+1 | tak |
| Ryanair (publiczne API taryf) | najtańsze loty w obie strony z GDN na 12 miesięcy, 5–10 nocy | tak |
| Fly4free, Wakacyjni Piraci (RSS) | okazje lotnicze, klasa biznes, luksus | tak |
| Open-Meteo (archiwum 8 lat) | średnia temperatura i dni z deszczem | tak (cache 180 dni) |
| Eurostat (tour_occ_nin2, demo_r_pjangrp3, tour_occ_nim) | natężenie turystyki i sezonowość | tak (cache 30 dni) |
| `config/destinations.json` | hotele butikowe, zasady dla dzieci i psów, atrakcje, źródła | ręcznie, sprawdzone 30.12.2026 |

Czego nie ma w automacie: cen Wizz Air, LOT, Itaki i TUI (brak stabilnego publicznego API) oraz cen klasy biznes (brak darmowego API). Dla nich strona daje gotowe linki wyszukiwania.

## Edycja

- `config/profile.json`: lotnisko, alternatywne lotnisko i próg opłacalności (domyślnie WAW, min. 25% i 1500 zł taniej), daty urodzenia do wyceny ofert (tylko rok i miesiąc dziecka).
- `config/destinations.json`: kierunki i hotele. Każdy fakt ma pole `src` z adresem źródła albo `null`, gdy brak danych. Test `tests/test_pipeline.py` pilnuje tej zasady.
- Test lokalny: `python -m unittest discover -s tests`, budowa bez sieci: `python pipeline/build.py --offline`.

## Prywatność

Repozytorium jest publiczne, bo darmowe GitHub Pages tego wymaga. Nie zawiera imion, adresów e-mail, numerów rezerwacji ani pełnych dat urodzenia; test blokuje ich przypadkowe dodanie.
