# OCR-Skrypt v19

Program dla Windows przekształca skan książki w PDF w pliki Markdown, HTML do druku i EPUB 3 z nawigacją NCX. Rozpoznaje polski tekst, rekonstruuje tabele i łączy przypisy z odsyłaczami.

1. Pobierz [wydanie v19](https://github.com/odyn1982/OCR-Skrypt/releases/tag/v19) i rozpakuj cały ZIP w nowym folderze.
2. Przygotuj Python 3.12 x64 i przeciągnij PDF na `START_OCR_AUTO.bat`. Pierwsza instalacja oraz pobranie modeli wymagają dostępu do sieci.
3. Zacznij od jednej strony. Sprawdź wynik obok oryginału, następnie wybierz całą książkę.

Do ponownej korekty Markdownu użyj `POPRAW_SLOWNIKIEM.bat`. Zachowaj katalogi robocze, zwłaszcza jeśli Markdown odwołuje się do lokalnych ilustracji. Przy przejściu z v18 wykonaj nowy odczyt PDF.

- [Instrukcja, tryby pracy, wznawianie i CLI](CZYTAJ_MNIE.txt)
- [Zmiany w wydaniu v19](docs/WYDANIE-v19.md)
- [Raport napraw, ograniczenia i instrukcja regresji](docs/POPRAWKI-v19.md)
- [Audyt v18](docs/audyt-v18/RAPORT.md) i [szczegółowe dowody](docs/audyt-v18/DOWODY.md)
- [Wyniki 103 prób w v19](docs/wyniki-v19.json)
