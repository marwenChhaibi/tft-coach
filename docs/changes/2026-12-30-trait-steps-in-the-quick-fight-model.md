# Trait steps in the quick fight model (switch, off)

**What:** `lab/tftlab/steps.py`, a copy beside the quick fight model ("version 2"). It gives points for each step of a shared trait a
board has reached, plus one term for the number of steps, so that a step seldom seen borrows from the others. It also counts steps, and
says how many of the bot's boards have fewer steps than the boards the fight model was tested on (`below`).

**Why:** version 2 gives points for each extra unit of a trait. The game pays only at the steps.

**Off:** it is used only when given by hand, `Fights(folder, data, recipe=...)`. Version 2, the fight engine and the weights of the mix are
unchanged.

**Checked:** eight tests on made-up boards, red first. On 4,204 opened real fights the mix with this copy says nearly the same as the mix
without it: 2.8 points apart on average where the boards are 2 or more steps apart. The mark asked for 5 before comparing them with
results, so the copy was not judged and is not used. The mix as it was passed the mark for its trait error on the same fights, all stages
together. By stage, shown only, it gives trait steps too little early and a little too much late.

**Not in it:** positions (usual cells), fight augments, encounters. Simulator, not proven.
