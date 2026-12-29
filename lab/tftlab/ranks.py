"""The store of the rank comparison: Challenger, Grandmaster, Master and Diamond, apart from every other store.

    ... tftlab.ranks plan  [--data /data]               (who is on the list and how many requests are still needed; no network)
    ... tftlab.ranks list                               (network: the ladder lists, once)
    ... tftlab.ranks run   [--first 20] [--most N]      (network: recordings until every pair has its players)
    ... tftlab.ranks again [--most N]                   (network: the second asking, once, begun on 5 January)
    ... tftlab.ranks count                              (counts only)
    ... tftlab.ranks files                              (the same games without names, as the judging script reads them)

What it takes and why is on the page "TFT ranks, what they do differently" (reports, 28 December 2026):
  - A player's rank is the one on MetaTFT's ladder list when the list was read. Nobody of the world's first 300 and nobody
    with a game in the Challenger store is taken.
  - The order inside a rank and server is random. The seed is written down before the first request.
  - Each pair of ranks gets the same number of players from the same servers, at least three, none above half of the pair.
    Grandmaster and Master players serve both their pairs wherever the servers allow it.
  - For each player TAKE recordings, the 5 newest usable ones count. One recording per lobby, over all ranks.
  - A game whose file names another rank is left out and counted.
Only counts are shown here. The games are open to nobody yet: lock.games does not know this store.

Every day the Challenger list and its games come first (closed). It stops when a game starts, and goes on later from what it
has: no page and no recording is asked for twice. scripts/refresh.vbs starts `run` every 5 minutes: only one runs at a time
(alone), and none is started again once the first asking has ended (over).

The one exception is the second asking (section 9 of the page). If a pair is still short when the list is used up, every player
asked before who had a recording but has fewer than USED games that count is asked once more: all ranks in one random order,
to the end. After it nobody new is asked.

Files: ranks/seed.json, ranks/again.json (who is asked again, in which order), ranks/list.json (names, like the Challenger list), ranks/record.jsonl (no names),
raw/ranks/<id>.json.gz (as served, with names), lab/ranks.jsonl.gz (hashed names, also those of the lobby), and from `files`, all without names, ranks/players.json,
ranks/games.jsonl.gz and ranks/raw/<id>.json.gz. It writes
nothing else. In particular the lasting record of the Challenger store never hears of it.
"""
from __future__ import annotations

import argparse
import collections
import contextlib
import fcntl
import gzip
import json
import math
import random
import re
import time
import urllib.error
import urllib.parse
from pathlib import Path

from tftcoach import challengers, day, gate

from . import exam, fights, lobbies, names, patches
from .patches import utc

TIERS = ("CHALLENGER", "GRANDMASTER", "MASTER", "DIAMOND")
OTHERS = ("EMERALD", "PLATINUM", "GOLD", "SILVER", "BRONZE", "IRON")
C, G, M, D = TIERS
PAIRS = ((C, G, 175, 88), (G, M, 280, 140), (M, D, 340, 170))    # players per rank: wanted, and the floor to open it
USED = 5                       # games per player that count
TAKE = 7                       # recordings per player that we fetch: some fall out
TRIES = 12                     # recordings per player that we ask for at most
PERIOD = "19.2b"
FROM, UNTIL = utc(2026, 12, 20), challengers.LAST_COUNT          # its games that ended in this time
TOP = 300                      # the world's first places belong to the Challenger store
DEEP = 1000                    # places per server that the site lists
LIST = "https://api.metatft.com/tft-leaderboard/v2/{server}?offset={offset}&limit=100"
AGAIN = 100                    # players asked between two full counts
PRIOR = 8                      # players that the guess of a share weighs as much as
DAILY = 60                     # seconds that a sign of the daily download counts
STATISTICS = 130               # requests of each hour left to the statistics of the day until they are here (they need about 105)
LISTING = challengers.TOP + challengers.TOP // 100   # requests of a Challenger list
CHALLENGER = 900               # of a whole Challenger day: the list, its recordings (411 new ones on 29 December) and the statistics
START = 50                     # requests that must have room before a run starts
EARLY = 100                    # players asked: from here on the list is not read again
LAST_HOUR = 82800              # from 23:00 UTC on: the next hours belong to the Challenger list and its games
AGAIN_DAY = UNTIL // 86400     # the day on which the second asking may begin, after UNTIL
REST = 3600                    # seconds without a new start after a run that ended with failures
FRESH = 30                     # seconds that a look for a running game counts


# ---------- files ----------

def _file(data_dir, name):
    return Path(data_dir) / "ranks" / name


def raw_path(data_dir, uid):
    return Path(data_dir) / "raw" / "ranks" / f"{uid}.json.gz"


def _save(path, x):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    if path.suffix == ".gz":
        with gzip.open(tmp, "wt", encoding="utf-8", compresslevel=6) as f:
            json.dump(x, f, separators=(",", ":"), ensure_ascii=False)
    else:
        tmp.write_text(json.dumps(x, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def _load(path, other=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return other


def read_list(data_dir):
    return _load(_file(data_dir, "list.json"))


def record(data_dir):
    try:
        lines = _file(data_dir, "record.jsonl").read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return []
    out = []
    for x in lines:
        try:
            out.append(json.loads(x))
        except ValueError:                       # cut short by a crash
            pass
    return out


class _Everybody:
    def __contains__(self, _):
        return True


class Quiet(names.Hasher):
    """The same hash as names.Hasher, but it adds nobody to the list of names."""

    def __init__(self, data_dir):
        self.salt, self.known = names._salt(data_dir), _Everybody()


# ---------- may we ask? ----------

def closed(data_dir, now):
    """Why no rank download may run now, or ""."""
    if why := gate.closed(data_dir, now, "ranks"):
        return why
    try:
        if abs(now - (Path(data_dir) / "lab" / "daily-alive").stat().st_mtime) < DAILY:
            return "the daily download is at work"
    except FileNotFoundError:
        pass
    if challengers.running(data_dir, now):
        return "the Challenger list job is running"
    if now % 86400 >= LAST_HOUR:
        return "the hour before the next Challenger list stays free"
    events = challengers.read_record(data_dir)
    if not day.listed(events, now):
        return "today's Challenger list comes first"
    listed = max(e["t"] for e in events if e["job"] == "games" and e["what"] == "finish")
    if not any(e["job"] == "fights" and e["what"] == "finish" and e["why"] == "complete" and e["run"] >= listed for e in events):
        return "the Challenger games of today's list come first"
    if room(data_dir, now) < 1:
        return FULL
    return ""


FULL = "the day has no room left for the ranks"


def room(data_dir, now):
    """How many requests the ranks may send now: what is left of the last 24 hours once today's statistics, the next list, its
    recordings and its statistics have their place. Those may come as fast as the gate lets them, and the list needs room for all
    of itself when it starts. A request of now still counts at any moment of the next 24 hours."""
    first, out = day.next_list(now), gate.DAILY
    for times in gate.counts(data_dir, now):
        out = min(out, gate.DAILY - len(times))
        for k in range(0, CHALLENGER, START):
            at = first + k / gate.HOURLY * gate.HOUR
            if at - gate.DAY < now:
                out = min(out, gate.DAILY - max(LISTING, k + START) - sum(t > at - gate.DAY for t in times))
    return out - _statistics(data_dir, now)


@contextlib.contextmanager
def alone(data_dir):
    """Whether this is the only rank download. The lock belongs to the process, not to the file: it is free as soon as the
    process or its container is gone, and the file that stays behind means nothing."""
    p = _file(data_dir, "run.lock")
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
        else:
            yield True


def over(data_dir, now):
    """Why the first asking is not started again, or "": it has ended, or its last run ended with failures less than an hour ago."""
    ends = [e for e in record(data_dir) if e["what"] == "finish"]
    if any(e["why"] == "complete" or e["why"].startswith("nobody left") for e in ends):
        return "the first asking is over"
    if ends and now - ends[-1]["t"] < REST and re.search(r"failures in a row|err(or|no)|^\w+$", ends[-1]["why"], re.I):
        return f"the last run ended with failures ({ends[-1]['why'][:80]}): an hour of rest"
    return ""


def playing(data_dir, now, sleep=time.sleep):
    """Why we must keep quiet for the player of this PC, or "". Only a fresh "no" of the look for a game means free."""
    p = Path(data_dir) / "game-look"
    for wait in (12, 0):
        try:
            word, age = p.read_text(encoding="utf-8").strip(), now - p.stat().st_mtime
        except OSError:
            word, age = "", 0
        if word == "yes" and age <= FRESH:
            return "game open"
        if word == "no" and age <= FRESH:
            return ""
        if wait:                                 # caught while it was being written: one more look
            sleep(wait)
            now += wait
    return "no fresh look for a running game"


def most_an_hour(data_dir, now):
    """How many requests the last hour may hold before this job waits. The gate stops every job at gate.HOURLY; this one leaves
    room for the statistics (tftcoach.collect, backend/jobs/global_stats.py) until both have ended today."""
    return gate.HOURLY - _statistics(data_dir, now)


def _statistics(data_dir, now):
    """Requests to leave free for today's statistics: none once both have ended."""
    last = {}
    try:
        for x in gate.log_file(data_dir, now).read_text(encoding="utf-8", errors="replace").splitlines():
            if m := re.match(r'\{"t": ([\d.]+), "job": "(collect|global)"', x):
                last[m[2]] = float(m[1])
    except FileNotFoundError:
        pass
    return (0 if len(last) == 2 and max(last.values()) < now - 600 else STATISTICS)


def asker(data_dir, get, now, sleep, stop, log):
    """`get` with the rules of the daily download: one wait a day for "too many requests", a refusal ends it for every job."""
    waits = [0] if gate.limited_today(data_dir, "ranks", now()) else []

    def halted(what):
        gate.stop(data_dir, what, now())
        log(f"ranks: STOPPED by MetaTFT ({what}). It stays stopped until someone gives a new go")

    def ask(url):
        def wait(seconds):
            if waits:
                raise challengers.RateLimited(url, seconds)
            waits.append(seconds)
            sleep(seconds)
            if why := stop():
                raise fights.Halted(why)
        while True:
            if why := stop():
                raise fights.Halted(why)
            if room(data_dir, now()) < 1:
                raise fights.Halted(FULL)
            if (left := gate.hour_wait(data_dir, now(), most_an_hour(data_dir, now()))) <= 0:
                break
            sleep(min(60, left + .01))
        try:
            return get(url, sleep=wait)
        except challengers.RateLimited:
            halted("too many requests")
            raise
        except urllib.error.HTTPError as exc:
            if exc.code in fights.REFUSED:
                halted(f"answer {exc.code}")
            raise
    return ask


def _ends(exc):
    """Must the run end with this error, whatever the next request would give?"""
    return isinstance(exc, (fights.Halted, gate.Closed, challengers.RateLimited)) or getattr(exc, "code", None) in fights.REFUSED


# ---------- the list ----------

def _taken(data_dir):
    """The hashed names of the players in the Challenger store."""
    return {g["player"] for g in fights.read_all(data_dir, "challengers")}


def make_list(data_dir, get, now=time.time, sleep=time.sleep):
    """Read the ladder of every server and keep who may be asked, in random order. get(url, sleep=).

    A list read again takes the place of the one before for everybody, also for players asked already (_rows, _asked).
    The one before stays as list-<when it was read>.json."""
    seed = _load(_file(data_dir, "seed.json"))
    old = read_list(data_dir)
    if old and sum(e["what"] == "asked" for e in record(data_dir)) >= EARLY:
        raise ValueError("the big download has already begun: its players keep the rank of the list in use")
    if not seed:                                 # before the first request, so nobody can choose it by what it gives
        seed = {"seed": random.SystemRandom().randrange(10 ** 9), "at": now()}
        _save(_file(data_dir, "seed.json"), seed)

    def page(server, offset):
        return (get(LIST.format(server=server, offset=offset), sleep=sleep) or {}).get("data") or []
    top = {r["player_id"] for offset in range(0, TOP, 100) for r in page("global", offset)}
    who, taken, cells, left = Quiet(data_dir), _taken(data_dir), collections.defaultdict(list), collections.Counter()
    for server in challengers.REGIONS:
        for offset in range(0, DEEP, 100):
            rows, t = page(server, offset), now()
            for r in rows:
                tier, _, rest = str(r.get("rating") or "").partition(" ")
                name = r.get("riot_id") or ""
                if tier not in TIERS or "#" not in name:
                    left["another rank or no name"] += 1
                elif r["player_id"] in top:
                    left["world's first 300"] += 1
                elif {who(name), who(name.partition("#")[0])} & taken:
                    left["in the Challenger store"] += 1
                else:
                    division, _, points = rest.partition(" ")
                    cells[server, tier].append({
                        "id": r["player_id"], "riot_id": name, "server": server, "tier": tier, "division": division,
                        "points": int(re.sub(r"\D", "", points) or 0), "place": r.get("rank"), "read": t,
                        "source": LIST.partition("?")[0].format(server=server)})
            if len(rows) < 100:
                break
    players = []
    for (server, tier), group in sorted(cells.items()):
        group.sort(key=lambda p: str(p["id"]))
        random.Random(f"{seed['seed']} {server} {tier}").shuffle(group)
        players += group
    out = {"seed": seed["seed"], "at": now(), "left_out": dict(left), "players": players}
    if old:
        _save(_file(data_dir, time.strftime("list-%Y-%m-%dT%H%M%S.json", time.gmtime(old["at"]))), old)
    _save(_file(data_dir, "list.json"), out)
    return out


# ---------- how many players from which server ----------

def _most(caps, want):
    """The most players a pair can have with no server above half of them, up to `want`."""
    return next((t for t in range(want, 0, -1) if sum(min(c, t // 2) for c in caps.values()) >= t), 0)


def quotas(avail, share, found, pairs=None):
    """{(number of the pair, server): players per rank}: the same on both sides.

    avail: {(server, tier): players we can get}, share: how many of the asked have enough recordings, found: players here.
    Cheapest first, where a player already here or already wanted for the other pair is free, with a push towards more
    servers that is smaller than the cost of a new player.
    """
    pairs = PAIRS if pairs is None else pairs
    out, held = {}, dict(found)
    for p, (a, b, want, _) in enumerate(pairs):
        caps = {s: c for s in {s for s, _ in avail} if (c := min(avail.get((s, a), 0), avail.get((s, b), 0)))}
        total = _most(caps, want)
        n = dict.fromkeys(sorted(caps), 0)

        def cost(s):
            new = [t for t in (a, b) if n[s] >= held.get((s, t), 0)]
            return sum(1 / max(share.get((s, t), 0), .01) + USED for t in new) + USED * n[s] / total
        for i in range(total):
            free = [s for s in n if n[s] < min(caps[s], total // 2)]
            few = [s for s in free if not n[s]] if i < 3 else []         # at least three servers
            n[min(few or free, key=cost)] += 1
        for s, k in n.items():
            if k:
                out[p, s] = k
                for t in (a, b):
                    held[s, t] = max(held.get((s, t), 0), k)
    return out


def need(quota, pairs=None):
    """{(server, tier): players}: a player who serves two pairs counts once."""
    out = {}
    for (p, s), k in quota.items():
        for t in (PAIRS if pairs is None else pairs)[p][:2]:
            out[s, t] = max(out.get((s, t), 0), k)
    return out


def _guess(data_dir):
    """(server, tier) -> share of the listed players with enough recordings, from the small counts made before."""
    asked, good = collections.Counter(), collections.Counter()
    for f in sorted(Path(data_dir).glob("ranks/share-*.json")):
        for r in _load(f)["asked"]:
            if r.get("ok"):
                for k in ((), r["server"], (r["server"], r["tier"])):
                    asked[k] += 1
                    good[k] += r["games"] >= USED

    def share(server, tier):
        x = .5
        for k in ((), server, (server, tier)):   # each step weighs the step before as PRIOR players
            x = (good[k] + PRIOR * x) / (asked[k] + PRIOR)
        return x
    return share


# ---------- what we have ----------

def _tier(word):
    word = str(word or "").split()
    return word[0].upper() if word else "UNKNOWN"


def _listed(data_dir):
    return {p["id"]: p for p in (read_list(data_dir) or {"players": []})["players"]}


def _rows(data_dir):
    """The recordings here, each with the rank its player has on the list in use (None: no longer on it)."""
    on = _listed(data_dir)
    return [{**g, "server": on[g["who"]]["server"], "tier": on[g["who"]]["tier"]} if g["who"] in on else {**g, "tier": None}
            for g in fights.read_all(data_dir, "ranks")]


def _asked(data_dir, events=None):
    """The players asked, each with the rank on the list in use; who is no longer on it keeps the one of then."""
    on = _listed(data_dir)
    return [{**e, "on": e["id"] in on, **({k: on[e["id"]][k] for k in ("server", "tier")} if e["id"] in on else {})}
            for e in (record(data_dir) if events is None else events) if e["what"] == "asked"]


def _again(events):
    """The pages of the second asking: {player: its line in the record}."""
    return {e["id"]: e for e in events if e["what"] == "again"}


def _row(raw, uid, player, who):
    """One lab line of a recording, or None when it is of no use here."""
    if not isinstance(raw, dict) or fights.private(raw):
        return None
    row = fights.compact(raw, "ranks", who, uid)
    return row and {**row, "who": player["id"], "server": player["server"], "tier": player["tier"],
                    "named": raw.get("summoner_tier") or "Unknown", "lobby": sorted({who(n) for n in exam.lobby(raw) if n})}


def _why_not(g, taken=()):
    if g["tier"] is None:
        return "player is no longer on the list"
    named = _tier(g["named"])
    stamp = patches.stamp(g["set"], g["ended"])
    if g["player"] in taken:
        return "player is in the Challenger store"
    if named != g["tier"] and named in TIERS + OTHERS:
        return "file names another rank"
    if not FROM <= g["ended"] < UNTIL or stamp["period"] != PERIOD or stamp["uncertain"]:
        return "outside the time or patch"
    return ""


def _older_too(g, player):
    """This game was over before the list was read and names another rank. A rank changes once, not back, so every older
    game of the player was played in another rank as well. After the list it only means that the player has moved since."""
    return _why_not(g) == "file names another rank" and g["ended"] < player["read"]


def _usable(rows, taken, want=USED):
    left, good = collections.Counter(), []
    for g in rows:
        if why := _why_not(g, taken):
            left[why] += 1
        else:
            good.append(g)
    lobby = lobbies.same(good, {g["id"]: set(g["lobby"]) for g in good})
    first, out = {}, collections.defaultdict(list)
    for g in sorted(good, key=lambda g: g["id"]):
        if first.setdefault(lobby[g["id"]], g["id"]) == g["id"]:
            out[g["who"]].append(g)
        else:
            left["same lobby as another one"] += 1
    return {p: sorted(v, key=lambda g: (-g["ended"], g["id"]))[:want] for p, v in out.items()}, dict(left)


def usable(data_dir, want=USED):
    """({player: the newest `want` games that count}, {why a game was left out: how many}). For counts, not for a look."""
    return _usable(_rows(data_dir), _taken(data_dir), want)


def _full(games):
    """{(server, tier): players with enough games}"""
    return collections.Counter((v[0]["server"], v[0]["tier"]) for v in games.values() if len(v) >= USED)


LOST = ("no longer on the list", "too few recordings", "another rank", "other")       # why an asked player does not count


def count(data_dir):
    rows, taken = _rows(data_dir), _taken(data_dir)
    games, left = _usable(rows, taken)
    events = record(data_dir)
    again = _again(events)
    asked = [{**e, "games": max(e["games"], again[e["id"]]["games"])} if e["id"] in again else e for e in _asked(data_dir, events)]
    full = _full(games)
    n = quotas(full, dict.fromkeys(full, 1), full)
    pairs = [{"ranks": [a, b], "wanted": want, "floor": floor, "players": sum(k for (q, _), k in n.items() if q == p),
              "servers": {s: k for (q, s), k in sorted(n.items()) if q == p}} for p, (a, b, want, floor) in enumerate(PAIRS)]
    ranks = {}
    for t in TIERS:
        mine = [e for e in asked if e["tier"] == t]
        ranks[t] = {"asked": len(mine), "recorded": sum(e["games"] > 0 for e in mine),
                    "enough recordings": sum(e["games"] >= USED for e in mine),
                    "players": sum(k for (_, x), k in full.items() if x == t),
                    "games": sum(len(v) for v in games.values() if v[0]["tier"] == t and len(v) >= USED),
                    "servers": {s: k for (s, x), k in sorted(full.items()) if x == t}}
        if again:                                # nobody of them counted before it
            twice = [e["id"] for e in mine if e["id"] in again]
            ranks[t]["second asking"] = {"asked": len(twice), "players": sum(len(games.get(i, ())) >= USED for i in twice)}
    moved = {g["who"] for g in rows if _why_not(g) == "file names another rank"}
    lost = {t: collections.defaultdict(collections.Counter) for t in TIERS}
    for e in asked:
        if len(games.get(e["id"], ())) < USED:
            lost[e["tier"]][e["server"]]["no longer on the list" if not e["on"] else "too few recordings" if e["games"] < USED else
                                         "another rank" if e["id"] in moved else "other"] += 1
    lost = {t: {s: dict(k) for s, k in sorted(v.items())} for t, v in lost.items()}
    differ = {}
    for s in sorted({g["server"] for g in rows}):
        mine = [g for g in rows if g["server"] == s]
        differ[s] = [sum(_why_not(g) == "file names another rank" for g in mine), len(mine)]
    return {"pairs": pairs, "ranks": ranks, "left_out": left, "lost": lost, "files that name another rank": differ,
            "unknown": sum(_tier(g["named"]) not in TIERS + OTHERS for v in games.values() for g in v),
            "serve both pairs": {b: sum(min(k, n.get((p + 1, s), 0)) for (q, s), k in n.items() if q == p)
                                 for p, (_, b, _, _) in enumerate(PAIRS[:-1])}}


def say(c):
    out = []
    for p in c["pairs"]:
        out.append(f"{p['ranks'][0].title()} - {p['ranks'][1].title()}: {p['players']} of {p['wanted']} players per rank "
                   f"(not opened below {p['floor']}); " + ", ".join(f"{s} {k}" for s, k in p["servers"].items()))
    for t, r in c["ranks"].items():
        out.append(f"{t.title()}: asked {r['asked']}, any recording {r['recorded']}, {USED} or more {r['enough recordings']}, "
                   f"players that count {r['players']} with {r['games']} games")
    for t, r in c["ranks"].items():
        if x := r.get("second asking"):
            out.append(f"{t.title()}: {x['players']} of the {r['players']} players that count came in through the second asking "
                       f"({x['asked']} asked again)")
    for t, v in c["lost"].items():
        for why in LOST:
            if any(why in k for k in v.values()):
                out.append(f"{t.title()}, lost players, {why}: " + ", ".join(f"{s} {k[why]}" for s, k in v.items() if why in k))
    out.append("left out: " + (", ".join(f"{k} {v}" for k, v in sorted(c["left_out"].items())) or "nothing"))
    out.append("files that name another rank: " + ", ".join(f"{s} {a}/{b}" for s, (a, b) in c["files that name another rank"].items()))
    out.append(f"games whose file names no rank: {c['unknown']}; players in both pairs: "
               + ", ".join(f"{t.title()} {k}" for t, k in c["serve both pairs"].items()))
    return out


# ---------- the download ----------

class _State:
    """Who was asked, who is next, and how many are still missing."""

    def __init__(self, data_dir):
        self.d, self.rows, self.events = data_dir, _rows(data_dir), record(data_dir)
        self.taken, self.who, self.guess = _taken(data_dir), Quiet(data_dir), _guess(data_dir)
        listed = read_list(data_dir)
        self.seed, self.players = listed["seed"], {p["id"]: p for p in listed["players"]}
        self.asked = {e["id"]: e for e in _asked(data_dir, self.events)}
        self.again = _again(self.events)
        self.queue = collections.defaultdict(list)
        for p in listed["players"]:
            if p["id"] not in self.asked:
                self.queue[p["server"], p["tier"]].append(p)
        self.seen = {e["id"] for e in self.events if e["what"] in ("got", "useless", "failed")}
        self.recount()

    def recount(self):
        self.found = _full(_usable(self.rows, self.taken)[0])
        asked = collections.Counter((e["server"], e["tier"]) for e in self.asked.values())
        self.share, avail = {}, {}
        for c in {*self.queue, *asked}:
            self.share[c] = (self.found[c] + PRIOR * self.guess(*c)) / (asked[c] + PRIOR)
            avail[c] = self.found[c] + math.ceil(len(self.queue[c]) * self.share[c])
        here = quotas(self.found, self.share, self.found)            # enough already? then nothing more is asked for
        done = all(sum(k for (q, _), k in here.items() if q == p) >= x[2] for p, x in enumerate(PAIRS))
        self.quota = here if done else quotas(avail, self.share, self.found)
        self.missing = {c: k - self.found[c] for c, k in need(self.quota).items() if k > self.found[c] and self.queue[c]}

    def short(self):
        """The pairs that are under their goal with the players here."""
        n = quotas(self.found, self.share, self.found)
        return [f"{a.title()}-{b.title()}" for i, (a, b, want, _) in enumerate(PAIRS) if sum(k for (q, _), k in n.items() if q == i) < want]

    def qualify(self):
        """Who belongs to the second asking, in its random order: asked, with a recording then, and still too few games that count."""
        full = {i for i, v in _usable(self.rows, self.taken)[0].items() if len(v) >= USED}
        ids = sorted(i for i, e in self.asked.items() if e["games"] and i in self.players and i not in full
                     and not {self.who(x) for x in (self.players[i]["riot_id"], self.players[i]["riot_id"].partition("#")[0])} & self.taken)
        random.Random(f"{self.seed} second asking").shuffle(ids)
        return ids

    def next(self, first):
        """The next player to ask, or None: a random cell, one that needs more questions more often."""
        cells = self.missing
        if first:
            n = collections.Counter(e["tier"] for e in self.asked.values())
            short = [t for t in TIERS if n[t] < first and any(q for (_, x), q in self.queue.items() if x == t)]
            if not short:
                return None
            t = min(short, key=lambda t: n[t])
            cells = {c: k for c, k in self.missing.items() if c[1] == t} or {c: len(q) for c, q in self.queue.items() if c[1] == t}
        cells = {c: k / self.share[c] for c, k in sorted(cells.items()) if self.queue[c]}
        if not cells:
            return None
        rng = random.Random(f"{self.seed} draw {len(self.asked)}")
        return self.queue[rng.choices(list(cells), list(cells.values()))[0]].pop(0)


def plan(data_dir):
    """What a run would still ask for, without asking: {"requests", "pairs", "cells"}."""
    s = _State(data_dir)
    cells = {c: [k, math.ceil(k / s.share[c])] for c, k in sorted(s.missing.items())}
    again, here = s.qualify(), collections.Counter(g["who"] for g in s.rows if not _why_not(g, s.taken))
    tiers = collections.Counter(s.players[i]["tier"] for i in again)
    return {"requests": sum(ask + k * TAKE for k, ask in cells.values()),
            "pages": sum(ask for _, ask in cells.values()), "recordings": sum(k * TAKE for k, _ in cells.values()),
            "pairs": [{"ranks": [a, b], "wanted": want, "floor": floor, "players": sum(k for (q, _), k in s.quota.items() if q == p),
                       "servers": {x: k for (q, x), k in sorted(s.quota.items()) if q == p}}
                      for p, (a, b, want, floor) in enumerate(PAIRS)],
            "cells": {f"{a} {b}": v for (a, b), v in cells.items()},
            "second asking": {"players": {t: tiers[t] for t in TIERS}, "requests": sum(1 + max(TAKE - here[i], 0) for i in again)}}


def _draw(data_dir, s, now):
    """(who is asked again, "") in the order written down once, before the first request, or (None, why it may not begin)."""
    p = _file(data_dir, "again.json")
    if not p.exists():
        if now < UNTIL or now // 86400 != AGAIN_DAY:
            return None, "the second asking begins on 5 January after 13:00 UTC or not at all"
        if s.missing:
            return None, "the first asking is not over"
        if not (short := s.short()):
            return None, "every pair has its players"
        _save(p, {"seed": s.seed, "at": now, "short": short, "order": s.qualify()})
    return _load(p)["order"], ""


def run(data_dir, get=None, now=time.time, sleep=time.sleep, log=print, first=None, most=None, stop=lambda: "", again=False):
    """Ask until every pair has its players, or until `first` players of each rank were asked, or `most` requests were sent.
    With `again` it is the second asking instead: everybody who qualifies once more, to the end.
    Returns the number of new recordings, or None when it did not start."""
    if why := closed(data_dir, now()) or stop() or (FULL if room(data_dir, now()) < START else ""):
        log(f"ranks: not now, {why}")
        return None
    with alone(data_dir) as free:
        if not free:
            log("ranks: not now, another rank download is running")
            return None
        return _run(data_dir, get, now, sleep, log, first, most, stop, again)


def _run(data_dir, get, now, sleep, log, first, most, stop, again):
    order, why = None, ""
    if again:
        order, why = _draw(data_dir, _State(data_dir), now()) if read_list(data_dir) else (None, "nobody was asked yet")
    elif _file(data_dir, "again.json").exists():
        why = "the second asking has begun: nobody new is asked after it"
    if why:
        log(f"ranks: not now, {why}")
        return None
    sent = [0]

    def halt():
        return stop() or (f"{most} requests sent" if most and sent[0] >= most else "")
    get = get or challengers.through(data_dir, "ranks", now, halt)
    ask_ = asker(data_dir, get, now, sleep, halt, log)

    def ask(url, **_):
        out = ask_(url)
        sent[0] += 1
        return out
    started, new, fails = now(), 0, 0

    def note(what, **more):
        p = _file(data_dir, "record.jsonl")
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": now(), "run": started, "what": what, **more}) + "\n")

    def failed(exc, uid, what):
        nonlocal fails
        note(what, id=uid, code=getattr(exc, "code", None))
        log(f"  {uid}: failed ({type(exc).__name__} {getattr(exc, 'code', '')})")
        fails += 1
        if fails >= fights.MAX_FAILS:
            raise fights.Halted(f"{fails} failures in a row")

    def may():
        """Wait for a short sign of the daily job; anything else that closes the door ends the run."""
        for _ in range(DAILY // 5 + 2):
            why = stop() or closed(data_dir, now())
            if why != "the daily download is at work":
                break
            sleep(5)
        if why:
            raise fights.Halted(why)

    def take(p, files):
        """The recordings of one player, newest first, until TAKE are good, USED can't be reached any more or the rank is an older one."""
        nonlocal new, fails
        good = [g for g in s.rows if g["who"] == p["id"] and not _why_not(g, s.taken)]
        n, files = len(good), files[:TRIES]
        if again:                                # some are here already; games newer than one of an older rank may still count
            n = sum(g["id"] not in twice for g in good)
            older = {g["id"] for g in s.rows if g["who"] == p["id"] and _older_too(g, p)}
            files = files[:next((i for i, (uid, _) in enumerate(files) if uid in older), len(files))]
            files = [x for x in files if x[0] not in s.seen]
        old = not again and any(g["who"] == p["id"] and _older_too(g, p) for g in s.rows)
        for i, (uid, url) in enumerate(files):
            if n >= TAKE or n + len(files) - i < USED or old:
                break
            if uid in s.seen:
                continue
            if fights.raw_path(data_dir, uid).exists():              # the Challenger store has this very recording
                note("useless", id=uid, why="in the Challenger store")
                s.seen.add(uid)
                break
            try:
                raw = ask(url)
            except Exception as exc:             # one bad file must not end the run
                if _ends(exc):
                    raise
                s.seen.add(uid)
                failed(exc, uid, "failed")
                continue
            fails = 0
            s.seen.add(uid)
            row = _row(raw, uid, p, s.who)
            if row is None:
                note("useless", id=uid, why="private, not ranked or too short")
                continue
            _save(raw_path(data_dir, uid), raw)
            note("got", id=uid, who=p["id"])
            s.rows.append(row)
            new += 1
            n += not _why_not(row, s.taken)
            old = _older_too(row, p)
        note("done again" if again else "done", id=p["id"], good=n)
        return n >= USED

    def page(p):
        """Ask for the player's page: the recordings in our time, newest first."""
        nonlocal fails
        name, _, tag = p["riot_id"].partition("#")
        try:
            prof = ask(challengers.PROFILE.format(region=challengers.REGIONS[p["server"]], name=urllib.parse.quote(name, safe=""),
                                                  tag=urllib.parse.quote(tag, safe="")))
            fails = 0
        except urllib.error.HTTPError as exc:
            if exc.code not in fights.GONE:
                raise
            prof = None                          # renamed or gone: an answer, with no recordings
        prof = prof if isinstance(prof, dict) else {}
        files = sorted(((m["created_timestamp"], m["uuid"], m["match_data_url"]) for m in prof.get("app_matches") or []
                        if m.get("match_data_url") and FROM * 1000 <= (m.get("created_timestamp") or 0) < UNTIL * 1000
                        and re.fullmatch(r"[\w-]+", str(m.get("uuid")))), reverse=True)
        e = {"id": p["id"], "server": p["server"], "tier": p["tier"], "games": len(files), "listed": p["read"],
             "page": _tier((prof.get("ranked") or {}).get("rating_text")),
             "files": [[uid, url] for _, uid, url in files[:TRIES]] if len(files) >= USED or again else []}
        note("again" if again else "asked", **e)
        (s.again if again else s.asked)[p["id"]] = e
        return e["files"]

    why, s = "complete", None
    note("start", first=first)
    try:
        if not read_list(data_dir):
            got = make_list(data_dir, ask, now, sleep)
            log(f"ranks: {len(got['players'])} players on the list, left out: {got['left_out']}")
        s = _State(data_dir)
        here = {g["id"] for g in s.rows}
        for e in s.events:                       # a run that broke off had kept files it had no line for yet
            if e["what"] == "got" and e["id"] not in here and e["who"] in s.players:
                with gzip.open(raw_path(data_dir, e["id"]), "rt", encoding="utf-8") as f:
                    s.rows.append(_row(json.load(f), e["id"], s.players[e["who"]], s.who))
        if again:                                # recordings whose lobby is here from another player as well
            kept = {g["id"] for v in _usable(s.rows, s.taken, len(s.rows))[0].values() for g in v}
            twice = {g["id"] for g in s.rows if not _why_not(g, s.taken)} - kept
        done = {e["id"] for e in s.events if e["what"] == ("done again" if again else "done")}
        for e in list((s.again if again else s.asked).values()):         # and a player it was in the middle of
            if e["files"] and e["id"] not in done and e["id"] in s.players:
                may()
                take(s.players[e["id"]], e["files"])
        s.recount()
        since = 0
        left = [s.players[i] for i in order or () if i not in s.again]
        while True:
            p = (left.pop(0) if left else None) if again else s.next(first)
            if p is None:
                if not since or first or again:
                    break
                s.recount()                      # by the full count: is it really enough?
                since = 0
                continue
            may()
            since += 1
            cell = (p["server"], p["tier"])
            try:
                files = page(p)
            except Exception as exc:
                if _ends(exc):
                    raise
                failed(exc, p["id"], "page failed")
                continue
            if files and take(p, files) and cell in s.missing:
                s.missing[cell] -= 1
                if not s.missing[cell]:
                    del s.missing[cell]
            if since >= AGAIN:
                fights.write(data_dir, "ranks", s.rows)
                s.recount()
                since = 0
                log(f"ranks: {len(s.again if again else s.asked)} players asked{' again' * again}, {sum(s.found.values())} count, {len(s.rows)} recordings, {sent[0]} requests")
        short = [f"{a.title()}-{b.title()}" for i, (a, b, want, _) in enumerate(PAIRS)
                 if sum(k for (q, _), k in s.quota.items() if q == i) < want]
        if again:
            why = "the second asking is done" if len(s.again) == len(order) else "a page failed, once more for the rest"
        elif short and not first:
            why = "nobody left to ask for " + ", ".join(short)
        elif first:
            why = f"the first {first} players of each rank"
    except Exception as exc:
        if not (_ends(exc) or isinstance(exc, (OSError, urllib.error.HTTPError))):
            note("finish", why=type(exc).__name__, new=new, requests=sent[0])
            raise
        why = str(exc) or type(exc).__name__
    finally:
        if s and s.rows:
            fights.write(data_dir, "ranks", s.rows)
    note("finish", why=why, new=new, requests=sent[0])
    log(f"ranks: {new} new recordings, {sent[0]} requests answered, ended: {why}")
    return new


# ---------- the files for the judging script ----------

HOLDS = ("summoner", "summoner_name", "summonerName", "riotIdGameName", "display_name", "displayName", "gameName", "board_spectate")
KEYED = ("player_status", "round_outcome", "scouting_duration")   # {name of a player: ...}
DROP = ("tagline", "tag_line", "tagLine", "riotIdTagline", "puuid", "summoner_id", "summonerId", "account_id", "accountId")
ROW = ("id", "src", "player", "place", "ended", "set", "own", "rounds")          # what fights.compact gives


def hide(raw, lobby, who):
    """A recording with every player's name as its hash and without the ids that lead to a player.

    Only in the places where names stand: a player may be called like a field or a round."""
    def one(x):
        return who(x) if isinstance(x, str) and x in lobby else x

    def walk(x, at=(None, None)):
        if isinstance(x, list):
            return [walk(v, at) for v in x]
        if not isinstance(x, dict):
            return one(x) if at[1] in HOLDS or at == ("opponent", "name") else x
        named = at[1] in KEYED or at[0] == "outcomes"
        return {one(k) if named else k: walk(v, (at[1], k)) for k, v in x.items() if k not in DROP or named}
    return walk({k: fights._json(v) if k in ("stage_data", "summoner_info") else v for k, v in raw.items()})


def _same(path, x):
    """Write it, unless it is there already."""
    if _load(path) != x:
        _save(path, x)


def files(data_dir):
    """ranks/players.json, ranks/games.jsonl.gz and ranks/raw/<id>.json.gz, as the judging script of the page reads them.

    No network, no names. A player is the hash of the name without its tag, as in the Challenger store, or with the tag
    where two listed players share the name. The site's list gives a Challenger's place on the server only. On the world
    list stand the first 300 (none of them here), then the others by points: that is how `place` is counted, so it is a
    little too low where a player with more points was left out.
    """
    who, taken, listed, rows = Quiet(data_dir), _taken(data_dir), read_list(data_dir), fights.read_all(data_dir, "ranks")
    bare = {p["id"]: who(p["riot_id"].partition("#")[0]) for p in listed["players"]}
    twice = collections.Counter(bare.values())
    key = {p["id"]: bare[p["id"]] if twice[bare[p["id"]]] == 1 else who(p["riot_id"]) for p in listed["players"]}
    marked = {i for i, h in bare.items() if h in taken} | {g["who"] for g in rows if g["player"] in taken}
    world = sorted((p for p in listed["players"] if p["tier"] == C), key=lambda p: (-p["points"], p["place"], str(p["id"])))
    place = {p["id"]: TOP + n for n, p in enumerate(world, 1)}
    players = {key[p["id"]]: {"tier": p["tier"], "division": p["division"], "points": p["points"], "place": place.get(p["id"]),
                              "server_place": p["place"], "server": p["server"], "frozen": p["id"] in marked, "read": p["read"],
                              "source": p["source"], "seed": listed["seed"]} for p in listed["players"]}
    found = set()
    for g in sorted(fights.read_all(data_dir, "challengers"), key=lambda g: -g["ended"]):
        if g["player"] in found or not fights.raw_path(data_dir, g["id"]).exists():
            continue
        with gzip.open(fights.raw_path(data_dir, g["id"]), "rt", encoding="utf-8") as f:
            raw = json.load(f)
        h = who(raw["summoner_name"])           # hashed again from the name, so equal hashes prove equal hashing
        if h in taken:
            found.add(h)
            word, _, division = str(raw.get("summoner_tier") or "Unknown").partition(" ")
            players.setdefault(h, {"tier": _tier(word), "division": division, "points": None, "place": None, "server_place": None,
                                   "server": str(raw.get("server") or "").lower() or None, "frozen": True, "read": g["ended"],
                                   "source": "newest recording in the Challenger store", "seed": None})
    lines = [{**{k: g[k] for k in ROW}, "player": key[g["who"]]} for g in rows if g["who"] in key]
    new = 0
    for g in lines:
        out = _file(data_dir, "raw") / f"{g['id']}.json.gz"
        if not out.exists():
            with gzip.open(raw_path(data_dir, g["id"]), "rt", encoding="utf-8") as f:
                raw = json.load(f)
            _save(out, hide(raw, {n for n in exam.lobby(raw) if n} | {raw.get("summoner_name")} - {None}, who))
            new += 1
    _same(_file(data_dir, "players.json"), players)
    at = _file(data_dir, "games.jsonl.gz")
    tmp = at.with_suffix(".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8", compresslevel=5) as f:
        for g in lines:
            f.write(json.dumps(g, separators=(",", ":"), ensure_ascii=False) + "\n")
    tmp.replace(at)
    return {"players": len(players), "games": len(lines), "new raw files": new, "frozen": [len(found), len(taken)],
            "listed and frozen": len(marked)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=("list", "plan", "run", "again", "count", "files"))
    ap.add_argument("--data", default="/data")
    ap.add_argument("--first", type=int)
    ap.add_argument("--most", type=int)
    a = ap.parse_args()

    def stop():
        return playing(a.data, time.time())
    if a.what == "run" and (why := over(a.data, time.time())):
        print(f"ranks: not now, {why}")
    elif a.what in ("run", "again"):
        run(a.data, first=a.first, most=a.most, stop=stop, again=a.what == "again")
    elif a.what == "list":
        if why := closed(a.data, time.time()) or stop():
            print(f"ranks: not now, {why}")
            return
        ask = asker(a.data, challengers.through(a.data, "ranks", time.time, stop), time.time, time.sleep, stop, print)
        with alone(a.data) as free:
            if not free:
                print("ranks: not now, another rank download is running")
                return
            got = make_list(a.data, lambda url, sleep: ask(url))
        n = collections.Counter((p["server"], p["tier"]) for p in got["players"])
        for s in challengers.REGIONS:
            print(s, [n[s, t] for t in TIERS])
        print("left out:", got["left_out"])
    elif a.what == "plan":
        p = plan(a.data)
        for x in p["pairs"]:
            print(f"{x['ranks'][0].title()} - {x['ranks'][1].title()}: {x['players']} of {x['wanted']} players per rank;",
                  ", ".join(f"{s} {k}" for s, k in x["servers"].items()))
        for c, (k, ask) in p["cells"].items():
            print(f"  {c}: {k} players, about {ask} to ask")
        print(f"requests still needed: about {p['requests']} ({p['pages']} player pages, {p['recordings']} recordings)")
        x = p["second asking"]
        print(f"a second asking now: {sum(x['players'].values())} players ("
              + ", ".join(f"{t.title()} {k}" for t, k in x["players"].items()) + f"), at most about {x['requests']} requests")
    elif a.what == "files":
        print(files(a.data))
    else:
        print("\n".join(say(count(a.data))))


if __name__ == "__main__":
    main()
