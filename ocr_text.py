"""Praca na edytowalnych fragmentach i rozdzielenie not od treści."""
import html
import re

FENCE = re.compile(r'^ {0,3}([~' + chr(96) + r']{3,})')
PROTECTED = re.compile(
    r'(?is)<(code|svg|pre|script|style|math)\b[^>]*>.*?</\1\s*>'
    r'|<!--.*?-->|<[^>]+>|(?P<ticks>\x60+).*?(?P=ticks)'
    r'|(?<=\])\((?:[^()\n]|\([^()\n]*\))*\)'
    r'|(?:https?://|mailto:)\S+|[\w.+-]+@[\w.-]+\.\w+|&(?:#x?\w+|\w+);'
)
SEP = r'<hr\s+class="footnote-sep"\s*/?>'
END = re.compile(r'(?m)^##[ \t]+Przypisy[ \t]*$')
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


def join_word(left, right, valid=None):
    """Sprawdź połączenie po obu stronach łamania wiersza."""
    if not (left.endswith('-') and len(left) > 1 and left[-2].isalpha() and right and right[0].islower()):
        return left + ' ' + right
    a = re.search(r'([\w]+)-$', left)
    b = re.match(r'\w+', right)
    if a and b:
        prefix, suffix = a[1], b[0]
        if valid and valid(prefix + '-' + suffix):
            return left + right
        if valid and valid(prefix + suffix):
            return left[:-1] + right
        # Wieloczłonowe przymiotniki oraz nazwy własne.
        if prefix.lower().endswith('o') or prefix[0].isupper() or valid:
            return left + right
    return left[:-1] + right


def strip_links(text):
    prev = None
    while prev != text:
        prev = text
        text = re.sub(r'(?is)<a\s+class="fn-ref"[^>]*>(.*?)</a>', r'\1', text)
    return re.sub(r'(?is)\s*<a\s+class="fn-back"[^>]*>.*?</a>', '', text)


def parse_notes(text):
    notes = []
    def plain(s):
        for part in re.split(r'\n\s*\n', s.strip()):
            if part:
                m = re.match(r'(?s)^(\d{1,3})[.)]?\s+(.+)$', part)
                notes.append((m[1], html.escape(m[2])) if m else ('', html.escape(part)))
    cursor = 0
    for m in NOTE.finditer(text):
        plain(text[cursor:m.start()])
        cursor = m.end()
        body = strip_links(m['body']).strip()
        numbered = re.search(r'(?:value="|class="fn-num">)(\d{1,3})', m[0])
        aside = re.search(r'(?is)<aside\b[^>]*>(.*?)</aside>', body)
        if aside:
            notes.append((numbered[1] if numbered else '', aside[1].strip()))
        else:
            num = re.match(r'(?is)^(?:<sup>\s*(\d{1,3})\s*</sup>\s*|(\d{1,3})[.)]?\s+)(.+)$', body)
            notes.append(((num[1] or num[2]), num[3]) if num else ('', body))
    plain(text[cursor:])
    return notes


def inject(body, number, uid, reserved=()):
    if not number:
        return body, False
    ref = f'<a class="fn-ref" id="fnref-{uid}" href="#fn-{uid}"><sup>{number}</sup></a>'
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
        notes = parse_notes(m[1])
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
        # Starsze akapity p.footnote kończą się przed następnym tekstem.
        tagged = re.match(r'(?is)(?:<p\s+class="footnote"[^>]*>.*?</p>\s*)+', raw)
        if tagged:
            yield rest[:split.start()].strip(), parse_notes(tagged[0])
            yield from split_page(raw[tagged.end():])
        elif re.search(SEP, raw, flags=re.I):
            print("[UWAGA] Niejednoznaczne granice przypisów. Zachowano oryginał.")
            yield rest, []
        else:
            yield rest[:split.start()].strip(), parse_notes(raw)
    else:
        yield rest, []


def footnotes(pages, mode="bottom"):
    chunks, collected = [], []
    uid = linked = 0
    for page in pages:
        for body, notes in split_page(page):
            if not notes:
                if body:
                    chunks.append(body)
                continue
            body = strip_links(body)
            reserved = {n for n, _ in notes}
            rendered, ids = [], []
            for number, content in notes:
                uid += 1
                ids.append(str(uid))
                body, ok = inject(body, number, uid, reserved)
                linked += int(ok)
                back = (f' <a class="fn-back" href="#fnref-{uid}" title="Powrót do tekstu">&#8617;</a>'
                        if ok else '')
                label = f'<span class="fn-num">{number}.</span> ' if number else ''
                cls = 'fn-entry' if number else 'fn-entry fn-unnumbered'
                rendered.append(f'  <div class="{cls}">{label}<aside class="footnote-body" id="fn-{uid}">'
                                f'{content}</aside>{back}</div>')
            if body:
                chunks.append(body)
            if mode == "end":
                chunks.append('<!--ocr-notes:' + ','.join(ids) + '-->')
                collected.extend(rendered)
            else:
                chunks.append('<hr class="footnote-sep"/>\n\n<section class="footnotes-sec">\n'
                              + '\n'.join(rendered) + '\n</section>')
    if collected:
        chunks.append('## Przypisy\n\n<section class="footnotes-sec">\n' + '\n'.join(collected) + '\n</section>')
    return '\n\n'.join(chunks) + '\n', linked


def remove_running_heads(pages):
    """Usuwaj tylko powtarzalne, samodzielne tytuły z co najmniej trzech stron."""
    from collections import Counter
    parts = [p.partition("\n\n") for p in pages]
    counts = Counter(head for head, _, text in parts if text and head.startswith("### "))
    seen = set()
    result = []
    for page, (head, _, text) in zip(pages, parts):
        if text and head in seen and counts[head] >= 3 and counts[head] * 2 >= len(pages):
            result.append(text)
        else:
            result.append(page)
        seen.add(head)
    return result
