"""Which fact changes the choice? Two spots alike in level, experience and gold: if one fact differs, do challengers choose differently?

    python -m tftlab.matters count  [--data /data]                (spots and matches on each side, fingerprints; no choice is shown)
    python -m tftlab.matters freeze [--data /data] --page FILE --who NAME --commit ID    (after the page is committed)
    python -m tftlab.matters judge  [--data /data] --page FILE --ok TEXT    (every fact and round, once, ever; TEXT: who allowed it, when)

The rules are in docs/tests/what-changes-the-choice-2.md: 13 questions. The first version asked 29 and missed a mark on made-up choices. It says what is usual, never what is better; no final place is read.
The facts come from `value.spot` and the model from `choice.py`, both frozen for earlier tests. Two facts are new to the model:
loose components, and leaning on one cheap unit. The proof on made-up choices is in `matters_proof.py`.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import time
from pathlib import Path
from unittest import mock

import numpy as np

from . import choice, choices, costs, lock, season, value

ROUNDS = ("3-2", "3-5", "4-2", "4-5", "5-1")                # not 4-1: the choice model failed there
MAIN = ("4-2", "4-5")                                       # no fact changes the answer in either: C3 stops
FACTS = {"health": (9,), "streak": (10, 11), "two": (12,), "pairs": (13,), "parts": (14,), "reroll": (15,)}     # its columns in the full model
ASKED = {"health": ROUNDS, "two": ROUNDS, "pairs": ("3-2", "3-5", "4-2")}     # 13 questions; the other facts stay in the model, but nothing is said about them
FEW = {"answer": "can't say yet", "why": "too few players to tell"}
GOLD, MISSING = 5, 4                                        # how far apart two matched spots may be
HEALTH, TWO, PAIRS, PARTS, RUN, CHEAP, COPIES = 20, 2, 2, 2, 2, 3, 5     # the dividing lines, the same as in the exam
GAMES, PLAYERS = 30, 10                                     # what each side needs after matching
WIDE, USUAL = (.2, 99.8), (2.5, 97.5)                       # 99.6% for all 13 questions together, 95% for one
LOWER = .10                                                 # the cards' error against both simple rivals


def asked(round_):
    return tuple(f for f, rounds in ASKED.items() if round_ in rounds)


# ---------- one game -> one spot ----------

def spot(game, round_, price):
    """The facts when the round begins, or a reason why they are not known."""
    x = value.spot(game, round_, price)
    if isinstance(x, str):
        return x
    last = next(r for r in game["rounds"] if r["r"] == value.ROUNDS[round_])
    held = collections.Counter()
    for name, stars, *_ in last["me"] + last["bench"]:
        if 1 <= price.get(season.form(name), 0) <= CHEAP:
            held[season.form(name)] += 3 ** (stars - 1)
    return {"level": x["level"], "missing": x["missing"], "gold": x["gold"], "health": x["health"], "streak": x["wins in a row"] - x["losses in a row"],
            "two": x["two-stars"], "pairs": x["pairs"], "parts": x["loose components"], "reroll": int(max(held.values(), default=0) >= COPIES)}


def spots(games_, round_, price):
    """-> (the spots to use, {reason: how many games are left out})"""
    good, out = [], collections.Counter()
    for g in games_:
        x = spot(g, round_, price)
        if isinstance(x, str):
            out[x] += 1
            continue
        with mock.patch.multiple(choice, ROUND=round_, LAST=value.ROUNDS[round_]):
            y = choice.done(g)
        if y in choice.CHOICES:
            good.append(dict(x, id=g["id"], player=g["player"], choice=y))
        else:
            out[choices.named(y, round_) if round_ != "4-2" else y] += 1
    return good, dict(out)


# ---------- the models ----------

def model(without=None):
    """The small model's columns plus the six facts, or plus five of them. `without="all"` is the small model."""
    gone = set(range(choice.SMALL, 16)) if without == "all" else set(FACTS.get(without, ()))
    keep = [c for c in range(16) if c not in gone]

    class Some(choice.Model):
        def read(self, rows):
            return np.array([choice.numbers(s) + [s["parts"], s["reroll"]] for s in rows], float)[:, keep]
    return Some


def learned(rows, without=None, swaps=()):
    """The chances of every spot from a model that never saw its player. For each of `swaps`, {index: other facts}, also
    the chances the same model gives those spots with the other facts."""
    who = choice.groups([s["player"] for s in rows], choice.GROUPS)
    kind, out, others = model(without), np.zeros((len(rows), 4)), [np.zeros((len(rows), 4)) for _ in swaps]
    for k in range(choice.GROUPS):
        test = [i for i, s in enumerate(rows) if who[s["player"]] == k]
        if not test:
            continue
        train = [s for s in rows if who[s["player"]] != k]
        m = kind(train, choice.pick(kind, choice.STRENGTHS, train))
        out[test] = m.predict([rows[i] for i in test])
        for p, swap in zip(others, swaps):
            some = [i for i in test if i in swap]
            if some:
                p[some] = m.predict([{**rows[i], **swap[i]} for i in some])
    return out, others


# ---------- matched spots ----------

def sides(rows, fact):
    """[a, b] is true when spot a is on side A of this fact and spot b on side B."""
    v = np.array([s[fact] for s in rows], float)
    a, b = v[:, None], v[None, :]
    if fact == "health":
        return a <= b - HEALTH
    if fact == "streak":
        return (a <= -RUN) & (b >= RUN)
    if fact == "two":
        return a >= b + TWO
    return (a >= {"pairs": PAIRS, "parts": PARTS, "reroll": 1}[fact]) & (b == 0)


class Matched:
    """Each spot on side A against every spot like it on side B, from other players. It counts once, whatever its number of matches."""

    def __init__(self, rows, fact):
        col = lambda k: np.array([s[k] for s in rows], float)
        gap = lambda v: np.abs(v[:, None] - v[None, :])
        self.names, who = np.unique([s["player"] for s in rows], return_inverse=True)
        ok = (gap(who) > 0) & (gap(col("level")) == 0) & (gap(col("gold")) <= GOLD) & (gap(col("missing")) <= MISSING) & sides(rows, fact)
        self.a, self.b = np.nonzero(ok.any(1))[0], np.nonzero(ok.any(0))[0]
        self.k, self.who = ok[self.a].astype(float), who
        self.games = [len(self.a), len(self.b)]
        self.players = [len(set(who[self.a])), len(set(who[self.b]))]
        self.enough = min(self.games) >= GAMES and min(self.players) >= PLAYERS
        self.fact, self.rows = fact, rows

    def other(self):
        """{side A spot: the same spot with this fact as it is, on average, in its matches}"""
        v = np.array([s[self.fact] for s in self.rows], float)
        return {int(i): {self.fact: float(m)} for i, m in zip(self.a, self.k @ v / self.k.sum(1))}

    def shares(self, y):
        """How often each choice is made on side A and on side B."""
        return y[self.a].mean(0), (self.k @ y / self.k.sum(1, keepdims=True)).mean(0)

    def spread(self, y):
        """The middle 95% of A minus B for one choice, when whole players are drawn again."""
        one = np.eye(len(self.names))[self.who]
        n, hit, mine = self.k @ one, self.k @ (one * y[:, None]), one[self.a]
        out = []
        for w in np.array_split(draws(len(self.names)), 10):
            seen, times = w @ n.T, w @ mine.T
            times = times * (seen > 0)
            gaps = y[self.a] - (w @ hit.T) / np.maximum(seen, 1)
            out.append((times * gaps).sum(1) / np.maximum(times.sum(1), 1))
        return [float(v) for v in np.percentile(np.concatenate(out), USUAL)]


def draws(n):
    """How often each player is in each redraw."""
    drawn = np.random.default_rng(choice.SEED).integers(0, n, (choice.DRAWS, n))
    out = np.zeros((choice.DRAWS, n))
    np.add.at(out, (np.arange(choice.DRAWS)[:, None], drawn), 1)
    return out


def worse(without, full, players):
    """(how much larger the error is without the fact, its 99.6% range when whole players are drawn again)"""
    names, who = np.unique(players, return_inverse=True)
    gap, n = np.bincount(who, without - full, len(names)), np.bincount(who, minlength=len(names))
    w = draws(len(names))
    return float((without - full).mean()), [float(v) for v in np.percentile((w @ gap) / (w @ n), WIDE)]


# ---------- the pass mark ----------

def real(rows):
    return np.eye(4)[[choice.CHOICES.index(s["choice"]) for s in rows]]


def ask(rows, facts=tuple(FACTS), quick=False):
    """One round: a card and an answer for each fact. `quick` leaves out part 4 when an earlier part already failed; the answers are the same."""
    y, players = real(rows), [s["player"] for s in rows]
    pairs = {f: Matched(rows, f) for f in facts}
    full, others = learned(rows, None, [pairs[f].other() for f in facts])
    base = choice.loss(full, rows)
    busy = set(list(choice.groups(players, 1))[:choice.BUSIEST])
    few = [s for s in rows if s["player"] not in busy]
    few_base = None
    out = {}
    for f, other in zip(facts, others):
        m = pairs[f]
        got = out[f] = {"games": m.games, "players": m.players}
        if not m.enough:
            got["answer"] = "can't say yet"
            continue
        card = [full[m.a].mean(0), other[m.a].mean(0)]                              # side A as it is, and with the fact as on side B
        c = int(np.argmax(np.abs(card[0] - card[1])))
        sign = np.sign(card[0][c] - card[1][c])
        a, b = m.shares(y)
        gap, wide = worse(choice.loss(learned(rows, f)[0], rows), base, players)
        low, high = m.spread(y[:, c])
        parts = {"worse without the fact": wide[0] > 0, "real change as on the card": bool(sign * (a - b)[c] > 0 and (low > 0 or high < 0))}
        if not quick or all(parts.values()):
            if few_base is None:
                few_base = choice.loss(learned(few)[0], few)
            fa, fb = Matched(few, f).shares(real(few))
            less = float((choice.loss(learned(few, f)[0], few) - few_base).mean())
            got["without the five busiest"] = {"error": less, "change": float((fa - fb)[c])}
            parts["without the five busiest"] = bool(less > 0 and sign * (fa - fb)[c] > 0)
        usual = [choice.CHOICES[int(np.argmax(v))] for v in (a, b)]
        matters = len(parts) == 3 and all(parts.values())
        got.update({"card": {"choice": choice.CHOICES[c], "side A": card[0].tolist(), "side B": card[1].tolist()}, "real": {"side A": a.tolist(), "side B": b.tolist()},
                    "change, 95%": [float((a - b)[c]), low, high], "error without it, 99.6%": [gap, *wide], "parts": parts, "usual choice": usual,
                    "answer": "changes the answer" if matters and usual[0] != usual[1] else "matters" if matters else "can't show that it matters"})
    return out


def sizes(rounds):
    """All cards with enough spots together: their distance to the real change, against two simple rivals."""
    cards = {(r, f): (np.subtract(x["card"]["side A"], x["card"]["side B"]), np.subtract(x["real"]["side A"], x["real"]["side B"]))
             for r, got in rounds.items() for f, x in got.items() if "card" in x}
    if not cards:
        return {"cards": 0, "passed": False}
    same = {f: np.mean([c for (_, g), (c, _) in cards.items() if g == f], 0) for _, f in cards}
    off = lambda said: float(np.mean([np.abs(said(k) - t).mean() for k, (_, t) in cards.items()]))
    out = {"cards": len(cards), "error": off(lambda k: cards[k][0]), "nothing changes anything": off(lambda k: 0), "the same in every round": off(lambda k: same[k[1]])}
    return {**out, "passed": out["error"] <= (1 - LOWER) * min(out["nothing changes anything"], out["the same in every round"])}


# ---------- counts, freeze, judge ----------

def contents(games_, price):
    return {r: hashlib.sha256(json.dumps(spots(games_, r, price)[0], sort_keys=True).encode()).hexdigest() for r in ROUNDS}


def count(games_, price):
    """Facts only. The choice decides which spots are left, and goes into the fingerprint; it is never set against a fact."""
    out = {}
    for r in ROUNDS:
        rows, left = spots(games_, r, price)
        out[r] = {"used": len(rows), "players": len({s["player"] for s in rows}), "left out": left,
                  "matched": {f: {"games": m.games, "players": m.players, "enough": m.enough} for f in asked(r) for m in [Matched(rows, f)]}}
    return {**out, "fingerprints": contents(games_, price)}


def marks(page):
    return {**value.marks(page), Path(value.__file__).name: choice._sha(value.__file__), Path(__file__).name: choice._sha(__file__)}


def folder(data_dir):
    return Path(data_dir) / "lab" / "matters"


def same_spots(games_, page, price):
    lines = Path(page).read_text(encoding="utf-8").splitlines()
    now = contents(games_, price)
    other = [r for r, sha in now.items() if not any(line.startswith(f"| {r} |") and sha in line for line in lines)]
    if other:
        raise lock.Locked(f"the spots are not the ones the page names: {', '.join(other)}")
    return now


def freeze(data_dir, page, who, commit, now=time.time):
    if not who.strip() or not commit.strip():
        raise lock.Locked("freezing needs who and the commit of the page")
    choices.same_code(data_dir)
    games_, sha = value.listed(data_dir)
    if sha not in Path(page).read_text(encoding="utf-8"):
        raise lock.Locked("the page does not name this list of games")
    out = {"at": now(), "who": who, "commit": commit, "marks": marks(page), "games": sha, "spots": same_spots(games_, page, value.table(data_dir))}
    folder(data_dir).mkdir(parents=True, exist_ok=True)
    with open(folder(data_dir) / "frozen.json", "x", encoding="utf-8") as f:       # never a second time
        json.dump(out, f)
    return out


def judge(data_dir, page, ok, now=time.time):
    """Every fact and round, together, once."""
    if not ok.strip():
        raise lock.Locked("judging needs the written OK: who gave it and when")
    try:
        kept = json.loads((folder(data_dir) / "frozen.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise lock.Locked("nothing is frozen yet") from None
    if kept["marks"] != marks(page):
        raise lock.Locked("the page or the code is not the frozen one")
    choices.same_code(data_dir)
    games_, sha = value.listed(data_dir)
    if sha != kept["games"]:
        raise lock.Locked("the list of games is not the frozen one")
    price = value.table(data_dir)
    if same_spots(games_, page, price) != kept["spots"]:
        raise lock.Locked("the spots are not the frozen ones")
    (folder(data_dir) / "result").mkdir()                                           # taken before the first score: one run
    got = {}
    for r in ROUNDS:
        rows, _ = spots(games_, r, price)
        why = choices.short(rows)
        got[r] = {**dict.fromkeys(FACTS, FEW), **({f: {"answer": "can't say yet", "why": why} for f in asked(r)} if why else ask(rows, asked(r)))}
    out = {"at": now(), "ok": ok, "commit": kept["commit"], "tried": f"{sum('card' in x for v in got.values() for x in v.values())} questions were tried",
           "rounds": got, "sizes": sizes(got), "C3 stops": not any(x["answer"] == "changes the answer" for r in MAIN for x in got[r].values())}
    (folder(data_dir) / "result" / "result.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=("count", "freeze", "judge"))
    ap.add_argument("--data", default="/data")
    ap.add_argument("--page")
    for name in ("who", "commit", "ok"):
        ap.add_argument(f"--{name}", default="")
    a = ap.parse_args()
    if a.what == "count":
        out = count(value.listed(a.data)[0], value.table(a.data))
    else:
        out = freeze(a.data, a.page, a.who, a.commit)["marks"] if a.what == "freeze" else judge(a.data, a.page, a.ok)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
