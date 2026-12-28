"""Everything the API serves, computed once at start-up and again whenever a source file changes.

Reads only: the recorder files (mounted read-only) and data/. tft.db is opened on a temporary copy,
because tftcoach.db.DB() creates its tables and folder on open.
"""
from __future__ import annotations

import json
import logging
import shutil
import sqlite3
import tempfile
import threading
import time
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from tftcoach import academy, challengers, debrief, habits, lobby, patchdata, plan, quiz, refresh, rounds, tactics, tempo
from tftcoach.db import DB
from tftcoach.riot import RANKED_TFT_QUEUE as RANKED

from . import global_stats, loader, meta, rank_stats, recent, stats
from .icons import Icons
from .traits import TraitModel, from_riot

log = logging.getLogger("tftcoach.api")


@dataclass
class Paths:
    academy: str | None
    metatft: str | None
    data: str

    def sources(self):
        d = Path(self.data)
        return [self.academy, self.metatft, d / "tft.db", challengers.store_path(d), d / "debriefs",
                d / "reports" / "across.json", d / "reports" / "games.json", d / "reports" / "moments.json",
                d / "names.json", tactics.path(d, "diamond"), d / "assets" / "index.json",
                d / "profile" / "rank.json", d / "challengers" / "boards.json", d / "global" / "stats.json"]


def set_label(n):
    return f"Set {n}" if n else "Unknown set"


def _read_json(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


COPY_WAIT_S = 60


def _copy_whole(src, to):
    """Copies the database when no job is in the middle of a write: a copy taken then can be half old, half new, and
    SQLite calls it malformed. Tries again until the file stood still during the copy, for a minute at most."""
    def stamp():
        return refresh.fingerprint([src]), src.with_name(src.name + "-journal").exists()

    end = time.monotonic() + COPY_WAIT_S
    while True:
        before = stamp()
        if not before[1] or time.monotonic() > end:
            for suffix in ("", "-wal", "-shm"):
                f, copy = src.with_name(src.name + suffix), to / (src.name + suffix)
                copy.unlink(missing_ok=True)
                if f.exists():
                    shutil.copyfile(f, copy)
            if stamp() == before or time.monotonic() > end:
                return
        time.sleep(0.2)


def open_db(path):
    """A tftcoach DB on a temporary copy of tft.db (None when there is none). Returns (db, tempdir)."""
    src = Path(path)
    if not src.exists():
        return None, None
    tmp = tempfile.TemporaryDirectory(prefix="tftdb-")
    _copy_whole(src, Path(tmp.name))
    db = DB.__new__(DB)
    db.conn = sqlite3.connect(Path(tmp.name) / src.name, check_same_thread=False)
    db.conn.row_factory = sqlite3.Row
    return db, tmp


def _riot_lobby(db, votes, me):
    """Lobby games (tftcoach.lobby) from tft.db for the matches you played in. `me` is your puuid, the one
    whose placement matches your recorded games; the elite-only matches and the unranked
    games (normal, Hyper Roll, Double Up) are left out."""
    if not me:
        return {}
    out = {}
    for mid in sorted({m for m, p, _ in votes if p == me}):
        row = db.conn.execute("SELECT raw FROM matches WHERE match_id=? AND queue_id=?", (mid, RANKED)).fetchone()
        try:
            g = lobby.from_riot(json.loads(row["raw"]), me) if row and row["raw"] else None
        except (ValueError, KeyError, TypeError):
            g = None
        if g:
            out[mid] = g
    return out


def _riot_rarity(db):
    """{unit: Riot rarity} over every match in tft.db (SQLite's JSON functions, no Python parse)."""
    if not _has_table(db, "matches"):
        return {}
    try:
        return dict(db.conn.execute(
            "SELECT json_extract(u.value, '$.character_id'), MAX(json_extract(u.value, '$.rarity'))"
            " FROM matches, json_each(matches.raw, '$.info.participants') p, json_each(p.value, '$.units') u"
            " WHERE json_valid(matches.raw) GROUP BY 1").fetchall())
    except Exception:  # noqa: BLE001 - only a cost fallback
        log.exception("rarity read failed")
        return {}


def _has_table(db, name):
    return db.conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone()


def _iso(ts):
    return datetime.fromtimestamp(ts, stats.TZ).isoformat() if ts else None


class State:
    def __init__(self, timelines, data_dir, db=None, store=None, models=None):
        t0 = time.time()
        self.data_dir = str(data_dir)
        self.names = patchdata.load(self.data_dir, refresh=False, log=lambda *a: None)
        self.icon = Icons(self.data_dir)
        timelines, normal = recent.split(timelines)          # every number is made from `timelines` only
        self.timelines = timelines
        self.by_id = {t["match_id"]: t for t in timelines + normal}
        self.ref = academy.benchmark(timelines) if timelines else {}
        self.store = store if store is not None else challengers.load(self.data_dir)
        self.boards = (_read_json(Path(self.data_dir) / "challengers" / "boards.json", {}) or {}).get("games") or {}
        self._meta, self._lobby, self._global, self._ranks = {}, {}, None, None
        self.own_checked = None  # when Riot was last asked for all your own games (sync.mine), epoch seconds
        if db is not None and _has_table(db, "meta"):
            self.own_checked = float(db.get_meta("own_games_checked") or 0) or None
        self.riot_lobby = {}     # match_id -> lobby game from tft.db, for your matches only
        rarity = {}              # unit -> Riot rarity, prices the lobby units your boards never had

        riot_rows, boards_by_set = {}, defaultdict(list)
        votes, mine = [], []
        self.plan, self.plan_error = None, None
        if db is not None and _has_table(db, "boards"):
            ids = set(self.by_id)
            for r in db.conn.execute(
                    "SELECT match_id, puuid, placement, set_number, units, traits, augments FROM boards"):
                votes.append((r["match_id"], r["puuid"], r["placement"]))
                units, traits = json.loads(r["units"] or "[]"), json.loads(r["traits"] or "[]")
                boards_by_set[r["set_number"]].append({"units": units, "traits": traits})
                if r["match_id"] in ids:
                    riot_rows[(r["match_id"], r["placement"])] = {
                        "traits": traits, "augments": json.loads(r["augments"] or "[]")}
            me = lobby.find_me(votes, {m: t.get("placement") for m, t in self.by_id.items()})
            self.riot_lobby = _riot_lobby(db, votes, me)
            mine = recent.riot_only(db.conn.execute("SELECT * FROM boards WHERE puuid=?", (me,)), timelines + normal)
            rarity = _riot_rarity(db)
            try:
                self.plan = plan.build(db, _read_json(Path(data_dir) / "reports" / "across.json"),
                                       _read_json(Path(data_dir) / "reports" / "games.json", {}),
                                       self.names, tactics.load(self.data_dir, "diamond"))
            except Exception as e:  # noqa: BLE001 - the planner is one page; the rest still serves
                log.exception("plan failed")
                self.plan_error = str(e)
        if models is None:
            models = {s: TraitModel.learn(bs) for s, bs in boards_by_set.items() if s}
        self.models = models

        costs = defaultdict(Counter)
        for t in timelines:
            for u in t.get("final_board") or []:
                if u.get("cost"):
                    costs[u["id"]][u["cost"]] += 1
        self.costs = {u: c.most_common(1)[0][0] for u, c in costs.items()}
        self.costs.update(lobby.costs_from_rarity(rarity, self.costs))
        for t in normal:
            for u in t.get("final_board") or []:
                if u.get("cost"):
                    self.costs.setdefault(u["id"], u["cost"])

        self.games = [self._game(t, riot_rows) for t in timelines]
        self.by_id.update((t["match_id"], t) for t in mine)
        self.shown = self.games + [self._game(t, riot_rows) for t in normal + mine]      # shown, never counted
        self.games_by_id = {g["match_id"]: g for g in self.shown}
        self.sets = sorted({g["set"] for g in self.games if g["set"]}, reverse=True)
        self._habits = {}
        self._tempo = {}
        self.loaded_at = datetime.now(stats.TZ).isoformat(timespec="seconds")
        self.build_seconds = round(time.time() - t0, 2)

    # --- icons -------------------------------------------------------------
    def named(self, kind, api_id):
        return {"id": api_id, "name": self.names(api_id), "icon": self.icon(kind, api_id)}

    def item_list(self, ids):
        return [self.named("item", i) for i in ids or []]

    def with_icons(self, rows, kind, key="id", field="icon"):
        """Adds `field` = icon URL of row[key] to every row (a list of dicts from stats.py)."""
        for r in rows:
            r[field] = self.icon(kind, r.get(key))
        return rows

    # --- one game ----------------------------------------------------------
    def known_units(self, set_n):
        m = self.models.get(set_n)
        return (m.known_units if m else set()) | set(self.costs)

    def _game(self, t, riot_rows):
        n = t.get("set_n")
        known = self.known_units(n)
        norm = lambda u: loader.normalize_unit(u, n, known)  # noqa: E731
        if t.get("final_board"):
            board = [{"unit": norm(u["id"]), "stars": u["stars"], "items": u["items"]} for u in t["final_board"]]
        else:
            last = next((r.get("board") for r in reversed(t.get("rounds") or []) if r.get("board")), [])
            board = [{"unit": norm(u["name"]), "stars": u.get("stars") or 1, "items": u.get("items") or []}
                     for u in last if u.get("name")]
        for u in board:
            u["name"], u["cost"] = self.names(u["unit"]), self.costs.get(u["unit"])
            u["item_names"] = [self.names(i) for i in u["items"]]
            u["icon"], u["item_list"] = self.icon("unit", u["unit"]), self.item_list(u["items"])

        riot = riot_rows.get((t["match_id"], t.get("placement")))
        model = self.models.get(n)
        if riot:
            traits, traits_from = from_riot(riot["traits"], model.breakpoints if model else None), "riot"
        elif model:
            traits, traits_from = model.active([{"id": u["unit"], "items": u["items"]} for u in board]), "inferred"
        else:
            traits, traits_from = [], None
        for tr in traits:
            tr["name"] = self.names(tr["id"])
            tr["icon"] = self.icon("trait", tr["id"])
        augs = [a for a in (t.get("augments") or []) if a] or (riot or {}).get("augments") or []

        carry = challengers.main_carry(t) if t.get("rounds") else recent.carry(t.get("final_board"))
        carry = norm(carry) if carry else None
        try:
            analysis = rounds.analyze(t, self.ref, self.names) if t.get("rounds") else {"findings": []}
        except Exception:  # noqa: BLE001 - a broken recording loses its findings, not the API
            log.exception("analyze failed for %s", t["match_id"])
            analysis = {"findings": []}
        findings = [{"title": f.get("title"), "text": f.get("detail"), "cost": f.get("hp"),
                     "key": f.get("key"), "rounds": f.get("rounds")} for f in analysis.get("findings") or []]
        cost = lambda u: self.costs.get(norm(u))  # noqa: E731
        try:
            timing = tempo.review(t, cost, lambda u: self.names(norm(u))) if t.get("rounds") else None
        except Exception:  # noqa: BLE001 - same: the game stays, without this part
            log.exception("tempo review failed for %s", t["match_id"])
            timing = None
        levels = [r.get("fight_level") or r.get("level_start") or 0 for r in t.get("rounds") or []]
        g = {"match_id": t["match_id"], "ended_at": _iso(t.get("ended_at")), "ended_ts": t.get("ended_at"),
             "placement": t.get("placement"), "set": n, "set_label": set_label(n), "set_from": t.get("set_from"),
             "source": t.get("source") or "academy", "carry": carry,
             "carry_name": self.names(carry) if carry else None, "carry_icon": self.icon("unit", carry),
             "queue": recent.QUEUES.get(str(t.get("queue_type")), "ranked"), "recorded": t.get("recorded", True),
             "level_end": max(levels, default=t.get("level")),
             "last_round": t["rounds"][-1]["round"] if t.get("rounds") else t.get("last_round"),
             "traits": traits, "traits_from": traits_from, "augments": [self.names(a) for a in augs],
             "augment_ids": augs, "augment_list": [self.named("augment", a) for a in augs], "board": board,
             "top_finding": findings[0]["title"] if findings else None, "findings": findings,
             "tempo": timing}
        g["comp_key"], g["comp"], _, _ = stats.comp_of(g, self.names)
        return g

    # --- views --------------------------------------------------------------
    def newest_set(self, shown=False):
        if shown:
            return max((g["set"] for g in self.shown if g["set"]), default=None)
        return self.sets[0] if self.sets else None

    def games_of(self, set_n, shown=False):
        """set_n: a set number, or 'all'. Ranked, recorded games, newest first: what every number counts.
        shown=True adds normal games and Riot-only ones (recent.py), for a list or the last game, never for a number."""
        games = self.shown if shown else self.games
        gs = games if set_n == "all" else [g for g in games if g["set"] == set_n]
        return sorted(gs, key=lambda g: g["ended_ts"] or 0, reverse=True)

    def sets_view(self):
        out = []
        for s in self.sets:
            gs = self.games_of(s)
            days = [stats.day_of(g["ended_ts"]) for g in gs if g["ended_ts"]]
            out.append({"set": s, "label": set_label(s), "games": len(gs), "first": min(days, default=None),
                        "last": max(days, default=None),
                        "derived": sum(1 for g in gs if g["set_from"] != "recorder")})
        return out

    def game_row(self, g):
        return {k: v for k, v in g.items() if k not in ("findings", "board", "tempo")}

    def game_detail(self, match_id):
        g = self.games_by_id.get(match_id)
        if g is None:
            return None
        t = self.by_id[match_id]
        known = self.known_units(g["set"])
        rows = []
        for r in t.get("rounds") or []:
            board = [{"unit": loader.normalize_unit(u["name"], g["set"], known), "stars": u.get("stars") or 1,
                      "item_ids": u.get("items") or []} for u in r.get("board") or [] if u.get("name")]
            for u in board:
                u["name"], u["items"] = self.names(u["unit"]), [self.names(i) for i in u["item_ids"]]
                u["cost"] = self.costs.get(u["unit"])
                u["icon"], u["item_list"] = self.icon("unit", u["unit"]), self.item_list(u["item_ids"])
            rows.append({"round": r["round"], "kind": r.get("kind"),
                         "level": r.get("fight_level") or r.get("level_start"),
                         "gold": r.get("fight_gold") if r.get("fight_gold") is not None else r.get("gold_start"),
                         "hp": r.get("hp_end"), "hp_start": r.get("hp_start"), "outcome": r.get("outcome"),
                         "rolls": r.get("rolls") or 0, "xp_buys": r.get("xp_buys") or 0, "board": board})
        d = debrief.load(self.data_dir, match_id)            # {"text", "model", ...} or None
        text = d.get("text") if isinstance(d, dict) else d
        meta = {k: v for k, v in d.items() if k != "text"} if isinstance(d, dict) else None
        return {**g, "rounds": rows, "debrief": text or None, "debrief_meta": meta}

    def habits_of(self, set_n):
        if set_n not in self._habits:
            ts = [self.by_id[g["match_id"]] for g in self.games_of(set_n)]
            self._habits[set_n] = habits.habits(ts, self.ref, self.names) if ts else {"habits": [], "weeks": []}
        return self._habits[set_n]

    def tempo_of(self, set_n):
        """Your level and gold timing next to challenger recordings of the same set."""
        if set_n not in self._tempo:
            games = self.games_of(set_n)
            ids = {g["set"] for g in games}
            theirs = [v for v in (self.store.get("games") or {}).values()
                      if set_n == "all" or loader.set_of_label(v.get("set")) == set_n]

            def cost(u):
                return self.costs.get(u) or next((c for n in ids if (c := self.costs.get(
                    loader.normalize_unit(u, n, self.known_units(n))))), None)
            self._tempo[set_n] = tempo.overview([self.by_id[g["match_id"]] for g in games], theirs, cost)
        return self._tempo[set_n]

    def challengers_of(self, set_n):
        games = (self.store.get("games") or {})
        if set_n != "all":
            games = {k: v for k, v in games.items() if loader.set_of_label(v.get("set")) == set_n}
        sub = {**self.store, "games": games}
        # challengers.build keeps your games whose 'set' is its newest label; ours is already filtered
        newest = max(games.values(), key=lambda v: v.get("ended_at") or 0, default={}).get("set")
        mine = []
        for g in self.games_of(set_n):
            t = dict(self.by_id[g["match_id"]])
            known = self.known_units(g["set"])
            t["rounds"] = [dict(r, board=[dict(u, name=loader.normalize_unit(u["name"], g["set"], known))
                                          for u in r.get("board") or [] if u.get("name")])
                           for r in t.get("rounds") or []]       # old ids (DA_18_X) as the set's ids
            t["set"] = newest
            mine.append(t)
        c = challengers.build(sub, mine)
        for x in c.get("comps") or []:
            x["carry_name"] = self.names(x["carry"])
            x["carry_icon"] = self.icon("unit", x["carry"])
        c["comps_thin"] = [[carry, mine_n, theirs_n, self.names(carry), self.icon("unit", carry)]   # + name, icon
                           for carry, mine_n, theirs_n in c.get("comps_thin") or []]
        return c

    def quiz(self):
        qs = _read_json(Path(self.data_dir) / "reports" / "moments.json", []) or []
        return qs + (quiz.knowledge(self.plan) if self.plan else [])

    # --- meta ---------------------------------------------------------------
    def meta_of(self, set_n):
        """Openers, comps and items from challenger games (see app/meta.py), with your games marked."""
        if set_n in self._meta:
            return self._meta[set_n]
        theirs = []
        for uid, g in (self.store.get("games") or {}).items():
            n = loader.set_of_label(g.get("set"))
            if set_n != "all" and n != set_n:
                continue
            known = self.known_units(n)
            norm = lambda u, n=n, known=known: loader.normalize_unit(u, n, known)  # noqa: E731
            b = (self.boards.get(uid) or {}).get("rounds") or {}
            rows = [{"round": r["round"], "level": r.get("level"), "rolls": r.get("rolls"), "hp": r.get("hp"),
                     "kind": r.get("kind"),
                     "board": [{"id": norm(u["name"]), "stars": u.get("stars") or 1, "items": u.get("items") or []}
                               for u in b.get(r["round"]) or []]}
                    for r in sorted(g.get("rounds") or [], key=lambda r: academy.round_key(r["round"]))]
            theirs.append({"placement": g.get("placement"), "carry": norm(g["carry"]) if g.get("carry") else None,
                           "rounds": rows, "has_boards": bool(b)})
        mine = []
        for g in self.games_of(set_n):
            t = self.by_id[g["match_id"]]
            known = self.known_units(g["set"])
            rows = [{"round": r["round"], "level": r.get("fight_level") or r.get("level_start"),
                     "rolls": r.get("rolls"), "hp": r.get("hp_end"), "kind": r.get("kind"),
                     "board": [{"id": loader.normalize_unit(u["name"], g["set"], known), "stars": u.get("stars") or 1,
                                "items": u.get("items") or []} for u in r.get("board") or [] if u.get("name")]}
                    for r in t.get("rounds") or []]
            mine.append({"placement": g["placement"], "carry": g["carry"], "rounds": rows})
        diamond = tactics.load(self.data_dir, "diamond")
        n_set = set_n if set_n != "all" else self.newest_set()
        ctx = meta.Ctx(self.names, self.icon, self.costs.get, self.models.get(n_set), diamond)
        fetched = (self.store.get("_meta") or {}).get("fetched_at")
        with_b = sum(g["has_boards"] for g in theirs)
        sources = [{"source": "MetaTFT challenger recordings", "name": "MetaTFT challenger recordings", "games": len(theirs), "games_with_boards": with_b,
                    "fetched_at": _iso(fetched)},
                   {"source": f"tactics.tools {(diamond or {}).get('label') or 'Diamond+'}",
                    "name": f"tactics.tools {(diamond or {}).get('label') or 'Diamond+'}",
                    "games": (diamond or {}).get("games"), "fetched_at": _iso((diamond or {}).get("fetched_at"))},
                   {"source": "your games", "name": "your games", "games": len(mine), "fetched_at": None}]
        out = {"set": set_n, "label": "All sets" if set_n == "all" else set_label(set_n),
               **meta.build(theirs, mine, ctx, sources)}
        self._meta[set_n] = out
        return out

    # --- everybody's games ----------------------------------------------------
    def global_stats(self):
        """GET /api/global (app/global_stats.py). {"set": null, ...empty} before the first download."""
        if self._global is None:
            raw = _read_json(Path(self.data_dir) / "global" / "stats.json", {}) or {}
            rk = _read_json(Path(self.data_dir) / "profile" / "rank.json", {}) or {}
            out = global_stats.view(raw, self.names, self._unit, lambda i: self.named("item", i),
                                    (rk.get("rank") or {}).get("tier")) or {
                "set": None, "source": "MetaTFT", "games": 0, "levels": [], "champions": [], "components": [],
                "comps": [], "ranks": [], "your_rank": None, "units": {}, "items": {}}
            self._global = {**out, "fetched_at": _iso(raw.get("fetched_at")), "error": raw.get("error")}
        return self._global

    def rank_stats(self):
        """GET /api/global/ranks (app/rank_stats.py), read again when the collector has written the database.
        While it is writing, the last answer stays."""
        p = rank_stats.path(self.data_dir)
        try:
            stamp = p.stat().st_mtime_ns
        except OSError:
            return rank_stats.EMPTY
        if self._ranks is None or self._ranks[0] != stamp:
            try:
                rows = rank_stats.read(p)
            except sqlite3.Error as e:
                log.warning("collect.db not readable now: %s", e)
                return self._ranks[1] if self._ranks else rank_stats.EMPTY
            rk = _read_json(Path(self.data_dir) / "profile" / "rank.json", {}) or {}
            model = self.models.get(rows[0]["set_number"]) if rows else None
            out = rank_stats.view(rows, lambda kind, i: self._unit(i) if kind == "unit" else self.named(kind, i),
                                  (rk.get("rank") or {}).get("tier"), model.breakpoints if model else None)
            self._ranks = (stamp, {**out, "fetched_at": _iso(out["fetched_at"])})
        return self._ranks[1]

    # --- lobby --------------------------------------------------------------
    def lobby_games(self, set_n):
        """Your games as tftcoach.lobby games: MetaTFT stage boards, Riot end boards when tft.db has the match."""
        out, seen = [], set()
        for g in self.games_of(set_n):
            t = self.by_id[g["match_id"]]
            known = self.known_units(g["set"])
            norm = lambda u, n=g["set"], known=known: loader.normalize_unit(u, n, known)  # noqa: E731
            lg = lobby.merge(lobby.from_timeline(t, g["set"], norm), self.riot_lobby.get(g["match_id"]))
            if lg:
                out.append(lg)
                seen.add(g["match_id"])
        out += [r for m, r in self.riot_lobby.items() if m not in seen and (set_n == "all" or r["set"] == set_n)]
        return out

    def _unit(self, uid):
        return {"id": uid, "name": self.names(uid), "icon": self.icon("unit", uid), "cost": self.costs.get(uid)}

    def lobby_of(self, set_n):
        """GET /api/lobby (tftcoach.lobby.analyse) with the challenger and Diamond+ numbers of /api/meta."""
        if set_n in self._lobby:
            return self._lobby[set_n]
        games = self.lobby_games(set_n)
        challenger = {c["carry"]: {k: c.get(k) for k in ("games", "avg_place", "top4_rate")}
                      for c in self.meta_of(set_n).get("comps") or [] if c.get("carry")}
        diamond = {u: {"games": d.get("count"), "avg_place": d.get("place"), "top4_rate": meta.pct_share(d.get("top4"))}
                   for u, d in ((tactics.load(self.data_dir, "diamond") or {}).get("units") or {}).items()}
        out = {"set": set_n, "label": "All sets" if set_n == "all" else set_label(set_n),
               "sources": {"games": len(games),
                           "metatft_games": sum(1 for g in games if g["source"].startswith("metatft")),
                           "riot_games": sum(1 for g in games if "riot" in g["source"])},
               **lobby.analyse(games, challenger, diamond, self.costs.get, self._unit)}
        self._lobby[set_n] = out
        return out

    def game_lobby(self, match_id):
        """GET /api/games/{id}/lobby: the eight players and the winner's stages against yours (None if unknown)."""
        g = self.games_by_id.get(match_id)
        set_n = g["set"] if g else (self.riot_lobby.get(match_id) or {}).get("set")
        lg = next((x for x in self.lobby_games(set_n if set_n is not None else "all") if x["match_id"] == match_id), None)
        if lg is None:
            return None
        model = self.models.get(set_n)

        def traits(board):
            rows = model.active([{"id": u["id"], "items": u.get("items") or []} for u in board]) if model else []
            return rows

        out = lobby.game_view(lg, self.costs.get, self._unit, lambda i: self.named("item", i), traits)
        bp = model.breakpoints if model else None
        for p, src in zip(out["players"], sorted(lg["players"], key=lambda p: p["placement"])):
            if src.get("traits") is not None:     # Riot's own traits: the tft.db shape for traits.from_riot
                p["traits"] = from_riot([{"name": t["id"], "num_units": t["units"], "style": t["style"]}
                                         for t in src["traits"]], bp)
            for tr in p["traits"]:
                tr["name"] = self.names(tr["id"])
                tr["icon"] = self.icon("trait", tr["id"])
        return out

    # --- profile ------------------------------------------------------------
    def profile(self, set_n, rule):
        """Rank (from the rank job's file), summary, best and worst comps and units, top advice.
        `rule(key, pace)` is tftcoach.plan._rule."""
        gs = self.games_of(set_n)
        rk = _read_json(Path(self.data_dir) / "profile" / "rank.json", {}) or {}
        comps = [c for c in self.with_icons(stats.comps(gs, self.names), "unit", "carry", "carry_icon")
                 if c["games"] >= PROFILE_MIN_GAMES]
        units = [u for u in self.with_icons(stats.units(gs, self.names, self.costs), "unit", "unit")
                 if u["games"] >= PROFILE_MIN_GAMES]
        return {"set": set_n, "label": "All sets" if set_n == "all" else set_label(set_n),
                "riot_id": rk.get("riot_id"), "region": rk.get("region"),
                "rank": rk.get("rank"), "rank_at": _iso(rk.get("rank_at")),
                "rank_checked_at": _iso(rk.get("checked_at")), "rank_error": rk.get("error"),
                "rank_stale": bool(rk.get("rank_at")) and (rk.get("checked_at") or 0) > (rk.get("rank_at") or 0),
                "summary": stats.summary(gs),
                "best": {"comps": _best(comps)[:PROFILE_TOP], "units": _best(units)[:PROFILE_TOP]},
                "worst": {"comps": _worst(comps, _best(comps)[:PROFILE_TOP]),
                          "units": _worst(units, _best(units)[:PROFILE_TOP])},
                "advice": self.advice(set_n, rule)}

    def advice(self, set_n, rule):
        """Habits that cost places (most first, with the rule to fix each), then the plan's best comp."""
        pace = (self.plan or {}).get("pace") or {}
        out = []
        for h in (self.habits_of(set_n) or {}).get("habits") or []:
            if (h.get("per_game") or 0) <= 0:
                continue
            text = (f"{rule(h['key'], pace)} You did this in {h['hit']} of {h['games']} games and placed "
                    f"{h['place_with']:.1f} in them against {h['place_without']:.1f} without.")
            out.append({"title": h["label"], "text": text, "cost_places": round(h["per_game"], 2),
                        "source": "habits", "key": h["key"]})
        out = out[:ADVICE_MAX - 1]
        p = self.plan or {}
        top = (p.get("comps") or [None])[0]
        if top and (set_n == "all" or p.get("set") == set_n):
            items = ", ".join(n for n, _ in top.get("items") or [])
            text = (f"Top players place {top['place']:.1f} on average with {top['label']} "
                    f"({top['boards']} boards" + (f", level {top['level']:.0f}" if top.get("level") else "") + ")."
                    + (f" Its usual items: {items}." if items else "")
                    + (f" Core units: {', '.join(top['units'][:5])}." if top.get("units") else ""))
            mine = next((y for y in p.get("yours") or [] if y.get("comp") == top["label"]), None)
            cost = round(mine["place"] - top["place"], 2) if mine and mine.get("place") else None
            out.append({"title": f"Play {top['label']}", "text": text, "cost_places": cost, "source": "plan",
                        "key": "plan:" + top["carry"], "icon": self.icon("unit", top["carry"])})
        return out + self.lobby_advice(set_n)

    def lobby_advice(self, set_n):
        """From GET /api/lobby: the contest rule (when its buckets have enough games) and the top open comp."""
        try:
            lb = self.lobby_of(set_n)
        except Exception:  # noqa: BLE001 - advice is one card; the profile still serves
            log.exception("lobby advice failed")
            return []
        out = []
        rule = lb["contest"]["rule"]
        if rule.get("text"):
            out.append({"title": "When others play your carry", "text": rule["text"],
                        "cost_places": rule["cost_places"] if (rule["cost_places"] or 0) > 0 else None,
                        "source": "lobby", "key": "lobby:contest"})
        top = (lb.get("open_comps") or [None])[0]
        if top:
            who = "challenger players" if top["strength_from"] == "challenger" else "Diamond+ boards"
            name = top["carry_name"] or top["carry"]
            text = (f"{name} is open in your lobbies: {top['lobby_play_rate']:.0%} of the other players were "
                    f"seen to finish with it ({top['lobby_games']} boards), and it reaches top 4 {top['strength']:.0%} of the time "
                    f"for {who}.")
            if top["yours"]["games"]:
                text += (f" You played it {top['yours']['games']} times for {top['yours']['avg_place']:.1f} on "
                         f"average.")
            out.append({"title": f"Open comp: {name}", "text": text, "cost_places": None, "source": "lobby",
                        "key": "lobby:open:" + top["carry"], "icon": top["icon"]})
        return out


PROFILE_MIN_GAMES = 3   # a comp or unit needs this many games to be called best or worst
PROFILE_TOP = 3
ADVICE_MAX = 5


def _best(rows):
    return sorted(rows, key=lambda r: (r["avg_place"], -r["games"]))


def _worst(rows, best):
    keep = {id(r) for r in best}
    return [r for r in sorted(rows, key=lambda r: (-r["avg_place"], -r["games"])) if id(r) not in keep][:PROFILE_TOP]


_MODELS = {}     # trait models by tft.db fingerprint: learning them takes a few seconds


def build(paths: Paths, timelines=None):
    if timelines is None:
        timelines, found = loader.load_games(paths.academy, paths.metatft, tuple(recent.QUEUES))
        log.info("loaded %d games from %s", len(timelines), ", ".join(found) or "no recorder")
    db_path = Path(paths.data) / "tft.db"
    key = refresh.fingerprint([db_path])
    db, tmp = open_db(db_path)
    try:
        s = State(timelines, paths.data, db, models=_MODELS.get(key))
        _MODELS.clear()
        _MODELS[key] = s.models
        return s
    finally:
        if db is not None:
            db.conn.close()
        if tmp is not None:
            tmp.cleanup()


class Holder:
    """The live State; a thread swaps in a new one when refresh.fingerprint of the sources changes."""

    def __init__(self, paths: Paths, interval=30):
        self.paths, self.interval = paths, interval
        self.state, self.fp, self.error = None, None, None
        self._stop = threading.Event()

    def load(self):
        fp = refresh.fingerprint(self.paths.sources())
        self.state, self.fp, self.error = build(self.paths), fp, None

    def tick(self):
        fp = refresh.fingerprint(self.paths.sources())
        if fp != self.fp:
            log.info("sources changed: rebuilding")
            try:
                self.state, self.fp, self.error = build(self.paths), fp, None
            except Exception as e:  # noqa: BLE001 - keep serving the old state
                log.exception("rebuild failed")
                self.fp, self.error = fp, str(e)
            return True
        return False

    def watch(self):
        def run():
            while not self._stop.wait(self.interval):
                try:
                    self.tick()
                except Exception:  # noqa: BLE001
                    log.exception("watch tick failed")
        threading.Thread(target=run, name="reload", daemon=True).start()

    def stop(self):
        self._stop.set()
