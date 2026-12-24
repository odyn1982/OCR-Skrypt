"""Praca na edytowalnych fragmentach i rozdzielenie not od treści."""
import html
import re

FENCE = re.compile(r'^ {0,3}([~' + chr(96) + r']{3,})')
PROTECTED = re.compile(
    r'(?is)<(code|svg|pre|script|style|math)\b[^>]*>.*?</\1\s*>'
    r'|<!--.*?-->|<[^>]+>|(?P<ticks>\x60+).*?(?P=ticks)'
    r'|\$\$.+?\$\$|\$(?=\S)[^$\n]*?(?<=\S)\$(?!\w)|\\\(.+?\\\)|\\\[.+?\\\]'
    r'|(?<=\])\((?:[^()\n]|\([^()\n]*\))*\)'
    r'|(?:https?://|mailto:)\S+|[\w.+-]+@[\w.-]+\.\w+|&(?:#x?\w+|\w+);'
)
SEP = r'<hr\s+class="footnote-sep"\s*/?>'
END = re.compile(r'(?m)^##[ \t]+Przypisy[ \t]*$')
HEADING = re.compile(r'(?m)^(#{1,6})[ \t]+\S.*$')
SECTION = re.compile(r'(?is)(?:' + SEP + r'\s*)?<section\s+class="footnotes-sec"[^>]*>(.*?)</section>')
MARK = re.compile(r'<!--ocr-notes:([\d,]+)-->')
NOTE = re.compile(r'(?is)<(?P<tag>div|li|p)\b(?P<attrs>[^>]*)>(?P<body>.*?)</(?P=tag)>')
# Miejsca, w których OCR nie odczytał widocznej treści. Czytelnik porównuje je ze skanem.
REVIEW = re.compile(r'\[(?:Strona \d+|Tabela) wymaga sprawdzenia na skanie\]|\[komórka do sprawdzenia\]')
LINK = re.compile(r'(?is)<a\s+class="fn-ref"[^>]*>.*?</a>')


def review_note(page_no):
    return f"[Strona {page_no} wymaga sprawdzenia na skanie]"


def lines(text):
    fence = None
    in_table = False
    for line in text.splitlines(keepends=True):
        match = FENCE.match(line)
        if fence:
            if re.fullmatch(r' {0,3}' + re.escape(fence[0]) + '{' + str(len(fence)) + r',}\s*', line):
                fence = None
            yield line, False
        elif match:
            fence = match[1]
            yield line, False
        else:
            # Wygenerowane komórki <td>/<th> mają cztery spacje wcięcia.
            # Jedynie wewnątrz tabeli jest to układ HTML, nie blok kodu Markdown.
            if re.match(r'^ {0,3}<table(?:\s|>)', line, re.I):
                in_table = True
            yield line, in_table or not line.startswith(('    ', '\t'))
            if in_table and re.search(r'</table\s*>', line, re.I):
                in_table = False


def transform(md, edit):
    """Zachowuje podziały wierszy, składnię Markdown i zawartość kodu."""
    out, block = [], []
    def flush():
        s = ''.join(block)
        block.clear()
        pos = 0
        for match in PROTECTED.finditer(s):
            out.append(edit(s[pos:match.start()]))
            out.append(match[0])
            pos = match.end()
        out.append(edit(s[pos:]))
    for line, plain in lines(md):
        if not plain or re.match(r'^\s*(?:\|[\s:\-|]+\|\s*$|\[[^\]]+\]:\s)', line):
            flush()
            out.append(line)
        else:
            block.append(line)
    flush()
    return ''.join(out)


# Miękki dywiz za łącznikiem oznacza koniec wiersza lub strony. Surowa strona nie zna słownika,
# więc o sklejeniu decyduje dopiero resolve_breaks przy składaniu książki.
BREAK = '\u00ad'
BROKEN = re.compile(r'(\w+)-' + BREAK + r'(\w+)')


def join_word(left, right):
    """Połącz dwa wiersze. Przy dywizie na końcu wiersza zapamiętaj miejsce podziału."""
    a, b = left[-2:-1], right[:1]
    if left.endswith('-') and (a.isalpha() and b.isalpha() or a.isdigit() and b.isdigit()):
        return left + BREAK + right
    return left + ' ' + right


def resolve_breaks(text, valid=None):
    """Usuń dywizy przeniesienia, zachowaj łączniki, które wypadły na końcu wiersza."""
    known = valid or (lambda word: False)

    def decide(match):
        prefix, suffix = match.groups()
        whole, hyphenated = prefix + suffix, prefix + '-' + suffix
        if prefix[-1].isdigit() or (suffix[0].isupper() and not whole.isupper()):
            return hyphenated
        # Przymiotniki złożone (społeczno-ekonomiczny) słownik zna też w postaci sklejonej.
        compound = prefix.lower().endswith('o') and len(prefix) >= 4 and len(suffix) >= 5
        if known(whole) and not (compound and len(prefix) > 4 and len(suffix) > 5 and known(suffix)):
            return whole
        if suffix.lower() in {'i', 'a', 'lub', 'albo', 'oraz', 'czy'}:
            return prefix + '- ' + suffix
        if known(prefix) and known(suffix):
            return hyphenated
        adjective = not valid or any(known(prefix[:-1] + end) for end in 'yi')
        return hyphenated if compound and adjective else whole

    while BROKEN.search(text):
        text = BROKEN.sub(decide, text)
    return text.replace(BREAK, '')


def strip_links(text):
    prev = None
    while prev != text:
        prev = text
        text = re.sub(r'(?is)<a\s+class="fn-ref"[^>]*>(.*?)</a>', r'\1', text)
    return re.sub(r'(?is)\s*<a\s+class="fn-back"[^>]*>.*?</a>', '', text)


def note_entries(text):
    """Numer, treść oraz identyfikator noty z wcześniejszego przebiegu, jeśli go miała."""
    notes = []
    def plain(s):
        for part in re.split(r'\n\s*\n', s.strip()):
            if part:
                m = re.match(r'(?s)^(\d{1,3})[.)]?\s+(.+)$', part)
                notes.append((m[1], html.escape(m[2]), None) if m else ('', html.escape(part), None))
    cursor = 0
    for m in NOTE.finditer(text):
        plain(text[cursor:m.start()])
        cursor = m.end()
        body = strip_links(m['body']).strip()
        numbered = re.search(r'(?:value="|class="fn-num">)(\d{1,3})', m[0])
        aside = re.search(r'(?is)<aside\b([^>]*)>(.*?)</aside>', body)
        if aside:
            uid = re.search(r'\bid="fn-(\w+)"', aside[1])
            notes.append((numbered[1] if numbered else '', aside[2].strip(), uid and uid[1]))
        else:
            num = re.match(r'(?is)^(?:<sup>\s*(\d{1,3})\s*</sup>\s*|(\d{1,3})[.)]?\s+)(.+)$', body)
            notes.append(((num[1] or num[2]), num[3], None) if num else ('', body, None))
    plain(text[cursor:])
    return notes


def parse_notes(text):
    return [(number, content) for number, content, _ in note_entries(text)]


def note_link(uid, number):
    return f'<a class="fn-ref" id="fnref-{uid}" href="#fn-{uid}"><sup>{number}</sup></a>'


def inject(body, number, uid, reserved=()):
    if not number:
        return body, False
    ref = note_link(uid, number)
    n = re.escape(number)
    tail = r"""(?=[.,;:!?\)\]\s"'”»]|$)"""
    candidates = [rf'<sup>\s*{n}\s*</sup>', rf'(?<=[^\W\d_][^\W\d_][^\W\d_]){n}' + tail,
                  r"""(?<=["”»'\)\]])\s*""" + n + tail]
    if len(number) == 2 and number.startswith("1") and number[1] not in reserved:
        # Rozstrzygnij pomyłkę l/I przed opcją brakującej jedynki.
        candidates += [r'(?<=[^\W\d_][^\W\d_][^\W\d_])[lI]' + number[1] + tail,
                       r'(?<=[^\W\d_][^\W\d_][^\W\d_])' + number[1] + tail,
                       r"""(?<=["”»'\)\]])""" + number[1] + tail]
    protected = [m.span() for m in LINK.finditer(body)]
    protected += [m.span() for m in PROTECTED.finditer(body) if not m[0].lower().startswith(('<sup>', '</sup>'))]
    for pattern in candidates:
        for m in re.finditer(pattern, body):
            if not any(a <= m.start() < b for a,b in protected):
                return body[:m.start()] + ref + body[m.end():], True
    return body, False


def split_page(page):
    """Każdy zamknięty blok ma własny poprzedzający tekst. Nie pochłania kolejnego."""
    matches = list(SECTION.finditer(page))
    cursor = 0
    for m in matches:
        body = page[cursor:m.start()].strip()
        cursor = m.end()
        notes = note_entries(m[1])
        end = END.search(body)
        if end and not body[end.end():].strip():
            body = body[:end.start()].strip()
            marks = list(MARK.finditer(body))
            if marks:
                groups = [[int(v) for v in x[1].split(',')] for x in marks]
                if [i for g in groups for i in g] == list(range(1, len(notes)+1)):
                    begin = 0
                    for marker, group in zip(marks, groups):
                        yield body[begin:marker.start()].strip(), [notes[i-1] for i in group]
                        begin = marker.end()
                    if body[begin:].strip():
                        yield body[begin:].strip(), []
                    continue
        yield body, notes
    rest = page[cursor:].strip()
    if not rest:
        return
    split = re.search(SEP, rest, flags=re.I) or END.search(rest)
    if split and rest[split.end():].strip():
        raw = rest[split.end():].strip()
        # Sekcja not kończy się na następnym rozdziale, ale nie na podtytule dzielącym same noty.
        chapter = next((h for h in HEADING.finditer(raw) if len(h[1]) < 3
                        or not re.match(r'\s*(?:<sup>\s*)?\d{1,3}[.)<\s]', raw[h.end():])), None)
        if chapter:
            yield from split_page(rest[:split.end()] + '\n\n' + raw[:chapter.start()])
            yield from split_page(raw[chapter.start():])
            return
        # Starsze akapity p.footnote kończą się przed następnym tekstem.
        tagged = re.match(r'(?is)(?:<p\s+class="footnote"[^>]*>.*?</p>\s*)+', raw)
        if tagged:
            yield rest[:split.start()].strip(), note_entries(tagged[0])
            yield from split_page(raw[tagged.end():])
        elif re.search(SEP, raw, flags=re.I):
            print("[UWAGA] Niejednoznaczne granice przypisów. Zachowano oryginał.")
            yield rest, []
        else:
            yield rest[:split.start()].strip(), note_entries(raw)
    else:
        yield rest, []


def link_notes(pages, mode="bottom"):
    """
    Połącz noty z odsyłaczami osobno dla każdej strony. Zwraca tyle stron, ile otrzymano,
    a w trybie „end” dodatkową, ostatnią stronę ze wszystkimi notami.
    """
    parts = [(index, [body, notes]) for index, page in enumerate(pages) for body, notes in split_page(page)]
    segments = [segment for _, segment in parts]
    uids, found = {}, set()
    for k, (_, notes) in enumerate(segments):
        for i in range(len(notes)):
            uids[k, i] = len(uids) + 1
    # Przy ponownej korekcie odsyłacz może stać o akapit wcześniej niż strona z jego notą.
    # Najpierw odtwórz znane pary, dopiero potem dopasowuj same numery.
    ready = {}
    for k, (_, notes) in enumerate(segments):
        for i, (number, _, old) in enumerate(notes):
            if not (number and old):
                continue
            pattern = rf'(?is)<a\s+class="fn-ref"[^>]*href="#fn-{re.escape(old)}"[^>]*>.*?</a>'
            for segment in reversed(segments[:k + 1]):
                hit = re.search(pattern, segment[0])
                if hit:
                    token = f'\ue000{uids[k, i]}\ue001'
                    ready[token] = note_link(uids[k, i], number)
                    segment[0] = segment[0][:hit.start()] + token + segment[0][hit.end():]
                    found.add((k, i))
                    break
    chunks, collected = [[] for _ in pages], []
    for k, (index, (body, notes)) in enumerate(parts):
        if not notes:
            if body:
                chunks[index].append(body)
            continue
        body = strip_links(body)
        reserved = {n for n, _, _ in notes}
        rendered, ids = [], []
        for i, (number, content, _) in enumerate(notes):
            uid = uids[k, i]
            ids.append(str(uid))
            if (k, i) not in found:
                body, ok = inject(body, number, uid, reserved)
                if ok:
                    found.add((k, i))
            back = (f' <a class="fn-back" href="#fnref-{uid}" title="Powrót do tekstu">&#8617;</a>'
                    if (k, i) in found else '')
            label = f'<span class="fn-num">{number}.</span> ' if number else ''
            cls = 'fn-entry' if number else 'fn-entry fn-unnumbered'
            rendered.append(f'  <div class="{cls}">{label}<aside class="footnote-body" id="fn-{uid}">'
                            f'{content}</aside>{back}</div>')
        if body:
            chunks[index].append(body)
        if mode == "end":
            chunks[index].append('<!--ocr-notes:' + ','.join(ids) + '-->')
            collected.extend(rendered)
        else:
            chunks[index].append('<hr class="footnote-sep"/>\n\n<section class="footnotes-sec">\n'
                                 + '\n'.join(rendered) + '\n</section>')
    linked = ['\n\n'.join(chunk) for chunk in chunks]
    for token, link in ready.items():
        linked = [page.replace(token, link) for page in linked]
    if collected:
        linked.append('## Przypisy\n\n<section class="footnotes-sec">\n' + '\n'.join(collected) + '\n</section>')
    return linked, len(found)


def join_pages(pages):
    return '\n\n'.join(page for page in pages if page) + '\n'


def footnotes(pages, mode="bottom"):
    linked, count = link_notes(pages, mode)
    return join_pages(linked), count


# Noty zamykające stronę: komplet sekcji w trybie „bottom” albo znaczniki w trybie „end”.
TAIL = re.compile(r'(?is)(?:\s*(?:' + SEP + r'\s*<section\s+class="footnotes-sec">(?:(?!</section>).)*</section>'
                  r'|<!--ocr-notes:[\d,]+-->))+\s*$')


def continue_paragraph(before, after, valid=None):
    """
    Jeśli ostatni akapit pierwszego tekstu urywa się w pół zdania, a drugi tekst zaczyna się jego
    dalszym ciągiem, zwróć tekst z domkniętym akapitem i resztę drugiego. Inaczej None.
    """
    prev = [b.strip() for b in re.split(r'\n\s*\n', before) if b.strip()]
    following = [b.strip() for b in re.split(r'\n\s*\n', after) if b.strip()]
    if not prev or not following:
        return None
    end, start = LINK.sub('', prev[-1]).rstrip(), following[0]
    if (prev[-1].startswith(('#', '|', '<', '![', '**Tabela', '**Rys.')) or REVIEW.search(prev[-1])
            or end.endswith(('>', '.', '!', '?', ':', ';')) or end in ('↓', '↑', '↕')):
        return None
    broken = end.endswith('-') and end[-2:-1].isalpha() and start[0].isalpha()
    if not (broken or start[0].islower()):
        return None
    prev[-1] = resolve_breaks(join_word(prev[-1], start), valid)
    return '\n\n'.join(prev), '\n\n'.join(following[1:])


def remove_running_heads(pages):
    """
    Usuń powtórzenia żywej paginy, zostaw jej pierwsze wystąpienie. Pagina to ten sam tytuł na początku
    co najmniej trzech stron: na połowie wszystkich albo w odstępach do czterech stron. Może zawierać
    numer strony, jeśli rośnie razem ze stronami.
    """
    def name(title):
        return re.sub(r'[\W_]+', ' ', title).strip().casefold()

    def identity(head, index):
        title = head.lstrip('#').strip()
        numbered = re.fullmatch(r'(\d{1,3})\s+(\D+)|(\D+?)\s+(\d{1,3})', title)
        # „Zadanie 1”, „Zadanie 2” na kolejnych stronach to nagłówki, nie numery stron.
        if numbered and not re.match(r'(?i)(?:rozdz|część|zadani|ćwicz|lekcj|temat|tabel|rys|punkt|etap|dzień)', title):
            return name(numbered[2] or numbered[3]), int(numbered[1] or numbered[4]) - index
        return name(title), None

    parts = [page.partition('\n\n') for page in pages]
    places = {}
    for index, (head, _, text) in enumerate(parts):
        if text and head.startswith('### '):
            places.setdefault(identity(head, index), []).append(index)
    drop = set()
    for (title, _), found in places.items():
        if len(found) < 3:
            continue
        if len(found) * 2 >= len(pages):
            drop.update(found[1:])
            continue
        series = [[found[0]]]
        for index in found[1:]:
            if index - series[-1][-1] > 4:
                series.append([])
            series[-1].append(index)
        for run in series:
            if len(run) >= 3:
                # Właściwy nagłówek rozdziału mógł już wystąpić tuż przed pierwszą paginą.
                before = '\n'.join(pages[max(0, run[0] - 4):run[0]])
                known = any(name(h[0].lstrip('#')) == title for h in HEADING.finditer(before))
                drop.update(run if known else run[1:])
    return [parts[i][2] if i in drop else page for i, page in enumerate(pages)]
