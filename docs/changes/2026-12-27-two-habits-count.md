# The two habits are counted after each ranked game (27 Dec 2026)

**What**
- `backend/app/two_habits.py` and `GET /api/two-habits`: level on time and items built, over the first 20 recorded ranked
  games after the fixed start of the improvement plan. Level on time is `app/habit.py`, unchanged. The item count and the
  choice of games are the rules of the hand count, moved into the app.
- Home has a small block "Your two habits": games out of 20, each habit against its target (80% and 60%), and the moments
  missed in the last game.
- A game or a round without a recording is shown as "not counted" with the reason, never as zero. Nothing counted yet
  shows a dash, not 0%.
- A verdict appears only after the 20th game. Level 8 skips at 4-2 after a real roll at 7 still count as missed; the block
  says so when they alone keep the number under its target.

**Why:** somebody had to count the two habits by hand after each game.

**How a new game gets in:** the recorder writes a game once it is finished, and the API looks for new files every 30 s and
loads them. Two real games were in 48 s and 73 s after their end. A game that is still running is never loaded. An open page
does not refresh by itself: open or reload Home after the game.

**Checked on real games:** the older open games give exactly the hand count, 57 of 97 levels and 24 of 126 item fights.

**Known**
- It needs the API container running and the MetaTFT recorder on. A game without a recording can only be named after a Riot
  sync with a valid key; until then it does not show at all.
- A component kept on purpose cannot be told apart and counts as loose.
