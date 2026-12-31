"""Izolacja książek, integralność punktów wznowienia i publikacja wyników."""
import hashlib
import json
import math
import os
import re
import shutil
import tempfile
import uuid
from contextlib import contextmanager
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path


# Format surowych stron. Zwiększ po każdej zmianie odczytu lub składu strony, inaczej wznowienie użyje
# stron zapisanych starszym kodem. Korekta słownikiem i łączenie stron nie wymagają zmiany.
SCHEMA = 24


def digest(path):
    sha = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            sha.update(chunk)
    return sha.hexdigest()


def key(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def atomic(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        name = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            f.close()
            name.unlink(missing_ok=True)
            raise
    try:
        os.replace(name, path)
    finally:
        name.unlink(missing_ok=True)


def check_paths(source, target):
    source, target = Path(source), Path(target)
    if not source.is_file():
        raise FileNotFoundError(source)
    if target.suffix.lower() != ".md":
        raise ValueError("Wyjście musi być osobnym plikiem .md.")
    for item in (target, target.with_suffix(".html"), target.with_suffix(".epub")):
        if item.resolve() == source.resolve() or (item.exists() and item.samefile(source)):
            raise ValueError("Konflikt pliku wejściowego i wyjściowego.")
        if item.is_symlink() or (item.exists() and not item.is_file()):
            raise ValueError(f"Niedozwolony cel zapisu {item}")
    return target


def versions():
    result = {}
    for package in ("paddleocr", "paddlex", "paddlepaddle", "paddlepaddle-gpu",
                    "pypdfium2", "numpy", "opencv-python-headless", "opencv-contrib-python"):
        try:
            result[package] = version(package)
        except PackageNotFoundError:
            pass
    return result


class Checkpoints:
    """Surowe strony bez korekty zależnej od słownika i korpusu."""
    def __init__(self, source, target, settings):
        # Skrócona suma w nazwie folderu mieści ścieżki w limicie Windows. Pełną zawiera każda strona.
        self.identity = dict(schema=SCHEMA, source=digest(source), settings=settings, libs=versions())
        self.root = target.parent / (target.stem + "_robocze") / f"v{SCHEMA}" / key(self.identity)[:16]
        self.root.mkdir(parents=True, exist_ok=True)
        atomic(self.root / "manifest.json", json.dumps(self.identity, indent=2).encode())

    def page(self, number):
        return self.root / f"str_{number:04d}.json"

    def record(self, number):
        from ocr_text import REVIEW
        try:
            data = json.loads(self.page(number).read_bytes())
            checksum = data.pop("checksum")
            if checksum != key(data) or data["job"] != key(self.identity) or data["page"] != number:
                return None
            if data["state"] not in ("ok", "blank") or not isinstance(data["raw"], str):
                return None
            if (data["state"] == "ok") != bool(data["raw"].strip()):
                return None
            if REVIEW.search(data["raw"]) or not isinstance(data["context"], str):
                return None
            if not isinstance(data["print"], list) or not all(
                    isinstance(v, (int, float)) and math.isfinite(v) for v in data["print"]):
                return None
            for name, sha in data.get("assets", {}).items():
                item = (self.root / name).resolve()
                if not item.is_relative_to(self.root.resolve()) or digest(item) != sha:
                    return None
            return data
        except (OSError, ValueError, OverflowError, KeyError, TypeError, AttributeError):
            return None

    def read(self, number):
        data = self.record(number)
        return data["raw"] if data else None

    def write(self, number, raw, device, state, assets=None, context="", measures=()):
        data = dict(page=number, raw=raw, state=state, device=device,
                    job=key(self.identity), assets=assets or {}, context=context, print=list(measures))
        data["checksum"] = key(data)
        atomic(self.page(number), json.dumps(data, ensure_ascii=False).encode())


def _history(target):
    return target.parent / (target.stem + "_robocze") / "historia"


def preflight(target):
    """Sprawdź też ścieżki drugiego zapisu, zanim rozpocznie się kosztowny OCR."""
    if os.name == "nt":
        candidates = [_history(target) / ("0" * 12) / "wynik.html",
                      target.parent / ".ocr-12345678" / target.with_suffix(".epub").name]
        if any(len(str(p.absolute()).encode("utf-16-le")) // 2 >= 260 for p in candidates):
            raise ValueError("Za długa ścieżka robocza. Wybierz krótszą nazwę lub katalog wyjściowy.")


@contextmanager
def _exclusive(target):
    lock = target.with_name("." + target.name + ".lock")
    # Windows usuwa własną blokadę także po awaryjnym zakończeniu procesu.
    temporary = getattr(os, "O_TEMPORARY", 0)
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY | temporary, 0o600)
    try:
        yield
    finally:
        os.close(fd)
        if not temporary:
            lock.unlink(missing_ok=True)


def _current(path):
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise OSError(f"Niedozwolony cel zapisu {path}")
    return digest(path) if path.exists() else None


def _backup(folder, dst):
    return folder / ("wynik" + dst.suffix)


def _recover(journal, finals, interrupted=False):
    """Tylko trzy znane cele. Nie nadpisuj ręcznie zmienionych plików."""
    if not journal.exists():
        return
    record = json.loads(journal.read_bytes())
    plan = record["files"]
    if (not re.fullmatch(r"[a-f0-9]{12}", record["folder"])
            or set(plan) != {p.name for p in finals}):
        raise OSError(f"Niespójny dziennik zapisu {journal}")
    folder = journal.parent / record["folder"]
    if folder.resolve().parent != journal.parent.resolve():
        raise OSError(f"Nieprawidłowa ścieżka kopii {folder}")
    now = {p.name: _current(p) for p in finals}
    if not interrupted and all(now[p.name] == plan[p.name]["new"] for p in finals):
        journal.unlink()
        return
    failed = []
    for dst in reversed(finals):
        entry = plan[dst.name]
        old = entry["old"]
        try:
            if now[dst.name] == old:
                continue
            if now[dst.name] != entry["new"]:
                raise OSError("Plik zmieniony poza programem")
            if old is None:
                dst.unlink()
            else:
                backup = _backup(folder, dst)
                if _current(backup) != old:
                    raise OSError("Błędna kopia")
                with tempfile.NamedTemporaryFile(dir=dst.parent, delete=False) as tmp:
                    temp = Path(tmp.name)
                try:
                    shutil.copy2(backup, temp)
                    if digest(temp) != old:
                        raise OSError("Błąd kopiowania")
                    os.replace(temp, dst)
                finally:
                    temp.unlink(missing_ok=True)
            if _current(dst) != old:
                raise OSError("Nie udało się przywrócić pliku")
        except OSError as exc:
            failed.append(f"{dst.name} ({exc})")
    if failed:
        raise OSError(f"Niepełne odzyskanie. Kopie w {folder}. " + ", ".join(failed))
    journal.unlink()
    print(f"[ODZYSKANO] Przywrócono poprzedni stan. Kopie w {folder}")


@contextmanager
def publication(target):
    """Przygotuj trzy pliki obok celu. Zatwierdzaj pod jedną blokadą z dziennikiem."""
    target = Path(target)
    preflight(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    finals = [target, target.with_suffix(".html"), target.with_suffix(".epub")]
    history = _history(target)
    journal = history / "pending.json"
    with tempfile.TemporaryDirectory(prefix=".ocr-", dir=target.parent) as tmp:
        stage = Path(tmp) / target.name
        yield stage
        for dst in finals:
            if not (stage.parent / dst.name).is_file():
                raise OSError(f"Niekompletny zestaw wyników. Brak {dst.name}")
        with _exclusive(target):
            if history.resolve() != target.parent.resolve() / history.parent.name / history.name:
                raise OSError(f"Niedozwolona ścieżka historii {history}")
            _recover(journal, finals)
            folder = history / uuid.uuid4().hex[:12]
            folder.mkdir(parents=True)
            plan = {}
            for dst in finals:
                old = _current(dst)
                if old is not None:
                    copy = _backup(folder, dst)
                    shutil.copy2(dst, copy)
                    if digest(copy) != old:
                        raise OSError(f"Błędna kopia {dst.name}")
                plan[dst.name] = dict(old=old, new=digest(stage.parent / dst.name))
            record = json.dumps(dict(folder=folder.name, files=plan)).encode()
            if any(entry["old"] for entry in plan.values()):
                atomic(folder / "mapa.json", record)
                print(f"[KOPIA] Poprzednie wydanie zachowano w {folder}")
            else:
                folder.rmdir()
            atomic(journal, record)
            try:
                for dst in finals:
                    if _current(dst) != plan[dst.name]["old"]:
                        raise OSError(f"Zmieniono plik podczas publikacji {dst.name}")
                    os.replace(stage.parent / dst.name, dst)
                if any(digest(dst) != plan[dst.name]["new"] for dst in finals):
                    raise OSError("Niepełna publikacja")
                journal.unlink()
            except BaseException:
                _recover(journal, finals, interrupted=True)
                raise
