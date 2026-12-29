#!/usr/bin/env python3
"""Check a chapter's lab plan, show it, write the lab sheet and solutions, and verify that each lab works.

Claude writes <name>.labs.json and the lab files. This script alone writes <name>.lab.md and
<name>.solutions.md beside the spec, so a solution can never end up in the lab sheet through the layout.
Starters stay untouched in starters/lab-NN/. The reader works in a copy, lab-NN/, which is never checked or run.
Python 3.11+, standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote
from xml.etree import ElementTree

# The one-line explanation of each lab type, as the lab sheet shows it.
TYPES = {
    "predict-then-run": "Write down what you expect, then run the code and compare.",
    "fill-in-the-gap": "Finish code that has a few gaps marked TODO.",
    "debug-the-broken-code": "Find and fix the one bug that the chapter warns about.",
    "small-build": "Build one small piece from an empty module.",
    "refactor": "Improve working code without changing what it does.",
}
STATUSES = ("proposed", "approved")
LAB_ID = re.compile(r"lab-[0-9]{2}\Z")
# One command only: the logic of a check belongs in a check file, never in a shell line.
SHELL = re.compile(r"[|&;<>`]|\$\(")
MAX_LABS, MAX_LAB_MINUTES, MAX_TOTAL_MINUTES, MAX_HINTS, MAX_STEPS = 6, 60, 120, 3, 8
MIN_SPOILER = 12  # characters, not counting spaces
PREDICTION = "prediction.txt"
STARTERS = "starters"
# The language that marks a code block, from the file extension.
LANGUAGES = {".py": "python", ".js": "javascript", ".mjs": "javascript", ".ts": "typescript", ".java": "java",
             ".go": "go", ".rs": "rust", ".rb": "ruby", ".sh": "bash", ".c": "c", ".h": "c", ".cpp": "cpp",
             ".cs": "csharp", ".kt": "kotlin", ".swift": "swift", ".php": "php", ".sql": "sql", ".json": "json",
             ".yaml": "yaml", ".yml": "yaml", ".html": "html", ".css": "css", ".md": "markdown", ".txt": "text"}
EXIT_SKIPPED = 3


class LabError(Exception):
    """A problem to show to the user without a traceback."""


class NotInstalled(Exception):
    """The program that a check needs is not on this machine."""


# ---------- checking a spec ----------

def is_text(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def is_texts(value) -> bool:
    return isinstance(value, list) and bool(value) and all(is_text(v) for v in value)


def is_minutes(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 1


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
    """Remove differences that come from layout, not from wording. Same as render_quiz.py: a test keeps them equal."""
    for old, new in (("\u2018", "'"), ("\u2019", "'"), ("\u201c", '"'), ("\u201d", '"'),
                     ("\u00ad", ""), ("\u2013", "-"), ("\u2014", "-")):
        text = text.replace(old, new)
    text = re.sub(r"-\s*", "", text)     # a hyphen may belong to the word or to a line end
    text = re.sub(r"[*_`]", "", text)    # Markdown emphasis
    return " ".join(text.split()).casefold()


def squash(text: str) -> str:
    return " ".join(text.split()).casefold()


def read_text(path: Path) -> str | None:
    try:
        return path.read_text("utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def outside(name: str) -> bool:
    """True if a file name could leave the lab folder."""
    return name.startswith(("/", "\\")) or re.match(r"[A-Za-z]:", name) is not None or ".." in re.split(r"[\\/]", name)


def check(spec, source: str | None = None, base: Path | None = None) -> tuple[list[str], list[str]]:
    """Return (errors, warnings). `base` is the folder <name>/ that holds the lab files, for approved specs."""
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(spec, dict):
        return ["the spec must be a JSON object"], warnings

    def need(obj: dict, key: str, where: str) -> None:
        if not is_text(obj.get(key)):
            errors.append(f"{where}{key} is missing or empty")

    book = spec.get("book") if isinstance(spec.get("book"), dict) else {}
    for key in ("title", "chapter_title", "source"):
        need(book, key, "book.")
    status = spec.get("status")
    if status not in STATUSES:
        errors.append("status must be 'proposed' or 'approved'")
    approved = status == "approved"
    setup = spec.get("setup") if isinstance(spec.get("setup"), dict) else {}
    for key in ("language", "version_command"):
        need(setup, key, "setup.")
    for where, obj, key in (("setup.", setup, "install"), ("setup.", setup, "found"), ("", spec, "reader_context")):
        if key in obj and not is_text(obj[key]):
            errors.append(f"{where}{key} must be text")

    left_out = spec.get("left_out", [])
    if not isinstance(left_out, list):
        errors.append("left_out must be a list")
    else:
        for i, entry in enumerate(left_out):
            if not isinstance(entry, dict):
                errors.append(f"left_out[{i}] must be an object")
                continue
            for key in ("concept", "reason"):
                need(entry, key, f"left_out[{i}].")

    entries = spec.get("labs")
    if not isinstance(entries, list) or not entries:
        errors.append("labs must be a list with at least 1 entry")
        entries = []
    haystack = flatten(source) if source is not None else None
    seen: set[str] = set()
    total = 0
    for i, lab in enumerate(entries):
        where = f"labs[{i}]."
        if not isinstance(lab, dict):
            errors.append(f"labs[{i}] must be an object")
            continue
        for key in ("id", "concept", "title", "goal", "passes_when", "look_up"):
            need(lab, key, where)
        lab_id = lab.get("id")
        if is_text(lab_id):
            if not LAB_ID.match(lab_id):
                errors.append(f"{where}id must look like lab-01, not {lab_id!r}")
            if lab_id in seen:
                errors.append(f"lab id '{lab_id}' is used twice")
            seen.add(lab_id)
        if lab.get("type") not in TYPES:
            errors.append(f"{where}type must be one of: {', '.join(TYPES)}")
        minutes = lab.get("minutes")
        if not is_minutes(minutes):
            errors.append(f"{where}minutes must be a whole number, 1 or more")
        else:
            total += minutes
            if minutes > MAX_LAB_MINUTES:
                warnings.append(f"{where}minutes is {minutes}; a lab over {MAX_LAB_MINUTES} minutes is too long, split it")
        evidence = lab.get("evidence")
        if not is_text(evidence):
            if not book.get("general_knowledge"):
                errors.append(f"{where}evidence is missing or empty")
        elif haystack is not None and flatten(evidence) not in haystack:
            errors.append(f"{where}evidence is not in the source: {evidence[:60]!r}")
        if approved:
            check_build(lab, where, base, errors, warnings)

    if len(entries) > MAX_LABS:
        warnings.append(f"{len(entries)} labs; keep {MAX_LABS} or fewer for one chapter")
    if total > MAX_TOTAL_MINUTES:
        warnings.append(f"the labs take {total} minutes in total; more than {MAX_TOTAL_MINUTES} is too much for one chapter")
    return errors, warnings


def check_build(lab: dict, where: str, base: Path | None, errors: list[str], warnings: list[str]) -> None:
    """The fields that only an approved lab needs: steps, files, the check, hints and the solution."""
    problems = len(errors)
    for key in ("steps", "files", "hints"):
        if not is_texts(lab.get(key)):
            errors.append(f"{where}{key} must be a list of 1 or more texts")
    for key, limit in (("steps", MAX_STEPS), ("hints", MAX_HINTS)):
        items = lab.get(key)
        if isinstance(items, list) and len(items) > limit:
            warnings.append(f"{where}{key} has {len(items)} entries; keep {limit} or fewer")
    command = lab.get("check_command")
    if not is_text(command):
        errors.append(f"{where}check_command is missing or empty")
    elif SHELL.search(command):
        errors.append(f"{where}check_command must be one command, without | & ; < > or backticks: "
                      "put the logic in a check file")
    solution = lab.get("solution")
    if solution is not None and not isinstance(solution, dict):
        errors.append(f"{where}solution must be an object with explanation and files")
    if not isinstance(solution, dict):
        solution = {}
    if not is_text(solution.get("explanation")):
        errors.append(f"{where}solution.explanation is missing or empty")
    if not is_texts(solution.get("files")):
        errors.append(f"{where}solution.files must be a list of 1 or more texts")
    starter_names = lab["files"] if is_texts(lab.get("files")) else []
    solution_names = solution["files"] if is_texts(solution.get("files")) else []
    for field, names in (("files", starter_names), ("solution.files", solution_names)):
        for name in names:
            if outside(name):
                errors.append(f"{where}{field}: {name!r} must stay inside the lab folder")
    if base is None or len(errors) > problems or not is_text(lab.get("id")):
        return
    start, solved = base / STARTERS / lab["id"], base / "solutions" / lab["id"]
    for folder, names in ((start, starter_names), (solved, solution_names)):
        for name in names:
            if not (folder / name).is_file():
                errors.append(f"{where}file is missing: {base.name}/{folder.relative_to(base).as_posix()}/{name}")
    if len(errors) > problems:
        return
    check_spoilers(lab, where, start, solved, solution_names, errors)


def check_spoilers(lab: dict, where: str, start: Path, solved: Path, solution_names: list[str],
                   errors: list[str]) -> None:
    """The solution must not leak into the goal, the steps or the hints."""
    known: set[str] = set()
    for name in lab["files"]:
        known.update(squash(line) for line in (read_text(start / name) or "").splitlines())
    fields = {"goal": lab["goal"], "passes_when": lab["passes_when"],
              "steps": " ".join(lab["steps"]), "hints": " ".join(lab["hints"])}
    fields = {key: squash(text) for key, text in fields.items()}
    for name in solution_names:
        text = read_text(solved / name)
        if text is None:
            continue
        mine = read_text(start / name)
        if mine is not None and mine == text:
            errors.append(f"{where}solution.files: {name} is the same as the starter file")
            continue
        prediction = lab.get("type") == "predict-then-run" and Path(name).name == PREDICTION
        for line in text.splitlines():
            line = squash(line)
            if not line or line in known:
                continue
            if not prediction and len(line.replace(" ", "")) < MIN_SPOILER:
                continue
            pattern = rf"(?<!\w){re.escape(line)}(?!\w)" if prediction else re.escape(line)
            for key, field in fields.items():
                if re.search(pattern, field):
                    errors.append(f"{where}{key} gives away the solution: {line[:60]!r} (a line of {name})")


# ---------- files ----------

def read_json(path: Path):
    try:
        return json.loads(path.read_text("utf-8"))
    except OSError as e:
        raise LabError(f"can't read {path}: {e.strerror}") from e
    except ValueError as e:
        raise LabError(f"{path} is not valid JSON: {e}") from e


def spec_name(path: Path) -> str:
    return path.name.removesuffix(".json").removesuffix(".labs")


def lab_folder(path: Path) -> Path:
    """The folder <name>/ beside the spec: it holds starters/lab-NN/, solutions/lab-NN/ and the reader's lab-NN/."""
    return path.with_name(spec_name(path))


def load(path: Path, source: Path | None = None) -> dict:
    """Read a spec and refuse it if it has errors."""
    spec = read_json(path)
    text = read_source(source) if source else None
    errors, _ = check(spec, text, lab_folder(path))
    if errors:
        raise LabError(f"{path} has errors; run 'check' on it. First: {errors[0]}")
    return spec


def read_source(path: Path) -> str:
    try:
        return source_text(path)
    except (OSError, ValueError) as e:
        raise LabError(f"can't read {path}: {e}") from e


def write_atomic(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, "utf-8")
    os.replace(tmp, path)


def require_approved(spec: dict, action: str) -> None:
    if spec["status"] != "approved":
        raise LabError(f"can't {action} a plan that is not approved yet. If the reader approved it or said not to wait, "
                       "set \"status\" to \"approved\" and run 'check' again; if not, ask them first")


# ---------- writing the lab sheet and the solutions ----------

def fenced(text: str, language: str) -> str:
    """A code block whose fence is longer than any run of backticks inside the code."""
    longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
    fence = "`" * max(3, longest + 1)
    return f"{fence}{language}\n{text.rstrip(chr(10))}\n{fence}"


def quoted(text: str) -> str:
    return "\n".join(f"> {line}".rstrip() for line in text.strip().splitlines())


def link(base: Path, *parts: str) -> str:
    return quote("/".join((base.name, *parts)))


def run_command(lab: dict, base: Path) -> str:
    """The check, in a subshell: the reader's terminal stays in the same folder for the next lab."""
    return f"(cd {shlex.quote(base.name)}/{lab['id']} && {lab['check_command']})"


def lab_sheet(spec: dict, base: Path) -> str:
    book, setup, labs = spec["book"], spec["setup"], spec["labs"]
    install = f" Install it from {setup['install']}." if setup.get("install") else ""
    out = [f"# Labs: {book['title']}, {book['chapter_title']}", "",
           "**Try each lab before you open the solutions.** Trying and failing first is how the idea stays.", "",
           f"**Setup:** {setup['language']}. Check that it is installed with `{setup['version_command']}`.{install}", "",
           "| # | Lab | Type | Time |", "|---|---|---|---|"]
    for lab in labs:
        out.append(f"| {lab['id']} | {cell(lab['title'])} | `{lab['type']}` | {lab['minutes']} min |")
    out.append(f"\n**Total time:** {sum(lab['minutes'] for lab in labs)} minutes")
    out.append("\n**To run a check,** open a terminal in the folder that holds this file. "
               "Every command below starts from there.")
    for lab in labs:
        out += ["", f"## {lab['id']}: {lab['title']}", "",
                f"**Concept:** {lab['concept']}  ", f"**Type:** `{lab['type']}`: {TYPES[lab['type']]}  ",
                f"**Time:** {lab['minutes']} minutes", ""]
        if is_text(lab.get("evidence")):
            out += [quoted(lab["evidence"]), ""]
        out += [f"Read again: {lab['look_up']}", "", f"**Your goal:** {lab['goal']}", "", "**Steps:**", ""]
        out += [f"{n}. {step}" for n, step in enumerate(lab["steps"], 1)]
        out += ["", "**Files:**", ""]
        out += [f"- [{name}]({link(base, lab['id'], *Path(name).parts)})" for name in lab["files"]]
        out += ["", "**Run the check:**", "", fenced(run_command(lab, base), "bash"), "",
                f"**It works when:** {lab['passes_when']}", ""]
        for n, hint in enumerate(lab["hints"], 1):
            out += ["<details>", f"<summary>Hint {n} of {len(lab['hints'])}</summary>", "", hint, "", "</details>", ""]
    if spec.get("left_out"):
        out += ["## Concepts with no lab", ""]
        out += [f"- **{e['concept']}**: {e['reason']}" for e in spec["left_out"]]
        out.append("")
    out += ["## Remember it later", "",
            "To test yourself on these ideas and on the whole chapter, make a quiz with `/chapter-deck:practice-chapter`.", ""]
    return "\n".join(out)


def solutions_sheet(spec: dict, base: Path) -> str:
    book = spec["book"]
    out = [f"# Solutions: {book['title']}, {book['chapter_title']}", "",
           "> **Spoiler warning.** These are the answers. Try each lab first, and open its solution only when you "
           "have tried or you are stuck.", ""]
    for lab in spec["labs"]:
        out += [f"## {lab['id']}: {lab['title']}", "", lab["solution"]["explanation"].strip(), "",
                f"Read again: {lab['look_up']}", ""]
        for name in lab["solution"]["files"]:
            text = read_text(base / "solutions" / lab["id"] / name)
            if text is None:
                raise LabError(f"can't read {base.name}/solutions/{lab['id']}/{name} as text")
            out += [f"### {name}", "", fenced(text, LANGUAGES.get(Path(name).suffix.lower(), "")), ""]
    return "\n".join(out)


# ---------- the reader's copies ----------

def give_copies(spec: dict, base: Path, fresh: list[str]) -> list[str]:
    """Copy each starter to lab-NN/ unless the reader has it already. Return messages about what was not replaced."""
    messages = []
    for lab in spec["labs"]:
        starter, mine = base / STARTERS / lab["id"], base / lab["id"]
        if mine.exists() and lab["id"] in fresh:
            old, n = base / f"{lab['id']}-old", 2
            while old.exists():
                old, n = base / f"{lab['id']}-old-{n}", n + 1
            mine.rename(old)
            messages.append(f"moved the old {base.name}/{lab['id']} to {base.name}/{old.name}")
        if not mine.exists():
            shutil.copytree(starter, mine, ignore=shutil.ignore_patterns("__pycache__"))
        elif any(not (mine / name).is_file() or (mine / name).read_bytes() != (starter / name).read_bytes()
                 for name in lab["files"]):
            messages.append(f"kept {base.name}/{lab['id']}: it differs from the starter, so it may hold the reader's work. "
                            f"For a new copy, use --fresh {lab['id']}")
    return messages


# ---------- verifying the labs ----------

def run_check(argv: list[str], cwd: Path, timeout: float) -> tuple[int | None, str]:
    """Run one command, with no shell. The exit code is None if it took too long."""
    posix = os.name == "posix"
    try:
        proc = subprocess.Popen(argv, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                                start_new_session=posix)
    except FileNotFoundError as e:
        raise NotInstalled(argv[0]) from e
    try:
        output, _ = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            if posix:
                os.killpg(proc.pid, signal.SIGKILL)  # the check may have started other programs
            else:
                proc.kill()
        except ProcessLookupError:
            pass
        output, _ = proc.communicate()
        return None, output
    return proc.returncode, output


def tail(output: str, lines: int = 12) -> str:
    return "\n".join("      " + line for line in output.strip().splitlines()[-lines:]) or "      (no output)"


def verify_lab(lab: dict, base: Path, timeout: float) -> list[str]:
    """Run the check on temporary copies. Return the problems found, empty if the lab works."""
    argv = shlex.split(lab["check_command"])
    problems = []
    with tempfile.TemporaryDirectory(prefix="labs-verify-") as tmp:
        for label in ("solution", "starter"):
            work = Path(tmp) / label
            shutil.copytree(base / STARTERS / lab["id"], work)
            if label == "solution":
                for name in lab["solution"]["files"]:
                    target = work / name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(base / "solutions" / lab["id"] / name, target)
            code, output = run_check(argv, work, timeout)
            must_pass = label == "solution" or lab["type"] == "refactor"
            if code is None:
                problems.append(f"with the {label}: the check timed out after {timeout:g} seconds\n{tail(output)}")
            elif must_pass and code != 0:
                problems.append(f"with the {label}: the check failed (exit {code}) but it must pass\n{tail(output)}")
            elif not must_pass and code == 0:
                problems.append(f"with the {label}: the check passed but it must fail, or it checks nothing")
    return problems


# ---------- commands ----------

def cell(text: str) -> str:
    return " ".join(str(text).split()).replace("|", "\\|")


def cmd_check(args) -> int:
    source = read_source(args.source) if args.source else None
    spec = read_json(args.spec)
    errors, warnings = check(spec, source, lab_folder(args.spec))
    for line in errors:
        print(f"error: {line}")
    for line in warnings:
        print(f"warning: {line}")
    if not errors:
        count = len(spec["labs"])
        minutes = sum(lab["minutes"] for lab in spec["labs"])
        checked = "evidence checked against the source" if source is not None else "evidence NOT checked (no --source)"
        print(f"ok: {count} lab{'s' * (count != 1)}, {minutes} minutes, {spec['status']}, {checked}")
    return 1 if errors else 0


def cmd_plan(args) -> int:
    spec = load(args.spec)
    book, setup = spec["book"], spec["setup"]
    lines = [f"# Lab plan: {book['title']}, {book['chapter_title']}", ""]
    where = f"**Language and setup:** {setup['language']}. Check it with `{setup['version_command']}`."
    if setup.get("install"):
        where += f" Install it from {setup['install']}."
    if setup.get("found"):
        where += f" Found on this machine: {setup['found']}."
    lines += [where, ""]
    lines += ["| # | Concept | Type | What you will do | How you will know it works | Time |",
              "|---|---|---|---|---|---|"]
    for n, lab in enumerate(spec["labs"], 1):
        lines.append(f"| {n} | {cell(lab['concept'])} | `{lab['type']}` | {cell(lab['goal'])} | "
                     f"{cell(lab['passes_when'])} | {lab['minutes']} min |")
    lines += ["", f"**Total time:** {sum(lab['minutes'] for lab in spec['labs'])} minutes"]
    if spec.get("left_out"):
        lines += ["", "**Left out, with no lab:**"]
        lines += [f"- {cell(e['concept'])}: {cell(e['reason'])}" for e in spec["left_out"]]
    print("\n".join(lines))
    return 0


def cmd_render(args) -> int:
    spec = load(args.spec)
    require_approved(spec, "render")
    unknown = set(args.fresh) - {lab["id"] for lab in spec["labs"]}
    if unknown:
        raise LabError(f"--fresh: no such lab in the spec: {', '.join(sorted(unknown))}")
    base = lab_folder(args.spec)
    sheet, solutions = lab_sheet(spec, base), solutions_sheet(spec, base)
    name = spec_name(args.spec)
    write_atomic(args.spec.with_name(f"{name}.lab.md"), sheet)
    write_atomic(args.spec.with_name(f"{name}.solutions.md"), solutions)
    print(f"wrote {name}.lab.md (no solutions) and {name}.solutions.md beside {args.spec.name}")
    for message in give_copies(spec, base, args.fresh):
        print(message)
    return 0


def cmd_verify(args) -> int:
    spec = load(args.spec)
    require_approved(spec, "verify")
    base = lab_folder(args.spec)
    failed = skipped = 0
    for lab in spec["labs"]:
        try:
            problems = verify_lab(lab, base, args.timeout)
        except NotInstalled as e:
            skipped += 1
            print(f"skipped: {lab['id']} needs '{e}', which is not installed here. "
                  "This lab was not tested on this machine.")
            continue
        if problems:
            failed += 1
            print(f"FAILED: {lab['id']} ({lab['title']})")
            for problem in problems:
                print(f"  {problem}")
    if failed:
        return 1
    if skipped:
        return EXIT_SKIPPED
    count = len(spec["labs"])
    print(f"ok: {count} lab{'s' * (count != 1)} verified: each check passes with its solution and fails with its starter")
    return 0


def positive_number(value: str) -> float:
    try:
        number = float(value)
    except ValueError:
        number = 0
    if not number > 0:
        raise argparse.ArgumentTypeError("use a number of seconds, more than 0")
    return number


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)

    def command(name: str, func, text: str):
        c = sub.add_parser(name, help=text)
        c.add_argument("spec", type=Path)
        c.set_defaults(func=func)
        return c

    c = command("check", cmd_check, "check a spec")
    c.add_argument("--source", type=Path, help="chapter file (Markdown, text, HTML or Word), to check that every evidence quote is in it")
    command("plan", cmd_plan, "show the plan as Markdown, without any build field")
    r = command("render", cmd_render, "write the lab sheet, the solutions, and the reader's copy of each new lab")
    r.add_argument("--fresh", metavar="LAB", action="append", default=[],
                   help="give the reader a new copy of this lab, and keep the old folder as lab-NN-old")
    v = command("verify", cmd_verify, "run every check with its solution and with its starter, in temporary copies")
    v.add_argument("--timeout", type=positive_number, default=60, help="seconds allowed for one check (default 60)")

    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except LabError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
