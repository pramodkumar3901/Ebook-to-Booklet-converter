"""python -m unittest   Leaving sections out of an EPUB, joining chapters, and the printed lines."""
import tempfile
import unittest
import zipfile
from pathlib import Path

import pymupdf

from a5print import A4_H, A4_W, HALF, MM, cell, draw_side, guide_lines, impose
from trim import MARK, Epub, body_of, decode, plain, sections, suggested, write_trimmed

LONG = "It was a quiet morning in the village and nobody expected the letter. " * 20
PAGES = [  # file, title in the table of contents, body, style sheet
    ("cover", "", '<img src="c.jpg"/>', "a"),
    ("toc", "", "Table of Contents " + "".join(f'<a href="ch{i}.xhtml">Chapter {i}</a> ' for i in range(8)), "a"),
    ("legal", "", "First published in 2020. ISBN 123. All rights reserved.", "a"),
    ("ch1", "Chapter One", f'<h1>One</h1><p id="p">{LONG}&nbsp;See <a class="x" href="legal.xhtml">the note</a>.</p>', "a"),
    ("empty", "", "<p>&#160;</p>", "a"),
    ("ch2", "Index of Fear", f"<h1>Two</h1><p>{LONG * 3}</p>", "a"),
    ("ch3", "Copyright law for beginners", f"<h1>Three</h1><p>{LONG * 3}</p>", "b"),
    ("thanks", "Acknowledgements", "I thank my cat.", "a"),
    ("about", "", "About the Author. She lives in Pune.", "a"),
]


def make_epub(path, pages=PAGES):
    items = "".join(f'<item id="{n}" href="text/{n}.xhtml" media-type="application/xhtml+xml"/>' for n, *_ in pages)
    spine = "".join(f'<itemref idref="{n}"/>' for n, *_ in pages)
    points = "".join(f'<navPoint><navLabel><text>{t}</text></navLabel><content src="text/{n}.xhtml#p"/></navPoint>' for n, t, *_ in pages if t)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("mimetype", "application/epub+zip")
        z.writestr("META-INF/container.xml", '<container><rootfiles><rootfile full-path="OPS/book.opf"/></rootfiles></container>')
        z.writestr("OPS/book.opf", f'<?xml version="1.0" encoding="utf-8"?><package><manifest>{items}<item id="ncx" href="toc.ncx" '
                                   f'media-type="application/x-dtbncx+xml"/></manifest><spine>{spine}</spine></package>')
        z.writestr("OPS/toc.ncx", f"<ncx><navMap>{points}</navMap></ncx>")
        for name, _, body, sheet in pages:
            z.writestr(f"OPS/text/{name}.xhtml", f'<?xml version="1.0" encoding="utf-8"?><html><head><title>t</title><link rel="stylesheet" '
                                                 f'href="{sheet}.css"/></head><body class="{name}">{body}</body></html>')


def read_back(path):
    with Epub(path) as book:
        return [(Path(book.file(i)).stem, body_of(decode(book.zip.read(book.file(i))))[2]) for _, i in book.spine]


class Trim(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.book, self.copy = Path(self.folder.name, "in.epub"), Path(self.folder.name, "out.epub")
        make_epub(self.book)

    def test_finds_what_nobody_reads(self):
        kinds = {Path(s.href).stem: s.kind for s in sections(self.book)}
        self.assertEqual({k: v for k, v in kinds.items() if v},
                         {"cover": "cover", "toc": "contents", "legal": "copyright", "empty": "empty", "thanks": "credits", "about": "author"})

    def test_story_stays_complete_and_in_order(self):
        for run_on in (True, False):
            self.assertTrue(write_trimmed(self.book, self.copy, suggested(sections(self.book)), run_on))
            pages = read_back(self.copy)
            self.assertEqual([n for n, _ in pages], ["cover", "ch1", "ch3"] if run_on else ["cover", "ch1", "ch2", "ch3"])
            text = plain(" ".join(inside for _, inside in pages))
            self.assertEqual(text.count("quiet morning"), 20 * 7)
            self.assertLess(text.index("One"), text.index("Two"))
            self.assertIn("See the note", text)
            self.assertNotIn("href", "".join(inside for _, inside in pages))

    def test_different_looks_are_not_joined(self):
        write_trimmed(self.book, self.copy, (), True)
        self.assertIn("ch3", [n for n, _ in read_back(self.copy)])

    def test_the_cover_can_go(self):
        write_trimmed(self.book, self.copy, (), True, cover=False)
        self.assertNotIn("cover", [n for n, _ in read_back(self.copy)])

    def test_sections_can_be_set_apart(self):
        out = suggested(sections(self.book))
        self.assertTrue(write_trimmed(self.book, self.copy, (), True, True, out))
        pages = read_back(self.copy)
        self.assertEqual([n for n, _ in pages], ["cover", "ch1", "ch3", "toc", "legal", "empty", "thanks", "about"])
        self.assertEqual([MARK.findall(inside) for _, inside in pages[1:4]], [["0003", "0005"], ["0006"], ["0001"]])

    def test_never_leaves_everything_out(self):
        make_epub(self.book, [p for p in PAGES if p[0] in ("legal", "about")])
        self.assertEqual(suggested(sections(self.book)), ())
        self.assertFalse(write_trimmed(self.book, self.copy, tuple(s.href for s in sections(self.book))))

    def test_broken_files_fall_back(self):
        self.book.write_bytes(b"not a zip")
        self.assertEqual(sections(self.book), [])
        self.assertFalse(write_trimmed(self.book, self.copy))


class Lines(unittest.TestCase):
    def drawn(self, layout, count=40, group=5):
        """For each side, the printed lines as (label, upright?, position)."""
        with tempfile.TemporaryDirectory() as tmp:
            src, dst = Path(tmp, "in.pdf"), Path(tmp, "out.pdf")
            with pymupdf.open() as doc:
                for _ in range(count):
                    doc.new_page(width=420, height=595)
                doc.save(src)
            impose(src, dst, layout, group, marks=False)
            with pymupdf.open(dst) as doc:
                return [sorted((d["rect"].width < 1, round(d["rect"].x0 if d["rect"].width < 1 else d["rect"].y0)) for d in page.get_drawings() if d["type"] == "s")
                        for page in doc]

    def test_places(self):
        self.assertEqual(self.drawn("spread"), [[]] * 20)
        self.assertEqual(self.drawn("cut")[:2], [[(True, round(HALF))], []])
        self.assertEqual(self.drawn("booklet")[0], [(True, round(HALF))])
        pocket = self.drawn("pocket")
        self.assertIn((False, round(A4_W / 2)), pocket[0])
        self.assertEqual(pocket[0].count((True, round(A4_H / 2))), 2)  # a fold in each half

    def test_every_sheet_says_where_it_belongs(self):
        lines = guide_lines(40, "booklet", 5)
        self.assertEqual([side[0][2] for side in lines[::2]], [f"Booklet {b}, sheet {s} of 5" for b in (1, 2) for s in range(1, 6)])
        self.assertEqual(guide_lines(40, "booklet", 99)[2][0][2], "Sheet 2 of 10")
        self.assertEqual([text for *_, text in guide_lines(80, "pocket", 5)[2]],
                         ["Cut. A4 sheet 2 of 10", "Booklet 1, sheet 2 of 5", "Booklet 3, sheet 2 of 5"])
        self.assertEqual(guide_lines(40, "cut")[4][0][2], "Cut. A4 sheet 3 of 10")

    def test_labels_sit_on_the_lines_and_clear_of_the_spine_marks(self):
        with pymupdf.open() as pages, pymupdf.open() as out:
            pages.new_page(width=420, height=595)
            for booklet in range(1, 14):  # every place the mark can have
                sheet = draw_side(out, pages, (None,) * 4, 0, cell("pocket"), [(1, booklet)],
                                  [("across", 0, "Cut. A4 sheet 100 of 100"), ("fold", 1, f"Booklet {booklet}, sheet 10 of 10")])
                (cut,), (fold,) = sheet.search_for("Cut. A4 sheet 100 of 100"), sheet.search_for(f"Booklet {booklet}, sheet 10 of 10")
                mark = next(d["rect"] for d in sheet.get_drawings() if d["fill"] == (0, 0, 0))
                self.assertAlmostEqual((cut.y0 + cut.y1) / 2, A4_W / 2, delta=1.5)
                self.assertAlmostEqual((fold.x0 + fold.x1) / 2, A4_H / 2, delta=1.5)
                self.assertGreater(mark.y0, fold.y1 + 1)
                self.assertLess(mark.y1 + 8, A4_W - 5 * MM)

    def test_folds_also_show_on_the_inside(self):
        lines = guide_lines(40, "booklet", 5)  # 10 sheets, 2 booklets of 5
        self.assertEqual([i for i, side in enumerate(lines) if i % 2 and side], [9, 19])


if __name__ == "__main__":
    unittest.main()
