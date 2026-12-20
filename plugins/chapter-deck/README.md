# chapter-deck

A Claude Code plugin that turns one book chapter into a slide deck of its **main concepts**, written
for readers whose first language is not English.

- **Concept slides**: the chapter's big idea, then 3–7 concepts, each with a one-sentence claim,
  short bullet points, and an example from the chapter.
- **Jargon buster**: a side box on each concept slide that explains that slide's technical terms in
  plain English, sometimes with an everyday comparison. The first use of each term on the slide is
  underlined.
- **Appendix**: every phrasal verb and idiom from the chapter. Each card gives the meaning in
  simple English, the exact sentence from the chapter, a new example sentence, and grammar notes.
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

## How it works

Claude reads the whole chapter and writes the content as a JSON spec (see
`skills/summarize-chapter/references/deck-schema.md`). The bundled `scripts/render_deck.py`
(Python 3.11+, standard library only) checks the spec and renders the deck. Keeping layout in code
makes every deck look the same and stops slides from overflowing. The checker warns about crowded
slides, over-long text, and terms defined twice.

You can run the renderer yourself:

```bash
python3 skills/summarize-chapter/scripts/render_deck.py my-chapter.deck.json --check
python3 skills/summarize-chapter/scripts/render_deck.py my-chapter.deck.json -o my-chapter.html
python3 skills/summarize-chapter/scripts/render_deck.py my-chapter.deck.json --theme light   # light colours
```

`skills/summarize-chapter/examples/` holds a sample chapter and the deck spec made from it.

## Requirements

`python3` (3.11 or newer) on `PATH`. No other dependencies for files and pasted text.

URLs also need the Claude in Chrome extension, connected to Claude Code: run `/chrome`, or start with
`claude --chrome`.

## License

MIT. See [LICENSE](../../LICENSE) at the repository root.
