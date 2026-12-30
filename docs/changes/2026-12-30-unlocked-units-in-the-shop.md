# The shop calculator knows units you must unlock

**What.** `lab/tftlab/shop.py` can now say the chance to find a unit you unlocked, as a range:

    python -m tftlab.shop --level 8 --gold 50 --cost 4 --need 3 --players 2 --others 1 [--own 0] [--fresh]

`--players` is how many players unlocked it, you included; `--others` the copies the rest of them hold; `--fresh` means its
sure copy is still to come. The rules are Riot's, from the 19.1 patch notes. 19.2 changes them only for Double Up.

| Rule | In the calculator |
|---|---|
| As many copies as others of its cost (above 5 gold: 9), shared by those who unlocked it | yes |
| Sure in the far right place of the next shop | yes, with `--fresh`, for rolling now |
| Seen less and less while you own none, down to 20% | low end 20%, high end 100%, from the first roll |
| Back to normal once bought | yes |
| Cost 4 and up, unlocked by few: rarer once you hold 3 | only "at most", and the chance of the third copy |
| Normal again when four players have it | yes |

**Not known, and said so in the output.** How fast it fades. How much rarer it gets after three copies. Whether it takes room
from the others of its cost: the low end says yes, the high end no. Riot says "a small number of players" and four for normal;
one to three is read as few. Units above 5 gold are given the odds of a 5-cost, which Riot does not say. Other units you
unlocked at the same cost are not counted. One unlocked unit at a time.

**Example.** Level 8, 50 gold, three copies of a 4-cost: 29% for a regular unit. Unlocked by you alone and not owned yet: 9 to 32%.

**Why.** The calculator only knew regular units, and many boards are built on units that must be unlocked.

**The simulated games do not treat these units correctly.** `season.py` puts the locked units of its plan in the shop from the
start; `copybot.py` puts one in once enough similar recorded players had it. In both:

- the condition is never checked or paid;
- there is no sure copy, no fading and nothing rarer after three copies;
- the unit always takes room from the others of its cost, which is an open question.

Copies on other boards do count. Nothing was changed there. It is a new known fault to name beside whole-game results:
"units you must unlock come without their condition and without Riot's shop rules, effect not measured".

**Checked.** Nine new tests, written first and seen failing; the range is also worked out shop by shop in them. Regular units:
6,424 cases give the same answer as before, to the last digit. Real shops, 565 open games of 30 players: when locked units showed
up for the first time in a game, they filled the far right places in 1,949 of 1,950 shops. Later sightings were in the far right
place 19 times in 100, about what chance gives (20). How often they came was not counted. Augments, encounters and positions are
not in it.
