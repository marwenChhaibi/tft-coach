"""How strong is a board? Learned from fights: who beat whom, with both boards known.

strength(board) is a sum of parts (units and stars, items, traits, which units), so any fight can be
explained part by part. The chance to win is sigmoid(strength(yours) - strength(theirs)): the same formula
judges both sides, so nothing about who is playing can leak in.
"""
from __future__ import annotations

import math

import numpy as np
from scipy import sparse
from sklearn.linear_model import LogisticRegression

GROUPS = ("stars", "items", "traits", "units", "size")
HINT = 0.8
GROUP_SCALE = {"stars": 1.0, "items": 1.0, "traits": 0.5, "units": 0.5, "size": 1.0}


def stage_of(label):
    return int(label.split("-")[0])


def phase(label):
    s = stage_of(label)
    return "early" if s <= 3 else "mid" if s == 4 else "late"


def item_kind(i):
    if i.startswith("DA_Component"):
        return "component"
    for word in ("Emblem", "Artifact", "Radiant"):
        if word in i:
            return word.lower()
    return "full"


def features(board, traits, label, cost):
    """{(group, name): value} for one board."""
    f = {}

    def add(group, name, v=1.0):
        f[(group, name)] = f.get((group, name), 0.0) + v

    ph = phase(label)
    add("size", "units", len(board))
    add("size", f"units {ph}", len(board))
    for name, stars, items in board:
        c, s = cost.get(name, 0), min(stars, 3)
        add("stars", f"{c}-cost {s}*")
        add("stars", f"{c}-cost {s}* {ph}")
        # each star multiplies a unit's health and damage by about 1.8
        add("units", name, 1.8 ** (s - 2))
        full = 0
        for i in items:
            k = item_kind(i)
            add("items", k)
            add("items", f"{k} {ph}")
            add("items", i, 0.5)
            full += k != "component"
        if full:
            add("items", f"{full} full on {c}-cost {s}*")
    for t, n in (traits or {}).items():
        for k in range(2, int(n) + 1):
            add("traits", f"{t} {k}", 0.5)
    return f


class Strength:
    """The antisymmetric logistic model: `fit` on fights, then `scores`, `win`, `explain`."""

    def __init__(self, cost, c=0.05, min_seen=15, hint=HINT):
        self.cost, self.c, self.min_seen, self.hint = cost, c, min_seen, hint

    def _matrix(self, feats):
        rows, cols, vals = [], [], []
        for i, f in enumerate(feats):
            for k, v in f.items():
                j = self.index.get(k)
                if j is not None:
                    rows.append(i), cols.append(j), vals.append(v * GROUP_SCALE[k[0]])
        return sparse.csr_matrix((vals, (rows, cols)), shape=(len(feats), len(self.index)))

    def fit(self, fights, hints=None, named=None):
        """fights: [(label, my board, my traits, their board, their traits, won)].

        hints: MetaTFT's win chance per fight (or None). A result is one yes/no; a chance says how close the fight
        was. The target is a mix of both (HINT of the chance), so the model needs far fewer fights.
        named: False for a fight from an older patch. Its boards teach costs, stars, items and traits, but not the units
        by name, so a unit has no term of its own until it is seen min_seen times in the current patch.
        """
        a = [features(f[1], f[2], f[0], self.cost) for f in fights]
        b = [features(f[3], f[4], f[0], self.cost) for f in fights]
        for f, ok in zip(a + b, [*named, *named] if named is not None else ()):
            if not ok:
                for k in [k for k in f if k[0] == "units"]:
                    del f[k]
        seen = {}
        for f in a + b:
            for k in f:
                seen[k] = seen.get(k, 0) + 1
        self.index = {k: i for i, k in enumerate(sorted(k for k, n in seen.items() if n >= self.min_seen))}
        d = self._matrix(a) - self._matrix(b)
        y = np.array([f[5] for f in fights], float)
        if hints is not None:
            h = np.array([np.nan if p is None else p for p in hints], float)
            y = np.where(np.isnan(h), y, self.hint * np.clip(h, .01, .99) + (1 - self.hint) * y)
        # no intercept: a fight and the same fight seen from the other side count the same, so neither side has
        # a built-in advantage. A target of 0.7 is a win with weight 0.7 and a loss with weight 0.3.
        n = len(y)
        self.w = LogisticRegression(C=self.c, fit_intercept=False, max_iter=300, solver="lbfgs").fit(
            sparse.vstack([d, d]), np.r_[np.ones(n), np.zeros(n)], sample_weight=np.r_[y, 1 - y]).coef_[0]
        return self

    def scores(self, boards):
        """[(label, board, traits)] -> strengths"""
        if not boards:
            return np.zeros(0)
        return self._matrix([features(b, t, r, self.cost) for r, b, t in boards]) @ self.w

    def win(self, fights):
        d = self.scores([(f[0], f[1], f[2]) for f in fights]) - self.scores([(f[0], f[3], f[4]) for f in fights])
        return 1 / (1 + np.exp(-d))

    def explain(self, label, board, traits):
        """{group: points} of one board; the points add up to its strength."""
        out = dict.fromkeys(GROUPS, 0.0)
        for k, v in features(board, traits, label, self.cost).items():
            j = self.index.get(k)
            if j is not None:
                out[k[0]] += float(v * GROUP_SCALE[k[0]] * self.w[j])
        return out


def fights_of(games):
    """[(fight, game index, round)] for every fight with both boards and a known result."""
    return [((r["r"], r["me"], r["tr"], r["op"], r["op_tr"], r["won"]), gi, r)
            for gi, g in enumerate(games) for r in g["rounds"]
            if r["kind"] == "PVP" and r["me"] and r["op"] and r["won"] is not None]


def measure(p, y):
    """How good win chances are: log loss (lower is better), accuracy, AUC (0.5 = a coin, 1 = perfect)."""
    p, y = np.clip(np.asarray(p, float), 1e-4, 1 - 1e-4), np.asarray(y)
    order = np.argsort(p, kind="stable")
    rank = np.empty(len(p))
    rank[order] = np.arange(1, len(p) + 1)
    pos, neg = int(y.sum()), int((1 - y).sum())
    auc = (rank[y == 1].sum() - pos * (pos + 1) / 2) / (pos * neg) if pos and neg else math.nan
    return {"n": len(y), "log_loss": float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p))),
            "accuracy": float(np.mean((p > .5) == y)), "auc": float(auc)}
