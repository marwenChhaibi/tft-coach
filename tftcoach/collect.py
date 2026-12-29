"""One database for every source we may use, ready for analysis: data/collect/collect.db.

`collect` fetches what is due (MetaTFT once per UTC day and last of its jobs, see day.py;
the other sources at most every 12 h; one request at a time with a pause) and
reads the files other jobs already downloaded, so nothing is requested twice. `collect --riot` adds raw
ranked games from several ranks and regions through Riot's official API.

Counting the same game twice is prevented like this:
- raw games: `matches` has one row per Riot match id and `boards` one per match and player, whichever job
  brought the game. MetaTFT recordings carry no Riot match id, and pairing them by time, finish and
  board gives only chance hits (tried on real data), so they stay in `recordings`: never add the two.
- published statistics (MetaTFT, tactics.tools): every site samples the same Riot games, so their counts
  are never added together. Each answer is a `snapshot` with its source, rank, days and sample size.
  View `latest` = the newest snapshot of each; `best` = one row per number, from the largest sample.
- one source over time: windows of days overlap, so snapshots are never added; an unchanged answer is
  not stored again. Only MetaTFT's single-rank files are summed (into "DIAMOND+" and so on, view `plus`):
  a board is in exactly one of them.

Not kept: augment statistics, player names, anything about a game in progress. The file stays in data/
(not in git): the statistics belong to the sites they come from, so do not publish them.
"""
from __future__ import annotations

import datetime as dt
import gzip
import hashlib
import json
import random
import re
import sqlite3
import time
import urllib.error
import urllib.request
from collections import defaultdict
from pathlib import Path

from . import day, gate, tactics, tactics_comps
from .boards import board_from_participant
from .riot import ELITE_TIERS, RANKED_TFT_QUEUE, RiotAuthError

HOUR = 3600
REQUESTS = 40        # places in the hour that MetaTFT's rank files must find free (they need about 33)
EVERY = 12 * HOUR
RETRY = HOUR
PAUSE = 2.0
DAYS = 3
TIERS = ("IRON", "BRONZE", "SILVER", "GOLD", "PLATINUM", "EMERALD", "DIAMOND", "MASTER", "GRANDMASTER", "CHALLENGER")
SPAN_OFF = 0.001                    # how far a total may be from the ranks it is said to cover
STAT_API = "https://api-hc.metatft.com/tft-stat-api/{file}?queue=1100&patch=current&days={days}"
STAT_FILES = {"units_distribution": "unit", "items": "itemName", "traits": "trait"}
ACADEMY = "https://tftacademy.com/api/tierlist/comps?set={set}"
TACTICS_RANK = {"master": "MASTER+", "diamond": "DIAMOND+", "emerald": "EMERALD+", "platinum": "PLATINUM+",
                "gm": "GRANDMASTER+"}
MIN_ROWS = 30                       # fewer rows than this is a broken answer, not a statistic
RIOT_DAYS = 7                       # our own games: how far back their statistics look
RIOT_PLATFORMS = ("euw1", "na1", "kr")
RIOT_TIERS = ("MASTER", "DIAMOND", "EMERALD", "PLATINUM")
RIOT_PLAYERS, RIOT_GAMES = 10, 5    # per region and rank, per run: at most 63 calls
LOCK = 2 * HOUR

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs(name TEXT PRIMARY KEY, checked_at REAL, ok_at REAL, error TEXT);
CREATE TABLE IF NOT EXISTS tiers(tier TEXT PRIMARY KEY, ord INTEGER);

CREATE TABLE IF NOT EXISTS matches(
    match_id TEXT PRIMARY KEY, platform TEXT, queue_id INTEGER, set_number INTEGER,
    game_datetime INTEGER, patch TEXT);
CREATE TABLE IF NOT EXISTS boards(
    match_id TEXT, puuid TEXT, placement INTEGER, level INTEGER, gold_left INTEGER, last_round INTEGER,
    damage INTEGER, units TEXT, traits TEXT, PRIMARY KEY(match_id, puuid));
CREATE TABLE IF NOT EXISTS players(puuid TEXT PRIMARY KEY, platform TEXT, tier TEXT, lp INTEGER, seen_at REAL);
CREATE TABLE IF NOT EXISTS recordings(
    recording_id TEXT PRIMARY KEY, tier TEXT, set_number INTEGER, placement INTEGER, ended_at REAL,
    rounds TEXT);

CREATE TABLE IF NOT EXISTS snapshots(
    id INTEGER PRIMARY KEY, source TEXT, dataset TEXT, rank TEXT, days REAL, set_number INTEGER, patch TEXT,
    boards INTEGER, source_updated REAL, fetched_at REAL, checked_at REAL, sha TEXT, raw BLOB);
CREATE INDEX IF NOT EXISTS snap_scope ON snapshots(source, dataset, rank, fetched_at);
CREATE TABLE IF NOT EXISTS facts(
    snapshot_id INTEGER, kind TEXT, key TEXT COLLATE NOCASE, detail TEXT COLLATE NOCASE, n INTEGER,
    avg REAL, top4 REAL, win REAL, places TEXT, rank TEXT,
    PRIMARY KEY(snapshot_id, kind, key, detail, rank)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS comps(
    snapshot_id INTEGER, comp TEXT, name TEXT, units TEXT, traits TEXT, style TEXT, tier TEXT,
    extra TEXT, PRIMARY KEY(snapshot_id, comp));
"""
VIEWS_VERSION = 3                   # raise it when a view below changes
VIEWS = """
DROP VIEW IF EXISTS best; DROP VIEW IF EXISTS plus; DROP VIEW IF EXISTS latest;
DROP VIEW IF EXISTS latest_snapshots; DROP VIEW IF EXISTS board_units; DROP VIEW IF EXISTS games;
CREATE VIEW latest_snapshots AS SELECT * FROM snapshots s WHERE id = (
    SELECT id FROM snapshots x WHERE x.source=s.source AND x.dataset=s.dataset
        AND (x.rank=s.rank OR (s.source='metatft' AND s.dataset IN ('comps','comp_details')))  -- see rank_span
    ORDER BY checked_at DESC, id DESC LIMIT 1);
CREATE VIEW latest AS SELECT s.source, s.dataset, f.rank, s.days, s.set_number, s.patch, s.boards, s.fetched_at,
    f.kind, f.key, f.detail, f.n, f.avg, f.top4, f.win, f.places
    FROM latest_snapshots s JOIN facts f ON f.snapshot_id = s.id;
CREATE VIEW plus AS SELECT l.source, l.dataset, t.tier || '+' AS rank, l.days, l.set_number, l.patch,
    SUM(l.boards) AS boards, MIN(l.fetched_at) AS fetched_at, l.kind, l.key, l.detail, SUM(l.n) AS n,
    SUM(l.n * l.avg) / SUM(l.n) AS avg, SUM(l.n * l.top4) / SUM(l.n) AS top4, SUM(l.n * l.win) / SUM(l.n) AS win,
    NULL AS places
    FROM latest l JOIN tiers r ON r.tier = l.rank JOIN tiers t ON t.ord <= r.ord
    WHERE l.source = 'metatft' AND l.dataset IN ('units_distribution', 'items', 'traits')
    GROUP BY l.source, l.dataset, t.tier, l.set_number, l.patch, l.kind, l.key, l.detail;
CREATE VIEW best AS SELECT * FROM (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY set_number, kind, key, detail, rank ORDER BY n DESC, source) AS pick
    FROM (SELECT * FROM latest UNION ALL SELECT * FROM plus)) WHERE pick = 1;
CREATE VIEW board_units AS SELECT b.match_id, b.puuid, b.placement, b.level, p.tier AS player_tier,
    json_extract(u.value, '$.id') AS unit, json_extract(u.value, '$.tier') AS stars,
    json_extract(u.value, '$.items') AS items
    FROM boards b LEFT JOIN players p ON p.puuid = b.puuid, json_each(b.units) u;
"""


class Stop(RuntimeError):
    """The site said no (403, 429...): leave it alone until the next run."""


def path(data_dir):
    return Path(data_dir) / "collect" / "collect.db"


def connect(p):
    if str(p) != ":memory:":
        Path(p).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(p), timeout=60)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    if con.execute("PRAGMA user_version").fetchone()[0] != VIEWS_VERSION:
        relabel(con)
        con.executescript(f"{VIEWS} PRAGMA user_version={VIEWS_VERSION};")
    con.executemany("INSERT OR IGNORE INTO tiers VALUES(?,?)", [(t, i) for i, t in enumerate(TIERS)])
    con.commit()
    return con


def fetch_json(url, urlopen=urllib.request.urlopen):
    req = urllib.request.Request(url, headers={"User-Agent": "tft-coach", "Accept-Encoding": "gzip"})
    try:
        with urlopen(req, timeout=120) as r:
            raw = r.read()
    except urllib.error.HTTPError as e:
        raise Stop(f"HTTP {e.code}") from None
    return json.loads(gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw)


# --- small helpers ---------------------------------------------------------
def _read(p):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def set_no(text):
    m = re.search(r"\d+", str(text or ""))
    return int(m.group()) if m else None


def of_set(name, set_number):
    """False for ids that carry another set's number (DA_18_Ahri in set 19); ids without one are kept."""
    nums = {int(x) for x in re.findall(r"(?<!\d)(\d{2})(?=_|$)", name or "")}
    return not nums or set_number is None or set_number in nums


def from_places(places):
    """Counts for places 1..8 -> (n, average place, top-4 share, win share)."""
    n = sum(places)
    if len(places) != 8 or not n:
        return None
    return n, round(sum((i + 1) * c for i, c in enumerate(places)) / n, 4), sum(places[:4]) / n, places[0] / n


def rank_span(total, per_tier):
    """Which ranks a total covers: "ALL", "DIAMOND+"..., or None when no group fits. per_tier = {tier: boards}.
    MetaTFT's comp files do not say it, and it moved from Emerald and up to Diamond and up on 25 December 2026, so it
    is read from the numbers: the sum of a tier and all above it that equals the total (they agree within 0.02%)."""
    if not total:
        return None
    sums = [(abs(sum(per_tier.get(t, 0) for t in TIERS[i:]) - total), -i) for i in range(len(TIERS))]
    off, i = min(sums)                  # a tie (a tier without boards) names only the tiers that were counted
    if off > total * SPAN_OFF:
        return None
    return "ALL" if i == 0 else TIERS[-i] + ("+" if -i < len(TIERS) - 1 else "")


def relabel(con):
    """MetaTFT comp snapshots stored as "ALL" before 25 December 2026 get the ranks they really cover."""
    ranks = {r["id"]: r["fetched_at"] for r in con.execute(
        "SELECT id, fetched_at FROM snapshots WHERE source='metatft' AND dataset='comps_by_rank'")}
    for s in con.execute("SELECT id, dataset, fetched_at FROM snapshots WHERE source='metatft' AND rank='ALL' "
                         "AND dataset IN ('comps','comp_details')").fetchall():
        kind = "comp" if s["dataset"] == "comps" else "comp_level"
        total = con.execute("SELECT SUM(n) FROM facts WHERE snapshot_id=? AND kind=?", (s["id"], kind)).fetchone()[0]
        near = min(ranks, key=lambda i: abs(ranks[i] - s["fetched_at"]), default=None)
        per = dict(con.execute("SELECT rank, SUM(n) FROM facts WHERE snapshot_id=? GROUP BY rank", (near,)).fetchall())
        rank = rank_span(total, per) or "UNKNOWN"
        with con:
            con.execute("UPDATE facts SET rank=? WHERE snapshot_id=?", (rank, s["id"]))
            con.execute("UPDATE snapshots SET rank=? WHERE id=?", (rank, s["id"]))


def _pct(x):
    return None if x is None else x / 100


# --- snapshots -------------------------------------------------------------
def store(con, source, dataset, rank, facts, now, comps=(), days=None, set_number=None, patch=None,
          boards=None, updated=None, raw=None, replace=False):
    """Keep one answer. facts: [(kind, key, detail, n, avg, top4, win, places or None[, rank])].
    The same content as last time only gets a new checked_at. Returns True when something new was stored."""
    rows = [(k, key, str(d or ""), n, a, t, w, json.dumps(p) if p else None, r[0] if r else rank)
            for k, key, d, n, a, t, w, p, *r in facts]
    comps = [tuple(json.dumps(x) if isinstance(x, (list, dict)) else x for x in c) for c in comps]
    sha = hashlib.sha256(json.dumps([set_number, patch, sorted(rows, key=str), sorted(comps, key=str)])
                         .encode()).hexdigest()
    last = con.execute("SELECT id, sha FROM snapshots WHERE source=? AND dataset=? AND rank=? "
                       "ORDER BY checked_at DESC, id DESC LIMIT 1", (source, dataset, rank)).fetchone()
    with con:
        if last and last["sha"] == sha:
            con.execute("UPDATE snapshots SET checked_at=? WHERE id=?", (now, last["id"]))
            return False
        if replace and last:            # computed from our own games: can be computed again, so no history
            con.execute("DELETE FROM facts WHERE snapshot_id=?", (last["id"],))
            con.execute("DELETE FROM snapshots WHERE id=?", (last["id"],))
        blob = gzip.compress(json.dumps(raw, separators=(",", ":")).encode(), mtime=0) if raw is not None else None
        sid = con.execute(
            "INSERT INTO snapshots(source,dataset,rank,days,set_number,patch,boards,source_updated,fetched_at,"
            "checked_at,sha,raw) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (source, dataset, rank, days, set_number, patch, boards, updated, now, now, sha, blob)).lastrowid
        con.executemany("INSERT INTO facts(snapshot_id,kind,key,detail,n,avg,top4,win,places,rank) "
                        "VALUES(?,?,?,?,?,?,?,?,?,?)", [(sid, *r) for r in rows])
        con.executemany("INSERT INTO comps VALUES(?,?,?,?,?,?,?,?)", [(sid, *c) for c in comps])
    return True


def _checked(con, source, dataset, rank):
    r = con.execute("SELECT MAX(checked_at) FROM snapshots WHERE source=? AND dataset=? AND rank=?",
                    (source, dataset, rank)).fetchone()
    return r[0] or 0


# --- MetaTFT, one file per rank -------------------------------------------
def stat_facts(file, answer):
    """One tft-stat-api answer -> (facts, set number)."""
    rows = answer.get("results") or []
    set_number = set_no(answer.get("tft_set"))
    if set_number is None:              # units_distribution does not say: take the set most ids carry
        nums = [int(x) for r in rows for x in re.findall(r"(?<!\d)(\d{2})(?=_|$)", r.get("unit") or "")]
        set_number = max(set(nums), key=nums.count) if nums else None
    key, acc = STAT_FILES[file], defaultdict(lambda: [0] * 8)
    for r in rows:
        if len(r.get("places") or []) != 8 or not of_set(r[key], set_number):
            continue
        kinds = [("unit", ""), ("unit_items", str(r["numItems"]))] if file == "units_distribution" else \
            [("item" if file == "items" else "trait", "")]
        for kind, detail in kinds:
            a = acc[(kind, r[key], detail)]
            for i, c in enumerate(r["places"]):
                a[i] += c
    facts = [(*k, *s, p) for k, p in acc.items() if (s := from_places(p))]
    if len(facts) < MIN_ROWS:
        raise ValueError(f"{file}: only {len(facts)} usable rows")
    return facts, set_number


def metatft(con, now, fetch, sleep, log, every=EVERY, **_):
    new = asked = 0
    for rank in ("ALL", *TIERS):
        for file in STAT_FILES:
            if now - _checked(con, "metatft", file, rank) < every:
                continue
            if asked:
                sleep(PAUSE)
            asked += 1
            url = STAT_API.format(file=file, days=DAYS) + ("" if rank == "ALL" else f"&rank={rank}")
            a = fetch(url)
            facts, set_number = stat_facts(file, a)
            p = a.get("resolved_patch") or {}
            new += store(con, "metatft", file, rank, facts, now, days=DAYS, set_number=set_number,
                         patch=f"{p.get('patch') or ''}{p.get('b_patch_version') or ''}" or None,
                         boards=sum(g.get("count") or 0 for g in a.get("games") or []) or None,
                         updated=(a.get("updated") or 0) / 1000 or None, raw=a)
    log(f"MetaTFT by rank: {asked} files asked, {new} new")


# --- files other jobs download --------------------------------------------
def tactics_tools(con, data_dir, now, log, get=tactics.refresh, sleep=time.sleep, **_):
    """The five rank files (tactics.refresh keeps its own 12 h cache, shared with the reports)."""
    new, failed = 0, []
    for rank, label in TACTICS_RANK.items():
        before = (tactics.load(data_dir, rank) or {}).get("fetched_at")
        s = get(data_dir, rank, log=log)
        if not s or now - s["fetched_at"] > EVERY + HOUR:
            failed.append(rank)
        if s:
            nums = [int(x) for u in s["units"] for x in re.findall(r"(\d{2})$", u)]
            row = lambda x: (x["count"], x["place"], _pct(x.get("top4")), _pct(x.get("win")), None)  # noqa: E731
            facts = [("unit", u, "", *row(x)) for u, x in s["units"].items()]
            facts += [("item", i, "", *row(x)) for i, x in s["items"].items()]
            facts += [("trait", t.replace("__", "_"), "", *row(x)) for t, x in (s.get("traits") or {}).items()]
            new += store(con, "tactics.tools", "general", label, [f for f in facts if f[3]], s["fetched_at"], days=2,
                         set_number=max(set(nums), key=nums.count) if nums else None, boards=s.get("games"),
                         updated=s.get("updated"))
        if (s or {}).get("fetched_at") != before:
            sleep(PAUSE)
    log(f"tactics.tools: {new} new of {len(TACTICS_RANK)} ranks")
    if failed:
        raise ValueError("no fresh file for " + ", ".join(failed))


def tactics_tools_comps(con, data_dir, now, log, fetch, sleep, **_):
    """tactics.tools' comps for four ranks: own dataset and own kinds (tt_...), never mixed with MetaTFT's.
    A 403 or 429 ends the run; any other failure keeps that rank's old file and goes on."""
    new, asked, failed = 0, 0, []
    for rank in tactics_comps.RANKS:
        old = tactics_comps.load(data_dir, rank)
        if asked and not (old and now - old["fetched_at"] < tactics_comps.MAX_AGE_H * HOUR):
            sleep(PAUSE)
        try:
            s, got = tactics_comps.refresh(data_dir, rank, fetch, log=log, now=now)
        except Stop:
            raise
        except Exception as e:  # noqa: BLE001 - one bad file must not stop the other ranks
            asked += 1
            failed.append(f"{rank} ({type(e).__name__})")
            continue
        asked += got
        facts, comps = tactics_comps.facts(s)
        new += store(con, "tactics.tools", "comps", TACTICS_RANK[rank], facts, s["fetched_at"], comps,
                     days=tactics_comps.days(s), set_number=tactics_comps.set_number(s), boards=s["count"])
    log(f"tactics.tools comps: {asked} files asked, {new} new")
    if failed:
        raise ValueError("no fresh file for " + ", ".join(failed))


def metatft_comps(con, data_dir, now, log, **_):
    """data/global (written by jobs.global_stats): comps, item sets, boards, and comps by rank and by day."""
    s = _read(Path(data_dir) / "global" / "stats.json")
    if not s or not s.get("comps"):
        return log("MetaTFT comps: no file yet")
    at, updated = s["fetched_at"], s.get("patch_updated")
    facts = [("comp", cid, "", c["games"], c["avg"], None, None, None) for cid, c in s["comps"].items()]
    facts += [("build", u, "+".join(sorted(items)), n, avg, None, None, None) for u, items, n, avg in s["builds"]]
    facts += [("held_board", "+".join(b), f"level {lvl}, comp {cid}", n, avg, None, None, None)
              for lvl, rows in s["held"].items() for b, n, avg, _w, cid in rows]
    facts += [("final_board", "+".join(b), f"level {lvl}, comp {cid}", n, avg, None, None, None)
              for lvl, rows in s["final"].items() for b, n, avg, cid in rows]
    comps = [(cid, " + ".join(n[0] for n in c["name"]), c["units"], c["traits"], c.get("style"), None,
              {"reach": c.get("reach")}) for cid, c in s["comps"].items()]
    per = {t: sum((c.get("ranks") or {}).get(t, (0,))[0] for c in s["comps"].values()) for t in TIERS}
    boards = sum(c["games"] for c in s["comps"].values())
    rank = rank_span(boards, per) or "UNKNOWN"
    new = store(con, "metatft", "comps", rank, facts, at, comps, set_number=s.get("set"), updated=updated,
                boards=boards)
    d = _read(Path(data_dir) / "global" / "details.json") or {}
    # every single rank, over the same days; the totals above cover only some of them (rank_span): own dataset
    by_rank = [("comp", cid, "", n, avg, None, None, None, rank) for cid, c in s["comps"].items()
               for rank, (n, avg) in (c.get("ranks") or {}).items()]
    if by_rank:
        new += store(con, "metatft", "comps_by_rank", "ALL", by_rank, at, set_number=s.get("set"), updated=updated)
    more = []
    for cid, c in (d.get("comps") or {}).items():
        more += [("comp_day", cid, r["day"][:10], r["count"], r["avg"], None, None, None) for r in c.get("trends") or []
                 if r.get("count")]
        more += [("comp_level", cid, r["level"], r["count"], r["avg"], None, None, None)
                 for r in c.get("final_levels") or [] if r.get("count")]
        more += [("comp_unit_stars", cid, f"{u['unit']} {t['tier']}*", t["count"], t["avg"], None, None, None)
                 for u in c.get("unit_stats") or [] for t in u.get("tiers") or [] if t.get("count")]
    if more:
        of = rank_span(sum(n for kind, _, _, n, *_ in more if kind == "comp_level"), per) or "UNKNOWN"
        new += store(con, "metatft", "comp_details", of, more, d["fetched_at"], set_number=s.get("set"),
                     updated=updated)
    log(f"MetaTFT comps: {len(comps)} comps, ranks {rank}, {new} new")


def academy(con, now, fetch, log, **_):
    """TFT Academy's hand-made comp list: tiers and boards, not statistics. No texts, augments or authors."""
    r = con.execute("SELECT MAX(set_number) FROM snapshots").fetchone()
    if not r[0]:
        return log("TFT Academy: current set not known yet")
    guides = fetch(ACADEMY.format(set=r[0])).get("guides") or []
    ids = lambda xs: [{"id": x["apiName"], "stars": x.get("stars"), "items": x.get("items") or []}  # noqa: E731
                      for x in xs or [] if x.get("apiName")]
    comps = [(g.get("compSlug") or g["id"], g.get("title"), ids(g.get("finalComp")), [], g.get("style"), g.get("tier"),
              {"early": ids(g.get("earlyComp")), "difficulty": g.get("difficulty"), "updated": g.get("updated"),
               "carousel": [x.get("apiName") for x in g.get("carousel") or []]})
             for g in guides if g.get("isPublic", True) and g.get("finalComp")]
    comps = list({c[0]: c for c in comps}.values())
    if len(comps) < 5:
        raise ValueError(f"only {len(comps)} comps")
    new = store(con, "tftacademy", "guides", "ALL", [], now, comps, set_number=r[0])
    log(f"TFT Academy: {len(comps)} comps, {'new' if new else 'unchanged'}")


# --- raw games -------------------------------------------------------------
def add_match(con, match_id, info, boards):
    """One Riot game. Returns False, and changes nothing, when it is already here."""
    cur = con.execute("INSERT OR IGNORE INTO matches VALUES(?,?,?,?,?,?)", (
        match_id, match_id.split("_")[0], info["queue_id"], info["set_number"], info["game_datetime"], info["patch"]))
    if not cur.rowcount:
        return False
    con.executemany("INSERT OR IGNORE INTO boards VALUES(?,?,?,?,?,?,?,?,?)", [
        (match_id, b["puuid"], b["placement"], b["level"], b["gold_left"], b["last_round"], b["damage"],
         b["units"], b["traits"]) for b in boards])
    return True


def add_riot_match(con, m):
    bs = [board_from_participant(m, p) for p in m["info"]["participants"]]
    if not bs:
        return False
    return add_match(con, m["metadata"]["match_id"], bs[0],
                     [{**b, "units": json.dumps(b["units"]), "traits": json.dumps(b["traits"])} for b in bs])


def add_player(con, puuid, platform, tier, lp, now):
    con.execute("INSERT INTO players VALUES(?,?,?,?,?) ON CONFLICT(puuid) DO UPDATE SET platform=excluded.platform,"
                "tier=excluded.tier, lp=excluded.lp, seen_at=excluded.seen_at WHERE excluded.seen_at >= seen_at",
                (puuid, platform, tier.upper(), lp, now))


def import_tft_db(con, data_dir, log, **_):
    """The games the coach's own sync downloads (tft.db), read-only."""
    p = Path(data_dir) / "tft.db"
    if not p.exists():
        return log("tft.db: none yet")
    src = sqlite3.connect(f"{p.resolve().as_uri()}?mode=ro", uri=True, timeout=30)
    src.row_factory = sqlite3.Row
    try:
        have = {r[0] for r in con.execute("SELECT match_id FROM matches")}
        todo = [r for r in src.execute("SELECT match_id, queue_id, set_number, game_datetime, patch FROM matches")
                if r["match_id"] not in have]
        with con:
            for r in todo:
                add_match(con, r["match_id"], r, src.execute("SELECT * FROM boards WHERE match_id=?", (r["match_id"],)))
            for e in src.execute("SELECT puuid, tier, lp, updated FROM elite"):
                add_player(con, e["puuid"], None, e["tier"], e["lp"], e["updated"])
    finally:
        src.close()
    log(f"tft.db: {len(todo)} new games")


def import_recordings(con, data_dir, log, **_):
    """Top-ladder players' MetaTFT recordings, already downloaded by the challengers jobs."""
    base = Path(data_dir) / "challengers"
    games = (_read(base / "games.json") or {}).get("games") or {}
    boards = (_read(base / "boards.json") or {}).get("games") or {}
    new = 0
    with con:
        for rid, g in games.items():
            rounds = (boards.get(rid) or {}).get("rounds") or {}
            row = (rid, (g.get("rating") or "").split(" ")[0] or None, set_no(g.get("set")), g.get("placement"),
                   g.get("ended_at"), json.dumps({"rounds": g.get("rounds"), "boards": rounds}))
            new += con.execute("SELECT 1 FROM recordings WHERE recording_id=?", (rid,)).fetchone() is None
            con.execute("INSERT OR REPLACE INTO recordings VALUES(?,?,?,?,?,?)", row)
    log(f"recordings: {len(games)} read, {new} new")


def own_stats(con, now, log, **_):
    """Statistics of our raw games, by the player's rank: ranked games of the newest set, last 7 days."""
    s = con.execute("SELECT MAX(set_number) FROM matches WHERE queue_id=?", (RANKED_TFT_QUEUE,)).fetchone()[0]
    acc, boards = defaultdict(lambda: [0] * 8), defaultdict(int)
    newest = con.execute("SELECT MAX(game_datetime) FROM matches").fetchone()[0] or 0
    for r in con.execute("SELECT p.tier, b.* FROM boards b JOIN matches m USING(match_id) JOIN players p USING(puuid) "
                         "WHERE m.queue_id=? AND m.set_number=? AND m.game_datetime>=?",
                         (RANKED_TFT_QUEUE, s, newest - RIOT_DAYS * 86_400_000)):
        if not 1 <= (r["placement"] or 0) <= 8:
            continue
        i, tier = r["placement"] - 1, r["tier"]
        boards[tier] += 1
        acc[(tier, "level", str(r["level"]), "")][i] += 1
        for u in json.loads(r["units"] or "[]"):
            acc[(tier, "unit", u["id"], "")][i] += 1
            acc[(tier, "unit_items", u["id"], str(len(u["items"])))][i] += 1
            acc[(tier, "unit_stars", u["id"], str(u["tier"]))][i] += 1
            for it in u["items"]:
                acc[(tier, "item", it, "")][i] += 1
        for t in json.loads(r["traits"] or "[]"):
            acc[(tier, "trait_count", t["name"], str(t["num_units"]))][i] += 1
    for tier, n in boards.items():
        rows = defaultdict(lambda: [0] * 8)
        for (t, kind, key, detail), p in acc.items():
            if t == tier:               # ids that differ only in case are one unit
                rows[(kind, key.lower(), detail)] = [a + b for a, b in zip(rows[(kind, key.lower(), detail)], p)]
        names = {k[2].lower(): k[2] for k in acc}
        store(con, "riot", "boards", tier, [(k, names[key], d, *from_places(p), p) for (k, key, d), p in rows.items()],
              now, days=RIOT_DAYS, set_number=s, boards=n, replace=True)
    log("own games: " + (", ".join(f"{t.lower()} {n} boards" for t, n in sorted(boards.items())) or "none of a known rank"))


def ladder_page(client, tier, rng):
    """A random page of a rank's ladder. High divisions can have one page or none, so an empty one falls back."""
    division = rng.choice(("I", "II", "III", "IV"))
    for d, page in ((division, rng.randint(1, 3)), (division, 1), ("IV", 1)):
        rows = client.entries(tier, d, page)
        if rows:
            return rows
    return []


def riot(con, clients, now, log, rng=random, **_):
    """A sample of raw ranked games: a few players of each rank and region, their games of the last 3 days."""
    total, errors = 0, []
    for client in clients:
        plat, new = client.platform, 0
        try:
            for tier in RIOT_TIERS:
                pool = client.league(tier.lower()) if tier.lower() in ELITE_TIERS else \
                    ladder_page(client, tier, rng)
                for puuid, lp in rng.sample(pool, min(RIOT_PLAYERS, len(pool))):
                    with con:
                        add_player(con, puuid, plat.upper(), tier, lp, now)
                    for mid in client.match_ids(puuid, count=RIOT_GAMES, start_time=now - DAYS * 86400):
                        if con.execute("SELECT 1 FROM matches WHERE match_id=?", (mid,)).fetchone():
                            continue
                        m = client.match(mid)
                        if m:
                            with con:
                                new += add_riot_match(con, m)
        except RiotAuthError:
            raise
        except Exception as e:  # noqa: BLE001 - one region down must not stop the others
            errors.append(f"{plat}: {type(e).__name__}")
        total += new
        log(f"Riot {plat}: {new} new games ({client.calls} calls)")
    if errors:
        raise ValueError(", ".join(errors))
    return total


# --- running ---------------------------------------------------------------
def due(con, name, now, every):
    r = con.execute("SELECT * FROM jobs WHERE name=?", (name,)).fetchone()
    return not r or now - r["checked_at"] >= (RETRY if r["error"] else every)


def step(con, name, fn, now, every, log, force=False, **kw):
    """Run one source when it is due. A failure is written down and never stops the other sources."""
    if not force and not due(con, name, now, every):
        return True
    err = None
    try:
        fn(con=con, now=now, log=log, **kw)
    except Exception as e:  # noqa: BLE001 - keep what is stored, try again in an hour
        err = f"{type(e).__name__}: {e}"[:200]
        log(f"{name} failed ({err}); what was stored stays")
    with con:
        con.execute("INSERT INTO jobs VALUES(?,?,?,?) ON CONFLICT(name) DO UPDATE SET checked_at=excluded.checked_at,"
                    "ok_at=COALESCE(excluded.ok_at, ok_at), error=excluded.error",
                    (name, now, None if err else now, err))
    return err is None


def run(data_dir, fetch=None, sleep=time.sleep, now=None, log=print, force=False, get_tactics=tactics.refresh):
    now = time.time() if now is None else now
    shut = ""
    if fetch is None:                        # MetaTFT is asked through the gate; the other sites pass straight through
        shut = gate.closed(data_dir, now, "collect") or ("" if force else day.no_statistics(data_dir, now) or gate.no_room(data_dir, now, REQUESTS))
        door = gate.Gate(data_dir, "collect", quiet=True)
        fetch = lambda url: fetch_json(url, door.open)  # noqa: E731
    con = connect(path(data_dir))
    kw = dict(now=now, log=log, force=force, data_dir=data_dir, fetch=fetch, sleep=sleep)
    try:
        with gate.alone(data_dir, "collect") as first:   # this step takes most of an hour, and refresh.vbs ticks every 5 minutes
            if shut := shut or ("" if first else "another copy is at work"):
                log(f"MetaTFT by rank: not asked, {shut}; what was stored stays")
            by_rank = bool(shut) or step(con, "metatft", metatft, every=day.since(now), **kw)
        ok = [by_rank,
              step(con, "tactics.tools", tactics_tools, every=EVERY, get=get_tactics, **kw),
              step(con, "tactics.tools comps", tactics_tools_comps, every=HOUR, **kw),
              step(con, "tftacademy", academy, every=EVERY, **kw),
              step(con, "metatft comps", metatft_comps, every=HOUR, **kw),
              step(con, "tft.db", import_tft_db, every=HOUR, **kw),
              step(con, "recordings", import_recordings, every=HOUR, **kw),
              step(con, "own games", own_stats, every=HOUR, **kw)]
        return all(ok)
    finally:
        con.close()


def run_riot(data_dir, make_client, busy=(), now=None, log=print, force=False, rng=random):
    """busy: regions another job is calling right now with the same key; they wait for the next run."""
    now = time.time() if now is None else now
    con = connect(path(data_dir))
    try:
        lock = con.execute("SELECT checked_at FROM jobs WHERE name='riot lock'").fetchone()
        if lock and now - lock[0] < LOCK:
            log("another Riot download is running, skipped")
            return True
        with con:
            con.execute("INSERT OR REPLACE INTO jobs VALUES('riot lock',?,NULL,NULL)", (now,))
        ok = True
        try:
            for plat in RIOT_PLATFORMS:
                if plat not in busy:
                    ok &= step(con, f"riot {plat}", riot, now, EVERY, log, force, clients=_Lazy(make_client, plat), rng=rng)
        finally:
            with con:
                con.execute("DELETE FROM jobs WHERE name='riot lock'")
        return ok
    finally:
        con.close()


class _Lazy:
    """Builds the client only when the region is due, so a missing key is that step's error."""

    def __init__(self, make, plat):
        self.make, self.plat = make, plat

    def __iter__(self):
        yield self.make(self.plat)


# --- reading it back -------------------------------------------------------
def agreement(con, min_n=1000):
    """Do the sites agree? Units both have at the same rank: how far apart their average places are."""
    return con.execute(
        "SELECT a.rank, a.kind, COUNT(*) AS shared, AVG(ABS(a.avg - b.avg)) AS diff, MAX(ABS(a.avg - b.avg)) AS worst "
        "FROM plus a JOIN latest b ON b.source='tactics.tools' AND b.rank=a.rank AND b.kind=a.kind AND b.key=a.key "
        "AND b.detail=a.detail AND b.set_number=a.set_number WHERE a.n>=? AND b.n>=? GROUP BY a.rank, a.kind "
        "ORDER BY a.rank, a.kind", (min_n, min_n)).fetchall()


def report(data_dir, log=print):
    con = connect(path(data_dir))
    when = lambda t: f"{dt.datetime.fromtimestamp(t, dt.timezone.utc):%d %b %H:%M}" if t else "never"  # noqa: E731
    try:
        q = lambda s: con.execute(s).fetchall()  # noqa: E731
        log("sources (times are UTC)")
        for r in q("SELECT * FROM jobs WHERE name<>'riot lock' ORDER BY name"):
            log(f"  {r['name']:<20} last good {when(r['ok_at'])}{'  ERROR ' + r['error'] if r['error'] else ''}")
        log("statistics (newest of each; samples of different sites overlap, never add them)")
        for r in q("SELECT source, dataset, rank, patch, boards, fetched_at, (SELECT COUNT(*) FROM facts f WHERE "
                   "f.snapshot_id=s.id) AS facts FROM latest_snapshots s ORDER BY source, dataset, boards DESC"):
            log(f"  {r['source']:<14}{r['dataset']:<19}{r['rank']:<13}{r['boards'] or 0:>11,} boards "
                f"{r['facts']:>6,} numbers  {when(r['fetched_at'])}")
        log("Riot games, each once: " + (", ".join(
            f"{r[0]} {r[1]:,}" for r in q("SELECT platform, COUNT(*) FROM matches GROUP BY 1 ORDER BY 2 DESC")) or "none"))
        log(f"MetaTFT recordings (kept apart, may be of the same games): {q('SELECT COUNT(*) FROM recordings')[0][0]}")
        log("MetaTFT against tactics.tools (average place)")
        for r in agreement(con):
            log(f"  {r['rank']:<13}{r['kind']:<6}{r['shared']:>4} shared, {r['diff']:.3f} apart on average, "
                f"{r['worst']:.2f} at most")
    finally:
        con.close()
