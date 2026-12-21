// Row-based charts built from HTML + small SVG tracks, so long names wrap and widths need no measuring.
import { useState, type ReactNode } from "react";
import { Tooltip, type TipRow } from "./Tooltip";

export function Legend({ items }: { items: { label: string; color: string; dashed?: boolean; ring?: boolean }[] }) {
  return (
    <ul className="legend">
      {items.map((it) => (
        <li key={it.label}>
          <span className={it.dashed ? "swatch line dashed" : it.ring ? "swatch ring" : "swatch"} style={it.dashed || it.ring ? { borderColor: it.color } : { background: it.color }} />
          {it.label}
        </li>
      ))}
    </ul>
  );
}

export interface DotRow {
  key: string;
  label: ReactNode;
  name: string;
  value: number | null;
  tip: TipRow[];
}

const pos = (v: number, lo: number, hi: number) => `${(((Math.min(hi, Math.max(lo, v)) - lo) / (hi - lo)) * 100).toFixed(2)}%`;

/** Average place on a 1-8 track, a dashed 4.5 reference, and a stem from 4.5 to the dot. */
export function PlaceDots({ rows, refValue = 4.5, refLabel = "4.5, an even result", ariaLabel }: {
  rows: DotRow[]; refValue?: number; refLabel?: string; ariaLabel: string;
}) {
  const [hover, setHover] = useState<number | null>(null);
  const lo = 1, hi = 8;
  return (
    <div className="dots" role="img" aria-label={ariaLabel}>
      <div className="dots-row dots-axis" aria-hidden="true">
        <span />
        <div className="dots-track">
          {[1, 2, 3, 4, 5, 6, 7, 8].map((t) => (
            <span key={t} className="tick" style={{ left: pos(t, lo, hi) }}>{t}</span>
          ))}
        </div>
        <span />
      </div>
      {rows.map((r, i) => (
        <div className={hover === i ? "dots-row on" : "dots-row"} key={r.key}
          onPointerEnter={() => setHover(i)} onPointerLeave={() => setHover(null)}>
          <span className="dots-label">{r.label}</span>
          <div className="dots-track">
            <svg width="100%" height="28" aria-hidden="true">
              <line className="grid" x1="0" x2="100%" y1="14" y2="14" />
              <line className="ref" x1={pos(refValue, lo, hi)} x2={pos(refValue, lo, hi)} y1="2" y2="26" />
              {r.value != null && (
                <>
                  <line x1={pos(refValue, lo, hi)} x2={pos(r.value, lo, hi)} y1="14" y2="14" stroke="var(--c1)" strokeWidth="2" />
                  <circle className="marker" cx={pos(r.value, lo, hi)} cy="14" r="5.5" fill="var(--c1)" />
                </>
              )}
            </svg>
            {hover === i && (
              <Tooltip x={0} width={1} top={30} title={r.name} rows={r.tip} />
            )}
          </div>
          <span className="dots-value">{r.value == null ? "—" : r.value.toFixed(2)}</span>
        </div>
      ))}
      <div className="dots-row dots-foot" aria-hidden="true">
        <span />
        <div className="dots-track"><span className="muted small">← better place · dashed line = {refLabel} · worse place →</span></div>
        <span />
      </div>
    </div>
  );
}

export interface StackRow {
  key: string;
  label: ReactNode;
  name: string;
  total: number;
  segments: { label: string; value: number; color: string }[];
}

/** 100% stacked bars: each row splits into segments, 2px surface gap between them. */
export function StackedRows({ rows, ariaLabel }: { rows: StackRow[]; ariaLabel: string }) {
  const [hover, setHover] = useState<number | null>(null);
  return (
    <div className="stack" role="img" aria-label={ariaLabel}>
      {rows.map((r, i) => (
        <div className="stack-row" key={r.key} onPointerEnter={() => setHover(i)} onPointerLeave={() => setHover(null)}>
          <span className="dots-label">{r.label}</span>
          <div className="stack-track">
            <div className="stack-bar">
              {r.segments.filter((s) => s.value > 0).map((s) => (
                <span key={s.label} style={{ flexGrow: s.value, background: s.color }} />
              ))}
            </div>
            {hover === i && (
              <Tooltip x={0} width={1} top={30} title={`${r.name} · ${r.total} games`}
                rows={r.segments.map((s) => ({ color: s.color, label: s.label, value: `${s.value} (${Math.round((s.value / Math.max(1, r.total)) * 100)}%)` }))} />
            )}
          </div>
          <span className="dots-value">{r.total}</span>
        </div>
      ))}
    </div>
  );
}

export interface PairRow {
  key: string;
  label: ReactNode;
  name: string;
  /** The highlighted value (filled dot). */
  a: number | null;
  /** The comparison value (hollow ring). */
  b: number | null;
  tip: TipRow[];
}

/** Two average places per row on one 1-8 track: a filled dot (a) and a hollow ring (b), joined by a stem. */
export function PairDots({ rows, ariaLabel, aColor = "var(--c1)", bColor = "var(--ink-2)" }: {
  rows: PairRow[]; ariaLabel: string; aColor?: string; bColor?: string;
}) {
  const [hover, setHover] = useState<number | null>(null);
  const lo = 1, hi = 8;
  return (
    <div className="dots" role="img" aria-label={ariaLabel}>
      <div className="dots-row dots-axis" aria-hidden="true">
        <span />
        <div className="dots-track">
          {[1, 2, 3, 4, 5, 6, 7, 8].map((t) => <span key={t} className="tick" style={{ left: pos(t, lo, hi) }}>{t}</span>)}
        </div>
        <span />
      </div>
      {rows.map((r, i) => (
        <div className={hover === i ? "dots-row on" : "dots-row"} key={r.key}
          onPointerEnter={() => setHover(i)} onPointerLeave={() => setHover(null)}>
          <span className="dots-label">{r.label}</span>
          <div className="dots-track">
            <svg width="100%" height="28" aria-hidden="true">
              <line className="grid" x1="0" x2="100%" y1="14" y2="14" />
              {r.a != null && r.b != null && (
                <line x1={pos(r.a, lo, hi)} x2={pos(r.b, lo, hi)} y1="14" y2="14" stroke="var(--ink-3)" strokeWidth="2" />
              )}
              {r.b != null && <circle cx={pos(r.b, lo, hi)} cy="14" r="5" fill="var(--surface)" stroke={bColor} strokeWidth="2" />}
              {r.a != null && <circle className="marker" cx={pos(r.a, lo, hi)} cy="14" r="5.5" fill={aColor} />}
            </svg>
            {hover === i && <Tooltip x={0} width={1} top={30} title={r.name} rows={r.tip} />}
          </div>
          <span className="dots-value">{r.a == null ? "—" : r.a.toFixed(2)}</span>
        </div>
      ))}
      <div className="dots-row dots-foot" aria-hidden="true">
        <span />
        <div className="dots-track"><span className="muted small">← better place · worse place →</span></div>
        <span />
      </div>
    </div>
  );
}
