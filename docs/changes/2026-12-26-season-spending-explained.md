# Lab season simulator: why the simulated player spends twice as much on units (nothing in the code changed)

**What:** a note only. The simulated player has no extra money. It buys units and sells them again straight away. One fix was tried and is not in the code.

**Why:** from 3-2 to 5-1 it buys units for 201 gold and real players for 99, while gold, level and health match. The extra had to come from somewhere.

**Checked:** the same count on both sides: every buy after 3-2 up to 5-1, before any sale. Older half only, 197 recorded games with every round known, the same spots played 3 times:

| Gold a game | Real | Simulated |
|---|---|---|
| Units bought | 97 | 201 |
| Units sold | 59 | 152 |
| Net into units | 48.1 | 48.6 |
| Rerolls | 54 | 59 |
| Experience | 81 | 73 |
| Bought and sold within one round | 27 | 107 |

- **The recordings miss little.** A buy stays recorded when the unit is sold in the same round. One copy in seven came without a recorded buy (loot, or a missed one), so a fair
  figure for real players is 97 to 113 gold.
- **What the simulated player buys:** first copies of units outside the plan 137 gold, more copies of those 25, planned units 38, to fill the board under 1.
- **Why it sells:** 85% of the gold sold goes because the bench is over its limit. The buying rule does not look at that limit.

**The fix tried and left out:** no buy outside the plan when the unit would be sold at once for want of bench room. The rule for keeping it was written before the run (two unused draws, 6 plays,
two starts, two plans). Buying fell to at most 124 gold, the plan was owned a little more often (58% at 5-1 from similar games, before 56 to 57%), and level, health and board value stayed
the same. But gold at 5-7 missed its judged limit in two of eight comparisons (12.2 and 12.4 below real players, limit 12.2), and without the fix in none. So it is out.

**Limits:** without the fix that gap is 11.8 on both draws, so it was already close: from 5-6 on the simulated player holds less gold than real ones, with or without the fix. That is not
explained yet. Selling pays back nearly the full price, so the extra buying costs little gold. It does mean that the simulator's count of units bought says nothing about real games.
The later half was not used, nor any game from 26 December.
