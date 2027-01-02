# Ebook to Booklet converter

**Book Printer** is a Windows app that turns an EPUB or PDF into an A4 PDF for double-sided printing, with two A5 pages or four A6 pages on each side. It also makes empty notebooks with your own choice of paper.

**Start:** double-click `Start.cmd`, or drag a book onto it. Open a book, check the preview, then **Save PDF** and print it.

## Saving

Choose one of two above the save button:

| Choice | For | Print settings |
|---|---|---|
| **One PDF** | a printer that prints both sides by itself | A4, double-sided, scale **100%**. A5 layouts: landscape, **flip on short edge**. Pocket book (A6): portrait, **flip on long edge** |
| **Fronts and backs** | a printer that prints one side at a time | A4, portrait, **one-sided**, scale **100%**, for every layout |

**Fronts and backs** saves two files, such as `Book fronts.pdf` and `Book backs.pdf`. Print all the fronts, put the stack back with the empty sides ready to print, then print all the backs.

Try a few sheets or a short book first. If the backs come out in the wrong order or upside down, open **⋯ > Backs do not match?**. A 3-sheet test there finds what your printer needs; you do it once, then save again.

## Layouts

| Layout | What to do with the paper |
|---|---|
| A5 book | Staple and fold small booklets, then bind them together. With **Fold into booklets** off: nothing, the pages lie side by side, 1 and 2 on the front, 3 and 4 on the back |
| Cut in half | Cut the stack down the middle, put the left pile on the right pile |
| Pocket book (A6) | Cut the stack across the middle, put the top pile on the bottom pile, then fold it |
| Tiny (A7), only for notebooks | Cut the stack twice, then fold it, see [Tiny notebook](#tiny-notebook-a7) |

**See how they work** (beside Layout) plays a short animation of each one.

Folding 12 pages looks like this:

| Sheet | Front (left, right) | Back (left, right) |
|---|---|---|
| 1 (outside) | 12, 1 | 2, 11 |
| 2 | 10, 3 | 4, 9 |
| 3 (middle) | 8, 5 | 6, 7 |

- An A4 sheet holds 4 A5 pages or 8 A6 pages. Other page counts get blanks at the end.
- **Sheets per booklet:** see below.
- **Extra space at fold:** moves the text away from the fold. It takes that space from the outer margin.

## Long books: booklets

A thick stack cannot be folded or stapled, so a long book is split into booklets. **Sheets per booklet** sets the most sheets in each one; 5 to 10 works best. The sheets are shared out evenly, so 17 sheets become 6, 6 and 5, not 8, 8 and 1.

Turn on **One booklet** to fold the whole book as a single booklet, with no gluing. This suits books of up to about 10 sheets; for the pocket book, count half-sheets.

The first sheet of each booklet has a black mark and its number on the fold. Staple and fold each booklet, stack them with number 1 on top, and check that the marks step down like a staircase. Then glue the spines. **⋯ > How to bind booklets** has the steps, and **See how they work > Binding booklets** shows them.

## Print a PDF as a booklet

Open a PDF like any other book. Its pages are fixed, so the app makes them smaller to fit A5 or A6; the font, text size and line spacing cannot be changed.

**Trim margins** cuts off the empty edges first, so the text prints larger. The **Margins** setting is what remains: smaller margins give larger text. Point at **Trim margins** to see the size with and without it.

- Nothing that is printed on a page is cut off. A page with something wide, such as a table, gets its own size.
- Covers and other filled pages keep the whole paper, and no page prints smaller than without trimming.
- It also works for scanned pages, unless dark edges or stains reach the side of the page.

If you have the same book as an EPUB, use that: its text can be set to any size.

## Make a notebook

Choose **Make a notebook** on the start screen, or **Open or new > New notebook** (Ctrl+N). The layouts, booklets, preview and saving work as they do for a book.

| Paper | Usual spacing |
|---|---|
| Ruled, Double ruled, Four lines | 7 mm, 10 mm, 3.5 mm |
| Dotted, Boxed, Isometric | 5 mm |
| Graph, with a stronger line every 5 squares | 2 mm |
| Cornell, Checklist | 7 mm, 8 mm |
| Music staves | 2 mm |
| Blank, Day planner | |

- **Sheets of A4** sets the size: a sheet gives 4 A5, 8 A6 or 16 A7 pages.
- Change the spacing, colour, line thickness and margins. With margins of 0 the lines run to the edge, but most printers leave about 4 mm empty.
- **Left-hand pages** can have another paper, such as blank pages facing ruled ones.
- Add a red margin line (ruled papers), a date line, page numbers, or a title page with your own title.

### Tiny notebook (A7)

Only for notebooks, because the text of a book would be too small. Each A4 sheet becomes 4 small folded sheets, or 16 pages of 74 × 105 mm.

1. Cut the whole stack down the middle. Put the left pile on the right pile.
2. Cut across the middle. Put the top pile on the bottom pile.
3. Take one booklet at a time, staple it on the fold line and fold it.

Print it like the A5 layouts: landscape, **flip on short edge**. A notebook remembers its own layout, apart from the one for books.

Print at scale **100%**, or the spacing will not be exact.

## Set the number of sheets

**Set sheets** asks how many A4 sheets you want to use and finds the most readable settings that fit: font, text size, line spacing, margins, and A5 or A6. It scores each combination for text size, letters per line, line spacing and margins, then checks the best ones by really converting the book. A long book can take up to a minute.

## Less paper and ink

These work on a copy; the book itself is never changed.

- **Suggested**, in the strip left of the preview, holds the sections that are left out: the contents page, copyright page, index, bibliography, credits, "also by" pages and licences. You see the pages themselves. Point at one and click **Put back** to print it after all; it goes back to its own place at once. Your choice is remembered for each book.
- **Join chapters** starts a chapter right below the previous one. Untick it to start each chapter on a new page. Chapters with different style sheets always start on a new page.
- **Smaller pictures** limits pictures to about a third of the page height, which saves the most in picture books.
- Empty pages are always removed, and links are printed as plain text.

Suggestions and joining chapters need an EPUB; other book types are printed whole.

## Remove single pages

Point at a page in the preview and click **Remove page**, or right-click it. The other pages move up and are renumbered, and the sheet count changes with them. Removed pages wait under **Removed** in the strip on the left: point at one and click **Put back** to return it to its old place, or press **Ctrl+Z** for the last one.

The pictures in the strip are small. Click one, or its **Preview** button, to see the page in large. The arrows go through all the pages that are left out; **Put back** returns the page you see, and **Close** or **Esc** goes back to the sheets.

The app remembers this for each book. When you change the text size or margins, the text is divided over the pages differently, so a removed page of text comes back; pages that stay the same, such as a full-page picture, stay removed.

## Cut and fold lines

**Cut and fold lines** adds thin grey lines: dashes to cut, dots to fold. Cut lines are on the front of each sheet. Fold lines are also on the inside of each booklet, where you staple.

Each fold line says which booklet and sheet it is, for example "Booklet 2, sheet 3 of 7", printed on the line so that it disappears in the fold, and always in the same place. In the pocket book, a sheet here is a cut half-sheet. Cut lines give the number of the A4 sheet.

## Presets

A4 sheets needed for *Crime and Punishment*, with the suggested sections left out and chapters following on:

| Preset | Text | Sheets |
|---|---|---|
| A5 Comfortable | 11.25 pt | 115 |
| A5 Balanced, the default | 9.75 pt | 89 |
| A5 Paper saver | 9 pt, tight lines | 64 |
| A6 Comfortable | 9.75 pt | 91 |
| A6 Balanced | 9 pt | 77 |
| A6 Compact | 8.25 pt | 58 |
| A6 Paper saver | 7.5 pt, tight lines | 46 |
| A5 Cut and bind | 9.75 pt | 89 |
| A5 Side by side | 9.75 pt | 89 |

Page numbers are small and sit 5 mm from the paper edge, inside the bottom margin. They cost no text space when the margin is 8 mm or more; below that, the bottom margin stays 8 mm. Turn off **Page numbers** to use that last bit too.

Built-in presets keep text at least 5 mm from the paper edge, because most printers cannot print closer than about 4 mm.
**Save as** keeps your own settings as a preset. Delete one with **⋯ > Delete this preset**.

## Preferences

**⋯ > Preferences** has the save folder, the Calibre location, opening the PDF after saving, automatic preview, and remembering print settings. They are stored in `%APPDATA%\A5BookPrinter\settings.json`.

## Needs

[Calibre](https://calibre-ebook.com), and Python with `pip install pymupdf`. Copy-protected (DRM) books cannot be converted. A PDF needs no Calibre.

## Files

- `app.py`: the window
- `layout_guide.py`: the animated guide
- `by_hand.py`, `by_hand_dialogs.py`: printing the fronts and backs separately
- `theme.py`: colours, type and controls
- `removed_strip.py`: the strip with the pages that are left out
- `trim.py`: finding sections to leave out, and joining chapters
- `pdf_trim.py`: cutting the empty edges off a PDF
- `notebook.py`, `notebook_panel.py`: the notebook papers and their choices
- `finder.py`, `fit_dialog.py`: finding settings for a number of sheets
- `a5print.py`: the converter, also a command: `python a5print.py book.epub --layout booklet --font-size 9 --margin 8` (`--help` lists everything)
- `test_*.py`: tests, run with `python -m unittest`
