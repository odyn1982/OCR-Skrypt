## OCR Skrypt v19

Wydanie po audycie v18. Pobierz **OCR-Skrypt-v19.zip**, rozpakuj do nowego folderu i uruchom `START_OCR_AUTO.bat`. Zalecany jest Python 3.12 x64. Przygotowanie środowiska i modeli po raz pierwszy wymaga internetu.

### Najważniejsze poprawki

- Ochrona PDF przed nadpisaniem, oddzielne wyniki zakresów i kopie poprzednich publikacji.
- Kontrola integralności zapisanych stron. Zmiana treści PDF lub konfiguracji unieważnia stary odczyt. Korekta korzysta z całego wybranego zbioru stron.
- Ponowna korekta wielu sekcji przypisów zachowuje akapity pomiędzy nimi. Obsłużono przełączanie trybu przypisów i konflikt numerów 6 oraz 16.
- Ulepszono skład kolumn, prostowanie tabel, ochronę Markdownu, obsługę słowników oraz wybór karty GPU.
- EPUB 3 z ilustracjami lokalnymi, SVG, wielopoziomową nawigacją i NCX. HTML zawiera obrazy osadzone w pliku.
- Oddzielna instalacja środowisk z testem przed przełączeniem. Błędy programu zwracają niezerowy kod.

### Zgodność

Zachowaj kopię wcześniejszych wyników i katalogów roboczych. V19 nie ufa niezweryfikowanym plikom stron z v18. Przy pierwszym odczycie tworzy nową pamięć podręczną. Pliki v18 można poprawiać przez `POPRAW_SLOWNIKIEM.bat`. Dodatkowe słowniki pobiera się jawnie.

Przetestowano lokalną inferencję PaddleOCR na CPU i sprawdzono przykładowy EPUB programem EPUBCheck. Testy sprzętowe GPU i VL wymagają właściwego komputera. Dokumentacja audytu i wyniki regresji znajdują się w katalogu `docs`.
