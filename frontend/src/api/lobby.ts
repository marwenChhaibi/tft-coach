// Maps /api/lobby and /api/games/{id}/lobby onto types.ts. Reads the backend's shape (tftcoach/lobby.py:
// lobby_meta / open_comps / crowded_comps / contest.buckets / beat_you, and game_view) and the frontend's
// Round 4 draft (comps / open / crowded / contest rows / beaten_by), so either works.
import type { BeatenBy, BoardSnap, BoardUnit, ContestRow, ContestStage, GameLobby, Lobby, LobbyComp, LobbyPlayer, MetaStats, SnapRound } from "./types";
import { unitOf } from "./meta";

type Loose = Record<string, any>;

const num = (x: unknown): number | null => (typeof x === "number" && Number.isFinite(x) ? x : null);
const share = (x: unknown): number | null => { const n = num(x); return n != null && n > 1 ? n / 100 : n; };
const first = (o: Loose, ...keys: string[]) => keys.map((k) => o?.[k]).find((v) => v !== undefined);

const stats = (x: Loose | null | undefined): MetaStats | null =>
  x && typeof x.games === "number" ? { games: x.games, avg_place: num(x.avg_place), top4_rate: share(x.top4_rate) } : null;

export function lobbyComp(c: Loose): LobbyComp {
  const carry = unitOf(c.carry, c.carry_name, c.carry_icon ?? c.icon);
  const status = first(c, "status", "verdict");
  const ch = num(first(c, "challenger_avg_place", "challenger_avg")) ?? num(c.challenger?.avg_place);
  const di = num(c.diamond?.avg_place);
  const from = c.strength_from === "diamond" || (ch == null && di != null) ? "diamond" : ch != null ? "challenger" : null;
  return {
    key: c.key ?? c.comp ?? carry.id,
    name: c.name ?? c.comp_name ?? carry.name,
    carry,
    traits: c.traits ?? c.trait_list ?? [],
    lobby_games: num(first(c, "lobby_games", "players", "games")) ?? 0,
    lobby_play_rate: share(first(c, "lobby_play_rate", "play_rate")),
    lobby_avg_place: num(first(c, "lobby_avg_place", "avg_place")),
    challenger_avg_place: from === "diamond" ? di : ch,
    challenger_games: from === "diamond" ? num(c.diamond?.games) : num(c.challenger_games) ?? num(c.challenger?.games),
    strength_from: from,
    yours: stats(c.yours),
    status: status === "open" || status === "crowded" ? status : null,
  };
}

const snap = (x: Loose | null | undefined): BoardSnap | null =>
  x ? { level: num(x.level), two_stars: num(first(x, "two_stars", "twos", "two_star_units")), board_cost: num(first(x, "board_cost", "board_value", "cost")) } : null;

/** A stage entry with at least one board behind it (the backend sends games 0 and nulls otherwise). */
const hasBoard = (s: Loose | null | undefined) => !!s && s.games !== 0 && [s.level, s.two_stars, s.board_value, s.board_cost].some((v) => typeof v === "number");

const snapRound = (r: Loose): SnapRound => ({ round: String(r.round), winner: snap(first(r, "winner", "them")), you: snap(first(r, "you", "yours")) });

/** A comp given as a key ("TFT19_Jinx") is looked up in the full list; a row is merged over its full entry. */
function resolve(x: Loose | string, all: LobbyComp[]): LobbyComp {
  if (typeof x === "string") return all.find((c) => c.key === x || c.carry.id === x) ?? lobbyComp({ key: x, carry: x });
  const c = lobbyComp(x);
  const full = all.find((a) => a.key === c.key);
  if (!full) return c;
  const set = Object.fromEntries(Object.entries(c).filter(([, v]) => v != null && !(Array.isArray(v) && !v.length)));
  return { ...full, ...set } as LobbyComp;
}

const BUCKETS: [string, number][] = [["0", 0], ["1", 1], ["2+", 2]];
const stageOrder = (s: string) => (s === "end" ? 99 : Number(s.replace("-", ".")) || 50);

function contestStages(contest: unknown): ContestStage[] {
  if (Array.isArray(contest)) {
    const rows: ContestRow[] = contest.map((r: Loose) => ({
      contested: Math.min(2, num(first(r, "contested", "others", "n")) ?? 0),
      games: num(r.games) ?? 0,
      avg_place: num(r.avg_place),
      baseline_avg_place: num(first(r, "baseline_avg_place", "baseline", "lobby_avg_place")),
    }));
    return [{ stage: "end", rows: rows.sort((a, b) => a.contested - b.contested) }];
  }
  const buckets = (contest as Loose)?.buckets;
  if (!buckets || typeof buckets !== "object") return [];
  return Object.entries(buckets as Loose)
    .map(([stage, b]: [string, Loose]) => ({
      stage,
      rows: BUCKETS.map(([k, n]) => ({
        contested: n,
        games: num(b?.you?.[k]?.games) ?? 0,
        avg_place: num(b?.you?.[k]?.avg_place),
        baseline_avg_place: num(b?.everyone?.[k]?.avg_place),
      })),
    }))
    .sort((a, b) => stageOrder(a.stage) - stageOrder(b.stage));
}

export function normalizeLobby(raw: Loose): Lobby {
  const comps: LobbyComp[] = (raw.comps ?? raw.lobby_meta ?? []).map(lobbyComp);
  const pick = (list: unknown, status: "open" | "crowded") =>
    Array.isArray(list) ? list.map((x) => ({ ...resolve(x, comps), status })) : comps.filter((c) => c.status === status);
  const open = pick(raw.open ?? raw.open_comps, "open");
  const crowded = pick(raw.crowded ?? raw.crowded_comps, "crowded");
  // Open comps nobody played in his lobbies are the most open of all: plot them too, at 0%.
  for (const c of open) if (!comps.some((a) => a.key === c.key)) comps.push({ ...c, lobby_play_rate: c.lobby_play_rate ?? 0 });
  // Lists mark the full comp rows too, so the scatter and the Meta chip agree with the cards.
  for (const c of comps) {
    if (c.status) continue;
    c.status = open.some((o) => o.key === c.key) ? "open" : crowded.some((o) => o.key === c.key) ? "crowded" : null;
  }

  const ruleObj = raw.contest && !Array.isArray(raw.contest) ? raw.contest.rule : null;
  const ruleText = typeof raw.rule === "string" ? raw.rule : typeof ruleObj?.text === "string" ? ruleObj.text : null;
  const stages = contestStages(raw.contest ?? raw.contested);
  const want = typeof ruleObj?.stage === "string" ? ruleObj.stage : "end";
  const shown = stages.find((s) => s.stage === want) ?? stages.find((s) => s.stage === "end") ?? stages[0];

  const bt = raw.beat_you && !Array.isArray(raw.beat_you) ? raw.beat_you : null;
  const youAt = (st: string) => bt?.stages?.[st]?.you;
  // Only the carry is taken from a beat_you row: its avg_place is the place above him, not the lobby's.
  const beatenComp = (b: Loose) => {
    const c = lobbyComp(typeof b.comp === "object" && b.comp ? b.comp : { carry: b.comp ?? b.carry, carry_name: b.carry_name, icon: b.icon });
    return comps.find((a) => a.key === c.key) ?? { ...c, lobby_avg_place: null };
  };
  const beaten: BeatenBy[] = (raw.beaten_by ?? raw.who_beats_you ?? bt?.comps ?? []).map((b: Loose) => ({
    comp: beatenComp(b),
    times: num(first(b, "times", "times_above_you", "games_above", "count")) ?? 0,
    avg_place: num(b.avg_place),
    rounds: b.rounds || b.compare ? (b.rounds ?? b.compare).map(snapRound)
      : Object.entries((b.stages ?? {}) as Loose)
        .filter(([, s]) => hasBoard(s))
        .sort(([a], [c]) => stageOrder(a) - stageOrder(c))
        .map(([round, s]) => ({ round, winner: snap(s), you: snap(youAt(round)) })),
  }));
  const beatenAll: SnapRound[] = Object.entries((bt?.stages ?? {}) as Loose)
    .filter(([, s]) => hasBoard(s?.above_you))
    .sort(([a], [c]) => stageOrder(a) - stageOrder(c))
    .map(([round, s]) => ({ round, winner: snap(s.above_you), you: snap(s.you) }));
  const counts = ruleObj?.counts && typeof ruleObj.counts === "object" ? ruleObj.counts as Record<string, Record<string, number>> : null;

  const games = num(raw.games) ?? 0;
  const players = num(raw.players);
  return {
    games,
    others: players != null ? Math.max(0, players - games) : games * 7,
    contest: shown?.rows ?? [],
    contest_stage: shown?.stage ?? null,
    contest_stages: stages,
    rule: ruleText && ruleText.trim() ? ruleText.trim() : null,
    comps,
    open,
    crowded,
    beaten_by: beaten,
    beaten_all: beatenAll,
    rule_counts: counts,
  };
}

const boardUnit = (u: Loose): BoardUnit => ({ ...u, unit: u.unit ?? u.id, name: u.name ?? u.id ?? u.unit, stars: num(u.stars), items: u.items ?? [] } as BoardUnit);

export function normalizeGameLobby(raw: Loose): GameLobby {
  const players: LobbyPlayer[] = (raw.players ?? []).map((p: Loose) => ({
    placement: num(p.placement) ?? 0,
    is_you: !!(p.is_you ?? p.you),
    name: p.name ?? p.riot_id ?? null,
    carry: p.carry ? unitOf(p.carry, p.carry_name, p.carry_icon ?? p.icon) : null,
    level: num(p.level),
    traits: p.traits ?? p.trait_list ?? [],
    units: (p.units ?? p.board ?? []).map(boardUnit),
    contested_you: !!(p.contested_you ?? p.contested_with_you ?? p.contested),
    shared_units: (p.shared_units ?? []).map((u: Loose) => u.name ?? u.id),
  }));
  const t = raw.timeline;
  // [{round, them|winner, you}], or {winner: [...], you: [...]} by round.
  const timeline: SnapRound[] = Array.isArray(t) ? t.map(snapRound)
    : t && typeof t === "object"
      ? Array.from(new Set([...(t.winner ?? []), ...(t.you ?? [])].map((r: Loose) => String(r.round)))).map((round) => ({
          round,
          winner: snap((t.winner ?? []).find((r: Loose) => String(r.round) === round)),
          you: snap((t.you ?? []).find((r: Loose) => String(r.round) === round)),
        }))
      : [];
  const you = players.find((p) => p.is_you);
  return {
    players: players.sort((a, b) => a.placement - b.placement),
    timeline: timeline.filter((r) => r.winner || r.you).sort((a, b) => stageOrder(a.round) - stageOrder(b.round)),
    your_units: num(raw.your_units),
    compared_place: num(raw.compared_with_placement) ?? (you?.placement === 1 ? 2 : 1),
  };
}

/** "open" / "crowded" at his rank for a Meta comp (matched on carry id). */
export function lobbyStatus(lobby: Lobby | undefined, carryId: string): LobbyComp | null {
  return lobby?.comps.find((c) => c.carry.id === carryId && c.status) ?? null;
}
