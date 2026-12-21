# The lab spec: fields and files

You write `<name>.labs.json`, and the lab files beside it. `scripts/labs.py` checks them and writes the lab
sheet and the solutions file. Code lives in real files that the spec lists, never inside JSON strings.

```json
{
  "book": {"title": "…", "chapter_title": "…", "chapter_number": 4, "source": "path, URL or 'paper book'"},
  "status": "proposed",
  "reader_context": "What the reader does, if they told you",
  "setup": {"language": "Python 3.11 or newer", "version_command": "python3 --version",
            "install": "https://www.python.org/downloads/", "found": "Python 3.13.1"},
  "labs": [{
    "id": "lab-01", "concept": "…", "title": "…", "type": "predict-then-run",
    "goal": "What the reader will do, in one sentence",
    "passes_when": "How the reader knows it works",
    "minutes": 15, "evidence": "a verbatim quote from the chapter", "look_up": "section and paragraph",

    "steps": ["…"], "files": ["hit_ratio.py", "prediction.txt", "check.py"],
    "check_command": "python3 check.py", "hints": ["…"],
    "solution": {"explanation": "…", "files": ["prediction.txt"]}
  }],
  "left_out": [{"concept": "…", "reason": "…"}]
}
```

The **plan fields** (`id` to `look_up`) are always required. The **build fields** (`steps` to `solution`) are
required only when `status` is `approved`. A `proposed` spec holds the plan fields only: it is the plan that
the reader sees.

| Field | Rule |
|---|---|
| `status` | `proposed` until the reader approves the plan, then `approved`. `render` and `verify` refuse anything else. |
| `book.general_knowledge` | `true` when you have no chapter text. Then `evidence` is optional. |
| `reader_context`, `setup.install`, `setup.found` | Optional. `setup.found` is what the version command printed on this machine. |
| `id` | `lab-01`, `lab-02`, …: unique, two digits. |
| `type` | One of the five in [lab-types.md](lab-types.md). |
| `goal` | What the reader does. The `plan` command shows it as "What you will do". |
| `passes_when` | How the reader knows it works. Shown as "How you will know it works". |
| `minutes` | A whole number, 1 or more. Warnings: over 60 for one lab, over 120 in total, more than 6 labs. |
| `evidence` | A quote from the chapter, word for word. `check --source` finds a quote that is not in the chapter. |
| `look_up` | The section and paragraph to read again. |
| `steps` | 1–8 short steps. Never solution code. |
| `files` | The files in the starter folder: starter code, tests and the check. Relative paths inside the lab folder. |
| `check_command` | One command, run from the lab folder. No `\|`, `&`, `;`, `<`, `>`, backticks or `$(`: the logic belongs in a check file. |
| `hints` | 1–3 hints, from a way of thinking to a closer look. Never the line to write. |
| `solution.explanation` | Why the solution works, in plain words. |
| `solution.files` | The solution files. Each uses the name of the starter file it replaces. |
| `left_out` | Concepts that got no lab, each with a `reason`. Optional. |

## Where the files live

For a spec called `chapter-labs/<name>.labs.json`:

```
chapter-labs/<name>/starters/lab-01/…     the files in `files`
chapter-labs/<name>/solutions/lab-01/…    the files in `solution.files`
chapter-labs/<name>/lab-01/…              the reader's copy of the starter: `render` makes it, you never touch it
```

`verify` copies the starter folder, lays the solution files over the copy, and runs `check_command` there. Then
it runs the starter alone. It never changes your folders.

## What `check` rejects

- A missing or empty required field, a wrong type, an unknown `type`, or a repeated `id`.
- An `evidence` quote that is not in the chapter text.
- (Approved) a listed file that does not exist, a path that is absolute or uses `..`, or a `check_command`
  with a shell operator.
- (Approved) a solution file that is the same as its starter file.
- (Approved) **a spoiler:** a line of a solution that is not in the starter, and appears in `goal`,
  `passes_when`, `steps` or `hints`. Lines under 12 characters are ignored, except in a `prediction.txt` of a
  `predict-then-run` lab, where every line counts.

## A lab of each type

- **`predict-then-run`:** `files` has the working code, an empty `prediction.txt`, and `check.py`. `check.py`
  stops with a message while `prediction.txt` is empty, then runs the code and compares. `solution.files` is
  `["prediction.txt"]`. Words that the code prints must not appear in `steps` or `hints`.
- **`fill-in-the-gap`:** 1–3 gaps marked `TODO`. The solution file has the same name as the starter file.
- **`debug-the-broken-code`:** exactly one bug, and the tests fail because of it. The goal says what is wrong
  from the user's side ("the old price is still shown"), not where.
- **`small-build`:** an empty module with the names, signatures and docstrings. 4–6 small tests.
- **`refactor`:** the tests pass on the starter and on the solution. Put the checklist ("no function over 10
  lines", "no repeated block") in `steps`.

See [../examples/systems-that-hold-up-ch04.labs.json](../examples/systems-that-hold-up-ch04.labs.json) and the
folder beside it for three complete labs.
