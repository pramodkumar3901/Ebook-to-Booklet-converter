"""Cuts the empty edges off the pages of a PDF, so that the text can be printed larger.

Nothing that is printed on a page is ever cut off. Most pages share one box, so the text keeps the same size and
place throughout the book; a page that needs more room, such as one with a wide table, gets a larger box of its own.
"""
from collections import Counter

import pymupdf

from a5print import MM

DPI = 50  # enough to see where the text ends, and quick
STANDS_OUT = 12  # points
FULL = 0.97  # a page filled this far is a cover or a slide, and is not trimmed


def content_box(page):
    """Where something is printed on the page: a Rect, or None for an empty page."""
    pixels = page.get_pixmap(dpi=DPI, colorspace=pymupdf.csGRAY, alpha=False, annots=False)
    data, width, height = pixels.samples, pixels.width, pixels.height
    rim, line = max(2, height // 40), pixels.stride  # the colour of the paper is what the edges of the page show most
    edges = data[:rim * line] + data[-rim * line:] + b"".join(data[i::line] for i in (*range(rim), *range(width - rim, width)))
    paper = Counter(edges).most_common(1)[0][0]
    if paper < 170:  # a dark page
        return pymupdf.Rect(page.rect)
    # A scan has greyish paper with some noise; clean paper shows even very light things.
    limit = 250 if paper >= 252 else paper - 25
    marks = data.translate(bytes(255 if tone >= limit else 0 for tone in range(256)))
    left, right, rows = width, 0, []
    for y in range(height):
        row = marks[y * pixels.stride:y * pixels.stride + width]
        start = width - len(row.lstrip(b"\xff"))
        if start < width:
            rows.append(y)
            left, right = min(left, start), max(right, len(row.rstrip(b"\xff")))
    if not rows:
        return None
    dot = 72 / DPI
    return pymupdf.Rect((left - 1) * dot, (rows[0] - 1) * dot, (right + 1) * dot, (rows[-1] + 2) * dot) & page.rect


def is_full(box, page):
    return box.width >= page.width * FULL and box.height >= page.height * FULL


def usual(values, last):
    """The outermost value, passing over a few pages that reach much further out than the others."""
    values = sorted(values, reverse=last)
    for i in range(max(1, len(values) // 8) if len(values) >= 4 else 0, 0, -1):
        if abs(values[i] - values[i - 1]) > STANDS_OUT:
            return values[i]
    return values[0]


def crops(boxes, sizes):
    """The part of each page to print. sizes: the page Rects."""
    kinds = {}  # left and right pages can have different margins
    for i, (box, size) in enumerate(zip(boxes, sizes)):
        kinds.setdefault((round(size.width), round(size.height)), ([], []))[i % 2].append(i)
    result = [pymupdf.Rect(size) for size in sizes]
    for sides in kinds.values():
        shared = []
        for pages in sides:
            used = [boxes[i] for i in pages if boxes[i] and not is_full(boxes[i], sizes[i])]
            shared.append(pymupdf.Rect(usual([b.x0 for b in used], False), usual([b.y0 for b in used], False),
                                       usual([b.x1 for b in used], True), usual([b.y1 for b in used], True)) if used else None)
        known = [box for box in shared if box]
        for pages, box in zip(sides, shared):
            if not box:
                continue
            # Both sides get the same size of box and the same height on the page, so the text stays level.
            box.y0, box.y1 = min(b.y0 for b in known), max(b.y1 for b in known)
            spare = max(b.width for b in known) - box.width
            box = pymupdf.Rect(box.x0 - spare / 2, box.y0, box.x1 + spare / 2, box.y1)
            for i in pages:
                if boxes[i] and not is_full(boxes[i], sizes[i]):
                    result[i] = (box | boxes[i]) & sizes[i]
    return result


def fit(crop, page, size, margin):
    """(scale, part of the page, where it goes). A page is never printed smaller than without trimming."""
    whole = min(size[0] / page.width, size[1] / page.height)
    scale = min((size[0] - 2 * margin) / crop.width, (size[1] - 2 * margin) / crop.height, max(1, whole))  # not larger than in the PDF
    if crop == page or scale < whole:  # its own margins are smaller already
        crop, scale = page, whole
    w, h = crop.width * scale, crop.height * scale
    x, y = (size[0] - w) / 2, (size[1] - h) / 2
    return scale, crop, pymupdf.Rect(x, y, x + w, y + h)


class Trimmed:
    """Work through steps() to fill doc with pages of the given size. margin in mm; boxes: from an earlier time."""

    def __init__(self, source, size, margin, boxes=None):
        self.source, self.size, self.margin, self.boxes = source, size, margin * MM, boxes
        self.doc, self.scale, self.before = pymupdf.open(), 1, 1  # scale: of most pages; before: without trimming

    def steps(self):
        """Yields (done, total)."""
        count = len(self.source)
        sizes = [pymupdf.Rect(page.rect) for page in self.source]
        if not self.boxes or len(self.boxes) != count:
            boxes = []
            for i in range(count):
                boxes.append(content_box(self.source[i]))
                yield i + 1, count * 2
            self.boxes = boxes
        scales = []
        for i, crop in enumerate(crops(self.boxes, sizes)):
            page = self.doc.new_page(width=self.size[0], height=self.size[1])
            if self.boxes[i]:
                scale, crop, target = fit(crop, sizes[i], self.size, self.margin)
                page.show_pdf_page(target, self.source, i, clip=crop)
                scales.append((round(scale, 3), round(min(self.size[0] / sizes[i].width, self.size[1] / sizes[i].height), 3)))
            yield count + i + 1, count * 2
        if scales:
            self.scale, self.before = Counter(scales).most_common(1)[0][0]
