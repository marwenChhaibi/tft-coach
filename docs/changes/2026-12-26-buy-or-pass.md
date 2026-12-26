# Buy or pass: the test page and its code

**What:** a test page (`docs/tests/buy-or-pass.md`) and `lab/tftlab/offers.py`: for each unit a shop offers, does a small model say the chance that a challenger buys it
better than the part bought at the same stage, unit cost and copies held? Buying only; selling is left out.

**Why:** step A3 of the roadmap, after the choice (level, roll, both, save) and the number of rolls.

**Checked:** 20 new tests on made-up shops: a shop's own buys, later shops, the end of the round, the player and the place never move an input; ranges redraw whole players;
each part of the pass mark can fail alone; the freeze and the run refuse changed code, page or offers, and a second run. On the real recordings only counts were made,
and one timing run with made-up answers.

**Limits:** not frozen and not run; no score exists on real answers. Sales, the order inside a shop and the moment experience was bought are in no record.
Older games only, so a pass would be a trial. It says what is usual, not what is better.
