"""Who wins between any two boards, and how much health does it cost? The combined fight model. NOT PROVEN.

    from tftlab.fightmix import Fights
    with Fights("/job", "/data") as f:
        f.win(boards_a, boards_b, "4-2")    ->  [{"win": 0.63, "lost_a": 3.1, "lost_b": 5.4, "notes": [...]}, ...]

boards_a[i] fights boards_b[i]. A board is a list of units: {"unit", "tier", "items", "loc"} as recordings write them, or
[unit, stars, items]. `loc` is a cell such as "A4" (A is the front row). Units without one are put where real players put
them most (`Places`). The stage is a round ("4-2"), or one per fight.

Fight simulators and the learned recipe (version 2) each give a chance; `frozen.json` in the simulators' folder says which
are used and with what weights, early, middle and late, and how many fights each board plays. Simulators, weights and the table of places stay outside this
repository. Each fight is played as given and with the rival mirrored. `lost_a` is what side A loses on average, a won
fight counting 0.
"""
from __future__ import annotations

import json
import math
import os
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

CELL = re.compile(r"^([A-D])_?([1-7])$")
SMALLEST = .003                                   # a simulator that always wins is still not certain
FEW_LOSSES = 5
PROGRAMS = {"hao": "hao.ts", "arena": "arena.cjs"}


def phase(label):
    s = int(label.split("-")[0])
    return "early" if s <= 3 else "middle" if s == 4 else "late"


def odds(p):
    p = min(max(p, SMALLEST), 1 - SMALLEST)
    return math.log(p / (1 - p))


def mixed(chances, weights):
    """{name: chance}, {name: weight} -> chance. Turned around, it gives exactly the other side's chance."""
    return 1 / (1 + math.exp(-sum(w * odds(chances[n]) for n, w in weights.items())))


def cost(win, sim_win, sim_lost, fights, stage, damage):
    """Average health lost: the chance to lose times the damage of a loss."""
    average, start, slope = damage["stages"][str(min(max(stage, 2), 6))]
    losses = (1 - sim_win) * fights
    seen = sim_lost * fights / losses if losses >= FEW_LOSSES else None
    a_loss = {"a": average, "b": average if seen is None else seen,
              "c": start + slope * (average if seen is None else seen)}[damage["best"][0]]
    return (1 - win) * max(a_loss, 0.0)


class Places:
    """Puts units without a cell where recorded boards have them most. counts: {unit: {cell: times}}."""

    def __init__(self, counts):
        self.counts = counts
        self.all = {}
        for cells in counts.values():
            for c, n in cells.items():
                self.all[c] = self.all.get(c, 0) + n

    def put(self, board):
        units = [dict(u) if isinstance(u, dict) else {"unit": u[0], "tier": u[1], "items": list(u[2])} for u in board]
        used = {"".join(m.groups()) for u in units if (m := CELL.match(u.get("loc") or ""))}
        free = [u for u in units if not CELL.match(u.get("loc") or "")]
        # the unit with the clearest habit chooses first
        def habit(u):
            c = self.counts.get(u["unit"], {})
            return -max(c.values(), default=0) / (sum(c.values()) or 1)
        for u in sorted(free, key=habit):
            c = self.counts.get(u["unit"], {})
            left = [r + n for r in "ABCD" for n in "1234567" if r + n not in used]
            if not left:
                raise ValueError("more than 28 units on a board")
            u["loc"] = max(left, key=lambda x: (c.get(x, 0), self.all.get(x, 0)))
            used.add(u["loc"])
        return units


class Program:
    """One node process that answers one line per line."""

    def __init__(self, folder, name, seeds):
        env = dict(os.environ, LD_LIBRARY_PATH=f"{folder}/bin", SEEDS=str(seeds))
        self.p = subprocess.Popen([f"{folder}/bin/node", "--max-old-space-size=400", f"{folder}/two/{name}"], text=True,
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env)

    def ask(self, x):
        self.p.stdin.write(json.dumps(x) + "\n")
        self.p.stdin.flush()
        line = self.p.stdout.readline()
        if not line:
            raise RuntimeError("a simulator stopped")
        return json.loads(line)

    def close(self):
        self.p.stdin.close()
        self.p.stdout.close()
        self.p.terminate()
        self.p.wait()


class Fights:
    def __init__(self, folder, data_dir, seeds=None, processes=None, recipe=None):
        self.folder = str(folder)
        kept = json.loads((Path(folder) / "frozen.json").read_text(encoding="utf-8"))
        self.weights, self.damage, self.seeds = kept["weights"], kept["damage"], seeds or kept["seeds"]
        self.names = json.loads((Path(folder) / "two" / "trait-names.json").read_text(encoding="utf-8"))
        self.places = Places(json.loads((Path(folder) / "places.json").read_text(encoding="utf-8")))
        used = {n for w in self.weights.values() for n in w}
        self.sims = sorted((used & set(PROGRAMS)) | {"hao"})          # hao also gives the damage
        if used - set(PROGRAMS) - {"v2"}:
            raise ValueError(f"no program for {sorted(used - set(PROGRAMS) - {'v2'})}")
        if recipe is None and "v2" in used:
            from .stage1b import Explainer
            recipe = Explainer(data_dir).model
        self.recipe = recipe
        n = processes or int(os.environ.get("PROCESSES", "4"))
        self.n, self.workers = n, {}
        for s in self.sims:
            self.workers[s] = [Program(self.folder, PROGRAMS[s], self.seeds) for _ in range(n)]
        self.traits = Program(self.folder, "traits.ts", self.seeds)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        for p in [self.traits, *(p for ps in self.workers.values() for p in ps)]:
            p.close()

    def _play(self, sim, jobs):
        def some(k):
            return [self.workers[sim][k].ask(j) for j in jobs[k::self.n]]
        out = [None] * len(jobs)
        with ThreadPoolExecutor(self.n) as pool:
            for k, got in enumerate(pool.map(some, range(self.n))):
                out[k::self.n] = got
        return out

    def win(self, boards_a, boards_b, stage, levels_a=None, levels_b=None, collab=()):
        """One answer per pair. A fight no simulator can play has "win": None and says why in "notes"."""
        if len(boards_a) != len(boards_b):
            raise ValueError("one rival per board")
        n = len(boards_a)
        rounds = [stage] * n if isinstance(stage, (str, int)) else list(stage)
        rounds = [r if isinstance(r, str) else f"{r}-2" for r in rounds]
        a, b = [self.places.put(x) for x in boards_a], [self.places.put(x) for x in boards_b]
        levels_a = levels_a or [min(len(x), 10) for x in a]
        levels_b = levels_b or [min(len(x), 10) for x in b]
        jobs = [[str(i), rounds[i], a[i], b[i], levels_a[i], levels_b[i], list(collab)] for i in range(n)]
        got = {s: self._play(s, jobs) for s in self.sims}
        v2 = self._recipe(jobs) if self.recipe else [None] * n
        out = []
        for i in range(n):
            r = {s: got[s][i] for s in self.sims}
            wrong = [f"{s}: {x['error']}" for s, x in r.items() if "error" in x]
            if wrong:
                out.append({"win": None, "lost_a": None, "lost_b": None, "notes": wrong})
                continue
            chances = {s: (x["sim"] + x["mir"]) / 2 for s, x in r.items()} | ({"v2": v2[i]} if self.recipe else {})
            p = mixed(chances, self.weights[phase(rounds[i])])
            h, st = r["hao"], int(rounds[i].split("-")[0])
            lost = [(h["sim_hp"][k] + h["mir_hp"][k]) / 2 for k in (0, 1)]
            both = 2 * self.seeds
            out.append({"win": p, "lost_a": cost(p, chances["hao"], lost[0], both, st, self.damage),
                        "lost_b": cost(1 - p, 1 - chances["hao"], lost[1], both, st, self.damage),
                        "notes": sorted({f"{s}: {t}" for s, x in r.items() for t in x["notes"] if t != "collab unknown"}),
                        "each": chances})
        return out

    def _recipe(self, jobs):
        t = self.traits.ask([[x, j[6]] for j in jobs for x in j[2:4]])
        named = [{self.names[k]: v for k, v in x.items() if k in self.names} for x in t]

        def plain(board):
            return [[u["unit"], int(u.get("tier") or 1), [x for x in u.get("items") or [] if x]] for u in board]
        return [float(x) for x in self.recipe.win([(j[1], plain(j[2]), named[2 * i], plain(j[3]), named[2 * i + 1], None)
                                                   for i, j in enumerate(jobs)])] if jobs else []
