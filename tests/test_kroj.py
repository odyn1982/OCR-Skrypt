"""Krój pisma ze skanu: pogrubienie, kursywa, odsyłacze. Druk syntetyczny, położenie znaków jak z modelu."""
import os
from pathlib import Path
import unittest

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

import ocr_kroj as kroj
import ocr_text
from ocr_kroj import BOLD, BOLD_END, ITALIC, ITALIC_END, SUP, SUP_END

WINDOWS = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
LINUX = Path("/usr/share/fonts/truetype/liberation")
FAMILY = {style: next((p for p in (WINDOWS / win, LINUX / f"LiberationSerif-{lin}.ttf") if p.is_file()), None)
          for style, win, lin in (("n", "times.ttf", "Regular"), ("b", "timesbd.ttf", "Bold"),
                                  ("i", "timesi.ttf", "Italic"), ("s", "times.ttf", "Regular"))}
FAMILY |= {style: next((p for p in (WINDOWS / win, LINUX / f"LiberationSans-{lin}.ttf") if p.is_file()), None)
           for style, win, lin in (("p", "arial.ttf", "Regular"), ("pb", "arialbd.ttf", "Bold"))}


def druk(*rows, odczyt=None, size=30, blur=.7, gray=70, dx=0):
    """Wiersze z odcinków (krój, tekst), przesunięte o dx piksela. Zwraca obraz, wiersze OCR i wynik modelu z położeniem wyrazów."""
    im = Image.new("L", (1136, 120 + 40 * len(rows)), 254)
    draw, items, result = ImageDraw.Draw(im), [], dict(rec_texts=[], rec_polys=[], text_word=[], text_word_boxes=[])
    for index, row in enumerate(rows):
        x, y = 100 + dx, 60 + 40 * index
        # Wyrazy stoją na linii pisma, a odsyłacz o 1/3 stopnia wyżej, tak samo w każdym kroju.
        base = y + round(size * .891)
        pieces, boxes = [], []
        for style, text in row:
            font = ImageFont.truetype(str(FAMILY[style]), round(size * .62) if style == "s" else size)
            for word in __import__("re").findall(r"\s+|\S+", text):
                width = draw.textlength(word, font=font)
                draw.text((x, base - (round(size * .32) if style == "s" else 0)), word, gray, font=font, anchor="ls")
                pieces.append(odczyt(word) if odczyt else word)
                boxes.append([x, y, x + width, y + 34])
                x += width
        text = "".join(pieces)
        result["rec_texts"].append(text)
        result["rec_polys"].append([[96, y], [x + 4, y], [x + 4, y + 36], [96, y + 36]])
        result["text_word"].append(pieces)
        result["text_word_boxes"].append(boxes)
        items.append((float(y), 96.0, text, float(x + 4), float(y + 36)))
    array = cv2.GaussianBlur(np.asarray(im), (0, 0), blur)
    return cv2.cvtColor(array, cv2.COLOR_GRAY2BGR), items, [result]


def glue(result, lost, line=-1):
    """Zgubiony odstęp: model podaje dwa wyrazy jako jeden, z jedną ramką."""
    pieces, boxes = result["text_word"][line], result["text_word_boxes"][line]
    k = [k for k, piece in enumerate(pieces) if piece.isspace()][lost]
    pieces[k - 1:k + 2] = [pieces[k - 1] + pieces[k + 1]]
    boxes[k - 1:k + 2] = [[*boxes[k - 1][:2], *boxes[k + 1][2:]]]


def czytaj(*rows, zmien=None, **options):
    im, items, results = druk(*rows, **options)
    if zmien:
        items = [(y0, x0, zmien(text), x1, y1) for y0, x0, text, x1, y1 in items]
    return [kroj.resolve_gaps(kroj.resolve_tails(line[2])) for line in kroj.style(im, items, results)[0]]


@unittest.skipUnless(all(FAMILY.values()), "Brak kroju szeryfowego")
class Kroj(unittest.TestCase):
    TLO = [[("n", text)] for text in (
        "Zwykły wiersz książki, z którym porównuje się inne", "wyrazy tej samej strony, bo każdy skan jest inny.",
        "Jeden bywa grubszy, drugi blady, a trzeci rozmyty", "przez kopiarkę. Dopiero typowy wyraz strony mówi,",
        "jak wygląda jej zwykły druk. Na stronie książki", "takich wyrazów jest zwykle kilkaset, więc wzorzec",
        "nie zależy od pojedynczej pomyłki przy pomiarze.", "Strona tytułowa ma ich kilka i osobną granicę.")]

    def test_kursywa_i_pogrubienie(self):
        for rows, expected in [
            ([("n", "Tytuł "), ("i", "Sekret z La Salette"), ("n", " jest znany.")],
             f"Tytuł {ITALIC}Sekret z La Salette{ITALIC_END} jest znany."),
            ([("b", "Przed objawieniem:"), ("n", " dzięki trzem opowieściom")],
             f"{BOLD}Przed objawieniem:{BOLD_END} dzięki trzem opowieściom"),
            ([("n", "Cały wiersz zwykły, bez wyróżnień w druku.")], "Cały wiersz zwykły, bez wyróżnień w druku."),
            ([("i", "Cały wiersz kursywą, a w nim i w tym także")],
             f"{ITALIC}Cały wiersz kursywą, a w nim i w tym także{ITALIC_END}"),
            ([("b", "ORĘDZIE SEKRETNE")], f"{BOLD}ORĘDZIE SEKRETNE{BOLD_END}"),
            ([("n", "LA SALETTE I FATIMA")], "LA SALETTE I FATIMA"),
        ]:
            for options in ({}, dict(size=26, gray=130), dict(size=38, blur=1.0)):
                with self.subTest(expected, **options):
                    self.assertEqual(czytaj(*self.TLO, rows, **options)[-1], expected)

    def test_odsylacz(self):
        for rows, expected in [
            ([("n", "Biskup Zola"), ("s", "2"), ("n", ", przyszły biskup")], f"Biskup Zola{SUP}2{SUP_END}, przyszły biskup"),
            ([("n", "spowiadał Melanię"), ("s", "24"), ("n", ".")], f"spowiadał Melanię{SUP}24{SUP_END}."),
            ([("s", "13"), ("n", " List do biskupa")], f"{SUP}13{SUP_END} List do biskupa"),
            ([("n", "Czy to prawda? Tak! W r. 1858, s. 38.")], "Czy to prawda? Tak! W r. 1858, s. 38."),
            ([("n", "Mówi: „Tak” i „Nie” w 1999.")], "Mówi: „Tak” i „Nie” w 1999."),
        ]:
            with self.subTest(expected):
                self.assertEqual(czytaj(*self.TLO, rows)[-1], expected)

    def test_polozenie_na_siatce_skanu(self):
        """Ten sam druk trafia na piksele skanera różnie: cudzysłów styka się z literą, a cienka cyfra pęka."""
        for dx in (0, .25, .5, .75):
            for blur in (.55, .8):
                with self.subTest(dx=dx, blur=blur):
                    text = "wydanie z „Imprimatur” kardynała"
                    self.assertEqual(self.cudzyslowy([("n", text)], odczyt=lambda w: w.replace("„", ""), dx=dx, blur=blur)[-1], text)
                    row = [("n", "Biskup Zola"), ("s", "2"), ("n", ", przyszły biskup")]
                    self.assertEqual(czytaj(*self.TLO, row, dx=dx, blur=blur)[-1], f"Biskup Zola{SUP}2{SUP_END}, przyszły biskup")

    def test_przerwana_cienka_cyfra(self):
        """Najcieńsze miejsce małej dwójki ginie w skanie i zostają dwa kawałki, jeden nad drugim."""
        im, items, results = druk(*self.TLO, [("n", "Biskup Zola"), ("s", "2"), ("n", ", przyszły biskup")])
        x0, y0, x1, _ = map(round, results[0]["text_word_boxes"][-1][3])
        rows = np.flatnonzero((im[y0:y0 + 24, x0:x1, 0] < 200).any(1)) + y0
        for thin in rows[len(rows) * 2 // 3:][:2]:
            im[thin, x0:x1] = np.maximum(im[thin, x0:x1], 200)
        self.assertEqual(kroj.style(im, items, results)[0][-1][2], f"Biskup Zola{SUP}2{SUP_END}, przyszły biskup")

    def test_cudzyslow_zlany_z_litera(self):
        """Drugi przecinek łączy się z następną literą jasną smugą rozmytego druku."""
        text = "wydanie z „Imprimatur” kardynała"
        im, items, results = druk(*self.TLO, [("n", text)], odczyt=lambda w: w.replace("„", '"'))
        x, y = map(round, results[0]["text_word_boxes"][-1][4][:2])
        im[y + 24:y + 27, x + 7:x + 18] = np.minimum(im[y + 24:y + 27, x + 7:x + 18], 200)
        self.assertEqual(kroj.opening_quotes(im, [(y0, x0, y1, x1, t) for y0, x0, t, x1, y1 in items], results)[-1][4], text)

    def test_grubosc_zalezy_od_liter(self):
        """„s”, „y”, „c” mają cieńszą kreskę niż „l”, „h”, „B”, ale pogrubienie widać w obu."""
        for size, dx in ((26, 0), (30, .5), (38, .25)):
            for word in ("zwycięży wszystko", "Bibliach hodował"):
                for style, expected in (("n", word), ("b", f"{BOLD}{word}{BOLD_END}")):
                    with self.subTest(word, style=style, size=size):
                        rows = [("n", "Jan mówi, że "), (style, word), ("n", " w tym roku")]
                        self.assertEqual(czytaj(*self.TLO, rows, size=size, dx=dx)[-1], f"Jan mówi, że {expected} w tym roku")

    def test_odsylacz_zle_odczytany(self):
        """Model bierze małą cyfrę za cudzysłów lub ją gubi. Miejsce odsyłacza mimo to jest widoczne."""
        row = [("n", "spowiadał Melanię"), ("s", "24"), ("n", " po powrocie")]
        self.assertEqual(czytaj(*self.TLO, row, odczyt=lambda t: t.replace("24", '"'))[-1],
                         f'spowiadał Melanię{SUP}"{SUP_END} po powrocie')
        self.assertEqual(czytaj(*self.TLO, row, odczyt=lambda t: t.replace("24", ""))[-1],
                         f"spowiadał Melanię{SUP}{SUP_END} po powrocie")
        self.assertEqual(czytaj(*self.TLO, row, odczyt=lambda t: t.replace("24", "²⁴"))[-1],
                         f"spowiadał Melanię{SUP}24{SUP_END} po powrocie")

    def test_peknieta_litera_to_nie_odsylacz(self):
        """Gdy znak stoi na początku lub w środku wyrazu i nie jest cyfrą, to kawałek litery."""
        for row, wrong in [([("n", "Papież Jan i "), ("s", "2"), ("n", "Paweł")], "2"),
                           ([("n", "Papież P"), ("s", "4"), ("n", "aweł")], "4")]:
            clean = "".join(text for _, text in row).replace(wrong, "")
            self.assertEqual(czytaj(*self.TLO, row, odczyt=lambda t, c=wrong: t.replace(c, ""))[-1], clean)

    def pasek(self, word, digit, style="n"):
        """Wycinek wiersza z wyrazem i małą cyfrą tuż za nim."""
        im = druk([(style, word), ("s", digit)])[0]
        ink = np.clip(kroj.darkness(im)[58:104, 90:500] / 180, 0, 1)
        return ink

    def test_kropka_za_odsylaczem(self):
        """Model gubi kropkę lub przecinek stojące za małą cyfrą. W druku widać je na linii pisma."""
        for znak in ".,":
            row = [("n", "spowiadał Melanię"), ("s", "18"), ("n", znak + " Dalej")]
            with self.subTest(znak):
                self.assertEqual(czytaj(*self.TLO, row, odczyt=lambda t, z=znak: t.replace(z, ""))[-1],
                                 f"spowiadał Melanię{SUP}18{SUP_END}{znak} Dalej")
        self.assertEqual(czytaj(*self.TLO, [("n", "spowiadał Melanię"), ("s", "18"), ("n", " po powrocie")])[-1],
                         f"spowiadał Melanię{SUP}18{SUP_END} po powrocie")

    def test_cudzyslow_i_odsylacz_odczytane_jako_jeden_znak(self):
        row = [("i", "mistyczne małżeństwo”"), ("s", "9"), ("n", ".")]
        self.assertEqual(kroj.raised_digits(self.pasek("małżeństwo”", "9", "i"))[0][2], 1)
        self.assertEqual(kroj.bare(czytaj(*self.TLO, row, odczyt=lambda t: t.replace("9", "").replace("”", '"').replace(".", ""))[-1]),
                         'mistyczne małżeństwo".')
        self.assertIn(f'małżeństwo"{SUP}{SUP_END}.', czytaj(*self.TLO, row, odczyt=lambda t: t.replace("9", "").replace("”", '"'))[-1])

    def test_bledy_odsylacz_po_odstepie(self):
        """Z bladego „15” widać tylko jedynkę, a numer jest osobnym wyrazem."""
        line = dict(sup=[(622.0, 624.0, 1, False, ".")], words=[
            dict(text='Bóg!...",', x=(500, 620), centers=[510, 525, 540, 560, 575, 585, 595, 605, 615]),
            dict(text="15", x=(627, 646), centers=[633, 640])])
        tokens = ['Bóg!...",', "15"]
        kroj._superscripts(line, tokens)
        self.assertEqual(tokens, ['Bóg!...",', f"{SUP}15{SUP_END}."])

    def test_numer_noty_bez_kropki_z_nastepnego_znaku(self):
        """Dolny cudzysłów za numerem noty nie jest przecinkiem po odsyłaczu."""
        self.assertEqual(czytaj(*self.TLO, [("s", "16"), ("n", " „Patrz niżej”")], odczyt=lambda t: t.replace("„", ""))[-1],
                         f"{SUP}16{SUP_END} Patrz niżej”")

    def test_cudzyslow_przed_numerem_noty(self):
        """Numer noty stoi wysoko, a cudzysłów nisko. Model zamienia je czasem miejscami."""
        row = [("s", "1"), ("n", " „Biskup jest postacią")]
        im, items, results = druk(*self.TLO, row)
        pieces = results[0]["text_word"][-1]
        pieces[:] = ["„1", " ", "Biskup", *pieces[3:]]
        items[-1] = (*items[-1][:2], "".join(pieces), *items[-1][3:])
        self.assertEqual(kroj.resolve_gaps(kroj.style(im, items, results)[0][-1][2]), f"{SUP}1{SUP_END} „Biskup jest postacią")

    def test_rok_przed_odsylaczem(self):
        self.assertEqual(czytaj(*self.TLO, [("n", "wydano w roku 1858"), ("s", "3"), ("n", ".")])[-1],
                         f"wydano w roku 1858{SUP}3{SUP_END}.")

    def test_odsylacz_po_cudzyslowie(self):
        self.assertEqual(czytaj(*self.TLO, [("n", 'nasz Jezus Chrystus"'), ("s", "11"), ("n", ".")])[-1],
                         f'nasz Jezus Chrystus"{SUP}11{SUP_END}.')

    def test_bialy_druk_na_kolorowym_tle(self):
        row = [("n", "Tytuł "), ("i", "Sekret z La Salette"), ("n", " jest znany.")]
        im, items, results = druk(*self.TLO, row)
        self.assertEqual(kroj.style(255 - im // 2, items, results)[0][-1][2],
                         f"Tytuł {ITALIC}Sekret z La Salette{ITALIC_END} jest znany.")

    def test_zgubiony_odstep_na_fakturze_okladki(self):
        """Faktura kolorowego papieru nie może wypełniać przerw między wyrazami."""
        im, items, results = druk(*self.TLO, [("n", "swoich gospodarzy i innych")])
        glue(results[0], 0)
        items[-1] = (*items[-1][:2], "swoichgospodarzy i innych", *items[-1][3:])
        noise = np.random.default_rng(2).normal(0, 9, im.shape[:2])[..., None]
        cover = np.clip(255 - im * .5 + noise, 0, 255).astype(np.uint8)
        self.assertEqual(kroj.resolve_gaps(kroj.style(cover, items, results)[0][-1][2]), "swoich gospodarzy i innych")

    def cudzyslowy(self, row, **options):
        im, items, results = druk(*self.TLO, row, **options)
        boxes = [(y0, x0, y1, x1, text) for y0, x0, text, x1, y1 in items]
        return [box[4] for box in kroj.opening_quotes(im, boxes, results)]

    def test_cudzyslow_otwierajacy(self):
        """Model gubi „ albo czyta go jako przecinek. W druku to dwa znaki tuż pod linią pisma."""
        for style, text in [("n", "wydanie z „Imprimatur” kardynała"), ("i", "„W naszej epoce żałosnego” (3)"),
                            ("n", "sekretu („Rzym przemówi”) oraz"), ("i", "mówi: „Biada wam, gdy” i „Nie”"),
                            ("n", "Gouin, op. cit., s. 15, itd., por. s.169."), ("n", "Tak, nie; owszem... i tak dalej, 1,5 roku."), ("i", "Zdanie, w którym, jak widać, są przecinki.")]:
            for read in ("", ",", ",,", '"'):
                for options in ({}, dict(size=26, gray=130)):
                    with self.subTest(text, read=read, **options):
                        lines = self.cudzyslowy([(style, text)], odczyt=lambda word: word.replace("„", read), **options)
                        self.assertEqual(lines[-1], text)
                        self.assertEqual(lines[:-1], [row[0][1] for row in self.TLO])

    def test_cudzyslow_w_trudnym_druku(self):
        bez = dict(odczyt=lambda word: word.replace("„", ""))
        for text in ("„WYDAWNICTWO ANTYK MARCIN”", "w maju 1982 roku: „...różne narody”", "Mówi: „Wierzę w Boga”"):
            self.assertEqual(self.cudzyslowy([("n", text)], **bez)[-1], text)

        def zmieniony(text, change):
            """Druk z cudzysłowem poprawionym na obrazie: (x lewego przecinka, x litery, linia pisma)."""
            im, items, results = druk(*self.TLO, [("n", text)], **bez)
            x, y = results[0]["text_word_boxes"][-1][text.split(" ").index(next(w for w in text.split(" ") if "„" in w)) * 2][:2]
            change(im, int(x), int(y))
            return kroj.opening_quotes(im, [(y0, x0, y1, x1, t) for y0, x0, t, x1, y1 in items], results)[-1][4]

        def pekniety(im, x, y):
            """Blady przecinek z jasnym rzędem pośrodku."""
            rows = np.flatnonzero((im[y:y + 40, x:x + 6, 0] < 180).any(1)) + y
            im[rows[len(rows) // 2], x:x + 6] = 254

        def zlane(im, x, y):
            """Przecinki cudzysłowu stykają się ze sobą."""
            rows = np.flatnonzero((im[y:y + 40, x:x + 6, 0] < 180).any(1)) + y
            im[rows[0]:rows[0] + 4, x + 1:x + 12] = 70
        self.assertEqual(zmieniony("dzieło: „Ojcze nasz” i", zlane), "dzieło: „Ojcze nasz” i")

        def sklejony(im, x, y):
            """Drugi przecinek dotyka stopki litery, więc widać tylko pierwszy."""
            rows = np.flatnonzero((im[y:y + 40, x:x + 6, 0] < 180).any(1)) + y
            im[rows[0] + 1:rows[0] + 3, x + 9:x + 16] = 70

        def pochyly(im, x, y):
            """Pochylone przecinki zachodzą na siebie w poziomie, ale się nie stykają."""
            rows = np.flatnonzero((im[y:y + 40, x:x + 6, 0] < 180).any(1)) + y
            im[rows[0] - 2:y + 38, x - 1:x + 13] = 254
            for start in (x - 1, x + 5):
                cv2.line(im, (start + 5, int(rows[0])), (start, int(rows[0]) + 7), (70,) * 3, 2)
        self.assertEqual(zmieniony("pisane rzeczowo. „Tak ma być” i", pochyly), "pisane rzeczowo. „Tak ma być” i")
        self.assertEqual(zmieniony("pisane rzeczowo. „Tak ma być, pisała", pochyly), "pisane rzeczowo. „Tak ma być, pisała")
        self.assertEqual(zmieniony("Powiedział: „Ojcze nasz” i", pekniety), "Powiedział: „Ojcze nasz” i")
        self.assertEqual(zmieniony("z biskupstwa. „A to dlaczego?” - pyta", sklejony), "z biskupstwa. „A to dlaczego?” - pyta")
        # Bez cudzysłowu zamykającego pojedynczy znak to za mało.
        self.assertEqual(zmieniony("z biskupstwa. „A to dlaczego? - pyta", sklejony), "z biskupstwa. A to dlaczego? - pyta")

    def test_cudzyslow_odczytany_jako_osobny_znak(self):
        """Dołączenie takiego znaku do wyrazu zmienia liczbę wyrazów, ale wiersz nie może przez to stracić kursywy."""
        for sign in (",,", '"', "."):
            with self.subTest(sign):
                im, items, results = druk(*self.TLO, [("i", "„Zawsze w planach Boskiej Opatrzności, gdy Bóg")])
                pieces, rects = results[0]["text_word"][-1], results[0]["text_word_boxes"][-1]
                x0, y0, x1, y1 = rects[0]
                pieces[:1], rects[:1] = [sign, " ", "Zawsze"], [[x0, y0, x0 + 10, y1], [x0 + 10, y0, x0 + 12, y1], [x0 + 12, y0, x1, y1]]
                boxes = [(a, b, d, c, text) for a, b, text, c, d in items]
                boxes[-1] = (*boxes[-1][:4], sign + " Zawsze w planach Boskiej Opatrzności, gdy Bóg")
                boxes = kroj.opening_quotes(im, boxes, results)
                self.assertEqual(boxes[-1][4], "„Zawsze w planach Boskiej Opatrzności, gdy Bóg")
                lines = kroj.style(im, [(a, b, text, c, d) for a, b, d, c, text in boxes], results)[0]
                self.assertEqual(kroj.publish(lines[-1][2]), "*„Zawsze w planach Boskiej Opatrzności, gdy Bóg*")

    def test_cudzyslow_po_nawiasie_odczytany_osobno(self):
        im, items, results = druk(*self.TLO, [("i", "tych książek („egzemplarzy” z Lecce) z rąk")])
        pieces, rects = results[0]["text_word"][-1], results[0]["text_word_boxes"][-1]
        x0, y0, x1, y1 = rects[4]
        pieces[4:5] = ["(,", " ", "egzemplarzy”"]
        rects[4:5] = [[x0, y0, x0 + 18, y1], [x0 + 18, y0, x0 + 20, y1], [x0 + 20, y0, x1, y1]]
        items[-1] = (*items[-1][:2], "tych książek („egzemplarzy” z Lecce) z rąk", *items[-1][3:])
        self.assertEqual(kroj.publish(kroj.style(im, items, results)[0][-1][2]), "*tych książek („egzemplarzy” z Lecce) z rąk*")

    def test_przecinek_zamiast_cudzyslowu_z_odstepem(self):
        im, items, results = druk(*self.TLO, [("n", "tych książek („egzemplarzy” z Lecce)")])
        results[0]["text_word"][-1][4] = "(, egzemplarzy”"
        boxes = [(y0, x0, y1, x1, text) for y0, x0, text, x1, y1 in items]
        boxes[-1] = (*boxes[-1][:4], "tych książek (, egzemplarzy” z Lecce)")
        self.assertEqual(kroj.opening_quotes(im, boxes, results)[-1][4], "tych książek („egzemplarzy” z Lecce)")

    def test_przecinek_doklejony_do_poprzedniego_wyrazu(self):
        im, items, results = druk(*self.TLO, [("n", "śpiewające „Tantum ergo” i dźwięki")])
        pieces, rects = results[0]["text_word"][-1], results[0]["text_word_boxes"][-1]
        pieces[0], pieces[2] = "śpiewające,", "Tantum"
        rects[0], rects[1], rects[2] = [*rects[0][:2], rects[2][0] + 9, rects[0][3]], rects[1], [rects[2][0] + 14, *rects[2][1:]]
        boxes = [(y0, x0, y1, x1, text) for y0, x0, text, x1, y1 in items]
        boxes[-1] = (*boxes[-1][:4], "śpiewające, Tantum ergo” i dźwięki")
        self.assertEqual(kroj.opening_quotes(im, boxes, results)[-1][4], "śpiewające „Tantum ergo” i dźwięki")
        self.assertEqual(self.cudzyslowy([("n", "śpiewające, „Tantum ergo” i dźwięki")], odczyt=lambda w: w.replace("„", ""))[-1],
                         "śpiewające, „Tantum ergo” i dźwięki")

    def test_rok_to_nie_odsylacz(self):
        """Falujący wiersz podnosi ostatnią cyfrę, ale czterocyfrowy rok zostaje w całości."""
        line = dict(sup=[(130.0, 140.0, 1, False, "")], words=[dict(text="1894", x=(100, 140), centers=[105, 115, 125, 135])])
        tokens = ["1894"]
        kroj._superscripts(line, tokens)
        self.assertEqual(tokens, ["1894"])

    def test_zgubione_odstepy(self):
        for row in ("SEKRET MATKI BOŻEJ", "swoich gospodarzy i innych", "Z LA SALETTE", "samej Melanii ijej matki"):
            for lost in range(row.count(" ")):
                parts = row.split(" ")
                read = " ".join(parts[:lost] + [parts[lost] + parts[lost + 1]] + parts[lost + 2:])
                with self.subTest(read):
                    im, items, results = druk(*self.TLO, [("n", row)])
                    glue(results[0], lost)
                    items[-1] = (*items[-1][:2], read, *items[-1][3:])
                    text = kroj.style(im, items, results)[0][-1][2]
                    self.assertRegex(text, f"[{kroj.GAP}{kroj.WEAK}]")
                    self.assertEqual(kroj.resolve_gaps(kroj.resolve_tails(text), lambda word, known=row.split(): word in known), row)

    def test_rozstrzelony_tytul(self):
        """Między literami jest tu prawie tyle miejsca, ile między wyrazami. Rozstrzyga dopiero słownik."""
        im, items, results = druk(*self.TLO, [("n", "O S O B O W O Ś Ć  M E L A N I I")], size=26)
        boxes, whole = results[0]["text_word_boxes"][-1], "OSOBOWOŚĆMELANII"
        results[0]["text_word"][-1], results[0]["text_word_boxes"][-1] = [whole], [[*boxes[0][:2], *boxes[-1][2:]]]
        items[-1] = (*items[-1][:2], whole, *items[-1][3:])
        text = kroj.style(im, items, results)[0][-1][2]
        self.assertEqual(kroj.resolve_gaps(text, lambda w: w in ("OSOBOWOŚĆ", "MELANII")), "OSOBOWOŚĆ MELANII")
        self.assertEqual(kroj.resolve_gaps(text, lambda w: w == whole), whole)
        self.assertEqual(kroj.resolve_gaps(text), whole)

    def test_caly_ciag_sklejonych_wyrazow(self):
        known = {"opracowany", "objaśniony", "pełnym", "brzmieniu", "tak", "aby", "wierni", "lepiej", "dojdą", "sekretem",
                 "przyjęcie", "przy", "jęcie", "tytułem", "tytuł", "em", "id", "ruga", "druga", "za", "kita", "mary", "je",
                 "maryję", "wyczerpuje", "wyczer", "pu", "materializowaniu", "iz", "zmysłowości", "matka", "orędzia",
                 "niewdzięczników", "niewdzięcz", "grzeszników", "zła", "salette", "la", "orędzie", "orędzi", "edo", "do",
                 "ogłoszenia", "bez", "zwłoki", "zwłok", "całemu", "jej", "ludowi"}
        for text, expected in [
            ("opraco-~wany?i?objaśniony?w?pełnym?brzmieniu, tak?aby?wierni?lepiej",
             "opraco-~wany i objaśniony w pełnym brzmieniu, tak aby wierni lepiej"),
            ("Calvat|iMaksyminowi|Giraud|Lyon", "Calvat i Maksyminowi Giraud Lyon"),
            ("d?ojdą SA?LETTE sekre?tem I?II XXI?II", "dojdą SALETTE sekretem III XXIII"),
            ("54010|Nancy 1904|r. w?r. 1846", "54010 Nancy 1904 r. w r. 1846"),
            ("objaśnionyw?pełnym", "objaśniony w pełnym"),
            ("orędzi?edo?ogłoszeni?a bez?zwłok|icalemuJ?ejl?udowi", "orędzie do ogłoszenia bez zwłoki calemu Jej ludowi"),
            # Znane słowo w całości jest pewniejsze niż dwa znane kawałki.
            ("Przyj?ęcie tytuł|em Maryj?e OREDZ?IA", "Przyjęcie tytułem Maryje OREDZIA"),
            # Wyraz przeniesiony z wiersza do wiersza ocenia się w całości.
            ("wyczer-~p?uje grzeszników|i|niewdzięcz-~ników", "wyczer-~puje grzeszników i niewdzięcz-~ników"),
            # Przerwa zostaje tam, gdzie jest w druku, jeśli podział obok nie jest wyraźnie lepszy.
            ("I|DRUGA Z|AKITA zmysłowości|i|zmaterializowaniu Z|LA", "I DRUGA Z AKITA zmysłowości i zmaterializowaniu Z LA")]:
            marked = text.replace("?", kroj.WEAK).replace("|", kroj.GAP).replace("~", ocr_text.BREAK)
            self.assertEqual(kroj.resolve_gaps(marked, lambda w: w.lower() in known, {"akita", "maksyminowi"})
                             .replace(ocr_text.BREAK, "~"), expected)

    def test_wiersz_bez_odstepow_ma_nizszy_prog(self):
        """W wierszu sklejonym w całości podejrzana jest każda szersza przerwa. Rozstrzyga słownik."""
        for source, expected in (("takabywiernilepiejgozrozumieli", True), ("tak aby wierni lepiejgo", False)):
            columns, centers, x = np.zeros(900, bool), [], 5
            for k, c in enumerate(source):
                if c == " ":
                    centers.append(x + 2)
                    x += 6
                    continue
                columns[x:x + 9] = True
                centers.append(x + 4)
                x += 9 + (4 if source[:k + 1].endswith(("tak", "aby", "wierni", "lepiej", "go")) else 1)
            sure, weak = kroj.missing_spaces(columns, source, centers, 15)
            self.assertEqual((sure, bool(weak)), ([], expected), source)
            marked = "".join(kroj.WEAK * (k in weak) + c for k, c in enumerate(source))
            known = {"tak", "aby", "wierni", "lepiej", "go", "zrozumieli"}
            self.assertEqual(kroj.resolve_gaps(marked, lambda w: w in known),
                             "tak aby wierni lepiej go zrozumieli" if expected else source)

    def test_najwezszy_odstep_wiersza(self):
        """Wąski odstęp na końcu wiersza nie zabiera miejsca zgubionemu."""
        columns, centers, x = np.zeros(900, bool), [], 5
        source, spaces = "publikujemy pełne Orędziez Akita o czasach", iter([6, 6, 6, 7, 4])
        for k, c in enumerate(source):
            if c == " ":
                gap = next(spaces)
                centers.append(x + gap // 2)
                x += gap
                continue
            columns[x:x + 9] = True
            centers.append(x + 4)
            x += 9 + (4 if source[:k + 1].endswith("Orędzie") else 0 if source[k + 1:k + 2] == " " else 1)
        self.assertEqual(kroj.missing_spaces(columns, source, centers, 15), ([], [source.index("z A")]))

    def test_przerwa_przy_cudzyslowie_to_nie_odstep(self):
        """Model podaje ramkę całego wyrazu, więc położenie litery bywa przesunięte o jedną."""
        for source, starts, lost in (("nota Viva”, dalej", (0, 60, 130), 100), ("nota („Viva dalej", (0, 60, 130), 80),
                                     ("nota VivaTak dalej", (0, 60, 130), 95)):
            columns = np.ones(200, bool)
            for x in (50, 120, lost):
                columns[x:x + 10] = False
            words = source.split()
            centers = []
            for word, x in zip(words, starts):
                centers += [x + 5 + k * (48 / len(word)) for k in range(len(word))] + [x + 55]
            sure, weak = kroj.missing_spaces(columns, source, centers[:-1], 15)
            self.assertEqual(bool(sure + weak), "Tak" in source, source)

    def test_rozstrzelony_wyraz(self):
        known = {"papież", "tak", "to", "i", "tu"}
        for text, expected in [("JAN PAWEŁ II P a p ie ż", "JAN PAWEŁ II Papież"), ("to i tu", "to i tu"),
                               ("a b c d e", "a b c d e")]:
            self.assertEqual(kroj.resolve_gaps(text, lambda w: w.lower() in known), expected)

    def test_krojow_nie_miesza_zgubiony_odstep(self):
        im, items, results = druk(*self.TLO, [("n", "Zwykłe słowa dlaczego "), ("i", "Sekret pasterki")])
        glue(results[0], 2)
        items[-1] = (*items[-1][:2], "Zwykłe słowa dlaczegoSekret pasterki", *items[-1][3:])
        text = kroj.resolve_gaps(kroj.style(im, items, results)[0][-1][2], lambda w: w in ("dlaczego", "Sekret"))
        self.assertEqual(text, f"Zwykłe słowa dlaczego {ITALIC}Sekret pasterki{ITALIC_END}")

    def test_caly_wiersz_slabo_pogrubiony(self):
        """Pojedynczy wyraz może być niepewny. Równo grubszy cały wiersz to już pogrubienie."""
        def line(*ratios):
            words = [dict(text="objawienie", x=(100 * k, 100 * k + 80), letters=10, stems=8, slant=-1.0, weight=2.4 * r,
                          centers=[0] * 10, glued="") for k, r in enumerate(ratios)]
            return dict(words=words, sup=[], band=(10, 26), peak=110)
        lines = [line(1.0, .97, 1.03, 1.06, .95) for _ in range(12)]
        for ratios, bold in (((1.19, 1.24, 1.24, 1.21), True), ((1.12, 1.05, 1.1, 1.14), False),
                             ((1.3, 1.02, 1.03, 1.0), False)):
            page = [*lines, line(*ratios)]
            kroj._classify(page)
            self.assertEqual([w["b"] for w in page[-1]["words"][1:]], [bold] * 3)
            self.assertFalse(any(w["b"] for row in page[:-1] for w in row["words"]))

        # Pierwszy wyraz jest wyraźnie cieńszy od pozostałych, więc nie należy do pogrubienia.
        page = [*lines, line(1.12, 1.36, 1.4, 1.38)]
        kroj._classify(page)
        self.assertEqual([w["b"] for w in page[-1]["words"]], [False, True, True, True])

    def test_strona_w_wiekszosci_pogrubiona(self):
        """Gdy pogrubiony jest prawie cały tekst, typowy wyraz strony nie jest wzorcem zwykłego druku."""
        def line(ratio, peak=110):
            words = [dict(text="objawienie", x=(100 * k, 100 * k + 80), letters=10, stems=8, slant=-1.0, centers=[0] * 10,
                          weight=2.4 * ratio * step, glued="") for k, step in enumerate((1.0, .97, 1.03, 1.02))]
            return dict(words=words, sup=[], band=(10, 26), peak=peak)

        def grube(page):
            kroj._classify(page)
            return [any(w["b"] for w in row["words"]) for row in page]
        self.assertEqual(grube([*[line(1.0) for _ in range(5)], *[line(1.34) for _ in range(12)]]), [False] * 5 + [True] * 12)
        # Płynne różnice grubości i kilka wyblakłych wierszy to dalej jeden krój.
        self.assertFalse(any(grube([line(1 + .03 * k) for k in range(12)])))
        self.assertFalse(any(grube([*[line(1.0, peak=60) for _ in range(5)], *[line(1.34) for _ in range(12)]])))

    def test_granica_kroju(self):
        """Wyraz jednoliterowy i liczba nie mają własnego kroju. Rozstrzyga cudzysłów, początek akapitu i sąsiedzi."""
        for rows, expected in [
            ([("n", "Tak pisze siostra Łucja („"), ("i", "W Portugalii zachowa się"), ("n", " dogmat)")],
             f"Tak pisze siostra Łucja {ITALIC}(„W Portugalii zachowa się{ITALIC_END} dogmat)"),
            ([("n", "jak doszło do przemilczenia "), ("i", "Sekretu"), ("n", " we Francji? Oto")],
             f"jak doszło do przemilczenia {ITALIC}Sekretu{ITALIC_END} we Francji? Oto"),
            ([("n", "Czytamy w "), ("i", "Sekrecie"), ("n", " o tym wszystkim")],
             f"Czytamy w {ITALIC}Sekrecie{ITALIC_END} o tym wszystkim"),
            ([("n", "słowa Apokalipsy: "), ("b", "„Na końcu moje Serce zwycięży!”"), ("n", " - może być")],
             f"słowa Apokalipsy: {BOLD}„Na końcu moje Serce zwycięży!”{BOLD_END} - może być"),
            ([("b", "tel. 0-22 6544319, fax 0-22 6544520")], f"{BOLD}tel. 0-22 6544319, fax 0-22 6544520{BOLD_END}"),
            ([("n", "tel. 0-22 6544319, fax 0-22 6544520")], "tel. 0-22 6544319, fax 0-22 6544520"),
            # Liczba nie bierze kursywy od tytułu, a krótki wyraz obok kursywy do niej należy.
            ([("n", "Jego dziełom (cyt. za "), ("i", "Rycerzem Niepokalanej"), ("n", " 6/1998 s. 224).")],
             f"Jego dziełom (cyt. za {ITALIC}Rycerzem Niepokalanej{ITALIC_END} 6/1998 s. 224)."),
            ([("n", "opracowania zatytułowanego "), ("i", "Os apelos da Mensagen de Fatima")],
             f"opracowania zatytułowanego {ITALIC}Os apelos da Mensagen de Fatima{ITALIC_END}"),
            # Cudzysłów zamykający kończy wyróżnienie, a nie zaczyna.
            ([("n", "radziłabym „największą rozwagę” (z "), ("i", "Familie Chretienne"), ("n", " z 12 maja)")],
             f"radziłabym „największą rozwagę” (z {ITALIC}Familie Chretienne{ITALIC_END} z 12 maja)"),
        ]:
            with self.subTest(expected):
                self.assertEqual(czytaj(*self.TLO, rows)[-1], expected)
        akapit = czytaj([("i", "Koniec akapitu.")], [("i", "W naszej epoce wielu ludzi nie wierzy w objawienia")],
                        [("n", "i w to, co zapowiadały. Dlatego trzeba je znać.")], *self.TLO)
        self.assertEqual(akapit[1], f"{ITALIC}W naszej epoce wielu ludzi nie wierzy w objawienia{ITALIC_END}")

    def test_nawias_przyklejony_do_cudzyslowu(self):
        """Wyrazy z obu stron zgubionego odstępu mierzy się osobno, bo zwykle mają różny krój."""
        for row, expected in [
            ([("n", "przed dniem ostatecznym” ("), ("i", "Dzienniczek"), ("n", " 83).")],
             f"przed dniem ostatecznym” {ITALIC}(Dzienniczek{ITALIC_END} 83)."),
            ([("i", "Gesta Dei per Francos”"), ("n", " („Dzieła Boga”) Czy zawsze")],
             f"{ITALIC}Gesta Dei per Francos”{ITALIC_END} („Dzieła Boga”) Czy zawsze"),
        ]:
            im, items, results = druk(row, *self.TLO)
            glue(results[0], 2 if "ostatecznym" in expected else 3, line=0)
            first = (*items[0][:2], items[0][2].replace("” (", "”("), *items[0][3:])
            for lost in ("", "„"):
                with self.subTest(expected, bez=lost):
                    # Cudzysłowu, którego model nie widział, nie ma w pomiarze, ale jest już w tekście wiersza.
                    seen = [[piece.replace("(" + lost, "(") if lost else piece for piece in line] for line in results[0]["text_word"]]
                    lines = kroj.style(im, [first, *items[1:]], [results[0] | {"text_word": seen}])[0]
                    self.assertEqual(kroj.resolve_gaps(lines[0][2]), expected)

    def test_rzymska_liczba_nie_jest_pogrubiona(self):
        """Litera „I” to sama gruba kreska, więc jej grubość nic nie mówi."""
        page = czytaj([("b", "http://adres.pl/Katalog")], [("n", "I I I Tajemnicy Fatimskiej towarzyszyły kary")], *self.TLO)
        self.assertEqual(page[1], "I I I Tajemnicy Fatimskiej towarzyszyły kary")

    def test_krotki_tekst_ma_grubosc_ksiazki(self):
        """Pismo bezszeryfowe jest grubsze. Nota i krótka strona nie są przez to pogrubione, jeśli taki druk ma cała książka."""
        page = druk(*[[("p", "Zbiorniki retencyjne budowano wtedy bardzo często, lecz bez planu")]] * 7)
        note = druk([("p", "Kowalczyk, Zarys hydrologii, Warszawa 1958, s. 41.")], size=26)
        loud = druk([("pb", "Uwaga."), ("p", " Nota ma pogrubiony początek, ale tylko początek")], size=26)
        book = []
        self.assertNotIn(BOLD, "".join(line[2] for line in kroj.style(*page, book)[0]))
        self.assertEqual(len(book), 1)
        self.assertNotIn(BOLD, kroj.style(*note, book)[0][0][2])
        self.assertTrue(kroj.style(*loud, book)[0][0][2].startswith(f"{BOLD}Uwaga.{BOLD_END} Nota"))
        self.assertEqual(len(book), 1)
        # Drobne pismo ma kreskę względnie grubszą, więc cała nota bywa o kilkanaście procent grubsza od strony.
        lines = kroj.measure(*note)
        own = sorted(word["weight"] / kroj._sizes(lines)[0] for word in lines[0]["words"] if word["letters"] >= 3)
        for ratio, bold in ((1.195, False), (1.35, True)):
            with self.subTest(ratio):
                self.assertEqual(BOLD in kroj.style(*note, [own[len(own) // 2] / ratio])[0][0][2], bold)

    def test_wielkosc_wiersza_z_cyframi(self):
        im, items, results = druk(*self.TLO, [("n", "Gliwice 2, tel. 0-32 2382511")])
        sizes = list(kroj.style(im, items, results)[1].values())
        self.assertLess(sizes[-1], 1.15 * sizes[0])

    def test_odsylacz_za_cudzyslowem_kursywy(self):
        """Mała cyfra stoi tu prawie cała nad małymi literami i styka się z niczym."""
        im, items, results = druk(*self.TLO, [("i", "zawarła mistyczne małżeństwo”")])
        box = results[0]["text_word_boxes"][-1][-1]
        canvas = Image.fromarray(im)
        ImageDraw.Draw(canvas).text((box[2] + 1, box[1] + 15), "9", (70, 70, 70),
                                    font=ImageFont.truetype(str(FAMILY["i"]), 18), anchor="ls")
        items[-1] = (*items[-1][:3], items[-1][3] + 14, items[-1][4])
        self.assertIn(SUP, kroj.style(np.asarray(canvas), items, results)[0][-1][2])

    def test_cudzyslow_to_nie_odsylacz(self):
        """Cudzysłów stoi wyżej niż małe litery, ale jest od cyfry wyraźnie niższy."""
        for gray, blur in ((70, .7), (120, 1.1)):
            row = [("n", "w imię „Miłości i pokoju”. Czy to jest ”?")]
            self.assertNotIn(SUP, czytaj(*self.TLO, row, gray=gray, blur=blur)[-1])

    def test_odstep_potwierdza_slownik(self):
        known = {"sekret", "matki", "bożej", "samej", "melanii", "dom"}
        for text, expected in [("SEKRE|TMATKI", "SEKRET MATKI"), ("samejM|elanii", "samej Melanii"), ("do|m", "dom"),
                               ("ZL|A SALETTE", "Z LA SALETTE"), ("abc|def", "abc def")]:
            valid = lambda word: word.lower() in known | {"la", "salette"}
            self.assertEqual(kroj.resolve_gaps(text.replace("|", kroj.GAP), valid), expected)
        self.assertEqual(kroj.resolve_gaps("SEKRET|MATKI".replace("|", kroj.GAP)), "SEKRET MATKI")

    def test_rozstrzelony_druk_nie_dzieli_wyrazu(self):
        im, items, results = druk(*self.TLO, [("n", "P a p i e ż")])
        boxes = results[0]["text_word_boxes"][-1]
        results[0]["text_word"][-1], results[0]["text_word_boxes"][-1] = ["Papież"], [[*boxes[0][:2], *boxes[-1][2:]]]
        items[-1] = (*items[-1][:2], "Papież", *items[-1][3:])
        self.assertEqual(kroj.style(im, items, results)[0][-1][2], "Papież")

    def test_wstawiony_cudzyslow_nie_przesuwa_kroju(self):
        row = [("n", "Pismo "), ("i", "Sekret z La Salette"), ("n", ", wydane")]
        self.assertEqual(czytaj(*self.TLO, row, zmien=lambda t: t.replace("Sekret", "„Sekret"))[-1],
                         f"Pismo {ITALIC}„Sekret z La Salette{ITALIC_END}, wydane")

    def test_zgubiony_ogonek(self):
        znane = set("""swoją swoja drogą droga łąka łaka wolą wola obawą obawa księgę księge stado jej idą sama samą
        gospodarzy jego rękę reke następstwa ciągu nią i z na""".split())
        bez = str.maketrans("ąęĄĘ", "aeAE")

        def wynik(text, valid=znane.__contains__, style="n"):
            im, items, results = druk(*self.TLO, [(style, text)], odczyt=lambda word: word.translate(bez))
            return kroj.bare(kroj.resolve_tails(kroj.style(im, items, results)[0][-1][2], valid))
        for style in "ni":
            for text in ("swoją drogą idą", "z obawą, wolą; nią.", "swoja droga, wola; obawa.", "stado jej gospodarzy",
                         "jego księgę i rękę", "sama na łąka"):
                with self.subTest(text, style=style):
                    self.assertEqual(wynik(text, style=style), text)
        # Bez słownika pomiar nie wystarcza, a wyrazu nieznanego w obu postaciach nie wolno zmienić.
        self.assertEqual(wynik("swoją drogą", None), "swoja droga")
        self.assertEqual(wynik("Kowalską idą"), "Kowalska idą")

    def test_ogonek_w_wyrazie_z_innym_brakiem(self):
        ogonek = kroj.TAIL
        for text, znane, wynik in [
            (f"obłakan{ogonek}a", {"obłąkana", "obłąkaną"}, "obłąkaną"),
            (f"nast{ogonek}epc{ogonek}a", {"następcą", "następca"}, "następcą"),
            (f"Swoj{ogonek}a", {"swoją", "swoja"}, "Swoją"),
            (f"SWOJ{ogonek}A", {"swoją", "swoja"}, "SWOJĄ"),
            # Jeden z dwóch śladów jest fałszywy.
            (f"st{ogonek}adem drog{ogonek}a", {"stadem", "droga", "drogą"}, "stadem drogą"),
            # Wyraz podzielony między wiersze sprawdza się w całości.
            (f"dro-\u00adg{ogonek}a", {"droga", "drogą"}, "dro-\u00adgą"),
            (f"{ITALIC}drog{ogonek}a,{ITALIC_END}", {"droga", "drogą"}, f"{ITALIC}drogą,{ITALIC_END}"),
        ]:
            with self.subTest(text):
                self.assertEqual(kroj.resolve_tails(text, lambda word: word.lower() in znane), wynik)

    def test_ogonek_w_opadajacym_wierszu(self):
        """Prawy koniec krzywo zeskanowanego wiersza leży niżej. Stopka litery to jeszcze nie ogonek."""
        znane = {"tajemnica", "tajemnicą", "fatimska", "fatimską"}
        for text in ("TAJEMNICA FATIMSKA", "TAJEMNICA FATIMSKĄ", "tajemnica fatimska", "tajemnicą fatimską"):
            im, items, results = druk(*self.TLO, [("b", text)], odczyt=lambda word: word.translate(str.maketrans("ąĄ", "aA")))
            top = int(items[-1][0]) - 6
            for x in range(100, im.shape[1]):
                im[top:, x] = np.roll(im[top:, x], round(.016 * (x - 200)), axis=0)
            with self.subTest(text):
                line = kroj.style(im, items, results)[0][-1][2]
                self.assertEqual(kroj.bare(kroj.resolve_tails(line, lambda word: word.lower() in znane)), text)

    def test_bez_polozenia_wyrazow(self):
        im, items, results = druk([("n", "Zwykły tekst")])
        for broken in ([{}], [dict(results[0], text_word=None)], []):
            self.assertEqual(kroj.style(im, items, broken), (items, {}))
        self.assertEqual(kroj.style(im, [(None, None, "tekst")], results), ([(None, None, "tekst")], {}))

    def test_wielkosc_pisma(self):
        small, small_items, small_result = druk([("n", "Zwykły tekst strony")], size=26)
        large, large_items, large_result = druk([("n", "Zwykły tekst strony")], size=39)
        sizes = [next(iter(kroj.style(*page)[1].values())) for page in (
            (small, small_items, small_result), (large, large_items, large_result))]
        self.assertAlmostEqual(sizes[1] / sizes[0], 1.5, delta=.15)
        self.assertEqual(list(kroj.style(small, small_items, small_result)[1]), [small_items[0][:2]])


if __name__ == "__main__":
    unittest.main()
