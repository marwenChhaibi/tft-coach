"""Two choices from one spot, X against Y, with the same luck: the seventeen known-answer questions for the simulator.

One part of the game is forced as the question says, before and after it the bot plays on as it does. Nothing here changes the bot or
the simulated game. Positions, fight augments and encounters are not in the simulator. Simulator, not proven."""
import collections
import copy
import functools
import types

import numpy as np

from tftlab import copybot, sameluck, season, shop

STOP = True                 # a game ends once its number is known; the tests check that this changes no number
STOPPED = -1                # the "place" of such a game: never a result
ROLLS = 20

STAGE = lambda s, ks: [f"{s}-{k}" for k in ks]
EARLY = STAGE(2, (5, 6, 7)) + STAGE(3, range(1, 7))
LEVEL = ["2-3", "2-5", "3-1", "3-2", "3-5"]
FOURTH = STAGE(4, range(1, 8))


def q(rule, at, measure, x, y, **more):
    return {"rule": rule, "at": at, "measure": measure, "x": x, "y": y, "gold": 0, "hp": 0, "run": 0, **more}


# rule: questions with the same one use the same spots. gold, hp: at least so much when the shop opens. run: at least so many wins (or
# defeats, below 0) in a row. after: the spot is the board as the fight begins, the shop is over.
QUESTIONS = {
    1: q("forty gold", ["4-2"], "place", {}, {"gold": -30}, gold=40),
    2: q("stage 4 purse", STAGE(4, (1, 2, 3)), "stage", {"purse": 0}, {"purse": 34}, gold=34),
    3: q("4-2", ["4-2"], "place", {}, {"luck": "other"}),
    4: q("winning", EARLY, "fights", {"fight": 0}, {"fight": 1}, run=3, after=True),
    5: q("interest", FOURTH, "income", {"has": 50}, {"has": 60}),
    6: q("4-5", ["4-5"], "card", {"level": 8, "hold": 0}, {"level": 8, "hold": 6}),
    7: q("losing level", LEVEL, "streak", {"up": 0}, {"up": 1}, run=-2),
    8: q("stage 3 purse", STAGE(3, (1, 2, 3)), "stage", {"purse": 0}, {"purse": 19}, gold=19),
    9: q("health", ["4-2"], "place", {"hp": -20}, {}, hp=21),
    10: q("5-1", ["5-1"], "five-cost", {"level": 8}, {"level": 9}),
    11: q("winning level", LEVEL, "streak", {"up": 0}, {"up": 1}, run=2),
    12: q("4-2", ["4-2"], "place", {}, {}),
    13: q("stage 5 purse", STAGE(5, (1, 2, 3)), "stage", {"purse": 0}, {"purse": 29}, gold=29),
    14: q("interest", FOURTH, "income", {"has": 50}, {"has": 40}),
    15: q("winning level", LEVEL, "interest", {"up": 0}, {"up": 1}, run=2),
    16: q("4-2 cards", ["4-2"], "one-cost", {"level": 5}, {"level": 8}),
    17: q("losing", EARLY, "streak", {"fight": 1}, {"fight": 0}, run=-3, after=True),
}


# ---------- spots ----------

def after_(label, n):
    """The next `n` rounds that are played, monsters with them: x-4, the shared round, is in no recording and not in the simulator."""
    stage, k = map(int, label.split("-"))
    return [r for m in range(n + n // 6 + 2) for r in [f"{stage + (k + m) // 7}-{(k + m) % 7 + 1}"] if r[2:] != "4"][:n]


def start(game, at, price, question):
    """The spot of one game at round `at`, or None. As the shop opens: what the player had the round before, and the gold the shop
    opened on (as the bot is taught: what was left, plus what was spent)."""
    s = season.start_of(game, at)
    if not s or question.get("after"):
        return s and {**s, "opens": {"gold": s["round"]["gold"], "level": None}}
    n = next(n for n, r in enumerate(game["rounds"]) if r["r"] == at)
    r, before = game["rounds"][n], game["rounds"][n - 1] if n else None
    if not before or not season.real_round(before["r"]) or not season.known(before):
        return None
    if at not in after_(before["r"], 1):
        return None                                                         # a round is missing in the recording
    level, xp = season.experience(before["lvl"], before["xp"], shop.FREE_XP)
    buys = max(0, round((season.total_xp(r["lvl"], r["xp"]) - season.total_xp(level, xp)) / shop.XP_BUY))
    more = season.value(r["me"] + r["bench"], price) - season.value(before["me"] + before["bench"], price)
    gold = r["gold"] - season.win_gold(r) + shop.ROLL * r["rolls"] + shop.XP_BUY * buys + more
    return {**s, "round": {**before, "r": at, "hp0": r["hp0"], "kind": "", "won": None}, "before": before["r"],
            "opens": {"gold": max(0, gold), "level": (level, xp)}}


def fits(number, game, price):
    """The rounds of this game where the question can be asked."""
    question, out = QUESTIONS[number], []
    for at in question["at"]:
        s = start(game, at, price, question)
        if not s or s["round"]["hp0"] < question["hp"] or s["opens"]["gold"] < question["gold"]:
            continue
        run = question["run"]
        if run and s["streak"] * (1 if run > 0 else -1) < abs(run):
            continue
        if question.get("after") and not (season.fought(at) and s["round"]["kind"] == "PVP"):
            continue
        if "up" in question["x"]:
            level, xp = s["opens"]["level"]
            if level >= 10 or shop.level_price(level, xp, level + 1)[0] > s["opens"]["gold"]:
                continue
        out.append(at)
    return out


def pick(number, game, price):
    """One of them, by lot, the same for questions with the same rule. None: no spot in this game."""
    return min(fits(number, game, price), default=None,
               key=lambda at: sameluck.number("spot", QUESTIONS[number]["rule"], game["id"], at))


# ---------- the player ----------

def pays(gold, streak, label):
    """(interest, gold for the streak) the simulated game pays at the next income."""
    base = season.paid(0, 0, label)
    return season.paid(gold, 0, label) - gold - base, season.paid(0, streak, label) - base


class Arm(copybot.CopyBot):
    """The bot, with one part of its game forced at round `at`."""
    question, does, card = None, types.MappingProxyType({}), None

    def __init__(self, world, start, plan, seed):
        super().__init__(world, start, plan, seed)
        self.at, self.forcing = start["round"]["r"], False
        self.hps, self.incomes, self.shown, self.levelled, self.aside = {}, {}, collections.Counter(), 0, 0
        self.hp += self.does.get("hp", 0)
        self.opened = self.gold, self.hp
        if self.question.get("after"):
            return
        if world.hurt:
            self.gather()
        if "has" in self.does:
            self.gold = self.does["has"]
            self.incomes[self.at] = pays(self.gold, self.streak, self.at)
            self.place = STOPPED
        elif "level" in self.does:
            self.cards()
        else:
            self.open_(start)

    def open_(self, start):
        """Go through the forced shop. It opens on the gold of the recorded one, plus or minus what the question says."""
        want = max(0, start["opens"]["gold"] + self.does.get("gold", 0))
        self.opened = want, self.hp
        self.luck = copy.copy(self.luck)
        self.luck.extra = {**self.luck.extra, self.at: want - season.paid(self.gold, self.streak, self.at)}
        self.label, self.forcing = start["before"], True
        super().shop_phase(self.at)
        self.forcing, self.kept, self.first_own = False, self.gold, self.own.copy()
        self.spent = self.had - self.kept

    def cards(self):
        self.level, self.xp, self.gold = self.does["level"], 0, 0           # the gold is for the rolls: nothing can be bought
        self.away = self.gone(self.at)
        if "hold" in self.does:
            self.away[self.card] = self.does["hold"]
        for _ in range(ROLLS):
            self.one_shop(0, self.away)
        self.place = STOPPED

    # ---------- the forced shop ----------

    def buys(self, do):
        if not self.forcing:
            return super().buys(do)
        self.had = self.gold
        if "purse" in self.does:                                            # only this much is there to spend, and all of it goes
            self.aside = self.gold - min(self.gold, self.does["purse"])
            self.gold -= self.aside
            do.update(keep=0, rolls=0)
            return 0
        if "up" in self.does:
            cost = shop.level_price(self.level, self.xp, self.level + 1)[0] if self.does["up"] else 0
            if cost > self.gold:
                raise ValueError("the level cannot be paid")
            self.aside, self.levelled = cost, cost                          # kept back while the first shop is bought from
            self.gold -= cost
            return cost // shop.XP_BUY
        return super().buys(do)

    def one_shop(self, keep, gone):
        if self.forcing and self.does.get("purse") == 0:
            return
        if self.forcing and self.levelled and self.aside:
            super().one_shop(keep - self.aside, gone)
            self.gold, self.aside = self.gold + self.aside, 0
            return
        super().one_shop(keep, gone)

    def again(self, do):
        if self.forcing and "purse" in self.does:
            return self.does["purse"] > 0 and self.gold >= shop.ROLL
        return super().again(do)

    def clear(self, most):
        if not (self.forcing and self.does.get("purse") == 0):
            super().clear(most)

    def finish(self, keep):
        if self.forcing and "purse" in self.does:
            self.gold, self.aside = self.gold + self.aside, 0
        elif self.forcing and "up" in self.does:
            self.reach(keep)                                                # gold above 50 buys no experience in this round
        else:
            super().finish(keep)

    def first(self, u):
        if "level" in self.does:
            self.shown[u] += 1
        return super().first(u)

    # ---------- what is measured ----------

    def window(self):
        return span(self.question, self.at)

    def over(self, label):
        """Is the number known when round `label` opens?"""
        kind, last = self.question["measure"], self.window()[-1:]
        return STOP and bool(last) and (label > last[0] if kind in ("stage", "fights") else label >= last[0])

    def shop_phase(self, label):
        self.incomes[label] = pays(self.gold, self.streak, label)
        if self.over(label):
            self.place = STOPPED
        else:
            super().shop_phase(label)

    def after(self, chance, lost):
        if self.place is not None:                                          # stopped in the shop: this last fight belongs to nothing
            return super().after(chance, lost)
        if "fight" in self.does and self.label == self.at:
            won = season.Season.after(self, float(self.does["fight"]), lost)
        else:
            won = super().after(chance, lost)
        self.hps[self.label] = self.hp
        later = [x for x in self.w.labels if x > self.label][:1]
        if self.place is None and later and self.over(later[0]):
            self.incomes[later[0]] = pays(self.gold, self.streak, later[0])
            self.place = STOPPED
        return won


def span(question, at):
    """The rounds a number is counted over."""
    return {"stage": [x for x in [at] + after_(at, 7) if x[0] == at[0]], "fights": [at] + after_(at, 4),
            "streak": after_(at, 5), "interest": after_(at, 5)}.get(question["measure"], [])


def measure(number, arm, price=None, card=None):
    """The number of one game. None: out before the fifth income, so it does not count."""
    question = QUESTIONS[number]
    kind, rounds = question["measure"], span(question, arm.at)
    if kind == "place":
        return arm.place
    if kind == "income":
        return arm.incomes[arm.at][0]
    if kind == "card":
        return arm.shown[card]
    if kind in ("one-cost", "five-cost"):
        return sum(n for u, n in arm.shown.items() if price[u] == (1 if kind == "one-cost" else 5))
    if kind in ("stage", "fights"):                                         # out: all the health there was
        left = [hp for r, hp in sorted(arm.hps.items()) if r in rounds]
        return arm.opened[1] - max(0, left[-1]) if left else 0
    if arm.place is not None and max(arm.incomes, default="") < rounds[-1]:
        return None
    return sum(x[kind == "streak"] for r, x in arm.incomes.items() if r in rounds)


@functools.lru_cache(None)
def kind(number, side, card):
    question = QUESTIONS[number]
    return type(f"Q{number}{side}", (Arm,), {"question": question, "does": question[side], "card": card})


def play(world, starts, teacher, fight, seed, lucks, number, side, card=None):
    """One side of a question: every start once with each luck, all starts with the first luck, then with the second. `lucks`: how many,
    or which ones. Both sides get the same luck, but for the question where one has another."""
    cls, out = kind(number, side, card), []
    other = " other" if QUESTIONS[number][side].get("luck") else ""
    for n in range(lucks) if isinstance(lucks, int) else lucks:
        name = f"{seed} {n}{other}"
        if QUESTIONS[number]["measure"] in ("income", "card", "one-cost", "five-cost"):         # no game has to be played on
            out += [sameluck.player(cls)(world, s, {"teacher": teacher}, f"{name} {i}") for i, s in enumerate(starts)]
        else:
            out += sameluck.play(world, starts, teacher, fight, name, True, cls)
    return out


class Once:
    """A fight model that always gives the same answer to the same fight is asked for it once."""

    def __init__(self, fight):
        self.fight, self.known = fight, {}

    def __call__(self, asked):
        keys = [repr(x) for x in asked]
        new = {k: x for k, x in zip(keys, asked) if k not in self.known}
        if new:
            self.known.update(zip(new, self.fight(list(new.values()))))
        return [self.known[k] for k in keys]


def spread(rows, who, seed, times=2000):
    """`rows`: {spot: [Y minus X, one for each luck, None where it does not count]}. -> (mean, low, high): the average inside a spot
    first, then over spots; 90 of 100 draws of whole players lie between low and high."""
    means = collections.defaultdict(list)
    for i, row in rows.items():
        row = [x for x in row if x is not None]
        if row:
            means[who[i]].append(sum(row) / len(row))
    total = np.array([(sum(v), len(v)) for _, v in sorted(means.items())], float)
    drawn = total[np.random.default_rng(seed).integers(0, len(total), (times, len(total)))].sum(1)
    low, high = np.percentile(drawn[:, 0] / drawn[:, 1], (5, 95))
    return total[:, 0].sum() / total[:, 1].sum(), low, high
