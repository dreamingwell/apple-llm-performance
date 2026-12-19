#!/usr/bin/env python3
"""Sanity-check the rendered page. Run by CI after tracker/build.py.

validate.py checks the inputs; this checks the output. The failure it exists to
catch is a template field that renders as literal text because its braces got
doubled by accident - format() raises on a *missing* field, but an
over-escaped one substitutes nothing and ships silently.
"""
from collections import Counter
from html.parser import HTMLParser
import os
import re
import string
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tracker"))

import render_status as rs  # noqa: E402

html = open(os.path.join(ROOT, "docs", "index.html"), encoding="utf-8").read()
fields = {f for _, f, _, _ in string.Formatter().parse(rs.TEMPLATE) if f}
problems = []

leaked = sorted(f for f in fields if "{" + f + "}" in html)
if leaked:
    problems.append(f"template fields rendered as literal text: {', '.join(leaked)}")

if "dict_items" in html or "OrderedDict" in html:
    problems.append("a Python repr leaked into the page")

# The build already refuses to emit C0/C1 characters; this is the belt to that
# brace, because an octal escape in embedded CSS once shipped U+0091 to the page.
for ch in re.findall(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]", html):
    problems.append(f"control character U+{ord(ch):04X} in the output")
    break


class ModelElements(HTMLParser):
    def __init__(self):
        super().__init__()
        self.cards = Counter()
        self.rows = Counter()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = (attrs.get("class") or "").split()
        if tag == "a" and "ix-row" in classes:
            counts = self.rows
        elif tag == "section" and "model" in classes:
            counts = self.cards
        else:
            return
        model = attrs.get("data-model")
        counts[model] += 1
        if not attrs.get("data-payload"):
            problems.append(f"{tag} for {model} has no data-payload")
        if tag == "section" and attrs.get("id") != f"card-{model}":
            problems.append(f"wrong card id for {model}")


page = ModelElements()
page.feed(html)
page.close()
expected = Counter(m["id"] for m in rs.MODELS)
for kind, counts in (("cards", page.cards), ("glance rows", page.rows)):
    if counts != expected:
        problems.append(f"{kind}: missing {dict(expected - counts)}, extra {dict(counts - expected)}")

cards, rows = sum(page.cards.values()), sum(page.rows.values())
if cards < 10 or rows < 10:
    problems.append(f"suspiciously little content: {cards} cards, {rows} rows")

for p in problems:
    print(f"error: {p}")
if problems:
    raise SystemExit(1)
print(f"ok: {len(html):,} bytes, {cards} cards, {rows} rows, {len(fields)} fields substituted")
