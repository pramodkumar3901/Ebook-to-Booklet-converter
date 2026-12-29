"""python -m unittest   (uses an imaginary book instead of Calibre)"""
import unittest

from a5print import POCKET, SPACINGS, sheets_needed
from finder import BOOK_FONTS, MAX_TRIES, Choice, Finder, choices


def pretend_pages(choice, letters=1_150_000, extra=25):
    """Real books differ from the estimate: pages that are partly empty, and lines that break early."""
    return round(letters * choice.space * 1.08 * (1.04 if choice.layout == POCKET else 1)) + extra


def search(layout, sheets, known=()):
    finder = Finder(layout, sheets, BOOK_FONTS, known)
    while (choice := finder.next()) is not None:
        finder.report(choice, pretend_pages(choice))
    return finder


class Suggestions(unittest.TestCase):
    def test_fits_and_is_nearly_the_best_possible(self):
        for layout in ("booklet", POCKET, "cut", "spread"):
            for sheets in (70, 85, 100, 130, 200):
                finder = search(layout, sheets)
                choice, pages, fits = finder.result()
                possible = [c.comfort for c in finder.options if sheets_needed(pretend_pages(c), layout) <= sheets]
                self.assertEqual(fits, bool(possible), (layout, sheets))
                if fits:
                    self.assertLessEqual(sheets_needed(pages, layout), sheets)
                    self.assertGreater(choice.comfort, max(possible) - 3, (layout, sheets))
                self.assertLessEqual(len(finder.tried), MAX_TRIES)

    def test_more_paper_is_never_worse(self):
        comfort = [search("booklet", sheets).result()[0].comfort for sheets in (80, 100, 120, 150, 200)]
        for less, more in zip(comfort, comfort[1:]):
            self.assertGreaterEqual(more, less - 3)

    def test_impossible_limit_gives_the_smallest(self):
        finder = search("booklet", 5)
        choice, pages, fits = finder.result()
        self.assertFalse(fits)
        self.assertEqual(pages, min(finder.tried.values()))
        self.assertFalse(finder.has_room())

    def test_generous_limit(self):
        self.assertTrue(search("booklet", 1000).has_room())

    def test_printable_edges_and_sizes(self):
        for layout in ("booklet", POCKET, "cut", "spread"):
            for choice in choices(layout, BOOK_FONTS):
                self.assertGreaterEqual(choice.margin - choice.gutter, 5)
                self.assertGreaterEqual(choice.gutter, 0)
                self.assertIn(choice.spacing, SPACINGS)

    def test_larger_text_beats_airy_small_text(self):
        close = Choice(POCKET, "Times New Roman", 8.25, "tight", 7, 2)
        airy = Choice(POCKET, "Georgia", 6.75, "roomy", 7, 2)
        self.assertGreater(close.comfort, airy.comfort)


if __name__ == "__main__":
    unittest.main()
