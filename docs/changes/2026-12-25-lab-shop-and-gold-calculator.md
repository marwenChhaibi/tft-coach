# Lab: shop and gold calculator

**What:** `lab/tftlab/shop.py` works out how likely it is to find the copies you want with the gold you have. It compares rolling now, buying a level
first, and saving for a few rounds. It is exact for one unit and plays out many rolldowns for several. It counts shop odds, the shared pool,
interest, streaks and experience. `lab/tftlab/shop_check.py` compares it with recorded challenger games.

Run it in the lab container as the module `tftlab.shop`, for example with `--level 7 --xp 0 --gold 100 --cost 4 --need 2 --own 1`.

**Why:** this is the first part of the roll-or-level simulator. "Level 7 by 3-7" means little without the gold behind it.

**Checked:** 23 tests in Docker, and 885 open challenger games of 19.2b.
- The shop odds match at every level from 3 to 10 (about 150 thousand slots in rolled shops). Sources disagreed on level 7: the games say 16/30/43/10/1.
- Units you already hold should come less often. Measured on the older half of the games and checked on the later half: 9,198 expected, 9,268 seen.
  Two or more in one shop: 315 expected, 334 seen.
- Streak gold also differed between sources. The games say +1 from two in a row, +2 at five, +3 from six.
- In 1,134 rounds where nothing was bought, sold or rolled, the income was exact in 45%, higher in 52% and lower in 2%. Exact is the most common
  answer. More gold is expected: loot, traits and augments are not counted.

**Limits:**
- Shops and gold only. It does not know fights, health or places, so it never says which plan is better.
- It assumes an average lobby. Copies you see on other boards can be given with `--others`; it does not guess them.
- Only units that are always in the shop. Units you must unlock are left out, and so are free shops, which show them more often.
- 5-costs are the least certain: 549 expected, 517 seen, within chance.
- A losing streak of exactly four is unclear: the games show +1 and +2 about equally often. It counts +1.
- The numbers are for patch 19.2. A test fails when a new patch is entered, until someone checks them again.
