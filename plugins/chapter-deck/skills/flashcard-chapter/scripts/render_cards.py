#!/usr/bin/env python3
"""Render a card spec (JSON) of a chapter's flash cards into one self-contained HTML page of flip cards.

The cards are phrasal verbs, idioms, definitions or facts. One page can hold several types, and filter them.

Usage:
    python3 render_cards.py cards.json                    # writes cards.html beside it
    python3 render_cards.py cards.json -o cards.html
    python3 render_cards.py cards.json --check --source chapter.md   # validate, and check the quotes

Standard library only. The page makes no network requests, so it works offline and prints one card per page.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import zipfile
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

THEMES = ("dark", "light")
DEFAULT_THEME = "dark"
MAX_CARDS = 30
MAX_QUOTE_WORDS = 30
MAX_SENTENCE_CHARS = 160


@dataclass(frozen=True)
class CardType:
    plural: str
    front: str           # the spec field on the front of the card
    back: str            # the spec field that answers it
    example: str         # "required", "optional" or "none"
    intro: str           # HTML: what this type is, above the cards


# The order here is the order of the cards, the filter buttons and the counts.
TYPES = {
    "phrasal verb": CardType(
        "phrasal verbs", "expression", "meaning", "required",
        "<b>Phrasal verb</b> = a verb + a small word (like <i>up</i>, <i>out</i>, <i>off</i>). Together they often mean "
        "something different from the verb alone. Example: <i>give up</i> means “stop trying”, not “give”."),
    "idiom": CardType(
        "idioms", "expression", "meaning", "required",
        "<b>Idiom</b> = a group of words whose meaning you cannot guess from the single words. Example: "
        "<i>a piece of cake</i> means “very easy”, not food."),
    "definition": CardType(
        "definitions", "expression", "meaning", "optional",
        "<b>Definition</b> = a technical term of the chapter. Say what it means, then turn the card."),
    "fact": CardType(
        "facts", "question", "answer", "none",
        "<b>Fact</b> = something to remember from the chapter. Answer the question, then turn the card."),
}


@dataclass
class Report:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


# --------------------------------------------------------------------------- validation


def _req_str(obj: dict[str, Any], key: str, path: str, report: Report) -> str:
    value = obj.get(key)
    if not isinstance(value, str) or not value.strip():
        report.errors.append(f"{path}.{key}: required non-empty string")
        return ""
    return value.strip()


def _opt_str(obj: dict[str, Any], key: str, path: str, report: Report) -> str:
    value = obj.get(key)
    if value is None:
        return ""
    if not isinstance(value, str):
        report.errors.append(f"{path}.{key}: must be a string if present")
        return ""
    return value.strip()


# A tag in this set ends a line of text. Any other tag may sit inside a sentence, or even inside a word.
BLOCK_TAGS = frozenset("address article aside blockquote body br caption dd div dl dt figcaption figure footer "
                       "h1 h2 h3 h4 h5 h6 header hr li main nav ol p pre section summary table td th title tr ul".split())


class PageText(HTMLParser):
    """The text of an HTML page, with entities decoded and scripts and styles left out."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.hidden += 1
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.hidden = max(0, self.hidden - 1)
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def source_text(path: Path) -> str:
    """The words of a chapter file: HTML and Word files lose their markup. Raises OSError or ValueError.

    The same in all three checking scripts: a test keeps them equal.
    """
    kind = path.suffix.lower()
    if kind == ".docx":
        try:
            with zipfile.ZipFile(path) as archive:
                root = ElementTree.fromstring(archive.read("word/document.xml"))
        except (zipfile.BadZipFile, KeyError, ElementTree.ParseError) as e:
            raise ValueError(f"not a Word document: {e}") from e
        marks = {"p": "\n", "br": "\n", "cr": "\n", "tab": " ", "noBreakHyphen": "-"}
        parts = []
        for element in root.iter():
            name = element.tag.rsplit("}", 1)[-1]
            parts.append((element.text or "") if name == "t" else marks.get(name, ""))
        return "".join(parts)
    text = path.read_text("utf-8")
    if kind not in (".html", ".htm", ".xhtml"):
        return text
    page = PageText()
    page.feed(text)
    page.close()
    return "".join(page.parts)


def flatten(text: str) -> str:
    """Remove differences that come from layout, not from wording. Same as render_quiz.py: a test keeps them equal."""
    for old, new in (("\u2018", "'"), ("\u2019", "'"), ("\u201c", '"'), ("\u201d", '"'),
                     ("\u00ad", ""), ("\u2013", "-"), ("\u2014", "-")):
        text = text.replace(old, new)
    text = re.sub(r"-\s*", "", text)     # a hyphen may belong to the word or to a line end
    text = re.sub(r"[*_`]", "", text)    # Markdown emphasis
    return " ".join(text.split()).casefold()


def count_types(cards: list[dict[str, str]]) -> dict[str, int]:
    """How many cards there are of each type that the page has, in the order of TYPES."""
    counts = {kind: sum(c["type"] == kind for c in cards) for kind in TYPES}
    return {kind: n for kind, n in counts.items() if n}


def validate(spec: Any, source: str | None = None) -> tuple[dict[str, Any], Report]:
    """Return a normalised copy of the spec plus errors and warnings. With `source`, quotes are checked against it."""
    report = Report()
    if not isinstance(spec, dict):
        report.errors.append("root: must be a JSON object")
        return {}, report

    book_in = spec.get("book")
    if not isinstance(book_in, dict):
        report.errors.append("book: required object")
        book_in = {}
    number = book_in.get("chapter_number")
    book = {
        "title": _req_str(book_in, "title", "book", report),
        "author": _opt_str(book_in, "author", "book", report),
        "chapter_number": str(number) if isinstance(number, (int, float)) else _opt_str(book_in, "chapter_number", "book", report),
        "chapter_title": _req_str(book_in, "chapter_title", "book", report),
        "source": _req_str(book_in, "source", "book", report),
    }

    cards_in = spec.get("cards")
    if not isinstance(cards_in, list) or not cards_in:
        report.errors.append("cards: required non-empty list")
        cards_in = []

    cards: list[dict[str, str]] = []
    seen: set[str] = set()
    haystack = flatten(source) if source is not None else None
    for i, e in enumerate(cards_in):
        p = f"cards[{i}]"
        if not isinstance(e, dict):
            report.errors.append(f"{p}: must be an object")
            continue
        kind = _req_str(e, "type", p, report).lower()
        if kind and kind not in TYPES:
            report.errors.append(f"{p}.type: must be one of {', '.join(TYPES)} (got {kind!r})")
        fields = TYPES.get(kind, TYPES["phrasal verb"])
        front = _req_str(e, fields.front, p, report)
        if front.lower() in seen:
            report.warnings.append(f"{p}: duplicate {fields.front} {front!r}")
        seen.add(front.lower())
        back = _req_str(e, fields.back, p, report)
        in_chapter = _req_str(e, "in_chapter", p, report)
        words = len(in_chapter.split())
        if words > MAX_QUOTE_WORDS:
            report.warnings.append(f"{p}.in_chapter: {words} words; keep it under about 25")
        example = ""
        if fields.example != "none":
            example = (_req_str if fields.example == "required" else _opt_str)(e, "example", p, report)
        sentences = [(fields.back, back), ("example", example)]
        if fields.front == "question":
            sentences.insert(0, ("question", front))
        for name, text in sentences:
            if len(text) > MAX_SENTENCE_CHARS:
                report.warnings.append(f"{p}.{name}: {len(text)} chars; one short sentence, under {MAX_SENTENCE_CHARS}")
        if haystack is not None:
            if flatten(in_chapter) not in haystack:
                report.errors.append(f"{p}.in_chapter: not in the source: {in_chapter[:60]!r}")
            if example and flatten(example) in haystack:
                report.warnings.append(f"{p}.example: this sentence is in the chapter; write a new one")
        cards.append({
            "type": kind,
            "front": front,
            "back": back,
            "in_chapter": in_chapter,
            "example": example,
            "note": _opt_str(e, "note", p, report),
        })
    for kind, n in count_types(cards).items():
        if n > MAX_CARDS:
            report.warnings.append(
                f"cards: {n} {TYPES[kind].plural}; keep about {MAX_CARDS} of each type, the ones that matter most")

    theme = _opt_str(spec, "theme", "root", report).lower()
    if theme and theme not in THEMES:
        report.errors.append(f"theme: must be one of {', '.join(THEMES)} (got {theme!r})")

    return {"theme": theme or None, "book": book, "cards": cards}, report


# --------------------------------------------------------------------------- rendering


def esc(text: str) -> str:
    return html.escape(text, quote=True)


def inline(text: str) -> str:
    """Escape text and allow a tiny, safe subset of emphasis: **bold** and *italic*."""
    out = esc(text)
    out = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", out)
    out = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", out)
    return out


def render_card(n: int, total: int, e: dict[str, str]) -> str:
    label = esc(f"Card {n} of {total}: {e['front']}")
    size = ' class="long"' if TYPES[e["type"]].front == "question" else ""
    front = (
        '<div class="face front">'
        f'<p class="type">{esc(e["type"])}</p>'
        f'<h2{size}>{esc(e["front"])}</h2>'
        "</div>"
    )
    back = (
        '<div class="face back">'
        f'<h3{size}>{esc(e["front"])}</h3>'
        f'<p class="meaning">{inline(e["back"])}</p>'
        f'<p class="quote"><b>In the chapter:</b> \u201c{inline(e["in_chapter"])}\u201d</p>'
        + (f'<p class="ex"><b>Example:</b> {inline(e["example"])}</p>' if e["example"] else "")
        + (f'<p class="note">{inline(e["note"])}</p>' if e["note"] else "")
        + "</div>"
    )
    return f'<article class="card" data-type="{esc(e["type"])}" aria-label="{label}">{front}{back}</article>'


def render_filter(counts: dict[str, int]) -> str:
    """Buttons that show one type at a time. A page with one type needs none."""
    if len(counts) < 2:
        return ""
    buttons = [("", "All", sum(counts.values()))]
    buttons += [(kind, TYPES[kind].plural.capitalize(), n) for kind, n in counts.items()]
    return '<div id="filter" role="group" aria-label="Show cards of one type">' + "".join(
        f'<button type="button" data-type="{esc(kind)}" aria-pressed="{"false" if kind else "true"}">{esc(text)} ({n})</button>'
        for kind, text, n in buttons) + "</div>"


def render(spec: dict[str, Any], theme: str | None = None) -> str:
    """Render the page. Theme precedence: argument, then spec["theme"], then DEFAULT_THEME."""
    theme = theme or spec.get("theme") or DEFAULT_THEME
    if theme not in THEMES:
        raise ValueError(f"unknown theme {theme!r}; expected one of {THEMES}")
    book = spec["book"]
    # The types in the order of TYPES, and the cards of each type in the order of the spec.
    ordered = [e for kind in TYPES for e in spec["cards"] if e["type"] == kind]
    label = f"Chapter {book['chapter_number']}" if book["chapter_number"] else "Chapter"
    doc_title = f"{book['title']} \u2014 {label}: {book['chapter_title']}"
    return (
        TEMPLATE.replace("{{THEME}}", theme)
        .replace("{{TITLE}}", esc(doc_title))
        .replace("{{KICKER}}", esc(book["title"]))
        .replace("{{HEADING}}", f"{esc(label)}: {esc(book['chapter_title'])}")
        .replace("{{INTRO}}", "\n".join(f"<p>{TYPES[kind].intro}</p>" for kind in count_types(ordered)))
        .replace("{{FILTER}}", render_filter(count_types(ordered)))
        .replace("{{COUNT}}", str(len(ordered)))
        .replace("{{CARDS}}", "\n".join(render_card(n, len(ordered), e) for n, e in enumerate(ordered, start=1)))
    )


TEMPLATE = """<!DOCTYPE html>
<html lang="en" data-theme="{{THEME}}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{{TITLE}}</title>
<style>
:root{
  --stage:#eceef2; --paper:#fbf8f2; --card:#ffffff; --ink:#1d2433; --muted:#5b6475; --line:#e4ddd0;
  --accent:#1f6f78; --accent-soft:#e3f0f0; --shadow:rgba(0,0,0,.18);
  --nav:rgba(29,36,51,.8); --nav-hover:rgba(29,36,51,.95); --nav-ink:#ffffff;
  color-scheme:light;
}
:root[data-theme="dark"]{
  --stage:#07090d; --paper:#121722; --card:#1a2030; --ink:#e7ebf2; --muted:#98a2b3; --line:#283041;
  --accent:#5cc2cc; --accent-soft:#14333a; --shadow:rgba(0,0,0,.6);
  --nav:rgba(231,235,242,.16); --nav-hover:rgba(231,235,242,.3); --nav-ink:#e7ebf2;
  color-scheme:dark;
}
*{box-sizing:border-box}
html,body{margin:0;background:var(--stage);color:var(--ink);font-family:"Segoe UI",system-ui,-apple-system,"Helvetica Neue",Arial,sans-serif;font-size:16px;line-height:1.5}
body{min-height:100vh;display:flex;flex-direction:column;align-items:center;padding:24px 16px 90px}
header,details,#filter,#cards{width:100%;max-width:880px}
header{margin-bottom:16px}
.kicker{margin:0;text-transform:uppercase;letter-spacing:.1em;font-size:16px;font-weight:700;color:var(--accent)}
h1{font-family:Georgia,"Times New Roman",serif;font-size:28px;line-height:1.2;margin:4px 0 0;overflow-wrap:anywhere}
.hint{margin:10px 0 0;color:var(--muted);font-size:16px}
kbd{border:1px solid var(--line);border-bottom-width:2px;border-radius:4px;padding:0 6px;background:var(--paper);font-size:16px}
details{background:var(--paper);border:1px solid var(--line);border-radius:8px;padding:10px 18px;margin-bottom:20px}
summary{cursor:pointer;font-weight:700;color:var(--accent)}
details p{margin:10px 0 0}
.card{background:var(--card);border:1px solid var(--line);border-left:6px solid var(--accent);border-radius:10px;box-shadow:0 8px 28px var(--shadow);margin:0 0 20px;overflow-wrap:anywhere}
.face{display:flex;flex-direction:column;justify-content:center;min-width:0;padding:28px 34px}
.face h2{font-family:Georgia,"Times New Roman",serif;font-size:44px;line-height:1.15;margin:0}
.face h3{font-family:Georgia,"Times New Roman",serif;font-size:30px;line-height:1.2;margin:0 0 14px;color:var(--accent)}
.face h2.long{font-size:30px;line-height:1.3}
.face h3.long{font-size:22px;line-height:1.3}
#filter{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:20px}
#filter button{font:inherit;font-size:16px;color:var(--ink);background:var(--paper);border:1px solid var(--line);border-radius:999px;padding:6px 14px;cursor:pointer}
#filter button[aria-pressed="true"]{background:var(--accent-soft);border-color:var(--accent);font-weight:700}
.type{margin:0 0 10px;font-size:16px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:var(--accent)}
.meaning{font-size:21px;font-weight:600;margin:0 0 14px}
.quote,.ex{font-size:18px;margin:0 0 12px}
.quote{color:var(--muted);font-style:italic}
.quote b,.ex b{font-style:normal;color:var(--ink)}
.note{margin:0;padding:10px 14px;border-radius:6px;background:var(--accent-soft);font-size:16px}
html.js .card{display:none}
html.js .card.active{display:grid;grid-template-columns:minmax(0,1fr);perspective:1400px}
html.js .card.active .face{grid-area:1/1}
html.js .face{-webkit-backface-visibility:hidden;backface-visibility:hidden;transition:transform .5s ease}
html.js .face.back{transform:rotateY(180deg)}
html.js .card.flipped .face.front{transform:rotateY(-180deg)}
html.js .card.flipped .face.back{transform:none}
/* A click starts its turn a little later, so the second press of a double-click lands on the same side. */
html.js .card.by-click .face{transition-delay:.2s}
@media (prefers-reduced-motion: reduce){html.js .face{transition-duration:0s}}
#nav{position:fixed;left:50%;bottom:14px;transform:translateX(-50%);display:flex;align-items:center;gap:6px;padding:6px;border-radius:10px;background:var(--nav);z-index:2}
#nav button{font:inherit;font-size:16px;color:var(--nav-ink);background:none;border:0;border-radius:6px;padding:6px 14px;cursor:pointer}
#nav button:hover{background:var(--nav-hover)}
#count{min-width:4.5em;text-align:center;color:var(--nav-ink);font-size:16px;font-variant-numeric:tabular-nums}
button:focus-visible,summary:focus-visible{outline:3px solid var(--accent);outline-offset:2px}
html:not(.js) #nav,html:not(.js) #filter{display:none}
@media print{
  @page{margin:14mm}
  html,body{background:none;padding:0;min-height:0}
  #nav,#filter{display:none!important}
  .card{display:block!important;break-inside:avoid;page-break-inside:avoid;box-shadow:none;margin:0 0 8mm}
  .card.off{display:none!important}
  html.js .card .face{transform:none!important;-webkit-backface-visibility:visible!important;backface-visibility:visible!important;transition:none!important}
  .face{break-inside:avoid;page-break-inside:avoid}
  *{-webkit-print-color-adjust:exact;print-color-adjust:exact}
}
</style>
</head>
<body>
<header>
<p class="kicker">{{KICKER}}</p>
<h1>{{HEADING}}</h1>
<p class="hint">Space or click turns the card · ← → move · Home and End go to the first and last card · <kbd>T</kbd> light / dark · <kbd>P</kbd> print</p>
</header>
<details>
<summary>What is on these cards?</summary>
{{INTRO}}
</details>
{{FILTER}}
<main id="cards">
{{CARDS}}
</main>
<nav id="nav" aria-label="Cards"><button id="prev" type="button" aria-label="Previous card">‹</button><span id="count" aria-live="polite">1 / {{COUNT}}</span><button id="turn" type="button">Turn</button><button id="next" type="button" aria-label="Next card">›</button></nav>
<script>
(function(){
  var root=document.documentElement;
  root.classList.add('js');
  var all=[].slice.call(document.querySelectorAll('.card'));
  var cards=all;  // the cards of the chosen type
  var filters=[].slice.call(document.querySelectorAll('#filter button'));
  var count=document.getElementById('count');
  var i=0;
  function setSide(c,flipped){
    var front=c.querySelector('.front'),back=c.querySelector('.back');
    c.classList.toggle('flipped',flipped);
    if(flipped){front.setAttribute('aria-hidden','true');back.removeAttribute('aria-hidden');}
    else{back.setAttribute('aria-hidden','true');front.removeAttribute('aria-hidden');}
  }
  function show(n){
    i=Math.max(0,Math.min(cards.length-1,n));
    all.forEach(function(c){c.classList.toggle('active',c===cards[i]);});
    setSide(cards[i],false);
    count.textContent=(i+1)+' / '+cards.length;
    // The address keeps the card's number on the whole page, so a link still works after the filter changes.
    var address='#'+(all.indexOf(cards[i])+1);
    if(location.hash!==address)history.replaceState(null,'',address);
  }
  function choose(type){
    var current=cards[i];
    cards=type?all.filter(function(c){return c.dataset.type===type;}):all;
    all.forEach(function(c){c.classList.toggle('off',cards.indexOf(c)<0);});
    filters.forEach(function(b){b.setAttribute('aria-pressed',String(b.dataset.type===type));});
    show(cards.indexOf(current));  // stay on this card if it has the chosen type, or go to the first one
  }
  function turn(){var c=cards[i];c.classList.remove('by-click');setSide(c,!c.classList.contains('flipped'));}
  all.forEach(function(c){
    setSide(c,false);
    c.addEventListener('click',function(){
      var s=getSelection();
      if(String(s).trim()&&s.containsNode(c,true)){
        // The reader is selecting words, not asking to turn. Show the side that holds them,
        // because the first click of a double-click has already turned the card.
        if(c.querySelector('.back').contains(s.anchorNode))setSide(c,true);
        else if(c.querySelector('.front').contains(s.anchorNode))setSide(c,false);
        return;
      }
      c.classList.add('by-click');
      setSide(c,!c.classList.contains('flipped'));
    });
  });
  document.addEventListener('keydown',function(e){
    if(e.altKey||e.ctrlKey||e.metaKey)return;
    var k=e.key;
    // A focused button, link or the intro box keeps its own Space and Enter.
    var control=e.target&&e.target.closest&&e.target.closest('button,a,summary,input,select,textarea');
    if(k===' '||k==='Enter'){if(control)return;e.preventDefault();turn();}
    else if(k==='ArrowRight'||k==='PageDown'){e.preventDefault();show(i+1);}
    else if(k==='ArrowLeft'||k==='PageUp'){e.preventDefault();show(i-1);}
    else if(k==='Home'){e.preventDefault();show(0);}
    else if(k==='End'){e.preventDefault();show(cards.length-1);}
    else if(k==='t'||k==='T'){root.dataset.theme=root.dataset.theme==='dark'?'light':'dark';}
    else if(k==='p'||k==='P'){window.print();}
  });
  document.getElementById('prev').addEventListener('click',function(){show(i-1);});
  document.getElementById('next').addEventListener('click',function(){show(i+1);});
  document.getElementById('turn').addEventListener('click',turn);
  filters.forEach(function(b){b.addEventListener('click',function(){choose(b.dataset.type);});});
  // A mouse click on a button should not move the focus to it, or Space would press the button again.
  [].forEach.call(document.querySelectorAll('#nav button,#filter button'),function(b){
    b.addEventListener('mousedown',function(e){e.preventDefault();});
  });
  show((parseInt(location.hash.slice(1),10)||1)-1);
})();
</script>
</body>
</html>
"""


# --------------------------------------------------------------------------- CLI


def default_output(spec: Path) -> Path:
    if spec.name.endswith(".cards.json"):
        return spec.with_name(spec.name[: -len(".cards.json")] + ".html")
    return spec.with_suffix(".html")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("spec", type=Path, help="card spec JSON file")
    ap.add_argument("-o", "--output", type=Path, help="output HTML path (default: the spec's name with .html)")
    ap.add_argument("--check", action="store_true", help="validate only; do not write HTML")
    ap.add_argument("--source", type=Path, help="the chapter file (Markdown, text, HTML or Word): every in_chapter quote must be in it")
    ap.add_argument(
        "--theme",
        choices=THEMES,
        help=f'colour theme (default: the spec\'s "theme" field, else {DEFAULT_THEME}); press T in the page to switch',
    )
    args = ap.parse_args(argv)

    try:
        raw = json.loads(args.spec.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        print(f"error: cannot read {args.spec}: {exc}", file=sys.stderr)
        return 2
    source = None
    if args.source is not None:
        try:
            source = source_text(args.source)
        except (OSError, ValueError) as exc:
            print(f"error: cannot read {args.source}: {exc}", file=sys.stderr)
            return 2

    spec, report = validate(raw, source)
    for w in report.warnings:
        print(f"warning: {w}", file=sys.stderr)
    if report.errors:
        for e in report.errors:
            print(f"error: {e}", file=sys.stderr)
        return 1
    if args.check:
        counts = ", ".join(f"{n} {TYPES[kind].plural if n > 1 else kind}" for kind, n in count_types(spec["cards"]).items())
        quotes = "quotes checked against the source" if source is not None else "quotes NOT checked (no --source)"
        print(f"ok: {len(spec['cards'])} cards ({counts}); {quotes}")
        return 0

    out = args.output or default_output(args.spec)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(spec, args.theme), encoding="utf-8")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
