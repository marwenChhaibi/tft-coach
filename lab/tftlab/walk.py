"""One finished game, walked through round by round: the start, what challengers did there, the plan, what was done.

    python -m tftlab.walk --recordings DIR --out FILE  [--data /data]

Private: for after a game, never live. It says what is usual, never what is better, and never uses a final place.
Nothing here is judged or learned anew: every part is the frozen one of join.py, learned from the challenger games alone.
What the plan may be used for is fixed in USE: no plan at 3-5, no planned rolls at 3-2, never a planned board or item holder.
"had" shows the gold and health the round began with; "read by the parts" is what the challenger table and the plan went by. Since the gold
repair of 27 December 2026 (choice.inputs) both hold the same gold. Before it the parts read it 1 too high after most won fights and 1 to 3
too low after monsters.
"""
from __future__ import annotations

import argparse
import collections
import json
import sqlite3
from pathlib import Path

from tftcoach import metatft

from . import choice, costs, fights, join, lock, names, offers, rolls, shop

USE = {"3-2": ("level", "gold"), "3-5": (), **{r: ("level", "gold", "rolls") for r in ("4-1", "4-2", "4-5", "5-1")}}
CLEAR = 70                                                  # per cent of the games: what the earlier pages call a clear habit


# ---------- which game ----------

def rebuilt(game, opened, price):
    """{round: the spot as join.py makes it, or why it cannot be used}. A purchase of experience must be certain too."""
    out = {}
    for r in join.ROUNDS:
        s = join.spot(game, opened, r, price)
        s = s if isinstance(s, str) else s[0]
        out[r] = s if isinstance(s, str) or s["sure"] else "unsure experience"
    return out


def newest(games_, opened, price):
    """The latest game with all six rounds -> (game, its spots, {reason: later games passed over}). Only dates and gaps decide."""
    over = collections.Counter()
    for g in sorted(games_, key=lambda g: (g["ended"], g["id"]), reverse=True):
        here = rebuilt(g, opened.get(g["id"]), price)
        bad = [f"{r}: {s}" for r, s in here.items() if isinstance(s, str)]
        if not bad:
            return g, here, dict(over)
        over["; ".join(bad)] += 1
    raise SystemExit("no game with all six rounds")


# ---------- one round ----------

def found(game, x):
    """Gold and health as the round began. Only inside rolls.at(round). The recorded gold already holds the win, and a streak pays
    after monsters too: the same reading as value.spot."""
    gold = choice.before(game)[-1]["gold"]
    health = next((r["hp0"] for r in game["rounds"] if r["r"] == choice.ROUND), None)
    return {"gold": gold + shop.income(gold, x["streak"]), "health": x["health"] if health is None else health}


def similar(rows, s):
    """What challengers did at the same level and in the same ten of gold. Too few games: said so, nothing wider is taken."""
    same = [x for x in rows if choice.cell(x) == choice.cell(s)]
    did = collections.Counter(x["choice"] for x in same)
    n, players = len(same), len({x["player"] for x in same})
    most = max(choice.CHOICES, key=lambda c: did[c]) if same else None
    enough = n >= choice.GAMES and players >= choice.PLAYERS
    return {"games": n, "players": players, "did": {c: did[c] for c in choice.CHOICES}, "enough": enough, "most": most,
            "clear": enough and 100 * did[most] >= CLEAR * n}


def word(there, did):
    if there["enough"] and there["did"].get(did) == there["did"][there["most"]]:
        return "usual"
    return "unusual" if there["clear"] else "can't say"


def planned(spots_, all_, data, off):
    """{round: {number: (planned, average miss)}}: the middle of the plans as in join.answers, only the numbers in USE."""
    runs, out = join.play(spots_, all_["brain"], all_, data), {}
    regular = {u for v in all_["pool"].values() for u in v}
    if any(join.broken(run, regular) for run in runs):
        raise SystemExit("a plan breaks the rules")
    for i, s in enumerate(spots_):
        mine, loot = runs[i * join.TIMES:(i + 1) * join.TIMES], all_["rules"][s["round"]].loot
        said = {"level": [run.level for run in mine], "gold": [run.purse + loot for run in mine], "rolls": [run.rolled for run in mine]}
        out[s["round"]] = {k: (join.middle(said[k]), off[s["round"]][k]) for k in USE[s["round"]]}
    return out


def walk(game, here, data, all_, off):
    """One dict per round."""
    if any(game["player"] == x["player"] or game["id"] == x["id"] for v in data["choice"].values() for x in v):
        raise SystemExit("this game or its player is among those the parts learn from")
    plan, out = planned([dict(here[r], n=0) for r in join.ROUNDS if USE[r]], all_, data, off), []
    for r in join.ROUNDS:
        s = here[r]
        with rolls.at(r):
            did, start = choice.done(game), found(game, s["x"])
        there = similar(data["choice"][r], s["x"])
        out.append({"round": r, "had": {"level": s["x"]["level"], **start, "missing": s["x"]["missing"]},
                    "read by the parts": {k: s["x"][k] for k in start}, "same ten of gold": start["gold"] // 10 == s["x"]["gold"] // 10, "board": s["board"], "bench": s["bench"],
                    "challengers": there, "chances": dict(zip(choice.CHOICES, all_["brain"]["choice"][r].predict([s["x"]])[0].tolist())),
                    "plan": plan.get(r, {}), "did": did, "end": dict(zip(join.NUMBERS, s["real"])), "word": word(there, did)})
    return out


def misses(result):
    """{round: {number: how far the plan was off on average}} from the one judged run."""
    return {r: {k: result["rounds"][r][k]["average miss"][join.SIDES.index("brain")] for k in join.NUMBERS} for r in join.ROUNDS}


# ---------- reading ----------

def recordings(data_dir, folder, wanted):
    """{id: raw recording} of these open games. A locked one is dropped before anything but its date is looked at."""
    end, who, out = lock.manifest(data_dir)["stores"]["mine"]["from"], names.Hasher(data_dir), {}
    for f in Path(folder).rglob("*"):
        if not f.is_file():
            continue
        try:
            g = metatft.decode(f.read_bytes())
        except Exception:                                   # the folder also holds files that are not games
            continue
        if not isinstance(g, dict) or metatft._int(g.get("datetime"), 0) / 1000 >= end:
            continue
        c = fights.compact(g, "mine", who)
        if c and c["id"] in wanted and [r["me"] for r in c["rounds"]] == [r["me"] for r in wanted[c["id"]]["rounds"]]:
            out[c["id"]] = g
    return out


def ranked(data_dir):
    """Your open ranked games of the period the parts were learned on, without their final place."""
    db = sqlite3.connect(f"file:{data_dir}/tft.db?mode=ro&immutable=1", uri=True)
    queue = dict(db.execute("select match_id, queue_id from matches"))
    db.close()
    return {g["id"]: {k: v for k, v in g.items() if k != "place"} for g in lock.games(data_dir, "mine")
            if g["stamp"].get("period") == choice.PERIOD and not g["stamp"].get("uncertain") and str(queue.get(g["id"])) == metatft.RANKED}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="/data")
    ap.add_argument("--recordings", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    join.same_code(a.data)
    price, mine = costs.prices(costs.load(a.data)), ranked(a.data)
    raws = recordings(a.data, a.recordings, mine)
    game, here, over = newest(mine.values(), {i: offers.shops(g) for i, g in raws.items()}, price)
    print("open ranked games", len(mine), "with a recording", len(raws), "chosen", game["id"], game["ended"], "later ones passed over", over, flush=True)
    data, _ = join.load(a.data)
    off = misses(json.loads((join.folder(a.data) / "result.json").read_text(encoding="utf-8")))
    out = {"id": game["id"], "ended": game["ended"], "passed over": over, "rounds": walk(game, here, data, join.learned(data), off)}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out))


if __name__ == "__main__":
    main()
