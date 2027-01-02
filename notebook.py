"""Pages for an empty notebook: ruled, dotted, boxed and other papers, at their exact size."""
import html
import math
from dataclasses import dataclass, replace

import pymupdf

from a5print import MM, BookPages, cell, pieces
from theme import rgb

# name, usual spacing in mm (None: not used), what the spacing measures, description
STYLES = {
    "ruled": ("Ruled", 7, "Line spacing", "Single lines. 7 mm suits most handwriting, 8 mm is wide."),
    "double": ("Double ruled", 10, "Line spacing", "Two lines for each row of writing, to keep small letters even."),
    "four": ("Four lines", 3.5, "Gap between lines", "Sets of four lines, for learning to write letters."),
    "blank": ("Blank", None, "", "Empty pages, for sketching."),
    "dots": ("Dotted", 5, "Dot spacing", "A grid of dots, for bullet journals."),
    "boxed": ("Boxed", 5, "Box size", "Squares, for maths and drawings."),
    "graph": ("Graph", 2, "Box size", "Small squares with a stronger line every 5 squares."),
    "isometric": ("Isometric", 5, "Triangle size", "Triangles, for 3D sketches and patterns."),
    "cornell": ("Cornell", 7, "Line spacing", "Notes, a column for key words, and room for a summary."),
    "checklist": ("Checklist", 8, "Line spacing", "Lines with a box to tick."),
    "planner": ("Day planner", None, "", "Hours, things to do and notes for one day on each page."),
    "music": ("Music", 2, "Gap between lines", "Staves of five lines."),
}
WITH_MARGIN_LINE = ("ruled", "double", "four")
COLOURS = {"Grey": "#aab3b7", "Blue": "#93bbdc", "Green": "#9cc7a8", "Brown": "#cbb295", "Dark grey": "#6c767b", "Black": "#000000"}
WEIGHTS = {"Thin": 0.3, "Normal": 0.5, "Thick": 0.9}
RED = "#df8a80"
SPACING_LIMITS = 1, 20
SHEET_LIMITS = 1, 200


@dataclass(frozen=True)
class Options:
    style: str = "ruled"
    spacing: float = 7
    left: str = ""  # style of the left-hand pages; empty for the same
    margin: int = 7
    colour: str = "Grey"
    weight: str = "Normal"
    margin_line: bool = False
    date: bool = False
    page_numbers: bool = False
    title_page: bool = False
    title: str = ""
    sheets: int = 10
    layout: str = "booklet"


def stroke(page, segments, colour, width, dashes=None, cap=0):
    if segments:
        shape = page.new_shape()
        for a, b in segments:
            shape.draw_line(a, b)
        shape.finish(color=rgb(colour), width=width, dashes=dashes, lineCap=cap, closePath=False)
        shape.commit()


def steps(start, end, by):
    """start, start + by, ... up to end, allowing for rounding."""
    return [start + i * by for i in range(int((end - start) / by + 1e-6) + 1)] if end >= start else []


def level(ys, left, right):
    return [((left, y), (right, y)) for y in ys]


def centred(start, end, by):
    """Whole steps in the middle of the space, so that no box is cut off."""
    spare = (end - start) % by
    if by - spare < 1e-6:
        spare = 0
    return steps(start + spare / 2, end, by)


def slanted(box, by, direction):
    """Lines at 60 degrees through the box, meeting the level lines in triangles of size by."""
    slope = math.sqrt(3) * direction
    result, reach = [], box.height / math.sqrt(3)
    first = -math.ceil(reach / by) - 1
    for i in range(first, math.ceil((box.width + reach) / by) + 2):
        x0 = box.x0 + i * by  # where it crosses the top (direction 1) or the bottom (-1)
        y0 = box.y0 if direction > 0 else box.y1
        ends = []
        for x in (box.x0, box.x1):
            y = y0 + (x - x0) * slope
            if box.y0 - 1e-6 <= y <= box.y1 + 1e-6:
                ends.append((x, y))
        for y in (box.y0, box.y1):
            x = x0 + (y - y0) / slope
            if box.x0 + 1e-6 < x < box.x1 - 1e-6:
                ends.append((x, y))
        if len(ends) == 2:
            result.append(tuple(ends))
    return result


def squares(page, corners, size, colour, width):
    for x, y in corners:
        page.draw_rect((x, y, x + size, y + size), color=rgb(colour), width=width)


def draw_paper(page, style, box, by, colour, width, labels=True):
    """Fill box with a paper style. by: the spacing, in the units of the page."""
    left, top, right, bottom = box
    if style == "ruled":
        stroke(page, level(steps(top + by, bottom, by), left, right), colour, width)
    elif style == "double":
        rows = steps(top + by * .6, bottom - by * .4, by)
        stroke(page, level([y + d for y in rows for d in (0, by * .4)], left, right), colour, width)
    elif style == "four":
        rows = centred(top, bottom - by * 3, by * 4.6)
        stroke(page, level([y + by * i for y in rows for i in (1, 2)], left, right), colour, width)
        stroke(page, level([y + by * i for y in rows for i in (0, 3)], left, right), RED, width)
    elif style == "dots":
        columns = centred(left, right, by)
        # A line of dashes without length and with round ends is a row of dots, and stays small in the file.
        stroke(page, [((columns[0], y), (columns[-1] + width / 2, y)) for y in centred(top, bottom, by)], colour, width * 3, f"[0 {by:.4f}] 0", cap=1)
    elif style in ("boxed", "graph"):
        bold = 5 if style == "graph" else 1
        # Whole groups of 5 on graph paper, unless the box is smaller than one group.
        xs, ys = ([v for v in centred(a, b, by * bold)] for a, b in ((left, right), (top, bottom)))
        if len(xs) < 2 or len(ys) < 2:
            xs, ys, bold = centred(left, right, by), centred(top, bottom, by), 1
        if bold > 1:
            fine = level(steps(ys[0], ys[-1], by), xs[0], xs[-1]) + [((x, ys[0]), (x, ys[-1])) for x in steps(xs[0], xs[-1], by)]
            stroke(page, fine, colour, width * .5)
        stroke(page, level(ys, xs[0], xs[-1]) + [((x, ys[0]), (x, ys[-1])) for x in xs], colour, width * (1.5 if bold > 1 else 1), cap=2)
    elif style == "isometric":
        row = by * math.sqrt(3) / 2
        ys = steps(top, bottom, row * 2)  # an even number of rows, so both slants meet on every level line
        inside = pymupdf.Rect(left, top, right, ys[-1])
        if inside.height > 0:
            stroke(page, level(steps(top, inside.y1, row), left, right) + slanted(inside, by, 1) + slanted(inside, by, -1), colour, width * .8)
    elif style == "cornell":
        wide, high = right - left, bottom - top
        cue, start, end = left + wide * .28, top + min(high * .1, by * 1.7), bottom - high * .2
        stroke(page, level(steps(start + by, end - by * .3, by), cue, right), colour, width)
        stroke(page, [((left, start), (right, start)), ((left, end), (right, end)), ((cue, start), (cue, end))], colour, width * 2)
    elif style == "checklist":
        ys, size = steps(top + by, bottom, by), by * .5
        stroke(page, level(ys, left + by, right), colour, width)
        squares(page, [(left, y - size - by * .12) for y in ys], size, colour, width * 1.4)
    elif style == "music":
        rows = centred(top, bottom - by * 4, by * 10)
        stroke(page, level([y + by * i for y in rows for i in range(5)], left, right), colour, width)
    elif style == "planner":
        planner(page, box, colour, width, labels)


def planner(page, box, colour, width, labels):
    left, top, right, bottom = box
    wide, high = right - left, bottom - top
    middle, gap, size = left + wide * .54, wide * .05, min(8, wide * .03)
    hours = range(6, 23) if labels else range(6)
    head = size * 2 if labels else 0
    by = (high - head) / len(hours)
    ys = [top + head + by * (i + 1) for i in range(len(hours))]
    stroke(page, level(ys, left, middle), colour, width)
    todo = top + head + (high - head) * .45
    rows = steps(top + head + by, todo, by)
    stroke(page, level(rows, middle + gap + by * .8, right), colour, width)
    squares(page, [(middle + gap, y - by * .62) for y in rows], by * .5, colour, width * 1.4)
    notes = rows[-1] + head + by * .6 if rows else top
    stroke(page, level(steps(notes + by, bottom + .01, by), middle + gap, right), colour, width)
    if labels:
        ink = (.4, .45, .47)
        for x, y, text in ((left, top + size, "Schedule"), (middle + gap, top + size, "To do"), (middle + gap, notes, "Notes")):
            page.insert_text((x, y), text, fontname="hebo", fontsize=size, color=ink)
        for hour, y in zip(hours, ys):
            page.insert_text((left, y - by * .25), f"{hour:02}", fontname="helv", fontsize=size * .9, color=ink)


def body(size, o):
    """The part of a page inside its margins."""
    edge = o.margin * MM
    return pymupdf.Rect(edge, edge, size[0] - edge, size[1] - max(edge, 8 * MM if o.page_numbers else 0))


def draw_page(doc, size, o):
    page = doc.new_page(width=size[0], height=size[1])
    box, colour, width = body(size, o), COLOURS[o.colour], WEIGHTS[o.weight]
    if o.date:
        y, start = box.y0 + 5 * MM, box.x1 - min(38 * MM, box.width * .5)
        page.insert_text((start - 18, y), "Date", fontname="helv", fontsize=7, color=(.4, .45, .47))
        stroke(page, [((start, y), (box.x1, y))], colour, width)
        box.y0 += 8 * MM
    draw_paper(page, o.style, box, o.spacing * MM, colour, width)
    if o.margin_line and o.style in WITH_MARGIN_LINE:
        x = box.x0 + size[0] * .12
        stroke(page, [((x, 0), (x, size[1]))], RED, max(width, .5) * 1.2)


def draw_title(doc, size, o):
    page = doc.new_page(width=size[0], height=size[1])
    wide, high = size
    if o.title.strip():
        page.insert_htmlbox((wide * .12, high * .2, wide * .88, high * .42),
                            f'<p style="text-align:center;font-family:sans-serif;font-size:{wide * .07:.1f}px">{html.escape(o.title.strip())}</p>')
    left, right = wide * .2, wide * .8
    for i, text in enumerate(("Name", "Subject", "From", "To")):
        y = high * (.62 + .065 * i)
        page.insert_text((left, y), text, fontname="helv", fontsize=min(8, wide * .03), color=(.4, .45, .47))
        stroke(page, [((left + wide * .13, y + 1), (right, y + 1))], COLOURS[o.colour], .6)


class NotebookPages(BookPages):
    """Looks like the pages of a book, but holds only the different designs and the order to use them in."""

    def __init__(self, doc, plan, number_height, first_number):
        self.plan = plan
        super().__init__(doc, number_height)
        self.first_number = first_number

    def arrange(self, removed, kept):
        self.removed, self.kept, self.order = [], frozenset(), self.plan
        return True


def page_count(o):
    return o.sheets * 4 * pieces(o.layout)


def make(o):
    doc, size, count = pymupdf.open(), cell(o.layout), page_count(o)
    draw_page(doc, size, o)
    other = 0
    if o.left and o.left != o.style:
        draw_page(doc, size, replace(o, style=o.left, spacing=STYLES[o.left][1] or o.spacing))
        other = 1
    # Page 1 is a right-hand page, except when two pages simply lie side by side.
    left = 0 if o.layout == "spread" else 1
    plan = [other if i % 2 == left else 0 for i in range(count)]
    if o.title_page:
        draw_title(doc, size, o)
        plan[0] = len(doc) - 1
    return NotebookPages(doc, plan, 5 * MM if o.page_numbers else None, 1 if o.title_page else 0)
