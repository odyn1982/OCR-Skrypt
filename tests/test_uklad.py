"""Układ strony książki: śródtytuły, środkowanie, wyrównanie do prawej, listy i numery stron."""
import unittest

import ocr_silnik as engine
import ocr_text
import ocr_uklad
from test_format import znaki

H, L, R = 1672, 145, 945      # strona i kolumna tekstu jak na skanie w skali 3


class Strona:
    """Kolejne wiersze strony. Każda metoda dokłada wiersz pod poprzednim."""

    def __init__(self, y=180):
        self.y, self.items, self.sizes = y, [], {}

    def wiersz(self, text, x0=L, x1=R, size=16, dy=37):
        self.items.append((float(self.y), float(x0), znaki(text), float(x1), float(self.y + 33)))
        self.sizes[self.items[-1][:2]] = size
        self.y += dy
        return self

    def srodek(self, text, width, **options):
        return self.wiersz(text, (L + R - width) / 2, (L + R + width) / 2, **options)

    def akapit(self, *rows, last=600):
        for k, text in enumerate(rows):
            self.wiersz(text, L + 60 if k == 0 else L, R if k + 1 < len(rows) else L + last)
        return self

    def odstep(self, height=40):
        self.y += height
        return self

    def bloki(self, blocks=()):
        import ocr_kroj
        return ocr_kroj.publish(engine.assemble_page_markdown(self.items, H, list(blocks), self.sizes)).split("\n\n")


TEKST = ("Najświętsza Panna powiedziała, co następuje, wobec", "dwojga pastuszków z La Salette, a potem odeszła w", "stronę wzgórza.")


class Srodtytuly(unittest.TestCase):
    def test_strona_dziewiata(self):
        page = (Strona().srodek("<b>TREŚĆ ORĘDZI</b>", 260).odstep().srodek("<b>Orędzie publiczne.</b>", 240).odstep()
                .akapit(*TEKST).odstep().srodek("<b>Orędzie sekretne powierzone Maksyminowi,</b>", 560)
                .srodek("<b>a przeznaczone dla Papieża.</b>", 380).odstep().akapit(*TEKST).odstep()
                .srodek("<b>Orędzie sekretne powierzone Melanii.</b>", 500).odstep().akapit(*TEKST))
        self.assertEqual(page.bloki(), [
            "### TREŚĆ ORĘDZI", "#### Orędzie publiczne.", " ".join(TEKST),
            "#### Orędzie sekretne powierzone Maksyminowi, a przeznaczone dla Papieża.", " ".join(TEKST),
            "#### Orędzie sekretne powierzone Melanii.", " ".join(TEKST)])

    def test_dlugi_srodtytul_z_przeniesieniem(self):
        page = (Strona().akapit(*TEKST).odstep().wiersz("<b>Obie wizjonerki odznaczyły się wiernością swemu posłan-</b>")
                .srodek("<b>nictwu</b>", 90).odstep().akapit(*TEKST))
        self.assertEqual(ocr_text.resolve_breaks(page.bloki()[1]),
                         "#### Obie wizjonerki odznaczyły się wiernością swemu posłannictwu")

    def test_srodtytul_do_lewej(self):
        page = Strona().akapit(*TEKST).odstep().wiersz("<b>Cząstka Różańca</b>", x1=L + 230).odstep().akapit(*TEKST)
        self.assertEqual(page.bloki()[1], "#### Cząstka Różańca")

    def test_srodtytul_czesciowo_rozpoznany_jako_gruby(self):
        page = Strona().akapit(*TEKST).odstep().srodek("<b>Rzeczy ostateczne: wizja piekła</b> i czyśćca", 560).odstep()
        self.assertEqual(page.akapit(*TEKST).bloki()[1], "#### Rzeczy ostateczne: wizja piekła i czyśćca")

    def test_pogrubiony_poczatek_akapitu_to_nie_tytul(self):
        page = Strona().akapit(*TEKST).akapit("<b>Przed objawieniem:</b> dzięki trzem opowieściom", *TEKST[1:])
        self.assertEqual(page.bloki()[1], "**Przed objawieniem:** dzięki trzem opowieściom " + " ".join(TEKST[1:]))

    def test_wiekszy_druk_na_srodku_to_tytul(self):
        page = Strona().srodek("Przedmowa", 200, size=24).odstep().akapit(*TEKST).akapit(*TEKST)
        self.assertEqual(page.bloki()[0], "### Przedmowa")

    def test_tytuly_duzym_drukiem_do_lewej(self):
        """Tytuł rozdziału to dużo większy druk, a śródtytuł trochę większy. Pogrubienie nie jest konieczne."""
        page = (Strona().wiersz("Rozdział 2", x1=L + 270, size=30, dy=72).wiersz("<b>Gospodarka wodna</b>", x1=L + 510, size=29, dy=90)
                .akapit(*TEKST).odstep().wiersz("Podział zbiorników", x1=L + 300, size=22).odstep().akapit(*TEKST))
        self.assertEqual(page.bloki(), ["## Rozdział 2", "## Gospodarka wodna", " ".join(TEKST), "### Podział zbiorników", " ".join(TEKST)])
        page = Strona().srodek("<b>Kobiety w cechach krakowskich</b>", 720, size=31, dy=80).akapit(*TEKST).akapit(*TEKST)
        self.assertEqual(page.bloki()[0], "## Kobiety w cechach krakowskich")

    def test_tytul_nad_szpaltami(self):
        """O wielkości tytułu decyduje druk całej strony, a nie pasa nad szpaltami, w którym są tylko tytuł i autor."""
        page = Strona().srodek("<b>Kobiety w cechach krakowskich</b>", 720, size=31, dy=70).srodek("<i>Maria Zielińska</i>", 280, dy=80)
        for k in range(12):
            for x in (L, L + 430):
                page.wiersz("Kronikarze miejscy rzadko pisali o", x, x + 370, dy=37 * (x > L))
        self.assertEqual(page.bloki()[:2], ["## Kobiety w cechach krakowskich", '<p class="center"><em>Maria Zielińska</em></p>'])

    def test_urwany_tekst_sasiedniej_strony(self):
        """Na skanie widać początki wierszy sąsiedniej strony, ucięte krawędzią obrazu."""
        page = [(180.0 + 37 * k, 145.0, 213.0 + 37 * k, 945.0, "Kronikarze miejscy rzadko pisali o rzemieślnikach") for k in range(9)]
        cut = [(182.0 + 37 * k, 1080.0, 214.0 + 37 * k, 1135.0, text) for k, text in enumerate(("wszy", "głosu", "Sk", "język"))]
        left = [(y0, 1.0, y1, 50.0, text) for y0, _, y1, _, text in cut]
        for extra in (cut, left):
            self.assertEqual(ocr_uklad.drop_cut_column(page + extra, 1136), (page, 4))
        # Dopisek na marginesie nie dotyka krawędzi, a szeroki wiersz nie jest skrawkiem.
        for kept in ([(*row[:3], 1120.0, row[4]) for row in cut], cut[:2], [(a, 700.0, b, c, t) for a, _, b, c, t in cut]):
            self.assertEqual(ocr_uklad.drop_cut_column(page + kept, 1136), (page + kept, 0))
        self.assertEqual(ocr_uklad.drop_cut_column([(None, None, None, None, "tekst")], 1136), ([(None, None, None, None, "tekst")], 0))

    def test_duza_litera_w_akapicie_to_nie_tytul(self):
        """Źle zmierzony wiersz wewnątrz akapitu pozostaje w akapicie."""
        page = Strona().akapit(*TEKST).wiersz("Siostra Łucja pisała o tym w liście do biskupa i do", L + 60)
        page.wiersz("papieża Piusa XII, a", x1=L + 250, size=23).wiersz("odpowiedzi nigdy nie dostała.", x1=L + 500)
        self.assertEqual(len(page.bloki()), 2)

    def test_numerowany_srodtytul(self):
        """Numer z podrozdziałem w osobnym wierszu oznacza śródtytuł nawet bez pogrubienia."""
        page = Strona().akapit(*TEKST).odstep().wiersz("2.4. Wnioski", x1=L + 230).odstep().akapit(*TEKST)
        self.assertEqual(page.bloki()[1], "#### 2.4. Wnioski")
        page = Strona().akapit(*TEKST).odstep().wiersz("<b>2.1. źródła zasilania</b>", x1=L + 375).odstep().akapit(*TEKST)
        self.assertEqual(page.bloki()[1], "#### 2.1. Źródła zasilania")
        page = Strona().akapit(*TEKST[:2], "stronę wzgórza, o czym wspomniano już w punkcie", last=R - L).wiersz("2.4. Wnioski z niego", x1=L + 330).wiersz("są znane.", x1=L + 90)
        self.assertEqual(len(page.bloki()), 1)

    def test_punktory_tworza_liste(self):
        page = Strona().akapit(*TEKST)
        for text in ("• zbiorniki nizinne, płytkie i rozległe,", "• zbiorniki górskie, głębokie i wąskie,", "• stawy."):
            page.wiersz(text, L + 20, L + 500)
        self.assertEqual(page.akapit(*TEKST).bloki()[1:4], ["- zbiorniki nizinne, płytkie i rozległe,",
                                                            "- zbiorniki górskie, głębokie i wąskie,", "- stawy."])

    def test_kwestia_z_druga_wypowiedzia_od_nowego_wiersza(self):
        """Pauza przy lewym marginesie, gdy kwestia zaczęła się wcięciem, stoi w środku kwestii."""
        page = Strona().akapit(*TEKST)
        page.wiersz("— Kiedyś śpiewaliśmy to inaczej — odezwał się wreszcie.", L + 60).wiersz("— Pamięta pani?", x1=L + 240)
        page.wiersz("— Pamiętam wszystko.", L + 60, L + 400)
        self.assertEqual(page.bloki()[1:], ["— Kiedyś śpiewaliśmy to inaczej — odezwał się wreszcie. — Pamięta pani?", "— Pamiętam wszystko."])

    def test_zdanie_konczace_wiersz_wcietego_bloku(self):
        page = Strona().akapit(*TEKST).odstep(20)
        for text, x1 in (("Droga siostro, nie wierz niczemu, co usłyszysz", R - 60), ("przed Wielkanocą. Klucz leży tam, gdzie zawsze.", R - 60),
                         ("Twój J.", L + 150)):
            page.wiersz(text, L + 60, x1)
        self.assertEqual(len(page.odstep(20).akapit(*TEKST).bloki()), 3)

    def test_akapity_bez_wciec_rozdzielone_odstepem(self):
        """Pełny ostatni wiersz akapitu nie wskazuje jego końca. Wskazuje go większy odstęp po kropce."""
        page = Strona()
        for text in ("Autorzy raportu zalecają, aby przed decyzją", "rozważyć rozwiązania mniej uciążliwe dla rzeki."):
            page.wiersz(text, dy=43)
        page.odstep(15)
        for text in ("W kolejnym rozdziale omówiono prawo wodne", "oraz zasady rozliczania poboru wody z ujęć",
                     "powierzchniowych, a także kary za jej zanie-", "czyszczenie w okresie suszy."):
            page.wiersz(text, dy=43)
        self.assertEqual(len(page.bloki()), 2)

    def test_litera_na_styku_dwoch_ramek(self):
        """Dwie ramki jednego wiersza nachodzą na siebie, więc model czyta ostatnią literę drugi raz."""
        page = Strona().akapit(*TEKST)
        y = page.y
        page.wiersz("przyjmowały zamówienia", x1=L + 390).items.append((float(y), float(L + 376), "a i uczyły czeladników, a", float(R), float(y + 33)))
        page.wiersz("potem ich żony.", x1=L + 300)
        self.assertIn("zamówienia i uczyły czeladników, a potem", " ".join(page.bloki()))

    def test_krotkie_wiersze_akapitu_to_nie_tytul(self):
        page = Strona().akapit(*TEKST).wiersz("<b>Zdanie w całości grube.</b>", L + 60, L + 420).akapit(*TEKST)
        self.assertEqual(page.bloki()[1], "**Zdanie w całości grube.**")


class Wyrownanie(unittest.TestCase):
    def test_tekst_na_srodku(self):
        page = (Strona().srodek("<i>(Fragmenty książki</i>", 300).srodek("<i>wydanej w Paryżu)</i>", 240).odstep()
                .akapit(*TEKST).akapit(*TEKST))
        self.assertEqual(page.bloki()[0], '<p class="center"><em>(Fragmenty książki<br/>wydanej w Paryżu)</em></p>')

    def test_dlugi_tekst_na_srodku_plynie(self):
        page = Strona()
        for text, width in (("W roku 1873 Sekret po raz pierwszy ogłoszono", 700), ("drukiem w Neapolu z Imprimatur kardynała", 730),
                            ("Leona XIII ukazało się wydanie Sekretu", 690), ("Dekret nie został zniesiony.", 420)):
            page.srodek(text, width)
        page.odstep().srodek("Drugi akapit na środku.", 380)
        self.assertEqual(page.bloki(), ['<p class="center">W roku 1873 Sekret po raz pierwszy ogłoszono drukiem w Neapolu z '
                                        'Imprimatur kardynała Leona XIII ukazało się wydanie Sekretu Dekret nie został zniesiony.</p>',
                                        '<p class="center">Drugi akapit na środku.</p>'])

    def test_cala_strona_na_srodku_z_dlugimi_wierszami(self):
        """Wiersze prawie tej samej długości udają kolumnę, ale lewy brzeg jest nierówny, a oś wspólna."""
        page = Strona().srodek("IMPRIMATUR ORYGINAŁU:", 500, size=24).odstep()
        widths = (766, 836, 808, 868, 790, 860, 862, 834, 828, 690, 834, 808, 506)
        for k, width in enumerate(widths):
            page.srodek("Dekret ten nie został zniesiony." if k == 12 else TEKST[0] if k != 10 else
                        "Najświętszorodzicielska " + TEKST[1], width)
        page.odstep()
        for k, width in enumerate((850, 860, 790, 870, 840, 830, 770)):
            page.srodek(TEKST[k % len(TEKST)], width)
        blocks = page.bloki()
        self.assertEqual([block[:18] for block in blocks], ["### IMPRIMATUR ORY", '<p class="center">', '<p class="center">'])
        # Wiersz 10 jest krótszy, bo następny wyraz się w nim nie mieścił.
        self.assertNotIn("<br/>", "".join(blocks))

    def test_punktowany_srodtytul(self):
        page = Strona().akapit(*TEKST).odstep().wiersz("• <b>Cząstka Różańca</b>", x1=L + 250).akapit(*TEKST)
        page.odstep().wiersz("<b>Komunia Święta wynagradzająca</b>", L + 40, L + 500).odstep().akapit(*TEKST)
        self.assertEqual([b for b in page.bloki() if b.startswith("#")],
                         ["#### Cząstka Różańca", "#### Komunia Święta wynagradzająca"])

        # Kolejne śródtytuły mogą stać jeden pod drugim, bez tekstu między nimi.
        page = Strona().akapit(*TEKST).odstep().wiersz("<b>Komunia Święta wynagradzająca</b>", x1=L + 500).odstep()
        page.wiersz("• <b>Cząstka Różańca</b>", x1=L + 250).akapit(*TEKST)
        self.assertEqual([b for b in page.bloki() if b.startswith("#")],
                         ["#### Komunia Święta wynagradzająca", "#### Cząstka Różańca"])

    def test_wersaliki_z_mala_litera(self):
        """Jedna mała litera nie zmienia tytułu w zwykły tekst: skrót „r.” albo źle odczytane „Ń”."""
        page = (Strona().srodek("ORĘDZIE MATKI BOŻEJ,", 490, size=19, dy=50).srodek("LA SALETTE, r. 1864", 400, size=19).odstep()
                .akapit(*TEKST).odstep().srodek("UKŁAD NABOŻEńSTWA", 380).odstep().akapit(*TEKST))
        self.assertEqual([b for b in page.bloki() if b.startswith("#")],
                         ["### ORĘDZIE MATKI BOŻEJ, LA SALETTE, r. 1864", "### UKŁAD NABOŻEńSTWA"])

    def test_adresy_na_osobnej_stronie(self):
        """Na tej stronie nie ma kolumny tekstu. Wiersz kończy się tam, gdzie zmieściłby się jeszcze następny wyraz."""
        rows = ["Projekt okładki: Jan Lipowski", "Wydanie trzecie", "ISBN 83-000-32-2, Warszawa 2003", "Fundacja Pomocy",
                "05-806 Komorów, ul. Lipowa 10a", "email: adres@adres.pl www.adres.pl", "Białystok, ul. Grochowa 2a, tel. 0-85 7400000",
                "Częstochowa, al. Najświętszej Maryi Panny 18, tel. 0-34 600000", "Gdańsk, ul. Trubadurów 6, tel. 0-58 3000000"]
        page = Strona()
        for k, text in enumerate(rows):
            page.wiersz(text, x1=L + 14 * len(text)).odstep(30 if k < 3 else 0)
        self.assertEqual(page.bloki(), rows)

    def test_tekst_z_nierownym_prawym_brzegiem(self):
        """Wiersz zawinięty, bo następny wyraz się nie zmieścił, nie kończy akapitu."""
        rows = ["Najświętsza Panna powiedziała, co następuje, wobec", "dwojga pastuszków z La Salette, a potem odeszła",
                "w stronę wzgórza, Kościoła i pobliskiego", "Grenoble, którego nie widać."]
        page = Strona()
        for text in rows:
            page.wiersz(text, x1=L + 16 * len(text))
        self.assertEqual(page.bloki(), [" ".join(rows)])

    def test_wzmianka_o_tabeli_na_poczatku_wiersza(self):
        """„tabela 3” w środku zdania to nie podpis tabeli. Podpis zaczyna się wielką literą albo po końcu zdania."""
        page = Strona().akapit("Zestawienie najważniejszych obiektów podaje", "tabela 3, a uzupełnia je następny rozdział pracy oraz", "rys. 4.")
        self.assertEqual(len(page.bloki()), 1)
        page = Strona().akapit(*TEKST).wiersz("Tabela 3. Obiekty", x1=L + 250).wiersz("źródło: opracowanie własne", x1=L + 380)
        self.assertEqual(page.bloki()[1:], ["**Tabela 3. Obiekty**", "źródło: opracowanie własne"])

    def test_wiersze_lamane_recznie(self):
        """Następny wyraz zmieściłby się w wierszu, ale zdanie biegnie dalej małą literą, więc to nie wykaz."""
        a = ("Inicjatywa i odpowiedzialność kierownika wynikają z podzia-", "łu zadań. Idea ta pojawia się w literaturze od 1911 roku",
             "i nadal inspiruje badaczy. Efektywność zespołu zależy", "od wzajemnego zaufania oraz jasnych celów.")
        b = ("Drugi akapit opisuje organizację pracy w fabryce. Jeśli", "ilość informacji rośnie, trzeba ustalić ich kolejność",
             "i sposób przekazywania między działami firmy.")
        page = Strona()
        for rows in (a, b) * 3:
            for k, text in enumerate(rows):
                page.wiersz(text, L + 50 * (k == 0), L + 50 * (k == 0) + 13 * len(text))
        joined = [" ".join(a).replace("podzia- łu", "podziału"), " ".join(b)]
        self.assertEqual([ocr_text.resolve_breaks(block, lambda word: word == "podziału") for block in page.bloki()], joined * 3)

    def test_podpisy_obok_siebie(self):
        """Podpisy pod zdjęciami schodzą schodkami: rok jednego stoi na wysokości nazwy następnego."""
        page = Strona().srodek("SEKRET MATKI BOŻEJ", 780, size=27).odstep(700)
        for name, year, x in (("Akita", "1973", 250), ("Fatima", "1917", 560), ("La Salette", "1846", 840)):
            page.wiersz(f"<i>{name}</i>", x, x + 100, dy=40).wiersz(f"<i>{year}</i>", x + 20, x + 80, dy=5)
        self.assertEqual(page.bloki()[1:], ["*Akita 1973*", "*Fatima 1917*", "*La Salette 1846*"])

    def test_wysuniety_dopisek_nie_przesuwa_marginesu(self):
        """Adres strony nad tekstem stoi dalej w lewo. Zwykłe wiersze nie są przez to wcięte."""
        page = Strona(60).wiersz("http://adres.pl/Katalog", L - 40, R + 20).odstep(60)
        page.wiersz("Pani nasza pokazała nam morze ognia, które było w", L + 45).wiersz("głębi ziemi, a w nim demony i dusze w ludzkiej postaci.")
        page.wiersz("Unosiły się w pożarze, unoszone przez płomienie, które").wiersz("wydobywały się wraz z kłębami dymu.", x1=L + 500)
        self.assertEqual(len(page.akapit(*TEKST).bloki()), 3)

    def test_numerowane_ustepy(self):
        """Dzienniczek ma numery ustępów w klamrach. Ustęp zaczyna się bez wcięcia."""
        page = Strona().akapit(*TEKST).wiersz("{474} Na drugi dzień, w piątek, kiedy byłam w swojej celi").wiersz("ujrzałam anioła, a potem Trójcę Przenajświętszą dusz.")
        page.wiersz("{475} Kiedy się tak modliłam, ujrzałam bezsilność i").wiersz("nie mógł wypełnić kary.", x1=L + 300)
        self.assertEqual([b[:5] for b in page.bloki()], ["Najśw", "{474}", "{475}"])

    def test_wiszace_wciecie_w_liscie(self):
        page = Strona().akapit(*TEKST).odstep()
        page.wiersz("1. Tym, którzy to nabożeństwo przyjmą, obiecuję ratunek.").wiersz("Przybędę w godzinę śmierci z całą łaską, jaka", L + 40)
        page.wiersz("będzie potrzebna.", L + 40, L + 400).wiersz("2. Te dusze będą obdarzone szczególną łaską; jako kwiaty")
        page.wiersz("przed tronem Bożym je postawię.", L + 40, L + 500)
        self.assertEqual(page.bloki()[1:], [
            "1. Tym, którzy to nabożeństwo przyjmą, obiecuję ratunek. Przybędę w godzinę śmierci z całą łaską, jaka będzie potrzebna.",
            "2. Te dusze będą obdarzone szczególną łaską; jako kwiaty przed tronem Bożym je postawię."])

    def test_pogrubienie_na_srodku_nie_peka(self):
        page = Strona().srodek("<b>ANEKSY</b>", 300, size=40).odstep(100)
        page.srodek("LIST <b>OJCA ŚWIĘTEGO JANA PAWŁA II</b>", 700, size=20).odstep(100).srodek("Drobny druk", 200, size=20)
        self.assertEqual(page.bloki()[1], '<p class="center"><strong>LIST OJCA ŚWIĘTEGO JANA PAWŁA II</strong></p>')

    def test_tytul_i_podtytul_innej_wielkosci(self):
        page = Strona().srodek("ARNAUD DE LASSUS", 400, size=24, dy=60).srodek("SEKRET MATKI BOŻEJ", 600, size=27, dy=45)
        page.srodek("Z LA SALETTE", 500, size=28, dy=60).srodek("O CZASACH OSTATECZNYCH", 450, size=24)
        self.assertEqual(page.bloki(), ["### ARNAUD DE LASSUS", "### SEKRET MATKI BOŻEJ Z LA SALETTE", "### O CZASACH OSTATECZNYCH"])

    def test_zrodla_w_srodtytule(self):
        page = Strona().akapit(*TEKST).odstep().srodek("<b>Źródła informacji o życiu</b>", 400).odstep().akapit(*TEKST)
        self.assertEqual(page.bloki()[1], "#### Źródła informacji o życiu")

    def test_strona_tytulowa(self):
        page = (Strona().srodek("ARNAUD DE LASSUS", 350, size=22).odstep(90).srodek("<b>SEKRET MATKI BOŻEJ</b>", 500, size=22)
                .srodek("<b>Z LA SALETTE</b>", 330, size=22).odstep(200).srodek("WYDANIE DRUGIE", 260, size=15)
                .odstep(400).srodek("FUNDACJA POMOCY ANTYK", 390, size=15).srodek("Warszawa 2000", 200, size=15))
        self.assertEqual(page.bloki(), [
            "### ARNAUD DE LASSUS", "### SEKRET MATKI BOŻEJ Z LA SALETTE", '<p class="center">WYDANIE DRUGIE</p>',
            '<p class="center">FUNDACJA POMOCY ANTYK<br/>Warszawa 2000</p>'])

    def test_data_i_podpis(self):
        page = Strona().akapit(*TEKST).akapit(*TEKST).odstep()
        y = page.y
        page.wiersz("<i>Lecce, 15 listopada 1879</i>", L, L + 330)
        page.y = y
        page.wiersz("<i>Salvatore Luigi</i>", R - 220, R)
        page.wiersz("<i>Biskup Lecce</i>", R - 190, R)
        self.assertEqual(page.bloki()[2:], ["*Lecce, 15 listopada 1879*",
                                            '<p class="right"><em>Salvatore Luigi<br/>Biskup Lecce</em></p>'])

    def test_blok_wciety_z_obu_stron_to_akapit(self):
        page = Strona().akapit(*TEKST)
        for k, text in enumerate(TEKST):
            page.wiersz(text, L + 90, R - 90 if k < 2 else L + 400)
        self.assertEqual(page.akapit(*TEKST).bloki(), [" ".join(TEKST)] * 3)

    def test_pojedynczy_wciety_wiersz_to_akapit(self):
        page = Strona().akapit(*TEKST).wiersz("Tak rzekła Maryja do dzieci na wzgórzu w ów dzień.", L + 60, R - 55).akapit(*TEKST)
        self.assertEqual(page.bloki()[1], "Tak rzekła Maryja do dzieci na wzgórzu w ów dzień.")

    def test_lista_adresow(self):
        rows = ["Warszawa, ul. Lipowa 2, tel. 12", "Gdańsk, ul. Długa 6", "Łódź, ul. Krótka 34, tel. 9"]
        page = Strona().akapit(*TEKST).akapit(*TEKST).odstep()
        for text in rows:
            page.wiersz(text, x1=L + 16 * len(text))
        self.assertEqual(page.bloki()[2:], rows)

    def test_myslnik_bez_odstepu(self):
        """Model gubi odstęp po myślniku listy. Od łącznika nie zaczyna się żaden wiersz."""
        page = Strona().akapit(*TEKST, "powierzając dzieciom:", last=300).wiersz("-obojgu orędzie do ogłoszenia,", L + 40, L + 600)
        page.wiersz("–<b>Melanii</b> regułę nowego zakonu.", L + 40, L + 640).akapit(*TEKST)
        self.assertEqual(page.bloki()[1:3], ["- obojgu orędzie do ogłoszenia,", "– **Melanii** regułę nowego zakonu."])

    def test_lista_malymi_literami(self):
        page = Strona().akapit(*TEKST).akapit(*TEKST)
        for text in ("fakt objawienia;", "osobowość Melanii;", "końcowe wnioski."):
            page.wiersz(text, x1=L + 220)
        self.assertEqual(page.bloki()[2:], ["fakt objawienia;", "osobowość Melanii;", "końcowe wnioski."])

    def test_dwa_wiersze_na_srodku_z_przeniesieniem(self):
        page = (Strona().akapit(*TEKST).odstep().wiersz("(Dosłowny przedruk z: <i>La Salette. Posłaniec Matki Bożej Sa-</i>")
                .srodek("<i>letyńskiej</i>, nr 5/1996.)", 260).odstep().akapit(*TEKST))
        self.assertEqual(ocr_text.resolve_breaks(page.bloki()[1]), '<p class="center">(Dosłowny przedruk z: '
                         '<em>La Salette. Posłaniec Matki Bożej Saletyńskiej</em>, nr 5/1996.)</p>')

    def test_urwana_ramka_nie_dzieli_zdania(self):
        page = Strona().akapit(*TEKST)
        page.items[-2] = (*page.items[-2][:3], R - 200, page.items[-2][4])
        self.assertEqual(page.akapit(*TEKST).bloki(), [" ".join(TEKST)] * 2)

    def test_odstep_konczy_akapit(self):
        page = Strona().akapit(TEKST[0], TEKST[1], "stronę wzgórza, które widać stąd.", last=R - L).odstep()
        page.wiersz("Zupełnie inny akapit bez wcięcia na początku i wcale").wiersz("nie krótki.", x1=L + 150)
        self.assertEqual(len(page.bloki()), 2)


class NumeryStron(unittest.TestCase):
    def test_numer_pod_tekstem(self):
        for number in ("19", "- 19 -", "—19—"):
            page = Strona(900).akapit(*TEKST).odstep(60).srodek(number, 30)
            self.assertEqual(page.bloki(), [" ".join(TEKST)], number)

    def test_numer_tuz_pod_tekstem(self):
        """Na środku nie stoi koniec akapitu. Przy lewym marginesie może, więc rozstrzyga cała książka."""
        self.assertEqual(Strona(900).akapit(*TEKST).srodek("<i>19</i>", 30).bloki(), [" ".join(TEKST)])
        self.assertEqual(Strona(900).akapit(*TEKST).wiersz("19", x1=L + 30).bloki(), [" ".join(TEKST), "19"])

    def test_pochyly_numer_pod_nota(self):
        page = Strona(900).akapit(*TEKST).akapit(*TEKST)
        rule = page.y
        page.odstep(20).wiersz("1 Nota pierwsza, dość długa, żeby wypełnić").wiersz("dwa wiersze.", x1=L + 200)
        page.srodek("<i>39</i>", 30)
        self.assertEqual(page.bloki([(rule, '<hr class="footnote-sep"/>')])[-1],
                         '<p class="footnote"><sup>1</sup> Nota pierwsza, dość długa, żeby wypełnić dwa wiersze.</p>')

    def test_numery_w_calej_ksiazce(self):
        page = "Treść strony, która się kończy.\n\n{}"
        pages = [page.format(n) for n in (7, 8, 9)]
        self.assertEqual(ocr_text.remove_page_numbers(pages), (["Treść strony, która się kończy."] * 3, 3))
        shifted = [page.format(n) if n else "Tekst bez numeru." for n in (7, 8, 9, 0, 0, 10, 11, 12)]
        self.assertEqual(ocr_text.remove_page_numbers(shifted)[1], 6)
        top = [f"{n}\n\nTreść strony." for n in ("- 7 -", "8", "<div>9</div>")]
        self.assertEqual(ocr_text.remove_page_numbers(top)[0], ["Treść strony."] * 3)

    def test_numer_nad_i_pod_przypisami(self):
        notes = '<hr class="footnote-sep"/>\n\n<p class="footnote"><sup>1</sup> Nota.</p>'
        for text in ("Treść.\n\n{}\n\n" + notes, "Treść.\n\n" + notes + '\n\n<p class="footnote">{}</p>'):
            pages, count = ocr_text.remove_page_numbers([text.format(n) for n in (7, 8, 9)])
            self.assertEqual((pages, count), (["Treść.\n\n" + notes] * 3, 3))

    def test_liczby_z_tresci_zostaja(self):
        for pages in (["Wynik.\n\n12", "Wynik.\n\n40", "Wynik.\n\n7"], ["A\n\n1", "B\n\n2"], ["1846", "1847", "1848"],
                      ["Tekst 7", "Tekst 8", "Tekst 9"], ["# 1", "# 2", "# 3"]):
            self.assertEqual(ocr_text.remove_page_numbers(pages), (pages, 0))


if __name__ == "__main__":
    unittest.main()
