"""L6: challenger timing, round by round, from top-ladder players' MetaTFT app recordings.

Riot's API has only end-of-game boards. MetaTFT keeps, for every player who runs its desktop app,
the same round-by-round recording it keeps for you (level, gold, HP, rolls, board each round), and
serves it on public URLs its own site uses: the global leaderboard, each player's profile (with an
`app_matches` list) and one JSON file per recorded game (about 0.5 MB). The list job (`refresh`) walks the
top of the leaderboard and writes down each player's newest games of the last WINDOW_DAYS, at most every
MAX_AGE_H hours (the auto-refresh goes by the day instead, see day.py). It downloads no game file: the lab's daily download (lab/tftlab/daily.py) fetches each one once,
into data/raw/challengers/. `fill` then reads those files here, without network, with the same parser as your own
MetaTFT games, and keeps only a small per-round summary in data/challengers/games.json.

The page compares your games with their top-4 finishes at the same rounds.
"""
from __future__ import annotations

import datetime as dt
import gzip
import html
import json
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from collections import defaultdict
from pathlib import Path

from . import academy, gate, metatft

LEADERBOARD = "https://api.metatft.com/tft-leaderboard/v2/global?offset={offset}&limit=100"
PROFILE = ("https://api.metatft.com/public/profile/lookup_by_riotid/{region}/{name}/{tag}"
           "?source=full_profile")
# leaderboard server ids -> the ids the profile lookup takes
REGIONS = {"kr": "KR", "euw1": "EUW1", "eun1": "EUN1", "na1": "NA1", "vn2": "VN2", "br1": "BR1", "jp1": "JP1",
           "la1": "LA1", "la2": "LA2", "sg2": "SG2", "tw2": "TW2", "tr1": "TR1", "oc1": "OC1", "ru": "RU",
           "me1": "ME1"}
TOP = 300            # leaderboard places looked at
PER_PLAYER = 15      # newest recorded games taken per player
WINDOW_DAYS = 14
MAX_AGE_H = 12
LAST_COUNT = 1799154000  # 5 January 2027, 13:00 UTC (the lab's samespot.LAST_COUNT): its last list must start after this
PAUSE = 0.5          # seconds between the end of one request and the start of the next; gate.py sets the speed
RETRIES = 3          # tries after "too many requests" before the run stops
RETRY_WAIT = 60      # seconds to wait then, when the site does not say
LEAST_WAIT = 3       # and never less than this
MAX_WAIT = 120       # a longer "come back in" ends the run instead of waiting
LIMITED_RETRY_H = 1  # a run stopped by the rate limit is tried again after this long
RUNNING_H = 2        # a run whose last sign of life is younger than this and that has not finished is still running
SIGN = 600           # seconds between two signs of life while it waits for the end of a game
BIG_ROLL = 5         # rolls in one round that count as a roll-down (10 gold)
MIN_N = 15           # games needed at a round before it is compared
MIN_COMP_MINE = 3    # your games on a carry before that carry gets its own comparison
MIN_COMP_THEIRS = 10 # challenger top-4 games on that carry needed for it
MINE_DAYS = 30       # your games compared: the same set, ending at most this long before their oldest
KEY_ROUNDS = ("2-1", "2-5", "3-2", "3-5", "4-1", "4-2", "4-5", "5-1", "5-5", "6-1")


class RateLimited(Exception):
    """The site kept answering "too many requests"; `wait` is how long it asked us to stay away (s)."""

    def __init__(self, url, wait=0):
        super().__init__(f"too many requests: {url}")
        self.wait = wait


def _get(url, sleep=time.sleep, urlopen=None):
    """One JSON answer. MetaTFT is asked through a gate: urlopen=gate.Gate(data_dir, job).open."""
    for attempt in range(RETRIES + 1):
        req = urllib.request.Request(url, headers={"User-Agent": "tft-coach"})
        try:
            with (urlopen or urllib.request.urlopen)(req, timeout=60) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code != 429:
                raise
            told = gate.told_to_wait(exc.headers, time.time())
            wait = max(RETRY_WAIT if told is None else told, LEAST_WAIT)
            if wait > MAX_WAIT or attempt == RETRIES:     # a long ban ends the run; never sit on it
                raise RateLimited(url, wait) from exc
            sleep(wait)


def through(data_dir, job, now=time.time, halt=lambda: "", **kw):
    """The `get` of a job: _get, through the gate. `halt` says why the job must end, asked after a wait at the gate."""
    door = gate.Gate(data_dir, job, now, halt=halt, **kw)
    return lambda url, sleep=time.sleep: _get(url, sleep, door.open)


def raw_path(data_dir, uid):
    """Where the lab keeps the downloaded file of a game (the same as tftlab.fights.raw_path)."""
    return Path(data_dir) / "raw" / "challengers" / f"{uid}.json.gz"


def read_raw(data_dir, uid):
    """The downloaded file, or None when it is not here (or not readable: a file half written comes next time)."""
    try:
        with gzip.open(raw_path(data_dir, uid), "rt", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, EOFError, ValueError, zlib.error):
        return None


def store_path(data_dir):
    return Path(data_dir) / "challengers" / "games.json"


def load(data_dir):
    try:
        return json.loads(store_path(data_dir).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(data_dir, store):
    p = store_path(data_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(store), encoding="utf-8")
    tmp.replace(p)


def record_path(data_dir):
    return Path(data_dir) / "challengers" / "record.jsonl"


def read_record(data_dir):
    """Every line of the lasting record (see Record), oldest first. A line cut short by a crash is passed over."""
    out = []
    try:
        lines = record_path(data_dir).read_text(encoding="utf-8", errors="replace").splitlines()
    except FileNotFoundError:
        return out
    for x in lines:
        try:
            out.append(json.loads(x))
        except ValueError:
            pass
    return out


def heard(events):
    """The runs, as (job, run), in which the site answered at least one request. The others were offline."""
    return {(e["job"], e["run"]) for e in events if e["what"] == "answer" or e.get("answered") or e.get("code")}


class Record:
    """What one download run did, added line by line to data/challengers/record.jsonl. Nothing is ever removed there:
    games.json forgets a game after WINDOW_DAYS and never knew the ones that failed.

    Each line has t (time), run (start of the run), job ("games", or "boards" for jobs.challenger_boards), and what:
      start    the run started
      answer   the first time the site answered a request of this run; without it the run was offline
      game     first time this game was taken from a player's page: id, url, created (s). A game that was in
               games.json before this record existed has no url
      beyond   a recording on a page that is older than the newest PER_PLAYER: id, created
      url      its address, found later
      got      downloaded and usable: id, ended (s, null when unreadable)
      unusable downloaded, but not ranked or too little recorded: id
      failed   not downloaded, or no address found: id, code (the site's answer, null without one)
      control  no request was answered, so one more went out for a recording that is already here: id
      (Until 28 December 2026 the "games" and "boards" jobs downloaded game files themselves. Now only "fights" does.)
      finish   why ("complete": every player was looked at, or what cut the run short; until 26 December 2026 a run
               stopped looking at MAX_NEW games, "200-game cap"), answered (false: no request got an answer, so its failures
               are the connection's), and counts
    A run without a finish line crashed.
    """

    def __init__(self, data_dir, job, now, log=print, start=True):
        self.path, self.job, self.now, self.log = record_path(data_dir), job, now, log
        self.began, self.answered = time.time(), False
        try:
            old = read_record(data_dir)
        except OSError as exc:
            log(f"the download record could not be read ({exc})")
            old = []
        self.known = {e["id"] for e in old if e["what"] == "game"}
        self.older = {e["id"] for e in old if e["what"] == "beyond"}
        self.got = {e["id"] for e in old if e["what"] == "got"}
        self.urls = {e["id"]: e["url"] for e in old if e.get("url")}
        ran = heard(old)
        self.told = {(e["id"], int(e["t"] // 86400), e["code"]) for e in old
                     if e["what"] == "failed" and (e["job"], e["run"]) in ran}      # one line per game, UTC day and answer
        self.last = {e["job"]: e for e in old if e["what"] == "finish"}
        self.cut = self._cut_short()
        if start:
            self.add("start")

    def _cut_short(self):
        """Did a crash leave half a line at the end? The next line must not be glued to it."""
        try:
            with open(self.path, "rb") as f:
                f.seek(-1, 2)
                return f.read(1) != b"\n"
        except OSError:                          # no file yet, or an empty one
            return False

    def add(self, what, **more):
        line = {"t": round(self.now + time.time() - self.began, 3), "run": self.now, "job": self.job, "what": what, **more}
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.path, "a", encoding="utf-8") as f:
                f.write("\n" * self.cut + json.dumps(line, separators=(",", ":")) + "\n")
            self.cut = False
        except OSError as exc:                   # the pages must not suffer; the run then has no finish line or a gap
            self.log(f"the download record could not be written ({exc})")

    def ask(self, get, url):
        """get(url), writing down at once that the site answered: a crash later in the run must not hide it.
        A page that is not JSON is an answer too."""
        try:
            out = get(url)
        except (RateLimited, urllib.error.HTTPError, json.JSONDecodeError, UnicodeDecodeError):
            self._heard()
            raise
        self._heard()
        return out

    def _heard(self):
        if not self.answered:
            self.answered = True
            self.add("answer")

    def game(self, uid, url=None, created=None):
        if uid not in self.known:
            self.known.add(uid)
            self.add("game", id=uid, url=url, created=created)
        elif url and uid not in self.urls:
            self.add("url", id=uid, url=url)
        if url:
            self.urls[uid] = url

    def beyond(self, uid, created):
        if uid not in self.known and uid not in self.older:
            self.older.add(uid)
            self.add("beyond", id=uid, created=created)

    def failed(self, uid, exc=None):
        code = getattr(exc, "code", None)
        if (uid, int((self.now + time.time() - self.began) // 86400), code) not in self.told:
            self.add("failed", id=uid, code=code)

    def finish(self, why, **counts):
        self.add("finish", why=why, answered=self.answered, **counts)


def main_carry(t):
    """The carry: on the last recorded board, the unit holding the most items (ties: more stars)."""
    for r in reversed(t.get("rounds") or []):
        board = [u for u in r.get("board") or [] if u.get("name")]
        if board:
            u = max(board, key=lambda u: (len(u.get("items") or []), u.get("stars") or 1))
            return u["name"] if u.get("items") else None
    return None


def compact(t):
    """A timeline (yours or theirs) -> the few numbers per round the comparison uses."""
    out = []
    for r in t.get("rounds") or []:
        board = r.get("board") or []
        out.append({"round": r["round"], "kind": r.get("kind"), "level": r.get("fight_level"),
                    "gold": r.get("fight_gold"), "hp": r.get("hp_end"), "rolls": r.get("rolls") or 0,
                    "twos": sum(1 for u in board if (u.get("stars") or 1) >= 2)})
    return {"player": t.get("me"), "placement": t.get("placement"), "ended_at": t.get("ended_at"),
            "carry": main_carry(t), "rounds": out}


def _game(g):
    """One downloaded recording -> compact summary, or None when it is not a usable ranked game."""
    if str(g.get("queue_id")) != metatft.RANKED:
        return None
    # the served file keeps some fields as JSON text
    st = g.get("stage_data")
    if isinstance(st, str):
        try:
            st = json.loads(st)
        except ValueError:
            return None
    info = g.get("summoner_info")
    if isinstance(info, str):
        try:
            info = json.loads(info)
        except ValueError:
            info = None
    t = metatft.to_timeline(dict(g, stage_data=st or [], summoner_info=info if isinstance(info, dict) else {}))
    if not t or not 1 <= (t.get("placement") or 0) <= 8 or len(t["rounds"]) < 10:
        return None
    return dict(compact(t), set=g.get("set"))


def running(data_dir, now=None):
    """Is a list job at work? A crashed one stops counting after RUNNING_H."""
    now = time.time() if now is None else now
    return now - (load(data_dir).get("_meta") or {}).get("running", 0) < RUNNING_H * 3600


def _kept(store, now):
    """Games and waiting games of the last WINDOW_DAYS."""
    cut = now - WINDOW_DAYS * 86400
    games = {k: g for k, g in (store.get("games") or {}).items() if (g.get("ended_at") or 0) >= cut}
    skip = set(store.get("skip") or [])
    waiting = {k: w for k, w in (store.get("waiting") or {}).items()
               if (w[0] or 0) >= cut and k not in games and k not in skip}
    return games, waiting, skip


def fill(data_dir, now=None, log=print):
    """Summaries of the listed games whose file the lab has downloaded. No network. Returns how many are new."""
    now = time.time() if now is None else now
    store = load(data_dir)
    if not store.get("waiting") or running(data_dir, now):
        return 0
    refused = {e["id"] for e in read_record(data_dir) if e["what"] == "unusable"}
    before, new = len(store.get("games") or {}), 0
    games, waiting, skip = _kept(store, now)
    for uid, (_, rating) in list(waiting.items()):
        raw = read_raw(data_dir, uid)
        if raw is None and uid not in refused:
            continue
        try:
            c = _game(raw) if raw else None
        except Exception as exc:             # not in a form we can read
            log(f"  {uid}: game failed ({exc})")
            c = None
        del waiting[uid]
        if c is None:                        # not ranked, or too little recorded
            skip.add(uid)
        else:
            games[uid] = dict(c, rating=rating)
            new += 1
    if running(data_dir):                    # a list job started meanwhile: it saves its own copy
        return 0
    _save(data_dir, dict(store, games=games, waiting=waiting, skip=sorted(skip)))
    log(f"challenger games: {new} new from the lab's files; {len(games)} kept (were {before}), {len(waiting)} wait for their file")
    return new


def refresh(data_dir, now=None, get=None, log=print, top=TOP, per_player=PER_PLAYER, max_age_h=MAX_AGE_H, pause=PAUSE):
    """List the recorded games of top-ladder players. Never raises: a failure keeps the cache."""
    with gate.alone(data_dir, "games") as first:     # also right after the PC slept, when the last sign of life looks old
        if not first:
            log("another challenger download is running; skipped")
            return load(data_dir)
        return _refresh(data_dir, time.time() if now is None else now, get, log, top, per_player, max_age_h, pause)


def _refresh(data_dir, now, get, log, top, per_player, max_age_h, pause):
    store = load(data_dir)
    meta = store.get("_meta") or {}
    if now - meta.get("fetched_at", 0) < max_age_h * 3600:
        log(f"challenger games are {(now - meta['fetched_at']) / 3600:.1f} h old, kept")
        return store
    if LAST_COUNT - max_age_h * 3600 <= now <= LAST_COUNT:   # a list now would push that one past 5 January
        log("challenger games: the next list waits until 5 January, 13:00 UTC")
        return store
    if running(data_dir, now):
        log("another challenger download is running; skipped")
        return store
    if get is None:
        if shut := gate.closed(data_dir, now, "games") or gate.no_room(data_dir, now, top + top // 100):   # players and pages
            log(f"challenger games: MetaTFT is not asked, {shut}")
            return store
        get = through(data_dir, "games", quiet=True, beat=lambda why: waiting_for(why))
    games, waiting, skip = store.get("games") or {}, store.get("waiting") or {}, set(store.get("skip") or [])
    begun = signed = time.time()

    def keep():
        """Save what is known so far, with a sign of life: the auto-refresh ticks every 5 minutes, a list takes hours."""
        nonlocal signed
        signed = time.time()
        meta["running"] = now + signed - begun
        _save(data_dir, {"_meta": meta, "games": games, "waiting": waiting, "skip": sorted(skip)})

    def waiting_for(why):
        nonlocal told
        if why != told:
            log(f"challenger games: waiting, {why}")
            told = why
        if time.time() - signed >= SIGN:
            keep()
    meta, told = dict(meta), ""
    keep()
    rec = Record(data_dir, "games", now, log)
    for uid, g in games.items():
        if uid not in rec.got:               # downloaded before the record existed
            rec.game(uid)
            rec.add("got", id=uid, ended=g.get("ended_at") or None)
    since_ms = (now - WINDOW_DAYS * 86400) * 1000
    new, players, recording, pages, lost, unnamed = 0, 0, 0, 0, 0, 0
    empty, refused = False, ""
    try:
        board = []
        time.sleep(pause)                    # another MetaTFT job may have ended a moment ago
        for offset in range(0, top, 100):
            try:
                page = (rec.ask(get, LEADERBOARD.format(offset=offset)) or {}).get("data") or []
            finally:
                time.sleep(pause)
            empty = empty or not page
            board += page
    except Exception as exc:                 # offline, site change: never break the reports
        log(f"MetaTFT leaderboard download failed ({exc}); keeping {len(games)} cached games")
        rec.finish("rate limit" if isinstance(exc, RateLimited) else "stopped" if isinstance(exc, gate.Closed) else "refused" if gate.over(exc) else "no ladder")
        if rec.answered:                     # the site is there but said no: not again before an hour, or as long as it asks
            wait = max(LIMITED_RETRY_H * 3600, getattr(exc, "wait", 0))
            store = dict(store, _meta={"fetched_at": now - max_age_h * 3600 + wait})
        _save(data_dir, store)               # otherwise as it was: not running, retried next tick
        return store
    limited = False
    try:
        for p in board[:top]:
            name, _, tag = (p.get("riot_id") or "").partition("#")
            region = REGIONS.get(p.get("summoner_region") or "")
            if not name or not tag or not region:
                unnamed += 1
                continue
            players += 1
            try:
                pages += 1
                prof = rec.ask(get, PROFILE.format(region=region, name=urllib.parse.quote(name),
                                                   tag=urllib.parse.quote(tag)))
            except RateLimited:
                raise
            except Exception as exc:
                if gate.over(exc):
                    log(f"challenger games: stopped, {exc}")
                    refused = "stopped" if isinstance(exc, gate.Closed) else "refused"
                    break
                lost += 1
                log(f"  {p.get('riot_id')}: profile failed ({exc})")
                continue
            finally:
                time.sleep(pause)
            apps = sorted((a for a in (prof or {}).get("app_matches") or []
                           if (a.get("created_timestamp") or 0) >= since_ms and a.get("match_data_url")),
                          key=lambda a: -(a.get("created_timestamp") or 0))
            for a in apps[per_player:]:
                rec.beyond(a.get("uuid") or a["match_data_url"], a["created_timestamp"] / 1000)
            apps = apps[:per_player]
            recording += bool(apps)
            for a in apps:
                uid = a.get("uuid") or a["match_data_url"]
                if uid in skip:
                    continue
                new += uid not in rec.known
                rec.game(uid, a["match_data_url"], a["created_timestamp"] / 1000)
                if uid not in games:         # its file is the lab's to fetch; fill() reads it here
                    waiting[uid] = [a["created_timestamp"] / 1000, p.get("rating")]
            keep()
    except RateLimited as exc:
        limited = max(LIMITED_RETRY_H * 3600, exc.wait)
    # failed player pages may hide games nobody knows of: up to 1 in 20 is let through
    why = ("rate limit" if limited else refused if refused else "offline" if not rec.answered else "empty ladder page" if empty else
           "player pages failed" if lost * 20 > pages else "complete")
    rec.finish(why, pages=pages, failed_pages=lost, unnamed=unnamed, new=new, waiting=len(waiting))
    games, waiting, skip = _kept({"games": games, "waiting": waiting, "skip": skip}, now)
    # stopped by the rate limit: the next try comes when the site allows (1 h at least), not MAX_AGE_H later
    stamp = now - max_age_h * 3600 + limited if limited else now
    store = {"_meta": {"fetched_at": stamp}, "games": games, "waiting": waiting, "skip": sorted(skip)}
    _save(data_dir, store)
    log(f"challenger games: {new} new on the pages of {recording} of {players} top players who record; "
        f"{len(games)} kept (last {WINDOW_DAYS} days), {len(waiting)} wait for their file"
        + (f"; stopped by MetaTFT's rate limit, the rest in {limited / 3600:.1f} h" if limited else ""))
    return store


# --- comparison ------------------------------------------------------------------------------------

def _mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def per_round(games):
    """Round label -> averages over the games that reached it; rolls are counted from the start."""
    acc = {}
    for g in games:
        total = 0
        for r in g["rounds"]:
            total += r.get("rolls") or 0
            a = acc.setdefault(r["round"], {"level": [], "gold": [], "hp": [], "rolls": [], "twos": []})
            a["level"].append(r.get("level"))
            a["gold"].append(r.get("gold"))
            a["hp"].append(r.get("hp"))
            a["rolls"].append(total)
            a["twos"].append(r.get("twos"))
    return {lab: dict({k: _mean(v) for k, v in a.items()}, n=len(a["level"]))
            for lab, a in acc.items()}


def rolldowns(games, k=4):
    """When the big roll happens: the round with a game's most rolls (at least BIG_ROLL), and its level."""
    count, none = {}, 0
    for g in games:
        best = max(g["rounds"], key=lambda r: r.get("rolls") or 0, default=None)
        if not best or (best.get("rolls") or 0) < BIG_ROLL:
            none += 1
            continue
        key = (best["round"], best.get("level"))
        count.setdefault(key, []).append(best["rolls"])
    n = len(games) or 1
    rows = sorted(count.items(), key=lambda kv: (-len(kv[1]), academy.round_key(kv[0][0])))[:k]
    return {"rows": [{"round": r, "level": lv, "share": len(v) / n, "rolls": _mean(v)} for (r, lv), v in rows],
            "none": none / n}


GAPS = (  # metric, phrase, minimum difference worth a line, how it is written, words for +/-
    ("level", "level", 0.4, "{:.1f}", ("higher", "lower")),
    ("rolls", "rolls so far", 4, "{:.0f}", ("more", "fewer")),
    ("gold", "gold at the fight", 8, "{:.0f}", ("more", "less")),
    ("twos", "2-star units", 0.8, "{:.1f}", ("more", "fewer")),
)


def gaps(mine, theirs, k=3, min_theirs=MIN_N):
    """The biggest differences, one per metric, as sentences, largest (relative to the threshold) first."""
    out = []
    for key, phrase, floor, fmt, words in GAPS:
        best = None
        for lab in KEY_ROUNDS:
            m, t = mine.get(lab) or {}, theirs.get(lab) or {}
            if m.get("n", 0) < 3 or t.get("n", 0) < min_theirs or m.get(key) is None or t.get(key) is None:
                continue
            d = m[key] - t[key]
            if abs(d) >= floor and (best is None or abs(d) > abs(best[1])):
                best = (lab, d, m[key], t[key])
        if best:
            lab, d, mv, tv = best
            word = words[0] if d > 0 else words[1]
            text = (f"At {lab}: {phrase} — you {fmt.format(mv)}, challengers {fmt.format(tv)} "
                    f"({fmt.format(abs(d))} {word} for you).")
            out.append((abs(d) / floor, key, lab, text))
    return [dict(key=k_, round=lab, text=t) for _, k_, lab, t in sorted(out, reverse=True)[:k]]


def build(store, my_games):
    games = list((store.get("games") or {}).values())
    newest = max(games, key=lambda g: g.get("ended_at") or 0, default={}).get("set")
    games = [g for g in games if g.get("set") == newest]     # a new set starts a new comparison
    top4 = [g for g in games if (g.get("placement") or 9) <= 4]
    # your games of the same set, from at most MINE_DAYS before their oldest game
    since = min((g.get("ended_at") or 0 for g in games), default=0) - MINE_DAYS * 86400
    mine = [compact(t) for t in my_games
            if t.get("set") in (None, newest) and (t.get("ended_at") or 0) >= since]
    theirs, yours = per_round(top4), per_round(mine)
    comps, thin = same_comp(top4, mine)
    return {"games": len(games), "top4": len(top4), "players": len({g.get("player") for g in games}),
            "set": newest, "fetched_at": (store.get("_meta") or {}).get("fetched_at"),
            "theirs": theirs, "yours": yours, "mine": len(mine),
            "gaps": gaps(yours, theirs), "roll_theirs": rolldowns(top4), "roll_yours": rolldowns(mine),
            "avg_place": _mean([g.get("placement") for g in games]), "comps": comps, "comps_thin": thin}


def same_comp(top4, mine):
    """Your carries with MIN_COMP_MINE+ games, each against challenger top-4 games on the same carry.

    Reroll comps stay low and fast-8 comps level early, so the all-comps average can call a good
    reroll game "behind on levels". Carries without enough challenger games go to the thin list."""
    theirs_by, mine_by = defaultdict(list), defaultdict(list)
    for g in top4:
        if g.get("carry"):
            theirs_by[g["carry"]].append(g)
    for g in mine:
        if g.get("carry"):
            mine_by[g["carry"]].append(g)
    comps, thin = [], []
    for carry, ms in sorted(mine_by.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        if len(ms) < MIN_COMP_MINE:
            continue
        ts = theirs_by.get(carry) or []
        if len(ts) < MIN_COMP_THEIRS:
            thin.append((carry, len(ms), len(ts)))
            continue
        yr, tr = per_round(ms), per_round(ts)
        comps.append({"carry": carry, "mine": len(ms), "theirs": len(ts), "yours_rounds": yr,
                      "theirs_rounds": tr, "gaps": gaps(yr, tr, min_theirs=MIN_COMP_THEIRS),
                      "your_place": _mean([g.get("placement") for g in ms])})
    return comps, thin


def _f(v, fmt="{:.1f}"):
    return "–" if v is None else fmt.format(v)


_COMP_COLS = (("level", "Level", "{:.1f}"), ("gold", "Gold", "{:.0f}"), ("rolls", "Rolls so far", "{:.0f}"),
              ("twos", "2-stars", "{:.1f}"))


def _comp_parts(c, name):
    """'On your own comps': per carry, the gaps against challengers who played that carry, and a key-round table."""
    e = html.escape
    comps, thin = c.get("comps") or [], c.get("comps_thin") or []
    if not comps and not thin:
        return []
    out = ["<h2>On your own comps</h2>",
           f"<p class='sub'>Your carries with {MIN_COMP_MINE}+ games, each against challenger top-4 games on the "
           f"same carry (the unit holding the most items at the end).</p>"]
    for x in comps:
        place = f", your average place {x['your_place']:.1f}" if x.get("your_place") is not None else ""
        out.append(f"<h3>{e(name(x['carry']))} carry: your {x['mine']} games vs {x['theirs']} challenger "
                   f"top-4 games{place}</h3>")
        if x["gaps"]:
            out.append("<ul>" + "".join(f"<li>{e(g['text'])}</li>" for g in x["gaps"]) + "</ul>")
        else:
            out.append("<p>Close to them at every key round on this comp.</p>")
        rows = []
        for lab in KEY_ROUNDS:
            t, m = x["theirs_rounds"].get(lab) or {}, x["yours_rounds"].get(lab) or {}
            if t.get("n", 0) < MIN_COMP_THEIRS or not m.get("n"):
                continue
            rows.append("<tr><td>" + e(lab) + "</td>" + "".join(
                f"<td>{_f(m.get(k), f)}</td><td class='dim'>{_f(t.get(k), f)}</td>" for k, _, f in _COMP_COLS)
                + "</tr>")
        if rows:
            head = "".join(f"<th>{h} you</th><th>them</th>" for _, h, _ in _COMP_COLS)
            out.append(f"<table><tr><th>Round</th>{head}</tr>{''.join(rows)}</table>")
    if thin:
        out.append("<p class='sub'>Not enough challenger games yet on: " + ", ".join(
            f"{e(name(carry))} ({mine} of yours, {theirs} of theirs)" for carry, mine, theirs in thin)
            + f". They need {MIN_COMP_THEIRS}.</p>")
    return out


def render(c, name=None):
    from . import report
    e = html.escape
    if not c["top4"]:
        body = ("<h1>You vs challengers</h1><p class='sub'>No challenger recordings downloaded yet. The "
                "auto-refresh fetches them (once a day); by hand: <code>docker run --rm -v "
                "&lt;repo&gt;/data:/data tft-coach challengers</code>.</p>")
        return report._page("TFT coach – you vs challengers", body)
    when = dt.datetime.fromtimestamp(c["fetched_at"] or 0).strftime("%d %b %H:%M")
    parts = [
        "<h1>You vs challengers, round by round</h1>",
        f"<p class='sub'>{c['top4']} top-4 finishes out of {c['games']} ranked games ({e(str(c['set'] or ''))}, "
        f"last {WINDOW_DAYS} days) by {c['players']} top-ladder players who record their games with the "
        f"MetaTFT app, downloaded {when}. Their column uses only those top-4 finishes; yours uses your "
        f"{c['mine']} recorded games.</p>",
    ]
    parts += _comp_parts(c, name or (lambda i: i))
    parts.append("<h2>All comps together</h2>")
    if c.get("comps") or c.get("comps_thin"):
        parts.append("<p class='sub'>Every comp mixed: a reroll game and a fast-8 game level differently, "
                     "so read this as the broad picture.</p>")
    if c["gaps"]:
        parts.append("<ul>" + "".join(f"<li>{e(g['text'])}</li>" for g in c["gaps"]) + "</ul>")
    else:
        parts.append("<p>Your round-by-round numbers are close to theirs at every key round.</p>")
    rows = []
    for lab in KEY_ROUNDS:
        t, m = c["theirs"].get(lab) or {}, c["yours"].get(lab) or {}
        if t.get("n", 0) < MIN_N:
            continue
        rows.append("<tr><td>" + e(lab) + "</td>" + "".join(
            f"<td>{_f(m.get(k), f)}</td><td class='dim'>{_f(t.get(k), f)}</td>"
            for k, f in (("level", "{:.1f}"), ("gold", "{:.0f}"), ("rolls", "{:.0f}"), ("twos", "{:.1f}"),
                         ("hp", "{:.0f}"))) + "</tr>")
    head = "".join(f"<th>{h} you</th><th>them</th>" for h in ("Level", "Gold", "Rolls so far", "2-stars", "HP"))
    parts += ["<h2>Round by round</h2>",
              "<p class='sub'>Gold is what you held when the fight started; rolls are counted from the start "
              "of the game.</p>",
              f"<table><tr><th>Round</th>{head}</tr>{''.join(rows)}</table>"]

    def roll_table(r):
        body = "".join(f"<tr><td>{e(x['round'])}</td><td>{_f(x['level'], '{:.0f}')}</td>"
                       f"<td>{x['share']:.0%}</td><td>{_f(x['rolls'], '{:.0f}')}</td></tr>" for x in r["rows"])
        return (f"<table><tr><th>Round</th><th>Level</th><th>Games</th><th>Rolls that round</th></tr>{body}"
                f"</table><p class='sub'>No round with {BIG_ROLL}+ rolls: {r['none']:.0%} of games.</p>")
    parts += ["<h2>When the big roll happens</h2>",
              f"<p class='sub'>The round with a game's most rolls ({BIG_ROLL} or more), and the level then.</p>",
              "<h3>Challengers (top 4)</h3>", roll_table(c["roll_theirs"]),
              "<h3>You</h3>", roll_table(c["roll_yours"]),
              "<p class='sub'><a href='plan.html'>Before your next game</a> · <a href='quiz.html'>Practice quiz</a>"
              " · <a href='index.html'>All games</a></p>"]
    return report._page("TFT coach – you vs challengers", "".join(parts))


def write(out_dir, store, my_games, name=None):
    c = build(store, my_games)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    path = out / "challengers.html"
    path.write_text(render(c, name), encoding="utf-8")
    return path, c
