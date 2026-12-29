# Lab types and how to choose

Read this before you write the plan. A lab is worth the reader's time only if doing it teaches something
that reading did not.

## The five types

| Type | Use it when the concept… | The starter folder holds | The check | Starter passes? |
|---|---|---|---|---|
| `predict-then-run` | is how code or a tool behaves: order, edge cases, numbers, output | working code, an empty `prediction.txt`, `check.py` | runs the code and compares its output with the prediction. It refuses to run while the prediction is empty, so it never shows the answer first | no |
| `fill-in-the-gap` | is a technique you use in one place | code with 1–3 gaps marked `TODO`, tests | the tests | no |
| `debug-the-broken-code` | is a mistake the chapter warns about | code with one bug that the chapter explains, tests that show it | the tests | no |
| `small-build` | joins several ideas, or is a design to build | an empty module with the names to fill in, tests | the tests | no |
| `refactor` | is a principle about structure: names, size, coupling, repetition | working but messy code, tests that pass | the tests, plus a checklist in the steps | yes |

## How to choose

- **Rank the concepts by how much doing helps.** First, code that you can run. Then a technique with a
  clear result. Last, a trade-off with no single answer. A concept with nothing to run (history, motivation,
  opinion, a judgement call) gets no lab. Put it in `left_out` with the reason: the lab sheet sends the reader
  to `practice-chapter` for it.
- **3–6 labs, about 60–90 minutes in total,** unless the reader asks for something else. At most one
  `small-build`, because it is the longest type. Mix the types when the concepts allow it. Keep the
  chapter's order.
- **The task is a new situation, not the chapter's own example,** like the new-situation questions of a
  `practice-chapter` quiz. But it needs nothing that the chapter doesn't teach.
- **Checks give the same result every time:** no clock, no network, no random numbers without a fixed seed.
- **Language:** the chapter's own language and version. For a chapter without code, the reader's language,
  or Python if you don't know it. Say which one in the plan, so the reader can change it. A check uses only
  the runtime and its standard test tool, with no packages to install, unless the chapter is about that package.

## Weak labs

| Weak lab | Why | Better |
|---|---|---|
| "Implement a cache." | Too big to check | "Build a cache of fixed size that removes the least recently used entry", with 5–6 small tests |
| A starter whose tests already pass | The check proves nothing | A starter with one bug, so that a test fails until the reader fixes it (except `refactor`) |
| "Run it and see what happens." | There is no prediction to compare | Ask for a number first, and compare it with the output |
| A hint that names the function to call | It gives the answer away | A hint that asks a question: "What happens to the copy in the cache when the price changes?" |
| A bug that is only a typo | It tests attention, not the chapter | A bug that the chapter explains, such as a stale copy that is never removed |
| A lab on a general language feature | It practises Python, not the chapter | A lab on an idea that the author argues for |
