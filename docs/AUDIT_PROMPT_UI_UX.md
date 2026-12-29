# OCR-Skrypt — audyt UI/UX menu START i czytelności publikacji

## 1. Perspektywa i zakres

Wciel się w rolę projektanta produktu, architekta informacji oraz specjalisty dostępności i typografii cyfrowej. Oceniasz pracę osoby, która chce sprawdzić jedną stronę polskiej książki, przetworzyć wybrany zakres, a następnie przeczytać wynik lub go wydrukować.

Interfejs obejmuje interaktywne menu tekstowe START, opcjonalne okno wyboru pliku Tkinter, komunikaty konsoli i prezentację wyników w Markdown, HTML oraz EPUB. Dostosuj kryteria do każdego z tych miejsc. W menu odpowiednikami przycisków są numerowane pozycje, skróty i akcja domyślna w stopce.

**Backend / Core Freeze.** Przyjmij, że rozpoznawanie i eksport działają poprawnie. Nie audytuj architektury zaplecza, jakości kodu Python, BAT lub JS poza widokiem, algorytmów OCR, korekty, bezpieczeństwa (AppSec, szyfrowania, walidacji sieciowych, archiwów), wydajności API, wielowątkowości, testów jednostkowych lub regresyjnych, kompilacji, CI/CD ani publikowania wydań. Pomiń pomiary jakości rozpoznawania, zasobów i czasu pracy urządzeń. Nie proponuj refaktoryzacji logiki ani nowych funkcji poza ergonomią. Zmieniaj wyłącznie prezentację istniejących opcji, komunikatów i wyników w obecnym stosie.

Pracuj tylko do odczytu. Podaj commit. Porównaj `README.md` i `CZYTAJ_MNIE.txt` z aktualnym `ocr_menu.py`. Materiały `docs/menu-v21/START-1.png` i `docs/menu-v21/START-2.png` potraktuj jako historyczne. Użyj fikcyjnych nazw, zapisanych ekranów i przykładowego dokumentu z polskimi znakami. Nie uruchamiaj instalacji ani przetwarzania książki. Hipotezy i wnioski z definicji widoku oddziel od obserwacji w terminalu, przeglądarce lub czytniku.

## 2. Filar I — architektura informacji, wybór funkcji i ergonomia (55%)

### 2.1. Od pliku do polecenia

Rozrysuj wejścia przez `START_OCR_AUTO.bat`, `START_OCR_RTX3060Ti.bat`, `START_OCR_RYZEN1700.bat` i `POPRAW_SLOWNIKIEM.bat`. Oceniaj wyłącznie nazwy, widoczne instrukcje i wybory użytkownika. Czy wiadomo, co otworzyć na początku, co można przeciągnąć oraz jak wrócić do korekty istniejącego MD?

W `ocr_menu.py` prześledź `prepare()`, `choose_file()`, `browse()`, `pages()`, `settings()` i `repeated_text()`. Sporządź mapę „ekran → decyzja → opcja domyślna → powrót → kolejny ekran”.

- Oceń kolejność „Test jednej strony”, „Cała książka”, „Zakres stron” i „Korekta tekstu MD”. Czy przy pliku MD widać, że użytkownik poprawia gotowy tekst?
- Ustal, czy kroki „1 / 2” i „2 / 2” sygnalizują zmianę znaczenia Enter. Wskaż główne polecenie, zmianę opcji, cofnięcie i wyjście. Sprawdź miejsca, w których Enter może oznaczać uruchomienie całej pracy.
- W podsumowaniu oddziel plik, zakres i wynik od ustawień dodatkowych. Oceń, kiedy pokazać tryb CPU, Turbo lub VL, kartę, liczbę wątków, przypisy, korektę i „Usuń tekst”. Uzasadnij przeniesienie rzadszych wyborów do szczegółów. Zachowaj widoczność wszystkich aktywnych ustawień wpływających na treść.
- Porównaj nazwy i opisy w `ACTIONS`, `MODES`, `NOTES` i `CORRECTIONS`. Czy osoba bez wiedzy o sprzęcie rozumie opcje? Czy „Usuń tekst” wyjaśnia, czego dotyczy i jak wycofać wybór przed startem?

### 2.2. Obowiązkowe ścieżki

| Scenariusz | Co powinien rozumieć użytkownik |
|---|---|
| Pierwszy start bez pliku | Jak wybrać plik z listy, nacisnąć O, wkleić ścieżkę i wrócić po anulowaniu okna? |
| PDF przeciągnięty na START | Co wykonają kolejne naciśnięcia Enter i jak rozpoznać test jednej strony? |
| Fragment książki | Czy numery odnoszą się do stron PDF czy do numeracji druku? Czy obie granice są widoczne? |
| Cała książka i zmiana trybu | Czy widać wybrany tryb, wskazówkę przy braku karty i skutki zmiany ustawień dla wyglądu publikacji? |
| Korekta Markdownu | Które pola znikają i czy można wrócić do ustawień przypisów lub korekty bez ponownego wyboru pliku? |
| Powtarzany dopisek | Czy da się odróżnić aktywną frazę od instrukcji i znaleźć „Nie usuwaj niczego”? |
| Powrót po przerwie | Czy komunikaty pozwalają odróżnić pominięte strony, bieżącą pracę, strony do sprawdzenia i zakończenie? |
| Odbiór publikacji | Czy wiadomo, gdzie znaleźć MD, HTML i EPUB, otworzyć spis treści, przejść do przypisu i wrócić do akapitu? |

Policz naciśnięcia klawiszy, kliknięcia w oknie wyboru pliku, wpisywane wartości, powroty i zmiany okna. Porównaj obecny oraz proponowany przebieg od identycznego punktu startu. Oznacz szacunki. Wskaż momenty, w których trzeba zapamiętać numer opcji, przewijać do instrukcji albo ponownie czytać całą listę.

## 3. Filar II — projekt wizualny menu i publikacji (45%)

### 3.1. Konsola i wybór pliku

- Porównaj hierarchię tytułu, numeru kroku, ścieżki, zaznaczenia, opisu i stopki w `Console.title()`, `Console.row()`, `Console.footer()`, `Console.pick()` i `Console.ask()`. Oceń rytm wierszy, wcięcia, znaczniki, kolory ANSI i komunikaty po błędnej odpowiedzi.
- Sprawdź 40, 80 i 120 kolumn, krótki ekran, większą czcionkę, skalowanie DPI 100%, 125%, 150% i 200%, klasyczną konsolę i Windows Terminal. W `short()` oceń rozpoznawalność dwóch długich podobnych nazw. Przyjrzyj się przejściu od jednego do dwóch wierszy opcji. Wskaż, czy da się uniknąć poziomego przewijania.
- Oceń `NO_COLOR`, jasne i ciemne tło terminala, kontrast, znaki polskie oraz rozróżnienie stanu, ostrzeżenia i czynności bez koloru. Prześledź cyfry, Enter, W, Q i O tylko na ekranach, na których są dostępne. W konsoli sprawdź widoczność miejsca wpisywania. W oknie Tkinter oceń Tab, Shift+Tab, fokus i powrót do konsoli.
- W `ocr_silnik.py` obejrzyj wyłącznie treści widocznych komunikatów. Porównaj „PRACA”, „POMINIĘTO”, numer strony, ETA, „GOTOWE!” i „DO SPRAWDZENIA”. Czy osoba widząca ostatnie kilka wierszy rozpozna ostrzeżenie obok sukcesu? Uwzględnij pustą listę, oczekiwanie, postęp, błąd i możliwość poprawienia wyboru.

### 3.2. Czytanie, druk i nawigacja

Porównaj prezentację tego samego fragmentu w Markdown, podglądzie HTML, wydruku A5 i czytniku EPUB. Użyj długiego nagłówka, dwóch akapitów z kursywą, ilustracji, szerokiej tabeli i przypisu. Oceniaj wygląd, czytelność i nawigację przy założeniu poprawnej treści.

1. W `ocr_silnik.py` obejrzyj style `save_printable_html()`, `@page`, `@media print`, `body`, selektory od `h1` do `h4`, `p.center`, `th` i `td`. Oceń krój, interlinię, długość wiersza, marginesy, justowanie, podział stron i wyrównanie tabel.
2. Przyjrzyj się widocznej strukturze nagłówków i odsyłaczy w `build_valid_xhtml_doc()`, `save_epub()` i `ocr_export.py` w `navigation()`. Oceń etykiety, czytelność spisu treści, rozpoznawalność linków i drogę powrotną. W Markdown odróżnij tekst publikacji od oznaczeń wymagających uwagi.
3. Porównaj wąski ekran czytnika z 1366×768 i 1920×1080, powiększenie 100–200% i dostępne motywy. Sprawdź fokus odsyłaczy, tekst przy ilustracjach oraz przewijanie szerokich tabel. Oznacz wpływ czytnika i oddziel go od stylów dostarczonych w projekcie.

## 4. Makiety i propozycje wdrożenia

Przedstaw minimum dwa warianty głównych widoków.

- **Wariant zachowawczy** porządkuje numery opcji, opisy, odstępy, nagłówki, skróty w stopce i komunikat końcowy.
- **Wariant docelowy** skupia podsumowanie wokół pliku, zakresu i akcji uruchomienia. Pokaż, gdzie pozostają dostępne ustawienia szczegółowe i jak wrócić do nich z klawiatury.

Dla obu wariantów pokaż graficzne lub precyzyjne makiety ASCII **przed → po** ekranu START, listy plików, formularza zakresu, podsumowania ustawień z rozmieszczeniem poleceń oraz wyniku z ostrzeżeniem. Przedstaw stopkę w 40 i 80 kolumnach. Dołącz porównanie strony HTML i fragmentu EPUB z tabelą i przypisem. Uzasadnij wybór wariantu liczbą kroków, czytelnością i nakładem.

Wskaż plik, metodę, wiersz oraz konkretny element widoku. Dołącz gotowe fragmenty Pythona ograniczone do formatowania menu i krótkie poprawki CSS lub HTML/XHTML. Zachowaj znaczenie istniejących wyborów. Podaj tabelę „oryginalny tekst → krótszy polski tekst → miejsce użycia”.

## 5. Raport i karta ocen

Zacznij od odpowiedzi, czy początkujący samodzielnie wybierze jedną stronę i znajdzie wynik. Wymień obejrzane widoki, ograniczenia i rozwiązania warte zachowania. Dołącz mapę ekranów, porównanie ścieżek z sekcji 2.2 i makiety z sekcji 4.

| Filar | Oceń każde kryterium w skali 1–10 | Waga |
|---|---|---:|
| I | Wybór zadania i pliku, grupowanie opcji, znaczenie Enter i powrotu, orientacja po zakończeniu | 55% |
| II | Czytelność menu, stany i wskazówki, typografia publikacji, nawigacja i dostępność | 45% |

Uzasadnij wyniki przykładami. Policz średnią ocen w każdym filarze. **Ocena końcowa = 0,55 × I + 0,45 × II**. Zaokrąglij do jednego miejsca dopiero po obliczeniu wyniku. Jeśli nie możesz ocenić kryterium, podaj brakujące materiały i pozostaw wynik łączny otwarty.

Podziel ustalenia na **Krytyczne** (np. mylący wybór całej książki lub niedostępna nawigacja), **Ważne** (powtarzalna dezorientacja, trudny do odczytania wynik) oraz **Usprawnienia** (dopracowanie typografii, tekstu i układu).

Nadaj identyfikatory `IA-001`, `UX-001` lub `UI-001`. Opisz skutek, scenariusz, miejsce w widoku, dowód, pewność, gotową zmianę, nakład S/M/L oraz obserwowalne kryterium odbioru.

## 6. Plan i werdykt

Zaplanuj etapy z identyfikatorami uwag. Zacznij od nazw i skrótów, następnie uporządkuj START i podsumowanie, dalej wybór pliku, ustawienia i nawigację po wyniku, na końcu typografię, skalowanie i dostępność.

Czy przed Enter wiadomo, który plik i ile stron obejmuje wybór? Czy po zakończeniu widać, co wymaga sprawdzenia? Czy czytelnik wróci z przypisu i przeczyta tabelę na małym ekranie? Wybierz trzy poprawki o największym wpływie na te zadania.
