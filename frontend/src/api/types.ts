// The backend contract (read-only JSON), as settled in API-NEEDS.md: ended_at is an ISO string,
// ended_ts and fetched_at are epoch seconds, plan `end` is epoch ms; optional fields may be absent.

export type SetKey = string | number;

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
}

export interface GameRow {
  match_id: string;
  /** ISO 8601 with the Paris offset. */
  ended_at: string | null;
  ended_ts?: number | null;
  placement: number;
  carry: string | null;
  carry_name: string | null;
  level_end: number | null;
  traits: Trait[];
  augments: string[];
  top_finding: string | null;
}

export interface BoardUnit {
  unit: string;
  name: string;
  stars: number | null;
  items: string[];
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
  rounds: Round[];
  findings: Finding[];
  debrief: string | null;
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
}

export interface CompStat {
  comp: string;
  carry: string | null;
  carry_name: string | null;
  traits: string[];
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
  /** [carry, mine, theirs, carry_name] */
  comps_thin?: [string, number, number, string | null][];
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
