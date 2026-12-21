// Small formatting helpers. The contract leaves some units open (see API-NEEDS.md), so these accept
// every shape the backend might send.

/** ended_at may be epoch ms, epoch seconds or an ISO string. */
export function toDate(v: number | string | null | undefined): Date | null {
  if (v == null || v === "") return null;
  if (typeof v === "number") return new Date(v < 1e12 ? v * 1000 : v);
  if (/^\d+$/.test(v)) return toDate(Number(v));
  const d = new Date(v);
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

/** A trait tier may be a number (1-4) or a name ("gold", "prismatic"). */
export function tierName(t: number | string | null | undefined): string {
  if (t == null) return "";
  if (typeof t === "string" && !/^\d+$/.test(t)) return t.toLowerCase();
  return ["", "bronze", "silver", "gold", "prismatic"][Math.min(4, Math.max(0, Number(t)))] ?? "";
}

/** A finding's cost may be a string ("−55 HP") or a number of HP. */
export function fmtCost(c: string | number | null | undefined): string | null {
  if (c == null || c === "") return null;
  if (typeof c === "number") return `${c > 0 ? "−" : ""}${Math.abs(c)} HP`;
  return c;
}

/** Turn a debrief (plain "- " bullet text, or HTML) into plain bullet strings. Never renders HTML. */
export function debriefLines(raw: string | null | undefined): string[] {
  if (!raw) return [];
  let text = raw;
  if (/<[a-z][\s\S]*>/i.test(raw) && typeof DOMParser !== "undefined") {
    const doc = new DOMParser().parseFromString(raw, "text/html");
    const items = [...doc.querySelectorAll("li, p")].map((n) => n.textContent?.trim() ?? "").filter(Boolean);
    if (items.length) return items;
    text = doc.body.textContent ?? "";
  }
  return text
    .split(/\n+/)
    .map((l) => l.replace(/^\s*(?:[-*•]|\d+[.)])\s+/, "").trim())
    .filter(Boolean);
}

/** The habit rules plan.py writes; used when the API's habit has no `rule`. */
export function habitRule(key: string, pace?: Record<string, number>): string {
  const p = pace && Object.keys(pace).length
    ? Object.entries(pace).map(([s, lv]) => `${lv.toFixed(0)} at ${s}`).join(", ")
    : "";
  const rules: Record<string, string> = {
    streak: "Decide now: after 3 lost fights in a row with your health below the lobby's, the next gold goes into rolls or a level, not the bank.",
    levels: p ? `Keep the lobby's level pace: ${p}.` : "Keep up with the lobby's levels; do not fall a level behind.",
    ahead: "Levelling ahead only pays when the board wins. If you are ahead and still losing, roll for upgrades instead of the next level.",
    bank: "Interest stops at 50 gold. Going into a fight above 60 while losing is gold doing nothing.",
    empty: "Before each fight, count your units against your level: every slot filled.",
    held: "Slam components into items early; a component on the bench does nothing.",
    passed: "Buy copies of units you are keeping whenever you have 5+ gold.",
  };
  return rules[key] ?? "";
}
