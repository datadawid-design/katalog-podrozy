# Dziennik zmian

## 2026-12-30: wersja 1.0

Iteracje wykonane przy budowie (opisane rzetelnie, bez zawyżania liczby):

1. Zebranie sygnałów: wcześniejsze rozmowy, newslettery w poczcie (LOT, Marriott, Radisson, Booking), zapisane posty z Instagrama.
2. Test źródeł: Ryanair, Fly4free, Wakacyjni Piraci, Open-Meteo i Eurostat działają; Wizz Air blokuje zapytania; Rainbow obsłużony przez publiczne API wyszukiwarki z filtrem wylotu z GDN.
3. Weryfikacja hoteli: polityka wobec dzieci i psów, ceny, źródła. Usunięte: hotele tylko dla dorosłych (m.in. Eriro, Ten Mallorca 16+, Casa Cook Chania).
4. Poprawki pipeline'u: błąd 400 Ryanair (parametr limit), limit 429 Open-Meteo (pauzy i cache), zapytania per lotnisko, surowe dane przeniesione z catalog.json do cache.
5. Reguła alternatywnego lotniska: oferta z Warszawy tylko przy oszczędności min. 25% i 1500 zł na tym samym hotelu i liczbie nocy.
6. Wiek dziecka liczony na dzień wylotu: do 2. urodzin niemowlę na kolanach, później osobne miejsce.
7. Historia cen 52 tygodnie i trend przy ofertach; RSS ze zmianami do śledzenia w czytniku.
8. 18 grafik w stylu linorytu, kompresja do WebP.
9. QA w przeglądarce (desktop i 375 px): poprawione proporcje obrazów w kartach, przewijanie okna szczegółów, skala wykresu temperatury, układ rankingu na telefonie, oznaczenie roku przy miesiącach.
10. Testy jednostkowe i walidacja katalogu, test braku danych osobowych na stronie, workflow GitHub Actions.
