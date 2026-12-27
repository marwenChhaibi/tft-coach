"""The exam's question maker: questions in some files, what really happened in another one. Nothing is marked here.

    python -m tftlab.exam make [--data /data] --private /private/exam_private.py --out DIR     (the older open games: practice only)

A question holds only what the player could know before the choice. Its number says nothing about the game or the player, and
`leave out` names the player groups that the bot's version must never have learned from: one for a spot, up to two for a pair.
The bot gets one question at a time and answers it alone (`marking.ask`): another question of the same game would give the answer away.
Files for the bot, handed over in this order, each only after the answers to the one before are sealed (`fingerprint`):
    spots.json    kinds 1, 3, 4 and "I don't trust this one"      pairs.json    two similar spots
    cards.json    what one clear fact does to the choice          checks.json   traps and their look-alikes
    buys.json     the shops, last: a second shop shows that the player rolled
`groups.json` says in which group each older game is, for learning. `closed/answers.json` is never given to the bot.
The traps, the made-up rules and the salt of the numbers are in a private file, not in this repository.
"""
from __future__ import annotations

import argparse
import collections
import contextlib
import hashlib
import importlib.util
import json
from pathlib import Path
from unittest import mock

from tftcoach import metatft

from . import choice, costs, fights, offers, pairs, rolls, season, shop

ROUNDS = pairs.ROUNDS
NEXT = dict(zip(ROUNDS, ROUNDS[1:] + ("5-5",)))
BEFORE = {**rolls.BEFORE, "5-5": "5-3"}                     # 5-4 is a carousel
FACTS = ("round", "level", "missing", "gold", "health", "streak", "two", "pairs", "parts", "reroll")
ORDER = ("spots", "pairs", "cards", "checks", "buys")
NEVER = {"id", "player", "place", "choice", "next", "rolls", "bought", "sort", "why"}


@contextlib.contextmanager
def at(round_):
    """choice.py, looking at this round. Nothing else in it changes."""
    with mock.patch.multiple(choice, ROUND=round_, LAST=BEFORE[round_]):
        yield


# ---------- what the bot may see ----------

def seen(game, round_, price):
    """One spot as the bot is given it, or why it is not known."""
    s = pairs.spot(game, round_, price)
    if isinstance(s, str):
        return s
    with at(round_):
        last = choice.before(game)[-1]
    return {**{k: s[k] for k in FACTS}, "board": last["me"], "bench": last["bench"], "loose items": [u for u in last["spare"] or [] if u],
            "others' health": sorted((hp for hp, *_ in last["others"] or [] if hp is not None), reverse=True)}


# ---------- what really happened ----------

def after(game, round_, price):
    """Level, gold and health when the next of the rounds begins; out: health 0 and nothing else; or why it is not known."""
    x = pairs.begins(game, NEXT[round_], BEFORE[NEXT[round_]], price)
    if x == "already out":
        return {"out": True, "health": 0}
    if isinstance(x, str):
        return "next round not known"
    return {"out": False, **{k: x[0][k] for k in ("level", "gold", "health")}}


def happened(game, round_, price):
    """The choice, the next round and the place. A choice that is not sure is a reason instead."""
    with at(round_):
        y = choice.done(game)
    return {"choice": y, "next": after(game, round_, price), "place": game["place"]}


# ---------- numbers ----------

def number(salt, *what):
    return hashlib.sha256("|".join(map(str, (salt, *what))).encode()).hexdigest()[:16]


def shuffled(questions):
    """In the order of their numbers, which is no order of games, players or rounds."""
    return sorted(questions, key=lambda q: q["q"])


def clean(q):
    """The question, or an error when a field that must stay closed is in it."""
    def walk(v):
        if isinstance(v, dict):
            if NEVER & set(v):
                raise ValueError(f"a question would show {sorted(NEVER & set(v))}")
            v = v.values()
        if isinstance(v, (list, tuple, type({}.values()))):
            for w in v:
                walk(w)
    walk({k: v for k, v in q.items() if k != "asks"})
    return q


# ---------- the five files ----------

def spots(games, price, group, salt):
    """-> (questions, answers, {round: the plain numbers of every known spot}, {number: facts}, {round: {reason: left out}})."""
    ask, key, rows, facts, out = [], {}, {}, {}, {}
    for r in ROUNDS:
        rows[r], out[r] = [], collections.Counter()
        for g in games:
            f = seen(g, r, price)
            if isinstance(f, str):
                out[r][f] += 1
                continue
            q, y = number(salt, "spot", r, g["id"]), happened(g, r, price)
            facts[q] = f
            rows[r].append(dict(pairs.spot(g, r, price), q=q))
            asked = y["choice"] in choice.CHOICES
            key[q] = {"id": g["id"], "player": g["player"], "round": r, "asked": asked, **y}
            if not asked:                                   # kept for the count of the pairs
                out[r][y["choice"]] += 1
                continue
            if isinstance(y["next"], str):
                out[r]["(kind 3 only) " + y["next"]] += 1
            ask.append(clean({"q": q, "leave out": known(group, g["player"]), "facts": f}))
    return shuffled(ask), key, rows, facts, {r: dict(v) for r, v in out.items()}


def together(rows, group, salt, facts):
    """The pairs, picked by `pairs.py` from the facts alone; the choices are not looked at, so unsure ones are still in."""
    ask, key = [], {}
    for r in ROUNDS:
        here = rows[r]
        for p in pairs.together(here, *pairs.compare(here, pairs.ALIKE[pairs.USED])):
            a, b = (here[p[k]] for k in "ab")
            if number(salt, "turn", *sorted((a["q"], b["q"])))[0] >= "8":        # which one is called a is a coin toss
                a, b = b, a
            q = number(salt, "pair", *sorted((a["q"], b["q"])))
            key[q] = {"a": a["q"], "b": b["q"], "round": r, "sort": p["sort"], "facts": p["facts"]}
            ask.append(clean({"q": q, "leave out": known(group, a["player"], b["player"]), "a": facts[a["q"]], "b": facts[b["q"]]}))
    return shuffled(ask), key


def cards(asked, salt):
    """One card per fact, two rounds and version of the bot: what the spot with more of that fact does more often, per choice."""
    versions = sorted({tuple(p["leave out"]) for p in asked})
    ask = [{"q": number(salt, "card", f, r, v), "leave out": list(v), "fact": f, "rounds": r}
           for f in pairs.FACTS for r in sorted(set(pairs.CARDS.values())) for v in versions]
    return shuffled(ask), {c["q"]: {k: c[k] for k in ("fact", "rounds", "leave out")} for c in ask}


def checks(made, salt):
    """The private file's traps and look-alikes. Which one is which stays in the closed file."""
    ask, key = [], {}
    for n, c in enumerate(made):
        q = number(salt, "check", n)
        key[q] = {"trap": bool(c["trap"]), "why": c["why"]}
        ask.append(clean({"q": q, "leave out": c["leave out"], "asks": c["asks"], "facts": c["facts"]}))
    return shuffled(ask), key


def buys(games, read, price, group, salt):
    """Every shop of the six rounds: five chances of buying. The simple rivals read the numbers of `offers.py`, kept in the closed file."""
    ask, key, out, kept, traits = [], {}, collections.Counter(), [], {}
    for g in games:
        raw = read(g["id"])
        if raw is None:
            out["games without the original recording"] += 1
            continue
        opened = offers.shops(raw)
        kept.append((g, opened))
        for o in (o for v in opened.values() for s in v or () for o in s):
            traits.setdefault(season.form(o[0]), collections.Counter())[o[1]] += 1
    traits = {u: n.most_common(1)[0][0] for u, n in traits.items()}              # a fact of the game, not of a player
    at_, five = offers.AT, shop.SLOTS
    for g, opened in kept:
        for i, r in enumerate(g["rounds"]):
            if r["r"] not in ROUNDS or (r["hp0"] is not None and r["hp0"] <= 0):
                continue
            here = opened.get(r["r"], ())
            f, s = seen(g, r["r"], price), offers.spot(g["rounds"], i)
            if isinstance(f, str) or isinstance(s, str) or not here or any(
                    len(o) != five or any(season.form(u) not in price for u, *_ in o) for o in here):
                out["rounds without a usable shop or spot"] += 1
                continue
            s = {**s, **{k: f[k] for k in ("gold", "health", "pairs")}}          # the repaired numbers, also for the rivals
            x, y = offers.lines(r["r"], s, g["rounds"][i - 1], here, price, traits)
            for n, offer in enumerate(here):
                q, cut = number(salt, "shop", r["r"], g["id"], n), slice(n * five, (n + 1) * five)
                ask.append(clean({"q": q, "leave out": known(group, g["player"]), "facts": f, "shop number": n + 1, "gold now": x[cut][0][at_["gold now"]],
                                  "shop": [{"unit": season.form(u), "cost": price[season.form(u)], "copies held": v[at_["copies"]]}
                                           for (u, *_), v in zip(offer, x[cut])]}))
                key[q] = {"id": g["id"], "player": g["player"], "round": r["r"], "x": [list(map(float, v)) for v in x[cut]], "y": list(map(bool, y[cut]))}
    return shuffled(ask), key, dict(out)


def private(path):
    """The file with the traps, the made-up rules and the salt."""
    spec = importlib.util.spec_from_file_location("exam_private", path)
    made = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(made)
    return made


def known(group, *players):
    """The groups of these players. A player without one was never in the games to learn from, so nothing has to be left out."""
    return sorted({group[p] for p in players if p in group})


def make(games, price, read, secret, older=None):
    """-> ({file: questions}, answers, group of each game, what is left out). For the final exam `older` is the games to learn from: the groups
    are theirs, and the newer games get none, so that no file names them."""
    group, salt, q, key = choice.groups([g["player"] for g in older or games], choice.GROUPS), secret.SALT, {}, {}
    q["spots"], key["spots"], rows, facts, out = spots(games, price, group, salt)
    q["pairs"], key["pairs"] = together(rows, group, salt, facts)
    q["cards"], key["cards"] = cards(q["pairs"], salt)
    q["checks"], key["checks"] = checks(secret.checks(q["spots"]), salt)
    q["buys"], key["buys"], out["buys"] = buys(games, read, price, group, salt)
    return q, key, {g["id"]: group[g["player"]] for g in older or games}, out


# ---------- one lobby recorded twice ----------

def lobby(raw):
    """The names of a recording's lobby, only to compare them with another one's here."""
    t = metatft.to_timeline(dict(raw, stage_data=fights._json(raw.get("stage_data")) or [], summoner_info=fights._json(raw.get("summoner_info")) or {},
                                 datetime=metatft._int(raw.get("datetime"), 0)))
    return frozenset({n for r in t["rounds"] for n in r["lobby"]} | {t["me"]})


def apart(paper_a, paper_b, ended, names):
    """Paper B without the games whose lobby is also in paper A: at least six of the names, ended within 25 minutes. A never changes."""
    return [i for i in paper_b if not any(abs(ended[i] - ended[j]) <= 25 * 60 and len(names[i] & names[j]) >= 6 for j in paper_a)]


# ---------- files ----------

def text(v):
    return json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def fingerprint(v):
    """The fingerprint of a set of answers, written down before the closed file is opened."""
    return hashlib.sha256(text(v).encode()).hexdigest()


def write(folder, q, key, group):
    """The files, each with its fingerprint. A folder that exists is never written over."""
    folder = Path(folder)
    (folder / "closed").mkdir(parents=True, exist_ok=False)
    files = {**{f"{k}.json": q[k] for k in ORDER}, "groups.json": group, "closed/answers.json": key}
    for name, v in files.items():
        (folder / name).write_text(text(v), encoding="utf-8")
    return {name: fingerprint(v) for name, v in files.items()}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=("make",))
    ap.add_argument("--data", default="/data")
    ap.add_argument("--private", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    games = choice.games(a.data, set(choice.listed(a.data)[0]))
    q, key, group, out = make(games, costs.prices(costs.load(a.data)), lambda i: fights._read_raw(a.data, i), private(a.private))
    print(json.dumps({"games": len(games), "questions": {k: len(v) for k, v in q.items()}, "left out": out,
                      "sha256": write(a.out, q, key, group)}, indent=1))


if __name__ == "__main__":
    main()
