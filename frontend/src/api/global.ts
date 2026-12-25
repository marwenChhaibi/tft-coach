// GET /api/global (backend/app/global_stats.py): everybody's games. Units and items are sent once, in
// `units` and `items`; everything else refers to them by id.
import type { Ref } from "./types";

export interface GlobalUnit extends Ref { cost?: number | null }

/** A board one level up: what to add and drop to get there. */
export interface NextBoard { units: string[]; add: string[]; drop: string[]; games: number; avg: number; win: number | null }

export interface Board {
  units: string[]; games: number; avg: number;
  /** Share of rounds won while holding it (levels 4-7); null for boards the game ended on. */
  win: number | null;
  ends: { comp: string; games: number; avg: number }[];
  next: NextBoard[];
}

export interface LevelBoards { level: number; kind: "held" | "final"; min_games: number; total: number; boards: Board[] }

/** Places gained over the champion's own average, and how many boards had it. */
export interface Gain { id: string; gain: number; games: number }
export interface Holder { unit: string; gain: number; games: number }

export interface ComponentStat {
  id: string; gain: number; games: number; champions: Holder[];
  items: { id: string; other: string; gain: number; games: number; holders: Holder[] }[];
}

export interface ChampionStat {
  unit: string; games: number; avg: number; components: Gain[]; items: Gain[];
  builds: { items: string[]; games: number; avg: number }[];
}

/** One comp at one rank. avg is null under 1,000 boards. The comp's own games and avg cover several ranks (scope). */
export interface AtRank { games: number; share: number; avg: number | null; less_played: boolean }

export interface GlobalComp {
  id: string; label: string; carry: string; units: string[]; games: number; share: number; avg: number;
  style: string | null; reach: Record<string, string>; less_played: boolean;
  ranks: Record<string, AtRank>;
  openers: { level: number; units: string[]; games: number; avg: number; win: number }[];
  builds: { unit: string; items: string[]; games: number; avg: number }[];
  others: { comp: string; shared: string[]; add: string[]; components: number; avg: number }[];
}

export interface GlobalStats {
  set: number | null; source: string; games: number; fetched_at: string | null; error: string | null;
  levels: LevelBoards[]; components: ComponentStat[]; champions: ChampionStat[]; comps: GlobalComp[];
  /** Lowest first; empty until the first download that has them. your_rank is one of these ids. */
  ranks: { id: string; label: string; games: number }[]; your_rank: string | null;
  /** The ranks behind each comp's own games and avg, e.g. "Diamond and up"; null when MetaTFT's numbers fit no group. */
  scope: { id: string; label: string } | null;
  units: Record<string, GlobalUnit>; items: Record<string, Ref>;
}

/** One unit, item or trait at one rank. avg, top4 and win are null under min_games boards. */
export interface RankResult { games: number; per_board: number; avg: number | null; top4: number | null; win: number | null }
export interface RankRow extends Ref { key: string; at: Record<string, RankResult> }
export interface RankUnit extends RankRow { cost?: number | null }
export type ItemGroup = "normal" | "emblem" | "artifact" | "radiant" | "tactician";
export interface RankItem extends RankRow { group: ItemGroup }
/** units is null when it is not certain how many champions this step needs. */
export interface RankTrait extends RankRow { step: number; steps: number; units: number | null; style: number | null }

/** Boards counted: not the same number for units, items and traits. */
export type KindBoards = Record<"units" | "items" | "traits", number>;

export interface RankStats {
  set: number | null; patch: string | null; days: number | null; source: string; min_games: number; boards: KindBoards;
  ranks: { id: string; label: string; boards: KindBoards }[]; your_rank: string | null; fetched_at: string | null;
  units: RankUnit[]; items: RankItem[]; traits: RankTrait[];
}
