"""Tests for plugins/chapter-deck/skills/summarize-chapter/references/web-pages.md.

The file is instructions for Claude. These tests check the parts that can be checked without a
browser: the tools it loads, and the JavaScript that finds and opens links, which runs in Node
against a fake page.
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
LINK_BLOCK = "**Get a link's address.**"
HERE = "https://book.example/toc.html"

# Builds the parts of `document` and `location` that the snippets use, then runs one of them the
# way javascript_tool does: the value of the last expression is the result.
HARNESS = """
const vm = require('vm');
const { snippet, links, base, body } = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const assigned = [];
const document = { links: links.map(l => {
  const u = new URL(l.href, base);
  return { innerText: l.text || '', title: l.title || '', rel: l.rel || '',
    href: u.href, host: u.host, pathname: u.pathname,
    getAttribute: name => (name === 'aria-label' && l.label) || null };
}), body: { textContent: body } };
const location = { host: new URL(base).host, assign: url => assigned.push(url) };
const result = vm.runInNewContext(snippet, { document, location }, { filename: 'snippet.js' });
process.stdout.write(JSON.stringify({ result, assigned }));
"""


def loaded_tools() -> set[str]:
    """The Chrome tools in step 1's `select:` list."""
    select = re.search(r"`select:([^`]+)`", DOC)
    assert select, "no `select:` list"
    return {name.removeprefix(PREFIX) for name in select.group(1).split(",")}


QUOTE_STEP = "## 4. Check the quotes"
PLACEHOLDER = '["first quote", "second quote"]'


def run_node(snippet: str, links=(), base: str = HERE, body: str = "") -> dict:
    """Run `snippet` against a fake page with these links and this text."""
    proc = subprocess.run(
        ["node", "-e", HARNESS], capture_output=True, text=True, timeout=30,
        input=json.dumps({"snippet": snippet, "links": list(links), "base": base, "body": body}))
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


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
