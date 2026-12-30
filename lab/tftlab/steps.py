"""The quick fight model with traits as the game pays them: by step reached, not by unit. A copy beside version 2, OFF by default.

    Fights(folder, data, recipe=steps.unpacked(kept))        only then is it used; without `recipe` nothing changes

Version 2 (`strength.features`) gives points for each extra unit of a trait. Here a board gets one term for each step of a shared
trait it has reached, and one for the number of steps, so that a step seldom seen borrows from the others. All other terms are
version 2's, and it learns as version 2 does. Positions, fight augments and encounters are not in it. Simulator, not proven.
"""
import numpy as np
from scipy import sparse
from sklearn.linear_model import LogisticRegression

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
