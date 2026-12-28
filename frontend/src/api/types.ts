// The backend contract (read-only JSON), as settled in API-NEEDS.md: ended_at is an ISO string,
// ended_ts and fetched_at are epoch seconds, plan `end` is epoch ms; optional fields may be absent.

export type SetKey = string | number;

/** A picture served from /api/assets/{kind}/{id}.png, or null when there is none (draw a badge). */
export type Icon = string | null;

/** A unit, item, trait or augment named with its picture. */
export interface Ref {
  id: string;
  name: string;
  icon?: Icon;
}

export interface SetInfo {
  set: SetKey;
  label: string;
  games: number;
  first: number | string | null;
  last: number | string | null;
}

export interface Summary {
  games: number;
  avg_place: number | null;
  top4_rate: number | null;
  win_rate: number | null;
  placements: Record<string, number>;
  by_day: { date: string; games: number; avg_place: number | null }[];
}

export interface Trait {
  name: string;
  /** Breakpoints reached (1 = first). */
  tier: number;
  /** Riot colour: 1 bronze, 2 silver, 3 gold, 4 prismatic. */
  style?: number;
  units?: number;
  id?: string;
  icon?: Icon;
}

export interface GameRow {
  match_id: string;
  /** ISO 8601 with the Paris offset. */
  ended_at: string | null;
  ended_ts?: number | null;
  placement: number;
  carry: string | null;
  carry_name: string | null;
  carry_icon?: Icon;
  level_end: number | null;
  traits: Trait[];
  /** Names (Round 1) or refs with icons (Round 2). */
  augments: (string | Ref)[];
  /** The same augments as refs with icons, when the API sends them. */
  augment_list?: Ref[];
  top_finding: string | null;
}

export interface BoardUnit {
  unit: string;
  name: string;
  stars: number | null;
  cost?: number | null;
  icon?: Icon;
  /** Names (Round 1) or refs with icons (Round 2). */
  items: (string | Ref)[];
  /** The same items as refs with icons, when the API sends them (then `items` holds ids). */
  item_list?: Ref[];
}

export interface Round {
  round: string;
  level: number | null;
  gold: number | null;
  hp: number | null;
  rolls: number | null;
  board: BoardUnit[];
}

export interface Finding {
  title: string;
  text: string;
  /** HP lost in the rounds the finding covers. */
  cost: number | null;
}

export interface GameDetail extends GameRow {
  /** The final board (the recording's final_board when it has one); else the last round's board is used. */
  board?: BoardUnit[];
  rounds: Round[];
  findings: Finding[];
  debrief: string | null;
  /** Levels and gold (tempo.py); null when the check failed, absent from an older API. */
  tempo?: GameTempo | null;
}

export interface GameTempo {
  /** Built on a 1-3-cost carry: the level rules do not apply. */
  reroll: boolean;
  steps: { round: string; want: number; level: number; gold: number | null; need: number | null; ok: boolean }[];
  checks: { key: string; title: string; detail: string; better: string; hp: number; rounds: string[] }[];
}

/** /api/two-habits: level on time and items built over the first 20 recorded ranked games after a fixed start. */
export interface HabitRate {
  id: string; good: number; of: number; target: number;
  /** null until all the games are played. */
  reached: boolean | null;
  /** Level 8 skips at 4-2 after a real roll at 7. They still count as missed. */
  rolled_for_a_reason: number; short_only_by_rolls: boolean;
}
export interface HabitMiss { habit: string; round: string; level?: number; loose?: number; reason: string | null }
export interface HabitGap { habit: string; round: string | null; why: string }
export interface HabitGame { match_id: string; ended_at: string | null; placement: number | null; last_round: string | null; recorded: boolean }
export interface TwoHabits {
  games: number; goal_games: number; start: number;
  habits: HabitRate[];
  last_game: (HabitGame & { missed: HabitMiss[]; not_counted: HabitGap[] }) | null;
  not_recorded: HabitGame[];
  /** Every ranked game since the start, newest first. */
  ranked_games: HabitGame[];
  /** Riot was asked for unrecorded games up to here. null = not since the start: say "not checked", never zero. */
  checked_until: string | null;
  /** Rounds that should be in a recording and are not. */
  parts_missing: number;
  /** Counted games whose patch is not sure (a patch without an entered date, or played around a change). */
  patch_not_confirmed: number;
}

/** /api/pregame: the page to read before a game. `labelled` false = neither the table nor the line above it gives a label. */
export type PregameBlock = { text: string } | { columns: string[]; rows: string[][]; labelled: boolean };
export interface PregamePage {
  title: string; patch: string | null; old_patch: boolean; written_at: number;
  intro: PregameBlock[];
  sections: { title: string; blocks: PregameBlock[] }[];
  handled: { topic: string; says: string }[];
}

/** /api/after-game: what was noted by hand after each finished ranked game. All null = skipped. */
export interface AfterGameAnswer { encounter: string | null; augments: Record<string, string | null> }
export interface AfterGameRow { match_id: string; ended_at: string | null; placement: number | null; answer: AfterGameAnswer | null }
export interface AfterGame {
  /** A game runs now: ask nothing. `games` is empty then. */
  in_game: boolean;
  /** Newest first. */
  games: AfterGameRow[];
  rounds: string[];
  encounters: { group: string; names: string[] }[];
  augments: string[];
}

/** One rule next to what you did. `did` null = nothing to check; `seen` false = "not seen", "only you know", ... */
export interface GameReviewLine {
  kind: "augment" | "encounter" | "placement";
  name: string;
  at: string | null;
  rule: string | null; asks: string | null; question: string | null; label: string | null; checked: string | null;
  did: string | null;
  seen: boolean;
}
/** /api/games/{id}/review. */
export interface GameReviewPage {
  in_game: boolean; tapped: boolean; cells: boolean;
  patch: string | null; rules_patch: string | null;
  lines: GameReviewLine[];
}

interface PlaceSplit { yes: { n: number; place: number | null }; no: { n: number; place: number | null } }

/** /api/tempo: your level and gold timing next to challenger recordings. */
export interface Tempo {
  games: number;
  you: number;
  challengers: number;
  players: number;
  steps: { level: number; round: string; you: number | null; challengers: number | null }[];
  gold: { round: string; you: number | null; challengers: number | null }[];
  rolls: { you: number | null; challengers: number | null };
  eight_at_42: { you: PlaceSplit; challengers: PlaceSplit };
  checks: { key: string; label: string; hit: number; games: number; place_with: number | null; place_without: number | null }[];
}

export interface UnitStat {
  unit: string;
  name: string;
  cost: number | null;
  games: number;
  avg_place: number | null;
  top4_rate: number | null;
  wins: number;
  as_carry: number;
  icon?: Icon;
}

export interface ItemStat {
  id: string;
  name: string;
  icon: Icon;
  games: number;
  avg_place: number | null;
  top4_rate: number | null;
  wins: number;
  /** Games where the item sat on your carry. */
  on_carry: number;
  /** A component (B.F. Sword, Recurve Bow…) rather than a finished item. */
  component?: boolean;
}

export interface CompStat {
  comp: string;
  carry: string | null;
  carry_name: string | null;
  carry_icon?: Icon;
  traits: string[];
  /** The same traits as refs with icons, when the API sends them. */
  trait_list?: Ref[];
  games: number;
  avg_place: number | null;
  top4_rate: number | null;
  wins: number;
}

export interface NamedStat {
  id: string;
  name: string;
  games: number;
  avg_place: number | null;
  top4_rate: number | null;
  wins: number;
  icon?: Icon;
}

// --- profile ----------------------------------------------------------------------------------------

export interface Rank {
  /** Riot tier, e.g. "GOLD", "MASTER". */
  tier: string;
  /** "I"–"IV"; empty or absent from Master up. */
  division?: string | null;
  lp: number;
  wins: number;
  losses: number;
}

export interface Advice {
  title: string;
  text: string;
  /** Average places the habit costs you, or null when unmeasured. */
  cost_places: number | null;
  source?: string | null;
  key?: string;
  icon?: Icon;
}

export interface Profile {
  riot_id: string | null;
  region: string | null;
  rank: Rank | null;
  /** When the rank was last read from Riot (epoch s/ms or ISO). */
  rank_at: number | string | null;
  /** When the rank job last tried; `rank_stale` = that try failed after an older success. */
  rank_checked_at?: number | string | null;
  rank_error?: string | null;
  rank_stale?: boolean;
  summary: Summary;
  best: { comps: CompStat[]; units: UnitStat[] };
  worst: { comps: CompStat[]; units: UnitStat[] };
  advice: Advice[];
}

// --- challengers.build() --------------------------------------------------------------------------

export interface RoundAvg {
  level: number | null;
  gold: number | null;
  hp: number | null;
  rolls: number | null;
  twos: number | null;
  n: number;
}

export interface Gap {
  key: string;
  round: string;
  text: string;
}

export interface Rolldowns {
  rows: { round: string; level: number | null; share: number; rolls: number | null }[];
  none: number;
}

export interface ChallengerComp {
  carry: string;
  carry_name: string | null;
  mine: number;
  theirs: number;
  yours_rounds: Record<string, RoundAvg>;
  theirs_rounds: Record<string, RoundAvg>;
  gaps: Gap[];
  your_place: number | null;
}

export interface Challengers {
  games: number;
  top4: number;
  players: number;
  set: SetKey;
  fetched_at: number | null;
  theirs: Record<string, RoundAvg>;
  yours: Record<string, RoundAvg>;
  mine: number;
  gaps: Gap[];
  roll_theirs: Rolldowns;
  roll_yours: Rolldowns;
  avg_place: number | null;
  comps?: ChallengerComp[];
  /** [carry, mine, theirs, carry_name, carry_icon?] */
  comps_thin?: [string, number, number, string | null, Icon?][];
}

// --- plan.build(), quiz, habits -------------------------------------------------------------------

export interface Habit {
  key: string;
  label: string;
  games: number;
  hit: number;
  share: number;
  place_with: number | null;
  place_without: number | null;
  gap: number | null;
  per_game: number | null;
  rule?: string;
}

export interface PlanComp {
  carry: string;
  label: string;
  place: number;
  top4: number;
  boards: number;
  share: number;
  level: number | null;
  two_star: number;
  items: [string, number][];
  units: string[];
  wide: number | null;
  carry_icon?: Icon;
}

export interface YourComp {
  comp: string;
  games: number;
  place: number | null;
  top: number | null;
  top_n: number;
  verdict: string;
}

export interface Plan {
  set: SetKey;
  end: number | null;
  boards: number;
  matches: number;
  habits: Habit[];
  levels: [string, number | null, number | null, number][];
  pace: Record<string, number>;
  comps: PlanComp[];
  yours: YourComp[];
  games: number | null;
}

export interface QuizQuestion {
  kind: string;
  title: string;
  prompt: string;
  choices: string[];
  answer: number;
  why: string;
  match_id?: string;
  round?: string;
  key?: string;
}

export interface HabitWeek {
  week: string;
  monday: string;
  games: number;
  avg_place: number | null;
  share: Record<string, number | null>;
}

export interface Habits {
  habits: Habit[];
  weeks: HabitWeek[];
}

// ---- Round 3: /api/meta (what strong players play, with your own result next to it) ----
// These are the shapes the screen uses; api/meta.ts maps the backend's JSON onto them.

/** A unit in a meta opener, comp or item holder list. */
export interface MetaUnit extends Ref {
  cost?: number | null;
  stars?: number | null;
  items?: (Ref | string)[];
  /** Share of the comp's final boards the unit is on. */
  share?: number | null;
}

export interface MetaStats {
  games: number;
  avg_place: number | null;
  top4_rate: number | null;
}

export interface MetaSource {
  name: string;
  games?: number | null;
  patch?: string | null;
  fetched_at?: number | string | null;
}

export interface MetaOpener extends MetaStats {
  key?: string;
  units: MetaUnit[];
  /** The first finished items these games slammed, most common first, with the usual round. */
  first_items?: { item: Ref; games: number; round?: string | null }[];
  /** Share of games that won 3+ stage-2 fights in a row. */
  win_streak_rate?: number | null;
  yours?: MetaStats | null;
}

export interface MetaItemSet extends MetaStats {
  items: (Ref | string)[];
}

export interface MetaComp {
  key: string;
  name: string;
  carry: MetaUnit;
  /** The other core units (the carry is not repeated here). */
  core_units: MetaUnit[];
  /** The top item sets on the carry, most played first. */
  carry_items: MetaItemSet[];
  other_items?: { unit: MetaUnit; items: (Ref | string)[]; games?: number }[];
  traits: (Trait | Ref)[];
  /** Round each level is reached ("4-2"), by level ("7", "8", "9"); null when it never is. */
  level_timing: Record<string, string | null>;
  /** Share of games that reach each level. */
  level_reached?: Record<string, number>;
  rolldown_round?: string | null;
  rolldown_level?: number | null;
  stats: MetaStats;
  /** Share of all strong players' games on this comp. */
  play_rate?: number | null;
  /** The carry's top items in the much bigger Diamond+ sample. */
  diamond_items?: (Ref | string)[];
  yours?: MetaStats | null;
  guide: string[];
}

export interface MetaItemHolder extends MetaStats {
  unit: MetaUnit;
}

export interface MetaItem extends Ref {
  component?: boolean;
  /** The item's own numbers: games with it on the final board. */
  stats?: MetaStats | null;
  /** The same in the Diamond+ sample. */
  diamond?: MetaStats | null;
  /** Share of games where it is the first finished item. */
  first_slam_rate?: number | null;
  /** Best holders first. */
  holders: MetaItemHolder[];
}

export interface Meta {
  set?: SetKey;
  label?: string;
  sources: MetaSource[];
  openers: MetaOpener[];
  /** Boards grouped by the single strongest unit at 2-1 (same shape as openers; the lead unit has share 1). */
  starters: MetaOpener[];
  comps: MetaComp[];
  items: MetaItem[];
}

// ---- Round 4: the other 7 players in his lobbies ----

export interface LobbyComp {
  key: string;
  name: string;
  carry: MetaUnit;
  traits: (Trait | Ref | string)[];
  /** Players on this comp in his lobbies (at his rank). */
  lobby_games: number;
  /** Share of lobby players on this comp. */
  lobby_play_rate: number | null;
  lobby_avg_place: number | null;
  challenger_avg_place: number | null;
  challenger_games: number | null;
  /** Where challenger_avg_place comes from: challenger boards, or Diamond+ when there are too few. */
  strength_from: "challenger" | "diamond" | null;
  yours: MetaStats | null;
  status: "open" | "crowded" | null;
}

export interface ContestRow {
  /** Other players on his carry: 0, 1 or 2 (2 = two or more). */
  contested: number;
  games: number;
  avg_place: number | null;
  /** Every lobby player with that many others on their carry. */
  baseline_avg_place: number | null;
}

export interface BoardSnap {
  level: number | null;
  two_stars: number | null;
  board_cost: number | null;
}

export interface SnapRound {
  round: string;
  winner: BoardSnap | null;
  you: BoardSnap | null;
}

export interface BeatenBy {
  comp: LobbyComp;
  /** Games where it finished above him. */
  times: number;
  avg_place: number | null;
  rounds: SnapRound[];
}

export interface ContestStage {
  /** "3-2", "4-1", or "end" (final boards). */
  stage: string;
  rows: ContestRow[];
}

export interface Lobby {
  games: number;
  /** Other players seen in his lobbies. */
  others: number;
  /** The contest numbers at the stage the rule speaks of (or the final boards). */
  contest: ContestRow[];
  contest_stage: string | null;
  contest_stages: ContestStage[];
  rule: string | null;
  comps: LobbyComp[];
  open: LobbyComp[];
  crowded: LobbyComp[];
  beaten_by: BeatenBy[];
  /** Every board that finished above him against his, by round (not split by comp). */
  beaten_all: SnapRound[];
  /** His game counts per stage and bucket ("0" / "1" / "2+") when there are too few for a rule. */
  rule_counts: Record<string, Record<string, number>> | null;
}

export interface LobbyPlayer {
  placement: number;
  is_you: boolean;
  name: string | null;
  carry: MetaUnit | null;
  level: number | null;
  traits: (Trait | Ref | string)[];
  units: BoardUnit[];
  contested_you: boolean;
  /** Units on both his end board and theirs. */
  shared_units: string[];
}

export interface GameLobby {
  players: LobbyPlayer[];
  /** Distinct units on his end board. */
  your_units: number | null;
  /** His board against the winner (or 2nd place when he won) by round. */
  timeline: SnapRound[];
  compared_place: number | null;
}
