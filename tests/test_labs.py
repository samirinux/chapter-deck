"""Tests for plugins/chapter-deck/skills/lab-chapter/scripts/labs.py.

The labs here are tiny Python labs built in a temporary folder, so `verify` is tested for real.
"""

import contextlib
import importlib.util
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

SKILLS = Path(__file__).resolve().parents[1] / "plugins/chapter-deck/skills"
SKILL = SKILLS / "lab-chapter"
EXAMPLES = SKILL / "examples"
CHAPTER = SKILLS / "summarize-chapter/examples/sample-chapter.md"
EVALS = Path(__file__).resolve().parent / "evals"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


render_quiz = load("render_quiz", SKILLS / "practice-chapter/scripts/render_quiz.py")
labs = load("labs", SKILL / "scripts/labs.py")

STARTER = "def add(a, b):\n    total = int(a) - int(b)\n    return total\n"
SOLUTION = "def add(a, b):\n    total = int(a) + int(b)\n    return total\n"
FIXED_LINE = "total = int(a) + int(b)"
TESTS = (
    "import unittest\n\nfrom calc import add\n\n\nclass AddTests(unittest.TestCase):\n"
    "    def test_add(self):\n        self.assertEqual(add(2, 3), 5)\n\n\n"
    'if __name__ == "__main__":\n    unittest.main()\n'
)
SLOW_TESTS = TESTS.replace("import unittest\n", "import time\nimport unittest\n").replace(
    "    def test_add(self):\n", "    def test_add(self):\n        time.sleep(30)\n")
MESSY = "def add(a, b):\n    t = int(a)\n    t = t + int(b)\n    return t\n"
CLEAN = "def add(a, b):\n    return int(a) + int(b)\n"
COMMAND = "python3 -m unittest test_calc"


def plan_lab(n=1, **over):
    lab = {"id": f"lab-{n:02d}", "concept": f"CONCEPT-{n}", "title": f"Title {n}", "type": "debug-the-broken-code",
           "goal": f"GOAL-{n}: fix the bug.", "passes_when": f"PASSES-{n}: the tests pass.", "minutes": 10,
           "evidence": "the cache", "look_up": f"LOOKUP-{n}"}
    lab.update(over)
    return lab


def plan(n=1, **over):
    spec = {"book": {"title": "B", "chapter_title": "C", "chapter_number": 1, "source": "c.md"},
            "status": "proposed", "reader_context": "Writes Python.",
            "setup": {"language": "Python 3.11 or newer", "version_command": "python3 --version",
                      "install": "https://www.python.org/downloads/", "found": "Python 3.13.1"},
            "labs": [plan_lab(i) for i in range(1, n + 1)], "left_out": []}
    spec.update(over)
    return spec


def build_lab(n=1, **over):
    return plan_lab(n, steps=[f"STEP-{n}: run the tests.", "Read the failure."], files=["calc.py", "test_calc.py"],
                    check_command=COMMAND, hints=[f"HINT-{n}: look at the operator."],
                    solution={"explanation": f"SOLUTION-EXPLANATION-{n}: it must add.", "files": ["calc.py"]}, **over)


def approved(n=1, **over):
    spec = plan(n, status="approved", **over)
    spec["labs"] = [build_lab(i) for i in range(1, n + 1)]
    return spec


class Workspace(unittest.TestCase):
    """A temporary folder with b-ch01.labs.json beside the folder b-ch01/ that holds the lab files."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.spec_path = self.dir / "b-ch01.labs.json"
        self.base = self.dir / "b-ch01"

    def put(self, lab_id, starter, solution):
        for folder, files in ((self.base / "starters" / lab_id, starter), (self.base / "solutions" / lab_id, solution)):
            for name, text in files.items():
                (folder / name).parent.mkdir(parents=True, exist_ok=True)
                (folder / name).write_text(text, "utf-8")

    def save(self, spec, starter=None, solution=None):
        """Write the spec, and the same files for every lab in it."""
        self.spec_path.write_text(json.dumps(spec), "utf-8")
        for lab in spec["labs"] if isinstance(spec.get("labs"), list) else []:
            self.put(lab["id"], starter if starter is not None else {"calc.py": STARTER, "test_calc.py": TESTS},
                     solution if solution is not None else {"calc.py": SOLUTION})
        return self.spec_path

    def run_cli(self, *args, code=0):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            got = labs.main([str(a) for a in args])
        self.assertEqual(got, code, out.getvalue() + err.getvalue())
        return out.getvalue() + err.getvalue()

    def errors(self, spec, source=None):
        return "\n".join(labs.check(spec, source, self.base)[0])

    def warnings(self, spec):
        return "\n".join(labs.check(spec, None, self.base)[1])

    def snapshot(self):
        return {str(p.relative_to(self.dir)): p.read_bytes() for p in sorted(self.dir.rglob("*")) if p.is_file()}


class CheckPlanTests(Workspace):
    def test_minimal_proposed_spec_is_valid(self):
        self.assertEqual(labs.check(plan()), ([], []))

    def test_missing_fields_are_all_reported(self):
        errors = self.errors({"book": {}, "status": "proposed", "setup": {}, "labs": [{}]})
        for needle in ("book.title", "book.chapter_title", "book.source", "setup.language", "setup.version_command",
                       "labs[0].id", "labs[0].concept", "labs[0].title", "labs[0].type", "labs[0].goal",
                       "labs[0].passes_when", "labs[0].minutes", "labs[0].evidence", "labs[0].look_up"):
            self.assertIn(needle, errors)

    def test_wrong_types_are_errors_not_crashes(self):
        for spec in ([], "x", {"book": 1, "labs": "x"}, {"labs": [3]}, {"labs": [{"id": []}]},
                     {"status": 1, "setup": [], "left_out": 5}, plan(left_out="x"), plan(labs=[])):
            self.assertTrue(labs.check(spec)[0], spec)

    def test_status_must_be_proposed_or_approved(self):
        self.assertIn("status", self.errors(plan(status="done")))
        self.assertIn("status", self.errors({k: v for k, v in plan().items() if k != "status"}))

    def test_unknown_type(self):
        spec = plan()
        spec["labs"][0]["type"] = "essay"
        self.assertIn("type must be one of", self.errors(spec))

    def test_every_documented_type_is_accepted(self):
        for kind in ("predict-then-run", "fill-in-the-gap", "debug-the-broken-code", "small-build", "refactor"):
            self.assertEqual(labs.check(plan(labs=[plan_lab(1, type=kind)])), ([], []), kind)

    def test_ids_are_numbered_and_unique(self):
        spec = plan(2)
        spec["labs"][1]["id"] = "lab-01"
        self.assertIn("'lab-01' is used twice", self.errors(spec))
        for bad in ("lab-1", "lab1", "Lab-01", "lab-001", "task-01"):
            spec["labs"][1]["id"] = bad
            self.assertIn("labs[1].id", self.errors(spec), bad)

    def test_minutes_is_a_whole_number_of_one_or_more(self):
        for bad in (0, -5, "10", 1.5, True, None):
            spec = plan()
            spec["labs"][0]["minutes"] = bad
            self.assertIn("labs[0].minutes", self.errors(spec), repr(bad))

    def test_length_warnings(self):
        warnings = "\n".join(labs.check(plan(7))[1])
        self.assertIn("7 labs", warnings)
        spec = plan()
        spec["labs"][0]["minutes"] = 61
        self.assertIn("60", self.warnings(spec))
        spec = plan(5)
        for lab in spec["labs"]:
            lab["minutes"] = 30
        self.assertIn("120", self.warnings(spec))

    def test_invented_evidence_is_an_error(self):
        self.assertIn("evidence is not in the source", self.errors(plan(), "Nothing here."))

    def test_evidence_survives_line_breaks_markdown_and_curly_quotes(self):
        spec = plan()
        spec["labs"][0]["evidence"] = "it's a cache hit, the application wins"
        self.assertEqual(self.errors(spec, "So it\u2019s a *cache\nhit*, the appli-\ncation wins."), "")

    def test_flatten_is_the_same_as_in_the_quiz_renderer(self):
        for text in ("It\u2019s a *cache*\nhit \u2014 the appli-\ncation", "read-\nheavy `x`_y_", "\u201cQuoted\u201d  text\u00ad",
                     "plain"):
            self.assertEqual(labs.flatten(text), render_quiz.flatten(text), repr(text))

    def test_evidence_is_optional_only_for_general_knowledge(self):
        spec = plan()
        del spec["labs"][0]["evidence"]
        self.assertIn("labs[0].evidence", self.errors(spec))
        spec["book"]["general_knowledge"] = True
        self.assertEqual(self.errors(spec), "")

    def test_left_out_needs_a_concept_and_a_reason(self):
        spec = plan(left_out=[{"concept": "History"}, {"reason": "No code"}, "x"])
        errors = self.errors(spec)
        for needle in ("left_out[0].reason", "left_out[1].concept", "left_out[2]"):
            self.assertIn(needle, errors)
        self.assertEqual(self.errors(plan(left_out=[{"concept": "History", "reason": "Nothing to run"}])), "")

    def test_a_proposed_spec_needs_no_build_fields(self):
        self.assertEqual(self.errors(plan(3)), "")


    def test_optional_text_fields_must_be_text_when_present(self):
        for where, key in (("setup", "install"), ("setup", "found"), (None, "reader_context")):
            spec = plan()
            (spec[where] if where else spec)[key] = 5
            self.assertIn(f"{key} must be text", self.errors(spec), key)

    def test_check_reads_the_words_of_an_html_chapter(self):
        self.save(plan())
        page = self.dir / "chapter.html"
        page.write_text("<p>Use the <em>cache</em>.</p>", "utf-8")
        self.assertIn("evidence checked against the source",
                      self.run_cli("check", self.spec_path, "--source", page))

    def test_check_rejects_a_quote_that_an_html_chapter_does_not_have(self):
        self.save(plan())
        page = self.dir / "chapter.html"
        page.write_text("<p>Use the <em>index</em>.</p>", "utf-8")
        self.assertIn("evidence is not in the source",
                      self.run_cli("check", self.spec_path, "--source", page, code=1))

    def test_check_reports_a_broken_word_chapter(self):
        self.save(plan())
        broken = self.dir / "chapter.docx"
        broken.write_text("not a zip file", "utf-8")
        self.assertIn("not a Word document",
                      self.run_cli("check", self.spec_path, "--source", broken, code=1))

    def test_check_prints_warnings_and_reports_unreadable_sources(self):
        self.save(plan(7))
        out = self.run_cli("check", self.spec_path)
        self.assertIn("warning: 7 labs", out)
        self.assertIn("ok: 7 labs", out)
        self.assertIn("evidence NOT checked", out)
        binary = self.dir / "chapter.bin"
        binary.write_bytes(b"\xff\xfe\x00bad")
        self.assertIn("can't read", self.run_cli("check", self.spec_path, "--source", binary, code=1))


class CheckApprovedTests(Workspace):
    def setUp(self):
        super().setUp()
        self.spec = approved()
        self.save(self.spec)

    def test_minimal_approved_spec_is_valid(self):
        self.assertEqual(labs.check(self.spec, None, self.base), ([], []))

    def test_build_fields_are_required_once_approved(self):
        spec = approved()
        spec["labs"][0] = plan_lab(1)
        errors = self.errors(spec)
        for needle in ("steps", "files", "check_command", "hints", "solution.explanation", "solution.files"):
            self.assertIn(f"labs[0].{needle}", errors)

    def test_wrong_build_types_are_errors_not_crashes(self):
        for field, bad in (("steps", "x"), ("files", [1]), ("hints", {}), ("solution", []), ("check_command", 3)):
            spec = approved()
            spec["labs"][0][field] = bad
            self.assertIn(f"labs[0].{field}", self.errors(spec), field)

    def test_missing_starter_and_solution_files(self):
        (self.base / "starters/lab-01/test_calc.py").unlink()
        (self.base / "solutions/lab-01/calc.py").unlink()
        errors = self.errors(self.spec)
        self.assertIn("b-ch01/starters/lab-01/test_calc.py", errors.replace("\\", "/"))
        self.assertIn("b-ch01/solutions/lab-01/calc.py", errors.replace("\\", "/"))

    def test_paths_must_stay_inside_the_lab_folder(self):
        for where, bad in (("files", "../outside.py"), ("files", "/etc/hosts"), ("solution", "../x.py"),
                           ("solution", "/abs.py"), ("files", "a/../../b.py")):
            spec = approved()
            if where == "files":
                spec["labs"][0]["files"].append(bad)
            else:
                spec["labs"][0]["solution"]["files"].append(bad)
            self.assertIn("inside", self.errors(spec), bad)

    def test_check_command_must_be_one_command(self):
        for bad in ("python3 a.py | cat", "python3 a.py && echo x", "python3 a.py; echo x", "python3 a.py > out",
                    "python3 a.py < in", "python3 `echo a`", "python3 $(echo a)", "   "):
            spec = approved()
            spec["labs"][0]["check_command"] = bad
            self.assertIn("check_command", self.errors(spec), bad)

    def test_a_solution_that_is_the_same_as_the_starter_is_an_error(self):
        (self.base / "solutions/lab-01/calc.py").write_text(STARTER, "utf-8")
        self.assertIn("same as the starter", self.errors(self.spec))

    def test_solution_code_in_goal_steps_or_hints_is_an_error(self):
        for field in ("goal", "passes_when", "steps", "hints"):
            spec = approved()
            lab = spec["labs"][0]
            leak = f"Write {FIXED_LINE} and run it."
            lab[field] = lab[field] + [leak] if isinstance(lab[field], list) else leak
            self.assertIn("solution", self.errors(spec), field)

    def test_lines_that_the_starter_already_has_are_not_spoilers(self):
        spec = approved()
        spec["labs"][0]["hints"].append("The function returns total at the end: return total.")
        self.assertEqual(self.errors(spec), "")

    def test_short_solution_lines_are_not_spoilers(self):
        (self.base / "solutions/lab-01/calc.py").write_text(SOLUTION + "x = 1\n", "utf-8")
        spec = approved()
        spec["labs"][0]["hints"].append("Think about x = 1 for a while.")
        self.assertEqual(self.errors(spec), "")

    def test_a_prediction_in_a_hint_is_an_error(self):
        spec = approved()
        spec["labs"][0].update(type="predict-then-run", files=["calc.py", "prediction.txt", "check.py"],
                               solution={"explanation": "E", "files": ["prediction.txt"]})
        self.put("lab-01", {"calc.py": SOLUTION, "prediction.txt": "", "check.py": "print(1)\n"},
                 {"prediction.txt": "95 percent\n"})
        self.assertEqual(self.errors(spec), "")
        spec["labs"][0]["hints"].append("The answer is 95 percent, so check the ratio.")
        self.assertIn("solution", self.errors(spec))

    def test_too_many_hints_or_steps_warn(self):
        spec = approved()
        spec["labs"][0]["hints"] = [f"Think {i}." for i in range(4)]
        self.assertIn("hints", self.warnings(spec))
        spec = approved()
        spec["labs"][0]["steps"] = [f"Do {i}." for i in range(9)]
        self.assertIn("steps", self.warnings(spec))


    def test_files_that_are_not_text_are_left_out_of_the_spoiler_check(self):
        (self.base / "solutions/lab-01/calc.py").write_bytes(b"\xff\xfe not text")
        (self.base / "starters/lab-01/other.bin").write_bytes(b"\xff\xfe")
        spec = approved()
        spec["labs"][0]["files"].append("other.bin")
        self.assertEqual(self.errors(spec), "")

    def test_cli_derives_the_lab_folder_from_the_spec_name(self):
        self.assertIn("ok:", self.run_cli("check", self.spec_path))
        (self.base / "starters/lab-01/calc.py").unlink()
        self.assertIn("calc.py", self.run_cli("check", self.spec_path, code=1))


class PlanTests(Workspace):
    def setUp(self):
        super().setUp()
        self.spec = approved(2, left_out=[{"concept": "LEFT-CONCEPT", "reason": "LEFT-REASON"}])
        self.spec["labs"][1]["minutes"] = 25
        self.save(self.spec)

    def test_every_lab_is_listed_with_its_type_check_and_time(self):
        out = self.run_cli("plan", self.spec_path)
        for needle in ("CONCEPT-1", "CONCEPT-2", "debug-the-broken-code", "GOAL-1", "PASSES-2", "10", "25"):
            self.assertIn(needle, out)

    def test_total_setup_and_left_out_concepts_are_shown(self):
        out = self.run_cli("plan", self.spec_path)
        for needle in ("35 minutes", "Python 3.11 or newer", "python3 --version", "Python 3.13.1",
                       "LEFT-CONCEPT", "LEFT-REASON"):
            self.assertIn(needle, out)

    def test_solutions_and_build_fields_are_never_shown(self):
        out = self.run_cli("plan", self.spec_path)
        for secret in ("STEP-", "HINT-", "SOLUTION-EXPLANATION", FIXED_LINE, "calc.py", COMMAND):
            self.assertNotIn(secret, out)

    def test_a_proposed_spec_can_be_shown(self):
        self.save(plan(3))
        self.assertIn("CONCEPT-3", self.run_cli("plan", self.spec_path))

    def test_a_spec_with_errors_is_refused(self):
        bad = plan()
        bad["labs"][0]["type"] = "essay"
        self.save(bad)
        self.assertIn("type must be one of", self.run_cli("plan", self.spec_path, code=1))

    def test_broken_files_fail_clearly(self):
        self.spec_path.write_text("{oops", "utf-8")
        self.assertIn("b-ch01.labs.json", self.run_cli("plan", self.spec_path, code=1))
        self.assertIn("can't read", self.run_cli("plan", self.dir / "none.labs.json", code=1))


class RenderTests(Workspace):
    def setUp(self):
        super().setUp()
        self.spec = approved(2)
        self.spec["labs"][0]["evidence"] = "EVIDENCE-QUOTE"
        self.save(self.spec)

    def render(self):
        self.run_cli("render", self.spec_path)
        return (self.dir / "b-ch01.lab.md").read_text("utf-8"), (self.dir / "b-ch01.solutions.md").read_text("utf-8")

    def test_a_proposed_plan_is_refused_and_nothing_is_written(self):
        self.save(plan())
        self.assertIn("approved", self.run_cli("render", self.spec_path, code=1))
        self.assertEqual(list(self.dir.glob("*.md")), [])

    def test_the_refusal_does_not_ask_again_when_the_reader_said_not_to_wait(self):
        self.save(plan())
        for command in ("render", "verify"):
            self.assertIn("said not to wait", self.run_cli(command, self.spec_path, code=1))

    def test_a_spec_with_errors_is_refused(self):
        spec = approved()
        spec["labs"][0]["check_command"] = "python3 a.py | cat"
        self.save(spec)
        self.run_cli("render", self.spec_path, code=1)
        self.assertEqual(list(self.dir.glob("*.md")), [])

    def test_files_are_written_beside_the_spec(self):
        sheet, solutions = self.render()
        self.assertTrue(sheet and solutions)
        self.assertEqual(sorted(p.name for p in self.dir.glob("*.md")), ["b-ch01.lab.md", "b-ch01.solutions.md"])

    def test_lab_sheet_has_everything_the_reader_needs(self):
        sheet, _ = self.render()
        for needle in ("STEP-1", "STEP-2", "> EVIDENCE-QUOTE", "LOOKUP-1", "cd b-ch01/lab-01", COMMAND,
                       "PASSES-1", "<details>", "HINT-1", "Python 3.11 or newer", "python3 --version",
                       "https://www.python.org/downloads/", "b-ch01/lab-01/calc.py", "b-ch01/lab-02/test_calc.py",
                       "debug-the-broken-code", "/chapter-deck:practice-chapter", "Try each lab"):
            self.assertIn(needle, sheet)

    def test_lab_sheet_never_holds_solution_text_or_code(self):
        sheet, _ = self.render()
        for secret in ("SOLUTION-EXPLANATION", FIXED_LINE, "def add", "solutions/lab-01"):
            self.assertNotIn(secret, sheet)

    def test_solutions_file_has_explanations_and_code(self):
        _, solutions = self.render()
        for needle in ("SOLUTION-EXPLANATION-1", "SOLUTION-EXPLANATION-2", "LOOKUP-1", FIXED_LINE, "```python"):
            self.assertIn(needle, solutions)
        self.assertNotIn("HINT-", solutions)

    def test_the_solutions_file_starts_with_a_warning(self):
        _, solutions = self.render()
        self.assertIn("spoiler", "\n".join(solutions.splitlines()[:8]).casefold())

    def test_code_with_backticks_is_fenced_safely(self):
        self.put("lab-01", {"calc.py": STARTER, "test_calc.py": TESTS},
                 {"calc.py": SOLUTION + "# ```\n"})
        _, solutions = self.render()
        fences = [line for line in solutions.splitlines() if line.startswith("````")]
        self.assertEqual(len(fences), 2)
        self.assertTrue(fences[0].startswith("````python"))
        self.assertIn("# ```\n", solutions)

    def test_rendering_again_replaces_the_files(self):
        sheet, _ = self.render()
        (self.dir / "b-ch01.lab.md").write_text("old", "utf-8")
        self.assertEqual(self.render()[0], sheet)
        self.assertEqual(list(self.dir.glob("*.tmp")), [])

    def test_left_out_concepts_are_listed(self):
        self.spec["left_out"] = [{"concept": "LEFT-CONCEPT", "reason": "LEFT-REASON"}]
        self.save(self.spec)
        sheet, _ = self.render()
        self.assertIn("LEFT-CONCEPT", sheet)


    def test_a_solution_that_is_not_text_is_refused_clearly(self):
        (self.base / "solutions/lab-02/calc.py").write_bytes(b"\xff\xfe not text")
        self.assertIn("solutions/lab-02/calc.py", self.run_cli("render", self.spec_path, code=1))
        self.assertEqual(list(self.dir.glob("*.md")), [])


class ReaderWorkTests(Workspace):
    """The reader edits lab-NN/. The script must never lose that work, or mistake it for the starter."""

    def setUp(self):
        super().setUp()
        self.save(approved(2))
        self.run_cli("render", self.spec_path)
        self.mine = self.base / "lab-01/calc.py"

    def test_render_gives_the_reader_a_copy_of_each_starter(self):
        for lab in ("lab-01", "lab-02"):
            self.assertEqual((self.base / lab / "calc.py").read_text("utf-8"), STARTER)
            self.assertEqual((self.base / lab / "test_calc.py").read_text("utf-8"), TESTS)

    def test_a_solved_lab_does_not_break_any_command(self):
        for solved in (SOLUTION, CLEAN):  # the same as the official solution, and another right answer
            self.mine.write_text(solved, "utf-8")
            for command in ("check", "plan", "render", "verify"):
                self.run_cli(command, self.spec_path)
            self.assertEqual(self.mine.read_text("utf-8"), solved)

    def test_verify_never_runs_the_readers_code(self):
        marker = self.dir / "ran"
        self.mine.write_text(f"open({str(marker)!r}, 'w').close()\n", "utf-8")
        self.run_cli("verify", self.spec_path)
        self.assertFalse(marker.exists())

    def test_render_says_which_labs_it_kept(self):
        self.assertNotIn("kept", self.run_cli("render", self.spec_path))
        self.mine.write_text(CLEAN, "utf-8")
        out = self.run_cli("render", self.spec_path)
        self.assertIn("kept b-ch01/lab-01", out)
        self.assertNotIn("kept b-ch01/lab-02", out)

    def test_fresh_replaces_one_lab_and_keeps_the_old_folder(self):
        for n, old in enumerate(("lab-01-old", "lab-01-old-2")):
            self.mine.write_text(f"# try {n}\n", "utf-8")
            self.run_cli("render", self.spec_path, "--fresh", "lab-01")
            self.assertEqual(self.mine.read_text("utf-8"), STARTER)
            self.assertEqual((self.base / old / "calc.py").read_text("utf-8"), f"# try {n}\n")
        self.assertFalse((self.base / "lab-02-old").exists())

    def test_fresh_refuses_an_unknown_lab(self):
        self.assertIn("lab-09", self.run_cli("render", self.spec_path, "--fresh", "lab-09", code=1))

    @unittest.skipUnless(shutil.which("bash"), "needs bash")
    def test_the_run_commands_work_one_after_another_in_one_terminal(self):
        for lab in ("lab-01", "lab-02"):
            (self.base / lab / "calc.py").write_text(SOLUTION, "utf-8")
        sheet = (self.dir / "b-ch01.lab.md").read_text("utf-8")
        blocks = re.findall(r"```bash\n(.*?)\n```", sheet, re.S)
        self.assertEqual(len(blocks), 2)
        done = subprocess.run(["bash", "-c", "set -e\n" + "\n".join(blocks)], cwd=self.dir, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stderr.count("Ran 1 test"), 2)
        self.assertIn("folder that holds this file", sheet)


class VerifyTests(Workspace):
    def good(self, **lab_over):
        spec = approved()
        spec["labs"][0].update(lab_over)
        return spec

    def test_a_good_lab_passes(self):
        self.save(self.good())
        before = self.snapshot()
        out = self.run_cli("verify", self.spec_path)
        self.assertRegex(out, r"ok: 1 labs? verified: each check passes with its solution and fails with its starter")
        self.assertEqual(self.snapshot(), before)

    def test_several_labs_are_counted(self):
        self.save(approved(3))
        self.assertIn("ok: 3 labs verified", self.run_cli("verify", self.spec_path))

    def test_a_check_that_fails_with_its_solution_is_reported(self):
        self.save(self.good(), solution={"calc.py": STARTER + "# still wrong\n"})
        out = self.run_cli("verify", self.spec_path, code=1)
        self.assertIn("lab-01", out)
        self.assertIn("solution", out)
        self.assertIn("AssertionError", out)

    def test_a_check_that_passes_with_its_starter_is_reported(self):
        self.save(self.good(), starter={"calc.py": SOLUTION + "# starter\n", "test_calc.py": TESTS})
        out = self.run_cli("verify", self.spec_path, code=1)
        self.assertIn("lab-01", out)
        self.assertIn("starter", out)

    def test_a_refactor_starter_must_pass(self):
        self.save(self.good(type="refactor"), starter={"calc.py": MESSY, "test_calc.py": TESTS},
                  solution={"calc.py": CLEAN})
        self.assertIn("ok: 1 lab verified", self.run_cli("verify", self.spec_path))
        self.save(self.good(type="refactor"))
        self.assertIn("starter", self.run_cli("verify", self.spec_path, code=1))

    def test_a_slow_check_times_out(self):
        self.save(self.good(), starter={"calc.py": STARTER, "test_calc.py": SLOW_TESTS})
        out = self.run_cli("verify", self.spec_path, "--timeout", "1", code=1)
        self.assertIn("timed out", out)

    def test_a_program_that_is_not_installed_is_skipped(self):
        self.save(self.good(check_command="no-such-program-for-labs-tests --run"))
        out = self.run_cli("verify", self.spec_path, code=3)
        self.assertIn("skipped", out)
        self.assertIn("no-such-program-for-labs-tests", out)

    def test_the_check_runs_in_a_copy_with_no_shell(self):
        self.save(self.good())
        calls, real = [], labs.subprocess.Popen

        def spy(argv, *args, **kwargs):
            calls.append((argv, kwargs))
            return real(argv, *args, **kwargs)

        with unittest.mock.patch.object(labs.subprocess, "Popen", spy):
            self.run_cli("verify", self.spec_path)
        self.assertEqual(len(calls), 2)
        for argv, kwargs in calls:
            self.assertEqual(argv, ["python3", "-m", "unittest", "test_calc"])
            self.assertFalse(kwargs.get("shell"))
            self.assertNotIn(self.dir, Path(kwargs["cwd"]).parents)

    def test_a_proposed_plan_is_refused(self):
        self.save(plan())
        self.assertIn("approved", self.run_cli("verify", self.spec_path, code=1))

    def test_a_spec_with_errors_is_refused(self):
        spec = self.good()
        spec["labs"][0]["files"].append("missing.py")
        self.save(spec)
        self.assertIn("missing.py", self.run_cli("verify", self.spec_path, code=1))

    def test_the_timeout_must_be_a_positive_number(self):
        self.save(self.good())
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            labs.main(["verify", str(self.spec_path), "--timeout", "0"])


    def test_the_timeout_must_be_a_number(self):
        self.save(self.good())
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            labs.main(["verify", str(self.spec_path), "--timeout", "soon"])

    def test_a_check_that_starts_other_programs_is_stopped_with_them(self):
        shell_tests = TESTS.replace("import unittest\n", "import subprocess\nimport sys\nimport unittest\n").replace(
            "    def test_add(self):\n",
            "    def test_add(self):\n        subprocess.run([sys.executable, '-c', 'import time; time.sleep(30)'])\n")
        self.save(self.good(), starter={"calc.py": STARTER, "test_calc.py": shell_tests})
        out = self.run_cli("verify", self.spec_path, "--timeout", "1", code=1)
        self.assertIn("timed out", out)


class ExampleTests(unittest.TestCase):
    SPEC = EXAMPLES / "systems-that-hold-up-ch04.labs.json"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        shutil.copy(self.SPEC, self.dir)
        shutil.copytree(EXAMPLES / "systems-that-hold-up-ch04", self.dir / "systems-that-hold-up-ch04")
        self.spec = json.loads(self.SPEC.read_text("utf-8"))

    def run_cli(self, *args, code=0):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            got = labs.main([str(a) for a in args])
        self.assertEqual(got, code, out.getvalue())
        return out.getvalue()

    def test_example_has_no_errors_or_warnings_and_quotes_the_sample_chapter(self):
        base = self.dir / "systems-that-hold-up-ch04"
        self.assertEqual(labs.check(self.spec, CHAPTER.read_text("utf-8"), base), ([], []))

    def test_example_is_approved_and_uses_three_types_and_leaves_one_concept_out(self):
        self.assertEqual(self.spec["status"], "approved")
        self.assertGreaterEqual(len({lab["type"] for lab in self.spec["labs"]}), 3)
        self.assertGreaterEqual(len(self.spec["labs"]), 3)
        self.assertGreaterEqual(len(self.spec["left_out"]), 1)

    def test_generate_eval_case_differs_from_the_example(self):
        fixture = json.loads((EVALS / "labs-generate-after-approval/files/chapter-labs/systems-that-hold-up-ch04.labs.json")
                             .read_text("utf-8"))
        example = json.loads((EXAMPLES / "systems-that-hold-up-ch04.labs.json").read_text("utf-8"))
        self.assertFalse({lab["concept"] for lab in fixture["labs"]} & {lab["concept"] for lab in example["labs"]})

    def test_example_renders(self):
        self.run_cli("render", self.dir / self.SPEC.name)
        sheet = (self.dir / "systems-that-hold-up-ch04.lab.md").read_text("utf-8")
        solutions = (self.dir / "systems-that-hold-up-ch04.solutions.md").read_text("utf-8")
        self.assertIn("lab-03", sheet)
        self.assertIn("lab-03", solutions)

    def test_example_verifies(self):
        out = self.run_cli("verify", self.dir / self.SPEC.name)
        self.assertRegex(out, r"ok: \d+ labs verified")


class EvalLabFixtureTests(unittest.TestCase):
    """The lab evals start from saved plans: keep those plans valid."""

    def specs(self):
        return sorted(EVALS.glob("labs-*/files/chapter-labs/*.labs.json"))

    @staticmethod
    def chapter_for(spec: Path) -> Path:
        return spec.parents[1] / spec.name.replace(".labs.json", ".md")

    def test_fixture_specs_exist(self):
        self.assertGreaterEqual(len(self.specs()), 2)

    def test_fixture_specs_are_proposed_plans_with_no_errors_or_warnings(self):
        for path in self.specs():
            spec = json.loads(path.read_text("utf-8"))
            self.assertEqual(spec["status"], "proposed", str(path))
            self.assertEqual(labs.check(spec, self.chapter_for(path).read_text("utf-8")), ([], []), str(path))

    def test_change_the_plan_starts_from_five_labs_of_four_types(self):
        spec = json.loads((EVALS / "labs-change-the-plan/files/chapter-labs/systems-that-hold-up-ch04.labs.json").read_text("utf-8"))
        self.assertEqual([lab["type"] for lab in spec["labs"]],
                         ["predict-then-run", "fill-in-the-gap", "debug-the-broken-code", "small-build",
                          "predict-then-run"])

    def test_every_lab_case_is_complete(self):
        cases = sorted(EVALS.glob("labs-*"))
        self.assertEqual(len(cases), 4)
        for case in cases:
            for name in ("case.yaml", "prompt.md", "place-files.sh"):
                self.assertTrue((case / name).exists(), f"{case.name}/{name}")
            self.assertTrue(list((case / "graders").glob("*.md")), case.name)
            self.assertIn("Input files:", (case / "prompt.md").read_text("utf-8"), case.name)


class SkillDocTests(unittest.TestCase):
    def frontmatter(self, path: Path) -> str:
        return path.read_text("utf-8").split("---")[1]

    def description(self, path: Path) -> str:
        match = re.search(r"^description: (.*)$", self.frontmatter(path), re.M)
        self.assertIsNotNone(match, path)
        return match.group(1)

    def test_every_type_is_explained_and_named(self):
        types = (SKILL / "references/lab-types.md").read_text("utf-8")
        skill = (SKILL / "SKILL.md").read_text("utf-8")
        self.assertEqual(len(labs.TYPES), 5)
        for kind, explanation in labs.TYPES.items():
            self.assertIn(f"`{kind}`", types, kind)
            self.assertIn(kind, skill, kind)
            self.assertTrue(explanation.strip())

    def test_frontmatter(self):
        text = self.frontmatter(SKILL / "SKILL.md")
        self.assertRegex(text, r"^name: lab-chapter$|\nname: lab-chapter\n")
        self.assertIn("argument-hint:", text)

    def test_description_is_short_enough_and_has_no_angle_brackets(self):
        description = self.description(SKILL / "SKILL.md")
        self.assertLess(len(description), 1536)
        self.assertNotRegex(description, r"[<>]")
        for needle in ("practice-chapter", "summarize-chapter"):
            self.assertIn(needle, description)

    def test_practice_chapter_points_to_labs(self):
        description = self.description(SKILLS / "practice-chapter/SKILL.md")
        self.assertIn("For hands-on coding labs, use lab-chapter.", description)
        self.assertLess(len(description), 1536)

    def test_the_skill_names_the_script_commands_and_the_stop(self):
        skill = (SKILL / "SKILL.md").read_text("utf-8")
        for needle in ("LABS", "check", "plan", "render", "verify", "approved", "proposed"):
            self.assertIn(needle, skill)

    def test_every_way_to_start_building_sets_the_status(self):
        skill = " ".join((SKILL / "SKILL.md").read_text("utf-8").split())
        for start in ('("just make them")', "- **Approved:**", '- **A change and "go ahead":**'):
            rule = skill.split(start, 1)[1].split("Step 3", 1)[0]
            self.assertIn('set `"status": "approved"`', rule, start)

    def test_schema_reference_names_every_field(self):
        schema = (SKILL / "references/lab-schema.md").read_text("utf-8")
        for field in ("status", "reader_context", "setup", "passes_when", "evidence", "look_up", "steps", "files",
                      "check_command", "hints", "solution", "left_out"):
            self.assertIn(field, schema)


if __name__ == "__main__":
    unittest.main()
