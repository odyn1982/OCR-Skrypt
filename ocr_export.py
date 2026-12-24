"""Budowa rozdziałów i obsługa lokalnych zasobów EPUB/HTML."""
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit, unquote
from xml.etree import ElementTree as ET
import base64
import hashlib
import html
import re
import warnings
import zipfile

from ocr_text import LINK, lines

ALLOWED = set(("p a aside section article div span h1 h2 h3 h4 h5 h6 hr br blockquote "
               "em i u b strong s del sub sup code pre kbd ol ul li dl dt dd img figure figcaption "
               "table caption thead tbody tfoot th td tr colgroup col svg line").split())
EMPTY = {"br", "hr", "img", "col", "line"}
ATTR = set(("class id alt title href src lang dir width height scope colspan rowspan value start "
            "style viewbox preserveaspectratio aria-hidden x1 y1 x2 y2 stroke stroke-width vector-effect").split())


class Clean(HTMLParser):
    """Przepuszczaj do XHTML wyłącznie znaczniki używane przy składzie książki."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.stack = [], []

    def handle_starttag(self, tag, attrs):
        if tag not in ALLOWED:
            self.out.append(html.escape(self.get_starttag_text()))
            return
        fields = {}
        for name, value in attrs:
            if name not in ATTR or not value:
                continue
            if name in {"href", "src"}:
                cleaned = ''.join(value.split()).lower()
                try:
                    scheme = urlsplit(cleaned).scheme
                except ValueError:
                    continue
                if cleaned.startswith(("//", "\\")) or scheme not in ({"", "http", "https", "mailto"} if name == "href" else {""}):
                    continue
            if name == "style":
                value = safe_style(value)
                if not value:
                    continue
            name = {"viewbox": "viewBox", "preserveaspectratio": "preserveAspectRatio"}.get(name, name)
            fields[name] = value
        if tag == "svg":
            fields["xmlns"] = "http://www.w3.org/2000/svg"
        if tag == "img" and "src" not in fields:
            self.handle_data(fields.get("alt", "[ilustracja zewnętrzna]"))
            return
        attr = ''.join(f' {k}="{html.escape(v)}"' for k, v in fields.items())
        self.out.append(f"<{tag}{attr}" + ("/>" if tag in EMPTY else ">"))
        if tag not in EMPTY:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag in self.stack:
            if self.stack[-1] != tag:
                warnings.warn("Naprawiono niezgodne zamknięcie elementu " + tag)
            while self.stack:
                closing = self.stack.pop()
                self.out.append(f"</{closing}>")
                if closing == tag:
                    break
        elif tag not in ALLOWED:
            self.out.append(html.escape(f"</{tag}>"))

    def handle_data(self, data):
        data = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", "\ufffd", data)
        self.out.append(html.escape(data, quote=False))

    def result(self):
        self.close()
        if self.stack:
            warnings.warn("Domknięto niepełne znaczniki XHTML.")
        while self.stack:
            self.out.append("</" + self.stack.pop() + ">")
        return ''.join(self.out)


def clean_html(raw):
    parser = Clean()
    parser.feed(raw)
    return parser.result()


def safe_style(value):
    """Przepuść wyłącznie wyrównanie kolumn i szerokość komórki z przekątną."""
    kept = []
    for rule in value.split(";"):
        name, _, setting = (part.strip().lower() for part in rule.partition(":"))
        if (name == "text-align" and setting in {"left", "right", "center", "justify"}
                or name == "min-width" and re.fullmatch(r"\d{1,3}(?:\.\d+)?em", setting)):
            kept.append(f"{name}: {setting}")
    return "; ".join(kept)


def plain_title(text):
    """Tytuł do spisu treści: bez odsyłaczy, znaczników HTML i składni Markdown."""
    import markdown
    body = markdown.markdown(LINK.sub("", text).strip())
    return html.unescape(re.sub(r"<[^>]+>", "", body)).strip()


def split_sections(md, title):
    entries, block, label, level = [], [], title, 1
    def flush():
        content = ''.join(block).strip()
        if content:
            entries.append((level, label, content))
        block.clear()
    for line, normal in lines(md):
        head = re.match(r'^(#{1,3})[ \t]+(.+)', line) if normal else None
        if head:
            flush()
            level, label = len(head[1]), plain_title(head[2]) or title
        block.append(line)
    flush()
    return entries or [(1, title, "(brak tekstu)")]


def navigation(sections):
    roots, stack = [], []
    for order, (level, title, _) in enumerate(sections, 1):
        while stack and stack[-1][0] >= level:
            stack.pop()
        node = (level, html.escape(title), order, [])
        (stack[-1][3] if stack else roots).append(node)
        stack.append(node)
    def render(nodes, ncx):
        body = []
        for _, name, index, children in nodes:
            path = f"sec_{index:04d}.xhtml"
            sub = render(children, ncx) if children else ""
            if ncx:
                body.append(f'<navPoint id="navPoint-{index}" playOrder="{index}"><navLabel><text>{name}</text>'
                            f'</navLabel><content src="{path}"/>{sub}</navPoint>')
            else:
                extra = f'<ol>{sub}</ol>' if sub else ''
                body.append(f'<li><a href="{path}">{name}</a>{extra}</li>')
        return '\n'.join(body)
    def depth(nodes):
        return max((1 + depth(n[3]) for n in nodes), default=0)
    return render(roots, False), render(roots, True), depth(roots)


IMAGE_SRC = re.compile(r'(<img\b[^>]*?\bsrc=")([^"]+)(")', re.I)


def images(content, root, archive=None, items=None, known=None):
    """Kopiuj tylko obrazy z drzewa źródłowego, bez odwołań sieciowych."""
    from PIL import Image
    root = Path(root).resolve()
    mime = {"PNG": "image/png", "JPEG": "image/jpeg", "GIF": "image/gif", "WEBP": "image/webp"}
    def convert(match):
        src = unquote(urlsplit(html.unescape(match[2])).path)
        path = (root / src).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise ValueError(f"Brak lokalnej ilustracji lub poza katalogiem dokumentu: {src}")
        with Image.open(path) as image:
            kind = image.format
            image.verify()
        if kind not in mime:
            raise ValueError(f"Nieobsługiwany format ilustracji {kind}")
        data = path.read_bytes()
        if archive is None:
            url = f"data:{mime[kind]};base64," + base64.b64encode(data).decode("ascii")
        else:
            identifier = "img" + hashlib.sha256(data).hexdigest()
            url = "images/" + identifier + "." + kind.lower()
            if identifier not in known:
                archive.writestr("OEBPS/" + url, data)
                items.append(f'<item id="{identifier}" href="{url}" media-type="{mime[kind]}"/>')
                known.add(identifier)
        return match[1] + url + match[3]
    return IMAGE_SRC.sub(convert, content)


def validate(path):
    with zipfile.ZipFile(path) as z:
        if z.testzip() or z.namelist()[0] != "mimetype" or z.getinfo("mimetype").compress_type != 0:
            raise ValueError("Uszkodzony kontener EPUB")
        docs = {name: ET.fromstring(z.read(name)) for name in z.namelist()
                if name.endswith((".xml", ".xhtml", ".opf", ".ncx"))}
        manifest = docs["OEBPS/content.opf"].findall(".//{*}item")
        for item in manifest:
            if "OEBPS/" + item.get("href") not in z.namelist():
                raise ValueError(f"Brak zasobu EPUB {item.get('href')}")
        targets = {file: {a.get("id") for a in doc.iter() if a.get("id")} for file, doc in docs.items()}
        for name, doc in docs.items():
            for node in doc.iter():
                url = node.get("href") or node.get("src") or ""
                filename, _, anchor = url.partition("#")
                if anchor.startswith(("fn-", "fnref-")) and anchor not in targets.get(
                        "OEBPS/" + filename if filename else name, set()):
                    raise ValueError(f"Brak celu odsyłacza {url}")
