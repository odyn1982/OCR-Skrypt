# OCR-Skrypt v19 · raport napraw i regresji

**16 grudnia 2026** · Windows x64 · CPython 3.12.10 · punkt odniesienia [v18, cd55d3b6](https://github.com/odyn1982/OCR-Skrypt/commit/cd55d3b6c07726aeefe8a6163b082d0f1d0f710a)

## Wynik

W [audycie v18](audyt-v18/RAPORT.md) 43 ze 103 prób spełniały cel. Po poprawkach wszystkie 103 próby spełniły kryteria v19. Wykonano też 18 dodatkowych testów integracyjnych. Żaden nie zakończył się błędem. Wynik dotyczy dobranych przypadków brzegowych. Nie określa dokładności rozpoznawania dowolnego skanu.

| Sprawdzenie | Wynik lokalny | Zakres |
|---|---|---|
| [Regresja](../tests/regresja.py) | 103/103 | [Wyniki JSON](wyniki-v19.json) z obserwacją, celem i identyfikatorem każdej próby. Wykonano też warianty zależne od Windows i czcionki Times New Roman. |
| [Integracja](../tests/test_integracja.py) | 18/18 | Pliki, blokady zapisu, cofanie zmiany, przypisy, znaki specjalne, znaczniki, awarie, wersjonowanie oraz uruchomienie BAT przez cmd.exe. |
| [PaddleOCR na CPU](../tests/smoke_ocr.py) | odczyt i wznowienie prawidłowe | PDF wygenerowany w pamięci, Arial, bez korekty słownikowej. Odczyt po zamianie liter na małe zgadzał się z tekstem „polska książka czytam tekst po polsku.”. Drugi przebieg pominął stronę, oba konstruktory modeli były w nim zablokowane. |
| [EPUBCheck 5.4.0](../tests/epub_fixture.py) | 0 błędów i 0 ostrzeżeń | Java 21, publikacja z ilustracją PNG, tabelą z SVG, zagnieżdżonym spisem i przypisem. |
| Słowniki | pozytywny | Praca na lokalnym pl_PL, kontrola 394 własnych haseł. Oddzielnie pobrano i zweryfikowano odm.txt SJP (71 889 905 bajtów) w tymczasowym katalogu. |
| GPU, VL i błędna aktualizacja | symulacja | Zastępniki Paddle i procesów sprawdzają wybór i przekazywanie urządzenia, stan po awarii oraz zachowanie wcześniejszej instalacji. Brak sprzętowego potwierdzenia inferencji CUDA i VL. |

[Oryginalny skrypt audytu](audyt-v18/testy_audytu.py), [obserwacje](audyt-v18/wyniki.json) oraz [katalog prób](audyt-v18/DOWODY.md) pozostają materiałem historycznym v18. Regresja ma osobny skrypt. Używa tych samych identyfikatorów i [wejściowych wzorców](../tests/Przypadki_v18.json). Zmieniono sposób pomiaru tam, gdzie zmienił się interfejs. Przykładowo D05–D06 przygotowują cały korpus, E05 porównuje zawartość binarną obrazu, J05 uszkadza zapis JSON, J07–J08 wymagają odmowy, J17 odczytuje urządzenie i stan z zapisu strony. W P11–P12 jawny błąd nieobsługiwanego parametru urządzenia jest bezpiecznym zakończeniem. Testy z atrapami sprawdzają zachowanie aplikacji przy określonej odpowiedzi biblioteki.

## Mapa 32 ustaleń

Oznaczenia prób odpowiadają [aneksowi audytu](audyt-v18/DOWODY.md). Nazwy zaczynające się od `test_` wskazują dodatkowe testy integracyjne. Ograniczenia i pomiary pozostające do wykonania są wymienione wprost.

### Ochrona treści

| ID | Zmiana | Kontrola |
|---|---|---|
| K01 | [Zapis](../ocr_storage.py) sprawdza rozszerzenie i aliasy pliku źródłowego dla MD, HTML i EPUB. Powstaje komplet w katalogu tymczasowym. Blokada chroni etap podmiany, historia zawiera poprzednią wersję. Przy wyjątku w trakcie podmiany program próbuje przywrócić poprzednie pliki. | J13, J16, test_alias, test_rollback, test_probe_rejects_pdf, test_missing_image_preserves_current_version |
| K02 | Manifest wiąże SHA-256 PDF z parametrami renderowania, wersjami, profilem urządzenia i rewizją modelu. Surowe strony i odwołania do obrazów mają sumy kontrolne. Wznawiane są tylko stany ok i blank. Niepełny odczyt, obcy plik i zastępczy wynik CPU wymagają ponowienia. | J01–J06, J10, J17, test_versions_invalidate_cache, test_cache_survives_library_flags, test z prawdziwym modelem CPU |
| K03 | Ponowny skład przetwarza kolejne sekcje i zachowuje akapity między nimi. Komentarze pozycyjne w trybie końcowym umożliwiają powrót do wcześniejszego układu, także dla powtarzanych numerów. | F05–F10, J12, test_idempotent_end_and_back |

### Przetwarzanie i instalacja

| ID | Zmiana | Kontrola |
|---|---|---|
| W01 | Zakres musi spełniać 1 ≤ początek ≤ koniec ≤ liczba stron. Walidacja poprzedza załadowanie modelu zadania. Nazwa fragmentu zawiera numery stron. | J07–J08, J14–J16, test_bad_interval_stops_before_model |
| W02 | Zachowanie tytułów, dolnych not i granic pustych stron. Podział na kolumny oraz ograniczenie usuwania nagłówków do powtórzeń na kilku stronach. | S01–S02, S05–S06, S08, test_running_header |
| W03 | Po niepełnym odczycie tabeli jest ponowienie i komunikat. Nieodczytana strefa przypisów trafia do głównego OCR. Strona z widoczną treścią i pustym wynikiem zatrzymuje publikację. | V06–V09, V14, J06. Ręczna weryfikacja złożonych stref wciąż potrzebna. |
| W04 | Dokładne numery odsyłaczy są rezerwowane przed próbami odtworzenia cyfry. Obsługa not mieszanych, numerów trzycyfrowych oraz ochrony istniejących kotwic. | F01–F10, S08, J12 |
| W05 | [Reguły tekstu](../ocr_text.py) chronią kod, składnię odsyłaczy, znaczniki, listy i wymuszone łamania linii podczas korekty. | H01–H10, D04, Q01–Q04, T01, test_code_and_links |
| W06 | Zamrożenie statystyk całego wybranego zbioru przed korektą, w tym odczytów z dysku. Przełączniki słownika i heurystyk działają w korekcie pliku. | D05–D06, J11, test_offline_fix |
| W07 | [Eksport](../ocr_export.py) osadza lokalne ilustracje, sprawdza zasoby i cele odsyłaczy oraz oznacza sekcje SVG. Brak obrazu zatrzymuje publikację. | E01–E05, E09–E10, test_missing_image_preserves_current_version, EPUBCheck |
| W08 | Wybór indeksu, sprawdzenie urządzenia Paddle i przekazanie go do adaptera. Po NotImplementedError w Turbo powstaje nowy model CPU, zapis ma stan fallback. Pozostałe błędy są zgłaszane. | P01–P03, P10–P13, J17, test_gpu_smoke_uses_selected_card. Symulacja. |
| W09 | BAT przekazują kod procesu. Polecenia zgłaszają błędy plików, słowników i instalacji. Przerwanie w Pythonie ma kod 130. | P04–P09, D15, test_drag_and_drop_in_bat |
| W10 | [Instalator](../ocr_start.py) przygotowuje nowe środowisko obok poprzedniego, wykonuje pip check, importy i próbę OCR w wybranym trybie. Aktywacja przez podmianę wskaźnika. Kolejny tryb GPU jest testowany przed użyciem. | test_bad_upgrade_keeps_previous_marker, test_gpu_smoke_uses_selected_card, odczyt CPU |

### Zgodność i jakość

| ID | Zmiana | Kontrola |
|---|---|---|
| M01 | Program uruchamiający dopuszcza Python 3.11–3.12, preferuje 3.12. | Lokalnie sprawdzono 3.12.10. Nie wykonano testu na 3.11. |
| M02 | Listy i tablice NumPy są sprawdzane jawnie. Brak rzeczywistej ramki wyłącza korektę wymagającą współrzędnych. | V10–V13, Q03–Q04 |
| M03 | Mocne linie siatki wyznaczają wspólny obrót dla obu rozdzielczości. | V02–V05, V14, w tym tabela obrócona o 5° |
| M04 | Wspólne reguły składania wyrazów i ochrona złożeń typu „biało-czerwony”. Na granicy stron dostępna jest dodatkowa kontrola słownika. | S03–S04, S07, H10 |
| M05 | Ochrona całych haseł zawierających apostrof i dywiz przed korektą części. | D02–D03, D11–D12, D16 |
| M06 | Nagłówek DIC odpowiada 348 901 wpisom. Zawartość haseł i kodowanie ISO-8859-2 pozostają bez zmian. Komunikat dla słownika własnego liczy unikalne wpisy źródłowe. | D07, D09–D11 |
| M07 | Korekta korzysta z lokalnych danych. Pobieranie na osobne polecenie sprawdza wielkość i format, dla Hunspell także próbne słowa. Przy błędzie podmiany pary odtwarza poprzednie pliki. | D08, D13–D15, pobranie SJP |
| M08 | EPUB 3 z nawigacją H1–H3 i NCX. Nagłówki w blokach kodu są pomijane. | E04, E06–E07, EPUBCheck |
| M09 | Lokalna naprawa znaczników z ostrzeżeniem zachowuje poprawne bloki, w tym nagłówki. | E08, test_oblique_header_and_epub |
| M10 | Domyślny tytuł z nazwy, autor pusty. Parametry metadanych i jawny wybór pliku, pierwsza strona jako domyślny test. | J09, test_filename_selection |
| M11 | Zwykły start nie wymaga pośredniego BAT. Opcjonalny zapis profilu tworzy pojedyncze CRLF. | P05, test_probe_rejects_pdf |
| M12 | Wyłączono opóźnione rozwijanie zmiennych w BAT. Ścieżki są cytowane, przy wielu plikach wymagany jest wybór. | test_filename_selection, test_drag_and_drop_in_bat z polskimi znakami, spacjami i wykrzyknikiem |

### Zalecenia techniczne

| ID | Realizacja i granice weryfikacji |
|---|---|
| N01 | Wydzielono uruchamianie, zapis, obróbkę tekstu i eksport. [Silnik](../ocr_silnik.py) rozdziela odczyt PP i VL oraz wspólne składanie. Testy J obejmują przepływ dokumentu. |
| N02 | Bufory strony są zwalniane po odczycie. Dodatkowy render powstaje dla tabel lub przypisów. Przed korektą zwalniany jest model. Teksty stron nadal są przechowywane w pamięci. Brak pomiaru szczytu RAM na wielusetstronicowej książce. |
| N03 | Stan wyszukiwania obejmuje wyraz, liczbę edycji i wykorzystane zamiany B. Usunięto powtórzenia kandydatów. Zachowano limity i ważone reguły. D01–D06 i D16 obejmują wybrane wyniki, bez dowodu optymalności dla całego słownika. |
| N04 | Zamknięcie PDF i obrazów także przy wyjątku. Widoczny stan, faktyczne urządzenie, ścieżka robocza, pominięcia i ETA dla pozostałej pracy. Wersje są w manifeście. J01–J08, J17. |
| N05 | Osobny katalog tymczasowy predykcji VL. J10 i test_vl_temp_cleanup_after_error. [Instrukcja](../CZYTAJ_MNIE.txt) podaje sposób kontroli rozmiaru i usuwania plików. |
| N06 | Dozwolony zestaw elementów i atrybutów podczas generowania HTML i XHTML, kontrola lokalnych ilustracji i odsyłaczy. Testy E oraz test_escaped_text_and_active_content. Nie jest to pełny audyt bezpieczeństwa dowolnego HTML. |
| N07 | Dodano dane testowe, generowane próbki, wersje bezpośrednich zależności i [testy Windows w GitHub Actions](../.github/workflows/regresja.yml). Wagi modeli i pakiety przechodnie nie są częścią wydania. |

## Jak powtórzyć testy

Wykonaj w katalogu głównym v19 w PowerShell. Pełny zestaw wymaga Windows i czcionki Times New Roman. Bez niej pomijane są Q03 i Q04. Poza Windows pomijane są P05–P09 i próba przeciągania na BAT.

```powershell
py -3.12 -m venv .venv-test
$py = '.\.venv-test\Scripts\python.exe'
& $py -m pip install -r tests\requirements.txt
& $py -B -X utf8 tests\regresja.py --json wynik-lokalny.json
& $py -B -X utf8 -m unittest discover -s tests -p "test_*.py" -v
& $py -B -X utf8 tests\epub_fixture.py proba.epub
java -jar C:\narzedzia\epubcheck\epubcheck.jar proba.epub
```

Ostatnie polecenie wymaga osobnego [EPUBCheck](https://github.com/w3c/epubcheck/releases/tag/v5.4.0) i Javy. Dostosuj ścieżkę do lokalnej instalacji. Dla rzeczywistej próby CPU użyj osobnego środowiska. Pierwsze uruchomienie wymaga pobrania modeli.

```powershell
py -3.12 -m venv .venv-cpu
$cpu = '.\.venv-cpu\Scripts\python.exe'
& $cpu -m pip install -r requirements_cpu.txt
& $cpu -m pip check
& $cpu -B -X utf8 tests\smoke_ocr.py cpu
```

W lokalnej próbie CPU użyto PaddlePaddle 3.3.1, PaddleOCR i PaddleX 3.8.0, modeli PP-OCRv6_medium_det i PP-OCRv6_medium_rec. Załadowany OpenCV zgłaszał 4.10.0. Środowisko testowe miało też zainstalowany pakiet opencv-python-headless. Zestaw dla użytkownika wskazuje opencv-contrib-python. Dla Turbo i VL instalator uruchamia analogiczną próbę ze wskazanym indeksem GPU.

## Dane i ograniczenia

- Para pl_PL i własne hasła pochodzą z drzewa v18. Źródła pobierania to [LibreOffice](https://github.com/LibreOffice/dictionaries/tree/master/pl_PL) i [SJP](https://sjp.pl/sl/odmiany/). Modele pobiera [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR). Przed dalszą dystrybucją zewnętrznych zasobów sprawdź warunki ich dostawców. Do ZIP nie dołączono pobranego SJP ani wag.
- Wymiana każdego pliku jest atomowa, ale awaria zasilania pomiędzy trzema podmianami może pozostawić różne wersje. Instrukcja opisuje historię i blokadę. Dane wcześniej utracone przez v18 trzeba odzyskać ze źródła.
- Zmiana zewnętrznych wag pod tą samą nazwą wymaga zmiany `--model-revision` lub uruchomienia z `--refresh`. Skład i korekta opierają się na heurystykach. Rzadkie konstrukcje Markdown, wielopoziomowe tabele i złożone przypisy wymagają kontroli czytelnika.
- Do weryfikacji sprzętowej pozostają obie ścieżki GPU, zmiana kolejności kart CUDA oraz instalacja na wymienionych w audycie zestawach Ryzen i RTX. Nie mierzono CER, WER ani wydajności na reprezentatywnej kolekcji skanów.
