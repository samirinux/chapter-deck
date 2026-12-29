"""Tests for plugins/chapter-deck/skills/practice-chapter/scripts/practice.py."""

import contextlib
import copy
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

SKILLS = Path(__file__).resolve().parents[1] / "plugins/chapter-deck/skills"
SKILL = SKILLS / "practice-chapter"
SAMPLE = SKILL / "examples/sample-bank.json"
CHAPTER = SKILLS / "summarize-chapter/examples/sample-chapter.md"

spec_ = importlib.util.spec_from_file_location("practice", SKILL / "scripts/practice.py")
pr = importlib.util.module_from_spec(spec_)
assert spec_.loader is not None
sys.modules["practice"] = pr
spec_.loader.exec_module(pr)


def problem(pid, kind, concept=None):
    p = {"id": pid, "kind": kind, "question": f"Question {pid}: why?", "hint": f"HINT-{pid}",
         "must_have": [f"KEY-{pid}"], "evidence": "the cache", "look_up": f"LOOKUP-{pid}"}
    if concept:
        p["concept"] = concept
    return p


def bank(concepts=1):
    b = {"book": {"title": "B", "chapter_title": "C", "source": "c.md"}, "big_idea": "Idea.",
         "concepts": [], "problems": [problem("p00", "free recall")]}
    for c in range(1, concepts + 1):
        b["concepts"].append({"id": f"c{c}", "title": f"Concept {c}", "claim": "Claim.", "look_up": "§1"})
        for n, kind in enumerate(("recall", "explain", "apply"), 1):
            b["problems"].append(problem(f"p{c}{n}", kind, f"c{c}"))
    return b


class CheckTests(unittest.TestCase):
    def errors(self, b, source=None):
        return "\n".join(pr.check(b, source)[0])

    def test_minimal_bank_is_valid(self):
        self.assertEqual(pr.check(bank()), ([], []))

    def test_missing_fields_are_all_reported(self):
        errors = self.errors({"book": {}, "concepts": [{}], "problems": [{}]})
        for needle in ("book.title", "book.chapter_title", "big_idea", "concepts[0].id",
                       "problems[0].question", "problems[0].must_have", "problems[0].kind"):
            self.assertIn(needle, errors)

    def test_wrong_types_are_errors_not_crashes(self):
        for b in ([], {"book": 1, "concepts": "x", "problems": [3]}, {"concepts": [{"id": []}]}):
            self.assertTrue(pr.check(b)[0])

    def test_each_concept_needs_all_three_kinds(self):
        b = bank()
        b["problems"].pop()
        self.assertIn("'c1' has no apply problem", self.errors(b))

    def test_exactly_one_free_recall(self):
        b = bank()
        b["problems"].append(problem("p99", "free recall"))
        self.assertIn("exactly 1 free recall", self.errors(b))

    def test_duplicate_id_and_unknown_concept(self):
        b = bank()
        b["problems"].append(problem("p11", "recall", "nope"))
        self.assertIn("'p11' is used twice", self.errors(b))
        self.assertIn("unknown concept 'nope'", self.errors(b))

    def test_invented_evidence_is_an_error(self):
        self.assertIn("evidence is not in the source", self.errors(bank(), "Nothing here."))

    def test_evidence_survives_line_breaks_markdown_and_curly_quotes(self):
        b = bank()
        for p in b["problems"]:
            p["evidence"] = "it's a cache hit, the appli-cation wins".replace("appli-cation", "application")
        self.assertEqual(self.errors(b, "So it\u2019s a *cache\nhit*, the appli-\ncation wins."), "")

    def test_evidence_keeps_a_real_hyphen_at_a_line_end(self):
        b = bank()
        for p in b["problems"]:
            p["evidence"] = "read-heavy systems"
        self.assertEqual(self.errors(b, "For read-\nheavy systems."), "")

    def test_evidence_is_optional_only_for_general_knowledge(self):
        b = bank()
        del b["problems"][0]["evidence"]
        self.assertIn("problems[0].evidence", self.errors(b))
        b["book"]["general_knowledge"] = True
        self.assertEqual(self.errors(b), "")

    def test_yes_no_question_is_a_warning(self):
        b = bank()
        b["problems"][1]["question"] = "Is a cache fast?"
        self.assertIn("yes/no", "\n".join(pr.check(b)[1]))

    def test_bad_first_due(self):
        b = bank()
        b["problems"][1]["first_due"] = "soon"
        self.assertIn("first_due", self.errors(b))

    def test_sample_bank_is_clean_and_quotes_the_sample_chapter(self):
        self.assertEqual(pr.check(json.loads(SAMPLE.read_text("utf-8")), CHAPTER.read_text("utf-8")), ([], []))


class CliTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.bank = self.dir / "b-ch01.bank.json"
        self.save(bank())

    def save(self, b, path=None):
        (path or self.bank).write_text(json.dumps(b), "utf-8")

    def run_cli(self, *args, stdin="", code=0):
        out, err, old = io.StringIO(), io.StringIO(), sys.stdin
        sys.stdin = io.StringIO(stdin)
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                got = pr.main([str(a) for a in args])
        finally:
            sys.stdin = old
        self.assertEqual(got, code, out.getvalue() + err.getvalue())
        return out.getvalue() + err.getvalue()

    def record(self, pid, result, day, *flags, said="my answer"):
        return self.run_cli("record", self.bank, pid, result, "--today", day, *flags, stdin=said)

    def entry(self, pid):
        return json.loads((self.dir / "b-ch01.progress.json").read_text("utf-8"))["problems"][pid]

    def test_check_reads_the_words_of_an_html_chapter(self):
        page = self.dir / "chapter.html"
        page.write_text("<p>Use the <em>cache</em>.</p>", "utf-8")
        self.assertIn("evidence checked against the source", self.run_cli("check", self.bank, "--source", page))

    def test_check_rejects_a_quote_that_an_html_chapter_does_not_have(self):
        page = self.dir / "chapter.html"
        page.write_text("<p>Use the <em>index</em>.</p>", "utf-8")
        self.assertIn("error: problems[0].evidence is not in the source",
                      self.run_cli("check", self.bank, "--source", page, code=1))

    def test_check_reports_a_broken_word_chapter(self):
        broken = self.dir / "chapter.docx"
        broken.write_text("not a zip file", "utf-8")
        self.assertIn("not a Word document", self.run_cli("check", self.bank, "--source", broken, code=1))

    def test_check_without_a_source_prints_warnings(self):
        b = bank()
        b["problems"][1]["question"] = "Is a cache fast?"
        self.save(b)
        out = self.run_cli("check", self.bank)
        self.assertIn("warning: ", out)
        self.assertIn("evidence NOT checked", out)

    def test_next_never_shows_answers(self):
        out = self.run_cli("next", self.dir)
        self.assertIn("Question p00", out)
        for secret in ("KEY-", "HINT-", "LOOKUP-", "the cache"):
            self.assertNotIn(secret, out)

    def test_hint_shows_only_the_hint(self):
        out = self.run_cli("hint", self.bank, "p11")
        self.assertIn("HINT-p11", out)
        self.assertNotIn("KEY-", out)

    def test_answer_shows_the_key(self):
        out = self.run_cli("answer", self.bank, "p11")
        for needle in ("KEY-p11", "the cache", "LOOKUP-p11"):
            self.assertIn(needle, out)

    def test_new_problems_mix_two_concepts(self):
        self.save(bank(3))
        out = self.run_cli("next", self.bank, "--limit", "7")
        ids = [w for w in out.split() if w in {p["id"] for p in bank(3)["problems"]}]
        self.assertEqual(ids, ["p00", "p11", "p21", "p12", "p22", "p13", "p23"])

    def test_due_reviews_come_before_new_problems(self):
        self.record("p13", "missed", "2026-01-01")
        out = self.run_cli("next", self.bank, "--limit", "1", "--today", "2026-01-02")
        self.assertIn("Question p13", out)

    def test_intervals_grow_then_a_miss_starts_again(self):
        for day, due in (("2026-01-01", "2026-01-02"), ("2026-01-02", "2026-01-05"), ("2026-01-05", "2026-01-12")):
            self.record("p11", "got", day)
            self.assertEqual(self.entry("p11")["due"], due)
        self.record("p11", "missed", "2026-01-12")
        self.assertEqual((self.entry("p11")["box"], self.entry("p11")["due"]), (0, "2026-01-13"))

    def test_second_try_on_the_same_day_does_not_count_as_remembering(self):
        self.record("p11", "missed", "2026-01-01")
        self.record("p11", "got", "2026-01-01")
        self.assertEqual((self.entry("p11")["box"], self.entry("p11")["due"]), (0, "2026-01-02"))
        self.assertEqual(len(self.entry("p11")["attempts"]), 2)

    def test_help_turns_got_into_partial(self):
        self.record("p11", "got", "2026-01-01", "--helped")
        self.assertEqual(self.entry("p11")["box"], 0)
        self.assertEqual(self.entry("p11")["attempts"][0]["result"], "partial")

    def test_answer_text_is_saved_exactly(self):
        said = "it's \"fast\" `rm` $HOME, naïve\nline 2"
        self.record("p11", "partial", "2026-01-01", "--sure", said=said)
        self.assertEqual(self.entry("p11")["attempts"][0]["said"], said)

    def test_confident_miss_is_pointed_out(self):
        self.assertIn("felt sure", self.record("p11", "missed", "2026-01-01", "--sure"))
        self.assertNotIn("felt sure", self.record("p12", "missed", "2026-01-01", "--unsure"))

    def test_unknown_id_fails(self):
        self.assertIn("no problem 'zz'", self.run_cli("record", self.bank, "zz", "got", stdin="x", code=1))

    def test_empty_answer_fails(self):
        self.assertIn("answer", self.run_cli("record", self.bank, "p11", "got", stdin=" ", code=1))

    def test_first_due_holds_a_problem_back(self):
        b = bank()
        b["problems"][0]["first_due"] = "2026-02-01"
        self.save(b)
        self.assertNotIn("p00", self.run_cli("next", self.bank, "--today", "2026-01-31"))
        self.assertIn("p00", self.run_cli("next", self.bank, "--today", "2026-02-01"))

    def test_nothing_due_names_the_next_date(self):
        for p in bank()["problems"]:
            self.record(p["id"], "got", "2026-01-01")
        self.assertIn("2026-01-02", self.run_cli("next", self.dir, "--today", "2026-01-01"))

    def test_owned_needs_every_kind_on_two_days(self):
        for day in ("2026-01-01", "2026-01-02"):
            for pid in ("p11", "p12"):
                self.record(pid, "got", day)
        self.record("p13", "got", "2026-01-02")
        self.assertIn("0 of 1", self.run_cli("status", self.bank, "--today", "2026-01-02"))
        self.record("p13", "got", "2026-01-03")
        self.assertIn("1 of 1", self.run_cli("status", self.bank, "--today", "2026-01-03"))

    def test_directory_holds_several_banks(self):
        other = copy.deepcopy(bank())
        other["book"]["title"] = "Other"
        self.save(other, self.dir / "other-ch02.bank.json")
        out = self.run_cli("next", self.dir, "--limit", "20")
        self.assertIn("Other", out)
        self.assertIn("b-ch01.bank.json", out)

    def test_broken_files_fail_clearly(self):
        self.record("p11", "got", "2026-01-01")
        progress = self.dir / "b-ch01.progress.json"
        progress.write_text("{oops", "utf-8")
        self.assertIn("b-ch01.progress.json", self.record_fails())
        self.assertEqual(progress.read_text("utf-8"), "{oops")

    def record_fails(self):
        return self.run_cli("record", self.bank, "p11", "got", stdin="x", code=1)

    def test_empty_directory(self):
        with tempfile.TemporaryDirectory() as empty:
            self.assertIn("no problem banks", self.run_cli("next", empty, code=1))


if __name__ == "__main__":
    unittest.main()
