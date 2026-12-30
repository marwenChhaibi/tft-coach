"""A match that was recorded twice from the same seat teaches once.

Only for the games a bot and its rivals learn from. Two players of one lobby both stay: their choices are their own. What two
seats have in common is not learnt twice as it is: a fight teaches the health lost only from the loser's side, and a rival's board is
never learnt from the other seat."""
SAME = 5        # seconds between the ends of two recordings of one match
KEYS = "gold", "lvl", "hp0", "kind", "won"


class Differ(ValueError):
    """Two recordings of one player end together but are not one match."""


def once(games, spoiled=()):
    """-> (the games to learn from, the ids left out). `spoiled`: ids of recordings with a known fault, such as old unit names.
    The good recording stays; of two alike the longer one, then the first id."""
    by, out = {}, set()
    for g in games:
        by.setdefault(g["player"], []).append(g)
    for rows in by.values():
        rows.sort(key=lambda g: g["ended"])
        stays = rows[0]
        for g in rows[1:]:
            if g["ended"] - stays["ended"] >= SAME:
                stays = g
                continue
            if not _one_match(stays, g):
                raise Differ("two recordings of one player end together but differ: loading stopped")
            stays, goes = sorted((stays, g), key=lambda x: (x["id"] in spoiled, -len(x["rounds"]), x["id"]))
            out.add(goes["id"])
    return [g for g in games if g["id"] not in out], out


def _one_match(a, b):
    """The rounds both have, without the last one of either: it is often cut off."""
    a, b = ({r["r"]: [r[k] for k in KEYS] for r in g["rounds"][:-1]} for g in (a, b))
    both = a.keys() & b.keys()
    return bool(both) and all(a[k] == b[k] for k in both)
