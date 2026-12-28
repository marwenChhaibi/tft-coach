// A mock backend that follows the API contract exactly. Games, places, comps and top findings are
// real (raw.ts); boards, traits, augments and most round timelines are generated from a seed per
// game so every screen has plausible data before the backend lands.
import type {
  AfterGame, Advice, BoardUnit, Challengers, CompStat, Finding, GameDetail, GameRow, GameTempo, ItemStat,
  MetaUnit, NamedStat, Profile, Ref, Round, RoundAvg,
  SetInfo, Summary,
  Tempo, Trait, GameReviewPage, PregamePage, TwoHabits, UnitStat,
} from "../api/types";
import { RAW_GAMES } from "./raw";
import { AUGMENTS, ITEMS, SET18_UNITS, SET19_UNITS, type PoolUnit } from "./pools";
import { globalStats, rankStats } from "./global";
import { REAL_BOARD, REAL_DEBRIEF, REAL_FINDINGS, REAL_ID, REAL_ROUNDS } from "./real-game";
import { PLAN } from "./plan";
import habits from "./habits.json";
import moments from "./moments.json";

export const KEY_ROUNDS = ["2-1", "2-5", "3-2", "3-5", "4-1", "4-2", "4-5", "5-1", "5-5", "6-1"];

function rng(seed: string) {
  let h = 1779033703 ^ seed.length;
  for (let i = 0; i < seed.length; i++) h = Math.imul(h ^ seed.charCodeAt(i), 3432918353);
  let a = (h << 13) | (h >>> 19);
  return () => {
    a |= 0; a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const pick = <T,>(r: () => number, xs: T[]) => xs[Math.floor(r() * xs.length)];
const mean = (xs: (number | null | undefined)[]) => {
  const v = xs.filter((x): x is number => x != null);
  return v.length ? v.reduce((s, x) => s + x, 0) / v.length : null;
};

interface MockGame extends GameDetail {
  set: number;
  /** End time in ms, for sorting and days. */
  ms: number;
  comp: string;
  units: { name: string; cost: number; stars: number; items: string[] }[];
}

const ROUND_ORDER = (() => {
  const out = ["1-2", "1-3", "1-4"];
  for (let s = 2; s <= 7; s++) for (let r = 1; r <= 7; r++) if (r !== 4) out.push(`${s}-${r}`);
  return out;
})();

const unitId = (set: number, name: string) => `TFT${set}_${name.replace(/\W/g, "")}`;
const itemId = (name: string) => `TFT_Item_${name.replace(/\W/g, "")}`;
const augId = (name: string) => `TFT_Augment_${name.replace(/\W/g, "")}`;
/** Mock pictures are null: every icon shows its lettered badge, as when an asset is missing. */
const itemRef = (name: string): Ref => ({ id: itemId(name), name, icon: null });

function boardUnit(set: number, u: { name: string; cost: number }, stars: number, items: string[]): BoardUnit {
  return { unit: unitId(set, u.name), name: u.name, cost: u.cost, icon: null, stars, items: items.map(itemRef) };
}

function carryFor(comp: string, pool: PoolUnit[], r: () => number): PoolUnit {
  const base = comp.replace(/ \(.*\)$/, "").replace(/ (carry|comps)$/, "").replace(/ Superstar$/, "");
  const byName = pool.find((u) => u.name === base);
  if (byName) return byName;
  const trait = base.replace(/s$/, "");
  const withTrait = pool.filter((u) => u.traits.includes(trait));
  if (withTrait.length) return withTrait.sort((a, b) => b.cost - a.cost)[0];
  return { name: base, cost: 3 + Math.floor(r() * 2), traits: [pick(r, pool).traits[0]] };
}

function traitsOf(units: { name: string }[], pool: PoolUnit[]): Trait[] {
  const count = new Map<string, number>();
  for (const u of units) for (const t of pool.find((p) => p.name === u.name)?.traits ?? []) {
    count.set(t, (count.get(t) ?? 0) + 1);
  }
  return [...count.entries()].filter(([, n]) => n >= 2).sort((a, b) => b[1] - a[1])
    .map(([name, n]) => {
      const style = n >= 6 ? 4 : n >= 4 ? 3 : n >= 3 ? 2 : 1;
      return { name, units: n, style, tier: style, id: `TFT_Trait_${name.replace(/\W/g, "")}`, icon: null };
    });
}

function makeRounds(r: () => number, placement: number, level: number,
  units: MockGame["units"], set: number): Round[] {
  const outIdx = Math.min(ROUND_ORDER.length - 1, 22 + Math.round((8 - placement) * 2.2 + r() * 3));
  const rounds: Round[] = [];
  let hp = 100, lv = 1, gold = 0;
  const rollRound = 15 + Math.floor(r() * 6);
  for (let i = 0; i <= outIdx; i++) {
    const label = ROUND_ORDER[i];
    const stage = Number(label[0]);
    lv = Math.min(level, Math.max(lv, i < 3 ? i + 1 : Math.min(10, stage + 1 + (r() < 0.25 ? 1 : 0))));
    gold = i === rollRound ? Math.round(5 + r() * 10) : Math.min(90, Math.round(gold + 4 + r() * 8));
    const rolls = i === rollRound ? 8 + Math.floor(r() * 12) : r() < 0.18 ? 1 + Math.floor(r() * 4) : 0;
    if (rolls > 3) gold = Math.max(0, gold - rolls * 2);
    if (stage >= 2 && r() < 0.42 + placement * 0.035) hp -= Math.round(2 + stage * 1.5 + r() * 6 * stage / 2);
    if (i === outIdx && placement > 1) hp = 0;
    hp = Math.max(placement === 1 ? 8 : 0, hp);
    const n = Math.min(units.length, lv);
    const board: BoardUnit[] = units.slice(0, n).map((u, k) => boardUnit(set, u,
      i > outIdx - 6 ? u.stars : Math.max(1, u.stars - (k % 2)), i > outIdx * 0.6 ? u.items : u.items.slice(0, 1)));
    rounds.push({ round: label, level: lv, gold, hp, rolls, board });
  }
  return rounds;
}

function gameFrom(raw: (typeof RAW_GAMES)[number], idx: number): MockGame {
  const [match_id, ms, placement, comp, top] = raw;
  // The 8 oldest games had no set label; the API places them in Set 18 from their unit ids.
  const set = idx < 48 ? 18 : 19;
  const pool = set === 19 ? SET19_UNITS : SET18_UNITS;
  const r = rng(match_id);
  const carry = carryFor(comp, pool, r);
  const level = Math.max(7, Math.min(10, Math.round(9.2 - (placement - 1) * 0.3 + (r() - 0.5))));
  const others = pool.filter((u) => u.name !== carry.name)
    .map((u) => ({ u, w: (u.traits.some((t) => carry.traits.includes(t)) ? 2 : 0) + r() * 2 }))
    .sort((a, b) => b.w - a.w).slice(0, level - 1).map((x) => x.u);
  const carryStars = placement <= 2 && r() < 0.4 ? 3 : 2;
  const units = [carry, ...others].map((u, k) => ({
    name: u.name, cost: u.cost,
    stars: k === 0 ? carryStars : u.cost <= 2 && r() < 0.7 ? 2 : r() < 0.35 ? 2 : 1,
    items: k === 0 ? [pick(r, ITEMS), pick(r, ITEMS), pick(r, ITEMS)] : k < 3 ? [pick(r, ITEMS)] : [],
  }));
  let rounds: Round[];
  let findings: Finding[] = [{ title: top, text: "Generated sample text for this finding: the real one comes from the backend.", cost: 10 + Math.floor(r() * 40) }];
  let debrief: string | null = null;
  if (match_id === REAL_ID) {
    units.splice(0, units.length, ...REAL_BOARD.map(([name, stars, items]) => ({
      name, cost: SET19_UNITS.find((u) => u.name === name)?.cost ?? 3, stars, items,
    })));
    rounds = REAL_ROUNDS.map(([round, gold, lv, rolls, hp]) => ({
      round, gold, level: lv, rolls, hp,
      board: units.slice(0, lv).map((u) => boardUnit(19, u, u.stars, u.items)),
    }));
    findings = REAL_FINDINGS;
    debrief = REAL_DEBRIEF;
  } else {
    rounds = makeRounds(r, placement, level, units, set);
    if (r() < 0.5) findings.push({ title: "Item components left unused on the bench", cost: null,
      text: "Sample: a component sat on the bench for 7+ rounds. Slam it into an item, or put it on a unit you are keeping." });
  }
  const finalBoard = rounds[rounds.length - 1]?.board ?? [];
  return {
    match_id, ms, ended_at: new Date(ms).toISOString(), ended_ts: ms / 1000, placement, comp, set,
    carry: unitId(set, carry.name), carry_name: carry.name, carry_icon: null,
    level_end: rounds[rounds.length - 1]?.level ?? level,
    traits: traitsOf(finalBoard, pool),
    augments: (set === 19 ? [] : [pick(r, AUGMENTS), pick(r, AUGMENTS), pick(r, AUGMENTS)].filter((a, i, xs) => xs.indexOf(a) === i))
      .map((name) => ({ id: augId(name), name, icon: null })),
    top_finding: top, rounds, findings, debrief, units,
  };
}

const ALL: MockGame[] = [...RAW_GAMES].sort((a, b) => a[1] - b[1]).map(gameFrom);

/** Like the API: no set means the newest set, "all" means every set, "unknown" matches nothing. */
function inSet(set: string | null): MockGame[] {
  if (set === "all") return ALL;
  return ALL.filter((g) => String(g.set) === (set || "19"));
}

const row = (g: MockGame): GameRow => ({
  match_id: g.match_id, ended_at: g.ended_at, ended_ts: g.ended_ts, placement: g.placement, carry: g.carry, carry_name: g.carry_name,
  carry_icon: g.carry_icon,
  level_end: g.level_end, traits: g.traits, augments: g.augments, top_finding: g.top_finding,
});

const rates = (places: number[]) => ({
  games: places.length,
  avg_place: mean(places),
  top4_rate: places.length ? places.filter((p) => p <= 4).length / places.length : null,
  wins: places.filter((p) => p === 1).length,
});

function group<K>(games: MockGame[], keys: (g: MockGame) => K[]): Map<K, MockGame[]> {
  const m = new Map<K, MockGame[]>();
  for (const g of games) for (const k of keys(g)) m.set(k, [...(m.get(k) ?? []), g]);
  return m;
}

export function sets(): SetInfo[] {
  const info = (set: number, label: string): SetInfo => {
    const gs = ALL.filter((g) => g.set === set);
    return { set, label, games: gs.length, first: gs[0]?.ended_at ?? null, last: gs[gs.length - 1]?.ended_at ?? null };
  };
  return [info(19, "Set 19"), info(18, "Set 18")];
}

export function summary(set: string | null): Summary {
  const gs = inSet(set);
  const placements: Record<string, number> = {};
  for (let p = 1; p <= 8; p++) placements[String(p)] = gs.filter((g) => g.placement === p).length;
  const days = group(gs, (g) => [new Date(g.ms).toISOString().slice(0, 10)]);
  const r = rates(gs.map((g) => g.placement));
  return {
    games: r.games, avg_place: r.avg_place, top4_rate: r.top4_rate,
    win_rate: r.games ? r.wins / r.games : null, placements,
    by_day: [...days.entries()].map(([date, ds]) => ({ date, games: ds.length, avg_place: mean(ds.map((d) => d.placement)) })),
  };
}

export function games(set: string | null, limit: number | null): GameRow[] {
  const gs = inSet(set).slice().reverse().map(row);
  return limit ? gs.slice(0, limit) : gs;
}

export function game(id: string): GameDetail | null {
  const g = ALL.find((x) => x.match_id === id);
  if (!g) return null;
  return { ...row(g), rounds: g.rounds, findings: g.findings, debrief: g.debrief, tempo: GAME_TEMPO };
}

// Made-up numbers in the shape tempo.py sends: the same review on every sample game.
const GAME_TEMPO: GameTempo = {
  reroll: false,
  steps: [{ round: "3-5", want: 7, level: 7, gold: 30, need: 0, ok: true }, { round: "4-2", want: 8, level: 7, gold: 50, need: 32, ok: false }],
  checks: [{ key: "level8", hp: 20, rounds: ["4-2", "4-3"], title: "4-2: level 8 was affordable",
    detail: "You fought at level 7 with 50 gold left; level 8 cost 32. You got there at 4-5, and lost 20 HP before that.",
    better: "Buy XP to level 8 at 4-2; that leaves 18 gold. Then roll until your carry and tank are 2-star." }],
};

/** Made up: shows the shape of the page, gives no advice. */
const PREGAME: PregamePage = {
  title: "Sample page", patch: "19.2b", old_patch: false, written_at: 1798241400,
  intro: [{ text: "Sample text. The real page is read from a file on this PC." }],
  sections: [
    { title: "1. Short form", blocks: [{ columns: ["Line", "Label", "Source"], labelled: true, rows: [["Sample line one", "Opinion", "`sample.md`"], ["Sample line two", "Arithmetic", "`sample.md`"]] }] },
    { title: "2. Sample numbers", blocks: [{ text: "**Sample** numbers." }, { columns: ["Stage", "Value"], labelled: false, rows: [["2", "0"]] }] },
  ],
  handled: [{ topic: "Augments", says: "**Not checked in games.**" }, { topic: "Positioning", says: "**Not checked in games.**" }, { topic: "Encounters", says: "**Not checked in games.**" }],
};

/** Made up. */
const TWO_HABITS: TwoHabits = {
  games: 6, goal_games: 20, start: 1798241400, not_recorded: [], ranked_games: [], checked_until: null, parts_missing: 0, patch_not_confirmed: 0,
  habits: [
    { id: "level-on-time", good: 7, of: 10, target: 0.69, reached: null, rolled_for_a_reason: 0, short_only_by_rolls: false },
    { id: "items-built", good: 5, of: 12, target: 0.69, reached: null, rolled_for_a_reason: 0, short_only_by_rolls: false },
  ],
  last_game: {
    match_id: "MOCK_097", ended_at: "2026-12-20T18:00:00+01:00", placement: 4, last_round: "5-6", recorded: true, not_counted: [],
    missed: [{ habit: "level-on-time", round: "4-2", level: 8, reason: null }, { habit: "items-built", round: "3-2", loose: 3, reason: null }],
  },
};

const AFTER_GAME: AfterGame = {
  in_game: false, rounds: ["2-1", "3-2", "4-2"], augments: ["Sample augment A", "Sample augment B", "Sample augment C"],
  encounters: [{ group: "Items and champions", names: ["Item Forge", "Superstar"] }, { group: "Augments", names: ["Golden Gala"] }],
  games: [{ match_id: "MOCK_097", ended_at: "2026-12-20T18:00:00+01:00", placement: 4, answer: null }],
};

export function tempo(set: string | null): Tempo {
  const n = inSet(set).length;
  const check = (key: string, label: string, share: number, place_with: number, place_without: number) =>
    ({ key, label, hit: Math.round(n * share), games: n, place_with, place_without });
  return {
    games: n, you: Math.round(n * 0.7), challengers: 200, players: 20,
    steps: [{ level: 6, round: "3-2", you: 0.75, challengers: 0.9 }, { level: 7, round: "3-5", you: 0.5, challengers: 0.75 },
      { level: 7, round: "3-7", you: 0.85, challengers: 0.95 }, { level: 8, round: "4-2", you: 0.5, challengers: 0.85 },
      { level: 8, round: "4-5", you: 0.9, challengers: 1 }],
    gold: [{ round: "4-1", you: 50, challengers: 50 }, { round: "4-2", you: 45, challengers: 25 },
      { round: "4-3", you: 40, challengers: 20 }, { round: "4-5", you: 40, challengers: 20 }],
    rolls: { you: 4, challengers: 1 },
    eight_at_42: { you: { yes: { n: 15, place: 3.5 }, no: { n: 19, place: 4.5 } },
      challengers: { yes: { n: 170, place: 3.8 }, no: { n: 30, place: 4.4 } } },
    checks: [check("level8", "Level 8 later than you could afford it", 0.3, 4.2, 3.7),
      check("level7", "Level 7 later than you could afford it", 0.25, 4.4, 3.6),
      check("hold", "Still saving while losing", 0.25, 4.3, 3.7),
      check("pairs", "Pairs and gold, but no rolls after a loss", 0.1, 4, 3.9)],
  };
}

export function units(set: string | null): UnitStat[] {
  const gs = inSet(set);
  const by = group(gs, (g) => g.units.map((u) => u.name));
  return [...by.entries()].map(([name, ds]) => {
    const g0 = ds[0];
    return {
      unit: unitId(g0.set, name), name, cost: g0.units.find((u) => u.name === name)?.cost ?? null,
      ...rates(ds.map((d) => d.placement)), as_carry: ds.filter((d) => d.carry_name === name).length, icon: null,
    };
  }).sort((a, b) => b.games - a.games);
}

/** Like /api/items: an item counts once per game it was on your final board; on_carry = on the carry. */
export function items(set: string | null): ItemStat[] {
  const gs = inSet(set);
  const by = group(gs, (g) => [...new Set(g.units.flatMap((u) => u.items))]);
  return [...by.entries()].map(([name, ds]) => ({
    id: itemId(name), name, icon: null, ...rates(ds.map((d) => d.placement)),
    on_carry: ds.filter((d) => d.units.find((u) => u.name === d.carry_name)?.items.includes(name)).length,
  })).sort((a, b) => b.games - a.games);
}

export function comps(set: string | null): CompStat[] {
  const by = group(inSet(set), (g) => [g.comp]);
  return [...by.entries()].map(([comp, ds]) => {
    const traits = group(ds, (d) => d.traits.slice(0, 2).map((t) => t.name));
    return {
      comp, carry: ds[0].carry, carry_name: ds[0].carry_name, carry_icon: null,
      traits: [...traits.entries()].sort((a, b) => b[1].length - a[1].length).slice(0, 2).map(([t]) => t),
      ...rates(ds.map((d) => d.placement)),
    };
  }).sort((a, b) => b.games - a.games);
}

function named(gs: MockGame[], keys: (g: MockGame) => string[]): NamedStat[] {
  return [...group(gs, keys).entries()].map(([name, ds]) => ({
    id: name.toLowerCase().replace(/\W+/g, "-"), name, icon: null, ...rates(ds.map((d) => d.placement)),
  })).sort((a, b) => b.games - a.games);
}

// Advice cards in the shape /api/profile sends: the habits the plan measures, costliest first.
const ADVICE: Advice[] = [
  { title: "Spend when the streak turns", cost_places: 0.62, source: "habits",
    text: "After 3 lost fights in a row with your health below the lobby's, your next gold goes into rolls or a level, not the bank. You held 50+ gold while bleeding in 41% of games." },
  { title: "Keep the level pace", cost_places: 0.38, source: "challengers",
    text: "Top-4 players in your lobbies hit 7 at 4-1 and 8 at 5-1. You reach 8 a round late in half your games." },
  { title: "Slam components early", cost_places: 0.21, source: "habits",
    text: "A component left on the bench for 7+ rounds does nothing. Build the first item on your carry by 2-5." },
  { title: "Fill every slot", cost_places: null, source: "plan",
    text: "Before each fight, count your units against your level. An empty slot is a free unit you did not use." },
];

/** Like /api/profile: who you are, your rank, headline stats, best and worst picks, and advice. */
export function profile(set: string | null): Profile {
  const enough = <T extends { games: number; avg_place: number | null }>(xs: T[]) =>
    xs.filter((x) => x.games >= 3 && x.avg_place != null).sort((a, b) => (a.avg_place ?? 9) - (b.avg_place ?? 9));
  const cs = enough(comps(set)), us = enough(units(set));
  return {
    riot_id: "Player#EUW", region: "EUW1",
    rank: { tier: "GOLD", division: "II", lp: 47, wins: 14, losses: 83 },
    rank_at: 1797212578,
    summary: summary(set),
    best: { comps: cs.slice(0, 3), units: us.slice(0, 5) },
    worst: { comps: cs.slice(-3).reverse(), units: us.slice(-5).reverse() },
    advice: ADVICE,
  };
}

export const traits = (set: string | null) => named(inSet(set), (g) => g.traits.map((t) => t.name));
export const augments = (set: string | null) => named(inSet(set), (g) => g.augments.map((a) => (typeof a === "string" ? a : a.name)));

function perRound(gs: { rounds: Round[] }[]): Record<string, RoundAvg> {
  const acc: Record<string, { level: number[]; gold: number[]; hp: number[]; rolls: number[]; twos: number[] }> = {};
  for (const g of gs) {
    let total = 0;
    for (const r of g.rounds) {
      total += r.rolls ?? 0;
      const a = (acc[r.round] ??= { level: [], gold: [], hp: [], rolls: [], twos: [] });
      if (r.level != null) a.level.push(r.level);
      if (r.gold != null) a.gold.push(r.gold);
      if (r.hp != null) a.hp.push(r.hp);
      a.rolls.push(total);
      a.twos.push(r.board.filter((u) => (u.stars ?? 1) >= 2).length);
    }
  }
  return Object.fromEntries(Object.entries(acc).map(([k, a]) => [k, {
    level: mean(a.level), gold: mean(a.gold), hp: mean(a.hp), rolls: mean(a.rolls), twos: mean(a.twos), n: a.level.length,
  }]));
}

// Challenger top-4 averages are invented around the real level pace (plan.levels) for the demo.
function theirs(shift = 0): Record<string, RoundAvg> {
  const base: Record<string, [number, number, number, number, number]> = {
    "2-1": [3.5, 12, 98, 1, 1.2], "2-5": [4.6, 28, 90, 2, 2.1], "3-2": [5.7, 34, 82, 9, 2.8],
    "3-5": [6.2, 41, 76, 12, 3.4], "4-1": [6.9, 22, 70, 28, 4.6], "4-2": [7.3, 36, 66, 30, 5.0],
    "4-5": [7.6, 44, 60, 34, 5.4], "5-1": [8.0, 30, 52, 46, 6.1], "5-5": [8.4, 38, 44, 52, 6.6], "6-1": [8.9, 26, 36, 63, 7.2],
  };
  return Object.fromEntries(Object.entries(base).map(([k, [level, gold, hp, rolls, twos]]) => [k, {
    level: level + shift * 0.3, gold: Math.max(0, gold - shift * 3), hp, rolls: Math.max(0, rolls + shift * 4), twos: Math.max(0, twos + shift * 0.4), n: 120,
  }]));
}

function gapsOf(mine: Record<string, RoundAvg>, them: Record<string, RoundAvg>) {
  const spec: [keyof RoundAvg, string, number, number, [string, string]][] = [
    ["level", "level", 0.4, 1, ["higher", "lower"]], ["rolls", "rolls so far", 4, 0, ["more", "fewer"]],
    ["gold", "gold at the fight", 8, 0, ["more", "less"]], ["twos", "2-star units", 0.8, 1, ["more", "fewer"]],
  ];
  const out: { s: number; key: string; round: string; text: string }[] = [];
  for (const [key, phrase, floor, dp, words] of spec) {
    let best: [string, number, number, number] | null = null;
    for (const lab of KEY_ROUNDS) {
      const m = mine[lab], t = them[lab];
      if (!m || !t || m.n < 3 || m[key] == null || t[key] == null) continue;
      const d = (m[key] as number) - (t[key] as number);
      if (Math.abs(d) >= floor && (!best || Math.abs(d) > Math.abs(best[1]))) best = [lab, d, m[key] as number, t[key] as number];
    }
    if (best) {
      const [lab, d, mv, tv] = best;
      out.push({ s: Math.abs(d) / floor, key, round: lab,
        text: `At ${lab}: ${phrase} — you ${mv.toFixed(dp)}, challengers ${tv.toFixed(dp)} (${Math.abs(d).toFixed(dp)} ${d > 0 ? words[0] : words[1]} for you).` });
    }
  }
  return out.sort((a, b) => b.s - a.s).slice(0, 3).map(({ key, round, text }) => ({ key, round, text }));
}

function rolldowns(gs: { rounds: Round[] }[]) {
  const count = new Map<string, number[]>();
  let none = 0;
  for (const g of gs) {
    const best = g.rounds.reduce<Round | null>((b, r) => ((r.rolls ?? 0) > (b?.rolls ?? 0) ? r : b), null);
    if (!best || (best.rolls ?? 0) < 5) { none++; continue; }
    const k = `${best.round}|${best.level}`;
    count.set(k, [...(count.get(k) ?? []), best.rolls ?? 0]);
  }
  const n = gs.length || 1;
  return {
    rows: [...count.entries()].sort((a, b) => b[1].length - a[1].length).slice(0, 4).map(([k, v]) => {
      const [round, level] = k.split("|");
      return { round, level: Number(level), share: v.length / n, rolls: mean(v) };
    }),
    none: none / n,
  };
}

export function challengers(set: string | null): Challengers {
  const mine = inSet(set ?? "19").filter((g) => g.set === 19 || set === "all");
  const yours = perRound(mine);
  const them = theirs();
  const byCarry = group(mine, (g) => [g.carry_name ?? ""]);
  const comps = [...byCarry.entries()].filter(([c, ds]) => c && ds.length >= 3).map(([c, ds], i) => {
    const yr = perRound(ds), tr = theirs(i % 2 ? 1 : -1);
    return { carry: unitId(19, c), carry_name: c, mine: ds.length, theirs: 12 + i * 7, yours_rounds: yr, theirs_rounds: tr,
      gaps: gapsOf(yr, tr), your_place: mean(ds.map((d) => d.placement)) };
  });
  const thinTo = comps.length > 1 ? comps.splice(-1, 1) : [];
  return {
    games: 412, top4: 206, players: 37, set: 19, fetched_at: 1797821100,
    theirs: them, yours, mine: mine.length, gaps: gapsOf(yours, them),
    roll_theirs: { rows: [{ round: "4-1", level: 7, share: 0.34, rolls: 11 }, { round: "3-2", level: 6, share: 0.18, rolls: 9 },
      { round: "5-1", level: 8, share: 0.16, rolls: 13 }, { round: "4-2", level: 7, share: 0.09, rolls: 8 }], none: 0.07 },
    roll_yours: rolldowns(mine), avg_place: 4.5,
    comps, comps_thin: thinTo.map((c) => [c.carry, c.mine, 6, c.carry_name] as [string, number, number, string]),
  };
}

export const plan = () => PLAN;
export const quiz = () => [
  ...moments,
  { kind: "knowledge", title: "Items on a winning carry", prompt: "Challenger players on Smeech carry: which item do they build on the carry most?",
    choices: ["Thief's Gloves", "Sterak's Gage", "Blue Buff"], answer: 1,
    why: "Sterak's Gage is on 41% of their Smeech carry boards; then Hand Of Justice (21%), Edge of Night (21%)." },
  { kind: "knowledge", title: "What wins right now", prompt: "Over the last 14 days of challenger games, which carry placed best?",
    choices: ["Aphelios carry", "Smeech carry", "Gwen carry"], answer: 1,
    why: "Smeech carry: 2.05 average over 76 boards. Aphelios carry: 3.00; Gwen carry: 3.00." },
  { kind: "knowledge", title: "Level pace", prompt: "At round 4-1, which level are the players who finish top 4 in your lobbies on?",
    choices: ["Level 6", "Level 7", "Level 8"], answer: 1, why: "They average 6.8 at 4-1. You average 6.9." },
];
export const habitsFor = (_set: string | null) => habits;


// ---- /api/meta: what strong players play (generated), with your own result from the sample games ----
const r2 = (x: number) => Math.round(x * 100) / 100;
const metaUnit = (u: PoolUnit, stars = 2, items: string[] = []): MetaUnit =>
  ({ id: unitId(19, u.name), name: u.name, icon: null, cost: u.cost, stars, items: items.map(itemRef) });
const META_CARRIES = ["Jinx", "Aphelios", "Xayah", "Mel", "Ahri", "Gwen", "Smeech", "Ziggs"];
const GUIDE = [
  "Open strongest board: play the 2-costs you hit, sell for interest at 2-1.",
  "Slam the first carry item by 2-5 even if it is not the best one.",
  "Level to 8 on the round in the timeline, then roll to stabilise.",
  "Hold pairs of the carry; stop rolling at 50 gold once it is 2-star.",
];

/** /api/meta in the backend's own JSON shape (backend/app/meta.py); api/meta.ts maps it for the screen. */
export function meta(set: string | null): Record<string, any> {
  const r = rng(`meta-${set ?? "19"}`);
  const pool = SET19_UNITS;
  const mine = comps(set);
  const yoursFor = (carry: string) => {
    const hit = mine.filter((c) => c.carry === carry);
    if (!hit.length) return null;
    const games = hit.reduce((a, c) => a + c.games, 0);
    return { games, avg_place: r2(hit.reduce((a, c) => a + (c.avg_place ?? 0) * c.games, 0) / games) };
  };
  const cheap = pool.filter((u) => u.cost <= 2);
  const openers = Array.from({ length: 6 }, (_, i) => {
    const units = [...cheap].sort(() => r() - 0.5).slice(0, 3);
    const mineGames = i % 2 === 0 ? 1 + Math.floor(r() * 5) : 0;
    return {
      units: units.map((u, k) => metaUnit(u, k === 0 && r() < 0.5 ? 2 : 1, k === 0 ? [pick(r, ITEMS)] : [])),
      games: 12 + Math.floor(r() * 40), avg_place: r2(3.6 + i * 0.12 + r() * 0.2), top4_rate: r2(0.62 - i * 0.03),
      win_streak_rate: r2(0.2 + r() * 0.3),
      common_carousel_or_first_items: [0, 1].map((k) => ({ item: itemRef(pick(r, ITEMS)), games: 9 - k * 4, round: k ? "2-5" : "2-1" })),
      yours: mineGames ? { games: mineGames, avg_place: r2(3 + r() * 3) } : null,
    };
  });
  // Starters: boards grouped by the strongest unit at 2-1; partners carry how often they sat next to it.
  const starters = [...cheap].sort(() => r() - 0.5).slice(0, 6).map((lead, i) => {
    const partners = cheap.filter((u) => u !== lead).sort(() => r() - 0.5).slice(0, 2);
    return {
      key: unitId(19, lead.name),
      units: [{ ...metaUnit(lead, 2), share: 1 }, ...partners.map((u, k) => ({ ...metaUnit(u, 1), share: r2(0.6 - k * 0.25) }))],
      games: 6 + Math.floor(r() * 20), avg_place: r2(3.3 + i * 0.2 + r() * 0.2), top4_rate: r2(0.7 - i * 0.04),
      win_streak_rate: r2(0.25 + r() * 0.25),
      common_carousel_or_first_items: [{ item: itemRef(pick(r, ITEMS)), games: 3, round: "2-1" }],
      yours: i === 1 ? { games: 2, avg_place: 4.5 } : null,
    };
  }).sort((a, b) => a.avg_place - b.avg_place);
  const metaComps = META_CARRIES.map((name, i) => {
    const carry = pool.find((u) => u.name === name)!;
    const id = unitId(19, name);
    const core = pool.filter((u) => u.name !== name)
      .map((u) => ({ u, w: (u.traits.some((t) => carry.traits.includes(t)) ? 2 : 0) + r() }))
      .sort((a, b) => b.w - a.w).slice(0, 7).map((x) => x.u);
    const sets3 = Array.from({ length: 3 }, (_, k) => ({
      items: [pick(r, ITEMS), pick(r, ITEMS), pick(r, ITEMS)].map(itemRef),
      games: 30 - k * 8 + Math.floor(r() * 5), avg_place: r2(3.5 + k * 0.25 + r() * 0.2),
    }));
    const fast = carry.cost <= 3;
    const traitsList = traitsOf([carry, ...core], pool).slice(0, 5);
    const lvl = fast ? { lvl7: "3-5", lvl8: "4-5", lvl9: null } : { lvl7: "3-2", lvl8: "4-1", lvl9: "5-1" };
    const c = {
      carry: id, carry_name: name, carry_icon: null,
      core_units: [carry, ...core].map((u) => ({ ...metaUnit(u, u.cost <= 2 || u === carry ? 2 : 1), share: r2(0.6 + r() * 0.4) })),
      carry_items: sets3,
      other_items: core.slice(0, 2).map((u) => ({ unit: metaUnit(u), items: [pick(r, ITEMS), pick(r, ITEMS)].map(itemRef), games: 6 })),
      traits: traitsList,
      level_timing: { ...lvl, reached: { lvl7: 0.98, lvl8: 0.85, lvl9: fast ? 0.1 : 0.55 } },
      rolldown_round: fast ? "3-5" : "4-1", rolldown_level: fast ? 7 : 8,
      carry_stars: { two_plus: 0.9, three: fast ? 0.6 : 0.1 },
      games: 20 + Math.floor(r() * 90), avg_place: r2(3.7 + i * 0.11 + r() * 0.1), top4_rate: r2(0.6 - i * 0.02),
      games_with_boards: 18, play_rate: r2(0.04 + r() * 0.08),
      diamond_items: [pick(r, ITEMS), pick(r, ITEMS), pick(r, ITEMS)].map(itemRef),
      yours: yoursFor(id),
      guide: GUIDE.slice(0, 2 + (i % 3)),
    };
    return c;
  }).sort((a, b) => a.avg_place - b.avg_place);
  const metaItems = ITEMS.map((name) => ({
    ...itemRef(name), games: 30 + Math.floor(r() * 200), avg_place: r2(3.9 + r() * 0.8), top4_rate: r2(0.45 + r() * 0.2),
    best_holders: [...pool].sort(() => r() - 0.5).slice(0, 3).map((u) => ({
      ...metaUnit(u), games: 4 + Math.floor(r() * 30), avg_place: r2(3.4 + r() * 1.4),
    })).sort((a, b) => a.avg_place - b.avg_place),
    first_slam_rate: r2(r() * 0.2),
    diamond: { games: 5000 + Math.floor(r() * 90000), avg_place: r2(4.1 + r() * 0.6), top4_rate: r2(0.45 + r() * 0.15) },
  }));
  return {
    set: 19, label: "Set 19",
    sources: [
      { source: "MetaTFT challenger recordings (sample)", games: 186, games_with_boards: 120, fetched_at: "2026-12-21T09:00:00+00:00" },
      { source: "tactics.tools Diamond+ (sample)", games: 412000, fetched_at: "2026-12-20T18:00:00+00:00" },
      { source: "your games", games: summary(set).games, fetched_at: null },
    ],
    openers: openers.sort((a, b) => a.avg_place - b.avg_place), starters, comps: metaComps, items: metaItems,
  };
}
const REVIEW: GameReviewPage = {
  in_game: false, tapped: true, cells: true, patch: "19.2b", rules_patch: "19.2b",
  lines: [
    { kind: "augment", name: "Sample augment", at: "2-1", rule: "Sample rule one.", asks: "Two units in front.",
      question: "Were there exactly two units in row 1?", label: "Arithmetic", checked: "Cannot", did: "Exactly two units in row 1 in 7 of 17 fights.", seen: true },
    { kind: "augment", name: "Sample unwritten", at: "3-2", rule: null, asks: null, question: null, label: null, checked: null, did: "No rule for this yet.", seen: false },
    { kind: "encounter", name: "Sample encounter", at: null, rule: "Sample rule two.", asks: null,
      question: "Did you use the reroll?", label: "Opinion", checked: "Cannot", did: "Only you know.", seen: false },
    { kind: "placement", name: "Sample unit", at: null, rule: "Sample rule three.", asks: "Empty hexes around it.",
      question: "Did it have a neighbour?", label: "Arithmetic", checked: "No, but we can", did: "It had a neighbour in 0 of 8 fights.", seen: true },
  ],
};

// ---- Round 4: /api/lobby and /api/games/{id}/lobby (generated, in tftcoach/lobby.py's shape) ----
const LOBBY_CARRIES = [...META_CARRIES, "Kaisa", "Vayne", "Senna", "Jax", "Lucian", "Malzahar"];
const LOBBY_STAGES = ["3-2", "4-1", "4-5"];
const unitValue = (u: { cost?: number | null; stars?: number | null }) => (u.cost ?? 1) * 3 ** ((u.stars ?? 1) - 1);
const snapOf = (board: BoardUnit[], level: number | null) => ({
  level, two_stars: board.filter((u) => (u.stars ?? 1) >= 2).length, units: board.length,
  board_value: board.reduce((a, u) => a + unitValue(u), 0),
});
const st = (games: number, avg_place: number | null) => ({ games, avg_place, top4_rate: avg_place == null ? null : r2(Math.max(0, Math.min(1, (6 - avg_place) / 4))) });

export function lobby(set: string | null): Record<string, any> {
  const r = rng(`lobby-${set ?? "19"}`);
  const gs = inSet(set);
  const mine = comps(set);
  const n = gs.length;
  const others = n * 7;
  const carryRow = (name: string) => ({ carry: unitId(19, name), carry_name: name, icon: null });
  const lobby_meta = LOBBY_CARRIES.map((name, i) => {
    const id = unitId(19, name);
    const games = Math.max(2, Math.round((i < 4 ? 30 : 6) + r() * 30));
    const hit = mine.find((c) => c.carry === id);
    return {
      ...carryRow(name), play_rate: r2(games / Math.max(1, others)), ...st(games, r2(3.8 + r() * 1.4)),
      challenger: st(10 + Math.floor(r() * 60), r2(3.7 + r() * 1.2)), diamond: null,
      yours: hit ? st(hit.games, hit.avg_place) : null,
    };
  });
  // Open: strong and rare (score = strength x (1 - share) x your factor); one is never seen in his lobbies.
  const scored = [...lobby_meta.map((c) => ({
    ...carryRow(c.carry_name), strength: c.challenger.top4_rate, strength_from: "challenger", lobby_play_rate: c.play_rate,
    lobby_games: c.games, yours: c.yours ?? st(0, null), challenger: c.challenger, diamond: null,
  })), { ...carryRow("Zyra"), strength: 0.58, strength_from: "diamond", lobby_play_rate: 0, lobby_games: 0, yours: st(0, null),
    challenger: null, diamond: st(52000, 4.21) }]
    .map((c) => ({ ...c, score: r2((c.strength ?? 0) * (1 - c.lobby_play_rate) * 0.5) }));
  const open_comps = [...scored].sort((a, b) => b.score - a.score).slice(0, 5);
  const crowded_comps = scored.filter((c) => c.lobby_games).sort((a, b) => b.lobby_play_rate - a.lobby_play_rate).slice(0, 5);
  const bucket = (y: [number, number][], e: [number, number][]) => ({
    you: Object.fromEntries(["0", "1", "2+"].map((b, i) => [b, st(Math.round(n * y[i][0]), y[i][1])])),
    everyone: Object.fromEntries(["0", "1", "2+"].map((b, i) => [b, st(Math.round(others * e[i][0]), e[i][1])])),
    your_games_from_stage_boards: Math.round(n * 0.6),
  });
  const buckets = {
    "3-2": bucket([[0.55, 4.1], [0.3, 4.6], [0.15, 5.4]], [[0.6, 4.4], [0.3, 4.6], [0.1, 4.9]]),
    "4-1": bucket([[0.5, 4.05], [0.34, 4.8], [0.16, 5.7]], [[0.55, 4.3], [0.32, 4.6], [0.13, 5.0]]),
    end: bucket([[0.6, 4.2], [0.3, 4.7], [0.1, 5.5]], [[0.62, 4.4], [0.28, 4.6], [0.1, 4.8]]),
  };
  const above = [...lobby_meta].sort((a, b) => (a.avg_place ?? 9) - (b.avg_place ?? 9)).slice(0, 4);
  const avgStage = (level: number, two_stars: number, board_value: number) => ({ games: Math.round(n * 0.6), level, two_stars, units: Math.round(level), board_value });
  const you = { "3-2": avgStage(5.8, 2.1, 17.5), "4-1": avgStage(7.2, 3.4, 30.8), "4-5": avgStage(7.9, 4.3, 44.6) };
  return {
    set: 19, label: "Set 19", sources: { games: n, metatft_games: n, riot_games: 0 },
    games: n, players: others + n, stage_games: Math.round(n * 0.6),
    lobby_meta, open_comps, crowded_comps,
    contest: { buckets, rule: { stage: "4-1", compared: ["0", "2+"], cost_places: 1.65, counts: null,
      text: "With 2 or more others seen holding your carry at 4-1 you average 5.7 against 4.0 when none was seen with it (8 and 24 games). The data says pivot at 4-1 to Zyra." } },
    beat_you: {
      games: n,
      comps: above.map((c, k) => ({
        carry: c.carry, carry_name: c.carry_name, icon: null, times_above_you: 9 - k * 2, share_of_your_games: r2((9 - k * 2) / Math.max(1, n)),
        avg_place: r2(2.4 + k * 0.4),
        stages: { "3-2": avgStage(6, 3.8 - k * 0.2, 24 - k), "4-1": avgStage(7.8, 5, 43 - k), "4-5": avgStage(8.1, 6.2, 57 - k) },
      })),
      stages: Object.fromEntries(LOBBY_STAGES.map((s) => [s, { you: you[s as keyof typeof you], above_you: null, winners: null, difference: null }])),
    },
  };
}

export function gameLobby(id: string): Record<string, any> | null {
  const g = ALL.find((x) => x.match_id === id);
  if (!g) return null;
  const r = rng(`lobby-${id}`);
  const pool = g.set === 19 ? SET19_UNITS : SET18_UNITS;
  const contested = r() < 0.5 ? 0 : r() < 0.6 ? 1 : 2;
  const others = [1, 2, 3, 4, 5, 6, 7, 8].filter((p) => p !== g.placement);
  const myBoard = g.rounds[g.rounds.length - 1]?.board ?? [];
  const asUnit = (u: BoardUnit) => ({ id: u.unit, name: u.name, icon: u.icon ?? null, cost: u.cost ?? null, stars: u.stars ?? 1,
    items: (u.item_list ?? u.items.map((i) => (typeof i === "string" ? { id: i, name: i, icon: null } : i))) });
  const players = [
    { placement: g.placement, you: true, name: "You", carry: g.carry, carry_name: g.carry_name, icon: null,
      level: g.level_end, traits: g.traits, units: myBoard.map(asUnit), board_value: snapOf(myBoard, null).board_value, contested_with_you: false },
    ...others.map((placement, k) => {
      const carry = k < contested ? pool.find((u) => unitId(g.set, u.name) === g.carry) ?? pick(r, pool) : pick(r, pool);
      const level = Math.max(6, Math.min(10, Math.round(9.4 - placement * 0.35 + (r() - 0.5))));
      const rest = pool.filter((u) => u !== carry).sort(() => r() - 0.5).slice(0, level - 1);
      const units = [carry, ...rest].map((u, j) =>
        boardUnit(g.set, u, j === 0 ? (placement <= 2 ? 3 : 2) : r() < 0.4 ? 2 : 1, j === 0 ? [pick(r, ITEMS), pick(r, ITEMS), pick(r, ITEMS)] : j < 3 ? [pick(r, ITEMS)] : []));
      return { placement, you: false, name: `Player ${k + 1}`, carry: unitId(g.set, carry.name), carry_name: carry.name, icon: null,
        level, traits: traitsOf(units, pool), units: units.map(asUnit), board_value: snapOf(units, null).board_value, contested_with_you: k < contested };
    }),
  ].sort((a, b) => a.placement - b.placement);
  const rounds = g.rounds.filter((x) => LOBBY_STAGES.includes(x.round));
  const top = players.find((p) => (g.placement === 1 ? p.placement === 2 : p.placement === 1))!;
  return {
    match_id: id, set: g.set, source: "metatft", your_carry: g.carry, players,
    compared_with: top.name, compared_with_placement: top.placement,
    timeline: rounds.map((x) => {
      const s = snapOf(x.board, x.level);
      return { round: x.round, you: s,
        them: { level: (s.level ?? 6) + (r() < 0.5 ? 1 : 0), two_stars: s.two_stars + 1 + Math.floor(r() * 2), units: s.units + 1, board_value: s.board_value + 6 + Math.floor(r() * 10) } };
    }),
  };
}

/** Route a contract URL to its mock. Returns undefined for unknown routes. */
export function route(url: string): unknown {
  const u = new URL(url, "http://mock");
  const set = u.searchParams.get("set");
  const limit = u.searchParams.get("limit");
  const p = u.pathname.replace(/\/+$/, "");
  if (/^\/api\/games\/.+\/review$/.test(p)) return REVIEW;
  const lm = p.match(/^\/api\/games\/(.+)\/lobby$/);
  if (lm) return gameLobby(decodeURIComponent(lm[1])) ?? undefined;
  const m = p.match(/^\/api\/games\/(.+)$/);
  if (m) return game(decodeURIComponent(m[1])) ?? undefined;
  switch (p) {
    case "/api/health": return { ok: true, mock: true };
    case "/api/sets": return sets();
    case "/api/summary": return summary(set);
    case "/api/games": return games(set, limit ? Number(limit) : null);
    case "/api/units": return units(set);
    case "/api/items": return items(set);
    case "/api/profile": return profile(set);
    case "/api/meta": return meta(set);
    case "/api/global": return globalStats();
    case "/api/global/ranks": return rankStats();
    case "/api/lobby": return lobby(set);
    case "/api/comps": return comps(set);
    case "/api/traits": return traits(set);
    case "/api/augments": return augments(set);
    case "/api/challengers": return challengers(set);
    case "/api/plan": return plan();
    case "/api/quiz": return quiz();
    case "/api/habits": return habitsFor(set);
    case "/api/tempo": return tempo(set);
    case "/api/two-habits": return TWO_HABITS;
    case "/api/after-game": return AFTER_GAME;
    case "/api/pregame": return PREGAME;
    default: return undefined;
  }
}
