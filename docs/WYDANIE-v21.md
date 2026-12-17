## OCR-Skrypt v21 · nowe menu START

Pobierz **OCR-Skrypt-v21.zip**, rozpakuj cały pakiet i przeciągnij PDF na `START_OCR_AUTO.bat`. **Dwa naciśnięcia Enter** uruchamiają test pierwszej strony. Przy pierwszym uruchomieniu program może potrzebować internetu do przygotowania środowiska i pobrania modeli.

![Podgląd menu z przykładowym plikiem](https://raw.githubusercontent.com/odyn1982/OCR-Skrypt/v21/docs/menu-v21/START-1.png)

### Obsługa

1. Wybierz test jednej strony, całą książkę, zakres stron lub korektę istniejącego Markdownu. Po przeciągnięciu pliku MD domyślną funkcją jest korekta.
2. Na [ekranie podsumowania](https://github.com/odyn1982/OCR-Skrypt/blob/v21/docs/menu-v21/START-2.png) wpisz numer ustawienia, aby je zmienić. Sprawdź plik, zakres, tryb OCR, kartę GPU, położenie przypisów i korektę.
3. **Enter** zatwierdza zaznaczoną opcję, a na podsumowaniu rozpoczyna pracę. **W** wraca o jeden ekran. **Q** zamyka menu przed rozpoczęciem zadania.

Na liście plików możesz wkleić ścieżkę lub otworzyć okno wyboru klawiszem **O**. Przy dłuższych listach **N** i **P** przełączają strony. Błędny wpis można poprawić bez ponownego uruchamiania programu.

### Profile i aktualizacja

- **AUTO** proponuje tryb na podstawie wykrytego sprzętu. **RYZEN1700** proponuje CPU. **RTX3060Ti** proponuje VL po wykryciu karty NVIDIA, w przeciwnym razie CPU.
- Menu działa także bez kolorów. Opcjonalne okno wyboru pliku korzysta z Tkintera. Wklejanie ścieżek działa również bez niego.
- Wymagany jest Python 3.11 lub 3.12 na Windows, zalecany 3.12 x64. Przy aktualizacji zachowaj własne słowniki i katalogi robocze. Skrypty START korzystają z nowego modułu `ocr_menu.py` i pliku `VERSION`, dlatego rozpakuj cały ZIP.

### Testy

Na Windows z Pythonem 3.12 przeszły 103 próby regresji oraz 35 testów automatycznych. Zestaw obejmuje [11 testów menu](https://github.com/odyn1982/OCR-Skrypt/blob/v21/tests/test_menu.py), w tym uruchomienie wszystkich trzech skryptów START przez `cmd.exe`.

Sprawdzono rzeczywisty odczyt próbnego PDF na CPU i ponowne użycie zapisanej strony. EPUBCheck 5.4.0 zaakceptował przykładową publikację bez błędów i ostrzeżeń. Wybór GPU sprawdzono na symulowanych konfiguracjach. Biblioteka Spylls zgłaszała ostrzeżenia dotyczące zamykania plików słownika. Wczytanie słownika i testy korekty zakończyły się powodzeniem.
