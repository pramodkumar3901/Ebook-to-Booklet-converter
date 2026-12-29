"""The "Set number of sheets" window: runs a Finder for each page size and offers the results."""
import itertools
import queue
import threading
import tkinter as tk
from tkinter import ttk

from a5print import POCKET, Conversion, ConvertError, sheets_needed
from finder import BOOK_FONTS, Choice, Finder, verdict


class FitDialog(tk.Toplevel):
    numbers = itertools.count(1)

    def __init__(self, app, names):
        super().__init__(app.root)
        self.withdraw()
        self.app, self.names = app, names
        self.title("Set number of sheets")
        self.transient(app.root)
        self.resizable(False, False)
        self.events, self.jobs, self.finders, self.results = queue.Queue(), {}, [], []
        self.timer = None
        now, px = app.settings, app.px
        layout = now["layout"]
        self.other = "booklet" if layout == POCKET else POCKET
        current = sheets_needed(len(app.pages), layout) if app.is_current() else None
        self.sheets = tk.StringVar(value=str(app.last_sheets or max(1, round((current or 100) * 0.75))))
        self.both, self.pick_font, self.chosen = tk.BooleanVar(value=True), tk.BooleanVar(value=True), tk.IntVar()

        body = ttk.Frame(self, padding=px(18))
        body.pack(fill="both")
        line = ttk.Frame(body)
        line.pack(fill="x")
        ttk.Label(line, text="Use at most", style="Head.TLabel").pack(side="left")
        self.entry = ttk.Spinbox(line, from_=1, to=2000, width=6, justify="center", textvariable=self.sheets)
        self.entry.pack(side="left", padx=px(8))
        ttk.Label(line, text="sheets of A4 paper", style="Head.TLabel").pack(side="left")
        note = f"Now: {current} sheets. " if current else ""
        ttk.Label(body, text=note + "Each sheet is printed on both sides.", style="Note.TLabel").pack(anchor="w", pady=(px(4), px(10)))
        self.checks = [ttk.Checkbutton(body, text=f"Also try: {names[self.other]}", variable=self.both),
                       ttk.Checkbutton(body, text="Choose the best font too", variable=self.pick_font)]
        for check in self.checks:
            check.pack(anchor="w", pady=(px(4), 0))
        self.find_button = ttk.Button(body, text="Find the best settings", command=self.find, style="Accent.TButton")
        self.find_button.pack(fill="x", pady=(px(14), 0), ipady=px(3))
        self.status = ttk.Label(body, style="Note.TLabel", wraplength=px(430))
        self.status.pack(anchor="w", pady=(px(10), 0))
        self.progress = ttk.Progressbar(body, mode="indeterminate")
        self.answers = ttk.Frame(body, width=px(430))
        self.answers.pack(fill="x")
        buttons = ttk.Frame(body)
        buttons.pack(anchor="e", pady=(px(16), 0))
        self.use_button = ttk.Button(buttons, text="Use these settings", command=self.use, state="disabled", style="Accent.TButton")
        self.use_button.pack(side="left", padx=px(6))
        self.close_button = ttk.Button(buttons, text="Cancel", command=self.destroy)
        self.close_button.pack(side="left")

        self.bind("<Escape>", lambda _: self.destroy())
        self.bind("<Return>", lambda _: self.use() if self.results else self.find())
        self.sheets.trace_add("write", lambda *_: self.clear())
        for var in (self.both, self.pick_font):
            var.trace_add("write", lambda *_: self.clear())
        self.update_idletasks()
        self.geometry(f"+{app.root.winfo_rootx() + px(140)}+{app.root.winfo_rooty() + px(70)}")
        self.deiconify()
        self.grab_set()
        self.entry.focus_set()
        self.entry.selection_range(0, "end")

    # ---- searching -------------------------------------------------------------

    def clear(self):
        """The question changed, so old answers no longer apply."""
        if not self.finders:
            self.results = []
            for widget in self.answers.winfo_children():
                widget.destroy()
            self.use_button.state(["disabled"])
            self.status.config(text="")

    def find(self):
        if self.finders:
            return
        text = self.sheets.get().strip()
        if not text.isdigit() or not 1 <= int(text) <= 2000:
            self.status.config(text="Enter a number of sheets from 1 to 2000.")
            return
        self.clear()
        self.app.last_sheets = int(text)
        now = self.app.settings
        installed = set(self.app.fonts)
        fonts = [f for f in BOOK_FONTS if f in installed] if self.pick_font.get() else [now["font"]]
        layouts = [now["layout"]] + [self.other] * self.both.get()
        known = self.app.known_conversions()
        self.finders = [Finder(layout, int(text), fonts or [now["font"]], known) for layout in layouts]
        self.show_busy(True)
        for finder in self.finders:
            self.advance(finder)
        self.finish_if_done()
        self.poll()

    def advance(self, finder):
        """Start the finder's next conversion; use an earlier one when it exists."""
        while (choice := finder.next()) is not None:
            key = self.app.key({**self.app.settings, **choice.settings()})
            if key not in self.app.cache:
                target = self.app.tmp / f"fit-{next(self.numbers)}.pdf"
                try:
                    job = Conversion(self.app.book, target, key[1], self.app.prefs["calibre"])
                except ConvertError as error:
                    self.failed(error)
                    return
                self.jobs[finder] = job
                threading.Thread(target=self.work, args=(finder, choice, key, target, job), daemon=True).start()
                self.show_status()
                return
            finder.report(choice, len(self.app.cache[key]))

    def work(self, finder, choice, key, target, job):
        try:
            if job.run():
                self.events.put((finder, choice, key, target, None))
        except Exception as error:
            self.events.put((finder, choice, key, target, error))

    def poll(self):
        self.timer = self.after(80, self.poll) if self.finders else None
        while not self.events.empty() and self.finders:
            finder, choice, key, target, error = self.events.get()
            if finder not in self.finders:
                continue
            self.jobs.pop(finder, None)
            try:
                if error:
                    raise error
                finder.report(choice, len(self.app.remember(key, target)))
            except Exception as problem:
                self.failed(problem)
                return
            self.advance(finder)
        self.finish_if_done()

    def finish_if_done(self):
        if self.finders and not self.jobs:
            finders, self.finders = self.finders, []
            self.show_busy(False)
            self.show_results(finders)

    def failed(self, error):
        self.stop()
        self.show_busy(False)
        self.status.config(text=str(error))

    def stop(self):
        self.finders = []
        for job in self.jobs.values():
            job.cancel()
        self.jobs = {}

    # ---- showing ------------------------------------------------------------------

    def show_busy(self, busy):
        for widget in (self.entry, self.find_button, *self.checks):
            widget.state(["disabled" if busy else "!disabled"])
        if busy:
            self.progress.pack(fill="x", pady=(self.app.px(6), 0), before=self.answers)
            self.progress.start(15)
        else:
            self.progress.stop()
            self.progress.pack_forget()

    def show_status(self):
        tried = sum(len(f.tried) for f in self.finders)
        self.status.config(text="Trying settings on your book. A long book can take up to a minute."
                                + (f" {tried} tried so far." if tried else ""))

    def show_results(self, finders):
        px = self.app.px
        self.results = sorted(((f, *f.result()) for f in finders), key=lambda r: (not r[3], -r[1].comfort if r[3] else sheets_needed(r[2], r[1].layout)))
        first, *_, fits = self.results[0]
        if not fits:
            self.status.config(text=f"This book does not fit on {first.sheets} sheets with text that can still be read. The closest:")
        elif first.has_room():
            self.status.config(text="This is as comfortable as it gets. More paper would not improve it.")
        else:
            self.status.config(text="The most readable settings for this much paper:")
        for i, (finder, choice, pages, fits) in enumerate(self.results):
            sheets = sheets_needed(pages, choice.layout)
            title = f"{self.names[choice.layout]}: {sheets} sheets"
            if len(self.results) > 1 and i == 0:
                title += "  (best)"
            elif not fits and self.results[0][3]:
                title += "  (over your limit)"
            ttk.Radiobutton(self.answers, text=title, value=i, variable=self.chosen).pack(anchor="w", pady=(px(12), 0))
            detail = (f"{verdict(choice)}.\n{choice.font or 'The font of the book'} {choice.font_size:g} pt, {choice.spacing} line spacing, "
                      f"{choice.margin} mm margins, about {choice.letters:.0f} letters per line.\n{self.app.advice(choice.layout)}")
            ttk.Label(self.answers, text=detail, style="Note.TLabel", wraplength=px(410)).pack(anchor="w", padx=(px(24), 0), pady=(px(2), 0))
        self.chosen.set(0)
        self.use_button.state(["!disabled"])
        self.use_button.focus_set()

    def use(self):
        if self.results:
            choice = self.results[self.chosen.get()][1]
            self.destroy()
            self.app.apply(choice.settings())

    def destroy(self):
        self.stop()
        if self.timer:
            self.after_cancel(self.timer)
            self.timer = None
        super().destroy()


def as_choice(settings):
    return Choice(**{name: settings[name] for name in ("layout", "font", "font_size", "spacing", "margin", "gutter")})
