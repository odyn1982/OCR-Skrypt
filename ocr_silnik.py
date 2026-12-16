"""
Uniwersalny silnik OCR ksiazek PDF pod Windows (PaddleOCR 3.x) — v18 (prostowanie pochylenia wiersza + profil kolumnowy dla „ w przypisach 300 DPI i cytatach + slowniki + EPUB 3/2):
  - Auto-detekcja sprzetu (--probe-bat)
  - Komputer z RTX 3060 Ti 8 GB (NVIDIA CC >= 7.0, >= 6.5 GB VRAM):
      * tryb "vl"    : PaddleOCR-VL na GPU (najwyzsza jakosc, kontekstowe l/ł, t, tabele)
      * tryb "turbo" : szybki PP-OCR na GPU + detekcja tabel OpenCV
  - Komputer z Ryzen 7 1700 + GTX 1050 Ti 4 GB (lub samo CPU):
      * tryb "cpu"   : PP-OCR na CPU (oneDNN=OFF) + detekcja i rekonstrukcja tabel OpenCV
  - Poprawiony, w pelni zgodny eksport EPUB 3.0 + EPUB 2 (dcterms:modified + toc.ncx + walidacja XHTML)

Wynik zapisuje jednoczesnie jako:
  1) .md   - czysty tekst Markdown z tabelami
  2) .html - sformatowany A5 (otworz w Edge/Chrome -> Ctrl+P -> Zapisz jako PDF)
  3) .epub - gotowy e-book (Kindle Oasis / Calibre / SumatraPDF / Adobe Digital Editions / tablet)
"""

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
                    cc = float(parts[2]) if re.match(r"^\d+(\.\d+)?$", parts[2]) else infer_cc_from_name(name)
                    drv = parts[3] if len(parts) >= 4 else ""
                    gpus.append(dict(name=name, vram_gb=vram_mb / 1024.0, cc=cc, driver=drv))
            if gpus:
                return gpus
    except Exception:
        pass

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
                    gpus.append(dict(name=name, vram_gb=vram_mb / 1024.0, cc=infer_cc_from_name(name), driver=""))
    except Exception:
        pass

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
        title = "PaddleOCR-VL na GPU (MAX JAKOŚĆ)"
        reason = (
            f"Wykryta karta {best_gpu['name']} ({best_gpu['vram_gb']:.1f} GB VRAM, Compute Capability {best_gpu['cc']:.1f}) "
            "obsługuje sprzętowo model wizyjno-językowy PaddleOCR-VL (rdzenie Tensor, >= 6.5 GB VRAM).\n"
            "Ten tryb najlepiej odtwarza z kontekstu urwane polskie litery 'ł' i 't' oraz tabele."
        )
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
    ]
    bat_out.write_text("\r\n".join(bat_lines) + "\r\n", encoding="ascii")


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
    return apply_polish_html_typography(sanitize_xhtml_fragment(raw))


def save_printable_html(md_text: str, dst_html: Path, title: str) -> None:
    body = md_to_html_body(md_text)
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
    try:
        ET.fromstring(xhtml_doc.encode("utf-8"))
        return xhtml_doc
    except ET.ParseError:
        # Bezpieczny fallback gdyby OCR zwrocil niepoprawny surowy znacznik HTML
        safe_paras = "\n".join(
            f"<p>{html.escape(chunk.strip())}</p>"
            for chunk in re.split(r"\n\s*\n", sec_md)
            if chunk.strip()
        )
        return (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<!DOCTYPE html>\n'
            '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="pl" lang="pl">\n'
            "<head>\n"
            f"  <title>{html.escape(sec_title)}</title>\n"
            '  <link rel="stylesheet" type="text/css" href="style.css"/>\n'
            "</head>\n"
            f"<body>\n{safe_paras}\n</body>\n"
            "</html>\n"
        )


def save_epub(md_text: str, dst_epub: Path, title: str, author: str = "") -> None:
    """
    Zapisuje w pelni poprawny EPUB 3.0 zgodny wstecznie z EPUB 2:
      - nieskompresowany mimetype jako pierwszy wpis archiwum
      - wymagany znacznik <meta property="dcterms:modified"> w content.opf
      - OEBPS/nav.xhtml (EPUB 3) ORAZ OEBPS/toc.ncx + <spine toc="ncx"> (EPUB 2 / Kindle / Windows)
      - walidacja XML kazdego pliku .xhtml
    """
    raw_sections = re.split(r"(?m)^(?=#{1,2}\s+)", md_text.strip())
    sections = [s.strip() for s in raw_sections if s.strip()]
    if not sections:
        sections = [md_text.strip() or "(brak tekstu)"]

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
        nav_links = []
        ncx_points = []

        # Najpierw wygeneruj wszystkie sekcje XHTML w pamieci i zmapuj kotwice id="fn-..." / id="fnref-..."
        rendered_secs: list[tuple[int, str, str, str]] = []
        anchor_to_file: dict[str, str] = {}
        for idx, sec_md in enumerate(sections, start=1):
            first_line = sec_md.splitlines()[0].lstrip("#").strip() if sec_md.splitlines() else f"Część {idx}"
            sec_title = first_line[:90] or f"Część {idx}"
            fname = f"sec_{idx:04d}.xhtml"
            xhtml_doc = build_valid_xhtml_doc(sec_title, sec_md)
            # Usun szerokie inline min-width w naglowkach skosnych, aby tabele w EPUB nie wylewaly sie na druga strone
            xhtml_doc = re.sub(r'(<th\s+class="diag-cell[^"]*")\s+style="min-width:[^"]*"', r'\1', xhtml_doc)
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
            manifest_items.append(f'    <item id="s{idx:04d}" href="{fname}" media-type="application/xhtml+xml"/>')
            spine_items.append(f'    <itemref idref="s{idx:04d}"/>')
            nav_links.append(f'      <li><a href="{fname}">{html.escape(sec_title)}</a></li>')
            ncx_points.append(
                f'    <navPoint id="navPoint-{idx}" playOrder="{idx}">\n'
                f"      <navLabel><text>{html.escape(sec_title)}</text></navLabel>\n"
                f'      <content src="{fname}"/>\n'
                "    </navPoint>"
            )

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
            + "\n".join(nav_links)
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
            '    <meta name="dtb:depth" content="1"/>\n'
            '    <meta name="dtb:totalPageCount" content="0"/>\n'
            '    <meta name="dtb:maxPageNumber" content="0"/>\n'
            "  </head>\n"
            f"  <docTitle><text>{html.escape(title)}</text></docTitle>\n"
            "  <navMap>\n"
            + "\n".join(ncx_points)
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

def _parse_footnote_block(fn_block_md: str) -> list[tuple[str, str]]:
    """
    Wyciaga liste przypisow (numer, tresc_html_bez_numeru) z fragmentu przypisow.
    Obsluguje format v9 (<li value="16"><aside class="footnote-body">...</aside>),
    format v6-v8 (<p class="footnote"><sup>16</sup> ...</p>) oraz surowe akapity '16 ...'.
    """
    notes: list[tuple[str, str]] = []
    # 0a) Format v10: <div class="fn-entry"...><span class="fn-num">16.</span> <aside class="footnote-body"...>TEKST</aside>...</div>
    div_matches = re.findall(
        r'<div\s+class="fn-entry[^"]*"[^>]*>(?:\s*<span\s+class="fn-num">(\d{1,3})\.?</span>)?\s*<aside\s+class="footnote-body"[^>]*>(.*?)</aside>.*?</div>',
        fn_block_md,
        flags=re.DOTALL,
    )
    if div_matches:
        for num, body in div_matches:
            notes.append((num.strip(), body.strip()))
        return notes

    # 0b) Format v9: <li value="16"><aside class="footnote-body"...>TEKST</aside>...</li>
    li_matches = re.findall(
        r'<li(?:\s+value="(\d{1,3})")?[^>]*>\s*<aside\s+class="footnote-body"[^>]*>(.*?)</aside>.*?</li>',
        fn_block_md,
        flags=re.DOTALL,
    )
    if li_matches:
        for num, body in li_matches:
            notes.append((num.strip(), body.strip()))
        return notes

    p_matches = re.findall(r'<p\s+class="footnote"[^>]*>(.*?)</p>', fn_block_md, flags=re.DOTALL)
    if p_matches:
        for inner in p_matches:
            inner_clean = re.sub(r'\s*<a\s+class="fn-back"[^>]*>.*?</a>\s*$', "", inner.strip(), flags=re.DOTALL)
            m = re.match(r'^(?:<a[^>]*>)?\s*<sup>\s*(\d{1,3})\s*</sup>\s*(?:</a>)?\s*(.+)$', inner_clean, flags=re.DOTALL)
            if m:
                notes.append((m.group(1), m.group(2).strip()))
                continue
            m2 = re.match(r'^(\d{1,3})\s+(.+)$', inner_clean, flags=re.DOTALL)
            if m2:
                notes.append((m2.group(1), m2.group(2).strip()))
            else:
                notes.append(("", inner_clean.strip()))
        return notes

    # 2) Surowe akapity Markdown (np. ze starszych plikow testowych przed v6)
    for chunk in re.split(r"\n\s*\n", fn_block_md.strip()):
        c = chunk.strip()
        if not c:
            continue
        m = re.match(r"^(\d{1,3})\s+(.+)$", c, flags=re.DOTALL)
        if m:
            notes.append((m.group(1), html.escape(m.group(2).strip())))
        else:
            notes.append(("", html.escape(c)))
    return notes


def _inject_callout_in_text(body_md: str, fn_num: str, uid: int) -> tuple[str, bool]:
    """
    Szuka odnosnika przypisu `fn_num` w tresci strony (poza tagami HTML/SVG)
    i zamienia go na klikalny indeks gorny <a class="fn-ref" id="fnref-{uid}" href="#fn-{uid}"><sup>{fn_num}</sup></a>.
    Obsluguje:
      - dokladny numer przyklejony do slowa lub cudzyslowu/nawiasu (np. demokratyzacji16., myśleć"10.)
      - juz sformatowany <sup>16</sup>
      - zgubiona poczatkowa jedynke przez OCR w numerach 10-19 (np. demokratyzacji6. -> demokratyzacji<sup>16</sup>.)
    """
    link_html = f'<a class="fn-ref" id="fnref-{uid}" href="#fn-{uid}"><sup>{fn_num}</sup></a>'

    # Podziel tekst na tagi HTML i zwykly tekst, zeby nigdy nie psuc atrybutow HTML/SVG
    tokens = re.split(r"(<[^>]+>)", body_md)

    def try_pass(pattern: re.Pattern, replace_group_idx: int) -> bool:
        for i, tok in enumerate(tokens):
            if not tok or tok.startswith("<"):
                continue
            # Pomin jesli token jest juz wewnatrz <a class="fn-ref">...</a>
            if i > 0 and 'class="fn-ref"' in tokens[i - 1]:
                continue
            m = pattern.search(tok)
            if m:
                s, e = m.span(replace_group_idx)
                tokens[i] = tok[:s] + link_html + tok[e:]
                return True
        return False

    # Pass 0: juz istniejacy <sup>{fn_num}</sup> (nieopakowany w fn-ref)
    pat_sup = re.compile(rf'(?<!fn-ref">)(<sup>\s*{re.escape(fn_num)}\s*</sup>)')
    m0 = pat_sup.search(body_md)
    if m0:
        s, e = m0.span(1)
        return body_md[:s] + link_html + body_md[e:], True

    # Pass 1: dokladny numer fn_num przyklejony do slowa (>=3 litery) albo znaku zamkniecia (" ” » ' ))
    pat_exact = re.compile(
        rf'(?:[A-Za-z\u00C0-\u024F]{{3,}}|["”»\'\)\]])({re.escape(fn_num)})(?=[.,;:!?\)\]\s"\'”»]|$)'
    )
    if try_pass(pat_exact, 1):
        return "".join(tokens), True

    # Pass 2: zgubiona cienka jedynka na poczatku numeru 10..19 (np. demokratyzacji6. -> przypis 16)
    if len(fn_num) == 2 and fn_num[0] == "1":
        d2 = re.escape(fn_num[1])
        # Wymagamy przyklejenia bez spacji do slowa (>=3 litery) lub cudzyslowu/nawiasu
        # (nie rusza "Tabela 6.", "tab. 6.", "1965", "s. 16", "16 marca")
        pat_drop1 = re.compile(
            rf'(?:[A-Za-z\u00C0-\u024F]{{3,}}|["”»\'\)\]])({d2})(?=[.,;:!?\)\]\s"\'”»]|$)'
        )
        if try_pass(pat_drop1, 1):
            return "".join(tokens), True

        # Wariant gdy OCR odczytal '1' jako 'l' lub 'I' przed druga cyfra (np. oryginalnel2.)
        pat_l_digit = re.compile(
            rf'[A-Za-z\u00C0-\u024F]{{3,}}([lI]{d2})(?=[.,;:!?\)\]\s"\'”»]|$)'
        )
        if try_pass(pat_l_digit, 1):
            return "".join(tokens), True

    # Pass 3: dokladny numer oddzielony pojedyncza spacja po cudzyslowie/nawiasie (np. myśleć" 10.)
    pat_quote_sp = re.compile(
        rf'(?<=["”»\'\)])\s+({re.escape(fn_num)})(?=[.,;:!?\s]|$)'
    )
    if try_pass(pat_quote_sp, 1):
        return "".join(tokens), True

    return body_md, False


def _strip_fn_links_idempotent(md_text: str) -> str:
    """Usuwa wielokrotne lub istniejace opakowania <a class="fn-ref"> i <a class="fn-back"> (idempotentne)."""
    s = md_text
    prev = None
    while prev != s:
        prev = s
        s = re.sub(r'<a\s+class="fn-ref"[^>]*>(.*?)</a>', r'\1', s, flags=re.DOTALL)
    s = re.sub(r'\s*<a\s+class="fn-back"[^>]*>.*?</a>', '', s, flags=re.DOTALL)
    return s


def process_document_footnotes(page_mds: list[str], footnotes_mode: str = "bottom") -> tuple[str, int]:
    """
    Przetwarza przypisy we wszystkich stronach dokumentu (w pelni idempotentnie):
      1) W tresci kazdej strony wykrywa odnosniki przypisow (w tym naprawa zgubionej jedynki
         np. demokratyzacji6. -> demokratyzacji<sup>16</sup>.) i zamienia je na pojedyncze klikalne lacza.
      2) Kazdy przypis renderuje jako:
           <li value="16"><aside class="footnote-body" id="fn-1">CZYSTY TEKST</aside> <a class="fn-back"...>↩</a></li>
         Dzieki temu:
           - w okienku popup (Calibre / Kindle / Apple Books) wyswietla sie TYLKO czysty tekst przypisu
             bez powtorzonej liczby 16 i bez wciecia/strzalki powrotu,
           - na stronie Przypisy (oraz w HTML/PDF) wyswietla sie pelna numerowana lista '16. Tekst ↩'.
      3) footnotes_mode == 'bottom': przypisy zostaja u dolu strony pod kreska.
         footnotes_mode == 'end': przypisy sa zebrane w sekcji '## Przypisy' na koncu pliku.
    """
    sep_re = re.compile(r'<hr\s+class="footnote-sep"\s*/?>', flags=re.IGNORECASE)
    end_sec_re = re.compile(r'(?m)^##\s+Przypisy\s*$')
    out_pages: list[str] = []
    collected_endnotes: list[str] = []
    uid_counter = 0
    matched_refs = 0

    for raw_page in page_mds:
        page_md = _strip_fn_links_idempotent(raw_page)
        if not page_md.strip():
            continue

        m_sep = sep_re.search(page_md)
        m_end = None if m_sep else end_sec_re.search(page_md)
        if not m_sep and not m_end:
            out_pages.append(page_md.strip())
            continue

        if m_sep:
            body_part = page_md[:m_sep.start()].rstrip()
            fn_part = page_md[m_sep.end():].strip()
        else:
            body_part = page_md[:m_end.start()].rstrip()
            fn_part = page_md[m_end.end():].strip()

        notes = _parse_footnote_block(fn_part)
        if not notes:
            out_pages.append(page_md.strip())
            continue

        rendered_items: list[str] = []
        for fn_num, fn_html in notes:
            uid_counter += 1
            uid = uid_counter
            linked = False
            if fn_num:
                body_part, linked = _inject_callout_in_text(body_part, fn_num, uid)
                if linked:
                    matched_refs += 1

            back_link = (
                f' <a class="fn-back" href="#fnref-{uid}" title="Powrót do tekstu">&#8617;</a>'
                if linked
                else ""
            )
            if fn_num:
                entry_html = (
                    f'  <div class="fn-entry"><span class="fn-num">{html.escape(fn_num)}.</span> '
                    f'<aside class="footnote-body" id="fn-{uid}">{fn_html}</aside>{back_link}</div>'
                )
            else:
                entry_html = (
                    f'  <div class="fn-entry fn-unnumbered">'
                    f'<aside class="footnote-body" id="fn-{uid}">{fn_html}</aside>{back_link}</div>'
                )
            rendered_items.append(entry_html)

        if footnotes_mode == "end":
            out_pages.append(body_part)
            collected_endnotes.extend(rendered_items)
        else:
            fn_sec = '<section class="footnotes-sec">\n' + "\n".join(rendered_items) + "\n</section>"
            out_pages.append(body_part + '\n\n<hr class="footnote-sep"/>\n\n' + fn_sec)

    full_md = "\n\n".join(p for p in out_pages if p.strip())
    if footnotes_mode == "end" and collected_endnotes:
        end_sec = '<section class="footnotes-sec">\n' + "\n".join(collected_endnotes) + "\n</section>"
        full_md += "\n\n## Przypisy\n\n" + end_sec
    return full_md + "\n", matched_refs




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

    s = re.sub(r"[ \t]{2,}", " ", text)
    s = re.sub(r"[ \t]+\n", "\n", s)

    # Podwojny przecinek przed cytatem (,,tekst" / ,,tekst”) -> polski cudzyslow „tekst” (PRZED regulami przecinkow!)
    s = re.sub(r',,([^"”\n]{1,140}?)[”"]', r"„\1”", s)

    s = re.sub(r"[ \t]+([,;:\!\?\)\]\»”])", r"\1", s)
    s = re.sub(r"[ \t]+\.(?!\.\.)", ".", s)
    s = re.sub(r"([\(\[„«])[ \t]+", r"\1", s)
    s = re.sub(r"([,;\)])([A-ZĄĆĘŁŃÓŚŹŻa-ząćęłńóśźż„])", r"\1 \2", s)

    s = re.sub(r"(?<=[^\s|]) - (?=[^\s|])", " – ", s)
    s = re.sub(r"(?m)^- (?=\S)", "– ", s)

    def _fix_stray_hyphen(m: re.Match) -> str:
        w1, w2 = m.group(1), m.group(2)
        if w2.lower() in {
            "jest", "są", "był", "była", "było", "były", "nie", "się", "już",
            "też", "więc", "oraz", "lub", "albo", "ale", "lecz", "że", "iż",
            "gdy", "jak", "jako", "przez", "przed", "przy", "nad", "pod", "dla",
            "bez", "od", "do", "po", "za", "ze", "na", "we",
        }:
            return f"{w1} {w2}"
        if is_valid_word_fn is not None and w1[0].islower() and w2[0].islower():
            joined = w1 + w2
            if is_valid_word_fn(joined) and not (is_valid_word_fn(w1) and is_valid_word_fn(w2)):
                return joined
        return m.group(0)

    s = re.sub(r"\b([A-Za-z\u00C0-\u024F]{3,})-([a-ząćęłńóśźż]{2,})\b", _fix_stray_hyphen, s)

    if "&quot;" in s:
        s = s.replace("&quot;", '"')
    s = re.sub(r'"([^"\n]{1,140}?)"', r"„\1”", s)
    s = re.sub(r'\(([A-Za-z\u00C0-\u024F][^"„”\n\(\)]{1,80}?)[”"]\)', r'(„\1”)', s)
    s = re.sub(r'(?<=[A-Za-z\u00C0-\u024F0-9\.\!\?])"(?=[\s,;:\.\)\]]|$)', "”", s)

    # Normalizacja naglowkow zrodel pod tabelami i rysunkami (np. Zródio:, Zrodio:, Żródlo: -> Źródło:)
    s = re.sub(r"(?m)^([ 	]*)[ŹŻZ]r[óo]d[łli1][o0]\s*:", r"\1Źródło:", s)
    s = re.sub(r"(?m)^([ 	]*)[ŹŻZ]r[óo]d[łli1]a\s*:", r"\1Źródła:", s)

    s = _RE_COMMA_ZE.sub(lambda m: f"{m.group(1)}że{m.group(2)}", s)
    for bad, good in _OCR_DISAMBIG_EXACT.items():
        s = re.sub(rf"\b{re.escape(bad)}\b", good, s)
    s = _RE_TEPIEJ_CTX.sub(r"\1lepiej\2", s)

    if s != orig:
        changes = 1
    return s, changes


def heuristic_cleanup_markdown(md_text: str, is_valid_word_fn=None) -> tuple[str, int]:
    """
    Przepuszcza dokument Markdown/XHTML przez przetwarzanie heurystyczne (jak w Calibre),
    pomijajac wszystkie znaczniki HTML/SVG oraz wiersze separatorow tabel Markdown.
    """
    lines = md_text.splitlines(keepends=True)
    out_lines: list[str] = []
    changed_blocks = 0

    for line in lines:
        if re.match(r"^\s*\|[\s:\-|]+\|\s*$", line):
            out_lines.append(line)
            continue

        parts = re.split(r"(<[^>]+>)", line)
        new_parts = []
        line_changed = False
        for idx_p, part in enumerate(parts):
            if not part or part.startswith("<"):
                new_parts.append(part)
            elif idx_p == 0 and part.strip() == "" and len(parts) > 1 and parts[1].startswith("<"):
                new_parts.append(part)
            else:
                cleaned, ch = _heuristic_clean_text_chunk(part, is_valid_word_fn=is_valid_word_fn)
                if ch:
                    line_changed = True
                new_parts.append(cleaned)
        if line_changed:
            changed_blocks += 1
        out_lines.append("".join(new_parts))

    result = "".join(out_lines)
    result = re.sub(r"\n{3,}", "\n\n", result)
    return result, changed_blocks


def unwrap_cross_page_paragraphs(pages: list[str]) -> list[str]:
    """
    Laczy akapity sztucznie przerwane granica strony (odpowiednik Calibre 'Unwrap lines'):
    jesli poprzednia strona konczy sie zwyklym tekstem bez znaku konca zdania (.!?:),
    a nastepna strona zaczyna sie od malej litery (nie od naglowka, tabeli ani myslnika),
    skleja oba fragmenty w jeden ciagly akapit (laczac tez wyrazy przeniesione myslnikiem).
    """
    if len(pages) < 2:
        return pages

    merged: list[str] = [pages[0].strip()]
    for nxt_raw in pages[1:]:
        nxt = nxt_raw.strip()
        if not nxt:
            continue
        prev = merged[-1]
        if not prev:
            merged[-1] = nxt
            continue

        prev_blocks = [b for b in re.split(r"\n\s*\n", prev) if b.strip()]
        nxt_blocks = [b for b in re.split(r"\n\s*\n", nxt) if b.strip()]
        if not prev_blocks or not nxt_blocks:
            merged.append(nxt)
            continue

        last_b = prev_blocks[-1].strip()
        first_b = nxt_blocks[0].strip()

        prev_is_plain = (
            not last_b.startswith(("#", "|", "<", "**Tabela", "**Rys."))
            and not last_b.endswith((">", ".", "!", "?", ":", ";"))
            and "footnote-sep" not in prev
        )
        nxt_is_cont = (
            not first_b.startswith(("#", "|", "<", "–", "—", "-", "•", "**Tabela", "**Rys."))
            and bool(re.match(r"^[a-ząćęłńóśźż]", first_b))
        )

        if prev_is_plain and nxt_is_cont:
            if last_b.endswith("-") and len(last_b) >= 2 and last_b[-2].isalpha():
                joined_para = last_b[:-1] + first_b
            else:
                joined_para = last_b + " " + first_b
            prev_blocks[-1] = joined_para
            combined = prev_blocks + nxt_blocks[1:]
            merged[-1] = "\n\n".join(combined)
        else:
            merged.append(nxt)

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

def detect_tables_with_cells(img_bgr) -> list[dict]:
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

        left_max = int(col_h[:tip_w].max())
        right_max = int(col_h[w - tip_w:].max())
        has_left = (left_max >= max(7, mid_med + 3.5))
        has_right = (right_max >= max(7, mid_med + 3.5))
        if not (has_left or has_right):
            continue

        mid_ys = np.where(comp[:, tip_w:w - tip_w].any(axis=1))[0]
        if len(mid_ys) == 0:
            continue
        shaft_cy = float(mid_ys.mean())
        if not (0.20 * h <= shaft_cy <= 0.80 * h):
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

        top_max = int(row_w[:tip_h].max())
        bot_max = int(row_w[h - tip_h:].max())
        has_top = (top_max >= max(7, mid_med + 3.5))
        has_bot = (bot_max >= max(7, mid_med + 3.5))
        if not (has_top or has_bot):
            continue

        left_nb = bw[y:y + h, max(0, x - 10):x].sum()
        right_nb = bw[y:y + h, x + w:min(W, x + w + 10)].sum()
        if left_nb > 2 or right_nb > 2:
            continue

        mid_xs = np.where(comp[tip_h:h - tip_h, :].any(axis=0))[0]
        if len(mid_xs) == 0:
            continue
        shaft_cx = float(mid_xs.mean())
        if not (0.20 * w <= shaft_cx <= 0.80 * w):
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
    import numpy as np
    items: list[tuple[float, float, str]] = []
    for res in res_list:
        if res is None:
            continue
        data = res.json["res"] if hasattr(res, "json") and isinstance(res.json, dict) and "res" in res.json else res
        if isinstance(data, dict) and "rec_texts" in data:
            texts = data.get("rec_texts") or []
            polys = data.get("rec_polys") or data.get("dt_polys") or []
            for idx, txt in enumerate(texts):
                t = str(txt).strip()
                if not t:
                    continue
                if idx < len(polys) and len(polys[idx]) > 0:
                    pts = np.asarray(polys[idx], dtype=np.float32)
                    y_top = float(pts[:, 1].min())
                    x_left = float(pts[:, 0].min())
                else:
                    y_top = float(idx * 30)
                    x_left = 0.0
                items.append((y_top, x_left, t))
        elif isinstance(data, list):
            for entry in data:
                if not entry or len(entry) < 2:
                    continue
                box, rec = entry[0], entry[1]
                t = str(rec[0]).strip() if isinstance(rec, (list, tuple)) else str(rec).strip()
                if not t:
                    continue
                pts = np.asarray(box, dtype=np.float32)
                items.append((float(pts[:, 1].min()), float(pts[:, 0].min()), t))
    return items



def extract_lines_with_boxes(res_list) -> list[tuple[float, float, float, float, str]]:
    """Wyciaga (y0, x0, y1, x1, tekst) z wyniku PaddleOCR 3.x lub 2.x (do wizualnej weryfikacji cudzyslowow)."""
    import numpy as np
    items: list[tuple[float, float, float, float, str]] = []
    for res in res_list:
        if res is None:
            continue
        data = res.json["res"] if hasattr(res, "json") and isinstance(res.json, dict) and "res" in res.json else res
        if isinstance(data, dict) and "rec_texts" in data:
            texts = data.get("rec_texts") or []
            polys = data.get("rec_polys") or data.get("dt_polys") or []
            for idx, txt in enumerate(texts):
                t = str(txt).strip()
                if not t:
                    continue
                if idx < len(polys) and len(polys[idx]) > 0:
                    pts = np.asarray(polys[idx], dtype=np.float32)
                    y0, y1 = float(pts[:, 1].min()), float(pts[:, 1].max())
                    x0, x1 = float(pts[:, 0].min()), float(pts[:, 0].max())
                else:
                    y0, y1 = float(idx * 30), float(idx * 30 + 22)
                    x0, x1 = 0.0, 200.0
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
    for m in re.finditer(r'(?:^|(?<=[\s\(\[–—]))(?=[A-Za-z\u00C0-\u024F0-9])', text):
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
) -> list[tuple[float, float, str]]:
    """
    Dla kazdego wiersza z niedomknietym cudzyslowem zamykajacym (" lub ” bez poprzedzajacego „)
    sprawdza wizualnie wyprostowany wycinek tego wiersza (a dla cytatow przeniesionych miedzy
    wierszami takze poprzedni wiersz w tym samym akapicie) i wstawia znak „ dokladnie
    przed wlasciwym wyrazem ze skanu.
    """
    import cv2

    if not box_items:
        return []

    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    H, W = gray.shape

    sorted_items = sorted(box_items, key=lambda it: (round(it[0] / 14.0), it[1]))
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

    return [(sorted_items[i][0], sorted_items[i][1], texts[i]) for i in range(len(sorted_items))]


def format_cell_lines(items: list[tuple[float, float, str]]) -> list[str]:
    """Laczy rozpoznane fragmenty wewnatrz jednej komorki tabeli w czytelne wiersze."""
    if not items:
        return []
    items_sorted = sorted(items, key=lambda it: (round(it[0] / 15.0), it[1]))
    raw_lines: list[str] = []
    cur_y = items_sorted[0][0]
    cur_parts = [items_sorted[0][2]]
    for y, _x, t in items_sorted[1:]:
        if abs(y - cur_y) <= 15.0:
            cur_parts.append(t)
        else:
            raw_lines.append(" ".join(cur_parts))
            cur_y = y
            cur_parts = [t]
    raw_lines.append(" ".join(cur_parts))

    # Polacz wyrazy dzielone myslnikiem miedzy wierszami w tej samej komorce
    merged: list[str] = []
    for ln in raw_lines:
        if merged and merged[-1].endswith("-") and len(merged[-1]) >= 2 and merged[-1][-2].isalpha() and ln and ln[0].islower():
            merged[-1] = merged[-1][:-1] + ln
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
        return format_cell_lines(extract_lines_from_result(res))

    for cell in table_info["cells"]:
        x0, y0, x1, y1 = cell["bbox"]
        cx0 = max(0, int(round(x0 * ratio)) + margin_in)
        cy0 = max(0, int(round(y0 * ratio)) + margin_in)
        cx1 = min(W, int(round(x1 * ratio)) - margin_in)
        cy1 = min(H, int(round(y1 * ratio)) - margin_in)
        if cx1 - cx0 < 8 or cy1 - cy0 < 8:
            cell_texts[(cell["r"], cell["c"])] = []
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


def assemble_page_markdown(
    items: list[tuple[float, float, str]],
    img_h: int,
    table_blocks: list[tuple[float, str]] | None = None,
) -> str:
    """
    Sklada akapity tekstu i wykryte tabele w prawidlowej kolejnosci z gory na dol.
    """
    table_blocks = sorted(table_blocks or [], key=lambda tb: tb[0])

    # Odfiltruj zywa pagine (gorny pasek naglowka < 13% wysokosci strony i numery stron)
    body_items = []
    for (y, x, t) in items:
        if re.fullmatch(r"\d{1,3}", t) and (y < 0.13 * img_h or y > 0.90 * img_h):
            continue
        if (
            y < 0.13 * img_h
            and t == t.upper()
            and len(t) >= 6
            and not re.match(r"^(CZĘŚĆ|ROZDZIAŁ|SPIS\s+TREŚCI|PRZEDMOWA)\b", t)
        ):
            # Zywa pagina na gorze strony (np. "3. KONTEKST HISTORYCZNY...")
            continue
        if y > 0.95 * img_h:
            continue
        body_items.append((y, x, t))

    if not body_items and not table_blocks:
        body_items = items

    # Zgrupuj elementy w wiersze tekstu (y, x, line_txt)
    lines: list[tuple[float, float, str]] = []
    if body_items:
        body_items.sort(key=lambda it: (round(it[0] / 16.0), it[1]))
        cur_y, cur_x, cur_parts = body_items[0][0], body_items[0][1], [body_items[0][2]]
        for y, x, t in body_items[1:]:
            if abs(y - cur_y) <= 16.0:
                cur_parts.append(t)
            else:
                lines.append((cur_y, cur_x, " ".join(cur_parts)))
                cur_y, cur_x, cur_parts = y, x, [t]
        lines.append((cur_y, cur_x, " ".join(cur_parts)))

    min_x = min((x for _, x, _ in lines), default=0.0)

    # Polacz strumien linii tekstu i blokow tabel wedlug pozycji pionowej y
    events: list[tuple[float, str, object]] = []
    for y, x, txt in lines:
        events.append((y, "line", (x, txt)))
    for ty, t_md in table_blocks:
        events.append((ty, "table", t_md))
    events.sort(key=lambda ev: ev[0])

    blocks: list[str] = []
    cur_para = ""
    in_footnotes = False

    def format_footnote_para(text: str) -> str:
        t = text.strip()
        m = re.match(r"^(\d{1,2})\s+(.+)$", t)
        if m:
            num, rest = m.group(1), m.group(2)
            return f'<p class="footnote"><sup>{html.escape(num)}</sup> {html.escape(rest, quote=False)}</p>'
        return f'<p class="footnote">{html.escape(t, quote=False)}</p>'

    def flush_para():
        nonlocal cur_para
        if cur_para:
            if in_footnotes:
                blocks.append(format_footnote_para(cur_para))
            else:
                blocks.append(cur_para.strip())
            cur_para = ""

    for _y, kind, payload in events:
        if kind == "table":
            flush_para()
            block_str = str(payload)
            blocks.append(block_str)
            if "footnote-sep" in block_str:
                in_footnotes = True
            continue

        x, line_txt = payload
        # Samodzielna strzalka pionowa (↓ / ↑ / ↕) zawsze jako osobny wiersz
        if line_txt in ("↓", "↑", "↕"):
            flush_para()
            blocks.append(line_txt)
            continue

        # W sekcji przypisow dolnych (pod kreska) kazdy kolejny przypis zaczyna nowy mniejszy akapit
        if in_footnotes:
            is_new_fn = (
                (x - min_x > 22.0)
                or bool(re.match(r"^\d{1,2}\s+[A-ZĄĆĘŁŃÓŚŹŻ„\"]", line_txt))
            )
            if not cur_para:
                cur_para = line_txt
            elif is_new_fn:
                flush_para()
                cur_para = line_txt
            else:
                if cur_para.endswith("-") and len(cur_para) >= 2 and cur_para[-2].isalpha() and line_txt[0].islower():
                    cur_para = cur_para[:-1] + line_txt
                else:
                    cur_para += " " + line_txt
            continue

        # Podpis tabeli, rysunku lub zrodlo (rowniez z dwukropkiem, np. Zródio:, Źródło:) zawsze jako osobny akapit
        if re.match(r"^(?:Tabela|Tabl\.|Rys\.|[ŹŻZ]r[óo]d[łli1][oa])(?:\s|:)", line_txt, re.IGNORECASE):
            flush_para()
            blocks.append(f"**{line_txt}**" if re.match(r"^(Tabela|Rys\.)\s", line_txt) else line_txt)
            continue

        is_heading = (
            len(line_txt) >= 6
            and line_txt == line_txt.upper()
            and any(c.isalpha() for c in line_txt)
            and not line_txt.endswith(".")
        )
        if is_heading:
            flush_para()
            prefix = "## " if re.match(r"^(CZĘŚĆ|ROZDZIAŁ)\b", line_txt) else "### "
            blocks.append(f"{prefix}{line_txt}")
            continue

        is_new_para = (
            (x - min_x > 26.0)
            or bool(re.match(r"^([•\-\–\—]|\d{1,2}[\.\)]|[a-z]\))\s+", line_txt))
        )

        if not cur_para:
            cur_para = line_txt
        elif is_new_para:
            flush_para()
            cur_para = line_txt
        else:
            if cur_para.endswith("-") and len(cur_para) >= 2 and cur_para[-2].isalpha() and line_txt[0].islower():
                cur_para = cur_para[:-1] + line_txt
            else:
                cur_para += " " + line_txt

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


def apply_case_pattern(orig: str, repl_lower: str) -> str:
    if orig.isupper() and len(orig) > 1:
        return repl_lower.upper()
    if orig and orig[0].isupper():
        return repl_lower[0].upper() + repl_lower[1:]
    return repl_lower


def download_sjp_odm(dict_dir: Path) -> bool:
    """Pobiera pelny slownik odmian SJP.pl (odm.txt — ok. 3.5 mln form) ze strony sjp.pl/sl/odmiany/."""
    import io
    import urllib.parse
    import urllib.request

    dict_dir.mkdir(parents=True, exist_ok=True)
    odm_path = dict_dir / "odm.txt"
    if odm_path.exists() and odm_path.stat().st_size > 1_000_000:
        print(f"[SŁOWNIK SJP] Już pobrany: {odm_path.name} ({odm_path.stat().st_size / (1024*1024):.1f} MB)")
        return True

    page_url = "https://sjp.pl/sl/odmiany/"
    print("[SŁOWNIK SJP] Sprawdzanie najnowszej paczki odmian na https://sjp.pl/sl/odmiany/ ...")
    try:
        req = urllib.request.Request(page_url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            page_html = resp.read().decode("utf-8", errors="ignore")
        m = re.search(r'href=["\']([^"\']*sjp-odm-[^"\']*\.zip)["\']', page_html, flags=re.IGNORECASE)
        if not m:
            print("  [UWAGA] Nie znaleziono linku sjp-odm-*.zip na stronie sjp.pl.")
            return False
        zip_url = urllib.parse.urljoin(page_url, m.group(1))
        print(f"[SŁOWNIK SJP] Pobieranie {zip_url} (~6-8 MB)...")
        req2 = urllib.request.Request(zip_url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req2, timeout=60) as resp2:
            zbytes = resp2.read()
        with zipfile.ZipFile(io.BytesIO(zbytes)) as zf:
            odm_member = next((n for n in zf.namelist() if n.lower().endswith("odm.txt")), None)
            if not odm_member:
                print("  [UWAGA] W archiwum SJP nie znaleziono pliku odm.txt.")
                return False
            raw_odm = zf.read(odm_member)
        tmp = odm_path.with_suffix(".txt.tmp")
        tmp.write_bytes(raw_odm)
        tmp.replace(odm_path)
        print(f"[SŁOWNIK SJP] Rozpakowano odm.txt ({odm_path.stat().st_size / (1024*1024):.1f} MB) do slownik_pl/")
        return True
    except Exception as exc:
        print(f"  [UWAGA] Nie udało się pobrać słownika SJP odm.txt: {exc}")
        return False


def ensure_polish_dict_files(dict_dir: Path) -> bool:
    """Pobiera jednorazowo oficjalny slownik polski LibreOffice (pl_PL.dic + pl_PL.aff, ~1.8 MB)."""
    import urllib.request

    dict_dir.mkdir(parents=True, exist_ok=True)
    dic_path = dict_dir / "pl_PL.dic"
    aff_path = dict_dir / "pl_PL.aff"
    if dic_path.exists() and dic_path.stat().st_size > 100_000 and aff_path.exists() and aff_path.stat().st_size > 20_000:
        return True

    print("[SŁOWNIK pl_PL] Pobieranie słownika odmian LibreOffice / Hunspell (~1.8 MB)...")
    for fname, urls in _PL_DICT_URLS.items():
        dst = dict_dir / fname
        min_sz = 100_000 if fname.endswith(".dic") else 20_000
        if dst.exists() and dst.stat().st_size > min_sz:
            continue
        ok = False
        for url in urls:
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=25) as resp:
                    data = resp.read()
                if len(data) > min_sz:
                    tmp = dst.with_suffix(dst.suffix + ".tmp")
                    tmp.write_bytes(data)
                    tmp.replace(dst)
                    ok = True
                    break
            except Exception as exc:
                print(f"  [UWAGA] Nie udało się pobrać {fname} z {url}: {exc}")
        if not ok:
            return False
    print("[SŁOWNIK pl_PL] Pobrano pomyślnie do folderu slownik_pl/")
    return True


def download_all_polish_dicts(base_dir: Path) -> None:
    dict_dir = base_dir / "slownik_pl"
    dict_dir.mkdir(parents=True, exist_ok=True)
    print("============================================================")
    print("  POBIERANIE POLSKICH SŁOWNIKÓW Z ODMIANAMI (slownik_pl/)")
    print("============================================================")
    ok_sjp = download_sjp_odm(dict_dir)
    ok_hun = ensure_polish_dict_files(dict_dir)
    custom = dict_dir / "wlasny_slownik.txt"
    print("\nPodsumowanie zawartości folderu slownik_pl/:")
    print(f"  1) SJP.pl pełny słownik odmian (odm.txt):     {'OK' if ok_sjp else 'BRAK'}")
    print(f"  2) LibreOffice Hunspell (pl_PL.dic + .aff):   {'OK' if ok_hun else 'BRAK'}")
    print(f"  3) Słownik dziedzinowy (wlasny_slownik.txt):  {'OK' if custom.exists() else 'BRAK'}")
    print("============================================================")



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

    def __init__(self, lookup_fn, source_name: str = "pl_PL"):
        self._raw_lookup = lookup_fn
        self.source_name = source_name
        self._lookup_cache: dict[str, bool] = {}
        self._word_cache: dict[str, str] = {}
        self.corpus_counts: dict[str, int] = {}
        self.fixes_count = 0

    def observe_text(self, text: str) -> None:
        """Zlicza poprawne polskie wyrazy z tekstu ksiazki, aby czestsze slowa wygrywaly przy kolizjach."""
        word_re = re.compile(r"(?<![A-Za-z0-9_/])([A-Za-zÀ-ɏ]{3,})(?![A-Za-z0-9_])")
        for part in re.split(r"(<[^>]+>)", text):
            if not part or part.startswith("<"):
                continue
            for w in word_re.findall(part):
                low = w.lower()
                if self.is_valid_any_case(w):
                    self.corpus_counts[low] = self.corpus_counts.get(low, 0) + 1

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
        visited: dict[str, float] = {base_low: 0.0}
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
            if cost > visited.get(cur, 999.0) + 1e-9:
                continue
            pops += 1

            if edits > 0:
                if self.is_valid(cur) or (is_capitalized and self.is_valid(cur.capitalize())):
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
                            if nc < visited.get(nxt, 999.0):
                                visited[nxt] = nc
                                heapq.heappush(pq, (nc, edits + 1, tb_cnt, nxt))
                if allow_tier_b and (tb_cnt < (1 if is_capitalized else 2)) and ch in _RULES_TIER_B_1:
                    for rep, w in _RULES_TIER_B_1[ch]:
                        nc = cost + w
                        if nc <= max_cost:
                            nxt = cur[:idx] + rep + cur[idx + 1:]
                            if nc < visited.get(nxt, 999.0):
                                visited[nxt] = nc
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
                                    if nc < visited.get(nxt, 999.0):
                                        visited[nxt] = nc
                                        heapq.heappush(pq, (nc, edits + 1, tb_cnt + 1, nxt))
                    ch = cur[idx]
                    if ch in _RULES_TIER_B_2:
                        for rep, w in _RULES_TIER_B_2[ch]:
                            nc = cost + w
                            if nc <= max_cost:
                                nxt = cur[:idx] + rep + cur[idx + 1:]
                                if nc < visited.get(nxt, 999.0):
                                    visited[nxt] = nc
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

    def correct_markdown(self, md_text: str) -> tuple[str, int]:
        self.observe_text(md_text)
        before = self.fixes_count
        parts = re.split(r"(<[^>]+>)", md_text)
        word_re = re.compile(r"(?<![A-Za-z0-9_/])([A-Za-z\u00C0-\u024F]+)(?![A-Za-z0-9_])")
        out_parts = []
        for part in parts:
            if not part or part.startswith("<"):
                out_parts.append(part)
            else:
                out_parts.append(word_re.sub(lambda m: self.correct_word(m.group(1)), part))
        return "".join(out_parts), (self.fixes_count - before)


def load_polish_corrector(base_dir: Path) -> PolishOCRCorrector | None:
    """
    Laduje i laczy WSZYSTKIE dostepne polskie slowniki odmian z folderu slownik_pl/:
      1) slownik_pl/wlasny_slownik.txt (dolaczony w paczce — terminologia ksiazki i nazwiska)
      2) slownik_pl/odm.txt            (pelny SJP.pl — ok. 3.5 mln form odmienionych, O(1))
      3) slownik_pl/pl_PL.dic + .aff   (LibreOffice Hunspell pl_PL przez spylls — automatycznie pobierany)
    """
    dict_dir = base_dir / "slownik_pl"
    dict_dir.mkdir(parents=True, exist_ok=True)
    sources: list[str] = []
    word_set: set[str] = set()

    # 1) Slownik dziedzinowy/wlasny (zawsze w paczce ZIP)
    custom_path = dict_dir / "wlasny_slownik.txt"
    if custom_path.exists():
        for line in custom_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            w = line.strip()
            if w and not w.startswith("#"):
                word_set.add(w)
                word_set.add(w.lower())
        sources.append(f"wlasny_slownik.txt ({len(word_set) // 2} haseł)")

    # 2) Pelny slownik odmian SJP.pl (odm.txt) — jesli brak, sprobuje pobrac automatycznie
    odm_path = dict_dir / "odm.txt"
    if not (odm_path.exists() and odm_path.stat().st_size > 1_000_000):
        download_sjp_odm(dict_dir)

    if odm_path.exists() and odm_path.stat().st_size > 1_000_000:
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

    src_label = " + ".join(sources)
    print(f"[SŁOWNIK PL] Aktywne słowniki: {src_label}")
    return PolishOCRCorrector(combined_lookup, source_name=src_label)


# ==============================================================================
# 4. URUCHOMIENIE SILNIKOW OCR (VL GPU / TURBO GPU / CPU)
# ==============================================================================

def check_paddle_gpu() -> str:
    import paddle
    if paddle.device.is_compiled_with_cuda() and paddle.device.cuda.device_count() > 0:
        props = paddle.device.cuda.get_device_properties(0)
        name = getattr(props, "name", "NVIDIA GPU")
        total_gb = getattr(props, "total_memory", 0) / (1024 ** 3)
        print(f"[GPU AKTYWNE] {name} ({total_gb:.1f} GB VRAM) | CUDA OK")
        return "gpu:0"
    print("[UWAGA] PaddlePaddle nie wykrył GPU CUDA — przechodzę na CPU.")
    return "cpu"


def free_gpu_cache() -> None:
    try:
        import paddle
        if paddle.device.is_compiled_with_cuda():
            paddle.device.cuda.empty_cache()
    except Exception:
        pass


def load_vl_pipeline(device: str):
    from paddleocr import PaddleOCRVL
    for ver in (None, "v1.8", "v1.5"):
        for extra in (
            dict(device=device, use_doc_orientation_classify=False, use_doc_unwarping=False),
            dict(device=device),
            dict(),
        ):
            try:
                kw = dict(extra)
                if ver is not None:
                    kw["pipeline_version"] = ver
                print(f"Ładowanie PaddleOCR-VL ({ver or 'domyślna'}) na {device}...")
                return PaddleOCRVL(**kw)
            except (ValueError, TypeError):
                continue
    return PaddleOCRVL()


def load_ppocr_pipeline(device: str, threads: int):
    from paddleocr import PaddleOCR
    if device == "cpu":
        candidates = [
            dict(
                lang="pl",
                device="cpu",
                cpu_threads=threads,
                enable_mkldnn=False,
                use_doc_orientation_classify=False,
                use_doc_unwarping=False,
                use_textline_orientation=False,
            ),
            dict(
                lang="pl",
                device="cpu",
                enable_mkldnn=False,
                use_doc_orientation_classify=False,
                use_doc_unwarping=False,
                use_textline_orientation=False,
            ),
            dict(lang="pl", device="cpu", enable_mkldnn=False),
            dict(lang="pl", enable_mkldnn=False),
            dict(lang="pl"),
        ]
    else:
        candidates = [
            dict(
                lang="pl",
                device=device,
                use_doc_orientation_classify=False,
                use_doc_unwarping=False,
                use_textline_orientation=False,
            ),
            dict(lang="pl", device=device),
            dict(lang="pl"),
        ]
    for kw in candidates:
        try:
            return PaddleOCR(**kw)
        except TypeError:
            continue
    return PaddleOCR(lang="pl")


def run_ocr_job(
    input_pdf: Path,
    output_md: Path,
    mode: str,
    threads: int = 8,
    start_page: int = 1,
    end_page: int | None = None,
    title: str = "Sprawne zarządzanie organizacją",
    author: str = "Witold Kieżun",
    use_dict: bool = True,
    footnotes_mode: str = "bottom",
    use_heuristics: bool = True,
) -> None:
    os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")

    if mode == "cpu":
        os.environ["FLAGS_use_mkldnn"] = "0"
        os.environ["FLAGS_enable_mkldnn"] = "0"
        os.environ["FLAGS_use_onednn"] = "0"

    import cv2
    import numpy as np
    import pypdfium2 as pdfium

    work_dir = output_md.parent / f"{output_md.stem}_robocze"
    pages_dir = work_dir / f"strony_{mode}"
    tmp_img_dir = work_dir / "tmp_png"
    pages_dir.mkdir(parents=True, exist_ok=True)
    tmp_img_dir.mkdir(parents=True, exist_ok=True)

    doc = pdfium.PdfDocument(str(input_pdf))
    total_pages = len(doc)
    p_start = max(1, start_page)
    p_end = min(total_pages, end_page) if end_page else total_pages

    mode_label = {
        "vl": "PaddleOCR-VL (MAX JAKOŚĆ na GPU)",
        "turbo": "PP-OCR (TURBO GPU + rekonstrukcja tabel)",
        "cpu": f"PP-OCR (CPU, {threads} wątków, oneDNN=OFF + rekonstrukcja tabel)",
    }[mode]

    print("============================================================")
    print(f"Tryb:   {mode_label}")
    print(f"Plik:   {input_pdf.name} ({total_pages} stron)")
    print(f"Zakres: strony {p_start}-{p_end}")
    print("============================================================")

    device = "cpu" if mode == "cpu" else check_paddle_gpu()
    corrector = load_polish_corrector(Path(__file__).resolve().parent) if use_dict else None
    page_md_files: list[Path] = []
    t_begin = time.time()
    done_this_run = 0

    if mode == "vl":
        pipeline = load_vl_pipeline(device)
        render_scale = 2.5
        for pno in range(p_start, p_end + 1):
            page_md = pages_dir / f"str_{pno:04d}.md"
            page_md_files.append(page_md)
            if page_md.exists() and page_md.stat().st_size > 0:
                if pno % 25 == 0 or pno == p_start or pno == p_end:
                    print(f"[POMINIĘTO] Strona {pno}/{p_end} już gotowa")
                continue

            t0 = time.time()
            img_path = tmp_img_dir / f"str_{pno:04d}.png"
            pil_img = doc[pno - 1].render(scale=render_scale).to_pil().convert("RGB")
            pil_img.save(img_path, format="PNG")
            del pil_img

            raw_out = tmp_img_dir / f"out_{pno:04d}"
            raw_out.mkdir(parents=True, exist_ok=True)

            pages_res = list(pipeline.predict(str(img_path)))
            for res in pages_res:
                res.save_to_markdown(save_path=str(raw_out))

            md_parts = [
                p.read_text(encoding="utf-8", errors="replace").strip()
                for p in sorted(raw_out.rglob("*.md"))
                if p.stat().st_size > 0
            ]
            page_text = "\n\n".join([x for x in md_parts if x])
            n_fixed = 0
            if corrector is not None and page_text:
                page_text, n_fixed = corrector.correct_markdown(page_text)
            page_md.write_text(page_text + "\n", encoding="utf-8")

            try:
                img_path.unlink(missing_ok=True)
            except Exception:
                pass
            del pages_res
            free_gpu_cache()
            if pno % 10 == 0:
                gc.collect()

            done_this_run += 1
            dt = time.time() - t0
            avg = (time.time() - t_begin) / done_this_run
            fix_txt = f" | popr. {n_fixed} sł." if n_fixed else ""
            print(f"[OK VL] Strona {pno}/{p_end} | {len(page_text):4d} znaków{fix_txt} | {dt:.1f}s | pozostało ok. {format_eta(avg * (p_end - pno))}")
    else:
        ocr = load_ppocr_pipeline(device, threads)
        render_scale = 3.2 if device != "cpu" else 3.0
        hi_scale = 4.2  # ~300 DPI dla drobnego druku w przypisach (8pt) i tabelach!
        tag = "TURBO" if device != "cpu" else "CPU"

        def safe_predict(img):
            nonlocal ocr
            try:
                return list(ocr.predict(img)) if hasattr(ocr, "predict") else ocr.ocr(img)
            except NotImplementedError:
                print("[INFO] Wykryto błąd PIR/oneDNN — przełączam silnik CPU w tryb kompatybilności...")
                os.environ["FLAGS_enable_pir_api"] = "0"
                os.environ["FLAGS_use_mkldnn"] = "0"
                ocr = load_ppocr_pipeline("cpu", threads)
                return list(ocr.predict(img)) if hasattr(ocr, "predict") else ocr.ocr(img)

        for pno in range(p_start, p_end + 1):
            page_md = pages_dir / f"str_{pno:04d}.md"
            page_md_files.append(page_md)
            if page_md.exists() and page_md.stat().st_size > 0:
                if pno % 25 == 0 or pno == p_start or pno == p_end:
                    print(f"[POMINIĘTO] Strona {pno}/{p_end} już gotowa")
                continue

            t0 = time.time()
            pil_img = doc[pno - 1].render(scale=render_scale).to_pil().convert("RGB")
            img_bgr = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)
            img_h = img_bgr.shape[0]

            # 1. Wykryj tabele i rozpoznaj je komorka po komorce
            detected_tables = detect_tables_with_cells(img_bgr)
            table_bboxes = [tbl["bbox"] for tbl in detected_tables]
            # 2. Wykryj samodzielne strzalki poziome/pionowe oraz kreske oddzielajaca przypisy dolne
            detected_arrows = detect_standalone_arrows(img_bgr, exclude_bboxes=table_bboxes)
            fn_rules = detect_footnote_rules(img_bgr, exclude_bboxes=table_bboxes)

            # Jesli na stronie sa tabele lub przypisy (drobny druk 8-9pt), wyrenderuj 300 DPI dla ostrzejszego OCR!
            hi_img_bgr = None
            hi_ratio = 1.0
            if detected_tables or fn_rules:
                pil_hi = doc[pno - 1].render(scale=hi_scale).to_pil().convert("RGB")
                hi_img_bgr = cv2.cvtColor(np.array(pil_hi), cv2.COLOR_RGB2BGR)
                hi_ratio = hi_img_bgr.shape[0] / float(img_h)
                del pil_hi

            table_blocks: list[tuple[float, str]] = []
            masked_img = img_bgr.copy() if (detected_tables or detected_arrows or fn_rules) else img_bgr
            fn_hi_items: list[tuple[float, float, str]] = []

            for fy, (fx, fy_i, fw, fh) in fn_rules:
                table_blocks.append((fy, '<hr class="footnote-sep"/>'))
                # Zamaskuj cala strefe przypisu ponizej kreski na obrazie bazowym i odczytaj ja w 300 DPI!
                fn_y_start_base = min(img_h, fy_i + fh + 2)
                masked_img[max(0, fy_i - 2):img_h, :] = 255
                if hi_img_bgr is not None and fn_y_start_base < img_h - 10:
                    hi_y0 = max(0, int(round(fn_y_start_base * hi_ratio)))
                    fn_crop = hi_img_bgr[hi_y0:, :]
                    if fn_crop.shape[0] >= 16:
                        fn_clean = preprocess_for_ocr(fn_crop)
                        fn_pad = 16
                        fn_padded = cv2.copyMakeBorder(fn_clean, fn_pad, fn_pad, fn_pad, fn_pad, cv2.BORDER_CONSTANT, value=(255, 255, 255))
                        fn_res = safe_predict(fn_padded)
                        fn_boxes = extract_lines_with_boxes(fn_res)
                        for cy, cx, ctxt in restore_visual_opening_quotes(fn_padded, fn_boxes):
                            y_mapped = (hi_y0 + max(0.0, cy - fn_pad)) / hi_ratio
                            x_mapped = max(0.0, cx - fn_pad) / hi_ratio
                            fn_hi_items.append((y_mapped, x_mapped, ctxt))

            for tbl in detected_tables:
                tx0, ty0, tx1, ty1 = tbl["bbox"]
                tbl_md = ocr_table_to_markdown(img_bgr, tbl, safe_predict, hi_img_bgr=hi_img_bgr, hi_ratio=hi_ratio)
                table_blocks.append((float(ty0), tbl_md))
                masked_img[max(0, ty0 - 2):min(img_h, ty1 + 2), max(0, tx0 - 2):min(img_bgr.shape[1], tx1 + 2)] = 255

            for _ay, _ax, _asym, (ax, ay, aw, ah) in detected_arrows:
                masked_img[max(0, ay - 2):min(img_h, ay + ah + 2), max(0, ax - 2):min(img_bgr.shape[1], ax + aw + 2)] = 255

            if hi_img_bgr is not None:
                del hi_img_bgr

            # 3. Rozpoznaj tekst akapitowy po delikatnym wyostrzeniu i odszumieniu + wizualne odtwarzanie cudzyslowow „
            body_ocr_img = preprocess_for_ocr(masked_img)
            res = safe_predict(body_ocr_img)
            body_boxes = extract_lines_with_boxes(res)
            items = restore_visual_opening_quotes(body_ocr_img, body_boxes)
            items.extend(fn_hi_items)
            for ay, ax, asym, _abbox in detected_arrows:
                items.append((ay, ax, asym))

            md_page_text = assemble_page_markdown(items, img_h, table_blocks=table_blocks)
            if md_page_text and "footnote-sep" in md_page_text:
                md_page_text, _ = process_document_footnotes([md_page_text], footnotes_mode="bottom")
                md_page_text = md_page_text.strip()
            n_fixed = 0
            if corrector is not None and md_page_text:
                md_page_text, n_fixed = corrector.correct_markdown(md_page_text)
            page_md.write_text(md_page_text + "\n", encoding="utf-8")

            done_this_run += 1
            dt = time.time() - t0
            avg = (time.time() - t_begin) / done_this_run
            extra_info = ""
            if detected_tables:
                extra_info += f" | {len(detected_tables)} tab."
            if detected_arrows:
                extra_info += f" | {len(detected_arrows)} strz."
            if n_fixed:
                extra_info += f" | popr. {n_fixed} sł."
            print(f"[OK {tag}] Strona {pno}/{p_end} | {len(items):2d} elem.{extra_info} | {dt:.2f}s | pozostało ok. {format_eta(avg * (p_end - pno))}")

            if pno % 20 == 0:
                if device != "cpu":
                    free_gpu_cache()
                gc.collect()

    doc.close()

    all_pages = [
        p.read_text(encoding="utf-8", errors="replace").strip()
        for p in page_md_files
        if p.exists() and p.stat().st_size > 0
    ]
    if use_heuristics and len(all_pages) > 1:
        all_pages = unwrap_cross_page_paragraphs(all_pages)
    full_md, n_fn_linked = process_document_footnotes(all_pages, footnotes_mode=footnotes_mode)
    if use_heuristics:
        lookup_fn = corrector.is_valid_any_case if corrector is not None else None
        full_md, n_heur = heuristic_cleanup_markdown(full_md, is_valid_word_fn=lookup_fn)
        if n_heur:
            print(f"[HEURYSTYKA] Wyczyszczono {n_heur} bloków tekstu (spacje, interpunkcja, cudzysłowy, dywizy)")
    if n_fn_linked:
        mode_desc = "na końcu pliku (klikalne łącza)" if footnotes_mode == "end" else "na dole strony (klikalne łącza)"
        print(f"[PRZYPISY] Połączono {n_fn_linked} odnośników w indeksie górnym -> tryb: {mode_desc}")
    output_md.write_text(full_md, encoding="utf-8")

    out_html = output_md.with_suffix(".html")
    out_epub = output_md.with_suffix(".epub")
    save_printable_html(full_md, out_html, title=title)
    save_epub(full_md, out_epub, title=title, author=author)

    print("\n============================================================")
    print("GOTOWE! Wygenerowane pliki:")
    print(f"  1) Tekst (Markdown): {output_md.name}")
    print(f"  2) Do druku / PDF:   {out_html.name}  (otwórz w Edge/Chrome -> Ctrl+P -> Zapisz jako PDF)")
    print(f"  3) E-book (Kindle):  {out_epub.name}")
    print("============================================================")


def _strip_existing_fn_links(md_text: str) -> str:
    """Usuwa wczesniejsze linki fn-ref/fn-back przed ponownym przeliczeniem trybu przypisow."""
    return _strip_fn_links_idempotent(md_text)


def run_fix_existing_file(
    input_md: Path,
    footnotes_mode: str = "bottom",
    use_heuristics: bool = True,
    title: str = "Sprawne zarządzanie organizacją",
    author: str = "Witold Kieżun",
) -> None:
    base_dir = Path(__file__).resolve().parent
    corrector = load_polish_corrector(base_dir)
    if corrector is None:
        print("[BŁĄD] Nie udało się załadować polskiego słownika odmian.")
        return
    raw_text = _strip_existing_fn_links(input_md.read_text(encoding="utf-8", errors="replace"))
    t0 = time.time()
    fn_text, n_fn = process_document_footnotes([raw_text], footnotes_mode=footnotes_mode)
    n_heur = 0
    if use_heuristics:
        fn_text, n_heur = heuristic_cleanup_markdown(fn_text, is_valid_word_fn=corrector.is_valid_any_case)
    fixed_text, n_fixed = corrector.correct_markdown(fn_text)
    if use_heuristics:
        fixed_text, n_heur2 = heuristic_cleanup_markdown(fixed_text, is_valid_word_fn=corrector.is_valid_any_case)
        n_heur += n_heur2
    suffix = "_popr_koniec" if footnotes_mode == "end" else "_popr"
    out_md = input_md.with_name(f"{input_md.stem}{suffix}.md")
    out_html = out_md.with_suffix(".html")
    out_epub = out_md.with_suffix(".epub")
    out_md.write_text(fixed_text, encoding="utf-8")
    save_printable_html(fixed_text, out_html, title=title)
    save_epub(fixed_text, out_epub, title=title, author=author)
    print(f"\n[GOTOWE] Poprawiono {n_fixed} słów, {n_fn} przypisów, heurystyka: {n_heur} bloków ({time.time() - t0:.2f}s)")
    print(f"  Słowniki: {corrector.source_name}")
    print(f"  Przypisy: {'klikalne na końcu pliku' if footnotes_mode == 'end' else 'na dole strony'}")
    print(f"  1) Tekst (Markdown): {out_md.name}")
    print(f"  2) Do druku / PDF:   {out_html.name}")
    print(f"  3) E-book (Kindle):  {out_epub.name}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Uniwersalny OCR PDF z polskim słownikiem odmian i przypisami")
    parser.add_argument("--probe-bat", type=Path, default=None, help="Wykryj sprzęt i zapisz zmienne do pliku .bat")
    parser.add_argument("--download-dicts", action="store_true", help="Pobierz wszystkie polskie słowniki odmian do slownik_pl/")
    parser.add_argument("--run", type=Path, default=None, help="Ścieżka do pliku PDF do przetworzenia")
    parser.add_argument("--fix-file", type=Path, default=None, help="Popraw istniejący plik .md słownikiem i odśwież .html/.epub")
    parser.add_argument("--mode", choices=["vl", "turbo", "cpu"], default="cpu")
    parser.add_argument("--footnotes", choices=["bottom", "end"], default="bottom", help="bottom = na dole strony, end = klikalne na końcu pliku")
    parser.add_argument("--threads", type=int, default=8)
    parser.add_argument("--start", type=int, default=1)
    parser.add_argument("--end", type=int, default=None)
    parser.add_argument("--no-dict", action="store_true", help="Wyłącz automatyczną korektę słownikową")
    parser.add_argument("--no-heuristics", action="store_true", help="Wyłącz przetwarzanie heurystyczne (jak w Calibre)")
    parser.add_argument("-o", "--output", type=Path, default=None)
    args = parser.parse_args()

    if args.probe_bat is not None:
        run_probe_and_write_bat(args.probe_bat)
        return

    if args.download_dicts:
        download_all_polish_dicts(Path(__file__).resolve().parent)
        return

    if args.fix_file is not None:
        run_fix_existing_file(
            args.fix_file,
            footnotes_mode=args.footnotes,
            use_heuristics=(not args.no_heuristics),
        )
        return

    if args.run is not None:
        suffix_map = {"vl": "OCR_VL", "turbo": "OCR_Turbo", "cpu": "OCR_CPU"}
        out_md = args.output or args.run.with_name(f"{args.run.stem}_{suffix_map[args.mode]}.md")
        run_ocr_job(
            args.run, out_md, args.mode, args.threads, args.start, args.end,
            use_dict=(not args.no_dict),
            footnotes_mode=args.footnotes,
            use_heuristics=(not args.no_heuristics),
        )
        return

    parser.print_help()


if __name__ == "__main__":
    main()
