"""tft-coach command line.

  sync                    L0: refresh patch names, pull the elite ladder and their games
  coach --riot-id N#TAG   L1: report on your most recent games
  status                  what is in the database
  rounds (alias academy)  L4: round-by-round reports from TFTAcademy's log and MetaTFT's game store
                          (--if-changed: do nothing when no recorder file changed since the last run)
  stats                   download tactics.tools unit and item stats (at most every 12 h; needs network)
  challengers             L6: download top-ladder players' round-by-round MetaTFT app recordings (once
                          per UTC day; needs network); rounds compares you with them (challengers.html)
  collect                 every other source into one database for analysis, data/collect/collect.db (MetaTFT
                          once per UTC day, others at most every 12 h; needs network). --riot: raw games of several ranks and
                          regions (needs the Riot key). --report: what is in it
  debrief                 AI debrief: Claude explains the computed numbers of your latest games, once per
                          game (needs network and an Anthropic API key; rounds puts it on the page)
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import sys
import time
from pathlib import Path

from . import academy, challengers, coach, collect, day, debrief, habits, metatft, patchdata, plan, quiz, refresh, report, rounds, sync, tactics
from .db import DB
from .riot import ELITE_TIERS, KeyMark, RiotAuthError, RiotClient


def _client(args, data_dir):
    return RiotClient(os.environ.get("RIOT_API_KEY", "").strip(), platform=args.platform, mark=KeyMark(data_dir))


def cmd_sync(args, db, data_dir):
    patchdata.load(data_dir)
    tiers = [t.strip() for t in args.tiers.split(",") if t.strip()]
    for t in tiers:
        if t not in ELITE_TIERS:
            sys.exit(f"unknown tier {t!r}; use {','.join(ELITE_TIERS)}")
    if args.max_age_hours and sync.fresh(db, args.max_age_hours):
        print(f"top players' games were downloaded less than {args.max_age_hours:g} h ago, kept")
        return
    if sync.running(db):
        print("another download of top players' games is still running, skipped")
        return
    f = open(args.log, "w", encoding="utf-8") if args.log else None

    def log(line):
        print(line)
        if f:
            f.write(f"{dt.datetime.now():%d %b %H:%M} {line}\n")
            f.flush()
    try:
        res = sync.run(_client(args, data_dir), db, tiers=tiers, games=args.games, log=log)
        log(f"sync done: {res['new_matches']} new games from {res['players']} players")
    except RiotAuthError as err:
        log(f"stopped: Riot API key rejected or expired ({err})")
        raise
    finally:
        if f:
            f.close()


def cmd_coach(args, db, data_dir):
    if not args.riot_id:
        sys.exit("no Riot ID: pass --riot-id Name#TAG or put TFT_RIOT_ID=Name#TAG in .env")
    if "#" not in args.riot_id:
        sys.exit("--riot-id must look like Name#TAG")
    game_name, tag = args.riot_id.rsplit("#", 1)
    names = patchdata.load(data_dir)
    client = _client(args, data_dir)
    acct = client.account_by_riot_id(game_name, tag)
    if not acct:
        sys.exit(f"Riot ID {args.riot_id} not found")
    puuid = acct["puuid"]
    sync.mine(client, db, puuid)          # every game of yours this set that tft.db lacks, for the lobby
    out_dir = Path(data_dir) / "reports"
    ids = client.match_ids(puuid, count=args.last)
    if not ids:
        print("no games found for this Riot ID on this region")
        return
    for mid in ids:
        if not db.has_match(mid):
            m = client.match(mid)
            if not m:
                continue
            db.store_match(m)
        game = db.board(mid, puuid)
        if not game:
            continue
        bench = db.benchmark(game["patch"], exclude_puuid=puuid, set_number=game["set_number"],
                             before_ms=game["game_datetime"], window_days=coach.WINDOW_DAYS)
        analysis = coach.analyze(game, bench, names)
        path = report.write_game(out_dir, game, analysis, names)
        top = analysis["findings"][0]["title"] if analysis["findings"] else (analysis.get("note") or "nothing stood out")
        print(f"{mid}: {report.ordinal(game['placement'])} place -> {top}")
        print(f"   {path}")
    _write_plan(db, data_dir, names)
    print(f"index: {out_dir / 'index.html'}")


def _round_games(args):
    """Games from every local recorder found: TFTAcademy's log and MetaTFT's store."""
    games, found = [], []
    if args.db and Path(args.db).exists():
        games += academy.load(args.db)
        found.append("TFTAcademy")
    if args.metatft and Path(args.metatft).is_dir():
        queues = () if args.all_queues else (metatft.RANKED,)
        seen = {t["match_id"] for t in games}
        games += [t for t in metatft.load(args.metatft, queues=queues) if t["match_id"] not in seen]
        found.append("MetaTFT")
    if not found:
        sys.exit("no game recorder found. Mount TFTAcademy's tft-events.db at --db "
                 "or MetaTFT's IndexedDB blob folder at --metatft.")
    for t in games:
        if len(t.get("final") or {}) < 8:
            academy.finish_lobby(t)
    games.sort(key=lambda t: t.get("ended_at") or t.get("started_at") or 0)
    return games, found


def cmd_academy(args, db, data_dir):
    fp = (refresh.fingerprint([args.db, args.metatft, tactics.path(data_dir, args.rank),
                               Path(data_dir) / "debriefs", Path(data_dir) / "tft.db",
                               challengers.store_path(data_dir)])
          if args.if_changed else None)
    if fp and refresh.unchanged(data_dir, fp):
        print("no new games since the last run")
        return
    names = patchdata.load(data_dir)
    games, found = _round_games(args)
    print(f"{len(games)} games from {' + '.join(found)}")
    if not games:
        print("no finished games in the recorders' logs")
        return
    ref = academy.benchmark(games)
    out_dir = Path(data_dir) / "reports"
    summary = rounds.across(games, ref)
    summary["habits"] = habits.habits(games, ref, names)
    cost = {h["key"]: h["per_game"] for h in summary["habits"].get("habits", []) if h.get("per_game")}
    quiz.save_moments(out_dir, quiz.moments(games, ref, names, cost))
    stats = tactics.load(data_dir, args.rank)
    grades = {t["match_id"]: tactics.grade(t, stats) for t in games}
    summary["tactics"] = tactics.across([(t, grades[t["match_id"]]) for t in games])
    report.write_across(out_dir, summary)
    for t in games[-args.last:] if args.last else games:
        analysis = rounds.analyze(t, ref, names)
        analysis["tactics"] = grades[t["match_id"]]
        debrief.write_facts(data_dir, t, analysis, names)
        analysis["debrief"] = debrief.load(data_dir, t["match_id"])
        path = report.write_rounds(out_dir, t, analysis, ref, names)
        top = analysis["findings"][0]["title"] if analysis["findings"] else "nothing stood out"
        print(f"{t['match_id']}: {report.ordinal(t['placement'])} place -> {top}")
        print(f"   {path}")
    _write_plan(db, data_dir, names, args.rank)
    cpath, c = challengers.write(out_dir, challengers.load(data_dir), games, names)
    print(f"challengers: {cpath} ({c['top4']} top-4 games of {c['players']} players vs your {c['mine']})")
    print(f"index: {out_dir / 'index.html'}")
    if fp:
        refresh.mark(data_dir, fp)


def _write_plan(db, data_dir, names, rank="diamond"):
    path, p = plan.write(Path(data_dir) / "reports", db, names, tactics.load(data_dir, rank))
    print(f"plan: {path} ({len(p['comps'])} comps, {len(p['habits'])} habits)")
    qpath, qs = quiz.write(Path(data_dir) / "reports", p)
    print(f"quiz: {qpath} ({len(qs)} questions)")


def cmd_plan(args, db, data_dir):
    _write_plan(db, data_dir, patchdata.load(data_dir, refresh=False), args.rank)


def cmd_stats(args, db, data_dir):
    if not tactics.refresh(data_dir, args.rank, max_age_h=args.max_age_hours):
        sys.exit(1)


def cmd_challengers(args, db, data_dir):
    if args.running:                                # for scripts/refresh.vbs: exit code 3 while a list job is at work
        sys.exit(3 if challengers.running(data_dir) else 0)
    if args.max_age_hours is None:                  # the auto-refresh: one list per UTC day
        if why := day.no_list(data_dir, time.time()):
            print(f"challenger games: no list now, {why}")
            return
    challengers.refresh(data_dir, top=args.top, max_age_h=args.max_age_hours or 0)


def cmd_debrief(args, db, data_dir):
    debrief.run(data_dir, last=args.last)


def cmd_collect(args, db, data_dir):
    if args.report:
        return collect.report(data_dir)
    if args.riot:
        key = os.environ.get("RIOT_API_KEY", "").strip()
        busy = (args.platform,) if sync.running(db) else ()       # the sync is using that region's calls
        ok = collect.run_riot(data_dir, lambda plat: RiotClient(key, platform=plat, mark=KeyMark(data_dir)), busy=busy, force=args.force)
    else:
        ok = collect.run(data_dir, force=args.force)
    if not ok:
        sys.exit(1)


def cmd_status(args, db, data_dir):
    st = db.status()
    print(f"last sync: {st['last_sync'] or 'never'}; elite players: {st['elite'] or 'none'}")
    for patch, matches, elite_boards in st["patches"]:
        print(f"  patch {patch}: {matches} ranked games, {elite_boards} top-player boards")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="tft-coach")
    ap.add_argument("--platform", default=os.environ.get("TFT_PLATFORM", "euw1"))
    ap.add_argument("--data-dir", default=os.environ.get("TFT_DATA_DIR", "data"))
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sync")
    s.add_argument("--tiers", default="challenger")
    s.add_argument("--games", type=int, default=20)
    s.add_argument("--max-age-hours", type=float, default=0,
                   help="do nothing when the last sync is younger than this (0 = always sync)")
    s.add_argument("--log", default="",
                   help="also write progress to this file, only when a download really runs")
    c = sub.add_parser("coach")
    c.add_argument("--riot-id", default=os.environ.get("TFT_RIOT_ID", "").strip())
    c.add_argument("--last", type=int, default=5)
    sub.add_parser("status")
    a = sub.add_parser("rounds", aliases=["academy"])
    a.add_argument("--db", default=os.environ.get("TFT_ACADEMY_DB", "/academy/tft-events.db"))
    a.add_argument("--metatft", default=os.environ.get("TFT_METATFT_DIR", "/metatft"),
                   help="MetaTFT's IndexedDB .blob folder (mounted read-only)")
    a.add_argument("--all-queues", action="store_true", help="include normal, Hyper Roll and Double Up games")
    a.add_argument("--last", type=int, default=0, help="only the N most recent games (0 = all)")
    a.add_argument("--if-changed", action="store_true",
                   help="do nothing when no recorder file changed since the last run (for the auto-refresh)")
    a.add_argument("--rank", choices=sorted(tactics.RANKS), default="diamond",
                   help="which tactics.tools stats grade your board (from the stats command's cache)")
    pl = sub.add_parser("plan", help="rebuild the before-game page (reports/plan.html)")
    pl.add_argument("--rank", choices=sorted(tactics.RANKS), default="diamond")
    st = sub.add_parser("stats")
    st.add_argument("--rank", choices=sorted(tactics.RANKS), default="diamond")
    st.add_argument("--max-age-hours", type=float, default=tactics.MAX_AGE_H)
    ch = sub.add_parser("challengers")
    ch.add_argument("--top", type=int, default=challengers.TOP, help="leaderboard places looked at")
    ch.add_argument("--max-age-hours", type=float,
                    help="by hand: list again when the last one is older than this (default: once per UTC day)")
    ch.add_argument("--running", action="store_true", help="download nothing; exit code 3 while a list job is running")
    co = sub.add_parser("collect")
    co.add_argument("--riot", action="store_true", help="download the raw-game sample instead (Riot key)")
    co.add_argument("--report", action="store_true", help="only print what the database holds")
    co.add_argument("--force", action="store_true", help="run every step now, even one that is not due")
    de = sub.add_parser("debrief")
    de.add_argument("--last", type=int, default=debrief.LAST,
                    help="only the N most recent games get a debrief (0 = all)")
    args = ap.parse_args(argv)

    data_dir = Path(args.data_dir)
    db = DB(data_dir / "tft.db")
    try:
        {"sync": cmd_sync, "coach": cmd_coach, "status": cmd_status, "stats": cmd_stats, "debrief": cmd_debrief, "plan": cmd_plan,
         "challengers": cmd_challengers, "collect": cmd_collect,
         "academy": cmd_academy, "rounds": cmd_academy}[args.cmd](args, db, data_dir)
    except RiotAuthError as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
