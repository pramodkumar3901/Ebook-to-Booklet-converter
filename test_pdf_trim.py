"""python -m unittest   Trims the empty edges of PDFs and checks that nothing gets lost."""
import tempfile
import unittest
from pathlib import Path

import pymupdf

from a5print import BookPages, MM, cell, impose
from pdf_trim import Trimmed, content_box

SIZE = cell("booklet")
MARGIN = 7


def book(count=10, extra=lambda page, i: None, size=(595, 842), left=(90, 60), text=True):
    """Pages with a block of text from 90 to 740 points; left: the margin of the first and second page, and so on."""
    doc = pymupdf.open()
    for i in range(count):
        page = doc.new_page(width=size[0], height=size[1])
        if text:
            x = left[i % 2]
            page.draw_rect((x, 90, x + size[0] - 150, size[1] - 100), color=None, fill=(.3, .3, .3))
        extra(page, i)
    return doc


def trim(doc, margin=MARGIN, size=SIZE):
    work = Trimmed(doc, size, margin)
    done = list(work.steps())
    assert done[-1][0] == done[-1][1]
    return work


class PdfTrim(unittest.TestCase):
    def assert_margins(self, page, margin=MARGIN):
        box = content_box(page)
        self.assertGreater(min(box.x0, box.y0, SIZE[0] - box.x1, SIZE[1] - box.y1), margin * MM - 4)

    def test_larger_and_inside_the_margins(self):
        work = trim(book())
        self.assertGreater(work.scale, work.before * 1.1)
        for page in work.doc:
            self.assert_margins(page)
            box = content_box(page)  # both mirrored margins end up in the middle
            self.assertAlmostEqual(box.x0, SIZE[0] - box.x1, delta=4)

    def test_smaller_margins_give_larger_text(self):
        scales = [trim(book(), margin).scale for margin in (15, 10, 5)]
        self.assertEqual(scales, sorted(scales))
        self.assertLess(scales[0], scales[2])

    def test_nothing_is_cut_off_and_one_wide_page_changes_only_itself(self):
        def wide(page, i):
            if i == 4:
                page.draw_rect((8, 300, 587, 330), color=None, fill=(0, 0, 0))
        plain, work = trim(book()), trim(book(extra=wide))
        self.assertEqual(work.scale, plain.scale)
        box = content_box(work.doc[4])
        self.assertGreater(box.width, 579 * work.before * .98)

    def test_very_light_things_count(self):
        def note(page, i):
            page.draw_rect((20, 20, 60, 30), color=None, fill=(.9, .9, .9))
        for page in trim(book(extra=note)).doc:
            self.assertLess(content_box(page).y0, 40)
            top = page.get_pixmap(clip=(0, 0, SIZE[0] / 3, 60), colorspace=pymupdf.csGRAY).samples
            self.assertTrue(any(220 < tone < 240 for tone in top))

    def test_covers_blank_and_dark_pages(self):
        def special(page, i):
            if i == 0:
                page.draw_rect(page.rect, color=None, fill=(.2, .5, .6))
            elif i == 1:
                page.draw_rect(page.rect, color=None, fill=(0, 0, 0))
        work = trim(book(6, special, text=False))
        self.assertGreater(content_box(work.doc[0]).width, SIZE[0] * .98)
        self.assertGreater(content_box(work.doc[1]).width, SIZE[0] * .98)
        self.assertIsNone(content_box(work.doc[2]))

    def test_never_smaller_than_without_trimming(self):
        work = trim(book(left=(10, 10), extra=lambda page, i: page.draw_rect((10, 10, 585, 832))))
        self.assertAlmostEqual(work.scale, work.before, delta=.002)
        small = trim(book(size=(298, 420), left=(40, 40)))  # an A6 PDF on A5 paper
        self.assertLessEqual(small.scale, 1.42)

    def test_boxes_can_be_used_again(self):
        first = trim(book())
        again = Trimmed(book(), cell("pocket"), 5, first.boxes)
        self.assertEqual(sum(1 for _ in again.steps()), 10)
        self.assertEqual(len(BookPages(again.doc)), 10)

    def test_from_file_to_sheets(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, out = Path(tmp, "in.pdf"), Path(tmp, "out.pdf")
            book(8).save(source)
            ink = []
            for margin in (None, 7):
                self.assertEqual(impose(source, out, "booklet", trim_margin=margin), (8, 2))
                with pymupdf.open(out) as doc:
                    ink.append(sum(doc[0].get_pixmap(dpi=40, colorspace=pymupdf.csGRAY).samples))
            self.assertLess(ink[1], ink[0])  # larger, so less white


if __name__ == "__main__":
    unittest.main()
