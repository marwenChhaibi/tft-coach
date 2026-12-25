// /api/global in the backend's shape (backend/app/global_stats.py), generated from the sample pools.
import type { GlobalStats, RankResult, RankStats } from "../api/global";
import { ITEMS, SET19_UNITS } from "./pools";

const COMPONENTS = ["B.F. Sword", "Chain Vest", "Giant's Belt", "Needlessly Large Rod", "Negatron Cloak", "Recurve Bow", "Sparring Gloves", "Tear of the Goddess"];
const ref = (name: string) => ({ id: name, name, icon: null });
const names = SET19_UNITS.map((u) => u.name);
const pick = (from: number, n: number) => Array.from({ length: n }, (_, i) => names[(from + i) % names.length]);
const pairs = COMPONENTS.flatMap((a, i) => COMPONENTS.slice(i).map((b) => [a, b] as const));
const recipe = pairs.slice(0, ITEMS.length).map(([a, b], i) => ({ id: ITEMS[i], a, b, gain: Math.round((0.2 - i * 0.02) * 100) / 100 }));

export function globalStats(): GlobalStats {
  const comps = [0, 3, 6, 9].map((from, i) => ({
    id: String(i + 1), label: `${names[from]} comp`, carry: names[from], units: pick(from, 8), games: 40000 - i * 9000, share: 0.25,
    avg: 4.1 + i * 0.1, style: i % 2 ? "Fast 8" : "lvl 6", reach: { "6": "3-2", "7": "4-5", "8": "5-5" }, less_played: i === 3,
    ranks: {
      GOLD: { games: 90000 - i * 20000, share: 0.25, avg: 4 + i * 0.1, less_played: i === 3 },
      PLATINUM: { games: 50000 - i * 10000, share: 0.25, avg: 4.4 - i * 0.1, less_played: i === 2 },
      MASTER: { games: 2000 - i * 400, share: 0.25, avg: i === 3 ? null : 4.5, less_played: false },
    },
    openers: [4, 5, 6, 7].map((level) => ({ level, units: pick(from, level), games: 5000, avg: 4.2, win: 0.6 })),
    builds: [{ unit: names[from], items: ITEMS.slice(i, i + 3), games: 3000, avg: 4 }],
    others: [0, 3, 6, 9].flatMap((_, j) => (j === i ? [] : [{ comp: String(j + 1), shared: pick(from, 4), add: pick(from + 8, 2), components: 4, avg: 4.1 + j * 0.1 }])).slice(0, 2),
  }));
  const holder = (i: number, gain: number) => ({ unit: names[i % names.length], gain, games: 1500 });
  return {
    set: 19, source: "MetaTFT", games: 112000, fetched_at: "2026-12-22T08:00:00+00:00", error: null, comps, your_rank: "PLATINUM", scope: { id: "DIAMOND+", label: "Diamond and up" },
    ranks: [{ id: "GOLD", label: "Gold", games: 240000 }, { id: "PLATINUM", label: "Platinum", games: 140000 }, { id: "MASTER", label: "Master and up", games: 5600 }],
    levels: [4, 5, 6, 7, 8, 9, 10].map((level) => {
      const held = level < 8;
      const next = held && level < 7 ? 0.62 : null;
      return {
        level, kind: held ? "held" as const : "final" as const, min_games: held ? 1000 : 300, total: 14,
        boards: Array.from({ length: 14 }, (_, i) => ({
          units: pick(i, level), games: 9000 - i * 300, avg: held ? 4.1 : 2 + i * 0.1, win: held ? 0.75 - i * 0.01 : null,
          ends: [{ comp: String((i % 4) + 1), games: 6000, avg: 4 }],
          next: level === 10 ? [] : [{ units: pick(i, level + 1), add: pick(i + level, 1), drop: [], games: 3000, avg: 3.9, win: next }],
        })),
      };
    }),
    components: COMPONENTS.map((id, i) => ({
      id, gain: 0.02, games: 50000, champions: [holder(i, 0.21), holder(i + 1, 0.08)],
      items: recipe.filter((r) => r.a === id || r.b === id).map((r) => ({
        id: r.id, other: r.a === id ? r.b : r.a, gain: r.gain, games: 9000, holders: r.gain > 0 ? [holder(i + 2, 0.15)] : [],
      })),
    })),
    champions: names.map((unit, i) => ({
      unit, games: 20000 - i * 500, avg: 4 + i * 0.03,
      components: COMPONENTS.map((id, j) => ({ id, gain: Math.round((0.15 - j * 0.04) * 100) / 100, games: (20000 - i * 500) * (j === 3 ? 0.9 : 0.2) })),
      items: ITEMS.slice(0, 6).map((id, j) => ({ id, gain: Math.round((0.1 - j * 0.03) * 100) / 100, games: 2000 })),
      builds: [{ items: ITEMS.slice(i % 10, (i % 10) + 3), games: 2500, avg: 3.8 }],
    })),
    units: Object.fromEntries(SET19_UNITS.map((u) => [u.name, { ...ref(u.name), cost: u.cost }])),
    items: Object.fromEntries([...ITEMS, ...COMPONENTS].map((n) => [n, ref(n)])),
  };
}

/** /api/global/ranks in the backend's shape (backend/app/rank_stats.py). In Gold the order is turned round. */
export function rankStats(): RankStats {
  const per = (n: number) => ({ units: n, items: n * 0.8, traits: n * 0.9 });
  const line = (i: number, of: number): Record<string, RankResult> => {
    const res = (avg: number, games: number, boards: number): RankResult => ({
      games, per_board: Math.round((games / boards) * 1e4) / 1e4, avg: Math.round(avg * 100) / 100, top4: 0.6 - i * 0.005, win: 0.15 - i * 0.002,
    });
    return {
      all: res(4 + i * 0.03, 200000 - i * 4000, 900000), GOLD: res(4 + (of - i) * 0.03, 90000 - i * 2000, 400000),
      PLATINUM: res(3.9 + i * 0.03, 60000 - i * 1500, 300000),
      MASTER: i ? { games: 700, per_board: 0.07, avg: null, top4: null, win: null } : res(4.2, 3000, 10000),
    };
  };
  const traits = [...new Set(SET19_UNITS.flatMap((u) => u.traits))].flatMap((name, t) => [1, 2].map((step) => ({
    ...ref(name), key: `${name}_${step}`, step, steps: 2, units: t % 2 ? null : step * 2, style: t % 2 ? null : step, at: line(t * 2 + 2 - step, 20),
  })));
  return {
    set: 19, patch: "19.2b", days: 3, source: "MetaTFT", min_games: 1000, boards: per(900000), your_rank: "PLATINUM", fetched_at: "2026-12-22T08:00:00+00:00",
    ranks: [{ id: "GOLD", label: "Gold", boards: per(400000) }, { id: "PLATINUM", label: "Platinum", boards: per(300000) }, { id: "MASTER", label: "Master and up", boards: per(10000) }],
    units: SET19_UNITS.map((u, i) => ({ ...ref(u.name), key: u.name, cost: u.cost, at: line(i, SET19_UNITS.length) })),
    items: [...ITEMS.map((n, i) => ({ ...ref(n), key: n, group: "normal" as const, at: line(i, ITEMS.length) })),
      { ...ref("KDA Emblem"), key: "KDA Emblem", group: "emblem" as const, at: line(0, 1) }],
    traits,
  };
}
