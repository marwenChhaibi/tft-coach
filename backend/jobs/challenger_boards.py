"""Round-by-round boards of the challenger games -> data/challengers/boards.json.

The L6 download (tftcoach.challengers) keeps a few numbers per round (level, gold, HP, rolls), not the
units, and its store does not record where each game file lives. The meta page needs the boards
(the opener at 2-1, the final board, the first finished item), so this job fetches the same MetaTFT game
files again, once per game, and keeps only {round: [unit, stars, items]}. It only fetches games that are
already in games.json and have no boards yet, so it never widens what L6 downloads.

It is as polite as L6: one request every PAUSE seconds, it stops at MetaTFT's rate limit and tries again
LIMITED_RETRY_H later, and it waits while an L6 download is running. scripts/refresh.vbs runs it right
after L6, in the same chain, so the two never send requests at the same time. A run with failures and no answer at all
ends with one control request, for a game whose boards are already here. When L6 keeps boards
itself (NEEDS-FROM-TFTCOACH.md), this job can go.

Usage: python -m jobs.challenger_boards [--data /data] [--max N]
File: {"_meta": {fetched_at, limited_until}, "games": {uid: {"rounds": {"2-1": [{name, stars, items}]}}},
       "url": {uid: match_data_url}, "skip": [uid]}
"""
from __future__ import annotations

import argparse
import json
import time
import urllib.parse
from pathlib import Path

from tftcoach import challengers, metatft

PAUSE = challengers.PAUSE
MAX_NEW = 200
LIMITED_RETRY_H = challengers.LIMITED_RETRY_H
REFUSED = (401, 403, 451)  # the site says no, as in the lab


def path(data_dir):
    return Path(data_dir) / "challengers" / "boards.json"


def load(data_dir):
    try:
        return json.loads(path(data_dir).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(data_dir, store):
    p = path(data_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(store, separators=(",", ":")), encoding="utf-8")
    tmp.replace(p)


def boards_of(g):
    """One downloaded MetaTFT game file -> {round: board} for every round with units, or None."""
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
    if not t:
        return None
    out = {}
    for r in t.get("rounds") or []:
        board = [{"name": u["name"], "stars": u.get("stars") or 1, "items": u.get("items") or []}
                 for u in r.get("board") or [] if u.get("name")]
        if board:
            out[r["round"]] = board
    return out or None


def _norm(name):
    return (name or "").split("#")[0].strip().lower()


def _l6_running(data_dir, now):
    meta = challengers.load(data_dir).get("_meta") or {}
    return now - meta.get("running", 0) < challengers.RUNNING_H * 3600


def refresh(data_dir, now=None, get=challengers._get, log=print, max_new=MAX_NEW, pause=PAUSE,
            sleep=time.sleep):
    """Fetch boards for challenger games that have none. Never raises: a failure keeps the file."""
    now = time.time() if now is None else now
    l6 = challengers.load(data_dir)
    games = l6.get("games") or {}
    store = load(data_dir)
    meta = store.get("_meta") or {}
    have = store.get("games") or {}
    urls = store.get("url") or {}
    skip = set(store.get("skip") or [])
    # games L6 dropped (older than its window) are dropped here too
    have = {k: v for k, v in have.items() if k in games}
    urls = {k: v for k, v in urls.items() if k in games}
    want = [k for k in games if k not in have and k not in skip]
    if not want:
        _save(data_dir, {"_meta": dict(meta, fetched_at=now), "games": have, "url": urls, "skip": sorted(skip & set(games))})
        rec = challengers.Record(data_dir, "boards", now, log, start=False)
        done, seen = rec.last.get("boards"), rec.last.get("games")
        # runs every few minutes: written down only once after each run that could have changed something
        if not done or done["why"] != "complete" or (seen and seen["t"] > done["run"]):
            rec.add("start")
            rec.finish("complete", new=0, left=0)
        log(f"challenger boards: all {len(have)} games have boards")
        return
    if now < meta.get("limited_until", 0):
        log(f"challenger boards: MetaTFT rate limit, next try in {(meta['limited_until'] - now) / 60:.0f} min")
        return
    if _l6_running(data_dir, now):
        log("challenger boards: the L6 download is running; skipped")
        return

    rec = challengers.Record(data_dir, "boards", now, log)
    for uid, url in urls.items():             # addresses found before the record existed
        rec.game(uid, url)
    for uid in want:                          # the L6 download saw most addresses already
        if uid in rec.urls:
            urls.setdefault(uid, rec.urls[uid])
    new, limited, why = 0, 0, "complete"
    tried, failed = {}, set()

    calls = 0

    def control():
        """Every request of this run failed without an answer: was it offline, or do only these files time out?

        Asks once more for a game whose boards are here. Any answer makes the run an online one (rec.answered), so its
        failures count. What comes back is thrown away. Returns why the run was stopped, or None.
        """
        uid = next((u for u in reversed(have) if u in urls), None)
        if uid is None:
            log("challenger boards: no answer at all, and no game here to compare with")
            return None
        rec.add("control", id=uid)
        try:
            fetch(urls[uid])
        except challengers.RateLimited:
            raise
        except Exception as exc:
            log(f"challenger boards: control {uid}: {exc!r}")
            if getattr(exc, "code", None) in REFUSED:
                return "refused"
        log(f"challenger boards: a game we already have {'was answered: online' if rec.answered else 'got no answer either: offline'}")
        return None

    def fetch(url):
        nonlocal calls
        try:
            return rec.ask(get, url)
        finally:
            calls += 1
            sleep(pause)

    def keep(uid, url):
        nonlocal new
        if tried.get(uid) == url:             # this very address failed a moment ago
            return
        tried[uid] = url
        urls[uid] = url
        rec.game(uid, url)                    # before the download: a failed one keeps its address
        new += 1                              # only game files count against max_new, as in L6
        try:
            raw = fetch(url)
        except challengers.RateLimited:
            raise
        except Exception as exc:
            failed.add(uid)
            rec.failed(uid, exc)
            log(f"  {uid}: game failed ({exc})")
            return
        try:
            b = boards_of(raw)
        except Exception as exc:
            failed.add(uid)                   # it came: not a failed download, and not tried twice in a run
            log(f"  {uid}: game failed ({exc})")
            return
        if b is None:
            skip.add(uid)
        else:
            have[uid] = {"rounds": b}

    try:
        # games whose file is already known need no profile call
        for uid in [k for k in want if k in urls]:
            if new >= max_new:
                break
            keep(uid, urls[uid])
        missing = [k for k in want if k not in have and k not in skip]
        players = {_norm(games[k].get("player")) for k in missing}
        board = []
        if missing:
            for offset in range(0, challengers.TOP, 100):
                page = (fetch(challengers.LEADERBOARD.format(offset=offset)) or {}).get("data") or []
                if not page:
                    why = "empty ladder page"
                board += page
        for p in board:
            if new >= max_new or not missing:
                break
            name, _, tag = (p.get("riot_id") or "").partition("#")
            region = challengers.REGIONS.get(p.get("summoner_region") or "")
            if not name or not tag or not region or _norm(name) not in players:
                continue
            try:
                prof = fetch(challengers.PROFILE.format(region=region, name=urllib.parse.quote(name),
                                                        tag=urllib.parse.quote(tag)))
            except challengers.RateLimited:
                raise
            except Exception as exc:
                log(f"  {p.get('riot_id')}: profile failed ({exc})")
                for k in missing:             # a failed try for each of this player's games, not an answer about them
                    if _norm(games[k].get("player")) == _norm(name) and k not in failed:
                        failed.add(k)
                        rec.failed(k)
                continue
            for a in (prof or {}).get("app_matches") or []:
                uid = a.get("uuid") or a.get("match_data_url")
                if uid in missing and a.get("match_data_url") and new < max_new:
                    keep(uid, a["match_data_url"])
            missing = [k for k in missing if k not in have and k not in skip]
            _save(data_dir, {"_meta": meta, "games": have, "url": urls, "skip": sorted(skip)})
            if _l6_running(data_dir, time.time()):
                log("challenger boards: the L6 download started; stopping")
                why = "the other download started"
                break
        if new >= max_new and missing:
            why = "game cap"
        if why == "complete":                 # looked everywhere: the player left the ladder, or the page dropped it
            for k in missing:
                if k not in failed:
                    rec.failed(k)
    except challengers.RateLimited as exc:
        limited = max(LIMITED_RETRY_H * 3600, exc.wait)
        why = "rate limit"
    except Exception as exc:                  # offline, site change: never break the refresh
        log(f"challenger boards: download failed ({exc}); keeping {len(have)} games")
        why = "error"
    if failed and not rec.answered and not _l6_running(data_dir, time.time()):
        try:
            why = control() or why
        except challengers.RateLimited as exc:
            limited = max(LIMITED_RETRY_H * 3600, exc.wait)
            why = "rate limit"
    if calls and not rec.answered:
        why = "offline"
    meta = {"fetched_at": now}
    if limited:
        meta["limited_until"] = now + limited
    _save(data_dir, {"_meta": meta, "games": have, "url": urls, "skip": sorted(skip)})
    left = len([k for k in games if k not in have and k not in skip])
    rec.finish(why, new=new, left=left)
    log(f"challenger boards: {len(have)} of {len(games)} games have boards ({new} games and {calls} requests this run, {left} left)"
        + (f"; stopped by MetaTFT's rate limit, next try in {limited / 3600:.1f} h" if limited else ""))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", default="/data")
    ap.add_argument("--max", type=int, default=MAX_NEW)
    a = ap.parse_args(argv)
    refresh(a.data, max_new=a.max)


if __name__ == "__main__":
    main()
