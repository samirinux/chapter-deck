# Deck spec reference

The renderer (`scripts/render_deck.py`) reads one JSON object. Unknown fields are ignored.
Strings are plain text. Only `**bold**` and `*italic*` are interpreted; everything else, including
`<` and `&`, is escaped.

```jsonc
{
  "theme": "dark | light, optional (default dark; the --theme flag overrides it)",
  "book": {
    "title": "string, required",
    "author": "string, optional",
    "chapter_number": "string or number, optional (\"4\", \"IV\", 4)",
    "chapter_title": "string, required",
    "pages": "string, optional, e.g. \"pp. 87–112\""
  },
  "big_idea": "string, required: one sentence",
  "concepts": [                         // required, 1+: one for each main idea, no upper limit
    {
      "title": "string, required",
      "summary": "string, required: one-sentence claim",
      "points": ["string", "..."],      // required, 1+ (aim for 2–5, each < ~170 chars)
      "example": "string, optional: from the chapter only",
      "why_it_matters": "string, optional",
      "source": "string, optional: page/section reference",
      "jargon": [                       // optional; max 4 recommended
        {
          "term": "string, required",
          "definition": "string, required (< ~200 chars)",
          "analogy": "string, optional: shown after \"Think of it like:\""
        }
      ]
    }
  ],
  "connections": {                      // optional
    "title": "string, optional (default: How the ideas connect)",
    "points": ["string", "..."]         // required if connections is present (2–5; up to 7)
  },
  "takeaways": ["string", "..."],       // required, 1+ (aim for 3–5; up to 7)
  "chapter_concepts": [                 // optional: every idea of the chapter, checked, never shown
    {
      "concept": "string, required: the idea's name",
      "section": "string, optional: where the chapter has it",
      "covered_by": "string, optional: exact words from a concept slide"
    }
  ]
}
```

Write more than 5 connections or takeaways only when the deck has more than 10 concepts.

## Concept coverage

`chapter_concepts` is the list of ideas made while reading the chapter. For each entry, the script
looks for its `covered_by` words, or for its `concept` name if there is no `covered_by`, in the
concept slides: title, summary, points, and Jargon buster terms and definitions. One of these texts must
hold all the words. Case, extra spaces and `**` / `*` don't matter. Only whole words count, and a
hyphenated word is one word: `live` does not match `time-to-live`. Takeaways, connections, `example`,
`why_it_matters` and analogies don't count.

An entry that isn't found gets a `warning:`. With a list, the `ok:` line of `--check` says how many
entries are covered, e.g. `ok: 12 concepts, 20 jargon terms, 15 of 15 listed concepts covered`. The
script can't tell if the list itself is complete.

```jsonc
"chapter_concepts": [
  { "concept": "Eviction policy" },
  { "concept": "Why size is a bad measure", "section": "Hits and misses",
    "covered_by": "A large cache full of data nobody asks for" }
]
```

## Themes

`dark` (default) and `light` share one layout and differ only in colour. They are set with
`--theme` or the spec's `theme` field. In the browser, **T** switches between them, and print/PDF
uses whichever is on screen. Use `light` for decks that will be printed on paper.

## Text size

A slide is always laid out at 1280 × 720, and then scaled to the window. If the main text or the Jargon buster is too full, the deck makes the text of that part smaller until it fits. It stops at 16px for
the summary and the points (normally 22px and 20px), and at 13px for all other sentences. If the main text
still does not fit, for example under a title of two lines, the title alone gets smaller, down to 25px
(normally 38px). The footer keeps its size.

If the text still does not fit, the slide shows "Too much text for one slide: some of it is hidden. Ask Claude
to shorten it.", on screen and in print. On screen, the full part scrolls. In print, its end is cut off.

## Slide order produced

1. Title: book, chapter number and title, author, pages.
2. Big idea and a numbered roadmap of the concepts. It holds 10 titles. With more concepts, "Main
   concepts (continued)" slides follow, with up to 14 titles each.
3. One slide per concept. Main text on the left, **Jargon buster** box on the right (full width
   when the concept has no jargon). The first use of each jargon term in the slide text is
   underlined.
4. Connections (if present).
5. Key takeaways.


## Validator messages

- `error:` the spec can't be rendered (missing required field, wrong type, unknown `type`).
  Exit code 1.
- `warning:` it renders, but it probably crowds a slide or breaks a content rule (too many points
  or terms, more than 7 connections or takeaways, over-long text, a term defined twice, a listed
  concept that no slide covers).
  Exit code 0. A warning that ends in `does not fit` means that the slide will hide some text: more than
  1,300 characters of main text beside a Jargon buster (1,800 without one), or more than 700 in the box.
- `note:` information, nothing to fix. Exit code 0. A deck made before version 0.7.0 that has an `appendix` gets one: its phrasal verbs and idioms are no longer shown, and the field stays in the spec.

## Older decks

A deck made before version 0.7.0 has an `appendix` list of phrasal verbs and idioms. The renderer no longer shows it, and it prints a `note:` instead of an error, so the deck still renders. Leave the field in the spec. To make flash cards of those expressions, use `/chapter-deck:flashcard-chapter`.
