"""The choices for a notebook, shown in the side panel in place of the text settings of a book."""
import tkinter as tk
from tkinter import ttk

from a5print import POCKET, TINY
from notebook import COLOURS, SHEET_LIMITS, SPACING_LIMITS, STYLES, WEIGHTS, WITH_MARGIN_LINE, Options, draw_paper, rgb
from theme import Hint, InfoIcon

SAME = "Same as right"
HINTS = {
    "sheets": "One sheet gives 4 A5, 8 A6 or 16 A7 pages.",
    "left": "Give the left-hand pages another paper, such as blank pages facing ruled ones.",
    "margin": "With 0 the lines run to the edge, but most printers leave about 4 mm empty.",
    "margin_line": "A red line down the page, for ruled papers.",
    "date": "Room for the date at the top of every page.",
    "title_page": "A first page with your title and room for your name.",
}
CHOICES = {"style": STYLES, "left": {"": SAME, **STYLES}, "colour": COLOURS, "weight": WEIGHTS, "layout": ("spread", "cut", "booklet", POCKET, TINY)}
NUMBERS = {"spacing": (*SPACING_LIMITS, float), "margin": (0, 25, int), "sheets": (*SHEET_LIMITS, int)}
DEFAULTS = dict(Options().__dict__)
TILE_SPACING = {"ruled": 6, "double": 9, "four": 3, "dots": 5, "boxed": 5, "graph": 2.4, "isometric": 7, "cornell": 5, "checklist": 7, "music": 2}


def clean_notebook(values):
    """Keep only usable choices, so a damaged settings file cannot break the app."""
    result = dict(DEFAULTS)
    for name, default in DEFAULTS.items():
        value = values.get(name) if isinstance(values, dict) else None
        if name in NUMBERS:
            low, high, kind = NUMBERS[name]
            if isinstance(value, (int, float)) and not isinstance(value, bool) and low <= value <= high:
                result[name] = kind(value)
        elif type(value) is type(default) and (name not in CHOICES or value in CHOICES[name]):
            result[name] = value
    return result


class NotebookPanel(ttk.Frame):
    def __init__(self, parent, theme, values, changed):
        super().__init__(parent)
        self.values, self.changed, self.loading = values, changed, False
        px = self.px = theme.px
        self.columnconfigure((0, 1), weight=1, uniform="half")
        self.vars = {name: tk.BooleanVar() if isinstance(value, bool) else tk.StringVar() for name, value in DEFAULTS.items() if name != "layout"}  # it has its own place in the window

        line = ttk.Frame(self)
        line.grid(row=0, column=0, sticky="w")
        ttk.Label(line, text="Paper", style="Head.TLabel").pack(side="left")
        InfoIcon(theme, line, lambda: STYLES[self.values["style"]][3]).pack(side="left")
        tiles = ttk.Frame(self)
        tiles.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(px(6), 0))
        tiles.columnconfigure((0, 1, 2, 3), weight=1, uniform="tile")
        for i, (key, (name, *_, note)) in enumerate(STYLES.items()):
            button = ttk.Radiobutton(tiles, text=name, image=self.tile(theme, key), compound="top", value=key, variable=self.vars["style"],
                            style="Tile.TRadiobutton")
            button.grid(row=i // 4, column=i % 4, sticky="nsew", pady=(0, px(6)), padx=(0 if not i % 4 else px(3), 0 if i % 4 == 3 else px(3)))
            Hint(theme, button, note)

        def spin(name, step):
            low, high, _ = NUMBERS[name]
            return lambda box: ttk.Spinbox(box, from_=low, to=high, increment=step, format="%g", width=4, justify="center", textvariable=self.vars[name])

        def pick(name, values):
            return lambda box: ttk.Combobox(box, width=8, values=values, state="readonly", textvariable=self.vars[name], height=14)
        self.labels, self.fields = {}, {}
        for i, (name, text, make) in enumerate((
                ("sheets", "Sheets of A4", spin("sheets", 1)), ("spacing", "", spin("spacing", .5)),
                ("colour", "Colour", pick("colour", list(COLOURS))), ("weight", "Lines", pick("weight", list(WEIGHTS))),
                ("left", "Left-hand pages", pick("left", [SAME, *(v[0] for v in STYLES.values())])), ("margin", "Margins (mm)", spin("margin", 1)))):
            box = ttk.Frame(self)
            box.grid(row=3 + i // 2, column=i % 2, sticky="ew", pady=(px(8 if i > 1 else 3), 0), padx=(px(6), 0) if i % 2 else (0, px(6)))
            self.labels[name] = ttk.Label(box, text=text, style="Note.TLabel")
            self.labels[name].pack(anchor="w", pady=(0, px(3)))
            self.fields[name] = make(box)
            self.fields[name].pack(fill="x")
            if name in HINTS:
                Hint(theme, self.labels[name], HINTS[name])
                Hint(theme, self.fields[name], HINTS[name])
        for i, (name, text) in enumerate((("margin_line", "Red margin line"), ("date", "Date line"), ("page_numbers", "Page numbers"), ("title_page", "Title page"))):
            self.fields[name] = ttk.Checkbutton(self, text=text, variable=self.vars[name])
            if name in HINTS:
                Hint(theme, self.fields[name], HINTS[name])
            self.fields[name].grid(row=6 + i // 2, column=i % 2, sticky="w", pady=(px(9 if i < 2 else 6), 0), padx=(px(6) if i % 2 else 0, 0))
        self.title_box = ttk.Frame(self)
        self.title_box.grid(row=8, column=0, columnspan=2, sticky="ew", pady=(px(8), 0))
        ttk.Label(self.title_box, text="Title on the first page", style="Note.TLabel").pack(anchor="w", pady=(0, px(3)))
        ttk.Entry(self.title_box, textvariable=self.vars["title"]).pack(fill="x")
        for name, var in self.vars.items():
            var.trace_add("write", lambda *_, name=name: self.edited(name))
        self.show()

    def tile(self, theme, style):
        px = self.px

        def paint(page):
            sheet = px(5), px(2), px(53), px(36)
            page.draw_rect(sheet, color=rgb("#c3cbce"), fill=(1, 1, 1), width=px(1), radius=.05)
            draw_paper(page, style, (sheet[0] + px(4), sheet[1] + px(4), sheet[2] - px(4), sheet[3] - px(4)),
                       TILE_SPACING.get(style, 5) * px(10) / 10, "#7f9aa8", px(1) * (.8 if style != "dots" else .7), labels=False)
        return theme.picture(px(58), px(38), paint)

    def show(self):
        """Copy the values into the controls."""
        self.loading = True
        for name in self.vars:
            value = self.values[name]
            if name == "left":
                value = STYLES[value][0] if value else SAME
            elif name in NUMBERS:
                value = f"{value:g}"
            self.vars[name].set(value)
        self.loading = False
        self.match()

    def match(self):
        """Show only what the chosen paper uses."""
        style = self.values["style"]
        _, spacing, measure, _ = STYLES[style]
        self.labels["spacing"].config(text=f"{measure or 'Spacing'} (mm)")
        self.fields["spacing"].state(["!disabled" if spacing else "disabled"])
        self.fields["margin_line"].state(["!disabled" if {style, self.values["left"]} & set(WITH_MARGIN_LINE) else "disabled"])
        if self.values["title_page"]:
            self.title_box.grid()
        else:
            self.title_box.grid_remove()

    def edited(self, name):
        if self.loading:
            return
        value = self.vars[name].get()
        if name in NUMBERS:
            low, high, kind = NUMBERS[name]
            try:
                value = kind(value.replace(",", "."))
            except ValueError:
                return  # still typing
            if not low <= value <= high:
                return
        elif name == "left":
            value = next((key for key, style in STYLES.items() if style[0] == value), "")
        if self.values[name] == value:
            return
        self.values[name] = value
        if name == "style" and STYLES[value][1]:
            self.values["spacing"] = STYLES[value][1]
            self.show()
        self.match()
        self.changed()
