"""Wspólny start z BAT. Aktywacja instalacji wyłącznie po teście modelu."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import uuid
import venv

from ocr_storage import atomic, digest

BASE = Path(__file__).resolve().parent
ENVS = BASE / ".ocr-env"
ENGINE = BASE / "ocr_silnik.py"


def run(argv):
    subprocess.run([str(x) for x in argv], cwd=BASE, check=True)


def read_marker(path):
    """Opis zainstalowanego środowiska. Brak, uszkodzenie lub obca ścieżka oznaczają brak środowiska."""
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
        folder = ENVS / record["folder"]
        if folder.resolve().parent == ENVS.resolve() and isinstance(record["dependencies"], str):
            return record
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def active(kind):
    record = read_marker(ENVS / (kind + ".json"))
    if record:
        py = ENVS / record["folder"] / "Scripts" / "python.exe"
        if py.exists() and record["dependencies"] == digest(BASE / f"requirements_{kind}.txt"):
            return py
    return None


def discard(folder):
    """Zmień nazwę przed usunięciem. Windows odmówi, jeśli program z tego folderu jeszcze działa."""
    if not folder.is_dir():
        return
    try:
        doomed = folder.rename(folder.with_name("usun-" + folder.name.removeprefix("usun-")))
    except OSError:
        return
    shutil.rmtree(doomed, ignore_errors=True)


def clean(kind, superseded):
    """Usuń zastąpione środowisko oraz pozostałości instalacji przerwanych ponad dobę temu."""
    if superseded:
        discard(ENVS / superseded)
    kept = {r["folder"] for r in map(read_marker, ENVS.glob("*.json")) if r}
    for folder in ENVS.iterdir():
        if (re.fullmatch(r"(?:usun-)?" + kind + r"-(?:[0-9a-f]{12}|[0-9a-f]{32})", folder.name)
                and folder.name not in kept and time.time() - folder.stat().st_mtime > 86400):
            discard(folder)


def smoke(py, mode, index=None):
    argv = [py, "-X", "utf8", BASE / "tests" / "smoke_ocr.py", mode]
    if index is not None:
        argv.append(index)
    run(argv)


def install(kind, mode=None, index=None):
    folder = ENVS / (kind + "-" + uuid.uuid4().hex[:12])
    print(f"Przygotowuję osobne środowisko {folder}")
    try:
        py, record = build(folder, kind, mode, index)
    except BaseException:
        discard(folder)
        raise
    marker = ENVS / (kind + ".json")
    backup = marker.with_suffix(".previous.json")
    superseded = None
    if read_marker(marker):
        superseded = (read_marker(backup) or {}).get("folder")
        atomic(backup, marker.read_bytes())
    atomic(marker, json.dumps(record).encode())
    clean(kind, superseded)
    return py


def build(folder, kind, mode, index):
    requirements = BASE / f"requirements_{kind}.txt"
    venv.create(folder, with_pip=True)
    py = folder / "Scripts" / "python.exe"
    pip = [py, "-m", "pip", "install", "--no-input"]
    run(pip + ["-r", requirements])
    run([py, "-m", "pip", "check"])
    run([py, "-c", "import markdown, spylls, PIL"])
    tested = []
    if kind == "cpu":
        smoke(py, "cpu")
    elif kind == "gpu":
        tested = (read_marker(ENVS / (kind + ".json")) or {}).get("tested", [])
        if mode and [mode, index] not in tested:
            tested.append([mode, index])
        if not tested:
            tested = [["turbo", None]]
        for selected, number in tested:
            smoke(py, selected, number)
    return py, dict(folder=folder.name, dependencies=digest(requirements), tested=tested)


def get_python(kind, mode=None, index=None):
    py = active(kind)
    if py:
        try:
            run([py, "-c", "import markdown, spylls, PIL" +
                 (", cv2, paddle, paddleocr, pypdfium2" if kind != "tools" else "")])
        except subprocess.CalledProcessError:
            print("Aktywna instalacja nie przeszła testu importu.")
        else:
            if kind == "gpu":
                marker = ENVS / "gpu.json"
                record = json.loads(marker.read_text(encoding="utf-8"))
                if [mode, index] not in record.setdefault("tested", []):
                    smoke(py, mode, index)
                    record["tested"].append([mode, index])
                    atomic(marker, json.dumps(record).encode())
            return py
    return install(kind, mode, index)


def choice(message, allowed, default):
    answer = input(message + f" [{default}] ").strip().lower() or default
    if answer not in allowed:
        raise ValueError("Nieprawidłowy wybór.")
    return answer


def select_file(path, ext):
    if path:
        result = Path(path).resolve()
    else:
        files = sorted(p for p in BASE.glob("*" + ext) if p.name.lower() != "readme.md")
        for i, item in enumerate(files, 1):
            print(i, item.name)
        if not files:
            raise FileNotFoundError(f"Brak plików {ext}. Przeciągnij plik na skrypt.")
        if len(files) == 1:
            result = files[0]
        else:
            index = int(input("Wybierz numer pliku: "))
            if not 1 <= index <= len(files):
                raise ValueError("Nieprawidłowy numer.")
            result = files[index - 1]
    if not result.is_file() or result.suffix.lower() != ext:
        raise ValueError(f"Wymagany istniejący plik {ext}.")
    return result


def main():
    if not (3, 11) <= sys.version_info[:2] <= (3, 12):
        raise RuntimeError("Uruchom Python 3.11–3.12 (zalecany 3.12 x64).")
    if not ENGINE.is_file():
        raise FileNotFoundError("Brak ocr_silnik.py")
    import ocr_silnik as engine
    p = argparse.ArgumentParser()
    p.add_argument("task", choices=["auto", "cpu", "gpu", "update", "fix", "dict"])
    p.add_argument("path", nargs="?")
    args = p.parse_args()
    if args.task == "update":
        kinds = [k for k in ("cpu", "gpu", "tools") if (ENVS / (k + ".json")).is_file()]
        if not kinds:
            raise RuntimeError("Brak środowiska OCR. Najpierw uruchom START_OCR_AUTO.bat.")
        for kind in kinds:
            install(kind)
        return
    if args.task == "dict":
        run([get_python("tools"), "-X", "utf8", ENGINE, "--download-dicts"])
        return
    if args.task == "fix":
        source = select_file(args.path, ".md")
        print("Wybrano", source)
        note = choice("Przypisy: 1 przy tekście, 2 na końcu", {"1", "2"}, "1")
        kind, mode, index = "tools", None, None
        cmd = ["--footnotes", "bottom" if note == "1" else "end", "--fix-file", source]
    else:
        import ocr_menu
        try:
            kind, mode, index, cmd = ocr_menu.prepare(args.task, args.path, BASE, engine)
        except ocr_menu.Cancelled:
            print("  Anulowano. Nie uruchomiono zadania.")
            return
        except EOFError:
            print("  Przerwano wybór. Nie uruchomiono zadania.", file=sys.stderr)
            sys.exit(130)
    py = get_python(kind, mode, index)
    print(f"Środowisko {py}")
    if kind != "tools":
        cmd.extend(["--model-revision", py.parent.parent.name])
    run([py, "-X", "utf8", ENGINE, *cmd])
    if os.getenv("OCR_START_MENU") and not os.getenv("OCR_NO_PAUSE") and sys.stdin.isatty():
        input("\n  Gotowe. Naciśnij Enter, aby zamknąć okno. ")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as e:
        print(f"Operacja nie powiodła się. Kod {e.returncode}.", file=sys.stderr)
        sys.exit(e.returncode or 1)
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as exc:
        print(f"Błąd: {exc}", file=sys.stderr)
        sys.exit(1)
