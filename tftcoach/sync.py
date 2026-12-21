"""L0: pull the elite ladder and their recent ranked games into the database."""
from __future__ import annotations

import time

# Re-fetch an hour of overlap so games that ended during the last run are not missed.
OVERLAP_S = 3600


def run(client, db, tiers=("challenger",), games=20, log=print, now=time.time):
    started = now()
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
