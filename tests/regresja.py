"""Regresje z audytu v18. Opis prób w docs/POPRAWKI-v19.md."""
import contextlib
import io
import json
import os
from pathlib import Path
import re
import hashlib
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch
import xml.etree.ElementTree as ET
import zipfile

results = []


def check(code, name, actual, expected):
    results.append(dict(id=code, proba=name, zaobserwowano=actual,
                        cel=expected, zgodne=actual == expected))


def reference(m, dataset):
    for item in dataset["cases"]:
        v = item["input"]
        op = item["operation"]
        lex = set(v.get("lexicon", []))
        c = ocr_slownik.PolishOCRCorrector(lex.__contains__)
        if op == "heuristics":
            value = m.heuristic_cleanup_markdown(v["text"])[0]
        elif op == "dictionary":
            value = c.correct_markdown(v["text"])[0]
        elif op == "corpus":
            c.prepare_corpus(v["pages"])
            value = [c.correct_markdown(t)[0] for i, t in enumerate(v["pages"], 1)
                     if i not in v["cachedPages"]][-1]
        elif op == "callout":
            raw = m.ocr_text.inject(v["text"], v["footnoteNumber"], 1)[0]
            value = re.sub(r'<a class="fn-ref"[^>]*><sup>(\d+)</sup></a>', r'[\1]', raw)
        elif op == "reimport":
            raw = m.ocr_text.strip_links(v["markdown"])
            s, n = m.ocr_text.footnotes([raw], v["mode"])
            value = dict(bodyFragments=[w for w in ["Pierwszy tekst", "Drugi tekst"] if w in s],
                         linked=n, notes=s.count('class="footnote-body"'), returns=s.count('class="fn-back"'))
        elif op == "assembly":
            blocks = [(v["separatorY"], '<hr class="footnote-sep"/>')] if v["separatorY"] else []
            value = v["search"] in m.assemble_page_markdown(v["itemsYxt"], v["height"], blocks)
        elif op == "join":
            value = m.unwrap_cross_page_paragraphs(v["pages"])
        elif op == "typography":
            value = m.apply_polish_html_typography(v["html"])
        elif op == "quotePlacement":
            value = ocr_uklad._insert_opening_quote_at_rel_x(v["text"], v["relativeX"])[0]
        else:
            raise ValueError(op)
        check(item["id"], item["reason"], value, item["expected"])


def text_tests(m):
    sep = '\n\n<hr class="footnote-sep"/>\n\n'
    two = "Słowo1. Drugi1." + sep + "1 Pierwsza.\n\n1 Druga."
    body, count = m.ocr_text.footnotes([two])
    check("F07", "Dwa indeksy 1 w jednej sekcji. Liczba linków zagnieżdżonych",
          len(re.findall(r'<a [^>]+><a ', body)), 0)
    notes = m.ocr_text.parse_notes('<p class="footnote"><sup>1</sup> Alfa</p>\n\n2 Beta')
    check("F08", "Blok mieszany HTML i surowy tekst. Zachowane numery", [n for n, _ in notes], ["1", "2"])
    body, _ = m.ocr_text.footnotes(["Słowo6." + sep + "16 Nota A\n\n6 Nota B"])
    check("F09", "Występują noty 16 i 6. Jedno dokładne odwołanie do 6",
          re.findall(r"<sup>(\d+)</sup>", body), ["6"])
    body, _ = m.ocr_text.footnotes(["Temat1." + sep + "1 Wyjaśnienie."], "end")
    rerun, n = m.ocr_text.footnotes([body], "end")
    check("F10", "Powtórne przetworzenie prostej sekcji końcowej", [rerun == body, n], [True, 1])
    check("S05", "Dwie kolumny. Oczekiwany porządek A, B, C, D przy czytaniu kolumnami",
          m.assemble_page_markdown([(200, 30, "A"), (200, 400, "C"), (240, 30, "B"),
                                    (240, 400, "D")], 1000).split(), list("ABCD"))
    check("S06", "Pusta strona pomiędzy dwoma urywkami", m.unwrap_cross_page_paragraphs(
        ["opis", "", "dalszy"]), ["opis", "", "dalszy"])
    check("S07", "Dywiz w komórce", [m.ocr_text.resolve_breaks(s) for s in ocr_uklad.format_cell_lines([(10, 5, "biało-"), (50, 5, "czerwony")])],
          ["biało-czerwony"])
    check("H07", "Zachowanie listy Markdown przy korekcie tekstu",
          m.heuristic_cleanup_markdown("- element")[0], "- element")
    check("H08", "Zachowanie dosłownej treści w bloku kodu Markdown",
          m.heuristic_cleanup_markdown("~~~\ntepiej  jest\n~~~")[0], "~~~\ntepiej  jest\n~~~")
    check("H09", "Nienaruszony odstęp wymuszający złamanie wiersza w Markdown",
          m.heuristic_cleanup_markdown("Wers  \nDrugi")[0], "Wers  \nDrugi")
    check("Q02", "Podwójny przecinek tuż przy słowie, tylko funkcja wstawiania",
          ocr_uklad._insert_opening_quote_at_rel_x(",,tekst”", 0.25)[0], "„tekst”")


def dictionaries(m, folder, work):
    local = work / "slownik_pl"
    local.mkdir()
    for filename in ["pl_PL.dic", "pl_PL.aff", "wlasny_slownik.txt"]:
        shutil.copyfile(folder / "slownik_pl" / filename, local / filename)
    own = (local / "wlasny_slownik.txt").read_text(encoding="utf-8-sig").splitlines()
    dic = (local / "pl_PL.dic").read_text(encoding="iso-8859-2").splitlines()
    check("D07", "Liczba wierszy danych DIC a deklaracja w pierwszym wierszu", len(dic) - 1, int(dic[0]))
    stream = io.StringIO()
    with contextlib.redirect_stdout(stream), patch.object(ocr_slownik, "download_sjp_odm", return_value=False) as sjp:
        c = m.load_polish_corrector(work)
    check("D08", "Próba pobrania brakującego SJP przy ładowaniu lokalnym, bez wywołania sieci",
          sjp.call_count, 0)
    check("D09", "Faktyczna aktywacja lokalnej pary Hunspell", "LibreOffice pl_PL" in c.source_name, True)
    check("D10", "Liczba unikalnych haseł w komunikacie o słowniku własnym",
          int(re.search(r"\((\d+) haseł\)", c.source_name)[1]), len(set(own)))
    changed = [w for w in own if c.correct_markdown(w)[0] != w]
    check("D11", "Własne hasła zmienione w teście z dostarczonym Hunspellem, bez SJP", changed, [])
    check("D12", "Słownik z repozytorium i korekta jednego przykładu z instrukcji",
          c.correct_markdown("rozwiazanje")[0], "rozwiązanie")
    return c


def vision(m):
    import numpy as np
    import cv2
    from PIL import Image, ImageDraw, ImageFont

    def blank():
        return np.full((1200, 900, 3), 255, np.uint8)

    a = blank()
    a[170, 170] = 0
    a[120, 120] = 0
    a[123:139, 120:123] = 0
    clean = m.preprocess_for_ocr(a)
    check("V01", "Izolowany piksel i bliska kropka", [int(clean[170, 170, 0]), int(clean[120, 120, 0])], [255, 0])
    a = blank()
    for x in [80, 320, 560, 800]:
        cv2.line(a, (x, 390 if x == 320 else 240), (x, 690), (0, 0, 0), 2)
    for y in [240, 390, 540, 690]:
        cv2.line(a, (80, y), (560 if y == 540 else 800, y), (0, 0, 0), 2)
    tabs = m.detect_tables_with_cells(a)
    summary = [[t["n_rows"], t["n_cols"], len(t["cells"]),
                [[c["r"], c["c"], c["rowspan"], c["colspan"]] for c in t["cells"]
                 if c["rowspan"] > 1 or c["colspan"] > 1]] for t in tabs]
    check("V02", "Sztuczna siatka 3 × 3, dwa scalenia", summary, [[3, 3, 7, [[0, 0, 1, 2], [1, 2, 2, 1]]]])
    rot = cv2.warpAffine(a, cv2.getRotationMatrix2D((450, 600), 5, 1), (900, 1200),
                         borderValue=(255, 255, 255))
    check("V03", "Ta sama tabela po obrocie o 5 stopni, wymiary siatki",
          [[t["n_rows"], t["n_cols"]] for t in m.detect_tables_with_cells(rot)], [[3, 3]])
    for idx, (kind, first, last) in enumerate([("tl_br", 1, 118), ("bl_tr", 118, 1)], 4):
        crop = blank()[:120, :240].copy()
        cv2.line(crop, (1, first), (238, last), (0, 0, 0), 2)
        diag = ocr_obraz.detect_diagonal_split(crop)
        check("V%02d" % idx, "Przekątna " + kind, diag[0] if diag else None, kind)
    a = blank()
    cv2.line(a, (80, 890), (310, 890), (0, 0, 0), 2)
    check("V06", "Kreska bez treści poniżej", len(m.detect_footnote_rules(a)), 0)
    cv2.putText(a, "1. Nota", (80, 950), 0, 0.9, (0, 0, 0), 2)
    check("V07", "Kreska z treścią poniżej", len(m.detect_footnote_rules(a)), 1)
    check("V08", "Pominięcie kreski zamaskowanej obszarem tabeli",
          len(m.detect_footnote_rules(a, [(60, 850, 360, 990)])), 0)
    a = blank()
    cv2.arrowedLine(a, (140, 380), (300, 380), (0, 0, 0), 2, tipLength=0.07)
    cv2.arrowedLine(a, (460, 450), (460, 510), (0, 0, 0), 2, tipLength=0.18)
    check("V09", "Dwie strzałki poza tabelą", [z[2] for z in m.detect_standalone_arrows(a)], ["———→", "↓"])
    box = [[12, 31], [110, 31], [110, 48], [12, 48]]
    sample = [{"rec_texts": ["tekst"], "rec_polys": [box]}]
    check("V10", "Lista współrzędnych wejściowych", [list(t) for t in m.extract_lines_with_boxes(sample)],
          [[31, 12, 48, 110, "tekst"]])
    sample[0]["rec_polys"] = np.array([box])
    for n, proc in enumerate([m.extract_lines_from_result, m.extract_lines_with_boxes], 11):
        try:
            state = len(proc(sample))
        except ValueError as exc:
            state = type(exc).__name__ + " " + str(exc)
        check(f"V{n}", "Tablica NumPy w rec_polys, " + proc.__name__, state, 1)
    fallback = m.extract_lines_with_boxes([{"rec_texts": ["tekst"]}])
    check("V13", "Brak ramki. Czy przydzielono współrzędne bez oznaczenia braku danych?",
          bool(fallback and None not in fallback[0][:4]), False)

    fontpath = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / "times.ttf"
    if not fontpath.exists():
        return None
    font = ImageFont.truetype(str(fontpath), 36)
    target = "„nastawienia na pracownika” dotyczące"
    im = Image.new("L", (800, 95), 255)
    ImageDraw.Draw(im).text((40, 10), target, fill=0, font=font)
    gray = np.array(im)
    for idx, drop in enumerate([0, 6], 3):
        tmp = cv2.warpAffine(gray, np.float32([[1, 0, 0], [drop / 800, 1, 0]]), (800, 95), borderValue=255)
        x, y, w, h = cv2.boundingRect((tmp < 150).astype("uint8"))
        boxes = [(y, x, y + h, x + w, target[1:])]
        restored = m.restore_visual_opening_quotes(cv2.cvtColor(tmp, cv2.COLOR_GRAY2BGR), boxes)
        check(f"Q0{idx}", f"Times New Roman 36 px, opadanie o {drop} px na 800 px, ramka syntetyczna",
              restored[0][2], target)
    return hashlib.sha256(fontpath.read_bytes()).hexdigest()


def exports(m, work):
    def make(md):
        dst = work / "test.epub"
        m.save_epub(md, dst, "Próba & zapis", "A. B.")
        with zipfile.ZipFile(dst) as z:
            member = z.infolist()[0]
            contents = {p: z.read(p) if "/images/" in p else z.read(p).decode("utf-8") for p in z.namelist()}
            mime = [member.filename, member.compress_type, contents[member.filename], z.testzip()]
        return contents, mime

    text, _ = m.ocr_text.footnotes(
        ['## Rozdział\n\nTekst1.\n\n<hr class="footnote-sep"/>\n\n1 Objaśnienie.'], "end")
    out, mime = make(text)
    check("E01", "Mimetype na początku, bez kompresji, kontrola CRC",
          mime, ["mimetype", 0, "application/epub+zip", None])
    bad = []
    for path in out:
        if path.endswith((".xml", ".xhtml", ".opf", ".ncx")):
            try:
                ET.fromstring(out[path])
            except ET.ParseError:
                bad.append(path)
    check("E02", "Błędy składni plików XML w prostej książce", bad, [])
    check("E03", "Prawidłowe względne odsyłacze między sekcjami",
          ['href="sec_0002.xhtml#fn-1"' in out["OEBPS/sec_0001.xhtml"],
           'href="sec_0001.xhtml#fnref-1"' in out["OEBPS/sec_0002.xhtml"]], [True, True])
    check("E04", "Deklaracja wersji pakietu z NCX",
          [ET.fromstring(out["OEBPS/content.opf"]).get("version"), "OEBPS/toc.ncx" in out], ["3.0", True])
    from PIL import Image
    Image.new("RGB", (32, 24), "gray").save(work / "rys.png")
    out, _ = make("## Tytuł\n\n![Rysunek](rys.png)")
    img = ET.fromstring(out["OEBPS/sec_0001.xhtml"]).find(".//{*}img")
    src = img.get("src") if img is not None else ""
    check("E05", "Odwołanie do ilustracji i poprawne bajty obrazu w EPUB",
          [bool(src), out.get("OEBPS/" + src) == (work / "rys.png").read_bytes()], [True, True])
    out, _ = make("# Część\n\n## Rozdział\n\n### Podrozdział\n\nTekst.")
    nav = ET.fromstring(out["OEBPS/nav.xhtml"])
    check("E06", "Liczba pozycji nawigacji z trzech nagłówków",
          len(nav.findall(".//{*}a")), 3)
    out, _ = make("## Wstęp\n\n~~~\n# tekst w kodzie\n~~~\n")
    check("E07", "Liczba sekcji przy znaku # w bloku kodu",
          len([p for p in out if p.startswith("OEBPS/sec_")]), 1)
    out, _ = make('## Wstęp\n\n<p>Niepełne <b>formatowanie</p>')
    check("E08", "Czy po awaryjnej konwersji zachowano nagłówek XHTML?",
          "<h2" in out["OEBPS/sec_0001.xhtml"], True)
    out, _ = make('## Wstęp\n\n<svg xmlns="http://www.w3.org/2000/svg"><line x1="0" x2="1"/></svg>')
    sec = ET.fromstring(out["OEBPS/content.opf"]).find('.//{*}item[@id="s0001"]')
    check("E09", "SVG obecne w XHTML oraz oznaczone w manifeście",
          ["<svg" in out["OEBPS/sec_0001.xhtml"], "svg" in sec.get("properties", "").split()], [True, True])
    m.save_printable_html(text, work / "test.html", "A & B")
    doc = (work / "test.html").read_text(encoding="utf-8")
    check("E10", "HTML do druku, format A5 i lokalny link", ["A5" in doc, 'href="#fn-1"' in doc], [True, True])


def job_tests(m, work, corrector):
    from PIL import Image, ImageDraw

    def fakepdf(dst, label):
        im = Image.new("RGB", (240, 320), "white")
        ImageDraw.Draw(im).text((40, 100), label, fill="black")
        im.save(dst, format="PDF", resolution=72.0)

    class Pipeline:
        def __init__(self, value):
            self.calls = 0
            self.value = value

        def predict(self, im):
            self.calls += 1
            if not self.value:
                return []
            return [{"rec_texts": [self.value], "rec_polys": [[[50, 250], [400, 250], [400, 277], [50, 277]]]}]

    a, b = work / "pierwszy.pdf", work / "drugi.pdf"
    fakepdf(a, "Książka Alfa")
    fakepdf(b, "Książka Beta")

    def run(pdf, stem, word, **kwargs):
        dst = work / (stem + ".md")
        model = Pipeline(word)
        buf = io.StringIO()
        with patch.object(m, "load_ppocr_pipeline", return_value=model), contextlib.redirect_stdout(buf):
            m.run_ocr_job(pdf, dst, "cpu", use_dict=False, **kwargs)
        return model.calls, dst.read_text(encoding="utf-8").strip(), buf.getvalue()

    calls, text, logs = run(a, "test_cpu_str_1", "Książka Alfa")
    check("J01", "Pierwsze wykonanie. Liczba wywołań modelu i treść", [calls, text], [1, "Książka Alfa"])
    calls, text, _ = run(a, "test_cpu_str_1", "Książka Alfa")
    check("J02", "Wznowienie bez zmian", [calls, text], [0, "Książka Alfa"])
    calls, text, _ = run(b, "test_cpu_str_1", "Książka Beta")
    check("J03", "Drugi PDF w tym samym katalogu testowym", [calls, text], [1, "Książka Beta"])
    run(a, "ponownie", "Alfa")
    fakepdf(a, "Zmieniony PDF")
    calls, text, _ = run(a, "ponownie", "Nowy tekst")
    check("J04", "Zmieniona zawartość PDF pod tą samą nazwą", [calls, text], [1, "Nowy tekst"])
    partial = max((work / "ponownie_robocze").rglob("str_0001.json"), key=lambda p: p.stat().st_mtime_ns)
    partial.write_text("Począ", encoding="utf-8")
    calls, text, _ = run(a, "ponownie", "Początek opisu")
    check("J05", "Częściowy zapis po przerwaniu", [calls, text], [1, "Początek opisu"])
    try:
        run(a, "pusta", "")
    except RuntimeError as err:
        assert "Nie odczytano stron" in str(err)
    calls, text, _ = run(a, "pusta", "Rozpoznana strona")
    check("J06", "Brak tekstu w pierwszym odczycie niepustej strony i ponowienie",
          [calls, text], [1, "Rozpoznana strona"])
    for code, stem, opts in [("J07", "zakres", dict(start_page=154, end_page=154)), ("J08", "zero", dict(end_page=0))]:
        try:
            run(a, stem, "poza", **opts)
            rejected = False
        except ValueError:
            rejected = True
        check(code, "Błędny zakres odrzucony przed publikacją", rejected and not (work / (stem+".epub")).exists(), True)
    with zipfile.ZipFile(work / "ponownie.epub") as z:
        opf = ET.fromstring(z.read("OEBPS/content.opf"))
        check("J09", "Obcy domyślny autor w metadanych testowego PDF", opf.findtext(".//{*}creator"), None)

    class Vl:
        def predict(self, image):
            return [self]

        def save_to_markdown(self, save_path):
            (Path(save_path) / "new.md").write_text("Nowy tekst.", encoding="utf-8")

    stale = work / "vl_robocze" / "tmp_png" / "out_0001"
    stale.mkdir(parents=True)
    (stale / "old.md").write_text("Stary tekst.", encoding="utf-8")
    with patch.object(m, "load_vl_pipeline", return_value=Vl()), patch.object(m, "check_paddle_gpu", return_value="cpu"), \
         patch.object(m, "free_gpu_cache"), contextlib.redirect_stdout(io.StringIO()):
        m.run_ocr_job(b, work / "vl.md", "vl", use_dict=False)
    check("J10", "Pozostałość po poprzednim przebiegu VL", (work / "vl.md").read_text(encoding="utf-8").strip(),
          "Nowy tekst.")

    with patch.object(m, "load_polish_corrector", return_value=corrector), contextlib.redirect_stdout(io.StringIO()):
        f = work / "korekta.md"
        f.write_text("tepiej", encoding="utf-8")
        with patch.object(sys, "argv", ["ocr_silnik.py", "--fix-file", str(f), "--no-dict", "--no-heuristics"]):
            m.main()
        check("J11", "Korekta po wyłączeniu słownika i reguł w CLI",
              (work / "korekta_popr.md").read_text(encoding="utf-8").strip(), "tepiej")
        fixture = next(i for i in DATA["cases"] if i["id"] == "F05")
        f.write_text(fixture["input"]["markdown"], encoding="utf-8")
        m.run_fix_existing_file(f, footnotes_mode="bottom")
        md = (work / "korekta_popr.md").read_text(encoding="utf-8")
        html = (work / "korekta_popr.html").read_text(encoding="utf-8")
        with zipfile.ZipFile(work / "korekta_popr.epub") as z:
            epub = " ".join(z.read(p).decode("utf-8") for p in z.namelist() if p.endswith(".xhtml"))
        check("J12", "Drugi akapit w wynikowych MD, HTML i EPUB po pełnej ścieżce korekty",
              ["Drugi tekst" in s for s in (md, html, epub)], [True, True, True])
        check("J13", "Niezmieniona treść pliku wejściowego przy zwykłej korekcie",
              f.read_text(encoding="utf-8") == fixture["input"]["markdown"], True)


def platform_tests(m, folder, work):
    gpus = [dict(name="GTX 1050 Ti", cc=6.1, vram_gb=4), dict(name="RTX 3060 Ti", cc=8.6, vram_gb=8)]
    check("P01", "Ryzen, karta 4 GB", m.classify_hardware("Ryzen", 16, 16, gpus[:1])["profile"], "GPU_LEGACY_USE_CPU")
    info = m.classify_hardware("CPU", 16, 16, gpus)
    check("P02", "Rekomendowana karta przy dwóch GPU", info["best_gpu"]["name"], "RTX 3060 Ti")
    cuda = SimpleNamespace(device_count=lambda: 2, get_device_properties=lambda i: SimpleNamespace(
        name=gpus[i]["name"], total_memory=gpus[i]["vram_gb"] * 1024**3))
    paddle = SimpleNamespace(device=SimpleNamespace(is_compiled_with_cuda=lambda: True, cuda=cuda))
    with patch.dict(sys.modules, {"paddle": paddle}), contextlib.redirect_stdout(io.StringIO()):
        check("P03", "Urządzenie wykonawcze zgodne z rekomendacją przy symulacji dwóch GPU",
              m.check_paddle_gpu(), "gpu:1")
    with patch.object(m, "load_polish_corrector", return_value=None), contextlib.redirect_stdout(io.StringIO()):
        with patch.object(sys, "argv", ["ocr_silnik.py", "--fix-file", str(work / "korekta.md")]):
            try:
                returned = m.main()
            except RuntimeError:
                returned = 1
        check("P04", "Brak słownika przy korekcie. Zwykły powrót z main bez wyjątku", returned is None, False)
    if os.name == "nt":
        with patch.object(m, "detect_nvidia_gpus", return_value=[]), contextlib.redirect_stdout(io.StringIO()):
            m.run_probe_and_write_bat(work / "probe.bat")
        check("P05", "Podwójne CR w zapisie próbnego BAT pod Windows",
              (work / "probe.bat").read_bytes().count(b"\r\r\n"), 0)
        empty = work / "pusty"
        empty.mkdir()
        for idx, name in enumerate(["POBIERZ_SLOWNIKI.bat", "POPRAW_SLOWNIKIEM.bat",
                                    "START_OCR_AUTO.bat", "AKTUALIZUJ_OCR.bat"], 6):
            # Sprawdzone skrypty w pustym folderze. Brak pliku silnika i środowisk.
            shutil.copyfile(folder / name, empty / name)
            proc = subprocess.run([os.environ["COMSPEC"], "/d", "/c", name], cwd=empty,
                                  stdin=subprocess.DEVNULL, capture_output=True, timeout=10)
            check(f"P{idx:02d}", name + " bez silnika lub środowiska. Zwrócono błąd procesu",
                  proc.returncode != 0, True)


def additional_tests(m, w):
    from PIL import Image
    im = Image.new("RGB", (240, 320), "white")
    pdf = w / "tom.pdf"
    im.save(pdf, "PDF", save_all=True, append_images=[im.copy()])

    class Pages:
        def __init__(self):
            self.texts = iter(["Karta pierwsza.", "Karta druga."])

        def predict(self, im):
            return [{"rec_texts": [next(self.texts)], "rec_polys": [[[30, 180], [150, 180], [150, 205], [30, 205]]]}]

    with patch.object(m, "load_ppocr_pipeline", return_value=Pages()), contextlib.redirect_stdout(io.StringIO()):
        dest = w / "tom.md"
        m.run_ocr_job(pdf, dest, "cpu", use_dict=False)
        old = dest.read_text(encoding="utf-8")
        check("J14", "Wynik pełnego przebiegu dwóch stron w kolejności",
              old.strip(), "Karta pierwsza.\n\nKarta druga.")
        m.run_ocr_job(pdf, dest, "cpu", use_dict=False, start_page=2, end_page=2)
        check("J15", "Pozostawiono pełny dokument po przetworzeniu samej drugiej strony z tą samą nazwą wyjścia",
              dest.read_text(encoding="utf-8") == old, True)

    # Wyłącznie nowo utworzona próbka jednorazowa z katalogu tymczasowego.
    disposable = w / "jednorazowy.pdf"
    im.save(disposable, format="PDF")
    old_bytes = disposable.read_bytes()
    with patch.object(m, "load_ppocr_pipeline", return_value=Pages()), contextlib.redirect_stdout(io.StringIO()):
        try:
            m.run_ocr_job(disposable, disposable, "cpu", use_dict=False)
        except (ValueError, OSError):
            pass
    check("J16", "Przy identycznych ścieżkach źródła i wyjścia zawartość próbnego PDF pozostała bez zmian",
          disposable.read_bytes() == old_bytes, True)

    class Broken:
        def predict(self, im):
            raise NotImplementedError("Próba ścieżki zgodności")

    loaders = []
    def load(device, threads):
        loaders.append(device)
        return Broken() if len(loaders) == 1 else Pages()

    with patch.object(m, "load_ppocr_pipeline", side_effect=load), \
            patch.object(m, "check_paddle_gpu", return_value="gpu:1"), contextlib.redirect_stdout(io.StringIO()):
        m.run_ocr_job(pdf, w / "turbo.md", "turbo", use_dict=False, end_page=1)
    record = json.loads(next((w / "turbo_robocze").rglob("str_0001.json")).read_text(encoding="utf-8"))
    check("J17", "Awaryjny odczyt na CPU z prawdziwym urządzeniem i stanem",
          [loaders, record["device"], record["state"]], [["gpu:1", "cpu"], "cpu", "fallback"])



def edge_tests(m, w):
    import cv2
    import numpy as np
    # Te testy uruchamiają kod integracji, ale kontrolują odpowiedzi sprzętu i usług.
    output = [SimpleNamespace(returncode=1, stdout=""),
              SimpleNamespace(returncode=0, stdout="NVIDIA GeForce RTX 3060 Ti, 8192\n")]
    with patch.object(m.shutil, "which", return_value="test-nvidia-smi"), \
         patch.object(m.subprocess, "run", side_effect=output):
        devices = m.detect_nvidia_gpus()
    check("P10", "Niepełny odczyt danych GPU, drugie zapytanie do symulowanego nvidia-smi",
          [devices[0]["name"], devices[0]["vram_gb"]], ["NVIDIA GeForce RTX 3060 Ti", 8.0])

    def simulated(**kw):
        if "device" in kw:
            raise TypeError("Symulacja braku danego argumentu")
        return kw

    with patch.dict(sys.modules, {"paddleocr": SimpleNamespace(PaddleOCR=simulated, PaddleOCRVL=simulated)}), \
         contextlib.redirect_stdout(io.StringIO()):
        for name, load in [("P11", lambda: m.load_ppocr_pipeline("gpu:1", 8)),
                           ("P12", lambda: m.load_vl_pipeline("gpu:1"))]:
            try:
                accepted = load().get("device") == "gpu:1"
            except TypeError:
                accepted = True  # odrzucenie niezgodnego adaptera zamiast cichej zmiany urządzenia
            check(name, "Zakaz cichej utraty wybranej karty", accepted, True)
    released = []
    pd = SimpleNamespace(device=SimpleNamespace(
        is_compiled_with_cuda=lambda: True, cuda=SimpleNamespace(empty_cache=lambda: released.append(True))))
    with patch.dict(sys.modules, {"paddle": pd}):
        m.free_gpu_cache()
    check("P13", "Wywołanie funkcji zwolnienia cache CUDA w symulacji", released, [True])

    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("odm.txt", "wyraz, wyrazu")
    page = io.BytesIO(b'<a href="sjp-odm-proba.zip">ok</a>')
    with patch("urllib.request.urlopen", side_effect=[page, io.BytesIO(archive.getvalue())]), \
         contextlib.redirect_stdout(io.StringIO()):
        downloaded = ocr_slownik.download_sjp_odm(w / "download")
    check("D13", "Przyjęcie maleńkiego pliku SJP, którego później nie załaduje korektor",
          downloaded, False)
    dummy = w / "niewlasciwy"
    dummy.mkdir()
    for name in ("pl_PL.dic", "pl_PL.aff"):
        (dummy / name).write_bytes(b"nieprawidlowy format\n" * 5500)
    with patch("urllib.request.urlopen", side_effect=OSError("offline")), contextlib.redirect_stdout(io.StringIO()):
        check("D14", "Czy kontrola rozmiaru uznała nieprawidłową parę słowników za gotową?",
              ocr_slownik.ensure_polish_dict_files(dummy), False)
        result = m.download_all_polish_dicts(w / "offline")
    check("D15", "Funkcja zbiorczego pobierania sygnalizuje błąd wywołującemu przy braku obu źródeł",
          result is False, True)
    a = np.full((130, 260, 3), 255, np.uint8)
    cv2.line(a, (3, 3), (256, 126), (0, 0, 0), 2)
    cv2.putText(a, "A", (170, 45), 0, 0.9, (0, 0, 0), 2)
    cv2.putText(a, "B", (35, 100), 0, 0.9, (0, 0, 0), 2)
    cell = dict(r=0, c=0, rowspan=1, colspan=1, bbox=(0, 0, 260, 130))
    table = dict(n_rows=1, n_cols=1, has_merges=False, cells=[cell])
    counter = []
    def ocr(image):
        counter.append(image.shape)
        return [{"rec_texts": ["Góra" if len(counter) == 1 else "Dół"], "rec_polys": []}]
    raw = m.ocr_table_to_markdown(a, table, ocr)
    check("V14", "Dwa przebiegi OCR komórki z ukośną linią, SVG i obie etykiety",
          [len(counter), "<svg" in raw, "Góra" in raw, "Dół" in raw], [2, True, True, True])
    check("S08", "Zachowanie poprawnego numeru przypisu 100 w składzie",
          "<sup>100</sup>" in m.assemble_page_markdown([(820, 40, "100 Treść noty.")],
          1000, [(790, '<hr class="footnote-sep"/>')]), True)
    check("H10", "Usunięcie przypadkowego dywizu przed wyrazem jest",
          m.heuristic_cleanup_markdown("natomiast-jest")[0], "natomiast jest")
    check("D16", "Przywrócenie początkowej wielkiej litery", ocr_slownik.apply_case_pattern("Laka", "łąka"), "Łąka")


if __name__ == "__main__":
    folder = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(folder))
    import ocr_obraz
    import ocr_silnik as engine
    import ocr_slownik
    import ocr_uklad
    DATA = json.loads((folder / "tests" / "Przypadki_v18.json").read_text(encoding="utf-8"))
    reference(engine, DATA)
    text_tests(engine)
    with tempfile.TemporaryDirectory(prefix="ocr-regresja-") as temp:
        w = Path(temp)
        corrector = dictionaries(engine, folder, w)
        font = vision(engine)
        exports(engine, w)
        job_tests(engine, w, corrector)
        platform_tests(engine, folder, w)
        additional_tests(engine, w)
        edge_tests(engine, w)
    assert len({i["id"] for i in results}) == len(results)
    assert len(results) == 103 - (0 if os.name == "nt" else 5) - (0 if font else 2)
    if "--json" in sys.argv:
        Path(sys.argv[sys.argv.index("--json")+1]).write_text(
            json.dumps(results, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    errors = [i for i in results if not i["zgodne"]]
    for e in errors:
        print(e)
    version = (folder / "VERSION").read_text(encoding="utf-8").strip()
    print(f"Regresja v{version}: {len(results)-len(errors)}/{len(results)}, rozbieżności: {len(errors)}")
    sys.exit(1 if errors else 0)
