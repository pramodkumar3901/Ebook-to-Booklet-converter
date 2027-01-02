"""Turn an EPUB (or PDF) into an A4 PDF with two A5 pages, or four A6 pages, per side.

    python a5print.py book.epub
    python a5print.py book.epub --layout booklet --font-size 9 --margin 8

app.py is the window version of the same thing.
"""
import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

import pymupdf

import trim

MM = 72 / 25.4
A4_W, A4_H = 297 * MM, 210 * MM  # landscape
HALF = A4_W / 2
SPACINGS = {"book": None, "tight": 1.05, "medium": 1.2, "roomy": 1.35}  # line height; None leaves the book's own
# Average letter width and height of a small x, as parts of the text size.
FONTS = {
    "Times New Roman": (0.3985, 0.4475), "Georgia": (0.4356, 0.482), "Cambria": (0.4202, 0.467),
    "Constantia": (0.4301, 0.454), "Palatino Linotype": (0.4405, 0.4715), "Garamond": (0.3850, 0.386),
    "Calibri": (0.4040, 0.470), "Verdana": (0.5058, 0.5455),
}
PAPER_HEIGHT = {"a5": 210, "a6": 148}  # mm
POCKET = "pocket"  # the only layout with A6 pages, on portrait A4
TINY = "tiny"  # A7 pages on landscape A4, only for notebooks: text that small is hard to read
AFTER = {
    "spread": "Read as is: pages 1-2 on the front, 3-4 on the back.",
    "cut": "Cut the whole stack down the middle, then put the left pile on top of the right pile.",
    "booklet": "Staple each booklet on its middle line and fold it, then stack the booklets in order.",
    POCKET: "Cut the whole stack across the middle, put the top pile on the bottom pile,\n"
            "then staple and fold each booklet and stack the booklets in order.",
}


def paper(layout):
    return {POCKET: "a6", TINY: "a7"}.get(layout, "a5")


def grid(layout):
    """Pieces across and down a sheet. A piece is two pages side by side, and is folded between them (or cut, for "cut")."""
    return {POCKET: (1, 2), TINY: (2, 2)}.get(layout, (1, 1))


def pieces(layout):
    across, down = grid(layout)
    return across * down


def cell(layout):
    """Width and height of one book page on the sheet."""
    return {POCKET: (A4_H / 2, A4_W / 2), TINY: (A4_W / 4, A4_H / 2)}.get(layout, (HALF, A4_H))


def sheets_needed(count, layout):
    return -(-count // (4 * pieces(layout)))


def print_setup(layout):
    """The two printer settings that differ between layouts."""
    return "Portrait, long edge" if layout == POCKET else "Landscape, short edge"


def flip_advice(layout):
    if layout == POCKET:
        return "Print on both sides, A4 portrait, flip on LONG edge, scale 100%."
    return "Print on both sides, A4 landscape, flip on SHORT edge, scale 100%."


class ConvertError(Exception):
    """A problem worth showing to the user as it is."""


@dataclass(frozen=True)
class TextOptions:
    """Everything that changes the book pages themselves, so needs a new conversion."""
    font_size: float = 11
    margin: float = 13
    spacing: str = "book"
    page_numbers: bool = True
    cover: bool = True
    hyphenate: bool = True
    paper: str = "a5"
    font: str = ""  # empty keeps the font of the book
    skip: tuple = ()  # files inside an EPUB to leave out
    apart: tuple = ()  # files to convert as pages of their own, so they can be put back or left out later
    run_on: bool = False  # chapters do not start on a new page
    small_pictures: bool = False


def find_calibre(custom=""):
    candidates = [custom, shutil.which("ebook-convert")]
    for root in (os.environ.get("ProgramFiles", ""), r"D:\Program Files"):
        candidates.append(os.path.join(root, "Calibre2", "ebook-convert.exe"))
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    raise ConvertError("Calibre's ebook-convert was not found.\n"
                       "Install Calibre from https://calibre-ebook.com")


def bottom_margin(opts):
    # The page number sits inside the bottom margin: 5 mm from the edge, 2 mm high, 1 mm free above it.
    return max(opts.margin, 8) if opts.page_numbers else opts.margin


def calibre_command(src, dst, opts, calibre=""):
    margin = str(opts.margin * MM)
    cmd = [
        find_calibre(calibre), str(src), str(dst),
        "--paper-size", opts.paper,
        "--pdf-default-font-size", str(round(opts.font_size / 0.75)),  # whole CSS pixels, 0.75 pt each
        "--base-font-size", "12",  # neutral, so the size above decides
        "--pdf-page-margin-left", margin, "--pdf-page-margin-right", margin,
        "--pdf-page-margin-top", margin, "--pdf-page-margin-bottom", str(bottom_margin(opts) * MM),
    ]
    css = ""
    if SPACINGS[opts.spacing]:
        cmd += ["--minimum-line-height", "0"]  # Calibre otherwise forces lines to be at least 120% high
        css += f"p,div,li,blockquote{{line-height:{SPACINGS[opts.spacing]} !important}}"
    if opts.font:
        cmd += ["--pdf-serif-family", opts.font]
        css += f"body,p,div,li,blockquote,span,td{{font-family:'{opts.font}' !important}}"
    if opts.small_pictures:  # three to a page at most, so they also leave smaller gaps
        css += f"img,svg{{max-height:{PAPER_HEIGHT[opts.paper] * 0.36:.0f}mm !important;width:auto !important;height:auto !important}}"
    if opts.run_on:
        cmd += ["--chapter-mark", "none", "--page-breaks-before", "/"]
        css += trim.RUN_ON_CSS
    if css:
        cmd += ["--extra-css", css]
    if opts.hyphenate:
        cmd.append("--pdf-hyphenate")
    if not opts.cover:
        cmd.append("--pdf-no-cover")
    return cmd


class Conversion:
    """One Calibre run. run() blocks; cancel() may be called from another thread."""

    def __init__(self, src, dst, opts, calibre=""):
        self.src, self.dst, self.opts = Path(src).resolve(), Path(dst), opts
        self.cmd = calibre_command(self.src, self.dst, opts, calibre)
        self.cancelled = False
        self.process = None

    def run(self, progress=lambda percent: None):
        """Return True when the PDF is ready, False if cancelled."""
        copy = self.dst.with_suffix(".print.epub")
        try:
            if self.src.suffix.lower() == ".epub" and trim.write_trimmed(self.src, copy, self.opts.skip, self.opts.run_on, self.opts.cover, self.opts.apart):
                self.cmd[1] = str(copy)
            return self.convert(progress)
        finally:
            copy.unlink(missing_ok=True)

    def convert(self, progress):
        for attempts_left in (3, 2, 1, 0):
            code, text = self.run_once(progress)
            if self.cancelled:
                return False
            if not code and self.dst.exists():
                return True
            # Calibre programs running at the same time can collide over its settings file.
            if "PermissionError" not in text or not attempts_left:
                break
            time.sleep(0.7)
        if "DRM" in text:
            raise ConvertError("This book is copy-protected (DRM), so it cannot be converted.")
        reason = (text.strip().splitlines() or ["No reason given."])[-1][:300]
        raise ConvertError("Calibre could not convert this book. The file may be damaged.\n\n" + reason)

    def run_once(self, progress):
        self.process = subprocess.Popen(
            self.cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            encoding="utf-8", errors="replace", env={**os.environ, "CALIBRE_OVERRIDE_LANG": "en"}, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if self.cancelled:  # cancelled just before the process existed
            self.cancel()
        log, saved = [], False
        for line in self.process.stdout:
            log.append(line)
            found = re.match(r"\s*(\d{1,3})%", line)
            if found:
                progress(int(found[1]))
            if line.startswith("Output saved to"):
                saved = True
                break
        try:
            code = self.process.wait(5 if saved else None)
        except subprocess.TimeoutExpired:
            # Calibre sometimes never exits after writing a complete PDF.
            self.process.kill()
            code = 0
        return code, "".join(log)

    def cancel(self):
        self.cancelled = True
        if self.process and self.process.poll() is None:
            # Calibre starts helper processes; end those as well.
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(self.process.pid)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           creationflags=subprocess.CREATE_NO_WINDOW)


def open_pages(path):
    try:
        doc = pymupdf.open(path)
    except Exception as error:
        raise ConvertError(f"This PDF could not be opened.\n\n{error}") from error
    if doc.needs_pass:
        doc.close()
        raise ConvertError("This PDF is password-protected.")
    if not len(doc):
        doc.close()
        raise ConvertError("This PDF has no pages.")
    for page in doc:
        if page.rotation:
            page.remove_rotation()
    return doc


@dataclass(frozen=True)
class Extra:
    """A section that is left out unless it is put back."""
    href: str
    title: str
    kind: str
    pages: tuple  # places in the document


class BookPages:
    """The pages of the book in printing order. Pages can be removed and put back; the rest move up.

    self[i] and page numbers count only the pages that are left; removed holds places in self.doc.
    """

    first_number = 1  # the first page that gets a number, counting from 0: not the cover

    def __init__(self, doc, number_height=None, extras=()):
        self.extras, self.kept = tuple(extras), frozenset()  # kept: hrefs of the extras that are printed
        self.doc, self.number_height = doc, number_height  # of the page number above the page bottom; None for no numbers
        self.removed, self.order, self.names = [], [], None
        self.arrange([], ())

    def __len__(self):
        return len(self.order)

    def __getitem__(self, i):
        return self.doc[self.order[i]]

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def close(self):
        self.doc.close()

    def arrange(self, removed, kept):
        """Return False, changing nothing, when no page would be left."""
        removed = list(dict.fromkeys(removed))
        out = {*removed, *(i for extra in self.extras if extra.href not in kept for i in extra.pages)}
        order = [i for i in range(len(self.doc)) if i not in out]
        if not order:
            return False
        self.removed, self.kept, self.order = removed, frozenset(kept), order
        return True

    def extra_of(self, real):
        return next((extra for extra in self.extras if real in extra.pages), None)

    def name(self, real):
        """Recognises a page after another conversion, if its content is still the same."""
        if self.names is None:
            self.names, seen = [], {}
            for page in self.doc:
                text = re.sub(r"[\W_]", "", trim.MARK.sub("", page.get_text()))
                what = text or repr([(p["width"], p["height"], p["size"]) for p in page.get_image_info()])
                name = hashlib.sha1(what.encode("utf-8", "replace")).hexdigest()[:16]
                seen[name] = seen.get(name, 0) + 1
                self.names.append(f"{name}-{seen[name]}")  # the same content can occur twice
        return self.names[real]

    def find(self, names):
        """The pages with these names, in the same order; unknown names are skipped."""
        self.name(0)
        places = {name: i for i, name in enumerate(self.names)}
        return [places[name] for name in names if name in places]


def open_converted(path, opts, sections=()):
    """Open Calibre's PDF as pages with our own numbers.

    Calibre's own numbers leave out the cover, so they would not match the sheet order.
    """
    doc = open_pages(path)
    used, starts, extras = [], {}, []  # starts: section number -> its first page
    for i, page in enumerate(doc):
        log = page.get_bboxlog()
        if opts.apart and log:
            text = page.get_text()
            for number in trim.MARK.findall(text):
                starts.setdefault(int(number), i)
            if not trim.MARK.sub("", text).strip() and all("text" in kind for kind, _ in log):
                continue  # only the mark
        if log:
            used.append(i)
    if starts:
        order = [i for i in used if i < min([starts[n] for n in starts if sections[n].href in opts.apart], default=len(doc))]
        ends = sorted(starts.values()) + [len(doc)]
        for number in sorted((n for n in starts if sections[n].href in opts.apart), reverse=True):
            own = [i for i in used if starts[number] <= i < next(e for e in ends if e > starts[number])]
            following = [starts[n] for n in starts if n > number and sections[n].href not in opts.apart and starts[n] in order]
            # Back in its place: before the page where the next section starts, or at the end.
            later = [e for e in extras if e[0] > number]
            at = min([order.index(p) for p in following] + [order.index(e[1][0]) for e in later if e[1]], default=len(order))
            order[at:at] = own
            extras.append((number, own))
        extras = [Extra(sections[n].href, sections[n].title, sections[n].kind, tuple(order.index(i) for i in own))
                  for n, own in reversed(extras) if own]
        used = order
    if used and used != list(range(len(doc))):
        doc.select(used)
    # Most printers cannot print the outer 4 mm of the paper.
    return BookPages(doc, 5 * MM if opts.page_numbers else None, extras)


def booklet_sizes(sheets, group):
    """Split sheets into booklets of at most group, as evenly as possible.

    A last booklet of one or two sheets would be hard to staple and bind.
    """
    booklets = -(-sheets // group)
    small, extra = divmod(sheets, booklets)
    return [small + 1] * extra + [small] * (booklets - extra)


def behind(spot, layout):
    """Which piece shows its back at this spot, when the sheet is turned like a page of a book."""
    across, _ = grid(layout)
    return spot // across * across + across - 1 - spot % across


def booklet_places(count, layout, group=8):
    """For each printed side, one (booklet, booklets, sheet, sheets) per piece, from the top left; all count from 1."""
    if layout not in ("booklet", POCKET, TINY):
        return [()] * (sheets_needed(count, layout) * 2)
    sheets, spots = sheets_needed(count, layout), range(pieces(layout))
    sizes = booklet_sizes(sheets * len(spots), group)
    flat = [(b, len(sizes), s, size) for b, size in enumerate(sizes, 1) for s in range(1, size + 1)]
    return [tuple(flat[sheet + (behind(spot, layout) if back else spot) * sheets] for spot in spots)
            for sheet in range(sheets) for back in (False, True)]


def spine_marks(count, layout, group=8):
    """For each printed side, (piece, booklet) of the marks to print: only on the outside of a booklet."""
    return [[(spot, booklet) for spot, (booklet, booklets, sheet, _) in enumerate(places)
             if booklets > 1 and sheet == 1 and side % 2 == 0]
            for side, places in enumerate(booklet_places(count, layout, group))]


def guide_lines(count, layout, group=8):
    """For each printed side, the lines to print as ("fold", piece, label), ("down", 0, label) or ("across", 0, label).

    Cuts go on the fronts. Folds also go on the inside of each booklet, where they show while stapling.
    """
    total = sheets_needed(count, layout)
    ways = {"cut": ("down",), POCKET: ("across",), TINY: ("down", "across")}.get(layout, ())
    cuts = [[(way, 0, f"Cut. A4 sheet {side // 2 + 1} of {total}") for way in ways] if side % 2 == 0 else [] for side in range(total * 2)]
    folds = [[("fold", spot, (f"Booklet {booklet}, sheet" if booklets > 1 else "Sheet") + f" {sheet} of {of}")
              for spot, (booklet, booklets, sheet, of) in enumerate(places) if side % 2 == 0 or sheet == of]
             for side, places in enumerate(booklet_places(count, layout, group))]
    return [cut + fold for cut, fold in zip(cuts, folds)]


def print_marks(count, layout, group=8, marks=True, lines=True):
    """(spine marks, lines) for each printed side."""
    nothing = [()] * (sheets_needed(count, layout) * 2)
    return list(zip(spine_marks(count, layout, group) if marks else nothing,
                    guide_lines(count, layout, group) if lines else nothing))


def draw_line(sheet, line, size):
    """A thin grey cut line (dashes) or fold line (dots).

    The label sits on the line, so it disappears in the fold. It is always in the same place, so a tidy stack lines up.
    """
    width, height = size
    kind, spot, label = line
    grey, dark, dashes = (.5, .5, .5), (.3, .3, .3), "[1 3] 0" if kind == "fold" else "[5 3] 0"
    start, length = 6 * MM, pymupdf.get_text_length(label, "helv", 5.5)  # printers cannot reach the paper edge
    half = 2  # of the height of capital letters
    if kind == "across":
        y = sheet.rect.height / 2
        sheet.draw_line((0, y), (sheet.rect.width, y), color=grey, width=0.6, dashes=dashes)
        sheet.draw_rect((start - 2, y - half - 1, start + length + 2, y + half + 1), color=None, fill=(1, 1, 1))
        sheet.insert_text((start, y + half), label, fontname="helv", fontsize=5.5, color=dark)
        return
    if kind == "down":
        x, top, bottom = sheet.rect.width / 2, 0, sheet.rect.height
    else:
        x, top = middle_of(spot, sheet, size)
        bottom = top + height
    sheet.draw_line((x, top), (x, bottom), color=grey, width=0.6, dashes=dashes)
    top += start
    sheet.draw_rect((x - half - 1, top - 2, x + half + 1, top + length + 2), color=None, fill=(1, 1, 1))
    sheet.insert_text((x + half, top + length), label, fontname="helv", fontsize=5.5, color=dark, rotate=90)


def middle_of(spot, sheet, size):
    """The top of the fold of a piece."""
    across = round(sheet.rect.width / size[0] / 2)
    return (spot % across * 2 + 1) * size[0], spot // across * size[1]


def sides(count, layout, group=8):
    """List the page indexes on each printed side; None is a blank.

    A side is (left, right), or row by row from the top left: 4 pages for A6, 8 for A7.
    """
    many = pieces(layout)
    if many > 1:
        # Each piece is a folded sheet of its own. All first pieces come before all second ones, and so on, so cutting
        # the stack and piling up the parts in that order gives the right order. Fill up to whole A4 sheets first, so
        # that blanks end up at the back of the book.
        sheets = sheets_needed(count, layout)
        small = [tuple(p if p < count else None for p in pair) for pair in sides(sheets * many * 4, "booklet", group)]
        result = []
        for sheet in range(sheets):
            for back in (0, 1):
                spots = [behind(spot, layout) if back else spot for spot in range(many)]
                result.append(sum((small[(spot * sheets + sheet) * 2 + back] for spot in spots), ()))
        return result
    sheets = -(-count // 4)
    order = []
    if layout == "spread":
        for s in range(sheets):
            p = s * 4
            order += [(p, p + 1), (p + 2, p + 3)]
    elif layout == "cut":
        for s in range(sheets):
            a, b = s * 2, (sheets + s) * 2
            order += [(a, b), (b + 1, a + 1)]
    else:
        start = 0
        for size in booklet_sizes(sheets, group):
            first, last = start * 4, (start + size) * 4 - 1
            for i in range(size):
                order += [(last - 2 * i, first + 2 * i),
                          (first + 2 * i + 1, last - 2 * i - 1)]
            start += size
    return [tuple(p if p < count else None for p in pair) for pair in order]


def draw_side(out, pages, slots, gutter=0, size=(HALF, A4_H), marks=(), lines=()):
    """Add one side to out, with pages of the given size. gutter (mm) moves text away from the fold or bound edge."""
    width, height = size
    doc, order, number_height = (pages.doc, pages.order, pages.number_height) if isinstance(pages, BookPages) else (pages, None, None)
    columns = 4 if len(slots) == 8 else 2
    sheet = out.new_page(width=width * columns, height=height * (len(slots) // columns))
    for name in ("helv", "hebo"):  # before the pages: fonts with these names inside them would count as the sheet's own
        sheet.insert_font(fontname=name)
    for slot, number in enumerate(slots):
        if number is None:
            continue
        page = pages[number].rect
        left, top = slot % columns * width, slot // columns * height
        scale = min(width / page.width, height / page.height)
        # Right-hand pages (1, 3, 5...) are bound on their left edge, and the reverse.
        shift = gutter * MM * (1 if number % 2 == 0 else -1)
        x = left + (width - page.width * scale) / 2 + shift
        y = top + (height - page.height * scale) / 2
        target = pymupdf.Rect(x, y, x + page.width * scale, y + page.height * scale)
        visible = target & pymupdf.Rect(left, top, left + width, top + height)
        clip = pymupdf.Rect((visible.x0 - x) / scale, (visible.y0 - y) / scale,
                            (visible.x1 - x) / scale, (visible.y1 - y) / scale)
        if pages[number].get_contents():
            sheet.show_pdf_page(visible, doc, order[number] if order else number, clip=clip + (page.x0, page.y0, page.x0, page.y0))
        if number_height is not None and number >= pages.first_number:
            text, points = str(number + 1), 6.5 * scale
            sheet.insert_text((x + (page.width * scale - pymupdf.get_text_length(text, "helv", points)) / 2,
                               y + (page.height - number_height) * scale), text, fontname="helv", fontsize=points, color=(.25, .25, .25))
    for line in lines:
        draw_line(sheet, line, size)
    for spot, booklet in marks:
        # On the fold, a step lower for each booklet, so a stack in the right order shows a staircase.
        # It starts below the label of the fold line.
        x, top = middle_of(spot, sheet, size)
        start = max(height * 0.22, 32 * MM)
        y = top + start + min(height * 0.055, (height - start - 8 * MM) / 13) * ((booklet - 1) % 13)
        sheet.draw_rect((x - 1.2 * MM, y, x + 1.2 * MM, y + 5 * MM), color=None, fill=(0, 0, 0))
        text = str(booklet)
        sheet.insert_text((x - pymupdf.get_text_length(text, "hebo", 6) / 2, y + 5 * MM + 6), text,
                          fontname="hebo", fontsize=6)
    return sheet


def impose_steps(pages, dst, layout, group=8, gutter=0, marks=True, lines=True):
    """Write the finished PDF, yielding (sides done, total) so a window can stay responsive."""
    dst = Path(dst)
    todo = sides(len(pages), layout, group)
    if layout == "spread":
        gutter = 0
    marked = print_marks(len(pages), layout, group, marks, lines)
    part = dst.with_name(dst.name + ".part")
    try:
        with pymupdf.open() as out:
            for done, (pair, mark) in enumerate(zip(todo, marked), 1):
                draw_side(out, pages, pair, gutter, cell(layout), *mark)
                yield done, len(todo)
            out.save(part, garbage=3, deflate=True)
        os.replace(part, dst)
    except PermissionError as error:
        raise ConvertError(f"Could not write to:\n{dst}\n\nIf that PDF is open in another program, "
                           "close it and try again.") from error
    finally:
        part.unlink(missing_ok=True)


def open_trimmed(path, layout, margin):
    """The pages of a PDF without their empty edges."""
    from pdf_trim import Trimmed  # it needs this module
    with open_pages(path) as source:
        work = Trimmed(source, cell(layout), margin)
        for _ in work.steps():
            pass
        return BookPages(work.doc)


def impose(src, dst, layout, group=8, gutter=0, opts=None, marks=True, lines=True, trim_margin=None):
    """opts: for pages that Calibre made. trim_margin: cut the empty edges off a PDF and leave this many mm."""
    with (open_converted(src, opts) if opts else open_pages(src) if trim_margin is None else open_trimmed(src, layout, trim_margin)) as pages:
        for _ in impose_steps(pages, dst, layout, group, gutter, marks, lines):
            pass
        return len(pages), sheets_needed(len(pages), layout)


def output_name(book, layout):
    return f"{book.stem} - {paper(layout).upper()} {layout}.pdf"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("book", type=Path, help="EPUB, any other ebook Calibre reads, or a PDF")
    ap.add_argument("-o", "--output", type=Path, help="default: '<book> - <size> <layout>.pdf' beside the book")
    ap.add_argument("--layout", choices=list(AFTER), default="spread",
                    help="pocket makes an A6 book, the others A5")
    ap.add_argument("--font-size", type=float, default=11, help="approximate body text size in points (default 11)")
    ap.add_argument("--margin", type=float, help="page margin in mm (default 13, for a PDF 8)")
    ap.add_argument("--spacing", choices=list(SPACINGS), default="book", help="line spacing (default: as in the book)")
    ap.add_argument("--font", default="", help="for example Georgia (default: as in the book)")
    ap.add_argument("--group", type=int, default=8, help="booklet and pocket: most sheets in one booklet (default 8)")
    ap.add_argument("--one-booklet", action="store_true", help="booklet and pocket: do not split into booklets")
    ap.add_argument("--no-marks", action="store_true", help="no booklet marks on the spine")
    ap.add_argument("--no-lines", action="store_true", help="no cut and fold lines")
    ap.add_argument("--all-sections", action="store_true", help="also print the contents, copyright page, credits...")
    ap.add_argument("--new-page-chapters", action="store_true", help="start every chapter on a new page")
    ap.add_argument("--small-pictures", action="store_true", help="make large pictures smaller")
    ap.add_argument("--gutter", type=float, default=0, help="extra mm at the fold or bound edge (default 0)")
    ap.add_argument("--no-trim", action="store_true", help="PDF: keep the empty edges, so the text is smaller")
    ap.add_argument("--no-page-numbers", action="store_true")
    ap.add_argument("--no-cover", action="store_true")
    ap.add_argument("--no-hyphens", action="store_true")
    ap.add_argument("--open", action="store_true", help="open the PDF when it is done")
    args = ap.parse_args()

    if not args.book.is_file():
        ap.error(f"file not found: {args.book}")
    if args.one_booklet:
        args.group = 1_000_000
    if args.group < 1:
        ap.error("--group must be at least 1")
    out = args.output or args.book.with_name(output_name(args.book, args.layout))
    if out.resolve() == args.book.resolve():
        ap.error("the output would overwrite the book")

    pdf = args.book.suffix.lower() == ".pdf"
    if args.margin is None:
        args.margin = 8 if pdf else 13
    if not 0 <= args.margin <= 40:
        ap.error("--margin must be from 0 to 40")

    opts = TextOptions(args.font_size, args.margin, args.spacing, not args.no_page_numbers,
                       not args.no_cover, not args.no_hyphens, paper(args.layout), args.font,
                       () if args.all_sections or args.book.suffix.lower() != ".epub" else trim.suggested(trim.sections(args.book)),
                       not args.new_page_chapters, args.small_pictures)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            a5, converted = args.book, None
            if not pdf:
                print(f"Converting to {opts.paper.upper()} pages (a long book can take a minute)...", flush=True)
                a5 = Path(tmp) / "pages.pdf"
                Conversion(args.book, a5, opts).run()
                converted = opts
            count, sheets = impose(a5, out, args.layout, args.group, args.gutter, converted,
                                   not args.no_marks, not args.no_lines, args.margin if pdf and not args.no_trim else None)
    except ConvertError as error:
        sys.exit(str(error))

    print(f"\n{count} {opts.paper.upper()} pages on {sheets} sheets of A4\nSaved: {out}\n\n{flip_advice(args.layout)}\n{AFTER[args.layout]}")
    if args.open:
        os.startfile(out.resolve())


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    main()
