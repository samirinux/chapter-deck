# chapter-deck

A Claude Code plugin that turns one book chapter into a slide deck with a slide for **each of its ideas**, written
for readers whose first language is not English. It can also make a quiz of the chapter that works offline, and
hands-on labs, or written exercises for a chapter without code.

- **Concept slides**: the chapter's big idea, then one slide for each idea that the author explains or argues
  for, each with a one-sentence claim, short bullet points, and an example from the chapter. There is no upper
  limit, so a long chapter gets more slides than a short one. With more than 10 concepts, the roadmap continues
  on more slides.
- **Coverage check**: while it reads, Claude lists the chapter's ideas, and the checker says which of them no
  slide covers. The checker looks only for the words of the list on the slides. It can't tell if the list is
  complete, or if a slide explains an idea well, so look through the deck with your chapter in mind.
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

The plugin also has a second skill, **practice-chapter**, for keeping what you read. It makes one quiz page per
chapter, that you do on your own, also on a phone and without a network:

- **True/False, multiple-choice and "Select all that apply" questions**, 10–20 of them, that cover the whole
  chapter. Some use an idea in a new situation.
- **Select all that apply** has 2 or more right answers, and the page doesn't say how many. Tick them and tap
  **Check**. You get the point only if every right answer is ticked, and nothing else. Then each option shows if it
  is right, and what you missed or ticked by mistake.
- **Feedback at once**: right or wrong, a short reason, the sentence in the chapter that shows it, and where to read
  again. Answers are not shown before you answer, and your first answer is final.
- **A score** at the end, and a "Start again" button. The page saves nothing.
- **Checked against the chapter.** Each quote is checked against the chapter text.

A third skill, **lab-chapter**, is for learning by doing. Reading about an idea is not the same as using it, so it
makes **labs**:

- **You choose.** Claude asks what you want, unless you said it already:
  - **Guided labs** (code that is ready: you run it, change it and see what happens), **exercises** (a task with a
    check), or **both**: a pair for each concept.
  - **Plain files**, **pytest**, **Jupyter notebooks** or **Docker Compose**, if they fit the chapter.
  - **A capstone** at the end, if you want one: a project that uses the concepts together.
- **A chapter without code** gets written exercises: a case to decide or a mistake to find, with a list to check your
  own answer and a model answer.
- **A plan first.** Claude shows a plan: which concepts get a lab, the type of each lab, what you will do,
  how you will know it works, the language and setup, and the time. Then it **stops and waits**. You approve
  the plan, or ask for changes (drop a lab, another type, another language, less time). Nothing is built
  before you approve.
- **Then the labs.** For each exercise you get starter code, a check that you run, hints that you open one at a time,
  and a solution in a separate file. Every lab quotes the chapter and says where to read again.
- **Tested before you get them.** Claude runs each check with the solution (it must pass) and with the
  starter (it must fail), so a lab can't be broken or already solved. It also makes each change of a guided lab, and
  checks that you will see what the lab says. Written exercises have nothing to run, so only Claude reads them again.

The plugin also has a fourth skill, **flashcard-chapter**. It turns a chapter into flip cards, one page per chapter:

- **Four types of card.** Phrasal verbs, idioms, definitions of the chapter's technical terms, and facts to memorise.
  Claude asks which ones you want, unless your request already says it. There are up to about 30 cards of each type.
- **The front** has the expression, the term, or a question about a fact. **The back** has the meaning in simple English
  or the answer, and the sentence of the chapter that shows it. Cards of phrasal verbs and idioms also have a new
  example, and a card can have a note, for example on grammar.
- **One type at a time.** When a page has two or more types, buttons above the cards show one of them, and count its cards.
- **One card at a time.** Turn a card with Space or a click. ← → move between cards, Home and End go to the first and
  last card, and **T** switches the theme. **P** prints both sides of every card, or only the type that you chose.
- **Words you can select.** Drag over words or double-click one, for example to look it up: the card doesn't turn.
- **Checked against the chapter.** Each quote is checked against the chapter text, and Claude reads each definition and
  answer against its quote.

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

To make a quiz of a chapter:

```
/chapter-deck:practice-chapter path/to/book.pdf 4
```

Claude saves the quiz in `chapter-practice/` in the current directory: `<book>-ch04.quiz.json` is the spec, and
`<book>-ch04.html` is the page. Open the page in a browser. Don't open the spec before you do the quiz: it holds
the answers (the source of the page does too).

**On a phone**, send the `.html` file to the phone, for example by email, AirDrop or a chat, and open it there.
It needs no network and no JavaScript. It needs a browser engine from December 2023 or later; an older one shows
a message instead of the quiz. If a tap does nothing in the file preview of your phone, open the file in a
browser.

**Reviews have ended.** Before version 0.8.0, `practice-chapter` asked questions in the chat, graded your answers
and brought problems back on later days. It no longer does, and the `review` and `status` commands are gone. Your
`.bank.json` and `.progress.json` files in `chapter-practice/` stay as they are; Claude doesn't delete or change
them.

To make flip cards of a chapter:

```
/chapter-deck:flashcard-chapter path/to/book.pdf 4
/chapter-deck:flashcard-chapter path/to/book.pdf 4 idioms and definitions
```

The first line asks which types of card you want. The second names them, so Claude doesn't ask. You can also ask in
your own words: "flashcards of the main ideas of chapter 4" gives definitions and facts.

Before version 0.11.0 this command was `/chapter-deck:phrases-chapter`, which no longer works.

Claude saves the cards in `chapter-cards/` in the current directory: `<book>-ch04.cards.json` is the spec, and
`<book>-ch04.html` is the page. Open the page in a browser.

A deck made before version 0.7.0 still has its appendix in the spec, but it no longer shows it. Ask Claude for flash
cards of it, and Claude makes them from the same entries.

To make labs for a chapter:

```
/chapter-deck:lab-chapter path/to/book.pdf 4
```

Claude asks what kind of labs you want, shows the plan and waits. Say that it is good, or say what to change, and Claude
builds the labs. You can also say it all at once: *"Make me guided labs and exercises for chapter 4 in Jupyter, with a
capstone"*. If you don't want to wait, say so: *"Make me Python labs for chapter 4, just make them"*. Then you get
exercises in plain files, with no capstone.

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

**pytest and Jupyter** are not part of Python. If you don't have them, the lab sheet has the command that installs them
in `chapter-labs/.venv`. Claude never installs them for you.

**Docker labs** need Docker with Compose 2.30 or newer. They download images and start containers. The plan names every
image, and nothing is downloaded before you approve it. Before you get a lab sheet, and before Claude tests a lab, the
script reads the lab's settings. It refuses a lab that could reach folders outside the lab, take files or variables from
your computer, reach your other volumes or networks, or open a port to the network. The commands on the lab sheet name
the project, and the command that starts a lab also names the Compose file, so that variables in your shell can't choose
others. After each test it removes the containers, the volumes and the images that it built, even if the lab changed its
Compose file while it ran. Downloaded images stay on your computer. For your own copy of a lab, the lab sheet has the
command that cleans up. It reads no file, so a lab can't change what it removes.

You run the checks yourself: Claude never runs your code. For the ideas that have no lab (a judgement, a
trade-off), make a quiz with `practice-chapter`.

## How it works

Claude reads the whole chapter and writes the content as a JSON spec (see
`skills/summarize-chapter/references/deck-schema.md`). The bundled `scripts/render_deck.py`
(Python 3.11+, standard library only) checks the spec and renders the deck. Keeping layout in code
makes every deck look the same. If a slide is full, its text gets a little smaller so that it fits, but
never too small to read. If it still doesn't fit, the slide says so, and you can ask Claude to shorten it.
The checker warns about crowded slides, text that won't fit, terms defined twice, and listed ideas that no
slide covers.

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
python3 skills/flashcard-chapter/scripts/render_cards.py my-chapter.cards.json --check --source my-chapter.md
python3 skills/flashcard-chapter/scripts/render_cards.py my-chapter.cards.json -o my-chapter.html
```

`skills/flashcard-chapter/examples/` holds a sample card spec, made from the sample chapter.

The quiz works the same way. Claude writes a JSON spec (see `skills/practice-chapter/references/quiz-schema.md`),
and the bundled `scripts/render_quiz.py` (Python 3.11+, standard library only) checks it and renders the page. It
also warns about a quiz that a reader could pass by guessing. The page has no script: HTML and CSS show the
feedback and count the score.

```bash
python3 skills/practice-chapter/scripts/render_quiz.py my-chapter.quiz.json --check --source my-chapter.md
python3 skills/practice-chapter/scripts/render_quiz.py my-chapter.quiz.json -o my-chapter.html
```

`skills/practice-chapter/examples/` holds a sample quiz spec, made from the sample chapter.

The labs work the same way. Claude writes a JSON spec, and the bundled `scripts/labs.py` (Python 3.11+,
standard library only) finds the tools that work on your computer, checks the spec, shows the plan, writes the lab sheet
and the solutions file, and verifies the labs. Because the script writes the lab sheet and the solutions file, a solution can't end up in the
lab sheet. `render` and `verify` refuse a plan that you have not approved. The spec and the lab files are described in
`skills/lab-chapter/references/lab-schema.md`, and the frameworks in `skills/lab-chapter/references/frameworks.md`.

```bash
python3 skills/lab-chapter/scripts/labs.py tools --folder chapter-labs                        # do pytest, Jupyter and Docker work here?
python3 skills/lab-chapter/scripts/labs.py check my-chapter.labs.json --source my-chapter.md   # errors, spoilers, quotes
python3 skills/lab-chapter/scripts/labs.py plan my-chapter.labs.json                          # the plan, as Markdown
python3 skills/lab-chapter/scripts/labs.py render my-chapter.labs.json                        # lab sheet, solutions, your copies
python3 skills/lab-chapter/scripts/labs.py verify my-chapter.labs.json                        # run every check, in copies
```

`verify` ends with exit code 0 if every lab works, 1 if one doesn't, and 3 if a tool is missing and labs were not
tested. For Docker labs, `render` reads the settings first. It writes nothing and ends with 1 if they are refused, and
with 3 if Docker Compose is missing or older than 2.30. Docker need not run to read them: `render` then works, and
`verify` ends with 3, or with 1 if they are refused. A spec from an older version still works: it holds exercises in
plain files.

`skills/lab-chapter/examples/` holds three sets of finished labs for the sample chapter, each with a spec and the files
of its labs: exercises, pairs with a capstone, and written exercises.

## Requirements

`python3` (3.11 or newer) on `PATH`. No other dependencies for files and pasted text.

For labs, you also need the runtime of the language that the chapter uses (for example Node.js or Go) to do
them, and pytest, JupyterLab or Docker (with Compose 2.30 or newer) if you choose labs that use it. Claude finds out if
it is installed, and never installs anything. `python3` alone runs `labs.py`.

URLs also need the Claude in Chrome extension, connected to Claude Code: run `/chrome`, or start with
`claude --chrome`.

## License

MIT. See [LICENSE](../../LICENSE) at the repository root.
