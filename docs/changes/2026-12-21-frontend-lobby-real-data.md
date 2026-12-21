# Frontend: Lobby checked on real data (backend 83910d9)

**What**
- The Lobby page, Game page lobby section and Meta chips now read the live Round 4 API correctly, checked against sets 18, 19 and all.
- Copy: "at your rank" became "in your lobbies" / "of the other boards". `play_rate` is the share of the other players' boards in his games, not a rank-wide number.
- A comp with no challenger or Diamond+ numbers shows "High rank: No data". When no comp in a set has such numbers (set 18 today), the Open card explains why it is empty.
- Contest chart: when `contest.rule.text` is null (fewer than 5 games per group), it shows "No rule yet" with his game counts for the selected stage.
- Who beats you:
  - A new first table, "Every board above yours", reads `beat_you.stages[st].above_you` against `.you`.
  - Per-comp stages with 0 games or only nulls are dropped, so there are no more "— vs 7" rows.
  - The first comp that has boards opens by default.
- Game page: the timeline shows key rounds (2-1, 3-2, 4-1, 4-5, 5-1 and the last round), with an "All N rounds" button. The backend sends every round from 1-2 on, which was too long.

**Why**
The backend's real shape differed from the draft in a few places: null rules with counts, empty stages, no strength data in set 18, and a play rate that is lobby-based rather than rank-based. The screen showed misleading copy and empty rows until it handled them.

**Checked**
- Docker typecheck is clean and vitest passes 63/63.
- Web was rebuilt with `--no-deps`.
- Browser pane, all on live data:
  - /lobby for sets 18, 19 and all, desktop and 375px wide;
  - /games/EUW1_7984585755 (8th place, 22 rounds, toggle works);
  - /games/EUW1_7984252071 (won, compared with 2nd);
  - /meta?set=19 chips.

**Not changed**
On set 19, Kaisa is in both `open_comps` and `crowded_comps`. That comes from the backend lists; the frontend shows what it gets.
