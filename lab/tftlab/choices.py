"""Level, roll, both or save at rounds 3-2, 3-5, 4-1, 4-5 and 5-1: the round 4-2 test, unchanged, once for each round.

    python -m tftlab.choices count  [--data /data]                (how many games, what is left out; no score)
    python -m tftlab.choices freeze [--data /data] --page FILE --who NAME --commit ID    (after the page is committed)
    python -m tftlab.choices judge  [--data /data] --page FILE    (all five rounds, once, ever)

Everything that makes a number is `choice.py`, which stays the file frozen for 4-2; here it is only pointed at another round.
The rules are in docs/tests/choice-at-five-rounds.md. It says what is usual, never what is better, and no final place is read.
"""
from __future__ import annotations

import argparse
import collections
import contextlib
import hashlib
import json
import time
from pathlib import Path
from unittest import mock

from . import choice, lock

ROUNDS = {"3-2": "3-1", "3-5": "3-3", "4-1": "3-7", "4-5": "4-3", "5-1": "4-7"}   # the recorded round before; 3-4 and 4-4 are carousels
SPOTS, PLAYERS = 500, 30                                    # what a round needs to be judged
RARE, RARE_PLAYERS = 30, 10                                 # what each of the four choices needs there


@contextlib.contextmanager
def at(round_):
    """choice.py, looking at this round. Nothing else in it changes."""
    with mock.patch.multiple(choice, ROUND=round_, LAST=ROUNDS[round_]):
        yield


def named(reason, round_):
    """choice.py says "no 4-1" whatever the round is."""
    return reason.replace("4-1", "LAST").replace("4-2", round_).replace("LAST", ROUNDS[round_])


def spots(games_, round_):
    with at(round_):
        good, out = choice.spots(games_)
    return good, {named(k, round_): v for k, v in out.items()}


def short(rows):
    """Why this round cannot be judged yet, or nothing."""
    players = lambda some: len({s["player"] for s in some})
    out = []
    if len(rows) < SPOTS or players(rows) < PLAYERS:
        out.append(f"{len(rows)} spots from {players(rows)} players, {SPOTS} from {PLAYERS} needed")
    for c in choice.CHOICES:
        some = [s for s in rows if s["choice"] == c]
        if len(some) < RARE or players(some) < RARE_PLAYERS:
            out.append(f"{c}: {len(some)} spots from {players(some)} players, {RARE} from {RARE_PLAYERS} needed")
    return out


def score(games_, round_):
    rows, left = spots(games_, round_)
    why = short(rows)
    if why:
        return {"answer": "can't say yet", "why": why, "spots": len(rows)}
    unsure = len(left.get("unsure experience", ()))
    with at(round_), mock.patch.object(choice, "NOTE", f"Round {round_}. Does not cover the rounds with unsure experience buys "
                                                      f"({unsure} of {len(games_)}). Usual, not better."):
        out = choice.score(rows)
    return {"answer": "trial pass" if out["passed"] else "fail", **out}


def count(games_, round_):
    with at(round_):
        out = choice.count(games_)
    rows, _ = spots(games_, round_)
    out["left out"] = {named(k, round_): n for k, n in out["left out"].items()}
    out["players for each choice"] = {c: len({s["player"] for s in rows if s["choice"] == c}) for c in choice.CHOICES}
    out["levels"] = dict(sorted(collections.Counter(s["level"] for s in rows).items()))
    whole = choice.Table(rows, 1)
    used = collections.Counter("cell" if isinstance(k, tuple) else "level" if k is not None else "all" for k in map(whole.used, rows))
    return {**out, "table answered by": dict(used), "cannot be judged": short(rows)}


def marks(page):
    return {**choice.marks(page), Path(__file__).name: choice._sha(__file__)}


def folder(data_dir):
    return Path(data_dir) / "lab" / "choices"


def same_code(data_dir):
    """The files that make the numbers must still be the ones the 4-2 test was run with."""
    old = json.loads((choice.folder(data_dir) / "frozen.json").read_text(encoding="utf-8"))["marks"]
    now = choice.marks(__file__)
    if any(now.get(k) != v for k, v in old.items() if k != "page"):
        raise lock.Locked("the code is not the one the 4-2 test was run with")


def contents(games_):
    """A fingerprint of every round's spots: the ids alone would not show that a recording was read differently."""
    return {r: hashlib.sha256(json.dumps(spots(games_, r)[0], sort_keys=True).encode()).hexdigest() for r in ROUNDS}


def same_spots(games_, page):
    """Each round's fingerprint must stand in the page, on the line of its own round."""
    lines = Path(page).read_text(encoding="utf-8").splitlines()
    now = contents(games_)
    other = [r for r, sha in now.items() if not any(line.startswith(f"| {r} |") and sha in line for line in lines)]
    if other:
        raise lock.Locked(f"the spots are not the ones the page names: {', '.join(other)}")
    return now


def freeze(data_dir, page, who, commit, now=time.time):
    if not who.strip() or not commit.strip():
        raise lock.Locked("freezing needs who and the commit of the page")
    ids, sha = choice.listed(data_dir)
    if sha not in Path(page).read_text(encoding="utf-8"):
        raise lock.Locked("the page does not name this list of games")
    same_code(data_dir)
    out = {"at": now(), "who": who, "commit": commit, "marks": marks(page), "games": sha,
           "spots": same_spots(choice.games(data_dir, set(ids)), page)}
    folder(data_dir).mkdir(parents=True, exist_ok=True)
    with open(folder(data_dir) / "frozen.json", "x", encoding="utf-8") as f:       # never a second time
        json.dump(out, f)
    return out


def judge(data_dir, page, now=time.time):
    """All five rounds, each learned and judged alone, each once."""
    try:
        kept = json.loads((folder(data_dir) / "frozen.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise lock.Locked("nothing is frozen yet") from None
    if kept["marks"] != marks(page):
        raise lock.Locked("the page or the code is not the frozen one")
    same_code(data_dir)
    ids, sha = choice.listed(data_dir)
    if sha != kept["games"]:
        raise lock.Locked("the list of games is not the frozen one")
    games_ = choice.games(data_dir, set(ids))
    if same_spots(games_, page) != kept["spots"]:
        raise lock.Locked("the spots are not the frozen ones")
    (folder(data_dir) / "results").mkdir()                                          # taken before the first score: one run
    out = {}
    for r in ROUNDS:
        out[r] = {"at": now(), "commit": kept["commit"], **score(games_, r)}
        (folder(data_dir) / "results" / f"{r}.json").write_text(json.dumps(out[r], indent=1), encoding="utf-8")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=("count", "freeze", "judge"))
    ap.add_argument("--data", default="/data")
    ap.add_argument("--page")
    ap.add_argument("--who", default="")
    ap.add_argument("--commit", default="")
    a = ap.parse_args()
    if a.what == "count":
        games_ = choice.games(a.data, set(choice.listed(a.data)[0]))
        out = {**{r: count(games_, r) for r in ROUNDS}, "fingerprints": contents(games_)}
    else:
        out = freeze(a.data, a.page, a.who, a.commit)["marks"] if a.what == "freeze" else judge(a.data, a.page)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
