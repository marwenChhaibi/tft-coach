"""Patch day: put Riot's confirmed date in the two patch tables at once (lab/tftlab/patches.py, backend/app/periods.py).

    docker run --rm --network none -v "REPO:/r" --entrypoint python tft-coach /r/scripts/new_patch.py \
        --patch 19.3 --date YYYY-MM-DD --next YYYY-MM-DD --source https://...        shows the change, writes nothing
    the same with --write                                                            writes both files

Every date is typed by the person who read it on Riot's page: there is no default and no estimate here. Until then a
game after the old NEXT date stays "uncertain", which is the safe state.

lab/tftlab/patches.py is one of the files whose fingerprint the frozen tests check (choice.marks): use --write only once
those tests are judged. Then run the tests, and rebuild the lab and api images.
"""
from __future__ import annotations

import argparse
import datetime
import difflib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LAB, API = "lab/tftlab/patches.py", "backend/app/periods.py"
NEXT = re.compile(r"^NEXT = \((\d+), (\d+), (\d+)\)$", re.M)
ROW = re.compile(r'\("([\d.]+)", "([\d.]+[a-z]?)", (\d+), (\d+), (\d+)')
SAID = re.compile(r"^# The next patch\. .*$", re.M)


def _once(pattern, new, text, what):
    text, n = re.subn(pattern, lambda m: new(m) if callable(new) else new, text, flags=re.M)
    if n != 1:
        raise SystemExit(f"{what}: found {n} times instead of once, nothing written")
    return text


def _rows(text):
    return [(p, name, datetime.date(int(y), int(m), int(d))) for p, name, y, m, d in ROW.findall(text)]


def _tuple(day):
    return f"{day.year}, {day.month}, {day.day}"


def change(lab, api, patch, period, day, following, source):
    """The two new texts, or SystemExit with the reason."""
    rows = _rows(lab)
    if not rows or rows != _rows(api):
        raise SystemExit("the two tables differ already, or cannot be read: repair that first")
    if not re.fullmatch(r"\d+\.\d+", patch) or not re.fullmatch(re.escape(patch) + "[a-z]?", period):
        raise SystemExit("write the patch as 19.3 and the period as 19.3 or 19.3b")
    if period in [r[1] for r in rows]:
        raise SystemExit(f"{period} is in the table already")
    if patch.split(".")[0] != rows[-1][0].split(".")[0]:
        raise SystemExit("a new set needs its own table, not one more line")
    if not rows[-1][2] < day < following:
        raise SystemExit(f"the dates must run: {rows[-1][2]} (last line), the patch, the next patch")
    if not re.fullmatch(r"https://[^\s\"\\]+", source):
        raise SystemExit("--source is the https address of the page that states the date")
    line = f'"{patch}", "{period}", {_tuple(day)}'
    lab = _once(r"^TABLE = \(\n(?:    \(.*\),\n)+", lambda m: m[0] + f'    ({line}, "{source}"),\n', lab, "the lab table")
    api = _once(r"^TABLE = \((.*)\)$", lambda m: f"TABLE = ({m[1].rstrip(',')},\n         ({line}))", api, "the app table") \
        if re.search(r"^TABLE = \(.*\)\)$", api, re.M) else \
        _once(r"^(         \(.*\))\)$", lambda m: f"{m[1]},\n         ({line}))", api, "the app table")
    lab = _once(NEXT.pattern, f"NEXT = ({_tuple(following)})", lab, "NEXT in the lab")
    api = _once(NEXT.pattern, f"NEXT = ({_tuple(following)})", api, "NEXT in the app")
    lab = _once(SAID.pattern, f"# The next patch. Riot's date for it is {following.day} {following:%b %Y}; "
                              "a game from then on is uncertain until TABLE has its line.", lab, "the note on NEXT")
    return lab, api


def main(argv=None, root=ROOT):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--patch", required=True)
    ap.add_argument("--period", help="19.3b for a mid-patch; the patch itself when left out")
    ap.add_argument("--date", required=True, type=datetime.date.fromisoformat, help="as Riot states it")
    ap.add_argument("--next", required=True, type=datetime.date.fromisoformat, help="the patch after it, Riot's schedule")
    ap.add_argument("--source", required=True)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)
    old = {p: (Path(root) / p).read_bytes().decode() for p in (LAB, API)}
    ends = {p: "\r\n" if "\r\n" in t else "\n" for p, t in old.items()}
    flat = {p: t.replace("\r\n", "\n") for p, t in old.items()}
    new = dict(zip((LAB, API), change(flat[LAB], flat[API], a.patch, a.period or a.patch, a.date, a.next, a.source)))
    for p in (LAB, API):
        sys.stdout.writelines(difflib.unified_diff(flat[p].splitlines(True), new[p].splitlines(True), p, p, n=0))
    if not a.write:
        print("\nnothing written; add --write once the frozen tests are judged")
        return
    for p in (LAB, API):
        (Path(root) / p).write_bytes(new[p].replace("\n", ends[p]).encode())
    print("\nboth files written")


if __name__ == "__main__":
    main()
