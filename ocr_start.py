"""Wspólny start z BAT. Aktywacja instalacji wyłącznie po teście modelu."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import uuid
import venv

from ocr_storage import atomic, digest

BASE = Path(__file__).resolve().parent
ENVS = BASE / ".ocr-env"
ENGINE = BASE / "ocr_silnik.py"


def run(argv):
    subprocess.run([str(x) for x in argv], cwd=BASE, check=True)


def active(kind):
    marker = ENVS / (kind + ".json")
    if marker.is_file():
        record = json.loads(marker.read_text(encoding="utf-8"))
        folder = (ENVS / record["folder"]).resolve()
        if not folder.is_relative_to(ENVS.resolve()):
            raise ValueError("Nieprawidłowa ścieżka środowiska")
        py = folder / "Scripts" / "python.exe"
        if py.exists() and record["dependencies"] == digest(BASE / f"requirements_{kind}.txt"):
            return py
    return None


def smoke(py, mode, index=None):
    argv = [py, "-X", "utf8", BASE / "tests" / "smoke_ocr.py", mode]
    if index is not None:
        argv.append(index)
    run(argv)


def install(kind, mode=None, index=None):
    folder = ENVS / (kind + "-" + uuid.uuid4().hex)
    requirements = BASE / f"requirements_{kind}.txt"
    print(f"Przygotowuję osobne środowisko {folder}")
    venv.create(folder, with_pip=True)
    py = folder / "Scripts" / "python.exe"
    pip = [py, "-m", "pip", "install", "--no-input"]
    if kind == "gpu":
        run(pip + ["paddlepaddle-gpu==3.3.1", "--index-url",
                   "https://www.paddlepaddle.org.cn/packages/stable/cu126/"])
    run(pip + ["-r", requirements])
    run([py, "-m", "pip", "check"])
    run([py, "-c", "import markdown, spylls, PIL"])
    marker = ENVS / (kind + ".json")
    tested = []
    if kind == "cpu":
        smoke(py, "cpu")
    elif kind == "gpu":
        if marker.is_file():
            tested = json.loads(marker.read_text(encoding="utf-8")).get("tested", [])
        if mode and [mode, index] not in tested:
            tested.append([mode, index])
        if not tested:
            tested = [["turbo", None]]
        for selected, number in tested:
            smoke(py, selected, number)
    record = dict(folder=folder.name, dependencies=digest(requirements), tested=tested)
    if marker.exists():
        atomic(marker.with_suffix(".previous.json"), marker.read_bytes())
    atomic(marker, json.dumps(record).encode())
    return py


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
        files = sorted(BASE.glob("*" + ext))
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
    source = select_file(args.path, ".md" if args.task == "fix" else ".pdf")
    print("Wybrano", source)
    note = choice("Przypisy: 1 przy tekście, 2 na końcu", {"1", "2"}, "1")
    cmd = ["--footnotes", "bottom" if note == "1" else "end"]
    mode, index = None, None
    if args.task == "fix":
        kind = "tools"
        cmd.extend(["--fix-file", source])
    else:
        gpus = engine.detect_nvidia_gpus()
        info = engine.classify_hardware(*engine.get_cpu_info(), engine.get_ram_gb(), gpus)
        default = "vl" if args.task == "gpu" or (args.task == "auto" and info["profile"] == "GPU_VL") else "cpu"
        print(info["reason"])
        mode = choice("Tryb: cpu / turbo / vl", {"cpu", "turbo", "vl"}, default)
        kind = "cpu" if mode == "cpu" else "gpu"
        cmd.extend(["--run", source, "--mode", mode, "--threads", info["threads"]])
        if kind == "gpu":
            for i, item in enumerate(gpus):
                print(i, item["name"])
            default_index = (info["best_gpu"] or {}).get("index", 0)
            index = int(input(f"Numer GPU [{default_index}] ") or default_index)
            cmd.extend(["--gpu-index", index])
        if choice("1 test strony, 2 cała książka", {"1", "2"}, "1") == "1":
            page = int(input("Numer strony [1] ") or "1")
            dest = source.with_name(f"{source.stem}_test_{mode}_{page}.md")
            cmd.extend(["--start", page, "--end", page, "-o", dest])
    py = get_python(kind, mode, index)
    print(f"Środowisko {py}")
    if kind != "tools":
        cmd.extend(["--model-revision", py.parent.parent.name])
    run([py, "-X", "utf8", ENGINE, *cmd])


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
