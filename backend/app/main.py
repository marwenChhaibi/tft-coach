"""TFT coach API: read-only JSON over Marwen's games, for the web app.

Run: uvicorn app.main:app --host 0.0.0.0 --port 8765 (compose binds it to 127.0.0.1 only).
Settings (env): TFT_DATA_DIR (default /data), TFT_ACADEMY_DB (default /academy/tft-events.db),
TFT_METATFT_DIR (default /metatft), TFT_RELOAD_SECONDS (default 30; 0 = never).
"""
from __future__ import annotations

import logging
import os
import re
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query, Request

from tftcoach.plan import _rule as plan_rule

from .state import Holder, Paths, set_label

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")


def paths_from_env():
    return Paths(academy=os.environ.get("TFT_ACADEMY_DB", "/academy/tft-events.db"),
                 metatft=os.environ.get("TFT_METATFT_DIR", "/metatft"),
                 data=os.environ.get("TFT_DATA_DIR", "/data"))


def create_app(holder: Holder | None = None, watch=True):
    @asynccontextmanager
    async def lifespan(app):
        h = holder or Holder(paths_from_env(), int(os.environ.get("TFT_RELOAD_SECONDS", "30")))
        if h.state is None:
            h.load()
        if watch and h.interval > 0:
            h.watch()
        app.state.holder = h
        yield
        h.stop()

    app = FastAPI(title="TFT coach API", version="1", lifespan=lifespan)

    def st(request: Request):
        return request.app.state.holder.state

    def pick_set(s, value):
        """None -> newest set; 'all' -> every game; 'unknown' -> games with no set; '19', 'TFTSet19', 'Set 19' -> 19."""
        if value is None or value == "":
            return s.newest_set()
        if value.lower() == "all":
            return "all"
        if value.lower() in ("unknown", "none", "null"):
            return None          # games whose set could not be worked out (none today)
        m = re.search(r"(\d+)", value)
        if not m:
            raise HTTPException(400, f"set must be a number, 'TFTSet<n>' or 'all', not {value!r}")
        return int(m.group(1))

    from . import stats

    @app.get("/api/health")
    def health(request: Request):
        h = request.app.state.holder
        s = h.state
        return {"ok": True, "games": len(s.games), "sets": s.sets, "newest_set": s.newest_set(),
                "loaded_at": s.loaded_at, "build_seconds": s.build_seconds, "reload_error": h.error}

    @app.get("/api/sets")
    def sets(request: Request):
        return st(request).sets_view()

    @app.get("/api/summary")
    def summary(request: Request, set: str | None = Query(None)):
        s = st(request)
        n = pick_set(s, set)
        return {"set": n, "label": "All sets" if n == "all" else set_label(n), **stats.summary(s.games_of(n))}

    @app.get("/api/games")
    def games(request: Request, set: str | None = Query(None), limit: int | None = Query(None, ge=1)):
        s = st(request)
        rows = [s.game_row(g) for g in s.games_of(pick_set(s, set))]
        return rows[:limit] if limit else rows

    @app.get("/api/games/{match_id}")
    def game(request: Request, match_id: str):
        d = st(request).game_detail(match_id)
        if d is None:
            raise HTTPException(404, f"no game {match_id}")
        return d

    @app.get("/api/units")
    def units(request: Request, set: str | None = Query(None)):
        s = st(request)
        return stats.units(s.games_of(pick_set(s, set)), s.names, s.costs)

    @app.get("/api/comps")
    def comps(request: Request, set: str | None = Query(None)):
        s = st(request)
        return stats.comps(s.games_of(pick_set(s, set)), s.names)

    @app.get("/api/traits")
    def traits(request: Request, set: str | None = Query(None)):
        s = st(request)
        return stats.traits(s.games_of(pick_set(s, set)), s.names)

    @app.get("/api/augments")
    def augments(request: Request, set: str | None = Query(None)):
        s = st(request)
        return stats.augments(s.games_of(pick_set(s, set)), s.names)

    @app.get("/api/challengers")
    def challengers_(request: Request, set: str | None = Query(None)):
        s = st(request)
        return s.challengers_of(pick_set(s, set))

    @app.get("/api/plan")
    def plan_(request: Request):
        s = st(request)
        if s.plan is None:
            raise HTTPException(503, s.plan_error or "no tft.db yet: run the Riot sync (python -m tftcoach sync)")
        p = dict(s.plan)
        p["habits"] = [{**h, "rule": plan_rule(h.get("key"), p.get("pace") or {})} for h in p.get("habits") or []]
        return p

    @app.get("/api/quiz")
    def quiz_(request: Request):
        return st(request).quiz()

    @app.get("/api/habits")
    def habits_(request: Request, set: str | None = Query(None)):
        s = st(request)
        return s.habits_of(pick_set(s, set))

    return app


app = create_app()
