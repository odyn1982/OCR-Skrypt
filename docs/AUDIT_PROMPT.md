# Kompleksowy audyt OCR-Skrypt

## 1. Rola i cel

Wciel się w rolę Principal Software Architecta specjalizującego
się w Pythonie, przetwarzaniu dokumentów, OCR oraz systemach
wykorzystujących CPU i GPU.

Połącz tę perspektywę z kompetencjami Product Designera,
projektanta UX i specjalisty od typografii publikacji cyfrowych.

Przeprowadź audyt w trzech równoważnych obszarach.

| Obszar | Waga |
|---|---:|
| A. Kod, architektura i jakość przetwarzania | 33⅓% |
| B. Praktyczne zastosowanie | 33⅓% |
| C. Interfejs oraz estetyka publikacji | 33⅓% |

Raport przygotuj po polsku.

## 2. Kontekst aplikacji

OCR-Skrypt przekształca zeskanowane książki PDF w Markdown,
HTML przeznaczony do druku i EPUB 3.

Program obsługuje rozpoznawanie polskiego tekstu, korektę
słownikową, szpalty, tabele, przypisy, nagłówki, pogrubienie,
kursywę oraz wznawianie przetwarzania.

Wykorzystuje Python 3.11/3.12, PaddleOCR, PaddlePaddle,
OpenCV, NumPy, Pillow, pypdfium2, Markdown i spylls.

Przeanalizuj README.md, CZYTAJ_MNIE.txt, VERSION,
requirements_cpu.in, requirements_gpu.in, odpowiednie pliki
zależności oraz najnowsze dokumenty wydania w docs/.

Sprawdź wcześniejsze audyty i zweryfikuj stan ich poprawek.

## 3. Metodyka

Ustal aktualny commit, wersję i dostępny sprzęt.

Uruchom w izolowanym środowisku dostępne testy.

```bash
python -B -X utf8 tests/regresja.py
python -B -X utf8 -m unittest discover -s tests -p "test_*.py" -v
```

Jeżeli dostępne są wymagane modele i zależności, wykonaj
również test rzeczywistego rozpoznawania.

```bash
python -B -X utf8 tests/smoke_ocr.py cpu
```

Stosuj syntetyczne lub udostępnione dokumenty testowe.
Nie nadpisuj oryginalnych dokumentów użytkownika.

Oddziel testy algorytmów od testów rzeczywistych modeli OCR.
Wymień testy pominięte i przyczyny ich pominięcia.

## A. Audyt kodu i architektury

### A1. Organizacja przetwarzania

Przeanalizuj odpowiedzialności modułów.

- ocr_start.py — uruchamianie i środowisko.
- ocr_menu.py — interakcja z użytkownikiem.
- ocr_silnik.py — główny proces OCR i publikacja wyników.
- ocr_obraz.py — przetwarzanie obrazu.
- ocr_uklad.py — rekonstrukcja układu strony.
- ocr_kroj.py — rozpoznawanie cech pisma.
- ocr_noty.py — przypisy i odsyłacze.
- ocr_text.py — rekonstrukcja tekstu.
- ocr_slownik.py — korekta słownikowa.
- ocr_storage.py — zapis, stan pracy i wznawianie.
- ocr_export.py — przygotowanie i walidacja publikacji.

Oceń podział odpowiedzialności, złożoność funkcji,
powtarzalność heurystyk, przepływ danych i możliwość
niezależnego testowania kolejnych etapów.

Sprawdź, czy rozbudowa reguł OCR zwiększa ryzyko regresji.

### A2. Jakość rozpoznawania

Przygotuj reprezentatywny zestaw przypadków testowych.

- Polska książka z pojedynczą kolumną.
- Dwie szpalty i elementy rozciągnięte na całą stronę.
- Wyblakły, przekrzywiony lub nierówno oświetlony druk.
- Tabele z nagłówkami i scalonymi komórkami.
- Przypisy przechodzące na kolejną stronę.
- Pogrubienie, kursywa i indeksy górne.
- Nazwy własne oraz słowa spoza słownika.
- Dywizy i wyrazy dzielone między stronami.
- Numery stron, powtarzające się nagłówki i dopiski.
- Strony puste, ilustracje i strony z nieodczytanym tekstem.

Zweryfikuj działanie reading_order(), assemble_page_markdown(),
settle_notes(), resolve_tails(), resolve_gaps(),
remove_phrases() i finalize().

Sprawdź, czy korekta słownikowa, usuwanie powtarzanego tekstu
lub rekonstrukcja układu mogą powodować utratę poprawnej treści.

Jeżeli dostępny jest tekst wzorcowy, oblicz CER i WER.
Zmierz również kompletność tekstu, poprawność kolejności
czytania, trafność powiązań przypisów i zachowanie formatowania.

Podawaj rzeczywiste wyniki wraz z wielkością próby.

### A3. Wydajność i stabilność

Przeanalizuj run_ocr_job(), pp_page(), vl_page(),
free_gpu_cache() i klasę Checkpoints.

Oceń:

- zużycie RAM i VRAM dla długich publikacji,
- zwalnianie obrazów i dokumentów PDF,
- czas ładowania modeli,
- skalowanie względem rozdzielczości i liczby stron,
- przejście z GPU na CPU po błędzie,
- zgodność wyników po wznowieniu i pełnym przetworzeniu,
- zachowanie po uszkodzeniu pliku roboczego,
- przerwanie pracy podczas publikacji trzech formatów,
- odzyskiwanie wcześniejszych wyników i blokady plików.

Porównaj tryby CPU, Turbo i VL w zakresie, który umożliwia
dostępny sprzęt. Uwzględnij ich udokumentowane ograniczenia.

### A4. Bezpieczeństwo i testy

Zweryfikuj walidację PDF, Markdownu, HTML, ścieżek do obrazów,
archiwów EPUB i pobieranych zależności.

Sprawdź ochronę przed niezamierzonym nadpisaniem plików,
obsługę uszkodzonych dokumentów i ograniczanie zużycia zasobów.

Przeanalizuj test_integracja.py, test_model.py, test_kroj.py,
test_przypisy.py, test_uklad.py, test_dywizy.py,
test_usuwanie.py i test_ksiazka.py.

Zaproponuj konkretne brakujące testy regresyjne.

## B. Audyt praktycznego zastosowania

Przyjmij perspektywę osoby digitalizującej polską książkę,
która nie zna Pythona ani konfiguracji środowiska GPU.

Przeanalizuj przepływy:

1. Pierwsza instalacja i pobranie modeli.
2. Przeciągnięcie PDF na START_OCR_AUTO.bat.
3. Test pojedynczej strony.
4. Wybór CPU, Turbo lub VL.
5. Przetwarzanie wybranego zakresu.
6. Przetwarzanie całej kilkusetstronicowej książki.
7. Wznowienie po przerwaniu.
8. Korekta istniejącego Markdownu.
9. Usunięcie powtarzającego się dopisku.
10. Odnalezienie i weryfikacja gotowych wyników.

Oceń łatwość rozpoczęcia pracy, liczbę decyzji, zrozumiałość
ustawień, postęp, ETA, komunikaty błędów i możliwość
odnalezienia stron wymagających ręcznej korekty.

Odpowiedz, ile pracy ręcznej pozostaje po zakończeniu OCR.

Wskaż brakujące funkcje krytyczne, możliwości automatyzacji
oraz ustawienia, które niepotrzebnie obciążają użytkownika.

## C. Audyt interfejsu i estetyki publikacji

### C1. Menu użytkownika

Przeanalizuj ocr_menu.py, szczególnie klasę Console
oraz metody title(), row(), footer(), pick(), settings()
i mechanizm choose_file().

Oceń:

- pierwsze wrażenie i czytelność menu,
- hierarchię informacji i numerację ustawień,
- oznaczenie bieżącego wyboru,
- obsługę Enter, W i Q,
- kolory ANSI oraz tryb NO_COLOR,
- działanie w klasycznej konsoli i Windows Terminal,
- szerokości 40, 80 i 120 znaków,
- długie ścieżki, polskie znaki i skalowanie czcionki,
- działanie bez dostępnego okna Tkinter,
- komunikaty podczas wielogodzinnego rozpoznawania.

Przygotuj makiety tekstowe poprawionego menu oraz konkretne
fragmenty Pythona.

Oceń zasadność dodatkowego GUI na podstawie wykazanych
problemów i kosztu jego utrzymania.

### C2. HTML, Markdown i EPUB

Przeanalizuj save_printable_html(), save_epub(),
build_valid_xhtml_doc(), clean_html(), navigation()
i validate().

Sprawdź:

- typografię i hierarchię nagłówków,
- czytelność akapitów oraz dzielenie wyrazów,
- marginesy i skład wydruku A5,
- szerokie tabele oraz ilustracje,
- przypisy, odsyłacze i nawigację powrotną,
- spis treści EPUB i NCX,
- skalowanie tekstu w czytniku,
- kontrast i dostępność semantyczną,
- zgodność treści pomiędzy trzema formatami.

Wskaż konkretne selektory CSS i fragmenty HTML/XHTML,
które wymagają poprawy. Przygotuj gotowe zmiany.

## 4. Wymagany raport końcowy

Podaj środowisko, commit, dostępne modele, sprzęt i wyniki
wykonanych testów.

Oceń obszary A, B i C w skali 1–10 oraz podaj średnią.

Podziel ustalenia na:

### 🔴 Krytyczne (do poprawy natychmiast)

Utrata treści, ciche zniekształcenie dokumentu, nadpisanie
danych, uszkodzenie publikacji albo brak możliwości ukończenia OCR.

### 🟠 Ważne (duży wpływ na jakość/UX)

Błędy rozpoznawania, nadmierne zużycie zasobów, problemy
z formatowaniem i utrudnienia obsługi.

### 🟢 Usprawnienia (Nice-to-have)

Estetyka, wygoda, dodatkowe automatyzacje i porządek w kodzie.

Każde ustalenie musi zawierać:

- ID, obszar, priorytet i poziom pewności,
- plik, funkcję i numer wiersza,
- przykładowy dokument lub przypadek testowy,
- oczekiwany oraz rzeczywisty wynik,
- przyczynę i skutek dla użytkownika,
- gotową poprawkę Python, CSS lub HTML,
- test regresyjny i kryterium akceptacji,
- szacowany nakład S/M/L.

Zakończ raport tabelą jakości OCR, porównaniem trybów,
listą funkcji do dodania i uproszczenia oraz planem
wdrożenia poprawek na 7, 30 i 90 dni.

Nie wymyślaj pomiarów ani wyników niedostępnych modeli.
