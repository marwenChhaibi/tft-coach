# The review after a game: the rule, and what was done

**What.** The page of a finished recorded game has a new card with three kinds of line: augments, encounter, positioning.
Each line gives the rule, what it asks, its label, whether it was checked in games, and what the recording shows.

- Augments and the encounter come only from the tap after the game. Without a tap those two parts say so.
- Positioning comes from the player's own cells in the recording. Rival cells are not used.
- The rules are read from `data/rules.md`, a copy of the team's rules table that the refresh script makes. It is not in the
  repository, and file names never reach the screen.
- `GET /api/games/{id}/review` serves it, on this PC only. While a game runs it returns no line.
- The AI debrief is unchanged.

**Why.** Augments, positioning and encounters are never left out of the plan. This is the place where a rule and a real game
meet.

**What it does not do.** It gives no grade and no win rate. A match does not explain a win, and a miss does not explain a
loss. The card says "Not yet seen on a real game" until a tapped game exists.

- "No rule written." The name has no row in the rules table.
- "Not seen." The recording lacks what the question needs (cells are only in the MetaTFT recordings).
- "Only you know." The question is about a choice the recorder cannot see.
- "Not worked out by the app." The answer may be in the recording, but the app has no count for it yet. Many questions about
  items, stars and single units are still in this group, and so are clone cells.

Main carry and main tank mean the unit of that kind with the most items; if two are equal the line says it is not clear.

Also: the folded sections of the pre-game page had a style rule that matched nothing. Fixed.

**Checked.** Unit tests with made-up games and rules. On 80 recorded Set 19 games with made-up taps, kept in a temporary
folder, every request answered, and one older game shows all three kinds of line. No real tapped game exists yet.
