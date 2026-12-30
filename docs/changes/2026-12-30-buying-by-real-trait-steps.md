# The simulator's bot can buy by real trait steps and roll as often as the player it copies

**What:** a new switch, `plan`, in `lab/tftlab/planboard.py`. With it, the bot looks at every shop for the best board it could field and pay
from the units it owns and the units on offer. A trait counts only at its real steps, no longer a bit for each extra unit. A step one unit
short counts by the chance to still see that unit. It rolls up to the number of rolls it copies, at most 10 gold below the
gold that player kept. A level it has already decided to buy counts for the places only if its gold is still there after the shop.

**Why:** in the same spot its boards make fewer trait steps than real players' boards, and it rolls less often than they do.

**Same as before:** the switch is off by default. Points for units and stars, experience, and the copied plan are unchanged. This is a piece
of the simulator, not a new version of the bot, and it goes into no card or advice.

**Checked:** 41 tests on made-up cases; with the switch forced off, most of them fail. Switched off, 3,444 games are the same as the kept
version 5 to the last digit. Switched on, 216 games from real starts ran through: no gold below zero after the start, no more units than
places, no roll beyond the rules. Nothing about how those games went was looked at. On made-up
cases units take the gold of a level less often than today (393 against 490 of 2,467 shops with little gold to keep).

**Limits:** with more than fifty thousand possible boards in one shop it tries exchanges of one or two units instead of looking at every board. It
refuses a trait that has points in the fight model but no known steps. It can't be used together with the units to unlock.

**Not in it:** positions, augments, encounters. Not yet compared with real players; whether the bot plays better is not known. Simulator,
not proven.
