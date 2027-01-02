"""python -m unittest   Measures the papers of a notebook."""
import tempfile
import unittest
from pathlib import Path

import pymupdf

from a5print import A4_H, A4_W, MM, booklet_sizes, cell, draw_side, impose_steps, print_marks, sides
from notebook import COLOURS, STYLES, WEIGHTS, Options, make
from notebook_panel import DEFAULTS, clean_notebook

LAYOUTS = "spread", "booklet", "cut", "pocket", "tiny"


def level_lines(page):
    """Heights of the level lines, in mm."""
    ys = {round(item[1].y / MM, 2) for d in page.get_drawings() for item in d["items"] if item[0] == "l" and abs(item[1].y - item[2].y) < .01}
    return sorted(ys)


class Notebook(unittest.TestCase):
    def test_lines_are_exactly_apart(self):
        for style, expected in (("ruled", 7), ("boxed", 5), ("dots", 5), ("checklist", 8)):
            with make(Options(style=style, spacing=expected)) as pages:
                ys = level_lines(pages[0])
                gaps = [b - a for a, b in zip(ys, ys[1:]) if b - a > 2] if style != "checklist" else [8]
                self.assertGreater(len(ys), 15)
                for gap in gaps:
                    self.assertAlmostEqual(gap, expected, delta=.03, msg=style)

    def test_everything_stays_inside_the_margins(self):
        for style in STYLES:
            for layout in LAYOUTS:
                for spacing, margin in ((1, 0), (STYLES[style][1] or 7, 7), (20, 25)):
                    with make(Options(style=style, spacing=spacing, margin=margin, layout=layout, date=True, sheets=1)) as pages:
                        width, height = cell(layout)
                        inside = pymupdf.Rect(0, 0, width, height) + (margin * MM - 2, margin * MM - 2, 2 - margin * MM, 2 - margin * MM)
                        for drawing in pages[0].get_drawings():
                            for item in drawing["items"]:
                                for point in item[1:3] if item[0] == "l" else [item[1].tl, item[1].br]:
                                    self.assertTrue(inside.x0 <= point.x <= inside.x1 and inside.y0 <= point.y <= inside.y1, (style, layout, spacing, point))

    def test_page_count_and_sides(self):
        for layout, count in (("spread", 12), ("booklet", 12), ("cut", 12), ("pocket", 24), ("tiny", 48)):
            with make(Options(sheets=3, layout=layout, left="blank", title_page=True)) as pages:
                self.assertEqual(len(pages), count)
                self.assertIn("Name", pages[0].get_text())
                blank = [i for i in range(1, count) if not pages[i].get_contents()]
                self.assertEqual(blank, [i for i in range(1, count) if i % 2 == (0 if layout == "spread" else 1)])

    def test_numbers(self):
        for title_page, first in ((False, "1"), (True, "")):
            with make(Options(style="blank", page_numbers=True, title_page=title_page)) as pages, pymupdf.open() as out:
                side = draw_side(out, pages, (None, 0))
                self.assertEqual("".join(w[4] for w in side.get_text("words") if w[4].isdigit()), first)
                self.assertIn("8", draw_side(out, pages, (7, 2)).get_text())  # also on a blank page

    def test_a_thick_notebook_is_a_small_file(self):
        with tempfile.TemporaryDirectory() as tmp, make(Options(style="graph", sheets=60, layout="pocket")) as pages:
            for _ in impose_steps(pages, Path(tmp, "n.pdf"), "pocket"):
                pass
            self.assertLess(Path(tmp, "n.pdf").stat().st_size, 500_000)

    def printed_tiny(self, sheets, group):
        """What is really on each side: 8 page numbers, row by row."""
        with tempfile.TemporaryDirectory() as tmp, make(Options(style="blank", layout="tiny", sheets=sheets, page_numbers=True)) as pages:
            for _ in impose_steps(pages, Path(tmp, "n.pdf"), "tiny", group, marks=False, lines=False):
                pass
            result = []
            with pymupdf.open(Path(tmp, "n.pdf")) as doc:
                for page in doc:
                    self.assertAlmostEqual(page.rect.width, A4_W, delta=.01)
                    self.assertAlmostEqual(page.rect.height, A4_H, delta=.01)
                    side = [None] * 8
                    for word in page.get_text("words"):
                        side[int((word[0] + word[2]) / 2 // (A4_W / 4)) + 4 * int(word[1] > A4_H / 2)] = int(word[4])
                    result.append(side)
            return result

    def test_tiny_reads_in_order_when_cut_piled_and_folded(self):
        for sheets, group in ((1, 8), (2, 8), (3, 5), (5, 6), (10, 8), (4, 1_000_000)):
            printed = self.printed_tiny(sheets, group)
            stack = []  # (front, back) of each sheet, as 2 rows of 4 pages; the back as seen after turning it like a book page
            for front, back in zip(printed[::2], printed[1::2]):
                stack.append(([front[:4], front[4:]], [back[:4], back[4:]]))
            # Down the middle, left pile on the right pile. Behind the left half of the front is the right half of the back.
            stack = [([r[:2] for r in f], [r[2:] for r in b]) for f, b in stack] + [([r[2:] for r in f], [r[:2] for r in b]) for f, b in stack]
            # Across, top pile on the bottom pile.
            stack = [(f[0], b[0]) for f, b in stack] + [(f[1], b[1]) for f, b in stack]
            book, start = [], 0
            for size in booklet_sizes(len(stack), group):
                first, last = [], []
                for front, back in stack[start:start + size]:
                    first += [front[1], back[0]]
                    last = [back[1], front[0]] + last
                book, start = book + first + last, start + size
            self.assertEqual(book, list(range(1, sheets * 16 + 1)), (sheets, group))

    def test_tiny_marks_are_beside_the_first_page_of_each_booklet(self):
        marks, order = print_marks(160, "tiny", 6), sides(160, "tiny", 6)
        first = {booklet: order[side][spot * 2 + 1] for side, (spine, _) in enumerate(marks) for spot, booklet in spine}
        self.assertEqual(len(first), len(booklet_sizes(40, 6)))
        self.assertEqual([first[b] for b in sorted(first)], sorted(first.values()))
        for side, (_, lines) in enumerate(marks):
            self.assertEqual([line[0] for line in lines[:2]] == ["down", "across"], side % 2 == 0)

    def test_sheet_text_keeps_its_font(self):
        with make(Options(date=True, page_numbers=True)) as pages, pymupdf.open() as out:
            side = draw_side(out, pages, (None, 0))  # the page itself has a font with the same name
            fonts = {span["font"] for block in side.get_text("dict")["blocks"] for line in block["lines"] for span in line["spans"]}
            self.assertEqual(fonts, {"Helvetica"})

    def test_titles_in_any_script(self):
        with make(Options(title_page=True, title="<b> & गणित")) as pages:
            self.assertIn("<b> &", pages[0].get_text())

    def test_damaged_settings(self):
        self.assertEqual(clean_notebook("?"), DEFAULTS)
        bad = {"style": "x", "spacing": 900, "margin": True, "colour": 3, "sheets": 0, "left": "no", "weight": None, "date": 1}
        self.assertEqual(clean_notebook(bad), DEFAULTS)
        good = {**DEFAULTS, "style": "dots", "spacing": 4.5, "left": "ruled", "colour": list(COLOURS)[-1], "weight": list(WEIGHTS)[0], "sheets": 7}
        self.assertEqual(clean_notebook(good), good)


if __name__ == "__main__":
    unittest.main()
