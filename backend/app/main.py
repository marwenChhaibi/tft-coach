"""TFT coach API: JSON over Marwen's games, for the web app. Read-only, but for the notes after a game (after_game.py).

Run: uvicorn app.main:app --host 0.0.0.0 --port 8765 (compose binds it to 127.0.0.1 only).
Settings (env): TFT_DATA_DIR (default /data), TFT_ACADEMY_DB (default /academy/tft-events.db),
TFT_METATFT_DIR (default /metatft), TFT_RELOAD_SECONDS (default 30; 0 = never), TFT_NOTES_DIR (default /notes).
"""
from __future__ import annotations

import logging
import os
import re
from contextlib import asynccontextmanager

from fastapi import Body, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse

from tftcoach.plan import _rule as plan_rule

from . import after_game, card, game_open, pregame, review, two_habits
from .icons import asset_path
from .state import Holder, Paths, set_label

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")


def paths_from_env():
    return Paths(academy=os.environ.get("TFT_ACADEMY_DB", "/academy/tft-events.db"),
                 metatft=os.environ.get("TFT_METATFT_DIR", "/metatft"),
                 data=os.environ.get("TFT_DATA_DIR", "/data"))


def create_app(holder: Holder | None = None, watch=True, notes=None):
    notes = notes or os.environ.get("TFT_NOTES_DIR", "/notes")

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

    def pick_set(s, value, shown=False):
        """None -> newest set; 'all' -> every game; 'unknown' -> games with no set; '19', 'TFTSet19', 'Set 19' -> 19."""
        if value is None or value == "":
            return s.newest_set(shown)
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
    def games(request: Request, set: str | None = Query(None), limit: int | None = Query(None, ge=1),
              queues: str | None = Query(None, pattern="^all$")):
        """queues=all: also normal games and games only Riot has (app/recent.py). They count in no number."""
        s = st(request)
        every = queues == "all"
        rows = [s.game_row(g) for g in s.games_of(pick_set(s, set, every), every)]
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
        return s.with_icons(stats.units(s.games_of(pick_set(s, set)), s.names, s.costs), "unit", "unit")

    @app.get("/api/comps")
    def comps(request: Request, set: str | None = Query(None)):
        s = st(request)
        rows = s.with_icons(stats.comps(s.games_of(pick_set(s, set)), s.names), "unit", "carry", "carry_icon")
        for c in rows:
            c["trait_list"] = [s.named("trait", t) for t in c["trait_ids"]]
        return rows

    @app.get("/api/traits")
    def traits(request: Request, set: str | None = Query(None)):
        s = st(request)
        return s.with_icons(stats.traits(s.games_of(pick_set(s, set)), s.names), "trait")

    @app.get("/api/augments")
    def augments(request: Request, set: str | None = Query(None)):
        s = st(request)
        return s.with_icons(stats.augments(s.games_of(pick_set(s, set)), s.names), "augment")

    @app.get("/api/items")
    def items(request: Request, set: str | None = Query(None)):
        s = st(request)
        return s.with_icons(stats.items(s.games_of(pick_set(s, set)), s.names), "item")

    @app.get("/api/card/plan")
    def card_plan(request: Request):
        return card.plan(st(request))

    @app.get("/api/card/last-game")
    def card_last_game(request: Request, queues: str | None = Query(None, pattern="^all$")):
        return card.last_game(st(request), every=queues == "all")

    @app.get("/api/card/progress")
    def card_progress(request: Request):
        return card.progress(st(request))

    @app.get("/api/card/game-open")
    def card_game_open(request: Request, response: Response):
        response.headers["Cache-Control"] = "no-store"
        return {"game_open": game_open.look(st(request).data_dir)}

    @app.get("/api/profile")
    def profile(request: Request, set: str | None = Query(None)):
        s = st(request)
        return s.profile(pick_set(s, set), plan_rule)

    @app.get("/api/meta")
    def meta_(request: Request, set: str | None = Query(None)):
        s = st(request)
        return s.meta_of(pick_set(s, set))

    @app.get("/api/global")
    def global_(request: Request):
        """Everybody's games on the current set: strongest boards per level, components, champions, comps."""
        return st(request).global_stats()

    @app.get("/api/global/ranks")
    def global_ranks(request: Request):
        """Every unit, item and trait at each rank: average place, top 4, wins, how often it is played."""
        return st(request).rank_stats()

    @app.get("/api/lobby")
    def lobby_(request: Request, set: str | None = Query(None)):
        s = st(request)
        return s.lobby_of(pick_set(s, set))

    @app.get("/api/games/{match_id}/lobby")
    def game_lobby(request: Request, match_id: str):
        d = st(request).game_lobby(match_id)
        if d is None:
            raise HTTPException(404, f"no lobby boards for game {match_id}")
        return d

    @app.get("/api/games/{match_id}/review")
    def game_review(request: Request, match_id: str):
        """The rules next to what you did. On this PC only: it shows the notes after a game."""
        d = noting(request, lambda s: review.view(s, notes, match_id))
        if d is None:
            raise HTTPException(404, f"no review for game {match_id}")
        return d

    @app.get("/api/assets/{kind}/{name}")
    def asset(request: Request, kind: str, name: str):
        """An icon from data/assets (jobs/assets.py downloads them; the API only reads)."""
        p = asset_path(request.app.state.holder.paths.data, kind, name[:-4]) if name.endswith(".png") else None
        if p is None or not p.is_file():
            raise HTTPException(404, f"no {kind} icon {name}")
        return FileResponse(p, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})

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
        p["comps"] = [{**c, "carry_icon": s.icon("unit", c.get("carry"))} for c in p.get("comps") or []]
        return p

    @app.get("/api/quiz")
    def quiz_(request: Request):
        return st(request).quiz()

    @app.get("/api/habits")
    def habits_(request: Request, set: str | None = Query(None)):
        s = st(request)
        return s.habits_of(pick_set(s, set))

    @app.get("/api/two-habits")
    def two_habits_(request: Request):
        return two_habits.view(st(request))

    def noting(request, do):
        if not after_game.local(request.headers.get("host")):
            raise HTTPException(404, "only on this PC")
        try:
            return do(st(request))
        except after_game.Broken:
            raise HTTPException(503, "the file with the answers cannot be read; nothing was changed")

    @app.get("/api/after-game")
    def after_game_(request: Request):
        return noting(request, lambda s: after_game.view(s, notes))

    @app.put("/api/after-game/{match_id}")
    def note_game(request: Request, match_id: str, body: dict = Body()):
        try:
            answer = noting(request, lambda s: after_game.save(s, notes, match_id, body))
        except PermissionError:
            raise HTTPException(409, "a game is running")
        except ValueError as e:
            raise HTTPException(422, str(e))
        if answer is None:
            raise HTTPException(404, f"no finished ranked game {match_id}")
        return {"answer": answer}

    @app.get("/api/pregame")
    def pregame_(request: Request):
        page = pregame.view(st(request).data_dir) if after_game.local(request.headers.get("host")) else None
        if page is None:
            raise HTTPException(404, "no pre-game page here")
        return page

    @app.get("/api/tempo")
    def tempo_(request: Request, set: str | None = Query(None)):
        s = st(request)
        return s.tempo_of(pick_set(s, set))

    return app


app = create_app()
