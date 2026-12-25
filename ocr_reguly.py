"""Reguły typografii i łączenie akapitów przerwanych końcem strony."""
import re

import ocr_text
from ocr_slowa import BRACKET_PREFIXES, OCR_DISAMBIG_EXACT, SEPARATE_WORDS, ZE_CLAUSE_NEXT_WORDS

_RE_COMMA_ZE = re.compile(
    r"(,\s+)ze(\s+(?:" + "|".join(ZE_CLAUSE_NEXT_WORDS) + r")\b)",
    flags=re.IGNORECASE,
)


_RE_TEPIEJ_CTX = re.compile(r"\b([Ww]\s+)tępiej(\s+pracując)", flags=0)


# Krótkie słowo przyklejone do długiego wyrazu (wyłączniedla).
GLUED = re.compile(r"\b([^\W\d_]{5,}?)(dla|przez|przed|przy|oraz|jest|się|lecz|gdy|jako|też|już)\b")
# Mała polska litera między wersalikami (NABOŻEńSTWO).
SMALL_INSIDE_CAPS = re.compile(r"\b[A-ZĄĆĘŁŃÓŚŹŻ]+(?:[ąćęłńóśźż]+[A-ZĄĆĘŁŃÓŚŹŻ]+)+\b")
RULERS = ("Paw[eł]|Pius|Jan|Leon|Benedykt|Grzegorz|Klemens|Innocent|Urban|Juliusz|Piotr|Karol|Ludwik|Henryk|Fryderyk|"
          "Zygmunt|Bolesław|Mieszk|Kazimierz|Władysław|August|Aleksand|Mikołaj|Napoleon|Wilhelm|Franciszk|Franciszek|"
          "Elżbie|Katarzyn|Filip|Jerz|Edward|Ryszard|Stefan")
NUMBERED = "częś|cz\\.|tajemnic|tom|rozdzia|wojn|stop|klas|sob[oó]r|edycj|wydani|akt|ksi[ęą]g|Rzecz|RP\\b|w\\.|wiek"


def _fix_roman(text):
    """Liczba rzymska, w której część kresek model przeczytał jako cyfrę 1 albo rozsunął."""
    def strokes(match):
        value = re.sub(r"[ \t]", "", match[0]).replace("1", "I")
        return value if len(value) <= 3 else match[0]

    def mixed(match):
        value = match[0].replace("1", "I")
        roman = re.fullmatch(r"X{0,3}(?:IX|IV|V?I{0,3})", value)
        return value if roman and len(re.findall("[IVX]", match[0])) > 1 else match[0]

    text = re.sub(r"\b(?=[IVX1]*1)[IVX1]{3,}\b", mixed, text)
    text = re.sub(r"\bI I I\b", "III", text)
    text = re.sub(rf"\bI[I1]*(?: [I1]+)+(?= (?:{NUMBERED}))", strokes, text)
    return re.sub(rf"(?<!\w)((?:{RULERS})\w* )((?=[1 ]*I)[I1]+(?: [I1]+)+)(?!\w)",
                  lambda m: m[1] + strokes(re.match(".*", m[2])), text)


def _bracket_inside_word(match, valid=None) -> bool:
    """Nawias nalezacy do wyrazu: (nie)pewnosc, zrobil(a)by. Po zwyklym nawiasie brakuje spacji."""
    before, bracket, following = match.groups()
    inner = bracket[1:-1]
    if not inner.isalpha() or not following.isalpha():
        return False
    if before:
        return len(inner) <= 3 and inner.islower()
    if inner.lower() in BRACKET_PREFIXES:
        return True
    rest = re.match(r"\w+", match.string[match.start(3):])[0]
    return bool(valid and valid(inner + rest))


def _heuristic_clean_text_chunk(text: str, is_valid_word_fn=None) -> tuple[str, int]:
    """
    Przetwarzanie heurystyczne jednego fragmentu tekstu (poza znacznikami HTML/SVG):
      1) Usuwa podwojne/wielokrotne spacje i tabulatory.
      2) Naprawia spacje przy interpunkcji (brak spacji przed ,.;:!?)], spacja po ,;:)).
      3) Naprawia bledne dywizy w srodku zdania (np. natomiast-jest -> natomiast jest)
         oraz zamienia wtracone " - " na polpauze " – ".
      4) Zamienia proste pary cudzyslowow na polskie „...” oraz domyka urwane otwarcia typu
         (niepewnego marketingu") -> („niepewnego marketingu”).
      5) Stosuje bezpieczna korekte kontekstowa (", ze już" -> ", że już", "tepiej" -> "lepiej").
    """
    orig = text
    changes = 0

    # Wciecie pozycji listy zagniezdzonej jest skladnia Markdown.
    indent = re.match(r"[ \t]{2,}(?=(?:[-*+]|\d{1,3}[.)])[ \t])", text)
    indent = indent[0] if indent else ""
    s = re.sub(r"[ \t]{2,}", " ", text[len(indent):])
    s = re.sub(r"[ \t]+\n", "\n", s)

    # Podwojny przecinek przed cytatem (,,tekst" / ,,tekst”) -> polski cudzyslow „tekst” (PRZED regulami przecinkow!)
    s = re.sub(r',,([^"”\n]{1,140}?)[”"]', r"„\1”", s)

    s = re.sub(r"[ \t]+([,;:\!\?\)\]”])", r"\1", s)
    s = re.sub(r"[ \t]+\.(?!\.)", ".", s)
    s = re.sub(r"([\(\[„])[ \t]+", r"\1", s)
    # Zgubiona kropka wielokropka.
    s = re.sub(r"(?<=[^\W\d_])\.\.(?=[\s)\]”\"]|$)|(?<=[(\[])\.\.(?=[)\]])", "...", s)
    s = SMALL_INSIDE_CAPS.sub(lambda m: m[0].upper(), s)
    s = _fix_roman(s)
    # Cudzyslow drugiego stopnia wystepuje w dwoch ukladach: «tekst» oraz »tekst«.
    s = re.sub(r"«[ \t]*([^«»\n]+?)[ \t]*»|(?<![^\s(„])»[ \t]*([^«»\n]+?)[ \t]*«(?!\w)",
               lambda m: f"«{m[1]}»" if m[1] else f"»{m[2]}«", s)
    s = re.sub(r"([,;])([A-ZĄĆĘŁŃÓŚŹŻa-ząćęłńóśźż„])", r"\1 \2", s)
    s = re.sub(r"(\w*)(\([^()\n]*\)|\))([A-ZĄĆĘŁŃÓŚŹŻa-ząćęłńóśźż„])",
               lambda m: m[0] if _bracket_inside_word(m, is_valid_word_fn) else f"{m[1]}{m[2]} {m[3]}", s)

    s = re.sub(r"(?<=[^\s|]) - (?=[^\s|])", " – ", s)
    # Pauza z odstępem tylko po jednej stronie.
    s = re.sub(r"(?<=[^\W\d_])([–—])(?= [^\W\d_])|(?<=[^\W\d_] )([–—])(?=[^\W\d_])",
               lambda m: f" {m[1]}" if m[1] else f"{m[2]} ", s)

    def _fix_stray_hyphen(m: re.Match) -> str:
        """Dywiz wydrukowany w srodku wiersza. Przeniesienia rozstrzygnieto wczesniej."""
        w1, w2 = m.group(1), m.group(2)
        joins = is_valid_word_fn is not None and is_valid_word_fn(w1 + w2)
        if (w1.lower(), w2.lower()) == ("tak", "nie") or (is_valid_word_fn and is_valid_word_fn(m[0]) and joins):
            return m[0]
        if w2.lower() in SEPARATE_WORDS and not joins:
            # Bez slownika nie da sie odroznic "natomiast-nie" od konca wyrazu "zada-nie".
            if is_valid_word_fn is None and w2.lower() in {"nie", "na", "we", "za", "ze", "że", "do", "po", "od"}:
                return m[0]
            return f"{w1} {w2}"
        if joins and w1[0].islower() and not (is_valid_word_fn(w1) and is_valid_word_fn(w2)):
            return w1 + w2
        return m.group(0)

    if is_valid_word_fn:
        s = GLUED.sub(lambda m: m[0] if is_valid_word_fn(m[0]) or not is_valid_word_fn(m[1]) else f"{m[1]} {m[2]}", s)

        # Zgubiony odstęp po kropce kończącej zdanie.
        s = re.sub(r"(?<![^\s„(])([^\W\d_]{3,})\.([A-ZĄĆĘŁŃÓŚŹŻ][a-ząćęłńóśźż]*)(?=[\s,;:]|\.?$)",
                   lambda m: f"{m[1]}. {m[2]}" if m[1].islower() and is_valid_word_fn(m[1]) and is_valid_word_fn(m[2].lower()) else m[0], s)

    # Nie rozstrzygaj ponownie pojedynczego styku w wieloczłonowym wyrazie.
    s = re.sub(r"(?<![\w’'-])([A-Za-z\u00C0-\u024F]{3,})-([a-ząćęłńóśźż]{2,})(?![\w’'-])",
               _fix_stray_hyphen, s)

    s = re.sub(r'^"[ \t]+(?=\w)', "„", s)
    # Prosty znak po wyrazie zamyka cudzysłów otwarty wcześniej, a nie tworzy pary z następnym takim znakiem.
    s = re.sub(r'(?<=[\w.!?…)»])[ \t]?"(?=[\s,;:.?!)\](–-]|$)',
               lambda m: "”" if s.count("„", 0, m.start()) > len(re.findall("[”\"]", s[:m.start()])) else m[0], s)
    # Cyfra przed znakiem " oznacza cale, chyba ze wczesniej otwarto cudzyslow.
    s = re.sub(r'(?<!\d)(?:(?<![\w.!?…)])"|"(?=[\w„«]))([^"\n]{1,140}?)"', r"„\1”", s)
    s = re.sub(r'\(([A-Za-z\u00C0-\u024F][^"„”\n\(\)]{1,80}?)[”"]\)', r'(„\1”)', s)
    s = re.sub(r'(?<=[A-Za-z\u00C0-\u024F0-9\.\!\?])"(?=[\s,;:\.\)\](]|$)',
               lambda m: '"' if s[m.start() - 1].isdigit()
               and s.count("„", 0, m.start()) <= s.count("”", 0, m.start()) else "”", s)

    s = re.sub(r"(?<=”)\((?=[\w„])", " (", s)

    # Normalizacja naglowkow zrodel pod tabelami i rysunkami (np. Zródio:, Zrodio:, Żródlo: -> Źródło:)
    s = re.sub(r"(?m)^([ 	]*)[ŹŻZ]r[óo]d[łli1][o0]\s*:", r"\1Źródło:", s)
    s = re.sub(r"(?m)^([ 	]*)[ŹŻZ]r[óo]d[łli1]a\s*:", r"\1Źródła:", s)

    s = _RE_COMMA_ZE.sub(lambda m: f"{m.group(1)}że{m.group(2)}", s)
    for bad, good in OCR_DISAMBIG_EXACT.items():
        s = re.sub(rf"\b{re.escape(bad)}\b", good, s)
    s = _RE_TEPIEJ_CTX.sub(r"\1lepiej\2", s)

    s = indent + s
    if s != orig:
        changes = 1
    return s, changes


def heuristic_cleanup_markdown(md_text: str, is_valid_word_fn=None):
    changes = 0

    def cleanup(fragment):
        nonlocal changes
        if not fragment.strip():
            return fragment
        result = []
        for line in fragment.splitlines(keepends=True):
            suffix = re.search(r'(?: {2,})?(?:\r?\n)?\Z', line)
            value, changed = _heuristic_clean_text_chunk(line[:suffix.start()], is_valid_word_fn)
            result.append(value + suffix[0])
            changes += changed
        return ''.join(result)

    return ocr_text.transform(md_text, cleanup), changes


def unwrap_cross_page_paragraphs(pages: list[str], valid=None) -> list[str]:
    """
    Laczy akapity przerwane granica strony (odpowiednik Calibre 'Unwrap lines'), takze wyrazy
    przeniesione dywizem. Noty zamykajace strone pozostaja za domknietym akapitem.
    """
    merged: list[str] = []
    for page in pages:
        page = page.strip()
        notes = ocr_text.TAIL.search(merged[-1]) if merged else None
        cut = notes.start() if notes else None
        joined = ocr_text.continue_paragraph(merged[-1][:cut], page, valid) if merged else None
        if joined is None:
            merged.append(page)
            continue
        body, rest = joined
        tail = notes[0].strip() if notes else ""
        if rest and not ocr_text.TAIL.match(rest):
            merged[-1] = f"{body}\n\n{tail}" if tail else body
            merged.append(rest)
        else:
            # Druga strona to tylko dalszy ciag akapitu. Jej noty dolacz do not pierwszej strony.
            merged[-1] = "\n\n".join(part for part in (body, tail, rest) if part)
    return merged
