## OCR-Skrypt v20 · korekta wyrazów przeniesionych w tekście i tabelach

Pobierz **OCR-Skrypt-v20.zip**, rozpakuj cały pakiet i uruchom `START_OCR_AUTO.bat`. Do poprawienia istniejącego Markdownu wystarczy `POPRAW_SLOWNIKIEM.bat`. Zalecany jest Python 3.12 x64 na Windows.

### Co się zmieniło

- Korektor odróżnia przeniesienie wyrazu od łącznika między członami. Zapis „konsulto-wane” zmienia się w „konsultowane”, a „przelożo-ny-podwladny” i „przelożony-podwladny” w „przełożony-podwładny”.
- Komórki HTML z czterema spacjami wcięcia podlegają korekcie wewnątrz tabeli. Zachowana jest ochrona bloków kodu, znaczników, atrybutów i adresów.
- Przy łączeniu stron program najpierw ustala granice wyrazu, a następnie poprawia jego zapis. Statystyki słownika nadal pochodzą z całego surowego zakresu.
- Gdy dwa sposoby połączenia członów są równie wiarygodne, korektor zostawia zapis do sprawdzenia. Końcowa reguła dla pojedynczego dywizu nie zmienia fragmentu takiego złożenia.

### Przejście z v19

Zachowaj własne słowniki, katalogi robocze i kopie ręcznych poprawek. Format surowych stron pozostał zgodny z v19. Powtórzenie zadania z tą samą konfiguracją i identyfikatorem środowiska pozwala ponownie wykorzystać zweryfikowane odczyty. Świeża instalacja może zmienić ten identyfikator. Aby uniknąć powtarzania OCR, skorzystaj z zachowanego pliku MD.

Dołączony Hunspell wystarcza do opisanych poprawek. Korekta złożeń sprawdza do trzech członów, usuwa najwyżej jeden zbędny dywiz i przywraca najwyżej jeden brakujący polski znak w każdym rozpoznawanym członie. Wątpliwe przypadki warto porównać ze skanem.

### Sprawdzenie wydania

| Próba na Windows z Pythonem 3.12 | Wynik |
|---|---|
| Regresja z audytu | 103/103. Wszystkie obserwacje i cele zgodne z [wynikami v19](https://github.com/odyn1982/OCR-Skrypt/blob/v19/docs/wyniki-v19.json). |
| Integracja | 24/24, w tym [6 nowych testów dywizów i tabel](https://github.com/odyn1982/OCR-Skrypt/blob/v20/tests/test_dywizy.py). |
| Odczyt próbnego PDF na CPU | Rozpoznano polski tekst. Wznowienie wykorzystało zapis strony bez ponownego ładowania modeli. |
| EPUBCheck 5.4.0 | Przykładowy EPUB z tabelą, SVG, obrazem i przypisem przeszedł bez błędów i ostrzeżeń. |

Testy GPU i VL w zestawie automatycznym korzystają z symulacji. Podczas testu odczytu słownika biblioteka Spylls 0.1.7 zgłaszała ostrzeżenia o zamykaniu plików AFF i DIC. Wczytanie słownika oraz porównanie wyników MD, HTML i EPUB powiodły się.

Polecenia odtworzenia testów i wymagania środowiska są w [instrukcji regresji](https://github.com/odyn1982/OCR-Skrypt/blob/v20/docs/POPRAWKI-v19.md#jak-powtórzyć-testy). W v20 polecenie wyszukujące `test_*.py` obejmuje także nowe przypadki.
