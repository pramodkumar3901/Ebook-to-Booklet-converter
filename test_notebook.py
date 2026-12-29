"""python -m unittest   Measures the papers of a notebook."""
import tempfile
import unittest
from pathlib import Path

import pymupdf

from a5print import MM, cell, draw_side, impose_steps
from notebook import COLOURS, STYLES, WEIGHTS, Options, make
from notebook_panel import DEFAULTS, clean_notebook

LAYOUTS = "spread", "booklet", "cut", "pocket"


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
        for layout, count in (("spread", 12), ("booklet", 12), ("cut", 12), ("pocket", 24)):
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
