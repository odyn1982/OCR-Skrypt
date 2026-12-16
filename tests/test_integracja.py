"""Dodatkowe przypadki integracyjne v19, bez sieci ani instalacji."""
import os
import json
import shutil
import subprocess
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import ocr_silnik as engine
import ocr_start as boot
import ocr_storage as storage

SEP = '<hr class="footnote-sep"/>'


class Publication(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.dst = self.root / "Moja książka!.md"

    def test_alias(self):
        self.dst.write_text("Oryginał", encoding="utf-8")
        alias = self.root / "alias.md"
        os.link(self.dst, alias)
        with self.assertRaises(ValueError):
            storage.check_paths(self.dst, alias)
        self.assertEqual(self.dst.read_text(encoding="utf-8"), "Oryginał")

    def test_probe_rejects_pdf(self):
        source = self.dst.with_suffix(".pdf")
        source.write_bytes(b"%PDF-")
        with self.assertRaises(ValueError):
            engine.run_probe_and_write_bat(source)
        self.assertEqual(source.read_bytes(), b"%PDF-")

    @unittest.skipUnless(os.name == "nt", "cmd.exe")
    def test_drag_and_drop_in_bat(self):
        folder = self.root / "Książki ! ważne"
        folder.mkdir()
        bat = folder / "POPRAW_SLOWNIKIEM.bat"
        shutil.copyfile(boot.BASE / bat.name, bat)
        (folder / "ocr_start.py").write_text(
            "from pathlib import Path\nimport sys\n"
            "Path('argument.txt').write_text(sys.argv[2], encoding='utf-8')\n"
            "sys.exit(7)\n", encoding="utf-8")
        status = subprocess.run(["cmd.exe", "/d", "/v:off", "/c", bat.name, str(self.dst)],
                                cwd=folder, env=dict(os.environ, OCR_NO_PAUSE="1"), timeout=30)
        self.assertEqual((folder / "argument.txt").read_text(encoding="utf-8"), str(self.dst))
        self.assertEqual(status.returncode, 7)

    def test_gpu_smoke_uses_selected_card(self):
        with patch.object(boot, "ENVS", self.root), patch.object(boot.venv, "create"), \
                patch.object(boot, "run") as run:
            py = boot.install("gpu", "turbo", 1)
            self.assertEqual(run.call_args.args[0][-2:], ["turbo", 1])
            previous = (self.root / "gpu.json").read_bytes()
            self.assertEqual(json.loads(previous)["tested"], [["turbo", 1]])
            with patch.object(boot, "active", return_value=py), \
                    patch.object(boot, "smoke", side_effect=RuntimeError("brak VL")) as trial:
                with self.assertRaises(RuntimeError):
                    boot.get_python("gpu", "vl", 0)
                trial.assert_called_once_with(py, "vl", 0)
            self.assertEqual(previous, (self.root / "gpu.json").read_bytes())

    def test_vl_temp_cleanup_after_error(self):
        from PIL import Image
        from types import SimpleNamespace
        cache = SimpleNamespace(root=self.root)
        def broken(path):
            self.assertTrue(Path(path).exists())
            raise RuntimeError("przerwana predykcja")
        with self.assertRaises(RuntimeError), Image.new("RGB", (20, 20)) as image:
            engine.vl_page(SimpleNamespace(predict=broken), image, cache, self.root)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_rollback(self):
        for suffix in [".md", ".html", ".epub"]:
            self.dst.with_suffix(suffix).write_bytes(b"old")
        replace = os.replace

        def fail(src, dst):
            if Path(dst).suffix == ".html":
                raise OSError("zablokowany plik")
            replace(src, dst)
        with self.assertRaises(OSError), patch.object(storage.os, "replace", side_effect=fail):
            with storage.publication(self.dst) as stage:
                for suffix in [".md", ".html", ".epub"]:
                    stage.with_suffix(suffix).write_bytes(b"new")
        for suffix in [".md", ".html", ".epub"]:
            self.assertEqual(self.dst.with_suffix(suffix).read_bytes(), b"old")

    def test_missing_image_preserves_current_version(self):
        self.dst.write_text("stare", encoding="utf-8")
        with self.assertRaises(ValueError):
            engine.finalize(["![Brak](brak.png)"], self.dst, None, False, "bottom", "Próba", "", self.root)
        self.assertEqual(self.dst.read_text(encoding="utf-8"), "stare")

    def test_idempotent_end_and_back(self):
        raw = ["Pierwszy tekst1.\n\n" + SEP + "\n\n1 Objaśnienie A.",
               "Drugi tekst1.\n\n" + SEP + "\n\n1 Objaśnienie B.", "Koniec."]
        bottom, n = engine.process_document_footnotes(raw)
        self.assertEqual(n, 2)
        end, _ = engine.process_document_footnotes([bottom], "end")
        self.assertEqual(engine.process_document_footnotes([end], "end"), (end, 2))
        self.assertEqual(engine.process_document_footnotes([end]), (bottom, 2))
        self.assertEqual(engine.process_document_footnotes([bottom]), (bottom, 2))
        self.assertIn("Koniec.", end)

    def test_escaped_text_and_active_content(self):
        sample = '<p onclick="test">Treść</p>\n\n<script>tekst</script>'
        html = engine.md_to_html_body(sample)
        self.assertNotIn("<script", html)
        self.assertNotIn("onclick=", html)
        self.assertIn("Treść", html)

    def test_offline_fix(self):
        self.dst.write_text("Wiem, ze już jest tepiej.", encoding="utf-8")
        with patch("urllib.request.urlopen", side_effect=AssertionError("nieoczekiwana sieć")):
            out = engine.run_fix_existing_file(self.dst, use_dict=False)
        self.assertEqual(out.read_text(encoding="utf-8").strip(), "Wiem, że już jest lepiej.")

    def test_versions_invalidate_cache(self):
        self.dst.write_text("test", encoding="utf-8")
        a = storage.Checkpoints(self.dst, self.dst, dict(model="a"))
        a.write(1, "wynik", "cpu", "ok")
        self.assertEqual(a.read(1), "wynik")
        b = storage.Checkpoints(self.dst, self.dst, dict(model="b"))
        self.assertIsNone(b.read(1))
        a.page(1).write_bytes(b"{}")
        self.assertIsNone(a.read(1))

    def test_cache_survives_library_flags(self):
        from PIL import Image
        pdf = self.dst.with_suffix(".pdf")
        Image.new("RGB", (200, 200), "white").save(pdf)
        with patch.dict(os.environ, {}), patch.object(engine, "load_ppocr_pipeline") as loader:
            loader.return_value.predict.return_value = []
            engine.run_ocr_job(pdf, self.dst, "cpu", use_dict=False)
            os.environ["FLAGS_enable_pir_api"] = "0"
            engine.run_ocr_job(pdf, self.dst, "cpu", use_dict=False)
            self.assertEqual(loader.call_count, 1)

    def test_bad_upgrade_keeps_previous_marker(self):
        marker = self.root / "cpu.json"
        marker.write_bytes(b"previous")
        with patch.object(boot, "ENVS", self.root), patch.object(boot.venv, "create"), \
                patch.object(boot, "run", side_effect=[None, None, None, RuntimeError("model")]):
            with self.assertRaises(RuntimeError):
                boot.install("cpu")
        self.assertEqual(marker.read_bytes(), b"previous")

    def test_bad_interval_stops_before_model(self):
        from PIL import Image
        pdf = self.dst.with_suffix(".pdf")
        Image.new("RGB", (180, 160), "white").save(pdf)
        with patch.object(engine, "load_ppocr_pipeline") as loader, self.assertRaises(ValueError):
            engine.run_ocr_job(pdf, self.dst, "cpu", start_page=3)
        loader.assert_not_called()
        self.assertFalse(self.dst.exists())

    def test_filename_selection(self):
        self.dst.write_text("test", encoding="utf-8")
        with patch.object(boot, "BASE", self.root):
            self.assertEqual(boot.select_file(self.dst, ".md"), self.dst.resolve())

    def test_code_and_links(self):
        md = "Tekst: " + chr(96) + "tepiej" + chr(96) + " i [tepiej](https://domena.pl/tepiej)"
        self.assertEqual(engine.heuristic_cleanup_markdown(md)[0], md.replace("[tepiej]", "[lepiej]"))

    def test_running_header(self):
        pages = ["### ARTYKUŁ\n\nPierwszy", "### ARTYKUŁ\n\nDrugi",
                 "### ARTYKUŁ\n\nTrzeci", "### WPROWADZENIE\n\nKoniec"]
        self.assertEqual(engine.ocr_text.remove_running_heads(pages),
                         [pages[0], "Drugi", "Trzeci", pages[-1]])

    def test_oblique_header_and_epub(self):
        svg = '<svg xmlns="http://www.w3.org/2000/svg"><line x1="0" x2="1"/></svg>'
        dst = self.dst.with_suffix(".epub")
        engine.save_epub("# Tytuł\n\n## Sekcja\n\n### Część\n\n"+svg, dst, "Książka")
        with zipfile.ZipFile(dst) as z:
            self.assertEqual(z.read("OEBPS/nav.xhtml").count(b"<ol>"), 3)
            self.assertIn(b'properties="svg"', z.read("OEBPS/content.opf"))


if __name__ == "__main__":
    unittest.main()
