"""The known-answer questions in many small pieces, for a run of more than a day. Simulator, not proven.

    pieces.py play  SETUP WHICH LUCKS IMAGE OUT      WHICH: "all", or numbers with a comma between them
    pieces.py open  OUT                              the results, once, and only when every piece is there

`blocks` saves every piece whole or not at all, and passes over those that are there: a stop, a restart of Docker or of the PC costs
only the pieces that were being played. A piece holds up to twenty games, one question group and one luck (ten where no fight is
played), and its luck depends on the game and the number of the luck, not on the piece, the order or how many processors there are.

While it runs nobody sees an answer: the log has the number of the piece, its time and how many fights it asked for. A piece that
fails is played again with the same luck, and `failures.txt` says so with the kind of mistake, never its text.

SETUP is a module with `load(models, numbers)`, which gives a `Table`. The real one stays outside this public folder.
"""
from __future__ import annotations

import collections
import dataclasses
import importlib
import json
import os
import re
import sys
import time
from concurrent.futures.process import BrokenProcessPool
from pathlib import Path

from tftlab import arms, blocks

GROUPS = [(1, 3, 9, 12), (2,), (4,), (7,), (8,), (11, 15), (13,), (17,), (5, 14), (6,), (10,), (16,)]    # one memory of fights each
CARDS, CARD_LUCKS, NO_FIGHT = (6, 10, 16), 200, (5, 6, 10, 14, 16)
GAMES, TRIES, LOST = 20, 3, 5


@dataclasses.dataclass
class Table:
    """What a run needs. `made`: {model: [(world, teacher, fight, card) for each fold]}. `starts`: {number: [{place in the fold's list
    of games: start} for each fold]}. `players`: [[a number for the player of each game] for each fold], no names and no ids.
    `slow`: opens the fight model of a piece, or None. `seed`: of the whole run."""
    made: dict
    starts: dict
    players: list
    price: dict
    seed: int
    slow: object = None


TABLE = None             # set before the processes are made, which then have it too
OUT = None


def plan(table, numbers, lucks):
    """The list of pieces: [number of the piece, model, questions, fold, first game, lucks]. Every spot and luck once."""
    got = []
    for model in sorted(table.made, reverse=True):                       # the long ones first
        for group in GROUPS:
            group = [q for q in group if q in numbers]
            if not group:
                continue
            top = CARD_LUCKS if group[0] in CARDS else lucks
            step = 1 if model == "slow" and group[0] not in NO_FIGHT else 10
            for n in range(0, top, step):
                for k, who in enumerate(table.players):
                    got += [[model, group, k, first, list(range(n, min(n + step, top)))] for first in range(0, len(who), GAMES)
                            if any(first <= i < first + GAMES for q in group for i in table.starts[q][k])]
    return [[m, *x] for m, x in enumerate(got, 1)]


def _write(name, line):
    with open(Path(OUT) / name, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def play(item):
    """-> [rows, fights]. A row: [model, question, side, fold, game, luck, its number or None, gold spent or None]."""
    _, model, group, k, first, lucks = item
    world, teacher, quick, card = TABLE.made[model][k]
    rows = []

    def go(fight):
        fight = arms.Once(fight)
        for i in range(first, first + GAMES):
            for q in group:
                if i not in TABLE.starts[q][k]:
                    continue
                for n in lucks:
                    for side in "xy":
                        arm, = arms.play(world, [TABLE.starts[q][k][i]], teacher, fight, f"{TABLE.seed} {k} {i}", [n], q, side, card)
                        value, spent = arms.measure(q, arm, TABLE.price, card), getattr(arm, "spent", None)
                        rows.append([model, q, side, k, i, n, *(None if x is None else float(x) for x in (value, spent))])
        return len(fight.known)

    if model == "slow" and TABLE.slow and group[0] not in NO_FIGHT:
        with TABLE.slow() as fight:
            return [rows, go(fight)]
    return [rows, go(quick)]


def work(item, seed):
    """One piece, again with the same luck when it fails. `seed` of `blocks` is not used: the luck is a game's own."""
    for n in range(1, TRIES + 1):
        t = time.time()
        try:
            rows, fights = play(item)
        except Exception as mistake:
            _write("failures.txt", f"piece {item[0]}, try {n}: {type(mistake).__name__}")
            if n == TRIES:
                raise RuntimeError(f"piece {item[0]} failed {TRIES} times") from None
            continue
        line = f"piece {item[0]} | {time.time() - t:.0f} s | {fights} fights"
        _write("log.txt", line)
        print(line, flush=True)
        return rows


def agreed(out, image, lucks):
    """The written word for the one run names the print of the image and the number of lucks."""
    path = Path(out) / "OK-NOUR.txt"
    text = path.read_text(encoding="utf-8").lstrip("\ufeff") if path.exists() else ""
    return bool(re.fullmatch(r"[0-9a-f]{12,64}", image)) and image[:12] in text and bool(re.search(rf"\b{lucks} lucks\b", text))


def run(table, numbers, lucks, image, out, processes=None, stop=None, turned=False):
    """True: every piece is there. False: told to stop. `turned`: the pieces are played from the last to the first."""
    global TABLE, OUT
    TABLE, OUT = table, Path(out)
    OUT.mkdir(parents=True, exist_ok=True)
    items = plan(table, numbers, lucks)
    if turned:
        items.reverse()
    who = OUT / "players.json"
    if not who.exists():
        blocks._save(who, table.players)
    if json.loads(who.read_text(encoding="utf-8")) != table.players:
        raise blocks.Mixed("other games than before")
    for lost in range(LOST + 1):
        try:
            return blocks.run(items, work, OUT / "pieces", f"{image} {table.seed} {lucks}", 1, processes, stop)
        except BrokenProcessPool:                # killed, for memory as a rule: what was not finished is played again
            _write("failures.txt", f"a process was lost, time {lost + 1}: its piece is played again")
    raise RuntimeError("processes were lost again and again")


def rows(out):
    """Every row of a finished run, sorted. A missing piece, or a row that is there twice, is refused."""
    try:
        got = sorted((x for piece in blocks.read(Path(out) / "pieces") for x in piece), key=lambda x: x[:6])
    except FileNotFoundError:
        raise SystemExit("not every piece is there: nothing is opened") from None
    if len({tuple(x[:6]) for x in got}) != len(got):
        raise ValueError("a row is there twice")
    return got


def results(out):
    """Lines with the seventeen numbers and their ranges, without a word on right or wrong."""
    got, players = collections.defaultdict(dict), json.loads((Path(out) / "players.json").read_text(encoding="utf-8"))
    for model, q, side, k, i, n, value, spent in rows(out):
        got[model, q][k, i, n, side] = value, spent
    lines = ["model | question | Y minus X | range | spots | lucks | players | pairs left out: X out, Y out, both | gold spent: X, Y"]
    for (model, q), cells in sorted(got.items(), key=lambda x: (x[0][0], x[0][1])):
        spots, out_, spent = collections.defaultdict(list), collections.Counter(), collections.defaultdict(list)
        lucks = sorted({x[2] for x in cells})
        for k, i in sorted({x[:2] for x in cells}):
            for n in lucks:
                (x, a), (y, b) = cells[k, i, n, "x"], cells[k, i, n, "y"]
                out_[x is None, y is None] += 1
                spots[k, i].append(None if x is None or y is None else y - x)
                if a is not None and b is not None:
                    spent["x"].append(a)
                    spent["y"].append(b)
        who = {(k, i): players[k][i] for k, i in spots}
        left = [s for s, v in spots.items() if any(x is not None for x in v)]
        mean, low, high = arms.spread(spots, who, 1)
        gold = ", ".join(f"{sum(v) / len(v):.1f}" for _, v in sorted(spent.items())) if "purse" in arms.QUESTIONS[q]["x"] else "-"
        lines.append(f"{model} | {q} | {mean:+.4f} | {low:+.4f} to {high:+.4f} | {len(left)} of {len(spots)} | {len(lucks)} | "
                     f"{len({who[s] for s in left})} | {out_[True, False]}, {out_[False, True]}, {out_[True, True]} | {gold}")
    return lines


def open_once(out):
    """Written to `results.txt`; a second opening only says where they are."""
    path = Path(out) / "results.txt"
    if path.exists():
        raise SystemExit("opened before: they are in results.txt")
    text = "\n".join(results(out)) + "\n"
    with open(path, "x", encoding="utf-8") as f:
        f.write(text)
    return text


def main(args):
    if len(args) == 2 and args[0] == "open":
        print(open_once(args[1]), end="")
        return 0
    if len(args) not in (6, 7) or args[0] != "play" or args[6:] not in ([], ["turned"]):
        raise SystemExit(__doc__)
    _, setup, which, lucks, image, out, *turned = args
    numbers, lucks = sorted(arms.QUESTIONS) if which == "all" else [int(x) for x in which.split(",")], int(lucks)
    tried = set(numbers) <= {3, 12}                                      # the only two that may be played without the written word
    if not tried and not agreed(out, image, lucks):
        raise SystemExit("no written word that names this image and this number of lucks: not started")
    begun = time.time()
    table = importlib.import_module(setup).load(numbers, tried)
    print(f"ready after {time.time() - begun:.0f} s", flush=True)
    return 0 if run(table, numbers, lucks, image, out, turned=bool(turned)) else blocks.STOPPED


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).parent))
    import pieces                                # by its real name, so that the other processes find `work`

    sys.exit(pieces.main(sys.argv[1:]))
