"""python -m unittest   Removing pages and putting them back."""
import unittest

import pymupdf

from a5print import BookPages, Extra, cell, draw_side, sides


def book(count=12, numbers=20):
    doc = pymupdf.open()
    for i in range(count):
        doc.new_page(width=420, height=595).insert_text((100, 200), f"text{i}", fontsize=20)
    return BookPages(doc, numbers)


def printed(pages, layout):
    """(text, page number) of every page, in the order of the sides."""
    found = []
    with pymupdf.open() as out:
        for slots in sides(len(pages), layout):
            sheet = draw_side(out, pages, slots, 0, cell(layout))
            words = sheet.get_text("words")
            texts = [w for w in words if w[4].startswith("text")]
            for t in texts:
                numbers = [w for w in words if w[4].isdigit() and abs(w[0] - t[0]) < 150 and 0 < w[1] - t[1] < 400]
                found.append((int(t[4][4:]), int(min(numbers, key=lambda w: w[1])[4]) if numbers else None))
    return found


class Pages(unittest.TestCase):
    def test_the_rest_moves_up_and_is_renumbered(self):
        for layout in ("spread", "booklet", "cut", "pocket"):
            with book() as pages:
                self.assertEqual(sorted(printed(pages, layout)), [(i, i + 1 if i else None) for i in range(12)])
                pages.arrange([3, 0, 7], ())
                left = [1, 2, 4, 5, 6, 8, 9, 10, 11]
                self.assertEqual(sorted(printed(pages, layout)), [(real, n if n > 1 else None) for n, real in enumerate(left, 1)])
                pages.arrange([3], ())
                self.assertEqual(len(pages), 11)

    def test_one_page_must_stay(self):
        with book(3) as pages:
            self.assertTrue(pages.arrange([0, 1], ()))
            self.assertFalse(pages.arrange([0, 1, 2], ()))
            self.assertEqual(pages.removed, [0, 1])

    def test_pages_are_recognised_after_another_conversion(self):
        with book(6) as old, book(9, None) as new:
            self.assertEqual(new.find([old.name(4), "unknown-1", old.name(2)]), [4, 2])

    def test_equal_pages_are_told_apart(self):
        with pymupdf.open() as doc:
            for _ in range(3):
                doc.new_page().insert_text((50, 50), "same")
            pages = BookPages(doc)
            self.assertEqual(pages.find([pages.name(1)]), [1])

    def test_extras_are_out_until_put_back(self):
        with book(8) as source:
            pages = BookPages(source.doc, None, [Extra("toc", "Contents", "contents", (1, 2)), Extra("c", "Copyright", "copyright", (7,))])
            self.assertEqual(pages.order, [0, 3, 4, 5, 6])
            pages.arrange([4], ("toc",))
            self.assertEqual(pages.order, [0, 1, 2, 3, 5, 6])
            self.assertEqual(pages.extra_of(2).href, "toc")
            self.assertFalse(pages.arrange([0, 3, 4, 5, 6], ()))


if __name__ == "__main__":
    unittest.main()
