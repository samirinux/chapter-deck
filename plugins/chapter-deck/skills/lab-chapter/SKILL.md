---
name: lab-chapter
description: Make hands-on labs for a book chapter, so the reader learns by doing and not only by reading. Asks first what the reader wants (guided labs, exercises or both; plain files, pytest, Jupyter notebooks or Docker Compose; a capstone project or not), then proposes a plan and waits for the reader to approve or change it. After approval it writes the labs, with code to run or to finish, a check the reader runs, hints, and solutions in separate files, and proves that every check works. A chapter without code gets written exercises with a self-check list and a model answer. Use when the user asks for labs, guided demos, hands-on, coding or written exercises, a capstone project, or practice by doing for a chapter (PDF, EPUB, Markdown, text, HTML or Word file, web page URL, pasted text, or a paper book), or wants to change labs that this skill made. For a quiz on the chapter's ideas, use practice-chapter. For slides or a summary, use summarize-chapter.
argument-hint: "<path-or-URL-of-book-or-chapter> [chapter number or title]"
---

# Hands-on labs for a book chapter

Reading about code is not the same as writing it. A lab makes the reader **do** the idea: predict what
code will print, fix a bug that the chapter warns about, or build a small piece. The reader runs a check
and sees if it works. You propose the labs, the reader decides, and then you build them.

The reader is an intelligent adult **whose first language is not English**. Use short sentences and
common words. Explain a technical term the first time it appears, unless the lab is about that term. Grade the
idea and never the English. Let the reader write to you in any language you know.

## Files

In every command below, replace `LABS` with the full path of `scripts/labs.py` in this skill's base
directory. Files live in `chapter-labs/` in the current directory, unless the user names another place:

```
chapter-labs/
  <book-slug>-ch<NN>.labs.json              the spec: you write it
  <book-slug>-ch<NN>.lab.md                 the lab sheet, no solutions: `render` writes it
  <book-slug>-ch<NN>.solutions.md           the solutions: `render` writes it
  <book-slug>-ch<NN>/starters/lab-01/…      starter files and the check: you write them
  <book-slug>-ch<NN>/solutions/lab-01/…     solution files, with the names of the starter files they replace
  <book-slug>-ch<NN>/lab-01/…               the reader's copy of the starter: `render` makes it
```

Never write or change the two `.md` files by hand. Change the spec or the lab files, then run `render` again.

**The `lab-NN/` folders belong to the reader.** Never write, change, delete or run anything in them. `check` and
`verify` read only `starters/` and `solutions/`.

## Choose where to start

| The user | Do this |
|---|---|
| Names a chapter with no spec yet | Step 1 |
| Names a chapter whose spec is `proposed` | Paste `python3 LABS plan <spec>` into your reply, then ask (Step 2). Don't make a new plan. |
| Approves the plan, or asks to change it | The answers in Step 2 |
| Asks to change labs that are already built | Edit the spec and the files in `starters/` and `solutions/`, then Step 4 again. Keep the ids of the other labs. |
| Is stuck on a lab | "When the reader is stuck" |

## Step 1: Read the chapter and decide

Read the whole chapter. The "Inputs" section of
[../summarize-chapter/SKILL.md](../summarize-chapter/SKILL.md) has a table that says how to read each
kind of source, including URLs. Use only that table: the rest is about slide decks. For a paper book,
ask for photos or pasted text. If the reader can't give any, write the plan from general knowledge, set
`book.general_knowledge` to `true`, leave out `evidence`, and say that the quotes are not checked.

Find the language and version that the chapter uses. If the chapter has code ideas but no code, use the reader's
language, or Python if you don't know it. Run the version command (for example `python3 --version`) to see if it is
installed. Never install anything.

**If the chapter has nothing to run** (no code, commands or tools, and no idea that a small program would show), the
labs are written exercises: the framework is `written`. Say so in one sentence.

### Ask what the reader wants

Read [references/frameworks.md](references/frameworks.md), and see which tools work here:

```bash
python3 LABS tools --folder chapter-labs
```

Then ask **one round** of questions, and only what the reader hasn't said yet. Use the AskUserQuestion tool. If you
don't have it, ask in your reply. Put your recommendation first:

1. **Mode:** `guided` (code that is ready: run it, change it, see what happens), `exercise` (a task with a check), or
   `both` (for each concept a guided lab, then an exercise in a new situation).
2. **Framework:** only the ones that fit the chapter. Say which ones are not ready on this machine, and give the
   install command that `tools` printed. The reader installs it, not you. Skip this question for a chapter with
   nothing to run.
3. **A capstone or not:** one last project that uses the concepts together. It adds 30–60 minutes.

If you asked in your reply, **end your turn** there, and write no files. If the reader doesn't care, use exercises in
plain files, with no capstone.

## Step 2: Propose a plan, then stop

Read [references/lab-types.md](references/lab-types.md). Write the spec with `"status": "proposed"` and
only the plan fields, using [references/lab-schema.md](references/lab-schema.md) for the names. Set `mode` and
`setup.framework` to what the reader chose. For Docker, list every image in `setup.images`: the reader's approval of the
plan is also the approval to download and run them. Then:

```bash
python3 LABS check <spec> --source <chapter text file>
python3 LABS plan <spec>
```

`--source` takes the chapter's own file if it is Markdown, text, HTML, Word (`.docx`) or the XHTML of an
EPUB chapter: the script reads the words and leaves out the markup, so quote the words as they read. For a
PDF, photos or pasted text, save the text to a temporary file and use that.

Fix every error and warning in `check`. Then **paste the output of `plan` into your reply**, word for word:
the reader may not see tool output, and this way the plan in the chat is the saved one. At most one short
sentence goes before it. Then ask one question: does the reader approve it, or what should change (drop or
add a lab, another type, another language or framework, less time)? That question is the last thing in your reply.
**End your turn.** Before approval, write no starter code, check, solution or lab sheet.

The one exception: if the reader's first message already says not to wait ("just make them"), that is the approval.
Ask nothing, also not the questions of Step 1: make exercises in plain files with no capstone (or written exercises, if
there is nothing to run), unless they said something else. Paste the plan, set `"status": "approved"`, and go on to
Step 3 in the same turn. Never choose Docker this way: it needs a plan that the reader has seen.

When the reader answers:

- **Approved:** set `"status": "approved"`, then Step 3.
- **A change:** edit the plan only, run `check`, show `plan` again, and ask again. Repeat until it is approved.
- **A change and "go ahead":** make the change, set `"status": "approved"`, then Step 3.
- **A change that breaks the rules** (9 labs, a lab with no way to check it): say why in one sentence, and
  offer the nearest change that works.

## Step 3: Build the labs

Read [references/lab-schema.md](references/lab-schema.md) the first time, and the example that is nearest to the plan:

| The plan has | Example |
|---|---|
| Exercises | [systems-that-hold-up-ch04.labs.json](examples/systems-that-hold-up-ch04.labs.json) |
| Guided labs, pairs or a capstone | [systems-that-hold-up-ch04-pairs.labs.json](examples/systems-that-hold-up-ch04-pairs.labs.json) |
| Written exercises | [systems-that-hold-up-ch04-written.labs.json](examples/systems-that-hold-up-ch04-written.labs.json) |

For pytest, Jupyter or Docker, follow [references/frameworks.md](references/frameworks.md) too. For each exercise and
for the capstone, in this order:

1. **The check first.** It must give the same result every time: no clock, no network, no random numbers
   without a fixed seed. Use only the runtime and the framework that the reader chose.
2. **The solution.** The smallest code that passes the check.
3. **The starter, made from the solution:** gaps marked `TODO` (`fill-in-the-gap`), one bug
   (`debug-the-broken-code`), an empty module (`small-build`), messy code (`refactor`), or an empty
   `prediction.txt` (`predict-then-run`). A `capstone` starts like a `small-build`.
4. **The text:** `steps`, `hints`, and the `solution.explanation`. Steps never hold solution code. They say what
   to do, not what to notice: no "watch out for the key that is stored twice". A hint points to a way of thinking,
   not to the line to write. Even the last hint never states the cause of a bug, the tricky case of a prediction or
   the answer. It sends the reader to a method ("make a table of each entry and its age"), a test message, or the
   chapter.

**A guided lab** (`guided-demo`) has no solution. Write code that runs as it is, then 1–4 `experiments`: a small change, the
text that the reader will `see`, and `why`. Choose changes that show the concept, such as a limit, an edge case or a
trade-off. A change that breaks the code is fine if the error teaches the idea.

**A pair** (`both`) has the same `concept` twice. The exercise is a new situation: it must not be the demo with other names.

**A written lab** has a worksheet instead of code: a case, or a text with one mistake (`apply-to-a-case`,
`find-the-mistake`). `self_check` has questions that the reader can ask about their own answer, and that don't give the
answer away. The solution is a model answer in the same worksheet. The guided form is a `worked-example`: a finished
example, step by step, with the reason for each step.

Every lab quotes the chapter word for word in `evidence` and says where to read again in `look_up`.

## Step 4: Check, render and verify

```bash
python3 LABS check <spec> --source <chapter text file>
python3 LABS verify <spec>
python3 LABS render <spec>
```

Fix every error, and every warning unless you have a clear reason to keep it. `check` also finds a solution
that leaks into a goal, step or hint. `verify` runs each check with the solution (it must pass) and with
the starter (it must fail; for `refactor` it must pass), on temporary copies. For a guided lab it makes each change
and looks for the text in `see`. Fix and repeat until `verify` prints `ok`. Written labs have nothing to run, so it says
`not run`: read each model answer against its `self_check` list yourself.

If it exits with code 3, a tool is missing or doesn't work here. Tell the reader that the labs were not tested on this
machine, and give them the install command that it printed. For Docker, `verify` can take many minutes the first time,
because it downloads images: run it in the background, or with a long time limit. If `verify` or `render` refuses a
setting, change the Compose file. Never look for a way around the refusal. An image that is not in the approved plan is a
change of the plan: ask the reader first.

For Docker, `render` also exits with code 3 if Docker Compose is missing or older than 2.30: the settings can't be
checked, so it writes nothing. Tell the reader that there is no lab sheet yet, give them the message that it printed, and
run `render` again after they install or update Docker. Never write the lab sheet yourself, and never give them a command
that runs these labs.

Run `render` last: it copies each starter to the reader's `lab-NN/`, but never replaces a folder that is already
there. If you changed a starter after that, run `render <spec> --fresh lab-NN` for that lab only. It gives the
reader a new copy and keeps their old folder as `lab-NN-old/`: tell them so.

Then review your own work: does each lab practise the concept that the plan gave it? Is the task a new
situation and not the chapter's own example? Does the capstone
really need every concept in its list? Is there any answer in the lab sheet? Fix what you find.

## Step 5: Hand over

Say, in short:

- the path of the lab sheet (`chapter-labs/<name>.lab.md`);
- the setup, in one line, with the install command if the reader doesn't have the tool yet;
- how to start lab 1: open a terminal in `chapter-labs/`, follow the steps in the lab sheet, then run the check. Copy
  the command from the lab sheet, exactly, in a code block. For a written lab, give the path of the first worksheet;
- not to open the solutions file before trying each lab;
- the total time, and the concepts left out, with `/chapter-deck:practice-chapter` for a quiz on them.

Give away nothing about a lab: name it by its title only. Don't describe its bug, its traps or what to look for.
End with one line that offers changes.

## When the reader is stuck

Give the next hint they haven't seen. If that isn't enough, send them to the `look_up` passage and ask
them to read only that part. Show the solution only when they ask for it after trying. The reader runs the
checks: never run the reader's own code.
