# OCR-Skrypt v18 | Wyniki wszystkich prób

[Wnioski i zalecenia](RAPORT.md) · [Dane w formacie JSON](wyniki.json) · [Skrypt](testy_audytu.py)

**103 obserwacje, 43 zgodne z przyjętym celem, 60 rozbieżności.** Próby zostały dobrane pod kątem trudnych sytuacji. Kilka obserwacji może wynikać z jednego błędu. Część celów to proponowane rozszerzenia, w tym obsługa obróconej tabeli i układu kolumnowego.

Kolumny z wartościami używają zapisu JSON. `true` oznacza tak, `false` oznacza nie, `null` brak wartości, a `[]` pustą listę. Znaczenie wyniku zależy od treści próby. Znaki `\n` oznaczają końce wierszy. Pełne wejścia i reguły porównywania znajdują się w [24 wcześniejszych przypadkach](Przypadki_v18.json) oraz skrypcie. Zakres symulacji opisano w raporcie.

| Grupa | Próby | Zgodne | Rozbieżności |
|---|---:|---:|---:|
| J · Pliki, zakresy, wznowienie i kontrolowane zadania OCR | 17 | 4 | 13 |
| F · Przypisy oraz powiązania | 10 | 3 | 7 |
| S · Skład, kolejność i granice tekstu | 8 | 1 | 7 |
| H · Heurystyki i struktura Markdown | 10 | 5 | 5 |
| D · Korekta słownikowa oraz zasoby PL | 16 | 6 | 10 |
| Q · Wstawianie i wykrywanie cudzysłowu | 4 | 3 | 1 |
| V · Analiza obrazu i format wyniku OCR | 14 | 10 | 4 |
| T · Mikrotypografia | 1 | 1 | 0 |
| E · Eksport i archiwum EPUB | 10 | 5 | 5 |
| P · System, BAT i adaptery | 13 | 5 | 8 |

## J · Pliki, zakresy, wznowienie i kontrolowane zadania OCR

| ID | Próba | Zaobserwowano | Cel | Ocena |
|---|---|---|---|---|
| J01 | Pierwsze wykonanie. Liczba wywołań modelu i treść | `[1,"Książka Alfa"]` | `[1,"Książka Alfa"]` | Zgodne |
| J02 | Wznowienie bez zmian | `[0,"Książka Alfa"]` | `[0,"Książka Alfa"]` | Zgodne |
| J03 | Drugi PDF w tym samym katalogu testowym | `[0,"Książka Alfa"]` | `[1,"Książka Beta"]` | Rozbieżność |
| J04 | Zmieniona zawartość PDF pod tą samą nazwą | `[0,"Alfa"]` | `[1,"Nowy tekst"]` | Rozbieżność |
| J05 | Częściowy zapis po przerwaniu | `[0,"Począ"]` | `[1,"Początek opisu"]` | Rozbieżność |
| J06 | Brak tekstu w pierwszym odczycie niepustej strony i ponowienie | `[0,""]` | `[1,"Rozpoznana strona"]` | Rozbieżność |
| J07 | Zakres 154–154 z PDF o jednej stronie. Komunikat GOTOWE i plik EPUB | `[true,true]` | `[false,false]` | Rozbieżność |
| J08 | Niepoprawny koniec zakresu 0. Wywołania OCR | `1` | `0` | Rozbieżność |
| J09 | Obcy domyślny autor w metadanych testowego PDF | `"Witold Kieżun"` | `null` | Rozbieżność |
| J10 | Pozostałość po poprzednim przebiegu VL | `"Nowy tekst.\n\nStary tekst."` | `"Nowy tekst."` | Rozbieżność |
| J11 | Korekta po wyłączeniu słownika i reguł w CLI | `"lepiej"` | `"tepiej"` | Rozbieżność |
| J12 | Drugi akapit w wynikowych MD, HTML i EPUB po pełnej ścieżce korekty | `[false,false,false]` | `[true,true,true]` | Rozbieżność |
| J13 | Niezmieniona treść pliku wejściowego przy zwykłej korekcie | `true` | `true` | Zgodne |
| J14 | Wynik pełnego przebiegu dwóch stron w kolejności | `"Karta pierwsza.\n\nKarta druga."` | `"Karta pierwsza.\n\nKarta druga."` | Zgodne |
| J15 | Pozostawiono pełny dokument po przetworzeniu samej drugiej strony z tą samą nazwą wyjścia | `false` | `true` | Rozbieżność |
| J16 | Przy identycznych ścieżkach źródła i wyjścia zawartość próbnego PDF pozostała bez zmian | `false` | `true` | Rozbieżność |
| J17 | Awaryjny odczyt na CPU zapisany pod etykietą Turbo | `[["gpu:1","cpu"],true]` | `[["gpu:1","cpu"],false]` | Rozbieżność |

## F · Przypisy oraz powiązania

| ID | Próba | Zaobserwowano | Cel | Ocena |
|---|---|---|---|---|
| F01 | Jedyny pasujący przypis na stronie. Brak przypisu 6. | `"demokratyzacji[16]."` | `"demokratyzacji[16]."` | Zgodne |
| F02 | Chroń numer tabeli, rok i odwołanie do strony. | `"Tabela 6. 1965. s. 16."` | `"Tabela 6. 1965. s. 16."` | Zgodne |
| F03 | W próbce słowo bazowe to „oryginalne”. Rozważ l2 przed samą końcową cyfrą. | `"oryginalnel[12]."` | `"oryginalne[12]."` | Rozbieżność |
| F04 | W próbce słowo bazowe to „oryginalne”. Rozważ I2 przed samą końcową cyfrą. | `"oryginalneI[12]."` | `"oryginalne[12]."` | Rozbieżność |
| F05 | Wczytaj jeden gotowy plik MD. Zachowaj oba fragmenty tekstu we właściwej kolejności, obie noty i odsyłacze w obu kierunkach. | `{"bodyFragments":["Pierwszy tekst"],"linked":1,"notes":2,"returns":1}` | `{"bodyFragments":["Pierwszy tekst","Drugi tekst"],"linked":2,"notes":2,"returns":2}` | Rozbieżność |
| F06 | Wczytaj jeden gotowy plik MD. Zachowaj oba fragmenty tekstu we właściwej kolejności, obie noty i odsyłacze w obu kierunkach. | `{"bodyFragments":["Pierwszy tekst"],"linked":1,"notes":2,"returns":1}` | `{"bodyFragments":["Pierwszy tekst","Drugi tekst"],"linked":2,"notes":2,"returns":2}` | Rozbieżność |
| F07 | Dwa indeksy 1 w jednej sekcji. Liczba linków zagnieżdżonych | `1` | `0` | Rozbieżność |
| F08 | Blok mieszany HTML i surowy tekst. Zachowane numery | `["1"]` | `["1","2"]` | Rozbieżność |
| F09 | Występują noty 16 i 6. Jedno dokładne odwołanie do 6 | `["16"]` | `["6"]` | Rozbieżność |
| F10 | Powtórne przetworzenie prostej sekcji końcowej | `[true,1]` | `[true,1]` | Zgodne |

## S · Skład, kolejność i granice tekstu

| ID | Próba | Zaobserwowano | Cel | Ocena |
|---|---|---|---|---|
| S01 | Treść przypisu poniżej 95% wysokości strony ma pozostać. | `false` | `true` | Rozbieżność |
| S02 | Nie usuwaj tytułu na podstawie samego położenia i wersalików. | `false` | `true` | Rozbieżność |
| S03 | Zachowaj dywiz w złożeniu. | `["białoczerwony"]` | `["biało-czerwony"]` | Rozbieżność |
| S04 | Połącz fragmenty wyrazu podzielonego między strony. | `["rozwiązanie"]` | `["rozwiązanie"]` | Zgodne |
| S05 | Dwie kolumny. Oczekiwany porządek A, B, C, D przy czytaniu kolumnami | `["A","C","B","D"]` | `["A","B","C","D"]` | Rozbieżność |
| S06 | Pusta strona pomiędzy dwoma urywkami | `["opis dalszy"]` | `["opis","","dalszy"]` | Rozbieżność |
| S07 | Dywiz w komórce | `["białoczerwony"]` | `["biało-czerwony"]` | Rozbieżność |
| S08 | Zachowanie poprawnego numeru przypisu 100 w składzie | `false` | `true` | Rozbieżność |

## H · Heurystyki i struktura Markdown

| ID | Próba | Zaobserwowano | Cel | Ocena |
|---|---|---|---|---|
| H01 | Korekta kontekstowa i reguła dokładna. | `"Wiem, że już jest lepiej."` | `"Wiem, że już jest lepiej."` | Zgodne |
| H02 | Rozpoznaj etykietę oraz parę cudzysłowów przed korektą spacji. | `"Źródło: „Tekst”"` | `"Źródło: „Tekst”"` | Zgodne |
| H03 | Zachowaj przyimek. | `"Został, ze względu na stan drogi."` | `"Został, ze względu na stan drogi."` | Zgodne |
| H04 | Chroń zawartość kodu. | `"<code>lepiej</code>"` | `"<code>tepiej</code>"` | Rozbieżność |
| H05 | Popraw tylko widoczną etykietę odsyłacza. | `"[lepiej](https://domena.pl/lepiej)"` | `"[lepiej](https://domena.pl/tepiej)"` | Rozbieżność |
| H06 | Zachowaj separator tabeli Markdown. | `"\| --- \| :---: \|"` | `"\| --- \| :---: \|"` | Zgodne |
| H07 | Zachowanie listy Markdown przy korekcie tekstu | `"– element"` | `"- element"` | Rozbieżność |
| H08 | Zachowanie dosłownej treści w bloku kodu Markdown | `"~~~\nlepiej jest\n~~~"` | `"~~~\ntepiej  jest\n~~~"` | Rozbieżność |
| H09 | Nienaruszony odstęp wymuszający złamanie wiersza w Markdown | `"Wers\nDrugi"` | `"Wers  \nDrugi"` | Rozbieżność |
| H10 | Usunięcie przypadkowego dywizu przed wyrazem jest | `"natomiast jest"` | `"natomiast jest"` | Zgodne |

## D · Korekta słownikowa oraz zasoby PL

| ID | Próba | Zaobserwowano | Cel | Ocena |
|---|---|---|---|---|
| D01 | Sprawdź jednocześnie j→i, a→ą, wyjątek, skrót i akronim. | `"rozwiązanie lepiej IBM dr"` | `"rozwiązanie lepiej IBM dr"` | Zgodne |
| D02 | Sprawdź pełną chronioną nazwę przed usuwaniem akcentów. | `"Hydro-Quebec"` | `"Hydro-Québec"` | Rozbieżność |
| D03 | Sprawdź całe hasło z apostrofem przed korektą jego części. | `"Boolę'a"` | `"Boole'a"` | Rozbieżność |
| D04 | Korektor słownikowy także musi omijać kod. | `"<code>lepiej</code>"` | `"<code>tepiej</code>"` | Rozbieżność |
| D05 | Porównuj wynik ostatniej strony. Zlicz wszystkie surowe strony wybranego zakresu, także te odczytane z pamięci podręcznej. | `"lądu"` | `"lądu"` | Zgodne |
| D06 | Porównuj wynik ostatniej strony. Zlicz wszystkie surowe strony wybranego zakresu, także te odczytane z pamięci podręcznej. | `"ładu"` | `"lądu"` | Rozbieżność |
| D07 | Liczba wierszy danych DIC a deklaracja w pierwszym wierszu | `348901` | `348892` | Rozbieżność |
| D08 | Próba pobrania brakującego SJP przy ładowaniu lokalnym, bez wywołania sieci | `1` | `0` | Rozbieżność |
| D09 | Faktyczna aktywacja lokalnej pary Hunspell | `true` | `true` | Zgodne |
| D10 | Liczba unikalnych haseł w komunikacie o słowniku własnym | `252` | `394` | Rozbieżność |
| D11 | Własne hasła zmienione w teście z dostarczonym Hunspellem, bez SJP | `[]` | `[]` | Zgodne |
| D12 | Słownik z repozytorium i korekta jednego przykładu z instrukcji | `"rozwiązanie"` | `"rozwiązanie"` | Zgodne |
| D13 | Przyjęcie maleńkiego pliku SJP, którego później nie załaduje korektor | `true` | `false` | Rozbieżność |
| D14 | Czy kontrola rozmiaru uznała nieprawidłową parę słowników za gotową? | `true` | `false` | Rozbieżność |
| D15 | Funkcja zbiorczego pobierania sygnalizuje błąd wywołującemu przy braku obu źródeł | `false` | `true` | Rozbieżność |
| D16 | Przywrócenie początkowej wielkiej litery | `"Łąka"` | `"Łąka"` | Zgodne |

## Q · Wstawianie i wykrywanie cudzysłowu

| ID | Próba | Zaobserwowano | Cel | Ocena |
|---|---|---|---|---|
| Q01 | Sprawdza tylko wstawienie znaku w znanej pozycji. Detekcja na obrazie wymaga oddzielnej próby. | `"„nastawienia na pracownika” dotyczące"` | `"„nastawienia na pracownika” dotyczące"` | Zgodne |
| Q02 | Podwójny przecinek tuż przy słowie, tylko funkcja wstawiania | `",,tekst”"` | `"„tekst”"` | Rozbieżność |
| Q03 | Times New Roman 36 px, opadanie o 0 px na 800 px, ramka syntetyczna | `"„nastawienia na pracownika” dotyczące"` | `"„nastawienia na pracownika” dotyczące"` | Zgodne |
| Q04 | Times New Roman 36 px, opadanie o 6 px na 800 px, ramka syntetyczna | `"„nastawienia na pracownika” dotyczące"` | `"„nastawienia na pracownika” dotyczące"` | Zgodne |

## V · Analiza obrazu i format wyniku OCR

| ID | Próba | Zaobserwowano | Cel | Ocena |
|---|---|---|---|---|
| V01 | Izolowany piksel i bliska kropka | `[255,0]` | `[255,0]` | Zgodne |
| V02 | Sztuczna siatka 3 × 3, dwa scalenia | `[[3,3,7,[[0,0,1,2],[1,2,2,1]]]]` | `[[3,3,7,[[0,0,1,2],[1,2,2,1]]]]` | Zgodne |
| V03 | Ta sama tabela po obrocie o 5 stopni, wymiary siatki | `[]` | `[[3,3]]` | Rozbieżność |
| V04 | Przekątna tl_br | `"tl_br"` | `"tl_br"` | Zgodne |
| V05 | Przekątna bl_tr | `"bl_tr"` | `"bl_tr"` | Zgodne |
| V06 | Kreska bez treści poniżej | `0` | `0` | Zgodne |
| V07 | Kreska z treścią poniżej | `1` | `1` | Zgodne |
| V08 | Pominięcie kreski zamaskowanej obszarem tabeli | `0` | `0` | Zgodne |
| V09 | Dwie strzałki poza tabelą | `["———→","↓"]` | `["———→","↓"]` | Zgodne |
| V10 | Lista współrzędnych wejściowych | `[[31,12,48,110,"tekst"]]` | `[[31,12,48,110,"tekst"]]` | Zgodne |
| V11 | Tablica NumPy w rec_polys, extract_lines_from_result | `"ValueError The truth value of an array with more than one element is ambiguous. Use a.any() or a.all()"` | `1` | Rozbieżność |
| V12 | Tablica NumPy w rec_polys, extract_lines_with_boxes | `"ValueError The truth value of an array with more than one element is ambiguous. Use a.any() or a.all()"` | `1` | Rozbieżność |
| V13 | Brak ramki. Czy przydzielono współrzędne bez oznaczenia braku danych? | `true` | `false` | Rozbieżność |
| V14 | Dwa przebiegi OCR komórki z ukośną linią, SVG i obie etykiety | `[2,true,true,true]` | `[2,true,true,true]` | Zgodne |

## T · Mikrotypografia

| ID | Próba | Zaobserwowano | Cel | Ocena |
|---|---|---|---|---|
| T01 | Porównuj równoważne drzewo HTML i twarde spacje. | `"<p class=\"dash-item\"><span class=\"dash-mark\">–</span>Idę w&#160;las i&#160;w&#160;góry.</p>"` | `"<p class=\"dash-item\"><span class=\"dash-mark\">–</span>Idę w&#160;las i&#160;w&#160;góry.</p>"` | Zgodne |

## E · Eksport i archiwum EPUB

| ID | Próba | Zaobserwowano | Cel | Ocena |
|---|---|---|---|---|
| E01 | Mimetype na początku, bez kompresji, kontrola CRC | `["mimetype",0,"application/epub+zip",null]` | `["mimetype",0,"application/epub+zip",null]` | Zgodne |
| E02 | Błędy składni plików XML w prostej książce | `[]` | `[]` | Zgodne |
| E03 | Prawidłowe względne odsyłacze między sekcjami | `[true,true]` | `[true,true]` | Zgodne |
| E04 | Deklaracja wersji pakietu z NCX | `["3.0",true]` | `["3.0",true]` | Zgodne |
| E05 | Odwołanie do ilustracji w XHTML i plik grafiki w archiwum | `[true,false]` | `[true,true]` | Rozbieżność |
| E06 | Liczba pozycji nawigacji z trzech nagłówków | `2` | `3` | Rozbieżność |
| E07 | Liczba sekcji przy znaku # w bloku kodu | `2` | `1` | Rozbieżność |
| E08 | Czy po awaryjnej konwersji zachowano nagłówek XHTML? | `false` | `true` | Rozbieżność |
| E09 | SVG obecne w XHTML oraz oznaczone w manifeście | `[true,false]` | `[true,true]` | Rozbieżność |
| E10 | HTML do druku, format A5 i lokalny link | `[true,true]` | `[true,true]` | Zgodne |

## P · System, BAT i adaptery

| ID | Próba | Zaobserwowano | Cel | Ocena |
|---|---|---|---|---|
| P01 | Ryzen, karta 4 GB | `"GPU_LEGACY_USE_CPU"` | `"GPU_LEGACY_USE_CPU"` | Zgodne |
| P02 | Rekomendowana karta przy dwóch GPU | `"RTX 3060 Ti"` | `"RTX 3060 Ti"` | Zgodne |
| P03 | Urządzenie wykonawcze zgodne z rekomendacją przy symulacji dwóch GPU | `"gpu:0"` | `"gpu:1"` | Rozbieżność |
| P04 | Brak słownika przy korekcie. Zwykły powrót z main bez wyjątku | `true` | `false` | Rozbieżność |
| P05 | Podwójne CR w zapisie próbnego BAT pod Windows | `2` | `0` | Rozbieżność |
| P06 | POBIERZ_SLOWNIKI.bat bez silnika lub środowiska. Zwrócono błąd procesu | `false` | `true` | Rozbieżność |
| P07 | POPRAW_SLOWNIKIEM.bat bez silnika lub środowiska. Zwrócono błąd procesu | `false` | `true` | Rozbieżność |
| P08 | START_OCR_AUTO.bat bez silnika lub środowiska. Zwrócono błąd procesu | `true` | `true` | Zgodne |
| P09 | AKTUALIZUJ_OCR.bat bez silnika lub środowiska. Zwrócono błąd procesu | `false` | `true` | Rozbieżność |
| P10 | Niepełny odczyt danych GPU, drugie zapytanie do symulowanego nvidia-smi | `["NVIDIA GeForce RTX 3060 Ti",8]` | `["NVIDIA GeForce RTX 3060 Ti",8]` | Zgodne |
| P11 | Czy po odrzuceniu parametru urządzenia adapter PP przekazał nadal wybraną kartę? | `null` | `"gpu:1"` | Rozbieżność |
| P12 | Czy po odrzuceniu parametru urządzenia adapter VL przekazał nadal wybraną kartę? | `null` | `"gpu:1"` | Rozbieżność |
| P13 | Wywołanie funkcji zwolnienia cache CUDA w symulacji | `[true]` | `[true]` | Zgodne |

## Inwentarz kodu i wykonania

Wszystkie 13 plików porównano po zawartości z drzewem Git. Skróty identyfikują obiekty plików w badanej rewizji. Katalog słowników zawiera dane, skrypty BAT przejrzano w całości. P06–P09 sprawdzają wyłącznie wczesne zakończenie czterech skryptów w pustym folderze. Nie wykonywano instalacji ani aktualizacji za ich pomocą.

| Plik | Bajty | Git blob SHA-1 |
|---|---:|---|
| [AKTUALIZUJ_OCR.bat](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/AKTUALIZUJ_OCR.bat) | 5368 | `2aa7a317be11605d3c09dd22b908827a328c297b` |
| [CZYTAJ_MNIE.txt](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/CZYTAJ_MNIE.txt) | 1947 | `aef30c849ab84c5f59ce4303010318461018e13a` |
| [POBIERZ_SLOWNIKI.bat](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/POBIERZ_SLOWNIKI.bat) | 1589 | `85c649ac771d13f9cec55016d5308c8d055d0bb7` |
| [POPRAW_SLOWNIKIEM.bat](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/POPRAW_SLOWNIKIEM.bat) | 3145 | `a2f62b97fe820c806405bbd9f64e0d328db544ff` |
| [START_OCR_AUTO.bat](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/START_OCR_AUTO.bat) | 7514 | `266b919b57beaf2d150ec62fdd01770ba619e192` |
| [START_OCR_RTX3060Ti.bat](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/START_OCR_RTX3060Ti.bat) | 4332 | `a3701f83c2d3b39f60a8a0f92663244b5b1b6db2` |
| [START_OCR_RYZEN1700.bat](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/START_OCR_RYZEN1700.bat) | 3932 | `190dca93d59597195c6ff41529c013de044385e4` |
| [ocr_silnik.py](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py) | 143849 | `b2617db419c80ce5121bf891227f6f57346422b4` |
| [requirements_cpu.txt](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/requirements_cpu.txt) | 64 | `b72fa4f4e7d0aa475b6a660a82f988bd03bea935` |
| [requirements_gpu.txt](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/requirements_gpu.txt) | 76 | `bde3d23f4c7b275012dc0840497f25750d82a662` |
| [slownik_pl/pl_PL.aff](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/slownik_pl/pl_PL.aff) | 257542 | `a57905a9ca3473313613322c05ed63ea75f11839` |
| [slownik_pl/pl_PL.dic](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/slownik_pl/pl_PL.dic) | 5252096 | `0a6df9f690a40c87269eb2b1863f06741129d15a` |
| [slownik_pl/wlasny_slownik.txt](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/slownik_pl/wlasny_slownik.txt) | 5255 | `177f44d74c91f8394eaec5b3c5d0433525a9ad23` |

### Funkcje w ocr_silnik.py

Wykryto 47 funkcji na poziomie modułu, 8 metod klasy i 12 funkcji lokalnych. Zapisano wejście do każdej z 67 funkcji przez `sys.settrace`. Wskaźnik mówi wyłącznie, czy interpreter wszedł do funkcji. Nie mówi, czy wykonał każdy wiersz, wariant lub gałąź obsługi błędów. Część wejść odbyła się z kontrolowanym modelem, urządzeniem lub odpowiedzią sieciową.

| Definicja | Wiersze na GitHubie | Wywołana | Powiązane grupy prób |
|---|---|---|---|
| `get_cpu_info` | [40–63](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L40-L63) | tak | P |
| `get_ram_gb` | [66–95](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L66-L95) | tak | P |
| `infer_cc_from_name` | [98–112](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L98-L112) | tak | P |
| `find_nvidia_smi` | [115–125](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L115-L125) | tak | P |
| `detect_nvidia_gpus` | [128–172](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L128-L172) | tak | P |
| `classify_hardware` | [175–227](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L175-L227) | tak | P |
| `run_probe_and_write_bat` | [230–257](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L230-L257) | tak | P |
| `sanitize_xhtml_fragment` | [286–296](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L286-L296) | tak | E, T, J |
| `apply_polish_html_typography` | [299–331](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L299-L331) | tak | E, T, J |
| `md_to_html_body` | [334–341](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L334-L341) | tak | E, T, J |
| `save_printable_html` | [344–470](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L344-L470) | tak | E, T, J |
| `build_valid_xhtml_doc` | [473–506](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L473-L506) | tak | E, T, J |
| `save_epub` | [509–684](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L509-L684) | tak | E, T, J |
| `_resolve_epub_href` | [600–605](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L600-L605) | tak | E, T, J |
| `format_eta` | [687–693](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L687-L693) | tak | E, T, J |
| `_parse_footnote_block` | [702–756](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L702-L756) | tak | F, J |
| `_inject_callout_in_text` | [759–826](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L759-L826) | tak | F, J |
| `try_pass` | [773–785](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L773-L785) | tak | F, J |
| `_strip_fn_links_idempotent` | [829–837](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L829-L837) | tak | F, J |
| `process_document_footnotes` | [840–922](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L840-L922) | tak | F, J |
| `_heuristic_clean_text_chunk` | [956–1018](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L956-L1018) | tak | H, S, J |
| `_fix_stray_hyphen` | [984–997](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L984-L997) | tak | H, S, J |
| `heuristic_cleanup_markdown` | [1021–1054](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L1021-L1054) | tak | H, S, J |
| `unwrap_cross_page_paragraphs` | [1057–1107](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L1057-L1107) | tak | H, S, J |
| `preprocess_for_ocr` | [1115–1147](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L1115-L1147) | tak | V, J |
| `detect_tables_with_cells` | [1149–1293](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L1149-L1293) | tak | V, J |
| `cluster_positions` | [1180–1193](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L1180-L1193) | tak | V, J |
| `has_v_wall` | [1234–1240](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L1234-L1240) | tak | V, J |
| `has_h_wall` | [1242–1248](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L1242-L1248) | tak | V, J |
| `detect_diagonal_split` | [1298–1397](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L1298-L1397) | tak | V, J |
| `detect_footnote_rules` | [1400–1466](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L1400-L1466) | tak | V, J |
| `detect_standalone_arrows` | [1469–1598](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L1469-L1598) | tak | V, J |
| `inside_any` | [1495–1500](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L1495-L1500) | tak | V, J |
| `extract_lines_from_result` | [1601–1633](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L1601-L1633) | tak | V, J |
| `extract_lines_with_boxes` | [1637–1676](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L1637-L1676) | tak | V, J |
| `find_visual_opening_quotes_in_line` | [1679–1871](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L1679-L1871) | tak | Q, J |
| `_insert_opening_quote_at_rel_x` | [1874–1894](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L1874-L1894) | tak | Q, J |
| `restore_visual_opening_quotes` | [1897–1998](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L1897-L1998) | tak | Q, J |
| `format_cell_lines` | [2001–2025](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2001-L2025) | tak | V, S, J |
| `ocr_table_to_markdown` | [2028–2161](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2028-L2161) | tak | V, S, J |
| `ocr_crop_lines` | [2046–2053](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2046-L2053) | tak | V, S, J |
| `assemble_page_markdown` | [2164–2307](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2164-L2307) | tak | V, S, J |
| `format_footnote_para` | [2221–2227](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2221-L2227) | tak | V, S, J |
| `flush_para` | [2229–2236](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2229-L2236) | tak | V, S, J |
| `apply_case_pattern` | [2405–2410](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2405-L2410) | tak | D, J |
| `download_sjp_odm` | [2413–2453](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2413-L2453) | tak | D, J |
| `ensure_polish_dict_files` | [2456–2489](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2456-L2489) | tak | D, J |
| `download_all_polish_dicts` | [2492–2505](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2492-L2505) | tak | D, J |
| `__init__` | [2636–2642](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2636-L2642) | tak | D, J |
| `observe_text` | [2644–2653](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2644-L2653) | tak | D, J |
| `_freq_bonus` | [2655–2664](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2655-L2664) | tak | D, J |
| `is_valid` | [2666–2671](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2666-L2671) | tak | D, J |
| `is_valid_any_case` | [2673–2682](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2673-L2682) | tak | D, J |
| `_find_best_candidate` | [2684–2761](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2684-L2761) | tak | D, J |
| `correct_word` | [2763–2805](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2763-L2805) | tak | D, J |
| `correct_markdown` | [2807–2818](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2807-L2818) | tak | D, J |
| `load_polish_corrector` | [2821–2891](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2821-L2891) | tak | D, J |
| `combined_lookup` | [2882–2887](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2882-L2887) | tak | D, J |
| `check_paddle_gpu` | [2898–2907](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2898-L2907) | tak | P, J |
| `free_gpu_cache` | [2910–2916](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2910-L2916) | tak | P, J |
| `load_vl_pipeline` | [2919–2935](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2919-L2935) | tak | P, J |
| `load_ppocr_pipeline` | [2938–2980](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2938-L2980) | tak | P, J |
| `run_ocr_job` | [2983–3231](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2983-L3231) | tak | J, P |
| `safe_predict` | [3091–3100](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L3091-L3100) | tak | J, P |
| `_strip_existing_fn_links` | [3234–3236](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L3234-L3236) | tak | J, P |
| `run_fix_existing_file` | [3239–3273](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L3239-L3273) | tak | J, P |
| `main` | [3276–3319](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L3276-L3319) | tak | J, P |
