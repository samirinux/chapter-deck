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
  "concepts": [                         // required, 1+ (aim for 3–7)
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
    "points": ["string", "..."]         // required if connections is present
  },
  "takeaways": ["string", "..."],       // required, 1+
  "appendix": [                         // required (may be [] but warns)
    {
      "expression": "string, required: base form",
      "type": "phrasal verb | idiom",   // required, exact
      "meaning": "string, required",
      "in_chapter": "string, optional: verbatim quote from the chapter",
      "example": "string, required: new simple sentence",
      "note": "string, optional: grammar/usage note"
    }
  ]
}
```

## Themes

`dark` (default) and `light` share one layout and differ only in colour. They are set with
`--theme` or the spec's `theme` field. In the browser, **T** switches between them, and print/PDF
uses whichever is on screen. Use `light` for decks that will be printed on paper.

## Text size

A slide is always laid out at 1280 × 720, and then scaled to the window. If the main text, the Jargon buster or
an appendix card is too full, the deck makes the text of that part smaller until it fits. It stops at 16px for
the summary and the points (normally 22px and 20px), and at 13px for all other sentences. The footer keeps
its size.

If the text still does not fit, the slide shows "Too much text for one slide: some of it is hidden. Ask Claude
to shorten it.", on screen and in print. On screen, the full part scrolls. In print, its end is cut off.

## Slide order produced

1. Title: book, chapter number and title, author, pages.
2. Big idea and a numbered roadmap of the concepts.
3. One slide per concept. Main text on the left, **Jargon buster** box on the right (full width
   when the concept has no jargon). The first use of each jargon term in the slide text is
   underlined.
4. Connections (if present).
5. Key takeaways.
6. Appendix intro: what phrasal verbs and idioms are, plus an index of all expressions.
7. Appendix: phrasal verbs, then idioms, 4 cards per slide.

## Validator messages

- `error:` the spec can't be rendered (missing required field, wrong type, unknown `type`).
  Exit code 1.
- `warning:` it renders, but it probably crowds a slide or breaks a content rule (too many points
  or terms, over-long text, a term defined twice, a duplicate appendix entry, an empty appendix).
  Exit code 0. A warning that ends in `does not fit` means that the slide will hide some text: more than
  1,300 characters of main text beside a Jargon buster (1,800 without one), or more than 700 in the box.
