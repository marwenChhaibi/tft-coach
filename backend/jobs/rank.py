"""Ranked TFT standing of the player in .env (TFT_RIOT_ID, TFT_PLATFORM, RIOT_API_KEY) -> data/profile/rank.json.

Runs in its own container with --env-file .env and only data/ mounted (scripts/refresh.vbs). The key is
read from the environment and never written or printed. At most one check every MIN_INTERVAL seconds.
When the key is missing or expired the file keeps the last rank read, with `error` saying why, so the
API can show it with its age (rank_at). A key Riot refused is asked about once a day (tftcoach.riot.KeyMark).

File: {riot_id, region, puuid, rank: {tier, division, lp, wins, losses} | null, rank_at, checked_at, error}
rank_at = when the rank was last read; rank null with rank_at set = unranked at that time.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from functools import partial
from pathlib import Path

from tftcoach.riot import KeyMark, RiotAuthError, RiotClient

MIN_INTERVAL = 600
QUEUE = "RANKED_TFT"


def _read(p):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write(p, obj):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=1), encoding="utf-8")
    tmp.replace(p)


def entries(client, puuid):
    """League entries of a player: by puuid, else through the summoner id (older API)."""
    e = client._get(client.platform, f"/tft/league/v1/by-puuid/{puuid}")
    if e is not None:
        return e
    s = client._get(client.platform, f"/tft/summoner/v1/summoners/by-puuid/{puuid}") or {}
    if s.get("id"):
        return client._get(client.platform, f"/tft/league/v1/entries/by-summoner/{s['id']}") or []
    return []


def rank_of(es):
    e = next((x for x in es or [] if x.get("queueType") == QUEUE), None)
    if not e:
        return None
    return {"tier": e.get("tier"), "division": e.get("rank"), "lp": e.get("leaguePoints"),
            "wins": e.get("wins"), "losses": e.get("losses")}


def run(data_dir, env=None, client_factory=None, now=None, log=print, force=False):
    env = os.environ if env is None else env
    now = time.time() if now is None else now
    path = Path(data_dir) / "profile" / "rank.json"
    old = _read(path)
    if not force and now - (old.get("checked_at") or 0) < MIN_INTERVAL:
        log("rank: checked less than 10 minutes ago")
        return old
    riot_id = (env.get("TFT_RIOT_ID") or "").strip()
    platform = (env.get("TFT_PLATFORM") or "euw1").strip().lower()
    out = {**old, "riot_id": riot_id or old.get("riot_id"), "region": platform.upper(), "checked_at": now,
           "error": None}
    try:
        if "#" not in riot_id:
            raise ValueError("no TFT_RIOT_ID=Name#TAG in .env")
        make = client_factory or partial(RiotClient, mark=KeyMark(data_dir))
        client = make((env.get("RIOT_API_KEY") or "").strip(), platform=platform)
        puuid = old.get("puuid") if old.get("riot_id") == riot_id else None
        if not puuid:
            name, tag = riot_id.rsplit("#", 1)
            acct = client.account_by_riot_id(name, tag)
            if not acct:
                raise ValueError(f"Riot ID {riot_id} not found")
            puuid = acct["puuid"]
        out["puuid"] = puuid
        out["rank"], out["rank_at"] = rank_of(entries(client, puuid)), now
        r = out["rank"]
        log("rank: " + (f"{r['tier']} {r['division']} {r['lp']} LP" if r else "unranked"))
    except RiotAuthError:
        out["error"] = "Riot key missing, rejected or expired"
        log(f"rank: {out['error']}; keeping the last rank read")
    except Exception as e:  # noqa: BLE001 - a failed check keeps the old rank; the reason goes in the file
        out["error"] = f"{type(e).__name__}: {e}"[:300]
        log(f"rank: {out['error']}")
    _write(path, out)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", default="/data")
    ap.add_argument("--force", action="store_true", help="check even if the last check is recent")
    a = ap.parse_args(argv)
    run(a.data, force=a.force)
    return 0


if __name__ == "__main__":
    sys.exit(main())
