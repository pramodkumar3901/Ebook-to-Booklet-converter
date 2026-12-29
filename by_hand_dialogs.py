"""The printer test for printing fronts and backs by hand."""
import os
import tkinter as tk
from tkinter import messagebox, ttk

from by_hand import write_test


def open_file(path, parent):
    try:
        os.startfile(path)
    except OSError as error:
        messagebox.showerror("Book Printer", f"This file could not be opened:\n{path}\n\n{error}", parent=parent)


class PrinterDialog(tk.Toplevel):
    """A 3-sheet test that finds how the backs must be saved for this printer."""

    def __init__(self, app):
        super().__init__(app.root)
        self.withdraw()
        self.app, prefs, px = app, app.prefs, app.px
        self.title("Printer test")
        self.transient(app.root)
        self.resizable(False, False)
        known = prefs["hand_tested"]
        self.behind = tk.StringVar(value=("3" if prefs["hand_reverse"] else "1") if known else "")
        self.way = tk.StringVar(value=("down" if prefs["hand_upside_down"] else "up") if known else "")
        wrap = px(500)

        body = ttk.Frame(self, padding=px(18))
        body.pack()

        def text(message, style="TLabel", top=0, left=0):
            label = ttk.Label(body, text=message, style=style, wraplength=wrap - px(left))
            label.pack(anchor="w", pady=(px(top), 0), padx=(px(left), 0))
            return label

        def step(number, message, button=None, action=None):
            row = ttk.Frame(body)
            row.pack(fill="x", pady=(px(8), 0))
            ttk.Label(row, text=f"{number}.").pack(side="left", anchor="n", pady=(px(7 if button else 0), 0))
            if button:
                ttk.Button(row, text=button, command=action, width=17).pack(side="right", anchor="n", padx=(px(10), 0))
            ttk.Label(row, text=message, wraplength=px(340 if button else 470)).pack(side="left", anchor="n", padx=(px(6), 0), pady=(px(7 if button else 0), 0))

        text("Make the backs match the fronts", "Head.TLabel")
        text("Do this once if the backs come out in the wrong order or upside down. It takes 3 sheets.", "Note.TLabel", 3)
        step(1, "Print all 3 pages: A4, portrait, one-sided, scale 100%.", "Open the fronts", lambda: self.test(0))
        step(2, "Put the stack back so that the empty sides get printed. Keep the sheets in the same order. "
                "Take a photo of how you put it in: you need to do the same every time.")
        step(3, "Print all 3 pages with the same settings.", "Open the backs", lambda: self.test(1))
        text("What is behind the sheet that says FRONT 1?", top=16)
        line = ttk.Frame(body)
        line.pack(anchor="w", pady=(px(4), 0))
        for label, value in (("BACK 1", "1"), ("BACK 3", "3"), ("Something else", "other")):
            ttk.Radiobutton(line, text=label, value=value, variable=self.behind).pack(side="left", padx=(0, px(16)))
        text("Hold FRONT 1 the right way up and turn it like a page of a book. The back is:", top=12)
        line = ttk.Frame(body)
        line.pack(anchor="w", pady=(px(4), 0))
        for label, value in (("The right way up", "up"), ("Upside down", "down")):
            ttk.Radiobutton(line, text=label, value=value, variable=self.way).pack(side="left", padx=(0, px(16)))
        self.help = text("", "Note.TLabel", 8)

        buttons = ttk.Frame(body)
        buttons.pack(anchor="e", pady=(px(18), 0))
        self.ok = ttk.Button(buttons, text="OK", command=self.accept, style="Accent.TButton")
        self.ok.pack(side="left", padx=px(6))
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="left")
        for var in (self.behind, self.way):
            var.trace_add("write", lambda *_: self.show())
        self.bind("<Escape>", lambda _: self.destroy())
        self.show()
        self.update_idletasks()
        self.geometry(f"+{app.root.winfo_rootx() + px(130)}+{app.root.winfo_rooty() + px(20)}")
        self.deiconify()
        self.grab_set()
        self.focus_set()

    def test(self, which):
        try:
            paths = write_test(self.app.tmp) if not (self.app.tmp / "Test 2 backs.pdf").exists() else [
                self.app.tmp / "Test 1 fronts.pdf", self.app.tmp / "Test 2 backs.pdf"]
        except (OSError, RuntimeError) as error:
            messagebox.showerror("Book Printer", f"The test could not be made.\n\n{error}", parent=self)
            return
        open_file(paths[which], self)

    def show(self):
        self.help.config(text="If the fronts were printed on twice, turn the whole stack over and repeat the test. If the order is mixed "
                              "(such as BACK 2), sheets stuck together: fan the paper and repeat it." if self.behind.get() == "other" else "")
        ready = self.behind.get() in ("1", "3") and self.way.get()
        self.ok.state(["!disabled" if ready else "disabled"])

    def accept(self):
        self.app.prefs.update(hand_tested=True, hand_reverse=self.behind.get() == "3", hand_upside_down=self.way.get() == "down")
        self.app.save_config()
        self.destroy()
        self.app.refresh("Saved for your printer. Save the fronts and backs again before you print.")
