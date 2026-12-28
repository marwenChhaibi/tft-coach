# At most 1000 MetaTFT requests a day

**Why:** since the 200-games limit was removed, no count stopped a faulty job from asking MetaTFT all day.

**What**
- `tftcoach/gate.py`: at most 1000 requests per UTC day, all jobs together, counted from `data/requests/YYYY-MM-DD.jsonl`.
  Retries and failed requests count. At the limit, jobs stop, keep what they have, log the reason, and may ask again the
  next day. There is no lasting stop.
- If the day's log can't be read or written, nothing is asked. Before, a log that could not be written was ignored.
- `fights fetch` started by hand did not go through the gate: no go needed, nothing logged. Now it does.
- A run that our own gate ends is recorded as "stopped" or with the reason, no longer as "refused" by MetaTFT. A game
  that was not asked for is not recorded as failed.

**Not changed:** one request at a time, 3 s apart, the newest 15 games per player, the stop on refusals, once a day.

**Good to know:** two jobs asking in the same moment can end one above the limit. A download cut by the limit is not
"complete", so step 2 of the same-spot rules waits for the next finished one.

**Checked:** tests with a fake site only; no download was started.

Also: `challengers.py` and its page no longer say "every 12 h"; the list runs once a day.
