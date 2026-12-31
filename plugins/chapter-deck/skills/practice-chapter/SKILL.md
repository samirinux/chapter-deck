---
name: practice-chapter
description: Turn one book chapter into an offline quiz page of True/False, multiple-choice and "Select all that apply" questions, for readers whose first language is not English. The reader answers and sees if it is right, why, the sentence in the chapter that shows it, and where to read again, with a score at the end. The result is one self-contained HTML page that works on a phone, without a network. Use when the user wants to learn, study, remember, practise or be quizzed or tested on a chapter or book they are reading (PDF, EPUB, Markdown, text, HTML or Word file, web page URL, pasted text, or a paper book), says they read something but forget it, asks for flashcards or study questions about the ideas in their reading, or asks to change a quiz this skill made. For slides or a summary of a chapter, use summarize-chapter. For flash cards of a chapter's phrasal verbs and idioms, use flashcard-chapter. For hands-on labs or written exercises, use lab-chapter.
argument-hint: "<path-or-URL-of-book-or-chapter> [chapter number or title]"
---

# A quiz page of a book chapter

You produce **one self-contained HTML quiz page per chapter**. You write the questions as a JSON spec,
and the bundled script checks it and renders the page. Never hand-write the HTML. The reader does the
quiz alone, without you and without a network, so don't ask the questions in the chat.

Reading a page again makes it feel familiar, and that feeling is easy to mistake for knowledge. A
question makes the reader find out. So don't summarise the chapter, list its main ideas, or give away
an answer in your replies.

The reader is an intelligent adult **whose first language is not English**. Use short sentences and
common words. Explain a technical term if the question needs it but isn't testing it.

## Files

In every command below, replace `QUIZ` with the full path of `scripts/render_quiz.py` in this skill's
base directory. Files live in `chapter-practice/` in the current directory, unless the user names another place:

- `<book-slug>-ch<NN>.quiz.json`: the questions. You write it.
- `<book-slug>-ch<NN>.html`: the page. Only the script writes it.

If the chapter already has a quiz, give the path of its page. Don't write it again unless the user asks.

## Read the chapter

Read the whole chapter. The "Inputs" section of [../summarize-chapter/SKILL.md](../summarize-chapter/SKILL.md)
has a table that says how to read each kind of source, including URLs. Use only that table: the rest is
about slide decks.

For a paper book, ask for photos or pasted text. If the reader can't give any, write the quiz from
general knowledge, set `book.general_knowledge` to `true`, leave out `evidence`, and tell the reader
that the answers aren't checked against their book. The page says so too.

## Step 1: Write the questions

1. **Choose 3–7 ideas**: things the author argues for or explains, not section titles. Cover the whole
   chapter, and put the ideas in the order the chapter teaches them.
2. **Write 10–20 questions**, at least 2 on each idea, following
   [references/quiz-schema.md](references/quiz-schema.md). Read it and
   [examples/sample-quiz.json](examples/sample-quiz.json) the first time.
   - **Mix the three types**: `true-false`, `multiple-choice` and `multiple-selection` ("Select all that
     apply"). About 1 question in 4 is `multiple-selection`. About as many statements should be false as true.
   - **Wrong options must be plausible**: the mistake of someone who half understood. Make them as long
     and as exact as the right ones.
   - **In a `multiple-selection` question**, the reader has to judge every option. Vary the number of right
     answers, and never write it in the question ("Which two…"). One passage of the chapter supports all the
     right answers, because the page shows one quote.
   - **Use ideas in new situations**, ones the chapter doesn't describe, in at least 1 question of 5. Set
     `new_situation` to `true` there. If you know the reader's work or life, set the situation there.
   - **One question must not answer another**: they are all on one page.

## Step 2: Check and render

1. Write the spec to `chapter-practice/<book-slug>-ch<NN>.quiz.json`.
2. Check it: `python3 QUIZ <spec>.quiz.json --check --source <chapter file>`. This confirms that every
   `evidence` quote is really in the chapter. Give it a Markdown, text, HTML or Word (`.docx`) chapter as
   the file itself, and the XHTML file of an EPUB chapter: the script reads the words and leaves out the
   markup, so quote the words as they read. For a PDF, photos or pasted text, save the text to a temporary
   file and use that. For a URL, run the quote check in
   [../summarize-chapter/references/web-pages.md](../summarize-chapter/references/web-pages.md) while the
   tab is still open, and leave out `--source`. Fix every `error`. Treat `warning`s as fixes too, unless
   you have a clear reason to keep them.
3. Read each question once more against the chapter. The script can't tell if an answer is right. Is each
   statement clearly true or clearly false? In a `multiple-choice` question, is exactly one option right? In a
   `multiple-selection` question, is every option in `answer` right, and every option in `wrong` clearly wrong?
4. Render: `python3 QUIZ <spec>.quiz.json`. It writes the `.html` beside the spec. The page uses the
   **dark** theme by default. For a light page, add `--theme light`, or set `"theme": "light"` in the spec.

## Step 3: Hand over

Tell the reader the path of the page, the number of questions, and how to use it:

- Open it in a browser. For a phone, send the `.html` file to the phone (email, AirDrop or a chat) and
  open it there. It needs no network. If a tap does nothing in the phone's file preview, open the file
  in a browser.
- Answer with the book closed. The first answer is final. In "Select all that apply", tick the options and
  tap **Check**: the answer is final after **Check**, and counts only if every tick is right and none is
  missing. The score is at the bottom, and "Start again" clears it.
- The page saves nothing: the answers may be gone when it is closed.

The spec and the page hold the answers, so tell the reader not to open the `.json` file. End with one
line that offers changes.

If the reader hasn't read the chapter yet, say that they can try the quiz first: a wrong guess still
helps the right answer stay later.

## Change a quiz

Edit the spec, never the HTML. Change only what the reader asked for, follow Step 1 for anything new, and
repeat Step 2 with the same file names. Then say what changed, one short line per change, without giving
away the new answers, and ask the reader to reload the page. If the reader says that an answer is wrong
and the chapter supports them, say so and fix it.

## Old chat sessions

Before version 0.8.0, this skill asked questions in the chat and brought them back on later days. It
saved `.bank.json` and `.progress.json` files in `chapter-practice/`. **Don't delete them**, and don't
change them. If the reader asks for a review, what is due, or their progress, or if you find these files
for the chapter, say once that reviews have ended, and offer a quiz page of that chapter.
