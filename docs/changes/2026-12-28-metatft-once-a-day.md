# MetaTFT: one list and one round of statistics per UTC day

**Why.** The standing limit for MetaTFT is one fetch a day at most. The list of recorded games and the statistics ran
every 12 hours, so twice a day. One round is about 930 requests (303 for the list, about 520 recordings, 104 for the
statistics on 28 December); two would have been far too many.

**What.**
- `tftcoach/day.py` is added: it says when each job has its turn, from the lasting record. It asks nothing itself.
- The list runs once per UTC day. A list that was cut short counts as that day's; what it missed comes the next day.
  Only a list that got no answer at all is tried again, an hour later.
- Order within a day: list, then recordings, then statistics (`collect`'s rank files and `jobs.global_stats`). If a day is
  cut, the statistics go without. If the recordings never start, the statistics stop waiting at 20:00 UTC.
- The statistics run once per UTC day. After an error they are tried again after an hour, as before.
- 5 January: that day's only list starts after 13:00 UTC, and recordings and statistics wait for it all day. A list that
  began on the 4th and ended on the 5th does not count as that one.
- `lab/tftlab/daily.py`: a list counts for the day it started, not the day it ended.
- By hand, `challengers --max-age-hours N` still goes by age, and `--force` on the statistics still skips the turn. The
  gate (terms, stops, end date) applies to both.

tactics.tools, TFTAcademy and Riot keep their own times; they are not MetaTFT.

**One list a day against two.** Only a player's 15 newest recordings are taken. Counted in the stored games: over the
three whole days between lists so far, 6 to 8 players recorded more than 15 games in a day, and one list would have left out
24 of 384, 27 of 433 and 28 of 444 games (about 6 in 100). Two lists a day left out 15 games in all.

**Checked.** Tests with a made-up site and made-up times: a whole day of ticks, midday, a cut list, and 4 to 6 January. On the real
data of 28 December: nothing more may run before midnight UTC, and the first job after it is the list.

**Not in here.** `challengers.py` still says 12 hours in its own text and in a line on the page of the challengers. It is
not changed while a judged run needs it as it is; the auto-refresh no longer uses that number.
