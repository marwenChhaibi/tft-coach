"""/api/pregame: the one page to read before a game, built from a text file and never typed into the app.

The file is written outside this repository; scripts/refresh.vbs copies it to data/pregame.md. Read here: "## " headings,
tables, plain paragraphs. Marks inside a line (**bold**, *italic*, `code`) go to the web app as they are.
"""
from __future__ import annotations

import re
import time
from pathlib import Path

from . import periods

FILE = "pregame.md"
TOPICS = ("Augments", "Positioning", "Encounters")      # what the page must say it handles, or that it does not
SILENT = "The page says nothing about this."
OURS = "Our source"                                     # a column for the team: the writer says it is not for the screen


def view(data_dir, now=None):
    """The page, or None when the file is not there."""
    path = Path(data_dir) / FILE
    try:
        text = path.read_text(encoding="utf-8").lstrip("\ufeff")
        written = path.stat().st_mtime
    except OSError:
        return None
    out = for_screen(parse(plain(text)))
    today = periods.at(periods.SET, time.time() if now is None else now)
    out["written_at"] = written
    out["old_patch"] = bool(today["why"]) or out["patch"] != today["period"]
    return out


def plain(text):
    """No file name on the screen: `Some report.md` is shown as Some report, and a script as what it is."""
    text = re.sub(r"`([^`\n]+)\.md`", r"\1", text)
    return re.sub(r"`[^`\n]+\.py`", "our calculator", text)


def for_screen(page):
    """Leaves out the team's own references: that column, and the paragraph that explains it."""
    for blocks in [page["intro"], *(s["blocks"] for s in page["sections"])]:
        blocks[:] = [b for b in blocks if f"*{OURS}*" not in b.get("text", "")]
        for b in blocks:
            if OURS in b.get("columns", ()):
                i = b["columns"].index(OURS)
                b["columns"], b["rows"] = b["columns"][:i] + b["columns"][i + 1:], [r[:i] + r[i + 1:] for r in b["rows"]]
    return page


def parse(text):
    title, intro, sections = "", [], []
    for chunk in re.split(r"\n\s*\n", text.replace("\r\n", "\n")):
        lines = [x.strip() for x in chunk.split("\n") if x.strip()]
        while lines and lines[0].startswith("#"):
            head = lines.pop(0)
            if head.startswith("# "):
                title = head[2:].strip()
            else:
                sections.append({"title": head.lstrip("#").strip(), "blocks": []})
        if lines:
            (sections[-1]["blocks"] if sections else intro).extend(_blocks(lines))
    for s in sections:
        _labels(s["blocks"])
    found = re.search(r"\bpatch (\d+\.\d+[a-z]?)", text)
    return {"title": title, "patch": found and found.group(1), "intro": intro, "sections": sections,
            "handled": [{"topic": t, "says": _says(t, sections)} for t in TOPICS]}


def _blocks(lines):
    """A chunk is text, a table, or text with a table right under it."""
    out, table = [], []
    for line in lines:
        if line.startswith("|"):
            table.append([c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", line.strip("|"))])
        elif out and not table and "text" in out[-1]:
            out[-1]["text"] += " " + line
        else:
            out += _table(table)
            table = []
            out.append({"text": line})
    return out + _table(table)


def _table(rows):
    if not rows:
        return []
    head, body = rows[0], [r for r in rows[1:] if not all(re.fullmatch(r":?-+:?", c) for c in r)]
    return [{"columns": head, "rows": [(r + [""] * len(head))[:len(head)] for r in body]}]


def _labels(blocks):
    """A table with no Label column must have a line above it that gives one; if not, the app says so."""
    above = ""
    for b in blocks:
        if "text" in b:
            above = b["text"]
        else:
            b["labelled"] = "Label" in b["columns"] or "label:" in above.lower()
            above = ""


def _says(topic, sections):
    """The first line of the section about it."""
    for s in sections:
        if topic.lower() in s["title"].lower():
            for b in s["blocks"]:
                if "text" in b:
                    return b["text"]
    return SILENT
