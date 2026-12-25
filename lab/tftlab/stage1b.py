"""Stage 1b: version 2 of the fight explainer, for fights where both recorded boards are whole.

    python -m tftlab.stage1b freeze [--data /data]     (learn on the open games, save everything the judging needs)
    python -m tftlab.stage1b count  [--data /data]     (how many new fights there are; reads no result)
    python -m tftlab.stage1b list   [--data /data]     (the new fights, for the outside simulator; without results)
    python -m tftlab.stage1b judge  --who NAME --ok "the lead's words" [--data /data]          (once, ever)

Version 1 (`stage1.py`) learned from boards of which one in five opponent units was missing. Version 2 learns from complete
boards only (`fights.boards`) and speaks only about those: `Explainer.say` answers None, "not known", for every other fight.

THE JUDGING. All of this stood here, committed, before any new game was scored.
  Fights: complete boards, in games of the running patch that ended from 26 December 2026 00:00 UTC, both stores, one lobby
  once. It starts when there are WAIT of them, with every game stored at that moment. If the patch ends before that, there is
  no judging: the number is not lowered. Why WAIT is what it is: docs/changes/2026-12-25-lab-version-2.md.
  Version 2 passes when all of these hold:
    - its AUC beats board cost by 0.05, with the range above zero, over games and over players;
    - of the fights where it states about 70% (65% to 75%), that side wins 65% to 75%, over at least 200 fights;
    - it is better than version 1 on the same fights, by AUC and by Brier score, each range above zero, over games and over
      players. Version 1 stands here twice, and both must be beaten: as it was judged on 25 December, and the same recipe
      learned from the very games version 2 learned from, so that newer games alone cannot make the difference;
    - the same model learned from shuffled results knows nothing: mean AUC 0.48 to 0.52.
  In the same run, on the fights where all three have a number, by Brier score: version 2, version 2 mixed with the outside
  simulator, and MetaTFT's own chance. "Better" needs a range above zero over games and over players; else "no difference
  shown". This comparison does not change whether version 2 passes. The two mixing weights are learned on the open games,
  from chances version 2 gives to games it did not learn from.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import time
import traceback
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression

from . import costs, fights, lock, patches, stage1
from .samespot import CLEAN_FROM
from .strength import Strength

WAIT = 6000
SETTING = 0.2                           # how freely it learns (version 1: 0.05); its stated chances fit open games best
FROZEN = "799a0f313f967d1086897516ce6744bf8a39a3d1c3aafccbff7913c03a871de4"                             # sha256 of frozen.json; the judging takes no other file
WHY = "stage 1b, the single judging of version 2"
STORES = ("mine", "challengers")


def folder(data_dir):
    return Path(data_dir) / "lab" / "stage1b"


def _read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _new(path, value):
    """Write a file that must not exist yet."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "x", encoding="utf-8") as f:
        json.dump(value, f)


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ---------- the model ----------

def complete(games):
    """The same games with only the fights whose two boards are whole."""
    return [dict(g, rounds=[r for r in g["rounds"] if fights.boards(r) == "complete"]) for g in games]


def rows_of(games):
    """`stage1.fights` of the complete boards, with a key per fight. Lobbies are found over all fights of all games."""
    home = stage1.lobbies(games)
    return [dict(r, key=f"{r['game']} {r['f'][0]}", lobby=home[r["game"]]) for r in stage1.fights(complete(games))]


def packed(model):
    return [[g, k, float(model.w[j])] for (g, k), j in model.index.items()]


def unpacked(weights, cost):
    m = Strength(cost)
    m.index = {(g, k): j for j, (g, k, _) in enumerate(weights)}
    m.w = np.array([w for *_, w in weights], float)
    return m


def learn(rows, cost):
    return Strength(cost, c=SETTING).fit([r["f"] for r in rows], None, [r["named"] for r in rows])


def priced(me, op, cost):
    return all(u[0] in cost for u in [*me, *op])


class Explainer:
    """Version 2, frozen. `say(round)` is the chance to win, or None: not known, because a board is not whole."""

    def __init__(self, data_dir):
        kept = _read(folder(data_dir) / "frozen.json")
        self.model = unpacked(kept["v2"], kept["cost"])

    def _sides(self, r):
        if not (fights.boards(r) == "complete" and r["me"] and r["op"] and priced(r["me"], r["op"], self.model.cost)):
            return None
        mine, theirs = ({}, {}) if stage1.no_traits(r) else (r["tr"], r["op_tr"])
        return r["r"], r["me"], mine, r["op"], theirs, None

    def say(self, r):
        f = self._sides(r)
        return None if f is None else float(self.model.win([f])[0])

    def why(self, r):
        """{group: points for you}, or None. The points add up to the log-odds of `say`."""
        f = self._sides(r)
        if f is None:
            return None
        a, b = self.model.explain(f[0], f[1], f[2]), self.model.explain(f[0], f[3], f[4])
        return {k: a[k] - b[k] for k in a}


def unseen(rows, cost):
    """Version 2's chance for each open fight, from a model that saw no game of that lobby."""
    part = np.array([int(hashlib.sha256(r["lobby"].encode()).hexdigest(), 16) % stage1.FOLDS for r in rows])
    out = np.zeros(len(rows))
    for k in np.unique(part):
        m = learn([r for r, p in zip(rows, part) if p != k], cost)
        at = np.flatnonzero(part == k)
        out[at] = m.win([rows[i]["f"] for i in at])
    return out


def freeze(data_dir, log=print):
    games = stage1.load(data_dir)
    if any(g["ended"] >= CLEAN_FROM for g in games):
        raise lock.Locked("a game from 26 December or later is among the open ones")
    cost = stage1.priced(games, costs.load(data_dir))
    every, rows = stage1.fights(games), rows_of(games)
    rng = np.random.default_rng(stage1.SEED)
    judged = _read(Path(data_dir) / "lab" / "stage1" / "strength.json")["results"]["weights"]
    out = {"made": time.time(), "cost": cost, "games": sorted(g["id"] for g in games), "fights": len(rows), "all_fights": len(every),
           "v2": packed(learn(rows, cost)),
           "v1_same_games": packed(stage1.learn(every, cost, False)),
           "v1_judged": [[*k.split("|", 1), w] for k, w in judged.items()],
           "shuffled": [packed(learn(stage1.shuffled(rows, rng), cost)) for _ in range(stage1.SHUFFLES)],
           "older": [{**listed(r), "won": r["f"][5], "v2": float(p)} for r, p in zip(rows, unseen(rows, cost))]}
    _new(folder(data_dir) / "frozen.json", out)
    log(f"Version 2 learned from {len(rows):,} complete-board fights of {len(games):,} open games (of {len(every):,} fights). "
        f"sha256 {_sha(folder(data_dir) / 'frozen.json')}")
    return out


# ---------- the new fights ----------

def usable(g):
    return ((g["ended"] or 0) >= CLEAN_FROM and patches.set_number(g["set"]) == patches.SET and not g["stamp"]["uncertain"]
            and g["stamp"]["period"] == patches.TABLE[-1][1] and not stage1.mixed(g))


def blinded(g):
    """A game without what tells how it or a fight ended: a known result reads 0, a known chance 0.5."""
    return {**{k: g[k] for k in ("id", "player", "ended", "set", "stamp")},
            "rounds": [{**{k: r[k] for k in ("r", "kind", "me", "op", "tr", "op_tr", "seen") if k in r},
                        "won": None if r["won"] is None else 0, "mt": None if r["mt"] is None else .5} for r in g["rounds"]]}


def new_rows(data_dir, only=None):
    """The new complete-board fights, blinded. The lock covers these games; as in `samespot.blind`, nothing here can answer
    the question, so it is not an opening. `only`: a set of game ids. A fight with a unit nobody has a price for is left out."""
    if any(lock.manifest(data_dir)["stores"][s]["from"] > CLEAN_FROM for s in STORES):
        raise lock.Locked("the lock starts after 26 December, so some new games were already open")
    cost = _read(folder(data_dir) / "frozen.json")["cost"]
    games = [blinded(g) for s in STORES for g in lock._split(data_dir, s, True)
             if usable(g) and (only is None or g["id"] in only)]
    return [r for r in rows_of(games) if priced(r["f"][1], r["f"][3], cost)]


def listed(r):
    k, me, tr, op, op_tr, _ = r["f"]
    return {"key": r["key"], "round": k, "me": me, "traits": tr, "opponent": op, "opponent_traits": op_tr}


def make_list(data_dir, log=print):
    """Fix the fights to be judged, once there are enough. The simulator gets this file: boards, no results."""
    rows = new_rows(data_dir)
    if len(rows) < WAIT:
        raise lock.Locked(f"{len(rows):,} new complete-board fights, {WAIT:,} are needed")
    _new(folder(data_dir) / "new-fights.json", [listed(r) for r in rows])
    log(f"{len(rows):,} fights of {len({r['game'] for r in rows})} games listed")


# ---------- the single judging ----------

def _logit(p):
    p = np.clip(np.asarray(p, float), .01, .99)
    return np.log(p / (1 - p))


def mix(older, sim):
    """The two weights of version 2 and the simulator, learned on older fights. No constant: both sides count alike."""
    use = [r for r in older if sim.get(r["key"]) is not None]
    y = np.array([r["won"] for r in use])
    if len(use) < stage1.MIN_SAID or len(set(y.tolist())) < 2:
        raise ValueError("too few older fights with a simulator chance to learn the mixing weights")
    x = np.c_[_logit([r["v2"] for r in use]), _logit([sim[r["key"]] for r in use])]
    return LogisticRegression(C=1e6, fit_intercept=False).fit(x, y).coef_[0]


def better(value, lobby, player):
    """A difference with its ranges; `yes` when both lie above zero."""
    out = {"by": value(np.ones(len(lobby))), "games": stage1.spread(lobby, value), "players": stage1.spread(player, value)}
    return dict(out, yes=out["games"][0] > 0 and out["players"][0] > 0)


def less(p, q, y):
    """How much lower the Brier score of p is than that of q, as a function of the weights."""
    d = (q - y) ** 2 - (p - y) ** 2
    return lambda w: float((w * d).sum() / w.sum())


def score(rows, kept, sim):
    """Everything the judging says. rows: the new fights with their results."""
    f, y = [r["f"] for r in rows], np.array([r["f"][5] for r in rows], float)
    lobby, player, one = [r["lobby"] for r in rows], [r["player"] for r in rows], np.ones(len(rows))
    cost = kept["cost"]
    said = lambda weights: unpacked(weights, cost).win(f)
    p = said(kept["v2"])
    base = np.array([stage1.worth(x[1], cost) - stage1.worth(x[3], cost) for x in f], float)
    out = {**stage1.judge_fights(p, base, y, lobby, player), "brier": float(np.mean((p - y) ** 2))}
    nothing = [stage1.auc(said(w), y, one) for w in kept["shuffled"]]
    out["shuffled"] = {"mean": float(np.mean(nothing)), "low": min(nothing), "high": max(nothing)}
    out["marks"], out["version 1"] = stage1.marks(out), {}
    for name in ("v1_judged", "v1_same_games"):
        q = said(kept[name])
        got = out["version 1"][name] = {
            "auc": stage1.auc(q, y, one), "brier": float(np.mean((q - y) ** 2)),
            "auc_gain": better(lambda w: stage1.auc(p, y, w) - stage1.auc(q, y, w), lobby, player),
            "brier_gain": better(less(p, q, y), lobby, player)}
        out["marks"][f"better than {name}"] = got["auc_gain"]["yes"] and got["brier_gain"]["yes"]
    out["state"] = "ok" if all(out["marks"].values()) else "off"

    weights = mix(kept["older"], sim)
    at = [i for i, r in enumerate(rows) if r["hint"] is not None and sim.get(r["key"]) is not None]
    out["three"] = {"n": len(at), "weights": [float(w) for w in weights]}
    if at:
        z = _logit([sim[rows[i]["key"]] for i in at])
        three = {"version 2": p[at], "with simulator": 1 / (1 + np.exp(-(weights[0] * _logit(p[at]) + weights[1] * z))),
                 "MetaTFT": np.array([rows[i]["hint"] for i in at], float)}
        own = [lobby[i] for i in at], [player[i] for i in at]
        out["three"]["brier"] = {k: float(np.mean((v - y[at]) ** 2)) for k, v in three.items()}
        out["three"]["lower by"] = {f"{a} than {b}": better(less(three[a], three[b], y[at]), *own) for a, b in
                                    (("with simulator", "version 2"), ("version 2", "MetaTFT"), ("with simulator", "MetaTFT"))}
    return out


def lines(o):
    s, t = o["said_70"], o["three"]
    span = lambda r: f"{r[0]:+.4f} to {r[1]:+.4f}"
    diff = lambda d: f"{d['by']:+.4f} (over games {span(d['games'])}, over players {span(d['players'])})"
    out = [f"VERSION 2, complete boards only: {o['state']}. {o['n']:,} new fights. AUC {o['auc']:.3f}, board cost {o['cost_auc']:.3f}, "
           f"gain {o['gain']:+.3f} (over games {span(o['gain_games'])}, over players {span(o['gain_players'])}). Brier {o['brier']:.4f}.",
           f"  Said about 70%: held {s['held']:.1%} of {s['n']} ({s['range'][0]:.1%} to {s['range'][1]:.1%})." if s["n"]
           else "  Never said 70%.",
           f"  Learned from shuffled results: AUC {o['shuffled']['mean']:.3f} ({o['shuffled']['low']:.3f} to {o['shuffled']['high']:.3f})."]
    out += [f"  Against {k}: AUC {v['auc']:.3f}, better by {diff(v['auc_gain'])}; Brier {v['brier']:.4f}, lower by "
            f"{diff(v['brier_gain'])}." for k, v in o["version 1"].items()]
    out += ["  " + ", ".join(f"{k}: {'yes' if v else 'NO'}" for k, v in o["marks"].items()),
            f"THREE CHANCES on the same {t['n']:,} fights; mixing weights {t['weights'][0]:.2f} for version 2, "
            f"{t['weights'][1]:.2f} for the simulator."]
    if t["n"]:
        out.append("  Brier score: " + ", ".join(f"{k} {v:.4f}" for k, v in t["brier"].items()) + ".")
        out += [f"  {k}, lower by {diff(v)}: {'better' if v['yes'] else 'no difference shown'}" for k, v in t["lower by"].items()]
    return out


def judge(data_dir, who, ok, log=print):
    """Once. Everything that can be missing is read first; then `begun.json` is written, and from there on it is used up."""
    at = folder(data_dir)
    if not who.strip() or not ok.strip():
        raise lock.Locked("the judging needs a name, and the lead's words that allow opening these games")
    if (at / "begun.json").exists() or any(o["why"] == WHY for o in lock.openings(data_dir)):
        raise lock.Locked("version 2 was already judged, or a judging was begun")
    if _sha(at / "frozen.json") != FROZEN:
        raise lock.Locked("frozen.json is not the committed version 2")
    kept, wanted, sim = (_read(at / n) for n in ("frozen.json", "new-fights.json", "simulator.json"))
    keys = {r["key"] for r in wanted}
    ids = {k.split(" ")[0] for k in keys}
    if len(keys) < WAIT:
        raise lock.Locked("the list is too short")
    lost = (keys | {r["key"] for r in kept["older"]}) - set(sim)
    wrong = [k for k, v in sim.items() if v is not None and not 0 <= v <= 1]
    if lost or wrong:
        raise lock.Locked(f"simulator.json: {len(lost)} fights missing (write null where it cannot say), {len(wrong)} not a chance")
    mix(kept["older"], sim)
    text = lambda rs: {r["key"]: json.dumps(r) for r in rs}
    if text(listed(r) for r in new_rows(data_dir, ids)) != text(wanted):
        raise lock.Locked("the stored fights are no longer those of the list")
    _new(at / "begun.json", {"at": time.time(), "who": who, "ok": ok, "games": sorted(ids), "frozen": FROZEN,
                             "simulator": _sha(at / "simulator.json"), "list": _sha(at / "new-fights.json"),
                             "code": _sha(Path(__file__))})
    try:
        rows = rows_of([g for s in STORES for g in lock.opened(data_dir, s, who, WHY, ids)])
        rows = [r for r in rows if r["key"] in keys]
        if {r["key"] for r in rows} != keys:
            raise ValueError("fights lost")
        out = score(rows, kept, sim)
        _new(at / "result.json", out)
    except BaseException as exc:                # its message may hold a result, so only its kind and place are shown
        last = traceback.extract_tb(exc.__traceback__)[-1]
        raise RuntimeError(f"the judging crashed ({type(exc).__name__} at {Path(last.filename).name}:{last.lineno}). Nothing was "
                           f"printed; result written: {(at / 'result.json').exists()}. It stays blocked until the lead decides") from None
    for x in lines(out):
        log(x)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=("freeze", "count", "list", "judge"))
    ap.add_argument("--data", default="/data")
    ap.add_argument("--who", default="")
    ap.add_argument("--ok", default="")
    a = ap.parse_args()
    if a.what == "freeze":
        freeze(a.data)
    elif a.what == "count":
        rows = new_rows(a.data)
        print(f"{len(rows):,} new complete-board fights of {len({r['game'] for r in rows})} games; {WAIT:,} are needed")
    elif a.what == "list":
        make_list(a.data)
    else:
        judge(a.data, a.who, a.ok)


if __name__ == "__main__":
    main()
