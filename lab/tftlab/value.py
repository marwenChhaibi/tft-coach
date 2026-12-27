"""How good is this spot? The chance of each final place from the spot at the start of a round, against health and level alone.

    python -m tftlab.value count  [--data /data]                 (how many games, what is left out, fingerprints; no score)
    python -m tftlab.value sample [--data /data] --out FILE      (random spots for a second reader; no place, no score)
    python -m tftlab.value freeze [--data /data] --page FILE --who NAME --commit ID    (after the page is committed)
    python -m tftlab.value judge  [--data /data] --page FILE --ok TEXT    (all six rounds, once, ever; TEXT: who allowed it, when)

The rules are in docs/tests/value-of-a-spot.md. It says how such spots usually ended, never that a choice gains places.
The spot is read by `choice.py`, the file frozen for the 4-2 test. `spot(game, round)` is all an input may see; only `spots`
reads the final place. No unit, trait or comp name is an input.
Three facts are not taken from `choice.py`, because a second reader found them off against the original recordings:
health is the one the round starts with, gold does not add the win a second time and has the streak gold after monsters, and units without a price make no pair.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import random
import time
from pathlib import Path
from unittest import mock

import numpy as np

from . import choice, choices, costs, fights, holders, lock, season, shop

ROUNDS = {k: {**choices.ROUNDS, "4-2": "4-1"}[k] for k in ("3-2", "3-5", "4-1", "4-2", "4-5", "5-1")}   # the recorded round before
SPOTS, PLAYERS = 500, 30                                    # what a round needs to be judged
RARE, RARE_PLAYERS = 50, 20                                 # what each place needs there
LIKE, LIKE_PLAYERS, OPEN = 30, 10, 7                        # fewer training games at this level, or a run this long: "I don't know"
STRENGTHS = choice.STRENGTHS
HELD, BANDS, OFF, BAND_SPOTS, SPREAD_OFF = .80, 5, .10, 100, .05
GAIN, BUSIEST = choice.GAIN, choice.BUSIEST
LATE = ("4-2", "4-5", "5-1")                                # all three fail: C1 stops
HANDED = ("UniqueItem", "Heavenscale19_")                   # a trait hands these out

BASE = ("health", "health squared", "level", "ahead")
PARTS = {"gold and experience": ("missing", "gold", "gold above 50"), "streak": ("wins in a row", "losses in a row"),
         "board and stars": ("board value", "units over level", "two-stars", "three-stars"),
         "items": ("finished items", "loose components"), "pairs": ("pairs",)}
FULL = BASE + tuple(c for part in PARTS.values() for c in part)


# ---------- one game -> one spot ----------

def value(units, price):
    """Gold in these units, three copies to a star, or None when a price is not known."""
    if any(u[0] not in price for u in units):
        return None
    return sum(price[u[0]] * 3 ** (u[1] - 1) for u in units)


def items(units):
    return sum(not any(h in i for h in HANDED) for u in units for i in holders.finished(u[2]))


def spot(game, round_, price):
    """The facts as the player finds them when the round begins, or a reason why they are not known."""
    with mock.patch.multiple(choice, ROUND=round_, LAST=ROUNDS[round_]):
        rounds = choice.before(game)
        x = choice.inputs(rounds)
    if isinstance(x, str):
        return x if round_ == choice.ROUND else choices.named(x, round_)    # the frozen reader already speaks of 4-2
    last = rounds[-1]
    health = next((r["hp0"] for r in game["rounds"] if r["r"] == round_), None)     # known before the choice; the only thing read there
    if x["health"] <= 0 or health is not None and health <= 0:
        return "already out"
    if health is None:
        return "no health at the start of the round"
    others = [hp for hp, _ in last["others"] if hp is not None]
    if not others:
        return "no other player's health"
    units = [u for u in last["me"] if u[0] not in costs.NOT_UNITS]
    if 2 * len(units) < last["lvl"]:
        return "board not fully recorded"
    worth = value(last["me"], price)
    if worth is None:
        return "a unit without a known price"
    if last["spare"] is None:
        return "no item bench"
    gold = last["gold"] + shop.income(last["gold"], x["streak"])     # the win is in the recorded gold; a streak pays after monsters too
    copies = collections.Counter(season.form(u[0]) for u in last["me"] + last["bench"] if u[1] == 1 and price.get(u[0]) != 0)
    return {"health": health, "health squared": health ** 2, "level": x["level"], "ahead": sum(h > health for h in others) / len(others),
            "missing": x["missing"], "gold": gold, "gold above 50": max(0, gold - 50),
            "wins in a row": max(0, x["streak"]), "losses in a row": max(0, -x["streak"]),
            "board value": worth, "units over level": len(units) - last["lvl"], "two-stars": x["two"],
            "three-stars": sum(u[1] >= 3 for u in last["me"] + last["bench"]), "finished items": items(last["me"]),
            "loose components": sum(n for name, n in last["spare"] if "Component" in name), "pairs": sum(n == 2 for n in copies.values())}


def spots(games_, round_, price):
    """-> (the spots to use, {reason: how many games are left out})"""
    good, out = [], collections.Counter()
    for g in games_:
        x = spot(g, round_, price)
        if isinstance(x, str):
            out[x] += 1
        else:
            good.append(dict(x, id=g["id"], player=g["player"], place=g["place"]))
    return good, dict(out)


def short(rows):
    """Why this round cannot be judged yet, or nothing."""
    players = lambda some: len({s["player"] for s in some})
    out = []
    if len(rows) < SPOTS or players(rows) < PLAYERS:
        out.append(f"{len(rows)} spots from {players(rows)} players, {SPOTS} from {PLAYERS} needed")
    for k in range(1, 9):
        some = [s for s in rows if s["place"] == k]
        if len(some) < RARE or players(some) < RARE_PLAYERS:
            out.append(f"place {k}: {len(some)} games from {players(some)} players, {RARE} from {RARE_PLAYERS} needed")
    return out


# ---------- the predictor ----------

def places(rows):
    return np.array([s["place"] for s in rows]) - 1


def weights(rows, train):
    """How much each spot counts: a place that is rare among the training players counts more, so that all eight count alike."""
    n = np.bincount(places(train), minlength=8)
    return (len(train) / (8 * np.maximum(n, 1)))[places(rows)]


def _sig(x):
    return 1 / (1 + np.exp(-np.clip(x, -500, 500)))


def _error(par, x, y, w, strength):
    """Minus the weighted log chance of the real places plus the pull to zero, and its slope."""
    k = x.shape[1]
    b, gaps = par[:k], np.exp(np.clip(par[k + 1:], -20, 20))
    cuts = np.concatenate([[-np.inf], par[k] + np.concatenate([[0], np.cumsum(gaps)]), [np.inf]])
    e = x @ b
    hi, lo = cuts[y + 1] - e, cuts[y] - e
    near = np.where((y == 0) | (y == 7), 0, np.exp(-np.where((y == 0) | (y == 7), 1, cuts[y + 1] - cuts[y])))
    room = np.maximum(1 - near, 1e-12)
    log = -np.logaddexp(0, -hi) - np.logaddexp(0, lo) + np.log(room)        # log(F(hi) - F(lo)) without losing digits
    dhi, dlo = _sig(-hi) + near / room, -_sig(lo) - near / room
    dcut = np.bincount(y, w * dhi, 8)[:7] + np.bincount(y, w * dlo, 8)[1:]   # the slope for each of the seven lines
    after = np.cumsum(dcut[::-1])[::-1]
    slope = np.concatenate([-(x.T @ (w * (dhi + dlo))), [after[0]], after[1:] * gaps])
    slope = -slope
    slope[:k] += b / strength
    return -(w * log).sum() + (b @ b) / (2 * strength), slope


class Ordered:
    """Seven lines between the eight places and one weight for each fact."""

    def __init__(self, rows, strength, facts):
        from scipy.optimize import minimize
        self.facts = facts
        x, y, w = self.read(rows), places(rows), weights(rows, rows)
        self.mean, self.sd = x.mean(0), np.where(x.std(0) > 0, x.std(0), 1)
        k = len(facts)
        start = np.concatenate([np.zeros(k), [np.log(1 / 7)], np.log(np.diff(np.log(np.arange(1, 8) / np.arange(7, 0, -1))))])
        fit = minimize(_error, start, ((x - self.mean) / self.sd, y, w, strength), "L-BFGS-B", True, options={"maxiter": 2000, "maxfun": 5000})
        if not fit.success:
            raise ArithmeticError(f"the fit did not settle: {fit.message}")
        self.b, self.cuts = fit.x[:k], fit.x[k] + np.concatenate([[0], np.cumsum(np.exp(np.clip(fit.x[k + 1:], -20, 20)))])

    def read(self, rows):
        return np.array([[s[f] for f in self.facts] for s in rows], float)

    def predict(self, rows):
        e = ((self.read(rows) - self.mean) / self.sd) @ self.b
        upto = _sig(self.cuts[None] - e[:, None])
        return np.diff(np.column_stack([np.zeros(len(rows)), upto, np.ones(len(rows))]), axis=1)


def rps(p, rows):
    """For each line "in the top k", k 1 to 7: the squared distance between the chance and what happened. Averaged."""
    real = places(rows)[:, None] <= np.arange(7)
    return ((np.cumsum(p, 1)[:, :7] - real) ** 2).mean(1)


def unseen(make, rows, n):
    """(chances, weight) of every spot, from a predictor that saw no game of its player."""
    who = choice.groups([s["player"] for s in rows], n)
    p, w = np.zeros((len(rows), 8)), np.zeros(len(rows))
    for k in range(n):
        test = [i for i, s in enumerate(rows) if who[s["player"]] == k]
        if test:
            train = [s for s in rows if who[s["player"]] != k]
            p[test], w[test] = make(train).predict([rows[i] for i in test]), weights([rows[i] for i in test], train)
    return p, w


def pick(rows, facts):
    """The strength with the smallest error among the training players alone."""
    def error(v):
        p, w = unseen(lambda r: Ordered(r, v, facts), rows, choice.INNER)
        return float((w * rps(p, rows)).sum() / w.sum())
    return min(STRENGTHS, key=error)


def chances(rows, facts):
    return unseen(lambda r: Ordered(r, pick(r, facts), facts), rows, choice.GROUPS)


# ---------- the pass mark ----------

def run(p):
    """(first place, how many places, chance held) of the shortest run of places that holds 80%; among equals the fullest."""
    best = None
    for n in range(1, 9):
        held = [float(p[a:a + n].sum()) for a in range(9 - n)]
        a = int(np.argmax(held))
        if held[a] >= HELD - 1e-9:
            best = a + 1, n, held[a]
            break
    return best


def honest(p, w, rows):
    """The two checks of the stated chances: the top four in bands of 20 points, and the 80% runs."""
    y = places(rows)
    said, real = p[:, :4].sum(1), y < 4
    k = np.minimum((said * BANDS + 1e-9).astype(int), BANDS - 1)
    bands = [{"from": b / BANDS, "spots": int((k == b).sum()), "said": float(np.average(said[k == b], weights=w[k == b])),
              "real": float(np.average(real[k == b], weights=w[k == b]))} for b in range(BANDS) if (k == b).any()]
    runs = [run(q) for q in p]
    inside = [a - 1 <= v < a - 1 + n for (a, n, _), v in zip(runs, y)]
    return bands, {"said": float(np.average([r[2] for r in runs], weights=w)), "real": float(np.average(inside, weights=w)),
                   "places in a run": dict(sorted(collections.Counter(r[1] for r in runs).items()))}


def unsure(p, rows):
    """The spots for which the bot would say "I don't know": too few training games at this level, or a run of seven places or more."""
    who = choice.groups([s["player"] for s in rows], choice.GROUPS)
    out = []
    for q, s in zip(p, rows):
        like = [t["player"] for t in rows if t["level"] == s["level"] and who[t["player"]] != who[s["player"]]]
        out.append("few" if len(like) < LIKE or len(set(like)) < LIKE_PLAYERS else "open" if run(q)[1] >= OPEN else "")
    return out


def score(rows):
    y, players = places(rows), [s["player"] for s in rows]
    (m, w), (b, _) = chances(rows, FULL), chances(rows, BASE)
    lm, lb, lf = (w * rps(p, rows) for p in (m, b, np.full((len(rows), 8), 1 / 8)))
    order = choice.groups(players, 1)                                # busiest first, ties as in the groups
    few = [s for s in rows if s["player"] not in set(list(order)[:BUSIEST])]
    (m2, w2), (b2, _) = chances(few, FULL), chances(few, BASE)       # learned again without them
    right = [float(np.average((p[:, :4].sum(1) >= .5) == (y < 4), weights=w)) for p in (m, b)]
    bands, runs = honest(m, w, rows)
    big = [k for k in bands if k["spots"] >= BAND_SPOTS]
    out = {"spots": len(rows), "players": len(set(players)), "error": {k: float(v.sum() / w.sum()) for k, v in (("full", lm), ("baseline", lb), ("floor", lf))},
           "gain": choice.gain(lm, lb), "range": choice.spread(lm, lb, players), "over the floor": [choice.gain(lm, lf), choice.spread(lm, lf, players)],
           "baseline over the floor": [choice.gain(lb, lf), choice.spread(lb, lf, players)], "top four right": right,
           "few": {"spots": len(few), "gain": choice.gain(w2 * rps(m2, few), w2 * rps(b2, few))}, "top four bands": bands, "80% runs": runs}
    out["parts"] = {"error at least 5% lower": out["gain"] >= GAIN, "range above zero": out["range"][0] > 0, "better than the floor": out["over the floor"][1][0] > 0,
                    "top four right as often": right[0] >= right[1], "without the five busiest": out["few"]["gain"] > 0,
                    "chances hold": bool(big) and all(abs(k["said"] - k["real"]) <= OFF for k in big) and abs(runs["said"] - runs["real"]) <= SPREAD_OFF}
    out["passed"] = all(out["parts"].values())
    out["the bot may say"] = "the spread of places" if out["passed"] else "the spread from health and level alone" if out["baseline over the floor"][1][0] > 0 else "I don't know"
    log = lambda p: -np.log(np.clip(p[np.arange(len(y)), y], 1e-12, None))
    out["shown, not judged"] = {
        "log loss": [float(np.average(log(p), weights=w)) for p in (m, b)], "error, places not weighted": [float(rps(p, rows).mean()) for p in (m, b)],
        "I don't know": dict(collections.Counter(filter(None, unsure(m, rows)))),
        "one part added to the baseline": {k: choice.gain(w * rps(chances(rows, BASE + part)[0], rows), lb) for k, part in PARTS.items()}}
    return out


# ---------- counts, sample, freeze, judge ----------

def listed(data_dir):
    ids, sha = choice.listed(data_dir)
    return choice.games(data_dir, set(ids)), sha


def table(data_dir):
    return costs.prices(costs.load(data_dir))


def contents(games_, price):
    """A fingerprint of every round's spots, the final places in it."""
    return {r: hashlib.sha256(json.dumps(spots(games_, r, price)[0], sort_keys=True).encode()).hexdigest() for r in ROUNDS}


def count(games_, price):
    """Facts and places are counted apart, never against each other."""
    out = {}
    for r in ROUNDS:
        rows, left = spots(games_, r, price)
        busiest = {p for p, _ in collections.Counter(s["player"] for s in rows).most_common(BUSIEST)}
        out[r] = {"used": len(rows), "players": len({s["player"] for s in rows}), "left out": left, "without the five busiest": sum(s["player"] not in busiest for s in rows),
                  "places": {k: [sum(s["place"] == k for s in rows), len({s["player"] for s in rows if s["place"] == k})] for k in range(1, 9)},
                  "middle half": {f: [float(v) for v in np.percentile([s[f] for s in rows], [25, 50, 75])] for f in FULL} if rows else {},
                  "levels": dict(sorted(collections.Counter(s["level"] for s in rows).items())), "cannot be judged": short(rows)}
    return {**out, "fingerprints": contents(games_, price)}


def sample(data_dir, games_, price, n=200):
    """Random spots for a reader who opens the original files. Without the place."""
    have = [g for g in games_ if fights.raw_path(data_dir, g["id"]).exists()]
    pairs = [(g, r) for g in have for r in ROUNDS if not isinstance(spot(g, r, price), str)]
    return [{"id": g["id"], "round": r, "before": ROUNDS[r], "facts": spot(g, r, price)} for g, r in random.Random(choice.SEED).sample(pairs, min(n, len(pairs)))]


def marks(page):
    """What must not change between freezing and judging."""
    return {**choices.marks(page), **{Path(m).name: choice._sha(m) for m in (__file__, holders.__file__, fights.metatft.__file__)}}


def folder(data_dir):
    return Path(data_dir) / "lab" / "value"


def same_spots(games_, page, price):
    """Each round's fingerprint must stand in the page, on the line of its own round."""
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
    games_, sha = listed(data_dir)
    if sha not in Path(page).read_text(encoding="utf-8"):
        raise lock.Locked("the page does not name this list of games")
    out = {"at": now(), "who": who, "commit": commit, "marks": marks(page), "games": sha, "spots": same_spots(games_, page, table(data_dir))}
    folder(data_dir).mkdir(parents=True, exist_ok=True)
    with open(folder(data_dir) / "frozen.json", "x", encoding="utf-8") as f:       # never a second time
        json.dump(out, f)
    return out


def judge(data_dir, page, ok, now=time.time):
    """All six rounds, each learned and judged alone, together, once."""
    if not ok.strip():
        raise lock.Locked("judging needs the written OK: who gave it and when")
    try:
        kept = json.loads((folder(data_dir) / "frozen.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise lock.Locked("nothing is frozen yet") from None
    if kept["marks"] != marks(page):
        raise lock.Locked("the page or the code is not the frozen one")
    choices.same_code(data_dir)
    games_, sha = listed(data_dir)
    if sha != kept["games"]:
        raise lock.Locked("the list of games is not the frozen one")
    price = table(data_dir)
    if same_spots(games_, page, price) != kept["spots"]:
        raise lock.Locked("the spots are not the frozen ones")
    (folder(data_dir) / "result").mkdir()                                           # taken before the first score: one run
    out = {"at": now(), "ok": ok, "commit": kept["commit"], "tried": f"{len(ROUNDS)} rounds were tried", "rounds": {}}
    for r in ROUNDS:
        rows, _ = spots(games_, r, price)
        why = short(rows)
        got = {"answer": "can't say yet", "why": why, "spots": len(rows)} if why else score(rows)
        out["rounds"][r] = got if why else {"answer": "trial pass" if got["passed"] else "fail", **got}
    out["C1 stops"] = all(out["rounds"][r]["answer"] == "fail" for r in LATE)
    (folder(data_dir) / "result" / "result.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=("count", "sample", "freeze", "judge"))
    ap.add_argument("--data", default="/data")
    for name in ("page", "out"):
        ap.add_argument(f"--{name}")
    for name in ("who", "commit", "ok"):
        ap.add_argument(f"--{name}", default="")
    a = ap.parse_args()
    if a.what in ("count", "sample"):
        games_, _ = listed(a.data)
        if a.what == "count":
            out = count(games_, table(a.data))
        else:
            rows = sample(a.data, games_, table(a.data))
            Path(a.out).write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
            out = {"spots": len(rows), "games": len({r["id"] for r in rows})}
    else:
        out = freeze(a.data, a.page, a.who, a.commit)["marks"] if a.what == "freeze" else judge(a.data, a.page, a.ok)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
