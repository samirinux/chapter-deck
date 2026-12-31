---
name: flashcard-chapter
description: Turn the phrasal verbs and idioms of one book chapter into flip cards, for readers whose first language is not English. Each card has the expression on the front. The back gives its meaning in simple English, the sentence where the chapter uses it, a new example, and sometimes a note on grammar or usage. The result is one self-contained HTML page. Use when the user asks for flash cards, flip cards or a list of the phrasal verbs, idioms or expressions in a chapter they are reading (PDF, EPUB, Markdown, text, HTML or Word file, web page URL, pasted text, or photos of a paper book), wants help with the English of a chapter rather than its ideas, asks to change cards this skill made, or wants cards of the appendix of an older deck. For flashcards or questions about the chapter's ideas, use practice-chapter. For slides or a summary, use summarize-chapter.
argument-hint: "<path-or-URL-of-book-or-chapter> [chapter number or title]"
---

# Flip cards of a chapter's phrasal verbs and idioms

You produce **one self-contained HTML page of flip cards per chapter**. You write the content as a JSON
spec, and the bundled script checks it and renders the page. Never hand-write the HTML.

The reader is an intelligent adult **whose first language is not English**. They can follow the chapter's
ideas, but some expressions can't be understood word by word. Each card teaches one of them.

Cards are for the chapter's English, not its ideas. A technical term never becomes a card: the Jargon
buster of a summarize-chapter deck explains those. If the reader asks for cards of technical terms or of
the chapter's ideas, say so in one sentence, and suggest `/chapter-deck:summarize-chapter` or
`/chapter-deck:practice-chapter`.

## Files

In every command below, replace `CARDS` with the full path of `scripts/render_cards.py` in this skill's
base directory. Files live in `chapter-cards/` in the current directory, unless the user names another place:

- `<book-slug>-ch<NN>.cards.json`: the cards. You write it.
- `<book-slug>-ch<NN>.html`: the page. Only the script writes it.

## Read the chapter

Read the whole chapter. The "Inputs" section of [../summarize-chapter/SKILL.md](../summarize-chapter/SKILL.md)
has a table that says how to read each kind of source, including URLs. Use only that table: the rest is
about slide decks. For a paper book, ask for photos or pasted text.

The cards need the chapter's own sentences. If the reader can't give the text, say so and stop. Don't make
cards from general knowledge.

## Step 1: Collect the expressions

Scan the full chapter text sentence by sentence, and collect:

- **Phrasal verbs**: verb + particle(s) whose meaning is not simply the sum of the words
  (`carry out`, `figure out`, `fall back on`, `bring down`). Skip fully literal uses ("he walked
  out of the room") unless a learner could still misread them.
- **Idioms**: fixed expressions whose meaning can't be guessed from the words (`low-hanging fruit`,
  `rule of thumb`, `the elephant in the room`, `a double-edged sword`). Treat common figurative
  set phrases (`sooner or later`, `at stake`) as idioms too.

Include every expression a learner might stumble on, up to about 30. If there are more, keep the
ones that matter for understanding the chapter's argument and the most common general-English ones.
List each expression once. Make one card per expression.

## Step 2: Write each card

For each entry:

| Field | Rule |
|---|---|
| `expression` | Dictionary (base) form: `fall back on`, not `fell back on`. |
| `type` | Exactly `phrasal verb` or `idiom`. |
| `meaning` | Simple English (around CEFR B1), one sentence, the sense **used in this chapter**. |
| `in_chapter` | Required. A **verbatim** extract from the chapter containing it, max ~25 words. Don't paraphrase. |
| `example` | A new, short, everyday sentence. Not taken from the chapter. |
| `note` (optional) | Useful grammar or usage: "Separable: set the system up / set it up", "Informal", "Usually negative". |

Put the expression in **bold** in `in_chapter` and `example`, in the form it has there:
`we **fell back on** the database`. In `meaning`, `example` and `note`, don't use other phrasal verbs or
idioms: use plain words, short sentences, and digits for numbers.

## Step 3: Check and render

1. Write the spec to `chapter-cards/<book-slug>-ch<NN>.cards.json`. The fields are in
   [references/card-schema.md](references/card-schema.md). A complete example,
   [examples/sample-cards.json](examples/sample-cards.json), was made from
   [../summarize-chapter/examples/sample-chapter.md](../summarize-chapter/examples/sample-chapter.md).
   Read both the first time you use this skill.
2. Check it: `python3 CARDS <spec>.cards.json --check --source <chapter file>`. This confirms that
   every `in_chapter` is really in the chapter. Give it a Markdown, text, HTML or Word (`.docx`) chapter
   as the file itself, and the XHTML file of an EPUB chapter: the script reads the words and leaves out
   the markup, so quote the words as they read. For a PDF, photos or pasted text, save the text to a
   temporary file and use that. For a URL, run the quote check in
   [../summarize-chapter/references/web-pages.md](../summarize-chapter/references/web-pages.md) while the
   tab is still open, and leave out `--source`. Fix every `error`. Treat `warning`s as fixes too, unless
   you have a clear reason to keep them.
3. Render: `python3 CARDS <spec>.cards.json`. It writes the `.html` beside the spec. The page uses the
   **dark** theme by default. For a light or printer-friendly page, add `--theme light`, or set
   `"theme": "light"` in the spec so a re-render keeps it.

## Step 4: Hand over

Tell the reader the path of the page and how to use it: open it in a browser, read the front, say the
meaning in your own words, then turn the card with Space or a click. ← → move between cards, **T**
switches between dark and light, and **P** prints every card with both sides. Say how many phrasal verbs
and idioms there are (the `ok:` line counts both). End with one line that offers changes.

## Change the cards

Edit the spec, never the HTML. Change only what the reader asked for, follow Steps 1–2 for anything new,
and repeat Step 3 with the same file names. Then say what changed, one short line per change, and ask the
reader to reload the page.

## Cards from an older deck

Decks made before version 0.7.0 have an `appendix` of phrasal verbs and idioms in their `.deck.json`.
When the reader wants those as cards, start the card spec from it: copy `book`, add `book.source`, and
copy each appendix entry into `cards`, because the fields have the same names. An entry with an empty
`in_chapter` came from the deck's own text: find the expression in the chapter, or leave the entry out.
Read the chapter again, then follow Steps 2–4. Don't change the deck spec.
