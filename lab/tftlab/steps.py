"""The quick fight model with traits as the game pays them: by step reached, not by unit. A copy beside version 2, OFF by default.

    Fights(folder, data, recipe=steps.unpacked(kept))        only then is it used; without `recipe` nothing changes

Version 2 (`strength.features`) gives points for each extra unit of a trait. Here a board gets one term for each step of a shared
trait it has reached, and one for the number of steps, so that a step seldom seen borrows from the others. All other terms are
version 2's, and it learns as version 2 does. Positions, fight augments and encounters are not in it. Simulator, not proven.
"""
import math

import numpy as np
from scipy import sparse
from sklearn.linear_model import LogisticRegression

from .fightmix import phase
from .strength import GROUPS, GROUP_SCALE, Strength, features


def table(data, names):
    """{trait: units needed for each step}, for traits that several units can have in common. data: the game file, names: its ids to ours."""
    out = {names[t["id"]]: sorted({x["min"] for x in t["tiers"]}) for t in data["traits"] if t["id"] in names}
    return {t: s for t, s in out.items() if max(s) >= 2}


def reached(traits, shared):
    return [(t, k) for t, n in (traits or {}).items() for k in shared.get(t, ()) if n >= k]


def count(traits, shared):
    return len(reached(traits, shared))


def below(bots, tested):
    """How many of the bot's boards have fewer steps than the boards the fight model was tested on. Both: steps per board."""
    low, usual = min(tested), sorted(tested)[int(.05 * len(tested))]
    return {"boards": len(bots), "fewer steps than any tested": sum(n < low for n in bots),
            "fewer steps than 95% of the tested": sum(n < usual for n in bots)}


# ---------- when may a fight model rank two bots? ----------

# What each model gets wrong for one trait step more, in log-odds, on 4,204 opened real fights (30 December 2026). To be replaced by
# the numbers of the untouched fights once they are judged. "mix": 20 battles with version 2; "quick": version 2 alone, traits by names.
LEFTOVER = {"mix": {"early": .213, "middle": .040, "late": -.084}, "quick": {"early": .243, "middle": .076, "late": -.029}}
MOST = 1.0      # points of win chance, in any one stage
RANGE = {"mix": {"early": (.1220, .308), "middle": (-.030, .113), "late": (-.146, -.019)},     # 95%, whole lobbies redrawn
         "quick": {"early": (.158, .332), "middle": (.011, .146), "late": (-.093, .039)}}
HANGS = "order hangs on the trait error of the fight model"


def points(left, difference):
    """An error in log-odds as points of win chance in an even fight, where it weighs most."""
    return 100 * (1 / (1 + math.exp(-left * difference)) - .5)


def limit(a, b, left):
    """a, b: {round: steps of each board}. Compared round for round, so that living longer is no difference in steps.
    -> (a row for each stage, may they be ranked). A stage without a common round can't be checked, so nothing is ranked."""
    rows = []
    for stage in ("early", "middle", "late"):
        both = [(min(len(a[r]), len(b[r])), np.mean(a[r]) - np.mean(b[r])) for r in sorted(a) if phase(r) == stage and a[r] and b.get(r)]
        d = float(sum(n * x for n, x in both) / sum(n for n, _ in both)) if both else None
        p = None if d is None else points(left[stage], d)
        rows.append({"stage": stage, "difference": d, "points": p, "ok": p is not None and abs(p) <= MOST})
    return rows, all(r["ok"] for r in rows)


def answer(a, b, left, ends):
    """`limit` with a third answer. ends: {stage: (low, high)}, the 95% range of each leftover. -> (the rows with `far`, the points at the
    worse end of the range; the answer)."""
    rows, ok = limit(a, b, left)
    for r in rows:
        r["far"] = None if r["difference"] is None else max((points(e, r["difference"]) for e in ends[r["stage"]]), key=abs)
    return rows, "no ranking" if not ok else HANGS if any(abs(r["far"]) > MOST for r in rows) else "ranking allowed"


def ranking_lines(name_a, a, name_b, b, model):
    """The lines that stand under every whole-game comparison, the answer last: "no ranking", HANGS (may be shown with that sentence, can't
    alone choose a bot) or "ranking allowed". model: the fight model the games ran with, a key of LEFTOVER."""
    rows, said = answer(a, b, LEFTOVER[model], RANGE[model])
    out = [f"trait steps, {name_a} less {name_b}, and what the fight model ({model}) gets wrong by them:"]
    for r in rows:
        out.append(f"   {r['stage']:6s} " + ("no round to compare" if r["difference"] is None else
                   f"{r['difference']:+.2f} steps, {r['points']:+.2f} points of win chance{'' if r['ok'] else ', over the limit'}"
                   f" (far end of the range {r['far']:+.2f})"))
    return out + [said]


def keeping(player):
    """The same player, its board of each round kept in its log."""
    class Keeping(player):
        def note(self):
            super().note()
            self.log[-1]["units"] = [[u[0], u[1], list(u[2] or [])] for u in self.board_]
    return Keeping


def boards(seats):
    """(round, board) of every fight, the last one of each game left out."""
    return [(r["r"], r["units"]) for s in seats for r in [r for r in s.log if "won" in r][:-1]]


class StepStrength(Strength):
    def __init__(self, cost, shared, c=0.2, min_seen=15):
        super().__init__(cost, c, min_seen)
        self.shared = shared

    def parts(self, label, board, traits):
        f = features(board, {}, label, self.cost)
        got = reached(traits, self.shared)
        for t, k in got:
            f["traits", f"{t} step {k}"] = 0.5
        if got:
            f["traits", "any step"] = 0.5 * len(got)
        return f

    def fit(self, fights, hints=None, named=None):
        if hints is not None:
            raise ValueError("this copy learns from results only")
        a, b = ([self.parts(f[0], f[i], f[i + 1]) for f in fights] for i in (1, 3))
        for f, ok in zip(a + b, [*named, *named] if named is not None else ()):
            if not ok:
                for k in [k for k in f if k[0] == "units"]:
                    del f[k]
        seen = {}
        for f in a + b:
            for k in f:
                seen[k] = seen.get(k, 0) + 1
        self.index = {k: i for i, k in enumerate(sorted(k for k, n in seen.items() if n >= self.min_seen))}
        d, y = self._matrix(a) - self._matrix(b), np.array([f[5] for f in fights], float)
        n = len(y)
        self.w = LogisticRegression(C=self.c, fit_intercept=False, max_iter=300, solver="lbfgs").fit(
            sparse.vstack([d, d]), np.r_[np.ones(n), np.zeros(n)], sample_weight=np.r_[y, 1 - y]).coef_[0]
        return self

    def scores(self, boards):
        return self._matrix([self.parts(r, b, t) for r, b, t in boards]) @ self.w if boards else np.zeros(0)

    def explain(self, label, board, traits):
        out = dict.fromkeys(GROUPS, 0.0)
        for k, v in self.parts(label, board, traits).items():
            if k in self.index:
                out[k[0]] += float(v * GROUP_SCALE[k[0]] * self.w[self.index[k]])
        return out

    def packed(self):
        return {"cost": self.cost, "steps": self.shared, "weights": [[g, k, float(self.w[j])] for (g, k), j in self.index.items()]}


def unpacked(kept):
    m = StepStrength(kept["cost"], kept["steps"])
    m.index = {(g, k): j for j, (g, k, _) in enumerate(kept["weights"])}
    m.w = np.array([w for *_, w in kept["weights"]], float)
    return m
