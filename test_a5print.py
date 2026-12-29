"""python -m unittest   (fast; does not need Calibre)"""
import tempfile
import unittest
from pathlib import Path

import pymupdf

from a5print import (A4_H, A4_W, HALF, MM, booklet_places, booklet_sizes, impose, sheets_needed, sides,
                     spine_marks)


def numbered_pdf(path, count):
    with pymupdf.open() as doc:
        for i in range(count):
            doc.new_page(width=420, height=595).insert_text((180, 300), str(i + 1), fontsize=40)
        doc.save(path)


def printed(count, layout, group=8, gutter=0):
    """Impose a numbered PDF and read back what is really on each side."""
    with tempfile.TemporaryDirectory() as tmp:
        src, dst = Path(tmp, "in.pdf"), Path(tmp, "out.pdf")
        numbered_pdf(src, count)
        impose(src, dst, layout, group, gutter, marks=False, lines=False)
        result = []
        with pymupdf.open(dst) as doc:
            for page in doc:
                side = [None, None]
                for word in page.get_text("words"):
                    side[int(word[0] > A4_W / 2)] = (int(word[4]), word[0])
                result.append(tuple(side))
        return result


def printed_pocket(count, group=8):
    """The same for A6: each side as (top left, top right, bottom left, bottom right)."""
    with tempfile.TemporaryDirectory() as tmp:
        src, dst = Path(tmp, "in.pdf"), Path(tmp, "out.pdf")
        numbered_pdf(src, count)
        impose(src, dst, "pocket", group, marks=False, lines=False)
        result = []
        with pymupdf.open(dst) as doc:
            for page in doc:
                assert abs(page.rect.width - A4_H) < 0.01 and abs(page.rect.height - A4_W) < 0.01
                side = [None] * 4
                for word in page.get_text("words"):
                    side[int(word[0] > A4_H / 2) + 2 * int(word[1] > A4_W / 2)] = int(word[4])
                result.append(tuple(side))
        return result


def folded(result, group):
    """Read (left, right) sides, given as front, back, front, back..., after folding each group."""
    book, start = [], 0
    for size in booklet_sizes(len(result) // 2, group):
        fold, first, last = result[start:start + size * 2], [], []
        start += size * 2
        for front, back in zip(fold[::2], fold[1::2]):
            # The paper turns around its upright edge, so back-left is behind front-right.
            first += [front[1], back[0]]
            last = [back[1], front[0]] + last
        book += first + last
    return book


def numbers(result):
    return [tuple(p and p[0] for p in side) for side in result]


class Booklets(unittest.TestCase):
    def test_sizes_are_even_and_within_the_limit(self):
        for sheets in range(1, 130):
            for group in (1, 5, 8, 10, 20):
                sizes = booklet_sizes(sheets, group)
                self.assertEqual(sum(sizes), sheets)
                self.assertEqual(len(sizes), -(-sheets // group))
                self.assertLessEqual(max(sizes), group)
                self.assertLessEqual(max(sizes) - min(sizes), 1)
        self.assertEqual(booklet_sizes(100, 20), [20] * 5)
        self.assertEqual(booklet_sizes(17, 8), [6, 6, 5])  # not 8, 8, 1

    def test_marks_are_on_the_outside_of_each_booklet_once(self):
        for layout in ("booklet", "pocket"):
            for count in (4, 40, 101, 400):
                marks, order = spine_marks(count, layout, 8), sides(count, layout, 8)
                places = booklet_places(count, layout, 8)
                self.assertEqual(len(marks), len(order))
                self.assertEqual(len(places), len(order))
                booklets = places[0][0][1]
                found = sorted(booklet for side in marks for _, booklet in side)
                self.assertEqual(found, list(range(1, booklets + 1)) if booklets > 1 else [])
                firsts = {}  # first page of each booklet, which must be beside its mark
                for side, slots in zip(marks, order):
                    for row, booklet in side:
                        firsts[booklet] = slots[row * 2 + 1]
                self.assertEqual(list(firsts.values()) and [firsts[b] for b in found], sorted(firsts.values()))

    def test_marks_are_printed(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, dst = Path(tmp, "in.pdf"), Path(tmp, "out.pdf")
            numbered_pdf(src, 60)
            impose(src, dst, "booklet", 8, lines=False)
            with pymupdf.open(dst) as doc:
                bars = [(i, round(d["rect"].x0 + d["rect"].x1), d["rect"].y0) for i, p in enumerate(doc) for d in p.get_drawings()]
            self.assertEqual([b[0] for b in bars], [0, 16])
            self.assertTrue(all(b[1] == round(A4_W) for b in bars))
            self.assertLess(bars[0][2], bars[1][2])


class Layouts(unittest.TestCase):
    def assert_book(self, book, count):
        self.assertEqual(book[:count], list(range(1, count + 1)))
        self.assertFalse(any(book[count:]))

    def test_every_page_once(self):
        for layout in ("spread", "cut", "booklet", "pocket"):
            for count in range(1, 150):
                result = sides(count, layout)
                self.assertEqual(sorted(p for s in result for p in s if p is not None), list(range(count)))
                self.assertEqual(len(result), 2 * sheets_needed(count, layout))

    def test_spread(self):
        self.assertEqual(numbers(printed(6, "spread")), [(1, 2), (3, 4), (5, 6), (None, None)])

    def test_booklet_12_pages(self):
        self.assertEqual(numbers(printed(12, "booklet")),
                         [(12, 1), (2, 11), (10, 3), (4, 9), (8, 5), (6, 7)])

    def test_booklet_reads_in_order_when_folded(self):
        for count, group in ((10, 8), (33, 8), (100, 8), (101, 5), (100, 25)):
            self.assert_book(folded(numbers(printed(count, "booklet", group)), group), count)

    def test_pocket_8_pages(self):
        self.assertEqual(printed_pocket(8), [(8, 1, 6, 3), (2, 7, 4, 5)])

    def test_pocket_reads_in_order_when_cut_and_folded(self):
        for count, group in ((3, 8), (8, 8), (12, 8), (33, 8), (64, 8), (100, 5), (101, 8), (200, 6)):
            result = printed_pocket(count, group)
            stack = [side[:2] for side in result] + [side[2:] for side in result]  # top pile first
            self.assert_book(folded(stack, group), count)

    def test_cut_reads_in_order_when_stacked(self):
        for count in (5, 8, 33, 100):
            result = numbers(printed(count, "cut"))
            left = [p for f, b in zip(result[::2], result[1::2]) for p in (f[0], b[1])]
            right = [p for f, b in zip(result[::2], result[1::2]) for p in (f[1], b[0])]
            self.assert_book(left + right, count)

    def test_gutter_moves_text_off_the_fold(self):
        plain, moved = printed(12, "booklet"), printed(12, "booklet", gutter=5)
        for before, after in zip(plain, moved):
            self.assertAlmostEqual(before[0][1] - after[0][1], 5 * MM, delta=0.1)  # left page goes left
            self.assertAlmostEqual(after[1][1] - before[1][1], 5 * MM, delta=0.1)  # right page goes right
        self.assertLess(HALF, moved[0][1][1])


class OneBooklet(unittest.TestCase):
    def test_whole_book_folds_as_one(self):
        for count in (10, 200):
            result = printed(count, "booklet", 1_000_000)
            self.assertEqual([n[0] for n in folded(result, 1_000_000) if n], list(range(1, count + 1)))
        halves = sides(80, "pocket", 1_000_000)
        stack = [s[:2] for s in halves] + [s[2:] for s in halves]  # top pile on the bottom pile
        self.assertEqual(stack[0], (79, 0))
        self.assertEqual(stack, sides(80, "booklet", 1_000_000))
        self.assertFalse(any(spine_marks(200, "booklet", 1_000_000)))


if __name__ == "__main__":
    unittest.main()
