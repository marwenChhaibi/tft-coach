"""Stage 1: the two models, learned from older games and judged on later ones.

    python -m tftlab.stage1 [--data /data]        (no network; writes data/lab/stage1/)

It reads open games only (`lock.games`), Set 19, never the locked 20%. The pass marks below are those of the plan
(section 9) and stood here before the first run. Every run writes a line to runs.jsonl before it starts and one with the
results after, so nobody can look twice unseen.

FIGHT EXPLAINER (`strength.py`): the chance to win from both boards. Two versions, always both: `results` learns from who
won, `taught` also from MetaTFT's own win chance. Each passes on its own when, on later games,
  - its AUC beats board cost by GAIN, and the range of that difference lies above zero, over games and over players;
  - of the fights where it states about 70% for one side (65% to 75%), that side wins 65% to 75%, over at least MIN_SAID;
  - the same model learned from shuffled results (and shuffled MetaTFT numbers) knows nothing: mean AUC 0.48 to 0.52.
PLACE MODEL: the expected final place from round, health, level, gold, board score and streak. It passes when its squared
error on later games is lower than that of the same model with round, health and level only, range above zero both ways.
A model that fails is `off`: then the card shows board cost and MetaTFT's number only.

Choices made here, before the first run:
  - Later games are the newest TEST of the open games of both stores together. Games that ended within GAP before them are
    left out, so one lobby recorded by two players cannot be on both sides. A fight in two recordings counts once.
  - Uncertain and older-patch games teach only what carries over (costs, stars, items, traits), not units by name. The plan
    asks this for changed units; here it is all units, which needs no list of changes.
  - A fight MetaTFT did not judge often has no known traits: both sides then go without, so no board looks weak for it.
  - The players record their own good games more often: 36% of the challenger places are 1st or 2nd. The place model weighs
    each spot by how rare its place is in its store, learned from the older games, so every place counts alike.
  - The board score of an older game comes from a model that never saw that lobby, not even through another recording.
  - A round's gold is mostly recorded AFTER its fight and then holds the 1 gold for winning: it tells the result. Not always,
    so taking 1 off would tell it too. The place model reads the gold recorded in the round before, known before the fight.
  - Both place models have a curve per round. Without that, gold and board score win only by telling 4-1 from 4-6.
  - A unit without a known price stops the run. Games that mix in units of another set (10 of 1,109) are left out.
  - The settings of `Strength` come from the first trial, which split by game on part of these recordings. The later games
    are not perfectly new to it. The locked 20% is.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import re
import time
from pathlib import Path

import numpy as np
from sklearn.linear_model import Ridge

from . import costs, lock, patches
from .strength import Strength, fights_of, measure, stage_of

TEST, GAP = 0.25, 3600
GAIN = 0.05
SAID, HELD, MIN_SAID = (0.65, 0.75), (0.65, 0.75), 200
NOTHING = (0.48, 0.52)
SHUFFLES, DRAWS, FOLDS, SEED = 20, 1000, 5, 41
SHARES, REPEATS = (1 / 8, 1 / 4, 1 / 2, 1), 5
STAGES = (2, 3, 4, 5, 6)               # 6 stands for 6 and later
SPOT = ("hp", "lvl", "n", "gold", "score", "streak")
BASE = ("hp", "lvl", "n")              # n: the number of the round, for the late rounds that share a curve
MIN_ROUND = 200                        # a round with fewer older spots shares the late curve
WIDE = 0.8                             # the range shown with an expected place


# ---------- data ----------

def load(data_dir):
    out = []
    for store in ("mine", "challengers"):
        out += [dict(g, store=store) for g in lock.games(data_dir, store) if patches.set_number(g["set"]) == patches.SET]
    return [g for g in out if not mixed(g)]


def mixed(g):
    """Does the game show units of another set? Their names carry its number: DA_18_Ahri, DA_Taric18."""
    sets = {int(n) for r in g["rounds"] for u in r["me"] + r["op"] for n in re.findall(r"(\d\d)(?=_|$)", u[0])}
    return bool(sets - {patches.SET})


def priced(games, cost):
    """The full price list. Stops when a unit has no price: counted as 0 it would make board cost easy to beat."""
    full = costs.prices(cost)
    lost = sorted({u[0] for g in games for r in g["rounds"] for u in r["me"] + r["op"]} - set(full))
    if lost:
        raise ValueError(f"no price for {len(lost)} units: {', '.join(lost[:10])}")
    return full


def split(games):
    """(older, later). The newest TEST of the games is later; games just before them are in neither part."""
    games = sorted(games, key=lambda g: (g["ended"], g["id"]))
    later = games[len(games) - round(len(games) * TEST):]
    start = later[0]["ended"]
    return [g for g in games if g["ended"] < start - GAP], later


def _board(units):
    return tuple(sorted((n, s, tuple(sorted(i))) for n, s, i in units))


def lobbies(games):
    """{game id: lobby}. Two recordings that share a fight are one lobby."""
    lobby = {g["id"]: g["id"] for g in games}
    first = {}
    for f, gi, r in fights_of(games):
        g = games[gi]
        for t, i in first.setdefault((r["r"], frozenset((_board(r["me"]), _board(r["op"])))), []):
            a, b = lobby[g["id"]], lobby[i]
            if a != b and abs(g["ended"] - t) <= GAP:
                lobby = {k: a if v == b else v for k, v in lobby.items()}
        first[r["r"], frozenset((_board(r["me"]), _board(r["op"])))].append((g["ended"], g["id"]))
    return lobby


def no_traits(r):
    """MetaTFT did not judge this fight and a side has no traits: they are not known, rather than none."""
    return r["mt"] is None and not (r["tr"] and r["op_tr"])


def fights(games):
    """Every fight with both boards, once: [{f, hint, named, game, lobby, player}]. `f` is what `Strength` reads."""
    lobby = lobbies(games)
    newest = patches.TABLE[-1][1]
    out, seen = [], collections.defaultdict(list)
    for f, gi, r in fights_of(games):
        g = games[gi]
        key = r["r"], frozenset((_board(r["me"]), _board(r["op"])))
        if any(abs(g["ended"] - t) <= GAP and i != g["id"] for t, i in seen[key]):
            continue
        seen[key].append((g["ended"], g["id"]))
        if no_traits(r):
            f = (f[0], f[1], {}, f[3], {}, f[5])
        out.append({"f": f, "hint": r["mt"], "game": g["id"], "lobby": lobby[g["id"]], "player": g["player"],
                    "named": g["stamp"]["period"] == newest and not g["stamp"]["uncertain"]})
    return out


def worth(board, cost):
    """Board cost: the gold it took to buy, 1, 3 or 9 copies per unit."""
    return sum(cost.get(n, 0) * 3 ** (min(s, 3) - 1) for n, s, _ in board)


# ---------- fight explainer ----------

def learn(rows, cost, taught):
    return Strength(cost).fit([r["f"] for r in rows], [r["hint"] for r in rows] if taught else None,
                              [r["named"] for r in rows])


def shuffled(rows, rng):
    """The same boards with results and MetaTFT numbers of other fights, so they mean nothing. Sides are swapped at random
    first: the recording player wins more often than not, and without the swap that alone would teach something."""
    out = []
    for r in rows:
        (k, a, at, b, bt, won), hint = r["f"], r["hint"]
        if rng.random() < .5:
            a, at, b, bt, won, hint = b, bt, a, at, 1 - won, None if hint is None else 1 - hint
        out.append(((k, a, at, b, bt), won, hint))
    order = rng.permutation(len(out))
    return [dict(r, f=(*f, out[j][1]), hint=out[j][2]) for r, (f, _, _), j in zip(rows, out, order)]


def auc(p, y, w):
    """AUC with a weight per fight; equal chances count half."""
    _, at = np.unique(p, return_inverse=True)
    at = at.reshape(-1)
    pos, neg = np.bincount(at, w * y), np.bincount(at, w * (1 - y))
    under = np.cumsum(neg) - neg
    return float((pos * (under + neg / 2)).sum() / (pos.sum() * neg.sum()))


def spread(owner, value):
    """The 95% range of value(weights) when whole owners (games, players) are drawn again."""
    _, at = np.unique(owner, return_inverse=True)
    at, rng = at.reshape(-1), np.random.default_rng(SEED)
    n = at.max() + 1
    got = [value(np.bincount(rng.integers(0, n, n), minlength=n)[at].astype(float)) for _ in range(DRAWS)]
    return [float(x) for x in np.quantile(got, [.025, .975])]


def favourite(p, y):
    """The side the model prefers: its chance, and whether it won."""
    return np.where(p >= .5, p, 1 - p), np.where(p >= .5, y, 1 - y)


def judge_fights(p, base, y, games, players):
    gain = lambda w: auc(p, y, w) - auc(base, y, w)
    ones = np.ones(len(y))
    said, held = favourite(p, y)
    use = (said >= SAID[0]) & (said <= SAID[1])
    out = {**measure(p, y), "cost_auc": auc(base, y, ones), "gain": gain(ones),
           "gain_games": spread(games, gain), "gain_players": spread(players, gain),
           "said_70": {"n": int(use.sum()), "held": float(held[use].mean()) if use.any() else None}}
    if use.any():
        share = lambda w: (w[use] * held[use]).sum() / max(w[use].sum(), 1e-9)
        out["said_70"]["range"] = spread(games, share)
    return out


def marks(r):
    """The pass marks of one version of the fight explainer."""
    said = r["said_70"]
    return {"beats board cost": r["gain"] >= GAIN and r["gain_games"][0] > 0 and r["gain_players"][0] > 0,
            "a stated 70% holds": said["n"] >= MIN_SAID and HELD[0] <= said["held"] <= HELD[1],
            "shuffled knows nothing": NOTHING[0] <= r["shuffled"]["mean"] <= NOTHING[1]}


def explainer(older, later, cost):
    old, new = fights(older), fights(later)
    y = np.array([r["f"][5] for r in new])
    games, players = [r["lobby"] for r in new], [r["player"] for r in new]
    base = np.array([worth(r["f"][1], cost) - worth(r["f"][3], cost) for r in new], float)
    out, models, ones = {"older": len(old), "later": len(new)}, {}, np.ones(len(y))
    rng = np.random.default_rng(SEED)
    hints = np.array([np.nan if r["hint"] is None else r["hint"] for r in new], float)
    known = ~np.isnan(hints)
    out["metatft_auc"] = auc(hints[known], y[known], ones[known]) if known.any() else None
    ids = np.array(sorted({r["game"] for r in old}))
    for name in ("results", "taught"):
        m = models[name] = learn(old, cost, name == "taught")
        r = out[name] = judge_fights(m.win([x["f"] for x in new]), base, y, games, players)
        nothing = [auc(learn(shuffled(old, rng), cost, name == "taught").win([x["f"] for x in new]), y, ones)
                   for _ in range(SHUFFLES)]
        r["shuffled"] = {"mean": float(np.mean(nothing)), "low": min(nothing), "high": max(nothing)}
        r["curve"] = []
        for part in SHARES:
            got, sizes = [], []
            for _ in range(REPEATS if part < 1 else 1):
                keep = set(rng.choice(ids, max(1, round(len(ids) * part)), replace=False))
                some = [x for x in old if x["game"] in keep]
                got.append(auc(learn(some, cost, name == "taught").win([x["f"] for x in new]), y, ones))
                sizes.append(len(some))
            r["curve"].append([round(float(np.mean(sizes))), float(np.mean(got))])
        r["marks"] = marks(r)
        r["state"] = "ok" if all(r["marks"].values()) else "off"
    return out, models


# ---------- place model ----------

def spots(games, score):
    """One row per fight of a game. `score(game, [(round, board, traits)])` gives the board scores."""
    out = []
    for g in games:
        streak, gold, rows = 0, None, []
        for r in g["rounds"]:
            before, gold = gold, r["gold"]
            if r["kind"] != "PVP":
                continue
            known = None not in (r["hp0"], r["lvl"], before) and not no_traits(r)
            if g["place"] and r["me"] and known and stage_of(r["r"]) >= 2:
                rows.append({"game": g["id"], "player": g["player"], "store": g["store"], "place": g["place"],
                             "round": r["r"], "n": 7 * stage_of(r["r"]) + int(r["r"].split("-")[1]),
                             "stage": min(stage_of(r["r"]), STAGES[-1]), "hp": r["hp0"], "lvl": r["lvl"],
                             "gold": before,
                             "streak": max(-6, min(6, streak)), "board": (r["r"], r["me"], r["tr"])})
            if r["won"] is not None:
                step = 1 if r["won"] else -1
                streak = streak + step if streak * step > 0 else step
        for row, s in zip(rows, score(g, [x["board"] for x in rows])):
            out.append({**{k: v for k, v in row.items() if k != "board"}, "score": float(s)})
    return out


def rarity(rows):
    """{store: {place: weight}}: every place counts alike, whatever the players chose to record."""
    out = {}
    for store in {r["store"] for r in rows}:
        n = collections.Counter(r["place"] for r in rows if r["store"] == store)
        out[store] = {p: sum(n.values()) / (len(n) * k) for p, k in n.items()}
    return out


class Place:
    """A curve per round for each field of the spot, all lines drawn towards zero effect (ridge). Rare rounds share one."""

    def __init__(self, fields):
        self.fields = fields

    def _raw(self, rows):
        return np.array([[r[f] for f in self.fields] for r in rows], float)

    def _groups(self, rows):
        return np.array([self.group.get(r["round"], 0) for r in rows])

    def _matrix(self, rows):
        x, group = self._raw(rows), self._groups(rows)
        blocks = []
        for k, (mean, sd) in self.scale.items():
            z = np.clip((x - mean) / sd, -4, 4)
            blocks.append(np.c_[np.ones(len(x)), z, z * z] * (group == k)[:, None])
        return np.hstack(blocks)

    def fit(self, rows, weight):
        n = collections.Counter(r["round"] for r in rows)
        self.group = {k: i for i, k in enumerate(sorted(k for k in n if n[k] >= MIN_ROUND), 1)}
        x, group = self._raw(rows), self._groups(rows)
        self.scale = {k: (x[group == k].mean(0), np.maximum(x[group == k].std(0), 1e-6)) for k in np.unique(group)}
        if 0 not in self.scale:
            self.scale[0] = x.mean(0), np.maximum(x.std(0), 1e-6)
        self.middle = float(np.average([r["place"] for r in rows], weights=weight))
        self.model = Ridge(alpha=10, fit_intercept=False).fit(
            self._matrix(rows), np.array([r["place"] for r in rows]) - self.middle, sample_weight=weight)
        return self

    def place(self, rows):
        return np.clip(self.model.predict(self._matrix(rows)) + self.middle, 1, 8)


def folds(games):
    """{game id: part}. Recordings of one lobby are in the same part."""
    lobby = lobbies(games)
    names = sorted(set(lobby.values()))
    part = {names[i]: k % FOLDS for k, i in enumerate(np.random.default_rng(SEED).permutation(len(names)))}
    return {i: part[v] for i, v in lobby.items()}


def blind(older, cost, taught):
    """Board scores for the older games, each from a model that never saw the lobby."""
    fold, rows = folds(older), fights(older)
    apart = {k: learn([r for r in rows if fold[r["game"]] != k], cost, taught) for k in range(FOLDS)}
    return lambda g, boards: apart[fold[g["id"]]].scores(boards)


def quantile(x, w, q):
    order = np.argsort(x)
    return float(np.asarray(x)[order][min(np.searchsorted(np.cumsum(np.asarray(w)[order]) / np.sum(w), q), len(x) - 1)])


def places(older, later, cost, models, taught):
    fold = folds(older)
    old = spots(older, blind(older, cost, taught))
    new = spots(later, lambda g, b: models["taught" if taught else "results"].scores(b))
    rare, lobby = rarity(old), lobbies(later)
    weigh = lambda rows: np.array([rare[r["store"]].get(r["place"], 1.0) for r in rows])
    w, v = weigh(old), weigh(new)
    y = np.array([r["place"] for r in new], float)
    full, plain = Place(SPOT).fit(old, w), Place(BASE).fit(old, w)
    p, q = full.place(new), plain.place(new)
    better = (q - y) ** 2 - (p - y) ** 2
    gain = lambda k: float((k * v * better).sum() / (k * v).sum())
    homes, people = [lobby[r["game"]] for r in new], [r["player"] for r in new]
    # The range: how far off places of older games were, each judged by a model that never saw the game.
    miss = np.zeros(len(old))
    group = np.array([fold[r["game"]] for r in old])
    for k in range(FOLDS):
        there = np.flatnonzero(group == k)
        rest = np.flatnonzero(group != k)
        miss[there] = [old[i]["place"] for i in there] - Place(SPOT).fit([old[i] for i in rest], w[rest]).place([old[i] for i in there])
    stage, ostage = np.array([r["stage"] for r in new]), np.array([r["stage"] for r in old])
    out = {"older": len(old), "later": len(new), "error": float(np.sqrt((v * (p - y) ** 2).sum() / v.sum())),
           "base_error": float(np.sqrt((v * (q - y) ** 2).sum() / v.sum())), "gain": gain(np.ones(len(y))),
           "gain_games": spread(homes, gain), "gain_players": spread(people, gain),
           "unweighted_gain": float(better.mean()), "stages": []}
    for s in STAGES:
        a, b = stage == s, ostage == s
        if not a.any() or not b.any():
            continue
        low, high = (quantile(miss[b], w[b], x) for x in ((1 - WIDE) / 2, (1 + WIDE) / 2))
        inside = (y[a] >= p[a] + low) & (y[a] <= p[a] + high)
        middle = np.average(y[a], weights=v[a])
        known = lambda z: 1 - (v[a] * (z[a] - y[a]) ** 2).sum() / (v[a] * (y[a] - middle) ** 2).sum()
        out["stages"].append({"stage": s, "n": int(a.sum()),
                              "error": float(np.sqrt((v[a] * (p[a] - y[a]) ** 2).sum() / v[a].sum())),
                              "base_error": float(np.sqrt((v[a] * (q[a] - y[a]) ** 2).sum() / v[a].sum())), "explained": float(known(p)), "base_explained": float(known(q)),
                              "range": [low, high], "inside": float(np.average(inside, weights=v[a]))})
    out["marks"] = {"beats health and level": out["gain"] > 0 and out["gain_games"][0] > 0 and out["gain_players"][0] > 0}
    out["state"] = "ok" if all(out["marks"].values()) else "off"
    return out


# ---------- the report ----------

def run(games, cost, log=print):
    cost = priced(games, cost)
    older, later = split(games)
    count = lambda part: dict(collections.Counter(g["store"] for g in part))
    out = {"games": {"older": len(older), "later": len(later), "between": len(games) - len(older) - len(later),
                     "later_from": later[0]["ended"], "older_by": count(older), "later_by": count(later)}}
    out["fights"], models = explainer(older, later, cost)
    out["place"] = {name: places(older, later, cost, models, name == "taught") for name in ("results", "taught")}
    for line in lines(out):
        log(line)
    return out, models


def lines(o):
    g, f = o["games"], o["fights"]
    span = lambda r: f"{r[0]:+.3f} to {r[1]:+.3f}"
    yes = lambda marks: ", ".join(f"{k}: {'yes' if v else 'NO'}" for k, v in marks.items())
    out = [f"Learned from {g['older']} games ({f['older']:,} fights), judged on {g['later']} later ones ({f['later']:,} fights); "
           f"{g['between']} games in between left out.",
           f"Older: {g['older_by']}. Later: {g['later_by']}."]
    if f["metatft_auc"]:
        out.append(f"MetaTFT's own number: AUC {f['metatft_auc']:.3f} on the later fights it judged.")
    for name in ("results", "taught"):
        r, s = f[name], f[name]["said_70"]
        out += [f"FIGHT EXPLAINER, {name}: {r['state']}. AUC {r['auc']:.3f}, board cost {r['cost_auc']:.3f}, gain {r['gain']:+.3f} "
                f"(over games {span(r['gain_games'])}, over players {span(r['gain_players'])}).",
                (f"  Said about 70%: held {s['held']:.1%} of {s['n']} fights ({s['range'][0]:.1%} to {s['range'][1]:.1%}). " if s["n"]
                 else "  Never said 70%. ") + f"Log loss {r['log_loss']:.3f}, right {r['accuracy']:.1%}.",
                f"  Learned from shuffled results: AUC {r['shuffled']['mean']:.3f} ({r['shuffled']['low']:.3f} to {r['shuffled']['high']:.3f}).",
                "  Learning curve: " + ", ".join(f"{n:,} fights {a:.3f}" for n, a in r["curve"]), "  " + yes(r["marks"])]
    for name in ("results", "taught"):
        p = o["place"][name]
        out += [f"PLACE MODEL, board score from {name}: {p['state']}. Error {p['error']:.2f} places, health and level only "
                f"{p['base_error']:.2f}. Squared error lower by {p['gain']:.3f} (over games {span(p['gain_games'])}, over players "
                f"{span(p['gain_players'])}); without weights {p['unweighted_gain']:+.3f}.",
                *(f"  Stage {s['stage']}{'+' if s['stage'] == STAGES[-1] else ''}: error {s['error']:.2f} (health and level "
                  f"{s['base_error']:.2f}), explains {s['explained']:.0%} ({s['base_explained']:.0%}), {s['inside']:.0%} inside the {WIDE:.0%} range, {s['n']} spots"
                  for s in p["stages"]), "  " + yes(p["marks"])]
    return out


def chart(o):
    """The learning curve as a small picture."""
    f = o["fights"]
    top = max(n for k in ("results", "taught") for n, _ in f[k]["curve"])
    aucs = [a for k in ("results", "taught") for _, a in f[k]["curve"]] + [f["results"]["cost_auc"]]
    low, high = min(aucs) - .01, max(aucs) + .01
    at = lambda n, a: (60 + 480 * n / top, 280 - 240 * (a - low) / (high - low))
    text = lambda x, y, t, more="": f'<text x="{x:.0f}" y="{y:.0f}" font-size="12" {more}>{t}</text>'
    out = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 680 330" font-family="sans-serif">',
           '<rect width="680" height="330" fill="#fff"/>', text(60, 20, "AUC on later games, by number of fights learned from")]
    for v in np.linspace(low, high, 5):
        y = at(0, v)[1]
        out += [f'<line x1="60" x2="540" y1="{y:.0f}" y2="{y:.0f}" stroke="#ddd"/>', text(20, y + 4, f"{v:.2f}")]
    y = at(0, f["results"]["cost_auc"])[1]
    out += [f'<line x1="60" x2="540" y1="{y:.0f}" y2="{y:.0f}" stroke="#777" stroke-dasharray="5"/>', text(548, y + 4, "board cost")]
    for k, colour in (("results", "#1f5fbf"), ("taught", "#c2571a")):
        pts = [at(*c) for c in f[k]["curve"]]
        out += [f'<polyline fill="none" stroke="{colour}" stroke-width="2" points="{" ".join(f"{x:.0f},{y:.0f}" for x, y in pts)}"/>',
                text(548, pts[-1][1] + 4, k, f'fill="{colour}"')]
    out += [text(at(n, 0)[0] - 15, 300, f"{n:,}") for n, _ in f["results"]["curve"]]
    return "\n".join(out) + "\n</svg>\n"


def begin(data_dir, games):
    """Leave a trace before anything is shown."""
    folder = Path(data_dir) / "lab" / "stage1"
    folder.mkdir(parents=True, exist_ok=True)
    ids = hashlib.sha256("\n".join(sorted(g["id"] for g in games)).encode()).hexdigest()
    with open(folder / "runs.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"at": time.time(), "started": True, "games": len(games), "ids": ids}) + "\n")


def save(data_dir, out, models):
    folder = Path(data_dir) / "lab" / "stage1"
    with open(folder / "runs.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"at": time.time(), **out}) + "\n")
    (folder / "learning.svg").write_text(chart(out), encoding="utf-8")
    keep = {name: {"state": out["fights"][name]["state"],
                   "weights": {f"{g}|{k}": float(m.w[j]) for (g, k), j in m.index.items()}} for name, m in models.items()}
    (folder / "strength.json").write_text(json.dumps(keep), encoding="utf-8")


def main(data_dir, log=print):
    games = load(data_dir)
    begin(data_dir, games)
    out, models = run(games, costs.load(data_dir), log)
    save(data_dir, out, models)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="/data")
    main(ap.parse_args().data)
