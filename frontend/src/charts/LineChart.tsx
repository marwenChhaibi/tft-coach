// Line chart over categorical x (rounds, days) with a crosshair tooltip. Several charts can share
// one hover index (small multiples), so the crosshair moves through all of them together.
import { useState } from "react";
import { linear, niceDomain, thinLabels } from "./scale";
import { useWidth } from "./useWidth";
import { Tooltip } from "./Tooltip";

export interface LineSeries {
  key: string;
  label: string;
  color: string;
  values: (number | null)[];
  dashed?: boolean;
}

export interface RefLine {
  value: number;
  label: string;
}

interface Props {
  labels: string[];
  series: LineSeries[];
  height?: number;
  domain?: [number, number];
  include?: number[];
  invert?: boolean;
  refs?: RefLine[];
  fmt?: (v: number) => string;
  hover?: number | null;
  onHover?: (i: number | null) => void;
  ariaLabel: string;
  tipTitle?: (i: number) => string;
  markers?: boolean;
}

const M = { top: 12, right: 14, bottom: 26, left: 36 };

export function LineChart({
  labels, series, height = 200, domain, include = [], invert, refs = [], fmt = (v) => String(Math.round(v * 100) / 100),
  hover: hoverProp, onHover, ariaLabel, tipTitle, markers,
}: Props) {
  const [wrap, width] = useWidth<HTMLDivElement>();
  const [own, setOwn] = useState<number | null>(null);
  const hover = hoverProp !== undefined ? hoverProp : own;
  const setHover = (i: number | null) => (onHover ? onHover(i) : setOwn(i));

  const all = series.flatMap((s) => s.values);
  const [d0, d1, ticks] = domain
    ? [domain[0], domain[1], niceTicksIn(domain)]
    : niceDomain(all, [...include, ...refs.map((r) => r.value)]);
  const iw = Math.max(10, width - M.left - M.right);
  const ih = height - M.top - M.bottom;
  const n = labels.length;
  const x = (i: number) => M.left + (n <= 1 ? iw / 2 : (i / (n - 1)) * iw);
  const y = invert ? linear(d0, d1, M.top, M.top + ih) : linear(d0, d1, M.top + ih, M.top);
  const shown = thinLabels(n, Math.max(2, Math.floor(iw / 46)));

  const path = (vals: (number | null)[]) => {
    let d = "";
    let pen = false;
    vals.forEach((v, i) => {
      if (v == null) { pen = false; return; }
      d += `${pen ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`;
      pen = true;
    });
    return d;
  };

  const onMove = (e: React.PointerEvent<SVGRectElement>) => {
    const box = e.currentTarget.getBoundingClientRect();
    const px = e.clientX - box.left;
    const i = n <= 1 ? 0 : Math.round((px / Math.max(1, box.width)) * (n - 1));
    setHover(Math.max(0, Math.min(n - 1, i)));
  };

  return (
    <div className="chart" ref={wrap}>
      <svg width={width} height={height} role="img" aria-label={ariaLabel}>
        {ticks.map((t) => (
          <g key={t}>
            <line className="grid" x1={M.left} x2={M.left + iw} y1={y(t)} y2={y(t)} />
            <text className="tick" x={M.left - 6} y={y(t)} dy="0.32em" textAnchor="end">{fmt(t)}</text>
          </g>
        ))}
        <line className="axis" x1={M.left} x2={M.left + iw} y1={invert ? M.top : M.top + ih} y2={invert ? M.top : M.top + ih} />
        {labels.map((l, i) => shown.has(i) && (
          <text key={i} className="tick" x={x(i)} y={height - 8} textAnchor={i === 0 && n > 1 ? "start" : i === n - 1 && n > 1 ? "end" : "middle"}>{l}</text>
        ))}
        {refs.map((r) => (
          <g key={r.label}>
            <line className="ref" x1={M.left} x2={M.left + iw} y1={y(r.value)} y2={y(r.value)} />
            <text className="ref-label" x={M.left + iw} y={y(r.value) - 5} textAnchor="end">{r.label}</text>
          </g>
        ))}
        {series.map((s) => (
          <path key={s.key} d={path(s.values)} fill="none" stroke={s.color} strokeWidth={2}
            strokeDasharray={s.dashed ? "5 4" : undefined} strokeLinejoin="round" strokeLinecap="round" />
        ))}
        {markers && series.map((s) => s.values.map((v, i) => v != null && hover !== i && (
          <circle key={`${s.key}${i}`} cx={x(i)} cy={y(v)} r={3} fill={s.color} />
        )))}
        {hover != null && hover < n && (
          <g>
            <line className="crosshair" x1={x(hover)} x2={x(hover)} y1={M.top} y2={M.top + ih} />
            {series.map((s) => s.values[hover] != null && (
              <circle key={s.key} className="marker" cx={x(hover)} cy={y(s.values[hover] as number)} r={5} fill={s.color} />
            ))}
          </g>
        )}
        <rect x={M.left} y={0} width={iw} height={height} fill="transparent"
          onPointerMove={onMove} onPointerLeave={() => setHover(null)} style={{ cursor: "crosshair" }} />
      </svg>
      {hover != null && hover < n && (
        <Tooltip x={x(hover)} width={width} title={tipTitle ? tipTitle(hover) : labels[hover]}
          rows={series.map((s) => ({ color: s.color, label: s.label, value: s.values[hover] == null ? "—" : fmt(s.values[hover] as number) }))} />
      )}
    </div>
  );
}

function niceTicksIn([a, b]: [number, number]): number[] {
  const span = b - a;
  const step = span <= 8 ? 1 : span <= 20 ? 5 : span <= 60 ? 10 : span <= 120 ? 25 : 50;
  const out: number[] = [];
  for (let v = Math.ceil(a / step) * step; v <= b + 1e-9; v += step) out.push(v);
  return out;
}
