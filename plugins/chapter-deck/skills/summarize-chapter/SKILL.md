---
name: summarize-chapter
description: Turn one book chapter into a slide deck of its main concepts, written for non-native English readers. Each concept slide has a "Jargon buster" side box that explains technical terms in plain English. Use when the user asks to summarise, explain, or make slides, a deck, or a presentation from a book chapter (PDF, EPUB, Markdown, text, HTML or Word file, web page URL, or pasted text). Also use when the reader asks to change a deck this skill made. For flash cards of a chapter's phrasal verbs and idioms, use phrases-chapter.
argument-hint: "<path-or-URL-of-book-or-chapter> [chapter number or title]"
---

# Summarise a book chapter as a slide deck

You produce **one self-contained HTML slide deck per chapter**. You write the content as a JSON
spec; the bundled renderer turns it into slides, so layout is always consistent. Never hand-write
the HTML.

The reader is an intelligent adult **whose first language is not English**. Every choice below
follows from that: plain words, short sentences, technical terms explained, and expressions that
can't be understood word by word gathered in an appendix.

## Inputs

`$ARGUMENTS` may hold a file path or URL, and a chapter number or title. If either is missing or
unclear, ask once. Ask about the source if there is none. Ask about the chapter if the source holds
more than one.

| Source | How to read it |
|---|---|
| PDF | Read tool with `pages` (max 20 pages per call). Find the chapter's page range from the table of contents first. |
| EPUB | `unzip -o book.epub -d <scratch dir>`, find the chapter's XHTML via `OEBPS/*.opf` / `toc.ncx` / `nav.xhtml`, then read it. |
| `.md`, `.txt`, `.html` | Read directly. Find the chapter heading with Grep. |
| `.docx` | `unzip -p file.docx word/document.xml` and strip tags, or use a docx skill if one is available. |
| URL (`http://` or `https://`) | Read the page with the Claude in Chrome extension. Follow [references/web-pages.md](references/web-pages.md): it covers long pages, pages that load late, whole books on one page, contents pages, chapters split over several pages, sign-in pages, reader apps and PDFs. |
| Pasted text | Use it as given. |

If the user names a book but gives no text, say that the deck needs the chapter text. Without it,
quotes and the phrasal-verb appendix can't be checked against the source. If they still want a
deck, build it from general knowledge. Put "Based on general knowledge, not the chapter text" in
`book.pages`, leave every `in_chapter` empty, and use only appendix expressions that appear in
your own slide text.

**Read the whole chapter before writing anything.** Don't summarise from the first few pages, and
don't summarise only the section headings.

## Step 1: Find the main concepts

1. Write the **big idea**: one sentence (max ~35 words) that says what the whole chapter argues
   or teaches.
2. Choose **3–7 main concepts**. A concept is an idea the author explains or argues for, not just a
   section title. Merge small sections that serve one idea. Split a long section that carries two.
   Keep the chapter's order unless another order is clearly easier to follow.
3. For each concept collect:
   - `title`: 2–7 words.
   - `summary`: one sentence stating the concept's claim (not "This section discusses…").
   - `points`: 2–5 bullets that explain it (how it works, the reason, the limits, the
     consequence). Under ~170 characters each.
   - `example` (optional): a case, number, story or quote the chapter itself uses. Shown as
     "From the chapter", so never invent one here.
   - `why_it_matters` (optional): one sentence of practical consequence.
   - `source` (optional): page or section reference, e.g. `pp. 112–118` or `§4.3`. For a web page
     without page numbers, use the section heading.

   Keep the whole slide short: `summary`, `points`, `example` and `why_it_matters` together stay under
   ~1,300 characters (~1,800 on a slide without a Jargon buster). More than that does not fit.
4. Optional `connections`: 2–5 bullets on how the concepts relate. Use this when the chapter builds
   an argument step by step.
5. `takeaways`: 3–5 bullets a reader should remember a week later.

## Step 2: Jargon buster (per concept slide)

Jargon is any technical, academic or domain-specific term that an educated non-specialist reader
would not know. That includes acronyms, field-specific meanings of ordinary words ("stale" data,
a "hit"), and Latin or Greek terms.

- Put a term in the `jargon` list of the **first concept slide where it is used**. Define each term
  only once in the whole deck.
- Max **4 terms per slide**. If a slide needs more, the concept is too dense: split it, or explain a
  term inside a bullet.
- `definition`: plain English, max ~30 words, no new jargon inside the definition, no circular
  definitions. Start with what the thing *is* or *does*.
- `analogy` (optional): a short everyday comparison, only when it really helps. It is shown after
  "Think of it like:", so write only the comparison: `a notepad on your desk`, not `Like a notepad…`.
- All the definitions and analogies in one box: max ~700 characters together. More than that does not fit.
- Use the term in the slide text (summary or points) so the reader sees it in context. The
  renderer underlines its first use, including a simple plural (`cache` → `caches`).

## Step 3: Appendix of phrasal verbs and idioms

This is for the non-native reader. **Scan the full chapter text sentence by sentence**, plus your own
slide text, and collect:

- **Phrasal verbs**: verb + particle(s) whose meaning is not simply the sum of the words
  (`carry out`, `figure out`, `fall back on`, `bring down`). Skip fully literal uses ("he walked
  out of the room") unless a learner could still misread them.
- **Idioms**: fixed expressions whose meaning can't be guessed from the words (`low-hanging fruit`,
  `rule of thumb`, `the elephant in the room`, `a double-edged sword`). Treat common figurative
  set phrases (`sooner or later`, `at stake`) as idioms too.

For each entry:

| Field | Rule |
|---|---|
| `expression` | Dictionary (base) form: `fall back on`, not `fell back on`. |
| `type` | Exactly `phrasal verb` or `idiom`. |
| `meaning` | Simple English (around CEFR B1), one sentence, the sense **used in this chapter**. |
| `in_chapter` | A **verbatim** extract from the chapter containing it, max ~25 words. Don't paraphrase. Empty only if the expression came from your own slide text. |
| `example` | A new, short, everyday sentence. Not taken from the chapter. |
| `note` (optional) | Useful grammar or usage: "Separable: set the system up / set it up", "Informal", "Usually negative". |

Include every expression a learner might stumble on, up to about 30. If there are more, keep the
ones that matter for understanding the chapter's argument and the most common general-English ones.
List each expression once. The renderer groups by type and adds an explanatory intro slide.

## Step 4: Write for a non-native reader

Apply this to **all** slide text: summaries, points, definitions, meanings and takeaways.

- Short sentences (aim for under 20 words), active voice, common words.
- One idea per bullet. Use digits for numbers (`10 times`, `95%`).
- **Don't use idioms or phrasal verbs in your own text** when a plain word works ("remove", not
  "get rid of"). If you do use one, it **must** appear in the appendix.
- Prefer the author's own terminology for key concepts (it's what the reader will meet in the book),
  but put each such term in the Jargon buster.
- Stay faithful to the source. Don't add claims the chapter doesn't make. Mark any of your own
  interpretation in the text, e.g. "In other words, …". Keep quotes short and exact.
- `**bold**` and `*italic*` are the only formatting the renderer supports.

## Step 5: Build, check and render

1. Write the spec to `chapter-decks/<book-slug>-ch<NN>.deck.json` in the current directory, unless
   the user named another place. For a URL without page numbers, set `book.pages` to the site name,
   e.g. `Online: abseil.io`. The full field reference is in
   [references/deck-schema.md](references/deck-schema.md). A complete worked example
   ([examples/sample-deck.json](examples/sample-deck.json)) was made from
   [examples/sample-chapter.md](examples/sample-chapter.md). Read both the first time you use this
   skill.
2. Validate, using the `scripts/render_deck.py` file in this skill's base directory:
   `python3 <skill-dir>/scripts/render_deck.py <spec>.deck.json --check`
   Fix every `error`. Treat `warning`s as fixes too, unless you have a clear reason to keep them.
3. Render: `python3 <skill-dir>/scripts/render_deck.py <spec>.deck.json -o <same name>.html`
   The deck uses the **dark** theme by default. If the user asks for a light or printer-friendly
   deck, add `--theme light`, or set `"theme": "light"` in the spec so a re-render keeps it.
4. Self-review before reporting:
   - [ ] Big idea plus 3–7 concepts cover the whole chapter, not just its start.
   - [ ] Every technical term on a slide is either in a Jargon buster or explained in place.
   - [ ] No definition uses an unexplained technical word.
   - [ ] Every `in_chapter` quote really appears in the chapter text (Grep the source if you can; for
         a URL, run the quote check in `references/web-pages.md`).
   - [ ] Every phrasal verb and idiom in your own slide text is in the appendix.
   - [ ] No invented examples under "From the chapter".
5. Tell the user the HTML path and how to use it: open it in a browser, use ← → (or the on-screen
   buttons) to move, press **T** to switch between dark and light, and press **P** to print or save
   as PDF (one slide per page, in the theme on screen). Then give a
   one-line summary: number of concepts, jargon terms, and appendix entries. Then do Step 6 in the
   same message.

## Step 6: Let the reader review the deck

A finished deck is a draft until the reader says it works for them. In the same message as Step 5,
ask one short question, then **end your turn**: please look through the slides, and say either that
the deck is good, or what to change (for example a simpler Jargon buster, a missing concept, or a
slide to remove). They can name a slide by its title or by "Concept 3".

When they answer:

1. **Approved** ("it's good", "done"): reply in one short line and stop. Don't edit, render or ask again.
2. **Any change requested**, even in a reply that also praises the deck:
   - Edit the **spec** (`.deck.json`), never the HTML. Change only what they asked for. Don't rebuild
     the deck, so that earlier rounds of changes stay.
   - Keep the rules of Steps 1–4. A new concept gets its own Jargon buster, and its phrasal verbs and
     idioms go in the appendix. Read the chapter again for anything new, so that quotes stay exact.
     Each term stays defined once: if you remove a slide that defines a term used later, define it on
     the next slide that uses it.
   - If a request breaks these rules or goes beyond what the renderer does (an eighth concept, a fifth
     term in one box, bigger letters), say so in one sentence and offer the nearest change that works.
   - If they say that a slide shows **"Too much text for one slide"**, its text does not fit even in the
     smallest letters that the deck uses. Shorten that slide's text or its Jargon buster, or split the
     concept in two.
   - Repeat Step 5, items 2–4, with the same file names. Then say what changed (one short line per
     change), ask them to reload the page, and ask the question above again.
3. Keep going until they approve.

For several chapters, make one deck per chapter, one after another, with the same steps. Finish the
review of one deck before you start the next.
