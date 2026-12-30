# Units behind a condition come when the condition is met

**What.** Third switch in `lab/tftlab/repairs.py`, `keys`, off by default. The condition of a unit is checked on the recorded and played rounds. Its first
copy comes in the far right place of the next shop. Copies left in the shop fade to a fifth and come back with a buy. Only players who opened
the unit draw from its copies. `room` and `faded` choose between the two points Riot leaves open.

**Why.** The full game let such a unit in when the plan wanted it or similar players had it, without its condition. It also guessed which
units are ordinary from how often they are played, and had 14 of them on the wrong side.

**Checked.** Tests first, red without the repair. Marks written before the one run, 3,444 games of copy bot version 5, in each of four versions:
- off, every game equals the stored ones to the last digit;
- on, about 11 thousand first copies, none before its condition, all far right in the next shop;
- on recorded boards of players left out of the counting, 4.5% fewer openings than recorded (15% allowed);
- no line of the panel clearly worse. The average place is 3.97 to 4.07 (4.03 before), no clear difference.

Whether the unit takes room from its cost or comes on top makes no difference that matters here: 0.05 and 0.06 places.

**Limits.** The bot does not work towards a condition, so its boards hold about a third of the locked units real ones do. Hidden parts of a
condition open at a recorded rate. Not in it: components, rarer fourth copies, augments, positions; encounters only as Cheaper Levels in the
recorded games. Not yet checked by a second person. Simulator, not proven. No bot changed.
