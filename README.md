# OCR-Skrypt

Program dla Windows przekształca skan książki w PDF w pliki Markdown, HTML do druku i EPUB 3 z nawigacją NCX. Rozpoznaje polski tekst, zachowuje tytuły, pogrubienie i kursywę, rekonstruuje tabele, łączy przypisy z odsyłaczami i usuwa numery stron.

1. Pobierz [najnowsze wydanie](https://github.com/odyn1982/OCR-Skrypt/releases/latest) i rozpakuj cały ZIP w nowym folderze.
2. Przygotuj Python 3.12 x64 i przeciągnij PDF na `START_OCR_AUTO.bat`. Pierwsza instalacja oraz pobranie modeli wymagają dostępu do sieci.
3. Naciśnij dwa razy **Enter**, aby sprawdzić pierwszą stronę przeciągniętego PDF. Porównaj wynik z oryginałem.

W paczce wydania można uruchomić również `OCR-Skrypt.exe` lub przeciągnąć na niego PDF albo Markdown. Ten program dla Windows x64 otwiera menu AUTO. Potrzebuje pozostałych plików z ZIP oraz Pythona 3.11 lub 3.12. Z archiwum kodu źródłowego można go zbudować poleceniem `./build_exe.ps1` w PowerShell na Windows z .NET Framework 4.x. Próba po kompilacji to `python -B -X utf8 tests/launcher.py`.

### Menu START

Wybierz test jednej strony, całą książkę, zakres stron lub korektę Markdownu. Na ekranie podsumowania wpisz numer ustawienia, aby je zmienić. **Enter** zatwierdza zaznaczoną opcję, a na podsumowaniu uruchamia zadanie. **W** wraca o krok, **Q** zamyka menu. Możesz także przeciągnąć plik MD na dowolny skrypt START, aby przejść do korekty.

Pozycja **Usuń tekst** kasuje dopisek, który powtarza się na stronach skanu, np. adres internetowy lub pieczątkę. Wystarczy go wpisać, drobne pomyłki OCR nie przeszkadzają.

![Menu START z wyborem funkcji](docs/menu-v21/START-1.png)

[Podgląd ustawień przed uruchomieniem](docs/menu-v21/START-2.png) · [Skróty klawiszowe](docs/WYDANIE-v21.md)

### Wygląd strony

W trybach CPU i Turbo program mierzy pismo na skanie i odtwarza tytuły, środkowanie, pogrubienie, kursywę oraz przypisy. Ustawień dla konkretnej książki nie trzeba podawać. Wyblakły lub krzywy druk nadal może dać pojedyncze pomyłki, dlatego ważny tekst porównaj ze skanem. Tryb VL nie odtwarza pogrubienia ani kursywy.

### Korekta tekstu

Program poprawia wyrazy przeniesione między wierszami i stronami. Korekta obejmuje też wcięte komórki tabel HTML. Zachowuje łącznik w „przełożony-podwładny” i usuwa zbędny dywiz w „konsulto-wane”.

Miejsca, których model nie odczytał, są oznaczone w tekście słowami „wymaga sprawdzenia na skanie” lub „do sprawdzenia”.

Do ponownej korekty Markdownu użyj `POPRAW_SLOWNIKIEM.bat`. Zachowaj katalogi robocze, zwłaszcza jeśli Markdown odwołuje się do lokalnych ilustracji. Przy przejściu z v18 wykonaj nowy odczyt PDF.

- [Instrukcja, tryby pracy, wznawianie i CLI](CZYTAJ_MNIE.txt)
- [Wydanie v23](docs/WYDANIE-v23.md)
- [Audyt v22](docs/audyt-v22/RAPORT.md) i [raport wdrożenia poprawek](docs/audyt-v22/POPRAWKI.md)
- [Zmiany i testy wydania v22](docs/WYDANIE-v22.md)
- [Audyt v21 i stan napraw](docs/audyt-v21/RAPORT.md)
- [Menu START, wydanie v21](docs/WYDANIE-v21.md)
- [Zmiany i testy wydania v20](docs/WYDANIE-v20.md)
- [Sześć testów dywizów i tabel](tests/test_dywizy.py)
- [Raport napraw, ograniczenia i instrukcja regresji](docs/POPRAWKI-v19.md)
- [Audyt v18](docs/audyt-v18/RAPORT.md) i [szczegółowe dowody](docs/audyt-v18/DOWODY.md)
- [Wyniki 103 prób w v19](docs/wyniki-v19.json)

### Licencje

Dołączony słownik pl_PL pochodzi ze strony [sjp.pl](https://sjp.pl). Warunki opisuje [LICENCJA_pl_PL.txt](slownik_pl/LICENCJA_pl_PL.txt).
