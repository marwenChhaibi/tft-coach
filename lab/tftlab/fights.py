"""Every round of every recorded game, with BOTH boards of each fight -> data/lab/*.jsonl.gz.

The other stores keep a few numbers per round, or only the player's own board. Judging a board needs the fight
it was in: who stood on the other side, and who won. MetaTFT's recordings hold that, so this job reads them
again, once per game, and keeps one compact line per game. No names: `player` is a keyed hash (names.py).

  challengers: python -m tftlab.fights fetch  [--data /data] [--max N]     (network; one request every PAUSE s)
  yours:       python -m tftlab.fights mine   [--data /data] [--metatft /metatft]   (local files, no network)
  old files:   python -m tftlab.fights hash   [--data /data]                 (names -> hashes, once)
               python -m tftlab.fights clean  [--data /data]                 (drops the left-over values, once)
               python -m tftlab.fights mark   [--data /data] [--metatft /metatft]   (adds `seen` to older rows, once)

Each downloaded file is also kept as MetaTFT served it, in data/raw/challengers/<id>.json.gz, so a better reader never
needs a second download. Those files DO hold player names; the data folder is git-ignored.
To look at games for a rule or a model, use lock.games, not read_all: it leaves out the locked 20%.

A line: {id, src, player, place, ended, set, rounds: [{r, kind, won, hp0, hp1, lvl, gold, xp, xpm, rolls,
me: [[unit, stars, [items]]], op: [...], op_lvl, op_hp, others: [[hp, level]], bench, spare, tr, op_tr, mt, seen}]}
`mt` is MetaTFT's own win chance for that fight; `tr` and `op_tr` are the traits it judged. In rounds it did not judge,
MetaTFT leaves all three standing from an earlier fight: such values are dropped here (own_values).
`seen` is [own, opponent], how many units MetaTFT's damage list names on each side of a fight between players: the recorded
boards miss about one opponent unit in five. Read it through `boards`, which says complete, short, no tracker or not read.
Only the counts are kept, no damage numbers.
"""
from __future__ import annotations

import argparse
import gzip
import json
import random
import time
from pathlib import Path

from tftcoach import challengers, gate, metatft

from . import costs, names

PAUSE = 0.5          # seconds after an answer; how many requests a minute is tftcoach/gate.py's to say
SAVE_EVERY = 25
REFUSED = (401, 403, 451)  # the site says no: stop, never work around it
MAX_FAILS = 5        # failures in a row before the run stops
GONE = (404, 410)     # the site says the file no longer exists
LOST_DAYS = 3         # or its download failed on this many different UTC days: the game counts as permanently missing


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


def tracked(s):
    """{side: names of the units in MetaTFT's damage list of that round}; side 0 is the recording player."""
    sides = _json(s.get("damage_tracker"))
    return {x.get("team"): sorted(u["name"] for u in x.get("units") or [] if isinstance(u, dict) and u.get("name")
                                  and u["name"] not in costs.NOT_UNITS)
            for x in sides if isinstance(x, dict)} if isinstance(sides, list) else {}


def boards(r):
    """Are both recorded boards of a fight whole? "complete", "short" (a side misses units), "no tracker" (MetaTFT listed no
    units for this fight, or left the list of the round before) or "not read" (a row from before `seen`, no file to re-read).

    The recording player won only 29% of the fights without a tracker: never give a model that state, nor count it as short.
    """
    if "seen" not in r:
        return "not read"
    if r["seen"] is None:
        return "no tracker"
    have = [sum(u[0] not in costs.NOT_UNITS for u in r[side]) for side in ("me", "op")]
    return "complete" if have[0] >= r["seen"][0] and have[1] >= r["seen"][1] else "short"


def own_values(rounds):
    """Drop what MetaTFT left standing from an earlier fight, in place. The same test as metatft.to_timeline: a win
    chance counts only in a fight against a player, and only when it differs from the last one seen in any round.
    Returns the number of rounds changed. Run it once per game: the first pass removes what a second one compares with.
    """
    last, dropped = None, 0
    for r in rounds:
        chance = r["mt"]
        if chance is not None and (r["kind"] != "PVP" or chance == last):
            r["mt"], r["tr"], r["op_tr"] = None, {}, {}
            dropped += 1
        last = last if chance is None else chance
    return dropped


def clean(data_dir, log=print):
    """Drop the left-over values from games written before compact() did it. A game says `own` once it is done."""
    for src in ("mine", "challengers"):
        games = read_all(data_dir, src)
        old = [g for g in games if not g.get("own")]
        dropped = 0
        for g in old:
            dropped += own_values(g["rounds"])
            g["own"] = 1
        if old:
            write(data_dir, src, games)
        log(f"fights: {src}: {dropped} left-over win chances dropped in {len(old)} of {len(games)} games")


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
    rounds, last = [], None
    for r in t["rounds"]:
        s = raw.get(r["round"]) or {}
        sides = tracked(s)
        fresh = r["kind"] == "PVP" and sides.get(0) and sides.get(1) and sides != last
        last = sides or last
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
            "mt": metatft._num(md.get("prediction")),
            "seen": [len(sides[0]), len(sides[1])] if fresh else None})
    own_values(rounds)
    return {"id": uid or t["match_id"], "src": src, "player": who(t["me"]), "place": t["placement"],
            "ended": t["ended_at"], "set": t["set"], "own": 1, "rounds": rounds}


def failures(events):
    """{id: (the UTC days on which its download failed, the site said it is gone)} from challengers.read_record.

    A run in which no request got an answer was offline: it says nothing about its games, crashed or not.
    """
    heard = challengers.heard(events)
    out = {}
    for e in events:
        if e["what"] == "failed" and (e["job"], e["run"]) in heard:
            days, gone = out.get(e["id"], (set(), False))
            out[e["id"]] = days | {int(e["t"] // 86400)}, gone or e["code"] in GONE
    return out


def lost(events):
    """The games that count as permanently missing, unless their file is here after all."""
    return {i for i, (days, gone) in failures(events).items() if gone or len(days) >= LOST_DAYS}


def _unmarked(g):
    """The row without `seen`, as it reads back from the file."""
    return json.loads(json.dumps(dict(g, rounds=[{k: v for k, v in r.items() if k != "seen"} for r in g["rounds"]])))


def mark(data_dir, root=None, log=print, today=lambda: time.strftime("%Y-%m-%d", time.gmtime())):
    """Add `seen` to rows written before it existed, from the raw files. No network.

    A row changes only when reading its file again gives exactly the same values for everything else; if not, it stays as it
    was and is counted. The old file is copied to data/lab/before-seen-<day>/ first, and compared again afterwards.
    """
    who, out = names.Hasher(data_dir), {}
    for src in ("mine", "challengers"):
        games = read_all(data_dir, src)
        old = {g["id"]: i for i, g in enumerate(games) if any("seen" not in r for r in g["rounds"])}
        found, same = set(), set()

        def offer(c):
            if c and c["id"] in old:
                found.add(c["id"])
                if c["id"] not in same and _unmarked(c) == _unmarked(games[old[c["id"]]]):
                    same.add(c["id"])
                    for r, new in zip(games[old[c["id"]]]["rounds"], c["rounds"]):
                        r["seen"] = new["seen"]

        if src == "challengers":
            for uid in list(old):
                g = _read_raw(data_dir, uid)
                offer(g and compact(g, src, who, uid))
        elif root:
            for f in sorted(p for p in Path(root).rglob("*") if p.is_file()):
                try:
                    g = metatft.decode(f.read_bytes())
                except Exception:                   # the folder also holds files that are not games
                    continue
                offer(compact(g, src, who) if isinstance(g, dict) else None)
        if same:
            safe = Path(data_dir) / "lab" / f"before-seen-{today()}" / path(data_dir, src).name
            safe.parent.mkdir(parents=True, exist_ok=True)
            with open(safe, "xb") as f:             # never over an earlier copy
                f.write(path(data_dir, src).read_bytes())
            before = [_unmarked(g) for g in read_all(data_dir, src)]
            write(data_dir, src, games)
            if [_unmarked(g) for g in read_all(data_dir, src)] != before:
                raise ValueError(f"{src}: more than `seen` changed; the old file is {safe}")
        out[src] = {"marked": len(same), "different": len(found - same), "no file": len(old) - len(found)}
        log(f"fights: {src}: {len(same)} of {len(games)} games marked, {len(found - same)} left alone because something else "
            f"would change, {len(old) - len(found)} without a file")
    return out


def _skipped(data_dir):
    try:
        return set(json.loads((Path(data_dir) / "lab" / "skip.json").read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return set()


def downloaded(data_dir, events):
    """A test for "the file of this game is here", or was and turned out to be of no use."""
    ids = {g["id"] for g in read_all(data_dir, "challengers")} | _skipped(data_dir)
    ids |= {e["id"] for e in events if e["what"] == "unusable"}
    return lambda uid: uid in ids or raw_path(data_dir, uid).exists()


class Halted(Exception):
    """Raised by `get` when the run must end before another request."""


def private(raw):
    """Did the player make this recording private? The files seen so far have no such field; this is a precaution."""
    return any(raw.get(k) for k in ("private", "is_private", "isPrivate"))


def _control(data_dir, rec, get, urls, events, log):
    """Every request of this run failed without an answer: was it offline, or do only these files time out?

    Asks once more for a recording that is already here. Any answer makes the run an online one (rec.answered), so its
    failures count. What comes back is thrown away. Returns why the run must stop, or "".
    """
    ids = [e["id"] for e in reversed(events) if e["what"] == "got"] + list(urls)
    uid = next((u for u in ids if u in urls and raw_path(data_dir, u).exists()), None)
    if uid is None:
        log("fights: no answer at all, and no recording here to compare with")
        return ""
    rec.add("control", id=uid)
    try:
        rec.ask(get, urls[uid])
    except Halted:
        return "stopped"
    except gate.Closed as exc:
        log(f"fights: {exc}")
        return "stopped"
    except challengers.RateLimited as exc:
        log(f"fights: MetaTFT rate limit ({exc.wait} s); stopping")
        return "rate limit"
    except Exception as exc:
        log(f"fights: control {uid}: {exc!r}")
        if getattr(exc, "code", None) in REFUSED:
            log(f"fights: MetaTFT refused ({exc.code}); stopping")
            return "refused"
    log(f"fights: a recording we already have {'was answered: online' if rec.answered else 'got no answer either: offline'}")
    return ""


def fetch(data_dir, max_new=None, pause=PAUSE, get=challengers._get, sleep=time.sleep, log=print, now=time.time,
          only=None, stop=lambda: ""):
    """Download the challenger games whose address is known and that are not here yet. Returns the number added.

    Stops at the first refusal (REFUSED), at a rate limit that outlasts the retries, or after MAX_FAILS failures in
    a row, or when stop() gives a reason. only: ask for no other games. Safe to stop and start again: a file already kept
    is read from disk, not asked for again.
    Games that count as lost are asked for once more after all the others; whatever happens there, the run is complete.
    A run with failures and no answer at all ends with one control request (_control).
    Start, end and every failure go to the lasting record (challengers.Record, job "fights").
    """
    try:
        urls = json.loads((Path(data_dir) / "challengers" / "boards.json").read_text(encoding="utf-8")).get("url") or {}
    except (OSError, ValueError):
        urls = {}
    events = challengers.read_record(data_dir)
    urls = {**{e["id"]: e["url"] for e in events if e.get("url")}, **urls}
    useless = {e["id"] for e in events if e["what"] == "unusable"}
    games = read_all(data_dir, "challengers")          # kept even when L6 drops them: more games, better model
    marks, skip = Path(data_dir) / "lab" / "skip.json", _skipped(data_dir)
    have = {g["id"] for g in games}
    who = names.Hasher(data_dir)
    want = [u for u in urls if u not in have and u not in skip and u not in useless and (only is None or u in only)]
    random.Random(19).shuffle(want)                # a run that stops early still leaves a mix of players
    last = lost(events)
    first = [u for u in want if u not in last]
    want = (first + [u for u in want if u in last])[:max_new]
    log(f"fights: {len(have)} games here, {len(want)} to download")
    rec = challengers.Record(data_dir, "fights", now(), log)
    new = fails = bad = open_ = 0

    def blocked():
        """Wait while the other download runs; then the reason to ask for nothing more, or ""."""
        while not stop() and now() - ((challengers.load(data_dir).get("_meta") or {}).get("running", 0)) < challengers.RUNNING_H * 3600:
            log("fights: the challenger download is running; waiting")
            sleep(60)
        return stop()

    why = "complete" if max_new is None else "only a part was asked for"
    try:
        for i, uid in enumerate(want):
            g, asked, again = _read_raw(data_dir, uid), False, i >= len(first)
            if g is None and (halt := blocked()):
                log(f"fights: {halt}")
                why = why if again else halt
                break
            if g is None:
                asked = True
                try:
                    g = rec.ask(get, urls[uid])
                    if not isinstance(g, dict):
                        raise ValueError("not a recording")
                except Halted:
                    why = why if again else stop() or "stopped"
                    break
                except gate.Closed as exc:          # the door closed between two looks; this game was not asked for
                    log(f"fights: {exc}")
                    why = why if again else stop() or "stopped"
                    break
                except challengers.RateLimited as exc:
                    log(f"fights: MetaTFT rate limit ({exc.wait} s); stopping")
                    why = why if again else "rate limit"
                    break
                except Exception as exc:            # one bad file must not end the run
                    log(f"  {uid}: failed ({exc!r})")
                    rec.failed(uid, exc)
                    fails, bad, open_ = fails + 1, bad + 1, open_ + (not again)
                    if getattr(exc, "code", None) in REFUSED:
                        log(f"fights: MetaTFT refused ({exc.code}); stopping")
                        why = why if again else "refused"
                        break
                    sleep(pause)
                    if fails >= MAX_FAILS and not again:
                        log(f"fights: {fails} failures in a row; stopping")
                        why = "failures in a row"
                        break
                    continue
                if private(g):
                    log(f"  {uid}: private; not kept")
                    skip.add(uid)
                    rec.add("unusable", id=uid)
                    fails = 0
                    sleep(pause)
                    continue
                _keep_raw(data_dir, uid, g)
            fails = 0
            try:
                c = compact(g, "challengers", who, uid)
            except Exception as exc:                # it is here, only not readable yet: tried again from disk next time
                log(f"  {uid}: could not be read ({type(exc).__name__})")
            else:
                if c is None:
                    skip.add(uid)
                    rec.add("unusable", id=uid)
                else:
                    games.append(c)
                    new += 1
                    rec.add("got", id=uid, ended=c["ended"] or None)
            if (i + 1) % SAVE_EVERY == 0:
                write(data_dir, "challengers", games)
                log(f"fights: {i + 1}/{len(want)}")
            if asked:
                sleep(pause)
        if bad and not rec.answered and not blocked():
            stopped = _control(data_dir, rec, get, urls, events, log)
            why = stopped if stopped and open_ else why
        if open_ and not rec.answered:          # a lost game alone, timing out once more, leaves nothing open
            why = "offline"
    finally:
        write(data_dir, "challengers", games)
        marks.write_text(json.dumps(sorted(skip)), encoding="utf-8")
    rec.finish(why, new=new, failed=bad)
    log(f"fights: {new} added, {len(games)} in all")
    return new


def by_hand(data_dir, max_new=None, now=time.time, log=print, **kw):
    """`fetch` as started by hand: through the same gate as every other job. Returns the number added, or None."""
    if why := gate.closed(data_dir, now(), "fights"):
        log(f"fights: MetaTFT is not asked, {why}")
        return None
    return fetch(data_dir, max_new, get=challengers.through(data_dir, "fights", now), now=now, log=log,
                 stop=lambda: gate.closed(data_dir, now(), "fights"), **kw)


def mine(data_dir, root, log=print, only_new=False):
    """Your own ranked recordings from MetaTFT's local store, each game once (the fullest copy).

    MetaTFT may delete old recordings, so a game already in the lab file stays there when its source is gone.
    only_new, for the daily job: a stored game changes only when a fuller copy turned up, and the price list stays as it is.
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
        if c["id"] not in best or only_new and len(c["rounds"]) >= len(best[c["id"]]["rounds"]):
            best[c["id"]] = c
    out = []
    for c in sorted(best.values(), key=lambda c: c["ended"]):
        if out and abs(c["ended"] - out[-1]["ended"]) < 300:      # saved twice under two ids
            if len(c["rounds"]) > len(out[-1]["rounds"]):
                out[-1] = c
            continue
        out.append(c)
    write(data_dir, "mine", out)
    if prices and not only_new:
        costs.save(data_dir, prices)
    log(f"fights: {len(out)} of your games")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=("fetch", "mine", "hash", "clean", "mark"))
    ap.add_argument("--data", default="/data")
    ap.add_argument("--metatft", default="/metatft")
    ap.add_argument("--max", type=int)
    a = ap.parse_args()
    if a.what == "fetch":
        by_hand(a.data, a.max)
    elif a.what == "mine":
        mine(a.data, a.metatft)
    elif a.what == "hash":
        hash_names(a.data)
    elif a.what == "mark":
        mark(a.data, a.metatft)
    else:
        clean(a.data)


if __name__ == "__main__":
    main()
