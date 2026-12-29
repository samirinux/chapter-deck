# Card spec reference

The renderer (`scripts/render_cards.py`) reads one JSON object per chapter. Unknown fields are ignored.
Strings are plain text. Only `**bold**` and `*italic*` are interpreted; everything else, including
`<` and `&`, is escaped (the same as in `deck-schema.md`).

```jsonc
{
  "theme": "dark | light, optional (default dark; the --theme flag overrides it)",
  "book": {
    "title": "string, required",
    "author": "string, optional",
    "chapter_number": "string or number, optional (\"4\", \"IV\", 4)",
    "chapter_title": "string, required",
    "source": "string, required: the path of the chapter text, a URL, or \"paper book\""
  },
  "cards": [                            // required, 1+ (about 30 at most)
    {
      "expression": "string, required: the dictionary (base) form",
      "type": "phrasal verb | idiom",   // required, exact (case is ignored)
      "meaning": "string, required: one simple sentence",
      "in_chapter": "string, required: verbatim from the chapter, about 25 words at most, expression in **bold**",
      "example": "string, required: a new simple sentence, expression in **bold**",
      "note": "string, optional: grammar or usage note"
    }
  ]
}
```

## The page

- The cards are in this order: phrasal verbs first, then idioms, each in the order of the spec.
- Each card has a front (the type and the expression) and a back (the expression, its meaning, the
  sentence from the chapter, the example and the note, if any).
- Turn a card with Space, Enter or a click. ← → (or PageUp and PageDown) move between cards and always
  show the front. Home and End go to the first and last card. **T** switches the theme, and **P** prints.
- The address `#3` opens card 3, and the address follows the card as the reader moves.
- Print, and a page without JavaScript, show both sides of every card.

## Validator messages

- `error:`: the spec can't be rendered (a missing or empty field, a wrong type, an unknown `type`, or with
  `--source`, an `in_chapter` that is not in the chapter). Exit code 1, nothing is written.
- `warning:`: it renders, but it breaks a content rule (a duplicate expression, more than about 30 cards,
  a long quote, a long meaning or example, or with `--source`, an `example` copied from the chapter).
  Exit code 0.
- Exit code 2: the spec or the `--source` file can't be read.
- Without `--source`, the `ok:` line says that the quotes were not checked. With it, every `in_chapter`
  is compared with the chapter, ignoring case, line breaks, Markdown marks, curly quotes and a hyphen at a
  line end. An `.html`, `.htm`, `.xhtml` or `.docx` file is read as its words, without the markup.
