"""Interaktywne menu START. Do wyboru ustawień wystarcza standardowy Python."""
import os
import shutil
import sys
import textwrap
from dataclasses import dataclass, field
from pathlib import Path


class Back(Exception):
    """Powrót o jeden ekran bez zapisu niezatwierdzonej wartości."""


class Cancelled(Exception):
    """Użytkownik zamknął menu przed uruchomieniem zadania."""


PROFILES = {"auto": "AUTO", "cpu": "RYZEN 1700", "gpu": "RTX 3060 Ti"}
ACTIONS = [
    ("test", "Test jednej strony", "Sprawdź jakość na wybranej stronie"),
    ("book", "Cała książka", "Przetwórz wszystkie strony PDF"),
    ("range", "Zakres stron", "Wybierz pierwszą i ostatnią stronę"),
    ("fix", "Korekta tekstu MD", "Popraw Markdown bez ponownego OCR"),
]
MODES = [
    ("cpu", "CPU", "Procesor. Działa bez karty NVIDIA"),
    ("turbo", "Turbo", "PP-OCR na karcie NVIDIA"),
    ("vl", "VL", "PaddleOCR-VL na GPU do złożonych układów"),
]
NOTES = [
    ("bottom", "Przy tekście", "Po fragmencie, którego dotyczą"),
    ("end", "Na końcu", "W jednej sekcji na końcu książki"),
]
CORRECTIONS = [
    ("both", "Słownik i reguły", "Pisownia, dywizy i skład tekstu"),
    ("dict", "Tylko słownik", "Bez dodatkowych reguł składu"),
    ("rules", "Tylko reguły", "Bez słownika języka polskiego"),
    ("off", "Bez korekty", "Wyłącz słownik i reguły językowe"),
]


def label(options, key):
    return next(name for value, name, _ in options if value == key)


def terminal_mode():
    """Nie wysyłaj sekwencji sterujących do pliku ani starszego hosta konsoli."""
    if not sys.stdout.isatty() or not sys.stdin.isatty() or os.getenv("TERM") == "dumb":
        return False
    if os.name != "nt":
        return True
    import ctypes
    from ctypes import wintypes
    api = ctypes.WinDLL("kernel32", use_last_error=True)
    api.GetStdHandle.restype = wintypes.HANDLE
    handle = wintypes.HANDLE(api.GetStdHandle(-11))
    mode = wintypes.DWORD()
    if not api.GetConsoleMode(handle, ctypes.byref(mode)):
        return False
    if mode.value & 4:
        return True
    if not api.SetConsoleMode(handle, mode.value | 4):
        return False
    import atexit
    atexit.register(api.SetConsoleMode, handle, mode.value)
    return True


def short(value, width):
    """Zachowaj początek oraz rozpoznawalny koniec długiej nazwy pliku."""
    value = str(value)
    if len(value) <= width:
        return value
    end = max(1, (width - 1) // 2)
    return value[:width - end - 1] + "…" + value[-end:]


class Console:
    def __init__(self, profile, version):
        self.profile = profile
        self.version = version
        self.vt = terminal_mode()
        self.color = self.vt and "NO_COLOR" not in os.environ
        self.width = 74

    def ink(self, text, style="1;36"):
        return f"\033[{style}m{text}\033[0m" if self.color else str(text)

    def title(self, heading, step=""):
        self.width = max(32, min(78, shutil.get_terminal_size((80, 25)).columns - 5))
        print("\033[2J\033[H" if self.vt else "", end="")
        name = f"OCR-Skrypt  v{self.version}"
        profile = PROFILES[self.profile]
        if self.width >= 50:
            profile = "PROFIL  " + profile
        desc = "PDF  →  MD · HTML · EPUB" if self.width < 52 else "Rozpoznawanie tekstu   /   MD · HTML · EPUB"
        space = self.width - 8
        print()
        print("  " + self.ink("╭─ ─╮") + "   " + self.ink(name, "1")
              + " " * max(1, space - len(name) - len(profile)) + self.ink(profile))
        print("  " + self.ink("├───┤") + "   " + short(desc, space))
        print("  " + self.ink("╰─ ─╯"))
        self.rule()
        title = short(heading, self.width - len(step) - 1)
        print("  " + self.ink(title, "1") + " " * (self.width - len(title) - len(step)) + self.ink(step))
        print()

    def rule(self):
        print("  " + self.ink("─" * self.width, "36"))

    def hint(self, text, style=""):
        for line in textwrap.wrap(str(text), width=self.width, replace_whitespace=False):
            print("  " + (self.ink(line, style) if style else line))

    def row(self, key, title, detail="", selected=False):
        marker = self.ink("›", "1;32") if selected else " "
        code = self.ink(f"[{key}]", "1;32" if selected else "1;36")
        field = 22
        prefix = f"  {marker} {code}  "
        if self.width < 61 or len(title) > field or not detail:
            print(prefix + self.ink(short(title, self.width - 7), "1"))
            if detail:
                print(" " * 9 + short(detail, self.width - 7))
        else:
            print(prefix + self.ink(title.ljust(field), "1") + short(detail, self.width - 7 - field))

    def footer(self, default, back=True):
        self.rule()
        keys = (("[W] Wróć    " if back else "") + "[Q] Wyjdź")
        key = self.ink(" Enter ", "30;106") if self.color else "[Enter]"
        action = key + "  " + self.ink(default, "1")
        gap = self.width - 9 - len(default) - len(keys)
        print("  " + action + (" " * gap if gap > 1 else "\n  ") + keys)

    def ask(self, prompt, default="", back=True):
        answer = input("  " + prompt + self.ink("  ›  ")).strip()
        if not sys.stdin.isatty():
            print()
        if answer.lower() == "q":
            raise Cancelled
        if back and answer.lower() == "w":
            raise Back
        return answer or default

    def pick(self, heading, options, current, *, step="", hint="", back=True):
        self.title(heading, step)
        for i, (key, name, detail) in enumerate(options, 1):
            self.row(i, name, detail, key == current)
        if hint:
            print()
            self.hint(hint)
        self.footer(label(options, current), back)
        while True:
            answer = self.ask("Twój wybór", str(current), back).lower()
            for i, (key, _, _) in enumerate(options, 1):
                if answer in (str(i), str(key)):
                    return key
            self.hint(f"Wybierz numer od 1 do {len(options)} lub naciśnij Enter.", "33")

    def number(self, name, default, low=1):
        while True:
            value = self.ask(f"{name} [{default}]", str(default))
            if value.isascii() and value.isdecimal() and len(value) <= 9 and int(value) >= low:
                return int(value)
            self.hint(f"Podaj liczbę całkowitą od {low}.", "33")


def browse(ext, root):
    """Okno systemowe jest opcjonalne. Wklejanie ścieżki działa również bez Tk."""
    import tkinter as tk
    from tkinter.filedialog import askopenfilename
    try:
        window = tk.Tk()
        try:
            window.withdraw()
            return askopenfilename(parent=window, initialdir=str(root),
                                   title="Wybierz plik " + ext[1:].upper(),
                                   filetypes=[(ext[1:].upper(), "*" + ext)])
        finally:
            window.destroy()
    except tk.TclError as exc:
        raise RuntimeError("Okno wyboru jest niedostępne.") from exc


def choose_file(ui, root, ext, current=None, *, change=False):
    if current and current.suffix.lower() == ext and not change:
        if not current.is_file():
            raise FileNotFoundError(f"Nie znaleziono pliku {current}")
        return current
    files = sorted((p for p in root.iterdir() if p.suffix.lower() == ext and p.is_file()
                    and p.name.lower() != "readme.md"),
                   key=lambda item: item.name.casefold())
    if current and current.is_file() and current.suffix.lower() == ext:
        if current in files:
            files.remove(current)
        files.insert(0, current)
    if len(files) == 1 and not change:
        return files[0]
    offset, count = 0, 7
    notice = ""
    while True:
        ui.title("Wybierz plik " + ext[1:].upper())
        if files:
            for i, item in enumerate(files[offset:offset+count], offset):
                ui.row(i+1, item.name, selected=i == offset)
            if len(files) > count:
                ui.hint(f"{offset+1}–{min(offset+count, len(files))} z {len(files)}   "
                        "[N] Dalej   [P] Poprzednie")
        else:
            ui.hint("W folderze programu nie ma plików " + ext[1:].upper() + ".")
        print()
        ui.hint("[O] Otwórz okno wyboru pliku lub wklej pełną ścieżkę.")
        if notice:
            ui.hint(notice, "33")
        ui.footer(f"Wybierz plik {offset+1}" if files else "Otwórz okno wyboru")
        answer = ui.ask("Numer lub ścieżka", str(offset+1) if files else "o")
        if answer.lower() in ("n", "p") and len(files) > count:
            last = (len(files) - 1) // count * count
            if answer.lower() == "n":
                offset = 0 if offset == last else offset + count
            else:
                offset = last if not offset else offset - count
            notice = ""
            continue
        if answer.isdecimal() and len(answer) <= 9:
            if 1 <= int(answer) <= len(files):
                return files[int(answer)-1]
            notice = "Podaj numer z listy albo ścieżkę pliku."
            continue
        if answer.lower() == "o":
            try:
                answer = browse(ext, root)
            except (ImportError, RuntimeError, OSError):
                notice = "Nie można otworzyć okna. Wklej ścieżkę do pliku."
                continue
            if not answer:
                continue
        try:
            candidate = Path(answer.strip('"')).expanduser().resolve()
            if candidate.suffix.lower() == ext and candidate.is_file():
                return candidate
        except (OSError, ValueError, RuntimeError):
            pass
        notice = f"Nie znaleziono pliku {ext}. Sprawdź ścieżkę."


@dataclass
class Job:
    action: str
    source: Path
    mode: str = "cpu"
    gpu: int = 0
    threads: int = 1
    first: int = 1
    last: int = 1
    notes: str = "bottom"
    correction: str = "both"
    remove: list = field(default_factory=list)

    def command(self):
        cmd = ["--footnotes", self.notes]
        # Zapis ze znakiem równości dopuszcza tekst zaczynający się od myślnika.
        cmd.extend(f"--remove-text={text}" for text in self.remove)
        if self.correction in ("off", "rules"):
            cmd.append("--no-dict")
        if self.correction in ("off", "dict"):
            cmd.append("--no-heuristics")
        if self.action == "fix":
            return "tools", None, None, cmd + ["--fix-file", self.source]
        cmd += ["--run", self.source, "--mode", self.mode, "--threads", self.threads]
        index = None if self.mode == "cpu" else self.gpu
        if index is not None:
            cmd += ["--gpu-index", index]
        if self.action in ("test", "range"):
            # Nazwę wyniku nadaje silnik. Wspólny folder roboczy pozwala użyć tych stron w całej książce.
            cmd += ["--start", self.first, "--end", self.first if self.action == "test" else self.last]
        return ("cpu" if index is None else "gpu"), self.mode, index, cmd


def pages(ui, job):
    if job.action == "test":
        ui.title("Którą stronę sprawdzić?")
        ui.hint("Podaj numer strony w pliku PDF, licząc od 1.")
        ui.footer(f"Strona {job.first}")
        job.first = ui.number("Numer strony", job.first)
    else:
        ui.title("Wybierz zakres stron")
        ui.hint("Numery stron w PDF liczymy od 1. Obie granice należą do zakresu.")
        ui.footer("Wartość w nawiasie")
        first = ui.number("Pierwsza strona", job.first)
        last = ui.number("Ostatnia strona", max(first, job.last), first)
        job.first, job.last = first, last


def repeated_text(ui, current):
    ui.title("Usuń powtarzany tekst")
    ui.hint("Wpisz lub wklej tekst, który powtarza się na stronach, np. adres internetowy albo tytuł "
            "u góry strony. Kilka tekstów rozdziel znakiem |. Drobne pomyłki OCR nie przeszkadzają.")
    print()
    ui.hint("Adres internetowy znika z każdego miejsca. Inny tekst znika, gdy stoi osobno "
            "albo zaczyna lub kończy wiele stron. W zdaniach pozostaje.")
    if current:
        print()
        ui.hint("[0] Nie usuwaj niczego")
    ui.footer(" | ".join(current) or "Nie usuwaj niczego")
    while True:
        answer = ui.ask("Tekst do usunięcia")
        if not answer:
            return current
        if answer == "0":
            return []
        texts = [text.strip() for text in answer.split("|") if text.strip()]
        if texts and all(any(c.isalnum() for c in text) for text in texts):
            return texts
        ui.hint("Tekst musi zawierać litery lub cyfry.", "33")


def gpu_name(devices, index):
    for card in devices:
        if card["index"] == index:
            return f"{card['name']} · {card['vram_gb']:.1f} GB"
    return "Nie wykryto karty NVIDIA"


def choose_gpu(ui, devices, index):
    ui.title("Karta graficzna NVIDIA")
    for card in devices:
        n = card["index"]
        ui.row(n, card["name"], f"{card['vram_gb']:.1f} GB VRAM", n == index)
    if not devices:
        ui.hint("Nie wykryto karty. Użyj CPU lub podaj indeks widoczny dla CUDA.")
    ui.footer(f"GPU {index}")
    while True:
        new = ui.number("Numer GPU", index, 0)
        if not devices or any(g["index"] == new for g in devices):
            return new
        ui.hint("Podaj numer jednej z wyświetlonych kart.", "33")


def settings(ui, job, root, devices):
    pdf = job.action != "fix"
    while True:
        ui.title(label(ACTIONS, job.action), "2 / 2")
        fields = [("source", "Plik PDF" if pdf else "Plik MD", job.source.name)]
        if job.action in ("test", "range"):
            value = str(job.first) if job.action == "test" else f"{job.first}–{job.last}"
            fields.append(("pages", "Numer strony" if job.action == "test" else "Zakres stron", value))
        if pdf:
            mode_name = label(MODES, job.mode)
            detail = f"Liczba wątków: {job.threads}" if job.mode == "cpu" else "NVIDIA CUDA"
            fields.append(("mode", "Tryb OCR", f"{mode_name} · {detail}"))
            if job.mode != "cpu":
                fields.append(("gpu", f"Karta GPU {job.gpu}", gpu_name(devices, job.gpu)))
        fields.extend([("notes", "Przypisy", label(NOTES, job.notes)),
                       ("correction", "Korekta", label(CORRECTIONS, job.correction)),
                       ("remove", "Usuń tekst", " | ".join(job.remove) or "Nic")])
        for number, (_, title, value) in enumerate(fields, 1):
            ui.row(number, title, value)
        print()
        ui.hint("Plik źródłowy i folder wyników", "1")
        ui.hint(job.source)
        if pdf and not devices:
            if job.mode != "cpu":
                ui.hint("Nie wykryto karty NVIDIA. Zalecany jest tryb CPU.", "33")
            elif ui.profile == "gpu":
                ui.hint("Nie wykryto karty NVIDIA. Wybrano CPU.", "33")
        print()
        ui.hint("Wpisz numer ustawienia, aby je zmienić.")
        action = {"test": "Uruchom test", "range": "Czytaj zakres", "book": "Czytaj całą książkę",
                  "fix": "Rozpocznij korektę"}[job.action]
        ui.footer(action)
        while True:
            choice = ui.ask("Twój wybór")
            if not choice:
                return
            if choice in {str(n) for n in range(1, len(fields)+1)}:
                break
            ui.hint("Wpisz numer z listy albo naciśnij Enter.", "33")
        field = fields[int(choice)-1][0]
        try:
            if field == "source":
                job.source = choose_file(ui, root, ".pdf" if pdf else ".md", job.source, change=True)
            elif field == "pages":
                pages(ui, job)
            elif field == "mode":
                hint = (gpu_name(devices, job.gpu) if devices else
                        "Nie wykryto karty NVIDIA. Turbo i VL wymagają zgodnego GPU.")
                job.mode = ui.pick("Wybierz tryb OCR", MODES, job.mode, hint=hint)
            elif field == "gpu":
                job.gpu = choose_gpu(ui, devices, job.gpu)
            elif field == "notes":
                job.notes = ui.pick("Gdzie umieścić przypisy?", NOTES, job.notes)
            elif field == "correction":
                job.correction = ui.pick("Jak poprawić tekst?", CORRECTIONS, job.correction)
            elif field == "remove":
                job.remove = repeated_text(ui, job.remove)
        except Back:
            continue


def prepare(profile, path, root, engine):
    version = (root / "VERSION").read_text(encoding="utf-8").strip()
    ui = Console(profile, version)
    given = Path(path).resolve() if path else None
    if given and (not given.is_file() or given.suffix.lower() not in (".pdf", ".md")):
        raise ValueError(f"Wybierz istniejący plik PDF lub MD. Podano {given}")
    default = "fix" if given and given.suffix.lower() == ".md" else "test"
    jobs = {}
    devices, info = [], None
    while True:
        selected = jobs[default].source if default in jobs else given
        hint = "Wybrany plik  ·  " + selected.name if selected else "Możesz też przeciągnąć plik PDF lub MD na skrypt START."
        default = ui.pick("Co chcesz zrobić?", ACTIONS, default, step="1 / 2", hint=hint, back=False)
        pdf = default != "fix"
        try:
            if default not in jobs:
                ext = ".pdf" if pdf else ".md"
                source = choose_file(ui, root, ext, given)
                job = Job(default, source)
                if job.action == "range":
                    pages(ui, job)
                if pdf:
                    if info is None:
                        ui.hint("Sprawdzam dostępny sprzęt…")
                        devices = engine.detect_nvidia_gpus()
                        info = engine.classify_hardware(*engine.get_cpu_info(), engine.get_ram_gb(), devices)
                    job.threads = info["threads"]
                    if devices and (profile == "gpu" or (profile == "auto" and info["profile"] == "GPU_VL")):
                        job.mode = "vl"
                    job.gpu = (info["best_gpu"] or {}).get("index", 0)
                jobs[default] = job
            job = jobs[default]
            settings(ui, job, root, devices)
        except Back:
            continue
        ui.title("Rozpoczynam pracę")
        ui.hint(label(ACTIONS, job.action) + "  ·  " + job.source.name, "1")
        ui.hint("Przy pierwszym uruchomieniu pobranie składników może potrwać kilka minut.")
        ui.rule()
        return job.command()
