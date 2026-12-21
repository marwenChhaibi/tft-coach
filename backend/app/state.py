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

from tftcoach import academy, challengers, debrief, habits, patchdata, plan, quiz, refresh, rounds, tactics
from tftcoach.db import DB

from . import loader, meta, stats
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
                d / "profile" / "rank.json", d / "challengers" / "boards.json"]


def set_label(n):
    return f"Set {n}" if n else "Unknown set"


def _read_json(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def open_db(path):
    """A tftcoach DB on a temporary copy of tft.db (None when there is none). Returns (db, tempdir)."""
    src = Path(path)
    if not src.exists():
        return None, None
    tmp = tempfile.TemporaryDirectory(prefix="tftdb-")
    for suffix in ("", "-wal", "-shm"):
        f = src.with_name(src.name + suffix)
        if f.exists():
            shutil.copyfile(f, Path(tmp.name) / (src.name + suffix))
    db = DB.__new__(DB)
    db.conn = sqlite3.connect(Path(tmp.name) / src.name, check_same_thread=False)
    db.conn.row_factory = sqlite3.Row
    return db, tmp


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
        self.timelines = timelines
        self.by_id = {t["match_id"]: t for t in timelines}
        self.ref = academy.benchmark(timelines) if timelines else {}
        self.store = store if store is not None else challengers.load(self.data_dir)
        self.boards = (_read_json(Path(self.data_dir) / "challengers" / "boards.json", {}) or {}).get("games") or {}
        self._meta = {}

        riot_rows, boards_by_set = {}, defaultdict(list)
        self.plan, self.plan_error = None, None
        if db is not None and _has_table(db, "boards"):
            ids = set(self.by_id)
            for r in db.conn.execute("SELECT match_id, placement, set_number, units, traits, augments FROM boards"):
                units, traits = json.loads(r["units"] or "[]"), json.loads(r["traits"] or "[]")
                boards_by_set[r["set_number"]].append({"units": units, "traits": traits})
                if r["match_id"] in ids:
                    riot_rows[(r["match_id"], r["placement"])] = {
                        "traits": traits, "augments": json.loads(r["augments"] or "[]")}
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

        self.games = [self._game(t, riot_rows) for t in timelines]
        self.games_by_id = {g["match_id"]: g for g in self.games}
        self.sets = sorted({g["set"] for g in self.games if g["set"]}, reverse=True)
        self._habits = {}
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

        carry = challengers.main_carry(t)
        carry = norm(carry) if carry else None
        try:
            analysis = rounds.analyze(t, self.ref, self.names)
        except Exception:  # noqa: BLE001 - a broken recording loses its findings, not the API
            log.exception("analyze failed for %s", t["match_id"])
            analysis = {"findings": []}
        findings = [{"title": f.get("title"), "text": f.get("detail"), "cost": f.get("hp"),
                     "key": f.get("key"), "rounds": f.get("rounds")} for f in analysis.get("findings") or []]
        levels = [r.get("fight_level") or r.get("level_start") or 0 for r in t.get("rounds") or []]
        g = {"match_id": t["match_id"], "ended_at": _iso(t.get("ended_at")), "ended_ts": t.get("ended_at"),
             "placement": t.get("placement"), "set": n, "set_label": set_label(n), "set_from": t.get("set_from"),
             "source": t.get("source") or "academy", "carry": carry,
             "carry_name": self.names(carry) if carry else None, "carry_icon": self.icon("unit", carry),
             "level_end": max(levels, default=None),
             "traits": traits, "traits_from": traits_from, "augments": [self.names(a) for a in augs],
             "augment_ids": augs, "augment_list": [self.named("augment", a) for a in augs], "board": board,
             "top_finding": findings[0]["title"] if findings else None, "findings": findings}
        g["comp_key"], g["comp"], _, _ = stats.comp_of(g, self.names)
        return g

    # --- views --------------------------------------------------------------
    def newest_set(self):
        return self.sets[0] if self.sets else None

    def games_of(self, set_n):
        """set_n: a set number, or 'all'."""
        gs = self.games if set_n == "all" else [g for g in self.games if g["set"] == set_n]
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
        return {k: v for k, v in g.items() if k not in ("findings", "board")}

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
        timelines, found = loader.load_games(paths.academy, paths.metatft)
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
