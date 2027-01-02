"""Book Printer: the window version of a5print.py. Start it with Start.cmd."""
import ctypes
import json
import os
import queue
import shutil
import sys
import tempfile
import threading
import time
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, font as tkfont, messagebox, ttk

import pymupdf

from a5print import (BookPages, FONTS, MM, POCKET, SPACINGS, TINY, Conversion, ConvertError, TextOptions, booklet_places, booklet_sizes, cell, grid, pieces, draw_side, find_calibre, flip_advice,
                     impose_steps, open_converted, open_pages, output_name, paper, print_marks, print_setup, sheets_needed, sides)
from by_hand import ADVICE, names, save_steps
from by_hand_dialogs import PrinterDialog
from fit_dialog import FitDialog, as_choice
from layout_guide import LayoutGuide
from notebook import Options, make as make_notebook
from notebook_panel import NotebookPanel, clean_notebook
from pdf_trim import Trimmed
from removed_strip import RemovedStrip
from theme import (CUT, DESK, DESK_RAISED, FOLD, INK, LINE, ON_DESK, ON_DESK_MUTED, SURFACE, Hint, InfoIcon, Popup, Theme, blend, dress, rgb)
from trim import EXTRA, sections, suggested

APP = "Book Printer"
CONFIG = Path(os.environ.get("A5PRINT_CONFIG")
              or Path(os.environ.get("APPDATA", Path.home())) / "A5BookPrinter" / "settings.json")

LAYOUTS = {
    "spread": ("Side by side", "1 and 2 on the front, 3 and 4 on the back"),
    "booklet": ("Fold into a book", "Staple and fold small booklets, then bind them"),
    "cut": ("Cut in half", "Cut the stack, left pile goes on the right pile"),
    POCKET: ("Pocket book (A6)", "Cut the stack across, then fold it. 8 pages per sheet"),
    TINY: ("Tiny notebook (A7)", "Cut the stack twice, then fold it. 16 pages per sheet"),
}


A5_LAYOUTS = ("booklet", "spread")  # share one button; a switch chooses between them
TILE_NAMES = {"booklet": "A5 book", "cut": "Cut in half", POCKET: "Pocket A6", TINY: "Tiny A7"}
OWN_FONT = "Book's own"
SPACING_NAMES = {"book": "Book's own", "tight": "Tight", "medium": "Medium", "roomy": "Roomy"}


def preset(layout, font_size, margin, gutter, spacing="book"):
    return {"layout": layout, "group": 8, "gutter": gutter, "font": "", "font_size": font_size,
            "margin": margin, "spacing": spacing}


# Tuned by measuring a 500-page novel. Two rules: margin - gutter is at least 5 mm, because printers
# cannot reach the paper edge, and small text gets normal line spacing unless saving paper is the point.
PRESET_GROUPS = {
    "A5 book: fold": {
        "A5 Comfortable": (preset("booklet", 11.25, 12, 3), "Large text and wide margins, like a normal book."),
        "A5 Balanced": (preset("booklet", 9.75, 9, 3), "Good to read, about 20% less paper than A5 Comfortable."),
        "A5 Paper saver": (preset("booklet", 9.0, 7, 2, "tight"), "Close lines, about 45% less paper than A5 Comfortable."),
    },
    "A6 pocket book: cut and fold": {
        "A6 Comfortable": (preset(POCKET, 9.75, 8, 2), "The same text size as A5 Balanced, in a small book."),
        "A6 Balanced": (preset(POCKET, 9.0, 7, 2), "Easy to read, with less paper."),
        "A6 Compact": (preset(POCKET, 8.25, 7, 2), "Small text with normal line spacing, like many paperbacks."),
        "A6 Paper saver": (preset(POCKET, 7.5, 6, 1, "tight"), "The least paper. The text is very small."),
    },
    "A5 pages: no folding": {
        "A5 Cut and bind": (preset("cut", 9.75, 9, 4), "Loose A5 pages with room to staple or punch."),
        "A5 Side by side": (preset("spread", 9.75, 9, 0), "Print and read, with no cutting or folding."),
    },
}
PRESETS = {name: values for group in PRESET_GROUPS.values() for name, values in group.items()}
CUSTOM = "Custom"
SIZES = [px * 0.75 for px in range(9, 25)]  # Calibre works in whole pixels
DEFAULT_PRINT = {**PRESETS["A5 Balanced"][0], "one_booklet": False, "marks": True, "lines": True, "run_on": True, "small_pictures": False, "trim_pdf": True,
                 "page_numbers": True, "cover": True, "hyphenate": True}
DEFAULT_PREFS = {"save_folder": "", "open_after": True, "auto_preview": True, "remember": True, "calibre": "",
                 "two_sided": "auto", "hand_tested": False, "hand_reverse": False, "hand_upside_down": False}
NOTEBOOK = Path.home() / "Documents" / "Notebook"  # stands for the book while a notebook is made
HINTS = {
    "group": "5 to 10 sheets is easiest to staple and fold.",
    "gutter": "Moves the text away from the fold, so it stays easy to read.",
    "fold": "On: booklets to staple and fold. Off: pages simply side by side, 1 and 2 on the front, 3 and 4 on the back.",
    "one_booklet": "Folds everything as one booklet, with no gluing. Best up to about 10 sheets.",
    "lines": "Prints dotted lines that show where to cut and fold.",
    "marks": "Prints a mark and a number on the outside of each booklet's fold, so you can stack them in order.",
    "cover": "Prints the cover as page 1.",
    "run_on": "Chapters follow on, instead of each starting on a new page. Saves paper.",
    "small_pictures": "Limits pictures to about a third of the page height, to save paper and ink.",
    "hyphenate": "Splits long words at the end of a line, so the spaces between words stay even.",
    "auto": "For a printer that prints both sides by itself.",
    "hand": "Two PDFs, for a printer that prints one side at a time. Print the fronts, put the stack back, print the backs.",
    "fit": "Choose a number of sheets, and the app finds the most readable settings that fit.",
}
ONE_BOOKLET = 1_000_000  # more sheets than any book has
BOOK_TYPES = [("Books", "*.epub *.pdf *.mobi *.azw3 *.fb2 *.docx"), ("All files", "*.*")]


TIPS = """One PDF: for a printer that prints both sides by itself. In the print window, choose:

  •  Paper: A4, landscape (portrait for the pocket book)
  •  Print on both sides, flip on SHORT edge
     (LONG edge for the pocket book)
  •  Scale: 100% or "Actual size" (not "Fit")

Fronts and backs: two PDFs, for a printer that prints one side. Choose A4, portrait, one-sided, 100%. Print all the fronts, put the stack back with the empty sides ready to print, then print all the backs. If the backs are in the wrong order or upside down, use "Backs do not match?" in the ⋯ menu.

Test with a short book or a few pages first.

Fold into a book: keep the sheets in order and take one booklet at a time. Staple it on the middle line, fold it, then stack the booklets with number 1 on top.

Cut in half: cut the whole stack down the middle, then put the left pile on top of the right pile.

Pocket book: cut the whole stack across the middle, put the top pile on the bottom pile, then fold it like a book.

Tiny notebook: cut the whole stack down the middle and put the left pile on the right pile. Then cut across, put the top pile on the bottom pile, and fold it like a book."""


BINDING = """A thick stack cannot be folded or stapled, so a long book is printed as several small booklets.

1. Take one booklet from the pile. The first sheet of each has a black mark and its number on the fold.
2. Staple it twice on the middle line, or sew it, then fold it.
3. Stack the booklets with number 1 on top. The marks on the spine step down like a staircase; a break in it means one is out of order.
4. Press the stack between heavy books, spread white glue on the spine, and let it dry.
5. Glue a strip of cloth or a folded card cover over the spine.

Sheets per booklet: 5 to 10 works best. Thicker ones do not lie flat, and the stapler may not get through. To staple on the fold you need a long-arm stapler, or open a normal one flat over cardboard and bend the staple ends by hand.

A book of one booklet needs no glue at all."""


def clean(values, defaults):
    """Keep only known settings of the right kind, so a damaged file cannot break the app."""
    result = dict(defaults)
    for key, default in defaults.items():
        value = values.get(key) if isinstance(values, dict) else None
        number = isinstance(default, (int, float)) and not isinstance(default, bool)
        if number and isinstance(value, (int, float)) and not isinstance(value, bool):
            result[key] = value
        elif not number and type(value) is type(default):
            result[key] = value
    return result


def clean_print(values):
    if isinstance(values, dict) and values.get("tight") is True:  # saved by an older version
        values = {"spacing": "tight", **values}
    settings = clean(values, DEFAULT_PRINT)
    for name, allowed in (("spacing", SPACINGS), ("font", ("", *FONTS))):
        if settings[name] not in allowed:
            settings[name] = DEFAULT_PRINT[name]
    if settings["layout"] not in LAYOUTS or settings["layout"] == TINY:
        settings["layout"] = DEFAULT_PRINT["layout"]
    settings["font_size"] = min(SIZES, key=lambda s: abs(s - settings["font_size"]))
    settings["margin"] = min(25, max(5, int(settings["margin"])))
    settings["group"] = min(50, max(1, int(settings["group"])))
    settings["gutter"] = min(10, max(0, int(settings["gutter"])))
    return settings


def load_config():
    try:
        data = json.loads(CONFIG.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    recent = data.get("recent")
    recent = [r for r in recent if isinstance(r, str)][:8] if isinstance(recent, list) else []
    own = data.get("presets")
    own = {name: clean_print(values) for name, values in own.items()} if isinstance(own, dict) else {}
    prefs = clean(data.get("prefs"), DEFAULT_PREFS)
    if prefs["two_sided"] not in ("auto", "hand"):
        prefs["two_sided"] = "auto"
    def lists(name):
        """book -> list of texts"""
        found = data.get(name)
        return {book: texts for book, texts in found.items() if isinstance(texts, list) and all(isinstance(t, str) for t in texts)
                } if isinstance(found, dict) else {}
    return clean_print(data.get("print")), prefs, recent, own, lists("kept"), lists("removed"), clean_notebook(data.get("notebook"))


class TrimJob:
    cancelled = False

    def cancel(self):
        self.cancelled = True


class App:
    def __init__(self, root, book=None):
        self.root = root
        self.dpi = root.winfo_fpixels("1i") / 96
        self.settings, self.prefs, self.recent, self.own_presets, self.all_kept, self.all_removed, self.notebook = load_config()
        self.removed = []  # names of the removed pages of the open book
        self.slots = []  # (left, top, right, bottom, page) of the pages in the preview
        self.hovered, self.pills = None, {}
        self.sections, self.kept = [], []  # of the open book; kept: suggested sections that are printed after all
        self.peek = None  # the left-out page that is shown in large
        self.cover_of = None
        self.tmp = Path(tempfile.mkdtemp(prefix="a5print-"))
        self.cache = {}  # conversion key -> open document with the book pages
        self.book_layout = None  # for books, while a notebook has its own
        self.boxes, self.scales = {}, {}  # of PDFs: what is printed where; conversion key -> (scale, scale without trimming)
        self.events = queue.Queue()
        self.book = self.pages = self.pages_key = self.job = None
        self.guide = self.fit = self.last_sheets = None
        installed = set(tkfont.families(root))
        self.fonts = [name for name in FONTS if name in installed]
        self.job_key = self.pending_save = self.exporting = None
        self.serial = self.position = 0
        self.zoom = 1.0
        self.loading = False
        self.images = []
        self.timers = {}

        root.title(APP)
        width = min(self.px(1240), root.winfo_screenwidth() - self.px(40))
        height = min(self.px(950), root.winfo_screenheight() - self.px(100))
        root.geometry(f"{width}x{height}+{(root.winfo_screenwidth() - width) // 2}+{self.px(12)}")
        root.minsize(min(self.px(1060), width), min(self.px(620), height))
        root.protocol("WM_DELETE_WINDOW", self.quit)
        self.theme = Theme(root, self.px)
        self.make_icon()
        self.make_variables()
        self.make_window()
        self.bind_keys()
        self.show_settings()
        self.refresh()
        self.poll()
        if book:
            root.after(100, lambda: self.open_book(book))

    # ---- building the window -------------------------------------------------

    def px(self, n):
        return round(n * self.dpi)

    def make_icon(self):
        with pymupdf.open() as doc:
            page = doc.new_page(width=64, height=64)
            page.draw_rect((4, 12, 32, 52), color=(.15, .3, .36), fill=(1, 1, 1), width=3)
            page.draw_rect((32, 12, 60, 52), color=(.15, .3, .36), fill=(.80, .90, .91), width=3)
            for y in (22, 30, 38):
                page.draw_line((10, y), (26, y), color=(.77, .34, .29), width=3)
                page.draw_line((38, y), (54, y), color=(.15, .3, .36), width=3)
            self.icon = tk.PhotoImage(data=page.get_pixmap(alpha=True).tobytes("png"))
        self.root.iconphoto(True, self.icon)

    def make_variables(self):
        self.vars = {
            "layout": tk.StringVar(), "group": tk.StringVar(), "gutter": tk.StringVar(),
            "font_size": tk.StringVar(), "margin": tk.StringVar(), "spacing": tk.StringVar(),
            "font": tk.StringVar(),
            "page_numbers": tk.BooleanVar(), "cover": tk.BooleanVar(), "marks": tk.BooleanVar(), "hyphenate": tk.BooleanVar(),
            "one_booklet": tk.BooleanVar(), "lines": tk.BooleanVar(), "run_on": tk.BooleanVar(), "small_pictures": tk.BooleanVar(), "trim_pdf": tk.BooleanVar(),
        }
        self.preset, self.fold = tk.StringVar(), tk.BooleanVar()
        self.view = tk.StringVar(value="sheets")
        for name, var in self.vars.items():
            var.trace_add("write", lambda *_, name=name: self.setting_changed(name))

    def open_popup(self):
        """Under the Open button: another book, or a recent one."""
        items = [("Open a book…", "Ctrl+O", self.choose_book, ""), ("New notebook", "Ctrl+N", self.open_notebook, "")]
        others = [name for name in self.recent if name != str(self.book)]
        if others:
            items += ["Recent", *((self.short(Path(name).stem, 44), "", lambda name=name: self.open_book(name), "") for name in others)]
        Popup(self.theme, self.open_button, items, self.open_button.winfo_width())

    def more_popup(self):
        own = self.preset.get() in self.own_presets
        removed = self.pages is not None and self.pages.removed
        Popup(self.theme, self.more_button, [
            "Preview", ("Update preview", "F5", self.convert, "" if self.book else "off"),
            ("Put last removed page back", "Ctrl+Z", self.put_last_back, "" if removed else "off"),
            "Settings", ("Preferences…", "Ctrl+,", self.preferences, ""), ("Backs do not match?", "", lambda: PrinterDialog(self), ""),
            ("Reset print settings", "", self.reset_settings, ""), ("Delete this preset…", "", self.delete_preset, "" if own else "off"),
            "Help", ("How the layouts work", "", self.show_guide, ""), ("How to print", "", lambda: self.show_text("How to print", TIPS), ""),
            ("How to bind booklets", "", lambda: self.show_text("How to bind booklets", BINDING), ""),
            ("Get Calibre", "", lambda: webbrowser.open("https://calibre-ebook.com"), "")], align="right")

    @staticmethod
    def short(text, length):
        return text if len(text) <= length else text[:length - 1].rstrip() + "…"

    def show_text(self, title, text):
        """A help page."""
        box, p = tk.Toplevel(self.root), self.px
        box.withdraw()
        box.title(title)
        box.transient(self.root)
        box.resizable(False, False)
        body = ttk.Frame(box, padding=p(24))
        body.pack()
        ttk.Label(body, text=title, style="Big.TLabel").pack(anchor="w", pady=(0, p(12)))
        ttk.Label(body, text=text, wraplength=p(440), justify="left").pack(anchor="w")
        close = ttk.Button(body, text="Close", style="Accent.TButton", command=box.destroy)
        close.pack(anchor="e", pady=(p(20), 0))
        for key in ("<Escape>", "<Return>"):
            box.bind(key, lambda _: box.destroy())
        box.update_idletasks()
        box.geometry(f"+{self.root.winfo_rootx() + p(160)}+{self.root.winfo_rooty() + p(60)}")
        box.deiconify()
        box.grab_set()
        close.focus_set()
        return box

    def ask(self, title, question):
        """A text from the user, or None."""
        box, p, answer, text = tk.Toplevel(self.root), self.px, [], tk.StringVar()
        box.withdraw()
        box.title(title)
        box.transient(self.root)
        box.resizable(False, False)
        body = ttk.Frame(box, padding=p(20))
        body.pack()
        ttk.Label(body, text=question, style="Head.TLabel").pack(anchor="w", pady=(0, p(8)))
        entry = ttk.Entry(body, textvariable=text, width=40)
        entry.pack(fill="x")

        def accept(_=None):
            answer.append(text.get())
            box.destroy()
        buttons = ttk.Frame(body)
        buttons.pack(anchor="e", pady=(p(18), 0))
        ttk.Button(buttons, text="Save", style="Accent.TButton", command=accept).pack(side="left", padx=p(6))
        ttk.Button(buttons, text="Cancel", command=box.destroy).pack(side="left")
        box.bind("<Return>", accept)
        box.bind("<Escape>", lambda _: box.destroy())
        box.update_idletasks()
        box.geometry(f"+{self.root.winfo_rootx() + p(120)}+{self.root.winfo_rooty() + p(150)}")
        box.deiconify()
        box.grab_set()
        entry.focus_set()
        self.root.wait_window(box)
        return answer[0] if answer else None

    def tile_picture(self, layout):
        """A small sheet that shows where to fold (blue) and cut (red)."""
        p, tall = self.px, layout == POCKET
        columns, rows = (2 * n for n in grid(layout)) if layout == TINY else (2, 2 if tall else 1)
        w, h = p(58), p(38)

        def paint(page):
            sw, sh = (p(27), p(37)) if tall else (p(48), p(34))
            x, y = (w - sw) / 2, (h - sh) / 2
            page.draw_rect((x + .5, y + .5, x + sw - .5, y + sh - .5), color=rgb("#8c989d"), fill=(1, 1, 1), width=p(1), radius=0.05)
            for c in range(columns):
                for r in range(rows):
                    cw, ch = sw / columns, sh / rows
                    lines = 3 if rows > 1 else 5
                    for i in range(lines):
                        ly = y + r * ch + ch * (i + 1.2) / (lines + 1.4)
                        end = 0.55 if i == lines - 1 else 0.8
                        page.draw_line((x + c * cw + cw * 0.2, ly), (x + c * cw + cw * end, ly), color=rgb("#c3cbce"), width=p(1.2))
            middle = x + sw / 2
            if layout == "spread":
                page.draw_line((middle, y + p(1)), (middle, y + sh - p(1)), color=rgb("#dfe3e4"), width=p(1))
            else:
                page.draw_line((middle, y - p(1)), (middle, y + sh + p(1)), color=rgb(CUT if layout in ("cut", TINY) else FOLD), width=p(1.6), dashes=f"[{p(3)} {p(2)}] 0")
            if layout == TINY:
                for x0 in (x + sw / 4, x + sw * 3 / 4):
                    page.draw_line((x0, y - p(1)), (x0, y + sh + p(1)), color=rgb(FOLD), width=p(1.6), dashes=f"[{p(3)} {p(2)}] 0")
            if rows > 1:
                page.draw_line((x - p(4), y + sh / 2), (x + sw + p(4), y + sh / 2), color=rgb(CUT), width=p(1.6), dashes=f"[{p(3)} {p(2)}] 0")
        return self.theme.picture(w, h, paint)

    def make_window(self):
        p, theme = self.px, self.theme
        dress(self.root, SURFACE, INK)
        self.root.after(50, lambda: dress(self.root, SURFACE, INK))

        panel = ttk.Frame(self.root, width=p(344))
        panel.pack(side="left", fill="y")
        panel.pack_propagate(False)
        result = ttk.Frame(panel, padding=(p(20), p(14), p(20), p(18)))  # packed first, so a small window never hides Save
        result.pack(side="bottom", fill="x")
        ttk.Frame(panel, style="Line.TFrame", height=1).pack(side="bottom", fill="x")

        # The choices scroll when the window is too low for them.
        self.side_view = view = tk.Canvas(panel, bg=SURFACE, highlightthickness=0)
        self.side_bar = ttk.Scrollbar(panel, command=view.yview)
        view.pack(side="left", fill="both", expand=True)
        side = self.side = ttk.Frame(view, padding=(p(20), p(16), p(20), p(12)))
        view.create_window(0, 0, window=side, anchor="nw", width=p(344))
        view.config(yscrollcommand=self.side_bar.set)

        def fit(_=None):
            view.config(scrollregion=(0, 0, p(344), side.winfo_reqheight()))
            if side.winfo_reqheight() > view.winfo_height() + 1:
                self.side_bar.place(relx=1, rely=0, anchor="ne", height=view.winfo_height())
            else:
                self.side_bar.place_forget()
                view.yview_moveto(0)
        side.bind("<Configure>", fit)
        view.bind("<Configure>", fit)

        def scroll(event):
            if str(event.widget).startswith(str(panel)) and side.winfo_reqheight() > view.winfo_height() + 1:
                view.yview_scroll(-2 if event.delta > 0 else 2, "units")
        self.root.bind_all("<MouseWheel>", scroll, add="+")
        view.config(yscrollincrement=p(18))
        side.columnconfigure((0, 1), weight=1, uniform="half")
        wrap = p(300)
        row = 0

        def add(widget, top=0, **grid):
            nonlocal row
            grid.setdefault("columnspan", 2)
            grid.setdefault("sticky", "ew")
            widget.grid(row=row, column=0, pady=(p(top), 0), **grid)
            row += 1
            return widget

        def head(text, link=None, action=None, top=17, hint=None):
            line = add(ttk.Frame(side), top)
            ttk.Label(line, text=text, style="Head.TLabel").pack(side="left")
            if hint:
                InfoIcon(theme, line, hint).pack(side="left")
            if link:
                button = ttk.Button(line, text=link, command=action, style="Link.TButton")
                button.pack(side="right")

        def pair(*fields):
            """Two labelled fields beside each other, or one over the whole width."""
            nonlocal row
            result = []
            for column, (label, make) in enumerate(fields):
                box = ttk.Frame(side)
                box.grid(row=row, column=column, columnspan=3 - len(fields), sticky="ew", pady=(p(8), 0),
                         padx=(0, p(6)) if len(fields) > 1 and not column else (p(6), 0) if column else 0)
                text = ttk.Label(box, text=label, style="Note.TLabel")
                text.pack(anchor="w", pady=(0, p(3)))
                widget = make(box)
                widget.pack(fill="x")
                result.append((text, widget))
            row += 1
            return result

        def checks(*names):
            """Switches, two to a row."""
            nonlocal row
            boxes = []
            for i, (name, text) in enumerate(names):
                boxes.append(ttk.Checkbutton(side, text=text, variable=self.fold if name == "fold" else self.vars[name]))
                if name in HINTS:
                    Hint(theme, boxes[-1], HINTS[name])
                boxes[-1].grid(row=row + i // 2, column=i % 2, sticky="w", pady=(p(6), 0), padx=(p(6) if i % 2 else 0, 0))
            row += (len(names) + 1) // 2
            return boxes

        # The book
        top = add(ttk.Frame(side))
        self.cover = ttk.Label(top)
        self.cover.pack(side="left", padx=(0, p(14)))
        about = ttk.Frame(top)
        about.pack(side="left", fill="x", expand=True)
        self.book_label = ttk.Label(about, style="Title.TLabel", wraplength=p(222))
        self.book_label.pack(anchor="w")
        self.open_button = ttk.Button(about, text="Open or new", command=self.open_popup)
        self.open_button.pack(anchor="w", pady=(p(8), 0))

        self.notebook_panel = add(NotebookPanel(side, theme, self.notebook, self.notebook_changed), 18)
        above = set(side.winfo_children())
        head("Preset", "Save as…", self.save_preset, top=18, hint=self.preset_hint)
        self.preset_box = add(ttk.Combobox(side, textvariable=self.preset, state="readonly"), 4)
        for event in ("<Button-1>", "<Down>", "<space>", "<Alt-Down>"):  # our list has headings, the box's own list cannot
            self.preset_box.bind(event, self.open_presets)
        self.preset_box.bind("<Up>", lambda _: "break")

        self.for_books = [w for w in side.winfo_children() if w not in above]  # hidden while a notebook is made
        head("Layout", "See how they work", self.show_guide, hint=lambda: self.layout_hint(self.settings["layout"]))
        tiles = add(ttk.Frame(side), 4)
        tiles.columnconfigure((0, 1, 2), weight=1, uniform="tile")
        self.tiles = {}
        for column, (key, name) in enumerate(TILE_NAMES.items()):
            self.tiles[key] = ttk.Radiobutton(tiles, text=name, image=self.tile_picture(key), compound="top", value=key,
                                              variable=self.vars["layout"], style="Tile.TRadiobutton")
            Hint(theme, self.tiles[key], lambda key=key: self.layout_hint(self.a5_layout if key in A5_LAYOUTS else key))
            self.tiles[key].grid(row=0, column=column, sticky="nsew")
        self.a5_layout, self.a5_pictures = "booklet", {layout: self.tile_picture(layout) for layout in A5_LAYOUTS}
        self.tile_row = tiles
        self.layout_note = add(ttk.Label(side, style="Note.TLabel", wraplength=wrap), 7)
        group, gutter = pair(("Sheets per booklet", lambda box: ttk.Spinbox(box, from_=1, to=50, width=4, justify="center", textvariable=self.vars["group"])),
                             ("Extra space at fold (mm)", lambda box: ttk.Spinbox(box, from_=0, to=10, width=4, justify="center", textvariable=self.vars["gutter"])))
        self.fold_box, one, self.lines_box, self.marks_box = checks(("fold", "Fold into booklets"), ("one_booklet", "One booklet"), ("lines", "Cut and fold lines"), ("marks", "Spine numbers"))
        for (label, field), name in ((group, "group"), (gutter, "gutter")):
            for widget in (label, field):
                Hint(theme, widget, HINTS[name])
        self.fold_box.config(command=lambda: self.vars["layout"].set("booklet" if self.fold.get() else "spread"))
        self.group_row, self.gutter_row = (*group, one), gutter

        above = set(side.winfo_children())
        head("Text")
        (_, font), (_, size) = pair(
            ("Font", lambda box: ttk.Combobox(box, textvariable=self.vars["font"], width=8, values=[OWN_FONT, *self.fonts], state="readonly", height=12)),
            ("Size (pt)", lambda box: ttk.Combobox(box, textvariable=self.vars["font_size"], width=5, values=[f"{s:g}" for s in SIZES], state="readonly", height=16)))
        (_, lines), (_, margin) = pair(
            ("Line spacing", lambda box: ttk.Combobox(box, textvariable=self.vars["spacing"], width=8, values=list(SPACING_NAMES.values()), state="readonly")),
            ("Margins (mm)", lambda box: ttk.Spinbox(box, from_=5, to=25, width=4, justify="center", textvariable=self.vars["margin"])))

        head("Pages")
        boxes = checks(("cover", "Cover"), ("page_numbers", "Page numbers"), ("run_on", "Join chapters"), ("small_pictures", "Smaller pictures"),
                       ("hyphenate", "Hyphenate words"), ("trim_pdf", "Trim margins"))
        self.trim_box, self.margin_box = boxes.pop(), margin
        Hint(theme, self.trim_box, self.trim_hint)
        self.text_widgets = [font, size, lines, margin, *boxes]
        self.run_on_box = boxes[2]

        self.for_books += [w for w in side.winfo_children() if w not in above]
        self.save_button = ttk.Button(result, text="Save PDF", command=self.save, style="Save.TButton")
        self.save_button.pack(side="bottom", fill="x", pady=(p(8), 0))
        self.files = tk.StringVar(value=self.prefs["two_sided"])
        choice = ttk.Frame(result)
        choice.pack(side="bottom", fill="x", pady=(p(12), 0))
        choice.columnconfigure((0, 1), weight=1, uniform="files")
        for column, (text, value) in enumerate((("One PDF", "auto"), ("Fronts and backs", "hand"))):
            button = ttk.Radiobutton(choice, text=text, value=value, variable=self.files, style="Choice.Toolbutton", command=self.files_changed)
            Hint(theme, button, HINTS[value])
            button.grid(row=0, column=column, sticky="ew", padx=(p(3) * column, p(3) * (1 - column)))
        self.count_note = ttk.Label(result, style="Note.TLabel", wraplength=wrap)
        self.count_note.pack(side="bottom", anchor="w")
        self.fit_button = ttk.Button(result, text="Set sheets…", command=self.set_sheets, style="Link.TButton")
        self.fit_button.pack(side="right")
        Hint(theme, self.fit_button, HINTS["fit"])
        self.count_label = ttk.Label(result, style="Big.TLabel")
        self.count_label.pack(side="left")

        # The desk
        ttk.Frame(self.root, style="DeskLine.TFrame", width=1).pack(side="left", fill="y")
        main = ttk.Frame(self.root, style="Desk.TFrame")
        main.pack(side="left", fill="both", expand=True)
        bar = ttk.Frame(main, style="Desk.TFrame", padding=(p(16), p(12), p(12), p(12)))
        bar.pack(fill="x")

        def tray():
            """A rounded dark box for controls that belong together."""
            box = tk.Canvas(bar, bg=DESK, highlightthickness=0, height=p(36))
            inner = ttk.Frame(box, style="Raised.TFrame")

            def shape(_=None):
                w, h = inner.winfo_reqwidth() + p(8), p(36)
                if getattr(box, "shape", None) != w:
                    box.shape = w
                    box.config(width=w)
                    box.delete("all")
                    box.create_image(0, 0, anchor="nw", image=theme.box(DESK_RAISED, None, radius=9, width=w, height=h))
                    box.create_window(p(4), h // 2, anchor="w", window=inner)
            inner.bind("<Configure>", shape)
            box.after_idle(shape)
            return box, inner

        box, inner = tray()
        box.pack(side="left")
        for text, value in (("Printed sheets", "sheets"), ("Finished book", "book")):
            ttk.Radiobutton(inner, text=text, value=value, variable=self.view, style="Desk.Toolbutton", command=self.view_changed).pack(side="left")
        self.more_button = ttk.Button(bar, text=theme.icon("more"), style="DeskIcon.TButton", command=self.more_popup, width=3)
        self.more_button.pack(side="right", padx=(p(8), 0))

        def small(parent, icon, action):
            button = ttk.Button(parent, text=theme.icon(icon), style="Raised.TButton", command=action, width=3)
            button.pack(side="left")
            return button
        box, inner = tray()
        box.pack(side="right", padx=(p(8), 0))
        small(inner, "minus", lambda: self.set_zoom(self.zoom / 1.25))
        self.zoom_button = ttk.Button(inner, text="Fit", width=5, style="RaisedText.TButton", command=lambda: self.set_zoom(1))
        self.zoom_button.pack(side="left")
        small(inner, "plus", lambda: self.set_zoom(self.zoom * 1.25))
        box, inner = tray()
        box.pack(side="right")
        self.back_button = small(inner, "left", lambda: self.go(self.at() - 1))
        self.goto = ttk.Entry(inner, width=4, justify="center", style="Desk.TEntry", font=(theme.strong_font, 9))
        self.goto.pack(side="left", padx=(p(2), p(6)))
        self.goto.bind("<Return>", self.goto_typed)
        self.place_label = ttk.Label(inner, style="Raised.TLabel", width=12)
        self.place_label.pack(side="left")
        self.next_button = small(inner, "right", lambda: self.go(self.at() + 1))
        ttk.Frame(main, style="DeskLine.TFrame", height=1).pack(fill="x")

        foot = ttk.Frame(main, style="Desk.TFrame", padding=(p(18), p(10), p(14), p(10)), height=p(46))
        foot.pack(side="bottom", fill="x")
        foot.pack_propagate(False)
        ttk.Frame(main, style="DeskLine.TFrame", height=1).pack(side="bottom", fill="x")
        self.legend = ttk.Frame(foot, style="Desk.TFrame")
        self.legend_parts = []
        for colour, text in ((CUT, "Cut"), (FOLD, "Fold")):
            part = ttk.Frame(self.legend, style="Desk.TFrame")
            tk.Frame(part, bg=colour, width=p(14), height=p(3)).pack(side="left", padx=(p(12), p(6)))
            ttk.Label(part, text=text, style="DeskNote.TLabel").pack(side="left")
            self.legend_parts.append(part)
        self.status = ttk.Label(foot, style="DeskNote.TLabel")
        self.status.pack(side="left")
        self.cancel_button = ttk.Button(foot, text="Stop", command=self.stop, style="Desk.TButton")
        self.progress = ttk.Progressbar(foot, length=p(180), style="Desk.Horizontal.TProgressbar")
        self.backs = None  # the saved backs, while they still have to be printed
        self.backs_button = ttk.Button(foot, text="Open the backs", command=lambda: self.open_file(self.backs), style="Desk.TButton")
        self.update_button = ttk.Button(foot, text="Update preview", command=self.convert, style="Desk.TButton")

        self.strip = RemovedStrip(main, theme, self)
        self.holder = holder = ttk.Frame(main, style="Desk.TFrame")
        holder.pack(fill="both", expand=True)
        holder.rowconfigure(0, weight=1)
        holder.columnconfigure(0, weight=1)
        self.canvas = tk.Canvas(holder, bg=DESK, highlightthickness=0)
        self.canvas.grid(sticky="nsew")
        self.start_button = ttk.Button(self.canvas, text="Choose a book", style="DeskAccent.TButton", command=self.choose_book)
        self.notebook_button = ttk.Button(self.canvas, text="Make a notebook", style="DeskLarge.TButton", command=self.open_notebook)
        self.restore_look = ttk.Button(self.canvas, text="Put back", style="DeskAccent.TButton", command=self.put_shown_back)
        self.close_look = ttk.Button(self.canvas, text="Close", style="DeskLarge.TButton", command=lambda: self.look(None))
        self.start_picture = None
        self.scrollbars = down, across = (ttk.Scrollbar(holder, command=self.canvas.yview, style="Desk.TScrollbar"),
                                          ttk.Scrollbar(holder, orient="horizontal", command=self.canvas.xview, style="Desk.TScrollbar"))
        down.grid(row=0, column=1, sticky="ns")
        across.grid(row=1, column=0, sticky="ew")
        self.canvas.config(yscrollcommand=down.set, xscrollcommand=across.set)
        self.canvas.bind("<Configure>", lambda _: self.later("draw", 60, self.draw))
        self.canvas.bind("<Button-1>", self.canvas_clicked)
        self.canvas.bind("<Motion>", self.hover)
        self.canvas.bind("<Leave>", lambda _: self.hover(None))
        self.canvas.bind("<Button-3>", self.page_menu)
        self.canvas.bind("<B1-Motion>", lambda e: self.canvas.scan_dragto(e.x, e.y, gain=1))
        self.canvas.bind("<MouseWheel>", self.wheel)
        self.canvas.bind("<Control-MouseWheel>", lambda e: self.set_zoom(self.zoom * (1.25 if e.delta > 0 else 0.8)))

    def has_focus(self, *widgets):
        """tkinter's focus_get() fails while the list of a drop-down is open, so ask Tk itself."""
        return str(self.root.tk.call("focus")) in map(str, widgets)

    def bind_keys(self):
        def key(sequence, action):
            self.root.bind(sequence, lambda _: action())

        def move(sequence, target):
            # Arrow keys belong to the settings while one of them has the focus.
            self.root.bind(sequence, lambda _: self.has_focus(self.root, self.canvas) and self.go(target()))
        key("<Control-o>", self.choose_book)
        key("<Control-n>", self.open_notebook)
        key("<Control-s>", self.save)
        key("<Control-comma>", self.preferences)
        key("<Control-plus>", lambda: self.set_zoom(self.zoom * 1.25))
        key("<Control-equal>", lambda: self.set_zoom(self.zoom * 1.25))
        key("<Control-minus>", lambda: self.set_zoom(self.zoom / 1.25))
        key("<Control-Key-0>", lambda: self.set_zoom(1))
        key("<F5>", self.convert)
        key("<Control-z>", self.put_last_back)
        key("<Next>", lambda: self.go(self.at() + 1))
        key("<Prior>", lambda: self.go(self.at() - 1))
        key("<Escape>", lambda: self.peek is not None and self.look(None))
        move("<Right>", lambda: self.at() + 1)
        move("<Left>", lambda: self.at() - 1)
        move("<Home>", lambda: 0)
        move("<End>", lambda: len(self.items() if self.peek is None else self.left_out()) - 1)

    # ---- settings --------------------------------------------------------------

    def show_settings(self):
        """Copy self.settings into the controls."""
        self.loading = True
        for name, value in self.settings.items():
            if name == "spacing":
                value = SPACING_NAMES[value]
            elif name == "font":
                value = value or OWN_FONT
            elif name == "font_size":
                value = f"{value:g}"
            self.vars[name].set(value)
        self.loading = False
        self.show_preset()

    def presets(self):
        """Built-in presets leave page numbers, cover and hyphens alone; your own keep everything."""
        return {**{name: values for name, (values, _) in PRESETS.items()}, **self.own_presets}

    def show_preset(self):
        """Name the preset that matches the settings, preferring the one that was picked."""
        presets = self.presets()
        same = [name for name, values in presets.items() if values.items() <= self.settings.items()]
        if self.preset.get() not in same:
            self.preset.set(same[0] if same else CUSTOM)

    def preset_hint(self):
        name = self.preset.get()
        note = PRESETS[name][1] if name in PRESETS else "Your own preset." if name in self.own_presets else "Your own mix of settings."
        return f"{name}: {note[0].lower()}{note[1:]}"

    def layout_hint(self, layout):
        """What to do with the paper, and how to print it."""
        how = "Print the fronts, then the backs." if self.by_hand() else f"Print: {print_setup(layout).lower()}."
        return f"{LAYOUTS[layout][1]}. {how}"

    def open_presets(self, _=None):
        self.preset_box.focus_set()
        self.preset_list = self.preset_items()
        Popup(self.theme, self.preset_box, self.preset_list, self.preset_box.winfo_width())
        return "break"

    def preset_items(self):
        """The presets under a heading for each kind of book, with their text size."""
        items, groups = [], {name: {k: v for k, (v, _) in presets.items()} for name, presets in PRESET_GROUPS.items()}
        for title, presets in {**groups, "Your presets": self.own_presets}.items():
            if presets:
                items += [title, *((name, f"{values['font_size']:g} pt", lambda name=name: self.choose_preset(name),
                                    "on" if name == self.preset.get() else "") for name, values in presets.items())]
        return items

    def choose_preset(self, name):
        self.preset.set(name)
        self.preset_chosen()

    def preset_chosen(self, _=None):
        self.apply(self.presets()[self.preset.get()])

    def apply(self, changes):
        self.settings.update(changes)
        self.show_settings()
        self.settings_updated(text=True)

    def set_sheets(self):
        if self.book and not self.is_pdf() and not self.is_notebook():
            self.fit = FitDialog(self, {key: name for key, (name, _) in LAYOUTS.items()})

    def save_preset(self):
        name = self.ask("Save as preset", "Name for these settings")
        name = " ".join((name or "").split())[:40]
        if not name:
            return
        if name in PRESETS or name == CUSTOM:
            messagebox.showerror(APP, f"\"{name}\" is a built-in name. Choose another one.", parent=self.root)
            return
        if name in self.own_presets and not messagebox.askyesno(APP, f"Replace your preset \"{name}\"?", parent=self.root):
            return
        self.own_presets[name] = dict(self.settings)
        self.preset.set(name)
        self.show_preset()
        self.save_config()

    def delete_preset(self):
        name = self.preset.get()
        if name in self.own_presets and messagebox.askyesno(APP, f"Delete your preset \"{name}\"?", parent=self.root):
            del self.own_presets[name]
            self.show_preset()
            self.save_config()

    def setting_changed(self, name):
        if self.loading:
            return
        value = self.vars[name].get()
        if name in ("group", "gutter", "margin"):
            low, high = {"group": (1, 50), "gutter": (0, 10), "margin": (5, 25)}[name]
            if not value.isdigit() or not low <= int(value) <= high:
                return  # still typing
            value = int(value)
        elif name == "font_size":
            value = float(value)
        elif name == "spacing":
            value = next(key for key, label in SPACING_NAMES.items() if label == value)
        elif name == "font":
            value = "" if value == OWN_FONT else value
        if self.settings[name] == value:
            return
        self.settings[name] = value
        self.show_preset()
        self.settings_updated(text=name not in ("group", "gutter", "marks", "lines", "one_booklet"))  # the layout sets the page size

    def settings_updated(self, text):
        if self.is_notebook():
            self.notebook["layout"] = self.settings["layout"]
            self.convert()  # takes no time
        elif text:
            if self.job and self.job_key != self.key():
                self.stop_job()
            if self.key() in self.cache or self.prefs["auto_preview"]:
                self.later("convert", 700, self.convert)
        self.refresh()
        self.later("draw", 60, self.draw)

    def reset_settings(self):
        self.settings = dict(DEFAULT_PRINT)
        self.show_settings()
        self.settings_updated(text=True)

    def save_config(self):
        kept = {**self.settings, "layout": self.book_layout or self.settings["layout"]} if self.prefs["remember"] else load_config()[0]
        try:
            CONFIG.parent.mkdir(parents=True, exist_ok=True)
            CONFIG.write_text(json.dumps({"print": kept, "prefs": self.prefs, "recent": self.recent,
                                          "presets": self.own_presets, "kept": self.all_kept, "removed": self.all_removed,
                                          "notebook": self.notebook if self.prefs["remember"] else load_config()[6]},
                                         indent=2), encoding="utf-8")
        except OSError as error:
            messagebox.showwarning(APP, f"Your settings could not be saved.\n\n{error}", parent=self.root)

    def show_guide(self):
        if self.guide and self.guide.winfo_exists() and self.guide.tiny == self.is_notebook():
            self.guide.lift()
            self.guide.focus_set()
        else:
            if self.guide and self.guide.winfo_exists():
                self.guide.destroy()
            self.guide = LayoutGuide(self.root, self.settings["layout"], self.choose_layout, self.px, self.advice, tiny=self.is_notebook())

    def choose_layout(self, layout):
        if layout != TINY or self.is_notebook():  # a book may have been opened since
            self.vars["layout"].set(layout)

    def preferences(self):
        box = tk.Toplevel(self.root)
        box.withdraw()
        box.title("Preferences")
        box.transient(self.root)
        box.resizable(False, False)
        p = self.px
        body = ttk.Frame(box, padding=p(18))
        body.pack()
        folder = tk.StringVar(value=self.prefs["save_folder"])
        calibre = tk.StringVar(value=self.prefs["calibre"])
        flags = {name: tk.BooleanVar(value=self.prefs[name]) for name in ("open_after", "auto_preview", "remember")}

        def path_row(row, title, note, var, browse):
            line = ttk.Frame(body)
            line.grid(row=row, column=0, sticky="w", pady=(p(0 if not row else 16), p(4)))
            ttk.Label(line, text=title, style="Head.TLabel").pack(side="left")
            InfoIcon(self.theme, line, note).pack(side="left")
            ttk.Entry(body, textvariable=var, width=52).grid(row=row + 1, column=0, sticky="ew")
            ttk.Button(body, text="Browse…", command=browse).grid(row=row + 1, column=1, padx=(p(6), 0))

        def browse_folder():
            name = filedialog.askdirectory(parent=box, initialdir=folder.get() or None)
            if name:
                folder.set(os.path.normpath(name))

        def browse_calibre():
            name = filedialog.askopenfilename(parent=box, title="Find ebook-convert.exe",
                                              filetypes=[("ebook-convert", "ebook-convert.exe")])
            if name:
                calibre.set(os.path.normpath(name))

        path_row(0, "Save PDFs in", "Leave empty to save beside the book.", folder, browse_folder)
        try:
            found = f"Leave empty to use {find_calibre()}"
        except ConvertError:
            found = "Calibre was not found. Install it, or point to ebook-convert.exe."
        path_row(3, "Calibre converter", found, calibre, browse_calibre)
        ttk.Label(body, text="Behaviour", style="Head.TLabel").grid(row=6, column=0, sticky="w", pady=(p(16), 0))
        for i, (name, text) in enumerate((("open_after", "Open the PDF after saving"),
                                          ("auto_preview", "Update the preview when text settings change"),
                                          ("remember", "Remember my print settings for next time"))):
            ttk.Checkbutton(body, text=text, variable=flags[name]).grid(row=7 + i, column=0, sticky="w", pady=(p(6), 0))

        def accept(_=None):
            if folder.get().strip() and not os.path.isdir(folder.get().strip()):
                messagebox.showerror("Preferences", "That save folder does not exist.", parent=box)
                return
            if calibre.get().strip() and not os.path.isfile(calibre.get().strip()):
                messagebox.showerror("Preferences", "That Calibre file does not exist.", parent=box)
                return
            self.prefs.update(save_folder=folder.get().strip(), calibre=calibre.get().strip(),
                              **{name: var.get() for name, var in flags.items()})
            self.save_config()
            box.destroy()
            self.refresh()
            if self.book and self.prefs["auto_preview"] and not self.is_current():
                self.convert()

        buttons = ttk.Frame(body)
        buttons.grid(row=10, column=0, columnspan=2, sticky="e", pady=(p(20), 0))
        ttk.Button(buttons, text="OK", command=accept, style="Accent.TButton").pack(side="left", padx=p(6))
        ttk.Button(buttons, text="Cancel", command=box.destroy).pack(side="left")
        box.bind("<Return>", accept)
        box.bind("<Escape>", lambda _: box.destroy())
        box.update_idletasks()
        box.geometry(f"+{self.root.winfo_rootx() + p(120)}+{self.root.winfo_rooty() + p(70)}")
        box.deiconify()
        box.grab_set()
        box.focus_set()
        return box

    # ---- books and conversion ----------------------------------------------------

    def choose_book(self):
        start = os.path.dirname(self.recent[0]) if self.recent else None
        name = filedialog.askopenfilename(parent=self.root, title="Open book", filetypes=BOOK_TYPES, initialdir=start)
        if name:
            self.open_book(name)

    def open_book(self, name):
        path = Path(name).resolve()
        if not path.is_file():
            self.recent = [r for r in self.recent if r != str(path)]
            messagebox.showerror(APP, f"This book is no longer there:\n{path}", parent=self.root)
            return
        self.stop_job()
        if self.book_layout:
            self.settings["layout"], self.book_layout = self.book_layout, None
            self.show_settings()
        self.book, self.pages, self.pages_key, self.peek = path, None, None, None
        self.position, self.pending_save, self.backs = 0, None, None
        self.removed = list(self.all_removed.get(str(path), ()))
        self.sections = sections(path) if path.suffix.lower() == ".epub" else []
        self.kept = list(self.all_kept.get(str(path), ()))
        self.recent = [str(path), *(r for r in self.recent if r != str(path))][:8]
        self.save_config()
        self.convert()

    def open_notebook(self):
        self.stop_job()
        self.book, self.pages, self.pages_key, self.peek = NOTEBOOK, None, None, None
        self.position, self.pending_save, self.backs = 0, None, None
        self.removed, self.sections, self.kept = [], [], []
        if not self.book_layout:
            self.book_layout, self.settings["layout"] = self.settings["layout"], self.notebook["layout"]
            self.show_settings()
        self.convert()
        self.canvas.focus_set()

    def notebook_changed(self):
        self.convert()
        self.later("config", 1500, self.save_config)

    def is_notebook(self):
        return self.book is NOTEBOOK

    def keep_extras(self, hrefs):
        """Print these suggested sections; leave the others out."""
        if self.pages is not None:
            self.arrange(self.pages.removed, hrefs, None)

    def is_pdf(self):
        return bool(self.book) and self.book.suffix.lower() == ".pdf"

    def key(self, settings=None):
        """What a conversion depends on. Equal keys give the same pages."""
        if not self.book:
            return None
        if self.is_pdf():
            s = settings or self.settings
            return (self.book, paper(s["layout"]), s["margin"]) if s["trim_pdf"] else self.book
        if self.is_notebook():
            return self.book, Options(**{**self.notebook, "layout": self.settings["layout"]})
        s = settings or self.settings
        return self.book, TextOptions(s["font_size"], s["margin"], s["spacing"], s["page_numbers"], s["cover"], s["hyphenate"],
                                      paper(s["layout"]), s["font"], (), suggested(self.sections),
                                      s["run_on"] and bool(self.sections), s["small_pictures"])

    def is_current(self):
        return self.pages is not None and self.pages_key == self.key()

    def convert(self):
        self.forget("convert")
        key = self.key()
        if not key or self.is_current() or (self.job and self.job_key == key):
            return
        if key in self.cache:
            self.stop_job()
            self.show_pages(key, self.cache[key])
            return
        self.stop_job()
        if self.is_notebook():
            self.show_pages(key, make_notebook(key[1]))
            return
        if self.is_pdf():
            try:
                source = open_pages(self.book)
            except ConvertError as error:
                self.failed(error)
                return
            if self.settings["trim_pdf"]:
                self.trim(key, source)
            else:
                self.show_pages(key, BookPages(source))
            return
        self.serial += 1
        serial, target = self.serial, self.tmp / f"{self.serial}.pdf"
        try:
            self.job = job = Conversion(self.book, target, key[1], self.prefs["calibre"])
        except ConvertError as error:
            self.failed(error)
            return
        self.job_key = key

        def work():
            try:
                if job.run(lambda percent: self.events.put(("progress", serial, percent))):
                    self.events.put(("done", serial, (key, target)))
            except Exception as error:
                self.events.put(("error", serial, error))
        threading.Thread(target=work, daemon=True).start()
        self.progress.config(value=0)
        self.refresh()

    def trim(self, key, source):
        """Cut the empty edges off a PDF, a little at a time so that the window keeps working."""
        book = self.book
        self.job = job = TrimJob()
        self.job_key = key
        work = Trimmed(source, cell(self.settings["layout"]), self.settings["margin"], self.boxes.get(book))
        steps = work.steps()

        def step():
            if job.cancelled or self.job is not job:
                source.close()
                work.doc.close()
                return
            try:
                pause = time.monotonic() + .04
                while time.monotonic() < pause:
                    done, total = next(steps)
                self.progress.config(value=done / total * 100)
                self.root.after(1, step)
            except StopIteration:
                source.close()
                self.job, self.boxes = None, {book: work.boxes}
                self.scales[key] = work.scale, work.before
                self.show_pages(key, BookPages(work.doc))
            except (RuntimeError, ValueError) as error:  # a damaged page
                source.close()
                work.doc.close()
                self.job = None
                self.failed(ConvertError(f"The margins of this PDF could not be trimmed. Turn off Trim margins to print it as it is.\n\n{error}"))
        self.root.after(1, step)
        self.progress.config(value=0)
        self.refresh()

    def trim_hint(self):
        text = "Cuts off the empty edges of a PDF, so the text prints larger. The Margins setting is what remains. Nothing printed is cut off."
        now = self.scales.get(self.pages_key) if self.is_current() else None
        if now:
            text += f" This PDF prints at {now[0]:.0%} of its size" + (f", without trimming {now[1]:.0%}." if now[0] > now[1] else ": its margins are small already.")
        return text

    def poll(self):
        """Handle messages from the conversion thread; only this thread touches the window."""
        self.root.after(80, self.poll)  # first, so an error below cannot end the loop
        while not self.events.empty():
            kind, serial, value = self.events.get()
            if serial != self.serial or not self.job:
                continue  # from a conversion that was replaced
            if kind == "progress":
                self.progress.config(value=value)
            else:
                self.job = None
                if kind == "error":
                    self.failed(value)
                else:
                    try:
                        self.show_pages(value[0], open_converted(value[1], value[0][1], self.sections))
                    except ConvertError as error:
                        self.failed(error)

    def stop_job(self):
        self.forget("convert")
        if self.job:
            job, self.job = self.job, None
            threading.Thread(target=job.cancel, daemon=True).start()

    def stop(self):
        self.stop_job()
        self.pending_save = None
        self.refresh("Stopped.")
        self.draw()

    def failed(self, error):
        self.pending_save = None
        self.refresh("The book could not be converted.")
        self.draw()
        messagebox.showerror(APP, str(error), parent=self.root)

    def show_pages(self, key, pages):
        before = len(self.items())
        self.keep(key, pages)
        self.pages, self.pages_key, self.peek = pages, key, None
        missing = len(self.removed) - len(pages.removed)
        if before > 1:  # stay at about the same place in the book
            self.position = round(self.position / (before - 1) * (len(self.items()) - 1))
        self.refresh(f"{missing} removed page{'s are' if missing > 1 else ' is'} back, because the text is divided differently now." if missing else None)
        self.draw()
        if self.pending_save:
            target, self.pending_save = self.pending_save, None
            self.export(target)

    def keep(self, key, pages):
        self.cache[key] = pages
        pages.arrange(pages.find(self.removed) if self.removed else [], self.kept)
        for old in list(self.cache)[:-20]:  # keep a number of them, so switching back is instant
            if old != key and self.cache[old] not in (self.pages, self.exporting):
                self.cache.pop(old).close()

    def remember(self, key, path):
        """Take in a conversion made by the sheet finder."""
        self.keep(key, open_converted(path, key[1], self.sections))
        return self.cache[key]

    def known_conversions(self):
        """(choice, pages) of the open book, as a starting point for estimates."""
        result = []
        for key, pages in self.cache.items():
            if isinstance(key, tuple) and key[0] == self.book:
                o = key[1]
                result.append((as_choice({"layout": POCKET if o.paper == "a6" else "booklet", "font": o.font, "gutter": 0,
                                          "font_size": o.font_size, "margin": o.margin, "spacing": o.spacing}), len(pages.doc)))
        return result

    # ---- preview -------------------------------------------------------------------

    def items(self):
        """What the arrows step through: sheets (front and back), or spreads of the finished book."""
        if self.pages is None:
            return []
        count = len(self.pages)
        if self.view.get() == "sheets":
            order = sides(count, self.settings["layout"], self.group())
            return list(zip(order[::2], order[1::2]))
        if self.settings["layout"] == "spread":
            return [(pair,) for pair in sides(count, "spread") if pair != (None, None)]
        return [((i - 1 if i else None, i if i < count else None),) for i in range(0, count + 1, 2)]

    def draw_start(self, width, height):
        """What the desk shows without a preview."""
        canvas, p, theme = self.canvas, self.px, self.theme
        x, y = width / 2, height / 2 - p(60)
        if self.book:
            canvas.create_text(x, y + p(30), text="Making the preview…" if self.job else "No preview yet", fill=ON_DESK, font=(theme.display_font, 16))
            canvas.create_text(x, y + p(58), text="Long books take up to a minute." if self.job else "Press F5 to try again.", fill=ON_DESK_MUTED, font=(theme.text_font, 10))
            return
        if not self.start_picture:
            self.start_picture = self.paint_start()
        canvas.create_image(x, y - p(40), image=self.start_picture)
        canvas.create_text(x, y + p(56), text="Print a real book", fill=ON_DESK, font=(theme.display_font, 20))
        canvas.create_text(x, y + p(88), text="From an ebook or PDF, or an empty notebook with your own paper. Ready to fold, cut or staple.", fill=ON_DESK_MUTED, font=(theme.text_font, 10))
        canvas.create_window(x - p(5), y + p(130), window=self.start_button, anchor="e")
        canvas.create_window(x + p(5), y + p(130), window=self.notebook_button, anchor="w")

    def paint_start(self):
        """An open book on a sheet of A4, with its fold line."""
        p = self.px
        w, h = p(210), p(140)

        def paint(page):
            page.draw_rect((p(8), p(14), w - p(8), h - p(6)), color=None, fill=rgb("#2f4049"), radius=0.04)
            for side in (-1, 1):
                x = w / 2
                outer = x + side * p(82)
                page.draw_quad(pymupdf.Quad((x, p(24)), (outer, p(16)), (x, p(118)), (outer, p(110))), color=None, fill=rgb("#ffffff" if side > 0 else "#eef2f3"))
                for i in range(6):
                    y = p(36 + i * 12)
                    end = 0.5 if i == 5 else 0.84
                    page.draw_line((x + side * p(82) * 0.16, y - p(1)), (x + side * p(82) * end, y - p(1 + 7 * (end - .16))), color=rgb("#b9c5ca"), width=p(2))
            page.draw_line((w / 2, p(6)), (w / 2, h), color=rgb("#4da3d8"), width=p(2), dashes=f"[{p(5)} {p(4)}] 0")
        return self.theme.picture(w, h, paint)

    def draw(self):
        self.forget("draw")
        canvas, p = self.canvas, self.px
        canvas.delete("all")
        self.images, self.slots, self.hovered = [], [], None
        for bar in self.scrollbars:  # at zoom 1 everything fits
            bar.grid() if self.zoom > 1 and self.pages is not None else bar.grid_remove()
        width, height = canvas.winfo_width(), canvas.winfo_height()
        items = self.items()
        if not items:
            canvas.config(scrollregion=(0, 0, width, height))
            self.draw_start(width, height)
            return
        if self.peek is not None:
            self.draw_look(width, height)
            return
        self.position = max(0, min(self.position, len(items) - 1))
        shown = items[self.position]
        sheets = self.view.get() == "sheets"
        layout = self.settings["layout"]
        size = cell(layout)
        columns = 4 if len(shown[0]) == 8 else 2
        rows = len(shown[0]) // columns
        paper_w, paper_h = size[0] * columns, size[1] * rows
        across = len(shown) if paper_h > paper_w else 1  # portrait sheets go beside each other
        down = len(shown) // across
        pad, head = p(26), p(24) if sheets else 0
        folds = sheets and layout in ("booklet", POCKET, TINY)
        above = p(26) if folds else 0
        group = self.group()
        fit = min(((width - pad) / across - pad) / paper_w, ((height - pad - above) / down - pad - head) / paper_h)
        scale = max(0.1, fit * self.zoom)
        w, h = paper_w * scale, paper_h * scale
        total_w, total = pad + across * (w + pad), pad + above + down * (h + head + pad)
        x = pad + max(0, (width - total_w) / 2)
        y = pad + above + max(0, (height - total) / 2)
        marks = [((), ())] * len(shown)
        if sheets:
            marks = print_marks(len(self.pages), layout, group, self.settings["marks"], self.settings["lines"])[self.position * 2:][:2]
        if folds:
            places = booklet_places(len(self.pages), layout, group)[self.position * 2]
            names = [f"booklet {b} of {of}, {'half-sheet' if layout == POCKET else 'sheet'} {n} of {size}" for b, of, n, size in places]
            text = f"Top: {names[0]}.  Bottom: {names[1]}." if layout == POCKET else names[0].capitalize()
            if layout == TINY:
                text = "Booklet and sheet:  " + ",  ".join(f"{where} {b}-{n}" for where, (b, _, n, _) in zip(("top left", "top right", "bottom left", "bottom right"), places))
            canvas.create_text(x, y - above / 2 - p(4), anchor="w", text=text, fill=ON_DESK, font=(self.theme.strong_font, 10))
        gutter = self.settings["gutter"] if layout != "spread" else 0
        last = len(self.pages)
        for n, pair in enumerate(shown):
            if sheets:
                pairs = [" and ".join("blank" if i is None else str(i + 1) for i in pair[r:r + 2])
                        for r in range(0, len(pair), 2)]
                names = "blank" if not any(i is not None for i in pair) else "pages " + ", then ".join(pairs)
                canvas.create_text(x, y + head / 2 - p(3), anchor="w", fill=ON_DESK_MUTED, font=(self.theme.text_font, 9),
                                   text=f"{'Back' if n else 'Front'}: {names}")
            y += head
            with pymupdf.open() as doc:
                pixels = draw_side(doc, self.pages, pair, gutter, size, *marks[n]).get_pixmap(matrix=pymupdf.Matrix(scale, scale))
                image = tk.PhotoImage(data=pixels.tobytes("ppm"))
            self.images.append(image)
            left, right = x, x + w
            if not sheets and layout != "spread":  # no paper beside the first and last page
                left, right = (x + w / 2 if pair[0] is None else x), (x + w / 2 if pair[1] is None else right)
            self.shadow(left, y, right, y + h)
            canvas.create_image(x, y, image=image, anchor="nw")
            for slot, number in enumerate(pair):
                if number is not None:
                    a, b = x + slot % columns * w / columns, y + slot // columns * size[1] * scale
                    self.slots.append((a, b, a + w / columns, b + size[1] * scale, number))
            if left > x:
                canvas.create_rectangle(x - 1, y - 1, left - p(7), y + h + 2, fill=DESK, outline=DESK)
                canvas.create_rectangle(left - p(7), y, left, y + h, fill=blend(DESK, "#0f171b", .4), outline="")
            if right < x + w:
                canvas.create_rectangle(right + p(7), y - 1, x + w + 2, y + h + 2, fill=DESK, outline=DESK)
                canvas.create_rectangle(right, y, right + p(7), y + h, fill=blend(DESK, "#0f171b", .4), outline="")
            middle = x + w / 2
            if sheets and layout != "spread":
                label = 32 * MM * scale if self.settings["lines"] else 0  # leave the printed numbers visible
                for top in (y, y + h / 2)[:rows]:
                    for fold in (x + w / 4, x + w * 3 / 4) if layout == TINY else (middle,):
                        canvas.create_line(fold, top + label, fold, top + h / rows, fill=CUT if layout == "cut" else FOLD, width=2, dash=(6, 4))
                if rows > 1:
                    canvas.create_line(x + label, y + h / 2, x + w, y + h / 2, fill=CUT, width=2, dash=(6, 4))
                if layout == TINY:
                    canvas.create_line(middle, y + label, middle, y + h, fill=CUT, width=2, dash=(6, 4))
            elif left < middle < right:
                canvas.create_line(middle, y, middle, y + h, fill="#d5dadc")
            if across > 1:
                x, y = x + w + pad, y - head
            else:
                y += h + pad
        canvas.config(scrollregion=(0, 0, max(width, total_w), max(height, total)))
        if sheets:
            word, now, end = "sheets", self.position + 1, len(items)
        else:
            word, now, end = "pages", next(i for i in reversed(shown[0]) if i is not None) + 1, last
        self.show_place(now, f"of {end} {word}", self.position, len(items))

    def left_out(self):
        """Every page in the strip on the left, from top to bottom."""
        pages = self.pages
        return [*reversed(pages.removed), *(i for e in pages.extras if e.href not in pages.kept for i in e.pages)]

    def look(self, real):
        """Show a page that is left out in large; None returns to the sheets."""
        self.peek = real
        self.canvas.xview_moveto(0)
        self.canvas.yview_moveto(0)
        self.canvas.focus_set()
        self.refresh()
        self.draw()

    def put_shown_back(self):
        """Put back the page that is shown in large, and go to its new place."""
        real, extra = self.peek, self.pages.extra_of(self.peek)
        if extra and extra.href not in self.pages.kept:
            self.keep_extras([*self.pages.kept, extra.href])
        else:
            self.put_back(real)
        if self.peek is None and real in self.pages.order:
            number = self.pages.order.index(real)
            self.go(next(i for i, item in enumerate(self.items()) if any(number in side for side in item)))

    def draw_look(self, width, height):
        canvas, p, page, extra = self.canvas, self.px, self.pages.doc[self.peek], self.pages.extra_of(self.peek)
        everything = self.left_out()
        pad, top = p(26), p(70)
        scale = min((width - 2 * pad) / page.rect.width, (height - top - pad) / page.rect.height) * self.zoom
        scale = max(0.1, scale)
        w, h = page.rect.width * scale, page.rect.height * scale
        x = max(pad, (width - w) / 2)
        title, note = "Removed page", "Not printed"
        if extra and extra.href not in self.pages.kept:
            title = EXTRA[extra.kind]
            if len(extra.pages) > 1:
                note = f"Page {extra.pages.index(self.peek) + 1} of {len(extra.pages)}. Put back returns all of them"
        canvas.create_text(pad, p(25), anchor="w", text=title, fill=ON_DESK, font=(self.theme.strong_font, 11))
        canvas.create_text(pad, p(45), anchor="w", text=note, fill=ON_DESK_MUTED, font=(self.theme.text_font, 9))
        canvas.create_window(width - pad, p(35), anchor="e", window=self.close_look)
        canvas.create_window(width - pad - self.close_look.winfo_reqwidth() - p(8), p(35), anchor="e", window=self.restore_look)
        self.shadow(x, top, x + w, top + h)
        self.images.append(tk.PhotoImage(data=page.get_pixmap(matrix=pymupdf.Matrix(scale, scale)).tobytes("ppm")))
        canvas.create_image(x, top, image=self.images[-1], anchor="nw")
        canvas.config(scrollregion=(0, 0, max(width, w + 2 * pad), max(height, top + h + pad)))
        self.show_place(everything.index(self.peek) + 1, f"of {len(everything)} left out", self.at(), len(everything))

    def shadow(self, left, top, right, bottom):
        for i, share in enumerate((.12, .28, .5, .75)):
            spread, down = self.px(7 - 2 * i), self.px(3)
            self.canvas.create_rectangle(left - spread, top - spread + down, right + spread, bottom + spread + down,
                                         fill=blend(DESK, "#0f171b", share), outline="")

    def show_place(self, now, text, position, count):
        """The page number and arrows above the preview."""
        self.zoom_button.config(text="Fit" if self.zoom == 1 else f"{self.zoom * 100:.0f}%")
        self.place_label.config(text=text)
        if not self.has_focus(self.goto):
            self.goto.delete(0, "end")
            self.goto.insert(0, now)
        self.back_button.state(["!disabled" if position else "disabled"])
        self.next_button.state(["!disabled" if position < count - 1 else "disabled"])

    def at(self):
        """Where the arrows are: among the left-out pages while one is shown in large, else among the sheets."""
        return self.position if self.peek is None else self.left_out().index(self.peek)

    def go(self, position):
        if self.peek is not None:
            pages = self.left_out()
            real = pages[max(0, min(position, len(pages) - 1))]
            if real != self.peek:
                self.look(real)
            return
        items = self.items()
        if items:
            position = max(0, min(position, len(items) - 1))
            if position != self.position:
                self.position = position
                self.canvas.xview_moveto(0)
                self.canvas.yview_moveto(0)
                self.draw()

    def goto_typed(self, _=None):
        text = self.goto.get().strip()
        self.canvas.focus_set()
        if text.isdigit() and self.pages is not None:
            number = int(text) - 1
            if self.view.get() == "book" and self.peek is None:
                number = next((i for i, item in enumerate(self.items()) if number in item[0]), len(self.items()) - 1)
            self.go(number)
        self.draw()

    def view_changed(self):
        self.position, self.peek = 0, None
        self.refresh()
        self.draw()

    def set_zoom(self, zoom):
        self.zoom = max(0.5, min(5, zoom))
        if abs(self.zoom - 1) < 0.02:
            self.zoom = 1
        self.draw()

    def wheel(self, event):
        step = -1 if event.delta > 0 else 1
        top, bottom = self.canvas.yview()
        if (step < 0 and top <= 0) or (step > 0 and bottom >= 1):
            self.go(self.at() + step)
        else:
            self.canvas.yview_scroll(step * 2, "units")

    def canvas_clicked(self, event):
        self.canvas.focus_set()
        self.canvas.scan_mark(event.x, event.y)
        if "remove" in self.canvas.gettags("current") and self.hovered is not None:
            self.remove_page(self.hovered)
            return

    # ---- removing pages --------------------------------------------------------------

    def page_at(self, event):
        x, y = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)
        return next((slot for slot in self.slots if slot[0] <= x < slot[2] and slot[1] <= y < slot[3]), None)

    def pill(self, width, height):
        width = -(-width // self.px(8)) * self.px(8)  # few different sizes, so few pictures
        if width not in self.pills:
            self.pills[width] = self.theme.box("#22313a", None, radius=99, width=width, height=height)
        return self.pills[width]

    def hover(self, event):
        """Show a button on the page under the mouse."""
        slot = self.page_at(event) if event and not self.exporting and not self.is_notebook() else None
        number = slot[4] if slot else None
        if number == self.hovered:
            return
        self.hovered, canvas, p = number, self.canvas, self.px
        canvas.delete("remove")
        if slot:
            x, y = (slot[0] + slot[2]) / 2, slot[1] + p(24)
            text = canvas.create_text(x, y, text=f"Remove page {number + 1}", fill="white", font=(self.theme.strong_font, 9), tags="remove")
            left, top, right, bottom = canvas.bbox(text)
            canvas.create_image(x, y, image=self.pill(right - left + p(24), bottom - top + p(12)), tags="remove")
            canvas.tag_raise(text)
            canvas.tag_bind("remove", "<Enter>", lambda _: canvas.config(cursor="hand2"))
            canvas.tag_bind("remove", "<Leave>", lambda _: canvas.config(cursor=""))
        else:
            canvas.config(cursor="")

    def page_menu(self, event):
        slot = self.page_at(event)
        if slot and not self.exporting and not self.is_notebook():
            self.hover(event)
            self.canvas.focus_set()
            anchor = tk.Frame(self.canvas, width=1, height=1, bg=DESK)
            anchor.place(x=event.x, y=event.y)
            anchor.update_idletasks()
            Popup(self.theme, anchor, [(f"Remove page {slot[4] + 1}", "", lambda: self.remove_page(slot[4]), ""),
                                       ("Put last removed page back", "Ctrl+Z", self.put_last_back, "" if self.pages.removed else "off")])
            self.root.after(200, anchor.destroy)

    def arrange(self, removed, kept, message):
        """removed: places in the converted book, in the order they were removed. kept: suggested sections to print."""
        if self.pages is None or self.exporting:
            return
        pages, before = self.pages, set(self.pages.removed)
        if not pages.arrange(removed, kept):
            self.refresh("The last page cannot be removed.")
            return
        # Names of pages that this conversion does not have stay, for when the old settings return.
        if self.peek not in self.left_out():
            self.peek = None
        put_back = {pages.name(i) for i in before - set(removed)}
        known = {pages.name(i) for i in removed}
        self.removed = [n for n in self.removed if n not in put_back and n not in known] + [pages.name(i) for i in pages.removed]
        self.kept = [e.href for e in pages.extras if e.href in pages.kept]
        for store, value in ((self.all_removed, self.removed), (self.all_kept, self.kept)):
            store.pop(str(self.book), None)
            for old in list(store)[:-49]:
                del store[old]
            if value:
                store[str(self.book)] = value
        for other in self.cache.values():  # the same choice at other text sizes
            if other is not pages:
                other.arrange(other.find(self.removed) if self.removed else [], self.kept)
        self.save_config()
        self.canvas.config(cursor="")
        self.refresh(message)
        self.draw()

    def remove_page(self, number):
        if self.pages is None or number >= len(self.pages):
            return
        real, message = self.pages.order[number], f"Page {number + 1} removed. The pages after it moved up."
        extra = self.pages.extra_of(real)
        if extra and len(extra.pages) == 1:  # back among the suggestions
            self.arrange(self.pages.removed, self.pages.kept - {extra.href}, message)
        else:
            self.arrange([*self.pages.removed, real], self.pages.kept, message)

    def put_back(self, real):
        if self.pages is not None:
            self.arrange([i for i in self.pages.removed if i != real], self.pages.kept, None)
            self.refresh(f"Put back as page {self.pages.order.index(real) + 1}." if real in self.pages.order else None)

    def put_last_back(self):
        if self.pages is not None and self.pages.removed:
            self.put_back(self.pages.removed[-1])

    def put_all_back(self):
        self.pages is not None and self.arrange([], self.pages.kept, "All your removed pages are back.")

    # ---- saving ----------------------------------------------------------------------

    def save(self):
        if not self.book or self.exporting or self.pending_save:
            return
        folder = self.prefs["save_folder"]
        if not os.path.isdir(folder):
            folder = str(self.book.parent)
        name = filedialog.asksaveasfilename(
            parent=self.root, title="Save the fronts and backs" if self.by_hand() else "Save PDF", initialdir=folder, defaultextension=".pdf",
            initialfile=output_name(self.book, self.settings["layout"]), filetypes=[("PDF", "*.pdf")])
        if not name:
            return
        files = names(name) if self.by_hand() else [Path(name)]
        if self.by_hand() and any(f.exists() for f in files) and not messagebox.askyesno(
                APP, f"Replace these files?\n\n{files[0].name}\n{files[1].name}", parent=self.root):
            return
        if self.book in [f.resolve() for f in files]:
            messagebox.showerror(APP, "That would replace the book itself. Choose another name.", parent=self.root)
            return
        if self.is_current():
            self.export(name)
        else:  # the preview is behind the settings: convert first, then save
            self.pending_save = name
            self.convert()
            self.refresh()

    def group(self):
        """Most sheets in a booklet."""
        return ONE_BOOKLET if self.settings["one_booklet"] else self.settings["group"]

    def booklet_size(self):
        """Sheets in the thickest booklet of the open book, or the setting while there is no preview."""
        if self.settings["one_booklet"]:
            return sheets_needed(len(self.pages), self.settings["layout"]) * pieces(self.settings["layout"]) if self.is_current() else 0
        return self.settings["group"]

    def by_hand(self):
        return self.prefs["two_sided"] == "hand"

    def files_changed(self):
        self.prefs["two_sided"], self.backs = self.files.get(), None
        self.save_config()
        self.refresh()

    def open_file(self, path):
        try:
            os.startfile(path)
        except OSError as error:
            messagebox.showwarning(APP, f"The PDF was saved, but could not be opened.\n\n{path}\n\n{error}", parent=self.root)

    def advice(self, layout):
        return ADVICE if self.by_hand() else flip_advice(layout)

    def export(self, name):
        self.exporting, group = self.pages, self.group()
        s, prefs, by_hand = dict(self.settings), self.prefs, self.by_hand()
        self.backs = None
        steps = save_steps(
            self.pages, name, s["layout"], group, s["gutter"], s["marks"],
            prefs["hand_reverse"], prefs["hand_upside_down"], s["lines"]) if by_hand else impose_steps(
            self.pages, name, s["layout"], group, s["gutter"], s["marks"], s["lines"])
        self.refresh()

        def step():
            try:
                for _ in range(8):
                    done, total = next(steps)
                self.progress.config(value=done / total * 100)
                self.root.after(1, step)
            except StopIteration:
                self.exporting = None
                files = names(name) if by_hand else (name, None)
                self.backs = files[1]
                self.refresh("Saved 2 PDFs. Print the fronts, put the stack back, then print the backs."
                             if by_hand else f"Saved. {self.advice(s['layout'])}")
                if prefs["open_after"]:
                    self.open_file(files[0])
            except (ConvertError, OSError, RuntimeError) as error:
                self.exporting = None
                self.refresh("The PDF was not saved.")
                messagebox.showerror(APP, str(error), parent=self.root)
        step()

    # ---- shared ------------------------------------------------------------------------

    def refresh(self, message=None):
        """Make labels, buttons and the status line match the current state."""
        s, busy = self.settings, bool(self.job or self.exporting)
        for widget in self.for_books:
            widget.grid_remove() if self.is_notebook() else widget.grid()
        self.notebook_panel.grid() if self.is_notebook() else self.notebook_panel.grid_remove()
        self.book_label.config(text=self.short(self.book.stem, 64) if self.book else "No book open yet")
        self.show_cover()
        self.root.title(f"{self.book.stem} - {APP}" if self.book else APP)
        folds = s["layout"] in ("booklet", POCKET, TINY)
        self.tiles[TINY].grid() if self.is_notebook() else self.tiles[TINY].grid_remove()
        self.tile_row.columnconfigure(3, weight=int(self.is_notebook()), uniform="tile" if self.is_notebook() else "")
        tiles, gap = [t for key, t in self.tiles.items() if key != TINY or self.is_notebook()], self.px(6)
        for i, tile in enumerate(tiles):  # shared out so that all get the same width
            tile.grid(padx=(gap * i // len(tiles), gap - gap * (i + 1) // len(tiles)))
        if s["layout"] in A5_LAYOUTS:
            self.a5_layout = s["layout"]
            self.tiles["booklet"].config(value=self.a5_layout, image=self.a5_pictures[self.a5_layout])
        self.fold.set(folds)
        self.fold_box.state(["!disabled" if s["layout"] in A5_LAYOUTS else "disabled"])
        part_of = {POCKET: "half-sheet", TINY: "quarter-sheet"}.get(s["layout"], "sheet")
        thick = folds and self.booklet_size() > 15  # a warning, so not hidden in a hint
        self.layout_note.config(text="Thick booklets are hard to staple and fold. 5 to 10 sheets works best." if thick else "")
        self.layout_note.grid() if thick else self.layout_note.grid_remove()
        self.marks_box.state(["!disabled" if folds else "disabled"])
        self.lines_box.state(["disabled" if s["layout"] == "spread" else "!disabled"])
        self.group_row[0].config(text=f"{part_of.capitalize()}s per booklet")
        for widget in self.group_row:
            widget.state(["!disabled" if folds else "disabled"])
        if s["one_booklet"]:
            self.group_row[1].state(["disabled"])
            self.marks_box.state(["disabled"])
        for widget in self.gutter_row:
            widget.state(["disabled" if s["layout"] == "spread" else "!disabled"])
        for widget in self.text_widgets:
            widget.state(["disabled" if self.is_pdf() else "!disabled"])
        if not self.sections:
            self.run_on_box.state(["disabled"])
        self.trim_box.grid() if self.is_pdf() else self.trim_box.grid_remove()
        if self.is_pdf() and s["trim_pdf"]:
            self.margin_box.state(["!disabled"])

        if self.is_current():
            count = len(self.pages)
            sheets = sheets_needed(count, s["layout"])
            self.count_label.config(text=f"{sheets} sheet{'s' * (sheets != 1)} of A4")
            note = f"{count} {paper(s['layout']).upper()} page{'s' * (count != 1)}"
            if folds:
                sizes = booklet_sizes(sheets * pieces(s["layout"]), self.group())
                each = f"{sizes[-1]} or {sizes[0]}" if sizes[0] != sizes[-1] else f"{sizes[0]}"
                note += f", {len(sizes)} booklet{'s' * (len(sizes) != 1)} of {each} {part_of}{'s' * (sizes[0] != 1)}"
            out = 0 if self.is_notebook() else len(self.pages.doc) - count
            if out:
                note += f". {out} left out"
            self.count_note.config(text=note)
        else:
            self.count_label.config(text="")
            self.count_note.config(text="")
        if self.is_current() and (self.pages.removed or self.pages.extras):
            self.strip.show(self.pages)
            self.strip.pack(side="left", fill="y", before=self.holder)
        else:
            self.strip.pack_forget()
        self.fit_button.state(["!disabled" if self.book and not self.is_pdf() else "disabled"])
        self.fit_button.pack_forget() if self.is_notebook() else self.fit_button.pack(side="right")
        self.save_button.state(["!disabled" if self.book and not self.exporting and not self.pending_save else "disabled"])

        for widget in (self.cancel_button, self.progress, self.update_button, self.backs_button):
            widget.pack_forget()
        if self.job:
            self.cancel_button.pack(side="right")
        if busy:
            self.progress.pack(side="right", padx=self.px(8))
            message = ("Saving…" if self.exporting else "Converting, then saving…" if self.pending_save
                       else "Trimming the margins…" if self.is_pdf() else "Converting the book…")
        elif self.book and not self.is_current():
            self.update_button.pack(side="right")
            message = message or "The preview does not match the settings yet."
        if self.backs and not busy:
            self.backs_button.pack(side="right")
        self.save_button.config(text="Save 2 PDFs" if self.by_hand() else "Save PDF")
        shown = self.is_current() and s["layout"] != "spread" and self.view.get() == "sheets" and not busy and self.peek is None
        for part, wanted in zip(self.legend_parts, (s["layout"] in ("cut", POCKET, TINY), folds)):
            part.pack_forget()
            if wanted:
                part.pack(side="left")
        self.legend.pack_forget()
        if shown and not self.backs:
            self.legend.pack(side="right")
        advice = self.advice(s["layout"])
        self.status.config(text=message or (advice if self.book else ""))

    def show_cover(self):
        """The first page beside the title."""
        state = (id(self.pages), self.pages.order[0]) if self.pages is not None else self.book
        if state == self.cover_of and self.cover_of is not None:
            return
        self.cover_of, p = state, self.px
        if self.pages is not None:
            page = self.pages[0]
            scale = p(58) / page.rect.width
            pixels = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale))
            self.cover_image = tk.PhotoImage(data=pixels.tobytes("ppm"))
        else:
            self.cover_image = self.theme.box("#eceff0", LINE, radius=3, width=p(58), height=p(82))
        self.cover.config(image=self.cover_image)

    def later(self, name, delay, action):
        self.forget(name)
        self.timers[name] = self.root.after(delay, action)

    def forget(self, name):
        if name in self.timers:
            self.root.after_cancel(self.timers.pop(name))

    def quit(self):
        if self.exporting:
            messagebox.showinfo(APP, "The PDF is still being saved. Try again in a moment.", parent=self.root)
            return
        if self.fit and self.fit.winfo_exists():
            self.fit.destroy()
        if self.job:
            self.job.cancel()
        self.save_config()
        for doc in self.cache.values():
            doc.close()
        shutil.rmtree(self.tmp, ignore_errors=True)
        self.root.destroy()


def main():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("A5BookPrinter")
    except (AttributeError, OSError):
        pass
    root = tk.Tk()

    def crash(kind, error, trace):  # without a console, errors would vanish
        messagebox.showerror(APP, f"Something went wrong: {kind.__name__}: {error}")
    root.report_callback_exception = crash
    App(root, sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] else None)
    root.mainloop()


if __name__ == "__main__":
    main()
