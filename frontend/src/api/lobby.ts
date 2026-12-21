// Maps /api/lobby and /api/games/{id}/lobby onto types.ts. Field names follow the Round 4 draft
// (frontend → backend, 21 Dec); common aliases are accepted so the backend's final names need no rework.
import type { BeatenBy, BoardSnap, ContestRow, GameLobby, Lobby, LobbyComp, LobbyPlayer, MetaStats, SnapRound } from "./types";
import { unitOf } from "./meta";

type Loose = Record<string, any>;

const num = (x: unknown): number | null => (typeof x === "number" && Number.isFinite(x) ? x : null);
const share = (x: unknown): number | null => { const n = num(x); return n != null && n > 1 ? n / 100 : n; };
const first = (o: Loose, ...keys: string[]) => keys.map((k) => o?.[k]).find((v) => v !== undefined);

const stats = (x: Loose | null | undefined): MetaStats | null =>
  x && typeof x.games === "number" ? { games: x.games, avg_place: num(x.avg_place), top4_rate: share(x.top4_rate) } : null;

export function lobbyComp(c: Loose): LobbyComp {
  const carry = unitOf(c.carry, c.carry_name, c.carry_icon);
  const status = first(c, "status", "verdict");
  return {
    key: c.key ?? c.comp ?? carry.id,
    name: c.name ?? c.comp_name ?? carry.name,
    carry,
    traits: c.traits ?? c.trait_list ?? [],
    lobby_games: num(first(c, "lobby_games", "players", "games")) ?? 0,
    lobby_play_rate: share(first(c, "lobby_play_rate", "play_rate")),
    lobby_avg_place: num(first(c, "lobby_avg_place", "avg_place")),
    challenger_avg_place: num(first(c, "challenger_avg_place", "challenger_avg")) ?? num(c.challenger?.avg_place),
    challenger_games: num(c.challenger_games) ?? num(c.challenger?.games),
    yours: stats(c.yours),
    status: status === "open" || status === "crowded" ? status : null,
  };
}

const snap = (x: Loose | null | undefined): BoardSnap | null =>
  x ? { level: num(x.level), two_stars: num(first(x, "two_stars", "twos", "two_star_units")), board_cost: num(first(x, "board_cost", "cost", "board_value")) } : null;

const snapRound = (r: Loose): SnapRound => ({ round: String(r.round), winner: snap(r.winner), you: snap(first(r, "you", "yours")) });

/** A comp given as a key ("TFT19_Jinx") is looked up in the full list. */
function resolve(x: Loose | string, all: LobbyComp[]): LobbyComp {
  if (typeof x === "string") return all.find((c) => c.key === x || c.carry.id === x) ?? lobbyComp({ key: x, carry: x });
  return lobbyComp(x);
}

export function normalizeLobby(raw: Loose): Lobby {
  const comps: LobbyComp[] = (raw.comps ?? []).map(lobbyComp);
  const pick = (list: unknown, status: "open" | "crowded") =>
    Array.isArray(list) ? list.map((x) => ({ ...resolve(x, comps), status })) : comps.filter((c) => c.status === status);
  const contest: ContestRow[] = (raw.contest ?? raw.contested ?? []).map((r: Loose) => ({
    contested: Math.min(2, num(first(r, "contested", "others", "n")) ?? 0),
    games: num(r.games) ?? 0,
    avg_place: num(r.avg_place),
    baseline_avg_place: num(first(r, "baseline_avg_place", "baseline", "lobby_avg_place")),
  }));
  const beaten: BeatenBy[] = (raw.beaten_by ?? raw.who_beats_you ?? []).map((b: Loose) => ({
    comp: resolve(b.comp ?? b, comps),
    times: num(first(b, "times", "games_above", "count")) ?? 0,
    avg_place: num(b.avg_place),
    rounds: (b.rounds ?? b.compare ?? []).map(snapRound),
  }));
  const open = pick(raw.open, "open");
  const crowded = pick(raw.crowded, "crowded");
  // Lists given as keys mark the full comp rows too, so the scatter and the Meta chip agree with the cards.
  for (const c of comps) {
    if (c.status) continue;
    c.status = open.some((o) => o.key === c.key) ? "open" : crowded.some((o) => o.key === c.key) ? "crowded" : null;
  }
  return {
    games: num(raw.games) ?? 0,
    contest: contest.sort((a, b) => a.contested - b.contested),
    rule: typeof raw.rule === "string" && raw.rule.trim() ? raw.rule : null,
    comps,
    open,
    crowded,
    beaten_by: beaten,
  };
}

export function normalizeGameLobby(raw: Loose): GameLobby {
  const players: LobbyPlayer[] = (raw.players ?? []).map((p: Loose) => ({
    placement: num(p.placement) ?? 0,
    is_you: !!(p.is_you ?? p.you),
    name: p.name ?? p.riot_id ?? null,
    carry: p.carry ? unitOf(p.carry, p.carry_name, p.carry_icon) : null,
    level: num(p.level),
    traits: p.traits ?? p.trait_list ?? [],
    units: p.units ?? p.board ?? [],
    contested_you: !!(p.contested_you ?? p.contested),
  }));
  const t = raw.timeline;
  // {winner: [...], you: [...]} by round, or already [{round, winner, you}].
  const timeline: SnapRound[] = Array.isArray(t) ? t.map(snapRound)
    : t && typeof t === "object"
      ? Array.from(new Set([...(t.winner ?? []), ...(t.you ?? [])].map((r: Loose) => String(r.round)))).map((round) => ({
          round,
          winner: snap((t.winner ?? []).find((r: Loose) => String(r.round) === round)),
          you: snap((t.you ?? []).find((r: Loose) => String(r.round) === round)),
        }))
      : [];
  return { players: players.sort((a, b) => a.placement - b.placement), timeline };
}

/** "open" / "crowded" at his rank for a Meta comp (matched on carry id). */
export function lobbyStatus(lobby: Lobby | undefined, carryId: string): LobbyComp | null {
  return lobby?.comps.find((c) => c.carry.id === carryId && c.status) ?? null;
}
