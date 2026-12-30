# The lab spec: fields and files

You write `<name>.labs.json`, and the lab files beside it. `scripts/labs.py` checks them and writes the lab
sheet and the solutions file. Code lives in real files that the spec lists, never inside JSON strings.

```json
{
  "book": {"title": "…", "chapter_title": "…", "chapter_number": 4, "source": "path, URL or 'paper book'"},
  "status": "proposed", "mode": "exercise",
  "reader_context": "What the reader does, if they told you",
  "setup": {"language": "Python 3.11 or newer", "version_command": "python3 --version",
            "install": "https://www.python.org/downloads/", "found": "Python 3.13.1",
            "framework": "plain"},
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
| `mode` | `guided`, `exercise` or `both`. Without it, the labs are exercises. With `both`, each concept has a guided lab and then an exercise with the same `concept`. |
| `setup.framework` | `plain` (the default), `pytest`, `jupyter`, `docker` or `written`. See [frameworks.md](frameworks.md). With `written`, leave out `setup.language` and `setup.version_command`. |
| `setup.images` | Only for `docker`: every image that the labs download, also the ones in a Dockerfile. |
| `reader_context`, `setup.install`, `setup.found` | Optional. `setup.found` is what the version command printed on this machine. |
| `id` | `lab-01`, `lab-02`, …: unique, two digits. |
| `type` | One of the types in [lab-types.md](lab-types.md). |
| `goal` | What the reader does. The `plan` command shows it as "What you will do". |
| `passes_when` | How the reader knows it works. Shown as "How you will know it works". |
| `minutes` | A whole number, 1 or more. Warnings: over 60 for one lab, over 120 in total, more than 6 labs or 4 pairs. The capstone doesn't count for the last two. |
| `evidence` | A quote from the chapter, word for word. `check --source` finds a quote that is not in the chapter. |
| `look_up` | The section and paragraph to read again. |
| `steps` | 1–8 short steps. Never solution code. |
| `files` | The files in the starter folder: starter code, tests and the check. Relative paths inside the lab folder. |
| `concepts` | Only for a `capstone`: the `concept` of every other lab. |
| `experiments` | Only for a `guided-demo`: 1–4 changes, each with `file`, `from`, `to`, `see` and `why`. |
| `self_check` | Only for written labs: questions that the reader asks about their own answer. |
| `check_command` | Only for `plain`: the script sets it for the other frameworks. One command, on one line, that starts with a program, run from the lab folder. No `\|`, `&`, `;`, `<`, `>`, backticks or `$(`: the logic belongs in a check file. |
| `hints` | 1–3 hints, from a way of thinking to a closer look. Never the line to write. Optional for guided labs. |
| `solution.explanation` | Why the solution works, in plain words. A guided lab has no `solution`. |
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

## The changes of a guided lab

```json
"experiments": [{"file": "ttl_demo.py", "from": "TTL = 60", "to": "TTL = 20",
                 "see": "second 30: 12 from the database", "why": "The entry is thrown away after 20 seconds, …"}]
```

- `from` is in the file exactly once. In a notebook, it is inside one code cell.
- `see` is in the output after the change, and not before it. Choose a whole line, not a single number.
- Each change starts again from the original file.
- The sheet shows `from` and `to`. It hides `see` and `why` until the reader opens them.

## What `check` rejects

- A missing or empty required field, a wrong type, an unknown `type`, or a repeated `id`.
- A `mode` whose labs don't fit it: an exercise in `guided`, or a concept without its pair in `both`.
- A capstone that is not the last lab, or that leaves out a concept.
- An `evidence` quote that is not in the chapter text.
- (Approved) a listed file that does not exist, a path that is absolute or uses `..`, or a `check_command`
  with a shell operator, a line break, an open quote or a variable in front.
- (Approved) a change whose `from` is missing, is in the file more than once, or is the same as `to`.
- (Approved) a notebook with saved outputs, or a Compose file that breaks a rule in [frameworks.md](frameworks.md).
- (Approved) in a Docker lab, a link or a `.env` file.
- (Approved) a solution file that is the same as its starter file.
- (Approved) **a spoiler:** a line of a solution that is not in the starter, and appears in `goal`,
  `passes_when`, `steps`, `hints` or `self_check`. Lines under 12 characters are ignored, except in a `prediction.txt` of a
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

[../examples/systems-that-hold-up-ch04-pairs.labs.json](../examples/systems-that-hold-up-ch04-pairs.labs.json) has two
pairs and a capstone, and
[../examples/systems-that-hold-up-ch04-written.labs.json](../examples/systems-that-hold-up-ch04-written.labs.json) has
three written labs.
