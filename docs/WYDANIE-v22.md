## OCR-Skrypt v22 · formatowanie jak w druku, naprawy po audycie i usuwanie powtarzanego tekstu

Pobierz **OCR-Skrypt-v22.zip**, rozpakuj cały pakiet w nowym folderze i przeciągnij PDF na `START_OCR_AUTO.bat`. Wymagany jest Windows i Python 3.11 lub 3.12, zalecany 3.12 x64. Przy aktualizacji zachowaj katalogi robocze i dopisz swoje hasła do nowego `slownik_pl/wlasny_slownik.txt`.

Wydanie usuwa błędy opisane w [audycie v21](https://github.com/odyn1982/OCR-Skrypt/blob/v22/docs/audyt-v21/RAPORT.md). **Książki odczytane w v21 warto przeczytać ponownie z PDF**, ponieważ część utraconych liter i kolejność szpalt są zapisane już w surowych stronach. Program sam pominie stary folder `v19` w katalogu roboczym.

### Nowość: formatowanie jak w druku

Tryby CPU i Turbo odtwarzają teraz ze skanu wygląd strony, a nie tylko litery.

- **Pogrubienie i kursywa** wynikają z pomiaru grubości i pochylenia pisma na skanie. Działają także wtedy, gdy wyróżniony jest jeden wyraz albo prawie cała strona.
- **Tytuły i śródtytuły** mają poziomy zależne od wielkości pisma i numeru podrozdziału. Punktory tworzą listę. Program zachowuje środkowanie, podpis wyrównany do prawej, gwiazdki między częściami tekstu, wykazy i adresy zapisane wiersz pod wierszem.
- **Przypisy** są rozpoznawane po kresce i małym druku, także gdy kreska jest blada lub przerwana. Odsyłacz w indeksie górnym łączy się z notą, nawet jeśli model źle odczytał cyfrę. Numer ustala wtedy kolejność not w książce.
- **Numery stron** znikają same. Program usuwa liczbę stojącą osobno u góry lub u dołu, gdy rośnie razem ze stronami.
- Cudzysłów otwierający „ jest rozpoznawany na skanie. Model często go pomija albo czyta jako przecinek.
- Zgubione odstępy i ogonki (ą, ę) wracają, gdy potwierdza je i pomiar, i słownik.
- Wiersz, który model pominął, jest czytany jeszcze raz. Jasny druk na kolorowej okładce też jest odczytywany.
- Skrawki sąsiedniej strony, ucięte krawędzią skanu, nie wchodzą do tekstu. Program wypisuje, na której stronie je pominął.

Tryb VL nie podaje położenia wyrazów, więc nie odtwarza pogrubienia, kursywy ani odsyłaczy pominiętych przez model. Przypis oznaczony gwiazdką pozostaje pod kreską, ale nie jest połączony z odsyłaczem.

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

### Tekst

- O dywizie na końcu wiersza lub strony decyduje słownik przy składaniu książki: „pro-/ces” daje „proces”, a „przełożony-/podwładny” zachowuje łącznik.
- Akapit przerwany na końcu strony łączy się także wtedy, gdy pod nim są przypisy. Odsyłacz trafia do noty z własnej strony.
- Reguły nie zmieniają zapisów „(nie)pewność”, »tak«, `5" i 7"`, „tak-nie” ani wzorów `$…$`.
- Korekta omija nazwy własne w środku zdania i tytuły obcojęzyczne, a poprawia wyraz z numerem przypisu. Nie zamienia nazwiska na podobne imię.
- Zdanie urwane na końcu strony łączy się także wtedy, gdy dalszy ciąg zaczyna się nazwą własną, cudzysłowem lub liczbą rzymską.
- Żywa pagina jest usuwana także wtedy, gdy autor i tytuł występują na przemian, zmieniają się z rozdziałem albo zawierają numer strony.
- Rozdział po sekcji „## Przypisy” pozostaje rozdziałem. Spis treści EPUB zawiera sam tekst nagłówków, a tabele zachowują wyrównanie kolumn.

### Program

- Strony z testu i z zakresu są używane przy odczycie całej książki. Wynik testu ma teraz nazwę `Książka_OCR_CPU_str_1-1.md`.
- Nieudana instalacja nie zostawia folderu w `.ocr-env`. Program zachowuje bieżące i jedno poprzednie środowisko. Uszkodzony plik ze wskaźnikiem środowiska oznacza ponowną instalację.
- Wszystkie paczki, także pośrednie, mają ustalone wersje i sumy SHA-256.
- Numer karty graficznej zgadza się z numerem w `nvidia-smi`.
- Korekta Markdownu nie proponuje pliku `README.md` programu.

### Testy

Na Linuksie z Pythonem 3.11 i 3.12 przeszło 96 prób regresji oraz 276 testów automatycznych. Dwa testy wymagają Windows. Trzy kolejne używają prawdziwego modelu PaddleOCR na CPU i przeszły osobno, na Pythonie 3.12. Żadna z 18 prób z audytu nie wykazuje już błędu. EPUBCheck nie zgłosił uwag do przykładowej publikacji.

Testy na Windows, także z prawdziwym modelem, wykonuje GitHub Actions. Wydanie powstaje dopiero po ich zaliczeniu.

Usuwanie tekstu sprawdzono na skanie prawdziwej książki (74 strony, tryb CPU) z adresem internetowym na 69 stronach. Adres zniknął z każdej z nich.

Wszystkie strony tej książki porównano ze skanem. Nagłówki, środkowanie, pogrubienie i kursywa zgadzają się z drukiem, a wszystkie 24 przypisy są powiązane z odsyłaczami. W miejscach wyblakłych zostały pojedyncze literówki.

Te same reguły sprawdzono na czterech przygotowanych skanach o innym układzie: podręczniku z tabelą i listą, tym samym podręczniku z nierównym prawym brzegiem, artykule w dwóch szpaltach oraz powieści z dialogami i wierszem. Próba wykazała błędy, które poprawiono w tym wydaniu. Kursywa w kroju, który jest słabo pochylony, bywa pominięta. Książka o jeszcze innym układzie może ujawnić następne braki.

Pomiar druku sprawdzono też na tekście złożonym krojem Times New Roman i siedmioma innymi krojami szeryfowymi. W krojach podobnych do Timesa zawodzą już tylko pojedyncze próby przy niekorzystnym położeniu liter na siatce skanu. W krojach o innym rysunku, np. Century Schoolbook lub FreeSerif, cudzysłów otwierający i kursywa krótkiego wyrazu bywają pominięte. Pojedynczy pogrubiony wyraz wersalikami w środku drobnego wiersza też może nie zostać oznaczony.

Nie sprawdzono trybów Turbo i VL na karcie graficznej.
