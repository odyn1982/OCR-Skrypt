"""OCR-Skrypt. Lokalny OCR polskich książek, Markdown, HTML i EPUB 3 z NCX."""
import argparse
import ctypes
import gc
import hashlib
import html
import math
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
import warnings
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote

import ocr_export
import ocr_kroj
import ocr_text
from ocr_noty import settle_notes
from ocr_obraz import (
    HIGH_RULE,
    deskew_page,
    detect_footnote_rules,
    detect_standalone_arrows,
    detect_tables_with_cells,
    has_visible_content,
    missed_lines,
    page_angle,
    preprocess_for_ocr,
)
from ocr_reguly import heuristic_cleanup_markdown, unwrap_cross_page_paragraphs
from ocr_slownik import download_all_polish_dicts, load_polish_corrector
from ocr_storage import Checkpoints, atomic, check_paths, digest, key, preflight, publication
from ocr_uklad import (
    assemble_page_markdown,
    drop_cut_column,
    extract_lines_from_result,
    extract_lines_with_boxes,
    ocr_table_to_markdown,
    restore_visual_opening_quotes,
)

VERSION = Path(__file__).with_name("VERSION").read_text(encoding="utf-8").strip()
# Numer karty pochodzi z nvidia-smi. CUDA domyślnie liczy karty od najszybszej, a nie według gniazd.
os.environ.setdefault("CUDA_DEVICE_ORDER", "PCI_BUS_ID")
# PaddleX zmienia tę zmienną przy imporcie. Klucz opisuje żądany profil sesji.
PIR_AT_STARTUP = os.environ.get("FLAGS_enable_pir_api", "default")


# ==============================================================================
# 1. WYKRYWANIE SPRZETU (TYLKO BIBLIOTEKA STANDARDOWA PYTHONA)
# ==============================================================================

def get_cpu_info() -> tuple[str, int]:
    threads = os.cpu_count() or 4
    cpu_name = platform.processor() or "Nieznany procesor"
    if os.name == "nt":
        try:
            import winreg
            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
            ) as key:
                val, _ = winreg.QueryValueEx(key, "ProcessorNameString")
                if val and str(val).strip():
                    cpu_name = str(val).strip()
        except Exception:
            pass
    elif Path("/proc/cpuinfo").exists():
        try:
            for line in Path("/proc/cpuinfo").read_text(errors="ignore").splitlines():
                if line.lower().startswith("model name"):
                    cpu_name = line.split(":", 1)[1].strip()
                    break
        except Exception:
            pass
    return cpu_name, threads


def get_ram_gb() -> float:
    if os.name == "nt":
        try:
            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]
            stat = MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                return stat.ullTotalPhys / (1024 ** 3)
        except Exception:
            pass
    else:
        try:
            for line in Path("/proc/meminfo").read_text(errors="ignore").splitlines():
                if line.startswith("MemTotal:"):
                    kb = int(line.split()[1])
                    return kb / (1024 ** 2)
        except Exception:
            pass
    return 0.0


def infer_cc_from_name(gpu_name: str) -> float:
    u = gpu_name.upper()
    if re.search(r"\bRTX\s*50\d\d|\bB[12]00", u):
        return 10.0
    if re.search(r"\bRTX\s*40\d\d|\bL40|\bL4\b|\bADA\b", u):
        return 8.9
    if re.search(r"\bRTX\s*30\d\d|\bA[2456]000|\bA10\b|\bA30\b|\bA40\b", u):
        return 8.6
    if re.search(r"\bRTX\s*20\d\d|\bGTX\s*16\d\d|\bT4\b|\bTITAN\s*RTX", u):
        return 7.5
    if re.search(r"\bGTX\s*10\d\d|\bP[12456]000|\bTITAN\s*X", u):
        return 6.1
    if re.search(r"\bGTX\s*9\d\d", u):
        return 5.2
    return 0.0


def find_nvidia_smi() -> str | None:
    exe = shutil.which("nvidia-smi")
    if exe:
        return exe
    for cand in (
        r"C:\Windows\System32\nvidia-smi.exe",
        r"C:\Program Files\NVIDIA Corporation\NVSMI\nvidia-smi.exe",
    ):
        if Path(cand).exists():
            return cand
    return None


def detect_nvidia_gpus() -> list[dict]:
    smi = find_nvidia_smi()
    if not smi:
        return []

    gpus: list[dict] = []
    try:
        res = subprocess.run(
            [smi, "--query-gpu=name,memory.total,compute_cap,driver_version", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=6,
        )
        if res.returncode == 0 and res.stdout.strip():
            for line in res.stdout.strip().splitlines():
                parts = [p.strip() for p in line.split(",")]
                if len(parts) >= 3:
                    name = parts[0]
                    vram_mb = float(parts[1]) if re.match(r"^\d+(\.\d+)?$", parts[1]) else 0.0
                    measured = bool(re.fullmatch(r"\d+(?:\.\d+)?", parts[2]))
                    cc = float(parts[2]) if measured else infer_cc_from_name(name)
                    drv = parts[3] if len(parts) >= 4 else ""
                    gpus.append(dict(index=len(gpus), name=name, vram_gb=vram_mb / 1024, cc=cc, driver=drv, estimated=not measured))
            if gpus:
                return gpus
    except Exception as exc:
        warnings.warn(f"Niepełne dane NVIDIA: {exc}")

    try:
        res = subprocess.run(
            [smi, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=6,
        )
        if res.returncode == 0 and res.stdout.strip():
            for line in res.stdout.strip().splitlines():
                parts = [p.strip() for p in line.split(",")]
                if len(parts) >= 2:
                    name = parts[0]
                    vram_mb = float(parts[1]) if re.match(r"^\d+(\.\d+)?$", parts[1]) else 0.0
                    gpus.append(dict(index=len(gpus), name=name, vram_gb=vram_mb / 1024, cc=infer_cc_from_name(name), driver="", estimated=True))
    except Exception as exc:
        warnings.warn(f"Nie udało się odczytać danych NVIDIA: {exc}")

    return gpus


def classify_hardware(cpu_name: str, threads: int, ram_gb: float, gpus: list[dict]) -> dict:
    rec_threads = max(2, min(8, threads // 2 if threads >= 8 else threads))

    best_gpu = None
    if gpus:
        best_gpu = max(
            gpus,
            key=lambda g: (
                1 if (g["cc"] >= 7.0 and g["vram_gb"] >= 6.5) else 0,
                g["vram_gb"],
                g["cc"],
            ),
        )

    if best_gpu and best_gpu["cc"] >= 7.0 and best_gpu["vram_gb"] >= 6.5:
        profile = "GPU_VL"
        title = "PaddleOCR-VL na GPU"
        reason = (f"Kandydat: {best_gpu['name']}, VRAM {best_gpu['vram_gb']:.1f} GB, "
                  f"CC {best_gpu['cc']:.1f}. Wymagany test modelu na wybranym urządzeniu.")
    elif best_gpu:
        profile = "GPU_LEGACY_USE_CPU"
        title = f"PP-OCR na CPU ({rec_threads} wątków — szybki, stabilny, z rekonstrukcją tabel)"
        why_parts = []
        if best_gpu["cc"] > 0 and best_gpu["cc"] < 7.0:
            why_parts.append(f"architektura CC {best_gpu['cc']:.1f} < 7.0")
        if best_gpu["vram_gb"] < 6.5:
            why_parts.append(f"{best_gpu['vram_gb']:.1f} GB VRAM < 6.5 GB")
        why_txt = ", ".join(why_parts) if why_parts else "zbyt małe zasoby GPU"
        reason = (
            f"Karta {best_gpu['name']} ({why_txt}) jest zbyt słaba dla ciężkiego modelu PaddleOCR-VL.\n"
            f"Na tym komputerze najlepiej sprawdzi się lekki PP-OCR na {rec_threads} wątkach CPU."
        )
    else:
        profile = "CPU_ONLY"
        title = f"PP-OCR na CPU ({rec_threads} wątków, z rekonstrukcją tabel)"
        reason = (
            "Nie wykryto karty NVIDIA CUDA.\n"
            f"Zalecany jest lekki i stabilny tryb PP-OCR na {rec_threads} wątkach procesora."
        )

    return dict(
        profile=profile,
        threads=rec_threads,
        cpu_name=cpu_name,
        cpu_threads=threads,
        ram_gb=ram_gb,
        best_gpu=best_gpu,
        rec_title=title,
        reason=reason,
    )


def run_probe_and_write_bat(bat_out: Path) -> None:
    if bat_out.suffix.lower() != ".bat" or bat_out.is_symlink():
        raise ValueError("Profil sprzętu można zapisać tylko w osobnym pliku BAT.")
    cpu_name, threads = get_cpu_info()
    ram_gb = get_ram_gb()
    gpus = detect_nvidia_gpus()
    info = classify_hardware(cpu_name, threads, ram_gb, gpus)

    print("------------------- WYKRYTY SPRZĘT -------------------")
    print(f"  Procesor: {info['cpu_name']} ({info['cpu_threads']} wątków)")
    if info["ram_gb"] > 0:
        print(f"  Pamięć:   {info['ram_gb']:.1f} GB RAM")
    if info["best_gpu"]:
        g = info["best_gpu"]
        cc_txt = f", CC {g['cc']:.1f}" if g["cc"] > 0 else ""
        drv_txt = f", sterownik {g['driver']}" if g["driver"] else ""
        print(f"  GPU:      {g['name']} ({g['vram_gb']:.1f} GB VRAM{cc_txt}{drv_txt})")
    else:
        print("  GPU:      Brak karty NVIDIA (CUDA)")
    print("------------------------------------------------------")
    print(f"  REKOMENDACJA: {info['rec_title']}")
    for line in info["reason"].splitlines():
        print(f"  {line}")
    print("------------------------------------------------------\n")

    bat_lines = [
        f'set "HW_PROFILE={info["profile"]}"',
        f'set "HW_THREADS={info["threads"]}"',
        f'set "HW_GPU={(info["best_gpu"] or {}).get("index", 0)}"',
    ]
    atomic(bat_out, ("\r\n".join(bat_lines) + "\r\n").encode("ascii"))


# ==============================================================================
# 2. EKSPORT WYNIKOW (.MD / .HTML DO DRUKU PDF / .EPUB 3.0 + EPUB 2 NCX)
# ==============================================================================

def apply_polish_html_typography(xhtml_fragment: str) -> str:
    """
    Polska mikrotypografia dla HTML/EPUB:
      1) Akapity wypunktowane polpauza (<p>– tekst</p>) zamienia na
         <p class="dash-item"><span class="dash-mark">–</span>tekst</p>,
         dzieki czemu justowanie nie rozciaga sztucznie spacji po myslniku.
         Pauza (—) otwiera kwestie dialogu, ktora pozostaje zwyklym akapitem.
      2) Wiaze polskie jednoliterowe spojniki (w, z, i, a, o, u, W, Z, I, A, O, U)
         twarda spacja &#160; z nastepnym slowem (likwidacja "sierotek" na koncu wiersza).
    """
    s = re.sub(
        r"<p>([–•])[\s\u00a0]+",
        r'<p class="dash-item"><span class="dash-mark">\1</span>',
        xhtml_fragment,
    )
    s = re.sub(r"<p>—[\s\u00a0]+", '<p><span class="speech-mark">— </span>', s)
    tokens = re.split(r"(<[^>]+>)", s)
    orphan_re = re.compile(r'(?<![A-Za-z\u00C0-\u024F0-9])([wziaouWZIAOU]) (?=[A-Za-z\u00C0-\u024F0-9„"(])')
    out = []
    in_code = False
    for tok in tokens:
        if not tok:
            continue
        if tok.startswith("<"):
            low_t = tok.lower()
            if low_t.startswith(("<code", "<pre", "<svg")):
                in_code = True
            elif low_t.startswith(("</code", "</pre", "</svg")):
                in_code = False
            out.append(tok)
        elif in_code:
            out.append(tok)
        else:
            out.append(orphan_re.sub(r"\1&#160;", tok))
    return "".join(out)


def md_to_html_body(md_text: str) -> str:
    import markdown
    raw = markdown.markdown(
        md_text,
        extensions=["tables", "fenced_code", "sane_lists"],
        output_format="xhtml",
    )
    return apply_polish_html_typography(ocr_export.clean_html(raw))


def save_printable_html(md_text: str, dst_html: Path, title: str, asset_root=None) -> None:
    body = ocr_export.images(md_to_html_body(md_text), asset_root or dst_html.parent)
    doc = f"""<!DOCTYPE html>
<html lang="pl">
<head>
<meta charset="utf-8">
<title>{html.escape(title)}</title>
<style>
  @page {{ size: A5 portrait; margin: 16mm 14mm; }}
  body {{
    max-width: 720px;
    margin: 2rem auto;
    padding: 0 1.2rem;
    font-family: Georgia, "Times New Roman", serif;
    font-size: 11pt;
    line-height: 1.55;
    color: #111;
    text-align: justify;
    hyphens: auto;
  }}
  h1, h2, h3, h4 {{ text-align: center; break-after: avoid; margin: 1.4em 0 0.7em 0; hyphens: none; }}
  h2 {{ font-size: 1.45em; }}
  h3 {{ font-size: 1.2em; }}
  h4 {{ font-size: 1.05em; }}
  p {{ margin: 0 0 0.65em 0; text-indent: 1.4em; }}
  p.center {{ text-align: center; text-indent: 0; margin: 0.9em 0; hyphens: none; }}
  p.right {{ text-align: right; text-indent: 0; margin: 0.6em 0; }}
  li p {{ text-indent: 0; }}
  table {{ border-collapse: collapse; width: 100%; margin: 1em 0; font-size: 9.5pt; text-align: left; }}
  th, td {{ border: 1px solid #333; padding: 5px 7px; text-align: left; vertical-align: top; }}
  th {{ background-color: #f2f2f2; font-weight: bold; }}
  th.diag-cell {{
    position: relative;
    padding: 5px 7px;
    min-width: 10.5em;
    font-size: 0.82em;
    line-height: 1.15;
    vertical-align: middle;
    overflow: hidden;
    -webkit-print-color-adjust: exact;
    print-color-adjust: exact;
  }}
  th.diag-cell .diag-svg {{
    position: absolute;
    top: 0;
    left: 0;
    width: 100%;
    height: 100%;
    pointer-events: none;
  }}
  th.diag-cell .diag-top,
  th.diag-cell .diag-bottom {{
    position: relative;
    z-index: 1;
    margin: 0;
    padding: 0;
    text-indent: 0;
    hyphens: none;
    white-space: nowrap;
  }}
  th.diag-tl-br .diag-top {{ text-align: right; margin-bottom: 1.85em; }}
  th.diag-tl-br .diag-bottom {{ text-align: left; }}
  th.diag-bl-tr .diag-top {{ text-align: left; margin-bottom: 1.85em; }}
  th.diag-bl-tr .diag-bottom {{ text-align: right; }}
  th.diag-multiline .diag-top {{ margin-bottom: 2.3em; }}
  hr.footnote-sep {{ border: none; border-top: 1px solid #555; width: 32%; margin: 1.1em 0 0.45em 0; }}
  p.footnote {{
    font-size: 8.6pt;
    line-height: 1.38;
    margin: 0.25em 0;
    text-indent: 1.2em;
    color: #222;
  }}
  p.footnote sup {{ font-size: 0.78em; line-height: 0; vertical-align: super; }}
  p.dash-item {{
    margin: 0 0 0.38em 0;
    padding-left: 1.35em;
    text-indent: -0.95em;
    text-align: justify;
  }}
  span.dash-mark {{
    display: inline-block;
    width: 0.95em;
    text-indent: 0;
  }}
  span.speech-mark {{ display: inline-block; width: 1.3em; text-indent: 0; }}
  section.footnotes-sec {{
    margin: 0.35em 0 0.6em 0;
    padding: 0;
  }}
  div.fn-entry {{
    font-size: 8.6pt;
    line-height: 1.4;
    margin: 0.3em 0;
    padding-left: 1.7em;
    text-indent: -1.7em;
    text-align: justify;
    color: #222;
  }}
  div.fn-entry.fn-unnumbered {{ padding-left: 0; text-indent: 0; }}
  span.fn-num {{
    display: inline-block;
    min-width: 1.5em;
    padding-right: 0.2em;
    text-indent: 0;
    font-weight: normal;
  }}
  aside.footnote-body {{
    display: inline;
    margin: 0;
    padding: 0;
    text-indent: 0;
    text-align: justify;
  }}
  p.footnote:target, aside.footnote-body:target {{ background-color: #fff6cc; padding: 1px 3px; border-radius: 3px; }}
  a.fn-ref {{ text-decoration: none; color: #0b5394; font-weight: normal; }}
  a.fn-ref:hover {{ text-decoration: underline; }}
  a.fn-ref sup {{ font-size: 0.74em; line-height: 0; vertical-align: super; padding-left: 1px; }}
  a.fn-back {{ text-decoration: none; color: #0b5394; margin-left: 0.35em; font-size: 0.9em; }}
  a.fn-back:hover {{ text-decoration: underline; }}
  html {{ scroll-behavior: smooth; }}
  img {{ max-width: 100%; height: auto; }}
  @media print {{
    body {{ max-width: none; margin: 0; padding: 0; }}
  }}
</style>
</head>
<body>
{body}
</body>
</html>
"""
    dst_html.write_text(doc, encoding="utf-8")


def build_valid_xhtml_doc(sec_title: str, sec_md: str, *, rendered=False) -> str:
    body_xhtml = sec_md if rendered else md_to_html_body(sec_md)
    xhtml_doc = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<!DOCTYPE html>\n'
        '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="pl" lang="pl">\n'
        "<head>\n"
        f"  <title>{html.escape(sec_title)}</title>\n"
        '  <link rel="stylesheet" type="text/css" href="style.css"/>\n'
        "</head>\n"
        f"<body>\n{body_xhtml}\n</body>\n"
        "</html>\n"
    )
    ET.fromstring(xhtml_doc.encode("utf-8"))
    return xhtml_doc


def save_epub(md_text: str, dst_epub: Path, title: str, author: str = "", asset_root=None) -> None:
    sections = ocr_export.rendered_sections(md_to_html_body(md_text), title)
    navigation, ncx_tree, toc_depth = ocr_export.navigation(sections)
    known_images = set()

    book_id = f"urn:uuid:{uuid.uuid4()}"
    modified_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    css = (
        "body { font-family: Georgia, serif; line-height: 1.5; text-align: justify; margin: 0.55em 0.65em; }\n"
        "h1, h2, h3, h4 { text-align: center; break-after: avoid; page-break-after: avoid; margin: 1.2em 0 0.6em 0; }\n"
        "h2 { font-size: 1.45em; }\n"
        "h3 { font-size: 1.2em; }\n"
        "h4 { font-size: 1.05em; }\n"
        "p { margin: 0 0 0.58em 0; text-indent: 1.3em; }\n"
        "p.center { text-align: center; text-indent: 0; margin: 0.9em 0; }\n"
        "p.right { text-align: right; text-indent: 0; margin: 0.6em 0; }\n"
        "li p { text-indent: 0; }\n"
        "p.dash-item { margin: 0 0 0.36em 0; padding-left: 1.35em; text-indent: -0.95em; text-align: justify; }\n"
        "span.dash-mark { display: inline-block; width: 0.95em; text-indent: 0; }\n"
        "span.speech-mark { display: inline-block; width: 1.3em; text-indent: 0; }\n"
        "table { border-collapse: collapse; width: 100%; max-width: 100%; table-layout: fixed; margin: 0.8em 0; font-size: 0.78em; line-height: 1.28; text-align: left; word-wrap: break-word; overflow-wrap: break-word; hyphens: auto; -webkit-hyphens: auto; }\n"
        "tr { break-inside: avoid; page-break-inside: avoid; }\n"
        "th, td { border: 1px solid #333; padding: 3px 4px; vertical-align: top; word-wrap: break-word; overflow-wrap: break-word; }\n"
        "th { background-color: #f0f0f0; font-weight: bold; }\n"
        "th.diag-cell { position: relative; padding: 4px 5px; width: 30%; min-width: 0; font-size: 0.96em; line-height: 1.15; vertical-align: middle; overflow: hidden; }\n"
        "th.diag-cell .diag-svg { position: absolute; top: 0; left: 0; width: 100%; height: 100%; }\n"
        "th.diag-cell .diag-top, th.diag-cell .diag-bottom { position: relative; z-index: 1; margin: 0; padding: 0; text-indent: 0; hyphens: none; white-space: normal; }\n"
        "th.diag-tl-br .diag-top { text-align: right; margin-bottom: 2.75em; }\n"
        "th.diag-tl-br .diag-bottom { text-align: left; }\n"
        "th.diag-bl-tr .diag-top { text-align: left; margin-bottom: 2.75em; }\n"
        "th.diag-bl-tr .diag-bottom { text-align: right; }\n"
        "th.diag-multiline .diag-top { margin-bottom: 3.1em; }\n"
        "hr.footnote-sep { border: none; border-top: 1px solid #555; width: 32%; margin: 1em 0 0.4em 0; }\n"
        "section.footnotes-sec { margin: 0.35em 0 0.6em 0; padding: 0; }\n"
        "div.fn-entry { font-size: 0.84em; line-height: 1.42; margin: 0.32em 0; padding-left: 1.65em; text-indent: -1.65em; text-align: justify; color: #222; }\n"
        "div.fn-entry.fn-unnumbered { padding-left: 0; text-indent: 0; }\n"
        "span.fn-num { display: inline-block; min-width: 1.45em; padding-right: 0.2em; text-indent: 0; }\n"
        "aside.footnote-body { display: inline; margin: 0; padding: 0; text-indent: 0; text-align: justify; }\n"
        "p.footnote { font-size: 0.80em; line-height: 1.38; margin: 0.25em 0; text-indent: 0; color: #222; }\n"
        "a.fn-ref { text-decoration: none; color: #0b5394; }\n"
        "a.fn-ref sup { font-size: 0.74em; line-height: 0; vertical-align: super; }\n"
        "a.fn-back { text-decoration: none; color: #0b5394; margin-left: 0.35em; }\n"
    )

    with zipfile.ZipFile(dst_epub, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        # 1. mimetype jako pierwszy wpis, bez kompresji i bez dodatkowych pol
        mi = zipfile.ZipInfo("mimetype")
        mi.compress_type = zipfile.ZIP_STORED
        zf.writestr(mi, b"application/epub+zip")

        # 2. META-INF/container.xml
        zf.writestr(
            "META-INF/container.xml",
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">\n'
            "  <rootfiles>\n"
            '    <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>\n'
            "  </rootfiles>\n"
            "</container>\n",
        )
        zf.writestr("OEBPS/style.css", css)

        manifest_items = [
            '    <item id="css" href="style.css" media-type="text/css"/>',
            '    <item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
            '    <item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>',
        ]
        spine_items = []

        # Mapa odsyłaczy całej publikacji, również ręcznych odnośników między rozdziałami.
        rendered_secs: list[tuple[int, str, str, str]] = []
        anchor_to_file: dict[str, str] = {}
        for idx, (_, sec_title, sec_md) in enumerate(sections, start=1):
            fname = f"sec_{idx:04d}.xhtml"
            xhtml_doc = ocr_export.images(build_valid_xhtml_doc(sec_title, sec_md, rendered=True),
                                           asset_root or dst_epub.parent, zf, manifest_items, known_images)
            # Dodaj atrybuty EPUB 3 (noteref / footnote) dla czystego okna popup w Calibre / Kindle / Apple Books
            xhtml_doc = re.sub(r'(<a\s+class="fn-ref")(?![^>]*epub:type)', r'\1 epub:type="noteref"', xhtml_doc)
            xhtml_doc = re.sub(r'(<(?:aside|p)\s+class="footnote(?:-body)?")(?![^>]*epub:type)', r'\1 epub:type="footnote"', xhtml_doc)
            for aid in re.findall(r'\sid="([^"]+)"', xhtml_doc):
                name = html.unescape(aid)
                if name in anchor_to_file:
                    raise ValueError(f"Powtórzony identyfikator w książce: {name}")
                anchor_to_file[name] = fname
            rendered_secs.append((idx, sec_title, fname, xhtml_doc))

        def _resolve_epub_href(m: re.Match, cur_fname: str) -> str:
            target_file = anchor_to_file.get(unquote(html.unescape(m[1])))
            if target_file and target_file != cur_fname:
                return f'href="{target_file}#{m[1]}"'
            return m[0]

        for idx, sec_title, fname, xhtml_doc in rendered_secs:
            if anchor_to_file:
                xhtml_doc = re.sub(
                    r'(?<=\s)href="#([^"]+)"',
                    lambda m, cf=fname: _resolve_epub_href(m, cf),
                    xhtml_doc,
                )
            zf.writestr(f"OEBPS/{fname}", xhtml_doc.encode("utf-8"))
            props = ' properties="svg"' if '<svg' in xhtml_doc else ''
            manifest_items.append(f'    <item id="s{idx:04d}" href="{fname}" media-type="application/xhtml+xml"{props}/>')
            spine_items.append(f'    <itemref idref="s{idx:04d}"/>')

        # 3. OEBPS/nav.xhtml (EPUB 3)
        nav_xhtml = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<!DOCTYPE html>\n'
            '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="pl" lang="pl">\n'
            "<head>\n"
            "  <title>Spis treści</title>\n"
            '  <link rel="stylesheet" type="text/css" href="style.css"/>\n'
            "</head>\n"
            "<body>\n"
            '  <nav epub:type="toc" id="toc">\n'
            "    <h1>Spis treści</h1>\n"
            "    <ol>\n"
            + navigation
            + "\n    </ol>\n"
            "  </nav>\n"
            "</body>\n"
            "</html>\n"
        )
        zf.writestr("OEBPS/nav.xhtml", nav_xhtml.encode("utf-8"))

        # 4. OEBPS/toc.ncx (EPUB 2 / kompatybilnosc z czytnikami Windows i Kindle)
        toc_ncx = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">\n'
            "  <head>\n"
            f'    <meta name="dtb:uid" content="{book_id}"/>\n'
            f'    <meta name="dtb:depth" content="{toc_depth}"/>\n'
            '    <meta name="dtb:totalPageCount" content="0"/>\n'
            '    <meta name="dtb:maxPageNumber" content="0"/>\n'
            "  </head>\n"
            f"  <docTitle><text>{html.escape(title)}</text></docTitle>\n"
            "  <navMap>\n"
            + ncx_tree
            + "\n  </navMap>\n"
            "</ncx>\n"
        )
        zf.writestr("OEBPS/toc.ncx", toc_ncx.encode("utf-8"))

        # 5. OEBPS/content.opf (EPUB 3.0 z obowiazkowym dcterms:modified oraz toc="ncx")
        author_tag = f"    <dc:creator>{html.escape(author)}</dc:creator>\n" if author else ""
        opf = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="BookId">\n'
            '  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">\n'
            f'    <dc:identifier id="BookId">{book_id}</dc:identifier>\n'
            f"    <dc:title>{html.escape(title)}</dc:title>\n"
            f"{author_tag}"
            "    <dc:language>pl</dc:language>\n"
            f'    <meta property="dcterms:modified">{modified_iso}</meta>\n'
            "  </metadata>\n"
            "  <manifest>\n"
            + "\n".join(manifest_items)
            + "\n  </manifest>\n"
            '  <spine toc="ncx">\n'
            + "\n".join(spine_items)
            + "\n  </spine>\n"
            "</package>\n"
        )
        zf.writestr("OEBPS/content.opf", opf.encode("utf-8"))
    ocr_export.validate(dst_epub)

def format_eta(seconds: float) -> str:
    if seconds < 0 or not math.isfinite(seconds):
        return "--:--"
    sec = int(round(seconds))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}h {m:02d}m {s:02d}s" if h > 0 else f"{m:02d}m {s:02d}s"


# ==============================================================================
# 3. URUCHOMIENIE SILNIKOW OCR (VL GPU / TURBO GPU / CPU)
# ==============================================================================

def check_paddle_gpu(index=None) -> str:
    import paddle
    count = paddle.device.cuda.device_count() if paddle.device.is_compiled_with_cuda() else 0
    if index is None and count:
        # Wybieraj spośród urządzeń rzeczywiście widocznych w bieżącym procesie.
        gpus = []
        for i in range(count):
            props = paddle.device.cuda.get_device_properties(i)
            cc = getattr(props, "major", 0) + getattr(props, "minor", 0) / 10
            gpus.append(dict(index=i, name=props.name, cc=cc or infer_cc_from_name(props.name),
                             vram_gb=props.total_memory / (1024 ** 3)))
        index = classify_hardware("", os.cpu_count() or 1, 0, gpus)["best_gpu"]["index"]
    if index is not None and 0 <= index < count:
        props = paddle.device.cuda.get_device_properties(index)
        device = f"gpu:{index}"
        if hasattr(paddle, "set_device"):
            paddle.set_device(device)
            if paddle.device.get_device() != device:
                raise RuntimeError(f"Nie potwierdzono wybranego urządzenia {device}.")
        print(f"[GPU] {device} {props.name}")
        return device
    raise RuntimeError("Brak wybranego urządzenia CUDA. Uruchom tryb CPU.")


def free_gpu_cache() -> None:
    try:
        import paddle
        if paddle.device.is_compiled_with_cuda():
            paddle.device.cuda.empty_cache()
    except Exception:
        pass


def load_vl_pipeline(device: str):
    from paddleocr import PaddleOCRVL
    try:
        return PaddleOCRVL(device=device, use_doc_orientation_classify=False, use_doc_unwarping=False)
    except TypeError as exc:
        if "unexpected keyword" not in str(exc):
            raise
        return PaddleOCRVL(device=device)


def load_ppocr_pipeline(device: str, threads: int):
    from paddleocr import PaddleOCR
    # Położenie wyrazów w wierszu pozwala rozpoznać krój każdego z nich i odsyłacze do przypisów.
    options = dict(lang="pl", device=device, return_word_box=True)
    if device == "cpu":
        options.update(cpu_threads=threads, enable_mkldnn=False)
    try:
        return PaddleOCR(**options, use_doc_orientation_classify=False, use_doc_unwarping=False,
                         use_textline_orientation=False)
    except TypeError as exc:
        if "unexpected keyword" not in str(exc):
            raise
        return PaddleOCR(**options)

def render_page(doc, page_no, scale):
    with closing(doc[page_no - 1]) as page:
        limit = int(os.getenv("OCR_MAX_PIXELS", "24000000"))
        width, height = page.get_size()
        if not all(math.isfinite(v) and v > 0 for v in (width, height, scale)):
            raise ValueError(f"Strona {page_no}: nieprawidłowy rozmiar strony PDF.")
        pixels = math.ceil(width * scale) * math.ceil(height * scale)
        if pixels > limit:
            raise ValueError(f"Strona {page_no}: raster {pixels} px przekracza limit OCR_MAX_PIXELS={limit}.")
        with closing(page.render(scale=scale)) as bitmap:
            return bitmap.to_pil().convert("RGB").copy()


def read_missed(image, found, predict, page_no):
    """
    Przeczytaj ponownie wiersze, których detektor modelu nie zaznaczył. Zwraca wyniki do dołączenia
    oraz położenie wierszy, których nadal nie udało się odczytać.
    """
    import cv2
    import numpy as np
    pad, extra, unread = 16, [], []
    for x0, y0, x1, y1 in missed_lines(image[:, :, 0], [box[:4] for box in extract_lines_with_boxes(found)]):
        left, top = max(0, x0 - 12), max(0, y0 - 6)
        crop = cv2.copyMakeBorder(image[top:y1 + 7, left:x1 + 13], pad, pad, pad, pad,
                                  cv2.BORDER_CONSTANT, value=(255, 255, 255))
        kept = {key: [] for key in ("rec_texts", "rec_polys", "text_word", "text_word_boxes")}
        for result in predict(crop):
            data = result.json["res"] if hasattr(result, "json") and isinstance(result.json, dict) and "res" in result.json else result
            if not isinstance(data, dict) or data.get("rec_polys") is None or not len(data["rec_polys"]):
                continue
            words, places = data.get("text_word"), data.get("text_word_boxes")
            for k, (text, poly) in enumerate(zip(data["rec_texts"], data["rec_polys"])):
                poly = np.asarray(poly, dtype=np.float32) + (left - pad, top - pad)
                if sum(c.isalnum() for c in str(text)) < 3 or not y0 < poly[:, 1].mean() < y1:
                    continue
                known = words is not None and places is not None and k < len(words) and k < len(places)
                kept["rec_texts"].append(text)
                kept["rec_polys"].append(poly)
                kept["text_word"].append(list(words[k]) if known else [])
                kept["text_word_boxes"].append(
                    np.asarray(places[k], dtype=np.float32).reshape(-1, 4) + (left - pad, top - pad) * 2 if known else [])
        if kept["rec_texts"]:
            extra.append(kept)
        else:
            unread.append((x0, y0, x1, y1))
            warnings.warn(f"Strona {page_no}: nie odczytano wiersza na wysokości {round(100 * y0 / len(image))}%.")
    return extra, unread


def pp_page(doc, page_no, image, predict, book=None):
    import cv2
    import numpy as np
    # Wykryj kąt raz. Zastosuj tę samą geometrię na obu renderach.
    base = cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)
    angle = page_angle(base)
    aligned = deskew_page(base, angle)
    del base
    height, width = aligned.shape[:2]
    tables = detect_tables_with_cells(aligned, aligned=True)
    exclusions = [t["bbox"] for t in tables]
    arrows = detect_standalone_arrows(aligned, exclude_bboxes=exclusions)
    rules = detect_footnote_rules(aligned, exclude_bboxes=exclusions)
    masked = aligned.copy() if tables or arrows or rules else aligned
    blocks, notes, zones, book = [], [], [], [] if book is None else book
    if tables or rules:
        hi = cv2.cvtColor(np.asarray(render_page(doc, page_no, 4.2)), cv2.COLOR_RGB2BGR)
        hi = deskew_page(hi, angle)
        ry, rx = hi.shape[0] / height, hi.shape[1] / width
        for table in tables:
            x0, y0, x1, y1 = table["bbox"]
            block = ocr_table_to_markdown(aligned, table, predict, hi_img_bgr=hi, hi_ratio=ry)
            if "[komórka do sprawdzenia]" in block or not re.sub(r"<[^>]*>|[\s|\-]", "", block):
                warnings.warn(f"Strona {page_no}: niepełna tabela, powtarzam odczyt całego obszaru.")
                retry = extract_lines_from_result(predict(aligned[y0:y1, x0:x1]))
                if retry:
                    block += "\n\n**Odczyt pomocniczy tabeli**\n\n" + " ".join(x[2] for x in retry)
                else:
                    block += "\n\n[Tabela wymaga sprawdzenia na skanie]"
            blocks.append((float(y0), block, x0, x1))
            masked[max(0, y0 - 2):y1 + 2, max(0, x0 - 2):x1 + 2] = 255
        for fy, (_, y, w, h) in rules:
            if any(box[3] > y for box in exclusions):
                warnings.warn("Tabela w strefie przypisu. Pozostały tekst zachowano w odczycie strony.")
                continue
            start = round((y + h + 2) * ry)
            crop = hi[start:, :]
            if len(crop) >= 16:
                pad = 16
                padded = cv2.copyMakeBorder(preprocess_for_ocr(crop), pad, pad, pad, pad,
                                             cv2.BORDER_CONSTANT, value=(255, 255, 255))
                found = list(predict(padded) or [])
                extra_note, missed_note = read_missed(padded, found, predict, page_no)
                found.extend(extra_note)
                lines = restore_visual_opening_quotes(padded, ocr_kroj.opening_quotes(padded, extract_lines_with_boxes(found), found))
                lines = [line for line in lines if line[0] is not None]
            else:
                lines = []
            first = min(lines, key=lambda line: line[:2])[2].translate(ocr_kroj.RAISED) if lines else ""
            wide = w > .48 * width
            if (lines and (wide or y < HIGH_RULE * height) and not re.match(r"\W{0,2}(?:\d{1,3}(?!\d)|\*)", first)
                    and not (wide and first[:1].islower())):
                continue
            if lines:
                marker = ocr_text.review_note(page_no)
                if missed_note and not any(b[1] == marker for b in blocks):
                    blocks.append((fy - 1.0, marker))
                zones.append((padded, lines, found, start, pad))
                blocks.append((fy, '<hr class="footnote-sep"/>'))
                masked[max(0, y - 2):, :] = 255
            else:
                warnings.warn("Brak odczytu strefy przypisu. Pozostawiono ją w OCR strony.")
        del hi
    for _, _, _, (x, y, w, h) in arrows:
        masked[max(0, y-2):y+h+2, max(0, x-2):x+w+2] = 255
    body = preprocess_for_ocr(masked)
    found = list(predict(body) or [])
    extra, unread = read_missed(body, found, predict, page_no)
    found += extra
    marker = ocr_text.review_note(page_no)
    if unread and not any(b[1] == marker for b in blocks):
        blocks.append((float(unread[0][1]), marker))
    boxes, cut = drop_cut_column(extract_lines_with_boxes(found), width)
    if cut:
        warnings.warn(f"Strona {page_no}: pominięto tekst sąsiedniej strony ucięty krawędzią skanu (wierszy: {cut}).")
    if not boxes and has_visible_content(masked[:, :, 0]):
        found = predict(masked)
        boxes = extract_lines_with_boxes(found)
        if not boxes:
            warnings.warn(f"Strona {page_no}: nie rozpoznano części widocznej treści.")
            # Znacznik nalezy do tresci strony, wiec stoi przed kreska przypisow.
            if not any(b[1] == marker for b in blocks):
                blocks.append((min((b[0] for b in blocks if "footnote-sep" in b[1]), default=height) - 1.0,
                               marker))
    boxes = restore_visual_opening_quotes(body, ocr_kroj.opening_quotes(body, boxes, found))
    items, sizes = ocr_kroj.style(body, boxes, found, book)
    # Noty mierzymy po tekście strony, bo to on mówi, jak gruby jest zwykły druk.
    for padded, lines, printed, start, pad in zones:
        for y0, x0, text, x1, y1 in ocr_kroj.style(padded, lines, printed, book)[0]:
            notes.append(((start + max(0, y0 - pad)) / ry, max(0, x0 - pad) / rx, text,
                          max(0, x1 - pad) / rx, (start + max(0, y1 - pad)) / ry))
    items = items + notes
    if all(it[0] is not None for it in items):
        items.extend((y, x, sym, box[0] + box[2], box[1] + box[3]) for y, x, sym, box in arrows)
    else:
        items.extend((None, None, sym) for _, _, sym, _ in arrows)
    return assemble_page_markdown(items, height, blocks, sizes)


def vl_page(model, image, cache, out_dir):
    """Oddzielny folder na każdą predykcję. Zachowuj tylko wskazane ilustracje."""
    from urllib.parse import quote

    from ocr_storage import atomic
    assets = {}
    chunks = []
    with tempfile.TemporaryDirectory(dir=cache.root) as tmp:
        path = Path(tmp) / "strona.png"
        image.save(path)
        for i, obj in enumerate(model.predict(str(path))):
            dest = Path(tmp) / str(i)
            dest.mkdir()
            obj.save_to_markdown(save_path=str(dest))
            for md in sorted(dest.rglob("*.md")):
                def relocate(match):
                    src = (md.parent / unquote(match[2])).resolve()
                    if not src.is_relative_to(dest.resolve()) or not src.is_file():
                        raise ValueError(f"Brak ilustracji VL {src.name}")
                    sha = digest(src)
                    item = cache.root / "img" / (sha[:16] + src.suffix.lower())
                    atomic(item, src.read_bytes())
                    assets[item.relative_to(cache.root).as_posix()] = sha
                    return match[1] + quote(item.relative_to(out_dir).as_posix()) + match[3]
                chunks.append(re.sub(r'(!\[[^\]]*\]\(|<img\b[^>]*?src=")([^")]+)([")])',
                                     relocate, md.read_text(encoding="utf-8").strip()))
    return "\n\n".join(chunks), assets


def remove_phrases(pages, phrases, corrector, first_page=None):
    """Usuń wskazane teksty i wypisz, gdzie ich nie było. Bez numerów stron dla gotowego pliku MD."""
    pages, counts = ocr_text.remove_repeated(pages, phrases, corrector.is_valid_any_case if corrector else None)
    for phrase, found in zip(phrases, counts):
        if not any(found):
            print(f"[UWAGA] Nie znaleziono tekstu „{phrase}”. Sprawdź pisownię w wyniku OCR.")
        elif first_page is None:
            print(f"[USUNIĘTO] „{phrase}”, liczba miejsc: {sum(found)}")
        else:
            missing = [str(n) for n, count in enumerate(found, first_page) if not count]
            more = " i dalsze" if len(missing) > 20 else ""
            print(f"[USUNIĘTO] „{phrase}” na {len(found) - len(missing)} z {len(found)} stron."
                  + (f" Nie znaleziono na stronach: {', '.join(missing[:20])}{more}" if missing else ""))
    return pages


def relocate_images(md, source, destination):
    """Przenieś adresy ilustracji w MD, nie zmieniając istniejących zasobów."""
    urls = [m[2] for m in ocr_export.IMAGE_SRC.finditer(md_to_html_body(md))]
    if not urls:
        return md
    folder = destination / "ocr-images"
    folder.mkdir(parents=True, exist_ok=True)
    if folder.resolve() != destination.resolve() / folder.name:
        raise ValueError("Katalog ilustracji wskazuje poza katalog wyniku.")
    changes = {}
    for url in dict.fromkeys(urls):
        kind, data = ocr_export.local_image(source, url)
        sha = hashlib.sha256(data).hexdigest()
        target = folder / f"{sha}.{kind.lower()}"
        if target.is_symlink():
            raise ValueError(f"Niedozwolony cel ilustracji {target}")
        try:
            with target.open("xb") as stream:
                stream.write(data)
        except FileExistsError:
            pass
        if not target.is_file() or digest(target) != sha:
            raise OSError(f"Niepoprawna kopia ilustracji {target}")
        changes[html.unescape(url)] = target.relative_to(destination).as_posix()

    def replace(match):
        address = html.unescape(match[2])
        return match[1] + changes.get(address, match[2])

    # Obraz Markdown, definicja odnośnika, znacznik HTML.
    pattern = (r"""(!\[[^\]\n]*\]\(\s*<?|^[ ]{0,3}\[[^\]\n]+\]:[ \t]*<?|<img\b[^>]*?\bsrc\s*=\s*["']?)"""
               r"""([^"'\n)>]+?)(?=>|["']|\s+["'(]|\)|[ \t]*$)""")
    moved = re.sub(pattern, replace, md, flags=re.I | re.M)
    actual = [m[2] for m in ocr_export.IMAGE_SRC.finditer(md_to_html_body(moved))]
    if actual != [changes[html.unescape(url)] for url in urls]:
        raise ValueError("Nie można bezpiecznie przenieść ilustracji. Zapisz MD obok źródła.")
    return moved


def finalize(pages, target, corrector, heuristics, mode, title, author, root, merge=True, restore_code=None):
    valid = corrector.is_valid_any_case if corrector else None
    pages, numbers = ocr_text.remove_page_numbers(pages) if merge else (pages, 0)
    if numbers:
        print(f"[USUNIĘTO] Numery stron, liczba miejsc: {numbers}")
    pages = [ocr_kroj.resolve_tails(page, valid) for page in pages]
    # Nazwa własna, której nie ma w słowniku, powtarza się zwykle na innych stronach książki.
    words = Counter(word for page in pages for word in re.findall(r"[^\W\d_]{3,}", re.sub(
        rf"\w*[{ocr_kroj.GAP}{ocr_kroj.WEAK}]\w*", " ", page).lower()))
    seen = {word for word, count in words.items() if count > 1}
    pages = settle_notes([ocr_kroj.resolve_gaps(page, valid, seen) for page in pages])
    pages = [ocr_text.resolve_breaks(page, valid) for page in pages]
    if heuristics and merge:
        pages = ocr_text.remove_running_heads(pages)
    # Odsyłacze trzeba powiązać, zanim akapit przejdzie na stronę z innymi notami.
    pages, links = ocr_text.link_notes(pages, mode)
    if heuristics and merge:
        pages = unwrap_cross_page_paragraphs(pages, valid)
    if corrector:
        corrector.prepare_corpus(pages)
        pages = [corrector.correct_markdown(p)[0] for p in pages]
    text = ocr_text.join_pages(pages)
    if heuristics:
        text, _ = heuristic_cleanup_markdown(text, valid)
    text = ocr_kroj.publish(text)
    if not merge and target.parent.resolve() != Path(root).resolve():
        text = relocate_images(text, root, target.parent)
        root = target.parent
    if restore_code:
        text = restore_code(text)
    with publication(target) as staged:
        staged.write_text(text, encoding="utf-8")
        save_printable_html(text, staged.with_suffix(".html"), title, root)
        save_epub(text, staged.with_suffix(".epub"), title, author, root)
    print(f"GOTOWE! {target} + HTML + EPUB, powiązane przypisy: {links}")
    return target


def run_ocr_job(input_pdf: Path, output_md: Path, mode: str, threads: int = 8,
                start_page: int = 1, end_page: int | None = None, title=None, author="",
                use_dict=True, footnotes_mode="bottom", use_heuristics=True, gpu_index=None,
                model_revision="default", refresh=False, remove=()):
    import numpy as np
    import pypdfium2 as pdfium
    ocr_text.check_phrases(remove)
    input_pdf, output_md = Path(input_pdf), Path(output_md)
    cache_base = check_paths(input_pdf, output_md)
    if threads < 1:
        raise ValueError("Wymagana dodatnia liczba wątków.")
    with closing(pdfium.PdfDocument(str(input_pdf))) as doc:
        last = len(doc) if end_page is None else end_page
        if not 1 <= start_page <= last <= len(doc):
            raise ValueError(f"Zakres musi mieścić się w 1–{len(doc)}. Podano {start_page}–{last}.")
        if start_page != 1 or last != len(doc):
            output_md = output_md.with_name(f"{output_md.stem}_str_{start_page}-{last}.md")
            check_paths(input_pdf, output_md)
        preflight(output_md)
        device = "cpu" if mode == "cpu" else check_paddle_gpu(gpu_index)
        scale = {"vl": 2.5, "turbo": 3.2, "cpu": 3.0}[mode]
        settings = dict(mode=mode, device=device, lang="pl", scale=scale, detail=4.2,
                        model=model_revision, threads=threads,
                        pir=PIR_AT_STARTUP)
        cache = Checkpoints(input_pdf, cache_base, settings)
        pages, model, book = [], None, []
        executed = 0
        start = time.monotonic()
        print(f"[PRACA] {cache.root} | {mode}, {device} | {settings['model']}")
        context = ""
        ready = {} if refresh else {p: cache.record(p) for p in range(start_page, last + 1)}
        pending = last - start_page + 1 - sum(entry is not None for entry in ready.values())
        for page_no in range(start_page, last + 1):
            entry = ready.pop(page_no, None)
            if entry is not None:
                if entry["context"] == context:
                    pages.append(entry["raw"])
                    if entry["print"]:
                        book.extend(entry["print"])
                        context = key([context, entry["print"]])
                    print(f"[POMINIĘTO] {page_no}/{last}")
                    continue
                pending += 1
            previous = len(book)
            if model is None:
                if mode == "vl":
                    model = load_vl_pipeline(device)
                else:
                    if device == "cpu":
                        for flag in ("FLAGS_use_mkldnn", "FLAGS_enable_mkldnn", "FLAGS_use_onednn"):
                            os.environ[flag] = "0"
                    model = load_ppocr_pipeline(device, threads)
            image = render_page(doc, page_no, scale)
            assets = {}
            if mode != "vl":
                def predict(im):
                    nonlocal model, device
                    try:
                        return list(model.predict(im))
                    except NotImplementedError:
                        if device == "cpu":
                            raise
                        warnings.warn(f"Strona {page_no}: niedostępna operacja GPU. Ponawiam na CPU.")
                        device = "cpu"
                        model = load_ppocr_pipeline(device, threads)
                        return list(model.predict(im))
            with closing(image):
                if mode == "vl":
                    raw, assets = vl_page(model, image, cache, output_md.parent)
                else:
                    raw = pp_page(doc, page_no, image, predict, book)
                note = ocr_text.review_note(page_no)
                if not raw.strip() and has_visible_content(np.array(image.convert("L"))):
                    raw = note
                state = "unread" if ocr_text.REVIEW.search(raw) else "ok" if raw.strip() else "blank"
            # Stanu „unread” nie wznawiamy z cache, więc kolejne uruchomienie ponowi odczyt strony.
            # Nie ponawiaj z cache GPU stron odczytanych po awaryjnej zmianie urządzenia.
            measures = [float(v) for v in book[previous:]]
            cache.write(page_no, raw, device, state if device == settings["device"] else "fallback",
                        assets, context, measures)
            if measures:
                context = key([context, measures])
            pages.append(raw)
            executed += 1
            if mode == "vl" or (device != "cpu" and executed % 20 == 0):
                free_gpu_cache()
            dt = time.monotonic() - start
            print(f"[{state}] {page_no}/{last}, {device}, {len(raw)} znaków, ETA {format_eta(dt / executed * (pending-executed))}")
        review = [n for n, raw in enumerate(pages, start_page) if ocr_text.REVIEW.search(raw)]
        if review and all(not raw or raw == ocr_text.review_note(n) for n, raw in enumerate(pages, start_page)):
            raise RuntimeError(f"Nie odczytano stron z widoczną treścią: {review}. Nie utworzono pustej książki.")
        if digest(input_pdf) != cache.identity["source"]:
            raise RuntimeError("Dokument zmienił się w czasie przetwarzania.")
    del model
    gc.collect()
    corrector = load_polish_corrector(Path(__file__).parent) if use_dict else None
    if use_dict and corrector is None:
        raise RuntimeError("Brak słownika. Pobierz słowniki lub użyj --no-dict.")
    pages = remove_phrases(pages, remove, corrector, start_page)
    result = finalize(pages, output_md, corrector, use_heuristics, footnotes_mode,
                      title or input_pdf.stem, author, output_md.parent)
    if review:
        expected = Counter(m[0] for page in pages for m in ocr_text.REVIEW.finditer(page))
        written = Counter(ocr_text.REVIEW.findall(result.read_text(encoding="utf-8")))
        message = ("Miejsca oznaczono w tekście." if expected and written == expected
                   else "Brakuje oznaczeń w wyniku. Porównaj wymienione strony ze skanem.")
        print(f"[DO SPRAWDZENIA] Strony PDF z nieodczytaną treścią: {', '.join(map(str, review))}. {message}")
    return result


def run_fix_existing_file(input_md: Path, footnotes_mode="bottom", use_heuristics=True,
                          title=None, author="", use_dict=True, output=None, remove=()):
    ocr_text.check_phrases(remove)
    corrector = load_polish_corrector(Path(__file__).parent) if use_dict else None
    if use_dict and corrector is None:
        raise RuntimeError("Brak polskiego słownika. Użyj --no-dict albo pobierz słowniki.")
    suffix = "_popr_koniec" if footnotes_mode == "end" else "_popr"
    target = check_paths(input_md, output or input_md.with_name(input_md.stem + suffix + ".md"))
    preflight(target)
    raw, restore_code = ocr_text.mask_code(input_md.read_text(encoding="utf-8-sig"))
    pages = remove_phrases([ocr_kroj.restore(raw)], remove, corrector)
    return finalize(pages, target, corrector, use_heuristics, footnotes_mode,
                    title or input_md.stem, author, input_md.parent, merge=False, restore_code=restore_code)


def main():
    parser = argparse.ArgumentParser(description=f"OCR-Skrypt v{VERSION} — polskie książki i przypisy")
    parser.add_argument("--version", action="version", version=f"OCR-Skrypt v{VERSION}")
    tasks = parser.add_mutually_exclusive_group(required=True)
    tasks.add_argument("--probe-bat", type=Path)
    tasks.add_argument("--download-dicts", action="store_true")
    tasks.add_argument("--fix-file", type=Path)
    tasks.add_argument("--run", type=Path)
    parser.add_argument("--mode", choices=["cpu", "turbo", "vl"], default="cpu")
    parser.add_argument("--footnotes", choices=["bottom", "end"], default="bottom")
    parser.add_argument("--threads", type=int, default=8)
    parser.add_argument("--start", type=int, default=1)
    parser.add_argument("--end", type=int)
    parser.add_argument("--gpu-index", type=int)
    parser.add_argument("--model-revision", default="default", help="Zmień po ręcznej zmianie wag modelu")
    parser.add_argument("--refresh", action="store_true", help="Wykonaj ponownie odczyt stron")
    parser.add_argument("--remove-text", action="append", default=[], metavar="TEKST",
                        help="Usuń tekst powtarzany na stronach, np. adres. Opcję można podać kilka razy")
    parser.add_argument("--no-dict", action="store_true")
    parser.add_argument("--no-heuristics", action="store_true")
    parser.add_argument("--title")
    parser.add_argument("--author", default="")
    parser.add_argument("-o", "--output", type=Path)
    args = parser.parse_args()
    if args.probe_bat:
        run_probe_and_write_bat(args.probe_bat)
    elif args.download_dicts:
        if not download_all_polish_dicts(Path(__file__).parent):
            return 2
    else:
        options = dict(footnotes_mode=args.footnotes, use_heuristics=not args.no_heuristics,
                       title=args.title, author=args.author, use_dict=not args.no_dict, remove=args.remove_text)
        if args.fix_file:
            run_fix_existing_file(args.fix_file, output=args.output, **options)
        else:
            suffix = {"vl": "OCR_VL", "turbo": "OCR_Turbo", "cpu": "OCR_CPU"}[args.mode]
            target = args.output or args.run.with_name(f"{args.run.stem}_{suffix}.md")
            run_ocr_job(args.run, target, args.mode, args.threads, args.start, args.end,
                        gpu_index=args.gpu_index, model_revision=args.model_revision,
                        refresh=args.refresh, **options)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as exc:
        print(f"[BŁĄD] {type(exc).__name__}: {exc}", file=sys.stderr)
        sys.exit(1)