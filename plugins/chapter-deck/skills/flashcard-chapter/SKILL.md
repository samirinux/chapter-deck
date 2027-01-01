---
name: flashcard-chapter
description: Turn one book chapter into flip cards, for readers whose first language is not English. The four types of card are phrasal verbs, idioms, definitions of the chapter's technical terms, and facts to memorise. Claude asks which types the reader wants, unless the request says it. Each card shows a sentence of the chapter on the back. The result is one self-contained HTML page that works offline and can show one type at a time. Use when the user asks for flashcards, flash cards or flip cards of any kind for a chapter or book they are reading (PDF, EPUB, Markdown, text, HTML or Word file, web page URL, pasted text, or photos of a paper book), also about its ideas, terms or facts, asks for a list of its phrasal verbs, idioms or expressions, wants help with the English of a chapter, asks to change cards this skill made, or wants cards of the appendix of an older deck. For a quiz, a test or study questions, use practice-chapter. For slides or a summary, use summarize-chapter.
argument-hint: "<path-or-URL-of-book-or-chapter> [chapter number or title] [card types]"
---

# Flip cards of a book chapter

You produce **one self-contained HTML page of flip cards per chapter**. You write the content as a JSON
spec, and the bundled script checks it and renders the page. Never hand-write the HTML.

The reader is an intelligent adult **whose first language is not English**. There are four types of card:
**phrasal verbs** and **idioms** for the chapter's English, **definitions** for its technical terms, and
**facts** to memorise. One page can hold several types, and its buttons show one type at a time.

## Files

In every command below, replace `CARDS` with the full path of `scripts/render_cards.py` in this skill's
base directory. Files live in `chapter-cards/` in the current directory, unless the user names another place:

- `<book-slug>-ch<NN>.cards.json`: the cards. You write it.
- `<book-slug>-ch<NN>.html`: the page. Only the script writes it.

## Step 1: Choose the card types

Make only the types that the reader wants:

| The reader asks for | Make |
|---|---|
| One or more types by name ("idiom cards", "the phrasal verbs and the facts") | Those types only |
| Hard expressions, or help with the chapter's English | Phrasal verbs and idioms |
| The ideas, concepts or main points | Definitions and facts |
| Technical terms or jargon | Definitions |
| Cards of an older deck's appendix | Phrasal verbs and idioms |
| Only "flashcards", with no type | Ask |

To ask, use the AskUserQuestion tool once: one question, `multiSelect` on, and the four types as options,
each with a short description. Without that tool, ask in the reply and stop. Don't read the chapter or write
a file before the answer. Don't ask when the request already says it.

There are no cards of general vocabulary. If the reader asks for them, say so in one sentence, and offer the
four types.

## Read the chapter

Read the whole chapter. The "Inputs" section of [../summarize-chapter/SKILL.md](../summarize-chapter/SKILL.md)
has a table that says how to read each kind of source, including URLs. Use only that table: the rest is
about slide decks. For a paper book, ask for photos or pasted text.

The cards need the chapter's own sentences. If the reader can't give the text, say so and stop. Don't make
cards from general knowledge.

## Step 2: Collect

Scan the full chapter text sentence by sentence, and collect the chosen types:

- **Phrasal verbs**: verb + particle(s) whose meaning is not simply the sum of the words
  (`carry out`, `figure out`, `fall back on`, `bring down`). Skip fully literal uses ("he walked
  out of the room") unless a learner could still misread them.
- **Idioms**: fixed expressions whose meaning can't be guessed from the words (`low-hanging fruit`,
  `rule of thumb`, `the elephant in the room`, `a double-edged sword`). Treat common figurative
  set phrases (`sooner or later`, `at stake`) as idioms too.
- **Definitions**: the technical terms and concepts that the chapter explains or depends on. Skip terms
  that it only mentions. Use the sense of this chapter.
- **Facts**: things worth knowing by heart, such as a number, a rule, a cause, a list of steps or a name.
  The chapter must state it. Skip details that only serve an example, and don't repeat a definition as a
  fact.

Collect up to about 30 of each type. Few is fine: don't fill a type to reach a number. If the chapter has
nothing for a chosen type, say so.

For phrasal verbs and idioms, include every expression a learner might stumble on. If there are more than
about 30, keep the ones that matter for understanding the chapter's argument and the most common
general-English ones. For definitions and facts, keep the ones that the chapter's argument depends on.
List each expression, term and fact once. Make one card for each.

## Step 3: Write each card

What goes on the card depends on its type:

| `type` | Front | Back | `example` |
|---|---|---|---|
| `phrasal verb`, `idiom` | `expression` | `meaning` | Required |
| `definition` | `expression` (the term) | `meaning` | Optional |
| `fact` | `question` | `answer` | Not used |

For each entry:

| Field | Rule |
|---|---|
| `expression` | Dictionary (base) form: `fall back on`, not `fell back on`. For a definition, the term as the chapter writes it. |
| `type` | Exactly `phrasal verb`, `idiom`, `definition` or `fact`. |
| `question` | One fact per card. The question has one right answer, makes sense without the book, and doesn't give the answer away. |
| `answer` | Short: a few words or one sentence, in simple English. |
| `meaning` | Simple English (around CEFR B1), one sentence, the sense **used in this chapter**. |
| `in_chapter` | Required. A **verbatim** extract from the chapter containing it (for a fact, the words that state it), max ~25 words. Don't paraphrase. |
| `example` | A new, short, everyday sentence. Not taken from the chapter. |
| `note` (optional) | Useful grammar or usage: "Separable: set the system up / set it up", "Informal", "Usually negative". |

Put the expression or the term in **bold** in `in_chapter` and `example`, in the form it has there:
`we **fell back on** the database`. For a fact, the words of `in_chapter` that answer the question are in
**bold**. In `meaning`, `question`, `answer`, `example` and `note`, don't use other phrasal verbs or
idioms: use plain words, short sentences, and digits for numbers.

## Step 4: Check and render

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
3. Read each answer and each definition against its quote. The script checks only that the quote is in the
   chapter, not that the card is right. Correct any card that says more than the chapter does, or something else.
4. Render: `python3 CARDS <spec>.cards.json`. It writes the `.html` beside the spec. The page uses the
   **dark** theme by default. For a light or printer-friendly page, add `--theme light`, or set
   `"theme": "light"` in the spec so a re-render keeps it.

## Step 5: Hand over

Tell the reader the path of the page and how to use it: open it in a browser, read the front, say the
meaning or the answer in your own words, then turn the card with Space or a click. ← → move between cards,
and **T** switches between dark and light. Say how many cards there are of each type (the `ok:` line counts
them). If the page has two or more types, say that the buttons above the cards show one type at a time.
**P** prints both sides of the cards that the buttons show: all of them, or one type. End with one line that
offers changes.

## Change the cards

Edit the spec, never the HTML. Change only what the reader asked for, follow Steps 2–3 for anything new,
and repeat Step 4 with the same file names. If the reader asks for another type of card, add it to the same
spec, so the page holds all of them. Then say what changed, one short line per change, and ask the
reader to reload the page.

## Cards from an older deck

Decks made before version 0.7.0 have an `appendix` of phrasal verbs and idioms in their `.deck.json`.
When the reader wants those as cards, start the card spec from it: copy `book`, add `book.source`, and
copy each appendix entry into `cards`, because the fields have the same names. An entry with an empty
`in_chapter` came from the deck's own text: find the expression in the chapter, or leave the entry out.
Read the chapter again, then follow Steps 3–5. Don't change the deck spec.
