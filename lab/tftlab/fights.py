"""Every round of every recorded game, with BOTH boards of each fight -> data/lab/*.jsonl.gz.

The other stores keep a few numbers per round, or only the player's own board. Judging a board needs the fight
it was in: who stood on the other side, and who won. MetaTFT's recordings hold that, so this job reads them
again, once per game, and keeps one compact line per game. No names: `player` is a keyed hash (names.py).

  challengers: python -m tftlab.fights fetch  [--data /data] [--max N]     (network; one request every PAUSE s)
  yours:       python -m tftlab.fights mine   [--data /data] [--metatft /metatft]   (local files, no network)
  old files:   python -m tftlab.fights hash   [--data /data]                 (names -> hashes, once)

Each downloaded file is also kept as MetaTFT served it, in data/raw/challengers/<id>.json.gz, so a better reader never
needs a second download. Those files DO hold player names; the data folder is git-ignored.
To look at games for a rule or a model, use lock.games, not read_all: it leaves out the locked 20%.

A line: {id, src, player, place, ended, set, rounds: [{r, kind, won, hp0, hp1, lvl, gold, xp, xpm, rolls,
me: [[unit, stars, [items]]], op: [...], op_lvl, op_hp, others: [[hp, level]], bench, spare, tr, op_tr, mt}]}
`mt` is MetaTFT's own win chance for that fight, kept only as something to compare against.
"""
from __future__ import annotations

import argparse
import gzip
import json
import random
import time
import urllib.error
from pathlib import Path

from tftcoach import challengers, metatft

from . import costs, names

PAUSE = 3.0          # slower than the other jobs (2 s): this one asks for many files in a row
SAVE_EVERY = 25
REFUSED = (401, 403, 451)  # the site says no: stop, never work around it
MAX_FAILS = 5        # failures in a row before the run stops


def path(data_dir, src):
    return Path(data_dir) / "lab" / f"{src}.jsonl.gz"


def read_all(data_dir, src):
    """Every game, the locked ones too: for the jobs that keep the files, not for analysis."""
    try:
        with gzip.open(path(data_dir, src), "rt", encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]
    except FileNotFoundError:
        return []


def write(data_dir, src, games):
    if not all(names.is_hashed(g["player"]) for g in games):
        raise ValueError("a player name was about to be written; run `fights hash` first")
    p = path(data_dir, src)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8", compresslevel=5) as f:
        for g in games:
            f.write(json.dumps(g, separators=(",", ":"), ensure_ascii=False) + "\n")
    tmp.replace(p)


def raw_path(data_dir, uid):
    return Path(data_dir) / "raw" / "challengers" / f"{uid}.json.gz"


def _keep_raw(data_dir, uid, g):
    p = raw_path(data_dir, uid)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8", compresslevel=6) as f:
        json.dump(g, f, separators=(",", ":"), ensure_ascii=False)
    tmp.replace(p)


def _read_raw(data_dir, uid):
    try:
        with gzip.open(raw_path(data_dir, uid), "rt", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return None


def hash_names(data_dir, log=print):
    """Turn the plain names of files written by an older version into hashes."""
    who = names.Hasher(data_dir)
    for src in ("mine", "challengers"):
        games = read_all(data_dir, src)
        plain = [g for g in games if not names.is_hashed(g["player"])]
        for g in plain:
            g["player"] = who(g["player"])
        if plain:
            write(data_dir, src, games)
        log(f"fights: {src}: {len(plain)} of {len(games)} names hashed")


def _json(x):
    if isinstance(x, str):
        try:
            return json.loads(x)
        except ValueError:
            return None
    return x


def _units(board):
    return [[u["unit"], metatft._int(u.get("tier"), 1) or 1, [i for i in u.get("items") or [] if i]]
            for u in board or [] if isinstance(u, dict) and u.get("unit")]


def compact(g, src, who, uid=None):
    """One raw MetaTFT recording -> one line, or None when it is not a usable ranked game. who: names.Hasher"""
    if str(g.get("queue_id")) != metatft.RANKED:
        return None
    stages = _json(g.get("stage_data"))
    info = _json(g.get("summoner_info"))
    if not isinstance(stages, list) or not stages:
        return None
    t = metatft.to_timeline(dict(g, stage_data=stages, summoner_info=info if isinstance(info, dict) else {},
                                 datetime=metatft._int(g.get("datetime"), 0)))
    if not t or not 1 <= (t["placement"] or 0) <= 8 or len(t["rounds"]) < 10:
        return None
    raw = {}
    for s in stages:
        lab = ((s.get("match_info") or {}).get("round_type") or {}).get("stage")
        raw.setdefault(lab, s)
    rounds = []
    for r in t["rounds"]:
        s = raw.get(r["round"]) or {}
        mb = s.get("matchup_boards") if isinstance(s.get("matchup_boards"), dict) else {}
        md = (s.get("winrate_info") or {}).get("model_data") or {} if isinstance(s.get("winrate_info"), dict) else {}
        me = _units(mb.get("player_board")) or [[u["name"], u["stars"] or 1, u["items"]] for u in r["board"] if u["name"]]
        foe = r["lobby"].get(r["opponent"]) or {}
        rounds.append({
            "r": r["round"], "kind": r["kind"], "won": None if r["outcome"] is None else int(r["outcome"] == "victory"),
            "hp0": r["hp_start"], "hp1": r["hp_end"], "lvl": r["fight_level"], "gold": r["fight_gold"],
            "xp": r["xp"], "xpm": r["xp_max"], "rolls": r["rolls"],
            "me": me, "op": _units(mb.get("opponent_board")),
            "op_lvl": foe.get("level"), "op_hp": foe.get("hp"),
            "others": [[v["hp"], v["level"]] for n, v in r["lobby"].items() if n != t["me"]],
            "bench": [[u["name"], u["stars"] or 1] for u in r["bench"] or []],
            "spare": [list(x) for x in r["bench_items"] or []],
            "tr": (md.get("player") or {}).get("sum_traits") or {},
            "op_tr": (md.get("opponent") or {}).get("sum_traits") or {},
            "mt": md.get("prediction")})
    return {"id": uid or t["match_id"], "src": src, "player": who(t["me"]), "place": t["placement"],
            "ended": t["ended_at"], "set": t["set"], "rounds": rounds}


def fetch(data_dir, max_new=None, pause=PAUSE, get=challengers._get, sleep=time.sleep, log=print, now=time.time):
    """Download the challenger games whose address is known and that are not here yet. Returns the number added.

    Stops at the first refusal (REFUSED), at a rate limit that outlasts the retries, or after MAX_FAILS failures in
    a row. Safe to stop and start again: a file already kept is read from disk, not asked for again.
    """
    try:
        urls = json.loads((Path(data_dir) / "challengers" / "boards.json").read_text(encoding="utf-8")).get("url") or {}
    except (OSError, ValueError):
        urls = {}
    games = read_all(data_dir, "challengers")          # kept even when L6 drops them: more games, better model
    marks = Path(data_dir) / "lab" / "skip.json"
    try:
        skip = set(json.loads(marks.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        skip = set()
    have = {g["id"] for g in games}
    who = names.Hasher(data_dir)
    want = [u for u in urls if u not in have and u not in skip]
    random.Random(19).shuffle(want)                # a run that stops early still leaves a mix of players
    want = want[:max_new]
    log(f"fights: {len(have)} games here, {len(want)} to download")
    new = fails = 0
    try:
        for i, uid in enumerate(want):
            g, asked = _read_raw(data_dir, uid), False
            while g is None and now() - ((challengers.load(data_dir).get("_meta") or {}).get("running", 0)) < challengers.RUNNING_H * 3600:
                log("fights: the challenger download is running; waiting")
                sleep(60)
            try:
                if g is None:
                    asked = True
                    g = get(urls[uid])
                    _keep_raw(data_dir, uid, g)
                g = compact(g, "challengers", who, uid)
            except challengers.RateLimited as exc:
                log(f"fights: MetaTFT rate limit ({exc.wait} s); stopping")
                break
            except Exception as exc:                # one bad file must not end the run
                log(f"  {uid}: failed ({exc!r})")
                fails += 1
                if isinstance(exc, urllib.error.HTTPError) and exc.code in REFUSED:
                    log(f"fights: MetaTFT refused ({exc.code}); stopping")
                    break
                if fails >= MAX_FAILS:
                    log(f"fights: {fails} failures in a row; stopping")
                    break
                sleep(pause)
                continue
            fails = 0
            if g is None:
                skip.add(uid)
            else:
                games.append(g)
                new += 1
            if (i + 1) % SAVE_EVERY == 0:
                write(data_dir, "challengers", games)
                log(f"fights: {i + 1}/{len(want)}")
            if asked:
                sleep(pause)
    finally:
        write(data_dir, "challengers", games)
        marks.write_text(json.dumps(sorted(skip)), encoding="utf-8")
    log(f"fights: {new} added, {len(games)} in all")
    return new


def mine(data_dir, root, log=print):
    """Your own ranked recordings from MetaTFT's local store, each game once (the fullest copy).

    MetaTFT may delete old recordings, so a game already in the lab file stays there when its source is gone.
    """
    best, prices, who = {}, costs.counter(), names.Hasher(data_dir)
    for f in Path(root).rglob("*"):
        if not f.is_file():
            continue
        try:
            g = metatft.decode(f.read_bytes())
        except Exception:                           # the folder also holds files that are not games
            continue
        if not isinstance(g, dict):
            continue
        costs.add(prices, g)
        c = compact(g, "mine", who)
        if c and (c["id"] not in best or len(c["rounds"]) > len(best[c["id"]]["rounds"])):
            best[c["id"]] = c
    for c in read_all(data_dir, "mine"):
        best.setdefault(c["id"], c)
    out = []
    for c in sorted(best.values(), key=lambda c: c["ended"]):
        if out and abs(c["ended"] - out[-1]["ended"]) < 300:      # saved twice under two ids
            if len(c["rounds"]) > len(out[-1]["rounds"]):
                out[-1] = c
            continue
        out.append(c)
    write(data_dir, "mine", out)
    if prices:
        costs.save(data_dir, prices)
    log(f"fights: {len(out)} of your games")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=("fetch", "mine", "hash"))
    ap.add_argument("--data", default="/data")
    ap.add_argument("--metatft", default="/metatft")
    ap.add_argument("--max", type=int)
    a = ap.parse_args()
    if a.what == "fetch":
        fetch(a.data, a.max)
    elif a.what == "mine":
        mine(a.data, a.metatft)
    else:
        hash_names(a.data)


if __name__ == "__main__":
    main()
