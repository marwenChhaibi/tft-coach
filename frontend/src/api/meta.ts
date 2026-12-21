// Maps /api/meta (backend/app/meta.py) onto the shapes in types.ts. The backend sends:
// - comps keyed by carry: carry is an id with carry_name / carry_icon, the carry also sits in core_units
//   (that is where its cost and stars come from), stats are flat on the comp,
//   level_timing is {lvl7: "3-5", ..., reached: {lvl7: 0.9, ...}};
// - openers with common_carousel_or_first_items and win_streak_rate;
// - items with their own stats flat, best_holders as flat units, and a diamond block;
// - sources as {source, games, fetched_at}.
// The nested forms (carry object, stats object, level_timing {"7": ...} or [{level, round}], holders
// [{unit, ...}], sources as {name} or plain strings) are accepted too.
import type { Meta, MetaComp, MetaItem, MetaOpener, MetaSource, MetaStats, MetaUnit } from "./types";

type Loose = Record<string, any>;

const num = (x: unknown): number | null => (typeof x === "number" && Number.isFinite(x) ? x : null);

/** A rate as a 0-1 share; some sources send a percent (57.48), which is read as one. */
const share = (x: unknown): number | null => { const n = num(x); return n != null && n > 1 ? n / 100 : n; };

const stats = (x: Loose | null | undefined): MetaStats | null =>
  x && typeof x.games === "number"
    ? { games: x.games, avg_place: num(x.avg_place), top4_rate: share(x.top4_rate) }
    : null;

export function unitOf(x: Loose | string | null | undefined, name?: string | null, icon?: string | null): MetaUnit {
  if (x && typeof x === "object") return { ...x, id: x.id ?? x.unit ?? x.name, name: x.name ?? x.id ?? x.unit } as MetaUnit;
  const id = x ?? name ?? "?";
  return { id, name: name ?? id, icon: icon ?? null };
}

const level = (k: string) => k.replace(/^lvl/i, "");

/** {lvl7: "3-5", reached: {...}}, {"7": "3-5"} or [{level, round}] → {"7": "3-5"} and the reached shares. */
function timing(x: unknown): { at: Record<string, string | null>; reached: Record<string, number> } {
  if (Array.isArray(x)) return { at: Object.fromEntries(x.map((t: Loose) => [String(t.level), t.round ?? null])), reached: {} };
  if (!x || typeof x !== "object") return { at: {}, reached: {} };
  const { reached, ...rest } = x as Loose;
  return {
    at: Object.fromEntries(Object.entries(rest).map(([k, v]) => [level(k), (v as string | null) ?? null])),
    reached: Object.fromEntries(Object.entries((reached ?? {}) as Loose).map(([k, v]) => [level(k), Number(v)])),
  };
}

function comp(c: Loose): MetaComp {
  const base = unitOf(c.carry, c.carry_name, c.carry_icon);
  const core = (c.core_units ?? []).map((u: Loose | string) => unitOf(u));
  const inCore = core.find((u: MetaUnit) => u.id === base.id);
  const carry = inCore ? { ...inCore, ...base, cost: base.cost ?? inCore.cost, stars: base.stars ?? inCore.stars } : base;
  const t = timing(c.level_timing);
  return {
    key: c.key ?? carry.id,
    name: c.name ?? c.comp ?? carry.name,
    carry,
    core_units: core.filter((u: MetaUnit) => u.id !== carry.id),
    carry_items: (c.carry_items ?? []).map((s: Loose) => ({ items: s.items ?? [], ...(stats(s) ?? { games: 0, avg_place: null, top4_rate: null }) })),
    other_items: (c.other_items ?? []).map((o: Loose) => ({ unit: unitOf(o.unit, o.name, o.icon), items: o.items ?? [], games: o.games })),
    traits: c.traits ?? c.trait_list ?? [],
    level_timing: t.at,
    level_reached: t.reached,
    rolldown_round: c.rolldown_round ?? null,
    rolldown_level: num(c.rolldown_level),
    stats: stats(c.stats) ?? stats(c) ?? { games: 0, avg_place: null, top4_rate: null },
    play_rate: num(c.play_rate),
    diamond_items: c.diamond_items ?? [],
    yours: stats(c.yours),
    guide: Array.isArray(c.guide) ? c.guide : c.guide ? [String(c.guide)] : [],
  };
}

function opener(o: Loose): MetaOpener {
  const s = stats(o.stats) ?? stats(o) ?? { games: 0, avg_place: null, top4_rate: null };
  return {
    key: o.key,
    units: (o.units ?? []).map((u: Loose | string) => unitOf(u)),
    ...s,
    first_items: (o.first_items ?? o.common_carousel_or_first_items ?? []).map((f: Loose) => ({
      item: unitOf(f.item), games: f.games ?? 0, round: f.round ?? null,
    })),
    win_streak_rate: num(o.win_streak_rate),
    yours: stats(o.yours),
  };
}

function item(i: Loose): MetaItem {
  const holders = i.holders ?? i.best_holders ?? [];
  return {
    id: i.id, name: i.name ?? i.id, icon: i.icon ?? null,
    component: i.component,
    stats: stats(i.stats) ?? stats(i),
    diamond: stats(i.diamond),
    first_slam_rate: num(i.first_slam_rate),
    holders: holders.map((h: Loose) => ({
      unit: h.unit ? unitOf(h.unit, h.name, h.icon) : unitOf({ id: h.id, name: h.name, icon: h.icon, cost: h.cost }),
      ...(stats(h) ?? { games: 0, avg_place: null, top4_rate: null }),
    })),
  };
}

export function normalizeMeta(raw: Loose): Meta {
  return {
    set: raw.set,
    label: raw.label,
    sources: (raw.sources ?? []).map((s: Loose | string): MetaSource =>
      typeof s === "string" ? { name: s } : { ...s, name: s.name ?? s.source } as MetaSource),
    openers: (raw.openers ?? []).map(opener),
    starters: (raw.starters ?? []).map(opener),
    comps: (raw.comps ?? []).map(comp),
    items: (raw.items ?? []).map(item),
  };
}

/** "4-2" → 4.14: stage plus a fraction for the round (7 rounds a stage), for drawing on an axis. */
export function stageX(round: string | null | undefined): number | null {
  const m = round?.match(/^(\d+)-(\d+)$/);
  return m ? Number(m[1]) + (Number(m[2]) - 1) / 7 : null;
}

/** The best comp (by meta avg place) the player has fewer than `few` games on. */
export function tryNext(comps: MetaComp[], few = 3): MetaComp | null {
  const ranked = comps.filter((c) => c.stats.avg_place != null && c.stats.games > 0)
    .sort((a, b) => (a.stats.avg_place ?? 9) - (b.stats.avg_place ?? 9));
  return ranked.find((c) => (c.yours?.games ?? 0) < few) ?? null;
}
