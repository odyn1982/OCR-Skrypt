"""Dywizy na granicy wierszy i w komórkach tabel generowanych przez OCR."""
from pathlib import Path
import tempfile
import unittest
import zipfile

import ocr_silnik as engine
import ocr_slownik
import ocr_uklad


class Dywizy(unittest.TestCase):
    def setUp(self):
        words = {"konsultowane", "przełożony", "podwładny", "biało", "czerwony",
                 "biały", "czarny", "wymiana", "władza", "słaba", "ny"}
        self.c = ocr_slownik.PolishOCRCorrector(words.__contains__)

    def test_fragment_i_prawdziwy_lacznik(self):
        raw = engine.assemble_page_markdown(
            [(40, 10, "stosunki przelożo-"), (82, 10, "ny-podwladny,")], 900)
        self.assertEqual(self.c.correct_markdown(raw), ("stosunki przełożony-podwładny,", 1))
        self.assertEqual(self.c.correct_markdown("przelożony-podwladny"),
                         ("przełożony-podwładny", 1))
        self.assertEqual(self.c.correct_markdown("przełożony-podwładny"),
                         ("przełożony-podwładny", 0))

    def test_wciecie_tabeli_i_ochrona_kodu(self):
        table = ('<table>\n  <tr>\n    <th title="konsulto-wane">konsulto-wane</th>\n'
                 '    <td>slaba<br/>przelożony-podwladny</td>\n  </tr>\n</table>')
        expected = (table.replace('>konsulto-wane<', '>konsultowane<')
                    .replace('slaba', 'słaba').replace('przelożony-podwladny', 'przełożony-podwładny'))
        code = ('\n\n    <td>konsulto-wane</td>\n~~~html\n' + table + '\n~~~\n'
                '<pre>konsulto-wane</pre> [link](https://test.pl/konsulto-wane)')
        self.assertEqual(self.c.correct_markdown(table + code), (expected + code, 3))
        self.assertEqual(engine.heuristic_cleanup_markdown(table, self.c.is_valid_any_case)[0],
                         table.replace('>konsulto-wane<', '>konsultowane<'))

    def test_dywiz_w_drugim_czlonie_i_w_tabeli_md(self):
        self.assertEqual(self.c.correct_markdown("przełożony-podwład-ny")[0],
                         "przełożony-podwładny")
        raw = ocr_uklad.format_cell_lines([(10, 0, "decyzje konsulto-"), (40, 0, "wane")])
        self.assertEqual(self.c.correct_markdown("| " + raw[0] + " |")[0],
                         "| decyzje konsultowane |")

    def test_bezpieczne_pominiecie(self):
        protected = "biało-czerwony Hydro-Québec Boole'a abc-podwladny https://test.pl/konsulto-wane"
        self.assertEqual(self.c.correct_markdown(protected), (protected, 0))
        words = {"prawo", "ręczny", "praworęczny", "obcy-wyraz", "obcywyraz"}
        c = ocr_slownik.PolishOCRCorrector(words.__contains__)
        self.assertEqual(c.correct_markdown("prawo-ręczny obcy-wyraz"),
                         ("prawo-ręczny obcy-wyraz", 0))

    def test_niejednoznaczne_sklejenie_i_prefiks(self):
        words = {"email", "ebook", "abc", "def", "abcxy", "xydef"}
        c = ocr_slownik.PolishOCRCorrector(words.__contains__)
        raw = "e-mail e-book abc-xy-def"
        self.assertEqual(c.correct_markdown(raw), (raw, 0))
        self.assertEqual(engine.heuristic_cleanup_markdown(raw, c.is_valid_any_case), (raw, 0))

    def test_granica_stron_i_eksport_z_prawdziwym_slownikiem(self):
        corrector = engine.load_polish_corrector(Path(engine.__file__).parent)
        pages = ["stosunki przelożo-", "ny-podwladny.\n\n<table>\n  <tr>\n"
                 "    <td>przelożony-podwladny</td>\n    <td>konsulto-wane</td>\n  </tr>\n</table>"]
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "tekst.md"
            engine.finalize(pages, target, corrector, True, "bottom", "Test", "", target.parent)
            with zipfile.ZipFile(target.with_suffix(".epub")) as z:
                body = "".join(z.read(n).decode() for n in z.namelist() if n.endswith(".xhtml"))
            for text in (target.read_text(encoding="utf-8"),
                         target.with_suffix(".html").read_text(encoding="utf-8"), body):
                self.assertEqual(text.count("przełożony-podwładny"), 2, text[:400])
                self.assertIn("konsultowane", text)
                self.assertNotIn("konsulto-wane", text)
