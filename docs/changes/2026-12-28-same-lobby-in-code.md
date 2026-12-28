# Same lobby: the rule is now in the gate 2 replay and the comp leads

**What:** a new module, `lab/tftlab/lobbies.py`. Two recordings are the same lobby when they ended at most 25 minutes apart and have at least six player
names in common, or when both hold the same fight and ended at most an hour apart. The link goes on through a third recording.

- **Gate 2 replay** (`judge.py`): the replay's fight model no longer learns from a recording that a judging player made, one of the same lobby, one
  without names that ended within an hour of one, or one that ended within 25 minutes of a judged game without names.
- **Comp leads** (`leads.py`, `comp.gap`): the error is the largest of three: each player, each game, each lobby counted once. `gap` without lobbies
  gives the same numbers as before, so other questions asked with `comp.py` do not change.

**Why:** the old rule saw only shared fights and missed most recordings of one lobby. The replay's model could learn from a lobby it was judged on, and
the leads' error could come out too small. The rule was written down on the same day, before any lead was judged.

**Checked:** new tests on made-up recordings, and the full lab suite. On the real open games:

| | Before | Now |
|---|---|---|
| Games the replay's model may learn from | 590 | 467 |
| Their fights | 5,233 | 4,149 |
| Pairs of recordings in one lobby, 1,137 open games | 61 | 156 |

The check of the rule had counted 470 games and 4,183 fights. It measured the hour from the judged games only. The approved wording measures it from
every recording a judging player made, which removes 3 more games. The code follows the wording.

**Limits:**
- Nothing was opened, judged or replayed. Whether any lead or the replay comes out differently is not known.
- A recording with fewer than six names can only be matched by a shared fight. 74 of the 1,137 open games have no names at all.
- Names are read from the raw recordings, only to compare them. They are never printed or stored.
- The frozen tests (rules 2, 4 and 5, the pooled page, the ruler) keep their own lobby rule.
- A gate 2 announcement made before this change no longer matches the code. A new one is needed for the next run.
- Augments, positioning and encounters play no part in deciding what one lobby is, and neither test sees them.
