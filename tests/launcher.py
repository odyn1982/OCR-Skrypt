"""Próba skompilowanego programu bez instalowania modeli."""
import os
from pathlib import Path
import subprocess
import tempfile


def main():
    root = Path(__file__).resolve().parents[1]
    exe = root / "OCR-Skrypt.exe"
    version = (root / "VERSION").read_text(encoding="utf-8").strip()
    with tempfile.TemporaryDirectory() as tmp:
        for ext in (".pdf", ".md"):
            item = Path(tmp) / ("Żółta książka! %PATH% & (1)" + ext)
            item.touch()
            result = subprocess.run([exe, item], cwd=tmp, input="q\n", capture_output=True,
                                    encoding="utf-8", timeout=180, env=dict(os.environ, OCR_NO_PAUSE="1"))
            assert result.returncode == 0, (result.stderr, result.stdout)
            assert item.name in result.stdout and "Anulowano" in result.stdout, result.stdout
            assert "OCR-Skrypt  v" + version in result.stdout, result.stdout
            assert item.read_bytes() == b""
            print("OK", ext)


if __name__ == "__main__":
    main()
