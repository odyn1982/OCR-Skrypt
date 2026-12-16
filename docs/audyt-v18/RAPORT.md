# OCR-Skrypt v18 | Audyt kodu i integralności wyników

**16 grudnia 2026** · [odyn1982/OCR-Skrypt](https://github.com/odyn1982/OCR-Skrypt) · gałąź `main` · [rewizja cd55d3b6](https://github.com/odyn1982/OCR-Skrypt/commit/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a)

[Pełne wyniki i mapa funkcji](DOWODY.md) · [Dane JSON](wyniki.json) · [Skrypt odtwarzający próby](testy_audytu.py)

## Wniosek dla użytkownika

**Zalecam wstrzymać automatyczne przetwarzanie wielu książek w jednym katalogu roboczym oraz ponowną korektę scalonych plików z przypisami do czasu usunięcia trzech problemów krytycznych.** V18 potrafi nadpisać PDF przy konflikcie ścieżek, zwrócić stronę innej książki z pamięci podręcznej i usunąć tekst główny przy ponownym składaniu przypisów. W dwóch ostatnich sytuacjach użytkownik może dostać pliki, które otwierają się prawidłowo.

| Co robię w v18 | Co może się stać | Jak ograniczyć ryzyko od razu |
|---|---|---|
| Podaję własne wyjście `-o` | Konflikt ze źródłem może zniszczyć PDF. | Pracuj na kopii. Używaj osobnego katalogu wyników oraz unikalnej nazwy z rozszerzeniem MD. |
| Testuję tę samą stronę różnych książek | Skrypt może pominąć OCR i zwrócić starszy tekst. | Wybieraj osobne katalogi robocze dla każdego dokumentu, wydania i konfiguracji. Sprawdź komunikat „POMINIĘTO”. |
| Ponownie poprawiam scalony MD z przypisami pod stronami | Może zniknąć akapit między sekcjami, także w HTML i EPUB. | Zachowaj pierwotny MD i pliki stron. Porównaj akapity pomiędzy przypisami, a także liczbę odsyłaczy i powrotów. |
| Uruchamiam tylko fragment wcześniej przetworzonej książki | Zbiorczy wynik może zostać zastąpiony krótszym plikiem. | Każdej próbie nadaj osobną nazwę. Zabezpiecz ręcznie poprawione wyniki. |

Samo przetworzenie pliku PDF ze standardowymi nazwami nie wywołało w próbach nadpisania źródła. Ryzyko dla oryginału dotyczy jawnego konfliktu ścieżek. W próbie korekty pierwotny Markdown pozostał bez zmian.

## Materiał i wiarygodność

- Zweryfikowałem [drzewo plików rewizji](https://github.com/odyn1982/OCR-Skrypt/tree/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a) pobrane przez GitHub. Znacznik rewizji to 16 grudnia 2026, godz. 06:14:54 UTC. Porównałem identyfikatory obiektów Git z lokalnymi bajtami plików. **13 z 13 zgodnych**. Dodatkowy lokalny `Prompt.md` pozostaje poza drzewem repozytorium i oceną kodu.
- Przegląd objął 3323 wiersze Pythona, sześć skryptów BAT, oba pliki zależności, instrukcję i trzy pliki językowe. Dla słowników sprawdziłem format, liczebność, wczytywanie i wybrane zachowania, bez językowej oceny setek tysięcy wpisów.
- Wykonałem **103 próby**. 43 wyniki spełniły przyjęty cel, 60 się z nim rozminęło. Zestaw celowo koncentruje się na granicach działania. Nie można z niego obliczyć procentowej skuteczności OCR ani liczby niezależnych błędów. Część celów wykracza poza możliwości deklarowane w v18.
- Zarejestrowano wejścia do wszystkich 67 definicji funkcji i metod. Pokrycie gałęzi pozostaje niezmierzone. Lista definicji i odsyłacze do konkretnych linii są w [aneksie](DOWODY.md).
- Rzeczywiście wykonane elementy obejmują renderowanie syntetycznych PDF przez PDFium, pracę OpenCV na wygenerowanych obrazach, lokalny Hunspell przez Spylls, heurystyki, korektę dokumentów, wytworzenie MD, HTML, EPUB, otwarcie ZIP, kontrolę CRC, analizę XML i wybrane ścieżki błędów BAT.
- Modele PP-OCR i VL zastąpiłem w próbach integracyjnych kontrolowanymi odpowiedziami, żeby oddzielić błędy programu od jakości odczytu. Do testów urządzeń i pobierania słowników użyłem symulacji. Nie wykonano inferencji Paddle, pobrania pełnego SJP, instalacji przez BAT, testu na fizycznych GPU, walidacji EPUBCheck ani testów czytników. Brak oryginalnego skanu ze strony 154 uniemożliwia porównanie z opisem w instrukcji.

**Oznaczenia**. K oznacza zagrożenie dla źródła lub integralności publikacji, W wysoki priorytet, M średni priorytet, N porządki techniczne. Identyfikatory typu J03 lub F05 prowadzą do obserwacji w aneksie. Określenie „analiza kodu” wskazuje wniosek bez próby odtwarzającej cały scenariusz.

## Trzy problemy krytyczne

### K01 · Zapis wyniku może nadpisać źródłowy PDF

**Potwierdzone na pliku jednorazowym, J16** · [silnik 3287–3289](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L3287-L3289), [silnik 3308–3316](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L3308-L3316), [silnik 3201–3224](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L3201-L3224)

CLI dopuszcza dowolną ścieżkę wyjściową. Po zamknięciu dokumentu `output_md.write_text` zapisuje tekst pod tą ścieżką. Gdy oba argumenty funkcji wskazywały ten sam utworzony na potrzeby testu PDF, jego bajty zmieniły się. Ścieżki wynikowe HTML i EPUB są wyliczane przez zmianę rozszerzenia. Nie ma kontroli konfliktów całej grupy plików.

**Naprawa.** Wyznacz wszystkie ścieżki przed otwarciem modelu. Odrzuć konflikt z wejściem, także dla aliasów istniejącego pliku, wielkości liter i ścieżek względnych. Wymagaj MD dla wyjścia tekstowego. Istniejące wyniki wersjonuj albo nadpisuj wyłącznie po świadomym wyborze. Zapisuj do plików tymczasowych w miejscu docelowym i zatwierdzaj po kontroli.

**Odbiór.** Dla konfliktu program kończy się błędem przed OCR. Skrót PDF oraz wcześniejszych wyników nie zmienia się. Test konfliktu zawsze wykonuj na syntetycznej kopii.

### K02 · Pamięć stron miesza książki i wersje dokumentów

**Potwierdzone, J01–J06 i J10** · [silnik 3007–3016](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L3007-L3016), [silnik 3039–3069](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L3039-L3069), [silnik 3102–3108](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L3102-L3108), [silnik 3175–3182](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L3175-L3182), [START_OCR_AUTO.bat 216–220](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/START_OCR_AUTO.bat#L216-L220), [START_OCR_RTX3060Ti.bat 104–108](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/START_OCR_RTX3060Ti.bat#L104-L108), [START_OCR_RYZEN1700.bat 101–105](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/START_OCR_RYZEN1700.bat#L101-L105)

O ponownym użyciu decydują nazwa wyniku, tryb, numer i niezerowy rozmiar pliku. Testowe nazwy BAT nie zawierają tożsamości książki. W zwykłym przebiegu różne nazwy wyjść zazwyczaj izolują dokumenty, lecz ten sam PDF po podmianie nadal korzysta ze starych stron.

| Próba | Oczekiwano | Zaobserwowano |
|---|---|---|
| J02, identyczne źródło i ustawienia | Bez powtórki OCR | Prawidłowo użyto poprzedniego wyniku. |
| J03, inna książka i wspólny wynik testu | „Książka Beta” | „Książka Alfa”, zero wywołań modelu. |
| J04, zmieniony PDF pod tą samą nazwą | „Nowy tekst” | „Alfa”, zero wywołań modelu. |
| J05, urwany plik strony | Ponowienie | Zaakceptowano „Począ”. |
| J06, pierwszy odczyt zwrócił pustą listę | Weryfikacja odczytu | Znak końca wiersza wystarczył do pominięcia strony. |
| J10, stary MD w folderze roboczym VL | Tylko nowy wynik | Dołączono także stary tekst. |

**Naprawa.** Zapisuj manifest z SHA-256 źródła, stroną, parametrami obrazu, wersjami modelu i adaptera, faktycznym urządzeniem, stanem i sumą wyniku. Oddziel surowy OCR od korekty. Rozróżnij stronę pustą, nieudany odczyt i przerwany zapis. VL powinien importować wyłącznie pliki bieżącej próby. Nie usuwaj automatycznie starego katalogu z potencjalnymi poprawkami użytkownika.

**Odbiór.** Powtórzenie niezmienionego zadania nie wywołuje OCR. Podmiana dokumentu, zmiana modelu lub przerwany zapis wymuszają odpowiednie ponowienie. Zmiana słownika odtwarza tylko korektę.

### K03 · Ponowna korekta z przypisami usuwa tekst między stronami

**Potwierdzone w funkcji i w gotowych plikach, F05, F06, J12, J13** · [silnik 702–756](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L702-L756), [silnik 861–884](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L861-L884), [silnik 911–922](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L911-L922), [silnik 3251–3267](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L3251-L3267)

Dwie strony zawierały po jednym akapicie i przypisie. Pierwszy zapis poprawnie połączył dwie pary. `run_fix_existing_file` przekazał następnie cały scalony Markdown jako pojedynczą stronę. Funkcja znalazła pierwszy separator, a parser rozpoznał za nim dwa elementy przypisów. Zwykły akapit pomiędzy nimi wypadł z wyniku.

| Stan | Akapity główne | Treści not | Odsyłacze | Powroty |
|---|---:|---:|---:|---:|
| Pierwszy zapis dwóch stron | 2 | 2 | 2 | 2 |
| Ponowny import do `bottom` | 1 | 2 | 1 | 1 |
| Ponowny import do `end` | 1 | 2 | 1 | 1 |

W pełnej próbie `bottom` z lokalnym słownikiem drugi akapit zniknął z **MD, HTML i EPUB**. Przypadek F10 potwierdza, że prosta sekcja końcowa może przejść ponowny zapis poprawnie.

**Naprawa.** Rozpoznawaj bloki i zamknięcia poszczególnych sekcji przed usuwaniem odsyłaczy. Zapisz relacje między identyfikatorami, zachowaj kolejność wszystkich nieprzypisowych fragmentów. Przy niejednoznacznej strukturze zachowaj oryginalny fragment i zgłoś ostrzeżenie.

**Odbiór.** Próby `bottom → end → bottom` oraz dwukrotna korekta zachowują oba akapity, obie noty i działające powroty. Sprawdź także trzeci akapit bez przypisu po ostatniej sekcji.

## Wysoki priorytet

### W01 · Nieprawidłowy zakres kończy się sukcesem, a krótki przebieg zastępuje pełny wynik

**J07, J08, J14, J15** · [silnik 3013–3017](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L3013-L3017), [silnik 3203–3229](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L3203-L3229), [START_OCR_AUTO.bat 216–220](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/START_OCR_AUTO.bat#L216-L220)

Próba strony 154 w jednostronicowym PDF wygenerowała EPUB i komunikat „GOTOWE” mimo braku iteracji OCR. `end_page=0` zadziałało jak brak ograniczenia. Po prawidłowym odczycie dwóch stron przetworzenie tylko drugiej do tej samej nazwy zastąpiło zbiorczy dokument.

**Naprawa i odbiór.** Najpierw sprawdź `1 ≤ start ≤ koniec ≤ liczba stron`, rozróżniaj zero i brak argumentu. Próbie nadaj nazwę zawierającą zakres. Zakres błędny kończy się kodem błędu bez zmian na dysku, a próba strony 2 zachowuje pełny wynik. W skryptach zastąp domyślne 154 pierwszą poprawną stroną.

### W02 · Marginesy i skład mogą usuwać prawidłowe fragmenty

**S01, S02, S05, S06** · [silnik 2174–2205](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2174-L2205), [silnik 1057–1107](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L1057-L1107), [silnik 3166–3175](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L3166-L3175)

Usuwanie wierszy rozpoczynających się poniżej 95% wysokości strony obcięło ostatni wiersz noty. Pojedynczy tytuł „WPROWADZENIE” na wysokości 11% zniknął jako żywa pagina. Przy dwóch kolumnach program zwrócił A, C, B, D zamiast A, B, C, D. Pominięcie pustej strony skleiło „opis” z „dalszy”.

**Naprawa i odbiór.** Zachowuj stronę i źródłową ramkę każdego wiersza. Wykrywaj powtarzalność nagłówków na kilku stronach, klasyfikuj przypisy przed odrzuceniem marginesów, analizuj kolumny. Domyślnie nie łącz akapitów przez pustą lub brakującą stronę. Próby S01–S06 mają zachować tekst i odpowiednią kolejność. Obsługa wielu kolumn jest rozszerzeniem obecnego składu.

### W03 · Maskowanie może pozbawić dokument ostatniej szansy na odczyt

**Analiza kodu** · [silnik 1400–1466](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L1400-L1466), [silnik 2046–2065](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2046-L2065), [silnik 3135–3161](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L3135-L3161), [silnik 3166–3175](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L3166-L3175)

Po rozpoznaniu separatora program wybiela obszar do końca strony w obrazie głównym. Komórki uznane za puste lub zbyt małe zwracają pustą treść, po czym cała tabela zostaje zakryta. Nie ma ponownego odczytu strefy po pustym wyniku. Na stronach z nietypowym układem wycinek przypisu może też obejmować tabelę przetwarzaną osobno. Nie zmierzono częstości tych zdarzeń na skanach.

**Naprawa i odbiór.** Łącz strefy dopiero po weryfikacji pokrycia. Obszar z widocznym drukiem i pustą odpowiedzią powinien mieć drugi odczyt, zachowany wycinek albo wyraźne ostrzeżenie. Sprawdź sztuczny separator nad zwykłym tekstem i tabelę przecinającą strefę przypisu.

### W04 · Niektóre przypisy wskazują złą notę albo tracą część treści

**F01–F04, F07–F10, S08** · [silnik 709–756](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L709-L756), [silnik 787–824](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L787-L824), [silnik 884–909](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L884-L909), [silnik 2221–2228](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2221-L2228), [silnik 2254–2259](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2254-L2259)

- Przy kolejności not 16, 6 dołączone do słowa `6` zajęła nota 16. Dla pojedynczej noty 16 ten mechanizm poprawnie odzyskiwał zgubioną jedynkę. Próba kontrolna pozostawiła rok, numer tabeli i strony bez zmian.
- Warianty `l2` i `I2` pozostawiły dodatkową literę, bo próba dopasowania samej końcowej cyfry następuje wcześniej.
- Dwie noty o tym samym numerze utworzyły zagnieżdżone odsyłacze. W sekcji mieszanej parser po rozpoznaniu HTML zakończył pracę, pomijając surowy wpis.
- Skład strony rozpoznaje przy numerze jedną lub dwie cyfry. Dalszy parser dopuszcza do trzech. W S08 `100` pozostało bez indeksu na etapie składu. Ta próba nie dowodzi utraty numeru w końcowym pliku.

**Naprawa i odbiór.** Najpierw rozwiąż wszystkie pewne dopasowania w sekcji, dopiero potem proponuj naprawę pojedynczej cyfry. Powiązania opieraj na identyfikatorach i granicach sekcji. Zachowuj bloki mieszane, przy konflikcie zostaw ślad do weryfikacji. Nie dopuszczaj zagnieżdżonych linków i odsyłaczy bez celu.

### W05 · Korekta zmienia znaczenie Markdownu, adresy i kod

**H04–H09, D04** · [silnik 970–983](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L970-L983), [silnik 1021–1054](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L1021-L1054), [silnik 2807–2818](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2807-L2818), [silnik 3299–3306](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L3299-L3306)

Podział tekstu po znacznikach nie chroni zawartości elementu `code` ani celu linku Markdown. Zmieniło się `/tepiej` w adresie, tekst wewnątrz bloku kodu, znacznik listy i dwie spacje wymuszające przejście do nowego wiersza. Separator tabeli pozostał poprawny. Zamiana dywizu na półpauzę może być zamierzona w prozie, ale usuwa semantykę listy MD.

**Naprawa i odbiór.** Przetwarzaj wyłącznie edytowalne fragmenty drzewa Markdown i HTML. Chroń kod, URL, atrybuty, SVG, strukturę list i wymuszone podziały. W H05 zmienić wolno wyłącznie etykietę. W D04, H04, H08 i H09 zachowaj dokładną treść techniczną.

### W06 · Ta sama książka daje inną korektę po wznowieniu

**D05, D06, J11** · [silnik 2644–2664](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2644-L2664), [silnik 2763–2818](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2763-L2818), [silnik 3040–3045](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L3040-L3045), [silnik 3102–3108](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L3102-L3108), [silnik 3246–3260](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L3246-L3260), [silnik 3287–3315](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L3287-L3315)

W kontrolowanym słowniku z dwiema formami po 12 wystąpieniach „lądu” token `ladu` dał „lądu”. Po pominięciu poprzedniej strony zwrócił „ładu”. Statystyki rosną w trakcie korekty, a zapamiętane wybory dla słów nie są odświeżane. Zapisane strony przechowują już poprawiony tekst. W trybie `--fix-file` opcja `--no-dict` nie jest przekazywana. Nawet przy równoczesnym wyłączeniu heurystyk `tepiej` zostało zmienione na `lepiej`.

**Naprawa i odbiór.** Zamroź statystyki całego surowego zakresu przed korektą, uwzględnij strony odtworzone z dysku. Oddziel pamięć wyszukiwania od wyników zależnych od dokumentu. Pełny przebieg, wznowienie i inna liczba wątków powinny dać ten sam wynik dla tych samych wejść. Wyłączenie obu etapów ma pozostawić tokeny bez zmian.

### W07 · EPUB może nie zawierać ilustracji i wymaganych oznaczeń SVG

**E01–E05, E09, V14** · [silnik 555–577](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L555-L577), [silnik 607–617](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L607-L617), [silnik 664–684](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L664-L684), [silnik 2141–2154](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2141-L2154)

W próbce z istniejącym plikiem PNG wygenerowano odwołanie `src="rys.png"`, lecz w archiwum brakowało grafiki. W dokumencie z osadzonym SVG element manifestu sekcji nie miał oznaczenia `svg`. Ten format grafiki jest używany przy przekątnych tabel. Wymóg dla osadzonego SVG opisuje [W3C EPUB 3.3, D.6.6](https://www.w3.org/TR/epub-33/).

W prostej książce poprawne były pozycja i kompresja `mimetype`, CRC, składnia sprawdzonych plików XML oraz ścieżki do przypisu i z powrotem. Te kontrole nie obejmują całej specyfikacji.

**Naprawa i odbiór.** Wprowadź rejestr zasobów wraz z katalogiem źródłowym ilustracji, kopiowaniem do publikacji, typami MIME i przepisaniem ścieżek. Weryfikuj istnienie celów oraz wymagane właściwości sekcji. Przed wydaniem sprawdzaj rzeczywiste pliki przez EPUBCheck i otwieraj próbkę na czytniku.

### W08 · Rekomendacja GPU i faktyczne urządzenie mogą się różnić

**P01–P03, P10–P13, J17, symulacje** · [silnik 128–175](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L128-L175), [silnik 178–190](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L178-L190), [silnik 253–257](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L253-L257), [silnik 2898–2907](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2898-L2907), [silnik 2919–2980](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2919-L2980), [silnik 3030–3039](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L3030-L3039), [silnik 3091–3100](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L3091-L3100)

Dla symulowanych kart GTX 1050 Ti 4 GB oraz RTX 3060 Ti 8 GB wybór profilu wskazał drugą kartę, ale `check_paddle_gpu` zwróciło `gpu:0`. BAT dostaje profil i liczbę wątków bez identyfikatora GPU. Po odrzuceniu parametru urządzenia przez symulowany konstruktor obie ścieżki zaakceptowały wariant bez jawnego urządzenia.

Przy `NotImplementedError` w symulacji Turbo drugi model uruchomił się na CPU, a strona pozostała w katalogu Turbo. Taki błąd nie ustala sam w sobie przyczyny. Nie sprawdzono, czy zmiana flag w już uruchomionym środowisku Paddle odnosi na tym sprzęcie zamierzony skutek.

**Naprawa i odbiór.** Przekazuj tożsamość wybranej karty aż do procesu modelu. Po starcie zweryfikuj urządzenie i wersję. Przy zmianie silnika lub parametrów zarejestruj konkretną przyczynę, wykonaj jeden kontrolowany restart procesu i zapisz rzeczywiste parametry na stronie. Przetestuj wybór drugiej karty i tryb bez CUDA.

### W09 · Skrypty i silnik zwracają pozorny sukces

**P04, P06–P09 oraz analiza kodu** · [silnik 3246–3250](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L3246-L3250), [silnik 2492–2505](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2492-L2505), [START_OCR_AUTO.bat 212–245](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/START_OCR_AUTO.bat#L212-L245), [START_OCR_RTX3060Ti.bat 107–138](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/START_OCR_RTX3060Ti.bat#L107-L138), [START_OCR_RYZEN1700.bat 104–130](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/START_OCR_RYZEN1700.bat#L104-L130)

| Skrypt | Co potwierdzono | Co zmienić |
|---|---|---|
| [POBIERZ_SLOWNIKI.bat 29–47](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/POBIERZ_SLOWNIKI.bat#L29-L47) | Bez silnika proces zakończył się sukcesem. Funkcja pobierania drukuje podsumowanie, ale przy awarii obu źródeł nie zwraca jednoznacznego stanu. | Raportuj pełny i częściowy wynik pobierania. |
| [POPRAW_SLOWNIKIEM.bat 79–101](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/POPRAW_SLOWNIKIEM.bat#L79-L101) | Przy braku silnika kod procesu wynosi 0. Także Python przy braku słownika wraca z funkcji po komunikacie o błędzie. | Ustal kod dla braku wejścia, słowników i błędu konwersji. |
| [AKTUALIZUJ_OCR.bat 118–148](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/AKTUALIZUJ_OCR.bat#L118-L148) | Przy braku środowiska kod procesu wynosi 0. | Rozróżnij anulowanie, brak instalacji i ukończoną aktualizację. |
| [START_OCR_AUTO.bat 222–245](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/START_OCR_AUTO.bat#L222-L245) | Próba braku silnika poprawnie zwróciła błąd. Po normalnym wywołaniu OCR kod trafia jednak do `DONE` i kończy się zerem. Identyczny schemat końcowy mają dwa skrypty sprzętowe. | Przechwyć kod od razu po procesie potomnym, przed komunikatami i pauzą. |

**Odbiór.** Dla każdej akcji uruchom próbę sukcesu i błędu. System ma dostać kod różny od zera dla nieudanego zadania. Status częściowy musi wskazywać, które wyniki zachowano.

### W10 · Można oznaczyć niesprawną instalację jako gotową

**Analiza kodu** · [AKTUALIZUJ_OCR.bat 61–83](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/AKTUALIZUJ_OCR.bat#L61-L83), [AKTUALIZUJ_OCR.bat 92–114](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/AKTUALIZUJ_OCR.bat#L92-L114), [START_OCR_AUTO.bat 154–197](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/START_OCR_AUTO.bat#L154-L197), [requirements_cpu.txt 1–5](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/requirements_cpu.txt#L1-L5), [requirements_gpu.txt 1–5](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/requirements_gpu.txt#L1-L5)

Aktualizator zmienia aktywne środowisko w miejscu. Po odnotowaniu błędu zapisuje `.installed_ok`. Test importu nie warunkuje utworzenia znacznika. Skrypt startowy ufa jego istnieniu. Zależności i modele nie mają wspólnie przypiętych wersji, a PaddlePaddle instaluje się osobno w BAT. Ścieżka rozwojowa GPU instaluje projekt Git bez jawnego dodatku `doc-parser` używanego w pliku GPU. To rozbieżność konfiguracji, bez potwierdzenia awarii instalatora.

W plikach [START_OCR_RYZEN1700.bat 40–43](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/START_OCR_RYZEN1700.bat#L40-L43) i [AKTUALIZUJ_OCR.bat 19–21](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/AKTUALIZUJ_OCR.bat#L19-L21) kolejność wyboru starych i nowych środowisk CPU jest różna. Gdy oba istnieją, aktualizacja może trafić do innego środowiska niż używane przez Ryzen.

**Naprawa i odbiór.** Ujednolić wybór środowiska i zapisywać jego ścieżkę w logu. Instalować obok dotychczasowej wersji. Aktywować dopiero po imporcie, wczytaniu modelu i odczycie testowym PL. Zasymulować nieudaną aktualizację i potwierdzić, że działa poprzednia wersja. Sam znacznik bez kontroli interpretera i zestawu wersji nie wystarcza.

## Średni priorytet

| ID | Obserwacja i źródło | Zalecenie oraz kryterium sprawdzenia |
|---|---|---|
| M01 | Skrypty dopuszczają Python 3.9. Silnik już przy deklaracji `str \| None` korzysta z mechanizmu wprowadzonego w 3.10, bez odroczonych adnotacji. [silnik 115–116](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L115-L116), [START_OCR_AUTO.bat 16–34](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/START_OCR_AUTO.bat#L16-L34), [START_OCR_RTX3060Ti.bat 15–33](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/START_OCR_RTX3060Ti.bat#L15-L33), [START_OCR_RYZEN1700.bat 15–33](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/START_OCR_RYZEN1700.bat#L15-L33). [Dokumentacja Pythona](https://docs.python.org/3.10/whatsnew/3.10.html#pep-604-new-type-union-operator). | Ustal wspólną, przetestowaną listę wersji Pythona i Paddle. Odrzuć niewspieraną wersję przed instalacją. W audycie uruchomiono wyłącznie Python 3.12. |
| M02 | V10–V13. Dla listy ramek odczyt był poprawny. Gdy `rec_polys` jest wieloelementową tablicą NumPy, dwa wyrażenia z `or` zgłaszają `ValueError`. Nie wykazano, że każda wersja Paddle zwraca taki typ. [silnik 1607–1621](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L1607-L1621), [silnik 1644–1658](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L1644-L1658). | Sprawdzaj jawnie brak i długość danych. Ujednolić format ramek i odróżniać geometrię oszacowaną od odczytanej. Nie stosować testów pikselowych do wymyślonych współrzędnych. |
| M03 | V02–V05, V14. Prosta tabela 3 × 3 i dwa scalenia zostały rozpoznane. Po obrocie o 5° detektor nie zwrócił tabeli. [silnik 1159–1227](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L1159-L1227), [silnik 1704–1759](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L1704-L1759). | Prostować całą stronę przed detekcją siatki. Theil–Sen w v18 pracuje lokalnie przy cytatach. Zachować odwzorowanie współrzędnych i powtórzyć test na kilku kątach, rozdzielczościach i rzeczywistych skanach. |
| M04 | S03, S04, S07. Poprawnie złożono „rozwiązanie”, ale powstało też „białoczerwony”. Ta sama reguła występuje w komórkach, akapitach, przypisach i między stronami. [silnik 1096–1103](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L1096-L1103), [silnik 2018–2025](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2018-L2025), [silnik 2265–2269](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2265-L2269), [silnik 2301–2304](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2301-L2304). | Jedna reguła porównująca formę z dywizem i bez. Gdy obie są dopuszczalne albo brak danych, pozostawić propozycję użytkownikowi. |
| M05 | D02, D03, D11. W małych słownikach testowych zmieniały się `Hydro-Québec` i `Boole'a`. W rzeczywistym teście wszystkich 394 wpisów z dołączonym Hunspellem i bez SJP nie zmienił się żaden wpis. [silnik 2778–2805](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2778-L2805), [silnik 2807–2818](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2807-L2818). | To ryzyko zależne od aktywnego słownika. Dopasować pełne wpisy użytkownika przed dzieleniem słów. Sprawdzić apostrof prosty, typograficzny i łącznik. |
| M06 | D07, D09, D10. [slownik_pl/pl_PL.aff 1](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/slownik_pl/pl_PL.aff#L1) deklaruje ISO8859-2. [slownik_pl/pl_PL.dic 1](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/slownik_pl/pl_PL.dic#L1) deklaruje 348892, za nagłówkiem jest 348901 wierszy. Spylls załadował słownik. [silnik 2833–2841](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2833-L2841) podaje 252 własne hasła zamiast 394, bo dzieli przez dwa rozmiar zbioru wariantów. | Liczyć odrębne wpisy przed rozszerzeniem o małe litery. Wyjaśnić różnicę dziewięciu wierszy u źródła słownika. Sam licznik nie dowodzi uszkodzenia zawartości. |
| M07 | D08, D13–D15. Brak SJP wyzwala próbę pobrania. Plik z jedną pozycją zostaje uznany za pobrany, po czym nie spełnia progu ładowania. Duża para plików o nieprawidłowym formacie przechodzi samą kontrolę rozmiaru. [silnik 2413–2453](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2413-L2453), [silnik 2461–2489](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2461-L2489), [silnik 2843–2878](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2843-L2878). | Dodać tryb lokalny oraz spójne kryterium odbioru. Przed aktywacją odczytać format i odpytać kilka znanych form. Przy błędzie zachować poprzednią parę. Próby nie pobierały bieżących plików z sieci. |
| M08 | E04, E06, E07. Wyjściem jest pojedynczy pakiet OPF 3.0 z NCX. Trzy nagłówki dały dwa wpisy. Wiersz zaczynający się od `#` w kodzie utworzył nowy rozdział. [silnik 509–523](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L509-L523), [silnik 614–623](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L614-L623), [silnik 647–667](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L647-L667), [silnik 2278–2287](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2278-L2287). | Podział według drzewa dokumentu. Testować wielopoziomową nawigację, sekcje z kodem oraz osobno każde deklarowane wydanie. Opisać precyzyjnie obecny format w instrukcji. |
| M09 | E08. Po błędzie XML kod zamienia całą sekcję na tekst w akapitach. Zniknął semantyczny nagłówek H2. [silnik 473–506](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L473-L506). | Zachować poprawne bloki, zgłosić sekcję i typ awarii. Sprawdzać po naprawie obecność nagłówków, tabel oraz powiązań not. |
| M10 | J09. Dla obcej próbki zapisano autora „Witold Kieżun”. Dane książki są w obu funkcjach. Filtry HDv4 i strona 154 powtarzają się w BAT. [silnik 2983–2994](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2983-L2994), [silnik 3239–3245](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L3239-L3245), [START_OCR_AUTO.bat 63–69](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/START_OCR_AUTO.bat#L63-L69), [CZYTAJ_MNIE.txt 21–26](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/CZYTAJ_MNIE.txt#L21-L26). | Tytuł i autor z metadanych lub parametrów, przy braku danych nazwa pliku i pusty autor. Wybierać jawnie źródło. Dawny test przenieść do osobnej procedury regresji. |
| M11 | P05. Zapis wygenerowanego BAT na Windows dał dwie sekwencje CR CR LF. [silnik 253–257](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L253-L257). Skrypty używają też wspólnego pliku pomocniczego [START_OCR_AUTO.bat 51–60](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/START_OCR_AUTO.bat#L51-L60). | Ustalić jeden sposób zapisu końców linii i unikalny plik zadania albo przekazywać zwykłe dane. Test P05 mierzy bajty, bez dowodu na awarię polecenia. |
| M12 | Analiza kodu. Wszystkie skrypty uruchamiają opóźnione rozwijanie zmiennych. Przy ścieżkach z wykrzyknikiem potrzebna jest próba zachowania nazwy. [START_OCR_AUTO.bat 1–4](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/START_OCR_AUTO.bat#L1-L4), [POPRAW_SLOWNIKIEM.bat 51–64](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/POPRAW_SLOWNIKIEM.bat#L51-L64). | Obsłużyć ścieżki zawierające spacje, polskie litery i `!`. Dla braku lub wielu plików wyświetlić wybór, bez automatycznego użycia pierwszego znalezionego MD. |

## Utrzymanie, wydajność i ochrona danych

Poniższe punkty wynikają głównie z przeglądu kodu. Nie przedstawiają pomiarów czasu ani zużycia pamięci na komputerach docelowych.

- **N01 · Architektura.** [silnik 2983–3231](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2983-L3231) łączy dobór urządzenia, renderowanie, rozpoznawanie, skład i trzy formaty wyjściowe. Wydziel kontrakty wyniku strony, zapisu roboczego i publikacji. Zacznij od testów opisujących wyniki, zanim zmienisz granice modułów. Dwie ścieżki PP i VL dostarczają różne dane. Tryb VL korzysta z Markdownu modelu, a CPU i Turbo z ramek i własnej analizy obrazu.
- **N02 · Pamięć.** [silnik 3110–3167](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L3110-L3167) utrzymuje równocześnie obrazy bazowe, maski i czasem render o większej skali. [silnik 3203–3224](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L3203-L3224) i [silnik 582–615](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L582-L615) gromadzą teksty stron oraz sekcje XHTML. [silnik 2830–2859](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2830-L2859) przechowuje warianty pisowni słów w pamięci. Mierz szczyt RAM dla zwykłej strony, tabeli, strony z przypisami i długiej książki. Najpierw zbadaj odczyt wycinków i zwalnianie buforów, następnie zwiększaj równoległość.
- **N03 · Koszt obliczeń.** [silnik 1325–1335](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L1325-L1335) przegląda kombinacje przesunięć końców przekątnej. [silnik 2684–2761](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2684-L2761) zawiera ograniczenia kosztu, liczby stanów i kandydatów korektora. Klucz odwiedzonych stanów jest samym wyrazem, choć możliwe następne edycje zależą również od wykorzystanych limitów. Przed zmianą porównaj na małym słowniku z pełnym przeszukaniem. Nie potwierdzono błędnego wyboru wynikającego wyłącznie z tego klucza.
- **N04 · Wyjątki i diagnostyka.** [silnik 135–172](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L135-L172) może ukryć przyczynę braku wykrycia GPU. [silnik 2996–3005](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2996-L3005) ustawia opcje procesu, a [silnik 3013–3017](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L3013-L3017) i [silnik 3201](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L3201) pokazują zamknięcie dokumentu na ścieżce sukcesu. Zapewnij zamknięcie także po wyjątku. Loguj stronę, wersje, żądane i rzeczywiste urządzenie, czas etapów, pominięcia i przyczyny. Wyliczaj postęp z liczby stron faktycznie pozostających do wykonania.
- **N05 · Pliki tymczasowe.** [silnik 3047–3076](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L3047-L3076) usuwa PNG po pomyślnym rozpoznaniu VL, ale w katalogu roboczym pozostają teksty stron i wyniki pośrednie. Pokaż użytkownikowi położenie, wielkość i sposób usuwania danych projektu. Ogranicz domyślne logowanie treści książki. W przejrzanym kodzie pobieranie dotyczy m.in. narzędzi i słowników. Nie prowadzono pomiaru ruchu procesów zewnętrznych.
- **N06 · Dane z dokumentu.** [silnik 334–341](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L334-L341) i [silnik 465–470](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L465-L470) przekazują sformatowaną zawartość do HTML. Oddziel zwykły tekst OCR od zaufanego szablonu. Dopuść wyłącznie elementy i atrybuty niezbędne dla druku, tabel, not i kontrolowanego SVG. Odróżnij analizę poprawności XML od kontroli treści oraz odsyłaczy.
- **N07 · Reprodukowalność.** W drzewie tej rewizji nie ma własnego pakietu testów, workflow CI, zestawu wzorcowych stron ani jednoznacznego wykazu wersji modeli i źródeł danych. Dodaj niewielki korpus z zatwierdzonymi transkrypcjami, informacje o pochodzeniu słowników i modeli oraz ich warunkach dystrybucji. Weryfikuj wyniki przed i po aktualizacji.

## Co zachować przy migracji do Scan2eBook

| Mechanizm | Dowód i granice |
|---|---|
| Delikatne wyostrzanie i czyszczenie druku | V01 odróżnia samotny piksel od kropki przy pionowym znaku. [silnik 1115–1147](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L1115-L1147). |
| Rekonstrukcja siatki, przekątne i strzałki | V02, V04–V09, V14 potwierdzają działanie na syntetycznych figurach. V14 obejmuje dwa odczyty trójkątów za pomocą podstawionej funkcji. [silnik 1149–1293](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L1149-L1293), [silnik 2028–2161](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2028-L2161). |
| Korekta cudzysłowu oparta na obrazie | Q03 i Q04 przywróciły „nastawienia na pracownika” na wyrenderowanym wierszu prostym i pochylonym o 6 px na 800 px. To próba z Times New Roman 36 px i znaną ramką. Q02 pokazuje, że ścieżka wstawienia po `,,` nie działa samodzielnie w tej próbce. H02 odtwarza ten zapis inną regułą. [silnik 1679–1895](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L1679-L1895). |
| Ważone reguły i ochrona skrótów | D01, D12, D16. Zachowaj 20 zamian A, 26 B1, 12 B2, ograniczenia i premie częstotliwości. Zmień moment liczenia statystyk. [silnik 2345–2391](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2345-L2391), [silnik 2655–2664](https://github.com/odyn1982/OCR-Skrypt/blob/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a/ocr_silnik.py#L2655-L2664). |
| Przypisy oraz skład EPUB | F01, F02, F10, T01, E01–E04, E10. Zachowaj poprawne przypadki odtworzenia 16, mikrotypografię oraz nawigację między plikami. |

## Proponowana kolejność napraw

1. **Ochrona plików.** K01, K02, W01 i W09. Konflikty zatrzymywać przed startem. Oddzielić wyniki próbne od pełnych. Zapis roboczy ma potwierdzać ukończenie strony. Wymagać kontroli J01–J08 i J14–J16.
2. **Ochrona treści książki.** K03 i W02–W06. Najpierw zbudować strukturę stron i przypisów, następnie chronić kod i własne wpisy oraz zliczać statystyki. Odbierać przez porównanie akapitów, komórek, odsyłaczy i treści przed oraz po wznowieniu.
3. **Przewidywalna instalacja i sprzęt.** W08, W10, M01, M02, M07. Zweryfikować jeden rzeczywisty wariant CPU PL, dopiero potem Turbo i VL. Sprawdzić zestawy Ryzen 7 1700 z GTX 1050 Ti, RTX 3060 Ti oraz komputer bez NVIDIA. Przetestować wymuszoną awarię aktualizacji na kopii środowiska.
4. **Publikacja.** W07, M08–M10. Walidować zasoby i wszystkie linki. Zapisać wersję walidatora oraz wyniki dla książki z ilustracjami, ukośnym nagłówkiem i notami w innym rozdziale. Osobno potwierdzić czytelność na urządzeniu.
5. **Pomiar jakości.** Zestawić ręcznie oznaczone skany z odczytem bez korekty i po korekcie. Podawać CER/WER, utracone fragmenty, zmiany poprawnych słów, trafność powiązań not, struktury tabel i kolejności czytania. Dodać czas na stronę i szczyt RAM/VRAM z opisem sprzętu. Nie ustalać progu jakości bez danych odniesienia.

## Jak odtworzyć próby

Pakiet zawiera [skrypt](testy_audytu.py), [wejściowe przykłady tekstowe](Przypadki_v18.json), [wersje bibliotek audytu](requirements_audyt.txt) i [wynik kontrolny](wyniki.json). Są to zależności testów, bez pełnego środowiska Paddle. Badanie wykonano pod Windows z Pythonem 3.12.10. Skrypt sprawdza identyfikatory źródeł i odmawia pracy na innej rewizji. Nie instaluje aplikacji, nie pobiera modeli i nie zapisuje w oryginalnym repozytorium.

Przykład w PowerShell z katalogu zawierającego skrypt. Zmienna `$repo` ma wskazywać katalog rozpakowanej [badanej rewizji](https://github.com/odyn1982/OCR-Skrypt/archive/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a.zip). Przygotowanie środowiska przez pip wymaga dostępu do pakietów.

```powershell
$repo = 'C:\projekty\OCR-Skrypt-cd55d3b6c07726aeefe8a6163b082d0f1d0f710a'
py -3.12 -m venv .venv-audyt
.\.venv-audyt\Scripts\python.exe -m pip install --only-binary=:all: -r requirements_audyt.txt
.\.venv-audyt\Scripts\python.exe -I -B -X utf8 testy_audytu.py $repo --output proba-lokalna.json
```

Skrypt chroni istniejący wynik przed nadpisaniem. Dla ponownego uruchomienia podaj nową nazwę pliku wynikowego. Odtworzenie obserwacji v18 jest poprawnym zakończeniem skryptu nawet wtedy, gdy dana obserwacja odbiega od celu. P05–P09 wymagają Windows, Q03–Q04 pliku `times.ttf`. Użyty skrót czcionki widnieje w JSON. Testy oznaczone J wykorzystują jednorazowe próbki w katalogu tymczasowym. Nie przeprowadzaj próby konfliktu na własnej książce.

Aby badać kolejną wersję, przygotuj osobne testy zgodności z kolumną „Cel”. Zachowaj oryginalny raport jako punkt porównania. Nie zmieniaj historycznych obserwacji tylko po to, aby nowsza implementacja je powielała.
