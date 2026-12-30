# When the fight model may rank two bots

**What:** `lab/tftlab/steps.py` can now say whether two bots may be ranked with a fight model. For each stage (early, middle, late) it takes
the difference in average trait steps between the two bots' boards, times what the model gets wrong for one step, as win chance in an even
fight. More than 1 point in any stage, or a stage without a common round, reads "no ranking". `ranking_lines` makes the print, `keeping`
keeps a player's boards while it plays, `boards` lists them.

**Why:** on opened real fights the model gives trait steps too little early and slightly too much late. Two bots with different numbers of
steps would be ranked partly by that error.

**Details:** rounds are compared one by one, so a bot that lives longer does not look as if it had more steps. The errors per step are those
of the opened fights, one set for the 20-battle mix and one for the quick model, until the untouched fights are judged.

**Not automatic:** a comparison has to call it. The bot, the fight models and the game loop are unchanged.

**Checked:** nine tests on made-up boards, red first. On two earlier results, the bot beside real boards, it reads "no ranking" in both.

**Not in it:** positions, fight augments, encounters. Simulator, not proven.
