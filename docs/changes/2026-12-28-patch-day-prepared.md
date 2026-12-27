# Patch day prepared; an unknown patch no longer hides the habit count

**What**
- `scripts/new_patch.py` puts a confirmed patch date in `lab/tftlab/patches.py` and `backend/app/periods.py` in one go. Patch, date, next date and source are typed by the person who read Riot's page; there is no default. Without `--write` it only shows the change. It refuses dates out of order, a period that is already there and a source that is not an https address.
- The plan and the habit count (`/api/card/plan`, `/api/card/progress`) stay on when a patch is out whose date is not entered. They use the last known period and the name under the answer ends in "patch not confirmed".
- `/api/two-habits` counts such a game like the others and says how many there are (`patch_not_confirmed`); Home shows the sentence only when there is one.

**Why**
- From 5 January, 13:00 UTC, every answer would have gone "off" until somebody edited two files by hand.
- Changing the two tables is not done now: no date is confirmed, and `patches.py` is one of the files whose fingerprint the frozen tests check. Use `--write` once those tests are judged.

**Unchanged on purpose**
- The last-game answer stays off for a game whose patch is not sure.
- A game on the day of the patch itself is labelled "played around the change": the hour differs per server. Sure labels start at 09:00 UTC the next day.
- If the patch changes a fixed number in the habit rule (free XP, XP price, income, interest), the rule must be changed too; this script does not do that.

Later the same day: the comment above `NEXT` in `backend/app/periods.py` now says that 6 January is an estimate, not a
known date.
