"""Tests for plugins/chapter-deck/skills/flashcard-chapter."""

import contextlib
import importlib.util
import io
import json
import re
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
import zipfile
from pathlib import Path

SKILLS = Path(__file__).resolve().parents[1] / "plugins/chapter-deck/skills"
SKILL = SKILLS / "flashcard-chapter"
SCRIPT = SKILL / "scripts/render_cards.py"
SAMPLE = SKILL / "examples/sample-cards.json"
CHAPTER = SKILLS / "summarize-chapter/examples/sample-chapter.md"
EVALS = Path(__file__).resolve().parent / "evals"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


rc = load("render_cards", SCRIPT)
rd = load("render_deck", SKILLS / "summarize-chapter/scripts/render_deck.py")
render_quiz = load("render_quiz", SKILLS / "practice-chapter/scripts/render_quiz.py")
labs = load("labs", SKILLS / "lab-chapter/scripts/labs.py")


def card(**over) -> dict:
    entry = {"expression": "set up", "type": "phrasal verb", "meaning": "To make ready.",
             "in_chapter": "It is easy to **set up**", "example": "We **set up** a desk."}
    entry.update(over)
    return entry


def definition(**over) -> dict:
    entry = {"expression": "hit ratio", "type": "definition", "meaning": "The part of the requests that the cache answers.",
             "in_chapter": "the **hit ratio** is high"}
    entry.update(over)
    return entry


def fact(**over) -> dict:
    entry = {"type": "fact", "question": "How many requests reach the database?", "answer": "1 in 20.",
             "in_chapter": "only **one request in twenty** reaches it"}
    entry.update(over)
    return entry


def without(entry: dict, key: str) -> dict:
    return {k: v for k, v in entry.items() if k != key}


def minimal(*cards: dict) -> dict:
    return {"book": {"title": "B", "chapter_title": "C", "source": "c.md"}, "cards": list(cards) or [card()]}


WORD = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def word_file(path: Path, body: str) -> Path:
    """A .docx with only the part that holds the text. `body` is the XML of its paragraphs."""
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("word/document.xml", f"<w:document {WORD}><w:body>{body}</w:body></w:document>")
    return path


class SourceTextTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)

    def file(self, name: str, text: str) -> Path:
        path = self.dir / name
        path.write_text(text, encoding="utf-8")
        return path

    def assert_found(self, path: Path, quote: str, found: bool = True):
        self.assertEqual(rc.flatten(quote) in rc.flatten(rc.source_text(path)), found, quote)

    def test_a_quote_may_cross_tags_and_entities(self):
        page = self.file("c.html", "<p>We <em>fall back on</em> it. Don&rsquo;t un<em>do</em> this &amp; that.</p>")
        self.assert_found(page, "We fall back on it. Don't undo this & that.")

    def test_a_quote_may_cross_paragraphs_and_line_breaks(self):
        page = self.file("c.xhtml", '<?xml version="1.0"?><html><body><h2>Title</h2><p>One.</p>'
                                    "<ul><li>two</li><li>three<br/>four&nbsp;five</li></ul></body></html>")
        self.assert_found(page, "Title One. two three four five")

    def test_scripts_styles_and_comments_are_not_the_chapter(self):
        page = self.file("c.htm", "<style>p{x:hidden rule}</style><script>var s='hidden code'</script>"
                                  "<!-- hidden note --><p>x</p>")
        for quote in ("hidden rule", "hidden code", "hidden note"):
            self.assert_found(page, quote, False)

    def test_a_quote_copied_with_its_markup_is_not_in_the_page(self):
        self.assert_found(self.file("c.html", "<p>We <em>fall</em> back.</p>"), "We <em>fall</em> back.", False)

    def test_other_files_are_read_as_they_are(self):
        path = self.file("c.md", "Use `<em>` for &amp; stress.")
        self.assertEqual(rc.source_text(path), "Use `<em>` for &amp; stress.")

    def test_a_word_file_gives_the_text_of_its_paragraphs(self):
        path = word_file(self.dir / "c.docx",
                         '<w:p><w:r><w:t xml:space="preserve">We fall </w:t></w:r><w:r><w:t>ba</w:t></w:r>'
                         '<w:r><w:t xml:space="preserve">ck on it.</w:t></w:r>'
                         "<w:r><w:delText> Deleted.</w:delText></w:r></w:p>"
                         "<w:p><w:r><w:t>Next</w:t><w:tab/><w:t>line</w:t><w:br/><w:t>here</w:t></w:r></w:p>")
        self.assert_found(path, "We fall back on it. Next line here")
        self.assert_found(path, "Deleted", False)

    def test_a_broken_word_file_is_rejected(self):
        empty = self.dir / "empty.docx"
        with zipfile.ZipFile(empty, "w") as archive:
            archive.writestr("other.xml", "<x/>")
        for path in (self.file("text.docx", "plain text"), empty, word_file(self.dir / "bad.docx", "<w:p>")):
            with self.assertRaisesRegex(ValueError, "not a Word document", msg=path.name):
                rc.source_text(path)

    def test_source_text_is_the_same_in_all_three_scripts(self):
        samples = (self.file("s.html", "<h1>A</h1><p>B<br>C &mdash; <b>D</b></p><script>E</script>"),
                   self.file("s.md", "**F** &amp; G"),
                   word_file(self.dir / "s.docx", "<w:p><w:r><w:t>H</w:t><w:noBreakHyphen/><w:t>I</w:t></w:r></w:p>"))
        for path in samples:
            self.assertEqual(rc.source_text(path), render_quiz.source_text(path), path.name)
            self.assertEqual(rc.source_text(path), labs.source_text(path), path.name)


class ValidateTests(unittest.TestCase):
    def report(self, spec, source=None):
        return rc.validate(spec, source)[1]

    def test_minimal_spec_is_valid(self):
        report = self.report(minimal())
        self.assertEqual((report.errors, report.warnings), ([], []))

    def test_missing_required_fields_are_all_reported(self):
        errors = self.report({"book": {}, "cards": [{}]}).errors
        for needle in ("book.title", "book.chapter_title", "book.source", "cards[0].expression", "cards[0].type",
                       "cards[0].meaning", "cards[0].in_chapter", "cards[0].example"):
            self.assertIn(f"{needle}: required non-empty string", errors)

    def test_wrong_types_are_errors_not_crashes(self):
        self.assertEqual(self.report([]).errors, ["root: must be a JSON object"])
        self.assertIn("book: required object", self.report({"book": "x", "cards": [card()]}).errors)
        self.assertIn("cards: required non-empty list", self.report(minimal() | {"cards": "x"}).errors)
        self.assertIn("cards[0]: must be an object", self.report(minimal() | {"cards": ["x"]}).errors)
        self.assertIn("cards[0].note: must be a string if present", self.report(minimal(card(note=5))).errors)
        self.assertIn("cards[0].expression: required non-empty string",
                      self.report(minimal(card(expression=5))).errors)
        spec = minimal()
        spec["book"]["author"] = 5
        self.assertIn("book.author: must be a string if present", self.report(spec).errors)

    def test_cards_must_not_be_empty(self):
        self.assertIn("cards: required non-empty list", self.report(minimal() | {"cards": []}).errors)

    def test_type_must_be_known_and_ignores_case(self):
        self.assertIn("cards[0].type: must be one of phrasal verb, idiom, definition, fact (got 'proverb')",
                      self.report(minimal(card(type="proverb"))).errors)
        norm, report = rc.validate(minimal(card(type="Phrasal Verb")))
        self.assertEqual(report.errors, [])
        self.assertEqual(norm["cards"][0]["type"], "phrasal verb")

    def test_numeric_chapter_number_is_accepted(self):
        spec = minimal()
        spec["book"]["chapter_number"] = 4
        norm, report = rc.validate(spec)
        self.assertEqual(report.errors, [])
        self.assertEqual(norm["book"]["chapter_number"], "4")

    def test_a_duplicate_expression_warns(self):
        report = self.report(minimal(card(), card(expression="Set Up")))
        self.assertEqual(report.errors, [])
        self.assertEqual(report.warnings, ["cards[1]: duplicate expression 'Set Up'"])

    def test_more_than_30_cards_warns(self):
        cards = [card(expression=f"expression {i}") for i in range(31)]
        self.assertEqual(self.report(minimal(*cards[:30])).warnings, [])
        self.assertEqual(self.report(minimal(*cards)).warnings,
                         ["cards: 31 phrasal verbs; keep about 30 of each type, the ones that matter most"])

    def test_the_limit_of_30_is_for_each_type(self):
        cards = [card(expression=f"verb {i}") for i in range(30)]
        cards += [card(expression=f"idiom {i}", type="idiom") for i in range(30)]
        self.assertEqual(self.report(minimal(*cards)).warnings, [])
        cards += [fact(question=f"Question {i}?") for i in range(31)]
        self.assertEqual(self.report(minimal(*cards)).warnings,
                         ["cards: 31 facts; keep about 30 of each type, the ones that matter most"])

    def test_a_long_quote_warns(self):
        self.assertEqual(self.report(minimal(card(in_chapter="word " * 30))).warnings, [])
        self.assertEqual(self.report(minimal(card(in_chapter="word " * 31))).warnings,
                         ["cards[0].in_chapter: 31 words; keep it under about 25"])

    def test_a_long_meaning_or_example_warns(self):
        self.assertEqual(self.report(minimal(card(meaning="m" * 160, example="e" * 160))).warnings, [])
        self.assertEqual(self.report(minimal(card(meaning="m" * 161, example="e" * 161))).warnings,
                         ["cards[0].meaning: 161 chars; one short sentence, under 160",
                          "cards[0].example: 161 chars; one short sentence, under 160"])

    def test_a_fact_needs_a_question_and_an_answer_only(self):
        report = self.report(minimal(fact()))
        self.assertEqual((report.errors, report.warnings), ([], []))
        for key in ("question", "answer", "in_chapter"):
            self.assertEqual(self.report(minimal(without(fact(), key))).errors,
                             [f"cards[0].{key}: required non-empty string"])

    def test_a_definition_needs_no_example(self):
        report = self.report(minimal(definition(), definition(expression="stale", example="The news was **stale**.")))
        self.assertEqual((report.errors, report.warnings), ([], []))
        for key in ("expression", "meaning", "in_chapter"):
            self.assertEqual(self.report(minimal(without(definition(), key))).errors,
                             [f"cards[0].{key}: required non-empty string"])
        self.assertEqual(self.report(minimal(definition(example=5))).errors,
                         ["cards[0].example: must be a string if present"])

    def test_a_duplicate_question_warns(self):
        report = self.report(minimal(fact(), fact(question="how many requests reach the database?")))
        self.assertEqual(report.errors, [])
        self.assertEqual(report.warnings, ["cards[1]: duplicate question 'how many requests reach the database?'"])

    def test_a_long_question_or_answer_warns(self):
        self.assertEqual(self.report(minimal(fact(question="q" * 160, answer="a" * 160))).warnings, [])
        self.assertEqual(self.report(minimal(fact(question="q" * 161, answer="a" * 161))).warnings,
                         ["cards[0].question: 161 chars; one short sentence, under 160",
                          "cards[0].answer: 161 chars; one short sentence, under 160"])

    def test_unknown_theme_is_an_error(self):
        self.assertIn("theme: must be one of dark, light (got 'neon')",
                      self.report(minimal() | {"theme": "neon"}).errors)


class SourceTests(unittest.TestCase):
    def test_an_invented_quote_is_an_error(self):
        quote = "This sentence is long enough to be cut, and it is not in the chapter at all."
        report = rc.validate(minimal(card(in_chapter=quote)), "It is easy to set up.")[1]
        self.assertEqual(report.errors, [f"cards[0].in_chapter: not in the source: {quote[:60]!r}"])

    def test_a_quote_survives_line_breaks_bold_and_curly_quotes(self):
        source = "It is easy to\n*set* up, she said: \u201cit\u2019s ne-\nver hard\u201d."
        quote = 'It is easy to **set up**, she said: "it\'s never hard".'
        self.assertEqual(rc.validate(minimal(card(in_chapter=quote)), source)[1].errors, [])

    def test_an_example_copied_from_the_chapter_warns(self):
        source = "It is easy to set up. It only stores data."
        report = rc.validate(minimal(card(example="It only **stores** data.")), source)[1]
        self.assertEqual(report.warnings, ["cards[0].example: this sentence is in the chapter; write a new one"])

    def test_a_card_without_an_example_is_not_called_a_copy(self):
        source = "Here the hit ratio is high, so only one request in twenty reaches it."
        report = rc.validate(minimal(definition(), fact()), source)[1]
        self.assertEqual((report.errors, report.warnings), ([], []))

    def test_an_invented_quote_is_an_error_for_a_definition_and_a_fact(self):
        report = rc.validate(minimal(definition(in_chapter="Invented."), fact(in_chapter="Also invented.")), "Text.")[1]
        self.assertEqual(report.errors, ["cards[0].in_chapter: not in the source: 'Invented.'",
                                         "cards[1].in_chapter: not in the source: 'Also invented.'"])

    def test_without_a_source_nothing_is_compared(self):
        report = rc.validate(minimal(card(in_chapter="Never written anywhere.")))[1]
        self.assertEqual((report.errors, report.warnings), ([], []))

    def test_flatten_is_the_same_in_all_three_scripts(self):
        for sample in ("A \u2018B\u2019 \u201cC\u201d", "soft\u00adhyphen \u2013 and \u2014 dash", "line-\nend",
                       "**bold** _it_ `code`", "  Two\n\nParagraphs  ", "Stra\u00dfe"):
            self.assertEqual(rc.flatten(sample), render_quiz.flatten(sample), sample)
            self.assertEqual(rc.flatten(sample), labs.flatten(sample), sample)

    def test_inline_is_the_same_as_in_the_deck_renderer(self):
        for sample in ("**a** *b*", "2 * 3 * 4", "<b> & \"c\"", "**look** them **up**", "a*b*c"):
            self.assertEqual(rc.inline(sample), rd.inline(sample), sample)


class RenderTests(unittest.TestCase):
    def render(self, spec, theme=None):
        norm, report = rc.validate(spec)
        self.assertEqual(report.errors, [])
        return rc.render(norm, theme)

    def test_html_is_escaped(self):
        spec = minimal(card(expression="<script>x</script>", meaning="a < b & c"))
        spec["book"]["title"] = "<script>alert(1)</script>"
        out = self.render(spec)
        self.assertNotIn("<script>alert", out)
        self.assertNotIn("<script>x", out)
        self.assertIn("&lt;script&gt;", out)
        self.assertIn("a &lt; b &amp; c", out)

    def test_every_field_is_escaped(self):
        bad = "<i>x</i>"
        spec = minimal(card(expression=bad, meaning=bad, in_chapter=bad, example=bad, note=bad))
        spec["book"].update(title=bad, author=bad, chapter_number=bad, chapter_title=bad)
        self.assertNotIn(bad, self.render(spec))
        self.assertNotIn(bad, self.render(minimal(fact(question=bad, answer=bad, in_chapter=bad, note=bad))))

    def test_the_type_is_escaped_in_the_card(self):
        # validate() refuses an unknown type, so this can only go wrong if a new type has such a character.
        odd = 'a"><i>x</i>'
        entry = {"type": odd, "front": "f", "back": "b", "in_chapter": "q", "example": "", "note": ""}
        with unittest.mock.patch.dict(rc.TYPES, {odd: rc.TYPES["idiom"]}):
            out = rc.render_card(1, 1, entry)
            buttons = rc.render_filter({odd: 1, "idiom": 1})
        for html in (out, buttons):
            self.assertNotIn(odd, html)
            self.assertIn('data-type="a&quot;&gt;&lt;i&gt;x&lt;/i&gt;"', html)

    def test_one_card_per_entry_with_both_faces(self):
        out = self.render(minimal(card(), card(expression="pile up")))
        for needle in ('<article class="card"', 'class="face front"', 'class="face back"'):
            self.assertEqual(out.count(needle), 2, needle)
        self.assertIn('aria-label="Card 2 of 2: pile up"', out)
        for needle in ('<p class="type">phrasal verb</p>', "<h2>set up</h2>", "<h3>set up</h3>",
                       '<p class="meaning">To make ready.</p>', "In the chapter:", "Example:"):
            self.assertIn(needle, out)

    def test_the_note_is_shown_only_when_there_is_one(self):
        self.assertNotIn('class="note"', self.render(minimal()))
        self.assertIn('<p class="note">Informal.</p>', self.render(minimal(card(note="Informal."))))

    def test_phrasal_verbs_come_before_idioms(self):
        out = self.render(minimal(card(expression="cut corners", type="idiom"), card(expression="set up"),
                                  card(expression="at stake", type="idiom"), card(expression="pile up")))
        self.assertEqual(re.findall(r"<h2>(.*?)</h2>", out), ["set up", "pile up", "cut corners", "at stake"])

    def test_the_types_are_in_the_same_order_on_every_page(self):
        out = self.render(minimal(fact(), definition(), card(expression="at stake", type="idiom"), card(),
                                  definition(expression="stale")))
        self.assertEqual(re.findall(r'<article class="card" data-type="(.*?)"', out),
                         ["phrasal verb", "idiom", "definition", "definition", "fact"])
        self.assertEqual(re.findall(r"<h2[^>]*>(.*?)</h2>", out),
                         ["set up", "at stake", "hit ratio", "stale", "How many requests reach the database?"])

    def test_a_fact_has_the_question_on_the_front_and_the_answer_on_the_back(self):
        out = self.render(minimal(fact()))
        for needle in ('<p class="type">fact</p>', '<h2 class="long">How many requests reach the database?</h2>',
                       '<p class="meaning">1 in 20.</p>', "only <strong>one request in twenty</strong> reaches it",
                       'aria-label="Card 1 of 1: How many requests reach the database?"'):
            self.assertIn(needle, out)
        self.assertNotIn("Example:", out)
        front = out[out.index('<div class="face front">'):out.index('<div class="face back">')]
        self.assertNotIn("1 in 20.", front)

    def test_a_definition_shows_an_example_only_when_it_has_one(self):
        self.assertNotIn('class="ex"', self.render(minimal(definition())))
        self.assertIn('<p class="ex"><b>Example:</b> It is <strong>stale</strong>.</p>',
                      self.render(minimal(definition(example="It is **stale**."))))

    def test_the_filter_needs_two_types(self):
        self.assertNotIn('<div id="filter"', self.render(minimal(card(), card(expression="pile up"))))
        out = self.render(minimal(card(), fact(), fact(question="Why?")))
        self.assertEqual(re.findall(r'<button type="button" data-type="(.*?)" aria-pressed="(.*?)">(.*?)</button>', out),
                         [("", "true", "All (3)"), ("phrasal verb", "false", "Phrasal verbs (1)"),
                          ("fact", "false", "Facts (2)")])

    def test_bold_and_italic(self):
        out = self.render(minimal(card(meaning="To *start*.")))
        self.assertIn("It is easy to <strong>set up</strong>", out)
        self.assertIn("We <strong>set up</strong> a desk.", out)
        self.assertIn("To <em>start</em>.", out)

    def test_the_introduction_explains_only_the_types_on_the_page(self):
        names = ("Phrasal verb", "Idiom", "Definition", "Fact")
        every = (card(), card(expression="cut corners", type="idiom"), definition(), fact())
        for cards, shown in (((card(),), names[:1]), (every, names)):
            intro = re.search(r"<details.*?</details>", self.render(minimal(*cards)), re.S)
            self.assertIsNotNone(intro)
            self.assertEqual(tuple(name for name in names if f"<b>{name}</b>" in intro.group(0)), shown)

    def test_theme_defaults_to_dark_and_can_be_overridden(self):
        self.assertIn('<html lang="en" data-theme="dark">', self.render(minimal()))
        light = minimal() | {"theme": "light"}
        self.assertIn('data-theme="light"', self.render(light))
        self.assertIn('<html lang="en" data-theme="dark">', self.render(light, "dark"))
        with self.assertRaises(ValueError):
            self.render(minimal(), "neon")

    def test_every_colour_variable_is_defined_for_both_themes(self):
        css = rc.TEMPLATE
        light = css[css.index(":root{"):css.index(":root[data-theme")]
        dark = css[css.index(':root[data-theme="dark"]'):]
        dark = dark[:dark.index("}")]
        names = lambda block: set(re.findall(r"(--[\w-]+):", block))
        self.assertEqual(names(light), names(dark))
        self.assertLessEqual(set(re.findall(r"var\((--[\w-]+)\)", css)), names(light))

    def test_the_page_has_no_external_addresses(self):
        self.assertNotIn("http", self.render(minimal()))


class CliTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)

    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True)

    def write(self, name: str, spec) -> Path:
        path = self.dir / name
        path.write_text(json.dumps(spec), encoding="utf-8")
        return path

    def test_the_ok_line_says_whether_the_quotes_were_checked(self):
        checked = self.run_cli(SAMPLE, "--check", "--source", CHAPTER)
        self.assertEqual(checked.returncode, 0, checked.stderr)
        self.assertEqual(checked.stdout.strip(),
                         "ok: 23 cards (7 phrasal verbs, 9 idioms, 4 definitions, 3 facts); quotes checked against the source")
        unchecked = self.run_cli(SAMPLE, "--check")
        self.assertEqual(unchecked.stdout.strip(),
                         "ok: 23 cards (7 phrasal verbs, 9 idioms, 4 definitions, 3 facts); quotes NOT checked (no --source)")

    def test_the_ok_line_names_only_the_types_on_the_page(self):
        for cards, counts in (((fact(),), "1 cards (1 fact)"),
                              ((fact(), card(), fact(question="Why?")), "3 cards (1 phrasal verb, 2 facts)")):
            done = self.run_cli(self.write("a.cards.json", minimal(*cards)), "--check")
            self.assertEqual(done.stdout.strip(), f"ok: {counts}; quotes NOT checked (no --source)")

    def test_a_spec_made_by_0_11_0_still_renders(self):
        # Before 0.11.1 every card was a phrasal verb or an idiom, with these fields.
        spec = self.write("old.cards.json", {
            "theme": "light",
            "book": {"title": "B", "author": "A", "chapter_number": "4", "chapter_title": "C", "source": "c.md"},
            "cards": [card(note="Separable."), card(expression="cut corners", type="idiom")]})
        done = self.run_cli(spec)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual((self.dir / "old.html").read_text("utf-8").count('<article class="card"'), 2)

    def test_an_invented_quote_fails_the_check(self):
        spec = self.write("a.cards.json", minimal(card(in_chapter="This is not in the chapter.")))
        done = self.run_cli(spec, "--check", "--source", CHAPTER)
        self.assertEqual((done.returncode, done.stdout), (1, ""))
        self.assertIn("error: cards[0].in_chapter: not in the source", done.stderr)

    def test_correct_quotes_pass_for_an_html_and_a_word_chapter(self):
        spec = self.write("a.cards.json", minimal(card(in_chapter="we **fall back on** it. Don\u2019t wait.")))
        invented = self.write("b.cards.json", minimal(card(in_chapter="This is not in the chapter.")))
        page = self.dir / "chapter.html"
        page.write_text("<p>So we <em>fall back on</em> it. Don&rsquo;t wait.</p>", encoding="utf-8")
        docx = word_file(self.dir / "chapter.docx",
                         "<w:p><w:r><w:t>So we fall back on it. Don\u2019t wait.</w:t></w:r></w:p>")
        for source in (page, docx):
            done = self.run_cli(spec, "--check", "--source", source)
            self.assertEqual(done.returncode, 0, f"{source.name}: {done.stderr}")
            done = self.run_cli(invented, "--check", "--source", source)
            self.assertEqual(done.returncode, 1, source.name)
            self.assertIn("not in the source", done.stderr)
        docx.write_text("not a zip file", encoding="utf-8")
        done = self.run_cli(spec, "--check", "--source", docx)
        self.assertEqual(done.returncode, 2)
        self.assertIn("error: cannot read", done.stderr)

    def test_check_writes_nothing(self):
        spec = self.write("a.cards.json", minimal())
        self.assertEqual(self.run_cli(spec, "--check").returncode, 0)
        self.assertEqual(list(self.dir.glob("*.html")), [])

    def test_the_page_is_written_beside_the_spec(self):
        for name, page in (("book-ch04.cards.json", "book-ch04.html"), ("other.json", "other.html")):
            done = self.run_cli(self.write(name, minimal()))
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertEqual(done.stdout.strip(), f"wrote {self.dir / page}")
            self.assertTrue((self.dir / page).read_text("utf-8").startswith("<!DOCTYPE html>"))

    def test_output_path_and_theme(self):
        out = self.dir / "nested/cards.html"
        done = self.run_cli(SAMPLE, "-o", out, "--theme", "light")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn('<html lang="en" data-theme="light">', out.read_text("utf-8"))
        self.assertNotEqual(self.run_cli(SAMPLE, "--theme", "neon").returncode, 0)

    def test_warnings_are_printed_and_the_page_is_still_written(self):
        done = self.run_cli(self.write("a.cards.json", minimal(card(), card())))
        self.assertEqual(done.returncode, 0)
        self.assertIn("warning: cards[1]: duplicate expression", done.stderr)
        self.assertTrue((self.dir / "a.html").exists())

    def test_errors_exit_1_and_write_nothing(self):
        done = self.run_cli(self.write("a.cards.json", minimal(card(type="proverb"))))
        self.assertEqual(done.returncode, 1)
        self.assertIn("error: cards[0].type", done.stderr)
        self.assertEqual(list(self.dir.glob("*.html")), [])

    def test_an_unreadable_spec_or_source_exits_2(self):
        bad = self.dir / "bad.cards.json"
        bad.write_text("{not json", encoding="utf-8")
        latin = self.dir / "latin.txt"
        latin.write_bytes(b"caf\xe9")
        for args in ((bad,), (self.dir / "missing.json",), (SAMPLE, "--source", self.dir / "missing.md"),
                     (SAMPLE, "--source", latin)):
            done = self.run_cli(*args)
            self.assertEqual(done.returncode, 2, args)
            self.assertIn("error: cannot read", done.stderr)

    def test_main_returns_the_exit_code(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(rc.main([str(SAMPLE), "--check"]), 0)


class ExampleTests(unittest.TestCase):
    """The sample is the skill's worked example: its quotes must be verbatim."""

    def test_the_sample_has_no_errors_or_warnings(self):
        report = rc.validate(json.loads(SAMPLE.read_text("utf-8")), CHAPTER.read_text("utf-8"))[1]
        self.assertEqual((report.errors, report.warnings), ([], []))

    def test_the_sample_has_every_type_and_renders(self):
        norm, _ = rc.validate(json.loads(SAMPLE.read_text("utf-8")))
        self.assertEqual({c["type"] for c in norm["cards"]}, {"phrasal verb", "idiom", "definition", "fact"})
        self.assertEqual(rc.render(norm).count('<article class="card"'), 23)

    def test_the_sample_names_its_source_and_marks_each_expression(self):
        spec = json.loads(SAMPLE.read_text("utf-8"))
        self.assertEqual((SKILL / spec["book"]["source"]).resolve(), CHAPTER)
        for entry in spec["cards"]:
            for key in ("in_chapter", "example"):
                if key == "in_chapter" or key in entry:
                    self.assertRegex(entry[key], r"\*\*[^*]+\*\*", f"{entry.get('expression') or entry['question']}: {key}")


class SkillDocTests(unittest.TestCase):
    def frontmatter(self, path: Path) -> str:
        return path.read_text("utf-8").split("---")[1]

    def description(self, skill: str) -> str:
        match = re.search(r"^description: (.*)$", self.frontmatter(SKILLS / skill / "SKILL.md"), re.M)
        self.assertIsNotNone(match, skill)
        return match.group(1)

    def skill_text(self) -> str:
        return " ".join((SKILL / "SKILL.md").read_text("utf-8").split())

    def test_frontmatter(self):
        text = self.frontmatter(SKILL / "SKILL.md")
        self.assertRegex(text, r"(^|\n)name: flashcard-chapter\n")
        self.assertIn("argument-hint:", text)

    def test_every_description_is_valid_yaml(self):
        # The values are not quoted, so ": " or " #" breaks the frontmatter. `claude plugin validate` doesn't see it.
        for path in SKILLS.glob("*/SKILL.md"):
            self.assertNotRegex(self.description(path.parent.name), r": | #", path.parent.name)

    def test_the_description_is_short_and_points_to_the_other_skills(self):
        description = self.description("flashcard-chapter")
        self.assertLess(len(description), 1536)
        self.assertNotRegex(description, r"[<>]")
        for needle in ("flashcards", "definitions", "facts", "practice-chapter", "summarize-chapter"):
            self.assertIn(needle, description)

    def test_the_other_skills_point_here(self):
        for skill in ("summarize-chapter", "practice-chapter"):
            description = self.description(skill)
            self.assertIn("flashcard-chapter", description, skill)
            self.assertLess(len(description), 1536, skill)
        self.assertNotIn("appendix", self.description("summarize-chapter"))

    def test_flashcards_about_ideas_belong_here_and_not_to_the_quiz(self):
        description = self.description("practice-chapter")
        self.assertIn("For flashcards", description)
        self.assertNotIn("asks for flashcards", description)

    def test_the_skill_asks_for_the_card_types(self):
        skill = self.skill_text()
        for needle in ("AskUserQuestion", "phrasal verb", "idiom", "definition", "fact", "up to about 30 of each type"):
            self.assertIn(needle, skill)
        for old_rule in ("never becomes a card", "not its ideas"):
            self.assertNotIn(old_rule, skill)

    def test_the_collecting_rules_are_the_old_ones(self):
        skill = self.skill_text()
        for rule in ("verb + particle(s) whose meaning is not simply the sum of the words",
                     "Dictionary (base) form", "around CEFR B1", "up to about 30"):
            self.assertIn(rule, skill)

    def test_the_skill_names_the_script_and_both_quote_checks(self):
        skill = self.skill_text()
        for needle in ("scripts/render_cards.py", "--check --source", "references/web-pages.md",
                       "chapter-cards/"):
            self.assertIn(needle, skill)

    def test_every_link_in_the_skill_leads_to_a_file(self):
        links = re.findall(r"\]\(([^)#]+)\)", (SKILL / "SKILL.md").read_text("utf-8"))
        self.assertTrue(links)
        for link in links:
            self.assertTrue((SKILL / link).is_file(), link)

    def test_schema_reference_names_every_field(self):
        schema = (SKILL / "references/card-schema.md").read_text("utf-8")
        for field in ("theme", "book", "title", "author", "chapter_number", "chapter_title", "source", "cards",
                      "expression", "type", "meaning", "question", "answer", "in_chapter", "example", "note"):
            self.assertIn(f'"{field}"', schema)


class EvalFlashcardCaseTests(unittest.TestCase):
    def test_every_flashcard_case_is_complete(self):
        cases = sorted(EVALS.glob("flashcard-*"))
        self.assertEqual(len(cases), 3)
        for case in cases:
            for name in ("case.yaml", "prompt.md", "place-files.sh"):
                self.assertTrue((case / name).exists(), f"{case.name}/{name}")
            self.assertTrue(list((case / "graders").glob("*.md")), case.name)

    def test_every_skill_grader_names_a_skill_that_exists(self):
        # A grader with `max: 0` passes when its pattern names no skill at all, so it would check nothing.
        calls = [json.dumps({"skill": f"chapter-deck:{path.parent.name}"}) for path in SKILLS.glob("*/SKILL.md")]
        checked = 0
        for grader in sorted(EVALS.glob("*/graders/*.md")):
            head = grader.read_text("utf-8").split("---")[1]
            if not re.search(r"^tool: Skill$", head, re.M):
                continue
            [pattern] = re.findall(r"^input_match: '(.*)'$", head, re.M)
            self.assertTrue(any(re.search(pattern, call) for call in calls), f"{grader.parents[1].name}/{grader.name}")
            checked += 1
        self.assertTrue(checked)


if __name__ == "__main__":
    unittest.main()
