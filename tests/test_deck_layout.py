"""Layout tests for the decks that render_deck.py writes, in a real browser.

The deck's own script shrinks the text of a full slide, so only a browser can show that it works. Each
run opens a deck in headless Chrome, goes through the slides as a reader does, and measures them in slide
pixels (1280 x 720). Without Chrome or Chromium, these tests are skipped.
"""

import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1] / "plugins/chapter-deck/skills/summarize-chapter"
SCRIPT = SKILL / "scripts/render_deck.py"
MAC_CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
CHROME = next(filter(None, map(shutil.which, (
    "google-chrome", "google-chrome-stable", "chromium", "chromium-browser", MAC_CHROME))), None)

# Added to a copy of the deck. `over`: how far text goes past the top of the footer. `hidden`: how much
# text a box cuts off. `sizes`: the font size of each kind of text.
PROBE = """<pre id="probe"></pre><script>(function(){
  function key(k){document.dispatchEvent(new KeyboardEvent('keydown',{key:k}));}
  key('Home');
  var out=[].map.call(document.querySelectorAll('.slide'),function(s){
    var r=s.getBoundingClientRect(),k=r.height/720,low=0,sizes={};
    s.querySelectorAll('.inner *').forEach(function(e){
      var b=e.getBoundingClientRect().bottom;
      for(var a=e.parentElement;a!==s;a=a.parentElement)
        if(getComputedStyle(a).overflowY!=='visible')b=Math.min(b,a.getBoundingClientRect().bottom);
      low=Math.max(low,b);});
    ['h2','.summary','.points li','.example','.why','.jargon dt','.jargon dd'].forEach(function(q){
      var all=[].map.call(s.querySelectorAll(q),function(e){return parseFloat(getComputedStyle(e).fontSize);});
      if(all.length)sizes[q]=Math.min.apply(null,all);});
    var note=s.querySelector('.too-long'),row={label:s.getAttribute('aria-label'),width:s.offsetWidth,
      over:Math.round((low-s.querySelector('.foot').getBoundingClientRect().top)/k),
      hidden:Math.max.apply(null,[0].concat([].map.call(s.querySelectorAll('.inner,.main,.jargon'),
        function(b){return b.scrollHeight-b.clientHeight;}))),
      note:note?note.textContent:'',sizes:sizes};
    key('ArrowRight');
    return row;});
  document.getElementById('probe').textContent=JSON.stringify(out);
})();</script></body>"""

WORDS = ("the cache keeps a copy of each answer so the application can reply quickly without asking the "
         "slower database again and this only works when data is read far more often than it is written").split()


def text(length: int) -> str:
    """Plain words, exactly `length` characters."""
    words = " ".join(WORDS * (length // 100 + 1))[:length]
    return words[:-1].rstrip().ljust(length - 1, "x") + "."


def concept(title: str, points: int, example: int = 0, why: int = 0, terms: int = 0, definition: int = 0,
            analogy: int = 0, summary: int = 100, count: int = 5) -> dict:
    """A concept slide whose texts have these lengths. Lengths of 0 leave the part out."""
    return {
        "title": title, "summary": text(summary), "points": [text(points)] * count,
        "example": text(example) if example else "", "why_it_matters": text(why) if why else "",
        "jargon": [{"term": f"{title} {n}", "definition": text(definition),
                    "analogy": text(analogy) if analogy else ""} for n in range(terms)],
    }


FULL = {
    "book": {"title": "Book", "chapter_number": 4, "chapter_title": "Chapter"},
    "big_idea": text(230),
    "concepts": [
        concept("Ordinary", points=100, count=3, terms=2, definition=90),
        # The slide in "How to check" of issue 18.
        concept("Overfull", points=169, summary=200, example=220, why=160, terms=4, definition=199, analogy=60),
        concept("Full box", points=60, count=2, terms=4, definition=125, analogy=50),
        concept("No box", points=169, summary=200, example=320, why=300),
        concept("At the limits", points=165, summary=160, example=175, why=140, terms=4, definition=125, analogy=50),
    ],
    "connections": {"points": [text(169)] * 5},
    "takeaways": [text(169)] * 5,
}


def long_chapter(count: int) -> dict:
    """A deck of `count` full concepts with long titles, and the most connections and takeaways."""
    concepts = []
    for n in range(1, count + 1):
        # At most 7 words, as the skill asks, and still two lines in the heading and in the roadmap.
        c = concept(f"{n}. Why distributed transaction coordinators sometimes disagree",
                    points=165, summary=160, example=175, why=140, terms=4, definition=125, analogy=50)
        for k, term in enumerate(c["jargon"]):
            term["term"] = f"term {n}.{k}"
        concepts.append(c)
    return FULL | {"concepts": concepts, "connections": {"points": [text(169)] * 7}, "takeaways": [text(169)] * 7}


RUNS = {"large": ("1600,1000",), "small": ("800,600",), "print": ("1300,840", True)}


# The fonts of a Linux computer are often this wide. Verdana is, and so is DejaVu Sans.
WIDE_FONT = 'Verdana,"DejaVu Sans",sans-serif'


def measure_runs(spec: dict, runs: dict = RUNS) -> dict[str, dict]:
    """Measure `spec` in every run."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d, ThreadPoolExecutor() as pool:
        started = {name: pool.submit(measure, spec, Path(d) / name, *run) for name, run in runs.items()}
        return {name: job.result() for name, job in started.items()}


def measure(spec: dict, folder: Path, window: str, paper: bool = False, font: str = "") -> dict[str, dict]:
    """Render `spec`, open it in a window of this size, and return each slide's measurements by its label."""
    folder.mkdir()
    (folder / "deck.json").write_text(json.dumps(spec), encoding="utf-8")
    subprocess.run([sys.executable, str(SCRIPT), str(folder / "deck.json")], check=True, capture_output=True)
    page = (folder / "deck.html").read_text(encoding="utf-8").replace("</body>", PROBE)
    if paper:
        page = page.replace("@media print{", "@media all{")
    if font:
        page, changed = re.subn(r"(html,body\{[^}]*font-family:)[^;}]+", lambda m: m[1] + font, page)
        assert changed == 1, "the deck's font rule was not found"
    (folder / "deck.html").write_text(page, encoding="utf-8")
    done = subprocess.run(
        [CHROME, "--headless=new", "--no-first-run", f"--user-data-dir={folder / 'profile'}",
         *(["--no-sandbox"] if os.environ.get("CI") else []),
         f"--window-size={window}", "--dump-dom", (folder / "deck.html").as_uri()],
        capture_output=True, text=True, timeout=60)
    found = re.search(r'<pre id="probe">(.+?)</pre>', done.stdout, re.S)
    assert found, f"Chrome gave no measurements: {done.stderr[-2000:]}"
    return {row["label"]: row for row in json.loads(html.unescape(found.group(1)))}


@unittest.skipUnless(CHROME, "needs Google Chrome or Chromium")
class DeckLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs = measure_runs(FULL)

    def slide(self, title: str, run: str = "large") -> dict:
        [row] = [row for label, row in self.runs[run].items() if label.endswith(f": {title}")]
        return row

    def each_slide(self) -> list[tuple[str, dict]]:
        return [(f"{run} window, {label}", row) for run, rows in self.runs.items() for label, row in rows.items()]

    def test_text_never_covers_the_footer(self):
        for where, row in self.each_slide():
            with self.subTest(where):
                self.assertLessEqual(row["over"], 0)

    def test_a_slide_says_so_when_text_is_hidden_and_only_then(self):
        for where, row in self.each_slide():
            with self.subTest(where):
                self.assertEqual(bool(row["note"]), row["hidden"] > 0)

    def test_the_slide_that_cannot_fit_has_the_notice(self):
        self.assertIn("Too much text", self.slide("Overfull")["note"])
        self.assertIn("Too much text", self.slide("Overfull", "print")["note"])

    def test_a_narrow_window_does_not_squeeze_the_slides(self):
        self.assertEqual({row["width"] for row in self.runs["small"].values()}, {1280})

    def test_text_that_fits_keeps_its_size(self):
        sizes = {"h2": 38, "summary": 22, "points li": 20, "jargon dt": 17, "jargon dd": 15}
        got = self.slide("Ordinary")["sizes"]
        self.assertEqual({k.strip("."): v for k, v in got.items()}, sizes)

    def test_only_the_part_that_is_too_full_shrinks(self):
        sizes = self.slide("Full box")["sizes"]
        self.assertEqual(sizes[".points li"], 20)
        self.assertLess(sizes[".jargon dd"], 15)

    def test_text_never_gets_too_small_to_read(self):
        for where, row in self.each_slide():
            for kind, size in row["sizes"].items():
                with self.subTest(where, kind=kind):
                    self.assertGreaterEqual(size, 16 if kind in (".summary", ".points li") else 13)

    def test_a_slide_at_the_limits_of_check_fits(self):
        with tempfile.TemporaryDirectory() as d:
            spec = Path(d) / "deck.json"
            spec.write_text(json.dumps(FULL | {"concepts": [FULL["concepts"][-1]]}), encoding="utf-8")
            check = subprocess.run([sys.executable, str(SCRIPT), str(spec), "--check"], capture_output=True, text=True)
        self.assertEqual((check.returncode, check.stderr), (0, ""))
        for run in self.runs:
            slide = self.slide("At the limits", run)
            self.assertEqual((slide["note"], slide["hidden"]), ("", 0), run)


@unittest.skipUnless(CHROME, "needs Google Chrome or Chromium")
class LongChapterLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs = measure_runs(long_chapter(20), RUNS | {"wide font": ("1600,1000", False, WIDE_FONT)})

    def test_twenty_concepts_hide_nothing(self):
        for run, rows in self.runs.items():
            # The title, two roadmap slides, 20 concepts, the connections and the takeaways.
            self.assertEqual(len(rows), 25, run)
            for label, row in rows.items():
                with self.subTest(f"{run} window, {label}"):
                    self.assertEqual((row["note"], row["hidden"]), ("", 0))
                    self.assertLessEqual(row["over"], 0)


if __name__ == "__main__":
    unittest.main()
