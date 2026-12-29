"""Two-sided printing on a printer that prints one side at a time.

The fronts and the backs become separate PDFs. Printers differ in how a stack comes out and goes
back in, so a 3-sheet test finds two facts: whether the backs must run in reverse order, and
whether they come out upside down. Every page is portrait A4, so the printer never has to turn one.
"""
import os
from pathlib import Path

import pymupdf

from a5print import A4_H, A4_W, MM, ConvertError, cell, draw_side, print_marks, sides

PAGE = pymupdf.Rect(0, 0, A4_H, A4_W)  # portrait
ADVICE = "Print the fronts, put the paper back, print the backs. A4 portrait, one-sided, scale 100%."


def turns(landscape, upside_down):
    """Rotation of (front, back) in degrees.

    The test looks at a portrait page turned like a page of a book. A landscape side lies across the
    paper, so turning it like a page of a book moves the paper the other way: its back needs the opposite.
    """
    if landscape:
        return 90, (90 if upside_down else 270)
    return 0, (180 if upside_down else 0)


def names(path):
    """The two files that are saved for the name the user chose."""
    path = Path(path)
    stem = path.stem
    for word in (" fronts", " backs"):  # one of an earlier pair was picked
        stem = stem.removesuffix(word)
    return path.with_name(f"{stem} fronts.pdf"), path.with_name(f"{stem} backs.pdf")


def save_steps(pages, path, layout, group, gutter, marks, reverse, upside_down, lines=True):
    """Write the fronts and the backs as two PDFs, yielding (sides done, total)."""
    order = sides(len(pages), layout, group)
    marked = print_marks(len(pages), layout, group, marks, lines)
    gutter = 0 if layout == "spread" else gutter
    size = cell(layout)
    targets = names(path)
    parts = [target.with_name(target.name + ".part") for target in targets]
    try:
        with pymupdf.open() as flat:
            for i, side in enumerate(order):
                draw_side(flat, pages, side, gutter, size, *marked[i])
                yield i + 1, len(order)
            fronts = list(range(0, len(flat), 2))
            backs = [i + 1 for i in fronts]
            for part, chosen, turn in zip(parts, (fronts, backs[::-1] if reverse else backs),
                                          turns(landscape=layout != "pocket", upside_down=upside_down)):
                with pymupdf.open() as out:
                    for i in chosen:
                        page = out.new_page(width=PAGE.width, height=PAGE.height)
                        if flat[i].get_contents():
                            page.show_pdf_page(PAGE, flat, i, rotate=turn)
                    out.save(part, garbage=3, deflate=True)
        for part, target in zip(parts, targets):
            os.replace(part, target)
    except PermissionError as error:
        raise ConvertError(f"Could not write to:\n{targets[0].parent}\n\nIf the fronts or backs are open in another program, "
                           "close them and try again.") from error
    finally:
        for part in parts:
            part.unlink(missing_ok=True)


def write_test(folder):
    """The 3-sheet test: two PDFs with big labels."""
    paths = []
    for name, word, colour in (("Test 1 fronts.pdf", "FRONT", (.15, .27, .33)), ("Test 2 backs.pdf", "BACK", (.77, .34, .29))):
        with pymupdf.open() as doc:
            for number in (1, 2, 3):
                page = doc.new_page(width=PAGE.width, height=PAGE.height)
                for text, size, y in (("TOP", 26, 70), (word, 90, 330), (str(number), 200, 540)):
                    x = (PAGE.width - pymupdf.get_text_length(text, "hebo", size)) / 2
                    page.insert_text((x, y), text, fontname="hebo", fontsize=size, color=colour)
                middle = PAGE.width / 2
                page.draw_polyline([(middle - 16, 40), (middle, 20), (middle + 16, 40)], color=colour, width=4)
                page.draw_rect(PAGE + (10 * MM, 5 * MM, -10 * MM, -10 * MM), color=(.7, .7, .7), width=1)
            path = Path(folder) / name
            doc.save(path)
            paths.append(path)
    return paths
