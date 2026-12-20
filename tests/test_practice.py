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

    def test_duplicate_concept_id(self):
        b = bank()
        b["concepts"].append(dict(b["concepts"][0]))
        self.assertIn("concept id 'c1' is used twice", self.errors(b))

    def test_too_many_concepts_is_a_warning(self):
        self.assertIn("8 concepts", "\n".join(pr.check(bank(8))[1]))

    def test_too_many_must_have_points_is_a_warning_except_for_free_recall(self):
        b = bank()
        for p in b["problems"][:2]:
            p["must_have"] = ["a", "b", "c", "d", "e"]
        warnings = pr.check(b)[1]
        self.assertEqual([w.split("must_have")[0] for w in warnings], ["problems[1]."])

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

    def progress(self):
        return self.dir / "b-ch01.progress.json"

    def schedule(self, pid):
        return self.entry(pid)["box"], self.entry(pid)["due"]

    def climb(self, *pids):
        """Three right answers: box 3, next review on 2026-01-12."""
        for day in ("2026-01-01", "2026-01-02", "2026-01-05"):
            for pid in pids:
                self.record(pid, "got", day)

    def test_second_try_on_the_same_day_never_moves_the_box_back_again(self):
        for first, second, box in (("partial", "got", 2), ("partial", "partial", 2),
                                   ("partial", "missed", 2), ("missed", "got", 0)):
            with self.subTest(first=first, second=second):
                self.progress().unlink(missing_ok=True)
                self.climb("p11")
                self.record("p11", first, "2026-01-12")
                self.record("p11", second, "2026-01-12", "--helped")
                self.assertEqual(self.schedule("p11"), (box, "2026-01-13"))

    def test_partial_on_a_later_day_moves_back_again(self):
        self.climb("p11")
        self.record("p11", "partial", "2026-01-12")
        self.record("p11", "partial", "2026-01-13")
        self.assertEqual(self.schedule("p11"), (1, "2026-01-14"))

    def test_miss_after_a_right_answer_on_the_same_day_still_counts(self):
        self.climb("p11")
        self.record("p11", "got", "2026-01-12")
        self.record("p11", "missed", "2026-01-12")
        self.assertEqual(self.schedule("p11"), (0, "2026-01-13"))

    def test_planned_problem_does_not_count_until_asked(self):
        for day in ("2026-01-01", "2026-01-02"):
            for pid in ("p11", "p12", "p13"):
                self.record(pid, "got", day)
        b = bank()
        b["problems"].append({**problem("p14", "apply", "c1"), "first_due": "2026-01-09"})
        self.save(b)
        for day in ("2026-01-02", "2026-01-09"):  # before it opens, and once it is due
            self.assertIn("| solid | solid | solid | yes |", self.run_cli("status", self.bank, "--today", day))
        self.record("p14", "got", "2026-01-09")
        self.assertIn("| solid | solid | once | no |", self.run_cli("status", self.bank, "--today", "2026-01-09"))

    def test_kind_with_only_a_planned_problem_shows_new(self):
        b = bank()
        b["problems"][3]["first_due"] = "2026-02-01"
        self.save(b)
        self.assertIn("| new | new | new | no |", self.run_cli("status", self.bank))

    def test_replace_leaves_the_same_schedule_as_the_right_grade_first(self):
        self.climb("p11", "p12")
        self.record("p11", "missed", "2026-01-12")
        self.record("p11", "got", "2026-01-12", "--replace")
        self.record("p12", "got", "2026-01-12")
        self.assertEqual(self.schedule("p11"), self.schedule("p12"))
        self.assertEqual(self.entry("p11")["attempts"], self.entry("p12")["attempts"])

    def test_replace_counts_from_the_day_of_the_replaced_answer(self):
        self.record("p11", "missed", "2026-01-01")
        self.record("p11", "got", "2026-01-03", "--replace")
        self.assertEqual(self.schedule("p11"), (1, "2026-01-02"))
        self.assertEqual([a["date"] for a in self.entry("p11")["attempts"]], ["2026-01-01"])

    def test_replace_changes_only_the_last_answer(self):
        self.record("p11", "partial", "2026-01-01", said="first")
        self.record("p11", "missed", "2026-01-01", "--helped", said="second")
        self.record("p11", "got", "2026-01-01", "--helped", "--replace", said="second")
        self.assertEqual([(a["said"], a["result"]) for a in self.entry("p11")["attempts"]],
                         [("first", "partial"), ("second", "partial")])

    def test_replace_needs_a_saved_answer(self):
        out = self.run_cli("record", self.bank, "p11", "got", "--replace", stdin="x", code=1)
        self.assertIn("no saved answer", out)
        self.assertFalse(self.progress().exists())

    def test_replace_works_on_a_progress_file_from_0_4_0(self):
        # 0.4.0 took two steps back for a partial answer plus its second try: box 3 ended on 1.
        answers = (("01", "got"), ("02", "got"), ("05", "got"), ("12", "partial"), ("12", "partial"))
        attempts = [{"date": f"2026-01-{d}", "result": r, "helped": False, "said": "s"} for d, r in answers]
        entry = {"box": 1, "due": "2026-01-13", "attempts": attempts}
        self.progress().write_text(json.dumps({"problems": {"p11": entry}}), "utf-8")
        self.record("p11", "got", "2026-01-12", "--helped", "--replace")
        self.assertEqual(self.schedule("p11"), (2, "2026-01-13"))

    def test_check_command_says_whether_evidence_was_checked(self):
        source = self.dir / "c.md"
        source.write_text("Reads go to the cache.", "utf-8")
        self.assertIn("evidence NOT checked", self.run_cli("check", self.bank))
        self.assertIn("evidence checked against", self.run_cli("check", self.bank, "--source", source))

    def test_check_command_fails_on_errors_and_prints_warnings(self):
        b = bank(8)
        b["problems"].pop()
        self.save(b)
        out = self.run_cli("check", self.bank, code=1)
        self.assertIn("error: concept 'c8' has no apply problem", out)
        self.assertIn("warning: 8 concepts", out)
        self.assertNotIn("ok:", out)

    def test_check_command_needs_a_readable_source(self):
        out = self.run_cli("check", self.bank, "--source", self.dir / "no.md", code=1)
        self.assertIn("as text", out)

    def test_missing_bank_fails_clearly(self):
        self.assertIn("can't read", self.run_cli("status", self.dir / "no.bank.json", code=1))

    def test_bank_with_errors_is_not_used(self):
        self.save({})
        self.assertIn("run 'check' on it", self.run_cli("next", self.bank, code=1))

    def test_progress_file_of_the_wrong_shape_is_refused(self):
        self.progress().write_text("[]", "utf-8")
        self.assertIn("is not a progress file", self.run_cli("status", self.bank, code=1))

    def test_next_can_be_limited_to_one_concept(self):
        self.save(bank(2))
        out = self.run_cli("next", self.bank, "--concept", "c2")
        self.assertIn("3 due", out)
        self.assertNotIn("Question p11", out)

    def test_answer_shows_the_last_two_attempts(self):
        for n in (1, 2, 3):
            self.record("p11", "partial", f"2026-01-0{n}", said=f"try {n}")
        out = self.run_cli("answer", self.bank, "p11")
        self.assertNotIn("try 1", out)
        self.assertIn("Earlier, 2026-01-02, partial: try 2", out)
        self.assertIn("try 3", out)

    def test_bad_date_and_limit_are_refused(self):
        for flag, value in (("--today", "soon"), ("--limit", "0")):
            with self.subTest(flag=flag):
                err = io.StringIO()
                with contextlib.redirect_stderr(err), self.assertRaises(SystemExit):
                    pr.main(["next", str(self.bank), flag, value])
                self.assertIn(f"argument {flag}", err.getvalue())

    def test_answers_are_utf8_whatever_the_console_encoding(self):
        raw = io.BytesIO("na\u00efve".encode("utf-8"))
        out = io.TextIOWrapper(io.BytesIO(), encoding="ascii")
        old = sys.stdin
        sys.stdin = io.TextIOWrapper(raw, encoding="ascii")
        try:
            with contextlib.redirect_stdout(out):
                self.assertEqual(pr.main(["record", str(self.bank), "p11", "got"]), 0)
        finally:
            sys.stdin = old
        self.assertEqual(self.entry("p11")["attempts"][0]["said"], "na\u00efve")

    def test_empty_directory(self):
        with tempfile.TemporaryDirectory() as empty:
            self.assertIn("no problem banks", self.run_cli("next", empty, code=1))


if __name__ == "__main__":
    unittest.main()
