#!/usr/bin/env python3
"""Render a quiz spec (JSON) of a chapter into one self-contained HTML page of True/False, multiple-choice and "Select all that apply" questions.

Usage:
    python3 render_quiz.py quiz.json                    # writes quiz.html beside it
    python3 render_quiz.py quiz.json -o quiz.html
    python3 render_quiz.py quiz.json --check --source chapter.md   # validate, and check the quotes

Python 3.11+, standard library only. The page has no script and makes no network requests: HTML and CSS
show the feedback and count the score, so it also works in a phone's file viewer that runs no JavaScript.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sys
import zipfile
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

TRUE_FALSE, CHOICE, SELECTION = "true-false", "multiple-choice", "multiple-selection"
TYPES = (TRUE_FALSE, CHOICE, SELECTION)
# "Select all that apply". With fewer than 4 options a guess is too easy.
MIN_RIGHT, MIN_WRONG = 2, 1
MIN_OPTIONS, MAX_OPTIONS = 4, 6
THEMES = ("dark", "light")
DEFAULT_THEME = "dark"
MIN_QUESTIONS, MAX_QUESTIONS = 10, 20
# A larger share than this of one type, or of True or False, lets the reader guess.
DOMINANT = 0.7
# At least this share of the questions should use an idea in a situation that the chapter doesn't describe.
NEW_SHARE = 0.2


@dataclass
class Report:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


# --------------------------------------------------------------------------- validation


def _req_str(obj: dict[str, Any], key: str, path: str, report: Report) -> str:
    value = obj.get(key)
    if not isinstance(value, str) or not value.strip():
        report.errors.append(f"{path}.{key}: required non-empty string")
        return ""
    return value.strip()


def _opt_str(obj: dict[str, Any], key: str, path: str, report: Report) -> str:
    value = obj.get(key)
    if value is None:
        return ""
    if not isinstance(value, str):
        report.errors.append(f"{path}.{key}: must be a string if present")
        return ""
    return value.strip()


def _opt_bool(obj: dict[str, Any], key: str, path: str, report: Report) -> bool:
    value = obj.get(key, False)
    if not isinstance(value, bool):
        report.errors.append(f"{path}.{key}: must be true or false (JSON, no quotes) if present")
        return False
    return value


def _same(text: str) -> str:
    """Two texts that read the same to the reader."""
    return " ".join(text.split()).casefold()


# A tag in this set ends a line of text. Any other tag may sit inside a sentence, or even inside a word.
BLOCK_TAGS = frozenset("address article aside blockquote body br caption dd div dl dt figcaption figure footer "
                       "h1 h2 h3 h4 h5 h6 header hr li main nav ol p pre section summary table td th title tr ul".split())


class PageText(HTMLParser):
    """The text of an HTML page, with entities decoded and scripts and styles left out."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.hidden += 1
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.hidden = max(0, self.hidden - 1)
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def source_text(path: Path) -> str:
    """The words of a chapter file: HTML and Word files lose their markup. Raises OSError or ValueError.

    The same in all three checking scripts: a test keeps them equal.
    """
    kind = path.suffix.lower()
    if kind == ".docx":
        try:
            with zipfile.ZipFile(path) as archive:
                root = ElementTree.fromstring(archive.read("word/document.xml"))
        except (zipfile.BadZipFile, KeyError, ElementTree.ParseError) as e:
            raise ValueError(f"not a Word document: {e}") from e
        marks = {"p": "\n", "br": "\n", "cr": "\n", "tab": " ", "noBreakHyphen": "-"}
        parts = []
        for element in root.iter():
            name = element.tag.rsplit("}", 1)[-1]
            parts.append((element.text or "") if name == "t" else marks.get(name, ""))
        return "".join(parts)
    text = path.read_text("utf-8")
    if kind not in (".html", ".htm", ".xhtml"):
        return text
    page = PageText()
    page.feed(text)
    page.close()
    return "".join(page.parts)


def flatten(text: str) -> str:
    """Remove differences that come from layout, not from wording. Same in all three scripts: a test keeps them equal."""
    for old, new in (("\u2018", "'"), ("\u2019", "'"), ("\u201c", '"'), ("\u201d", '"'),
                     ("\u00ad", ""), ("\u2013", "-"), ("\u2014", "-")):
        text = text.replace(old, new)
    text = re.sub(r"-\s*", "", text)     # a hyphen may belong to the word or to a line end
    text = re.sub(r"[*_`]", "", text)    # Markdown emphasis
    return " ".join(text.split()).casefold()


def _texts(value: Any, least: int) -> list[str] | None:
    """The list with each text trimmed, or None if it is not a list of `least` or more non-empty strings."""
    if isinstance(value, list) and len(value) >= least and all(isinstance(t, str) and t.strip() for t in value):
        return [t.strip() for t in value]
    return None


def _question(q: dict[str, Any], path: str, general: bool, haystack: str | None, report: Report) -> dict[str, Any]:
    kind = _req_str(q, "type", path, report).lower()
    if kind and kind not in TYPES:
        report.errors.append(f"{path}.type: must be one of {', '.join(TYPES)} (got {kind!r})")
    out: dict[str, Any] = {"type": kind}
    for key in ("concept", "question", "explanation", "look_up"):
        out[key] = _req_str(q, key, path, report)

    answer, wrong = q.get("answer"), q.get("wrong")
    if kind == TRUE_FALSE:
        if not isinstance(answer, bool):
            report.errors.append(f"{path}.answer: must be true or false (JSON, no quotes)")
        if "wrong" in q:
            report.errors.append(f"{path}.wrong: a true-false question takes no wrong options")
        out["answer"] = answer
    elif kind == CHOICE:
        out["answer"] = _req_str(q, "answer", path, report)
        if (isinstance(wrong, list) and 2 <= len(wrong) <= 3
                and all(isinstance(w, str) and w.strip() for w in wrong)):
            out["wrong"] = [w.strip() for w in wrong]
            texts = [_same(t) for t in [out["answer"], *out["wrong"]] if t]
            if len(texts) != len(set(texts)):
                report.errors.append(f"{path}: the same option is there twice")
        else:
            report.errors.append(f"{path}.wrong: a list of 2 or 3 non-empty strings")
            out["wrong"] = []
    elif kind == SELECTION:
        for key, least in (("answer", MIN_RIGHT), ("wrong", MIN_WRONG)):
            texts = _texts(q.get(key), least)
            if texts is None:
                report.errors.append(f"{path}.{key}: a list of {least} or more non-empty strings")
            out[key] = texts or []
        if out["answer"] and out["wrong"]:
            options = [_same(t) for t in [*out["answer"], *out["wrong"]]]
            if not MIN_OPTIONS <= len(options) <= MAX_OPTIONS:
                report.errors.append(f"{path}: {MIN_OPTIONS} to {MAX_OPTIONS} options in all (got {len(options)})")
            if len(options) != len(set(options)):
                report.errors.append(f"{path}: the same option is there twice")

    out["new_situation"] = _opt_bool(q, "new_situation", path, report)

    evidence = _opt_str(q, "evidence", path, report) if general else _req_str(q, "evidence", path, report)
    if evidence:
        flat = flatten(evidence)
        if not flat:
            report.errors.append(f"{path}.evidence: has no words")
        elif haystack is not None and flat not in haystack:
            report.errors.append(f"{path}.evidence: not in the source: {evidence[:60]!r}")
    out["evidence"] = evidence
    return out


def _right(q: dict[str, Any]) -> list[str]:
    """The right options of a multiple-choice or multiple-selection question."""
    return q["answer"] if q["type"] == SELECTION else [q["answer"]]


def _quality(questions: list[dict[str, Any]], report: Report) -> None:
    """Warnings about the quiz as a whole: ways in which a reader could pass without knowing the chapter."""
    total = len(questions)
    if not total:
        return
    if not MIN_QUESTIONS <= total <= MAX_QUESTIONS:
        report.warnings.append(f"questions: {total} questions; aim for {MIN_QUESTIONS} to {MAX_QUESTIONS}")

    for kind in TYPES:
        if sum(q["type"] == kind for q in questions) / total > DOMINANT:
            report.warnings.append(f"questions: most questions are {kind}; mix the types")

    answers = [q["answer"] for q in questions if q["type"] == TRUE_FALSE and isinstance(q["answer"], bool)]
    for value in (True, False):
        if len(answers) >= 3 and answers.count(value) / len(answers) > DOMINANT:
            report.warnings.append(f"questions: most true-or-false answers are {value}; balance True and False")

    ideas: dict[str, list[str]] = {}
    for q in questions:
        if q["concept"]:
            ideas.setdefault(_same(q["concept"]), []).append(q["concept"])
    for names in ideas.values():
        if len(names) == 1:
            report.warnings.append(f"questions: only one question on {names[0]!r}; ask about each idea twice or more")

    if sum(q["new_situation"] for q in questions) / total < NEW_SHARE:
        report.warnings.append("questions: few questions use a new situation; apply more ideas to one")

    # Each type on its own too: together, good questions of one type would hide the guessable ones of the other.
    for kinds in ((CHOICE,), (SELECTION,), (CHOICE, SELECTION)):
        choices = [q for q in questions if q["type"] in kinds and q["answer"] and q["wrong"]]
        longest = sum(min(map(len, _right(q))) > max(map(len, q["wrong"])) for q in choices)
        if len(choices) >= 3 and longest * 2 > len(choices):
            report.warnings.append("questions: the right option is usually the longest; make the wrong ones as full")
            break

    numbers = [len(q["answer"]) for q in questions if q["type"] == SELECTION and q["answer"]]
    if len(numbers) >= 3 and len(set(numbers)) == 1:
        report.warnings.append("questions: every multiple-selection question has the same number of right answers; "
                               "vary it")


def validate(spec: Any, source: str | None = None) -> tuple[dict[str, Any], Report]:
    """Return a normalised copy of the spec plus errors and warnings. With `source`, quotes are checked against it."""
    report = Report()
    if not isinstance(spec, dict):
        report.errors.append("root: must be a JSON object")
        return {}, report

    book_in = spec.get("book")
    if not isinstance(book_in, dict):
        report.errors.append("book: required object")
        book_in = {}
    number = book_in.get("chapter_number")
    book = {
        "title": _req_str(book_in, "title", "book", report),
        "author": _opt_str(book_in, "author", "book", report),
        "chapter_number": str(number) if isinstance(number, (int, float)) else _opt_str(book_in, "chapter_number", "book", report),
        "chapter_title": _req_str(book_in, "chapter_title", "book", report),
        "source": _req_str(book_in, "source", "book", report),
        "general_knowledge": _opt_bool(book_in, "general_knowledge", "book", report),
    }

    questions_in = spec.get("questions")
    if not isinstance(questions_in, list) or not questions_in:
        report.errors.append("questions: required non-empty list")
        questions_in = []

    questions: list[dict[str, Any]] = []
    seen: set[str] = set()
    haystack = flatten(source) if source is not None else None
    for i, q in enumerate(questions_in):
        path = f"questions[{i}]"
        if not isinstance(q, dict):
            report.errors.append(f"{path}: must be an object")
            continue
        entry = _question(q, path, book["general_knowledge"], haystack, report)
        if entry["question"]:
            if _same(entry["question"]) in seen:
                report.warnings.append(f"{path}: this question is asked twice")
            seen.add(_same(entry["question"]))
        questions.append(entry)
    _quality(questions, report)

    theme = _opt_str(spec, "theme", "root", report).lower()
    if theme and theme not in THEMES:
        report.errors.append(f"theme: must be one of {', '.join(THEMES)} (got {theme!r})")

    return {"theme": theme or None, "book": book, "questions": questions}, report


# --------------------------------------------------------------------------- rendering


def esc(text: str) -> str:
    return html.escape(text, quote=True)


def inline(text: str) -> str:
    """Escape text and allow a tiny, safe subset of emphasis: **bold** and *italic*."""
    out = esc(text)
    out = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", out)
    out = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", out)
    return out


def ordered_options(q: dict[str, Any]) -> list[tuple[str, bool]]:
    """The options as (text, is it right). True comes before False. The others are mixed by a hash of their
    words, so a page that is made again looks the same, and a changed question leaves the others alone."""
    if q["type"] == TRUE_FALSE:
        return [("True", q["answer"] is True), ("False", q["answer"] is False)]
    options = [*((a, True) for a in _right(q)), *((w, False) for w in q["wrong"])]
    return sorted(options, key=lambda o: hashlib.sha256(f"{q['question']}\0{o[0]}".encode()).digest())


def render_question(n: int, total: int, q: dict[str, Any]) -> str:
    many = q["type"] == SELECTION
    # Each option is a radio group of its own. In one group, the arrow keys would change the first answer.
    box = "checkbox" if many else "radio"
    options = ""
    for i, (text, right) in enumerate(ordered_options(q)):
        slip = f'<span class="slip">{"You missed it" if right else "You ticked it"}</span>' if many else ""
        options += (
            f'<label class="opt {"right" if right else "wrong"}"><input type="{box}" name="q{n}{chr(ord("a") + i)}">'
            f'<span>{inline(text)}</span><span class="mark">{"Right answer" if right else "Not right"}</span>'
            f'{slip}</label>\n')
    result = ""
    if many:
        # A reader can't turn a radio button off, so it locks the question.
        options += f'<label class="check"><input type="radio" name="q{n}z"><span>Check</span></label>\n'
        result = ('<p class="result"><span class="ok">This counts as right.</span><span class="no">This counts as '
                  'wrong. You need every right answer, and nothing else.</span></p>')
    prompt = {TRUE_FALSE: "True or false? ", SELECTION: "Select all that apply. "}.get(q["type"], "")
    quote = f'<p class="quote"><b>In the chapter:</b> \u201c{inline(q["evidence"])}\u201d</p>' if q["evidence"] else ""
    return (
        f'<fieldset class="q{" multi" if many else ""}" id="q{n}">'
        f'<legend>{n} of {total}. {prompt}{inline(q["question"])}</legend>\n'
        f"{options}"
        f'<div role="status"><div class="why">{result}<p>{inline(q["explanation"])}</p>{quote}'
        f'<p><b>Look up:</b> {inline(q["look_up"])}</p></div></div></fieldset>'
    )


def render(spec: dict[str, Any], theme: str | None = None) -> str:
    """Render the page. Theme precedence: argument, then spec["theme"], then DEFAULT_THEME."""
    theme = theme or spec.get("theme") or DEFAULT_THEME
    if theme not in THEMES:
        raise ValueError(f"unknown theme {theme!r}; expected one of {THEMES}")
    book, questions = spec["book"], spec["questions"]
    label = f"Chapter {book['chapter_number']}" if book["chapter_number"] else "Chapter"
    doc_title = f"{book['title']} \u2014 {label}: {book['chapter_title']}"
    note = ('<p class="note">These answers were not checked against your book.</p>'
            if book["general_knowledge"] else "")
    parts = {
        "THEME": theme,
        "TITLE": esc(doc_title),
        "KICKER": esc(book["title"]),
        "HEADING": f"{esc(label)}: {esc(book['chapter_title'])}",
        "NOTE": note,
        "COUNT": str(len(questions)),
        "QUESTIONS": "\n".join(render_question(n, len(questions), q) for n, q in enumerate(questions, start=1)),
    }
    # In one pass, so that text of the book that looks like a placeholder stays as it is.
    return re.sub(r"\{\{([A-Z]+)\}\}", lambda m: parts[m.group(1)], TEMPLATE)


TEMPLATE = """<!DOCTYPE html>
<html lang="en" data-theme="{{THEME}}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{{TITLE}}</title>
<style>
:root{
  --stage:#eceef2; --paper:#fbf8f2; --card:#ffffff; --ink:#1d2433; --muted:#5b6475; --line:#d9dde6;
  --accent:#1f6f78; --right:#1a7f4b; --wrong:#b3352b;
  color-scheme:light;
}
:root[data-theme="dark"]:not(:has(#theme:checked)),:root[data-theme="light"]:has(#theme:checked){
  --stage:#07090d; --paper:#121722; --card:#1a2030; --ink:#e7ebf2; --muted:#98a2b3; --line:#3a4458;
  --accent:#5cc2cc; --right:#5fd39a; --wrong:#ff9a8f;
  color-scheme:dark;
}
*{box-sizing:border-box}
body{margin:0;background:var(--stage);color:var(--ink);font-family:"Segoe UI",system-ui,-apple-system,"Helvetica Neue",Arial,sans-serif;font-size:16px;line-height:1.5;padding:20px 14px 60px;overflow-wrap:anywhere}
header,main{max-width:720px;margin:0 auto}
.kicker{margin:0;text-transform:uppercase;letter-spacing:.1em;font-weight:700;color:var(--accent)}
h1{font-family:Georgia,"Times New Roman",serif;font-size:26px;line-height:1.2;margin:4px 0 0}
.note{margin:10px 0 0;color:var(--muted)}
header label{display:none;align-items:center;gap:10px;min-height:48px;margin:6px 0 10px;cursor:pointer}
#quiz{counter-reset:right wrong left {{COUNT}}}
.q{border:1px solid var(--line);border-radius:10px;background:var(--card);margin:0 0 20px;padding:16px;min-width:0}
.q legend{float:left;width:100%;padding:0;margin:0 0 12px;font-size:18px;font-weight:600}
.q legend+*{clear:both}
.opt{display:flex;gap:10px;align-items:center;min-height:48px;padding:10px 12px;margin:0 0 8px;border:2px solid var(--line);border-radius:8px;cursor:pointer}
input{flex:none;width:20px;height:20px;margin:0;accent-color:var(--accent)}
.opt:has(:focus-visible){outline:3px solid var(--accent);outline-offset:2px}
.mark{display:none;flex:none;margin-left:auto;font-weight:700}
.why{display:none;margin-top:12px;padding:12px 14px;border-radius:8px;background:var(--paper)}
.why p{margin:0 0 8px}
.why p:last-child{margin:0}
.quote{color:var(--muted);font-style:italic}
.quote b{font-style:normal;color:var(--ink)}
/* After a choice: show the answer, and lock the question for mouse, touch and keyboard. A chosen radio button
   is an answer: an option, or Check. A tick alone is not. */
.q:has([type=radio]:checked) .why{display:block}
.q:has([type=radio]:checked) .opt{pointer-events:none;cursor:default}
.q:has([type=radio]:checked) input:not(:checked){visibility:hidden}
.q:has([type=radio]:checked) .right{border-color:var(--right)}
.q:has([type=radio]:checked) .right .mark{display:inline;color:var(--right)}
.q:has([type=radio]:checked) .wrong:has(input:checked){border-color:var(--wrong)}
.q:has([type=radio]:checked) .wrong:has(input:checked) .mark{display:inline;color:var(--wrong)}
.right [type=radio]:checked{counter-increment:right left -1}
.wrong [type=radio]:checked{counter-increment:wrong left -1}
/* Select all that apply. Check looks like a button, with a radio button under it. With nothing ticked it is grey,
   and can't be reached. */
.check{position:relative;display:flex;align-items:center;justify-content:center;min-height:48px;border:2px solid var(--accent);border-radius:8px;font-weight:700;color:var(--accent);cursor:pointer}
.check input{position:absolute;opacity:0}
.check:has(:focus-visible){outline:3px solid var(--accent);outline-offset:2px}
.multi:not(:has([type=checkbox]:checked)) .check,.multi:has([type=radio]:checked) .check{border-color:var(--line);color:var(--muted);pointer-events:none;cursor:default}
.multi:not(:has([type=checkbox]:checked)) .check input{visibility:hidden}
.slip,.ok,.no{display:none}
.result{font-weight:700}
/* After Check, the tick boxes go, so the keyboard can't reach them. A drawn tick shows what was ticked. */
.multi:has([type=radio]:checked) [type=checkbox]{display:none}
.multi:has([type=radio]:checked) .opt{display:grid;grid-template-columns:20px 1fr;gap:2px 10px}
.multi:has([type=radio]:checked) .opt::before{content:""}
.multi:has([type=radio]:checked) .opt:has(:checked)::before{content:"\u2713";font-weight:700;text-align:center}
.multi .mark,.multi .slip{grid-column:2;margin:0}
.multi:has([type=radio]:checked) .wrong .mark{display:inline;color:var(--muted)}
.multi:has([type=radio]:checked) .right:not(:has(:checked)) .slip,.multi:has([type=radio]:checked) .wrong:has(:checked) .slip{display:inline;color:var(--wrong);font-weight:700}
.multi:has([type=radio]:checked) .ok{display:inline;color:var(--right)}
.multi:has(.right input:not(:checked),.wrong input:checked) .ok{display:none}
.multi:has(.right input:not(:checked),.wrong input:checked) .no{display:inline;color:var(--wrong)}
/* Count on the question: paper hides Check, and CSS doesn't count an element with display:none. */
.multi:has([type=radio]:checked){counter-increment:right left -1}
.multi:has([type=radio]:checked):has(.right input:not(:checked),.wrong input:checked){counter-increment:wrong left -1}
#score{border:1px solid var(--line);border-radius:10px;background:var(--card);padding:16px;font-size:18px}
#score p{margin:0 0 12px}
.n-right::after{content:counter(right)}
.n-wrong::after{content:counter(wrong)}
.n-left::after{content:counter(left)}
button{font:inherit;min-height:48px;padding:8px 18px;border:1px solid var(--line);border-radius:8px;background:var(--paper);color:var(--ink);cursor:pointer}
input:focus-visible,button:focus-visible{outline:3px solid var(--accent);outline-offset:2px}
/* The quiz works with :has only. A browser without it gets a message, and no quiz or colour switch. */
.old{color:var(--wrong);font-weight:700}
#quiz{display:none}
@supports selector(:has(a)){#quiz{display:block}header label{display:inline-flex}.old{display:none}}
@media print{
  :root,:root[data-theme]{--stage:#fff!important;--paper:#fff!important;--card:#fff!important;--ink:#000!important;--muted:#333!important}
  body{padding:0}
  button,header label,.check{display:none}
  .q{break-inside:avoid}
  *{-webkit-print-color-adjust:exact;print-color-adjust:exact}
}
</style>
</head>
<body>
<header>
<p class="kicker">{{KICKER}}</p>
<h1>{{HEADING}}</h1>
{{NOTE}}
<label><input type="checkbox" id="theme" autocomplete="off"> Switch colours</label>
</header>
<main>
<p class="old">This browser is too old for the quiz. Update it, or open the page in a newer one.</p>
<form id="quiz" autocomplete="off">
{{QUESTIONS}}
<section id="score" aria-label="Your score">
<p>Right: <b class="n-right"></b> of {{COUNT}}. Wrong: <b class="n-wrong"></b>. Not answered: <b class="n-left"></b>.</p>
<button type="reset">Start again</button>
</section>
</form>
</main>
</body>
</html>
"""


# --------------------------------------------------------------------------- CLI


def default_output(spec: Path) -> Path:
    if spec.name.endswith(".quiz.json"):
        return spec.with_name(spec.name[: -len(".quiz.json")] + ".html")
    return spec.with_suffix(".html")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("spec", type=Path, help="quiz spec JSON file")
    ap.add_argument("-o", "--output", type=Path, help="output HTML path (default: the spec's name with .html)")
    ap.add_argument("--check", action="store_true", help="validate only; do not write HTML")
    ap.add_argument("--source", type=Path, help="the chapter file (Markdown, text, HTML or Word): every evidence quote must be in it")
    ap.add_argument(
        "--theme",
        choices=THEMES,
        help=f'colour theme (default: the spec\'s "theme" field, else {DEFAULT_THEME}); the page has a switch',
    )
    args = ap.parse_args(argv)

    try:
        raw = json.loads(args.spec.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        print(f"error: cannot read {args.spec}: {exc}", file=sys.stderr)
        return 2
    source = None
    if args.source is not None:
        try:
            source = source_text(args.source)
        except (OSError, ValueError) as exc:
            print(f"error: cannot read {args.source}: {exc}", file=sys.stderr)
            return 2

    spec, report = validate(raw, source)
    for w in report.warnings:
        print(f"warning: {w}", file=sys.stderr)
    if report.errors:
        for e in report.errors:
            print(f"error: {e}", file=sys.stderr)
        return 1
    if args.check:
        counts = {kind: sum(1 for q in spec["questions"] if q["type"] == kind) for kind in TYPES}
        quotes = "quotes checked against the source" if source is not None else "quotes NOT checked (no --source)"
        print(f"ok: {len(spec['questions'])} questions ({counts[TRUE_FALSE]} true/false, "
              f"{counts[CHOICE]} multiple choice, {counts[SELECTION]} select all that apply); {quotes}")
        return 0

    out = args.output or default_output(args.spec)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(spec, args.theme), encoding="utf-8")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
