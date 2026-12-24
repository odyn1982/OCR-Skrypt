"""Detekcja na obrazie strony: litery nie są strzałkami, brud nie jest treścią."""
import os
from pathlib import Path
import unittest

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

import ocr_silnik as engine

FONTS = [p for p in (
    *(Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / n
      for n in ("times.ttf", "timesi.ttf", "timesbd.ttf", "timesbi.ttf", "georgia.ttf", "georgiai.ttf",
                "georgiab.ttf", "arial.ttf", "arialbd.ttf", "ariali.ttf")),
    *(Path("/usr/share/fonts/truetype") / n for n in (
        "liberation/LiberationSerif-Regular.ttf", "liberation/LiberationSerif-Italic.ttf",
        "liberation/LiberationSerif-Bold.ttf", "dejavu/DejaVuSerif.ttf",
        "liberation/LiberationSans-Regular.ttf"))) if p.is_file()]


# Kształty liter z krojów Microsoftu, których nie ma na Linuksie. Każdy bywał brany za strzałkę.
LETTERS = {
    "Times t": """
...##..
...##..
..###..
.####..
#######
..###..
..###..
..###..
..###..
..###..
..###..
..###..
..###..
..###..
..###.#
...####""",
    "Arial t": """
...##..
..###..
..###..
..###..
..###..
#######
#######
..###..
..###..
..###..
..###..
..###..
..###..
..###..
..###..
..###..
..###..
..###..
..#####
...####""",
    "Times †": """
..##...
..###..
...#...
...#...
#######
...#...
...#...
..###..
..##...
...#...
...#...
...#...
...#...
...#...
...#...
...#...
...#...""",
    "Georgia i": """
...######....
.########....
##########...
##..######...
.....#####...
.....#####...
....######...
....#####....
....#####....
....#####....
....#####....
....#####....
...#####.....
...#####.....
...#####.....
...#####.....
..#####......
..#####......
..#####......
..#####......
.######......
.#####.......
.######......
.######...##.
.##########..
..#########..
...#####.....""",
    "Georgia !": """
..#####.
.#######
.#######
########
########
.#######
.#######
.#######
.######.
..#####.
..#####.
..#####.
..####..
...###..
...###..
...###..
...###..
...##...
........
........
..#####.
.#######
.#######
########
.#######
.#######
..#####.""",
    "Arial J": """
...........####
..........#####
..........#####
..........#####
..........#####
..........#####
..........#####
..........#####
..........#####
..........#####
..........#####
..........#####
..........#####
..........#####
..........#####
..........#####
.####.....#####
#####.....#####
######....#####
.#####...######
.##############
.#############.
..############.
...##########..
....#######....""",
    "Times !": """
.####..
.#####.
.#####.
.#####.
.#####.
.#####.
.#####.
.####..
.####..
.####..
.####..
..###..
..###..
..###..
..###..
..###..
...#...
.......
..###..
.#####.
#######
######.
.#####.
..###..""",
    "Caladea †": """
...###....
...####...
...####...
.#.###.##.
##########
##########
##########
...####...
...####...
...####...
...####...
...####...
...####...
...####...
....##....
....##....
....##....
....##....
....##....
....##....""",
}


def page(width=1300, height=1700):
    return Image.new("RGB", (width, height), "white")


def bgr(image):
    return cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)


def symbols(image):
    return [a[2] for a in engine.detect_standalone_arrows(bgr(image))]


@unittest.skipUnless(FONTS, "Brak czcionek systemowych")
class Strzalki(unittest.TestCase):
    def test_znaki_w_wierszu_tekstu(self):
        """Spójnik „i”, cyfra „1” i inne pojedyncze znaki pozostają tekstem."""
        for font in FONTS:
            for points in (8, 10, 11, 12, 14):
                for scale in (3.0, 3.2):
                    im = page()
                    face = ImageFont.truetype(str(font), round(points * scale))
                    for row, ch in enumerate("iIl1jtfTJ!†‡|7Yy"):
                        ImageDraw.Draw(im).text((120, 60 + row * 95), f"cele {ch} zadania", 0, font=face)
                    with self.subTest(font=font.name, points=points, scale=scale):
                        self.assertEqual(symbols(im), [])

    def test_samotny_numer_strony_i_rozdzialu(self):
        """Znak bez sąsiadów rozpoznajemy po kształcie, nie po otoczeniu."""
        for font in FONTS:
            for px in (30, 36, 48, 60):
                im = page()
                face = ImageFont.truetype(str(font), px)
                for row, ch in enumerate("iIl1jtfT!†|7Y"):
                    ImageDraw.Draw(im).text((600, 60 + row * 120), ch, 0, font=face)
                with self.subTest(font=font.name, px=px):
                    self.assertEqual(symbols(im), [])

    def test_samotna_litera_o_dowolnej_wielkosci(self):
        """Wielkość pisma i skanu jest dowolna, dlatego reguła nie może działać tylko dla wybranych."""
        for font in FONTS:
            for px in range(16, 96):
                im = page(700, 1500)
                face = ImageFont.truetype(str(font), px)
                letters = "iIl1jtfT!†7J"
                for row, ch in enumerate(letters):
                    ImageDraw.Draw(im).text((300, 40 + row * 112), ch, 0, font=face)
                found = [(letters[int(a[0] - 40) // 112], a[2]) for a in engine.detect_standalone_arrows(bgr(im))]
                with self.subTest(font=font.name, px=px):
                    self.assertEqual(found, [])

    def test_ksztalty_liter_z_windows(self):
        for name, shape in LETTERS.items():
            dark = np.array([[c == "#" for c in row] for row in shape.split()])
            for scale in (1, 2):
                im = np.full((400, 400, 3), 255, np.uint8)
                glyph = np.kron(dark, np.ones((scale, scale), bool))
                im[100:100 + glyph.shape[0], 200:200 + glyph.shape[1]][glyph] = 0
                with self.subTest(name=name, scale=scale):
                    self.assertEqual([a[2] for a in engine.detect_standalone_arrows(im)], [])

    def test_sklejone_litery(self):
        """Stykające się litery („tt”, „ff”, „r–”) nie tworzą strzałki poziomej."""
        for font in FONTS:
            for px in (24, 27, 30, 36, 48):
                im = page()
                face = ImageFont.truetype(str(font), px)
                for row, text in enumerate(("netto ff tt fl r– z—", "FLIT TŁIF f—f t-t", "11,1 – 7–8 × ± ~ _")):
                    ImageDraw.Draw(im).text((120, 100 + row * 120), text, 0, font=face)
                with self.subTest(font=font.name, px=px):
                    self.assertEqual(symbols(im), [])

    def test_prawdziwe_strzalki_poziome(self):
        for length, symbol in ((60, "→"), (160, "———→")):
            for thickness in (1, 2, 3):
                im = np.full((900, 900, 3), 255, np.uint8)
                cv2.arrowedLine(im, (200, 200), (200 + length, 200), (0, 0, 0), thickness, tipLength=9 / length)
                with self.subTest(length=length, thickness=thickness):
                    self.assertEqual([a[2] for a in engine.detect_standalone_arrows(im)], [symbol])

    def test_prawdziwe_strzalki_pionowe(self):
        for length, tip in ((40, .3), (60, .18), (80, .16)):
            for thickness in (2, 3):
                im = np.full((900, 900, 3), 255, np.uint8)
                cv2.arrowedLine(im, (200, 200), (200, 200 + length), (0, 0, 0), thickness, tipLength=tip)
                cv2.arrowedLine(im, (600, 400 + length), (600, 400), (0, 0, 0), thickness, tipLength=tip)
                with self.subTest(length=length, thickness=thickness):
                    found = engine.detect_standalone_arrows(im)
                    self.assertEqual([a[2] for a in sorted(found)], ["↓", "↑"])


if __name__ == "__main__":
    unittest.main()
