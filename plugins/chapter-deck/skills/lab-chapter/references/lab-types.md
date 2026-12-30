# Lab types and how to choose

Read this before you write the plan. A lab is worth the reader's time only if doing it teaches something
that reading did not.

## Exercises with code

| Type | Use it when the concept… | The starter folder holds | The check | Starter passes? |
|---|---|---|---|---|
| `predict-then-run` | is how code or a tool behaves: order, edge cases, numbers, output | working code, an empty `prediction.txt`, `check.py` | runs the code and compares its output with the prediction. It refuses to run while the prediction is empty, so it never shows the answer first | no |
| `fill-in-the-gap` | is a technique you use in one place | code with 1–3 gaps marked `TODO`, tests | the tests | no |
| `debug-the-broken-code` | is a mistake the chapter warns about | code with one bug that the chapter explains, tests that show it | the tests | no |
| `small-build` | joins several ideas, or is a design to build | an empty module with the names to fill in, tests | the tests | no |
| `refactor` | is a principle about structure: names, size, coupling, repetition | working but messy code, tests that pass | the tests, plus a checklist in the steps | yes |

## Guided labs, written labs and the capstone

| Type | Use it when | The starter folder holds | How the reader knows |
|---|---|---|---|
| `guided-demo` | the mode is `guided` or `both`, and the concept shows itself when a value changes | working code; the changes are in `experiments` | the output shows what the sheet says |
| `worked-example` | the same, for a chapter with nothing to run | a finished example, step by step, with the reason for each step | they can say why each step is there |
| `apply-to-a-case` | the concept is a judgement or a method, and there is nothing to run | `worksheet.md` with a case and questions | the `self_check` list, then the model answer |
| `find-the-mistake` | the chapter warns about a mistake in thinking or planning | `worksheet.md` with a text that has one clear mistake | the same |
| `capstone` | the reader wants one project at the end | like `small-build`, or a worksheet for a written project | the tests, or the `self_check` list |

## How to choose

- **The mode decides the shape.** `exercise`: 3–6 exercises. `guided`: 3–6 guided labs. `both`: 2–4 pairs, each a guided
  lab and then an exercise on the same concept in a new situation. All of them take about 60–90 minutes in total.
- **The capstone** comes last and adds 30–60 minutes. It uses every concept that has a lab, in one small project that is
  new to the reader. If one concept doesn't fit, choose another project.

- **Rank the concepts by how much doing helps.** First, code that you can run. Then a technique with a
  clear result. Last, a trade-off with no single answer. A concept with nothing to run (history, motivation,
  opinion, a judgement call) gets no lab. Put it in `left_out` with the reason: the lab sheet sends the reader
  to `practice-chapter` for it.
- **3–6 labs, about 60–90 minutes in total,** unless the reader asks for something else. At most one
  `small-build`, because it is the longest type. Mix the types when the concepts allow it. Keep the
  chapter's order.
- **A chapter with nothing to run** gets written labs. Choose concepts that the reader can use on a case, not facts to
  remember: `practice-chapter` is better for those.
- **The task is a new situation, not the chapter's own example,** like the new-situation questions of a
  `practice-chapter` quiz. But it needs nothing that the chapter doesn't teach.
- **Checks give the same result every time:** no clock, no network, no random numbers without a fixed seed.
- **Language:** the chapter's own language and version. For a chapter without code, the reader's language,
  or Python if you don't know it. Say which one in the plan, so the reader can change it. A check uses only
  the runtime and the framework that the reader chose, with no other packages, unless the chapter is about that package.

## Weak labs

| Weak lab | Why | Better |
|---|---|---|
| "Implement a cache." | Too big to check | "Build a cache of fixed size that removes the least recently used entry", with 5–6 small tests |
| A starter whose tests already pass | The check proves nothing | A starter with one bug, so that a test fails until the reader fixes it (except `refactor`) |
| "Run it and see what happens." | There is no prediction to compare | Ask for a number first, and compare it with the output |
| A hint that names the function to call | It gives the answer away | A hint that asks a question: "What happens to the copy in the cache when the price changes?" |
| A guided change that only prints another number | The reader sees nothing about the idea | A change that crosses a limit: one entry more than the cache can hold |
| An exercise that is the demo with other names | The reader copies the demo | Another situation, where the idea is needed in another way |
| "What do you think about caching?" | There is no way to check the answer | A case with facts, and a self-check question that sends the reader back to them |
| A bug that is only a typo | It tests attention, not the chapter | A bug that the chapter explains, such as a stale copy that is never removed |
| A lab on a general language feature | It practises Python, not the chapter | A lab on an idea that the author argues for |
