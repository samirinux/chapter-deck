#!/usr/bin/env python3
"""Check a chapter's problem bank, pick problems, and record answers with spaced review.

Claude writes <name>.bank.json. This script alone writes <name>.progress.json beside it,
so a corrected bank never loses the reader's history. Python 3.11+, standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import zipfile
from datetime import date, timedelta
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree

KINDS = ("recall", "explain", "apply")
FREE = "free recall"
# Days until the next review after 1, 2, 3, ... unaided correct answers in a row.
INTERVALS = (1, 3, 7, 16, 35, 90)
# Correct without help on this many different days, for every kind, makes a concept "owned".
OWNED_BOX = 2
YES_NO = re.compile(r"(is|are|was|were|do|does|did|can|could|should|will|would|has|have)\b", re.I)
OPEN = re.compile(r"\b(why|how|what|which|explain|describe)\b", re.I)


class PracticeError(Exception):
    """A problem to show to the user without a traceback."""


# ---------- checking a bank ----------

def is_text(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def is_date(value) -> bool:
    try:
        date.fromisoformat(value)
    except (TypeError, ValueError):
        return False
    return True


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
    """Remove differences that come from layout, not from wording."""
    for old, new in (("\u2018", "'"), ("\u2019", "'"), ("\u201c", '"'), ("\u201d", '"'),
                     ("\u00ad", ""), ("\u2013", "-"), ("\u2014", "-")):
        text = text.replace(old, new)
    text = re.sub(r"-\s*", "", text)     # a hyphen may belong to the word or to a line end
    text = re.sub(r"[*_`]", "", text)    # Markdown emphasis
    return " ".join(text.split()).casefold()


def check(bank, source: str | None = None) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(bank, dict):
        return ["the bank must be a JSON object"], warnings

    def need(obj: dict, key: str, where: str) -> None:
        if not is_text(obj.get(key)):
            errors.append(f"{where}{key} is missing or empty")

    def items(key: str) -> list[dict]:
        value = bank.get(key)
        if not isinstance(value, list) or not value:
            errors.append(f"{key} must be a list with at least 1 entry")
            return []
        for i, entry in enumerate(value):
            if not isinstance(entry, dict):
                errors.append(f"{key}[{i}] must be an object")
        return [entry if isinstance(entry, dict) else {} for entry in value]

    book = bank.get("book") if isinstance(bank.get("book"), dict) else {}
    for key in ("title", "chapter_title", "source"):
        need(book, key, "book.")
    need(bank, "big_idea", "")

    concepts: list[str] = []
    for i, concept in enumerate(items("concepts")):
        for key in ("id", "title", "claim", "look_up"):
            need(concept, key, f"concepts[{i}].")
        if is_text(concept.get("id")):
            if concept["id"] in concepts:
                errors.append(f"concept id '{concept['id']}' is used twice")
            concepts.append(concept["id"])
    if len(concepts) > 7:
        warnings.append(f"{len(concepts)} concepts; merge some, 3-7 is enough for one chapter")

    haystack = flatten(source) if source is not None else None
    seen: set[str] = set()
    covered: set[tuple[str, str]] = set()
    free = 0
    for i, p in enumerate(items("problems")):
        where = f"problems[{i}]."
        for key in ("id", "question", "hint", "look_up"):
            need(p, key, where)
        pid, kind, concept = p.get("id"), p.get("kind"), p.get("concept")
        if is_text(pid):
            if pid in seen:
                errors.append(f"problem id '{pid}' is used twice")
            seen.add(pid)
        if kind == FREE:
            free += 1
        elif kind in KINDS:
            if concept in concepts:
                covered.add((concept, kind))
            else:
                errors.append(f"{where}concept: unknown concept {concept!r}")
        else:
            errors.append(f"{where}kind must be one of: {', '.join((FREE, *KINDS))}")
        keys = p.get("must_have")
        if not isinstance(keys, list) or not keys or not all(is_text(k) for k in keys):
            errors.append(f"{where}must_have must be a list of 1 or more texts")
        elif len(keys) > 4 and kind != FREE:
            warnings.append(f"{where}must_have has {len(keys)} points; split the problem, max 4")
        if "first_due" in p and not is_date(p["first_due"]):
            errors.append(f"{where}first_due must be a date, YYYY-MM-DD")
        question = p.get("question")
        if is_text(question) and YES_NO.match(question.strip()) and not OPEN.search(question):
            warnings.append(f"{where}question can be answered yes/no; ask why or how")
        evidence = p.get("evidence")
        if not is_text(evidence):
            if not book.get("general_knowledge"):
                errors.append(f"{where}evidence is missing or empty")
        elif haystack is not None and flatten(evidence) not in haystack:
            errors.append(f"{where}evidence is not in the source: {evidence[:60]!r}")

    if free != 1:
        errors.append(f"the bank needs exactly 1 free recall problem, not {free}")
    for concept in concepts:
        for kind in KINDS:
            if (concept, kind) not in covered:
                errors.append(f"concept '{concept}' has no {kind} problem")
    return errors, warnings


# ---------- files ----------

def read_json(path: Path):
    try:
        return json.loads(path.read_text("utf-8"))
    except OSError as e:
        raise PracticeError(f"can't read {path}: {e.strerror}") from e
    except ValueError as e:
        raise PracticeError(f"{path} is not valid JSON: {e}") from e


def progress_path(bank_path: Path) -> Path:
    return bank_path.with_name(bank_path.name.removesuffix(".json").removesuffix(".bank") + ".progress.json")


def load(bank_path: Path) -> tuple[dict, dict]:
    bank = read_json(bank_path)
    errors, _ = check(bank)
    if errors:
        raise PracticeError(f"{bank_path} has errors; run 'check' on it. First: {errors[0]}")
    path = progress_path(bank_path)
    progress = read_json(path) if path.exists() else {"problems": {}}
    if not isinstance(progress, dict) or not isinstance(progress.get("problems"), dict):
        raise PracticeError(f"{path} is not a progress file")
    return bank, progress


def save_progress(bank_path: Path, progress: dict) -> None:
    path = progress_path(bank_path)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(progress, ensure_ascii=False, indent=2) + "\n", "utf-8")
    os.replace(tmp, path)


def find_banks(path: Path) -> list[Path]:
    banks = sorted(path.glob("*.bank.json")) if path.is_dir() else [path]
    if not banks:
        raise PracticeError(f"no problem banks (*.bank.json) in {path}")
    return banks


def find_problem(bank: dict, pid: str) -> dict:
    for p in bank["problems"]:
        if p["id"] == pid:
            return p
    raise PracticeError(f"no problem '{pid}' in this bank")


def chapter_name(bank: dict) -> str:
    return f"{bank['book']['title']}: {bank['book']['chapter_title']}"


# ---------- schedule ----------

def due_date(p: dict, progress: dict) -> str | None:
    """The review date, the date a held-back problem opens, or None for a new problem."""
    entry = progress["problems"].get(p["id"])
    return entry["due"] if entry else p.get("first_due")


def new_order(bank: dict, p: dict) -> tuple:
    """Free recall first, then 2 concepts at a time, mixed, from recall up to apply."""
    if p["kind"] == FREE:
        return (-1, 0, 0)
    position = [c["id"] for c in bank["concepts"]].index(p["concept"])
    return (position // 2, KINDS.index(p["kind"]), position)


def apply_result(entry: dict, result: str, today: date) -> None:
    early = entry["attempts"] and today.isoformat() < entry["due"]
    if result == "got":
        if early:  # e.g. a second try minutes after a miss: good practice, not proof of memory
            return
        entry["box"] += 1
        days = INTERVALS[min(entry["box"], len(INTERVALS)) - 1]
    else:
        entry["box"] = max(entry["box"] - 1, 0) if result == "partial" else 0
        days = 1
    entry["due"] = (today + timedelta(days=days)).isoformat()


# ---------- commands ----------

def cmd_check(args) -> int:
    source = None
    if args.source:
        try:
            source = source_text(args.source)
        except (OSError, ValueError) as e:
            raise PracticeError(f"can't read {args.source}: {e}") from e
    bank = read_json(args.bank)
    errors, warnings = check(bank, source)
    for line in errors:
        print(f"error: {line}")
    for line in warnings:
        print(f"warning: {line}")
    if not errors:
        checked = "evidence checked against the source" if source is not None else "evidence NOT checked (no --source)"
        print(f"ok: {len(bank['concepts'])} concepts, {len(bank['problems'])} problems, {checked}")
    return 1 if errors else 0


def cmd_next(args) -> int:
    today = args.today.isoformat()
    due, later = [], []
    for n, path in enumerate(find_banks(args.path)):
        bank, progress = load(path)
        for p in bank["problems"]:
            if args.concept and p.get("concept") != args.concept:
                continue
            when = due_date(p, progress)
            if when and when > today:
                later.append(when)
            else:
                due.append(((0, when) if when else (1, ""), n, new_order(bank, p), path, bank, p))
    due.sort(key=lambda item: item[:3])
    if not due:
        print(f"Nothing is due today. Next review: {min(later)}." if later else "No problems match.")
        return 0
    chosen = due[:args.limit]
    print(f"{len(due)} due, showing {len(chosen)}. Answers are hidden.")
    for (is_new, when), _, _, path, bank, p in chosen:
        state = "new" if is_new else f"due {when}"
        print(f"\n{p['id']} [{p['kind']}] ({state}) {bank['book']['title']}\n  bank: {path}\n  {p['question']}")
    return 0


def cmd_hint(args) -> int:
    print(find_problem(load(args.bank)[0], args.id)["hint"])
    return 0


def cmd_answer(args) -> int:
    bank, progress = load(args.bank)
    p = find_problem(bank, args.id)
    print(f"{p['id']} [{p['kind']}] {p['question']}\nMust have:")
    for key in p["must_have"]:
        print(f"  - {key}")
    print(f"Evidence: {p.get('evidence') or '(general knowledge, no quote)'}\nLook up: {p['look_up']}")
    for old in progress["problems"].get(p["id"], {}).get("attempts", [])[-2:]:
        print(f"Earlier, {old['date']}, {old['result']}: {old['said']}")
    return 0


def cmd_record(args) -> int:
    bank, progress = load(args.bank)
    p = find_problem(bank, args.id)
    said = sys.stdin.read().strip()
    if not said:
        raise PracticeError("send the reader's answer on standard input")
    result = "partial" if args.helped and args.result == "got" else args.result
    entry = progress["problems"].setdefault(p["id"], {"box": 0, "due": args.today.isoformat(), "attempts": []})
    apply_result(entry, result, args.today)
    attempt = {"date": args.today.isoformat(), "result": result, "helped": args.helped, "said": said}
    if args.sure is not None:
        attempt["sure"] = args.sure
    entry["attempts"].append(attempt)
    save_progress(args.bank, progress)
    print(f"saved: {p['id']} {result}, next review {entry['due']}")
    if args.sure and result == "missed":
        print("note: the reader felt sure but missed this one")
    return 0


def cmd_status(args) -> int:
    today = args.today.isoformat()
    for path in find_banks(args.path):
        bank, progress = load(path)
        boxes = {pid: entry["box"] for pid, entry in progress["problems"].items()}
        rows, owned = [], 0
        for concept in bank["concepts"]:
            levels = {k: min(boxes.get(p["id"], -1) for p in bank["problems"]
                             if p.get("concept") == concept["id"] and p["kind"] == k) for k in KINDS}
            done = min(levels.values()) >= OWNED_BOX
            owned += done
            marks = ["new" if v < 0 else "again" if v == 0 else "once" if v < OWNED_BOX else "solid"
                     for v in levels.values()]
            rows.append(f"| {concept['title']} | {' | '.join(marks)} | {'yes' if done else 'no'} |")
        due = sum(1 for p in bank["problems"] if (due_date(p, progress) or today) <= today)
        print(f"{chapter_name(bank)}\n{owned} of {len(rows)} concepts owned, {due} problems due\n")
        print("| Concept | Recall | Explain | Apply | Owned |\n|---|---|---|---|---|")
        print("\n".join(rows) + "\n")
    return 0


def day(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as e:
        raise argparse.ArgumentTypeError("use YYYY-MM-DD") from e


def positive(value: str) -> int:
    if not value.isdecimal() or int(value) < 1:
        raise argparse.ArgumentTypeError("use a whole number, 1 or more")
    return int(value)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)

    def command(name: str, func, text: str, target: str):
        c = sub.add_parser(name, help=text)
        c.add_argument(target, type=Path)
        c.set_defaults(func=func)
        return c

    c = command("check", cmd_check, "check a bank", "bank")
    c.add_argument("--source", type=Path, help="chapter file (Markdown, text, HTML or Word), to check that every evidence quote is in it")
    n = command("next", cmd_next, "list problems to ask, without answers", "path")
    n.add_argument("--limit", type=positive, default=7)
    n.add_argument("--concept", help="only problems of this concept id")
    command("hint", cmd_hint, "show one hint", "bank").add_argument("id")
    command("answer", cmd_answer, "show the answer key of one problem", "bank").add_argument("id")
    r = command("record", cmd_record, "save an answer (read from standard input)", "bank")
    r.add_argument("id")
    r.add_argument("result", choices=("got", "partial", "missed"))
    r.add_argument("--helped", action="store_true", help="the reader used a hint or the book")
    r.add_argument("--sure", action="store_true", default=None, help="the reader said they were sure")
    r.add_argument("--unsure", dest="sure", action="store_false", help="the reader said they were not sure")
    s = command("status", cmd_status, "show progress by concept", "path")
    for c in (n, r, s):
        c.add_argument("--today", type=day, default=date.today(), help=argparse.SUPPRESS)

    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except PracticeError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
