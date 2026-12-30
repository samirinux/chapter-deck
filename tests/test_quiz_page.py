"""Tests for the quiz page that render_quiz.py writes, in a real browser.

The page has no script: HTML and CSS choose, give feedback, count the score and start again. So only a
browser can show that it works. Headless Chrome is driven over its debugging pipe with the standard library
only, in a phone-size window with JavaScript off, with real taps and keys. Text is read from the
accessibility tree, which is what a screen reader gets and which holds the numbers of CSS counters.
Without Chrome or Chromium, these tests are skipped. iPhone file previews can't be tested here.
"""

import json
import os
import re
import select
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1] / "plugins/chapter-deck/skills/practice-chapter"
SCRIPT = SKILL / "scripts/render_quiz.py"
MAC_CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
CHROME = next(filter(None, map(shutil.which, (
    "google-chrome", "google-chrome-stable", "chromium", "chromium-browser", MAC_CHROME))), None)
PHONE = 360
TAB, SPACE = ("Tab", "Tab", 9, None), (" ", "Space", 32, " ")
SHIFT = 8

LONG = "Acacheentrythatnobodyaskedforisonlyanexpensivewaytofillthememoryofaverybusyserver " * 2


def question(n: int, kind: str, **over) -> dict:
    return {"type": kind, "concept": "c", "question": f"Question {n}?", "explanation": f"WHY-{n}.",
            "evidence": f"QUOTE-{n}", "look_up": f"PLACE-{n}", **over}


SPEC = {
    "book": {"title": "Book", "chapter_number": 4, "chapter_title": "Chapter", "source": "chapter.md"},
    "questions": [
        question(1, "true-false", answer=False),
        question(2, "multiple-choice", answer="The share of requests", wrong=["Its size", "Its age"]),
        question(3, "true-false", answer=True),
        question(4, "multiple-choice", question=LONG, answer=LONG + "a", wrong=[LONG + "b", LONG + "c", LONG + "d"]),
    ],
}


def selection(n: int, answer: list, wrong: list, **over) -> dict:
    return question(n, "multiple-selection", answer=answer, wrong=wrong, **over)


SELECTION_SPEC = {
    "book": SPEC["book"],
    "questions": [
        selection(1, ["Alpha", "Beta"], ["Gamma", "Delta"]),
        selection(2, ["One", "Two", "Three"], ["Four"]),
        question(3, "true-false", answer=True),
        selection(4, [LONG + "a", LONG + "b"], [LONG + "c", LONG + "d", LONG + "e", LONG + "f"], question=LONG),
    ],
}


class Browser:
    def __init__(self, folder: Path):
        to_read, self.to_chrome = os.pipe()
        self.from_chrome, from_write = os.pipe()

        def wire():
            # Chrome reads commands on fd 3 and writes answers on fd 4.
            read, write = os.dup(to_read), os.dup(from_write)
            os.dup2(read, 3)
            os.dup2(write, 4)

        self.process = subprocess.Popen(
            [CHROME, "--headless=new", "--no-first-run", f"--user-data-dir={folder}", "--remote-debugging-pipe",
             *(["--no-sandbox"] if os.environ.get("CI") else []), "about:blank"],
            preexec_fn=wire, close_fds=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        os.close(to_read)
        os.close(from_write)
        self.buffer, self.number, self.session, self.events = b"", 0, None, []

    def receive(self) -> dict:
        while b"\0" not in self.buffer:
            if not select.select([self.from_chrome], [], [], 30)[0]:
                raise RuntimeError("Chrome did not answer in 30 seconds")
            data = os.read(self.from_chrome, 1 << 16)
            if not data:
                raise RuntimeError("Chrome closed the connection")
            self.buffer += data
        raw, self.buffer = self.buffer.split(b"\0", 1)
        return json.loads(raw)

    def call(self, method: str, **params) -> dict:
        self.number += 1
        message = {"id": self.number, "method": method, "params": params}
        if self.session:
            message["sessionId"] = self.session
        os.write(self.to_chrome, json.dumps(message).encode() + b"\0")
        while True:
            got = self.receive()
            if got.get("id") == self.number:
                if "error" in got:
                    raise RuntimeError(f"{method}: {got['error']}")
                return got["result"]
            self.events.append(got)

    def open(self, url: str) -> None:
        """A new phone-size tab, with JavaScript off."""
        self.session = None
        target = self.call("Target.createTarget", url="about:blank")["targetId"]
        self.session = self.call("Target.attachToTarget", targetId=target, flatten=True)["sessionId"]
        self.call("Emulation.setDeviceMetricsOverride", width=PHONE, height=740, deviceScaleFactor=2, mobile=True)
        self.call("Emulation.setTouchEmulationEnabled", enabled=True)
        self.call("Emulation.setScriptExecutionDisabled", value=True)
        for domain in ("Page", "DOM", "Accessibility"):
            self.call(f"{domain}.enable")
        self.events.clear()
        self.call("Page.navigate", url=url)
        while not any(e.get("method") == "Page.loadEventFired" for e in self.events):
            self.events.append(self.receive())

    def nodes(self, selector: str) -> list[int]:
        root = self.call("DOM.getDocument")["root"]["nodeId"]
        return self.call("DOM.querySelectorAll", nodeId=root, selector=selector)["nodeIds"]

    def node(self, selector: str) -> int:
        found = self.nodes(selector)
        assert found, f"nothing matches {selector}"
        return found[0]

    def tap(self, selector: str, index: int = 0) -> None:
        self.tap_node(self.nodes(selector)[index] if index else self.node(selector))

    def tap_all(self, selector: str) -> None:
        found = self.nodes(selector)
        assert found, f"nothing matches {selector}"
        for node in found:
            self.tap_node(node)

    def tap_node(self, node: int) -> None:
        self.call("DOM.scrollIntoViewIfNeeded", nodeId=node)
        quad = self.call("DOM.getContentQuads", nodeId=node)["quads"][0]
        point = {"x": (quad[0] + quad[4]) / 2, "y": (quad[1] + quad[5]) / 2}
        self.call("Input.dispatchTouchEvent", type="touchStart", touchPoints=[point])
        self.call("Input.dispatchTouchEvent", type="touchEnd", touchPoints=[])
        time.sleep(0.2)

    def press(self, key: tuple, modifiers: int = 0) -> None:
        name, code, number, text = key
        common = {"key": name, "code": code, "windowsVirtualKeyCode": number, "modifiers": modifiers}
        self.call("Input.dispatchKeyEvent", type="keyDown", **common, **({"text": text} if text else {}))
        self.call("Input.dispatchKeyEvent", type="keyUp", **common)
        time.sleep(0.05)

    def text(self, selector: str) -> str:
        """What a screen reader gets for this element. Hidden text is left out."""
        nodes = self.call("Accessibility.queryAXTree", nodeId=self.node(selector), role="StaticText")["nodes"]
        return " ".join(n["name"]["value"] for n in nodes if not n.get("ignored")).strip()

    def checked(self) -> int:
        nodes = self.call("Accessibility.getFullAXTree")["nodes"]
        return sum(1 for n in nodes if n.get("role", {}).get("value") == "radio"
                   and any(p["name"] == "checked" and p["value"]["value"] in (True, "true")
                           for p in n.get("properties", [])))

    def value(self, expression: str):
        """The page's own scripts are off, but the debugger can still read the page."""
        return self.call("Runtime.evaluate", expression=expression, returnByValue=True)["result"].get("value")

    def close(self) -> None:
        try:
            self.session = None
            self.call("Browser.close")
        except (OSError, RuntimeError):
            self.process.kill()
        self.process.wait(timeout=20)
        os.close(self.to_chrome)
        os.close(self.from_chrome)


class PageTestCase(unittest.TestCase):
    """Renders SPEC once for the class, and opens the page in a new tab for each test."""

    SPEC: dict

    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.addClassCleanup(folder.cleanup)
        cls.dir = Path(folder.name)
        (cls.dir / "x.quiz.json").write_text(json.dumps(cls.SPEC), encoding="utf-8")
        cls.done = subprocess.run([sys.executable, str(SCRIPT), str(cls.dir / "x.quiz.json")], capture_output=True,
                                  text=True)
        cls.browser = Browser(cls.dir / "profile")
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        self.assertTrue((self.dir / "x.html").is_file(), f"no page was written: {self.done.stderr}")
        self.open("x.html")

    def open(self, name: str) -> None:
        self.browser.open((self.dir / name).resolve().as_uri())
        self.addCleanup(self.close_tab, self.browser.session)

    def close_tab(self, session: str) -> None:
        self.browser.session = session
        self.browser.call("Page.close")

    def assert_score(self, right: int, wrong: int, left: int) -> None:
        numbers = [int(n) for n in re.findall(r"\d+", self.browser.text("#score"))]
        self.assertEqual(numbers, [right, len(self.SPEC["questions"]), wrong, left], self.browser.text("#score"))


@unittest.skipUnless(CHROME and os.name == "posix", "needs Google Chrome or Chromium, and a POSIX system")
class QuizPageTests(PageTestCase):
    SPEC = SPEC

    def test_it_starts_with_nothing_answered_and_no_answer_shown(self):
        self.assert_score(0, 0, 4)
        for n in range(1, 5):
            text = self.browser.text(f"#q{n}")
            for secret in (f"WHY-{n}", f"QUOTE-{n}", f"PLACE-{n}", "Right answer", "Not right"):
                self.assertNotIn(secret, text)
        self.assertNotIn("too old", self.browser.text("body"))

    def test_a_wrong_tap_shows_the_right_answer_and_the_reason(self):
        self.browser.tap("#q1 .wrong")
        self.assert_score(0, 1, 3)
        text = self.browser.text("#q1")
        for needle in ("Not right", "Right answer", "WHY-1", "QUOTE-1", "PLACE-1"):
            self.assertIn(needle, text)
        self.assertNotIn("WHY-2", self.browser.text("#q2"))

    def test_a_right_tap_counts(self):
        self.browser.tap("#q2 .right")
        self.assert_score(1, 0, 3)
        self.assertIn("Right answer", self.browser.text("#q2"))
        self.assertNotIn("Not right", self.browser.text("#q2"))

    def test_only_the_chosen_wrong_option_is_marked(self):
        self.browser.tap("#q2 .wrong")
        self.assertEqual(self.browser.text("#q2").count("Not right"), 1)

    def test_the_first_answer_is_final(self):
        self.browser.tap("#q1 .wrong")
        self.browser.tap("#q1 .right")
        self.assert_score(0, 1, 3)
        self.assertEqual(self.browser.checked(), 1)

    def test_the_keyboard_answers_and_then_moves_to_the_next_question(self):
        # Tab reaches the colour switch, then the first option of question 1.
        for key in (TAB, TAB, SPACE):
            self.browser.press(key)
        self.assertEqual(self.browser.checked(), 1)
        # The other option of question 1 is locked, so the next Tab goes to question 2.
        for key in (TAB, SPACE):
            self.browser.press(key)
        self.assertEqual(self.browser.checked(), 2)
        self.assertIn("WHY-2", self.browser.text("#q2"))
        self.assertIn("Not answered: 2", " ".join(self.browser.text("#score").split()).replace(" .", "."))

    def test_the_score_is_complete_when_every_question_is_answered(self):
        for n in (1, 2, 3):
            self.browser.tap(f"#q{n} .right")
        self.browser.tap("#q4 .wrong")
        self.assert_score(3, 1, 0)

    def test_start_again_clears_every_answer(self):
        self.browser.tap("#q1 .wrong")
        self.browser.tap("#q2 .right")
        self.browser.tap("#quiz button")
        self.assert_score(0, 0, 4)
        self.assertEqual(self.browser.checked(), 0)
        self.assertNotIn("WHY-1", self.browser.text("#q1"))
        self.browser.tap("#q1 .right")
        self.assert_score(1, 0, 3)

    def test_it_fits_a_phone(self):
        for n in range(1, 5):
            self.browser.tap(f"#q{n} .wrong")
        metrics = self.browser.call("Page.getLayoutMetrics")
        self.assertLessEqual(metrics["cssContentSize"]["width"], PHONE)
        small = self.browser.value(
            "[...document.querySelectorAll('.opt, button')]"
            ".filter(e => e.getClientRects().length && e.getBoundingClientRect().height < 48).length")
        self.assertEqual(small, 0, "a tap target is lower than 48 pixels")
        smallest = self.browser.value(
            "Math.min(...[...document.body.querySelectorAll('*')].filter(e => e.getClientRects().length && "
            "[...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()))"
            ".map(e => parseFloat(getComputedStyle(e).fontSize)))")
        self.assertGreaterEqual(smallest, 16)

    def test_the_switch_changes_the_colours(self):
        background = "getComputedStyle(document.body).backgroundColor"
        dark = self.browser.value(background)
        self.browser.tap("#theme")
        self.assertNotEqual(self.browser.value(background), dark)

    def test_paper_gets_no_buttons(self):
        shown = "[...document.querySelectorAll('button, header label')].filter(e => e.getClientRects().length).length"
        self.assertEqual(self.browser.value(shown), 2, "the screen should show the colour switch and Start again")
        self.browser.call("Emulation.setEmulatedMedia", media="print")
        self.assertEqual(self.browser.value(shown), 0)

    def test_an_old_browser_gets_a_message_and_no_quiz(self):
        # An old browser is one that doesn't know :has. Ask this one for a selector that it doesn't know.
        page = (self.dir / "x.html").read_text("utf-8")
        old, changed = re.subn(r"selector\(:has\(", "selector(:not-known(", page)
        self.assertEqual(changed, 1)
        (self.dir / "old.html").write_text(old, "utf-8")
        self.open("old.html")
        text = self.browser.text("body")
        self.assertIn("too old", text)
        self.assertNotIn("Question 1?", text)


@unittest.skipUnless(CHROME and os.name == "posix", "needs Google Chrome or Chromium, and a POSIX system")
class SelectAllThatApplyPageTests(PageTestCase):
    SPEC = SELECTION_SPEC
    SECRETS = ("WHY-1", "QUOTE-1", "PLACE-1", "Right answer", "Not right", "You missed it", "You ticked it",
               "This counts as")
    AS_WRONG = "This counts as wrong. You need every right answer, and nothing else."

    def state(self, qid: str) -> list:
        """Which inputs of a question are ticked, in page order, with Check last."""
        return self.browser.value(f"[...document.querySelectorAll('#{qid} input')].map(e => e.checked)")

    def focus(self) -> list:
        """The question that holds the keyboard focus, and the kind of the focused input."""
        return self.browser.value("[document.activeElement.closest('.q')?.id || '', document.activeElement.type || '']")

    def style(self, selector: str) -> str:
        return self.browser.value(
            f"(s => [s.color, s.borderColor, s.backgroundColor, s.opacity].join('|'))"
            f"(getComputedStyle(document.querySelector('{selector}')))")

    def assert_nothing_shown(self) -> None:
        text = self.browser.text("#q1")
        for secret in self.SECRETS:
            self.assertNotIn(secret, text)

    def test_it_starts_with_nothing_ticked_and_no_answer_shown(self):
        self.assert_score(0, 0, 4)
        self.assert_nothing_shown()
        text = self.browser.text("#q1")
        self.assertIn("Select all that apply", text)
        self.assertIn("Check", text)
        self.assertEqual(self.state("q1"), [False] * 5)

    def test_a_tick_shows_nothing_and_leaves_the_score_alone(self):
        self.browser.tap("#q1 .right")
        self.browser.tap("#q1 .wrong")
        self.assertEqual(sum(self.state("q1")), 2)
        self.assert_score(0, 0, 4)
        self.assert_nothing_shown()

    def test_right_and_wrong_ticks_look_the_same(self):
        self.browser.tap("#q1 .right")
        self.browser.tap("#q1 .wrong")
        right = self.browser.value("[...document.querySelectorAll('#q1 .opt')]"
                                   ".findIndex(e => e.classList.contains('right'))")
        wrong = self.browser.value("[...document.querySelectorAll('#q1 .opt')]"
                                   ".findIndex(e => e.classList.contains('wrong'))")
        styles = self.browser.value("[...document.querySelectorAll('#q1 .opt')].map(e => (s => "
                                    "[s.color, s.borderColor, s.backgroundColor, s.opacity].join('|'))"
                                    "(getComputedStyle(e)))")
        self.assertEqual(styles[right], styles[wrong])

    def test_check_is_off_until_something_is_ticked(self):
        off = self.style("#q1 .check")
        self.browser.tap("#q1 .check")
        self.assertEqual(self.state("q1"), [False] * 5)
        self.assert_score(0, 0, 4)
        self.assert_nothing_shown()
        self.browser.tap("#q1 .right")
        self.assertNotEqual(self.style("#q1 .check"), off, "Check should not stay grey")
        self.browser.tap("#q1 .right")
        self.assertEqual(self.style("#q1 .check"), off)
        self.browser.tap("#q1 .check")
        self.assertEqual(self.state("q1"), [False] * 5)
        self.assert_nothing_shown()

    def test_exactly_the_right_ticks_count_as_right(self):
        self.browser.tap_all("#q1 .right")
        self.browser.tap("#q1 .check")
        self.assert_score(1, 0, 3)
        text = self.browser.text("#q1")
        for needle in ("This counts as right.", "WHY-1", "QUOTE-1", "PLACE-1"):
            self.assertIn(needle, text)
        self.assertEqual((text.count("Right answer"), text.count("Not right")), (2, 2))
        for absent in ("You missed it", "You ticked it", "counts as wrong"):
            self.assertNotIn(absent, text)

    def test_a_missed_right_answer_counts_as_wrong(self):
        self.browser.tap("#q1 .right")
        self.browser.tap("#q1 .check")
        self.assert_score(0, 1, 3)
        text = self.browser.text("#q1")
        self.assertIn(self.AS_WRONG, text)
        self.assertNotIn("counts as right", text)
        self.assertEqual((text.count("You missed it"), text.count("You ticked it")), (1, 0))

    def test_an_extra_tick_counts_as_wrong(self):
        self.browser.tap_all("#q1 .right")
        self.browser.tap("#q1 .wrong")
        self.browser.tap("#q1 .check")
        self.assert_score(0, 1, 3)
        text = self.browser.text("#q1")
        self.assertIn(self.AS_WRONG, text)
        self.assertEqual((text.count("You missed it"), text.count("You ticked it")), (0, 1))

    def test_everything_ticked_counts_as_wrong(self):
        self.browser.tap_all("#q1 .opt")
        self.browser.tap("#q1 .check")
        self.assert_score(0, 1, 3)
        self.assertEqual(self.browser.text("#q1").count("You ticked it"), 2)

    def test_each_question_counts_once(self):
        for n in (1, 2):
            self.browser.tap_all(f"#q{n} .right")
            self.browser.tap(f"#q{n} .check")
        self.browser.tap("#q3 .right")
        self.browser.tap_all("#q4 .opt")
        self.browser.tap("#q4 .check")
        self.assert_score(3, 1, 0)

    def test_ticks_without_check_are_not_answered(self):
        self.browser.tap_all("#q1 .right")
        self.browser.tap("#q2 .wrong")
        self.assert_score(0, 0, 4)

    def test_paper_shows_the_same_score(self):
        self.browser.tap_all("#q1 .right")
        self.browser.tap("#q1 .check")
        self.browser.tap("#q2 .wrong")
        self.browser.tap("#q2 .check")
        self.browser.tap("#q4 .right")
        self.browser.call("Emulation.setEmulatedMedia", media="print")
        self.assert_score(1, 1, 2)

    def test_after_check_taps_change_nothing(self):
        self.browser.tap("#q1 .right")
        self.browser.tap("#q1 .check")
        before = self.state("q1")
        self.browser.tap_all("#q1 .opt")
        self.browser.tap("#q1 .check")
        self.assertEqual(self.state("q1"), before)
        self.assert_score(0, 1, 3)

    def test_the_keyboard_ticks_and_checks(self):
        # Tab reaches the colour switch, then the first tick box of question 1.
        for key in (TAB, TAB, SPACE):
            self.browser.press(key)
        self.assertEqual(self.focus(), ["q1", "checkbox"])
        self.assert_score(0, 0, 4)
        for _ in range(4):
            self.browser.press(TAB)
        self.assertEqual(self.focus(), ["q1", "radio"])
        self.browser.press(SPACE)
        self.assertEqual(self.state("q1")[-1], True)
        self.assertIn("WHY-1", self.browser.text("#q1"))

    def test_the_keyboard_skips_check_while_nothing_is_ticked(self):
        for _ in range(6):
            self.browser.press(TAB)
        # The switch, 4 tick boxes of question 1, then the first tick box of question 2.
        self.assertEqual(self.focus(), ["q2", "checkbox"])

    def test_after_check_the_keyboard_changes_nothing(self):
        self.browser.tap("#q1 .right")
        self.browser.tap("#q1 .check")
        before = self.state("q1")
        seen = set()
        for modifiers in (0, SHIFT):
            for _ in range(20):
                self.browser.press(TAB, modifiers)
                qid, kind = self.focus()
                if qid == "q1":
                    seen.add(kind)
                    self.browser.press(SPACE)
        self.assertNotIn("checkbox", seen)
        self.assertEqual(self.state("q1"), before)
        self.assert_score(0, 1, 3)

    def test_start_again_clears_the_ticks_and_check(self):
        off = self.style("#q1 .check")
        self.browser.tap("#q1 .right")
        self.browser.tap("#q1 .check")
        self.browser.tap("#q2 .wrong")
        self.browser.tap("#quiz button")
        self.assertEqual(self.state("q1") + self.state("q2"), [False] * 10)
        self.assert_score(0, 0, 4)
        self.assert_nothing_shown()
        self.assertEqual(self.style("#q1 .check"), off)
        self.browser.tap_all("#q1 .right")
        self.browser.tap("#q1 .check")
        self.assert_score(1, 0, 3)

    def test_it_fits_a_phone(self):
        def assert_fits():
            metrics = self.browser.call("Page.getLayoutMetrics")
            self.assertLessEqual(metrics["cssContentSize"]["width"], PHONE)
            small = self.browser.value(
                "[...document.querySelectorAll('.opt, .check, button')]"
                ".filter(e => e.getClientRects().length && e.getBoundingClientRect().height < 48).length")
            self.assertEqual(small, 0, "a tap target is lower than 48 pixels")
            smallest = self.browser.value(
                "Math.min(...[...document.body.querySelectorAll('*')].filter(e => e.getClientRects().length && "
                "[...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()))"
                ".map(e => parseFloat(getComputedStyle(e).fontSize)))")
            self.assertGreaterEqual(smallest, 16)

        for n in (1, 2, 4):
            self.browser.tap(f"#q{n} .wrong")
        assert_fits()
        for n in (1, 2, 4):
            self.browser.tap(f"#q{n} .check")
        self.assertIn("You ticked it", self.browser.text("#q4"))
        assert_fits()


if __name__ == "__main__":
    unittest.main()
