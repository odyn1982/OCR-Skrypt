## OCR-Skrypt v22 · naprawy po audycie i usuwanie powtarzanego tekstu

Wydanie usuwa błędy opisane w [audycie v21](https://github.com/odyn1982/OCR-Skrypt/blob/v22/docs/audyt-v21/RAPORT.md). **Książki odczytane w v21 warto przeczytać ponownie z PDF**, ponieważ część utraconych liter i kolejność szpalt są zapisane już w surowych stronach. Program sam pominie stary folder `v19` w katalogu roboczym.

### Nowość: usuwanie powtarzanego tekstu

Pozycja **Usuń tekst** na ekranie podsumowania (w wierszu poleceń `--remove-text`) kasuje dopisek powtarzany na stronach, np. adres internetowy lub pieczątkę.

- Dopasowanie pomija wielkość liter, odstępy, znaki diakrytyczne i drobne pomyłki OCR.
- Adres internetowy znika z każdego miejsca. Inny tekst znika, gdy stoi osobno albo zaczyna lub kończy co najmniej trzy strony, a w zdaniach pozostaje.
- Akapit przerwany dopiskiem łączy się z powrotem, także między stronami.
- Program podaje, na ilu stronach tekst usunięto i na których go nie znalazł. Zmiana usuwanego tekstu nie wymaga ponownego odczytu.

### Odczyt strony

- Spójnik „i”, cyfra „I” oraz „1” nie są już zamieniane na strzałki ↓ ↑ ↕.
- Pusta strona z kurzem lub cieniem brzegu nie zatrzymuje książki. Strona z treścią, której model nie odczytał, np. ilustracja, dostaje w tekście znacznik `[Strona N wymaga sprawdzenia na skanie]`. Po zakończeniu program wypisuje listę takich stron, a ponowne uruchomienie czyta je jeszcze raz.
- Szpalty są rozpoznawane po pustym pasie między pełnymi wierszami. Spis treści i lista pojęć pozostają w układzie wierszowym.
- Strona pochylona o co najmniej 0,3° jest prostowana. Akapity rozpoznaje się po wcięciu względem sąsiednich wierszy.
- Numer strony wydrukowany pod przypisami nie trafia do ostatniej noty.

### Tekst

- O dywizie na końcu wiersza lub strony decyduje słownik przy składaniu książki: „pro-/ces” daje „proces”, a „przełożony-/podwładny” zachowuje łącznik.
- Akapit przerwany na końcu strony łączy się także wtedy, gdy pod nim są przypisy. Odsyłacz trafia do noty z własnej strony.
- Reguły nie zmieniają zapisów „(nie)pewność”, »tak«, `5" i 7"`, „tak-nie” ani wzorów `$…$`.
- Korekta omija nazwy własne w środku zdania i tytuły obcojęzyczne, a poprawia wyraz z numerem przypisu.
- Żywa pagina jest usuwana także wtedy, gdy autor i tytuł występują na przemian, zmieniają się z rozdziałem albo zawierają numer strony.
- Rozdział po sekcji „## Przypisy” pozostaje rozdziałem. Spis treści EPUB zawiera sam tekst nagłówków, a tabele zachowują wyrównanie kolumn.

### Program

- Strony z testu i z zakresu są używane przy odczycie całej książki. Wynik testu ma teraz nazwę `Książka_OCR_CPU_str_1-1.md`.
- Nieudana instalacja nie zostawia folderu w `.ocr-env`. Program zachowuje bieżące i jedno poprzednie środowisko. Uszkodzony plik ze wskaźnikiem środowiska oznacza ponowną instalację.
- Wszystkie paczki, także pośrednie, mają ustalone wersje i sumy SHA-256.
- Numer karty graficznej zgadza się z numerem w `nvidia-smi`.
- Korekta Markdownu nie proponuje pliku `README.md` programu.

### Testy

Na Linuksie z Pythonem 3.11 i 3.12 przeszło 96 prób regresji oraz 130 testów automatycznych. Dwa testy wymagają Windows. Trzy kolejne używają prawdziwego modelu PaddleOCR na CPU i przeszły osobno, na Pythonie 3.12. Żadna z 18 prób z audytu nie wykazuje już błędu. EPUBCheck nie zgłosił uwag do przykładowej publikacji.

Testy na Windows, także z prawdziwym modelem, wykonuje GitHub Actions. Wydanie powstaje dopiero po ich zaliczeniu.

Usuwanie tekstu sprawdzono na skanie prawdziwej książki (74 strony, tryb CPU) z adresem internetowym na 69 stronach. Adres zniknął z każdej z nich, a pozostałe litery się nie zmieniły.

Na tym samym skanie program przeoczył kreskę nad przypisami na 8 z 19 stron, na których ona jest. Przypisy z tych stron pozostały w tekście. Kolorowa okładka z rysami została odczytana jako tabela.

Nie sprawdzono trybów Turbo i VL na karcie graficznej.
