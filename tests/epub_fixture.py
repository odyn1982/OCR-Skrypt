"""Wygeneruj lokalną publikację kontrolną z grafiką, tabelą SVG i przypisem."""
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PIL import Image
import ocr_silnik as engine


def main():
    path = Path(sys.argv[1]).resolve()
    if path.exists():
        raise FileExistsError(path)
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        Image.new("RGB", (72, 48), "gray").save(root / "rys.png")
        md, count = engine.process_document_footnotes([
            '# Część I\n\n## Rozdział 1\n\nTekst1.\n\n![Rysunek](rys.png)\n\n'
            '<hr class="footnote-sep"/>\n\n1 Objaśnienie.',
            '### Tabela\n\n<table><tr><th class="diag-cell">'
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
            '<line x1="0" x2="100" y1="0" y2="100" stroke="#333"/></svg>'
            'Cecha</th><th>Nazwa</th></tr><tr><td>A</td><td>B</td></tr></table>'
        ], "end")
        if count != 1:
            raise ValueError("Brak powiązania przypisu")
        engine.save_epub(md, path, "Próba wydania", "Autor próbny", asset_root=root)


if __name__ == "__main__":
    main()
