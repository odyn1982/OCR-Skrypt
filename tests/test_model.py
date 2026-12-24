"""Rozpoznawanie prawdziwym modelem PP-OCR na CPU. Wymaga paczek z requirements_cpu.txt."""
import contextlib
from difflib import SequenceMatcher
import importlib.util
import io
import os
from pathlib import Path
import re
import tempfile
import unittest

from PIL import Image, ImageDraw, ImageFont

import ocr_silnik as engine

FONT = next((p for p in (Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / "times.ttf",
                         Path("/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf")) if p.is_file()), None)
A = ["Inicjatywa i odpowiedzialność kierownika wynikają z podzia-", "łu zadań. Idea ta pojawia się w literaturze od 1911 roku",
     "i nadal inspiruje badaczy. Efektywność zespołu zależy", "od wzajemnego zaufania oraz jasnych celów."]
B = ["Drugi akapit opisuje organizację pracy w fabryce. Jeśli", "ilość informacji rośnie, trzeba ustalić ich kolejność",
     "i sposób przekazywania między działami firmy."]
AKAPITY = [" ".join(p).replace("podzia- łu", "podziału") for p in (A, B)]


@unittest.skipUnless(FONT and importlib.util.find_spec("paddleocr"), "Brak PaddleOCR albo kroju Times")
class PrawdziwyModel(unittest.TestCase):
    """Strony A4 w 300 dpi, krój Times 11 pt, czytane pełną ścieżką książki."""
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def porownaj(self, text, expected):
        """Liczba i kolejność akapitów dokładnie. W samym tekście model może pomylić pojedynczy znak."""
        found = re.split(r"\n\n", text)
        self.assertEqual(len(found), len(expected), text)
        for got, wanted in zip(found, expected):
            self.assertGreater(SequenceMatcher(None, got, wanted, autojunk=False).ratio(), .98, got)

    def czytaj(self, *pages):
        source = self.root / "k.pdf"
        pages[0].save(source, "PDF", resolution=300, save_all=True, append_images=pages[1:])
        with contextlib.redirect_stdout(io.StringIO()):
            engine.run_ocr_job(source, self.root / "k.md", "cpu", threads=4)
        return (self.root / "k.md").read_text(encoding="utf-8").strip()

    def strona(self, *columns):
        image = Image.new("RGB", (2480, 3508), "white")
        draw = ImageDraw.Draw(image)
        for x, y, size, paragraphs in columns:
            font = ImageFont.truetype(str(FONT), size)
            for lines in paragraphs:
                for i, line in enumerate(lines):
                    draw.text((x + (70 if i == 0 else 0), y), line, "black", font=font)
                    y += round(1.3 * size)
        return image

    def test_akapity_prosto_i_z_pochyleniem(self):
        page = self.strona((300, 400, 46, [A, B] * 3))
        for angle in (0, 1.2):
            with self.subTest(angle=angle):
                tilted = page.rotate(-angle, resample=Image.Resampling.BICUBIC, fillcolor="white")
                self.porownaj(self.czytaj(tilted), AKAPITY * 3)

    def test_dwie_szpalty(self):
        page = self.strona((200, 400, 36, [A, B] * 2), (1330, 400, 36, [B, A] * 2))
        self.porownaj(self.czytaj(page), AKAPITY * 2 + AKAPITY[::-1] * 2)

    def test_ilustracja_i_pusta_strona_w_ksiazce(self):
        picture, empty = Image.new("RGB", (2480, 3508), "white"), Image.new("RGB", (2480, 3508), "white")
        draw = ImageDraw.Draw(picture)
        draw.ellipse((500, 700, 1900, 2300), fill=(150, 140, 130), outline="black", width=9)
        ImageDraw.Draw(empty).rectangle((0, 0, 30, 3508), fill=(50, 50, 50))
        text = self.czytaj(self.strona((300, 400, 46, [A])), picture, empty, self.strona((300, 400, 46, [B])))
        self.assertIn("\n\n[Strona 2 wymaga sprawdzenia na skanie]\n\n", text)
        self.porownaj(text, [AKAPITY[0], "[Strona 2 wymaga sprawdzenia na skanie]", AKAPITY[1]])


if __name__ == "__main__":
    unittest.main()
