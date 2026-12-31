"""Menu konsolowe bez instalacji modeli i bez pobierania danych."""
import contextlib
import io
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import ocr_menu as menu
import ocr_silnik as engine
import ocr_start as boot


class StartMenu(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        (self.root / "VERSION").write_bytes((boot.BASE / "VERSION").read_bytes())
        self.pdf = self.root / "Żółta książka! (tom 1).pdf"
        self.pdf.touch()
        self.md = self.root / "Książka.md"
        self.md.touch()
        self.cards = [dict(index=0, name="GTX 1050 Ti", cc=6.1, vram_gb=4),
                      dict(index=1, name="RTX 3060 Ti", cc=8.6, vram_gb=8)]

    def plan(self, *answers, profile="auto", path=None, cards=()):
        self.out = io.StringIO()
        with contextlib.redirect_stdout(self.out), patch("builtins.input", side_effect=answers), \
                patch.object(engine, "detect_nvidia_gpus", return_value=cards), \
                patch.object(engine, "get_cpu_info", return_value=("Ryzen", 16)), \
                patch.object(engine, "get_ram_gb", return_value=16):
            return menu.prepare(profile, path, self.root, engine)

    def test_enter_tests_first_page_without_gpu(self):
        kind, mode, index, cmd = self.plan("", "")
        self.assertEqual((kind, mode, index), ("cpu", "cpu", None))
        self.assertEqual(cmd, ["--footnotes", "bottom", "--run", self.pdf, "--mode", "cpu",
                               "--threads", 8, "--start", 1, "--end", 1])
        self.assertIn("Uruchom test", self.out.getvalue())

    def test_powrot_po_zmianie_pliku(self):
        for action, path, extra in (("1", self.pdf, []), ("2", self.pdf, []),
                                    ("3", self.pdf, ["2", "4"]), ("4", self.md, [])):
            other = path.with_name("Drugi" + path.suffix)
            other.touch()
            cmd = self.plan(action, *extra, "1", str(other), "w", "", "", path=path)[-1]
            self.assertIn(other, cmd)
            self.assertIn("Wybrany plik  ·  " + other.name, self.out.getvalue())

    def test_hardware_defaults(self):
        for profile, cards, expected in [
            ("auto", self.cards, ("gpu", "vl", 1)),
            ("cpu", self.cards, ("cpu", "cpu", None)),
            ("gpu", self.cards, ("gpu", "vl", 1)),
            ("auto", self.cards[:1], ("cpu", "cpu", None)),
            ("gpu", [], ("cpu", "cpu", None)),
        ]:
            with self.subTest(profile=profile, cards=len(cards)):
                self.assertEqual(self.plan("", "", profile=profile, cards=cards)[:3], expected)

    def test_selected_gpu_and_book(self):
        kind, mode, index, cmd = self.plan("2", "2", "turbo", "3", "7", "0", "",
                                          cards=self.cards)
        self.assertEqual((kind, mode, index), ("gpu", "turbo", 0))
        self.assertEqual(cmd[cmd.index("--gpu-index")+1], 0)
        self.assertNotIn("--start", cmd)
        self.assertNotIn("--end", cmd)
        self.assertNotIn("-o", cmd)

    def test_retry_edit_and_back(self):
        _, _, _, cmd = self.plan("x", "", "2", "0", "abc", "154", "w", "", "2", "w",
                                 "4", "2", "5", "3", "")
        self.assertEqual(cmd[cmd.index("--start")+1], 154)
        self.assertEqual(cmd[cmd.index("--end")+1], 154)
        self.assertEqual(cmd[1], "end")
        self.assertIn("--no-dict", cmd)
        self.assertNotIn("--no-heuristics", cmd)

    def test_range_validation_and_cancel_edit(self):
        _, _, _, cmd = self.plan("3", "10", "9", "20", "2", "15", "w", "")
        self.assertEqual(cmd[cmd.index("--start")+1], 10)
        self.assertEqual(cmd[cmd.index("--end")+1], 20)
        # Wspólna nazwa bazowa pozwala całej książce użyć stron odczytanych w próbie.
        self.assertNotIn("-o", cmd)

    def test_new_markdown_and_selected_markdown(self):
        for path, key in [(None, "4"), (self.md, "")]:
            with patch.object(engine, "classify_hardware", side_effect=AssertionError):
                kind, mode, index, cmd = self.plan(key, "3", "2", "", path=path)
            self.assertEqual((kind, mode, index), ("tools", None, None))
            self.assertEqual(cmd, ["--footnotes", "bottom", "--no-heuristics", "--fix-file", self.md])

    def test_remove_repeated_text(self):
        url = "http://przyklad.pl/DobreKsiazki"
        # Bez kart: 1 plik, 2 strona, 3 tryb, 4 przypisy, 5 korekta, 6 usuwany tekst.
        _, _, _, cmd = self.plan("", "6", "***", f"{url} | - Autor -", "")
        self.assertEqual(cmd[2:4], [f"--remove-text={url}", "--remove-text=- Autor -"])
        self.assertIn("Usuń tekst", self.out.getvalue())
        # Wróć zachowuje poprzednią wartość, zero ją czyści.
        self.assertIn(f"--remove-text={url}", self.plan("", "6", url, "6", "w", "")[-1])
        self.assertFalse([x for x in self.plan("", "6", url, "6", "0", "")[-1] if "remove" in str(x)])
        fix = self.plan("4", "4", url, "")[-1]
        self.assertEqual(fix, ["--footnotes", "bottom", f"--remove-text={url}", "--fix-file", self.md])

    def test_program_files_are_not_books(self):
        """README programu nie może zostać wybrany do korekty bez pytania."""
        for name in ("README.md", "readme.MD"):
            (self.root / name).touch()
        self.assertEqual(self.plan("4", "")[-1][-1], self.md)
        with patch.object(boot, "BASE", self.root):
            self.assertEqual(boot.select_file(None, ".md"), self.md)
            self.md.unlink()
            with self.assertRaises(FileNotFoundError), contextlib.redirect_stdout(io.StringIO()):
                boot.select_file(None, ".md")
            self.assertEqual(boot.select_file(self.root / "README.md", ".md"), self.root / "README.md")

    def test_file_list_accepts_enter_and_page_navigation(self):
        for i in range(8):
            (self.root / f"A{i}.pdf").touch()
        first = self.plan("", "", "")[-1]
        self.assertIn(self.root / "A0.pdf", first)
        other = self.plan("", "n", "", "")[-1]
        self.assertIn(self.root / "A7.pdf", other)
        self.assertIn(self.pdf, self.plan("", "9", "")[-1])

    def test_missing_source_and_picker(self):
        self.pdf.unlink()
        with self.assertRaises(ValueError):
            self.plan(path=self.pdf)
        with patch.object(menu, "browse", side_effect=[RuntimeError(), str(self.md)]):
            # Nieprawidłowe rozszerzenie i błąd okna nie uruchamiają OCR.
            with self.assertRaises(menu.Cancelled):
                self.plan("", "", "o", "q")
        with tempfile.TemporaryDirectory() as tmp:
            pdf = Path(tmp).resolve() / "Inna książka!.pdf"
            pdf.touch()
            with patch.object(menu, "browse", return_value=str(pdf)):
                self.assertIn(pdf, self.plan("", "", "")[-1])
            self.assertIn(pdf, self.plan("", f'"{pdf}"', "")[-1])

    def test_cancel_before_installation(self):
        with patch.object(boot.sys, "argv", ["ocr_start.py", "auto", str(self.pdf)]), \
                patch("builtins.input", return_value="Q"), patch.object(boot, "get_python") as install, \
                contextlib.redirect_stdout(io.StringIO()):
            boot.main()
            install.assert_not_called()

    def test_enter_passes_defaults_to_engine(self):
        py = self.root / "cpu-test" / "Scripts" / "python.exe"
        with patch.object(boot.sys, "argv", ["ocr_start.py", "cpu", str(self.pdf)]), \
                patch("builtins.input", side_effect=["", ""]), patch.object(boot, "run") as run, \
                patch.object(boot, "get_python", return_value=py) as install, \
                patch.object(engine, "detect_nvidia_gpus", return_value=[]), \
                patch.dict(os.environ, OCR_NO_PAUSE="1"), contextlib.redirect_stdout(io.StringIO()):
            boot.main()
            install.assert_called_once_with("cpu", "cpu", None)
            run.assert_called_once()
            args = run.call_args.args[0]
            self.assertEqual(args[:4], [py, "-X", "utf8", boot.ENGINE])
            self.assertEqual(args[args.index("--run")+1], self.pdf)
            self.assertEqual(args[args.index("--start")+1], 1)
            self.assertEqual(args[args.index("--end")+1], 1)
            self.assertEqual(args[-2:], ["--model-revision", "cpu-test"])

    @unittest.skipUnless(os.name == "nt", "Wymagany cmd.exe")
    def test_three_start_scripts_in_cmd(self):
        for name, profile in [("AUTO", "AUTO"), ("RYZEN1700", "RYZEN 1700"), ("RTX3060Ti", "RTX 3060 Ti")]:
            with self.subTest(name=name):
                result = subprocess.run(
                    ["cmd.exe", "/d", "/v:off", "/c", "START_OCR_" + name + ".bat", str(self.pdf)],
                    cwd=boot.BASE, env=dict(os.environ, OCR_NO_PAUSE="1"),
                    input="\nq\n", capture_output=True, encoding="utf-8", timeout=40)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(profile, result.stdout)
                version = (boot.BASE / "VERSION").read_text(encoding="utf-8").strip()
                self.assertIn(f"OCR-Skrypt  v{version}", result.stdout)
                self.assertIn(self.pdf.name, result.stdout)
                self.assertIn("Uruchom test", result.stdout)
                self.assertIn("Anulowano", result.stdout)
                self.assertNotIn("\x1b", result.stdout)
