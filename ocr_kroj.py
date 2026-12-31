"""Krój pisma odczytany ze skanu: pogrubienie, kursywa i odsyłacze w indeksie górnym."""
from functools import lru_cache
import re

from ocr_obraz import dark_print

# Znaki prywatne zaznaczają krój do końca składania książki. Dopiero wtedy stają się Markdownem lub HTML,
# dzięki czemu słownik i reguły tekstu nie widzą gwiazdek ani znaczników w środku zdania.
BOLD, BOLD_END, ITALIC, ITALIC_END, SUP, SUP_END = map(chr, range(0xe010, 0xe016))
# Przerwa w druku tak szeroka jak odstęp, którego model nie odczytał. Miejsce rozstrzyga resolve_gaps.
# WEAK to przerwa niepewna, bo litery też są rozstrzelone. Bez potwierdzenia w słowniku znika.
GAP, WEAK = chr(0xe016), chr(0xe017)
# Ogonek widoczny w druku pod następną literą, której model nie odczytał jako „ą” lub „ę”. Rozstrzyga resolve_tails.
TAIL = chr(0xe018)
MARKS = re.compile(f"[{BOLD}-{TAIL}]")
PAIRS = ((BOLD, BOLD_END), (ITALIC, ITALIC_END), (SUP, SUP_END))


def bare(text):
    return MARKS.sub("", text)


def styled_share(text):
    """Jaka część liter tekstu jest (pogrubiona, kursywą)."""
    state, seen = [False, False], [[], []]
    for char in text:
        for k, (opening, closing) in enumerate(PAIRS[:2]):
            state[k] = char == opening or state[k] and char != closing
            if char.isalnum():
                seen[k].append(state[k])
    return tuple(sum(values) / len(values) if values else 0 for values in seen)


def even_bold(text):
    """Krótki blok na środku jest gruby w całości albo wcale. Pojedyncze wyrazy to błąd pomiaru."""
    share = styled_share(text)[0]
    if not 0 < share < 1 or .4 < share < .6:
        return text
    plain = text.replace(BOLD, "").replace(BOLD_END, "")
    return BOLD + plain + BOLD_END if share > .5 else plain


def darkness(img_bgr):
    """Ilość farby 0–1. Biel papieru i najciemniejszy druk strony wyznaczają skalę."""
    import cv2
    import numpy as np
    gray = img_bgr if img_bgr.ndim == 2 else cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    gray = dark_print(gray)
    paper, middle = np.percentile(gray, (75, 50)).tolist()
    # Kolorowy papier ma fakturę. Druk zaczyna się dopiero poza jej wahaniami.
    grain = 4 * max(0.0, paper - middle - 2)
    return np.clip(paper - 12 - grain - gray.astype(np.float32), 0, None)


def _segments(columns, count):
    """Podziel wiersz na count wyrazów w najszerszych przerwach."""
    import numpy as np
    filled = np.flatnonzero(columns)
    if not len(filled):
        return []
    breaks = np.flatnonzero(np.diff(filled) > 1)
    gaps = sorted(((int(filled[i + 1] - filled[i]), int(i)) for i in breaks), reverse=True)[:count - 1]
    if len(gaps) < count - 1:
        return []
    out, start = [], 0
    for index in sorted(i for _, i in gaps):
        out.append((int(filled[start]), int(filled[index]) + 1))
        start = index + 1
    return out + [(int(filled[start]), int(filled[-1]) + 1)]


def word_spans(columns, words, centers):
    """Zakres każdego wyrazu w wycinku wiersza. centers to położenie jego pierwszej i ostatniej litery."""
    spans = _segments(columns, len(words))
    slack = 14
    if len(spans) == len(words) and all(a - slack <= first and last <= b + slack
                                        for (a, b), (first, last) in zip(spans, centers)):
        return spans
    return [(max(0, int(first) - 5), int(last) + 6) for first, last in centers]


def slant(ink):
    """
    O ile pismo pasuje lepiej do kursywy (> 0) niż do kroju prostego (< 0). Po ścięciu o właściwy kąt
    pionowe kreski liter dają najostrzejszy rzut.
    """
    import math

    import cv2
    import numpy as np
    height, width = ink.shape
    pad = int(height * .3) + 2

    def sharpness(shears):
        best = 0.0
        for shear in shears:
            matrix = np.float32([[1, shear, pad - shear * height / 2], [0, 1, 0]])
            profile = cv2.warpAffine(ink, matrix, (width + 2 * pad, height), flags=cv2.INTER_LINEAR).sum(0)
            best = max(best, float((np.diff(profile) ** 2).sum()))
        return best
    return math.log(max(sharpness((.18, .21, .24, .27, .3)), 1e-6) / max(sharpness((-.06, -.03, 0, .03, .06)), 1e-6))


def thickness(ink):
    """Średnia grubość kreski w pikselach: farba podzielona przez długość krawędzi."""
    import numpy as np
    edges = np.abs(np.diff(ink, axis=1)).sum() * .8 + np.abs(np.diff(ink, axis=0)).sum() * .6
    return 2 * float(ink.sum()) / max(float(edges), 1.0)


# Litery tego samego pisma różnią się grubością kreski. Mediana z ośmiu krojów szeryfowych względem średniej.
STROKE = {char: value for value, chars in ((.86, "sśyćźv"), (.91, "cżóex37ęS"), (.95, "aąozwijgń5CNŃ"),
                                           (1.06, "bdhklłmnpqruFKTM4"), (1.11, "ELŁRIJ1"), (1.17, "BDHP")) for char in chars}


def stroke(text):
    """Spodziewana grubość kreski wyrazu względem typowego druku tego samego kroju."""
    values = [STROKE.get(char, 1.0) for char in text if char.isalnum()]
    return sum(values) / len(values) if values else 1.0


def _band(ink):
    """Górna i dolna granica małych liter w wycinku wiersza."""
    import numpy as np
    rows = ink.sum(1)
    if rows.max() <= 0:
        return None
    strong = np.flatnonzero(rows > .45 * np.percentile(rows, 92))
    runs = np.split(strong, np.flatnonzero(np.diff(strong) > 2) + 1)
    run = max(runs, key=len)
    return (int(run[0]), int(run[-1]) + 1) if len(run) >= 5 else None


# Progi, przy których szuka się osobnych znaków. Niski łączy kawałki cienkiej kreski, a wysoki
# rozdziela znaki, które stykają się rozmytymi brzegami.
LEVELS = .3, .2, .4, .5, .6, .7


def _blobs(ink, level):
    """Spójne plamy farby (x, y, szerokość, wysokość, pole) ciemniejsze od level."""
    import cv2
    import numpy as np
    return cv2.connectedComponentsWithStats((ink > level).astype(np.uint8), connectivity=8)[2][1:].tolist()


def raised_digits(ink):
    """
    Odsyłacze: (x0, x1, liczba znaków) małych cyfr stojących wyraźnie nad linią pisma.
    Cudzysłów jest niższy, urwany brzuszek wielkiej litery zaczyna się niżej, a pod połówką „?”, „!”
    lub przerwanej cyfry coś jeszcze stoi.
    """
    band = _band(ink)
    if band is None:
        return []
    found = []
    for level in LEVELS:
        for group in _raised_groups(ink, band, level):
            same = [other for other in found if group[0] < other[1] and other[0] < group[1]]
            # Druga cyfra numeru bywa widoczna dopiero przy innym progu.
            if all(group[1] - group[0] > other[1] - other[0] + .25 * (band[1] - band[0]) for other in same):
                found = [other for other in found if other not in same] + [group]
    return sorted(found)


def _raised_groups(ink, band, level):
    top, base = band
    size = base - top
    found = []
    for x, y, w, h, _ in _blobs(ink, level):
        below = ink[y + h + 1:base + 2, x:x + w]
        if (below.size and below.max(1).sum() < 1.2 and top - .35 * size <= y + h <= base - .28 * size
                and y <= top - .45 * size and .5 * size <= h <= 1.25 * size and .12 * size <= w <= .9 * size):
            found.append((x, x + w, y, h))
    merged = []
    for a, b, y, h in sorted(found):
        if merged and a - max(part[1] for part in merged[-1]) <= .45 * size:
            merged[-1].append((a, b, y, h))
        else:
            merged.append([(a, b, y, h)])
    groups = []
    for parts in merged:
        tall = max(h for *_, h in parts)
        # Kreski cudzysłowu przed cyfrą są od niej wyraźnie niższe.
        while parts[0][3] < .75 * tall:
            parts.pop(0)
        if min(y for _, _, y, _ in parts) <= top - .52 * size and tall >= .7 * size:
            groups.append((parts[0][0], max(b for _, b, _, _ in parts), len(parts)))
    return groups


def beside_digits(ink, start, end):
    """Co stoi w druku przy odsyłaczu: czy przed nim cudzysłów i jaki znak za nim (kropka, przecinek albo nic)."""
    top, base = _band(ink)
    size, quoted, sign = base - top, False, ""
    for level in LEVELS:
        quotes = 0
        for x, y, w, h, area in _blobs(ink, level):
            if area < 4 or w > .45 * size or h > .7 * size:
                continue
            if start - .95 * size <= x and x + w <= start + 1 and y + h <= base - .4 * size and h >= .2 * size:
                quotes += 1
            elif not sign and end - .15 * size <= x <= end + .6 * size and y >= base - .4 * size and y + h >= base - .15 * size:
                sign = "," if y + h > base + .15 * size else "."
        quoted = quoted or quotes > 1
    return quoted, sign


def char_positions(pieces, boxes, offset):
    """Przybliżony środek każdego znaku wiersza. Model podaje ramki kawałków, nie liter."""
    chars, centers = [], []
    for piece, box in zip(pieces, boxes):
        if not piece:
            continue
        left, right = float(box[0]) - offset, float(box[2]) - offset
        for i, char in enumerate(piece):
            chars.append(char)
            centers.append(left + (right - left) * (i + .5) / len(piece))
    return "".join(chars), centers


def _located(results):
    """Wyrazy i ich ramki z wyniku modelu według położenia wiersza (y0, x0)."""
    import numpy as np
    located = {}
    for result in results:
        data = result.json["res"] if hasattr(result, "json") and isinstance(result.json, dict) and "res" in result.json else result
        if not isinstance(data, dict) or data.get("text_word") is None or data.get("text_word_boxes") is None:
            continue
        for poly, pieces, boxes in zip(data["rec_polys"], data["text_word"], data["text_word_boxes"]):
            points = np.asarray(poly, dtype=np.float32)
            located[round(float(points[:, 1].min())), round(float(points[:, 0].min()))] = pieces, boxes
    return located


def low_quotes(ink, band, least=.25):
    """
    Zakresy (x0, x1, liczba znaków, czy stoi przy poprzednim wyrazie, czy przed nim jest przecinek)
    cudzysłowów otwierających: dwa przecinki obok siebie na linii pisma, tuż przed literą.
    """
    found = _low_groups(ink, band, least, .2)
    for level in LEVELS:
        # Drugi przecinek cudzysłowu dotyka często następnej litery i oddziela się dopiero przy wyższym progu.
        for group in _low_groups(ink, band, least, level) if .2 < level < .6 else ():
            same = [other for other in found if group[0] < other[1] and other[0] < group[1]]
            # Kawałki łączące się z literą po lewej to jej ogonek, np. od „y”.
            tail = any(x < group[0] - .2 * (band[1] - band[0]) and x + w > group[0] and y + h > band[1]
                       for x, y, w, h, _ in _blobs(ink, .2))
            if group[2] == 2 and not tail and all(other[2] == 1 for other in same):
                found = [other for other in found if other not in same] + [group]
    return sorted(found)


def _low_groups(ink, band, least, level):
    import cv2
    import numpy as np
    top, base = band
    size = base - top
    # Domknięcie w pionie skleja blady przecinek, który rozpadł się na kawałki stojące jeden pod drugim.
    # Przy wysokim progu blada litera pęka na kawałki, więc nad przecinkiem nie może być nawet jej śladu.
    clean = .45 if level <= .2 else .3
    solid = cv2.morphologyEx((ink > level).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((3, 1), np.uint8))
    _, _, stats, _ = cv2.connectedComponentsWithStats(solid, connectivity=8)
    parts = []
    for x, y, w, h, _ in sorted(stats[1:].tolist()):
        above = ink[max(0, y - int(.6 * size)):max(0, y - 1), x:x + w]
        if not base - .5 * size <= y < y + h <= base + .75 * size or w > size or h < 2 or above.max(initial=0) >= clean:
            continue
        # Pochylone przecinki stoją obok siebie, choć zachodzą na siebie w poziomie.
        beside = parts and x > parts[-1][0] + .15 * size and min(y + h, parts[-1][3]) - max(y, parts[-1][2]) > .5 * h
        if parts and x <= parts[-1][1] and not beside:
            # Blady przecinek rozpada się na kawałki stojące jeden pod drugim.
            start, end, high, low = parts[-1]
            parts[-1] = start, max(end, x + w), min(high, y), max(low, y + h)
        else:
            parts.append((x, x + w, y, y + h))
    groups = []
    for part in parts:
        if part[3] - part[2] < least * size or part[3] < base:
            continue
        if groups and part[0] - groups[-1][-1][1] <= .5 * size:
            groups[-1].append(part)
        else:
            groups.append([part])
    filled, found = np.flatnonzero((ink[:base + 1] > .35).any(0)), []
    for group in groups:
        # Przecinek schodzi pod linię pisma. Kropki wielokropka i oderwana stopka litery na niej stoją.
        deep = [part for part in group if part[3] >= base + .1 * size]
        if not deep:
            continue
        group = deep if len(group) > 2 else group
        start, end = group[0][0], group[-1][1]
        left, right = filled[filled < start], filled[filled >= end]
        before = start - left[-1] - 1 if len(left) else 99
        if not len(right) or right[0] - end > .9 * size:
            continue
        if len(group) == 2 and .33 * size <= end - start <= 1.15 * size or len(group) == 1 and before >= .3 * size:
            comma = any(start - 2 * size < part[1] <= start and part not in group for part in parts)
            found.append((start, end, len(group), before < .35 * size and before < right[0] - end, comma))
    return found


LOST_QUOTE = re.compile(r"([(\[–—-]*)([,„\"“”'‚‘]*)(?=\w|\.\.\.|…)")


def opening_quotes(img_bgr, boxes, results):
    """
    Wstaw cudzysłowy otwierające, które widać w druku, a których model nie odczytał albo wziął za przecinek.
    boxes to wiersze (y0, x0, y1, x1, tekst).
    """
    ink_page, located, out = darkness(img_bgr), _located(results), []
    for box in boxes:
        found = located.get((round(box[0]), round(box[1]))) if box[0] is not None else None
        out.append((*box[:4], _quote_line(ink_page, box, *found)) if found else box)
    return out


def _quote_line(ink_page, box, pieces, boxes):
    import numpy as np
    y0, x0, y1, x1, text = box
    # Ramka modelu bywa ucięta tuż przed cudzysłowem na początku wiersza.
    top, left = max(0, int(y0) - 2), max(0, int(x0 - 1.1 * (y1 - y0)))
    ink = ink_page[top:int(y1) + 3, left:int(x1) + 7]
    source, centers = char_positions(pieces, boxes, left)
    if ink.shape[0] < 10 or not (ink > 20).any() or source.split() != text.split():
        return text
    ink = np.clip(ink / float(np.percentile(ink[ink > 20], 80)), 0, 1)
    band = _band(ink)
    if not band:
        return text
    if source == source.upper():
        # Pasmo wersalików obejmuje całe wielkie litery.
        band = round(band[1] - (band[1] - band[0]) / 1.45), band[1]
    size, edits = band[1] - band[0], {}
    # Wiersz nie zaczyna się od kropki z odstępem. To ślad bladego cudzysłowu.
    faint = re.match(r"[.,]\s+(?=\w)", source)
    for start, end, count, attached, comma in low_quotes(ink, band, .18 if faint else .25):
        # Najbliższy początek wyrazu, także po nawiasie.
        places = [m.start() for m in re.finditer(r"(?<![^\s(\[–—-])[^\s]", source) if LOST_QUOTE.match(source, m.start())]
        place = min(places, key=lambda k: abs(centers[k] - end), default=None)
        if place is None or abs(centers[place] - end) > (2.1 if count == 2 else 1.6) * size:
            continue
        match = LOST_QUOTE.match(source, place)
        before = source[:place]
        if attached and not match[1] and re.search(r"[^\w\s(\[],\s*$", before):
            # Kropka z przecinkiem po skrócie, np. „op. cit., s. 15”.
            continue
        if count == 2 and not comma and re.search(r"\w,\s*$", before) and not match[2]:
            # W druku przecinka nie ma. Model dokleił cudzysłów do poprzedniego wyrazu.
            edits[len(before.rstrip()) - 1] = match.end(2)
            continue
        if count == 1 and (not match[2] or end - start < .45 * size) and not re.match(r"[^„\"”]+[\"”]", source[place:]):
            # Jeden znak mógł powstać z plamki. Musi go potwierdzić odczyt albo cudzysłów zamykający.
            continue
        edits[match.start(2)] = match.end(2)
    for start, end in sorted(edits.items(), reverse=True):
        # Czasem model czyta cudzysłów jako osobny przecinek: „(, egzemplarzy”.
        rest = source[end:]
        source = re.sub(r"^\.\s+$|(^|[\s(\[])[,„\"]+\s+$", r"\1", source[:start])
        source += (" " if source[-1:].isalnum() else "") + "„" + rest
    return source if edits else text


def measure(img_bgr, items, results):
    """
    Dla każdego wiersza (y0, x0, tekst, x1, y1) zwróć listę wyrazów z pochyleniem i grubością kreski
    oraz odsyłacze. Wiersz bez położenia wyrazów dostaje None.
    """
    ink_page, located, lines = darkness(img_bgr), _located(results), []
    for item in items:
        found = located.get((round(item[0]), round(item[1]))) if len(item) == 5 else None
        lines.append(_measure_line(ink_page, item, *found) if found else None)
    return lines


SINGLE = set("wzoiauWZOIAU")
# Krótkie wyrazy, które mogą stać osobno. Innym dwuliterowym słownik nie wystarcza, bo zna też nazwy liter i skróty.
SHORT = {*"wzoiaur", *"""na do że to po za od co by ku we ze są go ją je im ta te ty tę tą mu mi on my wy ma bo no la de le du
di św nr ci iż aż ów tu ks bp al""".split()}
ROMAN = re.compile("[IVXLC]{2,}")
# Litery, z których model gubi polski znak.
PLAIN = dict(zip("acelnosz", "ąćęłńóśż"))
TAILED = dict(zip("aeAE", "ąęĄĘ"))
QUOTES = tuple("\"”“„»«'’‘")


def missing_spaces(columns, source, centers, size):
    """
    Numery znaków, przed którymi w druku jest odstęp, a w odczytanym tekście go nie ma: pewne i niepewne.
    size to wysokość małych liter.
    """
    import numpy as np
    filled = np.flatnonzero(columns)
    if not size or len(filled) < 2:
        return [], []
    gaps = [(int(filled[k + 1] - filled[k] - 1), (int(filled[k + 1]) + int(filled[k])) / 2)
            for k in np.flatnonzero(np.diff(filled) > 1).tolist()]
    words = [m.span() for m in re.finditer(r"\S+", source)]
    count = len(words) - 1
    # Odczytanym odstępom odpowiada tyle najszerszych przerw, ile ich jest. Pozostałe leżą między literami.
    widths = sorted((width for width, _ in gaps), reverse=True)
    if len(gaps) < count or not words:
        return [], []
    usual, rest = widths[count // 2] if count else 0, widths[count:]
    between = rest[len(rest) // 2] if len(rest) > 2 else min([*rest, .2 * size])
    least = max(.3 * size, .5 * usual, (1.5 if count else 2.2) * between)
    if count and between >= .35 * size:
        # Rozstrzelony druk: przerwa między literami dorównuje odstępowi.
        least = max(least, 2.2 * between, .85 * widths[count - 1])
    certain = max(.4 * size, .8 * usual, least)
    if len(source) > 14 * len(words):
        # Wiersz sklejony prawie w całości. Każda szersza przerwa jest podejrzana, a rozstrzyga słownik.
        least = min(least, max(.2 * size, 1.5 * between))
    clear = least
    # „dlaczegoSekret”: tu odstępu brakuje na pewno, więc inny odstęp wiersza może być węższy, np. za kursywą.
    missing = count and any(a.islower() and b.isupper() for a, b in zip(source, source[1:]))
    narrow = max(.2 * size, .3 * usual) if missing else max(.25 * size, .5 * usual)
    if count < len(widths) and widths[count] >= max(narrow, 1.3 * between):
        # Przerw podobnych do odstępu jest więcej niż odstępów. Najwęższy odczytany odstęp też musi się
        # zmieścić, inaczej zgubiony zajmie jego miejsce.
        least = min(least, widths[count])
    wide = [middle for width, middle in gaps if width >= least]
    if len(wide) < count:
        return [], []
    # Dopasuj odstępy do przerw po kolei, z najmniejszym łącznym przesunięciem. Reszta przerw jest zgubiona.
    places = [(centers[a[1] - 1] + centers[b[0]]) / 2 for a, b in zip(words, words[1:])]
    best = {0: (0.0, ())}
    for middle in wide:
        step = dict(best)
        for used, (cost, chosen) in best.items():
            if used < count:
                option = cost + abs(middle - places[used]), (*chosen, middle)
                step[used + 1] = min(step.get(used + 1, option), option)
        best = step
    borders = [-1.0, *best[count][1], float("inf")]
    sure, weak = [], []
    for (start, end), left, right in zip(words, borders, borders[1:]):
        inside = [g for g in gaps if left < g[1] < right]
        for k, (width, middle) in enumerate(inside):
            if len(inside) == end - start - 1:
                # Kawałków druku jest tyle, ile liter, więc miejsce przerwy jest znane dokładnie.
                after = start + k + 1
            else:
                after = next((i for i in range(start, end) if centers[i] > middle), end)
                if after == start == words[0][0] or after == end == words[-1][1]:
                    # Przerwa przed pierwszą literą wiersza oddziela znak, którego model nie odczytał.
                    continue
                after = min(max(after, start + 1), end - 1)
            beside = source[after - 1:after + 1]
            if end - start < 2 or not beside.isalnum() or beside.isdigit() or after in sure or after in weak:
                continue
            if source[after + 1:min(after + 2, end)] in QUOTES or source[max(after - 2, start):after - 1] in QUOTES:
                # Cudzysłów stoi od litery dalej niż litery od siebie.
                continue
            if width < clear and middle in wide and end - start < 8:
                continue
            if middle in wide:
                (sure if width >= certain else weak).append(after)
            elif width >= max(.4 * size, 1.35 * between) and source[start:end] == source[start:end].upper():
                weak.append(after)
    return sure, [k for k in weak if k not in sure]


# Znaki, które schodzą pod linię pisma, i miejsce zejścia w szerokości znaku.
LOW = {**dict.fromkeys("gQ,;()[]{}„/|", .5), **dict.fromkeys("jpy", .25), **dict.fromkeys("ąęĄĘ", .8)}


def _letter_spans(text, x0, x1):
    """Przybliżone położenie liter w wyrazie. Szerokość zależy od litery."""
    def width(char):
        return (.55 if char in "ijlIł1.,;:!'|„”" else .7 if char in "ftr()[]-" else 1.55 if char in "mwMW"
                else 1.4 if char.isupper() else 1.0)
    unit, spans = (x1 - x0) / sum(map(width, text)), []
    for char in text:
        spans.append((x0, x0 + unit * width(char)))
        x0 = spans[-1][1]
    return spans


def tails(ink_page, text, span, base, size, peak):
    """
    Numery liter a i e, pod którymi w druku widać ogonek. Każdy kształt pod linią pisma trafia najpierw
    do znaku, który sam tam schodzi (g, p, przecinek). Ogonkiem jest dopiero kształt bez takiego znaku.
    """
    import cv2
    import numpy as np
    top, end = max(0, base - int(1.5 * size)), base + int(.7 * size)
    left = max(0, span[0] - 2)
    crop = np.clip(ink_page[top:end, left:span[1] + 3] / peak, 0, 1)
    start = base - top + max(1, int(.12 * size))
    if not any(c in TAILED for c in text) or size < 6 or crop.shape[0] <= start:
        return []
    solid = (crop > .25).astype(np.uint8)
    count, labels, stats, centers = cv2.connectedComponentsWithStats(solid[start:], connectivity=8)
    _, whole, bodies, _ = cv2.connectedComponentsWithStats(solid, connectivity=8)
    shapes = []
    for k in range(1, count):
        if stats[k][1] == 0 and stats[k][4] >= 4:
            inside = labels == k
            joined = any(bodies[n][1] < base - top - .45 * size for n in np.unique(whole[start:][inside]))
            shapes.append((centers[k][0], joined and float(crop[start:][inside].sum()) >= .013 * size ** 2))
    places = _letter_spans(text, span[0] - left, span[1] - left)
    low = [(a + LOW[c] * (b - a), k) for k, (c, (a, b)) in enumerate(zip(text, places)) if c in LOW]
    # Najtańsze przypisanie kształtów do znaków, z zachowaniem kolejności.
    table = {(0, 0): (0.0, ())}
    for i in range(len(low) + 1):
        for j in range(len(shapes) + 1):
            options = []
            if i:
                cost, pairs = table[i - 1, j]
                options.append((cost + .9 * size, pairs))
            if j:
                cost, pairs = table[i, j - 1]
                options.append((cost + .55 * size, (*pairs, (None, j - 1))))
            if i and j:
                cost, pairs = table[i - 1, j - 1]
                options.append((cost + abs(low[i - 1][0] - shapes[j - 1][0]), (*pairs, (low[i - 1][1], j - 1))))
            if options:
                table[i, j] = min(options, key=lambda option: option[0])
    found = set()
    for owner, shape in table[len(low), len(shapes)][1]:
        middle, tail = shapes[shape]
        if not tail:
            continue
        if owner is None:
            near = min((abs(b - .2 * (b - a) - middle), k) for k, (c, (a, b)) in enumerate(zip(text, places)) if c in "aeAEąęĄĘ")
            if near[0] < .75 * size and text[near[1]] in TAILED:
                found.add(near[1])
        elif owner and text[owner] in ",;" and text[owner - 1] in TAILED:
            # Przecinek nie łączy się z literą. Razem z nią schodzi pod wiersz tylko ogonek.
            found.add(owner - 1)
    return sorted(found)


def resolve_tails(text, valid=None):
    """Przywróć „ą” i „ę” tam, gdzie widać ogonek, a słownik zna taki wyraz. Bez słownika nic się nie zmienia."""
    from itertools import combinations
    import warnings

    class BudgetReached(Exception):
        pass

    def known(word, lookup):
        """Wyraz ze słownika. Model mógł w nim zgubić jeszcze jeden polski znak, jeśli jest tylko jedna możliwość."""
        plain = word.replace("-\u00ad", "")
        if lookup(plain):
            return word
        low, forms = word.lower(), set()
        for k, char in enumerate(low):
            if char in PLAIN and lookup(plain_form := (low[:k] + PLAIN[char] + low[k + 1:]).replace("-\u00ad", "")):
                forms.add((k, plain_form))
        if len(plain) > 3 and len(forms) == 1:
            k = forms.pop()[0]
            return word[:k] + (PLAIN[low[k]].upper() if word[k].isupper() else PLAIN[low[k]]) + word[k + 1:]
        return None

    def restore_word(match):
        pieces = match[0].split(TAIL)
        word, places = "".join(pieces), []
        for piece in pieces[:-1]:
            places.append((places[-1] if places else 0) + len(piece))
        memo = {}

        def lookup(form):
            if form not in memo:
                if len(memo) >= 2048:
                    raise BudgetReached
                memo[form] = valid(form)
            return memo[form]

        # Ślad pod literą bywa plamką. Ogranicz liczbę kombinacji i zapytań do słownika.
        try:
            if len(places) > 8 or len(word) > 128:
                raise BudgetReached
            for count in range(len(places), 0, -1):
                for chosen in combinations(places, count):
                    changed = "".join(TAILED.get(c, c) if k in chosen else c for k, c in enumerate(word))
                    if found := known(changed, lookup):
                        return found
        except BudgetReached:
            warnings.warn("Osiągnięto limit wariantów ogonków. Zachowano pierwotny wyraz.")
        return word

    if valid and TAIL in text:
        text = re.sub(rf"(?:[^\W\d_]|{TAIL}|-\u00ad(?=\w|{TAIL}))+", lambda m: restore_word(m) if TAIL in m[0] else m[0], text)
    return text.replace(TAIL, "")


def resolve_gaps(text, valid=None, seen=()):
    """
    Zamień wykryte przerwy na odstępy. Słownik poprawia miejsce podziału o jedną lub dwie litery
    i skleja wyraz wydrukowany rozstrzelonymi literami. seen to wyrazy znane z reszty książki.
    """
    style = f"[{BOLD}-{ITALIC_END}]*"

    @lru_cache(None)
    def known(word):
        low = word.lower()
        return word.isdigit() or low in SHORT or len(word) > 2 and (low in seen or bool(valid and (valid(word) or valid(low))))

    @lru_cache(None)
    def nearly(word):
        """Znany wyraz, w którym model zgubił jeden polski znak."""
        return len(word) > 3 and any(known(word[:k] + PLAIN[c] + word[k + 1:]) for k, c in enumerate(word.lower()) if c in PLAIN)

    def price(word, before, after, sure, weak):
        """Im mniej prawdopodobny wyraz, tym więcej kosztuje. sure i weak to liczby pominiętych w nim przerw."""
        if known(word) or known(before + word + after) or ROMAN.fullmatch(word):
            return 3 + 5 * sure + 2 * (len(word) == 3 and word.lower() not in seen)
        if not sure and nearly(before + word + after):
            return 4
        # Wielka litera po małej to prawie na pewno początek następnego wyrazu.
        return 8 + 9 * sure + 3 * weak + max(0, len(word) - 16) + 6 * bool(re.search("[^\\W\\d_A-ZĄĆĘŁŃÓŚŹŻ][A-ZĄĆĘŁŃÓŚŹŻ]", word))

    def divide(match):
        """Najtańszy podział całego ciągu na wyrazy."""
        head, tail = match["head"] or "", match["tail"] or ""
        pieces = re.split(f"({style}[{GAP}{WEAK}]{style})", match["run"])
        text, links, places = "".join(pieces[::2]), pieces[1::2], []
        for piece in pieces[:-1:2]:
            places.append((places[-1] if places else 0) + len(piece))

        def cost_of(start, end, first, last):
            """Koszt wyrazu między przerwami first i last, także z przyklejonym słowem jednoliterowym."""
            word, before, after = text[start:end], head if not start else "", tail if end == len(text) else ""
            skipped = links[first:last]
            cost = price(word, before, after, sum(GAP in link for link in skipped), sum(WEAK in link for link in skipped))
            if cost >= 8 and len(word) > 4 and not skipped:
                if word[0] in SINGLE and word[0].islower() and word[1].isupper() and known(word[1:]):
                    return 6.5, start + 1
                if word[-1] in "wz" and known(word[:-1]):
                    return 6.5, end - 1
            return cost, None

        @lru_cache(None)
        def best(first, start):
            """Koszt tekstu od start, miejsca podziału (numer przerwy albo None, miejsce) i koszt pierwszego wyrazu."""
            cost, extra = cost_of(start, len(text), first, len(links))
            options = [(cost, ((None, extra),) if extra else (), cost)]
            for k in range(first, len(links)):
                # Bez słownika nie ma jak potwierdzić niepewnej przerwy ani poprawić miejsca pewnej.
                for shift in (0, -1, 1, -2, 2) if valid else (0,) if GAP in links[k] else ():
                    cut = places[k] + shift
                    if start < cut < len(text):
                        cost, extra = cost_of(start, cut, first, k)
                        rest, cuts, following = best(k + 1, cut)
                        # Miejsce przerwy wolno poprawić tylko wtedy, gdy po obu stronach powstają znane wyrazy.
                        if not shift or max(cost, following) < 8:
                            options.append((cost + rest + 1.5 * abs(shift),
                                            (*(((None, extra),) if extra else ()), (k, cut), *cuts), cost))
            return min(options, key=lambda option: option[0])

        chosen = best(0, 0)[1]
        used = {k: cut for k, cut in chosen if k is not None}
        # Znaki kroju stoją przy przerwie. Przy pominiętej przerwie zmiana kroju czeka na koniec wyrazu.
        marks, late = {cut: " " for k, cut in chosen if k is None}, ""
        for k, link in enumerate(links):
            before, after = re.split(f"[{GAP}{WEAK}]", link)
            if k in used:
                marks[used[k]], late = late + before + " " + after, ""
            else:
                late += before + after
        out, start = "", 0
        for cut in sorted(marks):
            out, start = out + text[start:cut] + marks[cut], cut
        return (head and match[0][:match.start("run") - match.start()]) + out + text[start:] + late + \
            match[0][match.end("run") - match.start():]

    def join(match):
        letters = match[0].split(" ")
        for k in range(len(letters) - 3):
            word = "".join(letters[k:])
            if valid(word) or word.lower() in seen:
                return " ".join([*letters[:k], "".join(letters[k:])])
        return match[0]

    text = re.sub(rf"(?:(?P<head>\w+)-\u00ad)?(?P<run>\w+(?:{style}[{GAP}{WEAK}]{style}\w+)+)(?:-\u00ad(?P<tail>\w+))?",
                  divide, text)
    if valid:
        text = re.sub(r"(?<![\w-])(?:[^\W\d_]{1,2} ){3,}[^\W\d_]{1,2}(?![\w-])", join, text)
    return text.replace(GAP, " ").replace(WEAK, "")


def _measure_line(ink_page, item, pieces, boxes):
    import numpy as np
    y0, x0, text, x1, y1 = item
    # Zapas nad wierszem mieści odsyłacz, a zapas z boków pierwszą i ostatnią literę.
    top, left = max(0, int(y0) - 2), max(0, int(x0) - 6)
    ink = ink_page[top:int(y1) + 3, left:int(x1) + 7]
    if ink.shape[0] < 10 or ink.shape[1] < 6 or not (ink > 20).any():
        return None
    peak = float(np.percentile(ink[ink > 20], 80))
    ink = np.clip(ink / peak, 0, 1)
    source, centers = char_positions(pieces, boxes, left)
    band = _band(ink)
    size = (band[1] - band[0]) / (1.45 if source == source.upper() else 1) if band else 0
    sure, weak = missing_spaces((ink > .25).any(0), source, centers, size)
    # Między cudzysłowem zamykającym a nawiasem zawsze jest odstęp.
    apart = {match.end() for match in re.finditer(r"[”\"»](?=[(\[]\S)", source)}
    # Wyrazy sklejone przez model mierzy się osobno, bo mogą mieć różny krój.
    spans = []
    for match in re.finditer(r"\S+", source):
        cuts = [match.start(), *(k for k in sorted({*sure, *weak, *apart}) if match.start() < k < match.end()), match.end()]
        spans += zip(cuts, cuts[1:])
    if not spans:
        return None
    limits = [(centers[a], centers[b - 1]) for a, b in spans]
    words = []
    for (a, b), (left_x, right_x) in zip(spans, word_spans((ink > .25).any(0), spans, limits)):
        crop = ink[:, max(0, left_x - 1):right_x + 1]
        letters = sum(c.isalpha() for c in source[a:b])
        # Litery bez pionowych kresek niewiele mówią o pochyleniu, a wyraz z samych ukośnych nie mówi nic.
        stems = sum(c.isalpha() and c.lower() not in "avwxyzżźoceęćsśó" for c in source[a:b])
        blind = not stems and any(c in "vwxyzżźVWXYZŻŹ" for c in source[a:b])
        usable = crop.shape[1] >= 6 and crop.max() > .4
        # Ogonek sięga niżej niż ramka wiersza, więc mierzy się go na całej stronie.
        low = []
        if band:
            # W krzywo zeskanowanym wierszu dłuższy wyraz ma własną linię pisma.
            own = _band(crop) if letters >= 5 else None
            base = max(band[1], min(own[1], band[1] + round(.2 * size))) if own else band[1]
            low = tails(ink_page, source[a:b], (left + left_x, left + right_x), top + base, size, peak)
        words.append(dict(text=source[a:b], x=(left + left_x, left + right_x), letters=letters, stems=stems, tails=low,
                          slant=slant(crop) if usable and not blind else 0.0, weight=thickness(crop) / stroke(source[a:b]) if usable else 0.0,
                          centers=[left + c for c in centers[a:b]], glued=" " if a in apart else GAP if a in sure else WEAK if a in weak else ""))
    return dict(words=words, sup=[(left + a, left + b, n, *beside_digits(ink, a, b)) for a, b, n in raised_digits(ink)], band=band, peak=peak)


# Po uwzględnieniu liter (stroke) zwykły druk kończy się na ok. 1,1 typowej grubości, a pogrubiony
# zaczyna od ok. 1,2, w drobnym druku i w cienkim kroju nieco niżej.
HEAVY = 1.16
# Koszt zmiany kroju między wyrazami. Pojedynczy niepewny wyraz bierze krój od sąsiadów. Taniej jest zmienić
# krój tam, gdzie zmienia się zwykle w druku: na początku akapitu i przy cudzysłowie.
SWITCH, AT_BREAK = .5, .2
# Zwykły druk ma kreskę ok. 1/6 wysokości małych liter.
USUAL = .155
# Pismo proste daje pochylenie ok. -1, a kursywa ok. +0,5. Granica leży pośrodku.
LEAN = -.35
# Granica dla wyrazów bez pionowych kresek i dla liczb.
BLUNT = -.1


def _sizes(lines):
    """
    Wysokość małych liter w kolejnych wierszach. W wierszu wersalików pasmo pisma obejmuje całe wielkie
    litery, a w bladym albo krótkim wierszu bywa urwane. Taki wiersz dostaje wysokość typową dla strony.
    """
    sizes = []
    for line in lines:
        letters = "".join(word["text"] for word in line["words"])
        band = line["band"][1] - line["band"][0] if line["band"] else 0.0
        sizes.append(band / (1.45 if letters == letters.upper() else 1.0))
    typical = sorted(sizes)[len(sizes) // 2] if sizes else 0.0
    for k, line in enumerate(lines):
        letters = "".join(word["text"] for word in line["words"])
        # W numerze telefonu lub adresie przeważają cyfry, tak wysokie jak wielkie litery.
        if (sizes[k] > 1.25 * typical and letters != letters.upper()
                and sum(c.isdigit() or c.isupper() for c in letters) >= .35 * sum(map(str.isalnum, letters))):
            sizes[k] /= 1.45
    return [typical if size <= .72 * typical else max(size, .92 * typical) for size in sizes]


def _turns(lines):
    """Koszt (początku, końca) wyróżnienia przed każdym wyrazem strony."""
    ends = sorted(line["words"][-1]["x"][1] for line in lines)
    starts = sorted(line["words"][0]["x"][0] for line in lines)
    short = ends[len(ends) * 3 // 4] - .12 * (ends[-1] - starts[0]) if lines else 0
    before, out = None, []
    for line in lines:
        for k, word in enumerate(line["words"]):
            text = word["text"]
            # Poprzedni wiersz urwany przed marginesem kończy akapit.
            fresh = k == 0 and before is not None and before["x"][1] < short
            opened = word.get("opens") or re.match(r"[(\[]?[„\"«]|,,", text)
            closed = before is not None and re.search(r"[”\"»][.,;:!?)\]]*$", before["text"])
            out.append((AT_BREAK if fresh or opened else SWITCH, AT_BREAK if fresh or closed else SWITCH))
            before = word
    return out


def _smooth(evidence, turns):
    """Najlepszy ciąg krojów: zgodny z pomiarem wyrazów, z jak najmniejszą liczbą zmian."""
    cost, back = [0.0, SWITCH / 2], []
    for value, (start, end) in zip(evidence, turns):
        steps = [min((cost[0], 0), (cost[1] + end, 1)), min((cost[1], 1), (cost[0] + start, 0))]
        back.append((steps[0][1], steps[1][1]))
        cost = [steps[0][0] + max(value, 0), steps[1][0] + max(-value, 0)]
    state, out = int(cost[1] < cost[0]), []
    for choice in reversed(back):
        out.append(bool(state))
        state = choice[state]
    return out[::-1]


def _solid(lines, ratios):
    """Dla każdego wyrazu: czy cały jego wiersz jest równo grubszy. Średnia z wiersza myli się rzadziej niż wyraz."""
    rest = iter(ratios)
    for line in lines:
        ratio_of_line = [next(rest) for _ in line["words"]]
        values = [(ratio, word["letters"]) for word, ratio in zip(line["words"], ratio_of_line) if word["letters"] > 2]
        count = sum(n for _, n in values)
        solid = count >= 10 and sum(v * n for v, n in values) / count >= 1.18 and min(v for v, _ in values) >= 1.06
        # Wyraz wyraźnie cieńszy od reszty takiego wiersza nie należy do pogrubienia.
        yield from [solid and ratio >= .9 * sum(v * n for v, n in values) / count for ratio in ratio_of_line]


def _plain(lines, peak):
    """Grubość zwykłego druku, gdy wiersze strony dzielą się wyraźnie na cienkie i grube. Inaczej None."""
    widths = []
    for line, size in zip(lines, _sizes(lines)):
        words = [word for word in line["words"] if word["letters"] >= 3]
        # Wyblakły druk jest cieńszy z powodu kopii, a nie kroju.
        if size and line["peak"] >= .7 * peak and sum(word["letters"] for word in words) >= 10:
            widths.append(sorted(word["weight"] / size for word in words)[len(words) // 2])
    widths.sort()
    cut = max(range(3, len(widths) - 2), key=lambda k: widths[k] / widths[k - 1], default=0)
    if not cut or widths[cut] < 1.1 * widths[cut - 1] or widths[(cut + len(widths)) // 2] < 1.2 * widths[cut // 2]:
        return None
    return widths[cut // 2]


def _trust(letters):
    """Im więcej liter, tym pewniejszy pomiar wyrazu. Pojedyncze litery prawie nic nie mówią."""
    return {0: 0.0, 1: .1, 2: .4}.get(letters, min(letters, 8) / 3)


def evidence(lines, book):
    """
    Dowody na kursywę i pogrubienie dla kolejnych wyrazów strony. book to grubości druku stron przeczytanych
    wcześniej. Strona z wystarczającą liczbą wyrazów dopisuje tam swoją.
    """
    words = [(word, size) for line, size in zip(lines, _sizes(lines)) for word in line["words"]]
    normal = sorted(word["weight"] / size for word, size in words if word["letters"] >= 3 and size)
    # Wzorcem jest typowy wyraz strony. Kilka wyrazów strony tytułowej może być pogrubionych w całości.
    usual = normal[len(normal) // 2] if normal else USUAL
    if len(normal) < 40:
        known = sorted(book)[len(book) // 2] if book else min(usual, USUAL)
        # Drobne pismo not ma kreskę względnie nieco grubszą. Dopiero większa różnica to pogrubiona całość.
        usual = usual if book and known < usual <= 1.2 * known else known
    peaks = sorted(line["peak"] for line in lines for word in line["words"])
    peak = peaks[len(peaks) // 2] if peaks else 0.0
    usual = min(usual, _plain(lines, peak) or usual)
    if len(normal) >= 40:
        book.append(usual)
    faded = [line["peak"] < .7 * peak for line in lines for word in line["words"]]
    italic, bold = [], []
    ratios = [word["weight"] / size / usual if size and word["weight"] else 1.0 for word, size in words]
    solid = iter(_solid(lines, ratios))
    for (word, size), pale, ratio in zip(words, faded, ratios):
        # O pochyleniu mówią pionowe kreski liter. Wyraz bez nich i liczba są mniej pewne, ale nie obojętne.
        lean = max(-1.2, min(1.2, 1.5 * (word["slant"] - (LEAN if word["stems"] else BLUNT)))) if word["slant"] else 0.0
        if word["letters"]:
            sure = min(_trust(word["letters"]), word["stems"] / 2 or .2 * (word["letters"] > 1))
        else:
            sure = .5 * (sum(map(str.isdigit, word["text"])) > 1)
        # Wyraz bez pomiaru należy raczej do zwykłego tekstu niż do wyróżnienia obok.
        italic.append(lean * sure or -.03)
        # Cyfry mają kreskę taką jak litery. Rzymska „I” to sama gruba kreska, więc nie nadaje się do porównania.
        strokes = word["letters"] + sum(map(str.isdigit, word["text"])) // 2
        trust = 0.0 if re.fullmatch(r"\W*[IVXl|]+\W*", word["text"]) else _trust(strokes)
        # Wyblakły druk ma postrzępione brzegi, więc jego grubość nic nie znaczy.
        heavy = max(-1.0, min(1.0, (ratio - HEAVY) * 5)) * trust
        bold.append(-.1 if pale and ratio > HEAVY else max(heavy, .5) if next(solid) and not pale else heavy or -.03)
    return [word for word, _ in words], italic, bold


def _classify(lines, book=None):
    (words, italic, bold), turns = evidence(lines, [] if book is None else book), _turns(lines)
    for word, i, b in zip(words, _smooth(italic, turns), _smooth(bold, turns)):
        word["i"], word["b"] = i, b


RAISED = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")
# Tak model odczytuje małą cyfrę, której nie rozpoznał.
UNREAD = "\"'”’*°^`"


def _raised(text):
    """Model czasem sam podaje cyfrę jako „⁴”."""
    return re.sub("[⁰¹²³⁴-⁹]+", lambda m: SUP + m[0].translate(RAISED) + SUP_END, text)


def _superscripts(line, tokens):
    """
    Oznacz w wyrazach znaki stojące nad linią pisma. Cyfry są odsyłaczem. Inny odczyt albo jego brak
    zostaje w znakach SUP bez zmian, a o numerze rozstrzygają noty (ocr_noty.settle_notes).
    """
    for start, end, count, quote, sign in line["sup"]:
        def distance(k):
            """Odległość wyrazu od znaku. Cyfra odczytana w tym miejscu przeważa o całą literę."""
            word = line["words"][k]
            read = any(c.isdigit() and start - 11 <= x <= end + 11 for c, x in zip(word["text"], word["centers"]))
            return max(word["x"][0] - start, start - word["x"][1]) - 16 * read
        index = min(range(len(tokens)), key=distance)
        source, centers, token = line["words"][index]["text"], line["words"][index]["centers"], tokens[index]
        # Do wyrazu mógł już dojść cudzysłów otwierający, którego model nie widział.
        shift = len(token) - len(source)
        if SUP in token or not 0 <= shift <= 1:
            continue
        near = [k for k, x in enumerate(centers) if start - 11 <= x <= end + 11]
        digits = [k for k in near if source[k].isdigit()]
        if digits:
            first = last = digits[0]
            while first and source[first - 1].isdigit():
                first -= 1
            while last + 1 < len(source) and source[last + 1].isdigit():
                last += 1
            size = last - first + 1
            if re.fullmatch("1[5-9]\\d\\d|20\\d\\d", source[first:last + 1]):
                continue
            if size > 2 or not first and index and size > count and start > centers[first]:
                # „1858³”: odsyłaczem jest tylko koniec liczby.
                first = last + 1 - count
        else:
            wrong = [k for k in near if source[k] in UNREAD and start - 6 <= centers[k] <= end + 6]
            first = wrong[0] if wrong else sum(x < (start + end) / 2 for x in centers)
            last = wrong[-1] if wrong else first - 1
            # Odsyłacz stoi za wyrazem albo na początku noty. Inaczej to oderwany kawałek litery.
            if any(c.isalnum() or c in "!?" for c in source[last + 1:]) or not first and index or (
                    first and source[first - 1].isupper()):
                continue
            if not first and not wrong:
                continue
            if quote and wrong and source[first] in "\"”":
                # Cudzysłów i cyfra odczytane jako jeden znak.
                first = last + 1
        if last + 1 < len(source) or not first and not index or source[max(first - 1, 0)] in ".,;:":
            sign = ""
        first, last = first + shift, last + shift
        token = token.translate(RAISED)
        tokens[index] = token[:first] + SUP + token[first:last + 1] + SUP_END + sign + token[last + 1:]


def _mark_tails(token, word):
    """Wstaw znak TAIL przed litery, pod którymi widać ogonek."""
    # Z przodu mógł dojść cudzysłów, a w środku znaki SUP.
    index, out = len(word["text"]) - len(bare(token)), ""
    for char in token:
        if not MARKS.match(char):
            if index in word["tails"] and index and char in TAILED:
                out += TAIL
            index += 1
        out += char
    return out


def _joined_quotes(tokens, words):
    """Pomiń w pomiarze cudzysłów odczytany jako osobny znak, który należy już do następnego wyrazu."""
    out, rest = [], iter(tokens)
    token = next(rest, "")
    for k, word in enumerate(words):
        alone = k + 1 < len(words) and re.fullmatch(r"[(\[]?[.,„\"“”]+", word["text"]) and not (word["glued"] or words[k + 1]["glued"])
        if alone and re.match(r"[(\[]?„.", token):
            continue
        out.append(word)
        if k + 1 < len(words) and not words[k + 1]["glued"]:
            token = next(rest, "")
    return out


def _parts(tokens, words):
    """Podziel wyrazy wiersza tak jak zmierzony druk. Gdy odczyt i pomiar się nie zgadzają, zwróć None."""
    groups = []
    for word in words:
        if word["glued"]:
            groups[-1].append(word["text"])
        else:
            groups.append([word["text"]])
    if len(groups) != len(tokens):
        return None
    out = []
    for token, parts in zip(tokens, groups):
        # Do jednej z części mógł już dojść cudzysłów otwierający. Zwykle do pierwszej.
        extra = len(token) - sum(map(len, parts))
        if len(parts) > 1 and extra not in (-1, 0, 1):
            return None
        start, longer = 0, 0
        if extra == 1:
            starts = [sum(map(len, parts[:k])) for k in range(len(parts))]
            longer = next((k for k, at in enumerate(starts) if re.match(r"[(\[]?„", token[at:]) and "„" not in parts[k][:2]), 0)
        for k, part in enumerate(parts):
            end = start + len(part) + (extra if k == longer else 0) if len(parts) > 1 else len(token)
            out.append(token[start:end])
            start = end
    return out


def style(img_bgr, items, results, book=None):
    """
    Wstaw do tekstu wierszy znaki kroju. Zwraca wiersze i wielkość pisma tych, które udało się zmierzyć,
    według ich położenia (y0, x0). book to lista grubości druku wspólna dla całej książki: krótki tekst,
    np. nota, nie mówi sam, czy jego druk jest zwykły.
    """
    if any(item[0] is None for item in items):
        return items, {}
    lines = []
    for item, line in zip(items, measure(img_bgr, items, results)):
        if line:
            line["words"] = _joined_quotes(item[2].split(), line["words"])
        tokens = _parts(item[2].split(), line["words"]) if line else None
        for token, word in zip(tokens or (), line["words"] if line else ()):
            # Pomiar zna tylko odczyt modelu, w którym cudzysłowu mogło nie być.
            word["opens"] = bool(re.match(r"[(\[]?[„«]", token))
        lines.append((line if tokens else None, tokens))
    measured = [line for line, _ in lines if line]
    _classify(measured, book)
    out = []
    for item, (line, tokens) in zip(items, lines):
        if line is None:
            out.append((*item[:2], _raised(item[2]), *item[3:]))
            continue
        _superscripts(line, tokens)
        tokens = [_raised(token) for token in tokens]
        tokens = [_mark_tails(token, word) if word["tails"] else token for token, word in zip(tokens, line["words"])]
        for key, opening, closing in (("b", BOLD, BOLD_END), ("i", ITALIC, ITALIC_END)):
            styled = [word[key] for word in line["words"]]
            for k, on in enumerate(styled):
                if on and not (k and styled[k - 1]):
                    tokens[k] = opening + tokens[k]
                if on and not (k + 1 < len(styled) and styled[k + 1]):
                    tokens[k] = _close(tokens[k], closing)
        text = "".join((word["glued"] or " ") + token for word, token in zip(line["words"], tokens))[1:]
        # Numer noty stoi wysoko, a cudzysłów nisko, więc model zamienia je czasem miejscami.
        text = re.sub(f"^([{BOLD}-{ITALIC_END}]*)([„\"”])({SUP}\\d+{SUP_END})[ {GAP}{WEAK}]?", r"\3 \1„", text)
        out.append((*item[:2], text, *item[3:]))
    return out, {item[:2]: size for item, size in zip([i for i, (line, _) in zip(items, lines) if line], _sizes(measured))}


def _close(token, closing):
    """Przecinek i średnik po wyróżnieniu należą już do zdania."""
    tail = re.search(r"[,;]?$", token).start()
    return token[:tail] + closing + token[tail:]


# ------------------------------------------------------------------ przenoszenie kroju przez korektę

def _carry(marked, edited):
    """Wstaw znaki kroju z powrotem w tekst zmieniony przez korektę."""
    from difflib import SequenceMatcher
    places, position = [], 0
    for char in marked:
        if MARKS.match(char):
            places.append((position, char))
        else:
            position += 1
    codes = SequenceMatcher(None, bare(marked), edited, autojunk=False).get_opcodes()

    def moved(index, closing):
        # Znak otwierający trzyma się następnej litery, a zamykający poprzedniej.
        for tag, i1, i2, j1, j2 in codes:
            if i1 < index <= i2 if closing else i1 <= index < i2:
                return j2 if tag != "equal" and closing and index == i2 else min(j1 + index - i1, j2)
        return 0 if closing else len(edited)

    out, last = [], 0
    for index, char in places:
        target = max(last, moved(index, char in (BOLD_END, ITALIC_END, SUP_END)))
        out.append(edited[last:target] + char)
        last = target
    return "".join(out) + edited[last:]


def keep(edit):
    """Uruchom korektę na tekście bez znaków kroju, a potem przywróć je na miejsce."""
    def run(text):
        if not MARKS.search(text):
            return edit(text)
        source, result = text.split("\n"), edit(bare(text)).split("\n")
        if len(source) != len(result):
            return _carry(text, "\n".join(result))
        return "\n".join(a if bare(a) == b else _carry(a, b) for a, b in zip(source, result))
    return run


def join_broken(left, right, link):
    """Złącz części wyrazu podzielonego między wiersze. Krój zmienia się dopiero za całym wyrazem."""
    body = left.rstrip(BOLD + BOLD_END + ITALIC + ITALIC_END)
    start = right.lstrip(BOLD + BOLD_END + ITALIC + ITALIC_END)
    word = re.match(r"\w*", start).end()
    return body + link + start[:word] + left[len(body):] + right[:len(right) - len(start)] + start[word:]


# ------------------------------------------------------------------ krój w Markdown i HTML

BLOCK_TAG = re.compile(r"(?i)</?(?:p|div|section|aside|table|t[rhd]|thead|tbody|h[1-6]|hr|ul|ol|li|blockquote)\b[^>]*>")
TAGS = {1: ("<strong>", "</strong>"), 2: ("<em>", "</em>"), 3: ("<strong><em>", "</em></strong>")}


BLANK = r"(?:\s|<br\s*/?>)*"


def _merge(runs):
    out = []
    for kind, text in runs:
        if out and out[-1][0] == kind:
            out[-1] = kind, out[-1][1] + text
        elif text:
            out.append((kind, text))
    return out


def _runs(block, heading):
    """Podziel blok na odcinki (krój, tekst). Krój to 1 dla pogrubienia, 2 dla kursywy i 3 dla obu."""
    runs, state = [], 0
    for part in re.split(f"([{BOLD}-{TAIL}]|<[^>]+>)", block):
        if part in (BOLD, ITALIC):
            state |= 1 if part == BOLD else 2
        elif part in (BOLD_END, ITALIC_END):
            state &= 2 if part == BOLD_END else 1
        elif part and not MARKS.fullmatch(part):
            # Znacznik akapitu stoi poza krojem. W nagłówku pogrubienie wynika z samego nagłówka.
            runs.append((None if BLOCK_TAG.fullmatch(part) else state & 2 if heading else state, part))
    runs = _merge(runs)
    # Odstęp między wyrazami tego samego kroju należy do całości.
    runs = _merge([(runs[k - 1][0] if 0 < k < len(runs) - 1 and re.fullmatch(BLANK, text)
                    and runs[k - 1][0] == runs[k + 1][0] else kind, text) for k, (kind, text) in enumerate(runs)])
    trimmed = []
    for k, (kind, text) in enumerate(runs):
        # Odstępy z brzegów i znak listy zostają poza krojem, inaczej Markdown ich nie rozpozna.
        lead = re.match(BLANK + (r"(?:[–—•-]\s+|\d{1,3}[.)]\s+)?" if not k else ""), text).end() if kind else 0
        tail = re.search(BLANK + "$", text[lead:]).start() + lead if kind else len(text)
        if kind:
            # Nawias z brzegu, którego para stoi poza wyróżnieniem, należy do zdania.
            inner = text[lead:tail]
            lead += inner.startswith("(") and inner.count("(") > inner.count(")")
            if inner.count("(") < inner.count(")"):
                tail -= len(re.search(r"(\)[.,;:]*)?$", inner)[0])
        trimmed += [(0, text[:lead]), (kind, text[lead:tail]), (0, text[tail:])]
    return _merge(trimmed)


def _render(block):
    heading = re.match(r"#{1,6}[ \t]", block)
    in_html = BLOCK_TAG.match(block.lstrip(BOLD + ITALIC))
    runs, out = _runs(block, heading), ""
    for k, (kind, text) in enumerate(runs):
        if not kind:
            out += text
            continue
        after = runs[k + 1][1][:1] if k + 1 < len(runs) else ""
        if in_html or "*" in text or any(c.isalnum() or c == "*" for c in out[-1:] + after):
            out += text.join(TAGS[kind])
        else:
            stars = "*" * (3 if kind == 3 else 3 - kind)
            out += stars + text + stars
    return out


def publish(md):
    """Zamień znaki kroju na Markdown, a wewnątrz bloków HTML na znaczniki."""
    if not MARKS.search(md):
        return md
    parts = re.split(r"(\n[ \t]*\n\s*)", md)
    return "".join(_render(part) if k % 2 == 0 and MARKS.search(part) else part for k, part in enumerate(parts))


def restore(md):
    """Odczytaj krój z gotowego pliku Markdown, żeby ponowna korekta też nie widziała gwiazdek."""
    import ocr_text

    def star(match):
        marks = {1: (ITALIC, ITALIC_END), 2: (BOLD, BOLD_END), 3: (BOLD + ITALIC, ITALIC_END + BOLD_END)}
        return match[2].join(marks[len(match[1])])

    out = []
    for line, plain in ocr_text.lines(md):
        if plain and "`" not in line:
            line = re.sub(r"(?<![*\w\\])(\*{1,3})(?![\s*–—•-]|\d{1,3}[.)]\s)([^*\n]+)(?<!\s)\1(?![*\w])", star, line)
            for tag, opening, closing in (("strong", BOLD, BOLD_END), ("em", ITALIC, ITALIC_END)):
                line = re.sub(rf"<{tag}>([^\n]*?)</{tag}>", lambda m: opening + m[1] + closing, line)
        out.append(line)
    return "".join(out)
