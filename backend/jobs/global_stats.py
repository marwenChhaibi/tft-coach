"""Everybody's games, not yours: MetaTFT's public comp statistics -> data/global/stats.json (GET /api/global).

Runs in its own container with network and only data/ mounted (scripts/refresh.vbs), once per UTC day, after the list and
the recordings (tftcoach/day.py):
4 requests for the whole set, then one per comp with a pause between them. A failed run keeps the file it
has and says why in `error`. A refusal or a "too many requests" ends the run at once. It asks through
tftcoach.gate: without a valid go nothing is asked and the file stays as it is.
Player names, augments and live-game data are never kept.

File: {set, patch_updated, fetched_at, checked_at, error,
       comps: {id: {name: [[id, "unit"|"trait"]], units, traits, games, avg, style, reach: {level: "4-2"},
                    ranks: {"GOLD": [games, avg]},   (`games` covers only some ranks: collect.rank_span)
                    builds: [[unit, [3 items], games, avg]]}},
       held:  {"4".."7": [[units, games, avg, round win rate, comp id]]}    boards held on the way to a comp
       final: {"7".."10": [[units, games, avg, comp id]]}                   boards the game ended on
       builds: [[unit, [3 items], games, avg]], recipes: {item: [component, component]}}
"""
from __future__ import annotations

import argparse
import gzip
import json
import re
import sys
import time
import urllib.error
import urllib.request
from collections import defaultdict
from pathlib import Path

from tftcoach import day, gate

API = "https://api-hc.metatft.com/tft-comps-api/"
CDRAGON = "https://raw.communitydragon.org/latest/cdragon/tft/en_us.json"
RETRY = 3600
REQUESTS = 90        # places this must find free in the hour (it needs about 71): with fewer it comes back at the next tick
PAUSE = 1.0
EXTRA = ("trends", "final_levels", "unit_stats")      # saved as they come in details.json, for tftcoach.collect
MAX_MISSING = 0.1                   # share of comps whose detail may fail before the run counts as failed
TIERS = ("IRON", "BRONZE", "SILVER", "GOLD", "PLATINUM", "EMERALD", "DIAMOND", "MASTER", "GRANDMASTER", "CHALLENGER")
NOT_UNITS = {"DA_TrainingDummy", "DA_3StarPyke_InfernalIdol"}       # on the board, but take no slot
FORMS = {"DA_SeraphineRisingStar19": "DA_Seraphine19_Indie", "DA_SeraphineSuperstar19": "DA_Seraphine19_Indie"}


def path(data_dir):
    return Path(data_dir) / "global" / "stats.json"


def _fetch(url, urlopen=urllib.request.urlopen):
    req = urllib.request.Request(url, headers={"User-Agent": "tft-coach", "Accept-Encoding": "gzip"})
    with urlopen(req, timeout=120) as r:
        raw = r.read()
    return json.loads(gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw)


def _read(p):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write(p, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, separators=(",", ":")), encoding="utf-8")
    tmp.replace(p)


def board(text, level=None):
    """"DA_A19&DA_B19" -> sorted unit ids; None when the board is not `level` units big."""
    units = sorted({FORMS.get(u, u) for u in (text or "").split("&") if u and u not in NOT_UNITS})
    return units if units and (level is None or len(units) == int(level)) else None


def merge(rows, stats=1):
    """[(key, games, *averages)] -> {key: [games, *averages]}, averages weighted by games."""
    acc = defaultdict(lambda: [0] + [0.0] * stats)
    for key, n, *vals in rows:
        if not n or any(v is None for v in vals):
            continue
        a = acc[key]
        a[0] += n
        for i, v in enumerate(vals):
            a[i + 1] += n * v
    return {k: [a[0]] + [round(v / a[0], 4) for v in a[1:]] for k, a in acc.items()}


def recipes_of(cdragon):
    """{item: [component, component]} for the ids the statistics use (DA_...)."""
    return {i["apiName"]: i["composition"] for i in cdragon.get("items") or []
            if (i.get("apiName") or "").startswith("DA_") and len(i.get("composition") or []) == 2}


def craftable(items, recipes):
    """Three finished items made of plain components (no emblem, artifact, radiant or Thief's Gloves)."""
    return len(items) == 3 and all(
        i in recipes and "ThiefsGloves" not in i and "Tactician" not in i
        and not any("Spatula" in c or "FryingPan" in c for c in recipes[i]) for i in items)


def comp_builds(rows, recipes):
    """The build most played on each of the comp's main item holders."""
    got = merge(((r["unit"], tuple(sorted(r["buildName"]))), r["count"], r["avg"]) for r in rows
                if craftable(r.get("buildName") or [], recipes))
    per = defaultdict(list)
    for (u, items), (n, avg) in got.items():
        per[u].append((n, items, avg))
    top = sorted(per.items(), key=lambda kv: -sum(x[0] for x in kv[1]))[:4]
    return [[u, list(b[1]), b[0], b[2]] for u, bs in top for b in [max(bs)] if b[0] >= 50]


def reach_of(levels):
    return {str(x["level"]): f"{x['stage']}-{x['round']}" for x in levels or [] if x.get("stage") and x.get("round")}


def ranks_of(rows):
    """{tier: [games, average place]} for players with a known rank."""
    return {r["rank"]: [r["count"], round(r["avg"], 4)] for r in rows or []
            if r.get("rank") in TIERS and r.get("count") and r.get("avg") is not None}


def build(data, options, builds, details, recipes):
    """The downloaded answers -> the file's content (see the module's docstring)."""
    comps, held, final, sets = {}, defaultdict(list), defaultdict(list), []
    clusters = data["results"]["data"]["cluster_details"]
    split = lambda s: [FORMS.get(x, x) for x in re.split(r"[,\s]+", s or "") if x]  # noqa: E731
    for cid, c in clusters.items():
        d, mine = details.get(cid) or {}, (builds["results"].get(cid) or {}).get("builds") or []
        ov = c.get("overall") or {}
        if not ov.get("count"):
            continue
        units = [u for u in split(c.get("units_string")) if u not in NOT_UNITS]
        comps[cid] = {"name": [[FORMS.get(n["name"], n["name"]), n.get("type")] for n in c.get("name") or []],
                      "units": units, "traits": split(c.get("traits_string")), "games": ov["count"],
                      "avg": round(ov["avg"], 4), "style": c.get("levelling") or None,
                      "reach": reach_of(d.get("levels")), "ranks": ranks_of(d.get("ranks")),
                      "builds": comp_builds(mine, recipes)}
        sets += [((r["unit"], tuple(sorted(r["buildName"]))), r["count"], r["avg"]) for r in mine
                 if craftable(r.get("buildName") or [], recipes)]
        for lvl, rows in (d.get("early_options") or {}).items():
            got = merge(((tuple(b), r["count"], r["avg"], r["win"]) for r in rows
                         if (b := board(r["unit_list"], lvl))), 2)
            held[lvl] += [[list(b), *v, cid] for b, v in got.items()]
        for lvl, rows in ((options["results"]["options"].get(cid)) or {}).items():
            got = merge((tuple(b), r["count"], r["avg"]) for r in rows if (b := board(r["units_list"], lvl)))
            final[lvl] += [[list(b), *v, cid] for b, v in got.items()]
    m = re.search(r"\d+", str(data.get("tft_set") or ""))
    return {"set": int(m.group()) if m else None, "patch_updated": int(data.get("updated") or 0) / 1000 or None,
            "comps": comps, "held": dict(held), "final": {k: v for k, v in final.items() if v},
            "builds": [[u, list(i), *v] for (u, i), v in merge(sets).items()], "recipes": recipes}


def _ends(exc):
    """Must the run stop here, instead of going on with the next comp?"""
    return gate.over(exc) or getattr(exc, "code", None) == 429


def _told(exc):
    """How long the site asked us to stay away after "too many requests" (seconds), or 0."""
    told = exc.headers.get("Retry-After") if getattr(exc, "code", None) == 429 and exc.headers else None
    return int(told) if told and told.isdigit() else 0


def run(data_dir, fetch=None, sleep=time.sleep, now=None, log=print, force=False):
    now = time.time() if now is None else now
    p = path(data_dir)
    old = _read(p)
    wait = RETRY if old.get("error") else day.since(now)
    wait = max(wait, old.get("wait") or 0)
    if not force and now - (old.get("checked_at") or 0) < wait:
        log("global stats: not now, "
            + ("the last try failed a moment ago" if old.get("error") else "today's are done"))
        return old
    if fetch is None:
        if shut := gate.closed(data_dir, now, "global") or ("" if force else day.no_statistics(data_dir, now) or gate.no_room(data_dir, now, REQUESTS)):
            log(f"global stats: MetaTFT is not asked, {shut}; keeping the last copy")
            return old
        with gate.alone(data_dir, "global") as first:    # it takes over an hour, and refresh.vbs ticks every 5 minutes
            if not first:
                log("global stats: another copy is at work")
                return old
            door = gate.Gate(data_dir, "global", quiet=True)
            return _ask(p, old, now, lambda url: _fetch(url, door.open), sleep, log)
    return _ask(p, old, now, fetch, sleep, log)


def _ask(p, old, now, fetch, sleep, log):
    try:
        data = fetch(API + "comps_data")
        cluster = data["results"]["data"]["cluster_id"]
        sleep(PAUSE)
        options = fetch(API + "comp_options")
        sleep(PAUSE)
        builds = fetch(API + "comp_builds")
        set_n = re.search(r"\d+", str(data.get("tft_set") or ""))
        same_set = set_n and old.get("set") == int(set_n.group())
        recipes = (old.get("recipes") if same_set else None) or recipes_of(fetch(CDRAGON))
        ids, details = list(data["results"]["data"]["cluster_details"]), {}
        for cid in ids:
            sleep(PAUSE)
            try:
                r = fetch(f"{API}comp_details?comp={cid}&cluster_id={cluster}")["results"]
                details[cid] = {k: r.get(k) for k in ("early_options", "levels", "ranks", *EXTRA)}
            except Exception as e:  # noqa: BLE001 - one comp without its openers is fine, many are not
                if _ends(e):
                    raise
                log(f"global stats: comp {cid} failed ({type(e).__name__})")
                if len(ids) and (ids.index(cid) + 1 - len(details)) > max(1, MAX_MISSING * len(ids)):
                    raise ValueError("too many comps failed") from e
        out = build(data, options, builds, details, recipes)
        if not (out["comps"] and out["held"] and out["final"] and out["builds"]):
            raise ValueError("an answer came back empty")
        out.update(fetched_at=now, checked_at=now, error=None)
        _write(p.with_name("details.json"),
               {"fetched_at": now, "comps": {cid: {k: d[k] for k in EXTRA} for cid, d in details.items()}})
        log(f"global stats: {len(out['comps'])} comps, {len(out['builds'])} item sets")
    except Exception as e:  # noqa: BLE001 - keep the last good file
        out = {**old, "checked_at": now, "error": f"{type(e).__name__}: {e}"[:200], "wait": _told(e)}
        log(f"global stats: {out['error']}; keeping the last copy")
    _write(p, out)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", default="/data")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args(argv)
    return 1 if run(a.data, force=a.force).get("error") else 0


if __name__ == "__main__":
    sys.exit(main())
