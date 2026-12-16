"""Próba rzeczywistej inferencji PL, z pobraniem modelu przy pierwszym uruchomieniu."""
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ocr_silnik as engine
from PIL import Image, ImageDraw, ImageFont


def main():
    font = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / "arial.ttf"
    image = Image.new("RGB", (1100, 900), "white")
    draw = ImageDraw.Draw(image)
    draw.text((95, 250), "Polska książka", (0, 0, 0), font=ImageFont.truetype(str(font), 64))
    draw.text((95, 360), "Czytam tekst po polsku.", (0, 0, 0), font=ImageFont.truetype(str(font), 48))
    with tempfile.TemporaryDirectory() as temp:
        source = Path(temp) / "proba.pdf"
        dest = source.with_suffix(".md")
        image.save(source, format="PDF", resolution=210)
        mode = sys.argv[1] if len(sys.argv) > 1 else "cpu"
        index = int(sys.argv[2]) if len(sys.argv) > 2 else None
        engine.run_ocr_job(source, dest, mode, threads=2, use_dict=False, gpu_index=index)
        text = dest.read_text(encoding="utf-8").lower()
        print(text)
        if "polska" not in text or "polsku" not in text:
            raise RuntimeError("Model nie odczytał kontrolnych słów z testowej strony.")
        with patch.object(engine, "load_ppocr_pipeline", side_effect=AssertionError("Powtórne ładowanie PP")), \
                patch.object(engine, "load_vl_pipeline", side_effect=AssertionError("Powtórne ładowanie VL")):
            engine.run_ocr_job(source, dest, mode, threads=2, use_dict=False, gpu_index=index)
        assert text == dest.read_text(encoding="utf-8").lower()


if __name__ == "__main__":
    main()
