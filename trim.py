"""Prints less of an EPUB: finds sections nobody reads on paper, and lets chapters follow on.

Works on a copy; the book itself is never changed. The files inside an EPUB are edited as text, because
real books often contain markup that an XML parser refuses.
"""
import html
import posixpath
import re
import zipfile
from dataclasses import dataclass
from urllib.parse import unquote

# Kinds that are left out unless the user wants them.
EXTRA = {"contents": "Contents", "copyright": "Copyright", "books": "Other books and praise", "author": "About the author",
         "credits": "Credits", "sources": "Bibliography", "index": "Index", "licence": "Licence", "links": "Links", "empty": "Empty page"}
TITLES = (  # tried on the start of a title, a heading or the text
    ("contents", r"(table of )?contents\b"),
    ("copyright", r"copyright\b|colophon\b"),
    ("books", r"(also|other (books|titles)|(more )?books|more) (by|from)\b|by the same author|praise for\b|advertisement"),
    ("author", r"about the (author|translator|illustrator|publisher)s?\b"),
    ("credits", r"acknowledge?ments?\b|(photo|picture|image|illustration|text)?\s*credits\b|permissions\b"),
    ("sources", r"(select(ed)? )?bibliography\b|works cited\b"),
    ("index", r"(general |subject )?index$"),
    ("licence", r"(the full )?project gutenberg.{0,3} licen[sc]e|\W*end of (the|this) project gutenberg"),
)
GUIDE = {"toc": "contents", "copyright-page": "copyright", "copyright": "copyright", "acknowledgements": "credits",
         "acknowledgments": "credits", "bibliography": "sources", "index": "index", "colophon": "copyright",
         "abouttheauthor": "author", "cover": "cover"}
MARK = re.compile(r"QZX(\d{4})XZQ")  # invisible text at the start of each section, to find its pages in the PDF
KEEP_TOGETHER = "11em"  # a chapter does not start in the last few lines of a page
# Joined chapters: no forced new pages, and no heading left alone at the bottom.
RUN_ON_CSS = ("*{page-break-before:auto !important;break-before:auto !important;page-break-after:auto !important;break-after:auto !important}"
              "h1,h2,h3,h4{page-break-after:avoid !important;break-after:avoid !important}")


@dataclass(frozen=True)
class Section:
    href: str    # the file inside the EPUB
    title: str
    kind: str    # a key of EXTRA, "cover", or "" for normal text
    words: int
    pictures: int


def attribute(tag, name):
    found = re.search(rf"""\s{name}\s*=\s*("([^"]*)"|'([^']*)')""", tag, re.I)
    return html.unescape(found[2] if found[2] is not None else found[3]) if found else ""


def plain(markup):
    markup = re.sub(r"<!--.*?-->|<(style|script|title)\b.*?</\1>", " ", markup, flags=re.S | re.I)
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", markup)).split())


def decode(data):
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16")
    named = re.search(rb"""encoding\s*=\s*["']([\w-]+)""", data[:200])
    for encoding in ("utf-8-sig", named[1].decode() if named else "cp1252"):
        try:
            return data.decode(encoding)
        except (UnicodeDecodeError, LookupError):
            pass
    return data.decode("cp1252", "replace")


def body_of(text):
    """(before, body tag, inside, after) of a page."""
    found = re.search(r"(<body\b[^>]*>)(.*)(</body\s*>)", text, re.S | re.I)
    if not found:
        raise ValueError("no body")
    return text[:found.start()], found[1], found[2], text[found.start(3):]


class Epub:
    """The parts of an EPUB that matter here. Raises ValueError, KeyError or BadZipFile when it cannot be read."""

    def __init__(self, path):
        self.zip = zipfile.ZipFile(path)
        try:
            root = re.search(r"<(?:\w+:)?rootfile\b[^>]*>", decode(self.zip.read("META-INF/container.xml")))
            self.opf_name = attribute(root[0], "full-path") if root else ""
            self.opf = decode(self.zip.read(self.opf_name))
            self.items = {attribute(tag, "id"): tag for tag in re.findall(r"<(?:\w+:)?item\s[^>]*>", self.opf)}
            self.spine = [(tag, attribute(tag, "idref")) for tag in re.findall(r"<(?:\w+:)?itemref\s[^>]*>", self.opf)]
            self.spine = [(tag, item) for tag, item in self.spine if item in self.items]
            if not self.spine:
                raise ValueError("no pages")
        except BaseException:
            self.zip.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.zip.close()

    def full(self, href, base):
        return posixpath.normpath(posixpath.join(posixpath.dirname(base), unquote(href.split("#")[0])))

    def file(self, item):
        return self.full(attribute(self.items[item], "href"), self.opf_name)

    def names(self):
        """file -> title from the table of contents; the first entry of a file wins."""
        found = {}
        for tag in self.items.values():
            name = self.full(attribute(tag, "href"), self.opf_name)
            if "ncx" in attribute(tag, "media-type"):
                pattern = r"<(?:\w+:)?text>(.*?)</(?:\w+:)?text>.*?<(?:\w+:)?content\b[^>]*?src=[\"']([^\"']+)"
            elif "nav" in attribute(tag, "properties").split():
                pattern = r"<a\b[^>]*?href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>"
            else:
                continue
            try:
                text = decode(self.zip.read(name))
            except KeyError:
                continue
            for one, two in re.findall(pattern, text, re.S | re.I):
                title, href = (two, one) if "nav" in attribute(tag, "properties").split() else (one, two)
                if plain(title):
                    found.setdefault(self.full(href, name), plain(title))
        return found

    def has_cover_picture(self):
        """True when the cover is also declared as a picture; Calibre then adds a cover page itself."""
        metas = re.findall(r"<(?:\w+:)?meta\s[^>]*>", self.opf)
        return (any(attribute(tag, "name") == "cover" and attribute(tag, "content") in self.items for tag in metas)
                or any("cover-image" in attribute(tag, "properties").split() for tag in self.items.values())
                or any(role == "other.ms-coverimage-standard" for role, _ in self.guide().values()))

    def guide(self):
        return {self.full(attribute(tag, "href"), self.opf_name): (attribute(tag, "type").lower(), attribute(tag, "title"))
                for tag in re.findall(r"<(?:\w+:)?reference\s[^>]*>", self.opf)}


def kind_of(titles, role, text, words, pictures, links, first):
    if not words:
        return ("cover" if first or role == "cover" else "") if pictures else "empty"
    if role in GUIDE and (role != "cover" or words < 30):
        return GUIDE[role]
    for title in titles:
        for kind, pattern in TITLES:
            # A long section needs exactly such a title, so that a real chapter is never left out.
            match = re.fullmatch if words >= 600 and kind != "licence" else re.match
            if title and match(pattern + ("" if match is re.match else r"\W*(page)?\W*"), title, re.I):
                return kind
    start = text[:80]
    for kind, pattern in TITLES:
        # Ordinary text can begin with "Index" or "Books by", so only believe a short page.
        if (words < 600 or kind == "licence") and re.match(pattern.replace("$", r"\b"), start, re.I):
            return kind
    if links >= 6 and words / links < 12:
        return "contents"
    if words < 700:
        signs = (r"all rights reserved", r"\bisbn\b", r"first published|published by", r"copyright|©", r"cataloguing|cataloging",
                 r"no part of this")
        if sum(bool(re.search(sign, text, re.I)) for sign in signs) >= 2:
            return "copyright"
    if words < 200:
        signs = (r"newsletter|sign up|mailing list", r"follow us|facebook|twitter|instagram", r"www\.|https?://", r"visit us|our website")
        if sum(bool(re.search(sign, text, re.I)) for sign in signs) >= 2:
            return "links"
        if re.search(r"\b(adventure|mystery|book)s? series\b", start, re.I):
            return "books"
    return ""


def sections(path):
    """The sections of an EPUB in reading order; empty when it cannot be read."""
    try:
        with Epub(path) as book:
            names, guide, result, seen = book.names(), book.guide(), [], set()
            for number, (_, item) in enumerate(book.spine):
                name = book.file(item)
                if name in seen:
                    continue
                seen.add(name)
                try:
                    _, tag, inside, _ = body_of(decode(book.zip.read(name)))
                except ValueError:
                    return []
                text = plain(inside)
                words, pictures = len(text.split()), len(re.findall(r"<(?:\w+:)?(?:img|image)\b", inside, re.I))
                links = len(re.findall(r"<a\s[^>]*?href", inside, re.I))
                heading = next((plain(h) for h in re.findall(r"<h[1-6]\b[^>]*>(.*?)</h[1-6]>", inside, re.S | re.I) if plain(h)), "")
                role, label = guide.get(name, ("", ""))
                inner_role = re.search(r"""epub:type\s*=\s*["']([\w-]+)""", tag + inside[:400])
                if role not in GUIDE and inner_role:
                    role = inner_role[1].lower()
                kind = kind_of((names.get(name), heading, label), role, text, words, pictures, links, not number)
                title = names.get(name) or heading or label or text or ("Picture" if pictures else "Empty page")
                result.append(Section(name, title if len(title) <= 60 else title[:58].rstrip() + "…", kind, words, pictures))
            return result
    except (zipfile.BadZipFile, OSError, KeyError, ValueError, RuntimeError, NotImplementedError):
        return []


def suggested(found):
    """The files to leave out unless the user decides otherwise; never everything."""
    skip = tuple(s.href for s in found if s.kind in EXTRA)
    return skip if any(s.words and s.href not in skip for s in found) else ()


def styles(before):
    """What decides the look of a page. Only pages with the same look can be joined."""
    return (tuple(attribute(tag, "href") for tag in re.findall(r"<link\b[^>]*>", before, re.I) if "stylesheet" in attribute(tag, "rel").lower()),
            tuple(re.findall(r"<style\b[^>]*>(.*?)</style>", before, re.S | re.I)))


def marked(number, inside):
    # Calibre makes it 6 pt, so it must lie behind the text and pictures and be see-through, or it would cut into them.
    return (f'<span style="position:absolute;z-index:-1;font-size:1px;line-height:1px;color:rgba(255,255,255,0.01);white-space:nowrap">QZX{number:04}XZQ</span>'
            + inside)


def joined(before, tag, inside):
    """The inside of a page as a block that can follow another page."""
    space = re.findall(r"""\sxmlns:[\w-]+\s*=\s*(?:"[^"]*"|'[^']*')""", (re.search(r"<html\b[^>]*>", before, re.I) or [""])[0])
    keep = "".join(space) + "".join(f' {name}="{html.escape(attribute(tag, name))}"' for name in ("class", "id") if attribute(tag, name))
    style = html.escape("margin-top:2.5em;" + attribute(tag, "style"))
    # An unbreakable box that takes no room of its own: too little space left moves the chapter to the next page.
    return (f'<div style="height:{KEEP_TOGETHER};margin:0 0 -{KEEP_TOGETHER} 0;page-break-inside:avoid;break-inside:avoid"></div>'
            f'<div{keep} style="{style}">{inside}</div>')


def unlinked(text):
    """Links cannot be clicked on paper; without them they also lose their colour and underline."""
    return re.sub(r"""(<a\b[^>]*?)\s(?:xlink:)?href\s*=\s*(?:"[^"]*"|'[^']*')""", r"\1", text, flags=re.I)


def write_trimmed(path, target, skip=(), run_on=True, cover=True, apart=()):
    """Write a copy of the EPUB for printing. Return False when that is not possible.

    Files in skip are left out. Files in apart go to the end, so that chapters around them can still join; every
    section then gets a MARK with its number in sections(path).
    """
    try:
        found = sections(path)
        covers = {s.href for s in found if s.kind == "cover"}
        numbers = {s.href: i for i, s in enumerate(found)} if apart else {}
        with Epub(path) as book:
            if not cover or book.has_cover_picture():  # otherwise the cover is printed twice
                skip = {*skip, *covers}
            pages, dropped, seen = [], set(), set()  # pages: [item, name, before, body tag, inside, after, styles]
            for tag, item in sorted(book.spine, key=lambda entry: book.file(entry[1]) in apart):
                name = book.file(item)
                if name in skip:
                    dropped.add(item)
                elif name not in seen:
                    seen.add(name)
                    before, body, inside, after = body_of(decode(book.zip.read(name)))
                    inside = unlinked(inside)
                    look = styles(before), posixpath.dirname(name)
                    words = plain(inside)
                    if name in numbers:
                        inside = marked(numbers[name], inside)
                    last = pages[-1] if pages else None
                    if run_on and last and last[6] == look and words and last[7] and not {name, last[1]} & set(apart):
                        last[4] += joined(before, body, inside)
                        dropped.add(item)
                    else:
                        pages.append([item, name, before, body, inside, after, look, words])
            if not pages:
                return False
            changed = {}
            for _, name, before, body, inside, after, *_ in pages:
                before = re.sub(r"""(<\?xml[^>]*?encoding\s*=\s*)["'][^"']*["']""", r'\1"utf-8"', before)
                before = re.sub(r"""(<meta\b[^>]*charset\s*=\s*["']?)[\w-]+""", r"\1utf-8", before, flags=re.I)
                changed[name] = (before + body + inside + after).encode("utf-8")
            opf = book.opf
            gone = {book.file(item) for item in dropped} - set(changed)
            for tag, item in book.spine:
                if item in dropped:
                    opf = opf.replace(tag, "", 1) if tag.endswith("/>") else re.sub(re.escape(tag) + r"\s*</(?:\w+:)?itemref\s*>", "", opf, count=1)
                    if book.file(item) in gone:
                        tag = book.items[item]
                        opf = opf.replace(tag, "", 1) if tag.endswith("/>") else re.sub(re.escape(tag) + r"\s*</(?:\w+:)?item\s*>", "", opf, count=1)
            for tag, item in book.spine:
                if book.file(item) in apart and item not in dropped:
                    prefix = re.match(r"<(\w+:)?", tag)[1] or ""
                    opf = opf.replace(tag, "", 1) if tag.endswith("/>") else re.sub(re.escape(tag) + r"\s*</(?:\w+:)?itemref\s*>", "", opf, count=1)
                    opf = re.sub(r"(</(?:\w+:)?spine\s*>)", lambda end: f'<{prefix}itemref idref="{html.escape(item)}"/>{end[1]}', opf, count=1)
            for tag in re.findall(r"<(?:\w+:)?reference\s[^>]*/>", opf):
                if book.full(attribute(tag, "href"), book.opf_name) in gone:
                    opf = opf.replace(tag, "", 1)
            changed[book.opf_name] = re.sub(r"""(<\?xml[^>]*?encoding\s*=\s*)["'][^"']*["']""", r'\1"utf-8"', opf).encode("utf-8")
            with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as out:
                for info in sorted(book.zip.infolist(), key=lambda i: i.filename != "mimetype"):
                    if info.filename not in gone and not info.is_dir():
                        out.writestr(info.filename, changed[info.filename] if info.filename in changed else book.zip.read(info),
                                     zipfile.ZIP_STORED if info.filename == "mimetype" else None)
            return True
    except (zipfile.BadZipFile, KeyError, ValueError, RuntimeError, NotImplementedError):
        return False
