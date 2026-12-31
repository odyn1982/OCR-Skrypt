"""Skład tekstu od wierszy OCR do gotowego Markdownu z dołączonym słownikiem."""
import contextlib
import io
from pathlib import Path
import re
import tempfile
import unittest

import ocr_kroj
import ocr_reguly
import ocr_silnik as engine
import ocr_uklad
import ocr_text

SEP = '<hr class="footnote-sep"/>'


def setUpModule():
    global corrector
    with contextlib.redirect_stdout(io.StringIO()):
        corrector = engine.load_polish_corrector(Path(engine.__file__).parent)


def gotowe(pages, slownik=True, notes="bottom", merge=True):
    """Ta sama ścieżka, którą przechodzi książka po odczycie stron."""
    with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()):
        target = Path(folder) / "k.md"
        engine.finalize(pages, target, corrector if slownik else None, True, notes, "T", "", target.parent,
                        merge=merge)
        return target.read_text(encoding="utf-8").strip()


def wiersze(*lines):
    """Strona złożona z kolejnych wierszy przy tym samym lewym marginesie."""
    return engine.assemble_page_markdown([(300 + 42 * i, 100, t) for i, t in enumerate(lines)], 2526)


PRZENIESIENIA = [
    ("pro-", "ces"), ("po-", "woli"), ("no-", "wy"), ("podstawo-", "we"), ("współdziała-", "nie"),
    ("go-", "spodarki"), ("dy-", "rektor"), ("cza-", "sem"), ("Pod-", "stawa"), ("Cza-", "su"),
    ("Al-", "bo"), ("Por-", "tugalia"), ("por-", "tugalski"), ("rozwią-", "zanie"), ("orga-", "nizacji"),
    ("mo-", "że"), ("waż-", "na"), ("przelożo-", "ny"), ("Fran-", "cois"), ("Anni-", "bale"),
]
ZLOZENIA = [
    ("przełożony-", "podwładny"), ("biało-", "czerwony"), ("polsko-", "niemiecki"), ("mniej-", "więcej"),
    ("społeczno-", "ekonomiczny"), ("Bielsko-", "Biała"), ("Kowalska-", "Nowak"), ("naukowo-", "techniczny"),
]


class Dywizy(unittest.TestCase):
    def test_przeniesienie_w_obrebie_strony_i_miedzy_stronami(self):
        for left, right in PRZENIESIENIA:
            word = (left[:-1] + right).replace("przelożony", "przełożony")
            with self.subTest(word):
                self.assertEqual(gotowe([wiersze("Tu " + left, right + " dalej.")]), f"Tu {word} dalej.")
                self.assertEqual(gotowe(["Tu " + left, right + " dalej."]), f"Tu {word} dalej.")

    def test_nazwiska_na_poczatku_i_po_wyroznieniu(self):
        for name in ("Ranke", "Amette"):
            for line in (f"{name} opisał historię Europy.", f"Autor {name} pisał.", f"**{name}** opisał historię Europy."):
                self.assertIn(name, corrector.correct_markdown(line)[0])
        self.assertIn("przełożony1", corrector.correct_markdown("przelożony1")[0])

    def test_granica_strony_i_wiersza(self):
        for left, right, expected in (("pro-", "ces", "proces"), ("przełożony-", "podwładny", "przełożony-podwładny"),
                                      ("mikro-", "czujnik", "mikroczujnik"), ("Ping-", "pong", "Ping-pong"),
                                      ("Bielsko-", "Biała", "Bielsko-Biała")):
            for pages in ([wiersze("Tu " + left, right + " dalej.")], ["Tu " + left, right + " dalej."]):
                self.assertEqual(gotowe(pages), f"Tu {expected} dalej.")

    def test_przeniesienie_ze_zgubionym_znakiem(self):
        """Wyraz łączy się także wtedy, gdy całość ma jeszcze zgubiony polski znak, a części znaczą coś osobno."""
        for left, right, word in (("nasta-", "pią", "nastąpią"), ("czysto-", "sci", "czystości"), ("gwał-", "townosć", "gwałtowność")):
            with self.subTest(word):
                self.assertEqual(gotowe([wiersze("Tu " + left, right + " dalej.")]), f"Tu {word} dalej.")

    def test_przeniesiona_nazwa_w_wyroznieniu(self):
        """Znak kroju albo cudzysłów przed nazwą nie zasłania tego, że stoi ona w środku zdania."""
        for mark in ("„", ocr_kroj.ITALIC, "(" + ocr_kroj.ITALIC):
            with self.subTest(mark):
                page = "studium Bourgeois " + mark + "Po-" + ocr_text.BREAK + "ur mieux connaitre"
                self.assertIn("Pour mieux", ocr_text.resolve_breaks(page, corrector.is_valid_any_case))

    def test_korekta_pierwszego_wyrazu_akapitu(self):
        """Akapit po akapicie bez kropki nie jest środkiem zdania, więc wielka litera nie oznacza nazwy."""
        self.assertEqual(gotowe(["Projekt okładki: Marcin\n\nThumaczenie: Paweł"]), "Projekt okładki: Marcin\n\nTłumaczenie: Paweł")

    def test_lacznik_na_koncu_wiersza_pozostaje(self):
        for left, right in ZLOZENIA:
            with self.subTest(left + right):
                self.assertEqual(gotowe([wiersze("Tu " + left, right + " dalej.")]), f"Tu {left}{right} dalej.")
                self.assertEqual(gotowe(["Tu " + left, right + " dalej."]), f"Tu {left}{right} dalej.")

    def test_lacznik_wydrukowany_w_srodku_wiersza(self):
        """Bez łamania wiersza dywiz jest decyzją autora, nawet jeśli istnieje forma łączna."""
        line = "Tu po-nowoczesność, tak-nie i pro-ces."
        self.assertEqual(gotowe([wiersze(line)]), line)

    def test_bez_slownika(self):
        for left, right, expected in (("rozwią-", "zanie", "rozwiązanie"), ("biało-", "czerwony", "biało-czerwony"),
                                      ("Bielsko-", "Biała", "Bielsko-Biała")):
            with self.subTest(expected):
                self.assertEqual(gotowe([wiersze("Tu " + left, right + " dalej.")], slownik=False),
                                 f"Tu {expected} dalej.")

    def test_zakres_liczb_i_dywiz_zawieszony(self):
        self.assertEqual(gotowe([wiersze("Lata 1914-", "1918 oraz trzy-", "i czterokrotny wzrost.")]),
                         "Lata 1914-1918 oraz trzy- i czterokrotny wzrost.")

    def test_komorka_tabeli(self):
        lines = ocr_uklad.format_cell_lines([(10, 5, "nowy pro-"), (50, 5, "ces i przełożony-"), (90, 5, "podwładny")])
        self.assertEqual(gotowe(["| A |\n| --- |\n| " + "<br/>".join(lines) + " |"]),
                         "| A |\n| --- |\n| nowy proces i przełożony-podwładny |")

    def test_akapit_przerwany_przed_nazwa_wlasna(self):
        """Dalszy ciąg zdania na nowej stronie może zaczynać się wielką literą lub cudzysłowem."""
        dlugi = "Akapit, który zajmuje kilka pełnych wierszy strony i kończy się dopiero na następnej. " * 2
        for end, start in [("ocierała łzy,", "Agnieszka mówiła."), ("a gwiazda przyświeca", "Janowi Pawłowi."),
                           ("słowa Łucji -", "„ludzie tego nie widzą”."), ("zatryumfuje moje", "Niepokalane Serce."),
                           ("Kościoła w świetle", "III Tajemnicy Fatimskiej: ciężkie doświadczenia.")]:
            with self.subTest(end):
                self.assertEqual(engine.unwrap_cross_page_paragraphs([dlugi + end, start + "\n\nNowy."]),
                                 [f"{dlugi}{end} {start}", "Nowy."])
        for before, after in [("Ks. Jan Kowalski", "Nowy rozdział zaczyna się tutaj."), (dlugi + "koniec.", "Nowy akapit."),
                              (dlugi + "bez kropki", "## Tytuł"), (dlugi + "bez kropki", "- Punkt listy"),
                              (dlugi + "bez kropki", '<p class="center">Tytuł</p>'), ("- " + dlugi + "punkt", "Akapit."),
                              (dlugi + "bez kropki", "1. Punkt"), (dlugi + "bez kropki", "TYTUŁ WERSALIKAMI"),
                              (dlugi + "bez kropki", "III CZĘŚĆ"), (dlugi + "bez kropki", "III. Rozdział")]:
            with self.subTest(before[-12:] + after):
                self.assertEqual(engine.unwrap_cross_page_paragraphs([before, after]), [before, after])

    def test_dlugi_ciag_przerwanych_akapitow_nie_zbiera_sie_w_jednej_stronie(self):
        """Doklejanie całych stron do pierwszej dawało czas rosnący z kwadratem liczby stron."""
        pages = ["koniec zdania.\n\nAkapit środkowy.\n\nPraca wymaga"] * 5
        merged = engine.unwrap_cross_page_paragraphs(pages)
        self.assertEqual(len(merged), 5)
        self.assertEqual("\n\n".join(merged).count("Praca wymaga koniec zdania."), 4)

    def test_miekki_dywiz_z_modelu(self):
        """Model może zwrócić dywiz przeniesienia jako znak U+00AD."""
        page = [{"rec_texts": ["Opis orga\u00ad", "nizacji pracy."],
                 "rec_polys": [[[100, y], [900, y], [900, y + 34], [100, y + 34]] for y in (300, 342)]}]
        items = [(y0, x0, text, x1, y1) for y0, x0, y1, x1, text in ocr_uklad.extract_lines_with_boxes(page)]
        self.assertEqual(gotowe([engine.assemble_page_markdown(items, 2526)]), "Opis organizacji pracy.")

    def test_surowa_strona_nie_zalezy_od_slownika(self):
        """Pamięć podręczna przechowuje miejsce podziału, a rozstrzyga je dopiero skład książki."""
        self.assertNotIn(ocr_text.BREAK, gotowe([wiersze("Słowo xyzabc-", "defgh koniec.")], slownik=False))
        self.assertIn(ocr_text.BREAK, wiersze("pro-", "ces"))


class Przypisy(unittest.TestCase):
    def test_akapit_przechodzi_nad_przypisami(self):
        md = gotowe([f"Zdanie1 o organiza-\n\n{SEP}\n\n1 Nota.", "cji pracy.\n\nNowy akapit."])
        self.assertRegex(md, r"^Zdanie<a [^>]+><sup>1</sup></a> o organizacji pracy\.\n\n<hr")
        self.assertTrue(md.endswith("Nowy akapit."))

    def test_przeniesiony_odsylacz_trafia_do_wlasnej_noty(self):
        """Obie strony mają notę 1. Odsyłacz z przeniesionego zdania prowadzi do noty B."""
        pages = [f"Pierwszy1 opis jest\n\n{SEP}\n\n1 Nota A.", f"długi drugi1.\n\nDalej.\n\n{SEP}\n\n1 Nota B."]
        for mode in ("bottom", "end"):
            md = gotowe(pages, notes=mode)
            self.assertRegex(md, r"opis jest długi drugi<a ")
            links = re.findall(r'href="#fn-(\d+)"', md)
            bodies = dict(re.findall(r'id="fn-(\d+)">([^<]+)<', md))
            self.assertEqual([bodies[i] for i in links], ["Nota A.", "Nota B."])
            with self.subTest(mode=mode, etap="ponowna korekta"):
                self.assertEqual(gotowe([md], notes=mode, merge=False), md)
                other = "end" if mode == "bottom" else "bottom"
                there = gotowe([md], notes=other, merge=False)
                self.assertEqual(gotowe([there], notes=mode, merge=False), md)

    def test_trzy_strony_jednego_akapitu(self):
        md = gotowe([f"Zdanie zaczyna się tu\n\n{SEP}\n\n1 Nota A.", f"i biegnie dalej\n\n{SEP}\n\n1 Nota B.",
                     "aż do końca."])
        self.assertTrue(md.startswith("Zdanie zaczyna się tu i biegnie dalej aż do końca.\n\n<hr"), md[:90])

    def test_pusta_strona_konczy_akapit(self):
        self.assertEqual(gotowe([f"opis\n\n{SEP}\n\n1 Nota.", "", "dalszy"])[-6:], "dalszy")

    def test_rozdzial_po_sekcji_przypisow(self):
        md = gotowe(["# Rozdział 1\n\nTekst1.\n\n## Przypisy\n\n1 Nota.\n\n# Rozdział 2\n\nTreść."], merge=False)
        self.assertRegex(md, r"(?m)^# Rozdział 2\n\nTreść\.$")
        self.assertEqual(md.count('class="footnote-body"'), 1)

    def test_podtytuly_wewnatrz_przypisow(self):
        """Noty pogrupowane rozdziałami pozostają notami."""
        md = gotowe(["Tekst1. Drugi2.\n\n## Przypisy\n\n### Do rozdziału 1\n\n1 Nota A.\n\n"
                     "### Do rozdziału 2\n\n2 Nota B."], merge=False)
        self.assertEqual(len(re.findall('class="fn-ref"', md)), 2)

    def test_wyraz_z_numerem_przypisu(self):
        """Korekta obejmuje także wyraz, do którego przylega odsyłacz."""
        md = gotowe([f"To przelożony1 działu.\n\n{SEP}\n\n1 Nota."])
        self.assertRegex(md, r'^To przełożony<a class="fn-ref"')
        self.assertEqual(corrector.correct_markdown("przelożony1 A4 MP3 H2O")[0], "przełożony1 A4 MP3 H2O")


class ZywaPagina(unittest.TestCase):
    def naglowki(self, heads, extra=None):
        """Nagłówki kolejnych stron, które zostały w gotowej książce."""
        pages = [(f"### {head}\n\n" if head else "") + f"Strona {chr(97 + i)} ma zdanie."
                 for i, head in enumerate(heads)]
        for i, text in (extra or {}).items():
            pages[i] = text
        return re.findall(r"(?m)^#+ (.+)$", gotowe(pages, slownik=False))

    def test_autor_i_tytul_na_przemian(self):
        self.assertEqual(self.naglowki(["JAN KOWALSKI", "ZASADY KIEROWANIA"] * 6 + ["JAN KOWALSKI"]),
                         ["JAN KOWALSKI", "ZASADY KIEROWANIA"])

    def test_tytul_rozdzialu_w_zywej_paginie(self):
        """Pagina zmienia się z rozdziałem. Prawdziwy nagłówek rozdziału już jest w tekście."""
        heads = [None] + ["ISTOTA ZARZĄDZANIA"] * 5 + [None] + ["METODY PLANOWANIA"] * 4
        extra = {0: "### ISTOTA ZARZĄDZANIA\n\nPoczątek.", 6: "## ROZDZIAŁ II\n\n### METODY PLANOWANIA\n\nDrugi."}
        self.assertEqual(self.naglowki(heads, extra), ["ISTOTA ZARZĄDZANIA", "ROZDZIAŁ II", "METODY PLANOWANIA"])

    def test_pagina_z_numerem_strony(self):
        heads = [f"{12 + i} JAN KOWALSKI" if i % 2 == 0 else f"ZASADY KIEROWANIA {12 + i}" for i in range(9)]
        self.assertEqual(self.naglowki(heads), ["12 JAN KOWALSKI", "ZASADY KIEROWANIA 13"])

    def test_powtarzalne_naglowki_rozdzialow_pozostaja(self):
        heads = [None] * 40
        for i in (3, 12, 25, 38):
            heads[i] = "WNIOSKI KOŃCOWE"
        self.assertEqual(self.naglowki(heads), ["WNIOSKI KOŃCOWE"] * 4)
        numbered = [f"ZADANIE {i}" for i in range(1, 8)]
        self.assertEqual(self.naglowki(numbered), numbered)


class Reguly(unittest.TestCase):
    def bez_zmian(self, *samples):
        for text in samples:
            for slownik in (True, False):
                with self.subTest(text, slownik=slownik):
                    self.assertEqual(gotowe([text], slownik=slownik), text)

    def test_nawias_wewnatrz_wyrazu(self):
        self.bez_zmian("Jego (nie)pewność i (współ)autor.", "Zrobił(a)by to.", "Każdy pracownik(ca) firmy.")
        self.assertEqual(gotowe(["Rok (1965)był, organizacja (firma)oraz ludzie."]),
                         "Rok (1965) był, organizacja (firma) oraz ludzie.")

    def test_cudzyslowy_drugiego_stopnia(self):
        self.bez_zmian("Mówił »tak« i wyszedł.", "Mówił «tak» i «nie» wyszedł.", "Pisał »tak« oraz »nie«.")
        self.assertEqual(gotowe(["Mówił « tak » i » nie « dodał."]), "Mówił «tak» i »nie« dodał.")

    def test_cudzyslow_zamykajacy_po_otwartym(self):
        """Model czyta „ poprawnie, ale ” podaje jako prosty znak. Dwa takie znaki to nie para."""
        for text, expected in [
            ('mowa w „Sekrecie", są nieprzyjaciółmi „Sekretu", i to', 'mowa w „Sekrecie”, są nieprzyjaciółmi „Sekretu”, i to'),
            ('la Salette"(„Ostatnie lata"), wyd.', 'la Salette” („Ostatnie lata”), wyd.'),
            ('" Zawsze w planach Boskiej Opatrzności honor swej Matki "', '„Zawsze w planach Boskiej Opatrzności honor swej Matki”'),
            ('„Biada wam!"... Dzisiaj "znak" czasu', '„Biada wam!”... Dzisiaj „znak” czasu'),
            ('to "pierwsze" i "drugie" pismo', 'to „pierwsze” i „drugie” pismo')]:
            self.assertEqual(ocr_reguly.heuristic_cleanup_markdown(text)[0], expected)

    def test_drugi_cudzyslow_w_tym_samym_miejscu(self):
        text = 'różańca w sposób następujący: najpierw, odmówisz jedno „Ojcze nasz" i'
        self.assertEqual(ocr_uklad._insert_opening_quote_at_rel_x(text, text.index("Ojcze") / len(text)), (text, False))

    def test_cale_i_wymiary(self):
        self.bez_zmian('Ekran 5" i 7" w sklepie.')
        self.assertEqual(gotowe(['Hasło "Rok 1984" oraz „Rok 1985" wraca.']), "Hasło „Rok 1984” oraz „Rok 1985” wraca.")

    def test_pomylki_kroju_szeryfowego(self):
        """Pomyłki modelu, które powtarzają się w każdej książce drukowanej krojem z szeryfami."""
        for text, expected in [
            ("Fragment [..] pominięty (..) i urwany..", "Fragment [...] pominięty (...) i urwany..."),
            ("Zwykły wielokropek... i kropka.", "Zwykły wielokropek... i kropka."),
            ("UKŁAD NABOŻEńSTWA i ŚWIęTEGO", "UKŁAD NABOŻEŃSTWA i ŚWIĘTEGO"),
            ("Wedhug nich dziehu shużby najdhużej thumaczenie", "Według nich dziełu służby najdłużej tłumaczenie"),
            ("W I 11 części oraz II1 części i 1II tajemnicy", "W III części oraz III części i III tajemnicy"),
            ("Pawłowi 1 I dedykował, a Leona XI1I nie", "Pawłowi II dedykował, a Leona XIII nie"),
            ("Tabela 1 I kwartał, model X1, rakieta V1, I 11 lipca", "Tabela 1 I kwartał, model X1, rakieta V1, I 11 lipca"),
            ("Wrzesień I I I roku i obląkanq ksiqżętami Boskq", "Wrzesień III roku i obłąkaną książętami Boską"),
            ("Kanonik Annibale di Francia dzwonił", "Kanonik Annibale di Francia dzwonił"),
            ("— Swój— odpowiedział niski głos. — Tak —odparła. Lata 1540– 1610 i Polska–Niemcy.", "— Swój — odpowiedział niski głos. — Tak — odparła. Lata 1540– 1610 i Polska–Niemcy."),
            ("Zawiera sto takich wzmianek.Większość dotyczy wdów.", "Zawiera sto takich wzmianek. Większość dotyczy wdów."),
            ("Plik Raport.Docx, moduł System.Text i www.Cechy.Krakowskie.pl/Zbiory.Dawne", "Plik Raport.Docx, moduł System.Text i www.Cechy.Krakowskie.pl/Zbiory.Dawne"),
            ("Okazało się, ze pod dywanami, ze słomy", "Okazało się, że pod dywanami, ze słomy"),
            ("przeznaczone wyłączniedla Papieża, ukazałasię", "przeznaczone wyłącznie dla Papieża, ukazała się"),
            ("Pliki ../dane oraz 5..7 i a...b", "Pliki ../dane oraz 5..7 i a...b"),
            ("Punkt 1 i 11 lipca, I tak dalej, I wojna", "Punkt 1 i 11 lipca, I tak dalej, I wojna"),
            ("Jan Paweł II 11 maja 1982 roku", "Jan Paweł II 11 maja 1982 roku"),
            ('Czy to „sprawa fatimskiego"? Tak, „ze «swoją mocą»".', "Czy to „sprawa fatimskiego”? Tak, „ze «swoją mocą»”."),
        ]:
            with self.subTest(text):
                self.assertEqual(gotowe([text]), expected)

    def test_maly_wyraz_wielka_litera(self):
        """Wielka litera w środku zdania oznacza nazwę, chyba że wyraz z polskim znakiem powtarza się w książce."""
        self.assertEqual(gotowe(["To jest ciało i krew. Oto ciało. Ofiaruję Ci Cialo i Krew, pisał Ranke."]),
                         "To jest ciało i krew. Oto ciało. Ofiaruję Ci Ciało i Krew, pisał Ranke.")

    def test_nazwisko_nie_zmienia_sie_w_inne_imie(self):
        """Imię o innych literach (Amette → Anettę) to inna osoba. Zgubiony polski znak albo imię znane z książki można poprawić."""
        self.bez_zmian("Tak mówił kardynał Amette, arcybiskup Paryża.")
        self.assertEqual(gotowe(["W tej ziemi Sabaudii i Delfmatu pozwoliła usłyszeć."]), "W tej ziemi Sabaudii i Delfinatu pozwoliła usłyszeć.")
        self.assertEqual(gotowe(["Szli do pani Swietochowskiej i pana Adarna. Pani zna Adama i Adama."]),
                         "Szli do pani Świętochowskiej i pana Adama. Pani zna Adama i Adama.")

    def test_zgubiona_pierwsza_litera(self):
        """Wyblakły brzeg strony gubi pierwszą literę wiersza. Uzupełnia się ją tylko, gdy możliwość jest jedna."""
        for text, expected in [
            ("Wszystko akwitnie w ajpiękniejszej ciszy.", "Wszystko zakwitnie w najpiękniejszej ciszy."),
            ("Wielkie ycie w apomnieniu.", "Wielkie ycie w apomnieniu."), ("Oratio intelligentes videntes.", "Oratio intelligentes videntes."),
        ]:
            with self.subTest(text):
                self.assertEqual(gotowe([text]), expected)

    def test_krotki_wyraz_wersalikami(self):
        """Skrótów nie wolno poprawiać. Wyraz w tytule z samych wersalików lub znany z książki to nie skrót."""
        for text, expected in [
            ("## UKLAD NABOŻEŃSTWA", "## UKŁAD NABOŻEŃSTWA"),
            ("## UKLAD NABOŻEńSTWA", "## UKŁAD NABOŻEŃSTWA"),
            ("Paweł II i Paweł VI. Podpisał JAN PAWEL II.", "Paweł II i Paweł VI. Podpisał JAN PAWEŁ II."),
            ("Podpisał JAN PAWEL II.", "Podpisał JAN PAWEL II."),
            ("Normy UKLAD dotyczą KRUS i NIOSH.", "Normy UKLAD dotyczą KRUS i NIOSH."),
            ("Obraz Najsw. Panny", "Obraz Najśw. Panny"),
        ]:
            with self.subTest(text):
                self.assertEqual(gotowe([text]), expected)

    def test_przypadkowy_dywiz(self):
        self.assertEqual(gotowe(["To natomiast-jest i tak-nie."]), "To natomiast jest i tak-nie.")

    def test_lista_zagniezdzona(self):
        self.bez_zmian("- jeden\n  - dwa\n    - trzy")

    def test_wzory(self):
        self.bez_zmian(r"Wzór $\frac{a}{b} \left( x \right)$ oraz $$\sum_{i=1} x_i$$ koniec.")
        self.assertEqual(gotowe(["Cena 5 $ za organizacje pracy, 10 $ tepiej."]),
                         "Cena 5 $ za organizacje pracy, 10 $ lepiej.")

    def test_tytuly_obcojezyczne(self):
        self.bez_zmian("Zob. The History of Work and the Management.", "Dzieło Das Kapital und die Arbeit.",
                       "Tak pisał Ranke w 1824 r.", "Książka Histoire de l’état et la gestion des affaires.")
        # Sąsiadem jest wyraz, którego nie zna słownik i nie da się go poprawić, więc oba są obce.
        self.bez_zmian("W literaturze używa się określenia water retention, a także innych.")
        self.assertEqual(gotowe(["Mieszkał we Wroclawiu, pracowal w fabryce."]), "Mieszkał we Wrocławiu, pracował w fabryce.")


if __name__ == "__main__":
    unittest.main()
