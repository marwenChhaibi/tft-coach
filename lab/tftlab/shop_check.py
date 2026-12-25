"""Do the numbers of `shop.py` agree with recorded challenger games?

    python -m tftlab.shop_check [--data /data]

Open games only (`lock.games`), one patch period. What had to be measured (the units that must be unlocked, the fraction of the
pool usually gone) is measured on the older half of the games; the chances are then checked on the later half.

A shop is only used if it was rolled (the free one can show a freshly unlocked unit) and the level did not change since the
round before. Each shop is judged on its own: a player stops rolling when the unit comes, so "found within ten rolls" counted
over real games would be wrong.
"""
from __future__ import annotations

import argparse
import collections
import concurrent.futures
import math

from tftcoach import metatft

from . import costs, fights, lock, shop

PERIOD = "19.2b"
C = collections.Counter


def rounds(raw):
    """[{level, gold, kind, outcome, rolls, xp_buys, own, slots: [[(unit, bought)]]}] of one raw recording, or None."""
    st = [{k: fights._json(v) if isinstance(v, str) else v for k, v in s.items()}
          for s in fights._json(raw.get("stage_data")) or [] if isinstance(s, dict)]
    info = fights._json(raw.get("summoner_info"))
    t = metatft.to_timeline(dict(raw, stage_data=st, summoner_info=info if isinstance(info, dict) else {}))
    if not t:
        return None
    bought = {}
    for s in st:
        name = ((s.get("match_info") or {}).get("round_type") or {}).get("stage")
        bought[name] = [[(p.get("name"), bool(p.get("bought"))) for p in ((sh or {}).get("shop_pieces") or {}).values()
                         if isinstance(p, dict) and p.get("name")] for sh in s.get("shops") or []]
    return [{"round": r["round"], "level": r["fight_level"], "gold": r["fight_gold"], "kind": r["kind"], "outcome": r["outcome"],
             "rolls": r["rolls"], "xp_buys": r["xp_buys"], "slots": bought.get(r["round"]) or [],
             "own": None if r["bench"] is None else [(u["name"], u["stars"]) for u in r["board"] + r["bench"]]}
            for r in t["rounds"]]


def _one(job):
    data_dir, uid = job
    raw = fights._read_raw(data_dir, uid)
    return rounds(raw) if raw else None


def copies(own):
    out = C()
    for name, stars in own or []:
        out[costs.FORMS.get(name, name)] += 3 ** (stars - 1)
    return out


def rolled(games):
    """(level, copies owned before this shop, [unit, ...]) for every shop that counts."""
    for g in games:
        for a, b in zip(g, g[1:]):
            if a["own"] is None or a["level"] != b["level"] or b["level"] not in shop.ODDS:
                continue
            own = copies(a["own"])
            for k, s in enumerate(b["slots"]):
                units = [(costs.FORMS.get(u, u), got) for u, got in s]
                if k and len(units) == shop.SLOTS:
                    yield b["level"], own, [u for u, _ in units]
                own = own + C(u for u, got in units if got)


def measure(games, price):
    """The units of each cost that are always there, the fraction of the others, and the fraction of the pool usually gone."""
    seen = C(u for _, _, s in rolled(games) for u in s if u in price)
    regular, locked = {}, []
    for c in range(1, 6):
        n = sorted(((k, u) for u, k in seen.items() if price[u] == c), reverse=True)
        usual = n[len(n) // 4][0]
        regular[c] = {u for k, u in n if k >= .6 * usual}
        locked.append(1 - sum(seen[u] for u in regular[c]) / sum(k for k, _ in n))
    taken = []
    for c in range(1, 6):                      # the fraction that makes the held units come as often as they did
        got = exp = 0.0
        for level, own, s in rolled(games):
            for u, n in own.items():
                if u in regular[c] and n < 9:
                    got += s.count(u)
                    exp += (shop.SLOTS * shop.ODDS[level][c - 1] * (1 - locked[c - 1]) / len(regular[c])
                            * max(0, 1 - n / shop.COPIES[c - 1]))
        taken.append(max(0.0, 1 - exp / got) if got else 0.0)
    return regular, locked, taken


def odds(games, price):
    """{level: (slots, fraction of each cost, how many standard errors the worst one is off)}"""
    n = collections.defaultdict(C)
    for level, _, s in rolled(games):
        n[level].update(price[u] for u in s if u in price)
    out = {}
    for level, c in sorted(n.items()):
        m = sum(c.values())
        z = [abs(c[k] / m - p) / math.sqrt(p * (1 - p) / m) if 0 < p < 1 else 0 for k, p in enumerate(shop.ODDS[level], 1)]
        out[level] = m, [c[k] / m for k in range(1, 6)], max(z)
    return out


def held(games, regular):
    """How often a shop shows a unit you hold: {(cost, copies held): [expected, seen, expected pairs, pairs seen, variance]}"""
    out = collections.defaultdict(lambda: [0.0, 0, 0.0, 0, 0.0])
    for level, own, s in rolled(games):
        for u, n in own.items():
            c = next((c for c in regular if u in regular[c]), None)
            if c is None or n >= 9 or not shop.ODDS[level][c - 1]:
                continue
            p, x, row = shop.shown(level, c, n), s.count(u), out[c, n]
            mean = sum(k * q for k, q in enumerate(p))
            row[0] += mean
            row[1] += x
            row[2] += sum(p[2:])
            row[3] += x >= 2
            row[4] += sum(k * k * q for k, q in enumerate(p)) - mean ** 2
    return out


def quiet(games):
    """Rounds in which nothing was bought, sold, rolled or levelled: (gold that came in, gold `shop` expects, streak)."""
    for g in games:
        streak = 0
        for a, b in zip(g, g[1:]):
            if a["kind"] != "PVP" or a["outcome"] not in ("victory", "defeat"):
                continue
            w = 1 if a["outcome"] == "victory" else -1
            streak = streak + w if streak * w > 0 else w
            if (b["kind"] != "PVP" or b["rolls"] or b["xp_buys"] or any(got for s in b["slots"] for _, got in s)
                    or a["own"] is None or b["own"] is None or sorted(a["own"]) != sorted(b["own"])
                    or a["gold"] is None or b["gold"] is None):
                continue
            came = b["gold"] - a["gold"] - shop.WIN * (b["outcome"] == "victory")
            yield came, shop.income(a["gold"], streak), streak


def main():
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("--data", default="/data")
    a = a.parse_args()
    price = costs.prices(costs.load(a.data))
    rows = sorted((g for g in lock.games(a.data, "challengers") if g["stamp"]["period"] == PERIOD), key=lambda g: g["ended"])
    with concurrent.futures.ProcessPoolExecutor() as pool:
        games = list(pool.map(_one, [(a.data, g["id"]) for g in rows], chunksize=8))
    known = [g for g in games if g]
    old, late = known[:len(known) // 2], known[len(known) // 2:]
    print(f"{len(known)} open games of {PERIOD} ({len(rows) - len(known)} without a raw file)")

    regular, locked, taken = measure(old, price)
    print("measured on the older half; in shop.py:")
    print("  REGULAR", tuple(len(regular[c]) for c in regular), shop.REGULAR)
    print("  LOCKED ", tuple(round(x, 3) for x in locked), shop.LOCKED)
    print("  TAKEN  ", tuple(round(x, 3) for x in taken), shop.TAKEN)

    print("odds, all games (level, slots, fraction per cost, worst gap in standard errors)")
    for level, (m, fraction, z) in odds(known, price).items():
        print(f"  {level:2} {m:6}", " ".join(f"{100 * x:5.1f}" for x in fraction), f"  {z:.1f}")

    print("a unit you hold, later half (cost, copies held, expected, seen, gap in standard errors)")
    total = [0.0] * 5
    by = collections.defaultdict(lambda: [0.0] * 5)
    for (c, n), r in sorted(held(late, regular).items()):
        total = [x + y for x, y in zip(total, r)]
        by[c] = [x + y for x, y in zip(by[c], r)]
        if r[0] >= 20:
            print(f"  {c} {n}  {r[0]:7.0f} {r[1]:6}  {(r[1] - r[0]) / math.sqrt(r[4]):+.1f}")
    for c, r in (*sorted(by.items()), ("all", total)):
        print(f"  {c}: expected {r[0]:.0f}, seen {r[1]:.0f} ({r[1] / r[0]:.2f}x, {(r[1] - r[0]) / math.sqrt(r[4]):+.1f}); "
              f"two or more in one shop: expected {r[2]:.0f}, seen {r[3]:.0f}")

    gaps = collections.defaultdict(C)
    for came, exp, streak in quiet(known):
        gaps[max(-6, min(6, streak))][came - exp] += 1
    allg = sum(gaps.values(), C())
    n = sum(allg.values())
    print(f"gold in {n} quiet rounds: exact {allg[0] / n:.0%}, more {sum(v for k, v in allg.items() if k > 0) / n:.0%}, "
          f"less {sum(v for k, v in allg.items() if k < 0) / n:.0%}")
    for s in sorted(gaps):
        print(f"  streak {s:+}: {sum(gaps[s].values())} rounds, most common gaps {gaps[s].most_common(3)}")


if __name__ == "__main__":
    main()
