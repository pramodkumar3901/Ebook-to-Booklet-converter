"""Animated guide to the layouts, drawn with the same page order the app prints."""
import math
import tkinter as tk
from tkinter import ttk

from a5print import POCKET, TINY, sides

DESK, PAPER, EDGE, INK, LINES, CUT = "#e9eeef", "#ffffff", "#8f999f", "#264653", "#c9d0d4", "#c4574a"
WIDTH, HEIGHT = 640, 330  # drawing units; scaled to the real canvas
W, H = 98, 138            # one A5 page
MID, TOP = WIDTH / 2, (HEIGHT - H) / 2
LEFT, RIGHT = 175, 465    # centres of the two sheets while they lie side by side
FRAME = 25                # milliseconds
TITLES = {"spread": "Side by side", "booklet": "Fold into a book", "cut": "Cut in half",
          POCKET: "Pocket book (A6)", TINY: "Tiny (A7)", "bind": "Binding booklets"}


def ease(t):
    return t * t * (3 - 2 * t)


def mix(a, b, t):
    return a + (b - a) * ease(t)


class Stage:
    """Draws pages. Turning paper is squeezed sideways, with its moving edge raised."""

    def __init__(self, canvas):
        self.canvas = canvas

    def fit(self):
        width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
        self.scale = max(0.1, min(width / WIDTH, height / HEIGHT))
        self.dx, self.dy = (width - WIDTH * self.scale) / 2, (height - HEIGHT * self.scale) / 2
        self.canvas.delete("all")

    def at(self, *points):
        return [v for x, y in points for v in (self.dx + x * self.scale, self.dy + y * self.scale)]

    def page(self, x0, x1, y, number, lift0=0.0, lift1=0.0, edges=(1, 1)):
        """One book page between x0 and x1; number is a page index.

        edges says how much its top and bottom edge follow the lift.
        """
        up, low = edges
        if x1 < x0:
            x0, x1, lift0, lift1 = x1, x0, lift1, lift0
        self.canvas.create_polygon(self.at((x0, y - lift0 * up), (x1, y - lift1 * up),
                                            (x1, y + H + lift1 * low), (x0, y + H + lift0 * low)),
                                   fill=PAPER, outline=EDGE)
        squeeze = (x1 - x0) / W
        if squeeze < 0.25:
            return
        inset = 14 * squeeze
        for row in range(4):
            line = y + 82 + row * 11
            end = x1 - inset * (2.6 if row == 3 else 1)
            self.canvas.create_line(self.at((x0 + inset, line), (end, line)), fill=LINES, width=2)
        self.canvas.create_text(self.at(((x0 + x1) / 2, y + 45)), text=str(number + 1), fill=INK,
                                font=("Segoe UI Semibold", -max(1, round(44 * self.scale * min(1, squeeze + 0.15)))))

    def sheet(self, x, sides_, turn=0.0, y=TOP, edges=(1, 1)):
        """Two pages side by side, centred on x. turn 0 shows the front, 1 the back."""
        angle = turn * math.pi
        half, lift = W * abs(math.cos(angle)), 14 * math.sin(angle)
        pair = sides_[0] if turn < 0.5 else sides_[1]
        self.page(x - half, x, y, pair[0], lift, 0, edges)
        self.page(x, x + half, y, pair[1], 0, -lift, edges)

    def leaf(self, x, front, back, turn=0.0, y=TOP):
        """A page hinged at x. turn 0 lies on the right showing front, 1 on the left showing back."""
        angle = turn * math.pi
        self.page(x, x + W * math.cos(angle), y, front if turn < 0.5 else back, 0, 14 * math.sin(angle))

    def label(self, x, y, text):
        self.canvas.create_text(self.at((x, y)), text=text, fill=INK, font=("Segoe UI", -round(14 * self.scale)))

    def block(self, x0, y0, x1, y1, colour):
        self.canvas.create_rectangle(self.at((x0, y0), (x1, y1)), fill=colour, outline="")

    def strip(self, top, height, colour):
        """A sheet hanging down from the line top."""
        self.canvas.create_polygon(self.at(*top, *((x, y + height) for x, y in reversed(top))), fill=colour, outline=EDGE)

    def cut_line(self, x0, y0, x1, y1):
        self.canvas.create_line(self.at((x0, y0), (x1, y1)), fill=CUT, width=2, dash=(6, 4))


def book_scenes(stage, caption, leaves=4):
    """Turn the pages of the finished book, which starts closed on the right of MID."""
    def reading(done, t):
        for i in range(leaves - 1, done, -1):
            stage.leaf(MID, i * 2, i * 2 + 1)
        for i in range(done):
            stage.leaf(MID, i * 2, i * 2 + 1, 1)
        if done < leaves:
            stage.leaf(MID, done * 2, done * 2 + 1, ease(t))
    scenes = []
    pause = 2.8 / leaves
    for leaf in range(leaves):
        scenes += [(pause, caption, lambda t, leaf=leaf: reading(leaf, 0)),
                   (max(.5, pause), caption, lambda t, leaf=leaf: reading(leaf, t))]
    return scenes + [(1.6, caption, lambda t: reading(leaves, 0))]


def fold_half(stage, front, back, t):
    """Swing the left half of the opened stack over; the front's right page becomes the cover."""
    stage.page(MID, MID + W, TOP, back[1])
    stage.leaf(MID, front[1], back[0], 1 - ease(t))


def pocket_scenes(stage):
    """One portrait A4 sheet holds the whole 8-page book as two half-sheets."""
    front, back = sides(8, POCKET)
    upper, lower = (front[:2], back[:2]), (front[2:], back[2:])
    high = HEIGHT / 2 - H

    def whole(turn=0.0, drop=0.0, gap=0.0):
        stage.sheet(MID, upper, turn, high - drop - gap, (1, 0))
        stage.sheet(MID, lower, turn, HEIGHT / 2 - drop + gap, (0, 1))
        stage.label(MID + W + 60, HEIGHT / 2 - drop, "Front" if turn < 0.5 else "Back")

    def cutting(t):
        whole()
        stage.cut_line(MID - W - 16, HEIGHT / 2, MID - W - 16 + (2 * W + 32) * t, HEIGHT / 2)

    def halves(gap):
        stage.sheet(MID, upper, 0, high - gap)
        stage.sheet(MID, lower, 0, HEIGHT / 2 + gap)

    def piling(t):
        stage.sheet(MID, lower, 0, mix(HEIGHT / 2 + 12, TOP, t))
        stage.sheet(MID, upper, 0, mix(high - 12, TOP, t))

    print_front = "An 8-page pocket book needs 1 sheet. This is the front."
    print_back = "The printer turns the sheet over and prints the back."
    cut = "Cut across the middle. With more sheets, cut the whole stack."
    pile = "Put the top half on the bottom half."
    fold = "Turn the pile over and fold it in half."
    return [(0.7, print_front, lambda t: whole(0, (1 - ease(t)) * HEIGHT)), (1.8, print_front, lambda t: whole()),
            (1.0, print_back, lambda t: whole(ease(t))), (1.8, print_back, lambda t: whole(1)),
            (0.9, cut, lambda t: whole(1 - ease(t))), (1.2, cut, cutting),
            (0.5, cut, lambda t: halves(12 * ease(t))), (0.5, cut, lambda t: halves(12)),
            (1.1, pile, piling), (0.8, pile, lambda t: piling(1)),
            (0.9, fold, lambda t: stage.sheet(MID, (upper[0], lower[1]), ease(t))),
            (0.7, fold, lambda t: stage.sheet(MID, lower, 1)),
            (1.3, fold, lambda t: fold_half(stage, upper[0], lower[1], t)),
            (0.6, fold, lambda t: fold_half(stage, upper[0], lower[1], 1)),
            *book_scenes(stage, "A small book, with every page in order.")]


def tiny_scenes(stage):
    """One landscape A4 sheet holds a 16-page notebook as four pieces."""
    front, back = sides(16, TINY)
    high = HEIGHT / 2 - H
    spots = [(-1, high), (1, high), (-1, HEIGHT / 2), (1, HEIGHT / 2)]  # side and height of each piece
    fronts = [front[i:i + 2] for i in (0, 2, 4, 6)]
    backs = [back[i:i + 2] for i in (2, 0, 6, 4)]  # behind the piece at the same place

    def whole(turn=0.0, drop=0.0):
        angle = turn * math.pi
        wide, lift, side = W * abs(math.cos(angle)), 7 * math.sin(angle), front if turn < 0.5 else back
        for i, number in enumerate(side):
            column, row = i % 4 - 2, i // 4
            stage.page(MID + column * wide, MID + (column + 1) * wide, (high, HEIGHT / 2)[row] - drop, number,
                       -column * lift, -(column + 1) * lift, ((1, 0), (0, 1))[row])

    def piece(i, x, y):
        stage.sheet(x, (fronts[i], backs[i]), 0, y)

    def cut_down(t):
        whole()
        stage.cut_line(MID, 12, MID, 12 + (HEIGHT - 24) * t)

    def first_pile(gap, t=0.0):
        """The left half moves over and ends on top of the right half."""
        for i in (1, 3, 0, 2):
            side, y = spots[i]
            piece(i, mix(MID + side * (W + gap), MID, t), y)

    def cut_across(t):
        first_pile(0, 1)
        stage.cut_line(MID - W - 16, HEIGHT / 2, MID - W - 16 + (2 * W + 32) * t, HEIGHT / 2)

    def second_pile(gap, t=0.0):
        piece(2, MID, mix(HEIGHT / 2 + gap, TOP, t))
        piece(0, MID, mix(high - gap, TOP, t))

    print_front = "One sheet makes a 16-page notebook. This is the front."
    print_back = "The printer turns the sheet over and prints the back."
    down = "Cut down the middle. With more sheets, cut the whole stack."
    left = "Put the left half on the right half."
    across = "Cut across the middle."
    top = "Put the top half on the bottom half."
    fold = "Turn the pile over and fold it in half."
    outer, inner = (fronts[0], backs[0]), (fronts[3], backs[3])
    return [(0.7, print_front, lambda t: whole(0, (1 - ease(t)) * HEIGHT)), (1.8, print_front, lambda t: whole()),
            (1.0, print_back, lambda t: whole(ease(t))), (1.8, print_back, lambda t: whole(1)),
            (0.9, down, lambda t: whole(1 - ease(t))), (1.2, down, cut_down), (0.5, down, lambda t: first_pile(12 * ease(t))),
            (1.1, left, lambda t: first_pile(12, t)), (0.6, left, lambda t: first_pile(0, 1)),
            (1.1, across, cut_across), (0.5, across, lambda t: second_pile(12 * ease(t))),
            (1.1, top, lambda t: second_pile(12, t)), (0.6, top, lambda t: second_pile(0, 1)),
            (0.9, fold, lambda t: stage.sheet(MID, (outer[0], inner[1]), ease(t))),
            (1.3, fold, lambda t: fold_half(stage, outer[0], inner[1], t)),
            (0.6, fold, lambda t: fold_half(stage, outer[0], inner[1], 1)),
            *book_scenes(stage, "A tiny notebook, with every page in order.", 8)]


def binding_scenes(stage):
    """Three booklets of 2 sheets: staple, fold, stack, glue."""
    order = sides(24, "booklet", 2)
    outside = order[::4]  # the outer side of each booklet
    places = (108, MID, WIDTH - 108)

    def mark(x, y, booklet, width=5):
        stage.block(x - width / 2, y + 12 + booklet * 24, x + width / 2, y + 30 + booklet * 24, INK)

    def staples(x, y, length):
        for row in (0.68, 0.9):
            stage.block(x - 1.5, y + H * row, x + 1.5, y + H * row + 11 * length, CUT)

    def row(staple=0.0, fold=0.0, drop=0.0):
        for booklet, x in enumerate(places):
            left, right = outside[booklet]
            if fold < 0.5:  # after that it is behind the right half
                stage.leaf(x, left, left, 1 - ease(fold), TOP - drop)
            stage.page(x, x + W, TOP - drop, right)
            mark(x, TOP - drop, booklet)
            if staple:
                staples(x, TOP - drop, staple)
            stage.label(x + (W / 2) * ease(fold), TOP + H + 26 - drop, f"Booklet {booklet + 1}")

    def stacked(t, glue=0.0, cover=0.0):
        for booklet in (2, 1, 0):
            x, y = mix(places[booklet], MID - W / 2 - booklet * 12, t), mix(TOP, TOP - booklet * 9, t)
            stage.page(x, x + W, y, outside[booklet][1])
            mark(x, y, booklet, 7)
        if glue:
            stage.strip(((MID - W / 2 - 28, TOP - 21), (MID - W / 2, TOP)), H * ease(glue), "#e9c46a")
        if cover:
            top, x = TOP - 4, MID - W / 2 - 6
            stage.strip(((x, top), (x + (W + 10) * ease(cover), top)), H + 8, "#7fa7a3")
            if cover > 0.6:
                stage.label(MID, TOP + H / 2, "Cover")

    split = "A long book prints as small booklets, because a thick stack cannot be folded."
    staple = "Staple each booklet on the middle line."
    fold = "Fold each one."
    stack = "Stack them in order. The marks on the spine form a staircase."
    glue = "Glue the spines together."
    cover = "Add a cover. Done."
    return [(0.7, split, lambda t: row(drop=(1 - ease(t)) * HEIGHT)), (2.4, split, lambda t: row()),
            (0.7, staple, lambda t: row(ease(t) or 0.01)), (1.2, staple, lambda t: row(1)),
            (1.2, fold, lambda t: row(1, t)), (0.8, fold, lambda t: row(1, 1)),
            (1.2, stack, stacked), (2.0, stack, lambda t: stacked(1)),
            (1.0, glue, lambda t: stacked(1, t or 0.01)), (1.0, glue, lambda t: stacked(1, 1)),
            (0.9, cover, lambda t: stacked(1, 1, t or 0.01)), (2.0, cover, lambda t: stacked(1, 1, 1))]


def build(stage, layout):
    """The animation as a list of (seconds, caption, draw(t from 0 to 1))."""
    if layout == POCKET:
        return pocket_scenes(stage)
    if layout == TINY:
        return tiny_scenes(stage)
    if layout == "bind":
        return binding_scenes(stage)
    order = sides(8, layout)
    one, two = order[:2], order[2:]

    def both(turn=0.0, drop=0.0):
        for x, sheet, name in ((LEFT, one, "Sheet 1"), (RIGHT, two, "Sheet 2")):
            stage.sheet(x, sheet, turn, TOP - drop)
            stage.label(x, TOP + H + 26 - drop, f"{name}, {'front' if turn < 0.5 else 'back'}")

    def gather(first, second, t, turn):
        """Move both sheets to the middle; the second one listed ends on top."""
        for sheet, x in (first, second):
            stage.sheet(mix(x, MID, t), sheet, turn)

    front = "An 8-page book needs 2 sheets. This is the front of each."
    back = "The printer turns each sheet over and prints the back."
    scenes = [(0.7, front, lambda t: both(0, (1 - ease(t)) * HEIGHT)), (1.8, front, lambda t: both()),
              (1.0, back, lambda t: both(ease(t))), (1.8, back, lambda t: both(1))]

    if layout == "booklet":
        nest = "Keep the sheets together, with sheet 2 inside sheet 1."
        fold = "Fold them in half down the middle."
        scenes += [(1.0, nest, lambda t: gather((one, LEFT), (two, RIGHT), t, 1)),
                   (1.0, nest, lambda t: gather((one, LEFT), (two, RIGHT), 1, 1)),
                   (1.3, fold, lambda t: fold_half(stage, one[0], two[1], t)),
                   (0.6, fold, lambda t: fold_half(stage, one[0], two[1], 1))]
        return scenes + book_scenes(stage, "Now it opens like a book, with every page in order.")

    if layout == "cut":
        stack = "Keep the sheets in a stack, sheet 1 on top."
        cut = "Cut the whole stack down the middle."
        pile = "Put the left pile on top of the right pile."
        gap = 26

        def cutting(t):
            gather((two, RIGHT), (one, LEFT), 1, 0)
            stage.cut_line(MID, TOP - 16, MID, TOP - 16 + (H + 32) * t)

        def apart(t):
            shift = gap * ease(t)
            stage.page(MID + shift, MID + W + shift, TOP, one[0][1])
            stage.page(MID - W - shift, MID - shift, TOP, one[0][0])

        def piling(t):
            right = mix(MID + gap, MID, t)
            left = mix(MID - W - gap, MID, t)
            stage.page(right, right + W, TOP, one[0][1])
            stage.page(left, left + W, TOP - 34 * math.sin(math.pi * ease(t)), one[0][0])
        scenes += [(0.9, stack, lambda t: both(1 - ease(t))),
                   (0.9, stack, lambda t: gather((two, RIGHT), (one, LEFT), t, 0)),
                   (0.9, stack, lambda t: gather((two, RIGHT), (one, LEFT), 1, 0)),
                   (1.2, cut, cutting), (0.6, cut, apart), (0.5, cut, lambda t: apart(1)),
                   (1.2, pile, piling), (0.6, pile, lambda t: piling(1))]
        return scenes + book_scenes(stage, "Staple or bind the left edge. Every page is in order.")

    stack = "Keep the sheets in a stack, sheet 1 on top. No folding or cutting."
    read = "Read both pages, turn the sheet over, then take the next sheet."

    def away(t):
        stage.sheet(MID, two, 0)
        stage.sheet(MID - ease(t) * WIDTH, one, 1)
    return scenes + [
        (0.9, stack, lambda t: both(1 - ease(t))),
        (0.9, stack, lambda t: gather((two, RIGHT), (one, LEFT), t, 0)),
        (1.4, stack, lambda t: gather((two, RIGHT), (one, LEFT), 1, 0)),
        (0.8, read, lambda t: (stage.sheet(MID, two), stage.sheet(MID, one, ease(t)))),
        (1.0, read, lambda t: stage.sheet(MID, one, 1)),
        (0.8, read, away), (1.0, read, lambda t: stage.sheet(MID, two)),
        (0.8, read, lambda t: stage.sheet(MID, two, ease(t))), (1.8, read, lambda t: stage.sheet(MID, two, 1))]


class LayoutGuide(tk.Toplevel):
    def __init__(self, parent, layout, choose, px, advice, tiny=False):
        """tiny: also show the layout that is only for notebooks."""
        super().__init__(parent)
        self.tiny = tiny
        self.withdraw()
        self.title("How the layouts work")
        self.transient(parent)
        self.choose, self.advice = choose, advice
        self.layout = tk.StringVar(value=layout)
        self.playing, self.timer = True, None

        top = ttk.Frame(self, padding=(px(14), px(12), px(14), px(8)))
        top.pack(fill="x")
        for key, title in TITLES.items():
            if key == TINY and not tiny:
                continue
            ttk.Radiobutton(top, text=title, value=key, variable=self.layout, style="Toolbutton",
                            command=self.restart).pack(side="left", padx=(0, px(4)), ipadx=px(6), ipady=px(3))
        foot = ttk.Frame(self, padding=(px(14), px(10), px(14), px(12)))
        foot.pack(side="bottom", fill="x")
        self.play_button = ttk.Button(foot, text="Pause", command=self.toggle)
        self.play_button.pack(side="left")
        ttk.Button(foot, text="Start again", command=self.restart).pack(side="left", padx=px(6))
        ttk.Button(foot, text="Close", command=self.destroy).pack(side="right")
        ttk.Button(foot, text="Use this layout", command=self.use, style="Accent.TButton").pack(side="right", padx=px(6))
        self.setup = ttk.Label(self, padding=(px(14), px(3), px(14), 0), style="Note.TLabel")
        self.setup.pack(side="bottom", fill="x")
        self.caption = ttk.Label(self, padding=(px(14), px(10), px(14), 0), font=("Segoe UI Variable Display Semib", 12))
        self.caption.pack(side="bottom", fill="x")
        self.canvas = tk.Canvas(self, bg=DESK, highlightthickness=0, width=px(WIDTH), height=px(HEIGHT))
        self.canvas.pack(fill="both", expand=True)
        self.stage = Stage(self.canvas)
        self.canvas.bind("<Configure>", lambda _: self.draw())
        self.bind("<Escape>", lambda _: self.destroy())
        self.bind("<space>", self.space)
        self.minsize(px(520), px(400))
        self.geometry(f"+{parent.winfo_rootx() + px(90)}+{parent.winfo_rooty() + px(50)}")
        self.restart()
        self.deiconify()
        self.focus_set()

    def restart(self):
        self.scenes = build(self.stage, self.layout.get())
        self.steps = list(dict.fromkeys(text for _, text, _ in self.scenes))
        self.time = 0.0
        self.playing = True
        self.setup.config(text="Printer settings: " + self.advice(self.layout.get()))
        self.play_button.config(text="Pause")
        self.draw()
        self.tick()

    def tick(self):
        if self.timer:
            self.after_cancel(self.timer)
        self.timer = self.after(FRAME, self.advance) if self.playing else None

    def advance(self):
        self.timer = None
        self.time = (self.time + FRAME / 1000) % sum(seconds for seconds, _, _ in self.scenes)
        self.draw()
        self.tick()

    def draw(self):
        left = self.time
        for seconds, text, show in self.scenes:
            if left < seconds:
                break
            left -= seconds
        self.stage.fit()
        show(min(1, left / seconds))
        self.caption.config(text=f"{self.steps.index(text) + 1}. {text}")

    def toggle(self):
        self.playing = not self.playing
        self.play_button.config(text="Pause" if self.playing else "Play")
        self.tick()

    def space(self, event):
        if not isinstance(event.widget, (ttk.Button, ttk.Radiobutton)):  # those use Space themselves
            self.toggle()

    def use(self):
        self.choose("booklet" if self.layout.get() == "bind" else self.layout.get())
        self.destroy()

    def destroy(self):
        if self.timer:
            self.after_cancel(self.timer)
            self.timer = None
        super().destroy()
