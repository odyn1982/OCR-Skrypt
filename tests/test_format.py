"""Pogrubienie i kursywa od surowej strony, przez korektę i łączenie akapitów, po Markdown, HTML i EPUB."""
import contextlib
import io
from pathlib import Path
import tempfile
import unittest
import zipfile

import ocr_kroj as kroj
import ocr_reguly
import ocr_silnik
import ocr_text


def znaki(text):
    """Czytelny zapis znaków kroju: [b …], [i …], [s …]."""
    for sign, (start, end) in zip("bis", kroj.PAIRS):
        text = text.replace(f"<{sign}>", start).replace(f"</{sign}>", end)
    return text


class Znaki(unittest.TestCase):
    def test_wyraz_podzielony_miedzy_wierszami(self):
        for left, right, expected in [
            ("<i>nowy wzor-</i>", "<i>cowego domu</i>", "*nowy wzorcowego domu*"),
            ("nowy wzor-", "<i>cowego domu</i>", "nowy wzorcowego *domu*"),
            ("<i>nowy wzor-</i>", "cowego domu", "*nowy wzorcowego* domu"),
            ("<i>jeden</i>", "<i>dwa</i>", "*jeden dwa*"),
        ]:
            with self.subTest(left=left, right=right):
                text = ocr_text.resolve_breaks(ocr_text.join_word(znaki(left), znaki(right)))
                self.assertEqual(kroj.publish(text), expected)

    def test_korekta_nie_widzi_znakow_i_ich_nie_gubi(self):
        for source, edit, expected in [
            ("To <i>starydom</i>, prawda.", lambda t: t.replace("starydom", "stary dom"), "To *stary dom*, prawda."),
            ("To <i>staryy</i> dom.", lambda t: t.replace("staryy", "stary"), "To *stary* dom."),
            ("To <b>jest  dom</b> .", lambda t: t.replace("  ", " ").replace(" .", "."), "To **jest dom**."),
            ("<b>Ala</b> ma", lambda t: t.replace("Ala ma", "Ola ma"), "**Ola** ma"),
            ("<i>wszystko</i>", lambda t: "", ""),
        ]:
            with self.subTest(source):
                seen = []
                def spy(text, edit=edit):
                    seen.append(text)
                    return edit(text)
                self.assertEqual(kroj.publish(ocr_text.transform(znaki(source), spy)), expected)
                self.assertFalse(any(kroj.MARKS.search(text) for text in seen))

    def test_reguly_cudzyslowow_dzialaja_przez_granice_kroju(self):
        text, _ = ocr_reguly.heuristic_cleanup_markdown(znaki('Pismo "<i>Sekret z La Salette</i>", wydane'))
        self.assertEqual(kroj.publish(text), "Pismo „*Sekret z La Salette*”, wydane")

    def test_lacznik_i_paragraf_na_granicy_stron(self):
        first, rest = ocr_text.continue_paragraph(znaki("<i>Bóg nie-</i>"), znaki("<i>zmierzony jest</i> wielki.\n\nDalej."))
        self.assertEqual((kroj.publish(first), rest), ("*Bóg niezmierzony jest* wielki.", "Dalej."))
        self.assertIsNone(ocr_text.continue_paragraph(znaki("<i>Zdanie.</i>"), znaki("<i>małe</i>")))


class Publikacja(unittest.TestCase):
    def test_markdown_i_html(self):
        for source, expected in [
            ("<b>Przed objawieniem:</b> dzięki", "**Przed objawieniem:** dzięki"),
            ("Tak <i>rzekł </i>on", "Tak *rzekł* on"),
            ("<i>jeden</i> <i>dwa</i>", "*jeden dwa*"),
            ("<b>gruby <i>oba</b> pochyły</i>", "**gruby** ***oba*** *pochyły*"),
            ("<i>bez końca", "*bez końca*"),
            ("bez początku</i> dalej", "bez początku dalej"),
            ("<i></i>pusto", "pusto"),
            ("<i>– kwestia</i>", "– *kwestia*"),
            ("<b>1. Punkt</b>", "1. **Punkt**"),
            # Nawias bez pary w wyróżnieniu należy do zdania.
            ("dniem” <i>(Dzienniczek</i> 83).", "dniem” (*Dzienniczek* 83)."),
            ("(jeśli <i>nie zawrócimy z drogi grzechu!)</i>, mógłby", "(jeśli *nie zawrócimy z drogi grzechu!*), mógłby"),
            ("(La Salette II: <i>Sekret).</i>", "(La Salette II: *Sekret*)."),
            ("<i>(cały (ten) nawias).</i> dalej", "*(cały (ten) nawias).* dalej"),
            ("<i>jeden (dwa) trzy)</i> dalej", "*jeden (dwa) trzy*) dalej"),
            ("<b>a) Punkt</b>", "**a) Punkt**"),
            ("#### <b>Orędzie <i>publiczne</i></b>", "#### Orędzie *publiczne*"),
            ("a<i>b</i>c", "a<em>b</em>c"),
            ('<p class="footnote"><sup>2</sup> <i>Op. cit.</i>, s. 5</p>', '<p class="footnote"><sup>2</sup> <em>Op. cit.</em>, s. 5</p>'),
            ('<p class="center"><b>A</b><br/><b>B</b></p>', '<p class="center"><strong>A<br/>B</strong></p>'),
            ("bez znaków *i tak*", "bez znaków *i tak*"),
        ]:
            with self.subTest(source):
                self.assertEqual(kroj.publish(znaki(source)), expected)

    def test_dialog_z_pauza(self):
        """Pauza zajmuje całą szerokość znaku wyliczenia. Kwestia dialogu to akapit z odstępem po pauzie."""
        self.assertEqual(ocr_silnik.md_to_html_body("— Kto tam? — zapytała.\n\n– punkt"),
                         '<p><span class="speech-mark">— </span>Kto tam? — zapytała.</p>\n'
                         '<p class="dash-item"><span class="dash-mark">–</span>punkt</p>')

    def test_kolejne_akapity_sa_niezalezne(self):
        self.assertEqual(kroj.publish(znaki("<i>jeden\n\ndwa</i>")), "*jeden*\n\ndwa")

    def test_ponowne_wczytanie_markdown(self):
        for text in ("**Przed:** oraz *kursywa* i ***oba***.", "*– cytat*, dalej", "2 * 3 * 4 = 24", "* punkt\n* drugi",
                     '<p class="center"><em>A</em> i <strong>B</strong></p>', "```\n*kod*\n```"):
            with self.subTest(text):
                self.assertEqual(kroj.publish(kroj.restore(text)), text)
        self.assertIn(kroj.ITALIC, kroj.restore("*kursywa*"))

    def test_wyrazy_znane_z_ksiazki(self):
        """Nazwy „Akita” nie ma w słowniku, ale książka wymienia ją na innych stronach."""
        class Slownik:
            stats = {}
            is_valid_any_case = staticmethod(lambda word: word.lower() in {"matka", "w", "jest"})
            prepare_corpus = staticmethod(lambda pages: None)
            correct_markdown = staticmethod(lambda page: (page, 0))
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            target = Path(tmp) / "k.md"
            ocr_silnik.finalize([f"MATKA{kroj.WEAK}AKITA", "Klasztor Akita jest znany.", "W Akita."],
                                target, Slownik, False, "bottom", "T", "", Path(tmp))
            self.assertIn("MATKA AKITA", target.read_text(encoding="utf-8"))

    def test_cala_ksiazka(self):
        pages = [znaki('#### <b>Orędzie publiczne.</b>\n\nPismo "<i>Sekret z La Sa-') + ocr_text.BREAK
                 + znaki('lette</i>" znał <b>każdy</b><s>1</s> i dlatego</b>\n\n<hr class="footnote-sep"/>\n\n'
                         '<p class="footnote"><sup>1</sup> <i>Tamże</i>, s. 5.</p>'),
                 znaki('<i>wszyscy</i> czytali.\n\n<p class="center"><i>Koniec</i></p>')]
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            target = Path(tmp) / "k.md"
            ocr_silnik.finalize(pages, target, None, True, "bottom", "Tytuł", "", Path(tmp))
            text, page = target.read_text(encoding="utf-8"), target.with_suffix(".html").read_text(encoding="utf-8")
            with zipfile.ZipFile(target.with_suffix(".epub")) as archive:
                book = "".join(archive.read(n).decode() for n in archive.namelist() if "sec_" in n)
                css = archive.read("OEBPS/style.css").decode()
        self.assertIn("#### Orędzie publiczne.\n", text)
        self.assertIn("Pismo „*Sekret z La Salette*” znał **każdy**<a", text)
        self.assertIn("i dlatego *wszyscy* czytali.", text)
        self.assertIn("<em>Tamże</em>, s. 5.", text)
        for output in (page, book):
            self.assertIn("<em>Sekret z&#160;La Salette</em>", output)
            self.assertIn("<h4>Orędzie publiczne.</h4>", output)
            self.assertIn('<p class="center"><em>Koniec</em></p>', output)
        for style in (page, css):
            for rule in ("p.center { text-align: center;", "p.right { text-align: right;", "h1, h2, h3, h4 { text-align: center;",
                         "li p { text-indent: 0;"):
                self.assertIn(rule, style)
        for output in (text, page, book):
            self.assertNotRegex(output, kroj.MARKS)


if __name__ == "__main__":
    unittest.main()
