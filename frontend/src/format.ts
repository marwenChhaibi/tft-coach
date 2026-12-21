import type { Ref } from "./api/types";
// Small formatting helpers, on the units the backend settled in API-NEEDS.md.

/**
 * A time from the API: an ISO string (ended_at, set first/last), epoch seconds (ended_ts, fetched_at)
 * or epoch milliseconds (plan `end`). Numbers past 1e12 can only be ms (1e12 seconds is year 33658).
 */
export function toDate(v: number | string | null | undefined): Date | null {
  if (v == null || v === "") return null;
  const d = typeof v === "number" ? new Date(v > 1e12 ? v : v * 1000) : new Date(v);
  return isNaN(d.getTime()) ? null : d;
}

const dayFmt = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short" });
const dayYearFmt = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric" });
const timeFmt = new Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit" });

export function fmtDay(v: number | string | null | undefined, year = false): string {
  const d = toDate(v);
  return d ? (year ? dayYearFmt : dayFmt).format(d) : "—";
}

export function fmtDateTime(v: number | string | null | undefined): string {
  const d = toDate(v);
  return d ? `${dayFmt.format(d)}, ${timeFmt.format(d)}` : "—";
}

export const fmtPlace = (x: number | null | undefined) => (x == null ? "—" : x.toFixed(2));
export const fmtPct = (x: number | null | undefined, dp = 0) => (x == null ? "—" : `${(x * 100).toFixed(dp)}%`);
export const fmtNum = (x: number | null | undefined, dp = 0) => (x == null ? "—" : x.toFixed(dp));

export function ordinal(n: number): string {
  const s = ["th", "st", "nd", "rd"];
  const v = n % 100;
  return n + (s[(v - 20) % 10] || s[v] || s[0]);
}

/** "TFT19_DrMundo" -> "Dr Mundo"; used when the API gives an id but no display name. */
export function prettyId(id: string | null | undefined): string {
  if (!id) return "—";
  const bare = id.replace(/^TFT\d*_?/i, "").replace(/^(Set\d+_)/i, "");
  return bare.replace(/_/g, " ").replace(/([a-z])([A-Z])/g, "$1 $2").trim() || id;
}

/** A trait's colour from Riot's `style`: 1 bronze, 2 silver, 3 gold, 4 prismatic. */
export function styleName(style: number | null | undefined): string {
  return ["", "bronze", "silver", "gold", "prismatic"][style ?? 0] ?? "";
}

/** A finding's cost: HP lost in its rounds. */
export function fmtCost(hp: number | null | undefined): string | null {
  return hp ? `−${Math.abs(hp)} HP` : null;
}

/** A debrief line split into plain and **bold** parts. */
export type Rich = { text: string; bold: boolean }[];

/** The debrief is Markdown text: "- " bullet lines, sometimes **bold**. Never rendered as HTML. */
export function debriefLines(raw: string | null | undefined): Rich[] {
  if (!raw) return [];
  return raw
    .split(/\n+/)
    .map((l) => l.replace(/^\s*(?:[-*•]|\d+[.)])\s+/, "").trim())
    .filter(Boolean)
    .map((l) => l.split(/\*\*(.+?)\*\*/).map((text, i) => ({ text, bold: i % 2 === 1 })).filter((p) => p.text));
}

/** An item or augment as a ref: Round 1 sends plain names, Round 2 sends {id, name, icon}. */
export const asRef = (x: string | Ref): Ref => (typeof x === "string" ? { id: x, name: x, icon: null } : x);

/** "GOLD" + "II" → "Gold II"; Master and up have no division. */
export function rankName(tier: string, division?: string | null): string {
  const t = tier.charAt(0).toUpperCase() + tier.slice(1).toLowerCase();
  return division && !/^(MASTER|GRANDMASTER|CHALLENGER)$/i.test(tier) ? `${t} ${division}` : t;
}

/** Places a habit costs: "0.45 places"; null stays unmeasured. */
export const fmtPlaces = (x: number | null | undefined) =>
  x == null ? null : `${Math.abs(x).toFixed(2)} place${Math.abs(x) === 1 ? "" : "s"}`;
