# Problem bank format

One JSON file per chapter: `chapter-practice/<book-slug>-ch<NN>.bank.json`.
`scripts/practice.py check` enforces the rules marked **error**.

```json
{
  "book": {"title": "…", "chapter_title": "…", "chapter_number": 4, "source": "path, URL or 'paper book'"},
  "reader_context": "What the reader does, if they told you",
  "big_idea": "One sentence: what the whole chapter teaches",
  "concepts": [{"id": "hit-ratio", "title": "…", "claim": "…", "look_up": "…"}],
  "problems": [{"id": "p01", "concept": "hit-ratio", "kind": "recall", "question": "…", "hint": "…",
                "must_have": ["…"], "evidence": "…", "look_up": "…"}]
}
```

## Book

`title`, `chapter_title` and `source` are required. Set `general_knowledge: true` only if you have
no chapter text. Then `evidence` is optional.

## Concepts (3–7)

`id` is a short slug. `title` is 2–7 words. `claim` is one sentence that says what the author claims, not
"This section discusses…". `look_up` is the page or section heading.

Put the concepts in the order to practise them. New problems come two concepts at a time.

## Problems

| Field | Rule |
|---|---|
| `id` | Unique, and never changed or reused: the reader's history is stored under it. **error** |
| `concept` | A concept `id`. Leave it out for `free recall`. **error** |
| `kind` | `free recall` (exactly 1), `recall`, `explain` or `apply`. Every concept needs all of the last three. **error** |
| `question` | One question, under about 50 words, clear without the book open. Not answerable with yes or no. |
| `hint` | Points to a way of thinking. It doesn't contain the answer. |
| `must_have` | 1–4 short ideas that a correct answer contains. For `free recall`, the chapter's main ideas. For `apply`, describe what good reasoning contains, so that different solutions can pass. |
| `evidence` | A **verbatim** extract, max about 40 words, that supports the key. **error** if it isn't in `--source` |
| `look_up` | The smallest place that repairs a wrong answer: page and paragraph, or section and paragraph. |
| `first_due` | Optional, `YYYY-MM-DD`. Hides a new problem until that day. `status` counts it only after it has been asked. |

## Good and weak questions

| Weak | Why | Better |
|---|---|---|
| "What does the author say about cache size?" | Tests the book, not the idea | "Your cache is full and large, but the site is still slow. What do you measure first, and why?" |
| "Is invalidation precise?" | A guess is right half the time | "Why is invalidation more exact than a time limit, but easier to get wrong?" |
| "Explain how random TTLs stop a thundering herd." | Gives away the answer to another problem | "Every entry expires at 01:00 and the site stops. What happened, and what would you change?" |
| "Apply caching to your work." | Too open to grade | A short situation with numbers or a choice to defend |

One question must not answer another one: the reader sees them in the same session.

## Review dates

The script sets them. An unaided correct answer moves the next review further away: 1, 3, 7, 16,
35, then 90 days. `partial` goes one step back and returns the next day. `missed` starts again from
the beginning. A second try on the same day is saved, but doesn't move the date: a correct one shows
short-term memory only, and a wrong one doesn't move the problem back twice. `record --replace`
replaces the last saved answer, to correct a wrong grade, and works out the date again.
