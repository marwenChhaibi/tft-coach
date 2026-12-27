"""L0: pull the elite ladder and their recent ranked games into the database."""
from __future__ import annotations

import time

# Re-fetch an hour of overlap so games that ended during the last run are not missed.
OVERLAP_S = 3600


def fresh(db, max_age_hours, now=time.time):
    """True when the last finished sync is younger than max_age_hours."""
    last = db.get_meta("last_sync")
    return bool(last) and now() - float(last) < max_age_hours * 3600


# A sync that started less than this long ago and has not finished is taken as still running.
LOCK_HOURS = 6


def running(db, now=time.time):
    """True while another sync started under LOCK_HOURS ago and has not finished."""
    started = db.get_meta("sync_running")
    return bool(started) and now() - float(started) < LOCK_HOURS * 3600


def mine(client, db, puuid, page=100, log=print, now=time.time):
    """Every one of your games of the newest set that tft.db lacks (not only the last N): pages through
    your match ids, newest first, and stops at the first game of an older set. Stored games are not
    refetched, so a run with nothing new costs one call per page of this set's games."""
    begun, current, new, seen, start = int(now()), None, 0, 0, 0
    while True:
        ids = client.match_ids(puuid, count=page, start=start)
        for mid in ids:
            seen += 1
            set_n = db.set_of(mid)
            if set_n is None:
                m = client.match(mid)
                if not m:
                    continue
                db.store_match(m)
                new += 1
                set_n = (m.get("info") or {}).get("tft_set_number")
            current = set_n if current is None else current
            if set_n != current:
                return _mine_done(db, begun, log, current, new, seen)
        if len(ids) < page:
            return _mine_done(db, begun, log, current, new, seen)
        start += page


def _mine_done(db, begun, log, set_n, new, seen):
    db.set_meta("own_games_checked", begun)        # last_sync is about the ladder players only
    log(f"your games: {new} new of set {set_n} stored ({seen} match ids read)")
    return {"set": set_n, "new_matches": new, "match_ids_seen": seen}


def run(client, db, tiers=("challenger",), games=20, log=print, now=time.time):
    started = now()
    db.set_meta("sync_running", int(started))
    try:
        return _run(client, db, tiers, games, log, started)
    finally:
        db.set_meta("sync_running", "")


def _run(client, db, tiers, games, log, started):
    for tier in tiers:
        entries = client.league(tier)
        db.set_elite(tier, entries)
        log(f"ladder: {len(entries)} {tier} players")

    last = db.get_meta("last_sync")
    since = int(float(last)) - OVERLAP_S if last else None
    puuids = db.elite_puuids()
    new = seen = 0
    for i, puuid in enumerate(puuids, 1):
        for mid in client.match_ids(puuid, count=games, start_time=since):
            seen += 1
            if db.has_match(mid):
                continue
            m = client.match(mid)
            if m:
                db.store_match(m)
                new += 1
        if i % 25 == 0 or i == len(puuids):
            log(f"players {i}/{len(puuids)}: {new} new games stored ({client.calls} API calls)")
    db.set_meta("last_sync", int(started))
    return {"players": len(puuids), "new_matches": new, "match_ids_seen": seen}
