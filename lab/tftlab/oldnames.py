"""Old unit names in recorded games: the one list, and the door that games go through before the simulator learns from them.

A few recordings call units of today by the names of the set before (`DA_Taric18` for `DA_Taric19`). Such a unit has no price: it can't
be sold, takes no copies from the pool, and no fight model counts it. `join` gives it today's name.

The same recordings hold the traits, and the site's chance to win, of the set before. Repairing the names does not repair those, so they
are left out of such a game. Nothing is lost: the fight models work a board's traits out from its units, and the table of a unit's traits
is learnt from the other games.

A name that is neither priced, nor a changed form of a priced unit, nor in `OLD`, nor known to be no unit stops the loading, and all of them are named at once.
"""
from __future__ import annotations

from . import costs

# The unit in the set before -> the unit today. Seen on boards, benches and in shops of the recorded games, each checked by hand.
OLD = {"DA_18_Ahri": "DA_19_Ahri", "DA_18_Alistar": "DA_Alistar19", "DA_18_Alune": "DA_Alune19", "DA_18_Aphelios": "DA_Aphelios19", "DA_18_Ashe": "DA_Ashe19", "DA_18_Camille": "DA_Camille19",
       "DA_18_Elise": "DA_Elise19", "DA_18_Ezreal": "DA_Ezreal19", "DA_18_GnarSmall": "DA_Gnar19", "DA_18_Kayle": "DA_Kayle19", "DA_18_Kennen": "DA_Kennen19", "DA_18_Kobuko": "DA_Kobuko19",
       "DA_18_Leona": "DA_Leona19", "DA_18_Lillia": "DA_Lillia19", "DA_18_Sett": "DA_Sett19", "DA_18_Varus": "DA_Varus19", "DA_18_Xayah": "DA_Xayah19", "DA_18_Yorick": "DA_Yorick19",
       "DA_18_Yunara": "DA_Yunara19", "DA_Amumu18": "DA_Amumu19", "DA_Draven18": "DA_Draven19", "DA_Nidalee18_AP": "DA_Nidalee19", "DA_Taric18": "DA_Taric19", "DA_Vi18": "DA_Vi19"}
# On a board or in a shop, but not a unit to buy, besides those of `costs`: anvils, the egg, an emptied place, gifts.
NOT_UNITS = {*costs.FREE, *costs.NOT_UNITS, "DA_AnvilComponent", "DA_AnvilCompletedItems", "DA_AnvilArtifact", "DA_Bard19_Meeps",
             "DA_GoldenEggCharacter", "Sold", "DA_BaronNashor19_GrantBanjo", "DA_BaronNashor19_GrantDrum"}
ROWS = "me", "op", "bench"


class Unknown(ValueError):
    """A name nobody has judged yet."""


def join(games, price):
    """-> (the games with today's names, the ids of those that held an old one). The games that come in are not changed."""
    known = OLD.keys() | NOT_UNITS | price.keys() | {form for form, unit in costs.FORMS.items() if unit in price}
    unknown = {u[0] for g in games for r in g["rounds"] for k in ROWS for u in r.get(k) or ()} - known
    if unknown:
        raise Unknown(f"unknown unit names, loading stopped: {', '.join(sorted(map(str, unknown)))}")
    out, found = [], set()
    for g in games:
        if any(u[0] in OLD for r in g["rounds"] for k in ROWS for u in r.get(k) or ()):
            found.add(g["id"])
            g = {**g, "rounds": [{**r, "tr": {}, "op_tr": {}, "mt": None, **{k: _today(r[k]) for k in ROWS if r.get(k)}} for r in g["rounds"]]}
        out.append(g)
    return out, found


def _today(row):
    return [[OLD.get(u[0], u[0]), *u[1:]] for u in row]
