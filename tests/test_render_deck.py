"""Tests for plugins/chapter-deck/skills/summarize-chapter/scripts/render_deck.py."""

import copy
import html
import importlib.util
import json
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
        "appendix": [
            {"expression": "set up", "type": "phrasal verb", "meaning": "m", "example": "e"},
        ],
    }


class ValidateTests(unittest.TestCase):
    def test_minimal_spec_is_valid(self):
        _, report = rd.validate(minimal())
        self.assertEqual(report.errors, [])

    def test_missing_required_fields_are_all_reported(self):
        _, report = rd.validate({"book": {}, "concepts": [{}], "appendix": [{}]})
        joined = "\n".join(report.errors)
        for needle in ("book.title", "book.chapter_title", "big_idea", "concepts[0].points",
                       "concepts[0].title", "takeaways", "appendix[0].expression", "appendix[0].type"):
            self.assertIn(needle, joined)

    def test_appendix_type_must_be_known(self):
        s = minimal()
        s["appendix"][0]["type"] = "proverb"
        _, report = rd.validate(s)
        self.assertTrue(any("appendix[0].type" in e for e in report.errors))

    def test_appendix_type_is_case_insensitive(self):
        s = minimal()
        s["appendix"][0]["type"] = "Phrasal Verb"
        norm, report = rd.validate(s)
        self.assertEqual(report.errors, [])
        self.assertEqual(norm["appendix"][0]["type"], "phrasal verb")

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
        s["appendix"].append(dict(s["appendix"][0]))
        _, report = rd.validate(s)
        self.assertEqual(report.errors, [])
        joined = "\n".join(report.warnings)
        self.assertIn("6 points", joined)
        self.assertIn("5 terms", joined)
        self.assertIn("define it once", joined)
        self.assertIn("duplicate expression", joined)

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

    def test_empty_appendix_warns_not_errors(self):
        s = minimal()
        s["appendix"] = []
        _, report = rd.validate(s)
        self.assertEqual(report.errors, [])
        self.assertTrue(any("appendix: empty" in w for w in report.warnings))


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

    def test_appendix_is_grouped_and_paginated(self):
        s = minimal()
        s["appendix"] = (
            [{"expression": f"idiom {i}", "type": "idiom", "meaning": "m", "example": "e"} for i in range(5)]
            + [{"expression": f"verb {i}", "type": "phrasal verb", "meaning": "m", "example": "e"} for i in range(2)]
        )
        out = self.render(s)
        self.assertIn("Idioms (1/2)", out)
        self.assertIn("Idioms (2/2)", out)
        self.assertIn(">Phrasal verbs</h2>", out)
        self.assertLess(out.index(">Phrasal verbs</h2>"), out.index("Idioms (1/2)"))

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
        self.assertEqual(out.count('<section class="slide'), 16)


class SampleFidelityTests(unittest.TestCase):
    """The sample is the skill's worked example: its quotes must be verbatim."""

    def test_in_chapter_quotes_are_verbatim(self):
        chapter = " ".join(CHAPTER.read_text().split()).replace("*", "")
        for e in json.loads(SAMPLE.read_text())["appendix"]:
            if e.get("in_chapter"):
                self.assertIn(e["in_chapter"], chapter, e["expression"])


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
            for e in json.loads(deck.read_text())["appendix"]:
                if e.get("in_chapter"):
                    self.assertIn(e["in_chapter"], chapter, f"{deck}: {e['expression']}")

    def test_fixture_html_shows_every_concept_title(self):
        for deck in self.decks():
            html_file = deck.with_suffix("").with_suffix(".html")
            self.assertTrue(html_file.exists(), str(html_file))
            page = html_file.read_text()
            for c in json.loads(deck.read_text())["concepts"]:
                self.assertIn(html.escape(c["title"]), page, f"{html_file}: {c['title']}")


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


if __name__ == "__main__":
    unittest.main()
