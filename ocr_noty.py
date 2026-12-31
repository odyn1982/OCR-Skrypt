"""Numeracja przypisów w całej książce i odsyłacze, których OCR nie odczytał."""
import re

from ocr_kroj import BOLD, ITALIC, SUP, SUP_END, bare
from ocr_text import SEP, join_word, unit_power

NOTE_OPEN = '<p class="footnote">'
NOTE_START = re.compile(rf'({NOTE_OPEN})(?:<sup>([^<]*)</sup> ?)?')
NOTE = re.compile(rf'({NOTE_OPEN})(?:<sup>([^<]*)</sup> ?)?(.*?)</p>', re.S)
MARKED = re.compile(f"{SUP}([^{SUP_END}]*){SUP_END}")


def _notes(pages):
    """Kolejne noty książki: strona, odczytany numer (albo None) i to, czy na początku stoi znak odsyłacza."""
    return [dict(page=index, number=int(m[2]) if (m[2] or "").isdigit() else None, marked=m[2] is not None)
            for index, page in enumerate(pages) for m in NOTE_START.finditer(page)]


def _join_continued(pages):
    """Dalszy ciąg noty z poprzedniej strony dołącz do tej noty. Rozpoznaje go brak numeru i niedokończone zdanie."""
    pages, last = list(pages), None
    for index, page in enumerate(pages):
        found = list(NOTE.finditer(page))
        if found and found[0][2] is None and last is not None and pages[last].endswith("</p>"):
            start = pages[last].rindex(NOTE_OPEN) + len(NOTE_OPEN)
            before, after = pages[last][start:-4], found[0][3]
            if bare(after)[:1].islower() and not re.search(r"[.!?][”»\")]?$", bare(before)):
                pages[last] = pages[last][:start] + join_word(before, after) + "</p>"
                rest = (page[:found[0].start()] + page[found[0].end():]).strip()
                pages[index] = rest if len(found) > 1 else re.sub(rf"\s*{SEP}\s*", "\n\n", rest).strip()
                found = found[1:]
        if found:
            last = index
    return pages


def _agrees(read, wanted):
    """Czy odczytany numer to właściwy albo jego kawałek. Z bladego „15” zostaje często samo „5”."""
    return read is not None and (read == wanted or len(str(read)) < len(str(wanted)) and str(read) in str(wanted))


def _number_notes(notes, refs):
    """
    Popraw numery not na podstawie ciągu. Zmiana wymaga potwierdzenia: do następnej noty ze znanym numerem
    brakuje dokładnie tylu numerów, ile jest not między nimi, albo w tekście tej strony stoi odsyłacz
    z brakującym numerem.
    """
    last = None
    for k, note in enumerate(notes):
        expected = 1 if last is None else last + 1
        number, follow = note["number"], notes[k + 1:]
        # Nota bez numeru liczy się do odstępu, a nota z kawałkiem numeru też może go domknąć.
        ahead = next((step for step, n in enumerate(follow, 1) if n["number"] is not None), None)
        confirmed = bool(ahead) and _agrees(follow[ahead - 1]["number"], expected + ahead)
        if number is None:
            if confirmed or expected in refs[note["page"]] or note["marked"] and ahead is None:
                note["number"] = expected
        elif number != expected and last is not None and confirmed and _agrees(number, expected):
            note["number"] = expected
        elif number not in (expected, 1) and last is not None and confirmed and follow[0]["number"] != number + 1:
            note["number"] = expected
        last = note["number"] if note["number"] is not None else last


def _settle_page(body, numbers):
    """Zamień znaki w indeksie górnym na odsyłacze. Pęknięte litery i cudzysłowy zostaw bez zmian."""
    # Zachowaj indeks górny jednostki poza zbiorem kandydatów na odsyłacze.
    body = MARKED.sub(lambda m: f"<sup>{m[1]}</sup>" if unit_power(body, m.start(), m[1]) else m[0], body)
    marks = list(MARKED.finditer(body))
    plain = MARKED.sub(lambda m: m[1], body)
    values = [int(m[1]) if m[1].isdigit() else None for m in marks]
    chosen, rest = {}, []
    for number in numbers:
        if number in values:
            chosen[values.index(number)] = number
    for number in numbers:
        if number in chosen.values():
            continue
        # Odsyłacze stoją w tekście w kolejności numerów, więc brakujący leży między sąsiednimi.
        low = max((k for k, n in chosen.items() if n < number), default=-1)
        high = min((k for k, n in chosen.items() if n > number), default=len(marks))
        free = [k for k in range(low + 1, high) if values[k] not in numbers]
        # Z numeru „23” za nawiasem lub cudzysłowem zostaje czasem jedna cyfra.
        pieces = [m for m in re.finditer(r"""(?<=["”»)\]])\d(?=[.,;:!?\s]|$)""", body) if m[0] in str(number)] if number > 9 else []
        if not any(_agrees(values[k], number) for k in free) and len(pieces) == 1:
            rest.append((*pieces[0].span(), f"<sup>{number}</sup>"))
            continue
        # Znak odczytany jako cyfra lub cudzysłów jest pewniejszy niż miejsce, w którym OCR nic nie widział.
        ranked = sorted(free, key=lambda k: (not _agrees(values[k], number), values[k] is None, not marks[k][1]))
        if ranked and (marks[ranked[0]][1] or not re.search(rf'(?:["”»)\]][,.]?\s*|[^\W\d_]{{3}}){number}(?!\d)', plain)):
            chosen[ranked[0]] = number
    for k, mark in enumerate(marks):
        value, (start, end) = chosen.get(k, values[k]), mark.span()
        half = re.search(r"(?<=[^\W\d_])\d$", body[:start]) if k in chosen and not mark[1] else None
        if half and _agrees(int(half[0]), value):
            # Model odczytał tylko pierwszą cyfrę, a drugą wziął za klamrę.
            start -= 1
            end += body[end:end + 1] == "}" and "{" not in body
        rest.append((start, end, f"<sup>{value}</sup>" if value is not None else mark[1]))
    out, last = "", 0
    for start, end, text in sorted(rest):
        out += body[last:start] + text
        last = end
    return out + body[last:]


def settle_notes(pages):
    """Uzupełnij numery not i odsyłaczy na surowych stronach książki."""
    pages = _join_continued(pages)
    notes = _notes(pages)
    refs = [{int(m[1]) for m in MARKED.finditer(page) if m[1].isdigit()
             and not unit_power(page, m.start(), m[1])} for page in pages]
    _number_notes(notes, refs)
    queue, out = iter(notes), []
    for index, page in enumerate(pages):
        numbers = [n["number"] for n in notes if n["page"] == index and n["number"] is not None]

        def start(match):
            note = next(queue)
            return match[1] + (f"<sup>{note['number']}</sup> " if note["number"] is not None else "")

        page = NOTE_START.sub(start, page)
        # Cudzysłów otwierający stoi przy literze. Osobny to źle odczytany numer noty.
        page = re.sub(rf"""(<sup>\d+</sup> [{BOLD}{ITALIC}]*)["”'’*]\s+""", r"\1", page)
        split = re.search(SEP, page)
        cut = split.start() if split else len(page)
        # Zachowaj interpunkcję autora. Wyjątkiem jest podwójna interpunkcja przed końcem zdania.
        body = _settle_page(page[:cut], numbers)
        body = re.sub(r'(?<=["”»)\]]), +(?=<sup>\d+</sup>\.)', "", body)
        body = re.sub(r'(?<=\S) +(?=<sup>\d+</sup>(?:[\s.,;:!?)]|$))', "", body)
        out.append(body + _settle_page(page[cut:], []))
    return out
