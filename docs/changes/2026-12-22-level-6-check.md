# Level 6 at 3-2, and games wrongly read as reroll

**What:**
- The card "What you could have done better" and the mistakes table now also check level 6 at 3-2.
- A game is no longer read as a reroll comp when a 4 or 5-cost unit holds as many items as the cheap one and the cheap
  one never got to 3 stars. Those games had all level checks switched off.
- One new rule in Improve, Levels & gold: do not sit on gold in stages 2 and 3.

**Why:** a lost Pentakill game showed "no clear mistake" although 50 gold was kept through four stage-3 losses in a row at levels 4
to 6. In the challenger recordings, 84% are level 6 at 3-2; they place 3.65 when they are and 4.40 when they are not.

**Checked:** Python, API and frontend tests in Docker, and the card on that game.

**Not changed:** level 7, level 8, gold and pairs checks. The challenger comparison still picks the carry by items only,
because their recordings are kept without the full boards.
