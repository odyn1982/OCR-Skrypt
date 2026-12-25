"""Izolacja książek, integralność punktów wznowienia i publikacja wyników."""
import hashlib
import json
import os
import shutil
import tempfile
import uuid
from contextlib import contextmanager
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path


# Format surowych stron. Zwiększ po każdej zmianie odczytu lub składu strony, inaczej wznowienie użyje
# stron zapisanych starszym kodem. Korekta słownikiem i łączenie stron nie wymagają zmiany.
SCHEMA = 23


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

    def read(self, number):
        try:
            data = json.loads(self.page(number).read_bytes())
            checksum = data.pop("checksum")
            if checksum != key(data) or data["job"] != key(self.identity) or data["page"] != number:
                return None
            if data["state"] not in ("ok", "blank") or not isinstance(data["raw"], str):
                return None
            if (data["state"] == "ok") != bool(data["raw"].strip()):
                return None
            for name, sha in data.get("assets", {}).items():
                item = (self.root / name).resolve()
                if not item.is_relative_to(self.root.resolve()) or digest(item) != sha:
                    return None
            return data["raw"]
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return None

    def write(self, number, raw, device, state, assets=None):
        data = dict(page=number, raw=raw, state=state, device=device,
                    job=key(self.identity), assets=assets or {})
        data["checksum"] = key(data)
        atomic(self.page(number), json.dumps(data, ensure_ascii=False).encode())


@contextmanager
def publication(target):
    """Przygotuj trzy pliki obok celu. Zostaw kopie wcześniejszej wersji."""
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".ocr-", dir=target.parent) as tmp:
        stage = Path(tmp) / target.name
        yield stage
        finals = [target, target.with_suffix(".html"), target.with_suffix(".epub")]
        for dst in finals:
            if not (stage.parent / dst.name).is_file():
                raise OSError(f"Niekompletny zestaw wyników. Brak {dst.name}")
        lock = target.with_name("." + target.name + ".lock")
        with lock.open("xb"):
            pass
        history = target.parent / (target.stem + "_robocze") / "historia" / uuid.uuid4().hex[:12]
        replaced = []
        try:
            for dst in finals:
                if dst.exists():
                    history.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(dst, history / dst.name)
            if history.exists():
                print(f"[KOPIA] Poprzednie wydanie zachowano w {history}")
            for dst in finals:
                os.replace(stage.parent / dst.name, dst)
                replaced.append(dst)
        except BaseException:
            for dst in reversed(replaced):
                backup = history / dst.name
                if backup.exists():
                    os.replace(backup, dst)
                else:
                    dst.unlink(missing_ok=True)
            raise
        finally:
            lock.unlink(missing_ok=True)
