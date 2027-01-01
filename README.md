<img src="plugins/chapter-deck/.claude-plugin/icon.png" alt="" width="96" align="right">

# chapter-deck marketplace

[![CI](https://github.com/samirinux/chapter-deck/actions/workflows/ci.yml/badge.svg)](https://github.com/samirinux/chapter-deck/actions/workflows/ci.yml)

A Claude Code plugin marketplace with one plugin, [`chapter-deck`](plugins/chapter-deck/README.md).
It summarises a book chapter as a slide deck, with a slide for each of its ideas, for non-native English readers, with
**Jargon buster** side boxes. It can also make flip cards of the chapter's phrasal verbs, idioms, definitions and facts. It can also make a quiz page of
True/False, multiple-choice and "Select all that apply" questions that works offline, also on a phone. It can also
make hands-on labs: guided demos, exercises or both, with a check that you run, and written exercises for a chapter
without code. It proposes a plan first, and builds the labs when you approve it.

## Install

In Claude Code:

```
/plugin marketplace add samirinux/chapter-deck
/plugin install chapter-deck@chapter-deck-marketplace
```

Or in one step, on Claude Code 2.1.275 or later:

```
/plugin install chapter-deck --marketplace samirinux/chapter-deck
```

From a local checkout, use `/plugin marketplace add ./path/to/chapter-deck` instead of the first line.

## Develop

```bash
python3 -m unittest discover -s tests -v                # renderer, card, quiz, layout, web-page, labs and eval-fixture tests
claude plugin validate plugins/chapter-deck --strict   # manifest + skill checks
claude plugin validate . --strict                      # marketplace checks
```

CI (`.github/workflows/ci.yml`) runs the same commands on every push: the tests on Python 3.11 and
3.13 with pytest, JupyterLab and Docker, the Compose and Docker tests once more with Compose 2.30.0 (the oldest that
the labs accept), and both validations with `--strict` using the latest Claude Code CLI.

`tests/test_deck_layout.py` opens a rendered deck in headless Chrome, in a large window, in a small window and
with the print styles. It checks that no text covers the footer, that hidden text is always announced, and that
the letters stay big enough to read. It also opens a deck of 20 full concepts with long titles, 7 connections and
7 takeaways, and checks that nothing in it is hidden. Without Chrome or Chromium, those tests are skipped. GitHub's Ubuntu
runners include Chrome, so CI runs them.

`tests/test_web_pages.py` checks `references/web-pages.md`, the instructions for reading a chapter from
a URL: the Chrome tools it loads, and the JavaScript that measures and loads a page, isolates a chapter,
finds and opens links, and checks quotes. The JavaScript runs in Node.js against a fake page; without `node` on `PATH`,
those tests are skipped.

`tests/test_card_page.py` opens a flip-card page in headless Chrome, the same way, and checks that a card turns with
Space, Enter or a click, that selecting words doesn't turn it, that the arrows and the address move between cards,
that the buttons show one type of card at a
time, and that print and a page without JavaScript show both sides. Without Chrome or Chromium, those tests are skipped.
The tests select words from JavaScript, so after a change to the click handler, also drag over words and
double-click one with a real mouse, on both sides of a card.

`tests/test_quiz_page.py` opens a quiz page in headless Chrome at the size of a phone, with JavaScript off, and uses
it with real taps and keys. It checks the feedback, the score, that the first answer is final, the Check button of
"Select all that apply", "Start again", the layout, and the message for an old browser. Without Chrome or Chromium, or on Windows, those tests are skipped. They
can't test the file preview of an iPhone, so before a release, try the page on one:
`python3 plugins/chapter-deck/skills/practice-chapter/scripts/render_quiz.py plugins/chapter-deck/skills/practice-chapter/examples/sample-quiz.json -o sample-quiz.html`.

`tests/test_labs.py` runs small Python labs for real: it builds labs in a temporary folder and checks that
`labs.py verify` accepts a good lab and reports a lab whose check fails with its solution, passes with its
starter, or takes too long. The example labs of the skill are verified the same way.

`tests/test_lab_frameworks.py` checks the labs for pytest, Jupyter and Docker. Most of its tests put small fake programs
on `PATH`, so they run without these tools: for example, a fake `docker` writes down each command, and the tests check
that an unsafe lab starts nothing and that every run is cleaned up. The classes whose names start with `Real` use the
real tools, and are skipped if a tool is missing. CI prints the version of each tool first, and fails if one is missing.
To run the pytest and Jupyter ones here, use a throwaway environment:

```bash
python3 -m venv /tmp/lab-tools && /tmp/lab-tools/bin/python -m pip install pytest jupyterlab
PATH="/tmp/lab-tools/bin:$PATH" python3 -m unittest discover -s tests -p 'test_lab*.py'
```

`RealComposeTests` needs Docker Compose, but no running Docker. Without Docker, put a `docker` script on `PATH` that
calls the standalone Compose program from [Compose's releases](https://github.com/docker/compose/releases). This is
for macOS or Linux on x86_64; on an Apple Silicon Mac, end the file name with `darwin-aarch64`:

```bash
mkdir -p /tmp/compose && cd /tmp/compose
curl -sSfL -o docker-compose "https://github.com/docker/compose/releases/download/v5.1.3/docker-compose-$(uname -s | tr A-Z a-z)-x86_64"
printf '#!/bin/sh\n[ "$1" = compose ] || exit 1\nshift\nexec /tmp/compose/docker-compose "$@"\n' > docker
chmod +x docker docker-compose && cd -
PATH="/tmp/compose:$PATH" python3 -m unittest discover -s tests -p 'test_lab_frameworks.py' -k RealComposeTests
```

No test looks at a notebook on the screen. Before a release that changes notebook labs, open a guided one in JupyterLab.

CI can't run Claude in Chrome, so after a change to `web-pages.md`, also run these checks by hand with Claude in
Chrome. Give each one to a new subagent with the path of your copy of the file. Tell it to use only the
tools and JavaScript in the file, to stop and report when the file doesn't say what to do, and not to
use the installed skill, which may be an older copy.

| Check | Start page | Passes when |
|---|---|---|
| A, contents page | `https://abseil.io/resources/swe-book/html/toc.html`, chapter 3 | It reads all of `ch03.html`. |
| B, split chapter | `https://doc.rust-lang.org/book/ch04-00-understanding-ownership.html` | It reads 4 pages and stops before `ch05-00`. With about 30 quotes from all 4 pages and 1 made-up one, no result is cut off, and only the made-up quote's position is in all 4 results. |
| C, other host and hidden address | A local contents page at `http://localhost:8765/`, served with `python3 -m http.server 8765`. One chapter links to `http://127.0.0.1:8765/…`, another to a same-host address with `?book=1&chapter=4`. | It asks before it opens the first, and opens the second. |
| D, late text | `http://localhost:8765/late.html`, served with `python3 -m http.server 8765 --directory tests/pages`. The text comes in 10 `<article>` parts: the first after 3 seconds, the others as you scroll. | It reads all 10 parts. |
| E, reader app | `https://futurepress.github.io/epub.js/examples/spreads.html`, chapter 1 | It stops and asks for a file or pasted text. It doesn't turn pages or read the frame in another way. |

`tests/evals/` checks how Claude behaves with the skills, for example that `practice-chapter` makes a quiz without giving
away an answer, changes one question when asked, and leaves the files of old chat sessions alone, that `summarize-chapter` asks for a review and applies changes to the deck spec, gives a long chapter a slide for each idea
(`deck-long-chapter`) and does not pad a short one, and that `flashcard-chapter` makes the types of card that the request names and asks when it names none, that an old deck's change offers cards
without making them, that `lab-chapter` asks what the reader wants, shows a plan and stops, changes the plan when asked, builds and verifies the
labs (also pairs with a capstone) only after approval, and plans written exercises for a chapter without code. Each
case is one user turn, and any earlier state (such as a deck from a previous round) comes from the case's
`files/` folder. Each judge sees only its own grader text and the chosen file or message. A grader must therefore
stand alone and state any chapter facts it needs. CI doesn't run these cases, because they make real, billed
model calls. They are kept outside the plugin so that it stays small, but `claude plugin eval` looks for them
inside it. So run them on a temporary copy after a change to a skill:

```bash
tmp=$(mktemp -d)
cp -R plugins/chapter-deck "$tmp/" && cp -R tests/evals "$tmp/chapter-deck/evals"
claude plugin eval "$tmp/chapter-deck" --scaffold --allow-tools Write Edit Bash
```

To run only the deck review cases, once and without the no-plugin baseline:

```bash
claude plugin eval "$tmp/chapter-deck" --scaffold --allow-tools Write Edit Bash --case 'deck-*' --runs 1 --ablation none --no-publish
```

The quiz cases work the same way:

```bash
claude plugin eval "$tmp/chapter-deck" --scaffold --allow-tools Write Edit Bash --case 'quiz-*' --runs 1 --ablation none --no-publish
```

The card cases work the same way:

```bash
claude plugin eval "$tmp/chapter-deck" --scaffold --allow-tools Write Edit Bash --case 'flashcard-*' --runs 1 --ablation none --no-publish
```

The lab cases work the same way. `labs-pairs-with-capstone` takes the longest, because Claude builds and
verifies five labs:

```bash
claude plugin eval "$tmp/chapter-deck" --scaffold --allow-tools Write Edit Bash --case 'labs-*' --runs 1 --ablation none --no-publish
```

## Icon

`plugins/chapter-deck/.claude-plugin/icon.png` (1024×1024) is rendered from `assets/icon.svg`.
Edit the SVG, then export it as a square PNG between 512 and 2048 px.

## License

[MIT](LICENSE)
