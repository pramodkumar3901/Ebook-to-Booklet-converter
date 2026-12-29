"""Finds the most readable settings that fit a number of A4 sheets.

Every combination gets a comfort score. Page counts are estimated from the space the text needs,
then checked with real conversions, and each check makes the next estimate better.
"""
from dataclasses import dataclass

from a5print import FONTS, MM, POCKET, SPACINGS, cell, sheets_needed

BOOK_FONTS = ("Times New Roman", "Georgia", "Cambria", "Constantia", "Palatino Linotype", "Garamond")  # with serifs
SMALLEST = 7.4      # points, compared with Times New Roman
MAX_TRIES = 6
BODY_INDENT = 3     # mm that books usually add to the side margins
PARAGRAPH = 220     # letters in a typical paragraph; its last line is about half empty


@dataclass(frozen=True)
class Choice:
    layout: str
    font: str
    font_size: float
    spacing: str
    margin: int
    gutter: int

    @property
    def metrics(self):
        return FONTS.get(self.font, FONTS["Times New Roman"])

    @property
    def looks_like(self):
        """The size of Times New Roman whose small letters are equally tall."""
        return self.font_size * self.metrics[1] / FONTS["Times New Roman"][1]

    @property
    def leading(self):
        return self.font_size * (SPACINGS[self.spacing] or 1.17)

    @property
    def letters(self):
        """Letters in a full line."""
        width = cell(self.layout)[0] - (2 * self.margin + BODY_INDENT) * MM
        return width / (self.font_size * self.metrics[0])

    @property
    def space(self):
        """Pages needed per letter of text, up to a factor that depends on the book."""
        lines = (cell(self.layout)[1] - (self.margin + max(self.margin, 8)) * MM) / self.leading
        return (1 / self.letters + 0.5 / PARAGRAPH) / lines

    @property
    def comfort(self):
        """0 to 100. The limits follow common book typography advice."""
        size, letters, air, edge = self.looks_like, self.letters, self.leading / self.looks_like, self.margin - self.gutter
        score = 100 - 5 * max(0, 11 - size) ** 1.5 - 6 * max(0, size - 12)
        score -= 0.5 * max(0, letters - 70) + 0.8 * max(0, 50 - letters)
        score -= 50 * max(0, 1.25 - air) + 60 * max(0, air - 1.4)
        return max(0, score - 1.2 * max(0, (7 if self.layout == POCKET else 8) - edge))

    def settings(self):
        return {"layout": self.layout, "font": self.font, "font_size": self.font_size,
                "spacing": self.spacing, "margin": self.margin, "gutter": self.gutter}


def verdict(choice):
    size = choice.looks_like
    if choice.comfort >= 85:
        return "Very comfortable to read"
    if choice.comfort >= 74:
        return "Comfortable to read"
    if choice.comfort >= 62:
        return "Fine to read, a little small" if size < 9.5 else "Fine to read, a little dense"
    return "Small, dense text. More paper would help"


def gutter_for(layout, margin):
    """Space at the fold, always leaving 5 mm at the paper edge because printers cannot reach it."""
    if layout == "spread":
        return 0
    return min(margin - 5, 4 if layout == "cut" else 3)


def choices(layout, fonts):
    result = []
    for font in fonts:
        for pixels in range(9, 18):  # Calibre works in whole pixels
            for spacing in ("tight", "medium", "roomy"):
                for margin in range(6, 15):
                    choice = Choice(layout, font, pixels * 0.75, spacing, margin, gutter_for(layout, margin))
                    if choice.looks_like >= SMALLEST:
                        result.append(choice)
    return result


class Finder:
    """Ask next() for a choice to convert, tell it the page count with report(), until next() gives None."""

    def __init__(self, layout, sheets, fonts, known=()):
        self.layout, self.sheets = layout, sheets
        self.options = choices(layout, fonts)
        self.known = [(choice.space, pages, choice.layout == POCKET) for choice, pages in known]
        self.tried = {}  # choice -> pages
        self.best = None

    def estimate(self, choice):
        """Pages, scaled from the most similar conversion so far."""
        pocket = self.layout == POCKET
        space, pages, _ = min(self.known, key=lambda k: (k[2] != pocket, abs(k[0] / choice.space - 1)))
        return round(pages * choice.space / space)

    def fits(self, pages):
        return sheets_needed(pages, self.layout) <= self.sheets

    def next(self):
        if len(self.tried) >= MAX_TRIES:
            return None
        if not self.known:  # nothing to go on yet, so start in the middle
            return min(self.options, key=lambda c: abs(c.font_size - 9) + abs(c.margin - 8) + (c.spacing != "medium"))
        limit = self.best.comfort + 0.5 if self.best else -1
        better = [c for c in self.options if c not in self.tried and c.comfort > limit and self.fits(self.estimate(c))]
        if better:
            return max(better, key=lambda c: (c.comfort, -c.space))
        if self.best:
            return None
        smallest = min(self.options, key=lambda c: c.space)  # make sure before giving up
        return None if smallest in self.tried else smallest

    def report(self, choice, pages):
        self.tried[choice] = pages
        self.known.append((choice.space, pages, self.layout == POCKET))
        if self.fits(pages) and (self.best is None or choice.comfort > self.best.comfort):
            self.best = choice

    def result(self):
        """(choice, pages, fits). When nothing fits, the choice that came closest."""
        choice = self.best or min(self.tried, key=self.tried.get)
        return choice, self.tried[choice], self.best is not None

    def has_room(self):
        """True when more paper would not make it more comfortable."""
        return self.best is not None and self.best.comfort >= max(c.comfort for c in self.options) - 0.5
