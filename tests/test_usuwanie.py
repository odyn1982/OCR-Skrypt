"""Usuwanie wskazanego tekstu, który powtarza się na stronach: pieczątki, adresu, żywej paginy."""
import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import ocr_silnik as engine
import ocr_text

ADRES = "http://przyklad.pl/DobreKsiazki"
SEP = '<hr class="footnote-sep"/>'


def usun(pages, *phrases):
    return ocr_text.remove_repeated(pages, phrases or [ADRES])[0]


class Adres(unittest.TestCase):
    """Adresu internetowego nie da się pomylić ze zdaniem, dlatego znika z każdego miejsca."""
    def test_miejsca_na_stronie(self):
        for before, after in [
            (f"{ADRES}\n\nTekst strony.", "Tekst strony."),
            (f"### {ADRES}\n\nTekst strony.", "Tekst strony."),
            (f"{ADRES} dalszy ciąg zdania.", "dalszy ciąg zdania."),
            (f"### {ADRES} TYTUŁ KSIĄŻKI\n\nTekst.", "### TYTUŁ KSIĄŻKI\n\nTekst."),
            (f"Tekst strony.\n\n{ADRES}", "Tekst strony."),
            (f"Tekst strony. {ADRES}", "Tekst strony."),
            (f"Początek zdania {ADRES} i koniec.", "Początek zdania i koniec."),
            (f"{ADRES}\n\nTekst.\n\n{ADRES}", "Tekst."),
            (f"Tekst1.\n\n{SEP}\n\n1 Treść noty. {ADRES}", f"Tekst1.\n\n{SEP}\n\n1 Treść noty."),
            (ADRES, ""),
        ]:
            with self.subTest(before):
                self.assertEqual(usun([before]), [after])

    def test_pomylki_ocr(self):
        for read in ("http://przyklad.pl/DobreKsiazki", "http:/lprzyklad.pl/DobreKsiazki", "HTTP://PRZYKLAD.PL/DOBREKSIAZKI",
                     "http://przykład.pl/DobreKsiążki", "http://przyklad.pl/Dobre Ksiazki", "http:// przyklad.p1/Dobreksiazkl",
                     "http://przyklad. pl/DobreKsiazki.", "htp://przyklad.pl/DobreKsiazki", "http://przykiad.pl/DobreKslazki"):
            with self.subTest(read):
                self.assertEqual(usun([f"{read}\n\na i o w tekście", f"Koniec i {read} i dalej"]),
                                 ["a i o w tekście", "Koniec i i dalej"])

    def test_inne_adresy_zostaja(self):
        for page in ("Źródło http://przyklad.pl/InneTeksty podaje datę.", "Zob. http://przyklad.pl oraz inne.",
                     "Dobre książki są przykładem.", "http://przyklad.pl/DobreKsiazki2015"):
            with self.subTest(page):
                self.assertEqual(usun([page]), [page])

    def test_wyraz_przeniesiony_nad_pieczatka(self):
        self.assertEqual(usun([f"Opis organiza-{ocr_text.BREAK}{ADRES}"]), ["Opis organiza-"])
        self.assertEqual(usun([f"Opis organiza-{ocr_text.BREAK}{ADRES} cji pracy."]),
                         [f"Opis organiza-{ocr_text.BREAK}cji pracy."])

    def test_akapit_rozciety_pieczatka(self):
        """Pieczątka w środku strony nie dzieli zdania. Nowy akapit pod nią pozostaje nowy."""
        self.assertEqual(usun([f"Kierownik zna\n\n{ADRES}\n\ncele zespołu.\n\nDalej."]),
                         ["Kierownik zna cele zespołu.\n\nDalej."])
        self.assertEqual(usun([f"Koniec zdania.\n\n{ADRES}\n\nNowy akapit."]), ["Koniec zdania.\n\nNowy akapit."])

    def test_strona_bez_adresu_bez_zmian(self):
        page = "Tekst  z odstępami.\n \n\n```\nkod\n\n\nkod\n```"
        self.assertEqual(usun([page]), [page])

    def test_rozciety_na_komorki_tabeli(self):
        """Na kolorowej okładce program widzi tabelę, a pieczątka przechodzi przez granicę komórek."""
        self.assertEqual(usun(["<table>\n  <tr>\n    <th>http://przyklad.p</th>\n    <th>/DobreKsiazki</th>\n  </tr>\n"
                               "  <tr>\n    <td>12</td>\n    <td>TYTUŁ</td>\n  </tr>\n</table>"]),
                         ["<table>\n  <tr>\n    <th></th>\n    <th></th>\n  </tr>\n"
                          "  <tr>\n    <td>12</td>\n    <td>TYTUŁ</td>\n  </tr>\n</table>"])

    def test_rozciety_miedzy_wierszami_komorek(self):
        """Obie części mogą stać na końcu lub początku komórek z tekstem i mieć więcej pomyłek na cięciu."""
        def wiersz(*cells):
            return "<table>\n  <tr>\n" + "".join(f"    <td>{c}</td>\n" for c in cells) + "  </tr>\n</table>"
        for left, right in (("http://przyklad.pl/Dob", "reKsiazki"), ("nttp:/pzyklad-pl/D", "oreKslqzki")):
            with self.subTest(left):
                self.assertEqual(usun([wiersz(f"nas dzieje<br/>{left}", f"póki czas.<br/>{right}")]),
                                 [wiersz("nas dzieje", "póki czas.")])
                self.assertEqual(usun([wiersz(f"{left}<br/>a", f"{right}<br/>b")]), [wiersz("a", "b")])
                self.assertEqual(usun([wiersz(f"a<br/>{left}<br/>b", right)]), [wiersz("a<br/>b", "")])
        self.assertEqual(usun([wiersz(ADRES, "zki")]), [wiersz("", "zki")])
        for cells in (("http://inny.pl/Strona", "Główna"), ("http://przyklad.pl/Dob", "póki czas"), ("Dobre", "Książki")):
            with self.subTest(cells):
                self.assertEqual(usun([wiersz(*cells)]), [wiersz(*cells)])

    def test_wiersze_pozostaja_osobne(self):
        self.assertEqual(usun([f"| a | b |\n{ADRES}\n| c | d |"]), ["| a | b |\n| c | d |"])
        self.assertEqual(usun([f"Pierwszy wiersz\n{ADRES}\ndrugi wiersz."]), ["Pierwszy wiersz\ndrugi wiersz."])

    def test_jedyna_tresc_przypisu(self):
        """Pieczątka pod przypisami nie zostawia po sobie pustej noty."""
        self.assertEqual(usun([f'Tekst1.\n\n{SEP}\n\n<p class="footnote"><sup>1</sup> Nota.</p>\n\n'
                               f'<p class="footnote">{ADRES}</p>']),
                         [f'Tekst1.\n\n{SEP}\n\n<p class="footnote"><sup>1</sup> Nota.</p>'])
        self.assertEqual(usun([f'Tekst.\n\n{SEP}\n\n<p class="footnote">{ADRES}</p>']), ["Tekst."])
        self.assertEqual(usun([f'![Rys.](img/a.png) {ADRES}\n\n<img src="b.png"/> {ADRES}']),
                         ['![Rys.](img/a.png)\n\n<img src="b.png"/>'])

    def test_html_po_wczesniejszym_skladzie(self):
        note = f'<div class="fn-entry"><aside id="fn-1">Treść noty. {ADRES}</aside> <a href="#x">&#8617;</a></div>'
        self.assertEqual(usun([note]), [note.replace(f" {ADRES}", "")])


class Zdanie(unittest.TestCase):
    """Zwykły tekst usuwamy tam, gdzie jest paginą. W zdaniu może być treścią książki."""
    def test_osobny_wiersz(self):
        pages = [f"### Zarządzanie w praktyce\n\nStrona {n} opisuje zarządzanie w praktyce firm." for n in "abc"]
        self.assertEqual(usun(pages, "Zarządzanie w praktyce"),
                         [f"Strona {n} opisuje zarządzanie w praktyce firm." for n in "abc"])

    def test_z_numerem_strony(self):
        self.assertEqual(usun(["12 Zarządzanie w praktyce\n\nTekst.", "### Zarządzanie w praktyce — 13\n\nTekst."],
                              "Zarządzanie w praktyce"), ["Tekst.", "Tekst."])

    def test_sklejony_z_trescia(self):
        """Na co najmniej trzech stronach to samo na początku oznacza paginę, raz to początek zdania."""
        pages = [f"Zarządzanie w praktyce dalszy ciąg {n}." for n in "abc"]
        self.assertEqual(usun(pages, "Zarządzanie w praktyce"), [f"dalszy ciąg {n}." for n in "abc"])
        self.assertEqual(usun(pages[:1] + ["Inny tekst."] * 3, "Zarządzanie w praktyce")[0], pages[0])
        ends = [f"Tekst {n}. Zarządzanie w praktyce" for n in "abc"]
        self.assertEqual(usun(ends, "Zarządzanie w praktyce"), [f"Tekst {n}." for n in "abc"])

    def test_podobne_naglowki_zostaja(self):
        for phrase, other in [("Rozdział 1", "Rozdział 2"), ("Rozdział 10", "Rozdział 11"), ("Rozdział I", "Rozdział II"),
                              ("Tom I", "Tom V"), ("Teoria organizacji", "Teoria motywacji")]:
            with self.subTest(other):
                pages = [f"### {other}\n\nTekst."] * 4
                self.assertEqual(usun(pages, phrase), pages)

    def test_pomylki_ocr(self):
        for read in ("Zarzadzanie w praktyce", "ZARZĄDZANIE W PRAKTYCE", "Zarządzanle w praktyce", "Zarządzanie wpraktyce"):
            with self.subTest(read):
                self.assertEqual(usun([f"{read}\n\nTekst."], "Zarządzanie w praktyce"), ["Tekst."])


class Przebieg(unittest.TestCase):
    def test_kilka_tekstow_i_liczniki(self):
        pages = [f"{ADRES}\n\n### Autor Książki\n\nTekst. {ADRES}", "Bez pieczątki.", f"{ADRES} dalej."]
        result, found = ocr_text.remove_repeated(pages, [ADRES, "Autor Książki", "Nieobecny"])
        self.assertEqual(result, ["Tekst.", "Bez pieczątki.", "dalej."])
        self.assertEqual(found, [[2, 0, 1], [1, 0, 0], [0, 0, 0]])

    def test_tekst_bez_liter(self):
        for phrase in ("", "  ", "***", "–"):
            with self.subTest(phrase), self.assertRaises(ValueError):
                ocr_text.remove_repeated(["Tekst."], [phrase])

    def wydaj(self, pages, **options):
        """Cała książka z gotowymi surowymi stronami, bez modelu."""
        with tempfile.TemporaryDirectory() as temp:
            from PIL import Image
            root, out = Path(temp), io.StringIO()
            first, *rest = [Image.new("RGB", (200, 300), "white") for _ in pages]
            first.save(root / "k.pdf", "PDF", save_all=True, append_images=rest)
            with patch.object(engine, "load_ppocr_pipeline", return_value=None) as load, \
                    patch.object(engine, "pp_page", side_effect=pages), contextlib.redirect_stdout(out):
                engine.run_ocr_job(root / "k.pdf", root / "k.md", "cpu", 1, use_dict=False)
                self.assertIn(ADRES, (root / "k.md").read_text(encoding="utf-8"))
                load.reset_mock()
                engine.run_ocr_job(root / "k.pdf", root / "k.md", "cpu", 1, use_dict=False, remove=[ADRES], **options)
                load.assert_not_called()
            text = (root / "k.md").read_text(encoding="utf-8").strip()
            for name in ("k.html", "k.md"):
                self.assertNotIn("przyklad.pl", (root / name).read_text(encoding="utf-8"))
            return text, out.getvalue()

    def test_ksiazka_bez_ponownego_ocr(self):
        """Zmiana usuwanego tekstu korzysta z odczytanych stron, a zdanie łączy się ponad pieczątką."""
        text, log = self.wydaj([f"{ADRES}\n\nKierownik zna", f"{ADRES} cele zespołu.", "Ostatnia strona."])
        self.assertEqual(text, "Kierownik zna cele zespołu.\n\nOstatnia strona.")
        self.assertIn(f"[USUNIĘTO] „{ADRES}” na 2 z 3 stron. Nie znaleziono na stronach: 3", log)

    def test_dziala_bez_regul(self):
        text, _ = self.wydaj([f"{ADRES}\n\nTekst.", f"{ADRES}\n\nDalej."], use_heuristics=False)
        self.assertEqual(text, "Tekst.\n\nDalej.")

    def test_korekta_gotowego_pliku(self):
        with tempfile.TemporaryDirectory() as temp, contextlib.redirect_stdout(io.StringIO()) as out:
            source = Path(temp) / "k.md"
            source.write_text(f"{ADRES}\n\nKierownik zna\n\n{ADRES}\n\ncele zespołu.\n", encoding="utf-8")
            target = engine.run_fix_existing_file(source, use_dict=False, remove=[ADRES, "Brak takiego"])
            self.assertEqual(target.read_text(encoding="utf-8").strip(), "Kierownik zna cele zespołu.")
        self.assertIn(f"[USUNIĘTO] „{ADRES}”, liczba miejsc: 2", out.getvalue())
        self.assertIn("[UWAGA] Nie znaleziono tekstu „Brak takiego”", out.getvalue())

    def test_bledny_tekst_przerywa_przed_odczytem(self):
        with self.assertRaises(ValueError), patch.object(engine, "load_ppocr_pipeline", side_effect=AssertionError):
            engine.run_ocr_job(Path("brak.pdf"), Path("brak.md"), "cpu", remove=["***"])

    def test_wiersz_polecen(self):
        with patch.object(engine, "run_ocr_job") as job, \
                patch("sys.argv", ["x", "--run", "k.pdf", f"--remove-text={ADRES}", "--remove-text=- Autor -"]):
            engine.main()
        self.assertEqual(job.call_args.kwargs["remove"], [ADRES, "- Autor -"])


if __name__ == "__main__":
    unittest.main()
