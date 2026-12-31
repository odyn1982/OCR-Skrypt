# Realizacja audytu v22 w OCR-Skrypt v23

Podstawą jest [raport dla 30b830c5](RAPORT.md). Poniższe zmiany odpowiadają 19 ustaleniom. Zachowano wygląd i układ menu. Interfejs zmieniono wyłącznie w zakresie informacji o stanie oraz zakończenia wyboru. Zmiany dotyczą algorytmów, zapisów i działania na istniejących danych. Ocena 6,0/10 dotyczy historycznej wersji v22.

## Mapa poprawek i testów

Domyślnym źródłem prób jest [test_audyt.py](../../tests/test_audyt.py). W tabeli podano też nazwy innych zestawów, gdy wykorzystują specyficzne dla modułu dane.

| ID | Zmiana | Próba regresji |
|---|---|---|
| TECH-001 | Dziennik uwzględnia wszystkie trzy cele i sumy obu wersji. Odtwarzanie porównuje stan dysku z planem i zachowuje kopie. Niezgodna zmiana ręczna zatrzymuje publikację. | 8 kombinacji obecności plików × 3 wymiany × 2 punkty przerwania. Odmowa odtworzenia, próba ze zmianą ręczną i kolejny zapis. |
| TECH-002 | Schemat 24 zapisuje miary grubości i skrót kontekstu poprzednich stron. Trafienie odtwarza kontekst. Zmiana kontekstu wymaga ponownego odczytu. | Zakres od strony 2, pełny tekst, uszkodzony JSON, ponowienie bez wywołania modelu. |
| TECH-003 | Kontrola liczby pikseli przed renderem, domyślnie 24 mln. Na słowo do 8 znaczników i 2048 unikalnych zapytań do słownika, po przekroczeniu zachowanie liter i ostrzeżenie. | Symulacja za dużej strony na czterech skalach i słowa z 12 znacznikami. |
| TECH-004 | Krótkie nazwy kopii, mapa nazw i wcześniejsza kontrola długości ścieżki w Windows. Dotychczasowe archiwa pozostają dostępne. | Dwa zapisy dla trzech długości nazwy w katalogu co najmniej 79 znaków. Rzeczywiste ścieżki w test_wydanie.py. |
| PROD-001 | Ramki z liczbami zachowywane do złożenia wierszy. Osobne liczby rozstrzygane na podstawie serii stron. | Liczba 47 przy obu krawędziach. test_uklad.py i test_sklad.py weryfikują zachowanie pojedynczych liczb oraz usuwanie potwierdzonej paginacji. |
| PROD-002 | Samotna liczba po odjęciu dopisku nie jest pustym akapitem. Wymagane potwierdzenie paginy. | Rok 1945 i wartość 47. Dodatkowo test_usuwanie.py. |
| PROD-003 | Zabezpieczenie tytułów tomów, zeszytów i modułów. Druga seria nagłówków potwierdza numerację stron. | Trzy tytuły w XHTML, NAV i NCX, naprzemienne paginy w test_tekst.py. |
| PROD-004 | Maskowanie wierszy kodu przed składem i sprawdzenie ich obecności przed zapisem. | Tyldy, grawisy i wcięcie, oba położenia przypisów, porównanie MD, HTML i EPUB. |
| PROD-005 | Wspólna reguła stanu niepełnego dla strony, komórki i tabeli. | Powtórzenie wyłącznie trzech niepełnych stron czterostronicowego dokumentu. |
| PROD-006 | Rozdzielenie wykładnika jednostki i odsyłacza, zachowanie interpunkcji. | Metry kwadratowe, przecinek i oba tryby przypisów. |
| PROD-007 | Ochrona niejednoznacznych zamian nazw własnych także na początku zdania. | Ranke, Amette, wyróżnienia i kontrola korekty słownikowej w test_tekst.py. |
| PROD-008 | Preferencja potwierdzonego złożenia oraz osobne reguły mikro i ping-pong. | Pięć połączeń w dwóch położeniach w test_tekst.py. |
| PROD-009 | Jedna konwersja Markdownu przed podziałem na rozdziały, mapa ID, kontrola celów, powtórzeń i kolejności czytania. | Kotwice w obie strony i definicja za użyciem. Błędne wejście zachowuje ostatni komplet. |
| PROD-010 | Lokalne obrazy przy zmianie katalogu trafiają do ocr-images z nazwą zależną od SHA-256. Kontrola odwołań przed publikacją. | MD i HTML, porównanie bajtów w EPUB, ponowna korekta, odmowa nadpisania obcego obrazu. |
| PROD-011 | Druga maska analizuje ciemniejsze miejsca względem tła przy pustym wyniku. | Poziomy 170, 190, 209 przy pustej predykcji, brak pustej książki. Kurz i cień w test_ksiazka.py. |
| PROD-012 | Sygnał nieodczytanej linii przyjętej strefy przypisu daje pojedynczy znacznik kontroli. | Próbka z brakującym drugim wierszem w test_przypisy.py. |
| UI-FUNC-001 | Informacja o pliku po W pochodzi z bieżącego zadania. | Cztery funkcje w test_menu.py. |
| UI-FUNC-002 | Ochrona znaczników przy usuwaniu dopisku. Porównanie z wynikowym MD przed końcowym komunikatem. | Trzy rodzaje znacznika z usuwaniem i bez niego. |
| UI-FUNC-003 | Kod 130 przy końcu wejścia podczas wyboru, również w trybie fix. | AUTO, wybór pliku oraz miejsca przypisów. Brak wywołania instalatora. |

## Jak sprawdzić wydanie

W Windows z Pythonem 3.12 zainstaluj zależności z tests/requirements.txt w wydzielonym środowisku testów algorytmicznych. Część modelową uruchom osobno w środowisku requirements_cpu.txt.

```powershell
./build_exe.ps1
python -B -X utf8 tests/launcher.py
python -B -X utf8 tests/regresja.py
python -B -X utf8 -m unittest discover -s tests -p "test_*.py" -v
python -B -X utf8 tests/smoke_ocr.py cpu
python -B -X utf8 -m unittest discover -s tests -p "test_model.py" -v
```

## Weryfikacja i granice

W Windows 10 na Pythonie 3.12.10 wszystkie 103 porównania regresji były zgodne przy wydłużeniu limitu testów BAT z 10 do 300 sekund. Domyślna próba lokalna przerwała się po 10 sekundach na POBIERZ_SLOWNIKI.bat. Do tej próby nie zmieniono asercji. Domyślne limity BAT w repozytorium pozostają bez zmian. Osobno przeszło 14 testów z test_audyt.py, w tym 48 przypadków przerwania zapisu.

### Przebiegi kontrolne

| Środowisko | Przebieg i wynik |
|---|---|
| Pierwszy kandydat [1853605](https://github.com/odyn1982/OCR-Skrypt/actions/runs/52942059499) | Na obu wersjach Pythona 103/103 zgodne. Dziewięć nieudanych asercji unittest ujawniło zbyt wczesne akceptowanie dywizu przez słownik, problem indeksu jednostki i interpunkcji oraz błędny wzorzec kursywy w teście. [Rzeczywisty model CPU](https://github.com/odyn1982/OCR-Skrypt/actions/runs/52942059499/job/163910459182) zaliczył smoke i 3/3 testów. |
| Poprawiony kod [cea38f1](https://github.com/odyn1982/OCR-Skrypt/actions/runs/52943479385), Windows [3.11](https://github.com/odyn1982/OCR-Skrypt/actions/runs/52943479385/job/163915195783) i [3.12](https://github.com/odyn1982/OCR-Skrypt/actions/runs/52943479385/job/163915195849) | Na każdym interpreterze 103/103 zgodne przy domyślnych limitach. Spośród 301 wykrytych testów 298 zakończonych sukcesem, 3 pominięte w tym środowisku i wykonywane w [osobnym zadaniu z modelem](https://github.com/odyn1982/OCR-Skrypt/actions/runs/52943479385/job/163915195526). Na 3.12 dodatkowo kompilacja EXE i testy startu. |
| Lokalne powtórki Windows 10 | Pierwszy lokalny zestaw algorytmiczny miał oprócz dziewięciu niezgodności cztery przekroczenia czasu poleceń BAT. Po korektach przeszło 46/46 testów przypisów, dywizów, numerów stron i składu. Dwa testy integracji BAT obejmujące cztery uruchomienia przeszły przy limicie 300 s. Pełne powtórzenie z domyślnymi limitami przeprowadzono w GitHub Actions. |
| EPUBCheck 5.4.0, JRE 21 | 2/2 bez błędów i ostrzeżeń. Próbka z tests/epub_fixture.py zawiera ilustrację, tabelę z SVG i przypis końcowy. Próbka anchors.md z audytu ma odsyłacz do innego rozdziału. Wcześniejszy błąd RSC-012 nie wystąpił. |

Korekta po pierwszym uruchomieniu przywróciła pierwszeństwo rekonstrukcji nazw i polskich znaków przed ogólną regułą łącznika. Wykładnik jednostki zostaje indeksem górnym poza pulą odsyłaczy. Test obejmuje również przypadek, w którym numer noty jest taki sam jak wykładnik. W próbie liczby pisanej kursywą sprawdzana jest wynikowa składnia Markdown.

Publikacja na GitHubie wymaga ponownego zaliczenia obu zadań regresji i zadania modelowego oraz testu EXE z rozpakowanego ZIP. Wersja źródłowa jest oznaczona tagiem [v23](https://github.com/odyn1982/OCR-Skrypt/releases/tag/v23).

### Kompilacja i ograniczenia

Na Windows x64 kompilator .NET Framework zbudował program uruchamiający. Próby numeru wersji, otwarcia menu dla PDF i MD oraz anulowania z zachowaniem źródeł przeszły. Program EXE uruchamia skrypty w paczce i wymaga Pythona. Repozytorium zawiera kod źródłowy, plik wykonywalny powstaje podczas wydania.

Próby wymuszonej awarii odtwarzają wyjątek przed wymianą i po niej, bez fizycznego odcięcia zasilania. Każdy z trzech plików ma osobną nazwę. W trakcie wymiany lub przed odzyskaniem po awarii czytelnik może zobaczyć niepełny komplet. Bezpiecznie przekazuj pliki po pomyślnym zakończeniu całej operacji. Po błędzie sprawdź historię. Nieużywane kopie ilustracji mogą pozostać w ocr-images.

Testy kontrolowanej predykcji weryfikują odpowiedź programu na konkretny stan. Nie mierzą częstości błędów modelu ani jakości całej książki. Wydajność długiego przebiegu, VRAM, Turbo i VL wymagają osobnego pomiaru na docelowej karcie NVIDIA. Zachowaj porównanie z oryginałem.
