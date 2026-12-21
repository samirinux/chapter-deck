#!/usr/bin/env python3
"""Check a chapter's lab plan, show it, write the lab sheet and solutions, and verify that each lab works.

Claude writes <name>.labs.json and the lab files. This script alone writes <name>.lab.md and
<name>.solutions.md beside the spec, so a solution can never end up in the lab sheet through the layout.
Python 3.11+, standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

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


class LabError(Exception):
    """A problem to show to the user without a traceback."""


# ---------- checking a spec ----------

def is_text(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def is_texts(value) -> bool:
    return isinstance(value, list) and bool(value) and all(is_text(v) for v in value)


def is_minutes(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 1


def flatten(text: str) -> str:
    """Remove differences that come from layout, not from wording. Same as practice.py: a test keeps them equal."""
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
    start, solved = base / lab["id"], base / "solutions" / lab["id"]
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
    """The folder <name>/ beside the spec: it holds lab-NN/ and solutions/lab-NN/."""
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
        return path.read_text("utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise LabError(f"can't read {path} as text: {e}") from e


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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)

    def command(name: str, func, text: str):
        c = sub.add_parser(name, help=text)
        c.add_argument("spec", type=Path)
        c.set_defaults(func=func)
        return c

    c = command("check", cmd_check, "check a spec")
    c.add_argument("--source", type=Path, help="chapter text, to check that every evidence quote is in it")
    command("plan", cmd_plan, "show the plan as Markdown, without any build field")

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
