"""OCR-Skrypt. Lokalny OCR polskich książek, Markdown, HTML i EPUB 3 z NCX."""
import sys
import tempfile
import warnings
from urllib.parse import unquote
from contextlib import closing

import ocr_export
import ocr_text
from ocr_storage import Checkpoints, atomic, check_paths, digest, publication
import argparse
import ctypes
import gc
import heapq
import html
import math
import os
import platform
import re
import shutil
import subprocess
import time
import uuid
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timezone
from pathlib import Path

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

_HTML_ENTITY_MAP = {
    "&nbsp;": "&#160;",
    "&ndash;": "&#8211;",
    "&mdash;": "&#8212;",
    "&copy;": "&#169;",
    "&reg;": "&#174;",
    "&hellip;": "&#8230;",
    "&laquo;": "&#171;",
    "&raquo;": "&#187;",
    "&bdquo;": "&#8222;",
    "&rdquo;": "&#8221;",
    "&ldquo;": "&#8220;",
    "&rsquo;": "&#8217;",
    "&lsquo;": "&#8216;",
    "&times;": "&#215;",
    "&minus;": "&#8722;",
    "&deg;": "&#176;",
    "&sect;": "&#167;",
    "&bull;": "&#8226;",
}


def sanitize_xhtml_fragment(fragment: str) -> str:
    """Zamienia fragment HTML na poprawny XML/XHTML (zamyka puste tagi i encje)."""
    s = fragment
    for ent, num in _HTML_ENTITY_MAP.items():
        s = s.replace(ent, num)
    # Puste tagi HTML -> self-closing XHTML
    s = re.sub(r"<(br|hr)(\s[^>]*)?(?<!/)>", r"<\1\2/>", s, flags=re.IGNORECASE)
    s = re.sub(r"<(img|col|meta|link|input|line)(\s[^>]*?)(?<!/)>", r"<\1\2/>", s, flags=re.IGNORECASE)
    # Ucieczka samotnych znakow & niebedacych poprawnymi encjami XML
    s = re.sub(r"&(?!#\d+;|#x[0-9a-fA-F]+;|amp;|lt;|gt;|quot;|apos;)", "&amp;", s)
    return s


def apply_polish_html_typography(xhtml_fragment: str) -> str:
    """
    Polska mikrotypografia dla HTML/EPUB:
      1) Akapity wypunktowane polpauza/pauza (<p>– tekst</p>) zamienia na
         <p class="dash-item"><span class="dash-mark">–</span>tekst</p>,
         dzieki czemu justowanie nie rozciaga sztucznie spacji po myslniku.
      2) Wiaze polskie jednoliterowe spojniki (w, z, i, a, o, u, W, Z, I, A, O, U)
         twarda spacja &#160; z nastepnym slowem (likwidacja "sierotek" na koncu wiersza).
    """
    s = re.sub(
        r"<p>([–—•])[\s\u00a0]+",
        r'<p class="dash-item"><span class="dash-mark">\1</span>',
        xhtml_fragment,
    )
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
  h1, h2, h3, h4 {{ text-align: left; break-after: avoid; margin-top: 1.4em; }}
  p {{ margin: 0 0 0.65em 0; text-indent: 1.4em; }}
  h1 + p, h2 + p, h3 + p {{ text-indent: 0; }}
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


def build_valid_xhtml_doc(sec_title: str, sec_md: str) -> str:
    body_xhtml = md_to_html_body(sec_md)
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
    sections = ocr_export.split_sections(md_text, title)
    navigation, ncx_tree, toc_depth = ocr_export.navigation(sections)
    known_images = set()

    book_id = f"urn:uuid:{uuid.uuid4()}"
    modified_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    css = (
        "body { font-family: Georgia, serif; line-height: 1.5; text-align: justify; margin: 0.55em 0.65em; }\n"
        "h1, h2, h3 { text-align: left; break-after: avoid; page-break-after: avoid; }\n"
        "p { margin: 0 0 0.58em 0; text-indent: 1.3em; }\n"
        "p.dash-item { margin: 0 0 0.36em 0; padding-left: 1.35em; text-indent: -0.95em; text-align: justify; }\n"
        "span.dash-mark { display: inline-block; width: 0.95em; text-indent: 0; }\n"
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

        # Najpierw wygeneruj wszystkie sekcje XHTML w pamieci i zmapuj kotwice id="fn-..." / id="fnref-..."
        rendered_secs: list[tuple[int, str, str, str]] = []
        anchor_to_file: dict[str, str] = {}
        for idx, (_, sec_title, sec_md) in enumerate(sections, start=1):
            fname = f"sec_{idx:04d}.xhtml"
            xhtml_doc = ocr_export.images(build_valid_xhtml_doc(sec_title, sec_md),
                                           asset_root or dst_epub.parent, zf, manifest_items, known_images)
            # Dodaj atrybuty EPUB 3 (noteref / footnote) dla czystego okna popup w Calibre / Kindle / Apple Books
            xhtml_doc = re.sub(r'(<a\s+class="fn-ref")(?![^>]*epub:type)', r'\1 epub:type="noteref"', xhtml_doc)
            xhtml_doc = re.sub(r'(<(?:aside|p)\s+class="footnote(?:-body)?")(?![^>]*epub:type)', r'\1 epub:type="footnote"', xhtml_doc)
            for aid in re.findall(r'\bid="(fn(?:ref)?-\d+)"', xhtml_doc):
                anchor_to_file[aid] = fname
            rendered_secs.append((idx, sec_title, fname, xhtml_doc))

        # Przepisz lokalne href="#fn-X" / href="#fnref-X" na poprawne sciezki miedzy plikami .xhtml
        def _resolve_epub_href(m: re.Match, cur_fname: str) -> str:
            aid = m.group(1)
            target_file = anchor_to_file.get(aid)
            if target_file and target_file != cur_fname:
                return f'href="{target_file}#{aid}"'
            return m.group(0)

        for idx, sec_title, fname, xhtml_doc in rendered_secs:
            if anchor_to_file:
                xhtml_doc = re.sub(
                    r'href="#(fn(?:ref)?-\d+)"',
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
# 2B. ROZPOZNAWANIE ODNOSNIKOW PRZYPISOW (IND. GORNY) + PRZYPISY NA DOLE / NA KONCU
# ==============================================================================

_parse_footnote_block = ocr_text.parse_notes
_strip_fn_links_idempotent = ocr_text.strip_links


def _inject_callout_in_text(body_md: str, fn_num: str, uid: int):
    return ocr_text.inject(body_md, fn_num, uid)


def process_document_footnotes(page_mds: list[str], footnotes_mode="bottom"):
    return ocr_text.footnotes(page_mds, footnotes_mode)



# ==============================================================================
# 2C. PRZETWARZANIE HEURYSTYCZNE (JAK W CALIBRE — CZYSZCZENIE TEKSTU I TYPOGRAFIA)
# ==============================================================================

_ZE_CLAUSE_NEXT_WORDS = (
    "już", "nie", "jest", "są", "był", "była", "było", "były", "będzie", "będą",
    "można", "może", "mogą", "należy", "trzeba", "warto", "w", "na", "do", "o",
    "od", "po", "przy", "przez", "dla", "ani", "to", "ten", "ta", "te", "tu",
    "tam", "właśnie", "również", "także", "nawet", "często", "zawsze", "nigdy",
    "każdy", "każda", "każde", "jeśli", "jeżeli", "gdy", "ponieważ", "jednak",
    "natomiast", "wówczas", "wtedy", "dopiero", "im", "co", "kto", "jak", "gdzie",
    "kiedy", "dlaczego", "tylko", "zarówno", "wszystkie", "wszyscy", "wielu",
    "wiele", "żaden", "żadna", "żadne", "zbyt", "bardzo", "bardziej", "najbardziej",
    "ich", "jego", "jej", "oni", "one", "my", "wy", "on", "ona", "ono",
)

_RE_COMMA_ZE = re.compile(
    r"(,\s+)ze(\s+(?:" + "|".join(_ZE_CLAUSE_NEXT_WORDS) + r")\b)",
    flags=re.IGNORECASE,
)

_OCR_DISAMBIG_EXACT = {
    "tepiej": "lepiej",
    "Tepiej": "Lepiej",
}

_RE_TEPIEJ_CTX = re.compile(r"\b([Ww]\s+)tępiej(\s+pracując)", flags=0)


_SEPARATE_WORDS = {
    "jest", "są", "był", "była", "było", "były", "nie", "się", "już",
    "też", "więc", "oraz", "lub", "albo", "ale", "lecz", "że", "iż",
    "gdy", "jak", "jako", "przez", "przed", "przy", "nad", "pod", "dla",
    "bez", "od", "do", "po", "za", "ze", "na", "we",
}

_BRACKET_PREFIXES = {
    "nie", "współ", "bez", "przed", "przy", "prze", "pod", "nad", "ponad", "roz", "wy", "za", "do", "od", "po",
    "na", "o", "u", "w", "z", "s", "re", "de", "pra", "anty", "auto", "pseudo", "samo", "neo", "post",
}


def _bracket_inside_word(match, valid=None) -> bool:
    """Nawias nalezacy do wyrazu: (nie)pewnosc, zrobil(a)by. Po zwyklym nawiasie brakuje spacji."""
    before, bracket, following = match.groups()
    inner = bracket[1:-1]
    if not inner.isalpha() or not following.isalpha():
        return False
    if before:
        return len(inner) <= 3 and inner.islower()
    if inner.lower() in _BRACKET_PREFIXES:
        return True
    rest = re.match(r"\w+", match.string[match.start(3):])[0]
    return bool(valid and valid(inner + rest))


def _heuristic_clean_text_chunk(text: str, is_valid_word_fn=None) -> tuple[str, int]:
    """
    Przetwarzanie heurystyczne jednego fragmentu tekstu (poza znacznikami HTML/SVG):
      1) Usuwa podwojne/wielokrotne spacje i tabulatory.
      2) Naprawia spacje przy interpunkcji (brak spacji przed ,.;:!?)], spacja po ,;:)).
      3) Naprawia bledne dywizy w srodku zdania (np. natomiast-jest -> natomiast jest)
         oraz zamienia wtracone " - " na polpauze " – ".
      4) Zamienia proste pary cudzyslowow na polskie „...” oraz domyka urwane otwarcia typu
         (niepewnego marketingu") -> („niepewnego marketingu”).
      5) Stosuje bezpieczna korekte kontekstowa (", ze już" -> ", że już", "tepiej" -> "lepiej").
    """
    orig = text
    changes = 0

    # Wciecie pozycji listy zagniezdzonej jest skladnia Markdown.
    indent = re.match(r"[ \t]{2,}(?=(?:[-*+]|\d{1,3}[.)])[ \t])", text)
    indent = indent[0] if indent else ""
    s = re.sub(r"[ \t]{2,}", " ", text[len(indent):])
    s = re.sub(r"[ \t]+\n", "\n", s)

    # Podwojny przecinek przed cytatem (,,tekst" / ,,tekst”) -> polski cudzyslow „tekst” (PRZED regulami przecinkow!)
    s = re.sub(r',,([^"”\n]{1,140}?)[”"]', r"„\1”", s)

    s = re.sub(r"[ \t]+([,;:\!\?\)\]”])", r"\1", s)
    s = re.sub(r"[ \t]+\.(?!\.\.)", ".", s)
    s = re.sub(r"([\(\[„])[ \t]+", r"\1", s)
    # Cudzyslow drugiego stopnia wystepuje w dwoch ukladach: «tekst» oraz »tekst«.
    s = re.sub(r"«[ \t]*([^«»\n]+?)[ \t]*»|(?<![^\s(„])»[ \t]*([^«»\n]+?)[ \t]*«(?!\w)",
               lambda m: f"«{m[1]}»" if m[1] else f"»{m[2]}«", s)
    s = re.sub(r"([,;])([A-ZĄĆĘŁŃÓŚŹŻa-ząćęłńóśźż„])", r"\1 \2", s)
    s = re.sub(r"(\w*)(\([^()\n]*\)|\))([A-ZĄĆĘŁŃÓŚŹŻa-ząćęłńóśźż„])",
               lambda m: m[0] if _bracket_inside_word(m, is_valid_word_fn) else f"{m[1]}{m[2]} {m[3]}", s)

    s = re.sub(r"(?<=[^\s|]) - (?=[^\s|])", " – ", s)

    def _fix_stray_hyphen(m: re.Match) -> str:
        """Dywiz wydrukowany w srodku wiersza. Przeniesienia rozstrzygnieto wczesniej."""
        w1, w2 = m.group(1), m.group(2)
        joins = is_valid_word_fn is not None and is_valid_word_fn(w1 + w2)
        if (w1.lower(), w2.lower()) == ("tak", "nie") or (is_valid_word_fn and is_valid_word_fn(m[0]) and joins):
            return m[0]
        if w2.lower() in _SEPARATE_WORDS and not joins:
            # Bez slownika nie da sie odroznic "natomiast-nie" od konca wyrazu "zada-nie".
            if is_valid_word_fn is None and w2.lower() in {"nie", "na", "we", "za", "ze", "że", "do", "po", "od"}:
                return m[0]
            return f"{w1} {w2}"
        if joins and w1[0].islower() and not (is_valid_word_fn(w1) and is_valid_word_fn(w2)):
            return w1 + w2
        return m.group(0)

    # Nie rozstrzygaj ponownie pojedynczego styku w wieloczłonowym wyrazie.
    s = re.sub(r"(?<![\w’'-])([A-Za-z\u00C0-\u024F]{3,})-([a-ząćęłńóśźż]{2,})(?![\w’'-])",
               _fix_stray_hyphen, s)

    # Cyfra przed znakiem " oznacza cale, chyba ze wczesniej otwarto cudzyslow.
    s = re.sub(r'(?<!\d)"([^"\n]{1,140}?)"', r"„\1”", s)
    s = re.sub(r'\(([A-Za-z\u00C0-\u024F][^"„”\n\(\)]{1,80}?)[”"]\)', r'(„\1”)', s)
    s = re.sub(r'(?<=[A-Za-z\u00C0-\u024F0-9\.\!\?])"(?=[\s,;:\.\)\]]|$)',
               lambda m: '"' if s[m.start() - 1].isdigit()
               and s.count("„", 0, m.start()) <= s.count("”", 0, m.start()) else "”", s)

    # Normalizacja naglowkow zrodel pod tabelami i rysunkami (np. Zródio:, Zrodio:, Żródlo: -> Źródło:)
    s = re.sub(r"(?m)^([ 	]*)[ŹŻZ]r[óo]d[łli1][o0]\s*:", r"\1Źródło:", s)
    s = re.sub(r"(?m)^([ 	]*)[ŹŻZ]r[óo]d[łli1]a\s*:", r"\1Źródła:", s)

    s = _RE_COMMA_ZE.sub(lambda m: f"{m.group(1)}że{m.group(2)}", s)
    for bad, good in _OCR_DISAMBIG_EXACT.items():
        s = re.sub(rf"\b{re.escape(bad)}\b", good, s)
    s = _RE_TEPIEJ_CTX.sub(r"\1lepiej\2", s)

    s = indent + s
    if s != orig:
        changes = 1
    return s, changes


def heuristic_cleanup_markdown(md_text: str, is_valid_word_fn=None):
    changes = 0

    def cleanup(fragment):
        nonlocal changes
        if not fragment.strip():
            return fragment
        result = []
        for line in fragment.splitlines(keepends=True):
            suffix = re.search(r'(?: {2,})?(?:\r?\n)?\Z', line)
            value, changed = _heuristic_clean_text_chunk(line[:suffix.start()], is_valid_word_fn)
            result.append(value + suffix[0])
            changes += changed
        return ''.join(result)

    return ocr_text.transform(md_text, cleanup), changes


def unwrap_cross_page_paragraphs(pages: list[str], valid=None) -> list[str]:
    """
    Laczy akapity przerwane granica strony (odpowiednik Calibre 'Unwrap lines'), takze wyrazy
    przeniesione dywizem. Noty zamykajace strone pozostaja za domknietym akapitem.
    """
    merged: list[str] = []
    for page in pages:
        page = page.strip()
        notes = ocr_text.TAIL.search(merged[-1]) if merged else None
        cut = notes.start() if notes else None
        joined = ocr_text.continue_paragraph(merged[-1][:cut], page, valid) if merged else None
        if joined is None:
            merged.append(page)
            continue
        body, rest = joined
        tail = notes[0].strip() if notes else ""
        next_notes = ocr_text.TAIL.match(rest)
        if not tail or not rest or next_notes:
            merged[-1] = "\n\n".join(part for part in (body, tail, rest) if part)
        else:
            merged[-1] = body + "\n\n" + tail
            merged.append(rest)
    return merged


# ==============================================================================
# 3. DETEKCJA I REKONSTRUKCJA TABEL (OpenCV) + SKLADANIE STRONY
# ==============================================================================


def preprocess_for_ocr(img_bgr):
    """
    Delikatna poprawa ostrosci skanu przed OCR (bez zlewania cienkich liter l/ł/t/i):
      - usuwa wylacznie izolowane 1-2 px kropki kurzu (z dala od liter),
      - lekko podbija kontrast krawedzi (unsharp mask), zeby PP-OCR wyrazniej widzial szeryfy i kreski.
    """
    import cv2
    import numpy as np

    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    # 1) Delikatne wyostrzenie krawedzi czcionki (szczegolnie pomocne dla malych przypisow 8pt)
    blur = cv2.GaussianBlur(gray, (0, 0), sigmaX=0.85)
    sharp = cv2.addWeighted(gray, 1.32, blur, -0.32, 0)

    # 2) Usun jedynie pojedyncze izolowane piksele szumu (area <= 2, bez sasiadow w promieniu 3px)
    bw = (sharp < 185).astype(np.uint8)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(bw, connectivity=8)
    H, W = gray.shape
    cleaned = sharp.copy()
    for i in range(1, n):
        area = int(stats[i, cv2.CC_STAT_AREA])
        if area > 2:
            continue
        x = int(stats[i, cv2.CC_STAT_LEFT])
        y = int(stats[i, cv2.CC_STAT_TOP])
        w = int(stats[i, cv2.CC_STAT_WIDTH])
        h = int(stats[i, cv2.CC_STAT_HEIGHT])
        # Sprawdz czy w otoczeniu +-3 px sa inne ciemne piksele (np. kropka nad i/ż lub koncowka ł)
        roi = bw[max(0, y - 3):min(H, y + h + 3), max(0, x - 3):min(W, x + w + 3)]
        if int(roi.sum()) <= area:
            cleaned[y:y + h, x:x + w] = 255

    return cv2.cvtColor(cleaned, cv2.COLOR_GRAY2BGR)

def has_visible_content(gray):
    """
    Odroznia tresc od brudu na stronie, z ktorej model nie odczytal tekstu. Pomija pas przy krawedzi,
    waski cien lub czarny brzeg skanu oraz drobiny. Progi zaleza od wysokosci strony (30 cm ~ 2500 px).
    """
    import cv2
    import numpy as np

    height, width = gray.shape
    margin = max(4, round(0.03 * min(height, width)))
    bw = (gray[margin:height - margin, margin:width - margin] < 180).astype(np.uint8)
    if not bw.size:
        return False
    h, w = bw.shape
    _, _, stats, _ = cv2.connectedComponentsWithStats(bw, connectivity=8)
    sizes = []
    for x, y, cw, ch, _area in stats[1:]:
        on_side = (x == 0 or x + cw == w) and cw <= 0.06 * width
        on_top = (y == 0 or y + ch == h) and ch <= 0.06 * height
        if not (on_side or on_top):
            sizes.append(max(cw, ch))
    # Jeden wiekszy ksztalt (ponad 3,5 mm) albo kilka wielkosci liter.
    return any(v >= 0.012 * height for v in sizes) or sum(v >= 0.003 * height for v in sizes) >= 5


def grid_angle(img):
    import cv2
    import numpy as np
    # Tylko przy silnych, zgodnych liniach siatki. Zostaw margines na obrót.
    h, w = img.shape[:2]
    edges = cv2.Canny(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), 60, 170)
    segments = cv2.HoughLinesP(edges, 1, np.pi / 720, 65, minLineLength=max(50, w // 5), maxLineGap=8)
    if segments is None or not segments.size:
        return 0.0
    angles = [((math.degrees(math.atan2(y2-y1, x2-x1)) + 45) % 90 - 45)
              for x1, y1, x2, y2 in segments.reshape(-1, 4)]
    angle = float(np.median(angles))
    # Jedna gruba kreska daje kilka odcinkow. Licz rozne linie, czyli rozne odleglosci od poczatku ukladu.
    lines = set()
    for x1, y1, x2, y2 in segments.reshape(-1, 4):
        flat = abs(x2 - x1) >= abs(y2 - y1)
        across = math.radians(angle + (90 if flat else 0))
        offset = math.cos(across) * (x1 + x2) / 2 + math.sin(across) * (y1 + y2) / 2
        if not any(kind == flat and abs(offset - other) <= 12 for kind, other in lines):
            lines.add((flat, offset))
    if len(lines) < 3 or not 0.4 <= abs(angle) <= 8 or np.median(np.abs(np.array(angles) - angle)) > 1:
        return 0.0
    return angle


def text_angle(gray):
    """
    Pochylenie wierszy tekstu w stopniach (dodatnie = wiersze opadaja w prawo) albo None, gdy strona
    ma za malo liter. Przy wlasciwym kacie dolne krawedzie liter ukladaja sie w kilkadziesiat ostrych linii.
    """
    import cv2
    import numpy as np

    height, width = gray.shape
    _, _, stats, _ = cv2.connectedComponentsWithStats((gray < 160).astype(np.uint8), connectivity=8)
    x, y, w, h = stats[1:, 0], stats[1:, 1], stats[1:, 2], stats[1:, 3]
    letters = (h > .004 * height) & (h < .03 * height) & (w > .002 * width) & (w < .1 * width)
    if letters.sum() < 150:
        return None
    centers, bottoms = (x + w / 2)[letters], (y + h)[letters]

    def score(angle):
        level = np.round((bottoms - math.tan(math.radians(angle)) * centers) / 2).astype(int)
        return float((np.bincount(level - level.min()) ** 2.).sum())

    coarse = {angle: score(angle) for angle in np.arange(-6, 6.1, .2)}
    best = max(coarse, key=coarse.get)
    if coarse[best] < 1.5 * float(np.median(list(coarse.values()))):
        return None
    return float(max(np.arange(best - .2, best + .21, .05), key=score))


def page_angle(img):
    """Kat, o ktory trzeba obrocic strone. Obrot rozmywa obraz, wiec prosta strona pozostaje bez zmian."""
    import cv2
    angle = text_angle(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))
    if angle is None:
        return grid_angle(img)
    return angle if abs(angle) >= 0.3 else 0.0


def deskew_page(img, angle=None):
    import cv2
    if angle is None:
        angle = grid_angle(img)
    if not angle:
        return img
    h, w = img.shape[:2]
    matrix = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1)
    co, si = abs(matrix[0, 0]), abs(matrix[0, 1])
    width, height = math.ceil(w * co + h * si), math.ceil(w * si + h * co)
    matrix[:, 2] += ((width-w)/2, (height-h)/2)
    return cv2.warpAffine(img, matrix, (width, height), flags=cv2.INTER_CUBIC, borderValue=(255, 255, 255))


def detect_tables_with_cells(img_bgr, *, aligned=False) -> list[dict]:
    """Jeśli potrzeba obrotu, zwróć też obraz odniesienia dla współrzędnych."""
    image = img_bgr if aligned else deskew_page(img_bgr)
    tables = _tables(image)
    if image is not img_bgr:
        for table in tables:
            table["aligned_image"] = image
    return tables


def _tables(img_bgr):
    """
    Wykrywa tabele z liniami siatki na zeskanowanej stronie ksiazki
    oraz wyznacza dokladne wspolrzedne komorek (z obsluga rowspan/colspan).
    Odfiltrowuje diagramy/schematy blokowe (wymaga min. 2 szerokich linii poziomych i pionow).
    """
    import cv2
    import numpy as np

    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    H, W = gray.shape
    bw = (gray < 195).astype(np.uint8)

    bw_h = cv2.morphologyEx(bw, cv2.MORPH_CLOSE, np.ones((1, 5), np.uint8))
    bw_v = cv2.morphologyEx(bw, cv2.MORPH_CLOSE, np.ones((5, 1), np.uint8))

    h_len = max(40, int(W * 0.12))
    v_len = max(25, int(H * 0.032))

    h_mask = cv2.morphologyEx(bw_h, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (h_len, 1)))
    h_mask = cv2.dilate(h_mask, cv2.getStructuringElement(cv2.MORPH_RECT, (9, 3)))

    v_mask = cv2.morphologyEx(bw_v, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, v_len)))
    v_mask = cv2.dilate(v_mask, cv2.getStructuringElement(cv2.MORPH_RECT, (3, 9)))

    inter = (h_mask > 0) & (v_mask > 0)
    grid = ((h_mask > 0) | (v_mask > 0)).astype(np.uint8)
    grid_conn = cv2.dilate(grid, cv2.getStructuringElement(cv2.MORPH_RECT, (7, 7)))

    n, labels, stats, _ = cv2.connectedComponentsWithStats(grid_conn, connectivity=8)

    def cluster_positions(proj_bool, min_gap: int = 10) -> list[int]:
        idx = np.where(proj_bool)[0]
        if len(idx) == 0:
            return []
        clusters = []
        cur = [int(idx[0])]
        for v in idx[1:]:
            if int(v) - cur[-1] <= min_gap:
                cur.append(int(v))
            else:
                clusters.append(int(round(sum(cur) / len(cur))))
                cur = [int(v)]
        clusters.append(int(round(sum(cur) / len(cur))))
        return clusters

    tables = []
    for i in range(1, n):
        x, y, w, h, _area = stats[i]
        if w < W * 0.35 or h < H * 0.05:
            continue
        comp_mask = (labels == i)
        if int((inter & comp_mask).sum()) < 10:
            continue

        sub_h = (h_mask[y:y + h, x:x + w] > 0)
        sub_v = (v_mask[y:y + h, x:x + w] > 0)

        full_h = cluster_positions(sub_h.mean(axis=1) >= 0.60, min_gap=10)
        if len(full_h) < 2:
            continue
        tall_v = cluster_positions(sub_v.mean(axis=0) >= 0.50, min_gap=10)
        if len(tall_v) < 1:
            continue

        rel_ys = cluster_positions(sub_h.mean(axis=1) >= 0.22, min_gap=10)
        rel_xs = cluster_positions(sub_v.mean(axis=0) >= 0.18, min_gap=10)

        if rel_ys and rel_ys[0] > 14:
            rel_ys = [0] + rel_ys
        if rel_ys and (h - 1 - rel_ys[-1] > 14):
            rel_ys = rel_ys + [h - 1]
        if rel_xs and rel_xs[0] > 20:
            rel_xs = [0] + rel_xs
        if rel_xs and (w - 1 - rel_xs[-1] > 20):
            rel_xs = rel_xs + [w - 1]

        if len(rel_ys) < 3 or len(rel_xs) < 3:
            continue

        row_ys = [y + ry for ry in rel_ys]
        col_xs = [x + cx for cx in rel_xs]
        n_rows = len(row_ys) - 1
        n_cols = len(col_xs) - 1

        def has_v_wall(r: int, c_edge: int) -> bool:
            y0, y1 = row_ys[r] + 3, row_ys[r + 1] - 3
            if y1 <= y0:
                return True
            xc = col_xs[c_edge]
            band = v_mask[y0:y1, max(0, xc - 4):min(W, xc + 5)] > 0
            return bool(band.any(axis=1).mean() >= 0.45)

        def has_h_wall(r_edge: int, c: int) -> bool:
            x0, x1 = col_xs[c] + 3, col_xs[c + 1] - 3
            if x1 <= x0:
                return True
            yc = row_ys[r_edge]
            band = h_mask[max(0, yc - 4):min(H, yc + 5), x0:x1] > 0
            return bool(band.any(axis=0).mean() >= 0.45)

        visited = [[False] * n_cols for _ in range(n_rows)]
        cells = []
        has_merges = False

        for r in range(n_rows):
            for c in range(n_cols):
                if visited[r][c]:
                    continue
                cs = 1
                while c + cs < n_cols and not visited[r][c + cs] and not has_v_wall(r, c + cs):
                    cs += 1
                rs = 1
                while r + rs < n_rows:
                    can_down = True
                    for cc in range(c, c + cs):
                        if visited[r + rs][cc] or has_h_wall(r + rs, cc):
                            can_down = False
                            break
                    if not can_down:
                        break
                    rs += 1
                for rr in range(r, r + rs):
                    for cc in range(c, c + cs):
                        visited[rr][cc] = True
                if rs > 1 or cs > 1:
                    has_merges = True
                cells.append({
                    "r": r,
                    "c": c,
                    "rowspan": rs,
                    "colspan": cs,
                    "bbox": (col_xs[c], row_ys[r], col_xs[c + cs], row_ys[r + rs]),
                })

        tables.append({
            "bbox": (int(x), int(y), int(x + w), int(y + h)),
            "n_rows": n_rows,
            "n_cols": n_cols,
            "cells": cells,
            "has_merges": has_merges,
        })

    tables.sort(key=lambda t: t["bbox"][1])
    return tables




def detect_diagonal_split(crop_bgr) -> tuple[str, tuple[int, int, int, int]] | None:
    """
    Wykrywa skosna linie dzielaca komorke naglowka tabeli ('tl_br' lub 'bl_tr'),
    np. 'Styl / Charakterystyka' w Tabeli 16, 'Podejście / Kryterium' w Tabeli 9.
    Wymaga wysokosci komorki >= 34 px oraz weryfikuje cienkosc linii wzdluż normalnej.
    Zwraca None albo (kind, (x1, y1, x2, y2)).
    """
    import cv2
    import numpy as np

    gray = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2GRAY)
    h, w = gray.shape
    if w < 45 or h < 34:
        return None
    bw = (gray < 195).astype(np.uint8)

    n_pts = max(60, int(round(math.hypot(w, h) * 0.92)))
    t_vals = np.linspace(0.03, 0.97, n_pts)
    q1 = n_pts // 3
    q2 = (2 * n_pts) // 3
    max_dy = max(6, int(round(h * 0.15)))
    dy_step = 2 if max_dy > 10 else 1

    best_kind = None
    best_score = 0.0
    best_line = None

    for kind in ("tl_br", "bl_tr"):
        for dy1 in range(-max_dy, max_dy + 1, dy_step):
            for dy2 in range(-max_dy, max_dy + 1, dy_step):
                if kind == "tl_br":
                    y_start = float(dy1)
                    y_end = float((h - 1) + dy2)
                else:
                    y_start = float((h - 1) + dy1)
                    y_end = float(dy2)

                if abs(y_end - y_start) < h * 0.65:
                    continue

                dx = float(w - 1)
                dy = y_end - y_start
                ln = math.hypot(dx, dy)
                nx, ny = -dy / ln, dx / ln

                xs = t_vals * dx
                ys = y_start + t_vals * dy

                hit = np.zeros(n_pts, dtype=bool)
                for off in (-2.0, -1.0, 0.0, 1.0, 2.0):
                    xi = np.clip(np.round(xs + off * nx).astype(int), 0, w - 1)
                    yi = np.clip(np.round(ys + off * ny).astype(int), 0, h - 1)
                    hit |= (bw[yi, xi] > 0)

                cov = float(hit.mean())
                if cov < 0.50:
                    continue
                if float(hit[:q1].mean()) < 0.40 or float(hit[q2:].mean()) < 0.40:
                    continue

                max_run, cur_run = 0, 0
                for v in hit:
                    if v:
                        cur_run += 1
                        if cur_run > max_run:
                            max_run = cur_run
                    else:
                        cur_run = 0
                run_ratio = max_run / n_pts
                if run_ratio < 0.24:
                    continue

                x_p = np.clip(np.round(xs + 6.0 * nx).astype(int), 0, w - 1)
                y_p = np.clip(np.round(ys + 6.0 * ny).astype(int), 0, h - 1)
                x_m = np.clip(np.round(xs - 6.0 * nx).astype(int), 0, w - 1)
                y_m = np.clip(np.round(ys - 6.0 * ny).astype(int), 0, h - 1)
                side_p = bw[y_p, x_p] > 0
                side_m = bw[y_m, x_m] > 0
                n_hit = max(1, int(hit.sum()))
                both_thick = float((side_p & side_m & hit).sum()) / n_hit
                if both_thick > 0.25:
                    continue
                clean_line = float((~side_p & ~side_m & hit).sum()) / n_hit
                if clean_line < 0.40:
                    continue

                score = cov * 0.55 + run_ratio * 0.45
                if score > best_score:
                    best_score = score
                    best_kind = kind
                    best_line = (
                        0,
                        int(np.clip(round(y_start), 0, h - 1)),
                        w - 1,
                        int(np.clip(round(y_end), 0, h - 1)),
                    )

    if best_kind is not None and best_line is not None:
        return best_kind, best_line
    return None


def detect_footnote_rules(img_bgr, exclude_bboxes: list[tuple[int, int, int, int]] | None = None) -> list[tuple[float, tuple[int, int, int, int]]]:
    """
    Wykrywa krotka pozioma kreske oddzielajaca przypisy dolne.
    Wymaga pelnej izolacji kreski (czyste biale pasy nad i pod kreska oraz brak tekstu
    w tym samym wierszu po prawej i po lewej), bez szerokiego domykania morfologicznego,
    dzieki czemu gesty wiersz tekstu (np. 'skoncentrowane') nigdy nie zostaje pomylony z kreska.
    """
    import cv2
    import numpy as np

    exclude_bboxes = exclude_bboxes or []
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    H, W = gray.shape
    bw = (gray < 195).astype(np.uint8)
    for (tx0, ty0, tx1, ty1) in exclude_bboxes:
        bw[max(0, ty0 - 4):min(H, ty1 + 4), max(0, tx0 - 4):min(W, tx1 + 4)] = 0

    # Domkniecie najwyzej 1x2 px (lata pojedyncza przerwe skanu, nie skleja odstepow miedzy literami!)
    bw_h = cv2.morphologyEx(bw, cv2.MORPH_CLOSE, np.ones((1, 2), np.uint8))
    min_w = max(45, int(W * 0.14))
    h_open = cv2.morphologyEx(bw_h, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (min_w, 1)))
    n, _lab, st, _ = cv2.connectedComponentsWithStats(h_open, connectivity=8)

    body_xs = np.where(bw[int(H * 0.15):int(H * 0.85), :] > 0)[1]
    left_margin = int(np.percentile(body_xs, 1)) if len(body_xs) > 100 else int(W * 0.08)

    gap_v = max(6, int(round(H * 0.008)))
    max_h = max(6, int(round(H * 0.006)))

    rules = []
    for i in range(1, n):
        x, y, w, h, _area = st[i]
        if not (int(H * 0.62) <= y <= int(H * 0.94)):
            continue
        if not (min_w <= w <= int(W * 0.48)):
            continue
        if h > max_h:
            continue
        if abs(x - left_margin) > int(W * 0.08) and x > int(W * 0.18):
            continue

        # 1) Izolacja pionowa: bialy odstep bezposrednio nad i pod kreska
        above_roi = bw[max(0, y - gap_v - 2):max(0, y - 2), x:x + w]
        below_gap = bw[min(H, y + h + 2):min(H, y + h + gap_v + 2), x:x + w]
        if above_roi.size > 0 and above_roi.mean() > 0.015:
            continue
        if below_gap.size > 0 and below_gap.mean() > 0.015:
            continue

        # 2) Izolacja pozioma: brak tekstu w tym samym wierszu po prawej i po lewej
        right_roi = bw[max(0, y - 4):min(H, y + h + 4), min(W, x + w + 8):min(W, int(W * 0.95))]
        if right_roi.size > 0 and right_roi.mean() > 0.012:
            continue
        left_roi = bw[max(0, y - 4):min(H, y + h + 4), max(0, left_margin - 4):max(0, x - 6)]
        if left_roi.size > 0 and left_roi.mean() > 0.02:
            continue

        # 3) Ponizej bialego odstepu musi istniec tekst przypisu
        below_text = bw[min(H, y + h + gap_v):min(H, y + h + int(H * 0.10)), max(0, x - 10):min(W, int(W * 0.92))]
        if int(below_text.sum()) < 40:
            continue

        rules.append((float(y), (int(x), int(y), int(w), int(h))))

    # Wybierz najnizszy poprawny separator przypisow
    rules.sort(key=lambda r: r[0], reverse=True)
    return rules[:1]


def is_arrow_head(comp, shaft, center):
    """
    Sprawdza, czy pierwsze wiersze maski sa grotem: waski czubek, ktory stopniowo rozszerza sie
    po obu stronach trzonu. Szeryf jest najszerszy na samym koncu, a choragiewka cyfry 1 jednostronna.
    """
    import numpy as np

    rows = [np.where(row)[0] for row in comp[:max(5, len(comp) // 2)]]
    if not len(rows[0]):
        return False
    widths = [int(xs[-1] - xs[0]) + 1 if len(xs) else 0 for xs in rows]
    widest = max(widths)
    depth = widths.index(widest)
    if widest < max(7, 2 * shaft, shaft + 4) or depth < max(3, 0.25 * widest):
        return False
    if widths[0] > max(shaft + 2, 0.5 * widest) or not 0.25 * widest <= widths[depth // 2] <= 0.9 * widest:
        return False
    # Poprzeczka litery t, f lub znaku † pojawia sie skokowo, ramiona grotu rosna wiersz po wierszu.
    if max(b - a for a, b in zip(widths, widths[1:depth + 1])) > max(4, 0.3 * widest):
        return False
    # Czubek lezy w osi trzonu. W kursywnej cyfrze 1 jest przesuniety w bok.
    if abs((rows[0][0] + rows[0][-1]) / 2 - center) > max(1.0, 0.08 * widest):
        return False
    xs = rows[depth]
    return bool(min(center - xs[0], xs[-1] - center) >= 0.3 * widest)


def in_text_line(box, stats):
    """Czy obok, na tej samej wysokosci i w odleglosci odstepu miedzy wyrazami, stoi inny znak."""
    x, y, w, h = box
    reach = max(24, min(45, 2.5 * h))
    for nx, ny, nw, nh, _area in stats[1:]:
        if nh < 0.4 * h or nh > 3 * h or (nx, ny, nw, nh) == box:
            continue
        overlap = min(y + h, ny + nh) - max(y, ny)
        gap = max(nx - x - w, x - nx - nw)
        if 0 <= gap <= reach and overlap >= 0.6 * min(h, nh):
            return True
    return False


def detect_standalone_arrows(img_bgr, exclude_bboxes: list[tuple[int, int, int, int]] | None = None) -> list[tuple[float, float, str, tuple[int, int, int, int]]]:
    """
    Wykrywa samodzielne strzalki poziome (———→, ←———, ←———→, →, ←, ↔) oraz pionowe (↓, ↑, ↕),
    ktore standardowe modele OCR pomijaja jako grafike.
    Ignoruje ramki tabel, poziome linie rozdzielajace, litery oraz wnetrza duzych schematow.
    Zwraca liste krotek: (y_top, x_left, symbol, (x, y, w, h)).
    """
    import cv2
    import numpy as np

    exclude_bboxes = exclude_bboxes or []
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    H, W = gray.shape
    bw = (gray < 195).astype(np.uint8)

    for (tx0, ty0, tx1, ty1) in exclude_bboxes:
        bw[max(0, ty0 - 4):min(H, ty1 + 4), max(0, tx0 - 4):min(W, tx1 + 4)] = 0

    # Wykryj duze schematy/rysunki, zeby nie wyciagac pojedynczych strzalek ze srodka diagramow
    n0, _lab0, st0, _ = cv2.connectedComponentsWithStats(bw, connectivity=8)
    diag_boxes = []
    for i in range(1, n0):
        x, y, w, h, _area = st0[i]
        if w > W * 0.15 and h > H * 0.08:
            diag_boxes.append((x - 10, y - 10, x + w + 10, y + h + 10))

    def inside_any(x: int, y: int, w: int, h: int, boxes) -> bool:
        cx, cy = x + w * 0.5, y + h * 0.5
        for bx0, by0, bx1, by1 in boxes:
            if bx0 <= cx <= bx1 and by0 <= cy <= by1:
                return True
        return False

    arrows: list[tuple[float, float, str, tuple[int, int, int, int]]] = []

    # 1) Strzalki poziome (np. "Niepewny marketing ———→ Pewny marketing")
    bw_h = cv2.morphologyEx(bw, cv2.MORPH_CLOSE, np.ones((1, 3), np.uint8))
    nh, labh, sth, _ = cv2.connectedComponentsWithStats(bw_h, connectivity=8)
    for i in range(1, nh):
        x, y, w, h, _area = sth[i]
        if not (24 <= w <= W * 0.78 and 7 <= h <= 28 and w >= 2.2 * h):
            continue
        if inside_any(x, y, w, h, diag_boxes):
            continue
        comp = (labh[y:y + h, x:x + w] == i)
        col_h = comp.sum(axis=0)
        tip_w = min(16, max(6, w // 4))
        mid_cols = col_h[tip_w:w - tip_w]
        if len(mid_cols) < 6:
            continue
        mid_med = float(np.median(mid_cols))
        mid_p90 = float(np.percentile(mid_cols, 90))
        if not (1.0 <= mid_med <= 5.5 and mid_p90 <= mid_med + 3.0):
            continue
        if (mid_cols > 0).mean() < 0.85:
            continue

        mid_ys = np.where(comp[:, tip_w:w - tip_w].any(axis=1))[0]
        if len(mid_ys) == 0:
            continue
        shaft_cy = float(mid_ys.mean())
        if not (0.20 * h <= shaft_cy <= 0.80 * h):
            continue
        has_left = is_arrow_head(comp.T, mid_med, shaft_cy)
        has_right = is_arrow_head(comp.T[::-1], mid_med, shaft_cy)
        if not (has_left or has_right):
            continue

        long_thr = max(95, int(W * 0.10))
        if has_left and has_right:
            sym = "←———→" if w >= long_thr else "↔"
        elif has_right:
            sym = "———→" if w >= long_thr else "→"
        else:
            sym = "←———" if w >= long_thr else "←"
        arrows.append((float(y), float(x), sym, (int(x), int(y), int(w), int(h))))

    # 2) Strzalki pionowe (np. miedzy elementami schematu listowego: ↓)
    bw_v = cv2.morphologyEx(bw, cv2.MORPH_CLOSE, np.ones((3, 1), np.uint8))
    nv, labv, stv, _ = cv2.connectedComponentsWithStats(bw_v, connectivity=8)
    for i in range(1, nv):
        x, y, w, h, _area = stv[i]
        if not (16 <= h <= 85 and 7 <= w <= 26 and h >= 1.6 * w):
            continue
        if inside_any(x, y, w, h, diag_boxes):
            continue
        comp = (labv[y:y + h, x:x + w] == i)
        row_w = comp.sum(axis=1)
        tip_h = min(12, max(5, h // 3))
        mid_rows = row_w[tip_h:h - tip_h]
        if len(mid_rows) < 4:
            continue
        mid_med = float(np.median(mid_rows))
        mid_p90 = float(np.percentile(mid_rows, 90))
        if not (1.0 <= mid_med <= 5.0 and mid_p90 <= mid_med + 2.5):
            continue
        if (mid_rows > 0).mean() < 0.85:
            continue

        shaft_cx = float(np.where(comp[tip_h:h - tip_h, :].any(axis=0))[0].mean())
        if not (0.20 * w <= shaft_cx <= 0.80 * w):
            continue
        has_top = is_arrow_head(comp, mid_med, shaft_cx)
        has_bot = is_arrow_head(comp[::-1], mid_med, shaft_cx)
        if not (has_top or has_bot) or in_text_line((x, y, w, h), stv):
            continue

        if has_top and has_bot:
            sym = "↕"
        elif has_bot:
            sym = "↓"
        else:
            sym = "↑"
        arrows.append((float(y), float(x), sym, (int(x), int(y), int(w), int(h))))

    return arrows


def extract_lines_from_result(res_list) -> list[tuple[float, float, str]]:
    """Wyciaga (y0, x0, tekst, x1, y1) z wyniku PaddleOCR. Bez geometrii polozenie jest rowne None."""
    return [(y0, x0, t, x1, y1) if y0 is not None else (None, None, t)
            for y0, x0, y1, x1, t in extract_lines_with_boxes(res_list)]


def group_rows(items, tolerance: float = 16.0) -> list[list]:
    """
    Laczy fragmenty (y0, x0, tekst[, x1, y1]) w wiersze ulozone od gory, a w wierszu od lewej.
    Znane wysokosci odrozniaja indeks gorny i inicjal od sasiedniego wiersza. Bez nich liczy sie odstep.
    """
    heights = sorted(it[4] - it[0] for it in items if len(it) == 5)
    typical = heights[len(heights) // 2] if heights else 0

    def belongs(row, it):
        near = min(row, key=lambda other: abs(other[1] - it[1]))
        if len(near) < 5 or len(it) < 5:
            return abs(row[0][0] - it[0]) <= tolerance
        low, tall = sorted((near[4] - near[0], it[4] - it[0]))
        overlap = min(near[4], it[4]) - max(near[0], it[0])
        level = abs(near[0] - it[0]) <= .55 * low or (
            tall <= 1.8 * typical and overlap >= (.3 if low < .7 * typical else .6) * low)
        shared = min(near[3], it[3]) - max(near[1], it[1])
        return level and shared <= .5 * min(near[3] - near[1], it[3] - it[1])

    rows: list[list] = []
    for it in sorted(items, key=lambda i: i[0]):
        row = next((r for r in reversed(rows[-3:]) if belongs(r, it)), None)
        if row is None:
            rows.append([it])
        else:
            row.append(it)
    return [sorted(row, key=lambda i: i[1]) for row in rows]


def extract_lines_with_boxes(res_list) -> list[tuple[float, float, float, float, str]]:
    """Wyciaga (y0, x0, y1, x1, tekst) z wyniku PaddleOCR 3.x lub 2.x (do wizualnej weryfikacji cudzyslowow)."""
    import numpy as np
    items: list[tuple[float, float, float, float, str]] = []
    for res in res_list:
        if res is None:
            continue
        data = res.json["res"] if hasattr(res, "json") and isinstance(res.json, dict) and "res" in res.json else res
        if isinstance(data, dict) and "rec_texts" in data:
            texts = data.get("rec_texts")
            if texts is None:
                continue
            polys = data.get("rec_polys")
            if polys is None or not len(polys):
                polys = data.get("dt_polys")
            if polys is None:
                polys = []
            for idx, txt in enumerate(texts):
                t = str(txt).strip()
                if not t:
                    continue
                if idx < len(polys) and len(polys[idx]) > 0:
                    pts = np.asarray(polys[idx], dtype=np.float32)
                    y0, y1 = float(pts[:, 1].min()), float(pts[:, 1].max())
                    x0, x1 = float(pts[:, 0].min()), float(pts[:, 0].max())
                else:
                    y0 = x0 = y1 = x1 = None
                items.append((y0, x0, y1, x1, t))
        elif isinstance(data, list):
            for entry in data:
                if not entry or len(entry) < 2:
                    continue
                box, rec = entry[0], entry[1]
                t = str(rec[0]).strip() if isinstance(rec, (list, tuple)) else str(rec).strip()
                if not t:
                    continue
                pts = np.asarray(box, dtype=np.float32)
                items.append((
                    float(pts[:, 1].min()),
                    float(pts[:, 0].min()),
                    float(pts[:, 1].max()),
                    float(pts[:, 0].max()),
                    t,
                ))
    return items


def find_visual_opening_quotes_in_line(
    line_gray,
    box_offset_x: int = 0,
    box_w: int | None = None,
) -> list[float]:
    """
    Wykrywa polski dolny cudzyslow otwierajacy „ (U+201E) na wycinku wiersza skanu:
      1) Estymuje nachylenie (skrzywienie) linii bazowej wzdloz wiersza (mediana nachylen Theil-Sen)
         i prostuje wycinek — eliminuje falszywe trafienia na literach (np. 'd' w 'dotyczace')
         oraz przesuniecie linii bazowej o kilka pikseli na szerokich wierszach skanu.
      2) Izoluje dokladne pasmo x-height biezacego wiersza (odporne na ciasna interlinie przypisow).
      3) Analizuje profil kolumnowy (gorne 55% x-height puste, dolne pasmo przy/pod linia bazowa pelne),
         dzieki czemu wykrywa znak „ nawet wtedy, gdy styka sie pikselem z szeryfem nastepnej litery (np. „n).
    Zwraca liste wzglednych pozycji x (0.0..1.0 wzdloz szerokosci tuszu w ramce wiersza).
    """
    import cv2
    import numpy as np

    h, w = line_gray.shape
    if h < 10 or w < 30:
        return []

    bw0 = (line_gray < 180).astype(np.uint8)
    mid_h = h * 0.5

    # 1) Estymacja i korekta lekkiego pochylenia wiersza skanu (Theil-Sen median slope)
    n_slices = min(8, max(3, w // 90))
    slice_w = max(30, w // n_slices)
    pts_x: list[float] = []
    pts_y: list[float] = []
    for s_idx in range(n_slices):
        c0 = s_idx * slice_w
        c1 = w if s_idx == n_slices - 1 else min(w, (s_idx + 1) * slice_w)
        rp = bw0[:, c0:c1].sum(axis=1)
        mp = int(rp.max())
        if mp < 4:
            continue
        above = rp >= (0.38 * mp)
        bands = []
        in_b = False
        b0 = 0
        for r in range(h):
            if above[r] and not in_b:
                b0 = r
                in_b = True
            elif not above[r] and in_b:
                if r - b0 >= 4:
                    bands.append((b0, r - 1))
                in_b = False
        if in_b and (h - b0 >= 4):
            bands.append((b0, h - 1))
        if not bands:
            continue
        bt, bb = min(bands, key=lambda b: abs(((b[0] + b[1]) * 0.5) - mid_h))
        pts_x.append((c0 + c1) * 0.5)
        pts_y.append((bt + bb) * 0.5)

    slope = 0.0
    if len(pts_x) >= 3:
        slopes = []
        for i in range(len(pts_x)):
            for j in range(i + 1, len(pts_x)):
                dx = pts_x[j] - pts_x[i]
                if abs(dx) >= 40:
                    slopes.append((pts_y[j] - pts_y[i]) / dx)
        if slopes:
            slope = max(-0.06, min(0.06, float(np.median(slopes))))

    if abs(slope) * w >= 1.0:
        cx_mid = w * 0.5
        M = np.array([[1.0, 0.0, 0.0], [-slope, 1.0, slope * cx_mid]], dtype=np.float32)
        deskewed = cv2.warpAffine(
            line_gray,
            M,
            (w, h),
            flags=cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_CONSTANT,
            borderValue=255,
        )
    else:
        deskewed = line_gray

    bw = (deskewed < 180).astype(np.uint8)
    row_proj = bw.sum(axis=1)
    max_p = int(row_proj.max())
    if max_p < 5:
        return []

    # 2) Wyznaczenie dokladnego pasma x-height wyprostowanego wiersza
    above_thr = row_proj >= (0.38 * max_p)
    bands = []
    in_b = False
    b0 = 0
    for r in range(h):
        if above_thr[r] and not in_b:
            b0 = r
            in_b = True
        elif not above_thr[r] and in_b:
            if r - b0 >= 4:
                bands.append((b0, r - 1))
            in_b = False
    if in_b and (h - b0 >= 4):
        bands.append((b0, h - 1))
    if not bands:
        return []

    xh_top, xh_bot = min(bands, key=lambda b: abs(((b[0] + b[1]) * 0.5) - mid_h))
    xh = max(5, xh_bot - xh_top + 1)

    # 3) Analiza profilu kolumnowego w obrebie TEGO wiersza
    u_top = xh_top
    u_bot = xh_top + max(3, int(round(0.55 * xh)))
    l_top = xh_top + max(3, int(round(0.55 * xh)))
    l_bot = min(h, xh_bot + max(3, int(round(0.48 * xh))))

    upper_col = bw[u_top:u_bot, :].sum(axis=0)
    lower_col = bw[l_top:l_bot, :].sum(axis=0)
    col_ink_xh = bw[xh_top:xh_bot + 1, :].sum(axis=0) > 0

    xs_all = np.where(col_ink_xh)[0]
    if len(xs_all) < 10:
        return []
    if box_w is not None and box_w > 10:
        in_box = xs_all[(xs_all >= max(0, box_offset_x - 4)) & (xs_all <= min(w - 1, box_offset_x + box_w + 4))]
        line_x0, line_x1 = (int(in_box[0]), int(in_box[-1])) if len(in_box) >= 10 else (int(xs_all[0]), int(xs_all[-1]))
    else:
        line_x0, line_x1 = int(xs_all[0]), int(xs_all[-1])
    line_w = max(1, line_x1 - line_x0)

    low_only = (upper_col == 0) & (lower_col >= 2)
    bridge_gap = max(2, int(round(0.35 * xh)))
    xs_lo = np.where(low_only)[0]
    if len(xs_lo) == 0:
        return []

    spans = []
    s0 = s1 = int(xs_lo[0])
    for xv in xs_lo[1:]:
        xv = int(xv)
        if xv - s1 - 1 <= bridge_gap and upper_col[s1 + 1:xv].sum() == 0:
            s1 = xv
        else:
            spans.append((s0, s1 + 1))
            s0 = s1 = xv
    spans.append((s0, s1 + 1))

    found_quotes: list[float] = []
    for gx0, gx1 in spans:
        gw = gx1 - gx0
        if not (max(5, int(round(0.50 * xh))) <= gw <= max(8, int(round(1.75 * xh)))):
            continue

        sub_low = bw[l_top:l_bot, gx0:gx1]
        if int(sub_low.sum()) < max(8, int(round(0.14 * xh * xh))):
            continue

        low_rows = np.where(sub_low.any(axis=1))[0]
        if len(low_rows) == 0:
            continue
        actual_bot = l_top + int(low_rows[-1])
        actual_top = l_top + int(low_rows[0])
        if actual_bot < xh_bot:
            continue
        if (actual_bot - actual_top + 1) > max(6, int(round(0.85 * xh))):
            continue

        # Bezposrednio po prawej musi stac pelna litera (gorne 55% x-height wypelnione)
        r_end = min(w, gx1 + max(4, int(round(0.60 * xh))))
        if (upper_col[gx1:r_end] >= 2).sum() < 2:
            continue

        # Po lewej musi byc poczatek wiersza, odstep miedzywyrazowy albo nawias otwierajacy '('
        any_col = (upper_col > 0) | (lower_col >= 2)
        left_cols = np.where(any_col[:gx0])[0]
        if len(left_cols) == 0:
            left_ok = True
        else:
            left_gap = gx0 - int(left_cols[-1]) - 1
            if left_gap >= max(2, int(round(0.24 * xh))):
                left_ok = True
            else:
                lx1 = int(left_cols[-1]) + 1
                lx0 = max(0, lx1 - max(4, int(round(0.65 * xh))))
                top_ext = bw[max(0, xh_top - max(2, int(0.35 * xh))):xh_top, lx0:lx1].sum() > 0
                bot_ext = bw[xh_bot + 1:min(h, xh_bot + max(2, int(0.35 * xh)) + 1), lx0:lx1].sum() > 0
                left_ok = bool(top_ext and bot_ext)
        if not left_ok:
            continue

        rel_x = (gx0 - line_x0) / float(line_w)
        found_quotes.append(rel_x)

    return found_quotes


def _insert_opening_quote_at_rel_x(text: str, rel_x: float, max_char_idx: int | None = None) -> tuple[str, bool]:
    L = len(text)
    if L < 2:
        return text, False
    limit = L if max_char_idx is None else min(L, max_char_idx)
    candidates = []
    for m in re.finditer(r'(?:^|(?<=[\s\(\[–—])|(?<=,,))(?=[A-Za-z\u00C0-\u024F0-9])', text):
        pos = m.start()
        if pos < limit:
            if pos > 0 and text[pos - 1] in '„"«“':
                continue
            candidates.append(pos)
    if not candidates:
        return text, False

    best_pos = min(candidates, key=lambda p: abs((p / float(L)) - rel_x))
    if abs((best_pos / float(L)) - rel_x) > 0.14:
        return text, False
    if best_pos >= 2 and text[best_pos - 2:best_pos] == ",,":
        return text[:best_pos - 2] + "„" + text[best_pos:], True
    return text[:best_pos] + "„" + text[best_pos:], True


def restore_visual_opening_quotes(
    img_bgr,
    box_items: list[tuple[float, float, float, float, str]],
) -> list[tuple]:
    """
    Zwraca (y0, x0, tekst, x1, y1) w kolejnosci czytania wierszy.
    Dla kazdego wiersza z niedomknietym cudzyslowem zamykajacym (" lub ” bez poprzedzajacego „)
    sprawdza wizualnie wyprostowany wycinek tego wiersza (a dla cytatow przeniesionych miedzy
    wierszami takze poprzedni wiersz w tym samym akapicie) i wstawia znak „ dokladnie
    przed wlasciwym wyrazem ze skanu.
    """
    import cv2

    if not box_items:
        return []

    if any(box[0] is None for box in box_items):
        warnings.warn("Brak geometrii OCR. Pomijam korektę wizualną i zachowuję kolejność modelu.")
        return [(None, None, box[4]) for box in box_items]
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    H, W = gray.shape

    sorted_items = [(y0, x0, y1, x1, t) for row in group_rows([(y0, x0, t, x1, y1) for y0, x0, y1, x1, t in box_items])
                    for y0, x0, t, x1, y1 in row]
    texts = [it[4] for it in sorted_items]

    open_depth = 0
    for idx, (y0, x0, y1, x1, _orig_t) in enumerate(sorted_items):
        t = texts[idx]
        q_positions = [m.start() for m in re.finditer(r'[„”"]', t)]
        if not q_positions:
            continue

        unmatched_close_pos: list[int] = []
        for qp in q_positions:
            ch = t[qp]
            if ch == "„":
                open_depth += 1
            elif ch == "”":
                if open_depth > 0:
                    open_depth -= 1
                else:
                    unmatched_close_pos.append(qp)
            else:
                is_after_word = (qp > 0 and bool(re.match(r'[A-Za-z\u00C0-\u024F0-9\.\!\?\)\]]', t[qp - 1])))
                is_before_word = (qp + 1 < len(t) and bool(re.match(r'[A-Za-z\u00C0-\u024F0-9]', t[qp + 1])))
                if is_before_word and not is_after_word:
                    open_depth += 1
                elif open_depth > 0:
                    open_depth -= 1
                else:
                    unmatched_close_pos.append(qp)

        if not unmatched_close_pos:
            continue

        for close_pos in unmatched_close_pos:
            cur_t = texts[idx]
            lh = max(12, int(round(y1 - y0)))
            pad_l = min(int(x0), max(16, int(round(1.6 * lh))))
            pad_top = max(3, int(round(0.20 * lh)))
            pad_bot = max(5, int(round(0.32 * lh)))
            cy0 = max(0, int(round(y0)) - pad_top)
            cy1 = min(H, int(round(y1)) + pad_bot)
            cx0 = max(0, int(round(x0)) - pad_l)
            cx1 = min(W, int(round(x1)) + 4)
            rel_close = close_pos / float(max(1, len(cur_t)))

            same_line_qs = [
                rx
                for rx in find_visual_opening_quotes_in_line(
                    gray[cy0:cy1, cx0:cx1],
                    box_offset_x=int(round(x0)) - cx0,
                    box_w=int(round(x1 - x0)),
                )
                if rx < rel_close - 0.01
            ]
            inserted = False
            if same_line_qs:
                new_t, ok = _insert_opening_quote_at_rel_x(cur_t, same_line_qs[-1], max_char_idx=close_pos)
                if ok:
                    texts[idx] = new_t
                    inserted = True

            # Jesli cytat zostal przeniesiony z poprzedniego wiersza (np. „niepew-\nnego marketingu”),
            # sprawdz wylacznie bezposrednio poprzedni wiersz (back == 1) w tym samym akapicie
            if not inserted and idx >= 1:
                py0, px0, py1, px1, _pt = sorted_items[idx - 1]
                plh = max(12, int(round(py1 - py0)))
                if (y0 - py1) <= 2.2 * max(lh, plh):
                    ppad_l = min(int(px0), max(12, int(round(1.2 * plh))))
                    pcy0 = max(0, int(round(py0)) - max(3, int(round(0.20 * plh))))
                    pcy1 = min(H, int(round(py1)) + max(5, int(round(0.32 * plh))))
                    pcx0 = max(0, int(round(px0)) - ppad_l)
                    pcx1 = min(W, int(round(px1)) + 4)
                    prev_qs = find_visual_opening_quotes_in_line(
                        gray[pcy0:pcy1, pcx0:pcx1],
                        box_offset_x=int(round(px0)) - pcx0,
                        box_w=int(round(px1 - px0)),
                    )
                    if prev_qs:
                        new_pt, ok = _insert_opening_quote_at_rel_x(texts[idx - 1], prev_qs[-1], max_char_idx=None)
                        if ok:
                            texts[idx - 1] = new_pt
                            inserted = True

    return [(y0, x0, text, x1, y1) for (y0, x0, y1, x1, _), text in zip(sorted_items, texts)]


def format_cell_lines(items):
    """Laczy rozpoznane fragmenty wewnatrz jednej komorki tabeli w czytelne wiersze."""
    if not items:
        return []
    if any(x[0] is None for x in items):
        return [x[2] for x in items]
    raw_lines = [" ".join(it[2] for it in row) for row in group_rows(items, 15.0)]

    # Polacz wyrazy dzielone myslnikiem miedzy wierszami w tej samej komorce
    merged: list[str] = []
    for ln in raw_lines:
        joined = ocr_text.join_word(merged[-1], ln) if merged else ln
        if merged and joined != merged[-1] + " " + ln:
            merged[-1] = joined
        else:
            merged.append(ln)
    return merged


def ocr_table_to_markdown(img_bgr, table_info: dict, ocr_predict_fn, hi_img_bgr=None, hi_ratio: float = 1.0) -> str:
    """
    Rozpoznaje tekst w kazdej komorce wykrytej tabeli osobno (zero zlewania kolumn i krawedzi).
    Jesli podano hi_img_bgr (render 300 DPI), wycina komorki w wysokiej rozdzielczosci dla ostrzejszych malych liter.
    Wykrywa rowniez skosny podzial komorki naglowka (np. Styl / Charakterystyka),
    odczytuje osobno oba trojkaty i renderuje go ze skosna linia SVG w HTML i EPUB.
    """
    import cv2
    import numpy as np

    img_bgr = table_info.get("aligned_image", img_bgr)
    src_img = hi_img_bgr if (hi_img_bgr is not None and hi_ratio > 1.01) else img_bgr
    ratio = hi_ratio if (hi_img_bgr is not None and hi_ratio > 1.01) else 1.0
    H, W = src_img.shape[:2]
    pad = int(round(14 * ratio))
    margin_in = max(3, int(round(3 * ratio)))
    cell_texts: dict[tuple[int, int], list[str]] = {}
    diag_cells: dict[tuple[int, int], tuple[str, list[str], list[str]]] = {}

    def ocr_crop_lines(cr) -> list[str]:
        g_c = cv2.cvtColor(cr, cv2.COLOR_BGR2GRAY)
        if (g_c < 180).mean() < 0.002:
            return []
        clean_cr = preprocess_for_ocr(cr)
        padded = cv2.copyMakeBorder(clean_cr, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=(255, 255, 255))
        res = ocr_predict_fn(padded)
        lines = format_cell_lines(extract_lines_from_result(res))
        if not lines:
            lines = format_cell_lines(extract_lines_from_result(ocr_predict_fn(cr)))
        if not lines:
            warnings.warn("Nie odczytano niepustej komórki tabeli.")
            return ["[komórka do sprawdzenia]"]
        return lines

    for cell in table_info["cells"]:
        x0, y0, x1, y1 = cell["bbox"]
        cx0 = max(0, int(round(x0 * ratio)) + margin_in)
        cy0 = max(0, int(round(y0 * ratio)) + margin_in)
        cx1 = min(W, int(round(x1 * ratio)) - margin_in)
        cy1 = min(H, int(round(y1 * ratio)) - margin_in)
        if cx1 - cx0 < 8 or cy1 - cy0 < 8:
            warnings.warn("Za mała komórka do rozpoznania.")
            cell_texts[(cell["r"], cell["c"])] = ["[komórka do sprawdzenia]"]
            continue

        crop = src_img[cy0:cy1, cx0:cx1]

        # Sprawdz skosny podzial w lewej gornej komorce naglowka (r==0, c==0)
        diag_info = detect_diagonal_split(crop) if (cell["r"] == 0 and cell["c"] == 0) else None
        if diag_info is not None:
            kind, (_lx1, ly1, _lx2, ly2) = diag_info
            ch, cw = crop.shape[:2]
            yy, xx = np.mgrid[0:ch, 0:cw]
            line_y = ly1 + (xx / max(cw - 1, 1)) * (ly2 - ly1)

            # Zamaskuj oba trojkaty z buforem 2.5 px, aby usunac sama skosna linie z obrazu dla OCR
            upper_crop = crop.copy()
            upper_crop[yy >= line_y - 2.5] = 255
            lower_crop = crop.copy()
            lower_crop[yy <= line_y + 2.5] = 255

            top_lines = ocr_crop_lines(upper_crop)
            bot_lines = ocr_crop_lines(lower_crop)
            diag_cells[(cell["r"], cell["c"])] = (kind, top_lines, bot_lines)
            cell_texts[(cell["r"], cell["c"])] = top_lines + bot_lines
            continue

        cell_texts[(cell["r"], cell["c"])] = ocr_crop_lines(crop)

    n_rows = table_info["n_rows"]
    n_cols = table_info["n_cols"]

    if not table_info["has_merges"] and not diag_cells:
        md_rows: list[str] = []
        for r in range(n_rows):
            vals = []
            for c in range(n_cols):
                lines = cell_texts.get((r, c), [])
                txt = "<br/>".join(ln.replace("|", "\\|") for ln in lines)
                vals.append(txt if txt else " ")
            md_rows.append("| " + " | ".join(vals) + " |")
            if r == 0:
                md_rows.append("| " + " | ".join(["---"] * n_cols) + " |")
        return "\n".join(md_rows)

    # Tabela ze scalonymi komorkami lub podzialem skosnym -> poprawny XHTML <table>
    by_row: dict[int, list[dict]] = {r: [] for r in range(n_rows)}
    for cell in table_info["cells"]:
        by_row[cell["r"]].append(cell)

    html_lines = ["<table>"]
    for r in range(n_rows):
        row_cells = sorted(by_row[r], key=lambda c: c["c"])
        if not row_cells:
            continue
        html_lines.append("  <tr>")
        tag = "th" if r == 0 else "td"
        for cell in row_cells:
            attrs = ""
            if cell["colspan"] > 1:
                attrs += f' colspan="{cell["colspan"]}"'
            if cell["rowspan"] > 1:
                attrs += f' rowspan="{cell["rowspan"]}"'

            key = (cell["r"], cell["c"])
            if key in diag_cells:
                kind, top_lines, bot_lines = diag_cells[key]
                is_multi = (len(top_lines) > 1 or len(bot_lines) > 1)
                cls = "diag-cell diag-tl-br" if kind == "tl_br" else "diag-cell diag-bl-tr"
                if is_multi:
                    cls += " diag-multiline"
                max_top = max((len(s) for s in top_lines), default=4)
                max_bot = max((len(s) for s in bot_lines), default=4)
                extra_em = 1.8 if is_multi else 1.2
                min_w_em = max(10.5, min(16.0, round(max(max_top, max_bot) * 0.96 + extra_em, 1)))
                if kind == "tl_br":
                    x1s, y1s, x2s, y2s = "0", "0", "100", "100"
                else:
                    x1s, y1s, x2s, y2s = "0", "100", "100", "0"
                top_html = "<br/>".join(html.escape(ln) for ln in top_lines) if top_lines else "&#160;"
                bot_html = "<br/>".join(html.escape(ln) for ln in bot_lines) if bot_lines else "&#160;"
                svg_line = (
                    '<svg class="diag-svg" xmlns="http://www.w3.org/2000/svg" '
                    'viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">'
                    f'<line x1="{x1s}" y1="{y1s}" x2="{x2s}" y2="{y2s}" '
                    'stroke="#333" stroke-width="1.2" vector-effect="non-scaling-stroke"/>'
                    "</svg>"
                )
                html_lines.append(
                    f'    <th class="{cls}" style="min-width: {min_w_em}em;"{attrs}>'
                    f"{svg_line}"
                    f'<div class="diag-top">{top_html}</div>'
                    f'<div class="diag-bottom">{bot_html}</div>'
                    "</th>"
                )
            else:
                lines = cell_texts.get(key, [])
                inner = "<br/>".join(html.escape(ln) for ln in lines)
                html_lines.append(f"    <{tag}{attrs}>{inner}</{tag}>")
        html_lines.append("  </tr>")
    html_lines.append("</table>")
    return "\n".join(html_lines)


PAGE_NUMBER = re.compile(r"(?:[-–—]\s*)?\d{1,3}(?:\s*[-–—])?")


def find_gutter(rows, blocks):
    """
    Lewa krawedz prawej szpalty albo None. Szpalty to dwa pasy pelnych wierszy z pusta przerwa miedzy nimi.
    Spis tresci, lista pojec i wiersz rozciety przez detektor nie spelniaja tych warunkow.
    """
    items = [it for row in rows for it in row]
    left, right = min(it[1] for it in items), max(it[3] for it in items)
    span = max(1.0, right - left)

    def width(it):
        return it[3] - it[1]

    def median(values):
        return sorted(values)[len(values) // 2]

    def is_columns(lhs, rhs, gutter):
        few, many = sorted((len(lhs), len(rhs)))
        if few < 2 or many < 4 or (few < 3 and many < 8):
            return False
        for side in (lhs, rhs):
            typical = median([width(it) for it in side])
            if typical < .22 * span or typical < .55 * (max(it[3] for it in side) - min(it[1] for it in side)):
                return False
        if sum(bool(re.fullmatch(r"[\divxlcm\s.,–—-]+", it[2], re.IGNORECASE)) for it in rhs) * 2 > len(rhs):
            return False
        if sum(abs(it[1] - gutter) <= .02 * span for it in rhs) * 2 < len(rhs):
            return False
        return max(min(it[0] for it in side) for side in (lhs, rhs)) < min(max(it[0] for it in side) for side in (lhs, rhs))

    best, best_score = None, 0
    for gutter in sorted({round(it[1]) for it in items if .2 * span < it[1] - left < .85 * span}):
        score = 0
        for band in split_bands(rows, blocks, gutter):
            if band[0] == "columns":
                lhs, rhs = ([it for row in side for it in row] for side in band[1:3])
                if is_columns(lhs, rhs, gutter):
                    score += len(lhs) + len(rhs)
        if score > best_score:
            best, best_score = gutter, score
    return best


def split_bands(rows, blocks, gutter):
    """
    Dzieli strone z gory na dol na pasy ("full", wiersze, bloki) oraz
    ("columns", lewe wiersze, prawe wiersze, lewe bloki, prawe bloki).
    """
    heights = sorted(it[4] - it[0] for row in rows for it in row)
    slack = .3 * heights[len(heights) // 2]

    def side(x0, x1):
        return "left" if x1 <= gutter + slack else "right" if x0 >= gutter - slack else "full"

    elements = []
    for row in rows:
        parts = {"left": [], "right": [], "full": []}
        for it in row:
            parts[side(it[1], it[3])].append(it)
        if parts["full"]:
            elements.append((row[0][0], "full", "row", row))
        else:
            elements.extend((row[0][0], name, "row", parts[name]) for name in ("left", "right") if parts[name])
    for block in blocks:
        elements.append((block[0], side(*block[2:]) if len(block) == 4 else "full", "block", block))
    elements.sort(key=lambda e: e[0])

    bands, current = [], []

    def close():
        if not current:
            return
        pick = lambda name, kind: [e[3] for e in current if e[1] == name and e[2] == kind]
        if {"left", "right"} <= {e[1] for e in current}:
            bands.append(("columns", pick("left", "row"), pick("right", "row"),
                          pick("left", "block"), pick("right", "block")))
        else:
            add_full(current)
        current.clear()

    def add_full(group):
        if not (bands and bands[-1][0] == "full"):
            bands.append(("full", [], []))
        for e in group:
            bands[-1][1 if e[2] == "row" else 2].append(e[3])

    for element in elements:
        if element[1] == "full":
            close()
            add_full([element])
        else:
            current.append(element)
    close()
    return bands


def reading_order(items, blocks, img_h):
    """Kolejnosc czytania: lista (wiersze, bloki), po jednej pozycji na szpalte lub pas pelnej szerokosci."""
    rows = group_rows(items)
    if not rows:
        return [(rows, blocks)]
    if any(len(it) < 5 for it in items):
        # Bez szerokosci ramek wystarcza tylko wyrazna, powtarzalna przerwa miedzy poczatkami wierszy.
        coords = sorted(it[1] for it in items)
        gap, mid = max(((b - a, (a + b) / 2) for a, b in zip(coords, coords[1:])), default=(0, 0))
        lhs, rhs = [it for it in items if it[1] < mid], [it for it in items if it[1] >= mid]
        if (not blocks and gap > .22 * img_h and min(len(lhs), len(rhs)) >= max(2, .5 * max(len(lhs), len(rhs)))
                and not all(PAGE_NUMBER.fullmatch(it[2]) for it in rhs)):
            return [(group_rows(lhs), []), (group_rows(rhs), [])]
        return [(rows, blocks)]
    gutter = find_gutter(rows, blocks)
    if gutter is None:
        return [(rows, blocks)]
    streams = []
    for band in split_bands(rows, blocks, gutter):
        if band[0] == "full":
            streams.append(band[1:])
        else:
            _, lhs, rhs, left_blocks, right_blocks = band
            for side, side_blocks in ((lhs, left_blocks), (rhs, right_blocks)):
                streams.extend(reading_order([it for row in side for it in row], side_blocks, img_h))
    return streams


def is_contents_line(row):
    """Pozycja spisu tresci: numer strony po wykropkowaniu albo za szeroka przerwa."""
    if re.search(r"(?:\.{4,}|…{2,}|(?:\s\.){3,})\s*\d{1,3}$", " ".join(it[2] for it in row)):
        return True
    if len(row) < 2 or len(row[-1]) < 5 or not PAGE_NUMBER.fullmatch(row[-1][2]):
        return False
    return row[-1][1] - row[-2][3] > 2 * (row[-1][4] - row[-1][0])


def assemble_page_markdown(items: list[tuple], img_h: int, table_blocks: list[tuple] | None = None) -> str:
    """
    Sklada akapity tekstu, tabele i przypisy w kolejnosci czytania.
    items: (y0, x0, tekst) albo (y0, x0, tekst, x1, y1); table_blocks: (y0, markdown) albo (y0, markdown, x0, x1).
    """
    table_blocks = sorted(table_blocks or [], key=lambda tb: tb[0])

    if any(x[0] is None for x in items):
        return "\n\n".join([x[2] for x in items] + [block[1] for block in table_blocks])
    note_y = min((block[0] for block in table_blocks if "footnote-sep" in block[1]), default=None)
    body = [it for it in items if note_y is None or it[0] <= note_y]
    note_rows = group_rows([it for it in items if note_y is not None and it[0] > note_y])
    # Usuwamy tylko odizolowane numery stron. Tresc dolnej strefy jest chroniona.
    body = [it for it in body if not (PAGE_NUMBER.fullmatch(it[2]) and (
        it[0] < .10 * img_h or (note_y is None and it[0] > .93 * img_h)))]
    if len(note_rows) > 1 and len(note_rows[-1]) == 1 and PAGE_NUMBER.fullmatch(note_rows[-1][0][2]):
        # Numer strony pod przypisami stoi poza ich lewym marginesem albo w wiekszym odstepie.
        last, above = note_rows[-1][0], note_rows[:-1]
        starts = [row[0][0] for row in above]
        pitch = min((b - a for a, b in zip(starts, starts[1:])), default=.016 * img_h)
        if last[1] - min(row[0][1] for row in above) > 22 or last[0] - starts[-1] > 1.8 * pitch:
            note_rows.pop()
    if not body and not table_blocks:
        body = items
    streams = reading_order(body, [b for b in table_blocks if note_y is None or b[0] < note_y], img_h)
    if note_y is not None:
        streams.append((note_rows, [b for b in table_blocks if b[0] >= note_y]))

    blocks: list[str] = []
    cur_para = ""
    para_lines: list[bool] = []  # czy kolejne wiersze biezacego akapitu sa wciete
    heading_bottom = None        # dolna krawedz naglowka, ktory moze miec ciag dalszy w nastepnym wierszu
    in_footnotes = False

    def format_footnote_para(text: str) -> str:
        t = text.strip()
        m = re.match(r"^(\d{1,3})[.)]?\s+(.+)$", t)
        if m:
            num, rest = m.group(1), m.group(2)
            return f'<p class="footnote"><sup>{html.escape(num)}</sup> {html.escape(rest, quote=False)}</p>'
        return f'<p class="footnote">{html.escape(t, quote=False)}</p>'

    def flush_para():
        nonlocal cur_para
        if cur_para:
            blocks.append(format_footnote_para(cur_para) if in_footnotes else cur_para.strip())
            cur_para = ""
        para_lines.clear()

    for rows, stream_blocks in streams:
        lines = [(min(it[0] for it in row), row[0][1], " ".join(it[2] for it in row),
                  max(it[3] for it in row) if len(row[0]) == 5 else None,
                  max(it[4] for it in row) if len(row[0]) == 5 else None) for row in rows]
        events = [(line[0], 0, i) for i, line in enumerate(lines)] + [(b[0], 1, b[1]) for b in stream_blocks]
        for _y, is_block, payload in sorted(events, key=lambda e: e[:2]):
            if is_block:
                flush_para()
                heading_bottom = None
                blocks.append(payload)
                in_footnotes = in_footnotes or "footnote-sep" in payload
                continue

            i = payload
            y, x, line_txt, x1, y1 = lines[i]
            near = lines[max(0, i - 8):i + 9]
            margin = min(line[1] for line in near)
            previous = lines[i - 1] if i else None
            after_heading, heading_bottom = heading_bottom, None
            # Samodzielna strzalka pionowa (↓ / ↑ / ↕) zawsze jako osobny wiersz
            if line_txt in ("↓", "↑", "↕"):
                flush_para()
                blocks.append(line_txt)
                continue

            # W sekcji przypisow dolnych (pod kreska) kazdy kolejny przypis zaczyna nowy mniejszy akapit
            if in_footnotes:
                if cur_para and (x - margin > 22.0
                                 or re.match(r"^\d{1,3}[.)]?\s+[A-ZĄĆĘŁŃÓŚŹŻ„\"]", line_txt)):
                    flush_para()
                cur_para = ocr_text.join_word(cur_para, line_txt) if cur_para else line_txt
                continue

            # Podpis tabeli, rysunku lub zrodlo (rowniez z dwukropkiem, np. Zródio:, Źródło:) zawsze jako osobny akapit
            if re.match(r"^(?:Tabela|Tabl\.|Rys\.|[ŹŻZ]r[óo]d[łli1][oa])(?:\s|:)", line_txt, re.IGNORECASE):
                flush_para()
                blocks.append(f"**{line_txt}**" if re.match(r"^(Tabela|Rys\.)\s", line_txt) else line_txt)
                continue

            is_upper = line_txt == line_txt.upper() and any(c.isalpha() for c in line_txt) and not line_txt.endswith(".")
            part = re.match(r"^(CZĘŚĆ|ROZDZIAŁ)\b", line_txt)
            if is_upper and not part and after_heading is not None and y - after_heading < .9 * (y1 - y):
                blocks[-1] = ocr_text.join_word(blocks[-1], line_txt)
                heading_bottom = y1
                continue
            if is_upper and len(line_txt) >= 6:
                flush_para()
                blocks.append(f"{'##' if part else '###'} {line_txt}")
                heading_bottom = None if part else y1
                continue

            indented = x - margin > 26.0
            ended = bool(re.search(r"[.!?:;…][”»)]?$", cur_para))
            if not previous:
                # Poczatek szpalty kontynuuje akapit, jesli zdanie jeszcze trwa.
                is_new_para = indented or ended
            elif indented:
                # Kolejne wiersze bloku wcietego w calosci (cytat) tworza jeden akapit.
                right = max((line[3] for line in near), default=0) if x1 is not None else 0
                short = x1 is not None and previous[3] < right - .2 * (right - margin)
                is_new_para = x - previous[1] > 13.0 or ended or short
            else:
                is_new_para = ended and len(para_lines) >= 2 and all(para_lines)
            if re.match(r"^([•\-–—]|\d{1,2}[.)]|[a-z]\))\s+", line_txt):
                # Myslnik otwiera pozycje listy lub kwestie, ale moze tez byc wtraceniem w srodku zdania.
                following = lines[i + 1][2] if i + 1 < len(lines) else ""
                aside = (re.match(r"[-–—]\s+[a-ząćęłńóśźż]", line_txt) and not indented and not ended
                         and not re.match(r"[-–—•]\s", cur_para) and not re.match(r"[-–—•]\s", following))
                is_new_para = is_new_para or not aside

            if cur_para and is_new_para:
                flush_para()
            cur_para = ocr_text.join_word(cur_para, line_txt) if cur_para else line_txt
            para_lines.append(indented)
            if is_contents_line(rows[i]):
                flush_para()

    flush_para()
    return "\n\n".join(blocks)




# ==============================================================================
# 3B. POLSKI SLOWNIK ODMIAN I KOREKTA BLEDOW OCR (SJP / LibreOffice pl_PL)
# ==============================================================================

_FOREIGN_DIAC_MAP = str.maketrans({
    "à": "a", "á": "a", "â": "a", "ã": "a", "ä": "a", "å": "a", "ā": "a", "ă": "a",
    "À": "A", "Á": "A", "Â": "A", "Ã": "A", "Ä": "A", "Å": "A", "Ā": "A", "Ă": "A",
    "è": "e", "é": "e", "ê": "e", "ë": "e", "ē": "e", "ĕ": "e", "ė": "e", "ě": "e",
    "È": "E", "É": "E", "Ê": "E", "Ë": "E", "Ē": "E", "Ĕ": "E", "Ė": "E", "Ě": "E",
    "ì": "i", "í": "i", "î": "i", "ï": "i", "ĩ": "i", "ī": "i", "ĭ": "i", "ı": "i",
    "Ì": "I", "Í": "I", "Î": "I", "Ï": "I", "Ĩ": "I", "Ī": "I", "Ĭ": "I",
    "ò": "o", "ô": "o", "õ": "o", "ö": "o", "ø": "o", "ō": "o", "ŏ": "o", "ő": "o",
    "Ò": "O", "Ô": "O", "Õ": "O", "Ö": "O", "Ø": "O", "Ō": "O", "Ŏ": "O", "Ő": "O",
    "ù": "u", "ú": "u", "û": "u", "ü": "u", "ũ": "u", "ū": "u", "ŭ": "u", "ů": "u", "ű": "u",
    "Ù": "U", "Ú": "U", "Û": "U", "Ü": "U", "Ũ": "U", "Ū": "U", "Ŭ": "U", "Ů": "U", "Ű": "U",
    "ý": "y", "ÿ": "y", "Ý": "Y", "Ÿ": "Y",
    "č": "c", "ç": "c", "Č": "C", "Ç": "C",
    "ď": "d", "Ď": "D",
    "ň": "n", "ñ": "n", "Ň": "N", "Ñ": "N",
    "ř": "r", "Ř": "R",
    "š": "s", "Š": "S",
    "ť": "t", "Ť": "T",
    "ž": "z", "Ž": "Z",
})

_PROTECTED_ABBREVS = {
    "wg", "np", "nr", "itd", "itp", "tzw", "tj", "tzn", "pt", "im", "ul", "al",
    "dr", "prof", "mgr", "inż", "hab", "red", "wyd", "rozdz", "tabl", "tab",
    "rys", "str", "ok", "mln", "tys", "mld", "proc", "godz", "min", "sek",
    "cdn", "por", "zob", "cyt", "art", "ust", "pkt", "poz", "ss", "vol", "no",
    "pp", "ed", "edit", "ibidem", "op", "cit", "et", "vs", "ex", "post", "ante",
}

_RULES_TIER_A = {
    "l": [("ł", 0.48)],
    "a": [("ą", 0.65)],
    "e": [("ę", 0.65)],
    "c": [("ć", 0.65)],
    "n": [("ń", 0.65)],
    "o": [("ó", 0.65)],
    "s": [("ś", 0.65)],
    "z": [("ż", 0.65), ("ź", 0.70)],
    "ż": [("ź", 0.58), ("z", 0.85)],
    "ź": [("ż", 0.58), ("z", 0.85)],
    "ą": [("a", 0.85)],
    "ć": [("c", 0.85)],
    "ę": [("e", 0.85)],
    "ł": [("l", 0.82)],
    "ń": [("n", 0.85)],
    "ó": [("o", 0.85)],
    "ś": [("s", 0.85)],
}

_RULES_TIER_B_1 = {
    "l": [("t", 0.88), ("i", 0.92), ("f", 1.02)],
    "t": [("l", 0.92), ("ł", 0.96), ("f", 1.05)],
    "i": [("l", 0.95), ("ł", 0.95), ("t", 1.02), ("j", 1.05)],
    "j": [("i", 0.88), ("l", 1.05)],
    "f": [("t", 1.02), ("l", 1.05)],
    "n": [("m", 1.02), ("u", 1.15)],
    "m": [("n", 1.08)],
    "c": [("e", 1.12), ("o", 1.15)],
    "e": [("c", 1.12), ("o", 1.18)],
    "o": [("c", 1.15), ("e", 1.18)],
    "u": [("n", 1.15)],
    "h": [("b", 1.15)],
    "d": [("a", 1.18)],
}

_RULES_TIER_B_2 = {
    "rn": [("m", 0.88)],
    "in": [("m", 0.92)],
    "ni": [("m", 0.94)],
    "nn": [("m", 1.00)],
    "ri": [("n", 1.02)],
    "cl": [("d", 1.02)],
    "vv": [("w", 0.98)],
    "ii": [("u", 1.05), ("n", 1.08)],
    "m":  [("rn", 1.12), ("in", 1.14), ("ni", 1.14)],
}

_PL_DICT_URLS = {
    "pl_PL.dic": [
        "https://raw.githubusercontent.com/LibreOffice/dictionaries/master/pl_PL/pl_PL.dic",
        "https://cdn.jsdelivr.net/gh/LibreOffice/dictionaries@master/pl_PL/pl_PL.dic",
    ],
    "pl_PL.aff": [
        "https://raw.githubusercontent.com/LibreOffice/dictionaries/master/pl_PL/pl_PL.aff",
        "https://cdn.jsdelivr.net/gh/LibreOffice/dictionaries@master/pl_PL/pl_PL.aff",
    ],
}


# Częste słowa funkcyjne innych języków, które nie są polskimi wyrazami.
_FOREIGN_WORDS = set((
    "the of and for with from der die das und von zur zum dem für les le des du aux une dans della dei del").split())


def strip_diacritics(word: str) -> str:
    return word.translate(str.maketrans("ąćęłńóśźżĄĆĘŁŃÓŚŹŻ", "acelnoszzACELNOSZZ"))


def apply_case_pattern(orig: str, repl_lower: str) -> str:
    if orig.isupper() and len(orig) > 1:
        return repl_lower.upper()
    if orig and orig[0].isupper():
        return repl_lower[0].upper() + repl_lower[1:]
    return repl_lower


def valid_odm(data):
    try:
        lines = data.decode("utf-8-sig").splitlines()
        return (len(data) > 1_000_000 and len(lines) > 10000 and
                any("," in x for x in lines[:1000]) and "<html" not in lines[0].lower())
    except (UnicodeError, IndexError):
        return False


def fetch_bytes(url, limit):
    import urllib.request
    from urllib.parse import urlsplit
    request = urllib.request.Request(url, headers={"User-Agent": "OCR-Skrypt/21"})
    with urllib.request.urlopen(request, timeout=60) as response:
        if hasattr(response, "geturl") and urlsplit(response.geturl()).scheme != "https":
            raise ValueError("Oczekiwano HTTPS")
        raw = response.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("Przekroczony limit rozmiaru słownika")
    return raw


def download_sjp_odm(dict_dir: Path) -> bool:
    from urllib.parse import urljoin, urlsplit
    from io import BytesIO
    from ocr_storage import atomic
    path = dict_dir / "odm.txt"
    if path.exists() and valid_odm(path.read_bytes()):
        return True
    try:
        url = "https://sjp.pl/sl/odmiany/"
        page = fetch_bytes(url, 4_000_000).decode("utf-8")
        match = re.search(r'href=["\']([^"\']*sjp-odm-[^"\']*\.zip)["\']', page, re.I)
        if not match:
            return False
        url = urljoin(url, match[1])
        if urlsplit(url).hostname not in ("sjp.pl", "www.sjp.pl") or urlsplit(url).scheme != "https":
            return False
        with zipfile.ZipFile(BytesIO(fetch_bytes(url, 64_000_000))) as archive:
            member = next((f for f in archive.infolist() if Path(f.filename).name.lower() == "odm.txt"), None)
            if member is None or member.file_size > 220_000_000:
                return False
            data = archive.read(member)
        if not valid_odm(data):
            return False
        atomic(path, data)
        return True
    except Exception as exc:
        print(f"[SJP] Nie udało się pobrać odmian: {exc}")
        return False


def ensure_polish_dict_files(dict_dir: Path) -> bool:
    """Kontrola lokalnej pary. Nigdy nie uruchamia sieci."""
    try:
        aff, dic = dict_dir / "pl_PL.aff", dict_dir / "pl_PL.dic"
        with aff.open("rb") as f:
            if not f.readline().strip().startswith(b"SET "):
                return False
        with dic.open("rb") as f:
            count = int(f.readline())
            return count > 10000 and abs(sum(1 for line in f if line.strip()) - count) < 20
    except (ValueError, OSError):
        return False


def download_all_polish_dicts(base_dir: Path) -> bool:
    from spylls.hunspell import Dictionary
    folder = base_dir / "slownik_pl"
    folder.mkdir(parents=True, exist_ok=True)
    sjp = download_sjp_odm(folder)

    def verify(path):
        if not ensure_polish_dict_files(path):
            return False
        try:
            lookup = Dictionary.from_files(str(path / "pl_PL")).lookup
            return all(lookup(word) for word in ("dom", "książka", "tekst"))
        except Exception as exc:
            print(f"[Hunspell] {exc}")
            return False

    hun = verify(folder)
    if not hun:
        with tempfile.TemporaryDirectory(dir=folder) as temp:
            stage = Path(temp)
            for i in range(2):
                try:
                    for name, sources in _PL_DICT_URLS.items():
                        (stage / name).write_bytes(fetch_bytes(sources[i], 32_000_000))
                    if not verify(stage):
                        continue
                    originals = {name: (folder/name).read_bytes() if (folder/name).exists() else None
                                 for name in _PL_DICT_URLS}
                    try:
                        for name in _PL_DICT_URLS:
                            os.replace(stage / name, folder / name)
                    except OSError:
                        for name, old in originals.items():
                            if old is None:
                                (folder/name).unlink(missing_ok=True)
                            else:
                                (folder/name).write_bytes(old)
                        raise
                    hun = True
                    break
                except Exception as exc:
                    print(f"[Hunspell] {exc}")
    print(f"SJP: {sjp}, Hunspell: {hun}")
    return sjp and hun



# Rdzen najczestszych polskich slow i odmian (Tier 1 = bardzo czeste ogolnopolskie, Tier 2 = czeste naukowe/ekonomiczne)
# Zapobiega wybieraniu rzadkich wyrazow ze slownika (np. "tępiej" zamiast "lepiej", "przemyśl" zamiast "przemysł").
_POLISH_FREQ_T1 = {
    "jest", "nie", "się", "tak", "ale", "czy", "już", "tylko", "może", "można", "należy",
    "trzeba", "warto", "bardzo", "bardziej", "najbardziej", "lepiej", "najlepiej", "gorzej",
    "więcej", "najwięcej", "mniej", "najmniej", "mało", "dużo", "wiele", "wielu", "wieloma",
    "również", "także", "jednak", "jednakże", "natomiast", "ponieważ", "dlatego", "zatem",
    "więc", "wtedy", "wówczas", "zawsze", "często", "rzadko", "czasem", "nigdy", "właśnie",
    "zarówno", "pomiędzy", "między", "przez", "przed", "przy", "nad", "pod", "wobec", "według",
    "wśród", "wokół", "podczas", "poprzez", "mimo", "pomimo", "zamiast", "oprócz", "ponad",
    "który", "która", "które", "którego", "której", "którym", "których", "którymi", "którą", "którzy",
    "każdy", "każda", "każde", "każdego", "każdej", "każdym", "każdym", "wszystko", "wszyscy",
    "wszystkie", "wszystkich", "wszystkim", "wszystkimi", "żaden", "żadna", "żadne", "żadnego", "żadnej",
    "taki", "taka", "takie", "takiego", "takiej", "takim", "takich", "taką", "sam", "sama", "samo",
    "samego", "samej", "samym", "samych", "inny", "inna", "inne", "innego", "innej", "innym", "innych",
    "nowy", "nowa", "nowe", "nowego", "nowej", "nowym", "nowych", "stary", "stara", "stare",
    "dobry", "dobra", "dobre", "dobrego", "dobrej", "dobrym", "dobrych", "zły", "zła", "złe",
    "duży", "duża", "duże", "dużego", "dużej", "dużym", "dużych", "mały", "mała", "małe", "małego", "małej",
    "wysoki", "wysoka", "wysokie", "wysokiego", "wysokim", "wysokich", "niski", "niska", "niskie",
    "szeroki", "szeroka", "szerokie", "szerokim", "wąski", "wielki", "wielka", "wielkie",
    "pełny", "pełna", "pełne", "pełnego", "pełnej", "pełnym", "pełnych", "zupełny", "zupełna", "zupełne",
    "cały", "cała", "całe", "całego", "całej", "całym", "całych", "całkowicie", "całkowity", "całkowita",
    "słaby", "słaba", "słabe", "słabego", "słabej", "słabym", "silny", "silna", "silne", "silnym",
    "stały", "stała", "stałe", "stałego", "stałej", "stałym", "stałych", "ciągły", "ciągła", "ciągłe",
    "główny", "główna", "główne", "głównego", "głównej", "głównym", "głównych", "głównie",
    "własny", "własna", "własne", "własnego", "własnej", "własnym", "własnych",
    "wspólny", "wspólna", "wspólne", "wspólnego", "wspólnej", "wspólnym", "wspólnych",
    "ogólny", "ogólna", "ogólne", "ogólnego", "ogólnej", "ogólnym", "ogólnych", "ogólnie",
    "szczególny", "szczególna", "szczególne", "szczególnie", "ściśle", "ścisły", "ścisła", "ścisłe",
    "bliski", "bliska", "bliskie", "zbliżony", "zbliżona", "zbliżone", "daleki", "daleko", "dalszy", "dalsze",
    "szybki", "szybka", "szybkie", "szybko", "wolny", "wolna", "wolne", "trudny", "trudna", "trudne",
    "prosty", "prosta", "proste", "łatwy", "łatwa", "łatwe", "łatwo", "ważny", "ważna", "ważne",
    "istotny", "istotna", "istotne", "istotnych", "konieczny", "konieczna", "konieczne",
    "możliwy", "możliwa", "możliwe", "niemożliwe", "prawdziwy", "słuszny", "słuszna", "słuszne", "słuszności",
    "był", "była", "było", "były", "byli", "być", "będzie", "będą", "będąc", "byłoby", "byłaby",
    "miał", "miała", "miało", "miały", "mieli", "mieć", "ma", "mają", "mając",
    "mógł", "mogła", "mogło", "mogły", "mogli", "móc", "mogą", "mogące",
    "musi", "muszą", "musiał", "musiała", "musiały", "powinien", "powinna", "powinno", "powinny",
    "chce", "chcą", "chciał", "chciała", "chęć", "wie", "wiedzą", "wiedział", "zna", "znają", "znany",
    "daje", "dają", "dał", "dała", "dało", "dawało", "dawała", "dawały", "dawać",
    "staje", "stają", "stał", "stało", "stały", "stali", "został", "została", "zostało", "zostały", "zostanie",
    "okazał", "okazała", "okazało", "okazały", "wykazywał", "wykazywała", "wykazywały",
    "stwierdził", "stwierdziła", "stwierdziło", "stwierdzili", "potwierdził", "potwierdziła", "potwierdziły",
    "przeprowadził", "przeprowadziła", "przeprowadziłem", "przeprowadzonych",
    "przeanalizował", "sformułował", "sformułowała", "określił", "określiła", "określili", "określone", "określonych",
    "występuje", "występują", "następuje", "następują", "funkcjonuje", "obejmuje", "umożliwia", "powoduje",
    "decyduje", "ogłasza", "przekonuje", "przedstawia", "zachęca", "uzyskuje", "określa", "wzywa", "zezwala",
    "działa", "działają", "działać", "działania", "działaniu", "działanie", "współdziałania", "współdziałanie",
    "pracuje", "pracują", "pracujących", "pracy", "praca", "pracę", "pracownik", "pracownika", "pracowników", "pracownicy",
    "człowiek", "człowieka", "ludzie", "ludzi", "ludziom", "ludźmi", "osoba", "osoby", "osobie", "osób",
    "czas", "czasu", "czasie", "czasem", "rok", "roku", "lat", "lata", "latach", "dzień", "dnia",
    "miejsce", "miejsca", "miejscu", "sposób", "sposobu", "sposobie", "cel", "celu", "cele", "celów",
    "wynik", "wyniku", "wyniki", "wyników", "skutek", "skutki", "przyczyna", "przyczyny", "powód", "powodu",
    "wpływ", "wpływu", "wpływem", "znaczenie", "znaczenia", "rola", "roli", "rolę", "wartość", "wartości",
    "poziom", "poziomu", "poziomie", "stopień", "stopnia", "stopniu", "stopniem", "zakres", "zakresu", "zakresie",
    "stan", "stanu", "stanie", "sytuacja", "sytuacji", "sytuację", "warunki", "warunków", "warunkach",
    "problem", "problemu", "problemy", "problemów", "zadanie", "zadania", "zadań", "sprawa", "sprawy",
    "decyzja", "decyzji", "decyzję", "decyzje", "decyzjach", "decyzjami", "wybór", "wyboru",
    "podstawa", "podstawy", "podstawie", "podstawę", "podstawą", "podstawowe", "podstawowych", "podstawowy",
    "zasada", "zasady", "zasad", "zasadą", "reguła", "reguły", "norma", "normy", "prawo", "prawa",
    "forma", "formy", "formie", "kształt", "rodzaj", "rodzaju", "typ", "typu", "styl", "stylu", "style", "stylów",
    "system", "systemu", "systemie", "systemy", "systemów", "struktura", "struktury", "strukturę", "strukturą",
    "proces", "procesu", "procesie", "procesy", "procesów", "metoda", "metody", "metod", "metodą",
    "środek", "środka", "środki", "środków", "narzędzie", "narzędzia", "element", "elementy", "elementów",
    "część", "części", "całość", "całości", "grupa", "grupy", "grupie", "zespół", "zespołu", "zespoły", "zespołów",
    "organizacja", "organizacji", "organizację", "organizacją", "organizacje", "organizacyjny", "organizacyjna", "organizacyjne", "organizacyjnego", "organizacyjnej",
    "zarządzanie", "zarządzania", "zarządzaniu", "zarządzaniem", "kierowanie", "kierowania", "kierowaniu",
    "kierownik", "kierownika", "kierownicy", "kierowników", "kierownictwo", "kierownictwa",
    "dyrektor", "dyrektora", "dyrektorowi", "dyrektorów", "dyrekcja", "dyrekcji",
    "przełożony", "przełożonego", "przełożonych", "podwładny", "podwładnego", "podwładni", "podwładnych", "podwładnym",
    "przedsiębiorstwo", "przedsiębiorstwa", "przedsiębiorstwie", "przedsiębiorstw", "przedsiębiorstwach", "przedsiębiorstwami",
    "firma", "firmy", "firmie", "firmy", "zakład", "zakładu", "oddział", "oddziału", "oddziałów", "oddziałach",
    "przemysł", "przemysłu", "przemyśle", "przemysłowy", "gospodarka", "gospodarki", "rynek", "rynku", "rynkowej",
    "produkcja", "produkcji", "produkcję", "produkcyjnej", "usługi", "usług", "handel", "handlu",
    "informacja", "informacji", "informację", "informacje", "wiedza", "wiedzy", "wiedzę", "nauka", "nauki",
    "badanie", "badania", "badań", "teoria", "teorii", "praktyka", "praktyki", "praktyce", "praktycznych",
    "analiza", "analizy", "ocena", "oceny", "oceną", "opinia", "opinii", "opinię", "opinie", "zdanie", "zdaniem",
    "pomysł", "pomysłu", "pomysły", "pomysłów", "inicjatywa", "inicjatywy", "wyobraźnia", "wyobraźni",
    "zaufanie", "zaufania", "zaufaniem", "dbałość", "dbałości", "sprawność", "sprawności", "efektywność", "efektywności",
    "jakość", "jakości", "ilość", "ilości", "wielkość", "wielkości", "koszt", "koszty", "kosztów", "zysk", "zysku", "zyskiem",
    "kontrola", "kontroli", "plan", "planu", "plany", "planów", "planowanie", "planowania", "procedura", "procedury",
    "wymiana", "wymiany", "zmiana", "zmiany", "zmianie", "zmian", "rozwój", "rozwoju", "postęp", "postępu",
    "źródło", "źródła", "źródeł", "przykład", "przykładu", "przykładem", "tabela", "tabeli", "rysunek", "schemat",
    "rozdział", "rozdziału", "strona", "strony", "stosunek", "stosunku", "stosunki", "stosunków",
    "odpowiedzialność", "odpowiedzialności", "swoboda", "swobody", "wolność", "władza", "władzy",
    "atmosfera", "atmosfery", "atmosferę", "solidarność", "solidarności", "motywacja", "motywacji", "motywacyjny",
    "nagroda", "nagrody", "nagradzanie", "premiowanie", "premiowania", "sankcja", "sankcje", "sankcjami", "strach",
    "mechanizm", "mechanizmu", "mechanizmy", "mechanizmów", "mechanizmem", "hierarchia", "hierarchii", "hierarchie",
    "środowisko", "środowiska", "otoczenie", "otoczenia", "kierunek", "kierunku", "kierunkach",
    "wewnętrzny", "wewnętrzna", "wewnętrzne", "wewnętrznego", "wewnętrznej", "wewnętrznym",
    "zewnętrzny", "zewnętrzna", "zewnętrzne", "zewnętrznego", "zewnętrznej", "zewnętrznym",
    "jednostka", "jednostki", "ekipa", "ekipy", "komórka", "komórki", "stanowisko", "stanowiska", "stanowisk",
    "technologia", "technologii", "techniczny", "techniczna", "techniczne", "elektroniczny",
    "społeczny", "społeczna", "społeczne", "społecznego", "społecznej", "ekonomiczny", "ekonomiczna", "ekonomiczne",
    "polityczny", "polityczna", "polityczne", "historyczny", "teoretyczny", "teoretyczna", "polski", "polskim", "polskiej",
}

_POLISH_FREQ_T2 = {
    "autokratyczny", "autokratyczna", "autokratyczne", "partycypacja", "partycypacji",
    "partycypacyjny", "partycypacyjna", "partycypacyjne", "partycypacyjnego",
    "konsultacja", "konsultacji", "konsultacją", "konsultacyjny", "konsultacyjnym", "konsultowane",
    "decentralizacja", "decentralizacją", "centralizacja", "scentralizowania", "zcentralizowaną",
    "sformalizowania", "sformalizowaną", "zróżnicowania", "zróżnicowanie", "zróżnicowaną",
    "integracja", "integracji", "integrująca", "integrującym", "koordynatorzy", "koordynacja",
    "demokratyzacja", "demokratyzacji", "paternalistyczna", "paternalistyczny", "życzliwy",
    "mechanistyczny", "organiczny", "plastycznie", "plastycznego", "spożywczego", "kontenerów",
    "wertykalną", "horyzontalną", "pionowym", "poziomym", "ukośnym", "międzyfunkcyjna", "międzyfunkcyjne",
    "indywidualnej", "indywidualni", "indywidualne", "kompetencji", "instrukcje", "precyzyjne", "precyzji",
    "okazjonalne", "okazyjne", "dystansem", "serdeczne", "sugestie", "sugestię", "akceptuje",
    "nastawienia", "operacyjnych", "banku", "narodowym", "tezę", "dyrektyw", "brytyjskich",
    "wyszczególnienie", "marketing", "marketingu", "niepewnego", "niepewny", "pewny", "pewnego",
    "konkurencyjna", "niestabilnego", "ustabilizowanej", "nieustabilizowanego", "zmiennego",
    "giętkość", "prostota", "podatnej", "przedefiniować", "dostosowany", "dostosowując",
    "narażania", "zatajenia", "odmiennej", "przeciwstawić", "przeważy", "odwagę", "propozycji",
    "rozwiązanie", "zagadnienie", "wyróżnia", "zależności", "zależna", "mierzona", "netto",
    "kierowniczych", "skoncentrowane", "personel", "personelu", "postawa", "średni", "średnia",
}


class PolishOCRCorrector:
    """
    Korektor typowych bledow OCR w oparciu o pelny polski slownik odmian (SJP / Hunspell pl_PL).
    - Nigdy nie zmienia slow, ktore juz sa poprawnymi polskimi formami odmienionymi.
    - Chroni nazwiska, nazwy obce (Likert, Turgeon, Québec, Société), skroty i znaczniki HTML/SVG.
    - Uzywa wazonego przeszukiwania bledow OCR (l->ł, polskie diakrytyki, l->t/i/f, rn/in/ni->m, n->m).
    """

    def __init__(self, lookup_fn, source_name: str = "pl_PL", name_lookup_fn=None):
        self._raw_lookup = lookup_fn
        self._name_lookup = name_lookup_fn or (lambda w: lookup_fn(w) and not lookup_fn(w.lower()))
        self.source_name = source_name
        self._lookup_cache: dict[str, bool] = {}
        self.frozen = False
        self._word_cache: dict[str, str] = {}
        self.corpus_counts: dict[str, int] = {}
        self.fixes_count = 0

    def prepare_corpus(self, pages):
        self.corpus_counts.clear()
        self._word_cache.clear()
        for page in pages:
            self.observe_text(page)
        self.frozen = True

    def observe_text(self, text: str) -> None:
        """Zlicza poprawne polskie wyrazy z tekstu ksiazki, aby czestsze slowa wygrywaly przy kolizjach."""
        word_re = re.compile(r"(?<![A-Za-z0-9_/])([A-Za-zÀ-ɏ]{3,})(?![A-Za-z0-9_])")
        def collect(part):
            for w in word_re.findall(part):
                if self.is_valid_any_case(w):
                    low = w.lower()
                    self.corpus_counts[low] = self.corpus_counts.get(low, 0) + 1
            return part
        ocr_text.transform(text, collect)

    def _freq_bonus(self, cand_low: str) -> float:
        bonus = 0.0
        if cand_low in _POLISH_FREQ_T1:
            bonus += 0.48
        elif cand_low in _POLISH_FREQ_T2:
            bonus += 0.24
        cnt = self.corpus_counts.get(cand_low, 0)
        if cnt > 0:
            bonus += min(0.35, 0.14 * math.log1p(cnt))
        return bonus

    def is_valid(self, word: str) -> bool:
        res = self._lookup_cache.get(word)
        if res is None:
            res = bool(self._raw_lookup(word))
            self._lookup_cache[word] = res
        return res

    def is_valid_any_case(self, word: str) -> bool:
        if self.is_valid(word):
            return True
        low = word.lower()
        if low != word and self.is_valid(low):
            return True
        cap = low.capitalize()
        if cap != word and self.is_valid(cap):
            return True
        return False

    def _find_best_candidate(self, base_low: str, is_capitalized: bool) -> str | None:
        max_cost = 1.80 if is_capitalized else 1.95
        allow_tier_b = len(base_low) >= 4
        pq: list[tuple[float, int, int, str]] = [(0.0, 0, 0, base_low)]
        visited = {(base_low, 0, 0): 0.0}
        pops = 0
        max_pops = 280
        # Zbieramy WSZYSTKIE poprawne kandydaty w oknie kosztu (first_cost + 0.55),
        # zeby slowa czeste (np. "lepiej") wygrywaly z rzadkimi (np. "tępiej")!
        found: list[tuple[float, str]] = []
        search_limit = max_cost

        while pq and pops < max_pops:
            cost, edits, tb_cnt, cur = heapq.heappop(pq)
            if cost > search_limit + 1e-9:
                break
            if cost > visited.get((cur, edits, tb_cnt), 999.0) + 1e-9:
                continue
            pops += 1

            if edits > 0:
                if self.is_valid(cur) or (is_capitalized and self.is_valid(cur.capitalize())):
                    if any(word == cur for _, word in found):
                        continue
                    score = cost - self._freq_bonus(cur)
                    found.append((score, cur))
                    if len(found) == 1:
                        search_limit = min(max_cost, cost + 0.55)
                    if len(found) >= 8:
                        break
                    continue

            if edits >= 3:
                continue

            L = len(cur)
            for idx, ch in enumerate(cur):
                if ch in _RULES_TIER_A:
                    for rep, w in _RULES_TIER_A[ch]:
                        nc = cost + w
                        if nc <= max_cost:
                            nxt = cur[:idx] + rep + cur[idx + 1:]
                            if nc < visited.get((nxt, edits + 1, tb_cnt), 999.0):
                                visited[(nxt, edits + 1, tb_cnt)] = nc
                                heapq.heappush(pq, (nc, edits + 1, tb_cnt, nxt))
                if allow_tier_b and (tb_cnt < (1 if is_capitalized else 2)) and ch in _RULES_TIER_B_1:
                    for rep, w in _RULES_TIER_B_1[ch]:
                        nc = cost + w
                        if nc <= max_cost:
                            nxt = cur[:idx] + rep + cur[idx + 1:]
                            if nc < visited.get((nxt, edits + 1, tb_cnt + 1), 999.0):
                                visited[(nxt, edits + 1, tb_cnt + 1)] = nc
                                heapq.heappush(pq, (nc, edits + 1, tb_cnt + 1, nxt))

            if allow_tier_b and (tb_cnt < (1 if is_capitalized else 2)):
                for idx in range(L):
                    if idx + 2 <= L:
                        pair = cur[idx:idx + 2]
                        if pair in _RULES_TIER_B_2:
                            for rep, w in _RULES_TIER_B_2[pair]:
                                nc = cost + w
                                if nc <= max_cost:
                                    nxt = cur[:idx] + rep + cur[idx + 2:]
                                    if nc < visited.get((nxt, edits + 1, tb_cnt + 1), 999.0):
                                        visited[(nxt, edits + 1, tb_cnt + 1)] = nc
                                        heapq.heappush(pq, (nc, edits + 1, tb_cnt + 1, nxt))
                    ch = cur[idx]
                    if ch in _RULES_TIER_B_2:
                        for rep, w in _RULES_TIER_B_2[ch]:
                            nc = cost + w
                            if nc <= max_cost:
                                nxt = cur[:idx] + rep + cur[idx + 1:]
                                if nc < visited.get((nxt, edits + 1, tb_cnt + 1), 999.0):
                                    visited[(nxt, edits + 1, tb_cnt + 1)] = nc
                                    heapq.heappush(pq, (nc, edits + 1, tb_cnt + 1, nxt))

        if found:
            found.sort(key=lambda item: (item[0], item[1]))
            return found[0][1]
        return None

    def correct_word(self, word: str) -> str:
        cached = self._word_cache.get(word)
        if cached is not None:
            if cached != word:
                self.fixes_count += 1
            return cached

        low = word.lower()
        if len(word) <= 2 or low in _PROTECTED_ABBREVS:
            self._word_cache[word] = word
            return word
        if word.isupper() and len(word) <= 5:
            self._word_cache[word] = word
            return word

        if self.is_valid_any_case(word):
            self._word_cache[word] = word
            return word

        norm = word.translate(_FOREIGN_DIAC_MAP)
        norm_low = norm.lower()
        if norm != word and self.is_valid_any_case(norm):
            res = apply_case_pattern(word, norm_low)
            self._word_cache[word] = res
            self.fixes_count += 1
            return res

        if word in _OCR_DISAMBIG_EXACT:
            res = _OCR_DISAMBIG_EXACT[word]
            self._word_cache[word] = res
            self.fixes_count += 1
            return res

        is_cap = word[0].isupper() and not word.isupper()
        best = self._find_best_candidate(norm_low, is_capitalized=is_cap)
        if best is not None:
            res = apply_case_pattern(word, best)
            self._word_cache[word] = res
            self.fixes_count += 1
            return res

        self._word_cache[word] = word
        return word

    def _compound_part(self, part: str) -> str | None:
        """Akceptuj znany człon albo jednoznaczne przywrócenie polskiego znaku."""
        if self.is_valid_any_case(part):
            return part
        if len(part) < 3 or len(part) > 48:
            return None
        matches = set()
        for i, ch in enumerate(part):
            if ch.lower() not in "acelnosz":
                continue
            for repl, _ in _RULES_TIER_A[ch.lower()]:
                candidate = part[:i] + (repl.upper() if ch.isupper() else repl) + part[i + 1:]
                if self.is_valid_any_case(candidate):
                    matches.add(candidate)
        return matches.pop() if len(matches) == 1 else None

    def _correct_hyphenated(self, value: str) -> str:
        """Usuń najwyżej jeden dywiz przeniesienia. Zachowaj prawdziwe łączniki."""
        parts = value.split("-")
        if (len(parts) > 3 or not value[1:].islower()
                or any(len(p) == 1 or p.lower() in _PROTECTED_ABBREVS for p in parts)
                or self.is_valid_any_case(value)):
            return value
        forms = [self._compound_part(p) for p in parts]
        if all(forms):
            return "-".join(forms)
        # Sprawdź każdy możliwy styk. Przy kilku interpretacjach nie zgaduj.
        options = set()
        for i in range(len(parts) - 1):
            if forms[i] and forms[i + 1]:
                continue
            merged = self._compound_part(parts[i] + parts[i + 1])
            candidate = forms[:i] + [merged] + forms[i + 2:]
            if all(candidate):
                options.add("-".join(candidate))
        return options.pop() if len(options) == 1 else value

    @staticmethod
    def _foreign_context(match) -> bool:
        """Wyraz w obcojęzycznym tytule: do trzech wyrazów dalej stoi obcy spójnik, przyimek lub rodzajnik."""
        text = match.string
        before = re.split(r"[.;:!?\n]", text[max(0, match.start() - 80):match.start()])[-1]
        after = re.split(r"[.;:!?\n]", text[match.end():match.end() + 80])[0]
        near = re.findall(r"[^\W\d_]+", before)[-3:] + [match[0]] + re.findall(r"[^\W\d_]+", after)[:3]
        return any(word.lower() in _FOREIGN_WORDS for word in near)

    def _looks_like_name(self, match, fixed: str) -> bool:
        """
        Wielka litera w środku zdania oznacza nazwę. Nie zamieniaj jej na zwykły rzeczownik (Ranke → Rankę),
        chyba że długi wyraz różni się wyłącznie polskimi znakami.
        """
        word = match[0]
        if not word[0].isupper() or word.isupper() or not re.search(r"[\w,]\s+\Z", match.string[:match.start()]):
            return False
        if self._name_lookup(fixed):
            return False
        return len(word) < 7 or strip_diacritics(word) != strip_diacritics(fixed)

    def correct_markdown(self, md_text: str) -> tuple[str, int]:
        md_text = ocr_text.resolve_breaks(md_text, self.is_valid_any_case)
        if not self.frozen:
            self.observe_text(md_text)
            self._word_cache.clear()
        before = self.fixes_count
        word_re = re.compile(r"(?<![\w/])([A-Za-z\u00C0-\u024F]+(?:[-’'][A-Za-z\u00C0-\u024F]+)*)(?=(\d{0,3})(?!\w))")
        def replace(m):
            value = m[0]
            # Do pięcioliterowego lub dłuższego wyrazu może przylegać numer przypisu. Krótsze to symbole.
            if (m[2] and len(value) < 5) or self._foreign_context(m):
                return value
            if "'" in value or "’" in value:
                return value
            if "-" in value:
                fixed = self._correct_hyphenated(value)
                self.fixes_count += int(fixed != value)
                return fixed
            fixed = self.correct_word(value)
            if fixed != value and self._looks_like_name(m, fixed):
                self.fixes_count -= 1
                return value
            return fixed
        result = ocr_text.transform(md_text, lambda part: word_re.sub(replace, part))
        return result, self.fixes_count - before


def load_polish_corrector(base_dir: Path) -> PolishOCRCorrector | None:
    """Ładuje wyłącznie lokalne pliki. Aktualizacja wymaga --download-dicts."""
    dict_dir = base_dir / "slownik_pl"
    sources: list[str] = []
    word_set: set[str] = set()

    # 1) Slownik dziedzinowy/wlasny (zawsze w paczce ZIP)
    custom_path = dict_dir / "wlasny_slownik.txt"
    if custom_path.exists():
        entries = {s.strip() for s in custom_path.read_text(encoding="utf-8-sig").splitlines()
                   if s.strip() and not s.lstrip().startswith("#")}
        word_set.update(entries)
        word_set.update(w.lower() for w in entries)
        sources.append(f"wlasny_slownik.txt ({len(entries)} haseł)")

    odm_path = dict_dir / "odm.txt"
    if odm_path.exists() and valid_odm(odm_path.read_bytes()):
        t0 = time.time()
        print(f"[SŁOWNIK PL] Ładowanie pełnego słownika odmian SJP ({odm_path.name})...")
        n_before = len(word_set)
        with open(odm_path, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                for tok in line.split(","):
                    w = tok.strip()
                    if w:
                        word_set.add(w)
                        word_set.add(w.lower())
        print(f"[SŁOWNIK PL] Wczytano {len(word_set) - n_before:,} form z SJP w {time.time() - t0:.1f}s")
        sources.append("SJP odm.txt")

    # 3) LibreOffice Hunspell pl_PL (przez spylls) — uzupelnienie lub zapas gdy brak odm.txt
    hun_lookup = None
    try:
        from spylls.hunspell import Dictionary
        if ensure_polish_dict_files(dict_dir):
            t0 = time.time()
            print("[SŁOWNIK PL] Ładowanie słownika odmian LibreOffice pl_PL (Hunspell)...")
            hun = Dictionary.from_files(str(dict_dir / "pl_PL"))
            hun_lookup = hun.lookup
            print(f"[SŁOWNIK PL] Gotowy pl_PL w {time.time() - t0:.1f}s")
            sources.append("LibreOffice pl_PL")
    except ImportError:
        if "SJP odm.txt" not in sources:
            print("[SŁOWNIK PL] Brak pakietu 'spylls' — doinstaluj przez pip install spylls lub uruchom POBIERZ_SLOWNIKI.bat.")
    except Exception as exc:
        print(f"[SŁOWNIK PL] Uwaga przy ładowaniu pl_PL: {exc}")

    if not word_set and hun_lookup is None:
        return None

    def combined_lookup(w: str) -> bool:
        if w in word_set:
            return True
        if hun_lookup is not None:
            return bool(hun_lookup(w))
        return False

    def name_lookup(w: str) -> bool:
        """Hasło istnieje tylko wielką literą. SJP zapisuje je tak wprost, Hunspell odrzuca małą."""
        return w in word_set or (hun_lookup is not None and hun_lookup(w) and not hun_lookup(w.lower()))

    src_label = " + ".join(sources)
    print(f"[SŁOWNIK PL] Aktywne słowniki: {src_label}")
    return PolishOCRCorrector(combined_lookup, src_label, name_lookup)


# ==============================================================================
# 4. URUCHOMIENIE SILNIKOW OCR (VL GPU / TURBO GPU / CPU)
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
    options = dict(lang="pl", device=device)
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
        with closing(page.render(scale=scale)) as bitmap:
            return bitmap.to_pil().convert("RGB").copy()


def pp_page(doc, page_no, image, predict):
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
    blocks, notes = [], []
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
        for fy, (_, y, _, h) in rules:
            if any(box[3] > y for box in exclusions):
                warnings.warn("Tabela w strefie przypisu. Pozostały tekst zachowano w odczycie strony.")
                continue
            start = round((y + h + 2) * ry)
            crop = hi[start:, :]
            if len(crop) >= 16:
                pad = 16
                padded = cv2.copyMakeBorder(preprocess_for_ocr(crop), pad, pad, pad, pad,
                                             cv2.BORDER_CONSTANT, value=(255, 255, 255))
                boxes = extract_lines_with_boxes(predict(padded))
                for cy, cx, text, *corner in restore_visual_opening_quotes(padded, boxes):
                    if cy is not None:
                        notes.append(((start + max(0, cy - pad)) / ry, max(0, cx - pad) / rx, text,
                                      max(0, corner[0] - pad) / rx, (start + max(0, corner[1] - pad)) / ry))
            if notes:
                blocks.append((fy, '<hr class="footnote-sep"/>'))
                masked[max(0, y - 2):, :] = 255
            else:
                warnings.warn("Brak odczytu strefy przypisu. Pozostawiono ją w OCR strony.")
        del hi
    for _, _, _, (x, y, w, h) in arrows:
        masked[max(0, y-2):y+h+2, max(0, x-2):x+w+2] = 255
    body = preprocess_for_ocr(masked)
    boxes = extract_lines_with_boxes(predict(body))
    if not boxes and has_visible_content(masked[:, :, 0]):
        boxes = extract_lines_with_boxes(predict(masked))
        if not boxes:
            warnings.warn(f"Strona {page_no}: nie rozpoznano części widocznej treści.")
            # Znacznik nalezy do tresci strony, wiec stoi przed kreska przypisow.
            blocks.append((min((b[0] for b in blocks if "footnote-sep" in b[1]), default=height) - 1.0,
                           ocr_text.review_note(page_no)))
    items = restore_visual_opening_quotes(body, boxes)
    items.extend(notes)
    if all(it[0] is not None for it in items):
        items.extend((y, x, sym, box[0] + box[2], box[1] + box[3]) for y, x, sym, box in arrows)
    else:
        items.extend((None, None, sym) for _, _, sym, _ in arrows)
    return assemble_page_markdown(items, height, table_blocks=blocks)


def vl_page(model, image, cache, out_dir):
    """Oddzielny folder na każdą predykcję. Zachowuj tylko wskazane ilustracje."""
    from ocr_storage import atomic
    from urllib.parse import quote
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


def finalize(pages, target, corrector, heuristics, mode, title, author, root, merge=True):
    valid = corrector.is_valid_any_case if corrector else None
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
    with publication(target) as staged:
        staged.write_text(text, encoding="utf-8")
        save_printable_html(text, staged.with_suffix(".html"), title, root)
        save_epub(text, staged.with_suffix(".epub"), title, author, root)
    print(f"GOTOWE! {target} + HTML + EPUB, powiązane przypisy: {links}")
    return target


def run_ocr_job(input_pdf: Path, output_md: Path, mode: str, threads: int = 8,
                start_page: int = 1, end_page: int | None = None, title=None, author="",
                use_dict=True, footnotes_mode="bottom", use_heuristics=True, gpu_index=None,
                model_revision="default", refresh=False):
    import pypdfium2 as pdfium
    import numpy as np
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
        device = "cpu" if mode == "cpu" else check_paddle_gpu(gpu_index)
        scale = {"vl": 2.5, "turbo": 3.2, "cpu": 3.0}[mode]
        settings = dict(mode=mode, device=device, lang="pl", scale=scale, detail=4.2,
                        model=model_revision, threads=threads,
                        pir=PIR_AT_STARTUP)
        cache = Checkpoints(input_pdf, cache_base, settings)
        pages, model = [], None
        executed = 0
        start = time.monotonic()
        print(f"[PRACA] {cache.root} | {mode}, {device} | {settings['model']}")
        ready = {} if refresh else {p: cache.read(p) for p in range(start_page, last + 1)}
        pending = last - start_page + 1 - sum(raw is not None for raw in ready.values())
        for page_no in range(start_page, last + 1):
            raw = ready.pop(page_no, None)
            if raw is not None:
                pages.append(raw)
                print(f"[POMINIĘTO] {page_no}/{last}")
                continue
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
                    raw = pp_page(doc, page_no, image, predict)
                note = ocr_text.review_note(page_no)
                if not raw.strip() and has_visible_content(np.array(image.convert("L"))):
                    raw = note
                state = "unread" if note in raw else "ok" if raw.strip() else "blank"
            # Stanu „unread” nie wznawiamy z cache, więc kolejne uruchomienie ponowi odczyt strony.
            # Nie ponawiaj z cache GPU stron odczytanych po awaryjnej zmianie urządzenia.
            cache.write(page_no, raw, device, state if device == settings["device"] else "fallback", assets)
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
    result = finalize(pages, output_md, corrector, use_heuristics, footnotes_mode,
                      title or input_pdf.stem, author, output_md.parent)
    if review:
        print(f"[DO SPRAWDZENIA] Strony PDF z nieodczytaną treścią: {', '.join(map(str, review))}. "
              "Miejsca oznaczono w tekście.")
    return result


def _strip_existing_fn_links(md_text):
    return ocr_text.strip_links(md_text)


def run_fix_existing_file(input_md: Path, footnotes_mode="bottom", use_heuristics=True,
                          title=None, author="", use_dict=True, output=None):
    corrector = load_polish_corrector(Path(__file__).parent) if use_dict else None
    if use_dict and corrector is None:
        raise RuntimeError("Brak polskiego słownika. Użyj --no-dict albo pobierz słowniki.")
    suffix = "_popr_koniec" if footnotes_mode == "end" else "_popr"
    target = check_paths(input_md, output or input_md.with_name(input_md.stem + suffix + ".md"))
    raw = input_md.read_text(encoding="utf-8-sig")
    return finalize([raw], target, corrector, use_heuristics, footnotes_mode,
                    title or input_md.stem, author, input_md.parent, merge=False)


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
                       title=args.title, author=args.author, use_dict=not args.no_dict)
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
