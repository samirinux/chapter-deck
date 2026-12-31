"""Tests for plugins/chapter-deck/skills/practice-chapter/scripts/render_quiz.py, and for the skill's text."""

import contextlib
import copy
import html
import importlib.util
import io
import json
import re
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins/chapter-deck"
SKILLS = PLUGIN / "skills"
SKILL = SKILLS / "practice-chapter"
SCRIPT = SKILL / "scripts/render_quiz.py"
SAMPLE = SKILL / "examples/sample-quiz.json"
CHAPTER = SKILLS / "summarize-chapter/examples/sample-chapter.md"
EVALS = Path(__file__).resolve().parent / "evals"

spec_ = importlib.util.spec_from_file_location("render_quiz", SCRIPT)
rq = importlib.util.module_from_spec(spec_)
assert spec_.loader is not None
sys.modules["render_quiz"] = rq
spec_.loader.exec_module(rq)

SOURCE = "Use the cache."


def tf(n, concept="c1", answer=True, **over):
    return {"type": "true-false", "concept": concept, "question": f"TF-{n}: the cache answers.", "answer": answer,
            "explanation": f"WHY-{n}.", "evidence": "the cache", "look_up": f"LOOKUP-{n}", **over}


def mc(n, concept="c1", **over):
    return {"type": "multiple-choice", "concept": concept, "question": f"MC-{n}: which one?", "answer": f"RIGHT-{n}",
            "wrong": [f"WRONG-{n}a, which is a longer option", f"WRONG-{n}b"],
            "explanation": f"WHY-{n}.", "evidence": "the cache", "look_up": f"LOOKUP-{n}", **over}


def ms(n, concept="c1", **over):
    return {"type": "multiple-selection", "concept": concept, "question": f"MS-{n}: which ones?",
            "answer": [f"RIGHT-{n}a", f"RIGHT-{n}b"], "wrong": [f"WRONG-{n}a, which is a longer option", f"WRONG-{n}b"],
            "explanation": f"WHY-{n}.", "evidence": "the cache", "look_up": f"LOOKUP-{n}", **over}


def quiz(questions=None, **book):
    """A quiz with no errors and no warnings: 5 ideas, each with one question of each type."""
    if questions is None:
        questions = []
        for i, answer in enumerate((True, False, True, False, True)):
            questions.append(tf(2 * i + 1, f"c{i + 1}", answer, new_situation=i == 0))
            questions.append(mc(2 * i + 2, f"c{i + 1}", new_situation=i == 1))
    return {"book": {"title": "Book", "chapter_title": "Chapter", "chapter_number": 4, "source": "c.md", **book},
            "questions": questions}


def blocks(page):
    """Each question of a page: its id, and its HTML."""
    return re.findall(r'<fieldset class="q" id="(q\d+)">(.*?)</fieldset>', page, re.S)


def options(block):
    """The options of a question: right or wrong, the input's name, and the text."""
    return re.findall(r'<label class="opt (right|wrong)"><input type="radio" name="([^"]+)"><span>(.*?)</span>', block)


def ticks(block):
    """The tick boxes of a question: right or wrong, the input's name, the text, and the two marks."""
    return re.findall(r'<label class="opt (right|wrong)"><input type="checkbox" name="([^"]+)"><span>(.*?)</span>'
                      r'<span class="mark">(.*?)</span><span class="slip">(.*?)</span></label>', block)


def multi_blocks(page):
    """Each "Select all that apply" question of a page: its id, and its HTML."""
    return re.findall(r'<fieldset class="q multi" id="(q\d+)">(.*?)</fieldset>', page, re.S)


def rendered(spec, source=None, theme=None):
    normalised, report = rq.validate(spec, source)
    assert not report.errors, report.errors
    return rq.render(normalised, theme)


class ValidateTests(unittest.TestCase):
    def report(self, spec, source=None):
        return rq.validate(spec, source)[1]

    def errors(self, spec, source=None):
        return "\n".join(self.report(spec, source).errors)

    def warnings(self, spec):
        return "\n".join(self.report(spec).warnings)

    def one(self, question):
        """The errors of a quiz whose first question is replaced by this one."""
        spec = quiz()
        spec["questions"][0] = question
        return self.errors(spec)

    def test_a_good_quiz_has_no_errors_and_no_warnings(self):
        report = self.report(quiz(), SOURCE)
        self.assertEqual((report.errors, report.warnings), ([], []))

    def test_missing_fields_are_all_reported(self):
        errors = self.errors({"book": {}, "questions": [{}]})
        for needle in ("book.title", "book.chapter_title", "book.source", "questions[0].type", "questions[0].concept",
                       "questions[0].question", "questions[0].explanation", "questions[0].look_up",
                       "questions[0].evidence"):
            self.assertIn(needle, errors)

    def test_wrong_types_are_errors_not_crashes(self):
        for spec in ([], "x", {}, {"book": 1, "questions": "x"}, {"questions": [3]}, {"questions": []},
                     quiz([{"type": 1, "concept": [], "question": {}, "answer": None, "wrong": "x"}]),
                     quiz([mc(1, answer=3, wrong=[1, 2])]), quiz([mc(1, wrong={"a": "b"})])):
            self.assertTrue(self.report(spec).errors, spec)

    def test_the_type_must_be_one_of_two(self):
        self.assertIn("questions[0].type", self.one(tf(1, type="recall")))

    def test_the_answer_of_true_or_false_is_true_or_false(self):
        for answer in ("True", "false", 1, 0, None):
            self.assertIn("questions[0].answer", self.one(tf(1, answer=answer)), repr(answer))

    def test_true_or_false_takes_no_wrong_options(self):
        self.assertIn("questions[0].wrong", self.one(tf(1, wrong=["No", "Maybe"])))

    def test_multiple_choice_needs_an_answer_and_2_or_3_wrong_options(self):
        self.assertIn("questions[0].answer", self.one(mc(1, answer="  ")))
        self.assertIn("questions[0].answer", self.one(mc(1, answer=True)))
        for wrong in ([], ["a"], ["a", "b", "c", "d"], ["a", ""], None):
            self.assertIn("questions[0].wrong", self.one(mc(1, wrong=wrong)), repr(wrong))
        self.assertEqual(self.one(mc(1, wrong=["a", "b", "c"])), "")

    def test_two_options_that_read_the_same_are_an_error(self):
        self.assertIn("same option", self.one(mc(1, answer="The hit ratio", wrong=["the  hit ratio", "Its size"])))
        self.assertIn("same option", self.one(mc(1, wrong=["Its size", "Its size"])))

    def test_a_quote_that_is_not_in_the_chapter_is_an_error(self):
        self.assertIn("questions[0].evidence: not in the source", self.errors(quiz(), "Nothing here."))

    def test_quotes_are_not_compared_without_a_source(self):
        self.assertEqual(self.errors(quiz([tf(1, evidence="Never written anywhere.")])), "")

    def test_a_quote_survives_line_breaks_markdown_and_curly_quotes(self):
        spec = quiz([tf(1, evidence="it's a cache hit, the application wins")])
        self.assertEqual(self.errors(spec, "So it\u2019s a *cache\nhit*, the appli-\ncation wins."), "")

    def test_a_quote_keeps_a_real_hyphen_at_a_line_end(self):
        self.assertEqual(self.errors(quiz([tf(1, evidence="read-heavy systems")]), "For read-\nheavy systems."), "")

    def test_a_quote_of_marks_only_is_an_error(self):
        # Flattened, it is empty, and empty text is "in" every chapter.
        self.assertIn("questions[0].evidence", self.errors(quiz([tf(1, evidence="**-**")]), SOURCE))

    def test_evidence_is_optional_only_for_general_knowledge(self):
        spec = quiz()
        del spec["questions"][0]["evidence"]
        self.assertIn("questions[0].evidence", self.errors(spec, SOURCE))
        spec["book"]["general_knowledge"] = True
        self.assertEqual(self.errors(spec, SOURCE), "")

    def test_general_knowledge_and_new_situation_must_be_booleans(self):
        # The text "false" counts as true, so it would switch the quote check off.
        self.assertIn("book.general_knowledge", self.errors(quiz(general_knowledge="false")))
        self.assertIn("questions[0].new_situation", self.one(tf(1, new_situation="yes")))

    def test_the_theme_must_be_dark_or_light(self):
        self.assertIn("theme", self.errors({**quiz(), "theme": "blue"}))
        self.assertEqual(self.errors({**quiz(), "theme": "light"}), "")

    def test_the_same_question_twice_is_a_warning(self):
        spec = quiz()
        spec["questions"][2]["question"] = spec["questions"][0]["question"].upper()
        self.assertIn("asked twice", self.warnings(spec))

    def test_fewer_than_10_or_more_than_20_questions_is_a_warning(self):
        def count(n):
            questions = [tf(i, f"c{i % 2}", i % 4 < 2, new_situation=True) if i % 2 else
                         mc(i, f"c{i % 2}", new_situation=True) for i in range(n)]
            return self.warnings(quiz(questions))
        self.assertIn("aim for 10 to 20", count(9))
        self.assertNotIn("aim for", count(10))
        self.assertNotIn("aim for", count(20))
        self.assertIn("aim for 10 to 20", count(21))

    def test_one_type_that_dominates_is_a_warning(self):
        def mix(true_false, choice):
            return self.warnings(quiz([tf(i, answer=i % 2 == 0) for i in range(true_false)]
                                      + [mc(100 + i) for i in range(choice)]))
        self.assertIn("most questions are true-false", mix(8, 2))
        self.assertIn("most questions are multiple-choice", mix(2, 8))
        self.assertNotIn("most questions are", mix(7, 3))

    def test_true_or_false_that_dominates_is_a_warning(self):
        def answers(*values):
            return self.warnings(quiz([tf(i, answer=v) for i, v in enumerate(values)]))
        self.assertIn("answers are True", answers(True, True, True))
        self.assertIn("answers are False", answers(False, False, False, True))
        self.assertNotIn("answers are", answers(True, True, False))
        self.assertNotIn("answers are", answers(True, True))

    def test_an_idea_with_only_one_question_is_a_warning(self):
        spec = quiz()
        spec["questions"][0]["concept"] = "lonely"
        warnings = self.warnings(spec)
        self.assertIn("only one question on 'lonely'", warnings)
        self.assertIn("only one question on 'c1'", warnings)

    def test_the_same_idea_in_other_letters_is_one_idea(self):
        spec = quiz()
        spec["questions"][0]["concept"] = " C1 "
        self.assertNotIn("only one question", self.warnings(spec))

    def test_few_new_situations_is_a_warning(self):
        spec = quiz()
        spec["questions"][3]["new_situation"] = False
        self.assertIn("new situation", self.warnings(spec))  # 1 of 10
        spec["questions"][5]["new_situation"] = True
        self.assertNotIn("new situation", self.warnings(spec))  # 2 of 10

    def test_a_right_option_that_is_usually_the_longest_is_a_warning(self):
        def longest(n):
            spec = quiz()
            for q in [q for q in spec["questions"] if q["type"] == "multiple-choice"][:n]:
                q["answer"] = "The right option, written with much more care than all the others"
            return self.warnings(spec)
        self.assertNotIn("longest", longest(2))  # 2 of 5
        self.assertIn("longest", longest(3))

    def test_select_all_that_apply_is_a_third_type(self):
        normalised, report = rq.validate(quiz([ms(1, answer=[" One ", "Two"], wrong=[" Three ", "Four"])]), SOURCE)
        self.assertEqual(report.errors, [])
        question = normalised["questions"][0]
        self.assertEqual((question["type"], question["answer"], question["wrong"]),
                         ("multiple-selection", ["One", "Two"], ["Three", "Four"]))

    def test_select_all_that_apply_needs_2_right_answers_and_1_wrong_option(self):
        self.assertIn("questions[0].answer", self.one(ms(1, answer=["a"], wrong=["b", "c", "d"])))
        self.assertIn("questions[0].wrong", self.one(ms(1, answer=["a", "b", "c", "d"], wrong=[])))
        self.assertEqual(self.one(ms(1, answer=["a", "b"], wrong=["c", "d"])), "")
        self.assertEqual(self.one(ms(1, answer=["a", "b", "c"], wrong=["d"])), "")

    def test_select_all_that_apply_has_4_to_6_options(self):
        def errors(right, wrong):
            return self.one(ms(1, answer=[f"r{i}" for i in range(right)], wrong=[f"w{i}" for i in range(wrong)]))
        for right, wrong in ((2, 1), (4, 3), (6, 1), (2, 5)):
            self.assertIn("4 to 6 options", errors(right, wrong), (right, wrong))
        for right, wrong in ((2, 2), (3, 1), (2, 4), (5, 1)):
            self.assertEqual(errors(right, wrong), "", (right, wrong))

    def test_select_all_that_apply_takes_lists_of_text(self):
        for bad in ("a, b", True, 3, None, {"a": "b"}, ["a", ""], ["a", 2]):
            self.assertIn("questions[0].answer: a list", self.one(ms(1, answer=bad)), repr(bad))
            self.assertIn("questions[0].wrong: a list", self.one(ms(1, wrong=bad)), repr(bad))

    def test_select_all_that_apply_has_no_option_twice(self):
        for over in ({"answer": ["Its size", "its  SIZE"]}, {"wrong": ["Its age", "Its age"]},
                     {"answer": ["Its size", "Its age"], "wrong": ["its size", "Its use"]}):
            self.assertIn("same option", self.one(ms(1, **over)), over)

    def test_select_all_that_apply_that_dominates_is_a_warning(self):
        def mix(true_false, selection):
            return self.warnings(quiz([tf(i, answer=i % 2 == 0) for i in range(true_false)]
                                      + [ms(100 + i) for i in range(selection)]))
        self.assertIn("most questions are multiple-selection", mix(2, 8))
        self.assertNotIn("most questions are", mix(5, 5))

    def test_right_options_that_are_all_longer_than_the_wrong_ones_are_a_warning(self):
        long, longer = "A right option written with much more care than the others", "B" * 70

        def longest(n, answer):
            return self.warnings(quiz([ms(i, answer=answer) if i < n else ms(i) for i in range(5)]))
        self.assertNotIn("longest", longest(2, [long, longer]))  # 2 of 5
        self.assertIn("longest", longest(3, [long, longer]))
        self.assertNotIn("longest", longest(5, [long, "Short"]))  # not every right one is longer

    def test_multiple_choice_and_select_all_share_the_longest_warning(self):
        long = "The right option, written with much more care than all the others"
        warnings = self.warnings(quiz([mc(1, answer=long), ms(2, answer=[long, long + "!"]), mc(3)]))
        self.assertIn("longest", warnings)  # 2 of 3

    def test_one_type_does_not_hide_the_longest_warning_of_the_other(self):
        long = "The right option, written with much more care than all the others"

        def longest(guessable):
            choices = [mc(i, **({"answer": long} if "multiple-choice" in guessable else {})) for i in range(3)]
            selections = [ms(10 + i, **({"answer": [long, long + "!"]} if "multiple-selection" in guessable else {}))
                          for i in range(3)]
            return self.warnings(quiz(choices + selections)).count("longest")
        for guessable, times in ((["multiple-choice"], 1), (["multiple-selection"], 1),
                                 (["multiple-choice", "multiple-selection"], 1), ([], 0)):
            with self.subTest(guessable=guessable):
                self.assertEqual(longest(guessable), times)

    def test_the_same_number_of_right_answers_every_time_is_a_warning(self):
        def counts(*numbers):
            return self.warnings(quiz([ms(i, answer=[f"r{j}" for j in range(n)], wrong=["x", "y"])
                                       for i, n in enumerate(numbers)]))
        self.assertIn("same number of right answers", counts(2, 2, 2))
        self.assertIn("same number of right answers", counts(3, 3, 3, 3))
        self.assertNotIn("same number", counts(2, 2))
        self.assertNotIn("same number", counts(2, 3, 2))



class RenderTests(unittest.TestCase):
    def test_every_question_is_on_the_page_in_order(self):
        page = rendered(quiz())
        self.assertEqual([qid for qid, _ in blocks(page)], [f"q{n}" for n in range(1, 11)])
        for n, (_, block) in enumerate(blocks(page), 1):
            self.assertIn(f"{n} of 10", block)

    def test_true_comes_before_false_and_the_answer_is_marked(self):
        page = rendered(quiz())
        for index, right in ((0, "True"), (2, "False")):
            found = options(blocks(page)[index][1])
            self.assertEqual([text for _, _, text in found], ["True", "False"])
            self.assertEqual([text for kind, _, text in found if kind == "right"], [right])
        self.assertIn("True or false?", blocks(page)[0][1])

    def test_multiple_choice_has_every_option_and_one_right_one(self):
        block = blocks(rendered(quiz()))[1][1]
        found = {text: kind for kind, _, text in options(block)}
        self.assertEqual(found, {"RIGHT-2": "right", "WRONG-2a, which is a longer option": "wrong",
                                 "WRONG-2b": "wrong"})

    def test_every_option_is_its_own_radio_group(self):
        # One name for the whole question would let a reader change the first answer with the arrow keys.
        names = [name for _, block in blocks(rendered(quiz())) for _, name, _ in options(block)]
        self.assertEqual(len(names), len(set(names)))

    def test_the_script_sets_the_order_of_the_options(self):
        spec = quiz([mc(n) for n in range(12)])
        page = rendered(spec)
        positions = {[kind for kind, _, _ in options(block)].index("right") for _, block in blocks(page)}
        self.assertGreater(len(positions), 1, "the right option is always in the same place")
        self.assertEqual(page, rendered(copy.deepcopy(spec)))
        for q in spec["questions"]:
            q["wrong"].reverse()
        self.assertEqual(page, rendered(spec))

    def test_a_changed_question_leaves_the_order_of_the_others(self):
        spec = quiz([mc(n) for n in range(6)])
        before = blocks(rendered(spec))
        spec["questions"][0] = mc(99)
        self.assertEqual(before[1:], blocks(rendered(spec))[1:])

    def test_each_question_has_its_reason_quote_and_place(self):
        block = blocks(rendered(quiz([tf(1, evidence="QUOTE-1")])))[0][1]
        why = block[block.index('class="why"'):]
        for needle in ("WHY-1.", "QUOTE-1", "LOOKUP-1"):
            self.assertIn(needle, why)
            self.assertNotIn(needle, block[:block.index('class="why"')])

    def test_the_score_counts_every_question(self):
        page = rendered(quiz())
        self.assertIn("counter-reset:right wrong left 10", page)
        self.assertIn('type="reset"', page)

    def test_text_is_escaped(self):
        bad = '<script>alert("x")</script>'
        spec = quiz([mc(1, question=bad, answer=bad + "a", wrong=[bad + "b", bad + "c"], explanation=bad,
                        evidence=bad, look_up=bad)], title=bad, chapter_title=bad, chapter_number=bad)
        page = rendered(spec)
        self.assertNotIn("<script", page)
        self.assertIn(html.escape(bad), page)

    def test_emphasis_is_kept(self):
        page = rendered(quiz([tf(1, question="A **hit** is *fast*.")]))
        self.assertIn("A <strong>hit</strong> is <em>fast</em>.", page)

    def test_the_page_has_no_script_and_no_web_address(self):
        page = rendered(quiz(source="https://example.com/book/ch04.html"))
        for needle in ("<script", "http:", "https:", "//example.com", "src=", "href=", "url(", "@import",
                       "javascript:"):
            self.assertNotIn(needle, page.lower())
        self.assertNotRegex(page, r"<[^>]*\son[a-z]+=")

    def test_the_heading_names_the_book_and_the_chapter(self):
        page = rendered(quiz())
        self.assertIn("<title>Book \u2014 Chapter 4: Chapter</title>", page)
        self.assertIn("Chapter 4: Chapter</h1>", page)
        spec = quiz()
        del spec["book"]["chapter_number"]
        self.assertIn("Chapter: Chapter</h1>", rendered(spec))

    def test_the_theme_is_dark_unless_asked(self):
        self.assertIn('data-theme="dark"', rendered(quiz()))
        self.assertIn('data-theme="light"', rendered({**quiz(), "theme": "light"}))
        self.assertIn('data-theme="dark"', rendered({**quiz(), "theme": "light"}, theme="dark"))
        with self.assertRaises(ValueError):
            rq.render(rq.validate(quiz())[0], "blue")

    def test_a_paper_book_without_text_says_that_answers_are_not_checked(self):
        spec = quiz(general_knowledge=True)
        for q in spec["questions"]:
            del q["evidence"]
        page = rendered(spec)
        self.assertIn("not checked against your book", page)
        self.assertNotIn("In the chapter:", page)
        self.assertNotIn("not checked against your book", rendered(quiz()))

    def test_select_all_that_apply_has_a_tick_box_for_every_option(self):
        qid, block = multi_blocks(rendered(quiz([ms(1)])))[0]
        self.assertEqual(qid, "q1")
        found = {option: (kind, mark, slip) for kind, _, option, mark, slip in ticks(block)}
        right, wrong = ("right", "Right answer", "You missed it"), ("wrong", "Not right", "You ticked it")
        self.assertEqual(found, {"RIGHT-1a": right, "RIGHT-1b": right,
                                 "WRONG-1a, which is a longer option": wrong, "WRONG-1b": wrong})
        self.assertRegex(block, r'<label class="check"><input type="radio" name="[^"]+"><span>Check</span></label>')

    def test_the_page_says_select_all_that_apply_and_not_how_many(self):
        def legend(spec):
            return re.search(r"<legend>(.*?)</legend>", rendered(spec)).group(1)
        two = legend(quiz([ms(1)]))
        self.assertIn("Select all that apply", two)
        self.assertEqual(two, legend(quiz([ms(1, answer=["a", "b", "c"], wrong=["d"])])))

    def test_select_all_that_apply_says_how_the_question_counts(self):
        block = multi_blocks(rendered(quiz([ms(1)])))[0][1]
        why = block[block.index('class="why"'):]
        for needle in ("This counts as right.",
                       "This counts as wrong. You need every right answer, and nothing else."):
            self.assertIn(needle, why)
            self.assertLess(why.index(needle), why.index("WHY-1."))

    def test_every_input_of_select_all_that_apply_has_its_own_name(self):
        names = re.findall(r'<input type="(?:radio|checkbox)" name="([^"]+)"', rendered(quiz([ms(1), ms(2), mc(3)])))
        self.assertEqual(len(names), 5 + 5 + 3)
        self.assertEqual(len(names), len(set(names)))

    def test_the_script_sets_the_order_of_the_tick_boxes(self):
        spec = quiz([ms(n) for n in range(12)])
        page = rendered(spec)
        orders = {tuple(kind for kind, *_ in ticks(block)) for _, block in multi_blocks(page)}
        self.assertGreater(len(orders), 1, "the right options are always in the same places")
        for q in spec["questions"]:
            q["answer"].reverse()
            q["wrong"].reverse()
        self.assertEqual(page, rendered(spec))

    def test_text_of_select_all_that_apply_is_escaped(self):
        bad = '<script>alert("x")</script>'
        page = rendered(quiz([ms(1, question=bad, answer=[bad + "a", bad + "b"], wrong=[bad + "c", bad + "d"])]))
        self.assertNotIn("<script", page)
        self.assertEqual(page.count(html.escape(bad)), 5)



class CliTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.spec = self.dir / "b-ch01.quiz.json"
        self.save(quiz())

    def save(self, spec):
        self.spec.write_text(json.dumps(spec), "utf-8")

    def file(self, name, text):
        path = self.dir / name
        path.write_text(text, "utf-8")
        return path

    def run_cli(self, *args, code=0):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            got = rq.main([str(a) for a in args])
        self.assertEqual(got, code, out.getvalue() + err.getvalue())
        return out.getvalue() + err.getvalue()

    def pages(self):
        return sorted(p.name for p in self.dir.rglob("*.html") if p.name != "chapter.html")

    def test_it_writes_the_page_beside_the_spec(self):
        self.assertIn("b-ch01.html", self.run_cli(self.spec))
        self.assertEqual(self.pages(), ["b-ch01.html"])
        self.assertIn("<!DOCTYPE html>", (self.dir / "b-ch01.html").read_text("utf-8"))

    def test_the_output_can_be_named(self):
        self.run_cli(self.spec, "-o", self.dir / "sub/page.html", "--theme", "light")
        self.assertIn('data-theme="light"', (self.dir / "sub/page.html").read_text("utf-8"))
        self.assertEqual(rq.default_output(Path("a/x.json")), Path("a/x.html"))

    def test_check_writes_nothing_and_counts_the_questions(self):
        out = self.run_cli(self.spec, "--check", "--source", self.file("c.md", SOURCE))
        self.assertIn("ok: 10 questions (5 true/false, 5 multiple choice, 0 select all that apply); "
                      "quotes checked against the source", out)
        self.assertEqual(self.pages(), [])

    def test_check_without_a_source_says_so(self):
        self.assertIn("quotes NOT checked", self.run_cli(self.spec, "--check"))

    def test_check_counts_select_all_that_apply(self):
        self.save(quiz([tf(1), mc(2), ms(3), ms(4)]))
        self.assertIn("(1 true/false, 1 multiple choice, 2 select all that apply)", self.run_cli(self.spec, "--check"))

    def test_an_error_stops_the_page(self):
        self.save(quiz([tf(1, answer="yes")]))
        self.assertIn("error: questions[0].answer", self.run_cli(self.spec, code=1))
        self.assertEqual(self.pages(), [])

    def test_a_warning_does_not_stop_the_page(self):
        self.save(quiz([tf(1)]))
        self.assertIn("warning: ", self.run_cli(self.spec))
        self.assertEqual(self.pages(), ["b-ch01.html"])

    def test_check_reads_the_words_of_an_html_chapter(self):
        page = self.file("chapter.html", "<p>Use <em>the</em> cache.</p>")
        self.assertIn("quotes checked", self.run_cli(self.spec, "--check", "--source", page))
        page.write_text("<p>Use the <em>index</em>.</p>", "utf-8")
        self.assertIn("not in the source", self.run_cli(self.spec, "--check", "--source", page, code=1))

    def test_check_reads_a_word_chapter(self):
        path = self.dir / "chapter.docx"
        namespace = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("word/document.xml", f'<w:document xmlns:w="{namespace}"><w:body><w:p><w:r>'
                             "<w:t>Use the cache.</w:t></w:r></w:p></w:body></w:document>")
        self.assertIn("quotes checked", self.run_cli(self.spec, "--check", "--source", path))

    def test_files_that_cannot_be_read_fail_clearly(self):
        self.assertIn("cannot read", self.run_cli(self.dir / "none.quiz.json", code=2))
        self.assertIn("not a Word document",
                      self.run_cli(self.spec, "--check", "--source", self.file("c.docx", "text"), code=2))
        self.spec.write_text("{oops", "utf-8")
        self.assertIn("cannot read", self.run_cli(self.spec, code=2))

    def test_the_sample_quiz_is_clean_and_quotes_the_sample_chapter(self):
        out = self.run_cli(SAMPLE, "--check", "--source", CHAPTER)
        self.assertNotIn("warning:", out)
        self.assertIn("quotes checked against the source", out)


class SkillTests(unittest.TestCase):
    def frontmatter(self):
        match = re.match(r"---\n(.*?)\n---\n", (SKILL / "SKILL.md").read_text("utf-8"), re.S)
        self.assertIsNotNone(match)
        return match.group(1)

    def field(self, name):
        return re.search(rf"^{name}: (.+)$", self.frontmatter(), re.M).group(1)

    def skill_text(self):
        return " ".join((SKILL / "SKILL.md").read_text("utf-8").split())

    def test_the_description_promises_a_quiz_and_points_to_the_other_skills(self):
        description = self.field("description")
        self.assertLess(len(description), 1536)
        self.assertNotRegex(description, r"[<>]")
        for needle in ("quiz", "True/False", "multiple-choice", "summarize-chapter", "flashcard-chapter",
                       "For hands-on labs or written exercises, use lab-chapter."):
            self.assertIn(needle, description)
        self.assertNotRegex(description.lower(), r"spaced|feynman|recall|reviews are due")

    def test_the_argument_hint_has_no_review_or_status(self):
        self.assertNotRegex(self.field("argument-hint"), r"review|status")

    def test_the_skill_names_the_script_the_check_and_the_folder(self):
        skill = self.skill_text()
        for needle in ("scripts/render_quiz.py", "--check --source", "references/web-pages.md", "chapter-practice/",
                       "general_knowledge"):
            self.assertIn(needle, skill)

    def test_the_skill_keeps_the_files_of_the_chat_sessions(self):
        skill = self.skill_text()
        for needle in (".bank.json", ".progress.json", "Don't delete"):
            self.assertIn(needle, skill)

    def test_every_link_in_the_skill_leads_to_a_file(self):
        links = re.findall(r"\]\(([^)#]+)\)", (SKILL / "SKILL.md").read_text("utf-8"))
        self.assertTrue(links)
        for link in links:
            self.assertTrue((SKILL / link).is_file(), link)

    def test_the_schema_reference_names_every_field(self):
        schema = (SKILL / "references/quiz-schema.md").read_text("utf-8")
        for field in ("theme", "book", "title", "author", "chapter_number", "chapter_title", "source",
                      "general_knowledge", "questions", "type", "concept", "question", "answer", "wrong",
                      "explanation", "evidence", "look_up", "new_situation"):
            self.assertIn(f"`{field}`", schema)

    def test_the_chat_session_is_gone(self):
        for name in ("scripts/practice.py", "references/bank-schema.md", "examples/sample-bank.json"):
            self.assertFalse((SKILL / name).exists(), name)

    def test_nothing_else_still_promises_reviews(self):
        lab = SKILLS / "lab-chapter"
        for path in (lab / "SKILL.md", lab / "scripts/labs.py", lab / "references/lab-types.md",
                     SKILLS / "summarize-chapter/references/web-pages.md",
                     SKILLS / "flashcard-chapter/scripts/render_cards.py",
                     PLUGIN / ".claude-plugin/plugin.json", ROOT / ".claude-plugin/marketplace.json"):
            text = " ".join(path.read_text("utf-8").lower().split())
            for gone in ("spaced review", "spaced-repetition", "spaced repetition", "problem bank", "practice.py",
                         "`apply` problems"):
                self.assertNotIn(gone, text, f"{path.name}: {gone}")

    def test_the_readme_has_no_review_or_status_commands(self):
        readme = (PLUGIN / "README.md").read_text("utf-8")
        self.assertNotRegex(readme, r"practice-chapter (review|status)")
        self.assertIn("phone", readme)

    def test_the_description_names_select_all_that_apply(self):
        description = self.field("description")
        self.assertIn("select all that apply", description.lower())
        self.assertLess(len(description), 1536)

    def test_the_skill_says_how_to_write_select_all_that_apply(self):
        skill = self.skill_text()
        for needle in ("`multiple-selection`", "1 question in 4", "Vary the number of right answers", "Which two",
                       "One passage", "every option in `answer`", "final after **Check**"):
            self.assertIn(needle, skill)

    def test_the_schema_reference_gives_the_rules_of_the_third_type(self):
        schema = " ".join((SKILL / "references/quiz-schema.md").read_text("utf-8").split())
        for needle in ("`multiple-selection`", "4 to 6", "same number of right answers"):
            self.assertIn(needle, schema)

    def test_the_sample_quiz_shows_select_all_that_apply(self):
        questions = json.loads(SAMPLE.read_text("utf-8"))["questions"]
        found = {q["concept"]: len(q["answer"]) for q in questions if q["type"] == "multiple-selection"}
        self.assertEqual(found, {"filling the cache": 2, "stale data": 3, "stampede": 2})


class EvalFixtureTests(unittest.TestCase):
    """Some quiz evals start from a quiz left by an earlier round: keep those quizzes valid."""

    def test_saved_quizzes_are_valid(self):
        specs = sorted(EVALS.glob("*/files/**/*.quiz.json"))
        self.assertTrue(specs)
        for path in specs:
            book = json.loads(path.read_text("utf-8"))["book"]
            chapter = path.parent.parent / book["source"]
            report = rq.validate(json.loads(path.read_text("utf-8")), chapter.read_text("utf-8"))[1]
            self.assertEqual((report.errors, report.warnings), ([], []), path.name)


if __name__ == "__main__":
    unittest.main()
