// Vertical columns over categories, with a per-column tooltip. Columns are at most 24px wide with a
// 4px rounded data end; hit targets span the whole band so small columns are easy to hover.
import { useState } from "react";
import { barPath, linear, niceDomain, thinLabels } from "./scale";
import { useWidth } from "./useWidth";
import { Tooltip, type TipRow } from "./Tooltip";
import type { RefLine } from "./LineChart";

export interface Column {
  label: string;
  value: number | null;
  color: string;
  tip?: TipRow[];
}

interface Props {
  columns: Column[];
  height?: number;
  refs?: RefLine[];
  fmt?: (v: number) => string;
  ariaLabel: string;
  hover?: number | null;
  onHover?: (i: number | null) => void;
  tipTitle?: (i: number) => string;
  valueLabels?: boolean;
  maxBar?: number;
  /** Align the x positions with a LineChart's point positions (for synced small multiples). */
  pointAligned?: boolean;
}

const M = { top: 16, right: 14, bottom: 26, left: 36 };

export function ColumnChart({ columns, height = 200, refs = [], fmt = (v) => String(v), ariaLabel, hover: hoverProp,
  onHover, tipTitle, valueLabels, maxBar = 24, pointAligned }: Props) {
  const [wrap, width] = useWidth<HTMLDivElement>();
  const [own, setOwn] = useState<number | null>(null);
  const hover = hoverProp !== undefined ? hoverProp : own;
  const setHover = (i: number | null) => (onHover ? onHover(i) : setOwn(i));

  const n = columns.length;
  const [d0, d1, ticks] = niceDomain(columns.map((c) => c.value), [0, ...refs.map((r) => r.value)]);
  const iw = Math.max(10, width - M.left - M.right);
  const ih = height - M.top - M.bottom;
  const y = linear(d0, d1, M.top + ih, M.top);
  const band = pointAligned ? (n > 1 ? iw / (n - 1) : iw) : iw / Math.max(1, n);
  const cx = (i: number) => (pointAligned ? M.left + (n <= 1 ? iw / 2 : (i / (n - 1)) * iw) : M.left + band * (i + 0.5));
  const bw = Math.max(2, Math.min(maxBar, band - 2, band * 0.72));
  const shown = thinLabels(n, Math.max(2, Math.floor(iw / 40)));

  return (
    <div className="chart" ref={wrap}>
      <svg width={width} height={height} role="img" aria-label={ariaLabel}>
        {ticks.map((t) => (
          <g key={t}>
            <line className="grid" x1={M.left} x2={M.left + iw} y1={y(t)} y2={y(t)} />
            <text className="tick" x={M.left - 6} y={y(t)} dy="0.32em" textAnchor="end">{fmt(t)}</text>
          </g>
        ))}
        {columns.map((c, i) => (
          <g key={i} opacity={hover != null && hover !== i ? 0.55 : 1}>
            {c.value != null && <path d={barPath(cx(i) - bw / 2, bw, y(0), y(c.value))} fill={c.color} />}
            {valueLabels && c.value != null && (
              <text className="value-label" x={cx(i)} y={y(c.value) - 5} textAnchor="middle">{fmt(c.value)}</text>
            )}
          </g>
        ))}
        <line className="axis" x1={M.left} x2={M.left + iw} y1={y(0)} y2={y(0)} />
        {columns.map((c, i) => shown.has(i) && (
          <text key={i} className="tick" x={cx(i)} y={height - 8}
            textAnchor={pointAligned && i === 0 && n > 1 ? "start" : pointAligned && i === n - 1 && n > 1 ? "end" : "middle"}>{c.label}</text>
        ))}
        {refs.map((r) => (
          <g key={r.label}>
            <line className="ref" x1={M.left} x2={M.left + iw} y1={y(r.value)} y2={y(r.value)} />
            <text className="ref-label" x={M.left + iw} y={y(r.value) - 5} textAnchor="end">{r.label}</text>
          </g>
        ))}
        {hover != null && pointAligned && (
          <line className="crosshair" x1={cx(hover)} x2={cx(hover)} y1={M.top} y2={M.top + ih} />
        )}
        {columns.map((_, i) => (
          <rect key={i} data-testid="col-hit" x={cx(i) - Math.max(12, band / 2)} width={Math.max(24, band)} y={0} height={height}
            fill="transparent" onPointerEnter={() => setHover(i)} onPointerLeave={() => setHover(null)} />
        ))}
      </svg>
      {hover != null && hover < n && (
        <Tooltip x={cx(hover)} width={width} title={tipTitle ? tipTitle(hover) : columns[hover].label}
          rows={columns[hover].tip ?? [{ color: columns[hover].color, label: "Value", value: columns[hover].value == null ? "—" : fmt(columns[hover].value as number) }]} />
      )}
    </div>
  );
}
