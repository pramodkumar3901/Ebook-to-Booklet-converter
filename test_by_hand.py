"""python -m unittest   Follows the paper through a printer that prints one side at a time."""
import tempfile
import unittest
from pathlib import Path

import pymupdf

from a5print import A4_H, A4_W
from by_hand import names, save_steps, write_test

WIDTH, HEIGHT = A4_H, A4_W


def source(path, count):
    """Each page has its number near the top and 'low' near the bottom."""
    with pymupdf.open() as doc:
        for i in range(count):
            page = doc.new_page(width=420, height=595)
            page.insert_text((200, 80), str(i + 1), fontsize=30)
            page.insert_text((200, 540), "low", fontsize=30)
        doc.save(path)


def words(page, apart=325):
    """Book page number -> (centre of the number, centre of the nearest 'low')."""
    centre = lambda w: ((w[0] + w[2]) / 2, (w[1] + w[3]) / 2)
    found = page.get_text("words")
    lows = [centre(w) for w in found if w[4] == "low"]
    result = {}
    for w in found:
        if w[4].isdigit():
            c = centre(w)
            result[int(w[4])] = c, min(lows, key=lambda l: abs(((l[0] - c[0]) ** 2 + (l[1] - c[1]) ** 2) ** .5 - apart))
    return result


def print_by_hand(count, layout, reverses, upside_down, group=8, answers=None):
    """Return sheets as (front words, back words), with back points as seen through the paper from the front."""
    reverse_setting, upside_setting = answers or (reverses, upside_down)
    with tempfile.TemporaryDirectory() as tmp:
        source(Path(tmp, "in.pdf"), count)
        with pymupdf.open(Path(tmp, "in.pdf")) as pages:
            for _ in save_steps(pages, Path(tmp, "out"), layout, group, 0, False, reverse_setting, upside_setting, lines=False):
                pass
        with pymupdf.open(Path(tmp, "out fronts.pdf")) as f, pymupdf.open(Path(tmp, "out backs.pdf")) as b:
            assert len(f) == len(b) and all(abs(p.rect.width - WIDTH) < .01 for d in (f, b) for p in d)
            fronts, backs = [[words(p, 230 if layout == "tiny" else 325) for p in d] for d in (f, b)]
        if reverses:  # this printer takes the last sheet of the stack first
            backs.reverse()
        through = (lambda p: (p[0], HEIGHT - p[1])) if upside_down else (lambda p: (WIDTH - p[0], p[1]))
        return [(x, {n: tuple(map(through, ps)) for n, ps in y.items()}) for x, y in zip(fronts, backs)]


def well_paired(sheets):
    """Every page has the next or previous page exactly behind it, the same way up."""
    for front, back in sheets:
        for n, (top, low) in front.items():
            behind = n + 1 if n % 2 else n - 1
            if behind in back:
                (x, y), (lx, ly) = back[behind]
                # Behind each other means the same place, mirrored within a page, so allow a few mm.
                if abs(x - top[0]) > 30 or abs(y - top[1]) > 30 or abs(lx - low[0]) > 30 or abs(ly - low[1]) > 30:
                    return False
            elif any(m for m in back) and behind <= max([*front, *back]):
                return False
    return True


class ByHand(unittest.TestCase):
    def test_every_kind_of_printer_and_folding_layout(self):
        for layout in ("booklet", "pocket", "cut", "tiny"):
            for reverses in (False, True):
                for upside_down in (False, True):
                    sheets = print_by_hand(64 if layout == "tiny" else 56, layout, reverses, upside_down)
                    self.assertEqual(sorted(n for s in sheets for side in s for n in side), list(range(1, 65 if layout == "tiny" else 57)))
                    self.assertTrue(well_paired(sheets), (layout, reverses, upside_down))

    def test_wrong_answers_are_noticed(self):
        for wrong in ((True, False), (False, True)):  # so the check above really checks something
            self.assertFalse(well_paired(print_by_hand(56, "booklet", False, False, answers=wrong)))
            self.assertFalse(well_paired(print_by_hand(56, "pocket", False, False, answers=wrong)))
            self.assertFalse(well_paired(print_by_hand(64, "tiny", False, False, answers=wrong)))

    def test_side_by_side(self):
        for reverses in (False, True):
            for upside_down in (False, True):
                front, back = print_by_hand(8, "spread", reverses, upside_down)[0]
                self.assertEqual((sorted(front), sorted(back)), ([1, 2], [3, 4]))
                self.assertLess(abs(front[2][0][0] - back[3][0][0]), 30)  # 3 is behind 2, same way up
                self.assertLess(abs(front[2][0][1] - back[3][0][1]), 30)

    def test_two_files_and_nothing_else(self):
        with tempfile.TemporaryDirectory() as tmp:
            source(Path(tmp, "in.pdf"), 12)
            Path(tmp, "out.pdf").write_text("keep")
            with pymupdf.open(Path(tmp, "in.pdf")) as pages:
                for name in ("out.pdf", "out fronts.pdf"):  # the second picks one of the pair to replace
                    for _ in save_steps(pages, Path(tmp, name), "booklet", 8, 0, True, False, False):
                        pass
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), ["in.pdf", "out backs.pdf", "out fronts.pdf", "out.pdf"])
            self.assertEqual(Path(tmp, "out.pdf").read_text(), "keep")
            self.assertEqual([p.name for p in names("My. Book.pdf")], ["My. Book fronts.pdf", "My. Book backs.pdf"])

    def test_test_sheets(self):
        with tempfile.TemporaryDirectory() as tmp:
            for path in write_test(tmp):
                with pymupdf.open(path) as doc:
                    self.assertEqual(len(doc), 3)


if __name__ == "__main__":
    unittest.main()
