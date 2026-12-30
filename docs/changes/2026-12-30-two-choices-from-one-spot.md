# Two choices from one spot, played against each other

**What.** Adds `lab/tftlab/arms.py` with `lab/tests/test_arms.py`. It plays the seventeen known-answer questions for the simulator:
from one spot, side X does one thing and side Y another, then the bot plays both games on with the same luck.

- `QUESTIONS` holds the seventeen questions: which spots fit, what each side is made to do, what is measured.
- `fits` and `pick` find the spots in a recorded game; one spot a game, drawn by lot.
- `play` plays one side, `measure` gives its number, `spread` gives the average of Y minus X with its range, whole players redrawn.
- `Once` asks a fight model that always repeats itself only once for the same fight.
- A game stops once its number is known. A test checks that this changes no number.

**Why.** Before the simulator is asked which choice is better, it has to give the right answer to questions whose answer is known.

**What did not change.** The bot, the simulated game and the shared-luck code were not edited. The forced part lives in a class of its
own, so a game without it plays as before.

**Limits.** Simulator, not proven. Fight augments, positions and encounters are not in it. The shared round (x-4) is in no recording and
not in the simulator, so "the next five rounds" are the next five that are played. Units to unlock and whole lobbies are refused by the
shared-luck code.

**Checked.** 24 tests on made-up games. On recorded games only the spots were counted, and only questions 3 and 12 were played.
