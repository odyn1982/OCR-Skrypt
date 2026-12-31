# OCR-Skrypt v22 · audyt techniczny i funkcjonalny

**31 grudnia 2026 · [odyn1982/OCR-Skrypt, main, 30b830c56fe641c35c9825fe9edb3ff701852acf](https://github.com/odyn1982/OCR-Skrypt/tree/30b830c56fe641c35c9825fe9edb3ff701852acf)**
[Instrukcja audytu](https://github.com/odyn1982/OCR-Skrypt/blob/30b830c56fe641c35c9825fe9edb3ff701852acf/docs/AUDIT_PROMPT_NO_UI.md) · [Realizacja ustaleń w v23](POPRAWKI.md) · [Macierz prób](#5-macierz-funkcjonalna-i-dowody) · [Ustalenia](#6-ustalenia-i-proponowane-poprawki)

> Raport historyczny. Nazwy logów i katalog dowody odnoszą się do oddzielnego pakietu audytu v22. Aktualne testy regresji znajdują się w [tests](../../tests).

## 1. Decyzja

**Wstrzymać publikację bez kontroli człowieka.** Wydanie nadaje się do przygotowania tekstu roboczego z porównaniem ze skanem. Potwierdziłem **6 ustaleń krytycznych, 12 ważnych i 1 usprawnienie**. W próbach kontrolnych nie uszkodziłem źródeł. Najgroźniejsze błędy dotyczą tego, czego w opublikowanych plikach nie widać.

| Pytanie | Odpowiedź i dowód |
|---|---|
| Czy każda strona z treścią trafia do wyniku lub na listę kontroli? | **Nie.** Wyblakły napis przy braku predykcji dał `blank` i sukces. W oddzielnej próbie po poprawnej odpowiedzi detektora zniknęła liczba 47. PROD-001, 011, 012. |
| Czy wznowienie nie pomija ani nie powiela stron? | **Zależy od stanu.** Zwykłe przerwanie dało 5/5 stron dokładnie raz. Niepełna tabela z kodem `ok` została pominięta, krótka nota zmieniła krój. PROD-005 i TECH-002. |
| Czy formaty pochodzą z jednego przebiegu i mają działające odsyłacze? | **Nie zawsze.** Kontrolna publikacja zachowała treść i powroty. Dwa wymuszone błędy pozostawiły mieszane komplety. Ręczne odsyłacze przechodzące między sekcjami EPUB są wadliwe. TECH-001, PROD-006, 009, 010. |
| Czego nie potwierdzono na prawdziwym urządzeniu? | Turbo, VL, VRAM, zachowania sterownika, wyboru wielokartowego i sprzętowego fallbacku. Brak ręcznej próby natywnego okna Tk. Zestaw rzeczywistych skanów nie obejmował książki użytkownika ani deklarowanych w dokumentacji 74 stron. |

**Najpierw** zabezpieczyć zatwierdzanie trzech plików i zachowanie wszystkich fragmentów wejściowych. Dodatkowe wyjątki słownikowe nie odzyskają liczby usuniętej przed korektą. Dla wcześniejszych publikacji warto zachować PDF, sprawdzić komplet plików, porównać nagłówki, wartości liczbowe i przypisy z oryginałem. Samo ponowne przetworzenie MD nie przywróci utraconego tekstu.

## 2. Zakres, środowisko i testy

Najnowszy potwierdzony commit z 31 grudnia 2026 to `30b830c56fe641c35c9825fe9edb3ff701852acf`. Testy rozpocząłem na ówczesnym `main` z 29 grudnia, `3779521b13454443058c29b4839df4c6f339863d`. W czasie audytu [dodano wyłącznie podręcznik PDF](https://github.com/odyn1982/OCR-Skrypt/compare/3779521b13454443058c29b4839df4c6f339863d...30b830c56fe641c35c9825fe9edb3ff701852acf). Pobrałem obie rewizje. Na dysku 74/74 wspólne pliki mają identyczne SHA-256, w tym kod, zależności, testy i instrukcja audytu. Nowa rewizja ma 75 śledzonych plików. Potwierdzenie zawierają `compare.log` i `compare.json`. `VERSION` zawiera 22, format zapisu stron ma numer 23. W zastanej lokalnej kopii `OCR-Skrypt` był commit `66ca387` z wydaniem v21. Do audytu pobrałem osobną kopię gałęzi i porównałem SHA z GitHubem. Nie zmieniałem kodu, ustawień repozytorium ani dokumentów użytkownika. Próby zapisu, awarii i instalacji dotyczą katalogów tymczasowych i syntetycznych danych. Kopia BAT ma nakładkę rejestrującą argumenty.

Przejrzałem siedem stron `docs/INSTRUKCJA_OBSLUGI.pdf`, `README.md`, `CZYTAJ_MNIE.txt`, `VERSION`, pliki wejściowe i zamrożone zależności CPU, GPU i tools, `tests/requirements.txt`, `docs/WYDANIE-v22.md`, informacje o menu v21, wcześniejsze ustalenia techniczne v18 i v21 oraz przebieg `.github/workflows/regresja.yml`. Zakres interfejsu ograniczyłem do działania poleceń, komunikatów i zgodności z dyskiem.

| Składnik | Stan lokalny |
|---|---|
| System | Windows 10 Pro 10.0.19045 x64, Python 3.12.10 AMD64, wydzielone istniejące środowisko testowe, kopia modeli w osobnym cache |
| Sprzęt | Intel Core i5-7500 3,40 GHz, 4 rdzenie i 4 wątki, 17 049 022 464 B RAM (15,88 GiB), Intel HD Graphics 630. Brak wykrytej NVIDIA i `nvidia-smi` |
| OCR | PaddleOCR 3.8.0, PaddleX 3.8.0, PaddlePaddle CPU 3.3.1, `PP-OCRv6_medium_det` oraz `PP-OCRv6_medium_rec` z lokalnych wag, język pl, bez MKL-DNN w konfiguracji PP |
| Raster i pliki | NumPy 2.3.5, `cv2.__version__` 4.10.0, opencv-contrib-python 4.10.0.84, Pillow 13.0.0, pypdfium2 5.15.2, Markdown 3.11.4, spylls 0.1.7, psutil 7.2.2 do pomiarów, EPUBCheck 5.4.0, JRE 21 |
| Słowniki | Repozytoryjne pl_PL (Hunspell) i własny słownik 394 haseł. Bez dodatkowego pliku odmian SJP |
| Zależności i rozbieżności | `pip check` bez konfliktów. Wszystkie bezpośrednie zależności CPU zgodne. Dodatkowo zainstalowana dystrybucja opencv-python-headless 4.14.0.94. Siedem różnic pośrednich względem CPU podano niżej. |

Kontrola wpisów `==` z co najmniej jedną sumą SHA-256 w plikach `.txt` wykazała 76/76 CPU, 116/116 GPU i 3/3 tools, z uwzględnieniem alternatyw platformowych. Dla Windows GPU widnieją dwie sumy PaddlePaddle-GPU 3.3.1 i indeks cu126. Nie instalowałem środowiska GPU. Kontrola wpisów nie weryfikuje bajtów wszystkich dostępnych kół. Ścieżka instalacji testów korzysta z `.in`. Ścieżka smoke CI korzysta z `requirements_cpu.txt`.

| Pośrednia paczka CPU | Lokalnie | W pliku wersji |
|---|---:|---:|
| bce-python-sdk | 0.9.84 | 0.9.87 |
| chardet | 7.7.0 | 7.8.0 |
| filelock | 4.6.1 | 4.7.0 |
| httpcore2 | 2.18.1 | 2.18.2 |
| httpx2 | 2.18.1 | 2.18.2 |
| huggingface-hub | 2.7.0 | 2.8.0 |
| protobuf | 7.37.0 | 7.37.1 |

### Uruchomienia lokalne

| Zestaw | Wynik | Warunki |
|---|---|---|
| `python -B -X utf8 tests/regresja.py` | Trzy nieukończone przebiegi z domyślnym limitem. **103/103 zgodne** po wydłużeniu limitu | Pierwsze dwa przekroczyły 10 s w `cmd.exe` dla POPRAW oraz AUTO w pustym katalogu. Ponowienie na `30b830c5` z domyślnym TEMP zakończyło się po 10 s na `POPRAW_SLOWNIKIEM.bat` (`regresja_final.log`). W osobnym przebiegu limit wynosił 120 s zamiast 10 s, asercje pozostały takie same (`regresja120.json`). |
| `python -B -X utf8 -m unittest discover -s tests -p "test_*.py" -v` | Nieukończone w pełnym składzie lokalnie | Pierwszy przebieg pokazał błędy testów BAT. Przerwałem go w trakcie części modelowej przy ponad 93% zajętego RAM systemu. Nie ujmuję go jako zaliczonego |
| Izolowana część algorytmiczna `unittest` | **277 zaliczonych, 1 błąd, 3 pominięte modelowe, 281 wykrytych**. Błąd w `test_dluga_nazwa_miesci_sie_w_limicie_windows`, TECH-004. Przy krótszej ścieżce ten test przeszedł w osobnej próbie | `algo.py` symuluje brak PaddleOCR podczas wykrywania testów. Dla wywołań cmd.exe zamiast 30/40 s dopuszcza 300 s. Bez zmiany asercji. `algo.log` |
| `python -B -X utf8 tests/smoke_ocr.py cpu` | **Zaliczone, kod 0** | Prawdziwy model, 2 wątki, 1 strona, brak słownika. Ponownie 1/1 z cache, bez ładowania PP lub VL. Porównanie w teście po zmianie na małe litery |
| `docs/audyt-v21/proby_audytu.py` | **18/18 zgodne** | Osobno bez modelu. Dodatkowo `--ocr` **1/1 zgodna** na prawdziwym modelu CPU, 4 wątki, jedna strona Times 12 pt bez cache, 0/105 błędów znaków i 0/18 błędów słów na podstawie identyczności wzorca i wyniku |
| `tests/epub_fixture.py` i własny `cross` | **2/2 bez błędów i ostrzeżeń** | EPUBCheck 5.4.0, osobno opisana kontrola dwóch negatywnych próbek |
| Dodatkowe próby | `scenarios.log`, `more.log`, `scale.log`, `bat_trace.log`, `partial.log` | Obejmują awarie, przykłady nieobjęte asercjami wydania i weryfikację plików na dysku. Wiersze logów są obserwacjami, nie liczbą zaliczonych testów |

### Potwierdzenie z GitHub Actions dla obu rewizji

Na najnowszym `30b830c5` sprawdziłem [przebieg 52926145696](https://github.com/odyn1982/OCR-Skrypt/actions/runs/52926145696). Na [3.11](https://github.com/odyn1982/OCR-Skrypt/actions/runs/52926145696/job/163857614248) i [3.12](https://github.com/odyn1982/OCR-Skrypt/actions/runs/52926145696/job/163857613860) ponownie po 103/103 regresji oraz 278 zaliczonych i 3 pominięte w unittest. [Zadanie CPU z modelem](https://github.com/odyn1982/OCR-Skrypt/actions/runs/52926145696/job/163857614179) miało poprawny smoke oraz 3/3 wykonane testy modelowe. Krótsza ścieżka robocza lub inna konfiguracja systemu w CI nie wykluczają lokalnego błędu historii.

Dla wcześniejszego `3779521b` w [przebiegu GitHub Actions 52534100713](https://github.com/odyn1982/OCR-Skrypt/actions/runs/52534100713) odczytałem dzienniki, nie ograniczałem się do opisu wydania. Na [Pythonie 3.11](https://github.com/odyn1982/OCR-Skrypt/actions/runs/52534100713/job/162534780242) i [3.12](https://github.com/odyn1982/OCR-Skrypt/actions/runs/52534100713/job/162534779818) było po 103/103 regresji oraz 281 wykrytych testów, 278 wykonanych poprawnie i 3 pominięte. [Oddzielne zadanie z modelem](https://github.com/odyn1982/OCR-Skrypt/actions/runs/52534100713/job/162534780472) wykonało smoke CPU i 3/3 testów rzeczywistych. W `test_model.py` to 7 stron w 4 dokumentach, w tym 2 warianty pochylenia, 2 szpalty oraz książka z ilustracją i pustą stroną. Test porównuje liczbę akapitów oraz podobieństwo `SequenceMatcher > 0,98`. Nie wyprowadzam z niego CER ani WER. Sprzętu tego wykonawcy nie ustaliłem, nie używam czasów CI jako pomiarów lokalnych.

## 3. Pomiary wierności i kosztu

### Rzeczywisty OCR na CPU

Utworzyłem syntetyczny PDF z dziewięcioma stronami, 216 dpi. **Zakończono lokalne rozpoznanie dwóch pierwszych stron**. To ten sam polski tekst w dwóch wariantach, zatem 37 pozycji w jednym wzorcu i 74 pozycje w obu obrazach. Przerwałem dodatkowy przebieg ze względu na wysokie obciążenie oraz bardzo długi czas predykcji. Nie liczę dalszych stron jako odczytanych. Dołączam PDF i wzorzec, aby można było dokończyć pomiary. Własne próby szpalt, tabeli, indeksów i układu opierają się na znanych ramkach lub gotowym tekście. Uzupełniają je prawdziwe testy w CI.

Obie strony miały po 6 wierszy tekstu Times New Roman, rozmiar 43 px, raster z PDFium 1400 × 1701 px. Odległość Levenshteina liczona na znakach z interpunkcją i na tokenach rozdzielonych białym znakiem, każda podzielona przez długość właściwego wzorca. Zachowałem wielkość liter i znaki polskie, usunąłem znaczniki, sprowadziłem białe znaki do jednej spacji. Kompletność to pokrycie słów wzorca z uwzględnieniem liczebności. Dane w `obs.json` obejmują odpowiedź detektora/rozpoznawania, tekst `pp_page` i pomiary. `s_partial.json` zawiera oceny po składzie i po osobnej korekcie każdej strony. Poziomu błędów poza tą próbką nie szacuję.

| Strona, warunki | Przed korektą CER / WER | Po korekcie CER / WER | Kompletność i kolejność | `pp_page`, czas ścienny | RSS po stronie |
|---|---:|---:|---|---:|---:|
| 1. Czarny druk na białym tle | 0/238, 0/37 | 0/238, 0/37 | 37/37 słów, 6/6 wierszy w kolejności | 254,946 s | 172,5 MiB |
| 2. Druk szary, gradient oświetlenia 0,81–1, obrót 1,2° | 0/238, 0/37 | 0/238, 0/37 | 37/37 słów, 6/6 wierszy w kolejności | 879,569 s | 163,0 MiB |
| Łącznie, 2 obrazy | **0% / 0%** | **0% / 0%** | **74/74 słów** | 1134,515 s | próbki, nie szczyt |

W tym przebiegu zastosowano 4 wątki CPU, `scale=3`, wagi lokalne, brak wcześniej zapisanych stron. Ładowanie pierwszej instancji PP z importami wyniosło 190,793 s. RSS po załadowaniu 544,0 MiB. Czas `pp_page` obejmuje obróbkę i predykcję, bez renderowania podstawowego, finalizacji i zapisu. Brak czasu całej dziewięciostronicowej publikacji. Nie można przypisać różnicy czasów wyłącznie pochyleniu. Równolegle działały inne procesy, a chwilowe obciążenie systemu wynosiło 97,1% RAM i 100% CPU. RSS po stronie jest chwilowym rozmiarem zestawu roboczego procesu. Nie należy z jego spadku wnioskować o odzyskaniu całej pamięci.

**Wznowienie rzeczywistych danych.** Osobny przebieg zakresu 1–2 z zapisanych stron, 4 wątki CPU, 0 wywołań modelu (dodatkowo zablokowanych asercją), 2/2 pominięte przez OCR. Całość od wywołania `run_ocr_job` do trzech plików trwała 36,292 s, w tym 5,703 s czasu CPU procesu. Ładowanie słownika trwało 19,3 s. Szczyt procesu 652,79 MiB obejmuje też wcześniejsze korekty obu stron. W MD, HTML i EPUB po złożeniu zachowane 74/74 słowa i 477/477 znaków ze spacją między stronami. CER i WER po 0% w każdym formacie. Pierwszy skrypt porównawczy błędnie usuwał znak `#` w encji `&#160;` przed dekodowaniem. Wynik skorygowałem przez odczyt zawartości HTML parserem i XHTML parserem XML w kolejności `spine` w `verify.py` i `verify.log`. Surowy log pierwszego porównania zachowałem dla odtwarzalności.

**Próba smoke.** Jedna dodatkowa strona Arial z napisem „Polska książka” i zdaniem „Czytam tekst po polsku.”, dwukrotne uruchomienie CPU. Konsola testu drukuje wynik zamieniony na małe litery. Oba słowa kontrolne odczytane. Brak niezależnego pomiaru czasu w tym skrypcie. Nie łączę tego testu z powyższą miarą dokładności.

### Próbki składu i korekty poza modelem

Wszystkie poniższe próby są lokalne, na tym samym CPU. Jeśli nie zaznaczono inaczej, bez zapisanych stron i bez uruchamiania Paddle. Wskazany numer odnosi się do osobnego dokumentu w danej próbie.

| Próbka | Wzorzec i zaobserwowany wynik | Etap i źródło |
|---|---|---|
| 1 strona, dwie szpalty, wspólny tytuł i blok końcowy | Kolejno tytuł, L0–L5, P0–P5, koniec. 12/12 oznaczonych wierszy i oba elementy szerokie na miejscu | `reading_order → assemble_page_markdown`, `more.log → cols` |
| 1 strona, wartość 47 obok etykiety | Dostarczona w ramce. W MD, HTML i EPUB 0/3 wystąpień | Przed korektą, `pp_page`, `more.log → number` |
| Tabela 3 × 3, 2 scalenia, obrót 5°, komórka ukośna | Przeszły asercje V02–V05, V14 dla geometrii i przekątnej. W `cross` zachowane 3/3 komórki logiczne | Obraz kontrolny i atrapa rozpoznania komórek, osobno eksport. Bez CER komórek z modelu |
| 2 strony z kontynuacją noty, 1 z wykładnikiem i 1 z przecinkiem | 3/4 odsyłaczy przypisanych do właściwego miejsca, 1/4 na wykładniku. 4/4 formalnych powrotów, jeden do błędnie wybranego miejsca. Jeden utracony przecinek | `settle_notes → link_notes`, `continued/exponent/punct`. Błędy na s. 1 obu odrębnych kontrprzykładów |
| Pogrubienie, kursywa i indeks | 3/3 znaczników w każdym eksporcie w `cross`. W drugiej próbie fałszywe pogrubienie jednej noty na s. 2 po wznowieniu | Renderowanie gotowego MD oraz osobna próba z pomiarem druku, `style-resume` |
| Ogonek i przerwa, 2 ciągi | `ksi·ażka → książka`, `dobry·tekst → dobry tekst`. Kropka reprezentuje wewnętrzny znacznik, w obu próbach inny | `resolve_tails`, `resolve_gaps` z rzeczywistym słownikiem, `scale.log → gaps` |
| Nazwiska i wyrazy nieznane, 4 zdania | 4/6 zachowane, zniekształcenia na początku zdań 1 i 3 | Po korekcie, `scale.log → names` |
| Pięć niezależnych par stron z dywizem | Poprawne 3/5. `mikro-czujnik` i `Pingpong` zamiast `mikroczujnik` i `Ping-pong` | Styk s. 1 i 2 w próbach 3 i 4. `scale.log → join` |
| Usuwanie nagłówków i dopisku | Utrata tytułów s. 2 i 3 oraz roku na s. 1 innej próby potwierdzona we wszystkich formatach | `more.log → headers/stamp`, przed eksportem |
| Pusta, ilustracja, brak rozpoznania | Puste i `unread` rozróżniane w kontroli pięciostronicowej. Wyblakły tekst na s. 1 błędnie `blank`. Pominięta linia noty na s. 1 innego PDF nie daje znacznika | `states`, `faint`, `lostline`, testy książki i zewnętrzne CI |

### Tryby

| Tryb | Rzeczywista próba i urządzenie | Skala, funkcje i granice |
|---|---|---|
| CPU | Tak, PP-OCRv6, 2 wątki w smoke, 4 w dodatkowym PDF | 3,0× i 4,2× dla detali. Pomiar układu, wyrazów, kursywy, pogrubienia i przypisów |
| Turbo | Brak NVIDIA. Symulacja GPU 1 i powrotu na CPU, 5 stron, dwie próby z identycznym profilem | 3,2× i 4,2×, ta sama ścieżka PP. `NotImplementedError` podczas predykcji uruchamia CPU. Brak pomiaru czasu lub VRAM na karcie |
| VL | Brak NVIDIA. Próba zapisu 1 strony z atrapą wyniku i 1 obrazem | 2,5×, osobne środowisko GPU cu126. Brak geometrii słów, bez odtwarzania pogrubienia i kursywy przez PP. Bez automatycznego przełączenia VL na CPU. Ograniczenia opisane w wydaniu |

AUTO w `classify_hardware` preferuje VL przy CC ≥ 7,0 i co najmniej 6,5 GiB. Profil RTX z wykrytą kartą proponuje VL nawet przy słabszym sprzęcie zgodnie z instrukcją, bez wykrytej NVIDIA wybiera CPU. Wiersz 54 `ocr_silnik.py` ustawia domyślną kolejność PCI. Sprawdzenie urządzenia przez Paddle odbywa się w wierszach 666–687. Widoczności kart ograniczonej przez środowisko i faktycznych identyfikatorów PCI nie zweryfikowałem sprzętowo.

### Skalowanie i pamięć

**Render bez OCR.** Lokalny CPU, 1 strona PDF ok. 595 × 842 pt, po 3 rendery na skalę, bez checkpointów. Czasy są sumami trzech prób dla każdej skali. Ostatnia kolumna to narastający szczyt procesu, a nie odrębne pomiary całej aplikacji dla każdego trybu.

| Skala | Raster w px | Czas ścienny | Czas CPU | Szczyt zestawu roboczego |
|---|---:|---:|---:|---:|
| 2,5× | 1488 × 2105 | 1,693 s | 0,171 s | 88,15 MiB |
| 3,0× | 1785 × 2526 | 1,443 s | 0,219 s | 102,64 MiB |
| 3,2× | 1904 × 2695 | 0,706 s | 0,234 s | 109,17 MiB |
| 4,2× | 2499 × 3537 | 1,912 s | 0,360 s | 148,13 MiB |

**Dłuższa publikacja.** PDFium, przebieg `run_ocr_job`, zapis JSON, złożenie książki i trzy rzeczywiste eksporty. Syntetyczne obrazy 120 × 170 px, ok. 1540 znaków na stronę dostarczonych przez atrapę `pp_page`, CPU, parametry 4 wątki, wyłączony słownik i reguły. Jedna próba na wariant. Przebiegi w tym samym procesie po powyższych renderach. Szczyt procesu pozostał na 148,13 MiB. Nie jest to koszt długiej inferencji Paddle.

| Stron | Stan | Przeliczono | Ścienny | CPU | RSS start → koniec | Tekst MD |
|---:|---|---:|---:|---:|---:|---:|
| 10 | pierwszy | 10 | 18,807 s | 0,281 s | 50,30 → 60,30 MiB | 15 400 znaków |
| 10 | cache | 0 | 0,545 s | 0,093 s | 60,30 → 60,77 MiB | identyczny SHA-256 |
| 120 | pierwszy | 120 | 28,977 s | 0,813 s | 69,87 → 71,24 MiB | 184 931 znaków |
| 120 | cache | 0 | 20,170 s | 0,437 s | 72,07 → 71,32 MiB | identyczny SHA-256 |

Zachowano wszystkie 10 i 120 etykiet stron w obu przebiegach. Czas CPU renderowania rośnie wraz z liczbą pikseli. Czasy ścienne pod obciążeniem nie pozwalają wybrać najszybszego profilu. Brak danych o VRAM oraz trendzie RAM dla wielogodzinnej pracy rzeczywistego modelu. Poziomów tych nie ekstrapoluję z atrapy.

## 4. Przepływ danych, koszt i ochrona plików

### Odpowiedzialność modułów

| Moduł | Zbadana granica odpowiedzialności | Ocena i ryzyko |
|---|---|---|
| `ocr_start.py` | BAT → interpreter → środowisko → podproces | `build` testuje pip, importy i smoke przed podmianą wskaźnika. Awaria modelu zostawia stary wskaźnik. Aktualizacja kilku typów środowisk ma osobne punkty zatwierdzenia. |
| `ocr_menu.py` | `Console`, `choose_file`, `Job.command` | Model zadania da się testować bez instalacji. Dwa źródła nazwy pliku po W powodują UI-FUNC-001. |
| `ocr_silnik.py` | `run_ocr_job` 935–1027, `pp_page` 765–854, `vl_page` 857–883, `finalize` 902–932 | Jedna pętla kontroluje urządzenie, raster, stan, pomiary i pamięć stron. Komunikaty o weryfikacji powstają przed redakcją. `save_epub` 487–651 łączy renderowanie, przepisywanie linków i pakowanie. |
| `ocr_obraz.py` | wyostrzanie, odchylenie, siatki, kreski i brakujące linie | Geometria ma testy bez modelu. Różne kryteria widoczności w `has_visible_content`, `ink_mask` i tabelach. `missed_lines` 434–436 rezygnuje przy mniej niż trzech ramkach. |
| `ocr_uklad.py` | ramki → wiersze → pasy → akapity i tabele | `reading_order` 701–726 obsługuje bloki na pełną szerokość. `assemble_page_markdown` 928–1136 rozstrzyga też, co wolno usunąć. Wykrywanie paginy powtarza się przy składaniu książki. |
| `ocr_kroj.py` | pomiary druku, znaki wewnętrzne, `resolve_tails`, `resolve_gaps`, `publish` | Można izolować na gotowych ramkach. Wzorzec grubości zależy od historii, a klucz strony jej nie obejmuje. |
| `ocr_noty.py` | łączenie kontynuacji i uzgadnianie liczb przed linkowaniem | Numeracja zależy od całej sekwencji. `_number_notes` kopiuje ogon listy dla każdej noty, `settle_notes` skanuje wszystkie noty dla każdej strony. |
| `ocr_text.py` | ochrona składni, podziały słów, strony, linki, usuwanie | `transform` chroni kod w korekcie, lecz `split_page` wykonuje własne rozpoznawanie. `remove_repeated` i `remove_running_heads` nie przenoszą śladu usuniętego fragmentu do wyniku. |
| `ocr_reguly.py` i `ocr_slowa.py` | reguły polszczyzny, wyjątki, łączenie stron | Kolejność reguł zmienia rezultat. Np. dywiz podlega `join_word`, `resolve_breaks`, korektorowi i `_fix_stray_hyphen`. Dodać testy tej samej pary w wierszu, tabeli, na granicy stron oraz w korekcie MD. |
| `ocr_slownik.py` | lokalne źródła, ranking kandydatów i korpus | `prepare_corpus` i ochrona nazw ograniczają zależność od kolejności. Skuteczność zależy od zainstalowanych słowników. Rozbudowę list wyjątków sprawdzać na osobnym zbiorze nazw. |
| `ocr_storage.py` | tożsamość książki, stan i publikacja | SHA-256 PDF i danych strony, wersje, numer, stan i zasoby kontrolowane osobno. Jeden `os.replace` na plik. Okno awarii obejmuje cały komplet. |
| `ocr_export.py` | dozwolony HTML, obrazy, NAV/NCX, kontrola ZIP/XML | Kod rozróżnia katalog dokumentu i katalog składania. Walidacja celów dotyczy tylko części odsyłaczy. |

### Ścieżki, dane wejściowe i zależności

- `check_paths` (49–60) odrzuca cel inny niż MD, alias źródła i dowiązanie symboliczne pliku wynikowego. W próbie z uszkodzonym PDF źródło pozostało identyczne po `ValueError` oraz `PdfiumError`. W teście repozytorium `test_alias` sprawdzono dowiązanie twarde. Historia chroni istniejące pliki o nazwach wyników dopiero podczas zatwierdzenia. Nie ma gwarancji kompletności po zaniku zasilania, co instrukcja wyraźnie zaznacza.
- `Clean` (23–83) filtruje elementy i atrybuty, a `safe_style` dopuszcza wybrane wartości wyrównania i szerokości. `images` (155–181) dekoduje ścieżkę, sprawdza położenie po `resolve` i wywołuje `Image.verify`. W kontrolowanych próbach dwa odwołania poza katalog odmówione, dwa sieciowe zastąpione opisem w HTML i EPUB. Markdown nadal zawiera oryginalny URL. Zachowanie zewnętrznej przeglądarki MD leży poza zakresem. Sprawdzenie liczby wywołań `urlopen` nie stanowi monitoringu całego ruchu systemu.
- `vl_page` używa unikalnego katalogu predykcji, sprawdza ścieżkę względem niego i zapamiętuje hash ilustracji. `test_vl_temp_cleanup_after_error` obejmuje sprzątanie. Nie zmierzono zgodności różnych wariantów składni obrazów generowanych przez prawdziwy VL.
- `validate` (184–201) kontroluje CRC, kolejność i kompresję pierwszego wpisu, parsowanie XML i istnienie pozycji manifestu. Brakuje pełnej kontroli zwykłych kotwic, unikalności ID i relacji spine–manifest. Niezależny EPUBCheck uzupełnia te testy.
- `ocr_slownik.py` 48–158 ogranicza pobierane dane, sprawdza HTTPS, rozmiar elementu ZIP, próbkę treści oraz parę Hunspell. Dla odmian SJP limit wynosi 64 MB pobranego archiwum i 220 MB elementu przed rozpakowaniem. Sprawdzenie końcowego URL w `fetch_bytes` obejmuje schemat, dopuszczalny host SJP sprawdzany jest przed żądaniem. Pliki słowników i wagi mają oddzielną ścieżkę od instalacji paczek. `--model-revision` należy zmienić po ręcznej zmianie wag. Nie wykonywałem aktualizacji słowników ani pobierania modeli przez sieć.
- `render_page` zamyka stronę i bitmapę, `run_ocr_job` zamyka dokument i główny obraz także przy wyjątku. Drugi render 4,2× przechodzi przez tymczasowy PIL i macierze. `del model` oraz `gc.collect()` są na ścieżce powodzenia. `free_gpu_cache` (690–696) ignoruje wyjątki. Wywołanie dla VL po każdej przeliczonej stronie i dla Turbo co 20 stron GPU można sprawdzić w kodzie. Samo wywołanie nie dowodzi zwolnienia VRAM.
- `ready` czyta wskazany zakres przed pętlą. `pop` przenosi referencje do `pages`. Tekst całej książki, kolejne wyniki przekształceń, wszystkie sekcje XHTML i drzewa XML mieszczą się w pamięci na kolejnych etapach, częściowo równocześnie. HTML osadza obrazy jako base64. Wielkość ilustracji wpływa na szczyt pamięci również po zakończeniu OCR.


### Co zabezpieczają testy i co pozostało z wcześniejszych audytów

| Zestaw | Co rzeczywiście sprawdza | Najważniejsza brakująca asercja |
|---|---|---|
| `test_integracja.py` | Alias, częściowy zapis, brak obrazu, powtórzenie przypisów, flagi, błąd aktualizacji, filtr HTML | Wyjątek po skutecznej podmianie, błąd samego przywracania |
| `test_model.py` | Polskie akapity proste i pochylone, dwie szpalty, ilustracja i pusta strona | Porównanie pojedynczych liczb z obrazem i próba słabego kontrastu |
| `test_kroj.py` | Krój, indeksy, ogonki, odstępy. Test krótkiego tekstu 523–539 używa wspólnego wzorca | Powtórzenie tej samej próby przez serializację i odczyt stanu |
| `test_przypisy.py` | Kreska, ciąg dalszy, numerowanie, nieczytelne znaki, rok | Wykładnik obok prawdziwej noty o tym samym numerze i utrata drugiej linii |
| `test_uklad.py` | Tytuły, listy, szpalty, akapity, numery | Dwuczęściowy wiersz przy brzegu. Rozróżnić pojedyncze liczby od numeru strony |
| `test_dywizy.py` | Przeniesienia, łączniki, kod, wcięte komórki i eksport | Złożenia „mikro” i formy słownikowe z łącznikiem w obu kontekstach |
| `test_usuwanie.py` | Dopiski rozcięte, tabelaryczne, liczniki i powtórzenie bez OCR | Rok lub liczba należąca do zdania po frazie, ochrona komunikatu kontroli |
| `test_ksiazka.py` | Brud, ilustracja, odczyt pusty, ponowienie i użycie zakresu | Brak predykcji na bladym druku i niepełna komórka zapisana jako `ok` |
| `test_menu.py` | Polecenia, nawigacja, anulowanie, polecenia BAT | Wybór nowego źródła i W, porównanie opisu z argumentem po powrocie |
| `test_wydanie.py` i `epub_fixture.py` | Paczki, instalacja, ID karty, nawigacja, SVG i noty | Włączyć EPUBCheck do CI z negatywnym przypadkiem zwykłego linku |

**Weryfikacja historyczna.** W `regresja120.json` znajdują się identyfikatory prób, wartości oczekiwane i wynik. Dla v18 ponownie sprawdziłem konflikty wyjścia i izolację książek (J03–J05, J13–J16), tekst między notami i ponowną korektę (F07–F10, J11–J12), zakresy, metadane, błędną instalację i kody zakończenia (J07–J09, P04–P09), tabele z geometrią (V02–V05, V10–V14), odsyłacze i ilustracje (E01–E10), słowniki (D07–D15), GPU i fallback w symulacji (P01–P03, P10–P13, J17). Pierwotne przypadki przeszły. Nowe kontrprzykłady pokazują granice zabezpieczeń.

Dla v21 potwierdziłem wszystkie 18 dostarczonych prób algorytmicznych, w tym litery mylone ze strzałkami, pył, kolejność ramek, łamanie zdań, numer pod notą, wzory, nagłówki po notach, spis EPUB i pomijanie README. Dodatkowo wykryłem utrzymujące się trudności z nazwami i dywizami. Nie powtarzałem historycznych wielotysięcznych prób wszystkich krojów ani porównania prywatnej książki z dokumentacji wydania. Nie rozciągam pozytywnego wyniku 18 prób na wszystkie układy, licencje lub stan sprzętu GPU.


**Identyfikacja modeli.** SHA-256 lokalnych plików `inference.pdiparams`, obliczone na kopii użytej w badaniu. Nie są potwierdzeniem autentyczności względem wydawcy.

- PP-OCRv6_medium_det — `85218D2E3D98F5A21C58B4220627BE923A97AEE5DB3CC71F39536AB31AC53960`
- PP-OCRv6_medium_rec — `1B01C79A914587933F615569E75DE54F2E638EBB5D3F3B3C1B38C24EDE8C7319`

## 5. Macierz funkcjonalna i dowody

**Próba** oznacza lokalne wykonanie wskazanego kodu. **Symulacja** oznacza podmieniony element, np. odpowiedź modelu, awarię dysku lub okno. **Analiza** oznacza wniosek z kodu. „CI” to niezależny przebieg na GitHubie. W brakujących obszarach nie przyznaję statusu zaliczenia.

### B1. Wejście, profile i wznowienie

| Próba i wejście | Oczekiwano | Zaobserwowano | Status i dowód |
|---|---|---|---|
| 1a. BAT i Python na Windows | 3.12, następnie 3.11, sprawdzenie wersji | START sprawdza oba przez `py`, potem `python`. Program odrzuca złą wersję w `ocr_start.py` 164–166. Brak jawnej kontroli 64 bitów. Lokalnie 3.12 x64, oba warianty w CI | Częściowo, analiza BAT i próba, bez 32 bitów |
| 1b. Działający wskaźnik CPU, przerwanie smoke w nowym środowisku | Bez aktywacji nowego, poprzedni dostępny | Niezmienione bajty `cpu.json`, `active` zwraca poprzednią ścieżkę, niedokończony katalog usunięty | Zgodne, symulacja `active` i testy integracji. Nie sprawdza przerwania zapisu pobranych wag we współdzielonym magazynie |
| 2. AUTO, RTX3060Ti i RYZEN1700, `Łódź i książki ! próba.pdf`, dwa Enter | Ta sama pełna ścieżka w argumentach i strona 1 | Zgodność 3/3, `cpu`, 4 wątki, `--start 1 --end 1`, kod 0 | Zgodne do granicy uruchomienia silnika, `bat_trace.log`. Symulacja wyboru venv i rejestracja polecenia w kopii. Oddzielny pełny start AUTO przekroczył 420 s |
| 3a. Ten sam pięciostronicowy PDF, całość, 2–2, 2–4 | Całość 1–5. Osobne wyniki próby i zakresu | `ks.md`, `ks_str_2-2.md`, `ks_str_2-4.md`. Odpowiednio 5, 1, 3 strony we właściwej kolejności. Wszystkie trzy sumy pełnej publikacji zachowane | Zgodne, `fresh/one/range/same-full`. Model zastąpiony, fragmenty z cache |
| 3b. 4–3 oraz 1–6 z 5 | Odmowa przed predykcją | Dwa `ValueError`, zero wywołań odczytu strony | Zgodne, `inverse/over`. Dla całego PDF mającego jedną stronę 1–1 jest pełnym zakresem |
| 4a. Brak CUDA, Turbo i VL | Jawne zatrzymanie | Oba tryby zgłaszają brak urządzenia i sugerują CPU | Zgodne w symulacji `no-turbo/no-vl` |
| 4b. Turbo, GPU 1, `NotImplementedError` podczas predykcji, pięć stron | Ponowienie na CPU, strony niezdatne do wznowienia na GPU | Zmiana urządzenia, 5/5 wpisów `fallback` z CPU, ponowny start ładuje GPU od nowa. Informacja `[ok]` opisuje wynik odczytu na CPU, `fallback` opisuje przydatność cache | Zgodne w symulacji `gpu/gpu-repeat` |
| 4c. Turbo i zwykły `RuntimeError` | Nie ogłaszać sukcesu | Wyjątek, brak publikacji. Automatyczna zmiana tylko dla `NotImplementedError` z `predict`. VL nie ma tej ścieżki | Zgodne w symulacji `gpu-error` i analizie 971–995. Brak obietnicy uniwersalnego przełączenia |
| 5a. Przerwanie na stronie 3/5 | 1–2 gotowe, po restarcie odczyt 3–5, bez duplikatów | 2 JSON, brak finalnych plików. Wznowienie daje Alpha, Beta, Gamma, Delta, Omega. Zgodność reprezentacji MD, HTML, EPUB z nowym odczytem | Zgodne dla tekstu, `interrupt/cached/resume/same-text-formats`. Symulacja `KeyboardInterrupt` w `pp_page` |
| 5b. Podmiana JSON strony 3 na `{}`, zmiana rewizji, nowa zawartość PDF | Powtórzyć kolejno 1, 5, 5 stron | Wywołania [3], [1…5], [1…5]. W przyjętej wersji `SCHEMA = 23` | Zgodne, `corrupt/revision/new-pdf` |
| 5c. `ok/blank/unread` oraz niepełna tabela | Tylko poprawne i puste wznawiane bez odczytu | Stan 2 pusty, 3 ponowiony, 4 pominięty mimo znacznika. Lista 3, 4 w obu przebiegach | Błąd PROD-005, `states/status/states-repeat` |
| 5d. Dwie strony ze wspólnym wzorcem druku | Identyczna nota przy odtworzeniu strony 2 | Po wznowieniu cała nota pogrubiona | Błąd TECH-002, `style-resume` |
| 5e. VL z lokalną ilustracją i uszkodzenie obrazu po zapisie | Zachować grafikę i odrzucić uszkodzony wpis | Jeden zasób skopiowany, pierwszy odczyt zgodny, po uszkodzeniu `None` | Zgodne, symulacja `more.log → VL`, bez prawdziwej predykcji VL |
| 6a. POPRAW, MD z nazwiskami, mapą, notą i tabelą | Osobny wynik, poprawione słowo, zachowane dane | Kod 0, źródło zgodne, `Ranke i Amette` w środku zdania, `konsultowane` i 1947 w tabeli, jeden link i powrót, obraz `ok.png`, trzy pliki `_popr` | Zgodne, `bat_trace.log`. Prawdziwy korektor, środowisko podstawione |
| 6b. Początek zdania, blok kodu i wyjście `-o` poza katalog MD | Zachować nazwę, kod i działający obraz | Zmieniono dwie nazwy, treść przykładu potraktowano jak notę, brak obrazu przy kolejnym otwarciu przeniesionego MD | Błędy PROD-004, 007, 010 |
| 7a. Dwa adresy `https://dom.pl`, trzecia strona bez adresu, osobna pieczęć i zdanie | Usunąć adresy i odrębną pieczęć, pozostawić zdanie | Adres znaleziony na 2/3, brak pominięć tych dwóch adresów. Skasowano także przecinek. Zdanie „Autor opisuje druk próbny w zdaniu.” pozostaje | Częściowo, `phrase-url/phrase-seal` i `tests/test_usuwanie.py` |
| 7b. Rok po frazie, podobne adresy i nagłówki | Rozróżnić dane książki i dopisek | Zniknął rok. Znikają obie końcówki `autor/autok` i oba `Część 1/I`. Możliwe utożsamienie podobnych nazw przy tolerancji OCR | Błąd PROD-002 dla roku, pozostałe obserwacje `phrase-other/section` |
| 7c. Zmiana tekstu usuwanego z gotowej książki | Nie wymagać nowego rozpoznania | Lista fraz poza kluczem strony, ponowny skład z cache | Zgodne, `test_ksiazka_bez_ponownego_ocr` i `ocr_silnik.py` 955–958, 1021 |

### B2. Trzy formaty i bezpieczna publikacja

W kontroli `cross` użyłem jednego MD z dwoma poziomami tytułów, podrozdziałem, pogrubieniem, kursywą, ilustracją, komórką scaloną i notą końcową. Czwartą sekcję stanowią przypisy. Porównałem kolejność i znaczniki po przetworzeniu MD, treść `body` HTML oraz sekcje EPUB w porządku numerów. Niezależnie sprawdziłem NAV i NCX. Porównanie pomija zmienne UUID i datę OPF. MD interpretuję parserem programu, co ogranicza niezależność tej części próby.

| Wejście i oczekiwanie | MD | HTML | EPUB | Status i dowód |
|---|---|---|---|---|
| Część → Tekst → Tabela → Przypisy | h1, h2, h3, h2 | identycznie | 4 XHTML, identycznie | Zgodne, `cross` |
| Nagłówek tabeli zajmuje 2 kolumny, A, B | 1 th, 2 td | 1 th, 2 td | 1 th, 2 td | `colspan=2` zachowany 3/3 |
| Zamek pogrubiony, rzeka kursywą, 1 indeks | 1+1+1 | 1+1+1 | 1+1+1 | Zgodne logiczne znaczniki, bez pomiaru wyglądu |
| 1 ilustracja | względna | osadzona | 1 zasób manifestu | Zgodne na wejściu lokalnym |
| Znaczniki `fnref-1` i `fn-1` | po 1, oba kierunki | po 1, oba kierunki | `sec_0002` ↔ `sec_0004` | Zgodne, dodatkowo EPUBCheck |
| Spis treści | nie dotyczy | nie dotyczy | NAV 4/4, NCX 4/4 w tej samej kolejności | Zgodne, `cross` |
| Ręczny link do innej sekcji, definicja za nagłówkiem | linki zachowane | działają | błędny fragment i literalne `[Opis][a]` | Błąd PROD-009, `anchors/ref` |
| Dwa identyczne ID powinny zostać odrzucone | oba | oba | oba w jednej sekcji | Błąd PROD-009, `dup` |
| `../outside.png`, zakodowane kropki, HTTPS i adres bez protokołu | pliki wejściowe w izolacji | odmowa lub tekst alternatywny | brak obcych zasobów | Zgodne dla czterech wejść, `image/network` |

**Wymiana plików.** Każda próba dotyczy jednego kompletu trzech istniejących plików w kolejności MD, HTML, EPUB. W próbach awarii mają jednoznaczną zawartość `old` lub `new`. Oczekiwano starego kompletu przy niepowodzeniu i nowego przy sukcesie. Stan odczytano po wyjściu z `publication`. W każdym przypadku pozostało 0 katalogów `.ocr-*`. Historia w tabeli oznacza kopie pozostałe po operacji.

| Wymuszony stan | Wynik MD / HTML / EPUB | Historia | Blokada | Status i źródło |
|---|---|---|---|---|
| Brak obrazu | stare / stare / stare | brak | brak | Zgodne, `P-missing`, ValueError |
| Zajęta blokada | stare / stare / stare | brak | zastana zachowana | Zgodne, `P-lock`, FileExistsError |
| HTML otwarty do odczytu na Windows | stare / stare / stare | HTML, EPUB | usunięta | Zgodne, `P-busy`, PermissionError |
| Przerwanie przed wymianą HTML | stare / stare / stare | HTML, EPUB | usunięta | Zgodne, `P-interrupted` |
| Przerwanie tuż po wymianie HTML | stare / **nowe** / stare | HTML, EPUB | usunięta | Błąd TECH-001, `P-crash` |
| Dodatkowa odmowa odtworzenia MD | **nowe** / stare / stare | komplet | usunięta | Błąd TECH-001, `P-backup` |
| Długi katalog, nazwa PDF 71 lub 84 znaki | stare / stare / stare | błąd kopiowania | wyjście z procedury | TECH-004, `long.log`, osobny test dwóch zapisów |
| Brak błędu | nowe / nowe / nowe | komplet | usunięta | Zgodne, `P-normal` |

Przy udanym odtworzeniu MD jego kopia jest przeniesiona z historii na miejsce. Nie wyłączałem zasilania komputera. Symulacja wyjątku w rozpoznanym punkcie oraz odmowy zapisu dowodzi ryzyka bez awarii fizycznej. Próba z zastaną blokadą nie jest pełnym badaniem dwóch jednoczesnych procesów.

### B3. Stan konsoli i okno pliku

| Sterowanie i wejście | Oczekiwano | Obserwacja | Status i źródło |
|---|---|---|---|
| Konsola `pick`, Enter ×2 po przeciągnięciu PDF | Test strony 1 | Trzy profile dają te same właściwe argumenty na tym sprzęcie | Zgodne, `bat_trace` i `test_enter_passes_defaults_to_engine` |
| `choose_file`, numery, N, Enter, ścieżka, O | Wybrany plik, filtr rozszerzenia i pominięcie README | Testy obejmują pierwszą i drugą stronę listy, numer, błędne rozszerzenie i wklejenie. P odwraca przesunięcie w kodzie 217–224 | Próby i analiza, `tests/test_menu.py` 99–133. P tylko statycznie |
| `settings`, błędny zakres, W w edycji | Powrót bez częściowej zmiany | Zapis pary dopiero po przyjęciu obu granic | Zgodne, `test_range_validation_and_cancel_edit` i 280–293 |
| Zmiana pliku → W → ta sama funkcja | Stan zgodny z poleceniem | Stary plik na pierwszym ekranie, nowy w poleceniu | Błąd UI-FUNC-001, `menu-back` |
| Q przed instalacją oraz Q po anulowaniu wyboru | Bez instalacji i OCR | `Cancelled`, brak uruchomienia, test startu nie wywołuje `get_python` | Zgodne, `menu-cancel` i `test_cancel_before_installation` |
| Tkinter, anulowanie okna | Powrót do wyboru, zwolnienie okna | Atrapa `askopenfilename` zwraca pusty tekst, `destroy` raz, następnie Q | Zgodne w symulacji, `menu-cancel`. Fizyczne okno niebadane |
| Brak Tkinter i wklejenie ścieżki | Kontynuacja bez okna | Komunikat o braku okna, potem prawidłowy `--run style.pdf` | Zgodne w symulacji, `menu-missing` |
| Tryb, karta, przypisy, korekta, dopisek | Turbo, karta 0, koniec, korekta wyłączona, pieczęć | `--mode turbo --gpu-index 0 --footnotes end --no-dict --no-heuristics --remove-text=Pieczęć` | Zgodne dla argumentów, `menu-mode`. Brak rzeczywistej karty |
| Postęp, strona, ETA i wznowienie | Zgodność numerów i liczby przetworzeń | Wznowiono 3–5, 1–2 pominięte. Dla 2–4 licznik pokazuje 2/4, 3/4, 4/4 według numeracji PDF. ETA nie walidowałem jako prognozy | Numery zgodne, `resume/range` |
| Lista kontroli i końcowy sukces | Widoczne znaczniki i komplet wyników | Rozbieżność po usunięciu znacznika. Błędy publikacji nie dochodzą do `GOTOWE`. Pusty wydruk może jednak uzyskać sukces | Błędy UI-FUNC-002 i PROD-011 |
| Koniec wejścia w wyborze AUTO i FIX | Kod 130 według instrukcji s. 7 | Kody 130 i 1, brak uruchomienia, wejścia bez zmian | Niezgodność UI-FUNC-003, `eof.log` |
| Przerwanie w trakcie pracy | Częściowy stan gotowy do wznowienia | `KeyboardInterrupt` w pętli zachował ukończone strony. Fizyczny Ctrl+C podczas predykcji natywnej i zamknięcie terminala niebadane | Symulacja `interrupt`, analiza kodów 130 |
| Odświeżanie i współbieżność | Oddzielić oczekiwanie od błędu | `input` czeka synchronicznie. Dialog jest niszczony przed startem, podproces jest oczekiwany synchronicznie. Wykryte urządzenia i lista plików nie są ciągle odświeżane | Analiza `ocr_menu.py` 135–182, 190–244, 401–439. Równoczesna zmiana sprzętu lub plików niebadana |

Aplikacja nie ma innych formularzy graficznych, własnego wątku przetwarzania widoku, przycisku stop, panelu odświeżania ani widoków XAML. Ich ocena nie ma zastosowania. Nie przypisuję problemom czasu startu `cmd.exe` statusu zawieszenia konsoli.

## 6. Ustalenia i proponowane poprawki

Numery wierszy odnoszą się do `30b830c56fe641c35c9825fe9edb3ff701852acf`. Pełne wejścia i wyjścia są w skryptach i logach w katalogu `dowody`. S oznacza zmianę lokalną, M zmianę obejmującą kilka funkcji i testy integracji, L zmianę protokołu lub reprezentacji. Fragmenty poprawek są propozycjami do wdrożenia w osobnej gałęzi. Nie uruchamiałem ich jako zmian w badanym kodzie.

### 🔴 TECH-001 · Po przerwaniu mogą pozostać pliki z dwóch wydań

**`ocr_storage.py` 111–147, `publication` · pewność wysoka · L.** Po pełnym przygotowaniu zestawu trzy operacje `replace` wykonują się kolejno. Lista `replaced` rośnie dopiero po powrocie z operacji. Po udanej wymianie HTML, ale przed zapisaniem informacji o niej, przerwanie przywraca tylko MD. `finally` usuwa blokadę. W drugiej próbie nieudany rollback pozostawia już wymieniony MD i stare HTML/EPUB. W obu próbach błąd propaguje się do wywołującego. Nie wykazałem fałszywego komunikatu sukcesu.

**Odtworzenie i dowód.** `scenarios.py → publication`, P-crash wykonuje prawdziwy `os.replace` dla HTML, po czym zgłasza `KeyboardInterrupt` w kontrolowanym punkcie. Na dysku pozostało `stary / nowy / stary`. P-backup odmawia wymiany HTML i odtworzenia MD, wynik `nowy / stary / stary`. Przed wymianą drugiego wyniku zwykły wyjątek i zajęty plik są obsłużone poprawnie. W pierwszej awarii ręczne odtworzenie pozostaje możliwe przez kopię HTML w historii. Dostępność kopii nie zapobiega wystawieniu mieszanego zestawu.

**Poprawka.** Przed pierwszą zmianą zapisać atomowo dziennik z listą celów, ich pierwotną obecnością i sumami obu wersji. Na wyjątek porównać wszystkie trzy cele, także bieżący, ze stanem zapisanym przed operacją. Odtwarzać z kopii przez `atomic(dst, backup.read_bytes())` lub strumieniowo przez plik tymczasowy. Nie zużywać kopii z historii. Po niepełnym odtworzeniu pozostawić dziennik, odmówić następnego zatwierdzenia do czasu odzyskania i podać ścieżkę odzyskiwania. Trzy osobne nazwy nie dają atomowego odczytu całej trójki przez obcy proces. Dla tej gwarancji udostępniać wersjonowany katalog przez pojedynczy wskaźnik.

**Test i odbiór.** Dla 0–3 istniejących wyników wymusić wyjątek przed i po każdej wymianie oraz przy odtwarzaniu. Po odzyskaniu 3/3 sumy stare albo 3/3 nowe, przy braku możliwości odzyskania trwały stan błędu i komplet kopii. Nigdy sukces w stanie częściowym.

### 🔴 PROD-001 · Liczba będąca częścią wiersza znika przy górnym marginesie

**`ocr_uklad.py` 939–954, 1025–1032, `assemble_page_markdown` · pewność wysoka · M.** Pierwszy filtr kasuje samodzielną ramkę z liczbą z górnych 10% lub dolnych 7% strony, zanim pogrupuje ramki w wiersze. Działa na pojedynczej stronie. Fallback z 952–953 pomaga wyłącznie po usunięciu całego tekstu bez innych bloków. Późniejsze szukanie ciągu co najmniej trzech pagin w `ocr_text.py` 388–413 dostaje już niepełną stronę.

**Odtworzenie i dowód.** `number` w `scenarios.log` oraz `more.log` (potwierdzony brak we wszystkich trzech plikach), wysokość 1000, ramki `Liczba uczestników` i `47` przy y=45 oraz `Koniec.` przy y=350. Wynik `Liczba uczestników Koniec.`. Brak znacznika kontroli, a treść jest niepusta. Utrata powstaje w składzie przed słownikiem. Nie wynika z pomyłki modelu przy odczytaniu cyfry.

**Poprawka.** Usunąć wstępne odrzucanie pojedynczych ramek. Najpierw `group_rows`. Liczbę z wiersza zawierającego tekst zawsze zostawić. Samotne liczby brzegowe przenosić jako kandydatów z pozycją do `remove_page_numbers`. Dla jednej strony i bez serii zachować wartość. Zaktualizować testy `test_numer_pod_tekstem` i `test_numer_tuz_pod_tekstem`, które oczekują usunięcia niektórych pojedynczych liczb.

**Test i odbiór.** Powtórzyć wejście dla górnego i dolnego marginesu oraz strony z przypisami. We wszystkich eksportach dokładnie jedno `47`. Ciąg 7, 8, 9 stojący osobno w tym samym miejscu usunięty 3/3.

### 🔴 PROD-002 · Usuwanie dopisku kasuje rok należący do zdania

**`ocr_text.py` 420, 525–529 i 538–580, `_blank`, `remove_repeated` · pewność wysoka · M.** Wystarczy zlecić usunięcie `Wydano w roku` na pojedynczej stronie `Wydano w roku 1945.` z następnym akapitem `OK.`. Po próbnym wycięciu reszta spełnia `NUMBER_ONLY`. Za paginę uchodzi również czterocyfrowy rok z kropką. Program usuwa cały akapit, chociaż nie ma serii trzech stron. Podobnie `Druk próbny 1945`. `remove_phrases` raportuje dopasowanie, po czym `finalize` otrzymuje tekst bez daty. Oczekiwane zachowanie wynika z sekcji „Usuwanie powtarzanego tekstu” w `CZYTAJ_MNIE.txt`. Nowy podręcznik na s. 6 ostrzega o ryzyku usunięcia poprawnych wystąpień frazy. Tutaj razem z frazą ginie również niewskazana wartość 1945.

**Dowód.** `phrase-stamp` → `["OK."]`, licznik 1. `phrase-seal` zachowuje podobne zdanie w środku akapitu. W próbie `phrase-other` dopasowanie rozmyte usuwa też drugi, podobny adres. Ostatni przypadek jest kosztem deklarowanej tolerancji OCR i nie został policzony jako osobny defekt.

**Poprawka.** Rozdzielić kryterium pustego bloku od wykrywania paginy. Po usunięciu HTML uznawać za pusty tylko blok bez znaków alfanumerycznych. Dopuścić opcjonalną liczbę wyłącznie przy potwierdzonym numerze strony lub znaczniku paginy z OCR. W korekcie MD bez geometrii nie usuwać liczby z dopiskiem automatycznie.

**Test i odbiór.** Osobne przypadki dla roku 1945, wyniku 47, potwierdzonej paginy i samodzielnego stempla. Dwa zdania zachowane w całości, dwie rzeczywiste adnotacje usunięte. Zera fałszywych skasowań na tym zestawie.

### 🔴 PROD-003 · Tytuły kolejnych tomów są brane za żywą paginę

**`ocr_text.py` 345–385, `remove_running_heads`, wywołanie `ocr_silnik.py` 914–915 · pewność wysoka dla podanego układu · M.** Trzy pierwsze akapity `### Tom 1`, `### Tom 2`, `### Tom 3` i treść poniżej. Klucz staje się parą wspólnego tekstu i stałej różnicy liczby względem indeksu strony. Lista wyjątków uwzględnia m.in. rozdziały i lekcje, pomija tomy. Pozostaje tylko `Tom 1`. W ścieżce PDF z regułami usunięty nagłówek nie trafi również do spisu. Ponowna korekta MD z `merge=False` nie uruchamia tego filtra.

**Dowód.** `headers` w logu prób pokazuje 1/3 zachowanych tytułów. W `more.log` potwierdzono brak dwóch tytułów we wszystkich trzech plikach. To kontrolowane strony wejściowe składu, bez oceny prawdopodobieństwa takiej sekwencji w typowej książce.

**Poprawka.** Doraźnie rozszerzyć wzorzec z wiersza 358 o `tom\b|zeszyt\b|moduł\b`. Docelowo usuwać numerowaną paginę dopiero przy dowodzie z geometrii lub niezależnym potwierdzeniu numeru strony. W braku tych danych zachować różne tytuły.

**Test i odbiór.** Trzy tytuły tomów obecne 3/3 w MD, HTML, NAV i NCX. Powtarzalny identyczny nagłówek oraz naprzemienne autor/tytuł nadal redukowane zgodnie z próbami v21.

### 🔴 PROD-004 · Ponowna korekta zmienia przykład kodu w sekcję przypisów

**`ocr_text.py` 191–238, `split_page` i 241–303, `link_notes`, `ocr_silnik.py` 917, 1030–1041 · pewność wysoka · M.** Plik MD zawiera blok `~~~txt`, w nim literalny wiersz `## Przypisy` i `1 Przykład kodu.`, następnie `~~~`. Nawet przy `--no-dict --no-heuristics` powstaje sekcja przypisów, znika literalny nagłówek, a końcowy ogranicznik trafia do treści noty. Źródło pozostaje zachowane. Uszkodzone zostają treść i struktura publikacji we wszystkich trzech formatach.

**Dowód.** `code` w logu pokazuje wynik `~~~txt … <aside …>Przykład kodu. … ~~~</aside>`. `indent` pokazuje dodatkowo usunięcie czterech spacji pierwszego wiersza. Ochrona w `transform` nie obejmuje rozdzielania przypisów, które korzysta z wyszukiwania po pełnym tekście oraz `strip()`.

**Poprawka.** W korekcie gotowego MD zamaskować kompletne bloki kodu wydzielone przez `lines` przed `restore`, rozpoznawaniem not i pozostałymi operacjami. Przechować ich oryginalne wcięcie i odtworzyć przed zapisem. W `split_sections.flush` usuwać tylko zewnętrzne znaki końca wiersza. Przy wykrywaniu sekcji i odsyłaczy uwzględniać wyłącznie niechronione zakresy.

**Test i odbiór.** Blok z tyldami, blok z grawisami i kod wcięty na początku dokumentu, każdy przy obu trybach przypisów. Poza normalizacją końca linii zawartość kodu identyczna 6/6, w HTML i EPUB elementy `pre/code`, zero pozornych przypisów.

### 🔴 PROD-011 · Wyblakła treść może zostać trwale zapisana jako pusta strona

**`ocr_obraz.py` 40–62, `has_visible_content`, `ocr_silnik.py` 834–841 i 998–1013 · pewność wysoka dla braku detekcji, częstość na modelu nieznana · M.** Jedna strona PDF, tekst „Ważny zapis.” 45 px, poziom szarości 209 na białym tle. Podstawiony detektor nie zwraca ramek. Ten sam bezwzględny próg poniżej 180 w obu kontrolach widoczności nie widzi druku. `review` pozostaje puste, wobec czego zabezpieczenie przed pustą książką nie działa.

**Dowód.** `more.log → faint`. Pełny przebieg z rzeczywistym PDFium, `pp_page` i eksportami, tylko `predict` zwraca pustą listę. Checkpoint `blank`, zero ostrzeżeń, „GOTOWE”, MD i treść HTML puste, EPUB zawiera „(brak tekstu)”. `Checkpoints.read` akceptuje `blank` i pusty tekst. Nie twierdzę, że PaddleOCR zawsze pominie ten napis. Test wykazuje skutek przy braku detekcji.

**Poprawka.** Przy pustym wyniku porównać obecną maskę z maską opartą na lokalnym tle i kontraście. Zastosować istniejące odrzucanie pyłu oraz cieni i analizę grup liter również bez ramek detektora. Jeśli co najmniej jedna wiarygodna maska wskazuje tekst, zachować `unread`. Unieważnić wcześniejsze puste strony po zmianie reguły.

**Test i odbiór.** Dla druku na poziomach 170, 190, 209 przy pustej predykcji brak stanu `blank`. W książce wielostronicowej znacznik i numer, dla jedynej nieodczytanej strony jawny błąd bez publikacji. Kontrole czystego papieru, pyłu i cienia pozostają puste.

### 🟠 TECH-002 · Wznowienie zmienia pogrubienie nawet przy identycznej geometrii

**`ocr_silnik.py` 959–970 i 997, `ocr_kroj.py` 808–825 i 969–987, `ocr_storage.py` 86–108 · pewność wysoka · M.** `book` zawiera miary z wcześniej przeliczonych stron. Odczyt gotowej strony z pamięci nie odtwarza tych miar. Krótki tekst ma wtedy inny próg. Wcześniejszy odczyt wyłącznie fragmentu może też utrwalić decyzję podjętą bez kontekstu.

**Odtworzenie i dowód.** `style-resume`. Dwie strony, kontrolowane ramki z `test_kroj.druk`. Po siedmiu wierszach Arial wzorzec wynosi 0,20911. Krótki opis bibliograficzny o rozmiarze 22 px jest zwykły. Uszkodzenie tylko JSON strony 2 i wznowienie daje `**Kowalczyk, Zarys hydrologii, Warszawa 1958, s. 41.**`. Litery pozostały identyczne. To próba klasyfikatora i rzeczywistego mechanizmu wznowienia z podstawionym odczytem.

**Poprawka.** Zapisywać w JSON obok tekstu miary grubości dodane na stronie oraz identyfikator wejściowego kontekstu. Przy trafieniu odtworzyć miary w kolejności stron. Przy innym kontekście powtórzyć klasyfikację z zapisanych cech lub unieważnić zależną stronę. Zmienić `SCHEMA`. Alternatywą jest klasyfikowanie po zebraniu pomiarów całej książki.

**Test i odbiór.** Pełny przebieg, usunięcie stanu strony 2, przerwanie po stronie 1 i wariant zakres → książka. Taka sama kolejność tekstu i identyczny zestaw wyróżnionych wyrazów we wszystkich czterech próbach.

### 🟠 TECH-003 · Brak budżetu dla rozmiaru rastra i liczby wariantów korekty

**`ocr_silnik.py` 723–726, 781–786, 979 oraz `ocr_kroj.py` 552–567, `render_page` i `resolve_tails` · pewność wysoka co do kosztu, nie wywoływałem awarii pamięci · M.** Dwa miejsca wymagają niezależnych limitów. Wymiary z PDF są skalowane przed utworzeniem bitmapy bez aplikacyjnego limitu pikseli. Obrazy pomocnicze i macierze zwiększają koszt. Osobno `combinations` sprawdza do 2ⁿ−1 podzbiorów dla n potencjalnych ogonków w słowie.

**Dowód.** Tabela renderów i `scale.log → tails`. Dla 4, 8, 12 znaczników w kontrolowanym słowie, przy funkcji zawsze odrzucającej, wykonano 43, 1271, 28 659 wywołań sprawdzenia słowa. To pomiar funkcji z gotowymi znacznikami, bez dowodu ich naturalnego występowania w takim zagęszczeniu.

**Poprawka.** Przed `page.render` obliczyć `ceil(width * scale) * ceil(height * scale)` z `page.get_size()`. Dla wartości powyżej konfigurowalnego limitu ograniczyć skalę i jawnie odnotować zmianę lub odmówić odczytu bez publikacji. Dotyczy też 4,2×. W `restore_word` powyżej np. ośmiu miejsc zwrócić odznaczony oryginał z ostrzeżeniem, ograniczyć łączną liczbę wywołań słownika i zapamiętać rozpatrzone warianty.

**Test i odbiór.** Wstawić symulator strony, który rejestruje rozmiar przed alokacją. Żaden render nie przekracza przyjętego limitu. Dla 12 oznaczeń maksymalnie 2048 sprawdzeń i brak utraty liter. Wartości są propozycją kryterium odbioru.

### 🟠 PROD-005 · Strona z nieodczytaną tabelą jest uznana za gotową

**`ocr_silnik.py` 787–793, 998–1013 i 1024–1026, `run_ocr_job`, `ocr_text.py` 23 oraz `ocr_storage.py` 92–100 · pewność wysoka · S.** Lista kontrolna rozpoznaje trzy odmiany znacznika, lecz `state` sprawdza tylko literalną notę o całej stronie. Niepełna tabela staje się `ok`. Wznowienie ponownie wyświetla ostrzeżenie, ale nie ponawia odczytu.

**Dowód.** `states` i `states-repeat`, pięć stron z podstawionym wynikiem `pp_page`. Na stronie 3 znacznik strony, na 4 `[komórka do sprawdzenia]`. Lista 3, 4 jest prawdziwa. W JSON strony 4 jest `ok`, po restarcie `[POMINIĘTO] 4/5`. `--refresh` wymusza odczyt, lecz zwykłe wznowienie nie spełnia instrukcji.

**Poprawka.** Przyjąć `state = "unread" if ocr_text.REVIEW.search(raw) else "ok" if raw.strip() else "blank"`. Odrzucać także stare wpisy `ok` zawierające którykolwiek z trzech znaczników lub podnieść wersję schematu. Nadal zapisywać `fallback` po zmianie urządzenia.

**Test i odbiór.** Powtórzyć z obiema wersjami znacznika tabeli. Przy następnym wywołaniu odczytane dokładnie 3 i 4. Po udanym odczycie żadnej z nich na liście kontroli.

### 🟠 PROD-006 · Przypis może wskazywać wykładnik lub usuwać znak interpunkcyjny

**`ocr_text.py` 169–188, `inject`, wywołanie 274–285 oraz `ocr_noty.py` 119–126 · pewność wysoka · M.** W tekście `Pole wynosi 5 m<sup>2</sup>. Zobacz opis2.` z notą nr 2 pierwszy wzorzec wygrywa bez oceny kontekstu. Link ląduje na wykładniku metra kwadratowego. `opis2` zostaje bez linku. W `Powiedział „tak”, 1 a potem wyszedł.` dopasowanie obejmuje przecinek, który znika w wyniku. Oba cele mogą formalnie istnieć, więc walidacja EPUB nie rozpozna pomyłki.

**Dowód.** `exponent` i `punct`. Właściwe powiązanie w próbie z wykładnikiem 0/1. W kontrolnej parze stron `continued` 2/2 odsyłaczy i 2/2 powrotów poprawne, kontynuacja dołączona jednokrotnie. Przy przecinku właściwa nota została wybrana, naruszona interpunkcja.

**Poprawka.** Zebrać kandydatów, odrzucić wykładnik po liczbie i jednostce powierzchni/objętości, chronić istniejące pary. Dla nierozstrzygalnego wyboru zostawić numer i oznaczyć miejsce. Przy końcowym wariancie zamieniać tylko grupę cyfr, zachować sąsiednią interpunkcję. Tę samą zasadę stosować przy uzgadnianiu indeksów.

**Test i odbiór.** Odsyłacz po `opis`, nienaruszone `m²` i przecinek, brak fałszywych par. W dwóch trybach położenia przypisów wszystkie wygenerowane odsyłacze i powroty prowadzą do właściwych miejsc.

### 🟠 PROD-007 · Słownik zmienia nazwisko na początku zdania

**`ocr_slownik.py` 433–451 i 453–481, `_looks_like_name` i `correct_markdown` · pewność wysoka · M.** Ochrona wymaga litery lub przecinka przed nazwą. W pierwszym wyrazie akapitu warunek nie zachodzi. `Ranke opisał historię Europy.` przechodzi w `Rankę opisał historię Europy.`, `Amette` w `Anettę`. W środku zdania te same nazwiska zostały zachowane. Uszkodzenie pochodzi z korekty gotowego tekstu. Dokumentacja v22 ogranicza obietnicę ochrony do środka zdań, ryzyko w książce pozostaje.

**Dowód.** `scale.log → names`, sześć pozycji nazw własnych w czterech zdaniach, zachowane 4/6, w tym 2/2 wymyślonych wyrazów poza słownikiem. Nie jest to oszacowanie dla wszystkich nazwisk.

**Poprawka.** Na granicy zdania odrzucić zamianę słowa rozpoczynającego się wielką literą na inne imię bez potwierdzenia w korpusie. Zachować formę źródłową przy niejednoznacznej zmianie fleksji nazwy. Wprowadzić test dla nazwy na początku, w środku i po znaczniku formatowania, z kontrolą typowych błędów OCR.

**Test i odbiór.** Sześć nazw identycznych ze wzorcem, `przelożony1` nadal poprawione, bez regresji zestawu v21.

### 🟠 PROD-008 · Dwa typy połączeń wyrazów nadal są rozstrzygane odwrotnie

**`ocr_text.py` 99–125, `resolve_breaks` i `ocr_reguly.py` 172–194, `unwrap_cross_page_paragraphs` · pewność wysoka · S.** Przy niejednoznacznym łączeniu reguła złożenia z końcówką „o” zachowuje dywiz, a reguła nazwy zaczynającej się wielką literą potrafi go usunąć za wcześnie.

**Dowód.** `scale.log → join`, pięć par po dwie strony. `mikro- / czujnik` → `mikro-czujnik`, `Ping- / pong` → `Pingpong`. Poprawne `proces`, `przełożony-podwładny` i `Bielsko-Biała` dają 3/5. W tej samej wersji słowo `Ping-pong` podane bez podziału pozostaje poprawne. To znane ograniczenia z audytu v21.

**Poprawka.** Przed regułą nazwy zwrócić potwierdzony wariant z łącznikiem, jeżeli forma łączna nie jest hasłem. Dodać kontrolowaną parę `ping-pong` oraz preferencję dla łącznej pisowni `mikro` z potwierdzonym rzeczownikiem. Zachować oryginalną wielkość liter. Nie wprowadzać globalnego sklejania wszystkich złożeń na „o”.

**Test i odbiór.** Pięć par w środku strony i na jej granicy, 10/10 poprawnych połączeń oraz dotychczasowe próby dywizów bez pogorszenia.

### 🟠 PROD-009 · Zwykłe odsyłacze nie przeżywają podziału EPUB na rozdziały

**`ocr_silnik.py` 487–489 i 557–586, `save_epub`, `ocr_export.py` 110–124 i 184–201, `split_sections`, `validate` · pewność wysoka · M.** Każda sekcja jest renderowana samodzielnie. Tylko numeryczne identyfikatory `fn-` i `fnref-` są przenoszone między plikami. Walidator sprawdza wąski podzbiór celów i gubi informację o powtórzeniach przez użycie zbioru.

**Odtworzenie i dowód.** `anchors`, odnośnik `[Opis](#opis)` w pierwszej sekcji, `<p id="opis">` w drugiej. HTML działa. EPUB pozostawia `#opis` w `sec_0001.xhtml`, cel znajduje się w `sec_0002.xhtml`. `ref`, definicja `[a]: https://example.org` w następnym rozdziale. HTML zawiera działający link, EPUB wyświetla literalnie `[Opis][a]`. `dup`, dwa `id="abc"` w jednej sekcji przyjęte przez wbudowaną kontrolę. Każda publikacja powstała bez wyjątku. Niezależny EPUBCheck zwrócił RSC-012 dla `anchors_popr.epub` i dwa wystąpienia RSC-005 dla `dup_popr.epub`.

**Poprawka.** Renderować raz z tablicą definicji całego dokumentu, następnie dzielić powstałe drzewo w punktach odpowiadających sekcjom. Przed zapisem utworzyć mapę wszystkich unikalnych ID i przepisać lokalne `href` względem pliku źródła. Dla duplikatu, brakującego celu lub błędnej pozycji spine zgłosić błąd przed `publication`. Odsyłacze sieciowe traktować jako linki bez pobierania.

**Test i odbiór.** Dwa rozdziały w obu kierunkach, definicja po użyciu, ręczna kotwica i zdublowane ID. Wszystkie odwołania rozwiązane dokładnie raz, duplikat odrzucony z zachowaniem poprzedniej publikacji, EPUBCheck bez błędów dla poprawnych wejść.

### 🟠 PROD-010 · Korekta do innego katalogu zostawia MD bez ilustracji

**`ocr_silnik.py` 1030–1041, `run_fix_existing_file` oraz 927–930, `finalize` · pewność wysoka · M.** Wejście `book.md` z `![Mapa](assets/map.png)`, cel `-o other/out.md`. HTML i EPUB osadzają obraz z katalogu wejścia. MD zachowuje adres, który od tej pory wskazuje w inne miejsce. Ponowne uruchomienie na wyniku zgłasza brak lokalnej ilustracji. Jest to problem ścieżki CLI, a nie domyślnej nazwy BAT.

**Dowód.** `moved` daje `true, false, true` dla istnienia celu, istnienia obrazu pod nowym adresem i zachowania starego odwołania. `moved-again` kończy się błędem. Nie stwierdzono nadpisania obrazu.

**Poprawka.** Przy różnych katalogach skopiować zatwierdzone obrazy do katalogu zasobów obok wyniku, z nazwami według treści. Przepisać adresy w MD, również w `<img>`, i z tej samej wersji wygenerować oba pozostałe formaty. Do wdrożenia pełnej obsługi można bezpiecznie odrzucić taki cel przed zapisem, z komunikatem o ograniczeniu. Sam względny adres z `..` nie wystarcza z uwagi na kontrolę katalogu.

**Test i odbiór.** Druga korekta z nowego katalogu kończy się sukcesem, suma obrazu zgodna z oryginałem w każdym formacie. Przy błędzie kopiowania żaden plik wydania się nie zmienia.

### 🟠 UI-FUNC-001 · Po W menu podaje inny plik niż zapisany dla zadania

**`ocr_menu.py` 381–382 i 401–439, `settings`, `prepare` · pewność wysoka · S.** Uruchomienie z `ks.pdf` → Enter → 1 → zmiana na `style.pdf` → W. Ekran wyboru funkcji nadal mówi „Wybrany plik · ks.pdf”. Enter przywraca zadanie ze `style.pdf` i dopiero podsumowanie pokazuje właściwy plik. Następny Enter wysyła `--run style.pdf`. Nie stwierdzono automatycznego uruchomienia bez zatwierdzenia.

**Dowód.** `menu-back` zawiera oba wskazania oraz rzeczywisty wynik `Job.command`. Źródłem rozbieżności jest `given` w nagłówku i odrębne `jobs[default].source` w zadaniu. Ocena dotyczy tylko zgodności stanu.

**Poprawka.** Przed `ui.pick` obliczyć `selected = jobs[default].source if default in jobs else given` i z niego budować informację dla bieżącego wyboru. Po zmianie funkcji każdorazowo pokazać ścieżkę jej zadania przed wykonaniem. Nie mieszać źródeł MD i PDF.

**Test i odbiór.** Powtórzyć sekwencję dla testu, pełnej książki, zakresu i korekty. Ścieżka w menu dla wybranej funkcji, podsumowanie oraz argument silnika zgodne 4/4. Po Q liczba uruchomień silnika równa 0.

### 🟠 UI-FUNC-002 · Komunikat obiecuje znacznik, którego już nie ma

**`ocr_silnik.py` 1011–1026, `run_ocr_job` i `remove_phrases` · pewność wysoka, wąski warunek · S.** Lista powstaje na surowych stronach. Wskazanie do usunięcia tekstu `[Strona 5 wymaga sprawdzenia na skanie]` w próbie pięciostronicowej kasuje znacznik. Po zapisie konsola zapewnia „Miejsca oznaczono w tekście”. Strona 5 jest na liście, w wyniku brak wskazanego miejsca.

**Dowód.** `review` w `scenarios.log`, cztery poprawne akapity i brak znacznika w końcowym MD, przy zachowanym stanie `unread`. Ponowienie jest możliwe.

**Poprawka.** Przechowywać oznaczenia poza edytowalnymi fragmentami tekstu lub maskować je przed usuwaniem. Przed komunikatem porównać listę z finalną reprezentacją. Zachować ostrzeżenie o stronie, nawet jeśli oznaczenia brakuje.

**Test i odbiór.** Dla strony, tabeli i komórki z usuwaniem i bez usuwania 6/6 zgodnych komunikatów. Żadna strona do kontroli nie znika z raportu.

### 🟠 PROD-012 · Nieodczytana linia w częściowo rozpoznanym przypisie nie trafia do kolejki kontroli

**`ocr_silnik.py` 729–762, 806–822 i 828–830, `read_missed` i `pp_page` · pewność wysoka dla przekazania stanu · S.** W strefie przypisu `read_missed(...)[0]` zachowuje tylko znalezione linie. Druga lista, zawierająca miejsca nadal nieodczytane, ginie. Jeżeli jest choć jedna linia noty, strefa zostaje zamaskowana w korpusie. Dla tekstu głównego obie listy są obsługiwane. Oryginalna funkcja emituje ostrzeżenie w czasie odczytu, dlatego nie klasyfikuję sytuacji jako całkowicie cichej.

**Dowód.** `more.log → lostline`, jedna syntetyczna strona, kontrolowane położenie kreski, pierwszy wiersz i odpowiedź funkcji ponownego odczytu z jednym nieudanym obszarem. Stan `ok`, jeden działający odsyłacz, brak znacznika i brak końcowej listy kontroli. Test sprawdza obsługę sygnału, nie skuteczność detektora.

**Poprawka.** Zastąpić indeksowanie przez `extra_note, missed_note = read_missed(padded, found, predict, page_no)` i `found.extend(extra_note)`. Po przyjęciu strefy z brakami dopisać `(fy - 1, ocr_text.review_note(page_no))` do `blocks` jeden raz na stronę. Nie umieszczać znacznika w numerze noty.

**Test i odbiór.** Gdy brakuje drugiego wiersza, stan `unread`, jedno ostrzeżenie w treści i na liście oraz powtórzenie strony przy wznowieniu. Po uzupełnieniu tekstu jeden odsyłacz i pełna nota, bez znacznika.

### 🟠 TECH-004 · Długa ścieżka blokuje drugą publikację podczas tworzenia historii

**`ocr_storage.py` 126–132, `publication`, `tests/test_wydanie.py` 132–165 · pewność wysoka na zbadanym Windows · M.** Nazwa wyniku występuje w nazwie katalogu roboczego i ponownie w nazwie kopii. W pierwszym zapisie bez poprzedniego kompletu program nie wykonuje tego kopiowania. Przy kolejnej publikacji `shutil.copy2` zwraca `FileNotFoundError [WinError 3]` na wywołaniu `CopyFile2`. Poprzednie pliki pozostały nienaruszone, pracy nie można opublikować pod tą samą nazwą.

**Odtworzenie i dowód.** `algo.log`, jedyny błąd w izolowanym przebiegu algorytmicznym, w teście profilu VL. Test zakłada katalog długości 41 znaków przy sprawdzaniu końcowych długości ścieżek, ale wcześniej wykonuje rzeczywiste kopiowanie we wskazanym TEMP. Powtórzenie przy domyślnym TEMP długości 40 znaków, przed dołączeniem nazwy losowego katalogu, przeszło. `long.log` izoluje tę samą funkcję dla nazwy CPU, katalog długości 79 znaków. Dla odpowiednika nazwy PDF 44 znaki maksymalna ścieżka historii HTML ma 212 znaków, oba zapisy udane. Dla 71 i 84 znaków są to 266 i 292 znaki, drugi zapis kończy się błędem w obu przypadkach. Zawartość 3/3 plików nadal pochodzi z pierwszego zapisu. Nie ustalałem dokładnego progu na innych wersjach Windows.

**Poprawka.** W `publication` przechowywać w obrębie już unikalnego folderu historii krótkie nazwy `wynik.md`, `wynik.html` i `wynik.epub`. W dzienniku zapisać mapę nazw. Przy tworzeniu i odtwarzaniu używać tego samego wyrażenia `history / ("wynik" + dst.suffix)`. Przy migracji zachować odczyt starych nazw. Przed inferencją sprawdzić, czy można utworzyć również najdłuższą ścieżkę roboczą. W razie ograniczeń dać możliwość krótszego celu.

**Test i odbiór.** Dla wszystkich trzech nazw po dwie udane publikacje w katalogu 79-znakowym, nowy komplet 3/3 i stary komplet 3/3 w historii, bez pozostawionej blokady. Dodać sprawdzenie pełnej, rzeczywiście użytej ścieżki zamiast zastępowania jej prefiksu liczbą 41.

### 🟢 UI-FUNC-003 · Koniec wejścia w trybie korekty daje inny kod wyjścia niż w menu

**`ocr_start.py` 136–140, 184–200, 209–219, `choice` i `main` · pewność wysoka · S.** Strona 7 dodanej instrukcji przypisuje kod 130 do końca wejścia w trakcie wyboru. Przy pustym stdin `auto` kończy się kodem 130. Przy `fix` ze wskazanym MD i oczekiwaniu na wybór miejsca przypisów kod wynosi 1, czyli błąd operacji. Skrypt nadrzędny może błędnie zinterpretować anulowanie jako błąd instalacji lub działania. Brak utraty danych.

**Dowód.** `eof.py` na `30b830c5`, `eof.log`. W obu przypadkach zero uruchomień podprocesu i niezmienione pliki. `EOFError` jest przechwytywany lokalnie tylko w gałęzi menu.

**Poprawka.** Przed zewnętrznym `except Exception as exc` w `ocr_start.py` wstawić `except EOFError:` z komunikatem `print("Przerwano wybór. Nie uruchomiono zadania.", file=sys.stderr)` i `sys.exit(130)`. Ograniczyć przechwytywanie do fazy wyboru, aby końcowa pauza po udanej pracy nie raportowała przerwania zadania.

**Test i odbiór.** Dla pustego wejścia w wyborze PDF, MD i sposobu przypisów zawsze 130, zero uruchomień silnika. Q w menu ma nadal kończyć działanie kodem 0.

## 7. Karta ocen

Skala 1–10. Przyznaję jedną ocenę wspólnego kryterium wydajności na podstawie lokalnych pomiarów CPU, kosztu algorytmów i sprawdzonej logiki wyboru urządzenia. **Wydajność sprzętowa GPU pozostaje niezmierzona i nie przynosi punktów.** Wynik odnosi się do zbadanej konfiguracji CPU. Nie ma podstaw do odrębnej oceny Turbo lub VL na sprzęcie.

| Obszar | Kryterium | Nota | Uzasadnienie |
|---|---|---:|---|
| A | Architektura modułów | 7 | Da się testować obraz, układ i eksport oddzielnie. Pamięć kontekstu pisma i statusy fragmentów nie przechodzą konsekwentnie przez granice modułów. |
| A | Ochrona plików | 6 | Aliasy i brak obrazu odrzucone, historia i blokada działają. Przy przerwaniu po podmianie drugi plik może zostać w innej wersji, TECH-001. Historia nie mieści się w dwóch badanych długich ścieżkach, TECH-004. |
| A | Stabilność | 6 | Wznowiono 5/5, zmieniony PDF i uszkodzony JSON wykryte. Wznowienie krótkiej noty zmienia formatowanie, niepełna tabela blokuje powtórną próbę. |
| A | Wydajność CPU/GPU w dostępnym zakresie | 5 | Pomijanie 120 gotowych stron i odroczone ładowanie modelu działają. Rosnący koszt rastrów i 28 659 sprawdzeń w jednej próbie wskazują potrzebę limitów. Ocena nie opiera się na czasie ściennym przeciążonego komputera. |
| A | Pokrycie testami | 8 | 103 regresje i 281 pozycji unittest w CI, w tym 3 modelowe w osobnym zadaniu. Brak krytycznych kombinacji przerwań, kodu i niepełnych komórek. To ocena zakresu scenariuszy, nie procent pokrycia instrukcji. |
| B | Wierność treści | 4 | Dwie strony ze wzorcem poprawne. Udokumentowane straty liczb, roku, tytułów, przykładu kodu i ryzyko odrzucenia bladej strony. |
| B | Zakres i wznowienie | 6 | Obie granice i izolacja fragmentu działają. Wpis z niepełną komórką pomijany, występuje zależność formatowania od historii. |
| B | Poprawność trzech eksportów | 5 | Wzorzec i standardowy przykład poprawne w EPUBCheck. Wadliwe linki między rozdziałami, przeniesiony MD bez grafiki oraz ryzyko niespójnego kompletu. |
| B | Zgodność menu ze stanem zadania | 7 | Poprawne argumenty trzech profili, powrót i anulowanie. Dwa błędy informacji o stanie i niespójny kod EOF, UI-FUNC-001–003. |

**A = (7 + 6 + 6 + 5 + 8) / 5 = 6,4. B = (4 + 6 + 5 + 7) / 4 = 5,5.**

**Ocena końcowa = 0,60 × 6,4 + 0,40 × 5,5 = 6,04 → 6,0/10.** Sześć ustaleń krytycznych pozostaje warunkiem wstrzymania publikacji bez kontroli. Oceny nie są prognozą odsetka błędów w książce.

## 8. Plan odbioru zmian

1. **Zabezpieczenie wyników i źródeł.** TECH-001, TECH-004, PROD-001–004, PROD-011. Najpierw dziennik i odtwarzanie, później zachowanie tekstu w heurystykach i wykluczenie cichego `blank`. Warunek wydania stanowi 0 mieszanych kompletów po odzyskaniu, 0 zmian źródła i 100% zachowanych kontrolnych liczb, dat, tytułów i bloków kodu. Zatrzymać publikację, jeśli nie można zagwarantować spójności wydania.
2. **Poprawność i odtwarzalność.** TECH-002, PROD-005–010 i PROD-012, UI-FUNC-001–003. Powtórzenie niepełnych stron, odtwarzanie wzorca druku, niezależna weryfikacja powiązań oraz zasobów. Odbiór po porównaniu pełnego przebiegu, wznowienia i zakresu, dla obu trybów przypisów. Wszystkie cele i powroty mają się zgadzać semantycznie. Wskazany plik ma odpowiadać poleceniu, a komunikat ma odpowiadać zawartości plików.
3. **Zasoby i automatyzacja kontroli.** TECH-003 oraz testy regresyjne wszystkich powyższych ID. Zmierzyć osobno importy, inicjalizację, inferencję, korektę, skład i wznowienie na nieobciążonym CPU, następnie na docelowej karcie NVIDIA. Powtórzyć co najmniej trzy razy przy tej samej wersji wag. Dołączyć serię wielostronicową, osobne pomiary RAM/VRAM i automatyczny EPUBCheck dla poprawnych i błędnych próbek. Dopiero wtedy porównywać wydajność profili.

**Werdykt dla użytkownika.** Korzystać z v22 jako narzędzia do pierwszego odczytu. Przed przekazaniem książki czytelnikom porównać w szczególności liczby przy krawędziach, blade strony, początki rozdziałów i odsyłacze. Brak komunikatu „DO SPRAWDZENIA” nie potwierdza kompletności. Po przerwaniu zapisu sprawdzić wszystkie trzy pliki i historię nawet wtedy, gdy blokada zniknęła.

## Załącznik. Proponowane fragmenty implementacji

Poniższe niewdrożone fragmenty precyzują poprawki. Nazwy funkcji odpowiadają badanym modułom. Zmiany wymagają sprawdzenia na gałęzi naprawczej według kryteriów w sekcji 6. Nie są częścią wyników testów v22.

### Zapis kompletu i odtwarzanie po przerwaniu

W `publication` zachować istniejące przygotowanie i blokadę. Po wykonaniu kopii, przed pierwszym `os.replace`, utworzyć dziennik. Przykład kodu odtwarzającego tylko pliki należące do tego wydania, przy założeniu jednej blokady zapisu i zaufanego katalogu roboczego.

```python
def recover_publication(finals, history, plan):
    failed = []
    for dst in reversed(finals):
        try:
            old, new = plan[dst.name]
            current = digest(dst) if dst.exists() else None
            if current == old:
                continue
            if current != new:
                raise OSError("Stan spoza dziennika")
            if old is None:
                dst.unlink()
            else:
                backup = history / dst.name
                if digest(backup) != old:
                    raise OSError("Błędna kopia")
                atomic(dst, backup.read_bytes())
                if digest(dst) != old:
                    raise OSError("Nie udało się odtworzyć pliku")
        except OSError:
            failed.append(dst.name)
    if failed:
        raise OSError("Wymagane odzyskanie plików " + ", ".join(failed))

# Wewnątrz publication, z blokadą i po przygotowaniu wszystkich kopii.
plan = {
    dst.name: [digest(history / dst.name) if dst.exists() else None,
               digest(stage.parent / dst.name)]
    for dst in finals
}
journal = history / "pending.json"
atomic(journal, json.dumps(plan).encode())
try:
    for dst in finals:
        os.replace(stage.parent / dst.name, dst)
    if any(digest(dst) != plan[dst.name][1] for dst in finals):
        raise OSError("Niepełna publikacja")
except BaseException:
    recover_publication(finals, history, plan)
    journal.unlink()
    raise
else:
    journal.unlink()
```

Przed dopuszczeniem kolejnego zapisu pod blokadą obsłużyć `pending.json` z poprzednich prób. Zweryfikować zestaw nazw i sum, a przy nieznanym stanie zakończyć z błędem. Jeżeli komplet jest już nowy, zamknąć dziennik. Jeżeli jest niepełny, odtworzyć go z historii. Przykład wymaga zamiany `read_bytes` na kopiowanie strumieniowe dla dużych kopii. Nie kasować zastanej blokady obcego procesu. Dziennik umożliwia odzyskanie po błędzie, nie eliminuje krótkiego okna pomiędzy wymianami.

### Rozpoznawanie stanów i ograniczanie ryzyka utraty treści

```python
# ocr_silnik.py, zamiast wiersza 1001
if ocr_text.REVIEW.search(raw):
    state = "unread"
else:
    state = "ok" if raw.strip() else "blank"

# ocr_storage.py, w Checkpoints.read po sprawdzeniu typu raw
from ocr_text import REVIEW
if REVIEW.search(data["raw"]):
    return None

# ocr_silnik.py, w strefie przypisu przy len(crop) >= 16
recovered, note_misses = read_missed(padded, found, predict, page_no)
found.extend(recovered)
# Po zaakceptowaniu strefy, wewnątrz if lines, przed maskowaniem
marker = ocr_text.review_note(page_no)
if note_misses and not any(b[1] == marker for b in blocks):
    blocks.append((fy - 1.0, marker))

# ocr_menu.py, początek pętli prepare
selected = jobs[default].source if default in jobs else given
hint = ("Wybrany plik  ·  " + selected.name if selected
        else "Możesz też przeciągnąć plik PDF lub MD na skrypt START.")
```

W przypadku PROD-011 najbardziej zachowawczy wariant reaguje na kontrast lokalny w razie braku odczytu. Przykładowy drugi test po odrzuceniu tła przez pierwotną funkcję, przed uznaniem strony za pustą. Parametry wymagają kalibracji na papierze o różnej fakturze.

```python
def uncertain_print(gray):
    import cv2
    import numpy as np
    radius = max(3, round(min(gray.shape) * 0.012))
    background = cv2.GaussianBlur(gray, (0, 0), radius)
    dark = cv2.subtract(background, gray)
    candidate = np.where(dark >= 24, 0, 255).astype(np.uint8)
    return has_visible_content(candidate)

# W końcowej kontroli pustej strony w run_ocr_job
if not raw.strip():
    gray = np.array(image.convert("L"))
    if has_visible_content(gray) or uncertain_print(gray):
        raw = note
```

Dla PROD-001 usunąć filtr na pojedynczych ramkach 943–944, a w gałęzi 1025–1032 po `flush_para()` dopisać `blocks.append(plain)` i `continue`. Analogicznie zachować kandydatów przy notach. Zastąpić ich nieodwracalne usuwanie w `note_rows.pop()` przekazaniem pozycji do rozstrzygnięcia całej serii. Dla PROD-002 jako wariant ochronny w `_blank` po obecnym sprawdzeniu struktur zwracać `not any(c.isalnum() for c in re.sub(r"<[^>]*>", "", block))`. Wariant ten wymaga dopisania osobnej obsługi potwierdzonych pagin, aby zachować udokumentowane usuwanie dopisku z numerem strony.

### Kontrola odsyłaczy i obrazów

Minimalna poprawka ochronna dla PROD-009 może uniemożliwić publikację pliku z niespójnymi odsyłaczami jeszcze przed wdrożeniem pełnego renderowania dokumentu. W `validate` po utworzeniu `docs` sprawdzić także zwykłe fragmenty dla wygenerowanych sekcji. Zachować istniejące sprawdzenia manifestu i przypisów.

```python
import posixpath

ids = {}
for name, doc in docs.items():
    entries = [el.get("id") for el in doc.iter() if el.get("id")]
    if len(set(entries)) != len(entries):
        raise ValueError(f"Powtórzony identyfikator w {name}")
    ids[name] = set(entries)

for name, doc in docs.items():
    for el in doc.iter():
        url = urlsplit(el.get("href", ""))
        if url.scheme or url.netloc or not url.fragment:
            continue
        target = posixpath.normpath(posixpath.join(
            posixpath.dirname(name), unquote(url.path))) if url.path else name
        if unquote(url.fragment) not in ids.get(target, set()):
            raise ValueError(f"Brak celu w {target} dla {url.fragment}")
```

Zwykły link referencyjny może zniknąć już przy konwersji do oddzielnych sekcji. Kontrola ID nie wystarczy do jego odzyskania. Wymaga to wspólnej tablicy definicji opisanej przy PROD-009. Dla PROD-010 do czasu skopiowania zasobów można zastosować następujący warunek w `run_fix_existing_file` przed wywołaniem `finalize`.

```python
if target.parent.resolve() != input_md.parent.resolve():
    if ocr_export.IMAGE_SRC.search(md_to_html_body(raw)):
        raise ValueError("Zapisz MD z ilustracjami w katalogu źródła.")
```
