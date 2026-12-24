# Audyt kodu OCR-Skrypt v21

**24 grudnia 2026** · commit [66ca387](https://github.com/odyn1982/OCR-Skrypt/commit/66ca3878baf234d5fae4cf6dc495942e23f18309) · Linux, Python 3.12 i 3.11, PaddleOCR 3.8.0 na CPU

## Wynik

Dotychczasowe testy przechodzą, ale nie wykrywają dwóch błędów krytycznych, które wystąpiły też z prawdziwym modelem OCR:

1. Program usuwa z tekstu samodzielne „i”, „I” oraz „1” i wstawia strzałki, jeśli pismo przypomina Times o wielkości około 12 pt.
2. Jedna pusta strona z kurzem albo ilustracja bez tekstu blokuje wydanie całej książki.

Znaleziono 2 błędy krytyczne, 5 wysokich, 12 średnich i 11 niskich. Do czasu naprawy K1 trzeba porównywać wyniki ze skanem, szukając znaków ↓ ↑ ↕. Podczas audytu kod programu nie był zmieniany.

Błędy K1–K2, W1–W5 i M1–M8 można odtworzyć skryptem [proby_audytu.py](proby_audytu.py). W v21 wszystkie 18 prób bez modelu wykazywało błąd, próba K1 z modelem również. W v22 żadna nie wykazuje błędu.

## Stan napraw w v22

Naprawiono 28 z 30 ustaleń. M12 jest naprawione częściowo, a N5 pozostało bez zmian. Numery wierszy w dalszej części raportu dotyczą zbadanego commitu v21.

| ID | Stan | Uwagi |
|---|---|---|
| K1 | naprawione | 0 pomyłek na 20 480 samotnych znakach w 16 krojach Microsoftu. Po rozmyciu i obrocie została 1 na 16 632. Ceną jest pomijanie około 4% prawdziwych strzałek więcej niż w pierwszej wersji poprawki. |
| K2 | naprawione | Strona, której nie odczytano, dostaje w książce znacznik i trafia na listę do sprawdzenia. |
| W1 | naprawione | 0 błędów w tych samych 1600 podziałach. Na 4590 podziałach losowych haseł słownika zostały 42 błędy, głównie w złożeniach na „-o”, np. „mikroczujnik”. „Ping-pong” nadal traci łącznik. |
| W2–W5, M1–M8 | naprawione | |
| M9, M10 | naprawione, niesprawdzone na sprzęcie | Zmiany potwierdzają testy bez karty graficznej i bez systemu Windows. |
| M11 | naprawione | CI używa Pythona 3.11 i 3.12 oraz prawdziwego modelu na CPU. Pokrycie instrukcji bez modelu wynosi 82%. |
| M12 | częściowo | Dodano informację o licencji słownika. Licencję kodu musi wybrać właściciel repozytorium. |
| N1–N4, N7–N10 | naprawione | Z `ocr_silnik.py` wydzielono pięć modułów, zostały w nim 983 wiersze. |
| N5 | bez zmian | Zakres porządków właściciel ustawił świadomie. Ochronę gałęzi `main` włącza się w ustawieniach repozytorium. |
| N6 | naprawione | Zmienione zostały 3 z 197 nazwisk i wyrazów obcych, przed poprawką 5. Kosztem ochrony nazw korekta pomija część błędów w wyrazach pisanych wielką literą w środku zdania: poprawia 206 z 328, wcześniej wszystkie. |
| N11 | naprawione | Wszystkie paczki mają ustalone wersje i sumy. Dla CVE-2026-137940 w Pillow nie wydano jeszcze poprawki. |

## Błędy krytyczne

### K1. Spójnik „i” zamieniany na strzałkę

[ocr_silnik.py:1318–1365](https://github.com/odyn1982/OCR-Skrypt/blob/66ca3878baf234d5fae4cf6dc495942e23f18309/ocr_silnik.py#L1318), maskowanie w wierszach 2854–2855.

`detect_standalone_arrows` szuka pionowych strzałek o wysokości 16–85 px i szerokości 7–26 px. Litera „i” z szeryfem u dołu spełnia te warunki. Program zamalowuje ją przed OCR i dopisuje „↓”.

| Źródło | Wynik PaddleOCR |
|---|---|
| Kierownik zna cele i zadania zespołu. | Kierownik zna celezadania zespołu. |
| Tom I omawia wiedzę i praktykę. | Tomomawia wiedzępraktykę. ↕ |
| Ludzie i pieniądze to środki firmy. | Ludziepieniądze to środki firmy. ↓ |

Po wyłączeniu samej detekcji strzałek ten sam model odczytał wszystkie trzy zdania bezbłędnie.

Odsetek samodzielnych „i” uznanych za strzałkę, na wygenerowanym druku:

| Krój i tryb | 10 pt | 10,5 pt | 11 pt | 12–14 pt |
|---|---|---|---|---|
| Liberation Serif (odpowiednik Times), CPU | 0% | 0% | 0% | 100% |
| Liberation Serif, Turbo | 0% | 100% | 100% | 100% |
| DejaVu Serif, CPU | 0% | 100% | 100% | 100% |
| Liberation Sans (odpowiednik Arial), CPU | 0% | 0% | 0% | 0% |

Przy 8–9 pt błąd dotyczył połowy wystąpień, ale tylko na idealnie ostrym obrazie. W Times 11 pt na CPU znikają też samodzielne „I” oraz „1”. Test instalacji używa kroju Arial, dlatego nie wykrywa problemu.

**Naprawa.** Odrzucać kandydatów leżących w wierszu tekstu i wymagać wysokości wyraźnie większej niż wysokość pisma. Dodać próbę z krojem szeryfowym. Najszybsze zabezpieczenie to wyłączenie strzałek pionowych.

### K2. Jedna strona bez tekstu blokuje całą książkę

[ocr_silnik.py:2981–2993](https://github.com/odyn1982/OCR-Skrypt/blob/66ca3878baf234d5fae4cf6dc495942e23f18309/ocr_silnik.py#L2981) oraz [2858–2861](https://github.com/odyn1982/OCR-Skrypt/blob/66ca3878baf234d5fae4cf6dc495942e23f18309/ocr_silnik.py#L2858).

Strona bez odczytu, która ma ponad 30 ciemnych pikseli, dostaje stan `unread`. Po przetworzeniu wszystkich stron program zgłasza błąd i nie zapisuje MD, HTML ani EPUB. Ponowienie daje ten sam rezultat, a opcji pominięcia strony nie ma.

Prawdziwy model potwierdził to dla pustej strony z 25 kropkami kurzu, pustej strony z cieniem brzegu i ilustracji bez tekstu. Podobnie strona z samą tabelą i plamką 10×10 px od razu przerywa zadanie, więc kolejne strony nie są już odczytywane.

Zatrzymanie jest celową decyzją z v19 (W03, próba J06). Chroni przed cichą utratą treści, lecz dla typowego skanu oznacza brak wyniku. Obejściem jest tylko dzielenie książki na zakresy.

**Naprawa.** Wydać książkę ze znacznikiem „[Strona N wymaga sprawdzenia]” i listą takich stron na końcu pracy. Próg kurzu odnieść do wielkości strony i pomijać pas przy krawędzi.

## Błędy wysokie

| ID | Miejsce | Problem | Kierunek naprawy |
|---|---|---|---|
| W1 | [ocr_text.py:64](https://github.com/odyn1982/OCR-Skrypt/blob/66ca3878baf234d5fae4cf6dc495942e23f18309/ocr_text.py#L64), [ocr_silnik.py:731](https://github.com/odyn1982/OCR-Skrypt/blob/66ca3878baf234d5fae4cf6dc495942e23f18309/ocr_silnik.py#L731) i [2635](https://github.com/odyn1982/OCR-Skrypt/blob/66ca3878baf234d5fae4cf6dc495942e23f18309/ocr_silnik.py#L2635) | Wyrazy przeniesione zostają z dywizem lub są źle łączone. Szczegóły niżej. | Najpierw sprawdzać formę sklejoną. |
| W2 | [ocr_silnik.py:1975](https://github.com/odyn1982/OCR-Skrypt/blob/66ca3878baf234d5fae4cf6dc495942e23f18309/ocr_silnik.py#L1975) | Wykrywanie kolumn miesza kolejność. W spisie treści najpierw są tytuły, potem same numery stron (potwierdzone z modelem). Dwa wiersze rozcięte na ramki w tekście jednokolumnowym trafiają prawą połową na koniec strony. Prawdziwe dwie kolumny z przypisem są przeplatane. | Wymagać, aby obie kolumny miały po wiele wierszy i wspólny pusty pas. Uwzględniać szerokość ramek, a pas przypisów pomijać. |
| W3 | [ocr_silnik.py:820](https://github.com/odyn1982/OCR-Skrypt/blob/66ca3878baf234d5fae4cf6dc495942e23f18309/ocr_silnik.py#L820) | Akapit ze strony mającej przypisy nigdy nie łączy się z następną stroną. „organiza-” i „cji” pozostają rozdzielone. W książkach naukowych dotyczy to wielu stron. | Łączyć treść strony przed separatorem, a przypisy dołączać po niej. |
| W4 | [ocr_silnik.py:724](https://github.com/odyn1982/OCR-Skrypt/blob/66ca3878baf234d5fae4cf6dc495942e23f18309/ocr_silnik.py#L724) i [727](https://github.com/odyn1982/OCR-Skrypt/blob/66ca3878baf234d5fae4cf6dc495942e23f18309/ocr_silnik.py#L727) | Reguły psują poprawny tekst: „(nie)pewność” → „(nie) pewność”, „mówił »tak« i” → „mówił»tak«i”. | Nie dodawać spacji po nawiasie wewnątrz wyrazu. Rozpoznawać układ »…«. |
| W5 | [ocr_text.py:161](https://github.com/odyn1982/OCR-Skrypt/blob/66ca3878baf234d5fae4cf6dc495942e23f18309/ocr_text.py#L161) | Przy `--fix-file` wszystko po pierwszym nagłówku „## Przypisy” staje się przypisami, razem z kolejnymi rozdziałami. | Kończyć sekcję na następnym nagłówku. |

### W1 w liczbach

Sprawdzono 1600 podziałów częstych wyrazów z list programu, według wzorców dzielenia `pyphen`. To udział w liście podziałów, nie częstość w książce.

| Miejsce podziału | Błędny wynik | Przykłady |
|---|---|---|
| W obrębie strony, mała litera | 4,4% | pro-ces, po-woli, no-wy, podstawo we |
| W obrębie strony, wielka litera | 28,9% | Pod-stawa, Cza-su |
| Między stronami | 22,8% | dy-rektor, cza-sem, współdziała nie |

Są trzy przyczyny:

- Hunspell uznaje „pro-ces” za poprawne, bo oba człony są wyrazami. Program sprawdza tę formę przed „proces”.
- `_fix_stray_hyphen` zamienia dywiz na spację przed „we” i „nie”.
- Przy złamaniu wiersza dokładnie na łączniku powstaje „przełożonypodwładny” i „Bielsko- Biała”. Pierwszy przykład README podaje jako obsłużony.

Prototyp reguły: jeśli forma sklejona jest w słowniku, sklej ją. Wyjątkiem jest człon na „-o” przed długim, poprawnym wyrazem. Jeśli poprawne są tylko oba człony, zostaw łącznik. Błędy spadły do 1 z 1600 (mała litera) i 5 z 1600 (wielka), a z 17 sprawdzonych złożeń zawiodło tylko „ping-pong”.

## Błędy średnie

| ID | Miejsce | Problem |
|---|---|---|
| M1 | [ocr_silnik.py:2079](https://github.com/odyn1982/OCR-Skrypt/blob/66ca3878baf234d5fae4cf6dc495942e23f18309/ocr_silnik.py#L2079) | Akapit wykrywany jest po odsunięciu o 26 px od najbardziej lewego wiersza całej strony. Przy pochyleniu 1° jeden akapit z 50 wierszy rozpada się na 13. Prostowanie działa tylko przy liniach siatki. |
| M2 | [ocr_silnik.py:1988](https://github.com/odyn1982/OCR-Skrypt/blob/66ca3878baf234d5fae4cf6dc495942e23f18309/ocr_silnik.py#L1988) i [1789](https://github.com/odyn1982/OCR-Skrypt/blob/66ca3878baf234d5fae4cf6dc495942e23f18309/ocr_silnik.py#L1789) | Zaokrąglanie wysokości do przedziałów zamienia kolejność ramek w wierszu, nawet przy różnicy 0,2 px. W symulacji z różnicą do 3 px dotyczyło to 4,7% par. |
| M3 | [ocr_silnik.py:1971](https://github.com/odyn1982/OCR-Skrypt/blob/66ca3878baf234d5fae4cf6dc495942e23f18309/ocr_silnik.py#L1971) | Numer strony pod przypisami staje się osobnym przypisem „45” (potwierdzone z modelem) albo końcówką ostatniego. |
| M4 | [ocr_text.py:6](https://github.com/odyn1982/OCR-Skrypt/blob/66ca3878baf234d5fae4cf6dc495942e23f18309/ocr_text.py#L6) | Wzory `$…$` nie są chronione. `\frac` zmienia się w `\trać`, `\left` w `\loft`. |
| M5 | [ocr_silnik.py:2661](https://github.com/odyn1982/OCR-Skrypt/blob/66ca3878baf234d5fae4cf6dc495942e23f18309/ocr_silnik.py#L2661) | Wyraz z numerem przypisu, np. „przelożony1”, nie jest poprawiany, bo korekta działa przed wydzieleniem odsyłaczy. |
| M6 | [ocr_export.py:96](https://github.com/odyn1982/OCR-Skrypt/blob/66ca3878baf234d5fae4cf6dc495942e23f18309/ocr_export.py#L96) | Nagłówek z przypisem lub pogrubieniem pokazuje w spisie treści EPUB surowy kod `<a class="fn-ref"…` lub `**`. |
| M7 | [ocr_start.py:106](https://github.com/odyn1982/OCR-Skrypt/blob/66ca3878baf234d5fae4cf6dc495942e23f18309/ocr_start.py#L106), [ocr_menu.py:190](https://github.com/odyn1982/OCR-Skrypt/blob/66ca3878baf234d5fae4cf6dc495942e23f18309/ocr_menu.py#L190) | W świeżym folderze korekta Markdownu wybiera bez pytania `README.md` programu. |
| M8 | [ocr_text.py:222](https://github.com/odyn1982/OCR-Skrypt/blob/66ca3878baf234d5fae4cf6dc495942e23f18309/ocr_text.py#L222) | Żywa pagina jest usuwana, gdy występuje na co najmniej połowie stron. Układ autor/tytuł na przemian lub nagłówek z numerem strony pozostaje w tekście. |
| M9 | [ocr_silnik.py:147](https://github.com/odyn1982/OCR-Skrypt/blob/66ca3878baf234d5fae4cf6dc495942e23f18309/ocr_silnik.py#L147) | Numer karty pochodzi z `nvidia-smi`, a CUDA domyślnie numeruje karty od najszybszej. Przy dwóch GPU można uruchomić inną kartę. Pomaga `CUDA_DEVICE_ORDER=PCI_BUS_ID`. Nie sprawdzono na sprzęcie. |
| M10 | [ocr_storage.py:73](https://github.com/odyn1982/OCR-Skrypt/blob/66ca3878baf234d5fae4cf6dc495942e23f18309/ocr_storage.py#L73) | Dla nazwy PDF o długości 71 znaków w `Documents\Ksiazki` ścieżka ilustracji VL ma 266 znaków, przy limicie Windows 259. To obliczenie, nie próba na Windows. Wystarczy skrócić sumy w nazwach. |
| M11 | [regresja.yml](https://github.com/odyn1982/OCR-Skrypt/blob/66ca3878baf234d5fae4cf6dc495942e23f18309/.github/workflows/regresja.yml) | CI nie uruchamia prawdziwego OCR ani Pythona 3.11. Pokrycie instrukcji wynosi 76%, w `ocr_silnik.py` 72%. Brakuje prób, w których detektory mają niczego nie znaleźć. |
| M12 | repozytorium | Publiczne repozytorium i ZIP nie zawierają licencji kodu ani informacji o licencji słownika pl_PL. |

## Błędy niskie i porządki

| ID | Uwaga |
|---|---|
| N1 | Strona odczytana w teście nie jest używana ponownie przy całej książce, bo pamięć podręczna zależy od nazwy wyniku. Nazwa ma też zdublowany zakres: `_test_cpu_1_str_1-1`. |
| N2 | Nieudane instalacje i kolejne aktualizacje zostawiają katalogi w `.ocr-env`. Po trzech nieudanych próbach zostały trzy. |
| N3 | Uszkodzony `cpu.json` daje komunikat „Błąd: 'folder'”. Lepiej potraktować go jak brak środowiska. |
| N4 | Numer wersji jest wpisany na sztywno w 7 plikach oprócz `VERSION`. Zadanie `publish-v21` trzeba ręcznie zmieniać przy każdym wydaniu. |
| N5 | Cotygodniowe porządki trwale usuwają wydania starsze niż trzy ostatnie oraz ślady nieudanych testów. Gałąź `main` nie jest chroniona. |
| N6 | Słownik zmienił 9 z 337 sprawdzonych nazwisk i wyrazów obcych (2,7%), np. Ranke → Rankę, das → dąs, work → werk. Pomoże pomijanie przypisów bibliograficznych lub wykrywanie języka. |
| N7 | Nagłówek z dwóch wierszy tworzy dwa rozdziały w EPUB. Wiersz zaczynający się od wtrącenia „– jak wiadomo –” rozpoczyna nowy akapit. |
| N8 | Czyszczenie HTML usuwa atrybut `style`, więc ginie wyrównanie kolumn (`---:`) i szerokość komórek z przekątną. |
| N9 | Mniejsze szkody reguł: „tak-nie” → „tak nie”, `5" i 7"` → „5„ i 7””, wcięcie listy o 2 spacje skrócone do jednej. |
| N10 | Martwy kod: `sanitize_xhtml_fragment` z tabelą encji, `_strip_existing_fn_links` (używane tylko w testach), drugie `continue` w wierszu 806, 4 powtórzone wyrazy w listach. Funkcje `extract_lines_*` prawie się powielają. `ocr_silnik.py` ma 3069 wierszy i warto wydzielić obraz, słownik oraz listy wyrazów. |
| N11 | Zależności pośrednie nie są przypięte ani sprawdzane sumami. `pip-audit` zgłasza dla Pillow 13.0.0 CVE-2026-137940 w `ImageMath`. Program nie używa tego modułu. |

## Co działa dobrze

- Zapis wyników jest etapowy, z kopią historii i przywróceniem po błędzie. Plik źródłowy jest chroniony przed nadpisaniem.
- Strony mają sumy kontrolne. Wznowienie odrzuca uszkodzone dane oraz zmieniony PDF.
- Czyszczenie HTML używa listy dozwolonych znaczników i adresów, a ilustracje spoza katalogu dokumentu są odrzucane. Nie znaleziono podatności do wykorzystania przez złośliwy dokument.
- Polecenia systemowe są uruchamiane bez powłoki. Akcje GitHub przypięto do commitów, uprawnienia są ograniczone, a proste wyszukiwanie nie znalazło haseł w historii.
- ZIP wydania v21 zgadza się z sumą SHA-256 i zawartością commitu.
- Testy przechodzą także na Pythonie 3.11, czego wcześniej nie sprawdzono.

## Zakres i ograniczenia

| Sprawdzenie | Wynik |
|---|---|
| Lektura | wszystkie moduły Python, BAT, workflow, zależności i dokumentacja użytkownika |
| `tests/regresja.py` | 96/96 na Pythonie 3.12 i 3.11. Pominięto 5 prób Windows i 2 zależne od Times New Roman. |
| Testy `unittest` | 35 uruchomionych, 33 zaliczone, 2 pominięte (Windows) |
| PaddleOCR 3.8.0 na CPU | wygenerowany PDF z 3 stronami, 3 strony bez tekstu oraz próba K1 z detekcją strzałek i bez niej |

Nie sprawdzono trybów Turbo i VL na GPU, plików BAT, instalatora na Windows ani skanów prawdziwych książek. Strony próbne wygenerowano, więc częstość błędów na rzeczywistych skanach może być inna. M1 opiera się na współrzędnych testowych. Strona pochylona o 1,2° z 25 wierszami nie rozpadła się w próbie z modelem, bo przesunięcie było na granicy progu.

## Proponowana kolejność

1. K1 i K2, z próbą na kroju szeryfowym w CI. Po K1 trzeba zmienić `processing` w kluczu pamięci podręcznej, inaczej wznowienie użyje uszkodzonych stron.
2. W1, W3 i W4, bo zmieniają treść niemal każdej książki.
3. W2, W5 oraz M1–M3. Zmiany składu w W2 i M1–M3 także wymagają nowego klucza.
4. Pozostałe średnie, następnie porządki.
