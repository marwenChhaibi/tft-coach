# Three simple plans to look for mistakes in the simulator

**What:** `lab/tftlab/plans.py` holds three plans that follow a table for experience and rolls: levels on time, reroll, saves for 8.
Everything else they leave to the copy bot. `lab/judging/simple.py` plays them against copy bots, two seats each, on one pool.

**Why:** A plan this simple should not beat bots that copy strong players by much. If one does, the copy bot is weak or the simulator pays for
something the game does not (roadmap step 23). The plans are not advice.

**Checked:** Made-up games test every level, every floor for rolls, the unit the reroll plan picks, and whole lobbies played
twice with the same result. On real starts, 100 lobbies showed that the plans keep to their rules; places were not read.

**Limits:** Simulator, not proven. Not judged yet. Augments are only extra gold, positions are the usual cells, encounters are missing.
"Saves for 8" is close to "levels on time" from 3-3 on, because gold above 50 goes into experience.
