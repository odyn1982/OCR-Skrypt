"""Kolejność czytania strony: wiersze, kolumny, akapity, nagłówki, pochylenie i numery stron."""
import unittest
from unittest.mock import patch

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

import ocr_kroj
import ocr_silnik as engine
import ocr_uklad
from test_obraz import FONTS, bgr

H = 2526
SEP = '<hr class="footnote-sep"/>'


def ramka(y, x, text, width, height=34):
    """Wynik OCR z położeniem: góra, lewa, tekst, prawa, dół."""
    return (y, x, text, x + width, y + height)


def kolumna(prefix, x, width, count, top=300, first=0):
    return [ramka(top + 42 * i, x, f"{prefix}{first + i}", width) for i in range(count)]


def slowa(items, blocks=()):
    return engine.assemble_page_markdown(items, H, list(blocks)).split()


class Kolejnosc(unittest.TestCase):
    def test_dwie_ramki_w_wierszu(self):
        """Położenie względem siatki co 16 px nie zmienia kolejności w wierszu."""
        for y in range(300, 340):
            for shift in (-3, 0, 3):
                self.assertEqual(slowa([ramka(y, 900, "prawa", 300), ramka(y + shift, 100, "lewa", 700)]),
                                 ["lewa", "prawa"])

    def test_dwie_ramki_w_komorce(self):
        self.assertEqual(ocr_uklad.format_cell_lines([(22.4, 90, "prawa"), (22.6, 5, "lewa")]), ["lewa prawa"])

    def test_indeks_gorny_i_inicjal(self):
        self.assertEqual(slowa([ramka(300, 100, "tekst", 600), ramka(296, 705, "7", 12, 15), ramka(300, 730, "dalej", 300)]),
                         ["tekst", "7", "dalej"])
        inicjal = [ramka(296, 100, "W", 90, 118), ramka(300, 200, "a", 1200), ramka(342, 200, "b", 1200),
                   ramka(384, 200, "c", 1200), ramka(426, 100, "d", 1300)]
        self.assertEqual(slowa(inicjal), ["W", "a", "b", "c", "d"])


class Kolumny(unittest.TestCase):
    def test_spis_tresci(self):
        rows = [("Wstęp", "7", 200), ("Rozdział pierwszy", "15", 700), ("Rozdział drugi i dłuższy tytuł", "48", 1100),
                ("Zakończenie", "96", 400), ("Bibliografia", "120", 420)]
        items = [r for i, (title, page, width) in enumerate(rows)
                 for r in (ramka(400 + 50 * i, 100, title, width), ramka(400 + 50 * i, 1500, page, 45))]
        expected = [f"{title} {page}" for title, page, _ in rows]
        self.assertEqual(engine.assemble_page_markdown(items, H).split("\n\n"), expected)
        # Ten sam spis z wykropkowaniem, który detektor czyta jako jedną ramkę w wierszu.
        dotted = [ramka(400 + 50 * i, 100, f"{title} ........ {page}", 1445) for i, (title, page, _) in enumerate(rows)]
        self.assertEqual(len(engine.assemble_page_markdown(dotted, H).split("\n\n")), 5)
        # Liczba na końcu zwykłego wiersza nie dzieli akapitu.
        text = [ramka(300, 100, "Produkcja wzrosła w roku", 1300), ramka(300, 1415, "1984", 85), ramka(342, 100, "o połowę.", 300)]
        self.assertEqual(engine.assemble_page_markdown(text, H), "Produkcja wzrosła w roku 1984 o połowę.")

    def test_lista_pojec_z_objasnieniami(self):
        """Wąska lewa kolumna to układ wierszowy, nie szpalty."""
        items = kolumna("p", 100, 150, 6) + kolumna("o", 700, 900, 6)
        self.assertEqual(slowa(items), [f"{k}{i}" for i in range(6) for k in "po"])

    def test_wiersze_rozciete_przez_detektor(self):
        items = [ramka(300 + 42 * i, 100, f"w{i}", 1500) for i in range(12) if i not in (3, 5, 8)]
        for i in (3, 5, 8):
            items += [ramka(300 + 42 * i, 100, f"w{i}", 700), ramka(301 + 42 * i, 950, f"w{i}b", 650)]
        expected = [x for i in range(12) for x in ([f"w{i}", f"w{i}b"] if i in (3, 5, 8) else [f"w{i}"])]
        self.assertEqual(slowa(items), expected)

    def test_szpalty_z_przypisem_tytulem_i_tabela(self):
        lewa, prawa = kolumna("L", 100, 700, 8), kolumna("P", 880, 700, 8)
        kolejno = [f"L{i}" for i in range(8)] + [f"P{i}" for i in range(8)]
        self.assertEqual(slowa(lewa + prawa), kolejno)
        nota = [ramka(2250, 100, "1 Nota.", 500)]
        self.assertEqual(slowa(lewa + prawa + nota, [(2200, SEP)])[:16], kolejno)
        tytul = [ramka(200, 300, "Tytuł przez obie szpalty", 1000)]
        self.assertEqual(slowa(lewa + prawa + tytul)[4:], kolejno)
        nizej = kolumna("l", 100, 700, 4, top=1200) + kolumna("p", 880, 700, 4, top=1200)
        tabela = [(900, "| T |", 100, 1580)]
        self.assertEqual(slowa(lewa + prawa + nizej, tabela), kolejno + ["|", "T", "|"]
                         + [f"l{i}" for i in range(4)] + [f"p{i}" for i in range(4)])

    def test_akapit_przechodzi_do_drugiej_szpalty(self):
        lewa = [ramka(300 + 42 * i, 100, f"wiersz{i}", 700) for i in range(5)] + [ramka(510, 100, "koniec organiza-", 700)]
        prawa = [ramka(300, 880, "cji pracy", 700)] + [ramka(342 + 42 * i, 880, f"dalej{i}", 700) for i in range(4)]
        text = engine.assemble_page_markdown(lewa + prawa, H)
        self.assertNotIn("\n\n", text)
        self.assertIn("organizacji pracy", engine.ocr_text.resolve_breaks(text))

    def test_krotka_prawa_szpalta(self):
        self.assertEqual(slowa(kolumna("L", 100, 700, 20) + kolumna("P", 880, 700, 4)),
                         [f"L{i}" for i in range(20)] + [f"P{i}" for i in range(4)])


class Akapity(unittest.TestCase):
    def akapity(self, items):
        return engine.assemble_page_markdown(items, H).split("\n\n")

    def test_lekko_pochylony_akapit(self):
        self.assertEqual(len(self.akapity([(200 + i * 40, 100 + .0175 * i * 40, f"wiersz {i} tekstu") for i in range(50)])), 1)

    def test_wciecia(self):
        items = []
        for i in range(12):
            wciecie = 45 if i in (0, 4, 5, 8) else 0
            items.append(ramka(300 + 42 * i, 100 + wciecie, "Zdanie. " + str(i) + ("." if i in (3, 4, 7) else ""),
                               1400 - wciecie))
        self.assertEqual([len(p.split("Zdanie.")) - 1 for p in self.akapity(items)], [4, 1, 3, 4])

    def test_wciety_cytat(self):
        """Blok cytatu wcięty w całości jest jednym akapitem."""
        items = [ramka(300 + 42 * i, 100, f"tekst {i}" + "." * (i == 3), 1400) for i in range(4)]
        items += [ramka(480 + 42 * i, 190, f"cytat {i}" + "." * (i == 4), 1200) for i in range(5)]
        items += [ramka(700 + 42 * i, 100, f"powrót {i}", 1400) for i in range(4)]
        self.assertEqual([p.split()[0] for p in self.akapity(items)], ["tekst", "cytat", "powrót"])

    def test_wtracenie_od_nowego_wiersza(self):
        items = [ramka(300, 100, "Zarządzanie jest sztuką", 1400), ramka(342, 100, "– jak wiadomo – trudną.", 1400)]
        self.assertEqual(self.akapity(items), ["Zarządzanie jest sztuką – jak wiadomo – trudną."])
        lista = [ramka(300, 100, "Zadania obejmują:", 500), ramka(342, 100, "– cele i metody", 400),
                 ramka(384, 100, "– kontrolę", 300)]
        self.assertEqual(len(self.akapity(lista)), 3)
        bez_dwukropka = [ramka(300, 100, "Zadania kierownika to", 1400)] + lista[1:]
        self.assertEqual(len(self.akapity(bez_dwukropka)), 3)

    def test_naglowek_w_dwoch_wierszach(self):
        items = [ramka(300, 300, "ROZDZIAŁ I", 400, 44), ramka(380, 200, "KIEROWNIK W ORGA-", 900, 44),
                 ramka(440, 300, "NIZACJI", 500, 44), ramka(900, 100, "Tekst rozdziału.", 1400),
                 ramka(1000, 200, "CELE I ZADANIA", 700, 44), ramka(1300, 200, "METODY PRACY", 700, 44)]
        self.assertEqual([engine.ocr_text.resolve_breaks(p) for p in self.akapity(items)],
                         ["## ROZDZIAŁ I", "### KIEROWNIK W ORGANIZACJI", "Tekst rozdziału.",
                          "### CELE I ZADANIA", "### METODY PRACY"])


class NumerStrony(unittest.TestCase):
    def noty(self, *items):
        page = engine.assemble_page_markdown([ramka(300, 100, "Tekst1.", 1400), *items], H, [(2180, SEP)])
        return [content for _, content in engine.ocr_text.parse_notes(page.split(SEP)[1])]

    def test_numer_pod_przypisami(self):
        for x, y in ((820, 2430), (1450, 2430), (100, 2430)):
            with self.subTest(x=x):
                self.assertEqual(self.noty(ramka(2200, 100, "1 Nota druga.", 900, 28), ramka(2234, 100, "ciąg dalszy, s. 12.", 700, 28),
                                           ramka(y, x, "45", 40, 28)), ["Nota druga. ciąg dalszy, s. 12.", "45"])

    def test_liczba_konczaca_note_pozostaje(self):
        self.assertEqual(self.noty(ramka(2200, 100, "1 Zob. Kowalski, Dzieje, s. 12, 15,", 1400, 28),
                                   ramka(2234, 100, "45", 40, 28)), ["Zob. Kowalski, Dzieje, s. 12, 15, 45"])


@unittest.skipUnless(FONTS, "Brak czcionek systemowych")
class Pochylenie(unittest.TestCase):
    def strona(self, angle, columns=1):
        im = Image.new("RGB", (1700, 2400), "white")
        d = ImageDraw.Draw(im)
        face = ImageFont.truetype(str(FONTS[0]), 34)
        width = 1400 // columns
        for c in range(columns):
            for row in range(44):
                text = "Kierownik zna cele i zadania zespołu oraz potrzeby pracowników firmy w każdym dniu tygodnia."
                while d.textlength(text, font=face) > width - 60:
                    text = text.rsplit(" ", 1)[0]
                d.text((150 + c * width, 200 + 46 * row), text, 0, font=face)
        matrix = cv2.getRotationMatrix2D((850, 1200), -angle, 1)
        return cv2.warpAffine(bgr(im), matrix, (1700, 2400), borderValue=(255, 255, 255))

    def test_kat_tekstu(self):
        for angle in (-2.5, -1, -.5, .5, 1, 2):
            for columns in (1, 2):
                with self.subTest(angle=angle, columns=columns):
                    self.assertAlmostEqual(engine.page_angle(self.strona(angle, columns)), angle, delta=.12)

    def test_prosta_strona_bez_obrotu(self):
        """Obrót rozmywa obraz, więc prosta strona, brud i ilustracja pozostają bez zmian."""
        self.assertEqual(engine.page_angle(self.strona(0)), 0)
        self.assertEqual(engine.page_angle(self.strona(.1)), 0)
        self.assertEqual(engine.page_angle(np.full((1200, 900, 3), 255, np.uint8)), 0)
        rysunek = np.full((1200, 900, 3), 255, np.uint8)
        cv2.line(rysunek, (100, 300), (800, 330), (0, 0, 0), 4)
        cv2.circle(rysunek, (450, 700), 200, (90, 90, 90), -1)
        self.assertEqual(engine.page_angle(rysunek), 0)


class ZgubionyWiersz(unittest.TestCase):
    """Detektor modelu potrafi pominąć cały wiersz. Pismo bez odczytu trzeba przeczytać jeszcze raz."""
    ROWS = [180 + 37 * k for k in range(20)]

    def skan(self):
        im = np.full((1672, 1136, 3), 254, np.uint8)
        for y in self.ROWS:
            for x in range(145, 940, 17):
                cv2.rectangle(im, (x, y), (x + 9, y + 15), (90, 90, 90), 2)
        return im

    def czytaj(self, im, missed, retry="odnaleziony wiersz"):
        crops = []

        def predict(image):
            def row(y, text):
                box = [145 if len(image) > 1200 else 16, y - 6, 960, y + 24]
                x0, y0, x1, y1 = box
                return dict(rec_texts=[text], rec_scores=[.97], rec_polys=[[[x0, y0], [x1, y0], [x1, y1], [x0, y1]]],
                            text_word=[[text]], text_word_boxes=[[box]])
            if len(image) < 1200:
                crops.append(image.shape)
                return [row(24, retry)] if retry else []
            return [row(y, f"wiersz {k}") for k, y in enumerate(self.ROWS) if k not in missed]
        with patch.object(engine, "render_page", return_value=im):
            return engine.pp_page(None, 1, im, predict), crops

    def test_ponowny_odczyt(self):
        for missed in ({7}, {19}, {7, 12}):
            text, crops = self.czytaj(self.skan(), missed)
            self.assertEqual(len(crops), len(missed))
            for k in missed:
                self.assertIn(f"wiersz {k - 1} odnaleziony wiersz", ocr_kroj.bare(text))

    def test_pelny_odczyt_bez_powtorek(self):
        self.assertEqual(self.czytaj(self.skan(), set())[1], [])

    def test_brud_i_rycina_to_nie_wiersz(self):
        im = self.skan()
        im[1200:1500, 200:800] = 120
        cv2.line(im, (145, 1000), (900, 1003), (80, 80, 80), 2)
        for x in range(150, 900, 190):
            im[1060:1066, x:x + 5] = 60
        self.assertEqual(self.czytaj(im, set())[1], [])

    def test_jasny_druk_na_kolorowej_okladce(self):
        """Okładka nie jest tabelą, a białe litery na zielonym tle to też wiersze."""
        rng = np.random.default_rng(1)
        im = 255 - self.skan() // 2
        im = np.where(im > 200, 252, 128 + rng.integers(-14, 15, im.shape)).astype(np.uint8)
        im[::90] = 150
        self.assertEqual(engine.detect_tables_with_cells(im), [])
        text, crops = self.czytaj(im, {7})
        self.assertEqual(len(crops), 1)
        self.assertIn("wiersz 6 odnaleziony wiersz", ocr_kroj.bare(text))

    def test_nieczytelny_wiersz_zostawia_znacznik(self):
        text, _ = self.czytaj(self.skan(), {7}, retry=None)
        self.assertIn("[Strona 1 wymaga sprawdzenia na skanie]", text)


if __name__ == "__main__":
    unittest.main()
