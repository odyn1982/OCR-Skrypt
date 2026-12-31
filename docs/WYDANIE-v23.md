# OCR-Skrypt v23

## Uruchomienie

Pobierz **OCR-Skrypt-v23.zip** z sekcji plików wydania i rozpakuj cały katalog. Przeciągnij PDF albo Markdown na **OCR-Skrypt.exe** lub użyj **START_OCR_AUTO.bat**. Obie drogi otwierają to samo menu. Program dla Windows x64 wymaga Pythona 3.11 lub 3.12 i wszystkich plików z paczki. Przy pierwszym odczycie pobierze zależności oraz modele. Archiwum kodu źródłowego zawiera skrypt kompilacji.

## Co się zmieniło

- Zapis MD, HTML i EPUB korzysta z dziennika oraz sprawdzonych kopii. Po przerwaniu sprawdź komplet trzech wyników przed udostępnieniem. Zostaw plik `pending.json` i katalog historii. Kolejna publikacja spróbuje przywrócić spójny stan.
- Program zachowuje więcej liczb przy krawędziach strony, tytuły tomów, daty obok dopisków i przykłady kodu w Markdownie. Ogranicza też omyłkowe zmiany nazwisk oraz łączenie wyrazów przez granicę strony.
- Wyblakły druk oraz niepełne tabele i przypisy częściej trafiają na listę kontroli. Program ponawia ich odczyt. Wznowienie korzysta z wcześniejszych pomiarów grubości druku.
- EPUB rozwiązuje odsyłacze między rozdziałami i odrzuca błędne cele. Przy korekcie do innego katalogu zachowaj utworzony obok Markdownu folder `ocr-images`.
- Po powrocie do menu klawiszem W wskazany plik odpowiada zapamiętanemu zadaniu. Przerwanie wyboru końcem wejścia zwraca kod 130.

## Testy

Na Windows z Pythonem 3.11 i 3.12 zaliczono po 103 porównania regresji i 298 testów algorytmicznych. Trzy testy modelu CPU są wykonywane osobno. Kompilację programu dla Windows sprawdzono również na plikach PDF i MD z polskimi znakami w nazwach. Dwa przykładowe pliki EPUB przeszły EPUBCheck 5.4.0 bez błędów i ostrzeżeń.

## Przejście z wcześniejszej wersji

**Pierwsze przetwarzanie PDF w v23 wymaga nowego odczytu.** Zmieniono format danych stron na 24. Poprzednie katalogi robocze pozostają na dysku. Zachowaj je zwłaszcza dla Markdownu z ilustracjami. Program domyślnie odrzuca render przekraczający 24 miliony pikseli. Limit dotyczy także dodatkowego odczytu szczegółów.

Wynik OCR nadal wymaga porównania ze skanem. Kontroluj w szczególności liczby, słabo widoczny druk, przypisy i nazwy własne. Tryby Turbo i VL wymagają zgodnego sprzętu NVIDIA.

[Raport audytu](https://github.com/odyn1982/OCR-Skrypt/blob/v23/docs/audyt-v22/RAPORT.md) · [Poprawki i weryfikacja](https://github.com/odyn1982/OCR-Skrypt/blob/v23/docs/audyt-v22/POPRAWKI.md)
