# Who holds the item: outcome

**What:** the frozen test of `docs/tests/who-holds-the-item.md` ran once. **Fail: four of five parts hold, the chances do not. The table stays.**

| Part | Needed | Result | Holds |
|---|---|---|---|
| Error below the table's | 5% | 28.8% (0.8086 against 1.1359) | yes |
| 95% range of the gain | above zero | 27.2% to 30.4% | yes |
| Likeliest unit is the holder | at least the table's 56.5% | 70.8% (a blind pick is right 16.2%) | yes |
| Without the five busiest players | above zero | 27.7% | yes |
| Chances hold in every band of 100 units or more | within 10 points | 70 to 80%: 13.9 points off; 80 to 90%: 10.7 points off | **no** |

Not judged: a small model with only stars, cost and the "how often" numbers is 5.9% (4.3% to 7.5%) better than the table, and the full one 24.4% (23.2% to 25.5%) better than the small one. With nothing of the asked round known, the gain over its own table is 32.0% (30.3% to 33.6%), and it is right in 69.3% of its 9,011 spots; the main model is right in 71.1% of the same ones.

**Why:** a test counts only if its outcome is written down, pass or fail.

**Checked:** page, code and spots were the frozen ones. One run, no second one, nothing tuned. All ten bands have 100 units or more, so all were judged.

**Limits:** the model is too sure from 50% up. The result is about the board at the end of the round, not the moment of the build. How much of the gain comes from units that already wear items cannot be told: the full model has 14 more inputs than the small one, and only some are about worn items. No new score was added for it. The games were used before.
