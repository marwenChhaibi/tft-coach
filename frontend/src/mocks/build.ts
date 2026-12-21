// A mock backend that follows the API contract exactly. Games, places, comps and top findings are
// real (raw.ts); boards, traits, augments and most round timelines are generated from a seed per
// game so every screen has plausible data before the backend lands.
import type {
  Advice, BoardUnit, Challengers, CompStat, Finding, GameDetail, GameRow, ItemStat, NamedStat, Profile, Ref, Round, RoundAvg,
  SetInfo, Summary,
  Trait, UnitStat,
} from "../api/types";
import { RAW_GAMES } from "./raw";
import { AUGMENTS, ITEMS, SET18_UNITS, SET19_UNITS, type PoolUnit } from "./pools";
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
  return { ...row(g), rounds: g.rounds, findings: g.findings, debrief: g.debrief };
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
    rank_at: 1797841200,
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

/** Route a contract URL to its mock. Returns undefined for unknown routes. */
export function route(url: string): unknown {
  const u = new URL(url, "http://mock");
  const set = u.searchParams.get("set");
  const limit = u.searchParams.get("limit");
  const p = u.pathname.replace(/\/+$/, "");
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
    case "/api/comps": return comps(set);
    case "/api/traits": return traits(set);
    case "/api/augments": return augments(set);
    case "/api/challengers": return challengers(set);
    case "/api/plan": return plan();
    case "/api/quiz": return quiz();
    case "/api/habits": return habitsFor(set);
    default: return undefined;
  }
}
