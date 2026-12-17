# OCR-Skrypt v21

Program dla Windows przekształca skan książki w PDF w pliki Markdown, HTML do druku i EPUB 3 z nawigacją NCX. Rozpoznaje polski tekst, rekonstruuje tabele i łączy przypisy z odsyłaczami.

1. Pobierz [wydanie v21](https://github.com/odyn1982/OCR-Skrypt/releases/tag/v21) i rozpakuj cały ZIP w nowym folderze.
2. Przygotuj Python 3.12 x64 i przeciągnij PDF na `START_OCR_AUTO.bat`. Pierwsza instalacja oraz pobranie modeli wymagają dostępu do sieci.
3. Naciśnij dwa razy **Enter**, aby sprawdzić pierwszą stronę przeciągniętego PDF. Porównaj wynik z oryginałem.

### Menu START

Wybierz test jednej strony, całą książkę, zakres stron lub korektę Markdownu. Na ekranie podsumowania wpisz numer ustawienia, aby je zmienić. **Enter** zatwierdza zaznaczoną opcję, a na podsumowaniu uruchamia zadanie. **W** wraca o krok, **Q** zamyka menu. Możesz także przeciągnąć plik MD na dowolny skrypt START, aby przejść do korekty.

![Menu START z wyborem funkcji](docs/menu-v21/START-1.png)

[Podgląd ustawień przed uruchomieniem](docs/menu-v21/START-2.png) · [Skróty i instrukcja aktualizacji](docs/WYDANIE-v21.md)

### Korekta tekstu

Program poprawia wyrazy przeniesione między wierszami i stronami. Korekta obejmuje też wcięte komórki tabel HTML. Zachowuje łącznik w „przełożony-podwładny” i usuwa zbędny dywiz w „konsulto-wane”.

Do ponownej korekty Markdownu użyj `POPRAW_SLOWNIKIEM.bat`. Zachowaj katalogi robocze, zwłaszcza jeśli Markdown odwołuje się do lokalnych ilustracji. Przy przejściu z v18 wykonaj nowy odczyt PDF.

- [Instrukcja, tryby pracy, wznawianie i CLI](CZYTAJ_MNIE.txt)
- [Nowe menu i testy wydania v21](docs/WYDANIE-v21.md)
- [Zmiany i testy wydania v20](docs/WYDANIE-v20.md)
- [Sześć testów dywizów i tabel](tests/test_dywizy.py)
- [Raport napraw, ograniczenia i instrukcja regresji](docs/POPRAWKI-v19.md)
- [Audyt v18](docs/audyt-v18/RAPORT.md) i [szczegółowe dowody](docs/audyt-v18/DOWODY.md)
- [Wyniki 103 prób w v19](docs/wyniki-v19.json)
