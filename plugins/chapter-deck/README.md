# chapter-deck

A Claude Code plugin that turns one book chapter into a slide deck of its **main concepts**, written
for readers whose first language is not English. It can also coach you until you own the ideas, and make
hands-on labs for technical chapters.

- **Concept slides**: the chapter's big idea, then 3–7 concepts, each with a one-sentence claim,
  short bullet points, and an example from the chapter.
- **Jargon buster**: a side box on each concept slide that explains that slide's technical terms in
  plain English, sometimes with an everyday comparison. The first use of each term on the slide is
  underlined.
- **Review**: when the deck is ready, Claude asks you to look through it. You say it is good, or write
  what to change (a simpler Jargon buster, a missing concept, a slide to remove). Claude edits the deck,
  shows it again, and asks again until you approve. Changes edit the same spec and re-render to the same
  file name, so reload the page to see them.

The deck uses a **dark** theme by default. Ask for a light one, or press **T** in the deck to switch.
The output is one self-contained HTML file. It makes no network requests, so it works offline and
can be emailed or shared as it is. Use ← → to move between slides, and press **P** to print or save
as PDF (one slide per page).

The plugin also has a second skill, **practice-chapter**, for keeping what you read. It treats the
chapter as a problem bank and a reference manual:

- **One problem at a time**, with the book closed: recall the idea, explain it, then apply it to a new
  situation.
- **Honest grading** against the chapter's own words. Your English is never graded. After a wrong
  answer, Claude sends you to the exact passage to read again, then you try once more.
- **Spaced review**: problems come back after 1, 3, 7, 16, 35 and 90 days, and sooner when you miss one.

A third skill, **lab-chapter**, is for chapters of technical or programming books. Reading about code is
not the same as writing it, so it makes **hands-on labs**:

- **A plan first.** Claude reads the chapter and shows a plan: which concepts get a lab, the type of each
  lab (predict then run, fill in the gap, debug the broken code, small build, or refactor), what you will do,
  how you will know it works, the language and setup, and the time. Then it **stops and waits**. You approve
  the plan, or ask for changes (drop a lab, another type, another language, less time). Nothing is built
  before you approve.
- **Then the labs.** For each lab you get starter code, a check that you run, hints that you open one at a time,
  and a solution in a separate file. Every lab quotes the chapter and says where to read again.
- **Tested before you get them.** Claude runs each check with the solution (it must pass) and with the
  starter (it must fail), so a lab can't be broken or already solved.

The plugin also has a fourth skill, **phrases-chapter**, for the English of a chapter rather than its ideas. It turns
the chapter's phrasal verbs and idioms into flip cards, one page per chapter:

- **The front** has the expression. **The back** has its meaning in simple English, the sentence where the chapter
  uses it, a new example, and a grammar note when there is one.
- **One card at a time.** Turn a card with Space or a click. ← → move between cards, Home and End go to the first and
  last card, **T** switches the theme, and **P** prints every card with both sides.
- **Words you can select.** Drag over words or double-click one, for example to look it up: the card doesn't turn.
- **Checked against the chapter.** Each quote is checked against the chapter text. Technical terms never become cards:
  the Jargon buster of a deck explains those.

## Install

```
/plugin install chapter-deck --marketplace samirinux/chapter-deck
```

On Claude Code older than 2.1.275, run `/plugin marketplace add samirinux/chapter-deck`, then
`/plugin install chapter-deck@chapter-deck-marketplace`. To install from a local checkout instead, run `/plugin marketplace add ./path/to/repo`, then
`/plugin install chapter-deck@chapter-deck-marketplace`.

## Use

```
/chapter-deck:summarize-chapter path/to/book.pdf 4
```

The chapter can also be a web page:

```
/chapter-deck:summarize-chapter https://abseil.io/resources/swe-book/html/ch01.html
```

The URL can also be the book's contents page, if you name the chapter, or the first page of a chapter
that is split over several pages:

```
/chapter-deck:summarize-chapter https://abseil.io/resources/swe-book/html/toc.html 3
```

Claude follows the book's own links, and asks you before it opens a link to another site.

Or just ask: *"Make slides of chapter 3 of ~/books/design.epub"*. The skill loads automatically.

Supported input: PDF, EPUB, Markdown, plain text, HTML, Word (`.docx`), a web page URL, or pasted
text.

Claude reads URLs in your own Chrome browser through the
[Claude in Chrome](https://code.claude.com/docs/en/chrome) extension. This can include books you are
signed in to, if the page holds the chapter as text, but no signed-in site has been tested yet. Many
reader apps keep the book in a frame or show one screen at a time. Claude can't read those, so it
stops and asks you for a file or pasted text. For a PDF link, save the file first and give its path.

To practise a chapter, and to come back on a later day:

```
/chapter-deck:practice-chapter path/to/book.pdf 4
/chapter-deck:practice-chapter review
/chapter-deck:practice-chapter status
```

Claude saves the problems and your results in `chapter-practice/` in the current directory, so start later
sessions from the same place. The `.bank.json` file holds the answers: don't open it before you
practise.

To make flip cards of a chapter's phrasal verbs and idioms:

```
/chapter-deck:phrases-chapter path/to/book.pdf 4
```

Claude saves the cards in `chapter-cards/` in the current directory: `<book>-ch04.cards.json` is the spec, and
`<book>-ch04.html` is the page. Open the page in a browser.

A deck made before version 0.7.0 still has its appendix in the spec, but it no longer shows it. Ask Claude for flash
cards of it, and Claude makes them from the same entries.

To make hands-on labs for a chapter of a technical book:

```
/chapter-deck:lab-chapter path/to/book.pdf 4
```

Claude shows the lab plan and waits. Say that it is good, or say what to change, and Claude builds the labs.
You can also ask in your own words, and say if you don't want to wait: *"Make me Python labs for chapter 4,
just make them"*.

Claude saves the labs in `chapter-labs/` in the current directory:

```
chapter-labs/
  <book>-ch04.labs.json        the plan and the labs, as data
  <book>-ch04.lab.md           the lab sheet: start here. It has no solutions.
  <book>-ch04.solutions.md     the solutions
  <book>-ch04/lab-01/…         your copy of each lab: work here
  <book>-ch04/starters/…       the untouched starter files
  <book>-ch04/solutions/…      the solution files
```

Open the lab sheet, and **try each lab before you open the solutions**. To run the check of a lab, open a
terminal in `chapter-labs/` and run the command that the lab sheet shows, for example:

```bash
(cd <book>-ch04/lab-02 && python3 -m unittest test_shop)
```

If you ask for changes later, your work is safe: Claude never replaces a lab folder that you have, unless you want
a new copy. Then the old folder is kept as `lab-02-old`.

You run the checks yourself: Claude never runs your code. For the ideas that have no lab (a judgement, a
trade-off), use `practice-chapter`, which also brings them back for spaced review.

## How it works

Claude reads the whole chapter and writes the content as a JSON spec (see
`skills/summarize-chapter/references/deck-schema.md`). The bundled `scripts/render_deck.py`
(Python 3.11+, standard library only) checks the spec and renders the deck. Keeping layout in code
makes every deck look the same. If a slide is full, its text gets a little smaller so that it fits, but
never too small to read. If it still doesn't fit, the slide says so, and you can ask Claude to shorten it.
The checker warns about crowded slides, text that won't fit, and terms defined twice.

You can run the renderer yourself:

```bash
python3 skills/summarize-chapter/scripts/render_deck.py my-chapter.deck.json --check
python3 skills/summarize-chapter/scripts/render_deck.py my-chapter.deck.json -o my-chapter.html
python3 skills/summarize-chapter/scripts/render_deck.py my-chapter.deck.json --theme light   # light colours
```

`skills/summarize-chapter/examples/` holds a sample chapter and the deck spec made from it.

The cards work the same way. Claude writes a JSON spec, and the bundled `scripts/render_cards.py` (Python 3.11+,
standard library only) checks it and renders the page. With `--source`, it also checks that every quote is in the
chapter. The `--source` of all three checking scripts can be a Markdown, text, HTML (`.html`, `.htm`, `.xhtml`) or
Word (`.docx`) file. In HTML and Word files, the words are compared, not the markup.

```bash
python3 skills/phrases-chapter/scripts/render_cards.py my-chapter.cards.json --check --source my-chapter.md
python3 skills/phrases-chapter/scripts/render_cards.py my-chapter.cards.json -o my-chapter.html
```

`skills/phrases-chapter/examples/` holds a sample card spec, made from the sample chapter.

The labs work the same way. Claude writes a JSON spec, and the bundled `scripts/labs.py` (Python 3.11+,
standard library only) checks it, shows the plan, writes the lab sheet and the solutions file, and verifies
the labs. Because the script writes the lab sheet and the solutions file, a solution can't end up in the
lab sheet. `render` and `verify` refuse a plan that you have not approved. The spec and the lab files are described in
`skills/lab-chapter/references/lab-schema.md`.

```bash
python3 skills/lab-chapter/scripts/labs.py check my-chapter.labs.json --source my-chapter.md   # errors, spoilers, quotes
python3 skills/lab-chapter/scripts/labs.py plan my-chapter.labs.json                          # the plan, as Markdown
python3 skills/lab-chapter/scripts/labs.py render my-chapter.labs.json                        # lab sheet, solutions, your copies
python3 skills/lab-chapter/scripts/labs.py verify my-chapter.labs.json                        # run every check, in copies
```

`skills/lab-chapter/examples/` holds three finished labs for the sample chapter: a spec and the files of each
lab.

## Requirements

`python3` (3.11 or newer) on `PATH`. No other dependencies for files and pasted text.

For labs, you also need the runtime of the language that the chapter uses (for example Node.js or Go) to do
them. Claude finds out if it is installed, and never installs anything. `python3` alone runs `labs.py`.

URLs also need the Claude in Chrome extension, connected to Claude Code: run `/chrome`, or start with
`claude --chrome`.

## License

MIT. See [LICENSE](../../LICENSE) at the repository root.
