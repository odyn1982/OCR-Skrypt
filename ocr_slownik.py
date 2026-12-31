"""Polski słownik odmian i korekta błędów OCR (SJP oraz pl_PL z LibreOffice)."""
import heapq
import math
import os
import re
import tempfile
import time
import zipfile
from pathlib import Path

import ocr_text
from ocr_slowa import (
    FOREIGN_DIAC_MAP,
    FOREIGN_WORDS,
    OCR_DISAMBIG_EXACT,
    POLISH_FREQ_T1,
    POLISH_FREQ_T2,
    PROTECTED_ABBREVS,
    RULES_TIER_A,
    RULES_TIER_B_1,
    RULES_TIER_B_2,
)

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
    request = urllib.request.Request(url, headers={"User-Agent": "OCR-Skrypt"})
    with urllib.request.urlopen(request, timeout=60) as response:
        if hasattr(response, "geturl") and urlsplit(response.geturl()).scheme != "https":
            raise ValueError("Oczekiwano HTTPS")
        raw = response.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("Przekroczony limit rozmiaru słownika")
    return raw


def download_sjp_odm(dict_dir: Path) -> bool:
    from io import BytesIO
    from urllib.parse import urljoin, urlsplit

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
        if cand_low in POLISH_FREQ_T1:
            bonus += 0.48
        elif cand_low in POLISH_FREQ_T2:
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
                if ch in RULES_TIER_A:
                    for rep, w in RULES_TIER_A[ch]:
                        nc = cost + w
                        if nc <= max_cost:
                            nxt = cur[:idx] + rep + cur[idx + 1:]
                            if nc < visited.get((nxt, edits + 1, tb_cnt), 999.0):
                                visited[(nxt, edits + 1, tb_cnt)] = nc
                                heapq.heappush(pq, (nc, edits + 1, tb_cnt, nxt))
                if allow_tier_b and (tb_cnt < (1 if is_capitalized else 2)) and ch in RULES_TIER_B_1:
                    for rep, w in RULES_TIER_B_1[ch]:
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
                        if pair in RULES_TIER_B_2:
                            for rep, w in RULES_TIER_B_2[pair]:
                                nc = cost + w
                                if nc <= max_cost:
                                    nxt = cur[:idx] + rep + cur[idx + 2:]
                                    if nc < visited.get((nxt, edits + 1, tb_cnt + 1), 999.0):
                                        visited[(nxt, edits + 1, tb_cnt + 1)] = nc
                                        heapq.heappush(pq, (nc, edits + 1, tb_cnt + 1, nxt))
                    ch = cur[idx]
                    if ch in RULES_TIER_B_2:
                        for rep, w in RULES_TIER_B_2[ch]:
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
        if len(word) <= 2 or low in PROTECTED_ABBREVS:
            self._word_cache[word] = word
            return word
        if word.isupper() and len(word) <= 5:
            self._word_cache[word] = word
            return word

        if self.is_valid_any_case(word):
            self._word_cache[word] = word
            return word

        norm = word.translate(FOREIGN_DIAC_MAP)
        norm_low = norm.lower()
        if norm != word and self.is_valid_any_case(norm):
            res = apply_case_pattern(word, norm_low)
            self._word_cache[word] = res
            self.fixes_count += 1
            return res

        if word in OCR_DISAMBIG_EXACT:
            res = OCR_DISAMBIG_EXACT[word]
            self._word_cache[word] = res
            self.fixes_count += 1
            return res

        is_cap = word[0].isupper() and not word.isupper()
        best = self._find_best_candidate(norm_low, is_capitalized=is_cap)
        if best is None and word.islower() and len(word) > 6:
            # Na wyblakłym brzegu strony ginie pierwsza litera wiersza (akwitnie → zakwitnie).
            whole = [letter + word for letter in "aąbcćdeęfghijklłmnńoóprsśtuwyzźż" if self.is_valid(letter + word)]
            best = whole[0] if len(whole) == 1 else None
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
            for repl, _ in RULES_TIER_A[ch.lower()]:
                candidate = part[:i] + (repl.upper() if ch.isupper() else repl) + part[i + 1:]
                if self.is_valid_any_case(candidate):
                    matches.add(candidate)
        return matches.pop() if len(matches) == 1 else None

    def _correct_hyphenated(self, value: str) -> str:
        """Usuń najwyżej jeden dywiz przeniesienia. Zachowaj prawdziwe łączniki."""
        parts = value.split("-")
        if (len(parts) > 3 or not value[1:].islower()
                or any(len(p) == 1 or p.lower() in PROTECTED_ABBREVS for p in parts)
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

    def _capitals(self, match) -> str:
        """
        Krótki wyraz z wersalików to zwykle skrót. Zgubiony polski znak przywróć tylko w tytule z samych
        wersalików (UKLAD NABOŻEŃSTWA) i wtedy, gdy książka zna ten wyraz (JAN PAWEL II, a dalej Paweł).
        """
        word = match[0]
        fixed = self._compound_part(word)
        if not fixed or fixed == word:
            return word
        line = match.string[match.string.rfind("\n", 0, match.start()) + 1:].split("\n", 1)[0]
        letters = [char for char in line if char.isalpha()]
        # Model czasem podaje w wersalikach jedną małą literę (NABOŻEńSTWA).
        title = (sum(map(str.isupper, letters)) >= .9 * len(letters)
                 and any(len(other) > 5 for other in re.findall(r"[^\W\d_]+", line)))
        return fixed if title or self.corpus_counts.get(fixed.lower(), 0) > 1 else word

    @staticmethod
    def _foreign_context(match) -> bool:
        """Wyraz w obcojęzycznym tytule: do trzech wyrazów dalej stoi obcy spójnik, przyimek lub rodzajnik."""
        text = match.string
        before = re.split(r"[.;:!?\n]", text[max(0, match.start() - 80):match.start()])[-1]
        after = re.split(r"[.;:!?\n]", text[match.end():match.end() + 80])[0]
        near = re.findall(r"[^\W\d_]+", before)[-3:] + [match[0]] + re.findall(r"[^\W\d_]+", after)[:3]
        return any(word.lower() in FOREIGN_WORDS for word in near)

    def _foreign_neighbour(self, match, fixed: str) -> bool:
        """
        Obok stoi długi wyraz, którego słownik nie zna i nie umie poprawić (water retention). Oba są wtedy obce.
        Samo dopisanie polskich znaków jest pewniejsze, więc takiej poprawki to nie dotyczy.
        """
        if strip_diacritics(match[0]) == strip_diacritics(fixed):
            return False
        text, before = match.string, self.fixes_count
        near = re.search(r"(?<![^\W\d_-])[^\W\d_]{6,}(?= +\Z)", text[max(0, match.start() - 40):match.start()]), re.match(
            r" +([^\W\d_]{6,})(?![\w-])", text[match.end():match.end() + 40])
        words = [word for word in (near[0] and near[0][0], near[1] and near[1][1]) if word]
        foreign = any(word.islower() and word.isascii() and not self.is_valid_any_case(word)
                      and self.correct_word(word) == word for word in words)
        self.fixes_count = before
        return foreign

    def _looks_like_name(self, match, fixed: str) -> bool:
        """
        Wielka litera w środku zdania oznacza nazwę. Nie zamieniaj jej na zwykły rzeczownik (Ranke → Rankę),
        chyba że długi wyraz różni się wyłącznie polskimi znakami.
        """
        word = match[0]
        if not word[0].isupper() or word.isupper():
            return False
        inside = re.search(r"[\w,][ \t]*\n?[ \t]*\Z", match.string[:match.start()])
        if re.search("q(?!u)", word.lower()):
            return False
        if self._name_lookup(fixed):
            # Imię złożone z innych liter to inna osoba (Amette → Anettę), chyba że występuje w książce.
            # Zlewające się litery (Delfmatu → Delfinatu, Adarn → Adam) to dalej to samo imię.
            shape = [strip_diacritics(text).lower().replace("fm", "fin").replace("rn", "m") for text in (word, fixed)]
            return shape[0] != shape[1] and not self.corpus_counts.get(fixed.lower())
        if not inside:
            # Na początku zdania szczególnie ryzykowna jest zmiana końcówki nazwy (Ranke → Rankę).
            return (word[:-1] == fixed[:-1] and word[-1] in "ae" and fixed[-1] in "ąę"
                    and not self.corpus_counts.get(fixed.lower()))
        if strip_diacritics(word) == strip_diacritics(fixed) and self.corpus_counts.get(fixed.lower(), 0) > 1:
            # Ten sam wyraz stoi w książce z polskim znakiem (Cialo i Krew, a dalej ciało).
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
            if value.isupper() and 3 < len(value) < 6:
                fixed = self._capitals(m)
                self.fixes_count += int(fixed != value)
                return fixed
            fixed = self.correct_word(value)
            if fixed != value and (self._looks_like_name(m, fixed) or self._foreign_neighbour(m, fixed)):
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
