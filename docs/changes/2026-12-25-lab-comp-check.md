# Lab: does a comp work? Asked of real games

**What:** `lab/tftlab/comp.py` takes the units you hold at a round and answers from recorded challenger games: works better than average, works worse,
no real difference, or can't say yet. It adds how sure it is and how many games would settle it. Run it in the lab container as the module
`tftlab.comp`, for example with `ask --hold Jax,Seraphine --at 5-1`. `grade --at 5-1` shows how well its own ranges held.

**How:** it counts everyone who held the units at that round, also those who then failed. It compares them with other players of the same patch, after
allowing for health, gold, level and experience one round earlier, and for how good each player is. Small numbers of games pull the answer towards "no
difference". A fight simulator can add its forecast later, with only the weight it earns.

**Why:** a win rate sorted by the final board flatters every comp, because it leaves out the people for whom it did not come together.

**Checked:** 18 tests in Docker, with made-up games where the right answer is known, and 951 open challenger games of 19.2b. The check was fitted on some
players and compared with how the others did, 12 times per round. Skill, where 0% is no better than saying all units are equal and 100% is perfect:

| Round | Skill |
|---|---|
| 3-2 | 1% |
| 4-2 | 7% |
| 5-1 | 74% |

- So what you hold at 3-2 or 4-2 hardly tells how you finish, with the games we have. Where the skill is zero or less, "works" is never said, only "a lead".
- The 80% ranges first held only 74 to 79% of the time, so they were made 1.2 times wider. They now hold 79 to 86%.
- First answers: Jax with Seraphine held at 5-1 works better than average (75 games by 31 players, 0.17 to 0.73 places better). At 3-2 it can't say yet.
  Draven with Kai'Sa can't be said yet at 4-2 or 5-1.

**Limits:**
- "Works" means that players who hold these units finish better. It does not prove that the units are the reason.
- By 5-1 a board is nearly finished, so part of the skill there is seeing who already did well. It does not say how to get there.
- The Jax and Seraphine pair was picked after looking at these same games. Games from 26 December on have to confirm it.
- No simulator is connected yet, so the weight of the simulator is 0.
- Items, augments and positions are not counted.
