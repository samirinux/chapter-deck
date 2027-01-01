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
  "cards": [                            // required, 1+ (about 30 of each type at most)
    {                                   // a phrasal verb, an idiom or a definition
      "expression": "string, required: the dictionary (base) form, or the technical term",
      "type": "phrasal verb | idiom | definition",   // required, exact (case is ignored)
      "meaning": "string, required: one simple sentence",
      "in_chapter": "string, required: verbatim from the chapter, about 25 words at most, expression in **bold**",
      "example": "string, required for a phrasal verb and an idiom, optional for a definition: a new simple sentence, expression in **bold**",
      "note": "string, optional: grammar or usage note"
    },
    {                                   // a fact
      "type": "fact",
      "question": "string, required: one question with one right answer",
      "answer": "string, required: a few words or one sentence",
      "in_chapter": "string, required: verbatim from the chapter, about 25 words at most, the words that answer in **bold**",
      "note": "string, optional"
    }
  ]
}
```

| `type` | Front | Back | `example` |
|---|---|---|---|
| `phrasal verb`, `idiom` | `expression` | `meaning` | required |
| `definition` | `expression` (the term) | `meaning` | optional |
| `fact` | `question` | `answer` | not used |

One spec can hold several types. A spec made before version 0.11.1, with only phrasal verbs and idioms, needs no change.

## The page

- The cards are in this order: phrasal verbs, idioms, definitions, facts. Each type is in the order of the spec.
- Each card has a front (the type, and the expression or the question) and a back (the front again, the
  meaning or the answer, the sentence from the chapter, and the example and the note, if any).
- A page with two or more types has filter buttons, such as `All (23)` and `Idioms (9)`. A button shows one
  type, and the counter then counts within that type. The reader stays on the same card if it has the chosen
  type. Otherwise the first card of the type opens.
- Turn a card with Space, Enter or a click. ← → (or PageUp and PageDown) move between cards and always
  show the front. Home and End go to the first and last card. **T** switches the theme, and **P** prints.
- The address `#3` opens card 3, and the address follows the card as the reader moves. The number is the
  card's place on the whole page, also when a filter is on.
- Print shows both sides of every card, or only of the chosen type when a filter is on. A page without
  JavaScript has no filter buttons and shows both sides of every card.

## Validator messages

- `error:`: the spec can't be rendered (a missing or empty field, a wrong type, an unknown `type`, or with
  `--source`, an `in_chapter` that is not in the chapter). Exit code 1, nothing is written.
- `warning:`: it renders, but it breaks a content rule (a duplicate expression or question, more than
  about 30 cards of one type, a long quote, a long meaning, example, question or answer, or with `--source`, an `example` copied from the chapter).
  Exit code 0.
- Exit code 2: the spec or the `--source` file can't be read.
- The `ok:` line counts the cards of each type that the page has.
- Without `--source`, the `ok:` line says that the quotes were not checked. With it, every `in_chapter`
  is compared with the chapter, ignoring case, line breaks, Markdown marks, curly quotes and a hyphen at a
  line end. An `.html`, `.htm`, `.xhtml` or `.docx` file is read as its words, without the markup.
