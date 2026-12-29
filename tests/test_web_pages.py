"""Tests for plugins/chapter-deck/skills/summarize-chapter/references/web-pages.md.

The file is instructions for Claude. These tests check the parts that can be checked without a
browser: the tools it loads, and its JavaScript, which runs in Node against a fake page.
"""

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1] / "plugins/chapter-deck/skills/summarize-chapter"
DOC = (SKILL / "references/web-pages.md").read_text(encoding="utf-8")

PREFIX = "mcp__claude-in-chrome__"
CHROME_TOOLS = {
    "browser_batch", "computer", "file_upload", "find", "form_input", "get_page_text",
    "gif_creator", "javascript_tool", "list_connected_browsers", "navigate",
    "read_console_messages", "read_network_requests", "read_page", "resize_window",
    "select_browser", "switch_browser", "tabs_close_mcp", "tabs_context_mcp",
    "tabs_create_mcp", "upload_image",
}
# Tools that accept the element references that `find` returns.
TOOLS_THAT_TAKE_REFS = {"computer", "file_upload", "form_input", "read_page", "upload_image"}

FENCE = re.compile(r"^```(\w*)\n(.*?)^```$", re.M | re.S)
MEASURE_STEP = "## 2. Find out what the page holds"
LOAD_BLOCK = "**Load the rest of the page.**"
LINK_BLOCK = "**Get a link's address.**"
HERE = "https://book.example/toc.html"

# Builds the parts of `document` and `location` that the snippets use, then runs one of them the
# way javascript_tool does: the value of the last expression is the result.
HARNESS = """
const vm = require('vm');
const { snippet, links, base, body, page } = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const assigned = [];
const document = { links: links.map(l => {
  const u = new URL(l.href, base);
  return { innerText: l.text || '', title: l.title || '', rel: l.rel || '',
    href: u.href, host: u.host, pathname: u.pathname,
    getAttribute: name => (name === 'aria-label' && l.label) || null };
}), body: { textContent: body, innerText: body }, title: page.title, contentType: page.type,
  querySelectorAll: s => s.startsWith('h1')
    ? page.headings.map(h => ({ tagName: 'H2', innerText: h }))
    : page.frames.map(([w, h]) => ({ clientWidth: w, clientHeight: h })) };
const location = { host: new URL(base).host, assign: url => assigned.push(url) };
const window = { document, location, innerWidth: 1600, innerHeight: 900 };
const result = vm.runInNewContext(snippet, window, { filename: 'snippet.js' });
process.stdout.write(JSON.stringify({ result, assigned }));
"""

# Runs a snippet on a fake page that changes over time and as it scrolls. `page` is JavaScript: it
# gives the page's height and text length from the page's time in ms and the lowest pixel seen so
# far. A box inside the page scrolls, not the window, and the menu never ends. Waiting takes no real
# time.
LOAD_HARNESS = """
const vm = require('vm');
const { snippet, page, pause } = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const look = vm.runInNewContext(page);
let now = 0, clock = 0, seen = 800;
const stops = [];
const html = { scrollTop: 0, clientWidth: 1600, clientHeight: 800, scrollHeight: 800,
  scrollBy() {} };
const menu = { ...html, clientWidth: 300, scrollHeight: 1e9,
  scrollBy({ top }) { this.scrollTop += top; } };
const box = { ...html, clientWidth: 900, scrollBy({ top }) {
  this.scrollTop = Math.min(this.scrollTop + top, look(now, seen).height - 800);
  seen = Math.max(seen, this.scrollTop + 800);
  stops.push(this.scrollTop);
} };
Object.defineProperty(box, 'scrollHeight', { get: () => look(now, seen).height });
const document = { querySelectorAll: () => [html, menu, box],
  body: { get innerText() { return 'x'.repeat(look(now, seen).chars); } } };
// The first wait takes `pause` ms longer on the clock, but not for the page.
const setTimeout = (done, ms) => {
  clock += ms + (now ? 0 : pause);
  now += ms;
  queueMicrotask(done);
};
const window = { document, setTimeout, innerWidth: 1600, Date: { now: () => clock } };
vm.runInNewContext(`(async () => (${snippet}))()`, window)
  .then(result => process.stdout.write(
    JSON.stringify({ result, chars: look(now, seen).chars, clock, stops })));
"""


# Runs a snippet on a fake page that is a list of blocks. A range copies the blocks between two of
# them.
ISOLATE_HARNESS = """
const vm = require('vm');
const { snippet, blocks } = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const nodes = blocks.map(([tagName, innerText]) => ({ tagName, innerText }));
let body = nodes;
const document = {
  querySelectorAll: () => nodes.filter(n => /^H[123]$/.test(n.tagName)),
  createRange: () => ({
    setStartBefore(n) { this.from = nodes.indexOf(n); },
    setEndBefore(n) { this.to = nodes.indexOf(n); },
    cloneContents() { return nodes.slice(this.from, this.to); } }),
  createElement: tagName => ({ tagName, kids: [], append(part) { this.kids.push(...part); },
    get innerText() { return this.kids.map(k => k.innerText).join(' '); } }),
  body: { replaceChildren(...children) { body = children; } } };
const result = vm.runInNewContext(snippet, { document });
process.stdout.write(JSON.stringify({ result, body: body.map(e => [e.tagName, e.innerText]) }));
"""


def loaded_tools() -> set[str]:
    """The Chrome tools in step 1's `select:` list."""
    select = re.search(r"`select:([^`]+)`", DOC)
    assert select, "no `select:` list"
    return {name.removeprefix(PREFIX) for name in select.group(1).split(",")}


QUOTE_STEP = "## 4. Check the quotes"
PLACEHOLDER = '["first quote", "second quote"]'


def node(harness: str, **given) -> dict:
    """Run `harness` in Node with `given` as its input."""
    proc = subprocess.run(
        ["node", "-e", harness], capture_output=True, text=True, timeout=30,
        input=json.dumps(given))
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


def run_node(snippet: str, links=(), base: str = HERE, body: str = "", **page) -> dict:
    """Run `snippet` against a fake page with these links, this text and these other parts."""
    page = {"title": "", "type": "text/html", "headings": [], "frames": []} | page
    return node(HARNESS, snippet=snippet, links=list(links), base=base, body=body, page=page)


def snippets(text: str = DOC) -> list[str]:
    return [code for lang, code in FENCE.findall(text) if lang == "js"]


def link_block() -> str:
    """The text from the link block's title to the next section."""
    assert LINK_BLOCK in DOC, f"no {LINK_BLOCK} block"
    return DOC.split(LINK_BLOCK, 1)[1].split("\n## ", 1)[0]


def quote_snippet() -> str:
    """The snippet in step 4."""
    assert QUOTE_STEP in DOC, f"no {QUOTE_STEP} section"
    [snippet] = snippets(DOC.split(QUOTE_STEP, 1)[1])
    return snippet


def first_part(title: str) -> str:
    """The text of the step called `title`, up to its first bold block."""
    assert title in DOC, f"no {title} in the file"
    return DOC.split(title, 1)[1].split("\n**", 1)[0]


def first_snippet_after(title: str) -> str:
    assert title in DOC, f"no {title} in the file"
    return snippets(DOC.split(title, 1)[1])[0]


class ToolListTests(unittest.TestCase):
    def test_step_1_loads_exactly_the_tools_the_file_names(self):
        prose = re.sub(r"`select:[^`]+`", "", FENCE.sub("", DOC))
        named = set(re.findall(r"`([a-z_]+)`", prose)) & CHROME_TOOLS
        self.assertEqual(loaded_tools(), named)

    def test_find_is_loaded_only_with_a_tool_that_takes_its_references(self):
        tools = loaded_tools()
        if "find" in tools:
            self.assertTrue(
                tools & TOOLS_THAT_TAKE_REFS,
                "`find` returns references, not addresses, and no loaded tool accepts one",
            )


class SnippetTextTests(unittest.TestCase):
    def test_a_snippet_reads_href_without_stringify(self):
        reading = [s for s in snippets() if re.search(r"\.href\b", s)]
        self.assertTrue(reading, "no snippet reads a link's .href")
        for snippet in reading:
            # One blocked address would hide the whole string.
            self.assertNotIn("JSON.stringify", snippet)

    def test_host_is_checked_again_after_the_page_opens(self):
        prose = FENCE.sub("", link_block())
        self.assertIn("`location.origin`", prose, "a redirect can leave the host")
        # The tool takes a bare host with three parts (doc.rust-lang.org) for a token and hides it.
        self.assertNotIn("`location.host`", prose)

    def test_a_pdf_is_recognised_by_its_type(self):
        [row] = [line for line in DOC.splitlines() if line.startswith("| A PDF")]
        self.assertIn("`pdf`", row)
        # get_page_text says this about any page that has no text yet.
        self.assertNotIn("No text content found", row)

    def test_an_isolated_chapter_is_one_article(self):
        # get_page_text reads only the longest <article>, if the page has one.
        [snippet] = [s for s in snippets() if "cloneContents" in s]
        self.assertIn("createElement('article')", snippet)

    def test_step_3_gets_the_length_before_the_text(self):
        step = DOC.split("\n## 3. ", 1)[1].split("\n## ", 1)[0]
        self.assertIn("`max_chars: 1`", step)

    def test_step_2_says_which_row_wins_when_several_fit(self):
        step = first_part(MEASURE_STEP)
        self.assertIn("more than one row", step)
        # A reader app shows its table of contents beside a large frame.
        self.assertRegex(step, r"even if the text looks like a\s+table\s+of\s+contents")

    def test_the_quote_check_is_for_every_skill_that_quotes(self):
        self.assertNotIn("appendix", DOC)
        step = DOC.split(QUOTE_STEP, 1)[1]
        for field in ("`in_chapter`", "`evidence`"):
            self.assertIn(field, step)

    def test_step_3_allows_for_headings_that_step_2_cannot_show(self):
        step = DOC.split("\n## 3. ", 1)[1].split("\n## ", 1)[0]
        self.assertIn("first 25", step)
        self.assertRegex(step, r"not part of\s+the chapter")


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class MeasureSnippetTests(unittest.TestCase):
    def measure(self, **page) -> str:
        """Run step 2's first snippet on a page with these parts, in a 1600 x 900 window."""
        return run_node(first_snippet_after(MEASURE_STEP), **page)["result"]

    def test_counts_only_large_frames(self):
        frames = [[900, 600], [300, 250], [1, 1]]  # a reader, an advert, a tracker
        self.assertEqual(json.loads(self.measure(frames=frames)).get("frames"), 1)

    def test_tells_a_pdf_from_a_page_with_no_text_yet(self):
        self.assertIs(json.loads(self.measure(type="application/pdf")).get("pdf"), True)
        self.assertIs(json.loads(self.measure()).get("pdf"), False)

    def test_a_long_title_and_25_long_headings_fit_in_one_result(self):
        result = self.measure(title="t" * 200, headings=["h" * 80] * 30, body="x" * 100_000)
        self.assertLess(len(result), 1000)  # javascript_tool cuts a longer string
        self.assertEqual(len(json.loads(result)["headings"]), 25)


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class LoadSnippetTests(unittest.TestCase):
    LATE = "now => now < 3000 ? {height: 800, chars: 40} : {height: 4000, chars: 9000}"
    # The next part loads when the end of the last one is on the screen.
    PARTS = """(now, seen) => { const n = Math.min(%s, 1 + Math.floor(seen / 1000));
                                return {height: n * 1000, chars: n * 2800}; }"""

    def load(self, page: str, pause: int = 0) -> dict:
        return node(LOAD_HARNESS, snippet=first_snippet_after(LOAD_BLOCK), page=page, pause=pause)

    def test_waits_for_late_text(self):
        done = self.load(self.LATE)
        self.assertEqual((done["result"], done["chars"]), ("finished", 9000))

    def test_a_pause_in_a_background_window_does_not_end_the_wait(self):
        # Chrome can hold back all the timers of a page in the background for seconds.
        self.assertEqual(self.load(self.LATE, pause=6000)["chars"], 9000)

    def test_scrolls_a_box_until_no_more_text_comes(self):
        done = self.load(self.PARTS % 6)
        self.assertEqual((done["result"], done["chars"]), ("finished", 16800))

    def test_shows_every_screen_on_the_way_down(self):
        stops = self.load("() => ({height: 4000, chars: 9000})")["stops"]
        self.assertEqual(stops[:5], [800, 1600, 2400, 3200, 3200])

    def test_stops_before_the_tool_ends_it(self):
        # The tool ends a script after 45 seconds. In the background, one wait can take 11.
        done = self.load(self.PARTS % "Infinity")
        self.assertEqual(done["result"], "still loading")
        self.assertLessEqual(done["clock"], 30_000)


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class IsolateSnippetTests(unittest.TestCase):
    def test_leaves_only_the_chapter_in_one_article(self):
        [snippet] = [s for s in snippets() if "createRange" in s]
        blocks = [["H1", "One"], ["P", "first"], ["H1", "Two"], ["P", "second"], ["H1", "Three"]]
        done = node(ISOLATE_HARNESS, snippet="const a = 1, b = 2;\n" + snippet, blocks=blocks)
        self.assertEqual(done["body"], [["article", "Two second"]])
        self.assertEqual(done["result"], len("Two second"))


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class LinkSnippetTests(unittest.TestCase):
    def run_snippet(self, index: int, setting: str, value: str, links: list[dict], base: str):
        """Run the link block's snippet number `index` with `const <setting>` set to `value`."""
        found = snippets(link_block())
        self.assertGreater(len(found), index, "the link block is missing a snippet")
        snippet, changed = re.subn(
            rf"^const {setting} = .*?;", lambda _: f"const {setting} = {value};",
            found[index], flags=re.M)
        self.assertEqual(changed, 1, f"the snippet has no `const {setting} = …;` line")
        return run_node(snippet, links, base)

    def find_links(self, want: str, links: list[dict], base: str = HERE) -> list:
        return self.run_snippet(0, "want", want, links, base)["result"]

    def open_link(self, n: int, links: list[dict], base: str = HERE) -> list[str]:
        return self.run_snippet(1, "n", str(n), links, base)["assigned"]

    def test_returns_position_text_full_address_and_same_host(self):
        links = [{"href": "a.html", "text": "Preface"}, {"href": "b.html", "text": "Ownership"}]
        self.assertEqual(
            self.find_links("/ownership/i", links),
            [[1, "Ownership", "https://book.example/b.html", True]])

    def test_matches_title_label_rel_and_address_path(self):
        links = [
            {"href": "1.html", "title": "Next chapter"},
            {"href": "2.html", "label": "Next page"},
            {"href": "3.html", "rel": "next prefetch"},
            {"href": "next.html"},
            {"href": "5.html", "text": "Previous"},
        ]
        self.assertEqual([row[0] for row in self.find_links("/next/i", links)], [0, 1, 2, 3])

    def test_another_host_or_port_is_not_the_same_host(self):
        links = [
            {"href": "http://127.0.0.1:8000/ch1.html", "text": "Chapter 1"},
            {"href": "http://localhost:9000/ch2.html", "text": "Chapter 2"},
            {"href": "ch3.html", "text": "Chapter 3"},
        ]
        rows = self.find_links("/chapter/i", links, "http://localhost:8000/toc.html")
        self.assertEqual([row[3] for row in rows], [False, False, True])

    def test_an_address_with_a_query_is_its_own_array_item(self):
        rows = self.find_links("/four/i", [{"href": "read?book=1&chapter=4", "text": "Four"}])
        self.assertEqual(rows[0][2], "https://book.example/read?book=1&chapter=4")

    def test_keeps_the_result_small(self):
        links = [{"href": f"{i}.html", "text": "Chapter\n  " + "x" * 200} for i in range(30)]
        rows = self.find_links("/chapter/i", links)
        self.assertEqual(len(rows), 10)
        self.assertEqual(rows[0][1], ("Chapter " + "x" * 200)[:40])

    def test_no_match_gives_an_empty_list(self):
        self.assertEqual(self.find_links("/missing/i", [{"href": "a.html", "text": "A"}]), [])

    def test_opens_a_link_on_the_same_host(self):
        links = [{"href": "a.html"}, {"href": "read?book=1&chapter=4"}]
        self.assertEqual(self.open_link(1, links), ["https://book.example/read?book=1&chapter=4"])

    def test_does_not_open_a_link_to_another_host(self):
        self.assertEqual(self.open_link(0, [{"href": "https://other.example/a.html"}]), [])

    def test_names_the_other_host_it_did_not_open(self):
        links = [{"href": "https://other.example/a.html"}]
        self.assertIn("other.example", self.run_snippet(1, "n", "0", links, HERE)["result"])


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class QuoteCheckTests(unittest.TestCase):
    def check(self, quotes: list[str], body: str) -> str:
        """Run step 4's snippet with these quotes against a page with this text."""
        snippet = quote_snippet()
        self.assertIn(PLACEHOLDER, snippet)
        return run_node(snippet.replace(PLACEHOLDER, json.dumps(quotes)), body=body)["result"]

    def test_returns_the_positions_of_the_quotes_not_found(self):
        result = self.check(["a cache", "not there", "a copy", "nor this"], "A cache keeps a copy.")
        self.assertEqual(json.loads(result), [1, 3])

    def test_ignores_case_spacing_and_curly_quote_marks(self):
        result = self.check(["it's \"stale\" data"], "It’s  “stale”\ndata.")
        self.assertEqual(json.loads(result), [])

    def test_ignores_the_bold_marks_of_a_card_quote(self):
        # A card marks its expression in bold. The page has no such marks.
        result = self.check(["keeps a **copy**", "**keeps** it **up**"], "A cache keeps a copy. It keeps it up.")
        self.assertEqual(json.loads(result), [])

    def test_30_long_quotes_fit_in_one_result(self):
        result = self.check([f"quote {i} " + "word " * 24 for i in range(30)], "")
        self.assertLess(len(result), 1000)  # javascript_tool cuts a longer string
        self.assertEqual(json.loads(result), list(range(30)))

    def test_lists_from_3_pages_show_which_quotes_are_on_none(self):
        quotes = [f"Sentence number {i}." for i in range(30)]
        pages = [" ".join(quotes[i:i + 9]) for i in (0, 10, 20)]  # 9, 19 and 29 are on no page
        missing = [set(json.loads(self.check(quotes, page))) for page in pages]
        self.assertEqual(sorted(set.intersection(*missing)), [9, 19, 29])


if __name__ == "__main__":
    unittest.main()
