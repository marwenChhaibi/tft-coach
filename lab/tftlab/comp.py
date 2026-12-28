"""Does a comp work? Asked of real games, with how sure the answer is.

    python -m tftlab.comp ask   --hold Jax,Seraphine --at 3-2 [--rival none|seen] [--gold 50-] [--health 70-] [--sim FILE]
    python -m tftlab.comp grade --at 3-2        (how often were its own ranges right, on later games?)

Everyone who HELD the units at that round counts, also those who then failed. Sorting by the final board would keep
mostly the people for whom it worked. They are compared with the other players of the same patch, after allowing for
health, gold, level and experience one round earlier, and for how good each player is.

A gap is in places, minus is better. Each raw gap is pulled towards what is normal for a unit at that round
(`normal`): with few games most of a big gap is luck. A simulator's forecast can move that starting point, by as much
as it has earned on the other units: a useless simulator gets little weight, not always exactly 0. With a forecast, the
answer also carries what may be said about comps from that round (`season.ranking`).

`skill` tells how well the check foretells players it has not seen. Without skill at that round it never says "works".

What it says: players who hold this finish better or worse. It cannot prove that holding it is the reason.
Open games only (lock.games). Nothing here opens a locked game.
"""
from __future__ import annotations

import argparse
import json
import math
import re

import numpy as np

from . import lock, season

SAME = 0.3            # places: a gap smaller than this makes no practical difference
SURE = 0.9
MIN_GAMES = 25        # holders, and others, before anything is said
PLAYER_PULL = 20.0    # a player's own average counts fully only with many more games than this
Z80 = 1.2816
WIDEN = 1.2           # without it the 80% ranges held 74-79% of the time on other players (3-2, 4-2, 5-1; 60 splits)
SPLITS = 12           # random splits of the players behind `skill`


def short(unit):
    """"DA_Jax19" and "TFT19_Jax" -> "jax"."""
    return re.sub(r"^[A-Z]+\d*_(19_)?|(?<=[a-zA-Z])19", "", unit).lower().replace("_", "")


def held(rnd):
    """{unit: copies} on the board and the bench."""
    out = {}
    for u in [*rnd["me"], *(rnd.get("bench") or [])]:
        k = short(u[0])
        out[k] = out.get(k, 0) + 3 ** (u[1] - 1)
    return out


def spots(games, at, period):
    """One row per game that reached round `at`: the state one round earlier, what is held, which units rivals showed."""
    out = []
    for g in games:
        if g["stamp"]["period"] != period or g["stamp"]["uncertain"] or not 1 <= (g.get("place") or 0) <= 8:
            continue
        rounds = {}
        for x in g["rounds"]:
            rounds.setdefault(x["r"], x)
        labels = list(rounds)
        if at not in rounds or not labels.index(at):
            continue
        i = labels.index(at)
        now, before = rounds[at], rounds[labels[i - 1]]
        state = [before.get(k) for k in ("hp1", "gold", "lvl", "xp")]
        if None in state or not now.get("me") or now.get("bench") is None:
            continue
        rivals = {short(u[0]) for r in labels[:i] if r[0] != "1" for u in rounds[r].get("op") or []}
        out.append({"id": g["id"], "ended": g["ended"], "player": g["player"], "place": g["place"], "state": state,
                    "held": held(now), "rivals": rivals, "final": {short(u[0]) for u in (rounds[labels[-1]].get("me") or [])}})
    return sorted(out, key=lambda s: (s["ended"], s["id"]))


def holds(s, units, copies=1):
    return all(s["held"].get(u, 0) >= copies for u in units)


def fits(s, rival=None, gold=None, health=None, units=()):
    """Is this spot inside the question's conditions? gold and health: (lowest, highest)."""
    seen = bool(s["rivals"] & set(units))
    return ((rival is None or seen == (rival == "seen"))
            and (gold is None or gold[0] <= s["state"][1] <= gold[1])
            and (health is None or health[0] <= s["state"][0] <= health[1]))


def smooth(rows, extra=None):
    """A function that takes out of a column what health, gold, level, experience and the player explain, and `extra` columns."""
    x = np.array([s["state"] for s in rows], float)
    x = x if extra is None else np.c_[x, extra]
    x = (x - x.mean(0)) / np.where(x.std(0) > 0, x.std(0), 1)
    x = np.c_[np.ones(len(rows)), x, x[:, :2] ** 2]
    names = {p: i for i, p in enumerate(sorted({s["player"] for s in rows}))}
    who = np.zeros((len(rows), len(names)))
    who[np.arange(len(rows)), [names[s["player"]] for s in rows]] = 1
    a = np.c_[x, who]
    pull = np.diag([1e-6] * x.shape[1] + [PLAYER_PULL] * len(names))
    solve = np.linalg.solve(a.T @ a + pull, a.T)
    return lambda v: v - a @ (solve @ v)


def gap(rows, mark, clean=None, lobby=None):
    """(gap in places, its error) of the marked rows against the rest; the error counts each player once.
    With `lobby` {game id: lobby} it also counts each lobby once, and the largest error is the one used."""
    mark = np.asarray(mark, float)
    n = mark.sum()
    if n < MIN_GAMES or len(rows) - n < MIN_GAMES:
        return None
    clean = clean or smooth(rows)
    y, h = clean(np.array([s["place"] for s in rows], float)), clean(mark)
    b = float(h @ y / (h @ h))
    score, shared = {}, {}
    for s, v in zip(rows, h * (y - b * h)):
        score[s["player"]] = score.get(s["player"], 0.0) + v
        if lobby is not None:
            shared[lobby[s["id"]]] = shared.get(lobby[s["id"]], 0.0) + v
    k = len(score)
    by_player = sum(v * v for v in score.values()) * k / max(k - 1, 1)
    by_game = float(((h * (y - b * h)) ** 2).sum())
    by_lobby = sum(v * v for v in shared.values()) * len(shared) / max(len(shared) - 1, 1)
    return b, WIDEN * math.sqrt(max(by_player, by_game, by_lobby)) / float(h @ h)      # the most careful of them


def every_unit(rows, copies=2):
    """{unit: (gap, error)} for each unit enough players hold `copies` of."""
    clean = smooth(rows) if rows else None
    out = {}
    for u in sorted({u for s in rows for u in s["held"]}):
        r = gap(rows, [holds(s, (u,), copies) for s in rows], clean)
        if r:
            out[u] = r
    return out


def normal(gaps, sim=None):
    """How different are units really, once luck is taken out? [(chance, weight of the simulator, spread)].

    Every pair is kept with the chance the raw gaps give it, not only the best one: treating a guessed spread as exact
    makes the ranges too narrow. No simulator forecast for a unit counts as "no idea" (0).
    """
    b = np.array([v[0] for v in gaps.values()])
    e = np.array([v[1] for v in gaps.values()])
    f = np.array([(sim or {}).get(u, 0.0) for u in gaps])
    grid = [(w, t) for w in (np.linspace(0, 1.5, 31) if sim else [0.0]) for t in np.linspace(0.02, 1.5, 75)]
    like = np.array([-0.5 * float((np.log(e ** 2 + t * t) + (b - w * f) ** 2 / (e ** 2 + t * t)).sum()) for w, t in grid])
    chance = np.exp(like - like.max())
    chance /= chance.sum()
    return [(float(c), float(w), float(t)) for c, (w, t) in zip(chance, grid) if c > 1e-6]


def average(known, i):
    return sum(k[0] * k[i] for k in known) / sum(k[0] for k in known)


def pull(raw, error, known, forecast=0.0):
    """[(chance, gap, error)]: the answer under each pair of `normal`, once its starting point is counted in."""
    out = []
    for c, w, t in known:
        part = t * t / (t * t + error ** 2)
        start = w * forecast
        out.append((c * math.exp(-0.5 * (raw - start) ** 2 / (t * t + error ** 2)) / math.sqrt(t * t + error ** 2),
                    start + part * (raw - start), math.sqrt(part) * error))
    total = sum(o[0] for o in out)
    return [(c / total, m, e) for c, m, e in out]


def below(x, answer):
    """The chance that the true gap is under x."""
    return sum(c * 0.5 * (1 + math.erf((x - m) / e / math.sqrt(2))) for c, m, e in answer)


def middle(answer):
    """(average, error) of the whole answer."""
    m = sum(c * m for c, m, _ in answer)
    return m, math.sqrt(sum(c * (e * e + (x - m) ** 2) for c, x, e in answer))


def limits(answer, part=0.8):
    """The range that holds the true gap with this chance."""
    def at(p):
        lo, hi = -9.0, 9.0
        for _ in range(50):
            x = (lo + hi) / 2
            lo, hi = (x, hi) if below(x, answer) < p else (lo, x)
        return (lo + hi) / 2
    return at((1 - part) / 2), at((1 + part) / 2)


def verdict(answer, error):
    """(answer, how sure). `error` is the raw one: "no real difference" must come from games, not from the start."""
    better = below(0, answer)
    same = below(SAME, answer) - below(-SAME, answer)
    if same >= SURE and error <= SAME / Z80:
        return "no real difference", same
    if better >= SURE:
        return "works better than average", better
    if better <= 1 - SURE:
        return "works worse than average", 1 - better
    return "can't say yet", max(better, 1 - better)


def needed(games, error):
    """How many holders in all would settle a gap of SAME places, or None when it is already precise enough."""
    want = SAME / Z80
    return None if error <= want else math.ceil(games * (error / want) ** 2)


def named(rows, unit):
    """The recorded names a typed name stands for: "seraphine" is any form of her when no unit is called just that."""
    known = {u for s in rows for u in [*s["held"], *s["rivals"], *s["final"]]}
    unit = short(unit)
    found = {unit} if unit in known else {u for u in known if u.startswith(unit)}
    if not found:
        raise SystemExit(f"no unit called {unit!r} in these games")
    return found


def rename(rows, units):
    """The same rows with every form of the asked units under the typed name."""
    to = {u: short(unit) for unit in units for u in named(rows, unit)}
    out = []
    for s in rows:
        have = {}
        for u, n in s["held"].items():
            have[to.get(u, u)] = have.get(to.get(u, u), 0) + n
        out.append({**s, "held": have, "rivals": {to.get(u, u) for u in s["rivals"]},
                    "final": {to.get(u, u) for u in s["final"]}})
    return out


def skill(games, at, period, sim=None):
    """How much better than "all units are equal" the check foretells OTHER players' results: 0 = no better, 1 = perfect.

    Their own luck is taken out of both misses first.
    """
    done = [g for g in (grade(games, at, period, sim, seed=s) for s in range(SPLITS)) if "miss" in g]
    if not done:
        return None
    miss, equal, luck = (sum(g[k] for g in done) for k in ("miss", "miss_if_all_equal", "miss_from_luck"))
    return 1 - miss / equal if equal <= luck else (equal - miss) / (equal - luck)


def ask(games, units, at, period, copies=1, sim=None, sim_gap=None, **conditions):
    """The answer for one comp in one situation, as a dict."""
    rows = spots(games, at, period)
    known = every_unit(rows)
    known = normal(known, sim) if len(known) >= 5 else None
    rows = rename(rows, units) if rows else rows
    units = tuple(short(u) for u in units)
    # a condition picks among the holders AND the others, so both sides are in the same situation
    rows = [s for s in rows if fits(s, units=units, **conditions)]
    mark = [holds(s, units, copies) for s in rows]
    mine = [s for s, m in zip(rows, mark) if m]
    out = {"units": units, "at": at, "period": period, "games": len(mine), "others": len(rows) - len(mine),
           "players": len({s["player"] for s in mine})}
    if sim is not None or sim_gap is not None:
        out["simulator_note"] = season.ranking(at)[1]
    if mine:
        out["place"] = float(np.mean([s["place"] for s in mine]))
        out["ended_on_it"] = float(np.mean([set(units) <= s["final"] for s in mine]))
    r = gap(rows, mark)
    if r is None or known is None:
        return {**out, "answer": "can't say yet", "why": f"needs {MIN_GAMES} games on each side"}
    answer = pull(*r, known, sim_gap or 0.0)
    word, sure = verdict(answer, r[1])
    good = skill(games, at, period, sim)
    if word.startswith("works") and (good is None or good <= 0):
        word = "only a lead: " + word.replace("works", "looks")
        out["why"] = "at this round the check does not foretell other players' results, so no \"works\" is given"
    return out | {"skill": good, "raw": r[0], "raw_error": r[1], "gap": middle(answer)[0], "range": limits(answer), "answer": word,
                  "sure": sure, "simulator_weight": average(known, 1), "games_needed": needed(len(mine), r[1])}


def grade(games, at, period, sim=None, part=0.6, seed=None):
    """Learn on some games, then look at the others: were the ranges right, and was pulling worth it?

    seed None: older games against newer ones. A number: a random split of the players instead, which leaves out drift.
    """
    rows = spots(games, at, period)
    if seed is None:
        cut = int(len(rows) * part)
        a, b = rows[:cut], rows[cut:]
    else:
        who = sorted({s["player"] for s in rows})
        mine = set(np.random.default_rng(seed).permutation(who)[:int(len(who) * part)])
        a, b = [s for s in rows if s["player"] in mine], [s for s in rows if s["player"] not in mine]
    old, new = every_unit(a), every_unit(b)
    both = [u for u in old if u in new]
    if len(both) < 5:
        return {"units": len(both), "answer": "too few games to grade"}
    known = normal(old, sim)
    hits, err, zero, raw, noise = 0, [], [], [], []
    for u in both:
        answer = pull(*old[u], known, (sim or {}).get(u, 0.0))
        later, le = new[u]
        # what the newer games should show: the answer, plus their own luck
        lo, hi = limits([(c, m, math.hypot(e, le)) for c, m, e in answer])
        hits += lo <= later <= hi
        mean = middle(answer)[0]
        err.append((later - mean) ** 2), zero.append(later ** 2), raw.append((later - old[u][0]) ** 2)
        noise.append(le ** 2)
    return {"units": len(both), "games": (len(a), len(b)), "spread": average(known, 2),
            "simulator_weight": average(known, 1), "in_80_range": hits / len(both), "miss": float(np.mean(err)),
            "miss_if_all_equal": float(np.mean(zero)), "miss_raw": float(np.mean(raw)), "miss_from_luck": float(np.mean(noise))}


def say(a):
    head = f"{' + '.join(a['units'])} held at {a['at']} (patch {a['period']}): {a['answer']}"
    if a.get("sure"):
        head += f", {a['sure']:.0%} sure" if a["answer"] != "can't say yet" else f" (leans one way, {a['sure']:.0%})"
    lines = [head, f"  {a['games']} games by {a['players']} players, against {a['others']} others in similar spots"]
    if "place" in a:
        lines.append(f"  average place {a['place']:.2f}; {a['ended_on_it']:.0%} still had these units at the end")
    if "gap" in a:
        lines.append(f"  gap {a['gap']:+.2f} places, 80% range {a['range'][0]:+.2f} to {a['range'][1]:+.2f}; before "
                     f"allowing for luck {a['raw']:+.2f} (minus is better)")
        if a["games_needed"]:
            lines.append(f"  about {a['games_needed']} games with these units would settle a {SAME}-place gap")
        if a["skill"] is not None:
            lines.append(f"  skill of this check at {a['at']}, on other players: {a['skill']:.0%} (0% = none)")
        lines.append(f"  the simulator's say: {a['simulator_weight']:.2f} (0 = none)")
    if a.get("why"):
        lines.append(f"  {a['why']}")
    if a.get("simulator_note"):
        lines.append(f"  simulator: {a['simulator_note']}")
    return "\n".join([*lines, "  Players who hold this finish so. It does not prove holding it is the reason."])


def between(text):
    """"50-" -> (50, inf); "-30" -> (-inf, 30); "20-50" -> (20, 50)."""
    lo, _, hi = text.partition("-")
    return float(lo or "-inf"), float(hi or "inf")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("what", choices=("ask", "grade"))
    ap.add_argument("--data", default="/data")
    ap.add_argument("--at", default="3-2")
    ap.add_argument("--period", default="19.2b")
    ap.add_argument("--hold", default="")
    ap.add_argument("--copies", type=int, default=1)
    ap.add_argument("--rival", choices=("none", "seen"))
    ap.add_argument("--gold", type=between)
    ap.add_argument("--health", type=between)
    ap.add_argument("--splits", type=int, default=0, help="grade: also this many random splits of the players")
    ap.add_argument("--sim", help="a JSON file {unit: gap in places the simulator expects}")
    ap.add_argument("--sim-gap", type=float, help="the simulator's gap for this very comp")
    a = ap.parse_args()
    games = lock.games(a.data, "challengers")
    sim = None
    if a.sim:
        with open(a.sim, encoding="utf-8") as f:
            sim = json.load(f)
    if a.what == "grade":
        if sim is not None:
            print("simulator:", season.ranking(a.at)[1])
        for seed in [None, *range(a.splits)]:
            print("older/newer" if seed is None else f"players {seed}", json.dumps(
                grade(games, a.at, a.period, sim, seed=seed), default=lambda v: round(v, 3)))
        return
    units = [u.strip() for u in a.hold.split(",") if u.strip()]
    if not units:
        ap.error("--hold needs at least one unit")
    print(say(ask(games, units, a.at, a.period, a.copies, sim, a.sim_gap, rival=a.rival, gold=a.gold, health=a.health)))


if __name__ == "__main__":
    main()
