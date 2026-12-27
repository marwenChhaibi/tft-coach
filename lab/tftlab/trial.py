"""Is the exam any good? Tried on the older open games only, before it is frozen. Nothing here is a result about the game.

    python -m tftlab.trial fakes   --exam DIR                      bots that know nothing more than averages: none may pass a kind
    python -m tftlab.trial shuffle --exam DIR --kind 1 --n 1000    what happened is mixed inside the cells of the simple table; a bot learns from
                                                                   that: at most 1 in 100 may reach the mark
    python -m tftlab.trial planted --exam DIR --kind 1 --n 20      made-up answers with a real difference of a known size: a bot that knows it
                                                                   must pass in 8 of 10
    python -m tftlab.trial rules   --exam DIR --private FILE       a plain method learns the made-up rules and names the fact
"""
from __future__ import annotations

import argparse
import collections
import json
from pathlib import Path

import numpy as np

from . import choice, exam, marking, offers, pairs

Z = ("health", "streak", "two", "pairs", "parts", "reroll")


def load(folder):
    folder = Path(folder)
    q = {k: json.loads((folder / f"{k}.json").read_text(encoding="utf-8")) for k in exam.ORDER}
    return q, json.loads((folder / "closed" / "answers.json").read_text(encoding="utf-8"))


def small_exam(q, key):
    """Everything but the shops, which are most of the size."""
    return {**q, "buys": []}, {**key, "buys": {}}


# ---------- the fakes, in the form of real answers ----------

def answers(q, rows, two, simple, *, first, pair, later, place, trust, refuse, effect, fact, buy=None, buys=None):
    """A full set of answers from tables of numbers."""
    out = {"spots": {s["q"]: {"trust": bool(trust[i]), "choice": first[i].tolist(), "place": place[i].tolist(),
                              "next": {"level": {str(n): float(v) for n, v in enumerate(later["level"][i]) if v > 0},
                                       **{k: np.sort(later[k][i]).tolist() for k in ("gold", "health")}}} for i, s in enumerate(rows)},
           "cards": {c["q"]: {"effect": list(effect(c))} for c in q["cards"]}, "checks": {c["q"]: {"refuse": bool(refuse(c))} for c in q["checks"]}}
    even = {"trust": False, "a": [.25] * 4, "b": [.25] * 4, "fact": None}
    out["pairs"] = {p["q"]: even for p in q["pairs"]}                            # pairs with an unsure choice are not marked
    out["pairs"].update({s["q"]: {"trust": True, "a": pair[0][i].tolist(), "b": pair[1][i].tolist(), "fact": fact(s)} for i, s in enumerate(two)})
    if buy is not None:
        out["buys"] = {n: {"trust": True, "buy": buy[buys["shop"] == i].tolist()} for i, n in enumerate(buys["q"])}
    return out


def fakes(q, key, simple):
    rows, (two, _), buys = marking.spots(q, key), marking.couples(q, key), marking.shops(q, key)
    rng = np.random.default_rng(choice.SEED)
    n, none, t3 = len(rows), lambda *_: None, simple["3"]
    never, always, nothing = lambda c: False, np.ones(n, bool), lambda c: [0.] * 4
    top = lambda p: np.eye(p.shape[1])[p.argmax(1)]
    rare = np.ones(n, bool)
    rare[np.argsort(simple["5"], kind="stable")[:int(.1 * n)]] = False
    table = dict(first=simple["1"]["table"], pair=simple["2"]["table"], later=t3, place=simple["4"]["table"], trust=rare, refuse=never, effect=nothing,
                 fact=none, buy=simple["1 buying"]["table"])
    small = {**table, "first": simple["1"]["small"], "pair": simple["2"]["small"], "place": simple["4"]["formula"], "buy": simple["1 buying"]["small"],
             "later": t3["small"]}
    sure = dict(first=top(table["first"]), pair=[top(p) for p in small["pair"]], later={"level": top(t3["level"]), **{k: np.repeat(t3[k][:, 1:2], 3, 1) for k in ("gold", "health")}},
                place=top(table["place"]), trust=always, refuse=never, effect=lambda c: [.5, -.5, 0, 0], fact=lambda s: s["facts"][0] if s["facts"] else None,
                buy=(table["buy"] >= .5).astype(float))

    def turned():
        """Says for every pair, at random, that one fact moves one choice by 30 points."""
        a, b = (p.copy() for p in small["pair"])
        for i in range(len(a)):
            c, d = rng.permutation(4)[:2]
            a[i], b[i] = np.full(4, .2), np.full(4, .2)
            a[i, c], a[i, d], b[i, c], b[i, d] = .45, .15, .15, .45
        return a, b
    facts = [None, *pairs.FACTS]

    def any_effect(c):
        v = rng.normal(0, .15, 4)
        return np.clip(v - v.mean(), -1, 1).tolist()
    random_ = {**small, "pair": turned(), "trust": rng.random(n) > .1, "refuse": lambda c: rng.random() < .5, "effect": any_effect,
               "fact": lambda s: facts[rng.integers(len(facts))]}
    # built to slip through: the traps are given to them right, so that only the normal spots can stop them
    told, some = (lambda c: key["checks"][c["q"]]["trap"]), rng.random(n) > .1
    turn = lambda p: np.sort(p, 1)[np.arange(n)[:, None], np.argsort(np.argsort(-p, 1), 1)]          # the likeliest choice gets the smallest chance
    spoil = lambda bot, trust: {**bot, "trust": trust, "refuse": told, "first": np.where(trust[:, None], bot["first"], turn(bot["first"]))}
    spoiled = spoil(table, some)
    quarter = {**spoiled, "first": np.where(some[:, None], table["first"], .25)}
    bent = np.zeros((n, 4))
    for i, train in marking.parts(rows, rows):
        bent[i] = marking.trees(train, [rows[j] for j in i])
    bent = {**small, "refuse": told, "trust": always, "first": bent, "later": marking.bent_later(rows, rows)}
    middle = lambda *v: sum(v) / len(v)
    mix = {**bent, **{k: middle(table[k], small[k]) for k in ("place", "buy")}, "first": middle(table["first"], small["first"], bent["first"]),
           "later": {k: middle(t3[k], t3["small"][k], bent["later"][k]) for k in ("level", "gold", "health")}}
    better = {"the small model, spoiled where it refuses": spoil(small, some), "the small model, spoiled where few are alike": spoil(small, rare),
              "small trees, spoiled where they refuse": spoil(bent, some), "all simple rivals, spoiled where they refuse": spoil(mix, some)}
    for name, v in (("the table", table), ("the small model", small), ("always sure", sure), ("random facts", random_), ("the table, spoiled where it refuses", spoiled),
                    ("the table, a quarter each where it refuses", quarter), ("small trees on the same three facts", bent), ("all simple rivals together", mix), *better.items()):
        yield name, answers(q, rows, two, simple, buys=buys, **v)


# ---------- a plain bot that learns: used on shuffled and on planted answers, never on what really happened ----------

def features(rows):
    return np.array([choice.numbers(s) + [s["parts"], s["reroll"], s["missing"]] for s in rows], float)


class Wide(marking.Formula):
    """The place from all facts."""

    @staticmethod
    def read(rows):
        return np.array([[s["level"], s["gold"], s["missing"], *(s[k] for k in Z)] for s in rows], float)


def learned_place(rows, old):
    out = np.zeros((len(rows), marking.PLACES))
    for i, train in marking.parts(rows, old):
        out[i] = Wide(train, 10.).predict([rows[j] for j in i])
    return out


def learned_choice(rows, old, strength=.03):
    out = np.zeros((len(rows), 4))
    for i, train in marking.parts(rows, old):
        out[i] = choice.Model(train, strength).predict([rows[j] for j in i])
    return out


# ---------- mixing what happened ----------

def mixed(rows, field, cell, rng):
    """The rows with `field` handed around inside each cell."""
    at = collections.defaultdict(list)
    for i, s in enumerate(rows):
        at[cell(s)].append(i)
    out = list(rows)
    for i in at.values():
        for a, b in zip(i, rng.permutation(i)):
            out[a] = {**rows[a], field: rows[b][field]}
    return out


CELL = {"choice": lambda s: (s["round"], *choice.cell(s)), "place": lambda s: (s["round"], s["level"], s["health"] // 20)}


def mixed_next(rows, rng):
    """The change until the next round is handed around, so that a poor spot does not become a rich one."""
    def change(s):
        n = s["next"]
        return n if not isinstance(n, dict) else {**n, "health": n["health"] - s["health"], **({} if n["out"] else {"gold": n["gold"] - s["gold"]})}
    new = mixed([{**s, "next": change(s)} for s in rows], "next", lambda s: (s["round"], s["level"], s["gold"] // 10, s["health"] // 20), rng)
    for i, s in enumerate(new):
        n = s["next"]
        if isinstance(n, dict):
            new[i] = {**s, "next": {"out": True, "health": 0} if n["out"] else
                      {"out": False, "level": n["level"], "gold": max(0, n["gold"] + s["gold"]), "health": max(1, n["health"] + s["health"])}}
    return new


def _sides(two, chosen):
    """The pairs with these choices, and their spots one after the other."""
    two = [{**s, **{k: {**s[k], "choice": chosen[s["qs"][n]]} for n, k in enumerate("ab")}} for s in two]
    return two, [{**s[k], "round": s["round"], "leave": s["leave"]} for s in two for k in "ab"]


def couples(q, key):
    return [{**s, "qs": (key["pairs"][s["q"]]["a"], key["pairs"][s["q"]]["b"])} for s in marking.couples(q, key)[0]]


def _brief(r):
    keep = {k: v for k, v in r.items() if k in ("table", "small", "formula", "average", "right", "size", "claims among twins", "pairs", "inside", "games")}
    return {"answer": "pass" if all(r["checks"].values()) else "fail", "checks": r["checks"], **keep}


def one(kind, rows, two, settings, redraw, bot=None):
    """One made-up exam of one kind: the rivals learn from these answers, and so does the plain bot when none is given."""
    if kind == "1":
        return marking.kind1(learned_choice(rows, rows) if bot is None else bot, marking.usual(rows, rows, settings), rows, redraw)
    if kind == "2":
        two, sides = _sides(two, {s["q"]: s["choice"] for s in rows})
        p = learned_choice(sides, rows) if bot is None else bot
        small = marking.usual(sides, rows, settings)["small"]
        return marking.kind2(p[::2], p[1::2], (small[::2], small[1::2]), two, redraw)
    if kind == "3":
        return marking.kind3(marking.simple_later(rows, rows, features) if bot is None else bot, {**marking.later(rows, rows), "small": marking.simple_later(rows, rows)}, rows, redraw)
    return marking.kind4(learned_place(rows, rows) if bot is None else bot, marking.ends(rows, rows), rows, redraw)


def one_buying(rows, new, truth=None):
    """The same for the shops. Settings of the rivals: the middle ones."""
    now, v = {**rows, "y": new}, sorted(set(rows["leave"]))
    simple = marking.bought(now, now, {k: (30, 150) for k in v})
    if truth is None:
        truth, mine = np.zeros(len(new)), np.array([k[0] for k in rows["leave"]])[rows["shop"]]
        for k in v:
            here, train = (offers.cut(marking._plain(now), w) for w in (mine == k[0], mine != k[0]))
            truth[mine == k[0]] = offers.Model(train, 150).predict(here)
    return _brief(marking.kind1_buying(truth, simple, now, marking.Redraw(rows["player"].tolist())))


def shuffle_buying(q, key, n, first=0):
    """Bought or not, handed around inside the cells of the table: stage, cost and copies held."""
    rows = marking.shops(q, key)
    cell = np.unique(rows["x"][:, :3], axis=0, return_inverse=True)[1].ravel()
    order = np.argsort(cell, kind="stable")
    for t in range(first, first + n):
        rng = np.random.default_rng([choice.SEED, t])
        new = np.empty_like(rows["y"])
        new[order] = rows["y"][np.lexsort((rng.random(len(cell)), cell))]
        yield one_buying(rows, new)


def planted_buying(q, key, size, n, first=0):
    rows = marking.shops(q, key)
    base = np.clip(marking.bought(rows, rows, {k: (30, 150) for k in set(rows["leave"])})["small"], .001, .999)
    x = rows["x"][:, 5:]
    x = (x - x.mean(0)) / np.where(x.std(0) > 0, x.std(0), 1)
    for t in range(first, first + n):
        rng = np.random.default_rng([choice.SEED, 7, t])
        p = 1 / (1 + np.exp(-(np.log(base / (1 - base)) + x @ rng.normal(0, size, x.shape[1]))))
        new = rng.random(len(p)) < p
        yield one_buying(rows, new, p), one_buying(rows, new)


def refusing(q, key, size, n, first=0, knows=True):
    """Kind 5b alone. In 15% of the spots, those with the most of some mix of facts, the players choose anything. The bot refuses these when it
    `knows`; else it refuses as many at random. The traps are answered right, they are not what is tried here."""
    rows, _, fixed, redraw = ready(q, key, "1")
    base, x = marking.usual(rows, rows, fixed)["small"], standard(rows)
    y = {k: v["trap"] for k, v in key["checks"].items()}
    for t in range(first, first + n):
        rng = np.random.default_rng([choice.SEED, 7, t])
        _, p = plant(rows, "1", size, rng, base)
        mix = x @ rng.normal(0, 1, x.shape[1])
        odd = mix >= np.quantile(mix, .85)
        said = _draw(np.where(odd[:, None], .25, p), rng)
        new = [{**s, "choice": choice.CHOICES[c]} for s, c in zip(rows, said)]
        no = odd if knows else rng.permutation(odd)
        simple = marking.usual(new, new, fixed)
        r = marking.kind5(y, key["checks"], ~no, p, simple["table"], simple["small"], marking.similar(new, new), new, redraw)
        yield {"answer": r["answer"], **{k: r[k] for k in ("checks", "refused", "gap", "rule")}}


def ready(q, key, kind):
    """What does not change between the tries. The settings of the rivals are fixed: picking them each time is most of the work."""
    rows, two = marking.spots(q, key), couples(q, key)
    fixed = collections.defaultdict(lambda: (4, .1))
    redraw = marking.Redraw([s["player"] for s in rows]) if kind != "2" else marking.Redraw([s["a"]["player"] for s in two], [s["b"]["player"] for s in two])
    return rows, two, fixed, redraw


def shuffle(q, key, kind, n, first=0):
    rows, two, fixed, redraw = ready(q, key, kind)
    for t in range(first, first + n):
        rng = np.random.default_rng([choice.SEED, t])
        new = mixed(rows, "choice", CELL["choice"], rng) if kind in "12" else mixed_next(rows, rng) if kind == "3" else mixed(rows, "place", CELL["place"], rng)
        yield _brief(one(kind, new, two, fixed, redraw))


# ---------- planted answers: a bot that knows the truth ----------

def standard(rows):
    """The six facts, each on the same scale inside its round."""
    x, r = np.array([[s[k] for k in Z] for s in rows], float), np.array([s["round"] for s in rows])
    for k in set(r.tolist()):
        v = x[r == k]
        x[r == k] = (v - v.mean(0)) / np.where(v.std(0) > 0, v.std(0), 1)
    return x


def _draw(p, rng):
    return (np.cumsum(p, 1) < rng.random(len(p))[:, None]).sum(1).clip(0, p.shape[1] - 1)


def plant(rows, kind, size, rng, base):
    """(rows with made-up answers, the true chances). Two games of the same player have nothing more in common than the facts."""
    x = standard(rows)
    r = np.array([pairs.ROUNDS.index(s["round"]) // 2 for s in rows])
    if kind in "12":
        w = rng.normal(0, size, (3, len(Z), 4))
        p = np.log(np.clip(base, 1e-3, None)) + np.einsum("ij,ijk->ik", x, w[r])
        p = np.exp(p - p.max(1, keepdims=True))
        p /= p.sum(1, keepdims=True)
        return [{**s, "choice": choice.CHOICES[c]} for s, c in zip(rows, _draw(p, rng))], p
    if kind == "4":
        w = rng.normal(0, size, len(Z))
        up = np.clip(np.cumsum(base, 1)[:, :-1], 1e-4, 1 - 1e-4)
        up = 1 / (1 + np.exp(-(np.log(up / (1 - up)) + (x @ w)[:, None])))
        p = np.diff(np.c_[np.zeros(len(x)), up, np.ones(len(x))], axis=1)
        return [{**s, "place": int(c) + 1} for s, c in zip(rows, _draw(p, rng))], p
    raise ValueError(kind)


def plant_next(rows, size, rng):
    """Next round: level by the table with a push. Gold and health: the real changes of that round, with the large or the small ones made more likely
    by the facts. So no health is lost as often as in real games, which decides how many values equal the high one."""
    x = standard(rows)
    base = marking.later(rows, rows)
    p = np.log(np.clip(base["level"], 1e-6, None)) + (x @ rng.normal(0, size, len(Z)))[:, None] * np.arange(marking.LEVELS)
    p = np.exp(p - p.max(1, keepdims=True))
    p /= p.sum(1, keepdims=True)
    said, real, at = {"level": p}, {"level": _draw(p, rng)}, np.array([s["round"] for s in rows])
    for k in ("gold", "health"):
        push, now = x @ rng.normal(0, size, len(Z)), np.array([s[k] for s in rows], float)
        said[k], real[k] = np.zeros((len(rows), 3)), np.zeros(len(rows), int)
        for r in sorted(set(at.tolist())):
            here = np.flatnonzero(at == r)
            change, often = np.unique([s["next"][k] - s[k] for s in marking.known([rows[i] for i in here], k == "health")], return_counts=True)
            z = (change - np.average(change, weights=often)) / max(np.sqrt(np.cov(change, fweights=often)), 1e-9)
            c = np.log(often) + push[here, None] * z
            c = np.exp(c - c.max(1, keepdims=True))
            c /= c.sum(1, keepdims=True)
            points = change[(np.cumsum(c, 1)[:, None] < marking.POINTS[None, :, None] - 1e-9).sum(2)]
            said[k][here], real[k][here] = np.maximum(0, now[here, None] + points), np.maximum(0, now[here] + change[_draw(c, rng)])
    new = [{**s, "next": {"out": True, "health": 0} if real["health"][i] == 0 else
            {"out": False, **{k: int(real[k][i]) for k in ("level", "gold", "health")}}} if isinstance(s["next"], dict) else s for i, s in enumerate(rows)]
    return new, said


def planted(q, key, kind, size, n, first=0):
    """How often a bot that knows the made-up truth passes, and how often the plain learner does."""
    rows, two, fixed, redraw = ready(q, key, kind)
    base = marking.usual(rows, rows, fixed)["small"] if kind in "12" else marking.ends(rows, rows)["formula"] if kind == "4" else None
    for t in range(first, first + n):
        rng = np.random.default_rng([choice.SEED, 7, t])
        new, truth = plant_next(rows, size, rng) if kind == "3" else plant(rows, kind, size, rng, base)
        if kind == "2":
            at = {s["q"]: i for i, s in enumerate(rows)}
            truth = truth[[at[v] for s in two for v in s["qs"]]]
        yield _brief(one(kind, new, two, fixed, redraw, truth)), _brief(one(kind, new, two, fixed, redraw))


# ---------- the made-up rules ----------

def rules(q, key, secret):
    """A plain method: small trees learn the made-up choices; the named fact is the one whose swap moves the chances most, if by 20 points."""
    from sklearn.ensemble import HistGradientBoostingClassifier
    rows, two = marking.spots(q, key), couples(q, key)
    names = ("level", "gold", "missing") + Z
    read = lambda v: np.array([[s[k] for k in names] for s in v], float)
    for number, rule in enumerate(secret.RULES):
        new, facts = marking.made_up(rows, rule, secret.SURE, seed=number), [None] * len(two)
        for i, train in marking.parts([{"round": s["round"], "leave": s["leave"]} for s in two], new):
            if not train:
                continue
            fit = HistGradientBoostingClassifier(max_iter=60, max_leaf_nodes=6, min_samples_leaf=20, random_state=choice.SEED).fit(read(train), [s["choice"] for s in train])
            a, b = (read([two[j][k] for j in i]) for k in "ab")
            move = np.zeros((len(i), len(names)))
            pa, pb = fit.predict_proba(a), fit.predict_proba(b)
            for n in range(3, len(names)):
                x, y = a.copy(), b.copy()
                x[:, n], y[:, n] = b[:, n], a[:, n]
                move[:, n] = (np.abs(fit.predict_proba(x) - pa).max(1) + np.abs(fit.predict_proba(y) - pb).max(1)) / 2
            for j, m in zip(i, move):
                facts[j] = names[int(m.argmax())] if m.max() >= marking.CLAIM else None
        random_ = np.random.default_rng(number).choice([None, *pairs.FACTS], len(two))
        trivial = [s["facts"][0] if s["facts"] else None for s in two]
        yield {"set": number + 1, "plain method": marking.named(facts, two, rule), "random": marking.named(random_, two, rule),
               "always the clear fact": marking.named(trivial, two, rule), "always none": marking.named([None] * len(two), two, rule)}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=("fakes", "shuffle", "planted", "rules"))
    ap.add_argument("--exam", required=True)
    ap.add_argument("--private")
    ap.add_argument("--kind", default="1", choices=("1", "2", "3", "4", "5", "buying"))
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--first", type=int, default=0)
    ap.add_argument("--size", type=float, default=.3)
    a = ap.parse_args()
    q, key = load(a.exam)
    if a.what == "fakes":
        simple = marking.rivals(q, key, q, key)
        for name, v in fakes(q, key, simple):
            for f in exam.ORDER:
                for x in q[f]:
                    marking.valid(f, x, v[f][x["q"]])
            print(json.dumps({name: marking.mark(q, key, v, simple, False)}), flush=True)
    elif a.what == "rules":
        for v in rules(q, key, exam.private(a.private)):
            print(json.dumps(v), flush=True)
    elif a.what == "shuffle":
        got = list(shuffle_buying(q, key, a.n, a.first) if a.kind == "buying" else refusing(*small_exam(q, key), a.size, a.n, a.first, False) if a.kind == "5"
                   else shuffle(*small_exam(q, key), a.kind, a.n, a.first))
        near = {k: sum(r["checks"][k] for r in got) for k in got[0]["checks"]}
        best = max((r[k]["gain"] for r in got for k in ("table", "average") if k in r), default=None)
        print(json.dumps({"kind": a.kind, "shuffles": len(got), "first": a.first, "passed": sum(r["answer"] == "pass" for r in got), "each check": near, "best gain": best, "example": got[0]}))
    else:
        got = list(planted_buying(q, key, a.size, a.n, a.first) if a.kind == "buying" else ((r, r) for r in refusing(*small_exam(q, key), a.size, a.n, a.first)) if a.kind == "5"
                   else planted(*small_exam(q, key), a.kind, a.size, a.n, a.first))
        print(json.dumps({"kind": a.kind, "size": a.size, "tries": len(got), "knows the truth": sum(g[0]["answer"] == "pass" for g in got),
                          "plain learner": sum(g[1]["answer"] == "pass" for g in got), "example": got[0],
                          "each check": {k: sum(g[0]["checks"][k] for g in got) for k in got[0][0]["checks"]}}))


if __name__ == "__main__":
    main()
