# OCR-Skrypt — audyt techniczny i funkcjonalny (UI Freeze)

## 1. Rola i cel

Wciel się w rolę Principal Software Architecta specjalizującego
się w Pythonie, przetwarzaniu dokumentów, OCR oraz systemach
wykorzystujących CPU i GPU. Oceń niezawodność przetwarzania oraz
zgodność treści od wejściowego PDF do trzech plików wynikowych.

| Obszar | Waga |
|---|---:|
| A. Kod, architektura, bezpieczeństwo, stabilność, wydajność i testy | 60% |
| B. Poprawność działania funkcji, w tym zgodność prezentowanego stanu | 40% |

### 1.1. Zasady audytu — UI Freeze

**Interfejs jest zamrożony.** Nie oceniaj estetyki, nowoczesności,
kolorystyki, typografii, ikon, odstępów, układu ekranu, motywów,
DPI ani zgodności z wytycznymi projektowymi (Fluent Design, WCAG).
Nie przygotowuj makiet, wariantów przebudowy widoków ani propozycji
zmian wizualnych w XAML, CSS lub HTML. Nie oceniaj stylu językowego.

Zgłaszaj wyłącznie funkcjonalne defekty interfejsu. Wymagaj dowodu,
że akcja nie działa, powoduje wyjątek, awarię lub blokadę, wykonuje
się na niewłaściwych danych, pokazuje nieprawdziwy stan albo grozi
utratą danych. Brak ostrzeżenia lub komunikatu zgłoś, jeśli skutkuje
takim ryzykiem lub uniemożliwia rozpoznanie błędu i odzyskanie pracy.

Prowadź audyt tylko do odczytu. Propozycje zmian i testów zamieść
w raporcie. Pracuj w izolacji na danych testowych. Nie ujawniaj
sekretów ani danych prywatnych. Pisz po polsku.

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

Z wcześniejszych audytów zweryfikuj wyłącznie ustalenia techniczne
i defekty wpływające na wynik przetwarzania.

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

## A. Audyt kodu i architektury (60%)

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
czytania, trafność powiązań przypisów i zachowanie logicznych
znaczników wyróżnień z oryginału. Oceniaj wierność danych.

Podawaj rzeczywiste wyniki wraz z wielkością próby.

### A3. Wydajność i stabilność

Przeanalizuj run_ocr_job(), pp_page(), vl_page(),
free_gpu_cache() i klasę Checkpoints.

Zmierz obciążenie i prześledź zachowanie programu po błędach.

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

Dla każdego pomiaru podaj tryb, sprzęt, liczbę stron, wielkość próby
oraz informację, czy wykorzystano zapisane wyniki pośrednie. Oddziel
czas pierwszego rozpoznania od czasu wznowienia. Wskaż strony, na
których utrata tekstu, błędna kolejność lub niepoprawne przypisy
powstały przed korektą i po niej. Nie przypisuj modelowi błędów
powstałych podczas łączenia stron albo eksportu.

## B. Poprawność działania funkcji (40%)

### B1. Od wyboru dokumentu do wznowienia pracy

1. W `ocr_start.py` sprawdź, czy przygotowanie środowiska wybiera
   właściwy interpreter i zależności. Zasymuluj przerwanie pobierania
   modelu. Zweryfikuj stan poprzedniego działającego środowiska.
2. Przekaż PDF o nazwie zawierającej spacje i polskie znaki przez
   `START_OCR_AUTO.bat`. Porównaj ścieżkę wejściową z argumentami
   przekazanymi do silnika. Uwzględnij profile
   `START_OCR_RTX3060Ti.bat` i `START_OCR_RYZEN1700.bat`.
3. Dla tej samej książki uruchom odczyt jednej strony, zakresu
   z obiema granicami i całego pliku. Zbadaj też zakres odwrócony
   oraz wykraczający poza liczbę stron. Sprawdź brak nadpisania
   pełnej publikacji przez próbę na fragmencie.
4. Porównaj opcje CPU, Turbo i VL z faktycznie wybranym urządzeniem.
   Zasymuluj niedostępne GPU i przejście na CPU. Rozróżnij ograniczenia
   danego trybu od regresji w zachowaniu obiecanym w dokumentacji.
5. Przerwij odczyt wielostronicowej książki i wznów go. Porównaj
   kompletność stron z pełnym przebiegiem. Zmień PDF, konfigurację
   lub uszkodź jedną zapisaną stronę i sprawdź odrzucenie nieaktualnych
   danych. Zweryfikuj stany `ok`, `blank`, `unread` oraz `fallback`.
6. Przez `POPRAW_SLOWNIKIEM.bat` sprawdź ponowną korektę Markdownu
   z obrazami lokalnymi. Potwierdź zachowanie pliku źródłowego,
   poprawnych nazw własnych, odsyłaczy i fragmentów tabel.
7. Dla funkcji usuwania dopisku porównaj powtarzany tekst z podobnym
   zdaniem w treści książki. Wskaż fałszywe usunięcia i pominięcia
   względem udokumentowanych reguł.

### B2. Spójność Markdown, HTML i EPUB 3

W `ocr_silnik.py` prześledź `save_printable_html()`,
`build_valid_xhtml_doc()` i `save_epub()`. W `ocr_export.py`
zweryfikuj `clean_html()`, `images()`, `navigation()` i `validate()`.
Porównaj logiczną kolejność treści, liczbę rozdziałów, komórki
tabel, znaczniki wyróżnień, obrazy, identyfikatory oraz cele
odsyłaczy i linków powrotnych. Sprawdź spis treści i NCX.
Zbadaj, czy eksport nie pobiera obcych zasobów ani nie dołącza
plików spoza katalogu dokumentu.

W `ocr_storage.py` sprawdź `publication()`. Wymuś w katalogu
testowym brak ilustracji, zajęty plik i przerwanie przy wymianie
drugiego wyniku. Porównaj poprzedni i końcowy komplet plików,
historię, blokadę i katalog tymczasowy. Wyklucz pomieszanie wydań
oraz zgłoszenie sukcesu po częściowym zapisie. Wykorzystaj
`tests/test_integracja.py` i `tests/epub_fixture.py`.

### B3. Funkcjonalna weryfikacja prezentacji

Dla wszystkich istniejących okien, formularzy, filtrów i przycisków
lub ich odpowiedników sprawdź powiązania, komendy i zdarzenia od
wejścia do wyniku. Zweryfikuj odświeżanie, wyścigi, brak blokady
wątku UI i skutki anulowania długiej operacji. Po błędzie sprawdź,
czy komunikat wyjaśnia faktyczny wynik, a przed działaniem grożącym
utratą danych sprawdź ostrzeżenie i skutek rezygnacji. Porównaj stan
wyświetlany z niezależnym źródłem. Oznacz elementy nieobecne lub
niesprawdzone. Nie przypisuj im wyniku pozytywnego.

W `ocr_menu.py` prześledź `Console.pick()`, `choose_file()`,
`browse()`, `settings()` i `Job.command()`. Dla Enter, W, Q
i anulowania okna Tkinter porównaj wybór z argumentami zadania.
Sprawdź tryb bez Tkinter i brak uruchomienia po rezygnacji.
Odróżnij oczekiwanie konsoli na wejście od zawieszenia programu.
Porównaj numer strony, stan wznowienia, listę „DO SPRAWDZENIA”
i informację o zakończeniu z plikami na dysku. Uwzględnij
`tests/test_menu.py`. Wskaż, które próby dotyczą konsoli, a które okna wyboru pliku.

## 4. Wymagany raport końcowy

### 4.1. Zakres i dowody

Podaj commit, wersję programu, Pythona, bibliotek, modeli i sprzętu.
Wyniki regresji, unittest i rzeczywistego OCR przedstaw oddzielnie.
Załącz tabelę trybów, pomiary CER i WER tam, gdzie jest wzorzec,
próbki rozbieżności oraz zestawienie spójności trzech formatów.

Dla każdego scenariusza z części B podaj dane wejściowe, oczekiwany
i rzeczywisty wynik, źródło potwierdzenia oraz status. Oddziel wyniki
wykonanych prób od analizy statycznej i hipotez. Nie wymyślaj wyników.
Udokumentuj również przypadki pominięte i przyczynę pominięcia.

### 4.2. Priorytety i identyfikatory

| Priorytet | Kryterium |
|---|---|
| 🔴 Krytyczne — do poprawy natychmiast | Cicha utrata treści, uszkodzenie źródła lub publikacji, nieuprawniony odczyt danych |
| 🟠 Ważne — duży wpływ na działanie | Błąd korekty, wznowienia lub przypisów, błędny stan zadania, wyczerpanie zasobów |
| 🟢 Usprawnienia | Lepsza izolacja etapów, diagnostyka lub dodatkowe próby brzegowe |

Używaj TECH-001 dla problemów technicznych, PROD-001 dla błędów
funkcji oraz UI-FUNC-001 wyłącznie dla usterek działania interfejsu.
Numeruj kolejne wpisy w każdej grupie. Ten sam błąd opisz raz,
według źródła problemu. Przed przypisaniem najwyższego priorytetu
sprawdź, czy inna warstwa nie zapobiega wskazanemu skutkowi.

Każde ustalenie musi zawierać ID, priorytet, skutek, plik i numer
wiersza w badanym commicie, klasę lub funkcję, warunki odtworzenia,
dowód, poziom pewności i przyczynę. Dodaj gotową poprawkę w zakresie
audytu, test regresyjny, mierzalne kryterium odbioru i nakład S/M/L.

### 4.3. Karta ocen

| Obszar | Kryteria oceniane oddzielnie od 1 do 10 | Waga |
|---|---|---:|
| A | Architektura modułów, ochrona plików, stabilność, wydajność CPU/GPU, pokrycie testami | 60% |
| B | Wierność treści, zakres i wznowienie, poprawność trzech eksportów, zgodność menu ze stanem zadania | 40% |

Każdą notę uzasadnij dowodem. Oblicz A i B jako średnie arytmetyczne
ocen kryteriów w obrębie danego obszaru. UI-FUNC wlicz tylko do B.

**Ocena końcowa = 0,60 × A + 0,40 × B.**

Zaokrąglij dopiero wynik końcowy do jednego miejsca po przecinku.
Gdy brak podstaw do przyznania oceny, wskaż lukę i pomiń wynik łączny.
Nie ukrywaj problemu krytycznego za wysoką średnią.

### 4.4. Plan poprawek i werdykt

1. Zabezpieczenie źródeł i wyników przed utratą lub niepełną publikacją.
2. Poprawność odczytu, korekty, powiązań przypisów i wznowienia.
3. Zużycie pamięci, czas pracy i uzupełnienie prób regresyjnych.

Powiąż etapy z ID ustaleń i warunkami odbioru. Odpowiedz na pytania
poniżej, wskazując dowody i pozostałe niewiadome.

- Czy każda strona z treścią trafia do wyniku lub jest oznaczona do sprawdzenia?
- Czy wznowienie po przerwaniu nie pomija ani nie powiela stron?
- Czy wszystkie trzy formaty dotyczą tego samego przebiegu i mają działające odsyłacze?
- Których wniosków nie potwierdzono na rzeczywistym modelu lub urządzeniu?
