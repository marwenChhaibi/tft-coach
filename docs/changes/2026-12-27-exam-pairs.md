# Pairs of similar spots for the exam

**What:** a new module `lab/tftlab/pairs.py`. It pairs two spots of two players that match in round, level, experience and gold,
and sorts the pairs by how many of six other facts are clearly different: none, one or two.

**Why:** the bot's exam asks whether its answer changes when one fact changes. We had to know if the older games hold enough such pairs.

**Result on the 993 older games:** 2363 pairs, each spot used once: 240 with no clear difference, 1822 with one, 301 with two.
(The first version gave 2595. The lines for streak, pairs held, loose components and reroll games were made clearer the same day.)
Enough to ask who chose what. Probably not enough to judge which fact matters: only effects of about 20 points could be shown.

**Checked:** 8 tests on made-up spots. One changes the round itself and the final place and gets the same spot back.
No choice, no final place and no newer game was read for the count.

**Limits:** rounds whose choice turns out to be unsure are still in the count, so some pairs will drop out later.
"Alike" allows small differences, such as one two-star unit.
