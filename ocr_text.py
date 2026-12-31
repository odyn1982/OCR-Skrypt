"""Praca na edytowalnych fragmentach i rozdzielenie not od treści."""
import html
import re
import unicodedata

import ocr_kroj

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


def mask_code(md):
    """Ukryj wiersze kodu aż do zakończenia składu, także przed parserem not."""
    prefix = "\ue030"
    while prefix in md:
        prefix += "\ue030"
    saved, out = {}, []
    for line, normal in lines(md):
        if normal:
            out.append(line)
        else:
            token = f"{prefix}{len(saved)}\ue031"
            saved[token] = line.rstrip("\n")
            out.append(token + ("\n" if line.endswith("\n") else ""))

    def restore(text):
        seen = []
        def original(match):
            seen.append(match[0])
            return saved[match[0]]
        text = re.sub(prefix + r"\d+\ue031", original, text)
        if seen != list(saved):
            raise ValueError("Nie zachowano wszystkich wierszy kodu. Przerwano zapis.")
        return text
    return "".join(out), restore


def transform(md, edit):
    """Zachowuje podziały wierszy, składnię Markdown, zawartość kodu oraz krój pisma."""
    out, block = [], []
    edit = ocr_kroj.keep(edit)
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
    end = ocr_kroj.bare(left[-8:])
    a, b = end[-2:-1], ocr_kroj.bare(right[:8])[:1]
    if end.endswith('-') and (a.isalpha() and b.isalpha() or a.isdigit() and b.isdigit()):
        return ocr_kroj.join_broken(left, right, BREAK)
    return left + ' ' + right


MARKED = dict(a='ą', c='ć', e='ę', l='ł', n='ń', o='ó', s='ś', z='żź')


def _one_mark_short(word, known):
    """Czy wyraz jest w słowniku po przywróceniu jednego polskiego znaku (nasta-pią, czysto-sci)."""
    return any(known(word[:i] + mark + word[i + 1:]) for i, char in enumerate(word) for mark in MARKED.get(char, ''))


def resolve_breaks(text, valid=None):
    """Usuń dywizy przeniesienia, zachowaj łączniki, które wypadły na końcu wiersza."""
    known = valid or (lambda word: False)

    def decide(match):
        prefix, suffix = match.groups()
        whole, hyphenated = prefix + suffix, prefix + '-' + suffix
        if prefix[-1].isdigit() or (suffix[0].isupper() and not whole.isupper()):
            return hyphenated
        if hyphenated.lower() == "ping-pong":
            return hyphenated
        if prefix.lower() == "mikro" and known(suffix):
            return whole
        # Przymiotniki złożone (społeczno-ekonomiczny) słownik zna też w postaci sklejonej.
        compound = prefix.lower().endswith('o') and len(prefix) >= 4 and len(suffix) >= 5
        if known(whole) and not (compound and len(prefix) > 4 and len(suffix) > 5 and known(suffix)):
            return whole
        if suffix.lower() in {'i', 'a', 'lub', 'albo', 'oraz', 'czy'}:
            return prefix + '- ' + suffix
        # Nazwa własna w środku zdania (Anni-bale): łącznik miałby po sobie wielką literę.
        name = prefix[0].isupper() and suffix.islower() and re.search(r'[\w,] [\ue010-\ue018„(]*\Z', text[:match.start()])
        if not compound and (name or _one_mark_short(whole, known)):
            return whole
        if known(hyphenated) or (known(prefix) and known(suffix)):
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


def unit_power(body, start, number):
    """Wykładnik po wartości i jednostce nie jest miejscem na przypis."""
    return str(number) in {"2", "3"} and bool(re.search(
        r"(?i)\d[\s\u00a0]*(?:[kcdmnµμ]?m|mm|ft|in|yd)\s*$", ocr_kroj.bare(body[:start])))


def inject(body, number, uid, reserved=()):
    if not number:
        return body, False
    ref = note_link(uid, number)
    n = re.escape(number)
    tail = r"""(?=[.,;:!?\)\]\s"'”»]|$)"""
    candidates = [rf'<sup>\s*{n}\s*</sup>', rf'(?<=[^\W\d_][^\W\d_][^\W\d_]){n}' + tail,
                  r"""(?<=["”»'\)\]])[,.]?\s*""" + rf"(?P<digits>{n})" + tail]
    if len(number) == 2 and number.startswith("1") and number[1] not in reserved:
        # Rozstrzygnij pomyłkę l/I przed opcją brakującej jedynki.
        candidates += [r'(?<=[^\W\d_][^\W\d_][^\W\d_])[lI]' + number[1] + tail,
                       r'(?<=[^\W\d_][^\W\d_][^\W\d_])' + number[1] + tail,
                       r"""(?<=["”»'\)\]])""" + number[1] + tail]
    protected = [m.span() for m in LINK.finditer(body)]
    protected += [m.span() for m in PROTECTED.finditer(body) if not m[0].lower().startswith(('<sup>', '</sup>'))]
    for pattern in candidates:
        matches = [m for m in re.finditer(pattern, body)
                   if not any(a <= m.start() < b for a, b in protected)
                   and not unit_power(body, m.start(), number)]
        if len(matches) > 1:
            print(f"[UWAGA] Niejednoznaczny odsyłacz {number}. Sprawdź położenie przypisu.")
            return body, False
        if matches:
            match = matches[0]
            prefix = match[0][:-len(number)].rstrip() if "digits" in match.groupdict() else ""
            # Wyjątek OCR: przecinek po końcowym wielokropku i cudzysłowie przed samym numerem.
            if prefix == "," and not body[match.end():].strip() and re.search(r'(?:\.\.\.|…)["”»]$', body[:match.start()]):
                prefix = ""
            return body[:match.start()] + prefix + ref + body[match.end():], True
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
    end, start = ocr_kroj.bare(LINK.sub('', prev[-1])).rstrip(), ocr_kroj.bare(following[0])
    if (prev[-1].startswith(('#', '|', '<', '![', '**Tabela', '**Rys.')) or REVIEW.search(prev[-1])
            or end.endswith(('>', '.', '!', '?', ':', ';')) or end in ('↓', '↑', '↕')):
        return None
    broken = end.endswith('-') and end[-2:-1].isalpha() and start[0].isalpha()
    # Nazwa własna, cudzysłów lub „III Tajemnicy” na początku strony też może należeć do urwanego zdania.
    # Podpis i tytuł są krótkie.
    open_end = (len(end) > 100 and re.search(r'[a-ząćęłńóśźż,]$| [-–—]$', end) and not re.match(r'[-–—•*]\s|\d+[.)]\s', end)
                and re.match(r'[„"«(]?[^\W\d_]', start)
                and not re.match(r'\W?(?![IVXLC]+ [^\W\d_][a-ząćęłńóśźż])[^\W\d_a-ząćęłńóśźż]{2}', start))
    if not (broken or start[0].islower() or open_end):
        return None
    prev[-1] = resolve_breaks(join_word(prev[-1], following[0]), valid)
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
        if numbered and not re.match(r'(?i)(?:tom\b|zeszyt\b|moduł\b|rozdz|część|zadani|ćwicz|lekcj|temat|tabel|rys|punkt|etap|dzień)', title):
            return name(numbered[2] or numbered[3]), int(numbered[1] or numbered[4]) - index
        return name(title), None

    parts = [page.partition('\n\n') for page in pages]
    places = {}
    for index, (head, _, text) in enumerate(parts):
        if text and head.startswith('### '):
            places.setdefault(identity(head, index), []).append(index)
    drop = set()
    for (title, offset), found in places.items():
        # Jedna rosnąca seria może numerować rozdziały. Niezależnym potwierdzeniem
        # paginacji jest drugi, naprzemienny tytuł z tą samą numeracją.
        if offset is not None and not any(
                other != title and delta == offset and len(indices) >= 3
                and min(found) < max(indices) and min(indices) < max(found)
                for (other, delta), indices in places.items()):
            continue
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


def remove_page_numbers(pages):
    """
    Usuń numery stron, które zostały jako osobny akapit na początku lub końcu strony albo przy przypisach.
    Numerem jest liczba rosnąca razem ze stronami, na co najmniej trzech z nich. Zwraca strony i liczbę usunięć.
    """
    split = [re.split(r'\n\s*\n', page.strip()) for page in pages]
    places = {}
    for index, blocks in enumerate(split):
        if len(blocks) < 2:
            continue
        rule = next((k for k, block in enumerate(blocks) if re.match(SEP, block, flags=re.I)), len(blocks))
        for k in sorted({0, rule - 1, len(blocks) - 1} - {-1}):
            plain = ocr_kroj.bare(re.sub(r'<(?!hr)[^>]*>', '', blocks[k])).strip()
            number = re.fullmatch(r'(?:[-–—•*]\s*)?(\d{1,3})(?:\s*[-–—•*])?', plain)
            if number:
                places.setdefault(int(number[1]) - index, {}).setdefault(index, k)
    count = 0
    for found in places.values():
        if len(found) >= 3:
            for index, k in found.items():
                if split[index][k]:
                    split[index][k] = ''
                    count += 1
    if not count:
        return pages, 0
    return ['\n\n'.join(block for block in blocks if block) for blocks in split], count


# Litery, które OCR najczęściej myli. Porównanie pomija też wielkość liter, znaki diakrytyczne i odstępy.
LOOKALIKE = str.maketrans('ł1i0', 'lllo')
WEB = re.compile(r'(?i:https?:|www\.|@)|\w{2}\.[a-z]{2,4}(?:/|$)')
TOKEN = re.compile(r'<[^>]*>|[^\s<' + BREAK + r']+')
NUMBER_ONLY = re.compile(r'[\W_]*(\d{1,3})[\W_]*')


def _letters(text):
    plain = unicodedata.normalize('NFD', text.casefold())
    return ''.join(c for c in plain if c.isalnum()).translate(LOOKALIKE)


def _distance(a, b, limit):
    """Liczba różnych liter albo None, gdy przekracza limit lub różnią się cyfry."""
    if a == b:
        return 0
    if abs(len(a) - len(b)) > limit or re.findall('[2-9]', a) != re.findall('[2-9]', b):
        return None
    row = list(range(len(b) + 1))
    for i, left in enumerate(a, 1):
        last, row[0] = row[0], i
        for j, right in enumerate(b, 1):
            last, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, last + (left != right))
        if min(row) > limit:
            return None
    return row[-1] if row[-1] <= limit else None


def _find_phrase(text, phrase):
    """Miejsca, w których stoi szukany tekst. Każde to lista zakresów, bo mogą go dzielić znaczniki HTML."""
    target = [word for word in map(_letters, phrase.split()) if word]
    whole, web = ''.join(target), WEB.search(phrase)
    limit = len(whole) // 8 if web else sum(len(word) // 6 for word in target)

    def cost(words):
        joined = _distance(''.join(words), whole, limit if web else 0)
        if joined is not None or web or len(words) != len(target):
            return joined
        # Krótkie wyrazy muszą się zgadzać, inaczej „Rozdział II” uchodziłby za „Rozdział I”.
        parts = [_distance(a, b, len(b) // 6) for a, b in zip(words, target)]
        return None if None in parts else sum(parts)

    tokens = [(m.span(), '' if m[0].startswith('<') and m[0].endswith('>') else _letters(m[0]))
              for m in TOKEN.finditer(text)]
    candidates = []
    for i, (_, first) in enumerate(tokens):
        words = []
        for j in range(i, len(tokens) if first else i):
            if not tokens[j][1]:
                continue
            words.append(tokens[j][1])
            size = sum(map(len, words))
            if size > len(whole) + limit:
                break
            if size >= len(whole) - limit and (value := cost(words)) is not None:
                candidates.append((value, j - i, i, j))
    rows = re.finditer(r'(?is)<tr\b.*?</tr>', text) if web else ()
    hits = [hit for row in rows for hit in _split_in_cells(text, row.span(), whole, limit)]
    used = {k for hit in hits for a, b in hit for k, ((start, end), _) in enumerate(tokens) if a < end and start < b}
    for _, _, i, j in sorted(candidates):
        if used.isdisjoint(range(i, j + 1)):
            used.update(range(i, j + 1))
            runs = []
            for k in range(i, j + 1):
                (start, end), _ = tokens[k]
                if text[start] == '<' and text[end - 1] == '>':
                    runs.append(None)
                elif runs and runs[-1]:
                    runs[-1] = runs[-1][0], end
                else:
                    runs.append((start, end))
            hits.append([run for run in runs if run])
    return sorted(hits)


def _split_in_cells(text, span, whole, limit):
    """Adres przecięty granicą kolumn: osobny wiersz w jednej komórce i dalszy ciąg w następnej."""
    cells = [[(m.span(), _letters(m[0])) for m in re.compile(r'[^<>]*[^<>\s]').finditer(text, *cell.span(1))
              if text[m.start() - 1] == '>' and len(_letters(m[0])) > 2]
             for cell in re.compile(r'(?is)<t[dh]\b[^>]*(>.*?)</t[dh]>').finditer(text, *span)]
    for left, right in zip(cells, cells[1:]):
        # Przecięte litery model czyta gorzej, za to każda część musi pasować do swojej połowy adresu.
        pairs = [(da + db, first, second) for first, a in left for second, b in right
                 if abs(len(a + b) - len(whole)) <= len(whole) // 4
                 and _distance(a, whole, limit) is None and _distance(b, whole, limit) is None
                 for cut in range(1, len(whole))
                 if (da := _distance(a, whole[:cut], (len(a) + 2) // 3)) is not None
                 and (db := _distance(b, whole[cut:], (len(b) + 2) // 3)) is not None]
        if pairs:
            yield list(min(pairs)[1:])


def _cut(text, hits):
    for start, end in sorted((run for hit in hits for run in hit), reverse=True):
        left, right = text[:start], text[end:]
        spaced = left[-1:] in (' ', '\n', '\t', BREAK) and right[:1] in (' ', '\n', '\t', BREAK)
        newline = left[-1:] == right[:1] == '\n'
        left, right = left.rstrip(' \n\t' + BREAK), right.lstrip(' \n\t' + BREAK)
        if spaced and left and right:
            text = left + '\n' + right if newline else join_word(left, right)
        else:
            if re.search(r'<t[dh]\b[^>]*>$', left):
                right = re.sub(r'^<br\s*/?>', '', right)
            elif re.match(r'<(?:br|/t[dh])\b', right):
                left = re.sub(r'<br\s*/?>$', '', left)
            text = left + right
    return text


def _blank(block):
    """Blok bez treści. Zachowaj liczby, tabele, kreski i ilustracje."""
    if re.search(r'(?i)<(?:img|t\w+|hr|svg)\b|!\[|^\|', block):
        return False
    return not any(c.isalnum() for c in re.sub(r'<[^>]*>', '', block))


def _numbered_stamps(places):
    """Dopisek z paginą wymaga drugiej zgodnej strony i śladu podziału typograficznego."""
    groups = {}
    for i, (blocks, found) in enumerate(places):
        for j, hits in enumerate(found):
            if j not in (0, len(blocks) - 1) or len(hits) != 1:
                continue
            block = blocks[j]
            rest = _cut(block, [hits[0][0]])
            number = NUMBER_ONLY.fullmatch(rest)
            if number and not rest.endswith("."):
                groups.setdefault(int(number[1]) - i, []).append(
                    (i, j, bool(re.search(r'^#{1,6}\s|[—–]', block))))
    return {(i, j) for group in groups.values()
            if len({x[0] for x in group}) >= 2 and any(x[2] for x in group)
            for i, j, _ in group}


def check_phrases(phrases):
    for phrase in phrases:
        if not _letters(phrase):
            raise ValueError(f"Tekst do usunięcia musi zawierać litery lub cyfry. Podano „{phrase}”.")


def remove_repeated(pages, phrases, valid=None):
    """
    Usuń wskazane teksty, które powtarzają się na stronach. Adres internetowy znika z każdego miejsca.
    Inny tekst może być też treścią zdania, dlatego znika jako osobny wiersz (także z numerem strony)
    albo gdy zaczyna lub kończy co najmniej trzy strony. Zwraca strony i dla każdego tekstu
    liczbę usuniętych miejsc na kolejnych stronach.
    """
    check_phrases(phrases)
    pages, counts = list(pages), []
    for phrase in phrases:
        web, places, starts, ends = WEB.search(phrase), [], 0, 0
        for page in pages:
            blocks = [block for block in re.split(r'\n\s*\n', page.strip()) if block]
            found = [[(hit, not _letters(block[:hit[0][0]]), not _letters(block[hit[-1][1]:]))
                      for hit in _find_phrase(block, phrase)
                      if not any(m.start() < hit[-1][1] and hit[0][0] < m.end()
                                 for m in REVIEW.finditer(block))] for block in blocks]
            starts += bool(found) and any(first for _, first, _ in found[0])
            ends += bool(found) and any(last for _, _, last in found[-1])
            places.append((blocks, found))
        numbered = _numbered_stamps(places)
        counts.append([0] * len(pages))
        for index, (blocks, found) in enumerate(places):
            kept, joint = [], False
            for number, (block, hits) in enumerate(zip(blocks, found)):
                chosen = [(hit, first, last) for hit, first, last in hits
                          if web or (index, number) in numbered or _blank(_cut(block, [hit]))
                          or first and number == 0 and starts >= 3 or last and number == len(blocks) - 1 and ends >= 3]
                counts[-1][index] += len(chosen)
                text = _cut(block, [hit for hit, _, _ in chosen]) if chosen else block
                joint = joint or any(first for _, first, _ in chosen)
                if chosen and ((index, number) in numbered or _blank(text)):
                    joint = True
                    continue
                # Tekst stojący w poprzek zdania rozdzielił je na dwa akapity.
                whole = continue_paragraph(kept[-1], text, valid) if joint and kept else None
                if whole:
                    kept[-1] = whole[0]
                else:
                    kept.append(text)
                joint = any(last for _, _, last in chosen)
            # Kreska nad notami, z których nic nie zostało, traci sens.
            if kept and kept != blocks and re.fullmatch(SEP, kept[-1], flags=re.I):
                kept.pop()
            if counts[-1][index]:
                pages[index] = '\n\n'.join(kept)
    return pages, counts
