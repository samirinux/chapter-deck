#!/usr/bin/env python3
"""Render a chapter-summary deck spec (JSON) into one self-contained HTML slide deck.

Usage:
    python3 render_deck.py deck.json -o deck.html
    python3 render_deck.py deck.json --check      # validate only, print warnings

Standard library only. The output has no external requests (no web fonts, no CDN),
so it works offline, can be emailed as one file, and prints to PDF one slide per page.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

APPENDIX_ENTRIES_PER_SLIDE = 4
MAX_POINTS = 5
MAX_JARGON = 4
MAX_POINT_CHARS = 170
MAX_DEFINITION_CHARS = 200
# How much text fits at the smallest size that the deck shrinks to (SMALLEST in the template), measured
# in Chrome with a wide font (Verdana). Other fonts fit a little more.
MAX_MAIN_CHARS = 1300  # beside a Jargon buster
MAX_WIDE_CHARS = 1800  # on a slide without one
MAX_BOX_CHARS = 700  # definitions and analogies in one Jargon buster
EXPRESSION_TYPES = ("phrasal verb", "idiom")
THEMES = ("dark", "light")
DEFAULT_THEME = "dark"


class SpecError(Exception):
    """The deck spec is invalid; message lists every problem found."""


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


def _str_list(obj: dict[str, Any], key: str, path: str, report: Report, required: bool) -> list[str]:
    value = obj.get(key)
    if value is None:
        if required:
            report.errors.append(f"{path}.{key}: required list of strings")
        return []
    if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
        report.errors.append(f"{path}.{key}: must be a list of non-empty strings")
        return []
    if required and not value:
        report.errors.append(f"{path}.{key}: must not be empty")
    return [v.strip() for v in value]


def validate(spec: Any) -> tuple[dict[str, Any], Report]:
    """Return a normalised copy of the spec plus errors/warnings."""
    report = Report()
    if not isinstance(spec, dict):
        report.errors.append("root: must be a JSON object")
        return {}, report

    book_in = spec.get("book")
    if not isinstance(book_in, dict):
        report.errors.append("book: required object")
        book_in = {}
    book = {
        "title": _req_str(book_in, "title", "book", report),
        "author": _opt_str(book_in, "author", "book", report),
        "chapter_number": _opt_str(book_in, "chapter_number", "book", report)
        if not isinstance(book_in.get("chapter_number"), (int, float))
        else str(book_in["chapter_number"]),
        "chapter_title": _req_str(book_in, "chapter_title", "book", report),
        "pages": _opt_str(book_in, "pages", "book", report),
    }

    big_idea = _req_str(spec, "big_idea", "root", report)

    concepts_in = spec.get("concepts")
    concepts: list[dict[str, Any]] = []
    if not isinstance(concepts_in, list) or not concepts_in:
        report.errors.append("concepts: required non-empty list")
        concepts_in = []
    if len(concepts_in) > 8:
        report.warnings.append(f"concepts: {len(concepts_in)} concepts; 3-7 keeps a chapter deck focused")
    for i, c in enumerate(concepts_in):
        p = f"concepts[{i}]"
        if not isinstance(c, dict):
            report.errors.append(f"{p}: must be an object")
            continue
        points = _str_list(c, "points", p, report, required=True)
        if len(points) > MAX_POINTS:
            report.warnings.append(f"{p}.points: {len(points)} points; more than {MAX_POINTS} will crowd the slide")
        for j, pt in enumerate(points):
            if len(pt) > MAX_POINT_CHARS:
                report.warnings.append(f"{p}.points[{j}]: {len(pt)} chars; aim for under {MAX_POINT_CHARS}")
        jargon_in = c.get("jargon", [])
        jargon: list[dict[str, str]] = []
        if not isinstance(jargon_in, list):
            report.errors.append(f"{p}.jargon: must be a list")
            jargon_in = []
        if len(jargon_in) > MAX_JARGON:
            report.warnings.append(f"{p}.jargon: {len(jargon_in)} terms; more than {MAX_JARGON} will crowd the box")
        for k, j in enumerate(jargon_in):
            jp = f"{p}.jargon[{k}]"
            if not isinstance(j, dict):
                report.errors.append(f"{jp}: must be an object")
                continue
            definition = _req_str(j, "definition", jp, report)
            if len(definition) > MAX_DEFINITION_CHARS:
                report.warnings.append(f"{jp}.definition: {len(definition)} chars; aim for under {MAX_DEFINITION_CHARS}")
            jargon.append(
                {
                    "term": _req_str(j, "term", jp, report),
                    "definition": definition,
                    # Rendered after "Think of it like:", so drop a leading "Like"/"Think of it like".
                    "analogy": re.sub(
                        r"^(?:think of it (?:as|like)|it'?s like|like)\b\s*:?\s*", "", _opt_str(j, "analogy", jp, report), flags=re.I
                    ),
                }
            )
        concept = {
            "title": _req_str(c, "title", p, report),
            "summary": _req_str(c, "summary", p, report),
            "points": points,
            "example": _opt_str(c, "example", p, report),
            "why_it_matters": _opt_str(c, "why_it_matters", p, report),
            "source": _opt_str(c, "source", p, report),
            "jargon": jargon,
        }
        concepts.append(concept)
        chars = sum(map(len, [concept["summary"], *points, concept["example"], concept["why_it_matters"]]))
        limit = MAX_MAIN_CHARS if jargon else MAX_WIDE_CHARS
        if chars > limit:
            report.warnings.append(f"{p}: {chars} chars of text; more than {limit} does not fit on the slide")
        chars = sum(len(j["definition"]) + len(j["analogy"]) for j in jargon)
        if chars > MAX_BOX_CHARS:
            report.warnings.append(f"{p}.jargon: {chars} chars in the box; more than {MAX_BOX_CHARS} does not fit")

    connections_in = spec.get("connections")
    connections = None
    if connections_in is not None:
        if not isinstance(connections_in, dict):
            report.errors.append("connections: must be an object if present")
        else:
            connections = {
                "title": _opt_str(connections_in, "title", "connections", report) or "How the ideas connect",
                "points": _str_list(connections_in, "points", "connections", report, required=True),
            }

    takeaways = _str_list(spec, "takeaways", "root", report, required=True)

    appendix_in = spec.get("appendix")
    appendix: list[dict[str, str]] = []
    if not isinstance(appendix_in, list):
        report.errors.append("appendix: required list (use [] only if the chapter truly has none)")
        appendix_in = []
    if not appendix_in:
        report.warnings.append("appendix: empty; most chapters contain at least a few phrasal verbs or idioms")
    seen: set[str] = set()
    for i, e in enumerate(appendix_in):
        ep = f"appendix[{i}]"
        if not isinstance(e, dict):
            report.errors.append(f"{ep}: must be an object")
            continue
        etype = _req_str(e, "type", ep, report).lower()
        if etype and etype not in EXPRESSION_TYPES:
            report.errors.append(f"{ep}.type: must be one of {', '.join(EXPRESSION_TYPES)} (got {etype!r})")
        expression = _req_str(e, "expression", ep, report)
        key = expression.lower()
        if key in seen:
            report.warnings.append(f"{ep}: duplicate expression {expression!r}")
        seen.add(key)
        appendix.append(
            {
                "expression": expression,
                "type": etype,
                "meaning": _req_str(e, "meaning", ep, report),
                "in_chapter": _opt_str(e, "in_chapter", ep, report),
                "example": _req_str(e, "example", ep, report),
                "note": _opt_str(e, "note", ep, report),
            }
        )

    # Every jargon term should be defined once; repeated definitions waste box space.
    term_owner: dict[str, int] = {}
    for i, c in enumerate(concepts):
        for j in c["jargon"]:
            t = j["term"].lower()
            if t in term_owner:
                report.warnings.append(
                    f"concepts[{i}].jargon: {j['term']!r} already defined on concept {term_owner[t]}; define it once"
                )
            else:
                term_owner[t] = i

    theme = _opt_str(spec, "theme", "root", report).lower()
    if theme and theme not in THEMES:
        report.errors.append(f"theme: must be one of {', '.join(THEMES)} (got {theme!r})")

    normalised = {
        "theme": theme or None,
        "book": book,
        "big_idea": big_idea,
        "concepts": concepts,
        "connections": connections,
        "takeaways": takeaways,
        "appendix": appendix,
    }
    return normalised, report


# --------------------------------------------------------------------------- rendering


def esc(text: str) -> str:
    return html.escape(text, quote=True)


def inline(text: str) -> str:
    """Escape text and allow a tiny, safe subset of emphasis: **bold** and *italic*."""
    out = esc(text)
    out = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", out)
    out = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", out)
    return out


def mark_terms(rendered: str, terms: list[str], already: set[str]) -> str:
    """Underline the first use of each jargon term so readers can find it in the box."""
    for term in sorted(terms, key=len, reverse=True):
        key = term.lower()
        if key in already:
            continue
        pattern = re.compile(r"(?<![\w-])(" + re.escape(esc(term)) + r"(?:s|es)?)(?![\w-])(?![^<]*>)", re.IGNORECASE)
        rendered, n = pattern.subn(r'<span class="term">\1</span>', rendered, count=1)
        if n:
            already.add(key)
    return rendered


def chapter_label(book: dict[str, str]) -> str:
    return f"Chapter {book['chapter_number']}" if book["chapter_number"] else "Chapter"


def footer(book: dict[str, str]) -> str:
    return (
        '<footer class="foot"><span>'
        + esc(book["title"])
        + " · "
        + esc(chapter_label(book))
        + '</span><span class="num"></span></footer>'
    )


def slide(kind: str, body: str, book: dict[str, str], label: str) -> str:
    return (
        f'<section class="slide {kind}" aria-label="{esc(label)}">'
        f'<div class="inner">{body}</div>{footer(book)}</section>'
    )


def render_title(spec: dict[str, Any]) -> str:
    b = spec["book"]
    meta = " · ".join(x for x in (esc(b["author"]), esc(b["pages"])) if x)
    body = (
        f'<p class="kicker">{esc(b["title"])}</p>'
        f'<h1>{esc(chapter_label(b))}<br><span class="ct">{esc(b["chapter_title"])}</span></h1>'
        + (f'<p class="meta">{meta}</p>' if meta else "")
        + '<p class="hint">Use ← → to move · <kbd>T</kbd> light / dark · <kbd>P</kbd> print / save as PDF</p>'
    )
    return slide("title", body, b, "Title")


def render_overview(spec: dict[str, Any]) -> str:
    items = "".join(
        f'<li><span class="n">{i}</span><span>{esc(c["title"])}</span></li>'
        for i, c in enumerate(spec["concepts"], start=1)
    )
    body = (
        '<p class="kicker">The big idea</p>'
        f'<p class="bigidea">{inline(spec["big_idea"])}</p>'
        '<h2 class="sub">Main concepts in this chapter</h2>'
        f'<ol class="roadmap">{items}</ol>'
    )
    return slide("overview", body, spec["book"], "Big idea and roadmap")


def render_concept(spec: dict[str, Any], idx: int, c: dict[str, Any]) -> str:
    terms = [j["term"] for j in c["jargon"]]
    marked: set[str] = set()
    summary = mark_terms(inline(c["summary"]), terms, marked)
    points = "".join(f"<li>{mark_terms(inline(p), terms, marked)}</li>" for p in c["points"])
    extras = ""
    if c["example"]:
        extras += f'<div class="example"><b>From the chapter</b>{mark_terms(inline(c["example"]), terms, marked)}</div>'
    if c["why_it_matters"]:
        extras += f'<div class="why"><b>Why it matters</b>{mark_terms(inline(c["why_it_matters"]), terms, marked)}</div>'
    source = f'<span class="src">{esc(c["source"])}</span>' if c["source"] else ""
    main = (
        f'<p class="kicker">Concept {idx} of {len(spec["concepts"])}{source}</p>'
        f'<h2>{esc(c["title"])}</h2>'
        f'<p class="summary">{summary}</p>'
        f'<ul class="points">{points}</ul>'
        f"{extras}"
    )
    if c["jargon"]:
        entries = "".join(
            '<div class="jb-entry">'
            f'<dt>{esc(j["term"])}</dt>'
            f'<dd>{inline(j["definition"])}'
            + (f'<span class="analogy">Think of it like: {inline(j["analogy"])}</span>' if j["analogy"] else "")
            + "</dd></div>"
            for j in c["jargon"]
        )
        aside = (
            '<aside class="jargon" aria-label="Jargon buster">'
            '<h3><span class="jb-icon" aria-hidden="true">?</span>Jargon buster</h3>'
            f"<dl>{entries}</dl></aside>"
        )
        body = f'<div class="cols"><div class="main">{main}</div>{aside}</div>'
    else:
        body = f'<div class="main wide">{main}</div>'
    return slide("concept", body, spec["book"], f"Concept {idx}: {c['title']}")


def render_list_slide(spec: dict[str, Any], kind: str, kicker: str, title: str, points: list[str]) -> str:
    items = "".join(f"<li>{inline(p)}</li>" for p in points)
    body = f'<p class="kicker">{esc(kicker)}</p><h2>{esc(title)}</h2><ul class="points big">{items}</ul>'
    return slide(kind, body, spec["book"], title)


def render_appendix(spec: dict[str, Any]) -> list[str]:
    entries = spec["appendix"]
    if not entries:
        return []
    slides: list[str] = []
    intro = (
        '<p class="kicker">Appendix</p>'
        "<h2>Phrasal verbs &amp; idioms</h2>"
        '<div class="howto">'
        "<p><b>Phrasal verb</b> = a verb + a small word (like <i>up</i>, <i>out</i>, <i>off</i>). "
        "Together they often mean something different from the verb alone. "
        "Example: <i>give up</i> means “stop trying”, not “give”.</p>"
        "<p><b>Idiom</b> = a group of words whose meaning you cannot guess from the single words. "
        "Example: <i>a piece of cake</i> means “very easy”, not food.</p>"
        "<p>Each card shows the expression, its plain-English meaning, the sentence where it appears "
        "in the chapter, and a simple new example.</p></div>"
        + "".join(
            f'<div class="index"><b>{label} ({len(group)})</b><span>'
            + "".join(f'<i class="chip">{esc(e["expression"])}</i>' for e in group)
            + "</span></div>"
            for label, group in (
                ("Phrasal verbs", [e for e in entries if e["type"] == "phrasal verb"]),
                ("Idioms", [e for e in entries if e["type"] == "idiom"]),
            )
            if group
        )
    )
    slides.append(slide("appendix intro", intro, spec["book"], "Appendix introduction"))

    for etype, heading in (("phrasal verb", "Phrasal verbs"), ("idiom", "Idioms")):
        group = [e for e in entries if e["type"] == etype]
        chunks = [group[i : i + APPENDIX_ENTRIES_PER_SLIDE] for i in range(0, len(group), APPENDIX_ENTRIES_PER_SLIDE)]
        for n, chunk in enumerate(chunks, start=1):
            cards = "".join(
                '<article class="card">'
                f'<h4>{esc(e["expression"])}</h4>'
                f'<p class="meaning">{inline(e["meaning"])}</p>'
                + (f'<p class="quote"><b>In the chapter:</b> “{inline(e["in_chapter"])}”</p>' if e["in_chapter"] else "")
                + f'<p class="ex"><b>Example:</b> {inline(e["example"])}</p>'
                + (f'<p class="note">{inline(e["note"])}</p>' if e["note"] else "")
                + "</article>"
                for e in chunk
            )
            part = f" ({n}/{len(chunks)})" if len(chunks) > 1 else ""
            body = f'<p class="kicker">Appendix</p><h2>{heading}{part}</h2><div class="cards">{cards}</div>'
            slides.append(slide("appendix", body, spec["book"], f"Appendix: {heading}{part}"))
    return slides


def render(spec: dict[str, Any], theme: str | None = None) -> str:
    """Render the deck. Theme precedence: argument, then spec["theme"], then DEFAULT_THEME."""
    theme = theme or spec.get("theme") or DEFAULT_THEME
    if theme not in THEMES:
        raise ValueError(f"unknown theme {theme!r}; expected one of {THEMES}")
    slides = [render_title(spec), render_overview(spec)]
    slides += [render_concept(spec, i, c) for i, c in enumerate(spec["concepts"], start=1)]
    if spec["connections"]:
        slides.append(
            render_list_slide(spec, "connections", "Putting it together", spec["connections"]["title"], spec["connections"]["points"])
        )
    slides.append(render_list_slide(spec, "takeaways", "Summary", "Key takeaways", spec["takeaways"]))
    slides += render_appendix(spec)
    b = spec["book"]
    doc_title = f'{b["title"]} — {chapter_label(b)}: {b["chapter_title"]}'
    return TEMPLATE.replace("{{THEME}}", theme).replace("{{TITLE}}", esc(doc_title)).replace("{{SLIDES}}", "\n".join(slides))


TEMPLATE = """<!DOCTYPE html>
<html lang="en" data-theme="{{THEME}}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{{TITLE}}</title>
<style>
:root{
  --stage:#2b303b; --paper:#fbf8f2; --ink:#1d2433; --muted:#5b6475; --line:#e4ddd0;
  --summary:#2d3a52; --example:#f1ece2; --kbd:#ffffff; --shadow:rgba(0,0,0,.35);
  --accent:#1f6f78; --accent-soft:#e3f0f0; --on-accent:#ffffff;
  --jb:#fff4d6; --jb-line:#e8c56a; --jb-ink:#5a4310; --jb-term:#3b2c08; --jb-icon-ink:#ffffff;
  --card:#ffffff; --nav:rgba(29,36,51,.75); --nav-hover:rgba(29,36,51,.95);
  color-scheme:light;
}
:root[data-theme="dark"]{
  --stage:#07090d; --paper:#121722; --ink:#e7ebf2; --muted:#98a2b3; --line:#283041;
  --summary:#c5d0e3; --example:#1b2130; --kbd:#1b2130; --shadow:rgba(0,0,0,.6);
  --accent:#5cc2cc; --accent-soft:#14333a; --on-accent:#08191c;
  --jb:#2a2312; --jb-line:#c9a23c; --jb-ink:#eadbb4; --jb-term:#ffd66b; --jb-icon-ink:#2a2312;
  --card:#1a2030; --nav:rgba(231,235,242,.16); --nav-hover:rgba(231,235,242,.3);
  color-scheme:dark;
}
*{box-sizing:border-box}
html,body{margin:0;height:100%;background:var(--stage);font-family:"Segoe UI",system-ui,-apple-system,"Helvetica Neue",Arial,sans-serif;color:var(--ink)}
#stage{position:fixed;inset:0;display:flex;align-items:center;justify-content:center;overflow:hidden}
#deck{flex:none;width:1280px;height:720px;position:relative;transform-origin:center center}
.slide{position:absolute;inset:0;background:var(--paper);display:none;flex-direction:column;padding:56px 72px 0;border-radius:6px;box-shadow:0 10px 40px var(--shadow)}
.slide.active{display:flex}
/* --fit: 1, or less on a part of a slide that fitText() shrinks */
.measuring .slide{display:flex;visibility:hidden}
.inner{flex:1;min-height:0;display:flex;flex-direction:column}
.foot{height:48px;display:flex;justify-content:space-between;align-items:center;border-top:1px solid var(--line);color:var(--muted);font-size:14px}
.kicker{margin:0 0 10px;text-transform:uppercase;letter-spacing:.12em;font-size:14px;font-weight:700;color:var(--accent);display:flex;gap:16px;align-items:baseline}
.kicker .src{color:var(--muted);letter-spacing:.04em;font-weight:600;text-transform:none}
h1{font-family:Georgia,"Times New Roman",serif;font-size:60px;line-height:1.1;margin:0 0 24px}
h1 .ct{color:var(--accent)}
h2{font-family:Georgia,"Times New Roman",serif;font-size:calc(38px*var(--fit,1));line-height:1.15;margin:0 0 calc(14px*var(--fit,1))}
h2.sub{font-size:24px;margin:28px 0 12px;color:var(--muted)}
.title .inner{justify-content:center}
.title .kicker{font-size:18px}
.meta{font-size:22px;color:var(--muted);margin:0}
.hint{margin-top:auto;margin-bottom:24px;color:var(--muted);font-size:14px}
kbd{border:1px solid var(--line);border-bottom-width:2px;border-radius:4px;padding:0 6px;background:var(--kbd);font-size:13px}
.bigidea{font-family:Georgia,serif;font-size:30px;line-height:1.35;margin:0;padding:18px 24px;background:var(--accent-soft);border-left:6px solid var(--accent);border-radius:4px}
.roadmap{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:1fr 1fr;gap:16px 32px;font-size:24px}
.roadmap li{display:flex;gap:12px;align-items:center}
.roadmap .n{flex:none;width:32px;height:32px;border-radius:50%;background:var(--accent);color:var(--on-accent);display:flex;align-items:center;justify-content:center;font-weight:700;font-size:16px}
.cols{display:flex;gap:36px;flex:1;min-height:0}
.main{flex:1;min-width:0;min-height:0;display:flex;flex-direction:column}
.summary{font-size:calc(22px*var(--fit,1));line-height:1.4;margin:0 0 calc(14px*var(--fit,1));color:var(--summary);font-weight:600}
.points{margin:0;padding-left:24px;font-size:calc(20px*var(--fit,1));line-height:1.45}
.points li{margin-bottom:calc(8px*var(--fit,1))}
.points li::marker{color:var(--accent)}
.points.big{font-size:calc(24px*var(--fit,1));line-height:1.5}
.points.big li{margin-bottom:calc(14px*var(--fit,1))}
.example,.why{margin-top:calc(12px*var(--fit,1));font-size:calc(17px*var(--fit,1));line-height:1.45;padding:calc(10px*var(--fit,1)) 14px;border-radius:4px}
.example{background:var(--example);font-style:italic}
.why{background:var(--accent-soft)}
.example b,.why b{display:block;font-style:normal;font-size:12px;text-transform:uppercase;letter-spacing:.1em;color:var(--muted);margin-bottom:2px}
.term{text-decoration:underline dotted var(--jb-line) 3px;text-underline-offset:4px}
.jargon{flex:0 0 340px;align-self:flex-start;max-height:100%;overflow:hidden;background:var(--jb);border:2px solid var(--jb-line);border-radius:10px;padding:16px 20px;color:var(--jb-ink)}
.jargon h3{margin:0 0 10px;font-size:18px;text-transform:uppercase;letter-spacing:.08em;display:flex;align-items:center;gap:10px}
.jb-icon{width:26px;height:26px;border-radius:50%;background:var(--jb-line);color:var(--jb-icon-ink);display:inline-flex;align-items:center;justify-content:center;font-family:Georgia,serif;font-size:18px}
.jargon dl{margin:0}
.jb-entry{padding:calc(8px*var(--fit,1)) 0;border-top:1px dashed var(--jb-line)}
.jb-entry:first-child{border-top:0;padding-top:0}
.jargon dt{font-weight:700;font-size:calc(17px*var(--fit,1));color:var(--jb-term)}
.jargon dd{margin:2px 0 0;font-size:calc(15px*var(--fit,1));line-height:1.4}
.analogy{display:block;margin-top:4px;font-style:italic}
.howto{font-size:calc(19px*var(--fit,1));line-height:1.45;max-width:1040px;margin-bottom:8px}
.howto p{margin:0 0 14px}
.index{display:flex;gap:16px;align-items:baseline;margin-top:10px;font-size:calc(16px*var(--fit,1))}
.index b{flex:0 0 160px;color:var(--muted)}
.index span{display:flex;flex-wrap:wrap;gap:8px}
.chip{font-style:normal;background:var(--accent-soft);color:var(--accent);border-radius:999px;padding:3px 12px;font-weight:600}
.cards{display:grid;grid-template-columns:1fr 1fr;grid-auto-rows:minmax(0,1fr);gap:16px;flex:1;min-height:0;padding-bottom:18px}
.card{background:var(--card);border:1px solid var(--line);border-left:5px solid var(--accent);border-radius:6px;padding:12px 16px;overflow:hidden;font-size:calc(15px*var(--fit,1));line-height:1.4}
.card h4{margin:0 0 4px;font-size:calc(21px*var(--fit,1));font-family:Georgia,serif;color:var(--accent)}
.card p{margin:4px 0}
.card .meaning{font-size:calc(17px*var(--fit,1));font-weight:600}
.card .quote{color:var(--muted);font-style:italic}
.card .quote b,.card .ex b{font-style:normal;color:var(--ink)}
.card .note{font-size:13px;color:var(--muted)}
.overfull{overflow-y:auto}
.too-long{position:absolute;top:14px;right:72px;margin:0;padding:4px 12px;border:1px solid var(--jb-line);border-radius:4px;background:var(--jb);color:var(--jb-ink);font-size:14px}
#nav{position:fixed;bottom:8px;left:50%;transform:translateX(-50%);display:flex;gap:8px;z-index:2}
#nav button{background:var(--nav);color:#fff;border:0;border-radius:4px;padding:6px 12px;font-size:16px;cursor:pointer}
#nav button:hover{background:var(--nav-hover)}
@media print{
  @page{size:1280px 720px;margin:0}
  html,body{background:none;height:auto}
  #stage{position:static;display:block}
  #deck{transform:none!important;width:auto;height:auto}
  #nav{display:none}
  .overfull{overflow:hidden}
  .slide{display:flex!important;position:relative;width:1280px;height:720px;box-shadow:none;border-radius:0;break-after:page;page-break-after:always}
  *{-webkit-print-color-adjust:exact;print-color-adjust:exact}
}
</style>
</head>
<body>
<div id="stage"><main id="deck">
{{SLIDES}}
</main></div>
<div id="nav"><button id="prev" aria-label="Previous slide">‹</button><button id="next" aria-label="Next slide">›</button></div>
<script>
(function(){
  var slides=[].slice.call(document.querySelectorAll('.slide'));
  var deck=document.getElementById('deck');
  var i=0;
  slides.forEach(function(s,n){s.querySelector('.num').textContent=(n+1)+' / '+slides.length;});
  function fit(){var k=Math.min(window.innerWidth/1300,window.innerHeight/740);deck.style.transform='scale('+k+')';}
  // Shrink the text of a part that is too full, but keep it easy to read: at least 16px for the points of
  // a slide and 13px in the boxes. If it still does not fit, let it scroll and say so on the slide.
  // Slides are always 1280x720, so this is needed only once, for every window size and for printing.
  var SMALLEST={main:.8,jargon:.87,card:.87,inner:.82};
  function fitText(){
    deck.classList.add('measuring');
    slides.forEach(function(s){
      var parts=s.querySelectorAll('.main,.jargon,.card');
      [].forEach.call(parts.length?parts:s.querySelectorAll('.inner'),function(part){
        var k=1,least=SMALLEST[part.classList[0]];
        function tooTall(){return part.scrollHeight>part.clientHeight;}
        while(tooTall()&&k>least){k=Math.max(least,k-.02);part.style.setProperty('--fit',k.toFixed(2));}
        if(tooTall())part.classList.add('overfull');
      });
      if(!s.querySelector('.overfull'))return;
      var note=document.createElement('p');note.className='too-long';
      note.textContent='Too much text for one slide: some of it is hidden. Ask Claude to shorten it.';
      s.appendChild(note);
    });
    deck.classList.remove('measuring');
  }
  function show(n){i=Math.max(0,Math.min(slides.length-1,n));slides.forEach(function(s,m){s.classList.toggle('active',m===i);});
    if(location.hash!=='#'+(i+1))history.replaceState(null,'','#'+(i+1));}
  document.addEventListener('keydown',function(e){
    if(['ArrowRight','PageDown',' ','Enter'].indexOf(e.key)>=0){e.preventDefault();show(i+1);}
    else if(['ArrowLeft','PageUp','Backspace'].indexOf(e.key)>=0){e.preventDefault();show(i-1);}
    else if(e.key==='Home'){show(0);}else if(e.key==='End'){show(slides.length-1);}
    else if(e.key==='p'||e.key==='P'){window.print();}
    else if(e.key==='t'||e.key==='T'){var r=document.documentElement;r.dataset.theme=r.dataset.theme==='dark'?'light':'dark';}
  });
  document.getElementById('prev').onclick=function(){show(i-1);};
  document.getElementById('next').onclick=function(){show(i+1);};
  window.addEventListener('resize',fit);
  fitText();fit();show((parseInt(location.hash.slice(1),10)||1)-1);
})();
</script>
</body>
</html>
"""


# --------------------------------------------------------------------------- CLI


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("spec", type=Path, help="deck spec JSON file")
    ap.add_argument("-o", "--output", type=Path, help="output HTML path (default: spec name with .html)")
    ap.add_argument("--check", action="store_true", help="validate only; do not write HTML")
    ap.add_argument(
        "--theme",
        choices=THEMES,
        help=f'colour theme (default: the spec\'s "theme" field, else {DEFAULT_THEME}); press T in the deck to switch',
    )
    args = ap.parse_args(argv)

    try:
        raw = json.loads(args.spec.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"error: cannot read {args.spec}: {exc}", file=sys.stderr)
        return 2

    spec, report = validate(raw)
    for w in report.warnings:
        print(f"warning: {w}", file=sys.stderr)
    if report.errors:
        for e in report.errors:
            print(f"error: {e}", file=sys.stderr)
        return 1
    if args.check:
        print(f"ok: {len(spec['concepts'])} concepts, {len(spec['appendix'])} appendix entries")
        return 0

    out = args.output or args.spec.with_suffix(".html")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(spec, args.theme), encoding="utf-8")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
