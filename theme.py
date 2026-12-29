"""The look of the app: colours, type, and controls drawn with smooth edges.

A light panel with the choices, beside a dark desk where the white sheets stand out.
"""
import ctypes
import tkinter as tk
from ctypes import wintypes
from tkinter import font as tkfont, ttk

import pymupdf

# Panel and windows
SURFACE, FIELD, LINE, LINE_DARK = "#fafaf9", "#ffffff", "#dcdfe0", "#b9c0c3"
INK, MUTED, FAINT = "#18242a", "#5f6d74", "#a3adb1"
ACCENT, ACCENT_HOVER, ACCENT_DOWN, ACCENT_SOFT = "#17697a", "#125867", "#0d4754", "#e2eff1"
# Desk
DESK, DESK_RAISED, DESK_HOVER, DESK_LINE = "#1e2a31", "#2b3a42", "#374952", "#33434b"
ON_DESK, ON_DESK_MUTED = "#e9eef0", "#95a5ad"
FOLD, CUT = "#2f86c1", "#d1503f"

ICONS = {"open": "\ue8e5", "more": "\ue712", "settings": "\ue713", "help": "\ue897", "minus": "\ue738", "plus": "\ue710",
         "left": "\ue76b", "right": "\ue76c", "check": "\ue73e", "close": "\ue711", "print": "\ue749", "back": "\ue7a7", "info": "\ue946"}
PLAIN = {"open": "", "more": "…", "settings": "≡", "help": "?", "minus": "−", "plus": "+", "left": "‹", "right": "›", "check": "✓",
         "close": "✕", "print": "", "back": "↶", "info": "ⓘ"}


def rgb(colour):
    return tuple(int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5))


def blend(a, b, share):
    return "#" + "".join(f"{round((x * (1 - share) + y * share) * 255):02x}" for x, y in zip(rgb(a), rgb(b)))


class Theme:
    """Sets up ttk for one window tree. Everything that needs sizes goes through px()."""

    def __init__(self, root, px):
        self.root, self.px, self.images = root, px, []
        families = set(tkfont.families(root))
        self.icon_font = next((f for f in ("Segoe Fluent Icons", "Segoe MDL2 Assets") if f in families), None)
        self.text_font = "Segoe UI Variable Text" if "Segoe UI Variable Text" in families else "Segoe UI"
        self.strong_font = "Segoe UI Variable Text Semibold" if "Segoe UI Variable Text Semibold" in families else "Segoe UI Semibold"
        self.display_font = "Segoe UI Variable Display Semib" if "Segoe UI Variable Display Semib" in families else "Segoe UI Semibold"
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont"):
            tkfont.nametofont(name).configure(family=self.text_font, size=9)
        root.configure(bg=SURFACE)
        root.option_add("*Toplevel.background", SURFACE)
        root.option_add("*TCombobox*Listbox.background", FIELD)
        root.option_add("*TCombobox*Listbox.foreground", INK)
        root.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
        root.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")
        root.option_add("*TCombobox*Listbox.borderWidth", 0)
        root.option_add("*TCombobox*Listbox.font", (self.text_font, 9))
        root.bind_class("Toplevel", "<Map>", lambda e: dress(e.widget, SURFACE, INK), add="+")
        self.build()

    def icon(self, name):
        return ICONS[name] if self.icon_font else PLAIN[name]

    def icon_type(self, size=10):
        return (self.icon_font or self.text_font, size)

    # ---- drawing ------------------------------------------------------------------

    def picture(self, width, height, paint):
        with pymupdf.open() as doc:
            page = doc.new_page(width=width, height=height)
            paint(page)
            image = tk.PhotoImage(master=self.root, data=page.get_pixmap(alpha=True).tobytes("png"))
        self.images.append(image)  # Tk forgets pictures that nothing holds on to
        return image

    def box(self, fill, edge=None, radius=7, width=None, height=None, line=1):
        """A rounded box whose middle can be stretched."""
        px = self.px
        width, height = width or px(48), height or px(2 * radius + 8)

        def paint(page):
            inset = line * px(1) / 2 if edge else 0
            rect = pymupdf.Rect(inset, inset, width - inset, height - inset)
            page.draw_rect(rect, color=rgb(edge) if edge else None, fill=rgb(fill) if fill else None,
                           width=line * px(1) if edge else 0, radius=min(0.5, px(radius) / min(rect.width, rect.height)))
        return self.picture(width, height, paint)

    def build(self):
        style = ttk.Style(self.root)
        self.style = style
        style.theme_create("book", parent="clam")
        style.theme_use("book")
        style.configure(".", background=SURFACE, foreground=INK, font=(self.text_font, 9), borderwidth=0, focuscolor=SURFACE,
                        troughcolor=SURFACE, selectbackground=ACCENT, selectforeground="#ffffff", insertcolor=INK)
        style.map(".", foreground=[("disabled", FAINT)])
        for name, options in {
                "Head.TLabel": {"font": (self.strong_font, 10)}, "Big.TLabel": {"font": (self.display_font, 18)},
                "Title.TLabel": {"font": (self.display_font, 12)}, "Note.TLabel": {"foreground": MUTED},
                "Desk.TFrame": {"background": DESK}, "Desk.TLabel": {"background": DESK, "foreground": ON_DESK},
                "DeskNote.TLabel": {"background": DESK, "foreground": ON_DESK_MUTED},
                "DeskHead.TLabel": {"background": DESK, "foreground": ON_DESK, "font": (self.strong_font, 10)},
                "Raised.TFrame": {"background": DESK_RAISED}, "Raised.TLabel": {"background": DESK_RAISED, "foreground": ON_DESK},
                "Line.TFrame": {"background": LINE}, "DeskLine.TFrame": {"background": DESK_LINE}}.items():
            style.configure(name, **options)
        self.build_buttons()
        self.build_choices()
        self.build_fields()
        self.build_bars()

    def button_style(self, name, normal, hover, down, disabled, text, text_off, base, padding, focus=ACCENT, extra=(), font=None):
        """Each look is (fill, edge)."""
        style, element = self.style, f"{name}.box"
        states = [("disabled", self.box(*disabled)), *((state, self.box(*look)) for state, look in extra),
                  ("pressed", self.box(*down)), ("active", self.box(*hover)), ("focus", self.box(normal[0], focus, line=1.5))]
        style.element_create(element, "image", self.box(*normal), *states, border=self.px(9), padding=0, sticky="nsew")
        style.layout(name, [(element, {"sticky": "nsew", "children": [("Button.padding", {"sticky": "nsew", "children": [
            ("Button.label", {"sticky": "nsew"})]})]})])
        style.configure(name, background=base, foreground=text, padding=tuple(self.px(n) for n in padding), anchor="center",
                        font=font or (self.text_font, 9), shiftrelief=0)
        style.map(name, background=[], foreground=[("disabled", text_off)])

    def build_buttons(self):
        self.button_style("TButton", (FIELD, LINE_DARK), ("#f1f4f4", LINE_DARK), ("#e4e9ea", LINE_DARK), ("#f4f5f5", LINE), INK, FAINT,
                          SURFACE, (14, 7))
        self.button_style("DeskAccent.TButton", ("#2a8a9d", None), ("#3399ad", None), (ACCENT, None), ("#2a8a9d", None), "#ffffff", FAINT,
                          DESK, (18, 9), focus=ON_DESK, font=(self.strong_font, 10))
        self.button_style("DeskLarge.TButton", (DESK_RAISED, None), (DESK_HOVER, None), (DESK_LINE, None), (DESK_RAISED, None), ON_DESK, "#5d6e77",
                          DESK, (18, 9), focus=ON_DESK, font=(self.strong_font, 10))
        self.button_style("Accent.TButton", (ACCENT, None), (ACCENT_HOVER, None), (ACCENT_DOWN, None), ("#d5dadb", None), "#ffffff", "#8b979c",
                          SURFACE, (14, 7), focus=ACCENT_DOWN, font=(self.strong_font, 9))
        self.button_style("Save.TButton", (ACCENT, None), (ACCENT_HOVER, None), (ACCENT_DOWN, None), ("#d5dadb", None), "#ffffff", "#8b979c",
                          SURFACE, (14, 11), focus=ACCENT_DOWN, font=(self.strong_font, 10))
        self.button_style("Link.TButton", (SURFACE, None), (ACCENT_SOFT, None), (ACCENT_SOFT, None), (SURFACE, None), ACCENT, FAINT,
                          SURFACE, (4, 3), font=(self.strong_font, 9))
        self.button_style("Desk.TButton", (DESK_RAISED, None), (DESK_HOVER, None), (DESK_LINE, None), (DESK_RAISED, None), ON_DESK, "#5d6e77",
                          DESK, (12, 5), focus=ON_DESK_MUTED)
        self.button_style("DeskLink.TButton", (DESK, None), (DESK_RAISED, None), (DESK_LINE, None), (DESK, None), "#8fd0dd", "#5d6e77",
                          DESK, (6, 2), focus=ON_DESK_MUTED)
        self.button_style("RaisedText.TButton", (DESK_RAISED, None), (DESK_HOVER, None), (DESK_LINE, None), (DESK_RAISED, None), ON_DESK, "#5d6e77",
                          DESK_RAISED, (6, 5), focus=ON_DESK_MUTED)
        for name, base in (("DeskIcon.TButton", DESK), ("Raised.TButton", DESK_RAISED)):
            self.button_style(name, (base, None), (DESK_HOVER, None), (DESK_LINE, None), (base, None), ON_DESK, "#5d6e77", base, (7, 7),
                              focus=ON_DESK_MUTED, font=self.icon_type(9))
        # One of several, side by side
        self.button_style("Toolbutton", (SURFACE, None), ("#eceff0", None), ("#e4e9ea", None), (SURFACE, None), MUTED, FAINT, SURFACE, (12, 6),
                          extra=[("selected", (ACCENT_SOFT, None))])
        self.style.map("Toolbutton", foreground=[("disabled", FAINT), ("selected", ACCENT)])
        self.button_style("Choice.Toolbutton", (FIELD, LINE), ("#f4f7f7", LINE_DARK), (ACCENT_SOFT, ACCENT), (FIELD, LINE), INK, FAINT, SURFACE, (6, 7),
                          extra=[("selected", (ACCENT_SOFT, ACCENT, 7, None, None, 1.5))])
        self.style.configure("Choice.Toolbutton", anchor="center")
        self.button_style("Desk.Toolbutton", (DESK_RAISED, None), (DESK_HOVER, None), (DESK_HOVER, None), (DESK_RAISED, None), ON_DESK_MUTED, "#5d6e77",
                          DESK_RAISED, (14, 5), focus=ON_DESK_MUTED, extra=[("selected", ("#4a5f69", None))])
        self.style.map("Desk.Toolbutton", foreground=[("selected", "#ffffff"), ("active", ON_DESK)])
        # A picture with its name below
        self.button_style("Tile.TRadiobutton", (FIELD, LINE), ("#f4f7f7", LINE_DARK), (ACCENT_SOFT, ACCENT), (FIELD, LINE), INK, FAINT, SURFACE, (2, 10, 2, 8),
                          extra=[("selected", (ACCENT_SOFT, ACCENT, 7, None, None, 1.5))])
        self.style.layout("Tile.TRadiobutton", [("Tile.TRadiobutton.box", {"sticky": "nsew", "children": [("Radiobutton.padding", {
            "sticky": "nsew", "children": [("Radiobutton.label", {"sticky": ""})]})]})])
        self.style.map("Tile.TRadiobutton", foreground=[("selected", ACCENT_DOWN)])
        self.style.configure("Tile.TRadiobutton", font=(self.text_font, 8))

    def build_choices(self):
        px, style = self.px, self.style

        def switch(on, track):
            def paint(page):
                w, h = px(28), px(16)
                page.draw_rect((0, 0, w, h), color=None, fill=rgb(track), radius=0.5)
                x = w - h / 2 if on else h / 2
                page.draw_circle((x, h / 2), h / 2 - px(2.5), color=None, fill=(1, 1, 1))
            return self.picture(px(36), px(16), paint)
        style.element_create("Switch.indicator", "image", switch(False, "#b4bdc1"), ("disabled", "selected", switch(True, "#b5d0d5")),
                             ("disabled", switch(False, "#dfe3e4")), ("selected", "active", switch(True, ACCENT_HOVER)), ("selected", switch(True, ACCENT)),
                             ("active", switch(False, "#98a4a9")), sticky="w")

        def dot(on, edge, fill):
            def paint(page):
                r = px(16) / 2
                page.draw_circle((r, r), r - px(1), color=rgb(edge), fill=rgb(fill), width=px(1.3))
                if on:
                    page.draw_circle((r, r), px(3), color=None, fill=(1, 1, 1))
            return self.picture(px(24), px(16), paint)
        style.element_create("Dot.indicator", "image", dot(False, "#98a4a9", FIELD), ("disabled", dot(False, LINE, SURFACE)),
                             ("selected", dot(True, ACCENT, ACCENT)), ("active", dot(False, ACCENT, FIELD)), sticky="w")
        for kind, indicator in (("Checkbutton", "Switch.indicator"), ("Radiobutton", "Dot.indicator")):
            style.layout(f"T{kind}", [(f"{kind}.padding", {"sticky": "nsew", "children": [
                (indicator, {"side": "left", "sticky": ""}), (f"{kind}.label", {"side": "left", "sticky": "w"})]})])
            style.configure(f"T{kind}", padding=(0, px(3)), background=SURFACE)
            style.map(f"T{kind}", background=[], foreground=[("disabled", FAINT), ("focus", ACCENT)])

    def glyph(self, points, colour, size=12, room=24):
        """A small line drawing such as an arrow; points are in a 12 by 12 square."""
        px = self.px

        def paint(page):
            shift = (px(room) - px(size)) / 2
            for line in points:
                page.draw_polyline([(shift + x * px(size) / 12, y * px(size) / 12) for x, y in line], color=rgb(colour), width=px(1.4), lineCap=1, lineJoin=1)
        return self.picture(px(room), px(size), paint)

    def build_fields(self):
        px, style = self.px, self.style
        style.element_create("Field.box", "image", self.box(FIELD, LINE_DARK), ("disabled", self.box("#f4f5f5", LINE)),
                             ("focus", self.box(FIELD, ACCENT, line=1.5)), ("hover", self.box(FIELD, "#8c989d")), border=px(9), padding=0, sticky="nsew")
        down, minus, plus = [[(2.5, 4.5), (6, 8), (9.5, 4.5)]], [[(2, 6), (10, 6)]], [[(2, 6), (10, 6)], [(6, 2), (6, 10)]]
        for name, points in (("Combobox.downarrow", down), ("Spinbox.downarrow", minus), ("Spinbox.uparrow", plus)):
            style.element_create(name, "image", self.glyph(points, MUTED), ("disabled", self.glyph(points, "#cfd5d7")), ("active", self.glyph(points, ACCENT)),
                                 sticky="")
        text = {"sticky": "nsew"}
        style.layout("TEntry", [("Field.box", {"sticky": "nsew", "children": [("Entry.padding", {"sticky": "nsew", "children": [("Entry.textarea", text)]})]})])
        style.layout("TCombobox", [("Field.box", {"sticky": "nsew", "children": [
            ("Combobox.downarrow", {"side": "right", "sticky": "ns"}),
            ("Combobox.padding", {"expand": True, "sticky": "nsew", "children": [("Combobox.textarea", text)]})]})])
        style.layout("TSpinbox", [("Field.box", {"sticky": "nsew", "children": [
            ("Spinbox.downarrow", {"side": "left", "sticky": "ns"}), ("Spinbox.uparrow", {"side": "right", "sticky": "ns"}),
            ("Spinbox.padding", {"expand": True, "sticky": "nsew", "children": [("Spinbox.textarea", text)]})]})])
        for name, padding in (("TEntry", (10, 6)), ("TCombobox", (10, 6, 2, 6)), ("TSpinbox", (2, 6))):
            style.configure(name, padding=tuple(px(n) for n in padding), fieldbackground=FIELD, background=SURFACE, foreground=INK, arrowsize=px(12))
            style.map(name, fieldbackground=[("disabled", "#f4f5f5")], foreground=[("disabled", FAINT)],
                      selectbackground=[("readonly", FIELD), ("!focus", FIELD)], selectforeground=[("disabled", FAINT), ("readonly", INK), ("!focus", INK)])
        style.element_create("DeskField.box", "image", self.box(DESK, None), ("focus", self.box(DESK, "#5fb3c3")), border=px(9), padding=0, sticky="nsew")
        style.layout("Desk.TEntry", [("DeskField.box", {"sticky": "nsew", "children": [("Entry.padding", {"sticky": "nsew", "children": [("Entry.textarea", text)]})]})])
        style.configure("Desk.TEntry", padding=(px(6), px(3)), foreground=ON_DESK, fieldbackground=DESK, background=DESK_RAISED, insertcolor=ON_DESK)
        style.map("Desk.TEntry", fieldbackground=[], selectbackground=[("!focus", DESK), ("focus", "#3d7785")], selectforeground=[("", ON_DESK)])
        for kind in ("TCombobox", "TSpinbox"):  # the wheel scrolls; it must not change a setting by accident
            self.root.unbind_class(kind, "<MouseWheel>")

    def build_bars(self):
        px, style = self.px, self.style
        for name, base, colour, hover in (("TScrollbar", SURFACE, "#c6cdd0", "#98a4a9"), ("Desk.TScrollbar", DESK, "#45575f", "#647882")):
            for way, sticky in (("Vertical", "ns"), ("Horizontal", "ew")):
                def bar(fill):
                    w, h = (px(10), px(26)) if sticky == "ns" else (px(26), px(10))

                    def paint(page):
                        page.draw_rect((px(2), px(2), w - px(2), h - px(2)), color=None, fill=rgb(fill), radius=0.5)
                    return self.picture(w, h, paint)
                thumb = f"{way}.{name}.bar"
                style.element_create(thumb, "image", bar(colour), ("active", bar(hover)), border=px(5), padding=0, sticky=sticky)
                style.layout(f"{way}.{name}", [("Scrollbar.trough", {"sticky": sticky, "children": [(thumb, {"expand": True, "sticky": "nsew"})]})])
                style.configure(f"{way}.{name}", troughcolor=base, background=base, bordercolor=base, lightcolor=base, darkcolor=base, relief="flat")
        for name, trough in (("Horizontal.TProgressbar", "#e1e5e6"), ("Desk.Horizontal.TProgressbar", DESK_RAISED)):
            style.layout(name, [("Progressbar.trough", {"sticky": "ew", "children": [("Progressbar.pbar", {"side": "left", "sticky": "ns"})]})])
            style.configure(name, troughcolor=trough, background="#3aa0b3", bordercolor=trough, lightcolor="#3aa0b3", darkcolor="#3aa0b3", thickness=px(5))


def dress(window, colour, text):
    """Give the title bar the colour of the window (Windows 11; older versions ignore it)."""
    try:
        handle = ctypes.windll.user32.GetParent(window.winfo_id()) or window.winfo_id()
        for number, value in ((35, colour), (36, text)):
            bgr = ctypes.c_int(int(value[5:7] + value[3:5] + value[1:3], 16))
            ctypes.windll.dwmapi.DwmSetWindowAttribute(handle, number, ctypes.byref(bgr), 4)
    except (AttributeError, OSError, tk.TclError):
        pass


def screen_of(widget):
    """(left, top, right, bottom) of the screen a widget is on, without the taskbar.

    Tk only knows the main screen. Other screens can have places below 0 or beyond its width.
    """
    try:
        user = ctypes.WinDLL("user32")  # our own copy, so the types below affect nobody else
        user.MonitorFromPoint.argtypes, user.MonitorFromPoint.restype = [wintypes.POINT, wintypes.DWORD], ctypes.c_void_p
        user.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        middle = wintypes.POINT(widget.winfo_rootx() + widget.winfo_width() // 2, widget.winfo_rooty() + widget.winfo_height() // 2)
        info = (wintypes.DWORD * 10)(40)  # size, the whole screen, the part without the taskbar, flags
        if user.GetMonitorInfoW(user.MonitorFromPoint(middle, 2), info):
            return tuple(ctypes.c_long(value).value for value in info[5:9])
    except (AttributeError, OSError):
        pass
    return 0, 0, widget.winfo_screenwidth(), widget.winfo_screenheight()


def place(box, beside, width, height, gap, align="left"):
    """Where a small window goes: below a widget, or above it when there is no room, and always on the same screen."""
    left, top, right, bottom = screen_of(beside)
    x = beside.winfo_rootx() + (beside.winfo_width() - width if align == "right" else 0)
    y = beside.winfo_rooty() + beside.winfo_height() + gap
    if y + height > bottom:
        above = beside.winfo_rooty() - height - gap
        y = above if above >= top else bottom - height
    box.geometry(f"{width}x{height}+{max(left, min(x, right - width))}+{max(top, y)}")


class Popup(tk.Toplevel):
    """A list under a button. Items are headings (text), or (label, note, action, state); state is "on", "off" or ""."""

    open_one = None

    def __init__(self, theme, below, items, width=None, align="left"):
        if Popup.open_one is not None and Popup.open_one.winfo_exists():
            Popup.open_one.destroy()
        super().__init__(below.winfo_toplevel(), bg=LINE)
        Popup.open_one = self
        self.withdraw()
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        px, self.rows, self.now = theme.px, [], None
        body = tk.Frame(self, bg=FIELD, padx=px(5), pady=px(5))
        body.pack(fill="both", expand=True, padx=1, pady=1)
        for number, item in enumerate(items):
            if isinstance(item, str):
                tk.Label(body, text=item, bg=FIELD, fg=MUTED, font=(theme.strong_font, 8), anchor="w").pack(
                    fill="x", padx=px(9), pady=(px(9 if number else 3), px(2)))
                continue
            label, note, action, state = item
            row = tk.Frame(body, bg=FIELD, cursor="" if state == "off" else "hand2")
            row.pack(fill="x")
            parts = [tk.Label(row, text=theme.icon("check") if state == "on" else "", bg=FIELD, fg=ACCENT, font=theme.icon_type(9), width=2),
                     tk.Label(row, text=label, bg=FIELD, fg=FAINT if state == "off" else INK, font=(theme.text_font, 9), anchor="w", pady=px(4)),
                     tk.Label(row, text=note, bg=FIELD, fg=FAINT if state == "off" else MUTED, font=(theme.text_font, 8), padx=px(9))]
            parts[0].pack(side="left")
            parts[2].pack(side="right")
            parts[1].pack(side="left", fill="x", expand=True, padx=(0, px(16)))
            if state != "off":
                self.rows.append((row, parts, action))
                for part in (row, *parts):
                    part.bind("<Enter>", lambda _, i=len(self.rows) - 1: self.light(i))
                    part.bind("<ButtonRelease-1>", lambda _, i=len(self.rows) - 1: self.pick(i))
        self.update_idletasks()
        w, h = max(self.winfo_reqwidth(), width or 0), self.winfo_reqheight()
        place(self, below, w, h, px(4), align)
        self.deiconify()
        self.lift()
        try:
            ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.windll.user32.GetParent(self.winfo_id()), 33, ctypes.byref(ctypes.c_int(3)), 4)
        except (AttributeError, OSError):
            pass
        self.focus_force()
        self.bind("<FocusOut>", lambda _: self.after(60, self.leave))
        self.master.bind("<Button-1>", lambda _: self.winfo_exists() and self.destroy(), add="+")
        self.bind("<Escape>", lambda _: self.destroy())
        self.bind("<Down>", lambda _: self.light(0 if self.now is None else (self.now + 1) % len(self.rows)))
        self.bind("<Up>", lambda _: self.light(-1 % len(self.rows) if self.now is None else (self.now - 1) % len(self.rows)))
        self.bind("<Return>", lambda _: self.now is not None and self.pick(self.now))

    def leave(self):
        """Close when the focus really went elsewhere, not only between parts of this list."""
        if self.winfo_exists():
            # Not focus_get(): that fails while the list of a drop-down is open.
            if not str(self.tk.call("focus")).startswith(str(self)):
                self.destroy()

    def light(self, number):
        for i in (self.now, number):
            if i is not None:
                row, parts, _ = self.rows[i]
                for part in (row, *parts):
                    part.config(bg=ACCENT_SOFT if i == number else FIELD)
        self.now = number

    def pick(self, number):
        action, owner = self.rows[number][2], self.master
        self.destroy()
        owner.after(1, action)  # after the list has gone


class Hint:
    """A short explanation that appears while the mouse rests on a widget. text can be a function, for texts that change."""

    shown = None

    def __init__(self, theme, widget, text, delay=450):
        self.theme, self.widget, self.text, self.delay, self.timer, self.box = theme, widget, text, delay, None, None
        info = isinstance(widget, InfoIcon)
        for event in ("<Enter>", "<Motion>"):  # Motion too: Windows sometimes skips or repeats the other two
            widget.bind(event, self.wait, add="+")
        widget.bind("<Leave>", self.left, add="+")
        widget.bind("<ButtonPress>", self.click if info else self.dismiss, add="+")
        for event in ("<FocusOut>", "<KeyPress>", "<MouseWheel>", "<Destroy>"):
            widget.bind(event, self.hide, add="+")
        if info:
            for event in ("<Return>", "<space>"):
                widget.bind(event, lambda _: self.show())
        self.dismissed = False

    def under_mouse(self):
        widget = self.widget
        x, y = widget.winfo_pointerx() - widget.winfo_rootx(), widget.winfo_pointery() - widget.winfo_rooty()
        return 0 <= x < widget.winfo_width() and 0 <= y < widget.winfo_height()

    def wait(self, _=None):
        if not self.timer and not self.box and not self.dismissed:
            self.timer = self.widget.after(self.delay, self.show)

    def left(self, _=None):
        if not self.under_mouse():
            self.dismissed = False
            self.hide()

    def dismiss(self, _=None):
        """After a click on a button or field its note is in the way, until the mouse comes back."""
        self.hide()
        self.dismissed = True

    def click(self, _=None):
        self.hide()
        self.show()

    def hide(self, _=None):
        if self.timer:
            self.widget.after_cancel(self.timer)
            self.timer = None
        if self.box:
            self.box.destroy()
            self.box = None

    def show(self):
        self.hide()
        text = self.text() if callable(self.text) else self.text
        if not text or not self.widget.winfo_ismapped():
            return
        if Hint.shown:
            Hint.shown.hide()
        Hint.shown, px, widget = self, self.theme.px, self.widget
        self.box = box = tk.Toplevel(widget.winfo_toplevel(), bg=DESK_LINE)
        box.withdraw()
        box.overrideredirect(True)
        box.attributes("-topmost", True)
        tk.Label(box, text=text, bg=DESK, fg=ON_DESK, font=(self.theme.text_font, 9), justify="left", wraplength=px(260),
                 padx=px(10), pady=px(7)).pack(padx=1, pady=1)
        box.update_idletasks()
        place(box, widget, box.winfo_reqwidth(), box.winfo_reqheight(), px(6))
        box.deiconify()


class InfoIcon(tk.Label):
    """A small i beside a heading, with a Hint."""

    def __init__(self, theme, parent, text):
        super().__init__(parent, text=theme.icon("info"), font=theme.icon_type(10), bg=SURFACE, fg=MUTED, takefocus=True, bd=0, padx=theme.px(5), cursor="hand2")
        for event, colour in (("<Enter>", ACCENT), ("<Leave>", MUTED), ("<FocusIn>", ACCENT), ("<FocusOut>", MUTED)):
            self.bind(event, lambda _, colour=colour: self.config(fg=colour))
        self.hint = Hint(theme, self, text, 120)
