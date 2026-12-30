#!/usr/bin/env python3
"""Check a chapter's lab plan, show it, write the lab sheet and solutions, and verify that each lab works.

Claude writes <name>.labs.json and the lab files. This script alone writes <name>.lab.md and
<name>.solutions.md beside the spec, so a solution can never end up in the lab sheet through the layout.
Starters stay untouched in starters/lab-NN/. The reader works in a copy, lab-NN/, which is never checked or run.
Python 3.11+, standard library only.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import secrets
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from typing import NamedTuple
from urllib.parse import quote
from xml.etree import ElementTree

# The one-line explanation of each lab type, as the lab sheet shows it.
TYPES = {
    "guided-demo": "Run code that is ready, change it, and see what happens.",
    "predict-then-run": "Write down what you expect, then run the code and compare.",
    "fill-in-the-gap": "Finish code that has a few gaps marked TODO.",
    "debug-the-broken-code": "Find and fix the one bug that the chapter warns about.",
    "small-build": "Build one small piece from an empty module.",
    "refactor": "Improve working code without changing what it does.",
    "worked-example": "Read a finished example, step by step, and see how the idea is used.",
    "apply-to-a-case": "Use the idea on a new case, in writing.",
    "find-the-mistake": "Find what is wrong in a short text, and say why.",
    "capstone": "Use the ideas of the chapter together in one project.",
}
GUIDED = ("guided-demo", "worked-example")
WRITTEN = ("worked-example", "apply-to-a-case", "find-the-mistake")
# What the labs run on. 'written' is for a chapter without code: there is nothing to run.
FRAMEWORKS = {
    "plain": "plain files and the standard test tool of the language",
    "pytest": "pytest",
    "jupyter": "Jupyter notebooks",
    "docker": "Docker Compose",
    "written": "exercises in writing, without code",
}
# What the reader asked for, as the plan shows it. A spec from before 0.9.0 has no mode: it holds exercises.
MODES = {
    "guided": "guided labs, with code that is ready to run and to change",
    "exercise": "exercises, each with a task to do and a check",
    "both": "a guided lab for each concept, then an exercise on it in a new situation",
}
STATUSES = ("proposed", "approved")
# How to install a tool that the labs use, in the folder that holds the lab sheet. Claude never runs these.
INSTALL = {name: f"python3 -m venv .venv && .venv/bin/python -m pip install {package}"
           for name, package in (("pytest", "pytest"), ("jupyter", "jupyterlab"))}
# A lab with one of these has its own pytest settings. The others get an empty pytest.ini: without it, pytest reads
# the settings of any project that the labs are inside.
PYTEST_SETTINGS = ("pytest.ini", ".pytest.ini", "pytest.toml", ".pytest.toml", "pyproject.toml", "tox.ini", "setup.cfg")
DOCKER_INSTALL = "https://docs.docker.com/get-started/get-docker/"
COMPOSE_NEEDED = (2, 30)  # an older Compose can leave settings out of `config --no-interpolate --no-normalize`
TOOL_TIMEOUT = 120
DOWNLOAD_TIMEOUT = 900  # seconds to download or build the images of one lab
CLEANUP_TIMEOUT = 120
COMPOSE = "compose.yaml"
CHECK_SERVICE = "check"  # the service whose exit code is the result of the lab
# The settings that read other files. Compose reads those of `extends` and `include` before `docker compose config`
# prints the settings, so the settings don't show them.
READS_FILES = re.compile(r"\b(env_file|label_file|extends|include)\b")
# A YAML tag can spell any word in code, such as `!!binary`. It starts where a value can start.
YAML_TAG = re.compile(r"(?:^|[\s\[{,:?])!(?![\s=]|$)", re.M)
DOCUMENT_MARKER = re.compile(r"(?:---|\.\.\.)(?:\s|$)")  # at the start of a line
# What a lab may use. Everything else is refused, so a setting that nobody thought of can't reach the reader's machine.
SERVICE_KEYS = frozenset("build cap_drop command cpus depends_on entrypoint environment expose healthcheck hostname image "
                         "init labels mem_limit networks platform ports read_only shm_size stdin_open stop_grace_period "
                         "stop_signal tmpfs tty user volumes working_dir".split())
BUILD_KEYS = frozenset("args context dockerfile labels no_cache target".split())
VOLUME_KEYS, NETWORK_KEYS = frozenset(("name", "labels", "driver")), frozenset(("name", "labels", "driver", "ipam", "internal"))
# The only variables that docker gets: Compose can pass any variable that it sees on to a container.
DOCKER_ENV = re.compile(r"(PATH|HOME|USER|TMPDIR|TEMP|TMP|SYSTEMROOT|USERPROFILE|APPDATA|LOCALAPPDATA|PROGRAMDATA|"
                        r"PROGRAMFILES|SSH_AUTH_SOCK|XDG_\w+|DOCKER_\w+|HTTPS?_PROXY|NO_PROXY)\Z", re.I)
COLOURS = re.compile(r"\x1b\[[0-9;]*m")
LAB_ID = re.compile(r"lab-[0-9]{2}\Z")
# One command only: the logic of a check belongs in a check file, never in a shell line.
SHELL = re.compile(r"[|&;<>`\r\n]|\$\(")
VARIABLE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")
MAX_LABS, MAX_LAB_MINUTES, MAX_TOTAL_MINUTES, MAX_HINTS, MAX_STEPS = 6, 60, 120, 3, 8
MAX_PAIRS, MAX_EXPERIMENTS = 4, 4
MIN_SPOILER = 12  # characters, not counting spaces
PREDICTION = "prediction.txt"
STARTERS = "starters"
# The language that marks a code block, from the file extension.
LANGUAGES = {".py": "python", ".js": "javascript", ".mjs": "javascript", ".ts": "typescript", ".java": "java",
             ".go": "go", ".rs": "rust", ".rb": "ruby", ".sh": "bash", ".c": "c", ".h": "c", ".cpp": "cpp",
             ".cs": "csharp", ".kt": "kotlin", ".swift": "swift", ".php": "php", ".sql": "sql", ".json": "json",
             ".ipynb": "python", ".yaml": "yaml", ".yml": "yaml", ".html": "html", ".css": "css", ".md": "markdown", ".txt": "text"}
EXIT_SKIPPED = 3


class LabError(Exception):
    """A problem to show to the user without a traceback."""


class NotInstalled(Exception):
    """The program that a check needs is not on this machine."""


class NotReady(Exception):
    """The tool of a framework is missing, or it does not work. The text says why, and what to do."""


class NotRunning(NotReady):
    """Docker Compose is here, so it can read the settings of a lab, but Docker isn't running."""


class Runner(NamedTuple):
    """How to run the labs of one spec: the framework, its program (None for plain files) and the time limit."""
    framework: str
    program: list[str] | None
    timeout: float
    images: frozenset[str] = frozenset()


# ---------- checking a spec ----------

def is_text(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def is_texts(value) -> bool:
    return isinstance(value, list) and bool(value) and all(is_text(v) for v in value)


def framework_of(spec: dict):
    setup = spec.get("setup")
    return setup.get("framework", "plain") if isinstance(setup, dict) else "plain"


def one_of(value, names) -> bool:
    """True if `value` is one of these names. A list or an object is not, and must not crash the lookup."""
    return isinstance(value, str) and value in names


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


def notebook_cells(book) -> list[dict]:
    """The code cells of a notebook. Raises ValueError if it is not one."""
    cells = book.get("cells") if isinstance(book, dict) else None
    if not isinstance(cells, list) or not all(isinstance(cell, dict) for cell in cells):
        raise ValueError("it has no list of cells")
    return [cell for cell in cells if cell.get("cell_type") == "code"]


def cell_source(cell: dict) -> str:
    source = cell.get("source", "")
    return "".join(map(str, source)) if isinstance(source, list) else str(source)


def code_parts(path: Path) -> list[str] | None:
    """The code of a file: the whole text, or each code cell of a notebook. None if it is not text."""
    text = read_text(path)
    if text is None or path.suffix.lower() != ".ipynb":
        return None if text is None else [text]
    try:
        return [cell_source(cell) for cell in notebook_cells(json.loads(text))]
    except ValueError:
        return [text]


def code_of(path: Path) -> str | None:
    parts = code_parts(path)
    return None if parts is None else "\n\n".join(parts)


def notebook_of(lab: dict) -> str:
    return next(name for name in lab["files"] if name.lower().endswith(".ipynb"))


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
    framework = framework_of(spec)
    if not one_of(framework, FRAMEWORKS):
        errors.append(f"setup.framework must be one of: {', '.join(FRAMEWORKS)}")
        framework = "plain"
    if framework == "docker" and not is_texts(setup.get("images")):
        errors.append("setup.images must be a list of 1 or more texts: every image that the labs download, "
                      "also the ones in a Dockerfile")
    for key in ("language", "version_command") if framework != "written" else ():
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
        if not one_of(lab.get("type"), TYPES):
            errors.append(f"{where}type must be one of: {', '.join(TYPES)}")
        elif lab["type"] != "capstone" and (lab["type"] in WRITTEN) != (framework == "written"):
            allowed = [kind for kind in TYPES if kind == "capstone" or (kind in WRITTEN) == (framework == "written")]
            errors.append(f"{where}type is '{lab['type']}', but with the framework '{framework}' it must be one of: "
                          f"{', '.join(allowed)}")
        minutes = lab.get("minutes")
        if not is_minutes(minutes):
            errors.append(f"{where}minutes must be a whole number, 1 or more")
        else:
            total += minutes if lab.get("type") != "capstone" else 0
            if minutes > MAX_LAB_MINUTES:
                warnings.append(f"{where}minutes is {minutes}; a lab over {MAX_LAB_MINUTES} minutes is too long, split it")
        evidence = lab.get("evidence")
        if not is_text(evidence):
            if not book.get("general_knowledge"):
                errors.append(f"{where}evidence is missing or empty")
        elif haystack is not None and flatten(evidence) not in haystack:
            errors.append(f"{where}evidence is not in the source: {evidence[:60]!r}")
        if approved:
            check_build(lab, where, base, framework, errors, warnings)

    check_modes(spec, [lab for lab in entries if isinstance(lab, dict)], errors, warnings)
    if total > MAX_TOTAL_MINUTES:
        warnings.append(f"the labs take {total} minutes in total; more than {MAX_TOTAL_MINUTES} is too much for one chapter")
    return errors, warnings


def check_modes(spec: dict, entries: list[dict], errors: list[str], warnings: list[str]) -> None:
    """The rules about the labs as a group: the mode, the pairs of 'both', the capstone and the number of labs."""
    mode = spec.get("mode", "exercise")
    if not one_of(mode, MODES):
        errors.append(f"mode must be one of: {', '.join(MODES)}")
        mode = None
    capstones = [lab for lab in entries if lab.get("type") == "capstone"]
    others = [lab for lab in entries if lab.get("type") != "capstone"]
    for i, lab in enumerate(entries):
        kind = lab.get("type")
        if not one_of(kind, TYPES) or kind == "capstone":
            continue
        if mode == "guided" and kind not in GUIDED:
            errors.append(f"labs[{i}].type is '{kind}', but in the mode 'guided' it must be one of: {', '.join(GUIDED)}")
        if mode == "exercise" and kind in GUIDED:
            errors.append(f"labs[{i}].type is '{kind}', but the mode is 'exercise'. For guided labs, "
                          "set mode to 'guided' or 'both'")
    if mode == "both":
        check_pairs(others, errors, warnings)
    elif len(others) > MAX_LABS:
        warnings.append(f"{len(others)} labs; keep {MAX_LABS} or fewer for one chapter")
    if len(capstones) > 1:
        errors.append(f"{len(capstones)} labs are a capstone; use one capstone for one chapter")
    elif capstones:
        if entries[-1] is not capstones[0]:
            errors.append("the capstone must be the last lab")
        check_concepts(capstones[0], others, errors)


def check_pairs(others: list[dict], errors: list[str], warnings: list[str]) -> None:
    for start in range(0, len(others), 2):
        pair = others[start:start + 2]
        concepts = {squash(str(lab.get("concept"))) for lab in pair}
        if [one_of(lab.get("type"), GUIDED) for lab in pair] != [True, False] or len(concepts) != 1:
            errors.append(f"mode is 'both', so each concept needs a guided lab and then an exercise with the same concept: "
                          f"see {' and '.join(str(lab.get('id')) for lab in pair)}")
            return
    if len(others) > 2 * MAX_PAIRS:
        warnings.append(f"{len(others) // 2} pairs; keep {MAX_PAIRS} or fewer for one chapter")


def check_concepts(capstone: dict, others: list[dict], errors: list[str]) -> None:
    names = capstone.get("concepts")
    if not is_texts(names):
        errors.append("the capstone's concepts must be a list of 1 or more texts")
        return
    known = {squash(name) for name in names}
    missing = {lab["concept"]: None for lab in others if is_text(lab.get("concept")) and squash(lab["concept"]) not in known}
    if missing:
        errors.append(f"the capstone must use every concept that has a lab; its concepts leave out: {', '.join(missing)}")


def check_build(lab: dict, where: str, base: Path | None, framework: str, errors: list[str],
                warnings: list[str]) -> None:
    """The fields that only an approved lab needs: steps, files, the check, hints and the solution."""
    problems = len(errors)
    if not all(is_text(lab.get(key)) for key in ("id", "goal", "passes_when")):
        base = None  # already an error: the files can't be checked without these
    guided = one_of(lab.get("type"), GUIDED)
    for key in ("steps", "files", "hints"):
        if not is_texts(lab.get(key)) and not (guided and key == "hints" and key not in lab):
            errors.append(f"{where}{key} must be a list of 1 or more texts")
    for key, limit in (("steps", MAX_STEPS), ("hints", MAX_HINTS)):
        items = lab.get(key)
        if isinstance(items, list) and len(items) > limit:
            warnings.append(f"{where}{key} has {len(items)} entries; keep {limit} or fewer")
    if framework == "plain":
        check_command(lab, where, errors)
    elif "check_command" in lab:
        errors.append(f"{where}check_command: leave it out, " + (
            "a written lab has nothing to run" if framework == "written" else f"the script sets it for {framework}"))
    if ("self_check" in lab or (framework == "written" and not guided)) and not is_texts(lab.get("self_check")):
        errors.append(f"{where}self_check must be a list of 1 or more texts")
    check_framework(lab, where, base, framework, errors)
    if guided:
        if "solution" in lab:
            errors.append(f"{where}solution: a guided lab has no solution, because everything in it is ready")
        check_guided(lab, where, base, errors, warnings, problems)
        return
    solution = lab.get("solution")
    if solution is not None and not isinstance(solution, dict):
        errors.append(f"{where}solution must be an object with explanation and files")
    if not isinstance(solution, dict):
        solution = {}
    if not is_text(solution.get("explanation")):
        errors.append(f"{where}solution.explanation is missing or empty")
    if not is_texts(solution.get("files")):
        errors.append(f"{where}solution.files must be a list of 1 or more texts")
    solution_names = solution["files"] if is_texts(solution.get("files")) else []
    check_files(lab, where, base, solution_names, errors, problems)
    if base is None or len(errors) > problems:
        return
    check_spoilers(lab, where, base / STARTERS / lab["id"], base / "solutions" / lab["id"], solution_names, errors)


def check_framework(lab: dict, where: str, base: Path | None, framework: str, errors: list[str]) -> None:
    """The rules of one framework about the starter files."""
    if framework == "docker":
        check_compose(lab, where, base, errors)
    if framework != "jupyter" or not is_texts(lab.get("files")):
        return
    names = [name for name in lab["files"] if name.lower().endswith(".ipynb")]
    if len(names) != 1:
        errors.append(f"{where}files must have exactly one notebook (.ipynb)")
    for name in names:
        text = read_text(base / STARTERS / lab["id"] / name) if base and not outside(name) else None
        if text is None:
            continue
        try:
            cells = notebook_cells(json.loads(text))
        except ValueError as e:
            errors.append(f"{where}files: {name} is not a notebook: {e}")
            continue
        if any(cell.get("outputs") or cell.get("execution_count") for cell in cells):
            errors.append(f"{where}files: {name} has saved outputs, which could show the answer. "
                          "Empty outputs and execution_count in each cell")


def check_compose(lab: dict, where: str, base: Path | None, errors: list[str]) -> None:
    """What only the text of the Compose file shows. `verify` checks the rest, with Docker's own reading of the file."""
    if not is_texts(lab.get("files")) or COMPOSE not in lab["files"]:
        errors.append(f"{where}files must have a {COMPOSE}")
        return
    if base is None:
        return
    for folder in (base / STARTERS / lab["id"], base / "solutions" / lab["id"]):
        for path in (folder.parent, folder, *sorted(folder.rglob("*"))):
            name = path.relative_to(base.parent).as_posix()
            if path.is_symlink():
                errors.append(f"{where}files: {name} is a link, and a lab can't have one: put the files themselves there")
            elif path.name.lower() == ".env":  # also .ENV: it is the same file on macOS and Windows
                errors.append(f"{where}files: remove {name}. Compose reads it, and it can change what runs")
        for path in sorted(folder.glob("*compose*")):
            if path.name != COMPOSE:
                errors.append(f"{where}files: remove {path.name}. Compose could read it too; use only {COMPOSE}")
        errors += [f"{where}files: {problem}" for problem in compose_text_problems(folder / COMPOSE)]


def compose_text_problems(path: Path) -> list[str]:
    """Why this Compose file must not reach Docker, from its text alone. The rules are strict on purpose: they need no
    YAML parser, so they also refuse some harmless files."""
    try:
        text = path.read_bytes().decode("utf-8")
    except FileNotFoundError:
        return []
    except (OSError, UnicodeDecodeError):
        return [f"{COMPOSE} can't be read as UTF-8 text"]
    lines = text.splitlines()
    rules = (
        ("\ufeff" in text or "\0" in text, "must be plain UTF-8 text, without a byte order mark"),
        ("$" in text.replace("$$", ""), "has a $, which Compose fills from the reader's variables: write the value "
                                        "itself, or $$ for a dollar sign"),
        ("\\" in text, "has a backslash, which can spell a setting in code: move such a command to a script file"),
        (YAML_TAG.search(text), "has a YAML tag (a ! before a word), which can spell a setting in code: leave it out"),
        (any(map(DOCUMENT_MARKER.match, lines)), "must be one YAML document: remove the --- or ... line"),
        (any(re.match(r"[\"']?name[\"']?\s*:", line) for line in lines),
         "must have no name of its own: the script gives each copy a project name"),
    )
    problems = [f"{COMPOSE} {why}" for broken, why in rules if broken]
    return problems + [f"{COMPOSE} has the word {word}, of a setting that reads other files: don't use it, also not in "
                       "a comment" for word in dict.fromkeys(READS_FILES.findall(text))]


def check_command(lab: dict, where: str, errors: list[str]) -> None:
    command = lab.get("check_command")
    if not is_text(command):
        errors.append(f"{where}check_command is missing or empty")
    elif SHELL.search(command):
        errors.append(f"{where}check_command must be one command, on one line, without | & ; < > or backticks: "
                      "put the logic in a check file")
    elif VARIABLE.match(command.strip()):
        errors.append(f"{where}check_command must start with a program, not with a variable: "
                      "set the variable in a check file")
    else:
        try:
            shlex.split(command)
        except ValueError as e:
            errors.append(f"{where}check_command can't be read: {e}")


def check_files(lab: dict, where: str, base: Path | None, solution_names: list[str], errors: list[str],
                problems: int) -> None:
    """Every listed file must stay inside the lab folder and exist."""
    starter_names = lab["files"] if is_texts(lab.get("files")) else []
    for field, names in (("files", starter_names), ("solution.files", solution_names)):
        for name in names:
            if outside(name):
                errors.append(f"{where}{field}: {name!r} must stay inside the lab folder")
    if base is None or len(errors) > problems:
        return
    for folder, names in ((STARTERS, starter_names), ("solutions", solution_names)):
        for name in names:
            if not (base / folder / lab["id"] / name).is_file():
                errors.append(f"{where}file is missing: {base.name}/{folder}/{lab['id']}/{name}")


def check_guided(lab: dict, where: str, base: Path | None, errors: list[str], warnings: list[str],
                 problems: int) -> None:
    """The changes to try: each one replaces text that is in the file exactly once."""
    changes = lab.get("experiments") if lab["type"] == "guided-demo" else []
    if lab["type"] == "guided-demo" and (not isinstance(changes, list) or not changes):
        errors.append(f"{where}experiments must be a list of 1 or more changes to try")
        changes = []
    if len(changes) > MAX_EXPERIMENTS:
        warnings.append(f"{where}experiments has {len(changes)} entries; keep {MAX_EXPERIMENTS} or fewer")
    for i, change in enumerate(changes):
        for key in ("file", "from", "to", "see", "why"):
            if not isinstance(change, dict) or not is_text(change.get(key)):
                errors.append(f"{where}experiments[{i}].{key} is missing or empty")
    check_files(lab, where, base, [], errors, problems)
    if base is None or len(errors) > problems:
        return
    for i, change in enumerate(changes):
        here, name = f"{where}experiments[{i}]", change["file"]
        if name not in lab["files"]:
            errors.append(f"{here}.file: {name} is not in files")
            continue
        found = sum(part.count(change["from"]) for part in code_parts(base / STARTERS / lab["id"] / name) or [])
        if change["from"] == change["to"]:
            errors.append(f"{here} changes nothing: from and to are the same")
        elif found != 1:
            errors.append(f"{here}.from {'is in the file more than once' if found else f'is not in {name}'}: "
                          f"{change['from'][:60]!r}")


def check_spoilers(lab: dict, where: str, start: Path, solved: Path, solution_names: list[str],
                   errors: list[str]) -> None:
    """The solution must not leak into the goal, the steps or the hints."""
    known: set[str] = set()
    for name in lab["files"]:
        known.update(squash(line) for line in (code_of(start / name) or "").splitlines())
    fields = {"goal": lab["goal"], "passes_when": lab["passes_when"],
              "steps": " ".join(lab["steps"]), "hints": " ".join(lab["hints"]),
              "self_check": " ".join(lab.get("self_check", []))}
    fields = {key: squash(text) for key, text in fields.items()}
    for name in solution_names:
        text = code_of(solved / name)
        if text is None:
            continue
        mine = code_of(start / name)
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


def run_command(lab: dict, base: Path, command: str) -> str:
    """A command in the lab folder, in a subshell: the reader's terminal stays in the same folder for the next lab."""
    return f"(cd {shlex.quote(base.name)}/{lab['id']} && {command})"


def compose_command(base: Path, lab_id: str) -> str:
    """`docker compose` as the reader runs it. With -p and -f, no file or variable of the reader's can choose another
    project or Compose file."""
    return f"docker compose -p {project_name(base, lab_id)} -f {COMPOSE}"


def check_command_of(lab: dict, base: Path, framework: str) -> str:
    """The command that the reader runs. Only a plain lab brings its own."""
    if framework == "pytest":
        return "python3 -m pytest -q"
    if framework == "jupyter":
        return f"jupyter execute {shlex.quote(notebook_of(lab))}"
    if framework == "docker":
        return f"{compose_command(base, lab['id'])} up --build --exit-code-from {CHECK_SERVICE}"
    return lab["check_command"]


def lab_sheet(spec: dict, base: Path) -> str:
    book, labs, framework = spec["book"], spec["labs"], framework_of(spec)
    out = [f"# Labs: {book['title']}, {book['chapter_title']}", "",
           "**Try each lab before you open the solutions.** Trying and failing first is how the idea stays.", "",
           f"**Setup:** {setup_text(spec)}", "", *install_section(spec),
           "| # | Lab | Type | Time |", "|---|---|---|---|"]
    for lab in labs:
        out.append(f"| {lab['id']} | {cell(lab['title'])} | `{lab['type']}` | {lab['minutes']} min |")
    out.append(f"\n**Total time:** {sum(lab['minutes'] for lab in labs)} minutes")
    if framework != "written":
        out.append("\n**To run a check,** open a terminal in the folder that holds this file. "
                   "Every command below starts from there.")
    for lab in labs:
        out += lab_section(lab, base, framework)
    if spec.get("left_out"):
        out += ["## Concepts with no lab", ""]
        out += [f"- **{e['concept']}**: {e['reason']}" for e in spec["left_out"]]
        out.append("")
    out += ["## Remember it later", "",
            "To test yourself on these ideas and on the whole chapter, make a quiz with `/chapter-deck:practice-chapter`.", ""]
    return "\n".join(out)


def setup_text(spec: dict) -> str:
    """The setup in one line, for the plan and for the lab sheet."""
    setup = spec["setup"]
    if framework_of(spec) == "written":
        return "there is no code and nothing to install. Write your answers in the worksheets, with any text editor."
    install = f" Install it from {setup['install']}." if setup.get("install") else ""
    return f"{setup['language']}. Check that it is installed with `{setup['version_command']}`.{install}"


def install_section(spec: dict) -> list[str]:
    """How the reader installs the tool of a framework, and turns it on."""
    framework = framework_of(spec)
    if framework == "docker":
        return [f"**These labs use Docker Compose.** If you don't have it yet, install it from {DOCKER_INSTALL}, and "
                f"start it. {images_text(spec)}", ""]
    if framework not in INSTALL:
        return []
    return [f"**These labs use {FRAMEWORKS[framework]}.** If you don't have it yet, open a terminal in the folder that "
            "holds this file, and install it there:", "", fenced(INSTALL[framework], "bash"), "",
            "Then turn it on, once in each new terminal: `source .venv/bin/activate` "
            "(on Windows: `.venv\\Scripts\\activate`).", ""]


def images_text(spec: dict) -> str:
    return f"The labs download and run these images: {', '.join(f'`{image}`' for image in spec['setup']['images'])}."


def run_section(lab: dict, base: Path, framework: str) -> list[str]:
    guided = lab["type"] in GUIDED
    out = []
    if framework == "jupyter":
        opened = run_command(lab, base, f"jupyter lab {shlex.quote(notebook_of(lab))}")
        out += ["**Open the notebook:**", "", fenced(opened, "bash"), ""]
        if guided:
            return [*out, "Run all its cells, from the first to the last.", ""]
        out += ["Save the notebook before you run the check.", ""]
    title = "Run it" if guided else "Run the check"
    out += [f"**{title}:**", "", fenced(run_command(lab, base, check_command_of(lab, base, framework)), "bash"), ""]
    if framework == "docker":
        # No -f and no folder, so Compose reads no file: the containers can change the one in the lab folder.
        clean = fenced(f"docker compose -p {project_name(base, lab['id'])} down -v", "bash")
        out += ["**Clean up after each run.** This removes the containers and the data of this lab only:", "", clean, ""]
    return out


def lab_section(lab: dict, base: Path, framework: str) -> list[str]:
    """One lab in the lab sheet."""
    out = ["", f"## {lab['id']}: {lab['title']}", "", f"**Concept:** {concept_of(lab)}  ",
           f"**Type:** `{lab['type']}`: {TYPES[lab['type']]}  ", f"**Time:** {lab['minutes']} minutes", ""]
    if is_text(lab.get("evidence")):
        out += [quoted(lab["evidence"]), ""]
    out += [f"Read again: {lab['look_up']}", "", f"**Your goal:** {lab['goal']}", "", "**Steps:**", ""]
    out += [f"{n}. {step}" for n, step in enumerate(lab["steps"], 1)]
    out += ["", "**Files:**", ""]
    out += [f"- [{name}]({link(base, lab['id'], *Path(name).parts)})" for name in lab["files"]]
    out.append("")
    if framework != "written":
        out += run_section(lab, base, framework)
    if lab["type"] == "guided-demo":
        out += changes_section(lab)
    if lab.get("self_check"):
        out += ["**Check your own answer:**", ""]
        out += [f"- [ ] {question}" for question in lab["self_check"]]
        out += ["", "Then compare it with the model answer in the solutions file. Yours can be different and still be good.", ""]
    out += [f"**It works when:** {lab['passes_when']}", ""]
    hints = lab.get("hints", [])
    for n, hint in enumerate(hints, 1):
        out += details(f"Hint {n} of {len(hints)}", hint)
    return out


def changes_section(lab: dict) -> list[str]:
    out = ["**Try these changes,** one at a time. Before you run it, say what you expect. "
           "Undo each change before the next one.", ""]
    for n, change in enumerate(lab["experiments"], 1):
        language = LANGUAGES.get(Path(change["file"]).suffix.lower(), "")
        out += [f"**Change {n}.** In `{change['file']}`, find:", "", fenced(change["from"], language), "",
                "and write this in its place:", "", fenced(change["to"], language), ""]
        out += details(f"What you will see after change {n}, and why",
                       f"{fenced(change['see'], '')}\n\n{change['why']}")
    return out


def details(summary: str, text: str) -> list[str]:
    return ["<details>", f"<summary>{summary}</summary>", "", text, "", "</details>", ""]


def concept_of(lab: dict) -> str:
    """The concept of a lab. A capstone also names the concepts that it joins."""
    return f"{lab['concept']} ({', '.join(lab['concepts'])})" if lab["type"] == "capstone" else lab["concept"]


def solutions_sheet(spec: dict, base: Path) -> str:
    book = spec["book"]
    out = [f"# Solutions: {book['title']}, {book['chapter_title']}", "",
           "> **Spoiler warning.** These are the answers. Try each lab first, and open its solution only when you "
           "have tried or you are stuck.", ""]
    solved = [lab for lab in spec["labs"] if "solution" in lab]
    if len(solved) < len(spec["labs"]):
        out += ["The guided labs have no solutions: everything in them is ready.", ""]
    if framework_of(spec) == "written":
        out += ["Each one is a model answer, not the only right answer.", ""]
    for lab in solved:
        out += [f"## {lab['id']}: {lab['title']}", "", lab["solution"]["explanation"].strip(), "",
                f"Read again: {lab['look_up']}", ""]
        for name in lab["solution"]["files"]:
            text = code_of(base / "solutions" / lab["id"] / name)
            if text is None:
                raise LabError(f"can't read {base.name}/solutions/{lab['id']}/{name} as text")
            out += [f"### {name}", "", fenced(text, LANGUAGES.get(Path(name).suffix.lower(), "")), ""]
    return "\n".join(out)


# ---------- the reader's copies ----------

def add_files(folder: Path, framework: str) -> None:
    """What the script adds to each copy of a starter."""
    if framework == "pytest" and not any((folder / name).exists() for name in PYTEST_SETTINGS):
        (folder / "pytest.ini").touch()


def starter_bytes(starter: Path, name: str, framework: str, project: str) -> bytes:
    """A starter file as the reader gets it. The Compose file gets a project name: without one, Compose takes the
    name of the folder, and the lab-01 of every book would be the same project."""
    data = (starter / name).read_bytes()
    return f"name: {project}\n".encode() + data if framework == "docker" and name == COMPOSE else data


def project_name(base: Path, lab_id: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", base.name.lower()).strip("-") or "labs"
    return f"{slug}-{lab_id}"


def give_copies(spec: dict, base: Path, fresh: list[str]) -> list[str]:
    """Copy each starter to lab-NN/ unless the reader has it already. Return messages about what was not replaced."""
    messages, framework = [], framework_of(spec)
    for lab in spec["labs"]:
        project = project_name(base, lab["id"])
        starter, mine = base / STARTERS / lab["id"], base / lab["id"]
        if mine.exists() and lab["id"] in fresh:
            old, n = base / f"{lab['id']}-old", 2
            while old.exists():
                old, n = base / f"{lab['id']}-old-{n}", n + 1
            mine.rename(old)
            messages.append(f"moved the old {base.name}/{lab['id']} to {base.name}/{old.name}")
        if not mine.exists():
            shutil.copytree(starter, mine, ignore=shutil.ignore_patterns("__pycache__"))
            add_files(mine, framework)
            for name in lab["files"]:
                (mine / name).write_bytes(starter_bytes(starter, name, framework, project))
        elif any(not (mine / name).is_file() or (mine / name).read_bytes() != starter_bytes(starter, name, framework, project)
                 for name in lab["files"]):
            messages.append(f"kept {base.name}/{lab['id']}: it differs from the starter, so it may hold the reader's work. "
                            f"For a new copy, use --fresh {lab['id']}")
    return messages


# ---------- verifying the labs ----------

def run_check(argv: list[str], cwd: Path, timeout: float, env: dict[str, str] | None = None) -> tuple[int | None, str]:
    """Run one command, with no shell. The exit code is None if it took too long."""
    posix = os.name == "posix"
    try:
        proc = subprocess.Popen(argv, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                                start_new_session=posix, env=env)
    except OSError as e:
        if re.search(r"[\\/]", argv[0]):  # a script of the lab, not a program to install
            missing = isinstance(e, FileNotFoundError)
            reason = "is not in the lab folder" if missing else f"can't be run: {e.strerror}"
            raise LabError(f"{argv[0]} {reason}") from e
        raise NotInstalled(argv[0]) from e
    try:
        output, _ = proc.communicate(timeout=timeout)
    except BaseException as e:  # also Ctrl-C: the program has its own session, so it would keep running
        try:
            if posix:
                os.killpg(proc.pid, signal.SIGKILL)  # the check may have started other programs
            else:
                proc.kill()
        except ProcessLookupError:
            pass
        output, _ = proc.communicate()
        if not isinstance(e, subprocess.TimeoutExpired):
            raise
        return None, output
    return proc.returncode, output


def tail(output: str, lines: int = 12) -> str:
    return "\n".join("      " + line for line in output.strip().splitlines()[-lines:]) or "      (no output)"


@contextlib.contextmanager
def lab_copy(lab: dict, base: Path, framework: str, solved: bool = False, change: dict | None = None):
    """A temporary copy of a lab's starter, with the solution files or one change on top."""
    tmp = tempfile.TemporaryDirectory(prefix="labs-verify-")
    try:
        work = Path(tmp.name).resolve() / lab["id"]
        shutil.copytree(base / STARTERS / lab["id"], work)
        for name in lab["solution"]["files"] if solved else []:
            target = work / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(base / "solutions" / lab["id"] / name, target)
        add_files(work, framework)
        if change:
            make_change(work / change["file"], change)
        yield work
    finally:
        try:
            tmp.cleanup()
        except PermissionError:  # on Linux, what a container makes belongs to root
            print(f"note: could not delete {tmp.name}, a temporary folder: a lab container made files in it that only "
                  "an administrator can delete", file=sys.stderr)


def run_copy(lab: dict, base: Path, runner: Runner, solved: bool = False,
             change: dict | None = None) -> tuple[int | None, str]:
    """Run a lab in a temporary copy of its starter, with the solution files or one change on top."""
    with lab_copy(lab, base, runner.framework, solved, change) as work:
        if runner.framework == "pytest":
            return run_check([*runner.program, "-q"], work, runner.timeout)
        if runner.framework == "jupyter":
            return run_notebook(runner, work, notebook_of(lab))
        if runner.framework == "docker":
            return run_containers(runner, work, project_name(base, lab["id"]))
        code, output = run_check(shlex.split(lab["check_command"]), work, runner.timeout)
        missing = re.search(r"No module named (pytest|jupyter)\b", output) if code else None
        if missing:
            raise NotInstalled(missing[1])
        return code, output


def run_notebook(runner: Runner, work: Path, name: str) -> tuple[int | None, str]:
    """Run a notebook. The output is what its cells show, or the error of the cell that failed."""
    code, output = run_check([*runner.program, "--inplace", name], work, runner.timeout)
    if code != 0:
        return code, COLOURS.sub("", output)
    shown = []
    for cell in notebook_cells(read_json(work / name)):
        for item in cell.get("outputs", []):
            text = item.get("text") or item.get("data", {}).get("text/plain") or ""
            shown.append("".join(text))
    return code, "\n".join(shown)


def docker_compose(work: Path, project: str, *args: str, timeout: float) -> tuple[int | None, str]:
    return run_check(["docker", "compose", "-p", project, "-f", COMPOSE, *args], work, timeout, docker_env())


def read_config(work: Path, project: str, *flags: str):
    """The settings that `docker compose config` prints, or None if they can't be read."""
    code, output = docker_compose(work, project, "config", "--format", "json", *flags, timeout=TOOL_TIMEOUT)
    if code != 0:
        raise LabError(f"docker can't read {COMPOSE}:\n{tail(output)}")
    try:
        return json.loads(output[max(output.find("{"), 0):])  # a warning can come first
    except ValueError:
        return None


def read_services(work: Path, name: str, project: str, images: frozenset[str]) -> dict:
    """The services of the Compose file in `work`, if they may run. Raises LabError if not. Nothing is downloaded or
    started, and no running Docker is needed. `name` is the project of the reader's copy."""
    problems = compose_text_problems(work / COMPOSE)
    if not problems:
        (work / COMPOSE).write_bytes(starter_bytes(work, COMPOSE, "docker", name))  # read it as the reader gets it
        problems = unsafe_as_written(read_config(work, project, "--no-interpolate", "--no-normalize"))
    if not problems:
        settings = read_config(work, project)
        problems = unsafe_settings(settings, project, work, images)
    if problems:
        raise LabError(f"{COMPOSE} is refused, and nothing was started:\n" + "\n".join(f"      {p}" for p in problems))
    return settings["services"]


def plan_images(spec: dict) -> frozenset[str]:
    return frozenset(map(image_name, spec["setup"].get("images") or []))


def check_settings(spec: dict, base: Path) -> None:
    """Read the settings of everything that the reader could run: each starter, solution and change of a Compose lab.
    Nothing is started. Raises LabError with every refusal."""
    refused = []
    for lab in spec["labs"]:
        if lab["type"] in GUIDED:
            forms = [("before any change", {}),
                     *((f"change {n}", {"change": change}) for n, change in enumerate(lab["experiments"], 1))]
        else:
            forms = [("with the starter", {}), ("with the solution", {"solved": True})]
        for label, how in forms:
            with lab_copy(lab, base, "docker", **how) as work:
                try:
                    read_services(work, project_name(base, lab["id"]), f"labs-verify-{secrets.token_hex(6)}",
                                  plan_images(spec))
                except LabError as e:
                    refused.append(f"{lab['id']} ({lab['title']}), {label}: {e}")
    if refused:
        raise LabError("\n".join(refused))


def run_containers(runner: Runner, work: Path, name: str) -> tuple[int | None, str]:
    """Run a Compose lab in a project of its own, and always remove it again. Raises LabError if it is not safe."""
    project, work = f"labs-verify-{secrets.token_hex(6)}", work.resolve()

    def compose(*args: str, timeout: float) -> tuple[int | None, str]:
        return docker_compose(work, project, *args, timeout=timeout)

    services = read_services(work, name, project, runner.images)
    # A copy of the checked file, for `down`. The containers can change the one in the lab folder, but not this one:
    # no setting may mount a folder above the lab.
    shutil.copyfile(work / COMPOSE, work.parent / COMPOSE)
    downloads = [["build"]] if any(service.get("build") for service in services.values()) else []
    if any(service.get("image") for service in services.values()):
        downloads.insert(0, ["pull", "--ignore-buildable", "--policy", "missing"])
    result, finished = (None, ""), False
    try:
        for args in downloads:
            code, output = compose(*args, timeout=DOWNLOAD_TIMEOUT)
            if code != 0:
                why = f"took more than {DOWNLOAD_TIMEOUT} seconds" if code is None else f"failed (exit {code})"
                raise LabError(f"the download or build of the images {why}:\n{tail(output)}")
        result = compose("up", "--build", "--no-color", "--exit-code-from", CHECK_SERVICE, timeout=runner.timeout)
        finished = True
    finally:
        code, output = docker_compose(work.parent, project, "down", "-v", "--rmi", "local", "--remove-orphans",
                                      "--timeout", "5", timeout=CLEANUP_TIMEOUT)
        if code != 0:
            message = (f"could not clean up. Run this: docker compose -p {project} down -v --rmi local --remove-orphans\n"
                       f"{tail(output)}")
            if finished:
                raise LabError(message)
            print(message, file=sys.stderr)  # don't hide the problem that came first
    return result


def docker_env() -> dict[str, str]:
    return {key: value for key, value in os.environ.items() if DOCKER_ENV.match(key)}


# ---------- what a Compose lab may do ----------

def services_of(settings) -> dict | None:
    services = settings.get("services") if isinstance(settings, dict) else None
    return services if isinstance(services, dict) and all(isinstance(s, dict) for s in services.values()) else None


def not_the_labs_own(kind: str, key: str) -> str:
    return f"{kind} '{key}' must belong to the lab only: no name, driver, options or 'external'"


def unknown_settings(settings: dict, services: dict) -> list[str]:
    """The settings that are not on the allow-lists."""
    problems = [f"'{key}' is not allowed in a lab" for key, value in settings.items()
                if value and key not in ("name", "services", "volumes", "networks") and not key.startswith("x-")]
    for kind, allowed in (("volume", VOLUME_KEYS), ("network", NETWORK_KEYS)):
        problems += [not_the_labs_own(kind, key) for key, value in (settings.get(f"{kind}s") or {}).items()
                     if any(value[name] and name not in allowed for name in value or {})]
    for name, service in services.items():
        problems += [f"service '{name}': '{key}' is not allowed in a lab"
                     for key, value in service.items() if value and key not in SERVICE_KEYS]
        build = service.get("build")
        if isinstance(build, dict):
            problems += [f"service '{name}': build: '{key}' is not allowed in a lab"
                         for key, value in build.items() if value and key not in BUILD_KEYS]
    return problems


def has_variable(value) -> bool:
    """Whether a text anywhere in the settings has a $ that is not part of $$."""
    if isinstance(value, dict):
        return any(map(has_variable, [*value, *value.values()]))
    if isinstance(value, list):
        return any(map(has_variable, value))
    return isinstance(value, str) and "$" in value.replace("$$", "")


def without_value(entries) -> list[str]:
    """The names in `environment` or `args` that take their value from the shell of whoever runs Compose."""
    if isinstance(entries, dict):
        return [name for name, value in entries.items() if value is None]
    return [str(entry) for entry in entries or [] if "=" not in str(entry)]


def unsafe_as_written(settings) -> list[str]:
    """Why the settings, as the file writes them, must not run. The final settings can leave out what shows here: a
    file that is read, a service behind a profile, or a name that takes its value from the reader's shell."""
    services = services_of(settings)
    if services is None:
        return [f"docker printed no services for {COMPOSE}"]
    problems = unknown_settings(settings, services)
    if has_variable(settings):
        problems.append(f"{COMPOSE} has a $, which Compose fills from the reader's variables")
    for name, service in services.items():
        build = service.get("build")
        args = build.get("args") if isinstance(build, dict) else None
        problems += [f"service '{name}': {variable} in {where} has no value, so the reader's own would be used"
                     for where, entries in (("environment", service.get("environment")), ("args", args))
                     for variable in without_value(entries)]
    return problems


def unsafe_settings(settings, project: str, work: Path, images: frozenset[str]) -> list[str]:
    """Why these settings (the JSON of `docker compose config`) must not run. Empty if they are safe."""
    services = services_of(settings)
    if services is None:
        return [f"docker printed no services for {COMPOSE}"]
    problems = unknown_settings(settings, services)
    if CHECK_SERVICE not in services:
        problems.append(f"it needs a service named '{CHECK_SERVICE}', whose exit code is the result")
    for kind, drivers in (("volume", ("local",)), ("network", ("bridge",))):
        for key, value in (settings.get(f"{kind}s") or {}).items():
            value = value or {}
            if value.get("name", f"{project}_{key}") != f"{project}_{key}" or value.get("driver", drivers[0]) not in drivers:
                problems.append(not_the_labs_own(kind, key))
    for name, service in services.items():
        problems += [f"service '{name}': {problem}" for problem in unsafe_service(service, work, images)]
    return list(dict.fromkeys(problems))


def unsafe_service(service: dict, work: Path, images: frozenset[str]) -> list[str]:
    problems = []
    for volume in service.get("volumes") or []:
        if volume.get("type") == "bind":
            if not inside(volume.get("source"), work):
                problems.append(f"the folder {volume.get('source')} is outside the lab")
        elif volume.get("type") not in ("volume", "tmpfs"):
            problems.append(f"a volume of the type '{volume.get('type')}' is not allowed in a lab")
    for port in service.get("ports") or []:
        if port.get("host_ip") not in ("127.0.0.1", "::1"):
            problems.append(f"port {port.get('target')} is open to the network: write \"127.0.0.1:8080:{port.get('target')}\"")
    if service.get("build"):
        if service.get("image"):
            problems.append("use image or build, not image and build: the new image could replace one of the reader's")
        problems += unsafe_build(service["build"], work, images)
    elif image_name(str(service.get("image"))) not in images:
        problems.append(f"the plan doesn't name the image {service.get('image')} (setup.images)")
    return problems


def unsafe_build(build: dict, work: Path, images: frozenset[str]) -> list[str]:
    context = str(build.get("context"))
    file = Path(context) / str(build.get("dockerfile") or "Dockerfile")
    if not inside(context, work) or not inside(str(file), work):
        return [f"build: {file} is outside the lab"]
    text = read_text(file)
    if text is None:
        return [f"build: can't read {file.name}"]
    return dockerfile_problems(text, images)


def inside(path, work: Path) -> bool:
    return is_text(path) and Path(path).is_absolute() and Path(path).resolve().is_relative_to(work)


def image_name(name: str) -> str:
    """One way to write an image name: `postgres` is `docker.io/library/postgres:latest`."""
    name = name.removeprefix("docker.io/").removeprefix("library/")
    return name if "@" in name or ":" in name.rsplit("/", 1)[-1] else f"{name}:latest"


def dockerfile_problems(text: str, images: frozenset[str]) -> list[str]:
    """Images in a Dockerfile that the plan doesn't name: in FROM, in COPY --from and in RUN --mount."""
    used = re.findall(r"(?im)^\s*#\s*syntax\s*=\s*(\S+)", text)
    problems = ["a Dockerfile in a lab can't change the escape character"] if re.search(r"(?im)^\s*#\s*escape\s*=", text) else []
    lines = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
    stages: set[str] = set()
    for line in re.sub(r"\\[ \t]*\n", " ", lines).splitlines():
        words = line.split()
        if not words:
            continue
        if words[0].upper() == "FROM":
            names = [word for word in words[1:] if not word.startswith("--")]
            if names and names[0].casefold() not in stages | {"scratch"}:
                used.append(names[0])
            if len(names) == 3:
                stages.add(names[2].casefold())
        else:
            found = re.findall(r"--from=(\S+)", line) + re.findall(r"--mount=\S*?\bfrom=([^,\s]+)", line)
            used += [name for name in found if name.casefold() not in stages and not name.isdigit()]
    for name in used:
        name = name.strip("\"'")
        if "$" in name:
            problems.append(f"write the image name in the Dockerfile without a variable: {name}")
        elif image_name(name) not in images:
            problems.append(f"the plan doesn't name the image {name} in the Dockerfile (setup.images)")
    return problems


def make_change(path: Path, change: dict) -> None:
    if path.suffix.lower() != ".ipynb":
        path.write_text(path.read_text("utf-8").replace(change["from"], change["to"]), "utf-8")
        return
    book = read_json(path)
    for cell in notebook_cells(book):
        cell["source"] = cell_source(cell).replace(change["from"], change["to"])
    path.write_text(json.dumps(book), "utf-8")


def verify_lab(lab: dict, base: Path, runner: Runner) -> list[str]:
    """Run the lab on temporary copies. Return the problems found, empty if the lab works."""
    if lab["type"] in GUIDED:
        return verify_guided(lab, base, runner)
    problems = []
    for label in ("solution", "starter"):
        code, output = run_copy(lab, base, runner, solved=label == "solution")
        must_pass = label == "solution" or lab["type"] == "refactor"
        if code is None:
            problems.append(f"with the {label}: the check timed out after {runner.timeout:g} seconds\n{tail(output)}")
        elif must_pass and code != 0:
            problems.append(f"with the {label}: the check failed (exit {code}) but it must pass\n{tail(output)}")
        elif not must_pass and code == 0:
            problems.append(f"with the {label}: the check passed but it must fail, or it checks nothing")
        elif not must_pass and runner.framework == "pytest" and code != 1:  # 1 is the only code for "a test failed"
            problems.append(f"with the {label}: the tests never ran (exit {code}), so they show nothing\n{tail(output)}")
    return problems


def verify_guided(lab: dict, base: Path, runner: Runner) -> list[str]:
    """The code must run as it is, and each change must show something that was not there before."""
    code, before = run_copy(lab, base, runner)
    if code is None:
        return [f"before any change: it timed out after {runner.timeout:g} seconds\n{tail(before)}"]
    if code != 0:
        return [f"before any change: it failed (exit {code}) but it must run\n{tail(before)}"]
    problems = []
    for n, change in enumerate(lab["experiments"], 1):
        see = change["see"]
        if see in before:
            problems.append(f"change {n}: {see!r} is in the output before the change too, so it shows nothing new")
            continue
        code, after = run_copy(lab, base, runner, change=change)
        if code is None:
            problems.append(f"change {n}: it timed out after {runner.timeout:g} seconds\n{tail(after)}")
        elif see not in after:
            problems.append(f"change {n}: {see!r} is not in the output\n{tail(after)}")
    return problems


# ---------- the tools of the frameworks ----------

def try_tool(argv: list[str], cwd: Path) -> tuple[bool, str]:
    """Run a tool once. Return whether it works, and the last line that it printed."""
    try:
        code, output = run_check(argv, cwd, TOOL_TIMEOUT)
    except NotInstalled:
        return False, ""
    except LabError as e:
        return False, str(e)
    lines = COLOURS.sub("", output).strip().splitlines()
    return code == 0, lines[-1].strip() if lines else ""


def find_docker() -> tuple[list[str], str]:
    here = Path.cwd()
    works, said = try_tool(["docker", "compose", "version"], here)
    if not works:
        why = f"Docker has no Compose: {said}" if said else "not installed"
        raise NotReady(f"{why}\n  To install it, see {DOCKER_INSTALL}")
    version = re.search(r"\bv?(\d+)\.(\d+)\.\d+", said)
    if not version or (int(version[1]), int(version[2])) < COMPOSE_NEEDED:
        raise NotReady(f"Docker Compose {'.'.join(map(str, COMPOSE_NEEDED))} or newer is needed, and `docker compose "
                       f"version` says: {said or 'nothing'}\n  To update it, see {DOCKER_INSTALL}")
    if not try_tool(["docker", "info"], here)[0]:
        raise NotRunning("Docker is installed, but it isn't running\n  Start Docker (Docker Desktop, or its service), "
                         "and try again")
    return ["docker", "compose"], f"{said}, running"


def find_tool(name: str, folder: Path) -> tuple[list[str], str]:
    """Find a tool that works, on PATH or in <folder>/.venv. Return its command and a note. Raises NotReady.

    It runs the tool: an installed tool can still be broken, for example Jupyter without a kernel.
    """
    if name == "docker":
        return find_docker()
    scripts = folder.absolute() / ".venv" / ("Scripts" if os.name == "nt" else "bin")
    program, command = {"pytest": ("python3", ["-m", "pytest"]), "jupyter": ("jupyter", ["execute"])}[name]
    local = scripts / (program if name == "jupyter" else "python")
    if os.name == "nt":
        local = local.with_suffix(".exe")
    reasons = []
    with tempfile.TemporaryDirectory(prefix="labs-tools-") as tmp:
        test = ["--version"]
        if name == "jupyter":
            code = {"cell_type": "code", "id": "one", "metadata": {}, "source": "1", "outputs": [], "execution_count": None}
            (Path(tmp) / "test.ipynb").write_text(
                json.dumps({"cells": [code], "metadata": {}, "nbformat": 4, "nbformat_minor": 5}), "utf-8")
            test = ["test.ipynb"]
        for first, place in ((program, "on PATH"), (str(local), f"in {folder / '.venv'}")):
            if first == str(local) and not local.exists():
                continue
            works, said = try_tool([first, *command, *test], Path(tmp))
            if works:
                return [first, *command], place
            if said:
                reasons.append(said)
    raise NotReady(f"{'; '.join(reasons) or 'not installed'}\n  To install it, run this in {folder}: {INSTALL[name]}")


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
    where = f"**Language and setup:** {setup_text(spec)}"
    if setup.get("found"):
        where += f" Found on this machine: {setup['found']}."
    framework = FRAMEWORKS[framework_of(spec)] + (f". {images_text(spec)}" if framework_of(spec) == "docker" else "")
    lines += [where, "", f"**Framework:** {framework}", "", f"**Mode:** {MODES[spec.get('mode', 'exercise')]}", ""]
    lines += ["| # | Concept | Type | What you will do | How you will know it works | Time |",
              "|---|---|---|---|---|---|"]
    for lab in spec["labs"]:
        lines.append(f"| {lab['id']} | {cell(concept_of(lab))} | `{lab['type']}` | {cell(lab['goal'])} | "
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
    if framework_of(spec) == "docker":  # no check, no command: the sheet gets one only for settings that were read
        try:
            find_docker()
        except NotRunning:
            pass  # `docker compose config` needs no running Docker
        except NotReady as e:
            print(f"not written: the settings of these Docker labs can't be checked here: {e}")
            return EXIT_SKIPPED
        check_settings(spec, base)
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
    if framework_of(spec) == "written":
        print(f"not run: {', '.join(lab['id'] for lab in spec['labs'])}. Written labs have no code, so there is nothing "
              "to run. Read each model answer against its self_check list yourself")
        return 0
    framework, program = framework_of(spec), None
    if framework != "plain":
        try:
            program, _ = find_tool(framework, args.spec.parent)
        except NotReady as e:
            if isinstance(e, NotRunning):
                check_settings(spec, base)  # a refusal must not wait until Docker runs
            print(f"skipped: {', '.join(lab['id'] for lab in spec['labs'])}: {framework} is not ready here: {e}\n"
                  "These labs were not tested on this machine.")
            return EXIT_SKIPPED
    runner = Runner(framework, program, args.timeout, plan_images(spec))
    failed = skipped = 0
    for lab in spec["labs"]:
        try:
            problems = verify_lab(lab, base, runner)
        except NotInstalled as e:
            skipped += 1
            print(f"skipped: {lab['id']} needs '{e}', which is not installed here. "
                  "This lab was not tested on this machine.")
            continue
        except LabError as e:
            problems = [str(e)]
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
    guided = any(lab["type"] in GUIDED for lab in spec["labs"])
    print(f"ok: {count} lab{'s' * (count != 1)} verified: each check passes with its solution and fails with its starter"
          + ("; each guided lab runs, and its changes show what they say" if guided else ""))
    return 0


def cmd_tools(args) -> int:
    for name in (*INSTALL, "docker"):
        try:
            _, note = find_tool(name, args.folder)
            print(f"{name}: ready, {note}")
        except NotReady as e:
            print(f"{name}: not ready: {e}")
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

    c = sub.add_parser("tools", help="run pytest, Jupyter and Docker once to see which of them work here")
    c.add_argument("--folder", type=Path, default=Path("chapter-labs"),
                   help="the folder of the labs, which can hold a .venv (default chapter-labs)")
    c.set_defaults(func=cmd_tools)

    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except KeyboardInterrupt:
        print("stopped", file=sys.stderr)
        return 130
    except LabError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1


def stop(number, _frame):
    """End like Ctrl-C, so that `verify` still removes its containers."""
    raise SystemExit(128 + number)


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, stop)
    sys.exit(main())
