"""Gate 2: one copy bot version against the 20 judging players, by KARIM's marks and with KARIM's own functions.

judge.py rehearse VERSION               never reads a judging player: ten teaching players stand in, taught by the other twenty
judge.py announce VERSION TRY COMMIT BOT    writes down the fingerprints of everything a run reads
judge.py run VERSION TRY                once; refuses a used try, a fourth try, and anything that is not what was announced
judge.py replay VERSION TRY             only after a pass: the same bot and seed, fights by a model that never saw the 20 players

/gate2 holds the marks, /out the announcements and results, /data the games. Simulator, not proven."""
import hashlib
import json
import multiprocessing as mp
import os
import re
import sys

import numpy as np

from tftlab import copybot, costs, lobbies, lock, season, stage1, stage1b

MARKS, MARKS_SHA = "/gate2/arithmetic.py", "585ec175b4883c6758ed810adc04380c5968eb2d8859b1dd1d9a0243c0d29b58"
DATA, OUT = "/data", "/out"
PLAYS, SEED, TRIES = 6, 1927, 3
WHAT = ("gold", "lvl", "hp0")
ROUNDS = [r for r in season.ROUNDS if "2-2" <= r <= "6-1" and r[2] != "4"]
NEAR = 6                # at most this many of the 24 rounds may miss
NOTES = [
    "The last round of a game is left out on both sides, in every mark (rule of 28 December).",
    "The comparison covers the whole package: the bot's choices, the rival rule and the corrected fight chances.",
    "The quick fight model learned from 419 of the 421 judged games; a pass stands only if the replay with a fight model "
    "that never saw the 20 players passes too.",
    "From version 2 on, a teaching game that ended within the hour of the judged one is left out of it.",
    "Version 2 was tuned with more than 25 settings on the teaching players, and its fight corrections were measured on them.",
    "Version 3 was chosen with 20 more settings on the same teaching players. Its fight corrections come from whole boards and were kept for that reason: practice got worse with them.",
]


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def code():
    """The fingerprint of every module of ours that this run has loaded."""
    return {n: sha(m.__file__) for n, m in sorted(sys.modules.items())
            if n.split(".")[0] in ("tftlab", "tftcoach") and getattr(m, "__file__", None)}


def inputs():
    """What the run reads besides code: the games, the prices, the fight model, the encounter list and the marks."""
    seen = hashlib.sha256()
    for g in sorted(opened(), key=lambda g: g["id"]):
        seen.update(json.dumps(g, sort_keys=True).encode())
    prices = json.dumps(costs.load(DATA), sort_keys=True).encode()
    return {"games": seen.hexdigest(), "prices": hashlib.sha256(prices).hexdigest(), "fight model": sha(stage1b.folder(DATA) / "frozen.json"),
            "encounters": sha(f"{DATA}/lab/encounters/table.json"), "marks": sha(MARKS)}


def fingerprints():
    return {"code": code(), "script": sha(__file__), "inputs": inputs()}


# ---------- the players ----------

def fixed(games):
    """Only the 995 games the 30 and the 20 players were split on. A later download may bring older games of new players,
    and those would move the split."""
    with open(f"{DATA}/lab/copybot/games-995.json", encoding="utf-8") as f:
        ids = set(json.load(f)["ids"])
    kept = [g for g in games if g["id"] in ids]
    if len(kept) != len(ids):
        raise ValueError(f"{len(ids) - len(kept)} of the {len(ids)} fixed games are missing")
    return kept


def opened():
    return fixed(lock.games(DATA, "challengers"))


def order(players):
    return sorted(set(players), key=lambda p: hashlib.sha256(("gate 2 " + p).encode()).hexdigest())


def split(mode, games):
    """(games that teach, games that are played)"""
    line = order(g["player"] for g in games)
    played = set(line[:20])
    if mode == "rehearse":
        games = [g for g in games if g["player"] not in played]
        played = set(line[20:][::3])
    return [g for g in games if g["player"] not in played], [g for g in games if g["player"] in played]


def sides(mode):
    a, b = split(mode, opened())
    if mode != "rehearse" and (len(a), len(b)) != (574, 421):
        raise ValueError(f"not the frozen split: {len(a)} and {len(b)} games")
    return a, b


# ---------- the simulated games ----------

class Plan(season.Season):
    """Today's start-only plan, which also says what it holds and does not field."""
    off_board, off = copybot.CopyBot.off_board, copybot.CopyBot.off

    def note(self):
        super().note()
        self.log[-1].update(off=self.off())


def fight_model(mode, played):
    """The frozen fight model; for the replay one learned by the same steps without any lobby of a judging player
    (the lobby rule of 28 December 2026, `lobbies.py`)."""
    frozen = stage1b.Explainer(DATA).model
    if mode != "replay":
        return frozen
    with open(stage1b.folder(DATA) / "frozen.json", encoding="utf-8") as f:
        ids = set(json.load(f)["games"])
    games = [g for g in stage1.load(DATA) if g["id"] in ids]
    return stage1b.learn(unseen_rows(games, played, lobbies.names(DATA, {g["id"] for g in [*games, *played]})), frozen.cost)


def unseen_rows(games, played, names):
    left = lobbies.unseen(games, played, names)
    return [r for r in stage1b.rows_of(games) if r["game"] in left]


def job(a):
    mode, who, version = a
    taught, played = sides(mode)
    price, table, model = costs.load(DATA), season.trait_table(taught), fight_model(mode, played)
    settings, eye, quick = copybot.VERSIONS[int(version)], season.Eye(model, table), season.Quick(model, table)
    starts = [season.start_of(g, "2-1") for g in played]
    more = [x for x in starts for _ in range(PLAYS)]
    if who == "plan":
        past = season.Past(taught, price, "2-1", season.kept(taught))
        plans = [p for x in starts for p in [past.plan(x)] * PLAYS]
        sims = season.play(season.World(taught, price, eye), more, plans, quick, SEED, Plan)
    else:
        with open(f"{DATA}/lab/encounters/table.json", encoding="utf-8") as f:
            cheap = {k for k, n in json.load(f).items() if n == "Cheaper Levels"}
        sims = copybot.play(copybot.world(taught, price, eye, settings, quick), more,
                            copybot.Teacher(taught, price, settings, cheap), quick, SEED)
    return who, [[{**{k: x.get(k) for k in ("r", "off", *WHAT)}, "fight": "won" in x} for x in s.log] for s in sims]


# ---------- counting ----------

def recorded(game, price, last=False):
    """The rounds of a real game that count. `last`: also the round the game ended in, where it is known."""
    out = []
    for r in game["rounds"] if last else game["rounds"][:-1]:
        if season.known(r):
            on = {season.form(u[0]) for u in r["me"]}
            out.append({**{k: r[k] for k in WHAT}, "r": r["r"], "bench": season.value(r["bench"], price),
                        "off": season.value([u for u in r["bench"] if season.form(u[0]) not in on], price)})
    return out


def before_the_end(rows):
    """The same for simulated games: the last round with a fight goes, and whatever was logged after it."""
    return [x[:max((i for i, r in enumerate(x) if r["fight"]), default=len(x))] for x in rows]


def grid(rows, what=WHAT):
    v = np.full((len(rows), len(ROUNDS), len(what)), np.nan)
    for i, x in enumerate(rows):
        for r in x:
            if r["r"] in ROUNDS:
                v[i, ROUNDS.index(r["r"])] = [np.nan if r[k] is None else r[k] for k in what]
    return v


def karim(everyone):
    """KARIM's `q` and `marks`, word for word out of the fingerprinted file."""
    if sha(MARKS) != MARKS_SHA:
        raise ValueError("the marks changed")
    with open(MARKS, encoding="utf8") as f:
        src = f.read()
    box = {"np": np, "V": everyone}
    exec(re.search(r"^def q\(x\).*?(?=^lo,hi=q\(V\))", src, re.M | re.S).group(0), box)
    return box["marks"]


def judged(marks, real, bot):
    gap, inside, wide, still, step = marks(bot, real)
    change = np.zeros_like(gap, bool)
    change[1:] = (step < .5) | (step > 1.5)
    bad = {"1 average": abs(gap) > .20, "2 in band": inside < -.12, "3 spread": (wide < .5) | (wide > 1.5), "4 change": change}
    out = abs(still) > .10
    miss = np.any(list(bad.values()), 0)
    return {"misses": {**{k: int(v.sum()) for k, v in bad.items()}, "5 still in": int(out.sum())},
            "rounds missed": [r for r, x in zip(ROUNDS, miss.any(1) | out) if x],
            "where": {**{k: [f"{ROUNDS[a]} {WHAT[b]}" for a, b in np.argwhere(v)] for k, v in bad.items()},
                      "5 still in": [r for r, x in zip(ROUNDS, out) if x]},
            "by category": {k: [r for r, x in zip(ROUNDS, miss[:, n]) if x] for n, k in enumerate(WHAT)},
            "gap in band widths": np.round(gap, 3).tolist(), "still in": np.round(still, 3).tolist()}


def answer(bot, plan):
    n, mine, its = len(bot["rounds missed"]), bot["misses"]["1 average"], plan["misses"]["1 average"]
    return "pass" if n == 0 and (mine < its or its == 0) else "near" if n <= NEAR else "fail"


def score(marks, real, sims):
    """{answer, bot, start-only plan} for one kind of counting."""
    v = grid(real)
    bot, plan = (judged(marks, v, grid(sims[k])) for k in ("bot", "plan"))
    return {"answer": answer(bot, plan), "bot": bot, "start-only plan": plan}


def result(games, taught, price, sims):
    """`sims`: {"bot": logs, "plan": logs} with every logged round."""
    ways = {}
    for last in (False, True):
        real = [recorded(g, price, last) for g in games]
        everyone = grid([recorded(g, price, last) for g in taught + games])
        said = sims if last else {k: before_the_end(v) for k, v in sims.items()}
        ways[last] = score(karim(everyone), real, said), real, said
    main, real, said = ways[False]

    def mean(rows, key):
        return dict(zip(ROUNDS, np.round(np.nanmean(grid(rows, (key,)), 0)[:, 0], 1).tolist()))
    return {**main, "gold in units with no copy on the board": {"real": mean(real, "off"), **{k: mean(v, "off") for k, v in said.items()}},
            "real gold in all bench units": mean(real, "bench"),
            "averages real / bot / plan": {k: {r: f"{a} / {b} / {c}" for (r, a), b, c in zip(
                mean(real, k).items(), mean(said["bot"], k).values(), mean(said["plan"], k).values())} for k in WHAT},
            "NOT JUDGED, with every logged round": ways[True][0]}


# ---------- the tries ----------

def paths(version, n):
    n = int(n)
    if not 1 <= n <= TRIES:
        raise ValueError("three tries at most")
    return f"{OUT}/announced-try{n}-version{version}.json", f"{OUT}/judged-try{n}.json", f"{OUT}/judged-try{n}-replay.json"


def announce(version, n, commit, bot):
    """`commit`: the one this is announced and run from. `bot`: the one the version was frozen in."""
    note, done, _ = paths(version, n)
    if os.path.exists(done):
        raise ValueError("this try is used")
    said = {"version": str(version), "try": int(n), "commit": commit, "bot commit": bot, "plays": PLAYS, "seed": SEED, **fingerprints()}
    with open(note, "x", encoding="utf-8") as f:
        json.dump(said, f, indent=1)
    return said


def allowed(mode, version, n):
    """The file to write, or an error. Nothing is played before this has answered."""
    note, done, replay = paths(version, n)
    out = done if mode == "run" else replay
    if os.path.exists(out):
        raise ValueError("this try is used")
    if mode == "run" and int(n) > 1 and not os.path.exists(paths(version, int(n) - 1)[1]):
        raise ValueError("the try before was not played")
    if mode == "replay":
        with open(done, encoding="utf-8") as f:
            first = json.load(f)
        if (first["answer"], first["version"]) != ("pass", str(version)):
            raise ValueError("only a pass is replayed")
    with open(note, encoding="utf-8") as f:
        said = json.load(f)
    now = fingerprints()
    changed = [k for k in now if said[k] != now[k]]
    if changed or (said["version"], said["try"]) != (str(version), int(n)):
        raise ValueError(f"not what was announced: {', '.join(changed) or 'version or try'}")
    return out


def main(mode, version, n=None, commit=None, bot=None):
    if mode == "announce":
        print(json.dumps(announce(version, n, commit, bot), indent=1))
        return
    if mode not in ("rehearse", "run", "replay"):
        raise ValueError(mode)
    out = None if mode == "rehearse" else allowed(mode, version, n)
    taught, played = sides(mode)
    with mp.Pool(2) as p:
        sims = dict(p.map(job, [(mode, "plan", version), (mode, "bot", version)]))
    res = {"mode": mode, "version": str(version), "label": "simulator, not proven; partial games: augments not chosen, no encounters, no positions",
           "games": len(played), "players": len({g["player"] for g in played}), "taught by": len(taught), "plays": PLAYS, "seed": SEED,
           **result(played, taught, costs.load(DATA), sims), "notes": list(NOTES)}
    if mode == "rehearse":
        res["notes"].append("Rehearsal: the ten players standing in also chose the settings, so it only shows that the script runs.")
    if out:
        with open(out, "x", encoding="utf-8") as f:
            json.dump({**res, **fingerprints()}, f, indent=1)
    show(res)


def show(res):
    for k, v in res.items():
        if k.startswith("NOT JUDGED"):
            v = {"answer": v["answer"], **{w: v[w]["where"] for w in ("bot", "start-only plan")}}
        elif k in ("bot", "start-only plan"):
            v = {a: b for a, b in v.items() if a not in ("gap in band widths", "still in")}
        print(k, ":", json.dumps(v))


if __name__ == "__main__":
    main(*sys.argv[1:])
