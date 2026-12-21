# Frontend: Lobby screen, game lobby, open/crowded chips (Round 4)

## What

- **Lobby screen** (`/lobby`, in the nav after Meta):
  - "Open in your lobbies" and "Crowded in your lobbies" cards. Each comp shows its carry, the challenger avg place, how many players at his rank play it, and his own result.
  - "When others play your carry": a paired-dot chart on one 1–8 track. It shows his avg place with no one else / 1 other / 2+ others on his carry, next to the lobby baseline. It has a legend, tooltips and a table view. The learned rule appears under it only when the API sends one.
  - "Who beats you": comps that finished above him. Each opens a table comparing the winner's board with his at 3-2 / 4-1 / 4-5 (level, 2-stars, board cost). ▾ marks where his was lower.
  - "Strong and open": a scatter of lobby play rate against challenger avg place, with median guides. Bottom-left is strong and open. Open comps are c1 and crowded c2; open and bottom-left points are labelled. It has a legend, tooltips and a table view.
- **Game page**: a Lobby section. It lists the 8 players by place, with carry, level and units with items, and a "contested you" badge. Below them is the winner's board against his by round. It shows a note when he won, and "No lobby data" on a 404 or an empty list.
- **Meta comp cards**: an "Open at your rank" / "Crowded at your rank" chip, read from `/api/lobby`. The Meta screen still works when that call fails.
- `api/lobby.ts` normalizes both endpoints:
  - shares or percents;
  - key lists or full rows for open/crowded;
  - a timeline given as rounds or as winner/you lists;
  - a few field aliases.
- New `charts/Scatter.tsx` and `PairDots`. The mocks serve both endpoints.

## Why

Round 4 of the lead's brief asked for this. It shows Marwen what the other 7 players in his games played, so he can pick comps that are strong but not contested at his rank and see what the winners did better.

## Checks

- Typecheck is clean and vitest passes 56/56 in Docker.
- Checked in the browser in mock mode on desktop and at 375px, with no horizontal overflow.
- Not yet checked on real data: the backend's `/api/lobby` was not committed when this landed.
