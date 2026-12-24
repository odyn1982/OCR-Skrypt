"""EPUB i HTML, instalacja środowisk, ścieżki robocze oraz numer wersji."""
import contextlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import ocr_silnik as engine
import ocr_start as boot
from ocr_storage import Checkpoints

ROOT = Path(engine.__file__).parent


class Folder(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()


class Eksport(Folder):
    def epub(self, md):
        target = self.root / "k.epub"
        with contextlib.redirect_stdout(io.StringIO()):
            engine.save_epub(md, target, "Tytuł książki")
        with zipfile.ZipFile(target) as book:
            return {name.rsplit("/", 1)[-1]: book.read(name).decode() for name in book.namelist()
                    if name.endswith((".xhtml", ".ncx"))}

    def test_spis_tresci_bez_znacznikow(self):
        """Tytuł w spisie to sam tekst. Przypis i wyróżnienie zostają w rozdziale."""
        link = '<a class="fn-ref" id="fnref-1" href="#fn-1"><sup>1</sup></a>'
        files = self.epub(f"# **Wstęp** i *cele*{link}\n\nA.\n\n## Badania & `metody` [Kowalskiego](https://x.pl) 2 * 3\n\nB."
                          '\n\n<aside id="fn-1">Nota.</aside>')
        titles = re.findall(r'<a href="sec_\d+\.xhtml">(.*?)</a>', files["nav.xhtml"])
        self.assertEqual(titles, ["Wstęp i cele", "Badania &amp; metody Kowalskiego 2 * 3"])
        self.assertEqual(re.findall(r"<navLabel><text>(.*?)</text>", files["toc.ncx"])[-2:], titles)
        self.assertIn("<strong>Wstęp</strong>", files["sec_0001.xhtml"])

    def test_wyrownanie_kolumn(self):
        md = "| Rok | Kwota |\n| :--- | ---: |\n| 1984 | 12,50 |"
        page = self.root / "k.html"
        engine.save_printable_html(md, page, "T")
        for text in (page.read_text(encoding="utf-8"), self.epub(md)["sec_0001.xhtml"]):
            self.assertRegex(text, r'<td style="text-align: right;?">12,50</td>')

    def test_styl_spoza_skladu_ksiazki_jest_usuwany(self):
        body = engine.md_to_html_body('<table><tr><th style="min-width: 12.5em; position: fixed; '
                                      'background: url(https://x.pl/a.png)">A</th></tr></table>')
        self.assertIn('<th style="min-width: 12.5em">A</th>', body)
        for value in ("text-align: expression(alert(1))", "min-width: calc(1px)", "color: red"):
            self.assertNotIn("style", engine.md_to_html_body(f'<p style="{value}">A</p>'))


class Srodowiska(Folder):
    def setUp(self):
        super().setUp()
        self.envs = self.root / ".ocr-env"
        self.failing = False
        for item in (patch.object(boot, "ENVS", self.envs), patch.object(boot, "run", self.run_pip),
                     patch.object(boot.venv, "create", self.create)):
            item.start()
            self.addCleanup(item.stop)

    def create(self, folder, **_):
        (Path(folder) / "Scripts").mkdir(parents=True)
        (Path(folder) / "Scripts" / "python.exe").touch()

    def run_pip(self, argv):
        if self.failing:
            raise subprocess.CalledProcessError(1, argv)

    def install(self, kind="tools"):
        with contextlib.redirect_stdout(io.StringIO()):
            return boot.install(kind)

    def folders(self):
        return {p.name for p in self.envs.iterdir() if p.is_dir()}

    def test_nieudana_instalacja_nie_zostawia_folderu(self):
        good = self.install()
        self.failing = True
        for _ in range(3):
            with self.assertRaises(subprocess.CalledProcessError):
                self.install()
        self.assertEqual(self.folders(), {good.parent.parent.name})
        self.assertEqual(boot.active("tools"), good)

    def test_zostaje_biezace_i_poprzednie_srodowisko(self):
        other = self.install("cpu")
        made = [self.install().parent.parent.name for _ in range(4)]
        self.assertEqual(self.folders(), {*made[-2:], other.parent.parent.name})

    def test_cudzy_folder_pozostaje(self):
        """Usuwane są wyłącznie katalogi o nazwach nadanych przez instalator."""
        for name in ("moje", "tools-kopia", "tools-" + "z" * 12):
            (self.envs / name).mkdir(parents=True)
            os.utime(self.envs / name, (1e9, 1e9))
        self.install()
        self.assertLessEqual({"moje", "tools-kopia", "tools-" + "z" * 12}, self.folders())

    def test_pozostalosc_przerwanej_instalacji(self):
        """Świeży folder może należeć do instalacji w drugim oknie. Starszy niż doba jest zbędny."""
        fresh, stale = (self.envs / f"tools-{c * 12}" for c in "ab")
        for folder in (fresh, stale):
            folder.mkdir(parents=True)
        os.utime(stale, (1e9, 1e9))
        self.install()
        self.assertTrue(fresh.is_dir())
        self.assertFalse(stale.exists())

    def test_uszkodzony_znacznik_to_brak_srodowiska(self):
        good = self.install("gpu")
        marker = self.envs / "gpu.json"
        for broken in ("", "{", "[]", "{}", '{"folder": 5, "dependencies": ""}',
                       json.dumps({"folder": "../..", "dependencies": "x"})):
            with self.subTest(broken):
                marker.write_text(broken, encoding="utf-8")
                self.assertIsNone(boot.active("gpu"))
                self.assertTrue(self.install("gpu").is_file())
        self.assertTrue(good.parents[3].is_dir())


class Sciezki(Folder):
    def test_dluga_nazwa_miesci_sie_w_limicie_windows(self):
        """Folder użytkownika 41 znaków, nazwa PDF 71 znaków, limit ścieżki 259 znaków."""
        source = self.root / ("k" * 67 + ".pdf")
        source.write_bytes(b"pdf")
        target = source.with_name(source.stem + "_OCR_VL.md")
        cache = Checkpoints(source, target, {})

        class Model:
            def predict(self, _):
                class Page:
                    def save_to_markdown(self, save_path):
                        image = Path(save_path) / "imgs" / "img_in_header_image_box_1234_1234_1234_1234.jpg"
                        image.parent.mkdir()
                        image.write_bytes(b"obraz")
                        paths.append(image)
                        (Path(save_path) / "s.md").write_text(f"![](imgs/{image.name})", encoding="utf-8")
                return [Page()]

        from PIL import Image
        paths = []
        raw, assets = engine.vl_page(Model(), Image.new("RGB", (9, 9)), cache, target.parent)
        paths += [cache.root / name for name in assets] + [cache.page(1000)]
        self.assertTrue((self.root / raw[4:-1]).is_file())
        with patch("builtins.print"):
            from ocr_storage import publication
            for _ in range(2):
                with publication(target) as stage:
                    for suffix in (".md", ".html", ".epub"):
                        stage.with_suffix(suffix).touch()
        paths += (self.root / (target.stem + "_robocze") / "historia").rglob("*.html")
        self.assertGreater(len(paths), 3)
        for path in paths:
            self.assertLessEqual(41 + 1 + len(path.relative_to(self.root).as_posix()), 259, path.name)


class Zaleznosci(unittest.TestCase):
    def test_kazda_paczka_ma_wersje_i_sume(self):
        for kind in ("tools", "cpu", "gpu"):
            with self.subTest(kind):
                # pip na polskim Windows czyta te pliki w cp1250.
                lock = (ROOT / f"requirements_{kind}.txt").read_text(encoding="ascii").replace("\\\n", " ")
                pins = {}
                for line in lock.splitlines():
                    if line.strip() and not line.lstrip().startswith(("#", "--extra-index-url")):
                        self.assertRegex(line, r"^[\w.-]+==[^ ]+ .*--hash=sha256:[0-9a-f]{64}")
                        pins.setdefault(re.split("==", line)[0].lower(), []).append(line)
                for line in (ROOT / f"requirements_{kind}.in").read_text(encoding="ascii").splitlines():
                    if line and not line.startswith("#"):
                        name, version = re.sub(r"\[.*?\]", "", line).lower().split("==")
                        self.assertIn(f"=={version} ", pins[name][0])

    def test_licencja_slownika(self):
        text = (ROOT / "slownik_pl" / "LICENCJA_pl_PL.txt").read_text(encoding="utf-8")
        for phrase in ("sjp.pl", "GPL", "LGPL", "MPL", "Apache 2.0", "ShareAlike"):
            self.assertIn(phrase, text)


class Wersja(unittest.TestCase):
    def test_jeden_plik_z_numerem(self):
        """Kolejne wydanie wymaga zmiany pliku VERSION, notatek i zrzutów, nie kodu."""
        version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
        out = subprocess.run([sys.executable, "-B", "ocr_silnik.py", "--version"], cwd=ROOT,
                             capture_output=True, encoding="utf-8", timeout=60).stdout
        self.assertEqual(out.strip(), "OCR-Skrypt v" + version)
        self.assertTrue((ROOT / "docs" / f"WYDANIE-v{version}.md").is_file())
        sources = [*ROOT.glob("*.py"), *ROOT.glob("*.bat"), *ROOT.glob(".github/workflows/*.yml")]
        named = [p.name for p in sources if re.search(r"(?i)(?:-|\b)v2\d\b|OCR[- ]Skrypt/?2\d", p.read_text(encoding="utf-8"))]
        self.assertEqual(named, [])

    def test_numeracja_kart_jak_w_nvidia_smi(self):
        self.assertEqual(os.environ.get("CUDA_DEVICE_ORDER"), "PCI_BUS_ID")


if __name__ == "__main__":
    unittest.main()
