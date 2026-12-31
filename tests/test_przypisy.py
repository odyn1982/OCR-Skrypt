"""Przypisy na skanie książki: kreska, odsyłacze w indeksie górnym, powiązania."""
import re
import unittest
import unittest.mock

import cv2
import numpy as np

import ocr_noty
import ocr_obraz
import ocr_silnik as engine
import ocr_text
from ocr_kroj import GAP, SUP, SUP_END


def skan(rule_y=.8, ink=60, shadow=True, broken=False, tilt=0, wide=False):
    """Strona z wierszami tekstu, cieniem grzbietu z lewej i kreską nad przypisem."""
    im = np.full((1672, 1136, 3), 254, np.uint8)
    y = int(rule_y * 1672)
    for row in [*range(180, y - 50, 37), y + 45, y + 80]:
        for x in range(145, 960, 17):
            cv2.rectangle(im, (x, row), (x + 9, row + 15), (90, 90, 90), 2)
    cv2.line(im, (145, y), (958 if wide else 577, y + tilt), (ink,) * 3, 3)
    if broken:
        for x in range(180, 577, 41):
            im[y - 3:y + 5, x:x + 3] = 254
    if shadow:
        im[:, 8:20] = (205, 190, 200)
        im[:, 20:24] = (150, 140, 150)
    return im


class Kreska(unittest.TestCase):
    def test_kreska_na_skanie(self):
        for name, options in dict(cień={}, wysoko=dict(rule_y=.58), nisko=dict(rule_y=.89), blada=dict(ink=205),
                                  przerywana=dict(broken=True), pochyła=dict(tilt=3), bez_cienia=dict(shadow=False)).items():
            with self.subTest(name):
                rules = ocr_obraz.detect_footnote_rules(skan(**options))
                self.assertEqual(len(rules), 1)
                self.assertAlmostEqual(rules[0][0], options.get("rule_y", .8) * 1672, delta=5)

    def test_kreska_przez_cala_szerokosc(self):
        """Tak oddziela się dalszy ciąg noty z poprzedniej strony."""
        self.assertEqual([round(rule[0], -1) for rule in ocr_obraz.detect_footnote_rules(skan(wide=True))], [1340])

    def test_podkreslony_naglowek_to_nie_kreska(self):
        im = skan()
        im[1300:1360] = 254
        cv2.line(im, (350, 700), (700, 700), (60, 60, 60), 3)
        self.assertEqual(ocr_obraz.detect_footnote_rules(im), [])


class Strona(unittest.TestCase):
    """Podział strony kreską z atrapą modelu: najpierw dolna strefa, potem reszta strony."""
    def czytaj(self, first_note, **options):
        im, calls = skan(**options), []

        def predict(image):
            calls.append(image)
            def row(y, text):
                return dict(rec_texts=[text], rec_polys=[[[145, y], [960, y], [960, y + 20], [145, y + 20]]])
            if len(image) < 1200 or image.shape[1] > 1300:
                return [row(60, first_note)]
            dark = [y for y in range(100, 1600) if (image[y, 145:960, 0] < 120).sum() > 200]
            return [row(180, "Tekst strony.")] + ([row(dark[-1], "pod kreską")] if dark[-1] > 1100 else [])
        with unittest.mock.patch.object(engine, "render_page", side_effect=lambda doc, page, scale: cv2.resize(
                im, None, fx=scale / 3, fy=scale / 3)):
            return engine.pp_page(None, 1, im, predict)

    def test_kreska_przez_cala_szerokosc_wymaga_dalszego_ciagu(self):
        self.assertIn('<p class="footnote">szech, nie licząc', self.czytaj("szech, nie licząc podróży.", wide=True))
        for number in ("3", "³"):
            self.assertIn("<sup>3</sup> Nota", self.czytaj(f"{number} Nota pod kreską.", wide=True))
        self.assertNotIn("footnote", self.czytaj("Stopka książki", wide=True))

    def test_brak_drugiego_wiersza_noty(self):
        with unittest.mock.patch.object(engine, "read_missed", side_effect=[([], [(20, 100, 800, 120)]), ([], [])]):
            result = self.czytaj("3 Nota pod kreską.")
        self.assertEqual(result.count(engine.ocr_text.review_note(1)), 1)
        self.assertIn("<sup>3</sup> Nota", result)

    def test_nota_porownana_z_drukiem_strony(self):
        """Najpierw mierzy się tekst strony, a potem noty tą samą miarą."""
        with unittest.mock.patch.object(engine.ocr_kroj, "style", side_effect=lambda im, items, results, book: (items, {})) as style:
            self.czytaj("3 Nota pod kreską.")
        body, note = style.call_args_list
        self.assertEqual([body.args[1][0][2], note.args[1][0][2]], ["Tekst strony.", "3 Nota pod kreską."])
        self.assertIs(body.args[3], note.args[3])

    def test_kreska_wysoko_wymaga_numeru(self):
        self.assertIn('<sup>13</sup> Nota', self.czytaj("13 Nota pod kreską.", rule_y=.58))
        self.assertNotIn("footnote", self.czytaj("Zwykły tekst pod ozdobną kreską.", rule_y=.58))
        self.assertIn("footnote", self.czytaj("ciąg dalszy noty z poprzedniej strony.", rule_y=.86))


def strona(body, *notes):
    """Surowa strona. W treści {x} to znak w indeksie górnym, a nota „x|treść” zaczyna się takim znakiem."""
    body = re.sub(r"\{(.*?)\}", SUP + r"\1" + SUP_END, body)
    if not notes:
        return body
    lines = ['<p class="footnote">' + (f"<sup>{n.split('|')[0]}</sup> " if "|" in n else "") + n.split("|")[-1] + "</p>"
             for n in notes]
    return "\n\n".join([body, '<hr class="footnote-sep"/>', *lines])


class Numeracja(unittest.TestCase):
    def sprawdz(self, pages, bodies, numbers=None):
        done = ocr_noty.settle_notes(pages)
        self.assertEqual([page.split("\n\n<hr")[0] for page in done], bodies)
        if numbers is not None:
            self.assertEqual([n for page in done for n, _ in ocr_text.parse_notes(page.partition("footnote-sep")[2][3:])], numbers)
        return done

    def test_odczytany_odsylacz(self):
        self.sprawdz([strona("Zola{2}, biskup.", "2|Salvatore Zola.")], ["Zola<sup>2</sup>, biskup."], ["2"])
        # Bez noty na stronie znak i tak jest indeksem górnym, np. m².
        self.sprawdz([strona("Pole ma 5 m{2}.")], ["Pole ma 5 m<sup>2</sup>."])

    def test_jednostka_i_odsylacz_do_drugiej_noty(self):
        done = self.sprawdz([strona("Pole ma 5 m{2}. Zobacz opis2.", "2|Nota.")],
                            ["Pole ma 5 m<sup>2</sup>. Zobacz opis2."], ["2"])
        linked, count = ocr_text.link_notes(done)
        self.assertEqual(count, 1)
        self.assertIn('5 m<sup>2</sup>. Zobacz opis<a class="fn-ref"', linked[0])

    def test_nieodczytany_znak_wynika_z_noty(self):
        self.sprawdz([strona('objawienia{"}. Dalej{}!', "1|Biskup.")], ["objawienia<sup>1</sup>. Dalej!"], ["1"])
        self.sprawdz([strona("Cusmano{} i di Francia{5}.", "4|Raz.", "5|Dwa.")],
                     ["Cusmano<sup>4</sup> i di Francia<sup>5</sup>."], ["4", "5"])

    def test_zwykly_cudzyslow_zostaje(self):
        self.sprawdz([strona('Tak{"} i nie{2}.', "2|Nota.")], ['Tak" i nie<sup>2</sup>.'])
        self.sprawdz([strona('pokoju{"}. Trzeba')], ['pokoju". Trzeba'])

    def test_numer_noty_z_ciagu(self):
        pages = [strona("a{13} b{14}", "13|Raz.", "14|Dwa."), strona('Bóg oświecił!...”, 15', "5|Tamże, s. 154."),
                 strona("c{16}", "16|Trzy."), strona("Fatimy{17}.", "Op. cit., t. III."), strona("d{18}", "18|Pięć."),
                 strona("e{19}", "19|Sześć."), strona('f{"}', '"|L’apparition.'), strona("g{21}", "21|Osiem.")]
        done = self.sprawdz(pages, ["a<sup>13</sup> b<sup>14</sup>", 'Bóg oświecił!...”, 15', "c<sup>16</sup>",
                                    "Fatimy<sup>17</sup>.", "d<sup>18</sup>", "e<sup>19</sup>", "f<sup>20</sup>",
                                    "g<sup>21</sup>"], [str(n) for n in range(13, 22)])
        linked, count = ocr_text.link_notes(done)
        self.assertEqual(count, 9)
        self.assertIn('oświecił!...”<a class="fn-ref"', linked[1])

    def test_ciag_dalszy_noty_nie_dostaje_numeru(self):
        """Dalszy ciąg wraca do noty, która zaczęła się na poprzedniej stronie."""
        done = self.sprawdz([strona("a{6}", "6|Początek noty, któ-"), strona("b bez odsyłacza", "ra ciągnie się dalej."),
                             strona("c{7}", "7|Nowa.")], ["a<sup>6</sup>", "b bez odsyłacza", "c<sup>7</sup>"], ["6", "7"])
        self.assertIn(f"Początek noty, któ-{ocr_text.BREAK}ra ciągnie się dalej.</p>", done[0])
        self.assertNotIn("footnote", done[1])
        done = self.sprawdz([strona("a{6}", "6|Początek"), strona("b{7}", "dalszy ciąg.", "7|Nowa.")],
                            ["a<sup>6</sup>", "b<sup>7</sup>"], ["6", "7"])
        self.assertIn("Początek dalszy ciąg.</p>", done[0])
        # Nota bez numeru po skończonym zdaniu zostaje na swojej stronie.
        self.sprawdz([strona("a{6}", "6|Koniec."), strona("b", "Osobna uwaga."), strona("c{7}", "7|Nowa.")],
                     ["a<sup>6</sup>", "b", "c<sup>7</sup>"], ["6", "", "7"])

    def test_odsylacz_oddzielony_od_cudzyslowu(self):
        """„...” ¹⁵.”: model zrobił z cudzysłowu cudzysłów i przecinek, a numer postawił osobno."""
        self.sprawdz([strona("a{14}", "14|A."), strona('oświecił!...", {15}. Dalej', "15|B.")],
                     ["a<sup>14</sup>", 'oświecił!..."<sup>15</sup>. Dalej'], ["14", "15"])
        self.sprawdz([strona("wiersz {3} dalej", "3|A.")], ["wiersz<sup>3</sup> dalej"], ["3"])

    def test_numeracja_od_nowa_na_stronie(self):
        self.sprawdz([strona("a{1} b{2}", "1|A.", "2|B."), strona("c{1}", "1|C."), strona("d{1} e{2}", "1|D.", "2|E.")],
                     ["a<sup>1</sup> b<sup>2</sup>", "c<sup>1</sup>", "d<sup>1</sup> e<sup>2</sup>"], ["1", "2", "1", "1", "2"])

    def test_skok_numeracji_to_nie_pomylka(self):
        self.sprawdz([strona("a{3}", "3|A."), strona("b{7}", "7|B."), strona("c{8}", "8|C.")],
                     ["a<sup>3</sup>", "b<sup>7</sup>", "c<sup>8</sup>"], ["3", "7", "8"])

    def test_noty_bez_znaku_miedzy_znanymi(self):
        """Model zgubił numery. Tyle not bez numeru, ilu brakuje w ciągu, to noty, a nie ciąg dalszy."""
        pages = [strona("a{8}", "8|A."), strona('koniec "9.', "Gouin, s. 15."), strona("b{10} c{11}", "10|B.", "1|Gouin, s. 169."),
                 strona("d{12}", "12|C."), strona("e{13}", "13|D."), strona("f. 14 g", "Tamże, s. 218."),
                 strona("jak waszemu{}, i Bóg!...”, 15", "5|Tamże, s. 154."), strona("h{16}", "16|E.")]
        done = self.sprawdz(pages, ["a<sup>8</sup>", 'koniec "9.', "b<sup>10</sup> c<sup>11</sup>", "d<sup>12</sup>",
                                    "e<sup>13</sup>", "f. 14 g", "jak waszemu, i Bóg!...”, 15", "h<sup>16</sup>"],
                            [str(n) for n in range(8, 17)])
        # Zwykłej liczby po odstępie („14 g”) nie wolno zamienić na odsyłacz.
        self.assertEqual(ocr_text.link_notes(done)[1], 8)

    def test_kilka_not_bez_znaku(self):
        self.sprawdz([strona("a{19}", "19|A."), strona("Włochy20;", '" L’apparition.'), strona("c", "Tekst ujęty w nawiasy."),
                      strona("d{22}", "22|D.")], ["a<sup>19</sup>", "Włochy20;", "c", "d<sup>22</sup>"],
                     ["19", "20", "21", "22"])
        self.assertIn("<sup>20</sup> L’apparition", ocr_noty.settle_notes(
            [strona("a{19}", "19|A."), strona("b{20}", '" L’apparition.')])[1])

    def test_urwany_odsylacz(self):
        self.sprawdz([strona("a{22}", "22|A."), strona("z La Salette)2. Dalej", "Chiesa Viva."), strona("b{24}", "24|B.")],
                     ["a<sup>22</sup>", "z La Salette)<sup>23</sup>. Dalej", "b<sup>24</sup>"], ["22", "23", "24"])

    def test_cyfra_przy_nawiasie_wazniejsza_od_cudzyslowu(self):
        self.sprawdz([strona("a{22}", "22|A."), strona('pełny „Sekret{"} z La Salette)2. Dalej', "Chiesa Viva."), strona("b{24}", "24|B.")],
                     ["a<sup>22</sup>", 'pełny „Sekret" z La Salette)<sup>23</sup>. Dalej', "b<sup>24</sup>"], ["22", "23", "24"])

    def test_polowa_odsylacza_w_tekscie(self):
        self.sprawdz([strona("a{20}", "20|A."), strona("i sprawiedliwych2{}} (to znaczy", "21|B.")],
                     ["a<sup>20</sup>", "i sprawiedliwych<sup>21</sup> (to znaczy"], ["20", "21"])

    def test_rok_nie_zastepuje_odsylacza(self):
        """„1851” kończy się jedynką, ale to nie odsyłacz do noty 1."""
        self.sprawdz([strona("roku 1851 r, objawienia{}. Ksiądz mówi", "1|A.")],
                     ["roku 1851 r, objawienia<sup>1</sup>. Ksiądz mówi"], ["1"])

    def test_numer_przyklejony_do_noty(self):
        items = [(100.0, 145.0, "Tekst.", 900.0, 133.0), (900.0, 145.0, f"1{GAP}Biskup de Brouillard", 900.0, 933.0),
                 (940.0, 145.0, "2Drugi biskup z Grenoble", 900.0, 973.0)]
        page = engine.assemble_page_markdown(items, 1672, [(850.0, '<hr class="footnote-sep"/>')])
        self.assertIn("<sup>1</sup> Biskup de Brouillard</p>", page)
        self.assertIn("<sup>2</sup> Drugi biskup z Grenoble</p>", page)

    def test_zla_cyfra_w_odsylaczu(self):
        self.sprawdz([strona("a{23}", "23|A."), strona("Melanię{74}.", "24|Gouin."), strona("b{25}", "25|C.")],
                     ["a<sup>23</sup>", "Melanię<sup>24</sup>.", "b<sup>25</sup>"], ["23", "24", "25"])


if __name__ == "__main__":
    unittest.main()
