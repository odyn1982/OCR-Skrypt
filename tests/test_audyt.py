"""Regresje odtworzone z audytu. Bez sieci i pobierania modeli."""
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from zipfile import ZipFile

from PIL import Image, ImageDraw

import ocr_kroj
import ocr_silnik as engine
import ocr_start
import ocr_storage as storage
import ocr_text as text


class Pliki(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.dst = self.root / "wynik.md"
        self.src = self.root / "skan.pdf"
        self.output = StringIO()
        cm = redirect_stdout(self.output)
        cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)

    def book(self, count=2):
        image = Image.new("RGB", (160, 240), "white")
        image.save(self.src, "PDF", save_all=True, append_images=[image.copy() for _ in range(count-1)])

    def job(self, predict, **options):
        with patch.object(engine, "load_ppocr_pipeline", return_value=object()), \
                patch.object(engine, "pp_page", side_effect=predict):
            return engine.run_ocr_job(self.src, self.dst, "cpu", use_dict=False, **options)

    def correct(self, body, mode="bottom", destination=None):
        md = self.root / "wejście.md"
        md.write_text(body, encoding="utf-8")
        target = engine.run_fix_existing_file(md, mode, use_dict=False, output=destination or self.dst)
        self.assertEqual(md.read_text(encoding="utf-8"), body)
        return target.read_text(encoding="utf-8")

    def contents(self):
        with ZipFile(self.dst.with_suffix(".epub")) as z:
            return {f.split("/")[-1]: z.read(f).decode() for f in z.namelist()
                    if f.endswith((".xhtml", ".ncx"))}


class Publikacja(Pliki):
    @staticmethod
    def results(path):
        return [path.with_suffix(ext) for ext in (".md", ".html", ".epub")]

    def publish(self, target, value):
        with storage.publication(target) as stage:
            for file in self.results(stage):
                file.write_bytes(value)

    def test_przerwanie_we_wszystkich_punktach(self):
        replace = os.replace
        for mask in range(8):
            for index in range(3):
                for after in (False, True):
                    with self.subTest(mask=mask, index=index, after=after):
                        target = self.root / f"plik{mask}-{index}-{int(after)}.md"
                        finals = self.results(target)
                        for i, file in enumerate(finals):
                            if mask & (1 << i):
                                file.write_bytes(b"old")
                        def fail(src, dst):
                            if Path(dst) == finals[index] and Path(src).parent.name.startswith(".ocr-"):
                                if after:
                                    replace(src, dst)
                                raise KeyboardInterrupt
                            replace(src, dst)
                        with patch.object(storage.os, "replace", side_effect=fail), self.assertRaises(KeyboardInterrupt):
                            self.publish(target, b"new")
                        for i, file in enumerate(finals):
                            self.assertEqual(file.read_bytes() if file.exists() else None,
                                             b"old" if mask & (1 << i) else None)
                        self.assertFalse(target.with_name("." + target.name + ".lock").exists())
                        self.assertFalse((storage._history(target) / "pending.json").exists())

    def test_odmowa_odtworzenia_i_wznowienie(self):
        self.publish(self.dst, b"old")
        replace = os.replace
        def fail(src, dst):
            if Path(dst).suffix == ".html" or (dst == self.dst and Path(src).parent == self.root):
                raise PermissionError
            replace(src, dst)
        with patch.object(storage.os, "replace", side_effect=fail), self.assertRaisesRegex(OSError, "odzyskanie"):
            self.publish(self.dst, b"new")
        pending = storage._history(self.dst) / "pending.json"
        self.assertTrue(pending.exists())
        self.assertEqual(self.dst.read_bytes(), b"new")
        self.dst.write_bytes(b"manual")
        with self.assertRaises(OSError):
            self.publish(self.dst, b"third")
        self.assertEqual(self.dst.read_bytes(), b"manual")
        self.dst.write_bytes(b"new")
        self.publish(self.dst, b"third")
        self.assertFalse(pending.exists())
        self.assertTrue(all(f.read_bytes() == b"third" for f in self.results(self.dst)))
        self.assertTrue(all(f.read_bytes() == b"old" for f in pending.parent.glob("*/wynik.*")))

    def test_dluga_nazwa_dwie_publikacje(self):
        folder = self.root / ("a" * max(1, 78 - len(str(self.root))))
        for length in (44, 71, 84):
            target = folder / ("b" * (length-4) + "_OCR_CPU.md")
            self.publish(target, b"old")
            self.publish(target, b"new")
            copies = list(storage._history(target).glob("*/wynik.*"))
            self.assertEqual(len(copies), 3)
            self.assertTrue(all(p.read_bytes() == b"old" and len(str(p)) < 260 for p in copies))
            self.assertTrue(all(p.read_bytes() == b"new" for p in self.results(target)))


class Odczyt(Pliki):
    def test_kontekst_po_wznowieniu_i_po_zakresie(self):
        self.book()
        seen = []
        def page(doc, n, image, predict, book):
            seen.append((n, list(book)))
            if n == 1:
                book.append(.20911)
                return "Tekst."
            return "Nota." if book == [.20911] else "**Nota.**"
        self.job(page, start_page=2)
        self.job(page)
        self.assertEqual(seen, [(2, []), (1, []), (2, [.20911])])
        expected = self.dst.read_bytes()
        self.assertNotIn(b"**", expected)
        next(self.root.rglob("str_0002.json")).write_text("{", encoding="utf-8")
        seen.clear()
        self.job(page)
        self.assertEqual(seen, [(2, [.20911])])
        self.assertEqual(self.dst.read_bytes(), expected)
        self.job(AssertionError("niepotrzebny OCR"))

    def test_znaczniki_wynik_i_ponowienie(self):
        markers = [text.review_note(2), "[komórka do sprawdzenia]", "[Tabela wymaga sprawdzenia na skanie]"]
        self.book(4)
        for phrases in ((), markers):
            self.job(["Dobry tekst.", *markers], refresh=True, remove=phrases)
            for i, marker in enumerate(markers, 2):
                self.assertEqual(self.dst.read_text(encoding="utf-8").count(marker), 1)
                data = json.loads(next(self.root.rglob(f"str_{i:04d}.json")).read_bytes())
                self.assertEqual(data["state"], "unread")
            self.assertIn("2, 3, 4. Miejsca oznaczono", self.output.getvalue())
            reader = Mock(return_value="Uzupełniono.")
            self.job(reader)
            self.assertEqual([c.args[1] for c in reader.call_args_list], [2, 3, 4])
            self.assertNotRegex(self.dst.read_text(encoding="utf-8"), text.REVIEW)

    def test_blady_druk_bez_predykcji(self):
        import numpy as np
        for shade in (170, 190, 209):
            page = Image.new("RGB", (600, 800), "white")
            ImageDraw.Draw(page).text((90, 130), "Wazny zapis.", fill=(shade,)*3, font_size=45)
            self.assertTrue(engine.has_visible_content(np.array(page.convert("L"))))
            page.save(self.src, "PDF")
            with patch.object(engine, "load_ppocr_pipeline", return_value=Mock(predict=lambda im: [])), \
                    self.assertRaisesRegex(RuntimeError, "Nie odczytano stron"):
                engine.run_ocr_job(self.src, self.dst, "cpu", use_dict=False, refresh=True)
            self.assertFalse(self.dst.exists())
        self.assertTrue(all(json.loads(p.read_bytes())["state"] == "unread"
                            for p in self.root.rglob("str_0001.json")))

    def test_budzet_rastra_i_ogonkow(self):
        page = Mock()
        page.get_size.return_value = (4000, 5000)
        with patch.dict(os.environ, OCR_MAX_PIXELS="24000000"):
            for scale in (2.5, 3.0, 3.2, 4.2):
                with self.assertRaisesRegex(ValueError, "OCR_MAX_PIXELS"):
                    engine.render_page([page], 1, scale)
        page.render.assert_not_called()
        valid = Mock(return_value=False)
        with self.assertWarns(UserWarning):
            value = ocr_kroj.resolve_tails((ocr_kroj.TAIL + "e") * 12, valid)
        self.assertEqual(value, "e" * 12)
        self.assertLessEqual(valid.call_count, 2048)


class Sklad(Pliki):
    def test_liczba_obok_etykiety(self):
        for y in (45, 950):
            rows = [(y, 100, "Liczba uczestników", 360, y+20), (y, 370, "47", 410, y+20),
                    (350, 100, "Koniec.", 275, 370)]
            page = engine.assemble_page_markdown(rows, 1000)
            engine.finalize([page], self.dst, None, True, "bottom", "Test", "", self.root)
            for ext in (".md", ".html"):
                self.assertIn("47", self.dst.with_suffix(ext).read_text(encoding="utf-8").split("<body>")[-1])
            self.assertIn("47", self.contents()["sec_0001.xhtml"])

    def test_rok_i_wynik(self):
        for phrase, number in (("Wydano w roku", 1945), ("Liczba uczestników", 47)):
            body = f"{phrase} {number}.\n\nOK."
            self.assertEqual(text.remove_repeated([body], [phrase]), ([body], [[0]]))

    def test_tomy_i_spis(self):
        pages = [f"### Tom {n}\n\nTreść." for n in (1, 2, 3)]
        engine.finalize(pages, self.dst, None, True, "bottom", "Test", "", self.root)
        files = self.contents()
        for n in (1, 2, 3):
            for f in ("nav.xhtml", "toc.ncx", f"sec_{n:04d}.xhtml"):
                self.assertIn(f"Tom {n}", files[f])

    def test_kod_i_pozorne_noty(self):
        for mode in ("bottom", "end"):
            for marker in ("~~~", chr(96)*3, ""):
                body = (marker + "txt\n## Przypisy\n1 Przykład kodu.\n" + marker if marker
                        else "    ## Przypisy\n    1 Przykład kodu.") + "\n"
                self.assertEqual(self.correct(body, mode), body)
                for html in (self.contents()["sec_0001.xhtml"], self.dst.with_suffix(".html").read_text(encoding="utf-8")):
                    self.assertIn("<pre><code", html)
                    self.assertIn("## Przypisy", html)
                    self.assertNotIn('id="fn-', html)

    def test_wykladnik_i_interpunkcja(self):
        for mode in ("bottom", "end"):
            for source, expected in (("Pole wynosi 5 m<sup>2</sup>. Zobacz opis2.", "opis"),
                                     ("Powiedział „tak”, 2 a potem wyszedł.", "„tak”,")):
                result = self.correct(source + "\n\n## Przypisy\n\n2 Uwaga.", mode)
                self.assertIn(expected + '<a class="fn-ref"', result)
                self.assertIn('href="#fnref-1"', result)
                if "Pole" in source:
                    self.assertIn("5 m<sup>2</sup>", result)

    def test_kotwice_i_definicje(self):
        body = ('# A\n\n<p id="x">A</p>\n\n[B](#y) [Opis][a]\n\n# B\n\n<p id="y">B</p>\n\n'
                '[A](#x)\n\n[a]: https://example.org')
        self.correct(body)
        files = self.contents()
        self.assertIn('href="sec_0002.xhtml#y"', files["sec_0001.xhtml"])
        self.assertIn('href="sec_0001.xhtml#x"', files["sec_0002.xhtml"])
        self.assertIn('href="https://example.org"', files["sec_0001.xhtml"])
        for bad in ('<p id="a">A</p>\n\n<p id="a">B</p>', '[brak](#nie-ma)'):
            with self.assertRaises(ValueError):
                self.correct(bad)
            self.assertEqual(self.contents(), files)

    def test_przeniesione_obrazy(self):
        image = self.root / "map.png"
        Image.new("RGB", (15, 20), "red").save(image)
        target = self.root / "inny" / "b.md"
        result = self.correct('![Mapa](map.png)\n\n<img src="map.png" alt="Mapa"/>', destination=target)
        self.assertEqual(result.count("ocr-images/"), 2)
        copy, = (target.parent / "ocr-images").iterdir()
        self.assertEqual(copy.read_bytes(), image.read_bytes())
        engine.run_fix_existing_file(target, use_dict=False)
        with ZipFile(target.with_suffix(".epub")) as z:
            self.assertIn(copy.read_bytes(), [z.read(f) for f in z.namelist() if "/images/" in f])
        copy.write_bytes(b"inna zawartosc")
        with self.assertRaises(OSError):
            self.correct("![Mapa](map.png)", destination=target)
        self.assertEqual(target.read_text(encoding="utf-8"), result)

    def test_eof_przy_wyborze(self):
        md = self.root / "plik.md"
        md.touch()
        (self.root / "VERSION").write_text(engine.VERSION, encoding="utf-8")
        for args in (["auto"], ["fix", str(md)], ["fix"]):
            (self.root / "inny.md").touch()
            with patch.object(ocr_start, "BASE", self.root), patch("sys.argv", ["ocr_start.py", *args]), \
                    patch("builtins.input", side_effect=EOFError), patch.object(ocr_start, "get_python") as run, \
                    redirect_stderr(StringIO()), self.assertRaises(SystemExit) as exc:
                ocr_start.main()
            self.assertEqual(exc.exception.code, 130)
            run.assert_not_called()
