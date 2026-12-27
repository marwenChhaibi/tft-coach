# Two exam papers, split by a fixed code

**What:** a new module `lab/tftlab/papers.py`. It puts each newer challenger game in paper A or paper B, from the id of its recording only.
With fewer than 2000 usable games there is one paper.

**Why:** the bot's exam needs a second, closed set of games for a later version. The split is fixed before any of these games is opened for the exam,
so nobody can choose it after seeing a result.

**Checked:** 6 tests on made-up ids: about half each, every game once, a game never moves when more games arrive. Names test green.
On the ids of the 993 older games it gives 471 and 522. No newer game was read.

**Limits:** paper B is closed to the bot, not untouched: the rule tests, the leads and the fight test use the same games.
Two recordings of one lobby can fall in different papers; the one in B is then left out when the lists are made. That step is not written yet.
