"""Which encounter did a recorded game have? Seven of the 25 leave a clear mark; for all others the answer is "not known".

    python -m tftlab.encounters table --out FILE [--data /data]     (private output: one line per game, no names)

The recording never names the encounter, so the marks are read from what it does hold:

* Scuttle Party: the monster rounds carry the crab name.
* Cheaper Levels: the experience bar asks 2 less than usual.
* Completed Item Anvil, Component Anvils: that anvil is on the player's own bench at 1-2 or 1-3.
* Emblem Ensemble: at least 5 players hold a loose emblem at 1-2.
* Gwen's Gifts: at least 5 players hold the scissors at 2-5.
* Item Forge: at least 5 players hold a reforger at 3-3 and at most 2 did at 3-2 (reforgers also drop after monster rounds).

"not known" never means "no encounter". A game with two marks is an error of the marks, because a game has one encounter:
it comes back as "two marks" and nobody should use it. No final place and no result of a fight is read.
"""
import argparse, collections, gzip, json
from pathlib import Path
from tftlab import choice, fights

SHORT = {"4", "8", "18", "34", "58"}      # what the bar asks in Cheaper Levels; 2 more in every other game
MANY, FEW = 5, 2
ANVILS = {"DA_AnvilCompletedItems": "Completed Item Anvil", "DA_AnvilComponent": "Component Anvils"}
KNOWN = ("Scuttle Party", "Cheaper Levels", "Emblem Ensemble", "Gwen's Gifts", "Item Forge", *ANVILS.values())
NOT_KNOWN, TWO, NO_FILE = "not known", "two marks", "no recording"


def _dict(x):
    x = fights._json(x)
    return x if isinstance(x, dict) else {}


def first(recording):
    """{round: its first record}"""
    out = {}
    for s in fights._json(recording.get("stage_data")) or []:
        out.setdefault(_dict(_dict(s.get("match_info")).get("round_type")).get("stage"), s)
    return out


def holders(record, word):
    """How many of the eight have a loose item with this word in its name."""
    who = set()
    for v in fights._json((record or {}).get("item_bench")) or []:
        if isinstance(v, dict) and any(word in str(i.get("name")) for i in v.get("bench_items") or []):
            who.add(str(v.get("summoner")).split("#")[0].strip().lower())
    return len(who)


def bench(record):
    return {v.get("name") for v in _dict(_dict((record or {}).get("bench")).get("bench_pieces")).values() if isinstance(v, dict)}


def marks(recording):
    """Every mark this recording carries, in the order of KNOWN."""
    r, out = first(recording), set()
    for s in r.values():
        if str(_dict(_dict(s.get("match_info")).get("round_type")).get("name")).startswith("Scuttle"):
            out.add("Scuttle Party")
        xp = _dict(_dict(s.get("me")).get("xp")) or _dict(s.get("tft_xp"))
        if str(xp.get("xp_max")) in SHORT:
            out.add("Cheaper Levels")
    for k in ("1-2", "1-3"):
        out |= {name for unit, name in ANVILS.items() if unit in bench(r.get(k))}
    if holders(r.get("1-2"), "_Emblem") >= MANY:
        out.add("Emblem Ensemble")
    if holders(r.get("2-5"), "Scissor") >= MANY:
        out.add("Gwen's Gifts")
    if holders(r.get("3-3"), "Reforger") >= MANY and holders(r.get("3-2"), "Reforger") <= FEW:
        out.add("Item Forge")
    return [k for k in KNOWN if k in out]


def which(recording):
    m = marks(recording)
    return NOT_KNOWN if not m else m[0] if len(m) == 1 else TWO


def flag(data_dir, uid):
    p = fights.raw_path(data_dir, uid)
    if not p.exists():
        return NO_FILE
    with gzip.open(p, "rt", encoding="utf-8") as f:
        return which(json.load(f))


def table(data_dir):
    """{game: its flag} for the older open challenger games. Newer games are never touched: `choice.games` stops before them."""
    return {g["id"]: flag(data_dir, g["id"]) for g in choice.games(data_dir)}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["table"])
    p.add_argument("--out", required=True)
    p.add_argument("--data", default="/data")
    a = p.parse_args(argv)
    t = table(a.data)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(t, indent=0, sort_keys=True), encoding="utf-8")
    print(len(t), "games:", dict(collections.Counter(t.values()).most_common()))


if __name__ == "__main__":
    main()
