"""Pełny przebieg książki z atrapą modelu: strony bez tekstu, tabele, wznowienie."""
import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import warnings

import numpy as np
from PIL import Image, ImageDraw

import ocr_silnik as engine

ZNACZNIK = "[Strona 2 wymaga sprawdzenia na skanie]"


class Model:
    """Czyta wyłącznie czarne paski. Inny obraz traktuje jak PaddleOCR ilustrację: brak wierszy."""
    def __init__(self):
        self.calls = 0

    def predict(self, im):
        self.calls += 1
        gray = np.asarray(im)[:, :, 0]
        ys, xs = np.where(gray < 60)
        h, w = gray.shape
        if len(ys) and ys.max() - ys.min() < .2 * h and np.ptp(xs) > 4 * np.ptp(ys) and len(ys) > 900:
            y0, y1, x0, x1 = int(ys.min()), int(ys.max()), int(xs.min()), int(xs.max())
            return [{"rec_texts": ["Tekst strony."], "rec_polys": [[[x0, y0], [x1, y0], [x1, y1], [x0, y1]]]}]
        return []


def strona(rodzaj):
    im = Image.new("RGB", (600, 800), "white")
    d = ImageDraw.Draw(im)
    if rodzaj == "tekst":
        d.rectangle((40, 70, 300, 95), fill="black")
    elif rodzaj == "kurz":
        for x, y in ((70, 400), (210, 520), (330, 610), (480, 450), (150, 700), (500, 720)):
            d.rectangle((x, y, x + 1, y + 1), fill=(90, 90, 90))
    elif rodzaj == "cień":
        for x in range(14):
            d.line((x, 0, x, 800), fill=(40 + 12 * x,) * 3)
    elif rodzaj == "ilustracja":
        d.ellipse((150, 250, 420, 560), fill=(120, 110, 100), outline="black", width=4)
        d.line((100, 620, 500, 640), fill=(80, 80, 80), width=6)
    return im


class Ksiazka(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def czytaj(self, *rodzaje, zakres=(1, None)):
        pdf = self.root / "k.pdf"
        if not pdf.exists():
            first, *rest = [strona(r) for r in rodzaje]
            first.save(pdf, "PDF", save_all=True, resolution=72, append_images=rest)
        out, model = io.StringIO(), Model()
        with patch.object(engine, "load_ppocr_pipeline", return_value=model), contextlib.redirect_stdout(out):
            engine.run_ocr_job(pdf, self.root / "k.md", "cpu", 8, *zakres, use_dict=False)
        target = self.root / ("k.md" if zakres[1] is None else f"k_str_{zakres[0]}-{zakres[1]}.md")
        return target.read_text(encoding="utf-8").strip(), out.getvalue(), model.calls

    def test_pusta_strona_z_brudem(self):
        """Kurz i cień przy krawędzi nie są treścią. Książka powstaje bez ostrzeżeń."""
        for brud in ("kurz", "cień"):
            with self.subTest(brud):
                self.root = self.root / brud
                self.root.mkdir()
                text, log, _ = self.czytaj("tekst", brud, "tekst")
                self.assertEqual(text, "Tekst strony.\n\nTekst strony.")
                self.assertNotIn("DO SPRAWDZENIA", log)

    def test_ilustracja_jest_oznaczona(self):
        """Strona bez odczytu nie blokuje książki. Czytelnik widzi, gdzie zajrzeć do skanu."""
        text, log, _ = self.czytaj("tekst", "ilustracja", "tekst")
        self.assertEqual(text, f"Tekst strony.\n\n{ZNACZNIK}\n\nTekst strony.")
        self.assertRegex(log, r"DO SPRAWDZENIA.*: 2\b")
        for suffix in (".html", ".epub"):
            self.assertTrue((self.root / "k.md").with_suffix(suffix).is_file())

    def test_wznowienie_ponawia_tylko_strone_bez_odczytu(self):
        self.czytaj("tekst", "ilustracja", "kurz", "tekst")
        text, log, calls = self.czytaj()
        self.assertIn(ZNACZNIK, text)
        self.assertEqual(log.count("[POMINIĘTO]"), 3)
        self.assertGreater(calls, 0)

    def test_cala_ksiazka_uzywa_strony_z_proby(self):
        """Odczyt jednej strony w menu testowym przydaje się później przy całej książce."""
        self.czytaj("tekst", "tekst", zakres=(1, 1))
        self.assertTrue((self.root / "k_str_1-1.md").is_file())
        _, log, calls = self.czytaj()
        self.assertEqual((log.count("[POMINIĘTO]"), calls), (1, 1))

    def test_nic_nie_odczytano(self):
        """Całkowity brak odczytu to awaria, nie książka złożona z ostrzeżeń."""
        with self.assertRaisesRegex(RuntimeError, "Nie odczytano stron"):
            self.czytaj("ilustracja", "ilustracja")
        self.assertFalse((self.root / "k.md").exists())


class StronaZTabela(unittest.TestCase):
    def odczyt(self, rysuj):
        """Sama tabela 2 × 2. Model czyta wyłącznie wycinki komórek."""
        im = Image.new("RGB", (900, 1200), "white")
        d = ImageDraw.Draw(im)
        for x in (100, 450, 800):
            d.line((x, 200, x, 500), fill="black", width=3)
        for y in (200, 350, 500):
            d.line((100, y, 800, y), fill="black", width=3)
        for x in (200, 550):
            for y in (260, 410):
                d.rectangle((x, y, x + 90, y + 24), fill="black")
        rysuj(d)

        def predict(crop):
            return [{"rec_texts": ["komórka"], "rec_polys": [[[9, 9], [99, 9], [99, 33], [9, 33]]]}
                    ] if crop.shape[0] < 900 else []

        class Doc(list):
            pass
        with patch.object(engine, "render_page", return_value=im), warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return engine.pp_page(Doc(), 5, im, predict)

    def test_plamka_i_brzeg_skanu(self):
        tabela = "| komórka | komórka |\n| --- | --- |\n| komórka | komórka |"
        self.assertEqual(self.odczyt(lambda d: d.rectangle((600, 900, 609, 909), fill="black")), tabela)
        self.assertEqual(self.odczyt(lambda d: d.rectangle((0, 0, 6, 1200), fill="black")), tabela)

    def test_nieodczytana_tresc_obok_tabeli(self):
        raw = self.odczyt(lambda d: d.ellipse((300, 700, 600, 1000), fill="gray", outline="black", width=5))
        self.assertIn("| komórka | komórka |", raw)
        self.assertIn("[Strona 5 wymaga sprawdzenia na skanie]", raw)


if __name__ == "__main__":
    unittest.main()
