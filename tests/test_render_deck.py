"""Tests for plugins/chapter-deck/skills/summarize-chapter/scripts/render_deck.py."""

import copy
import html
import importlib.util
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1] / "plugins/chapter-deck/skills/summarize-chapter"
SCRIPT = SKILL / "scripts/render_deck.py"
SAMPLE = SKILL / "examples/sample-deck.json"
CHAPTER = SKILL / "examples/sample-chapter.md"

spec_ = importlib.util.spec_from_file_location("render_deck", SCRIPT)
rd = importlib.util.module_from_spec(spec_)
assert spec_.loader is not None
sys.modules["render_deck"] = rd
spec_.loader.exec_module(rd)


def minimal() -> dict:
    return {
        "book": {"title": "B", "chapter_title": "C"},
        "big_idea": "Idea.",
        "concepts": [{"title": "T", "summary": "S", "points": ["p"]}],
        "takeaways": ["t"],
    }


def old_entry(**over) -> dict:
    """An appendix entry, as decks had it before 0.7.0."""
    return {"expression": "set up", "type": "phrasal verb", "meaning": "m", "example": "e", **over}


class ValidateTests(unittest.TestCase):
    def test_minimal_spec_is_valid(self):
        _, report = rd.validate(minimal())
        self.assertEqual(report.errors, [])

    def test_missing_required_fields_are_all_reported(self):
        _, report = rd.validate({"book": {}, "concepts": [{}]})
        joined = "\n".join(report.errors)
        for needle in ("book.title", "book.chapter_title", "big_idea", "concepts[0].points",
                       "concepts[0].title", "takeaways"):
            self.assertIn(needle, joined)

    def test_numeric_chapter_number_is_accepted(self):
        s = minimal()
        s["book"]["chapter_number"] = 4
        norm, report = rd.validate(s)
        self.assertEqual(report.errors, [])
        self.assertEqual(norm["book"]["chapter_number"], "4")

    def test_crowding_and_duplicates_warn(self):
        s = minimal()
        s["concepts"][0]["points"] = ["p"] * 6
        s["concepts"][0]["jargon"] = [{"term": f"t{i}", "definition": "d"} for i in range(5)]
        s["concepts"].append({"title": "T2", "summary": "S", "points": ["p"],
                              "jargon": [{"term": "T0", "definition": "again"}]})
        _, report = rd.validate(s)
        self.assertEqual(report.errors, [])
        joined = "\n".join(report.warnings)
        self.assertIn("6 points", joined)
        self.assertIn("5 terms", joined)
        self.assertIn("define it once", joined)

    def test_text_that_cannot_fit_warns(self):
        s = minimal()
        c = s["concepts"][0]
        c.update(summary="s" * 160, points=["p" * 165] * 5, example="e" * 175, why_it_matters="w" * 140)  # 1300
        c["jargon"] = [{"term": f"t{i}", "definition": "d" * 125, "analogy": "a" * 50} for i in range(4)]  # 700
        self.assertEqual(rd.validate(s)[1].warnings, [])
        c["summary"] += "s"
        c["jargon"][0]["analogy"] += "a"
        joined = "\n".join(rd.validate(s)[1].warnings)
        self.assertIn("concepts[0]: 1301 chars", joined)
        self.assertIn("concepts[0].jargon: 701 chars", joined)

    def test_a_slide_without_a_jargon_box_holds_more_text(self):
        s = minimal()
        s["concepts"][0].update(summary="s", points=["p" * 165] * 5, example="e" * 500, why_it_matters="w" * 474)  # 1800
        self.assertEqual(rd.validate(s)[1].warnings, [])
        s["concepts"][0]["summary"] = "ss"
        self.assertIn("concepts[0]: 1801 chars", "\n".join(rd.validate(s)[1].warnings))

    def test_analogy_leading_like_is_stripped(self):
        s = minimal()
        s["concepts"][0]["jargon"] = [
            {"term": "a", "definition": "d", "analogy": "Like a coin dropped in the sea"},
            {"term": "b", "definition": "d", "analogy": "Think of it as: a library"},
            {"term": "c", "definition": "d", "analogy": "likely story"},
        ]
        norm, _ = rd.validate(s)
        got = [j["analogy"] for j in norm["concepts"][0]["jargon"]]
        self.assertEqual(got, ["a coin dropped in the sea", "a library", "likely story"])


class RenderTests(unittest.TestCase):
    def render(self, s):
        norm, report = rd.validate(s)
        self.assertEqual(report.errors, [])
        return rd.render(norm)

    def test_html_is_escaped(self):
        s = minimal()
        s["book"]["title"] = "<script>alert(1)</script>"
        s["concepts"][0]["points"] = ["a < b & c"]
        out = self.render(s)
        self.assertNotIn("<script>alert", out)
        self.assertIn("&lt;script&gt;", out)
        self.assertIn("a &lt; b &amp; c", out)

    def test_jargon_box_only_when_terms_exist(self):
        s = minimal()
        self.assertNotIn('class="jargon"', self.render(s))
        s["concepts"][0]["jargon"] = [{"term": "TTL", "definition": "Time-to-live."}]
        s["concepts"][0]["points"] = ["Each TTL is short. Another TTL here."]
        out = self.render(s)
        self.assertIn("Jargon buster", out)
        self.assertEqual(out.count('<span class="term">TTL</span>'), 1)

    def test_term_marking_handles_plurals_and_skips_attributes(self):
        out = rd.mark_terms('<a title="cache">caches are fast</a>', ["cache"], set())
        self.assertIn('title="cache"', out)
        self.assertIn('<span class="term">caches</span>', out)

    def test_theme_defaults_to_dark(self):
        self.assertIn('data-theme="dark"', self.render(minimal()))

    def test_theme_argument_overrides_spec(self):
        s = minimal()
        s["theme"] = "light"
        norm, _ = rd.validate(s)
        self.assertIn('data-theme="light"', rd.render(norm))
        self.assertIn('data-theme="dark"', rd.render(norm, "dark"))

    def test_unknown_theme_is_an_error(self):
        s = minimal()
        s["theme"] = "neon"
        _, report = rd.validate(s)
        self.assertTrue(any(e.startswith("theme:") for e in report.errors))
        norm, _ = rd.validate(minimal())
        with self.assertRaises(ValueError):
            rd.render(norm, "neon")

    def test_every_colour_variable_is_defined_for_both_themes(self):
        import re as _re
        css = rd.TEMPLATE
        light = css[css.index(":root{"):css.index(":root[data-theme")]
        dark = css[css.index(':root[data-theme="dark"]'):]
        dark = dark[:dark.index("}")]
        names = lambda block: set(_re.findall(r"(--[\w-]+):", block))
        self.assertEqual(names(light), names(dark))
        used = set(_re.findall(r"var\((--[\w-]+)\)", css))
        self.assertLessEqual(used, names(light))

    def test_sample_renders_with_no_warnings(self):
        norm, report = rd.validate(json.loads(SAMPLE.read_text()))
        self.assertEqual(report.errors, [])
        self.assertEqual(report.warnings, [])
        out = rd.render(norm)
        self.assertEqual(out.count('<section class="slide'), 10)


class ValidatorErrorTests(unittest.TestCase):
    """Each error the validator reports for a wrong type, so that a bad spec never crashes the renderer."""

    def errors(self, spec) -> str:
        return "\n".join(rd.validate(spec)[1].errors)

    def warnings(self, spec) -> str:
        return "\n".join(rd.validate(spec)[1].warnings)

    def test_a_spec_that_is_not_an_object(self):
        self.assertEqual(rd.validate([])[1].errors, ["root: must be a JSON object"])

    def test_book_must_be_an_object(self):
        s = minimal()
        s["book"] = "x"
        self.assertIn("book: required object", self.errors(s))

    def test_an_optional_text_must_be_a_string(self):
        s = minimal()
        s["book"]["author"] = 5
        self.assertIn("book.author: must be a string if present", self.errors(s))

    def test_concepts_must_be_a_non_empty_list(self):
        for value in ([], "x", None):
            s = minimal()
            s["concepts"] = value
            self.assertIn("concepts: required non-empty list", self.errors(s), value)

    def test_a_long_chapter_may_have_any_number_of_concepts(self):
        for count in (9, 30):
            s = minimal()
            s["concepts"] = [copy.deepcopy(s["concepts"][0]) for _ in range(count)]
            self.assertEqual(self.warnings(s), "", count)

    def test_more_than_seven_takeaways_or_connections_warn(self):
        for count, warned in ((7, False), (8, True)):
            s = minimal()
            s["takeaways"] = ["t"] * count
            s["connections"] = {"points": ["p"] * count}
            got = self.warnings(s)
            for needle in (f"takeaways: {count} points", f"connections.points: {count} points"):
                self.assertEqual(needle in got, warned, (needle, got))

    def test_a_concept_must_be_an_object(self):
        s = minimal()
        s["concepts"] = ["x"]
        self.assertIn("concepts[0]: must be an object", self.errors(s))

    def test_points_must_be_a_non_empty_list_of_strings(self):
        for value, message in (("x", "must be a list of non-empty strings"),
                               (["", "p"], "must be a list of non-empty strings"),
                               ([], "must not be empty")):
            s = minimal()
            s["concepts"][0]["points"] = value
            self.assertIn(f"concepts[0].points: {message}", self.errors(s), value)

    def test_missing_points_are_reported(self):
        s = minimal()
        del s["concepts"][0]["points"]
        self.assertIn("concepts[0].points: required list of strings", self.errors(s))

    def test_an_optional_string_list_may_be_missing(self):
        # Every caller asks for a required list. The helper still handles the optional case.
        report = rd.Report()
        self.assertEqual(rd._str_list({}, "points", "p", report, required=False), [])
        self.assertEqual(report.errors, [])

    def test_a_long_point_warns(self):
        s = minimal()
        s["concepts"][0]["points"] = ["p" * (rd.MAX_POINT_CHARS + 1)]
        self.assertIn("concepts[0].points[0]:", self.warnings(s))

    def test_jargon_must_be_a_list_and_its_items_objects(self):
        s = minimal()
        s["concepts"][0]["jargon"] = "x"
        self.assertIn("concepts[0].jargon: must be a list", self.errors(s))
        s["concepts"][0]["jargon"] = ["x"]
        self.assertIn("concepts[0].jargon[0]: must be an object", self.errors(s))

    def test_a_long_definition_warns(self):
        s = minimal()
        s["concepts"][0]["jargon"] = [{"term": "t", "definition": "d" * (rd.MAX_DEFINITION_CHARS + 1)}]
        self.assertIn("concepts[0].jargon[0].definition:", self.warnings(s))

    def test_connections_must_be_an_object(self):
        s = minimal()
        s["connections"] = "x"
        self.assertIn("connections: must be an object if present", self.errors(s))

    def test_takeaways_must_be_a_list_of_strings(self):
        s = minimal()
        s["takeaways"] = [1]
        self.assertIn("root.takeaways: must be a list of non-empty strings", self.errors(s))
        s["takeaways"] = []
        self.assertIn("root.takeaways: must not be empty", self.errors(s))

    def test_a_theme_must_be_known(self):
        s = minimal()
        s["theme"] = "neon"
        self.assertIn("theme: must be one of dark, light (got 'neon')", self.errors(s))


class CoverageTests(unittest.TestCase):
    """`chapter_concepts` lists the ideas of the chapter, and --check says which have no slide."""

    def deck(self, chapter_concepts) -> dict:
        s = minimal() | {"chapter_concepts": chapter_concepts}
        s["concepts"] = [{
            "title": "Eviction policy",
            "summary": "A cache stores **recent** answers.",
            "points": ["Use a *time-to-live* for each entry.", "A lookup takes O(1) time."],
            "example": "The chapter shows a warm start.",
            "why_it_matters": "It prevents a slow morning.",
            "jargon": [{"term": "LRU", "definition": "Least recently used entry.", "analogy": "an old shelf"}],
        }]
        s["connections"] = {"points": ["The next idea is a hot key."]}
        s["takeaways"] = ["Plan for a cold start."]
        return s

    def warnings(self, *entries) -> list[str]:
        report = rd.validate(self.deck(list(entries)))[1]
        self.assertEqual(report.errors, [])
        return report.warnings

    def only_warning(self, *entries) -> str:
        warnings = self.warnings(*entries)
        self.assertEqual(len(warnings), 1, warnings)
        return warnings[0]

    def test_the_title_summary_bullets_terms_and_definitions_cover_a_concept(self):
        for where, name in (("title", "Eviction policy"), ("summary", "cache stores"), ("bullet", "lookup takes"),
                            ("term", "LRU"), ("definition", "least recently used")):
            with self.subTest(where):
                self.assertEqual(self.warnings({"concept": name}), [])

    def test_case_extra_spaces_and_emphasis_are_ignored(self):
        for name in ("EVICTION   Policy", "stores recent answers", "a time-to-live for each", "stores *recent*",
                     "takes O(1) time"):
            with self.subTest(name):
                self.assertEqual(self.warnings({"concept": name}), [])

    def test_covered_by_gives_the_words_of_the_slide(self):
        entry = {"concept": "Why size is a bad measure", "section": "Hits and misses",
                 "covered_by": "stores **recent**  answers"}
        self.assertEqual(self.warnings(entry), [])

    def test_an_uncovered_concept_is_named(self):
        warning = self.only_warning({"concept": "LRU"}, {"concept": "Thundering herd"})
        for needle in ("chapter_concepts[1]", "'Thundering herd'", "not covered"):
            self.assertIn(needle, warning)

    def test_covered_by_must_be_on_a_slide_even_if_the_name_is(self):
        warning = self.only_warning({"concept": "Eviction policy", "covered_by": "removes the oldest entry"})
        self.assertIn("'Eviction policy'", warning)
        self.assertIn("'removes the oldest entry'", warning)

    def test_part_of_a_word_does_not_count(self):
        for name in ("cach", "answer", "live", "victio"):
            with self.subTest(name):
                self.assertEqual(len(self.warnings({"concept": name})), 1)

    def test_a_name_of_only_emphasis_marks_covers_nothing(self):
        self.only_warning({"concept": "**"})

    def test_words_of_two_texts_do_not_join(self):
        self.assertEqual(len(self.warnings({"concept": "recent answers. Use a"})), 1)

    def test_other_parts_of_the_deck_do_not_count(self):
        for where, name in (("takeaways", "cold start"), ("connections", "hot key"), ("example", "warm start"),
                            ("why it matters", "slow morning"), ("analogy", "old shelf")):
            with self.subTest(where):
                self.assertEqual(len(self.warnings({"concept": name})), 1)

    def test_wrong_types_are_errors(self):
        for value, message in (
            ("x", "chapter_concepts: must be a list"),
            (["x"], "chapter_concepts[0]: must be an object"),
            ([{}], "chapter_concepts[0].concept: required non-empty string"),
            ([{"concept": 5}], "chapter_concepts[0].concept: required non-empty string"),
            ([{"concept": "LRU", "section": 5}], "chapter_concepts[0].section: must be a string if present"),
            ([{"concept": "LRU", "covered_by": 5}], "chapter_concepts[0].covered_by: must be a string if present"),
        ):
            with self.subTest(value=value):
                self.assertEqual(rd.validate(self.deck(value))[1].errors, [message])

    def test_a_missing_or_empty_list_gets_no_message(self):
        for spec in (minimal(), self.deck(None), self.deck([])):
            report = rd.validate(spec)[1]
            self.assertEqual((report.errors, report.warnings, report.notes), ([], [], []))

    def test_check_counts_the_covered_concepts(self):
        for entries, ending, warned in (
            (None, "", False),
            ([{"concept": "LRU"}], ", 1 of 1 listed concepts covered", False),
            ([{"concept": "LRU"}, {"concept": "Thundering herd"}], ", 1 of 2 listed concepts covered", True),
        ):
            with self.subTest(ending=ending), tempfile.TemporaryDirectory() as d:
                p = Path(d) / "x.deck.json"
                p.write_text(json.dumps(self.deck(entries)))
                r = subprocess.run([sys.executable, str(SCRIPT), str(p), "--check"], capture_output=True, text=True)
                self.assertEqual((r.returncode, r.stdout.strip()), (0, f"ok: 1 concepts, 1 jargon terms{ending}"))
                self.assertEqual("Thundering herd" in r.stderr, warned, r.stderr)

    def test_the_sample_lists_its_concepts_and_covers_them_all(self):
        sample = json.loads(SAMPLE.read_text())
        listed = sample.get("chapter_concepts", [])
        self.assertGreaterEqual(len(listed), len(sample["concepts"]))
        self.assertEqual(rd.validate(sample)[1].warnings, [])


class RoadmapTests(unittest.TestCase):
    """The roadmap of a long chapter continues on more slides: 10 titles, then 14 on each."""

    def page(self, count: int) -> str:
        s = minimal()
        s["concepts"] = [{"title": f"Idea {n}", "summary": "S", "points": ["p"]} for n in range(1, count + 1)]
        norm, report = rd.validate(s)
        self.assertEqual(report.errors, [])
        return rd.render(norm)

    def test_each_title_appears_once_and_the_numbers_continue(self):
        for count, sizes in ((10, [10]), (11, [10, 1]), (24, [10, 14]), (25, [10, 14, 1])):
            with self.subTest(count):
                lists = re.findall(r'<ol class="roadmap">(.*?)</ol>', self.page(count))
                items = [re.findall(r'<span class="n">(\d+)</span><span>(.*?)</span>', one) for one in lists]
                self.assertEqual([len(one) for one in items], sizes)
                self.assertEqual([item for one in items for item in one],
                                 [(str(n), f"Idea {n}") for n in range(1, count + 1)])

    def test_the_extra_slides_come_before_the_first_concept_and_have_their_own_names(self):
        labels = re.findall(r'<section class="slide[^"]*" aria-label="([^"]+)"', self.page(25))
        self.assertEqual(labels[1], "Big idea and roadmap")
        for label in labels[2:4]:
            self.assertTrue(label.startswith("Main concepts (continued)"), label)
        self.assertEqual(labels[4], "Concept 1: Idea 1")
        self.assertEqual(len(labels), len(set(labels)))


class OldDeckTests(unittest.TestCase):
    """Decks made before 0.7.0 have an appendix. They still render, without it."""

    def old(self, appendix) -> dict:
        return minimal() | {"appendix": appendix}

    def test_the_appendix_gets_one_note_and_nothing_else(self):
        norm, report = rd.validate(self.old([old_entry(), old_entry(type="proverb")]))
        self.assertEqual((report.errors, report.warnings), ([], []))
        [note] = report.notes
        self.assertTrue(note.startswith("appendix: this deck was made before version 0.7.0."), note)
        for needle in ("Its 2 phrasal verbs and idioms", "no longer shown", "Leave the field in the spec",
                       "/chapter-deck:flashcard-chapter"):
            self.assertIn(needle, note)
        self.assertEqual(rd.render(norm), rd.render(rd.validate(minimal())[0]))

    def test_an_empty_or_odd_appendix_gets_no_note(self):
        for appendix in ([], None, "x", {}, 3):
            report = rd.validate(self.old(appendix))[1]
            self.assertEqual((report.errors, report.warnings, report.notes), ([], [], []), appendix)

    def test_the_template_has_no_styles_of_the_appendix(self):
        for needle in (".card", ".chip", ".howto", ".index{", "card:"):
            self.assertNotIn(needle, rd.TEMPLATE)


class EvalDeckFixtureTests(unittest.TestCase):
    """The review evals start from decks left by earlier rounds: keep those decks valid."""

    EVALS = Path(__file__).resolve().parent / "evals"

    def decks(self):
        return sorted(self.EVALS.glob("*/files/chapter-decks/*.deck.json"))

    @staticmethod
    def chapter_for(deck: Path) -> Path:
        files = deck.parents[1]
        return files / deck.name.replace(".deck.json", ".md")

    def test_fixture_decks_exist(self):
        self.assertGreaterEqual(len(self.decks()), 3)

    def test_fixture_decks_have_no_errors_or_warnings(self):
        for deck in self.decks():
            _, report = rd.validate(json.loads(deck.read_text()))
            self.assertEqual(report.errors, [], str(deck))
            self.assertEqual(report.warnings, [], str(deck))

    def test_fixture_quotes_are_verbatim(self):
        for deck in self.decks():
            chapter = " ".join(self.chapter_for(deck).read_text().split()).replace("*", "")
            for e in json.loads(deck.read_text()).get("appendix", []):
                if e.get("in_chapter"):
                    self.assertIn(e["in_chapter"], chapter, f"{deck}: {e['expression']}")

    def test_fixture_html_shows_every_concept_title(self):
        for deck in self.decks():
            html_file = deck.with_suffix("").with_suffix(".html")
            self.assertTrue(html_file.exists(), str(html_file))
            page = html_file.read_text()
            for c in json.loads(deck.read_text())["concepts"]:
                self.assertIn(html.escape(c["title"]), page, f"{html_file}: {c['title']}")

    def test_only_the_old_deck_still_has_an_appendix(self):
        for deck in self.decks():
            old = deck.parents[2].name == "deck-old-appendix-offers-cards"
            entries = json.loads(deck.read_text()).get("appendix", [])
            self.assertEqual(len(entries), 6 if old else 0, str(deck))
            page = deck.with_suffix("").with_suffix(".html").read_text()
            self.assertEqual('class="slide appendix' in page, old, str(deck))


class EvalGraderTextTests(unittest.TestCase):
    """An eval judge gets one grader's text, so each grader must stand alone."""

    EVALS = Path(__file__).resolve().parent / "evals"

    @staticmethod
    def text(grader: Path) -> str:
        return " ".join(grader.read_text("utf-8").split())

    def test_no_grader_points_at_a_question_it_does_not_state(self):
        graders = sorted(self.EVALS.glob("*/graders/*.md"))
        self.assertTrue(graders)
        for grader in graders:
            with self.subTest(str(grader.relative_to(self.EVALS))):
                self.assertNotIn("that question", self.text(grader))

    def test_the_short_chapter_grader_lists_the_chapter_points(self):
        text = self.text(self.EVALS / "deck-pauses-for-review/graders/07-the-short-chapter-is-not-padded.md")
        for number in range(1, 7):
            with self.subTest(point=number):
                self.assertIn(f"({number})", text)
        self.assertIn("joins points 3 and 4", text)


class CliTests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True)

    def test_check_and_render(self):
        with tempfile.TemporaryDirectory() as d:
            ok = self.run_cli(str(SAMPLE), "--check")
            self.assertEqual(ok.returncode, 0, ok.stderr)
            out = Path(d) / "nested" / "deck.html"
            r = self.run_cli(str(SAMPLE), "-o", str(out))
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertTrue(out.read_text().startswith("<!DOCTYPE html>"))

    def test_theme_flag(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "deck.html"
            r = self.run_cli(str(SAMPLE), "-o", str(out), "--theme", "light")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn('data-theme="light"', out.read_text())
            self.assertNotEqual(self.run_cli(str(SAMPLE), "--theme", "neon").returncode, 0)

    def test_check_prints_the_note_of_an_old_deck_and_counts_jargon_terms(self):
        with tempfile.TemporaryDirectory() as d:
            spec = minimal() | {"appendix": [old_entry()]}
            spec["concepts"][0]["jargon"] = [{"term": "a", "definition": "d"}, {"term": "b", "definition": "d"}]
            p = Path(d) / "old.deck.json"
            p.write_text(json.dumps(spec))
            check = self.run_cli(str(p), "--check")
            self.assertEqual((check.returncode, check.stdout.strip()), (0, "ok: 1 concepts, 2 jargon terms"))
            self.assertIn("note: appendix:", check.stderr)
            made = self.run_cli(str(p))
            self.assertEqual(made.returncode, 0, made.stderr)
            self.assertIn("note: appendix:", made.stderr)

    def test_invalid_spec_exits_1(self):
        with tempfile.TemporaryDirectory() as d:
            bad = copy.deepcopy(minimal())
            del bad["big_idea"]
            p = Path(d) / "bad.json"
            p.write_text(json.dumps(bad))
            r = self.run_cli(str(p), "--check")
            self.assertEqual(r.returncode, 1)
            self.assertIn("big_idea", r.stderr)

    def test_unreadable_json_exits_2(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.json"
            p.write_text("{not json")
            self.assertEqual(self.run_cli(str(p)).returncode, 2)


class SkillDocTests(unittest.TestCase):
    """summarize-chapter no longer collects phrasal verbs and idioms."""

    def read(self, name: str) -> str:
        return (SKILL / name).read_text("utf-8")

    def test_the_steps_are_numbered_1_to_5(self):
        skill = self.read("SKILL.md")
        self.assertEqual(re.findall(r"^## Step (\d)", skill, re.M), ["1", "2", "3", "4", "5"])
        numbers = {int(n) for n in re.findall(r"Steps? (\d)", skill)} | {int(n) for n in re.findall(r"Steps? \d[–-](\d)", skill)}
        self.assertLessEqual(numbers, {1, 2, 3, 4, 5})

    def test_no_step_collects_expressions(self):
        skill = self.read("SKILL.md")
        for gone in ("Appendix of phrasal verbs", "in_chapter", "appendix entries", "in the appendix"):
            self.assertNotIn(gone, skill)

    def test_its_own_slide_text_still_has_plain_english(self):
        skill = " ".join(self.read("SKILL.md").split())
        self.assertIn("**Don't use idioms or phrasal verbs in your own text.**", skill)

    def test_it_says_what_to_do_with_an_old_deck(self):
        skill = " ".join(self.read("SKILL.md").split())
        [rule] = re.findall(r"\*\*A deck made before version 0\.7\.0\*\*.*?(?= - |$| 3\. )", skill)
        for needle in ("appendix", "note:", "Leave the field in the spec", "/chapter-deck:flashcard-chapter",
                       "only if the reader asks"):
            self.assertIn(needle, rule)

    def test_there_is_no_upper_limit_on_concepts(self):
        for name in ("SKILL.md", "references/deck-schema.md"):
            text = " ".join(self.read(name).split())
            for gone in ("3–7", "3-7", "eighth concept"):
                with self.subTest(name, gone=gone):
                    self.assertNotIn(gone, text)

    def test_they_describe_the_concept_list(self):
        for name in ("SKILL.md", "references/deck-schema.md"):
            for needle in ("chapter_concepts", "covered_by"):
                with self.subTest(name, needle=needle):
                    self.assertIn(needle, self.read(name))

    def test_the_schema_has_no_appendix_field(self):
        schema = self.read("references/deck-schema.md")
        fields = schema.split("```jsonc", 1)[1].split("```", 1)[0]
        self.assertNotIn("appendix", fields)


if __name__ == "__main__":
    unittest.main()
