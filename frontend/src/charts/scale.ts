// Scale helpers for the hand-built SVG charts.

export type Scale = (v: number) => number;

export function linear(d0: number, d1: number, r0: number, r1: number): Scale {
  const span = d1 - d0 || 1;
  return (v) => r0 + ((v - d0) / span) * (r1 - r0);
}

export function extent(values: (number | null | undefined)[]): [number, number] | null {
  let lo = Infinity, hi = -Infinity;
  for (const v of values) if (v != null && isFinite(v)) { lo = Math.min(lo, v); hi = Math.max(hi, v); }
  return lo === Infinity ? null : [lo, hi];
}

/** "Nice" round ticks covering [min, max], about `count` of them. */
export function niceTicks(min: number, max: number, count = 5): number[] {
  if (min === max) { min -= 1; max += 1; }
  const raw = (max - min) / Math.max(1, count);
  const mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw) ?? 10 * mag;
  const start = Math.floor(min / step) * step;
  const end = Math.ceil(max / step) * step;
  const out: number[] = [];
  for (let v = start; v <= end + step / 2; v += step) out.push(Number(v.toFixed(10)));
  return out;
}

/** Domain padded out to nice ticks, always including `include` values (e.g. 0). */
export function niceDomain(values: (number | null | undefined)[], include: number[] = [], count = 4): [number, number, number[]] {
  const e = extent([...values, ...include]) ?? [0, 1];
  const ticks = niceTicks(e[0], e[1], count);
  return [ticks[0], ticks[ticks.length - 1], ticks];
}

/** Show at most `max` evenly spaced category labels (always the first and last). */
export function thinLabels(n: number, max: number): Set<number> {
  const keep = new Set<number>();
  if (n <= 0) return keep;
  const step = Math.max(1, Math.ceil(n / Math.max(1, max)));
  for (let i = 0; i < n; i += step) keep.add(i);
  const prev = Math.floor((n - 1) / step) * step;
  if (prev !== n - 1 && prev !== 0 && n - 1 - prev < step * 0.6) keep.delete(prev);
  keep.add(n - 1);
  return keep;
}

/** Path for a vertical bar with a 4px rounded data end and a square baseline. */
export function barPath(x: number, w: number, yBase: number, yEnd: number, r = 4): string {
  const h = yBase - yEnd;
  if (Math.abs(h) < 0.5) return "";
  const up = h > 0;
  const rr = Math.min(r, w / 2, Math.abs(h));
  if (up) {
    return `M${x},${yBase}V${yEnd + rr}Q${x},${yEnd} ${x + rr},${yEnd}H${x + w - rr}Q${x + w},${yEnd} ${x + w},${yEnd + rr}V${yBase}Z`;
  }
  return `M${x},${yBase}V${yEnd - rr}Q${x},${yEnd} ${x + rr},${yEnd}H${x + w - rr}Q${x + w},${yEnd} ${x + w},${yEnd - rr}V${yBase}Z`;
}
