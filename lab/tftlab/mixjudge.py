"""The single judging of the combined fight model (`fightmix.py`: a fight simulator + version 2), beside version 2's own.

    python -m tftlab.mixjudge collect --blocks DIR            (the simulator's answers for the listed fights, one file)
    python -m tftlab.mixjudge judge --folder DIR --who NAME --ok "the lead's words"        (once, ever, both models)

THE JUDGING. All of this stood here, committed, before any new game was read.
  Fights: the list of `stage1b.py` and nothing else: 6000 or more whole-board fights of the running patch, in games that
  ended from 26 December 2026 00:00 UTC. One opening serves both models; version 2 is scored first, by its own unchanged
  code. `stage1b judge` alone would use the opening up, so run this one instead.
  The mix passes when both hold:
    1. against MetaTFT, on the listed fights that have MetaTFT's number: the mix's Brier score is not higher, and the upper
       end of the 95% range of (mix minus MetaTFT) is at most +0.005;
    2. against version 2, on all listed fights: the 95% range of (mix minus version 2) is wholly below zero.
  Ranges: whole lobbies drawn again, 4000 times. Early, middle and late are shown and not judged; when late is worse than
  MetaTFT, the text says so.
  A fight the simulator could not play, or without recorded places, stays in: there the mix is version 2's chance. Such
  fights are counted. Version 2's chance is the one its own judging uses, from the recorded boards and traits.
  `frozen.json` in the simulators' folder holds the weights, the settings and a mark of every file the simulator is made of.
  A changed file stops the judging before anything is opened.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path
from unittest import mock

import numpy as np

from . import blocks, fightmix, lock, stage1b

FROZEN = "8aa40fea6f3ed8bf61e87cc4353fe15834779397631de508c43b23ba38c4900e"  # sha256 of the simulators' folder's frozen.json; no other is taken
ROOM = .005
DRAWS, SEED = 4000, 5
ANSWERS, RESULT = "mix-simulator.json", "mix-result.json"


# ---------- what is frozen ----------

def tree(path):
    """One mark for a file, or for a folder with everything in it except its git history."""
    path = Path(path)
    if path.is_file():
        return stage1b._sha(path)
    h = hashlib.sha256()
    for f in sorted((p for p in path.rglob("*") if p.is_file()), key=lambda p: p.relative_to(path).as_posix()):
        name = f.relative_to(path).as_posix()
        if name.split("/")[0] != ".git":
            h.update(f"{name} {stage1b._sha(f)}\n".encode())
    return h.hexdigest()


def frozen(folder):
    folder = Path(folder)
    if stage1b._sha(folder / "frozen.json") != FROZEN:
        raise lock.Locked("frozen.json is not the committed mix")
    kept = stage1b._read(folder / "frozen.json")
    changed = [n for n, mark in kept["files"].items() if not (folder / n).exists() or tree(folder / n) != mark]
    if changed:
        raise lock.Locked(f"changed since the freeze: {', '.join(changed)}")
    if kept["version 2"] != stage1b.FROZEN:
        raise lock.Locked("the mix was frozen with another version 2")
    return kept


# ---------- the score ----------

def chances(rounds, v2, sim, weights):
    """The mix for each fight; version 2 alone where the simulator has no answer."""
    return np.array([p if s is None else fightmix.mixed({"hao": s, "v2": p}, weights[fightmix.phase(r)])
                     for r, p, s in zip(rounds, v2, sim)], float)


def spread(d, lobby):
    """Mean difference and its 95% range, whole lobbies drawn again."""
    _, i = np.unique(np.asarray(lobby, str), return_inverse=True)
    s, n = np.bincount(i, d), np.bincount(i)
    w = np.random.default_rng(SEED).integers(0, len(n), (DRAWS, len(n)))
    low, high = np.percentile(s[w].sum(1) / n[w].sum(1), (2.5, 97.5))
    return {"n": len(d), "lobbies": len(n), "by": float(np.mean(d)), "range": [float(low), float(high)]}


def score(rows, v2, sim, weights):
    """rows: fights with their results, as `stage1b.rows_of` gives them. v2: version 2's chance for each."""
    y, rounds = np.array([r["f"][5] for r in rows], float), [r["f"][0] for r in rows]
    lobby, v2 = np.array([str(r["lobby"]) for r in rows]), np.asarray(v2, float)
    answer = [sim[r["key"]] for r in rows]
    mix = chances(rounds, v2, answer, weights)
    meta = np.array([np.nan if r["hint"] is None else r["hint"] for r in rows], float)
    has, part = ~np.isnan(meta), np.array([fightmix.phase(r) for r in rounds])
    miss = {"mix": (mix - y) ** 2, "version 2": (v2 - y) ** 2, "MetaTFT": (meta - y) ** 2}
    out = {"n": len(rows), "not played": sum(a is None for a in answer), "no MetaTFT number": int((~has).sum()), "parts": {}}
    for name, at in [("all", np.ones(len(rows), bool))] + [(p, part == p) for p in ("early", "middle", "late")]:
        both = at & has
        if not both.any():
            continue
        out["parts"][name] = {
            "brier": {k: float(np.mean(v[both] if k == "MetaTFT" else v[at])) for k, v in miss.items()},
            "minus MetaTFT": spread((miss["mix"] - miss["MetaTFT"])[both], lobby[both]),
            "minus version 2": spread((miss["mix"] - miss["version 2"])[at], lobby[at])}
    a = out["parts"]["all"]
    out["marks"] = {"as good as MetaTFT": a["minus MetaTFT"]["by"] <= 0 and a["minus MetaTFT"]["range"][1] <= ROOM,
                    "better than version 2": a["minus version 2"]["range"][1] < 0}
    out["state"] = "ok" if all(out["marks"].values()) else "off"
    return out


def lines(o):
    text = lambda d: f"{d['by']:+.4f} ({d['range'][0]:+.4f} to {d['range'][1]:+.4f}, {d['n']:,} fights, {d['lobbies']:,} lobbies)"
    out = [f"THE MIX: {o['state']}. {o['n']:,} fights; {o['not played']} the simulator could not play (version 2 alone "
           f"there), {o['no MetaTFT number']} without MetaTFT's number.",
           "  " + ", ".join(f"{k}: {'yes' if v else 'NO'}" for k, v in o["marks"].items())]
    for name, p in o["parts"].items():
        out.append(f"  {name}{'' if name == 'all' else ', not judged'}: Brier " + ", ".join(f"{k} {v:.4f}" for k, v in
                   p["brier"].items()) + f". Mix minus MetaTFT {text(p['minus MetaTFT'])}, minus version 2 {text(p['minus version 2'])}.")
    late = o["parts"].get("late")
    if late and late["minus MetaTFT"]["by"] > 0:
        sure = late["minus MetaTFT"]["range"][0] > 0
        out.append(f"  LATE IS WORSE THAN METATFT by {late['minus MetaTFT']['by']:.4f}" + ("." if sure else
                   "; its range includes zero, so this may be chance."))
    return out


# ---------- the single judging ----------

def collect(data_dir, folder, log=print):
    """One chance per listed fight, the mean of the fight as recorded and mirrored; null where there is none."""
    at = stage1b.folder(data_dir)
    keys = {r["key"] for r in stage1b._read(at / "new-fights.json")}
    got = {f"{x['id']} {x['r']}": (x["sim"] + x["mir"]) / 2 if "sim" in x else None for x in blocks.read(folder)}
    out = {k: got.get(k) for k in sorted(keys)}
    stage1b._new(at / ANSWERS, out)
    log(f"{len(out):,} listed fights, {sum(v is None for v in out.values())} without an answer")


def judge(data_dir, folder, who, ok, log=print):
    """Both models, once. All that can be missing is read before `stage1b.judge` opens anything."""
    at, kept = stage1b.folder(data_dir), frozen(folder)
    if (at / RESULT).exists():
        raise lock.Locked("the mix was already judged")
    sim, keys = stage1b._read(at / ANSWERS), {r["key"] for r in stage1b._read(at / "new-fights.json")}
    wrong = [k for k, v in sim.items() if v is not None and not 0 <= v <= 1]
    if set(sim) != keys or wrong:
        raise lock.Locked(f"{ANSWERS}: not the listed fights, or {len(wrong)} answers that are not a chance")
    own, said = stage1b.score, []

    def both(rows, two, outside):
        out = own(rows, two, outside)                              # version 2 first; nothing below can change or stop it
        try:
            v2 = stage1b.unpacked(two["v2"], two["cost"]).win([r["f"] for r in rows])
            mine = score(rows, v2, sim, kept["weights"])
            stage1b._new(at / RESULT, dict(mine, at=time.time(), who=who, ok=ok, frozen=FROZEN,
                                           simulator=stage1b._sha(at / ANSWERS), code=stage1b._sha(Path(__file__))))
            said.extend(lines(mine))
        except Exception as exc:                                   # its message may hold a result
            said.append(f"THE MIX: its scoring crashed ({type(exc).__name__}). No result; the lead decides")
        return out

    with mock.patch.object(stage1b, "score", both):
        out = stage1b.judge(data_dir, who, ok, log)
    for x in said:
        log(x)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=("collect", "judge"))
    ap.add_argument("--data", default="/data")
    ap.add_argument("--folder", default="/job")
    ap.add_argument("--blocks", default="/out/blocks")
    ap.add_argument("--who", default="")
    ap.add_argument("--ok", default="")
    a = ap.parse_args()
    if a.what == "collect":
        collect(a.data, a.blocks)
    else:
        judge(a.data, a.folder, a.who, a.ok)


if __name__ == "__main__":
    main()
