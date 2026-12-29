"""The strip left of the preview with every page that is not printed. Point at one to preview it or put it back."""
import tkinter as tk
from tkinter import ttk

import pymupdf

from theme import ACCENT, DESK, DESK_LINE, ON_DESK, ON_DESK_MUTED
from trim import EXTRA

THUMB = 92  # width of a small page, before screen scaling


class RemovedStrip(ttk.Frame):
    def __init__(self, parent, theme, app):
        super().__init__(parent, style="Desk.TFrame")
        self.theme, self.px, self.app = theme, theme.px, app
        self.pages, self.images, self.shown, self.places, self.lit = None, {}, None, [], None
        self.pills = {}
        px = self.px
        ttk.Frame(self, style="DeskLine.TFrame", width=1).pack(side="right", fill="y")
        self.bar = ttk.Scrollbar(self, command=lambda *a: self.canvas.yview(*a), style="Desk.TScrollbar")
        self.bar.pack(side="right", fill="y")
        self.canvas = tk.Canvas(self, width=px(THUMB + 32), highlightthickness=0, bg=DESK, yscrollcommand=self.scrolled)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.canvas.bind("<Button-1>", self.clicked)
        self.canvas.bind("<Motion>", lambda e: self.light(self.place_at(e)))
        self.canvas.bind("<Leave>", lambda _: self.light(None))
        self.canvas.bind("<MouseWheel>", lambda e: self.canvas.yview() != (0, 1) and self.canvas.yview_scroll(-2 if e.delta > 0 else 2, "units"))

    def scrolled(self, first, last):
        self.bar.set(first, last)
        if float(first) <= 0 and float(last) >= 1:
            self.bar.pack_forget()
        elif not self.bar.winfo_ismapped():
            self.bar.pack(side="right", fill="y", before=self.canvas)

    def picture(self, real):
        if real not in self.images:
            page = self.pages.doc[real]
            scale = self.px(THUMB) / page.rect.width
            self.images[real] = tk.PhotoImage(data=page.get_pixmap(matrix=pymupdf.Matrix(scale, scale)).tobytes("ppm"))
        return self.images[real]

    def show(self, pages):
        """Draw what is left out: your own removed pages first (the latest on top), then the suggestions."""
        if pages is not self.pages:
            self.pages, self.images = pages, {}
        state = id(pages), tuple(pages.removed), pages.kept
        if self.shown == state:
            return
        self.shown, self.places, self.lit = state, [], None
        self.canvas.delete("all")
        y = self.px(14)
        if pages.removed:
            y = self.heading(y, "Removed", str(len(pages.removed)), "Put all back", self.app.put_all_back)
            for real in reversed(pages.removed):
                y = self.item(y, [real], None, lambda real=real: self.app.put_back(real))
            y += self.px(10)
        out = [extra for extra in pages.extras if extra.href not in pages.kept]
        if pages.extras:
            action = ("Print them all", lambda: self.app.keep_extras([e.href for e in pages.extras])) if out else (
                "Leave out again", lambda: self.app.keep_extras([]))
            y = self.heading(y, "Suggested", str(len(out)) if out else "", *action)
            for extra in out:
                count = len(extra.pages)
                y = self.item(y, extra.pages, f"{EXTRA[extra.kind]}\n{count} page{'s' * (count != 1)}",
                              lambda extra=extra: self.app.keep_extras([*pages.kept, extra.href]))
        self.canvas.config(scrollregion=(0, 0, self.px(THUMB + 32), y))
        self.canvas.yview_moveto(0)

    def heading(self, y, title, note, action_text, action):
        px, canvas, theme = self.px, self.canvas, self.theme
        text = canvas.create_text(px(16), y, anchor="nw", text=title, fill=ON_DESK, font=(theme.strong_font, 10))
        right = canvas.bbox(text)[2]
        canvas.create_text(right + px(5), y + px(2), anchor="nw", text=note, fill=ON_DESK_MUTED, font=(theme.text_font, 8))
        y = canvas.bbox(text)[3] + px(1)
        link = canvas.create_text(px(16), y, anchor="nw", text=action_text, fill="#8fd0dd", font=(theme.text_font, 9), activefill="#ffffff")
        bottom = canvas.bbox(link)[3]
        self.places.append((y, bottom, None, action))
        return bottom + px(10)

    def item(self, y, pages, caption, action):
        """One page, or a small pile for a section of several pages."""
        px, canvas = self.px, self.canvas
        left, image = px(16), self.picture(pages[0])
        w, h, pile = image.width(), image.height(), min(2, len(pages) - 1)
        for i in range(pile, 0, -1):
            canvas.create_rectangle(left + px(4) * i, y + px(4) * i, left + w + px(4) * i, y + h + px(4) * i, fill="#c5ced2", outline=DESK)
        canvas.create_image(left, y, image=image, anchor="nw")
        frame = canvas.create_rectangle(left, y, left + w - 1, y + h - 1, outline=DESK_LINE)
        top, y = y, y + h + px(4) * pile
        if caption:
            text = canvas.create_text(left, y + px(6), anchor="nw", text=caption, width=w + px(8), fill=ON_DESK_MUTED, font=(self.theme.text_font, 8))
            y = canvas.bbox(text)[3]
        self.places.append((top, y, (frame, left + w / 2, top + h / 2, pages[0]), action))
        return y + px(14)

    def place_at(self, event):
        y = self.canvas.canvasy(event.y)
        return next((place for place in self.places if place[0] <= y <= place[1]), None)

    def light(self, place):
        if place is self.lit:
            return
        canvas, px = self.canvas, self.px
        canvas.delete("light")
        for one, colour, width in ((self.lit, DESK_LINE, 1), (place, "#5fb3c3", px(2))):
            if one and one[2]:
                canvas.itemconfig(one[2][0], outline=colour, width=width)
        canvas.config(cursor="hand2" if place else "")
        self.lit = place
        if place and place[2]:
            _, x, y, _ = place[2]
            for label, colour, shift in (("Preview", "#22313a", -px(17)), ("Put back", ACCENT, px(17))):
                tags = "light", label
                canvas.create_image(x, y + shift, image=self.pill(colour), tags=tags)
                canvas.create_text(x, y + shift, text=label, fill="#ffffff", font=(self.theme.strong_font, 9), tags=tags)

    def pill(self, colour):
        if colour not in self.pills:
            self.pills[colour] = self.theme.box(colour, None, radius=99, width=self.px(76), height=self.px(27))
        return self.pills[colour]

    def clicked(self, event):
        place = self.place_at(event)
        if place and place[2] and "Put back" not in self.canvas.gettags("current"):
            self.app.look(place[2][3])
        elif place:
            place[3]()
