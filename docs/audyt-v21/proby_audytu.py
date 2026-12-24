"""Próby z audytu v21. Każda porównuje obserwację z oczekiwanym wynikiem.

Uruchomienie w katalogu głównym (wystarcza środowisko z tests/requirements.txt):
    python -B -X utf8 docs/audyt-v21/proby_audytu.py
Z prawdziwym modelem (środowisko z requirements_cpu.txt, pobiera modele):
    python -B -X utf8 docs/audyt-v21/proby_audytu.py --ocr
Kod wyjścia 1 oznacza, że co najmniej jedna próba wykazuje błąd.
"""
import contextlib
import io
import os
from pathlib import Path
import re
import sys
import tempfile
from unittest.mock import patch
import warnings
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import ocr_menu as menu
import ocr_silnik as e
import ocr_text as t

SEP = '<hr class="footnote-sep"/>'
H = 2526  # wysokość strony około 30 cm przy skali 3.0 (tryb CPU)
wyniki = []


def proba(kod, opis, jest, ma_byc):
    ok = jest == ma_byc
    wyniki.append(ok)
    print(f"[{'zgodne' if ok else 'BŁĄD'}] {kod} {opis}\n    jest:   {jest!r}\n    ma być: {ma_byc!r}")


def czcionka(px):
    for path in (Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / "times.ttf",
                 Path("/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf")):
        if path.is_file():
            return ImageFont.truetype(str(path), px)
    return None


def cicho(fn, *args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()), warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return fn(*args, **kwargs)


def strzalki():
    font = czcionka(36)  # 12 pt przy skali 3.0
    if font is None:
        print("[pominięto] K1 brak Times New Roman / Liberation Serif")
        return
    im = Image.new("RGB", (1300, 600), "white")
    for k in range(4):
        ImageDraw.Draw(im).text((120, 100 + k * 110), "cele i zadania", 0, font=font)
    znalezione = e.detect_standalone_arrows(cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2BGR))
    proba("K1", "Spójnik „i” (Times 12 pt) uznany za strzałkę, 4 wystąpienia", len(znalezione), 0)


class Model:
    """Atrapa odczytująca wyłącznie czarny pasek zastępujący tekst."""
    def predict(self, im):
        if (np.asarray(im)[200:300] < 100).sum() < 3000:
            return []
        return [{"rec_texts": ["Tekst."], "rec_polys": [[[50, 250], [400, 250], [400, 277], [50, 277]]]}]


def ksiazka(work):
    def strona(rodzaj):
        im = Image.new("RGB", (600, 800), "white")
        d = ImageDraw.Draw(im)
        if rodzaj == "tekst":
            d.rectangle((40, 70, 300, 95), fill="black")
        else:
            for x, y in ((70, 400), (210, 520), (330, 610), (480, 450), (150, 700), (500, 720)):
                d.rectangle((x, y, x + 1, y + 1), fill=(90, 90, 90))
        return im
    pdf = work / "ksiazka.pdf"
    strona("tekst").save(pdf, "PDF", save_all=True, resolution=72,
                         append_images=[strona("kurz"), strona("tekst")])
    try:
        with patch.object(e, "load_ppocr_pipeline", return_value=Model()):
            cicho(e.run_ocr_job, pdf, work / "ksiazka.md", "cpu", use_dict=False)
    except RuntimeError:
        pass
    proba("K2", "Książka z pustą stroną z kurzem. Czy powstał wynik?", (work / "ksiazka.md").exists(), True)


def dywizy(c, work):
    def gotowe(*pages):
        """Pełny skład książki od surowych stron do pliku Markdown."""
        cicho(e.finalize, list(pages), work / "d.md", c, True, "bottom", "T", "", work)
        return (work / "d.md").read_text(encoding="utf-8")
    pary = [("pro-", "ces"), ("po-", "woli"), ("no-", "wy"), ("podstawo-", "we"), ("Pod-", "stawa"),
            ("Bielsko-", "Biała"), ("przełożony-", "podwładny")]
    proba("W1a", "Przeniesienia w obrębie strony",
          [gotowe(e.assemble_page_markdown([(300, 100, "Tu " + a), (342, 100, b + " dalej.")], H))[3:-8] for a, b in pary],
          ["proces", "powoli", "nowy", "podstawowe", "Podstawa", "Bielsko-Biała", "przełożony-podwładny"])
    pary = [("dy-", "rektor"), ("cza-", "sem"), ("współdziała-", "nie")]
    proba("W1b", "Przeniesienia między stronami", [gotowe("Tu " + a, b + " dalej.")[3:-8] for a, b in pary],
          ["dyrektor", "czasem", "współdziałanie"])
    proba("W3", "Wyraz przeniesiony ze strony, na której jest przypis",
          "organizacji pracy" in gotowe(f"Zdanie o organiza-\n\n{SEP}\n\n1 Nota.", "cji pracy."), True)
    proba("M4", "Polecenia LaTeX z trybu VL", c.correct_markdown(r"$\frac{a}{b} \left( x \right)$")[0],
          r"$\frac{a}{b} \left( x \right)$")
    proba("M5", "Korekta wyrazu z przyklejonym numerem przypisu", c.correct_markdown("przelożony1")[0], "przełożony1")


def sklad():
    spis = [("Wstęp", "7"), ("Rozdział 1", "15"), ("Rozdział 2", "48")]
    items = [x for i, (a, b) in enumerate(spis) for x in ((400 + i * 50, 100, a), (400 + i * 50, 1500, b))]
    proba("W2a", "Spis treści. Numery stron przy tytułach",
          e.assemble_page_markdown(items, H).split(), "Wstęp 7 Rozdział 1 15 Rozdział 2 48".split())
    items = [(300 + i * 40, 100, f"w{i}") for i in range(12)] + [(420, 950, "w3b"), (620, 950, "w8b")]
    proba("W2b", "Jedna kolumna, dwa wiersze rozcięte na dwie ramki", e.assemble_page_markdown(items, H).split(),
          "w0 w1 w2 w3 w3b w4 w5 w6 w7 w8 w8b w9 w10 w11".split())
    items = [(200 + i * 40, 100 + 0.0175 * i * 40, f"wiersz {i} tekstu") for i in range(50)]
    proba("M1", "Jeden akapit pochylony o 1°. Liczba akapitów", len(e.assemble_page_markdown(items, H).split("\n\n")), 1)
    proba("M2", "Dwie ramki w wierszu, różnica wysokości 0,2 px",
          e.assemble_page_markdown([(23.9, 500, "prawa"), (24.1, 10, "lewa")], H), "lewa prawa")
    page = e.assemble_page_markdown([(300, 100, "Tekst1."), (2200, 100, "1 Nota."), (2430, 880, "45")], H, [(2180, SEP)])
    proba("M3", "Numer strony pod przypisami. Treści not", [n for _, n in t.parse_notes(page.split(SEP)[1])], ["Nota."])


def tekst(work):
    clean = lambda s: e.heuristic_cleanup_markdown(s)[0]
    proba("W4a", "Nawias wewnątrz wyrazu", clean("(nie)pewność i (współ)autor"), "(nie)pewność i (współ)autor")
    proba("W4b", "Cudzysłów »…«", clean("mówił »tak« i wyszedł"), "mówił »tak« i wyszedł")
    md = "# Rozdział 1\n\nTekst1.\n\n## Przypisy\n\n1 Nota.\n\n# Rozdział 2\n\nTreść."
    proba("W5", "Rozdział po sekcji „## Przypisy” pozostaje nagłówkiem",
          bool(re.search(r"(?m)^# Rozdział 2", e.process_document_footnotes([md])[0])), True)
    md, _ = e.process_document_footnotes([f"### WSTĘP1\n\nTekst.\n\n{SEP}\n\n1 Nota."])
    e.save_epub(md, work / "t.epub", "T")
    with zipfile.ZipFile(work / "t.epub") as z:
        nav = z.read("OEBPS/nav.xhtml").decode()
    proba("M6", "Kod HTML w spisie treści EPUB", "&lt;a class" in nav, False)
    heads = [f"### {'AUTOR' if i % 2 else 'TYTUŁ'}\n\nTekst {i}" for i in range(1, 12)]
    proba("M8", "Żywa pagina autor/tytuł na przemian. Pozostawione nagłówki",
          sum(p.startswith("###") for p in t.remove_running_heads(heads)), 2)
    program = work / "program"
    program.mkdir()
    for name in ("README.md", "VERSION"):
        (program / name).write_bytes((ROOT / name).read_bytes())
    out = io.StringIO()
    with contextlib.redirect_stdout(out), patch("builtins.input", side_effect=["4", "q"]), \
            contextlib.suppress(menu.Cancelled):
        menu.prepare("auto", None, program, e)
    proba("M7", "Korekta w świeżym folderze. README.md wybrany bez pytania",
          bool(re.search(r"Plik MD\s+README\.md", out.getvalue())), False)


def prawdziwy_ocr(work):
    font = czcionka(36)
    if font is None:
        print("[pominięto] K1 z modelem, brak czcionki")
        return
    im = Image.new("RGB", (1300, 520), "white")
    wiersze = ["Kierownik zna cele i zadania zespołu.", "Tom I omawia wiedzę i praktykę.",
               "Ludzie i pieniądze to środki firmy."]
    for i, line in enumerate(wiersze):
        ImageDraw.Draw(im).text((120, 150 + i * 56), line, 0, font=font)
    pdf = work / "ocr.pdf"
    im.save(pdf, "PDF", resolution=216)
    cicho(e.run_ocr_job, pdf, work / "ocr.md", "cpu", threads=4)
    proba("K1", "PaddleOCR na CPU, wydruk Times 12 pt", (work / "ocr.md").read_text(encoding="utf-8").strip(),
          " ".join(wiersze))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="ocr-audyt-") as temp:
        folder = Path(temp)
        if "--ocr" in sys.argv:
            prawdziwy_ocr(folder)
        else:
            corrector = cicho(e.load_polish_corrector, ROOT)
            corrector.frozen = True
            strzalki()
            ksiazka(folder)
            dywizy(corrector, folder)
            sklad()
            tekst(folder)
    print(f"\nPróby z błędem: {wyniki.count(False)} z {len(wyniki)}")
    sys.exit(1 if False in wyniki else 0)
