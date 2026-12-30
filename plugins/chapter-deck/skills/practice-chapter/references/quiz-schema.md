# Quiz spec format

One JSON file per chapter: `chapter-practice/<book-slug>-ch<NN>.quiz.json`.
`scripts/render_quiz.py --check` enforces the rules marked **error**, and warns about the others.

```json
{
  "theme": "dark",
  "book": {"title": "…", "author": "…", "chapter_number": 4, "chapter_title": "…",
           "source": "path, URL or 'paper book'"},
  "questions": [
    {"type": "true-false", "concept": "hit ratio", "question": "…", "answer": false,
     "explanation": "…", "evidence": "…", "look_up": "…"},
    {"type": "multiple-choice", "concept": "hit ratio", "question": "…", "answer": "…",
     "wrong": ["…", "…"], "explanation": "…", "evidence": "…", "look_up": "…", "new_situation": true},
    {"type": "multiple-selection", "concept": "hit ratio", "question": "…", "answer": ["…", "…"],
     "wrong": ["…", "…"], "explanation": "…", "evidence": "…", "look_up": "…"}
  ]
}
```

## Top level

| Field | Rule |
|---|---|
| `theme` | Optional: `dark` (default) or `light`. The page also has a colour switch. |
| `book` | `title`, `chapter_title` and `source` are required. `author` and `chapter_number` are optional. |
| `questions` | 10–20, in the order the chapter teaches the ideas. The page keeps this order. |

Set `book`.`general_knowledge` to `true` only if you have no chapter text. Then `evidence` is optional,
and the page says that its answers were not checked against the book.

## Questions

| Field | Rule |
|---|---|
| `type` | `true-false`, `multiple-choice` or `multiple-selection` ("Select all that apply"). **error** |
| `concept` | A short name of the idea that the question tests. Write it the same way each time, and ask about each idea twice or more. **error** if missing |
| `question` | For `true-false`, one statement that is clearly true or clearly false. For `multiple-choice` and `multiple-selection`, one question. Under about 40 words. **error** if missing |
| `answer` | `true-false`: `true` or `false`, without quotes. `multiple-choice`: the right option, as text. `multiple-selection`: a list of 2 or more right options. **error** |
| `wrong` | A list. `multiple-choice`: 2 or 3 wrong options. `multiple-selection`: 1 or more, with 4 to 6 options in all. Not for `true-false`. No two options of a question read the same. **error** |
| `explanation` | 1–2 short sentences that say why, shown after the reader chooses. **error** if missing |
| `evidence` | A **verbatim** extract, max about 30 words, that supports the answer. **error** if it isn't in `--source` |
| `look_up` | The smallest place to read again: page and paragraph, or section. **error** if missing |
| `new_situation` | `true` if the question uses the idea in a situation that the chapter doesn't describe. |

The script sets the order of the options. `true-false` always shows True, then False.

In a `multiple-selection` question, the page says "Select all that apply". The reader ticks options and taps
**Check**, and gets the point only if the ticks match `answer` exactly. Don't write the number of right answers
in the question. `explanation` and `evidence` cover all the right answers.

Text may use `**bold**` and `*italic*`. All other markup is shown as written.

## The warnings

| Warning | Why it matters |
|---|---|
| Fewer than 10 or more than 20 questions | Too few don't cover a chapter; too many don't get finished. |
| Most questions are one type | True/False checks claims, multiple choice checks a choice, and select all checks every option. Mix them. |
| Most true-or-false answers are True, or False | The reader can guess. |
| Only one question on an idea | One lucky guess then looks like knowledge. |
| Few questions use a new situation | The quiz tests memory of the page, not the use of the idea. |
| The right option is usually the longest | The reader can pick it without knowing. In a `multiple-selection` question, this means that every right answer is longer than every wrong one. |
| 3 or more `multiple-selection` questions, all with the same number of right answers | The reader can guess how many to tick. |
| The same question is asked twice | |

## Good and weak questions

| Weak | Why | Better |
|---|---|---|
| "The author writes about cache size." (True/False) | Tests the book, not the idea | "A bigger cache always has a higher hit ratio." |
| "A cache is never wrong." | "never" and "always" give the answer away | "A time limit on each entry stops all old data." |
| "Which is best?" with one silly option | The reader removes it and guesses | Wrong options that someone who half understood would choose |
| "Which two tools stop old data?" | Says how many to tick | "Which of these stop old data?" |
| "Which pattern is cache-aside?" | A word match | "A site stores only what readers ask for. Which pattern is this?" |

All questions are on one page. One question must not answer another one, and the words of a question
must not give away its own answer.
