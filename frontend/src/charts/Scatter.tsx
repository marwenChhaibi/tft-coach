// Scatter of points on two linear axes, with dashed median guides, selective direct labels and a
// per-point hover tooltip. Labels that would collide with one already placed are dropped.
import { useState } from "react";
import { linear, niceDomain } from "./scale";
import { Tooltip, type TipRow } from "./Tooltip";
import { useWidth } from "./useWidth";

export interface ScatterPoint {
  key: string;
  name: string;
  x: number;
  y: number;
  color: string;
  /** Direct label drawn next to the point. */
  label?: string;
  tip: TipRow[];
}

const M = { top: 14, right: 18, bottom: 40, left: 46 };

export function Scatter({ points, xLabel, yLabel, fmtX, fmtY, height = 320, ariaLabel, corner, guides }: {
  points: ScatterPoint[]; xLabel: string; yLabel: string; fmtX: (v: number) => string; fmtY: (v: number) => string;
  height?: number; ariaLabel: string; corner?: string; guides?: { x: number; y: number };
}) {
  const [wrap, width] = useWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  const [x0, x1, xt] = niceDomain(points.map((p) => p.x), [0], 4);
  const [y0, y1, yt] = niceDomain(points.map((p) => p.y), [], 4);
  const sx = linear(x0, x1, M.left, width - M.right);
  const sy = linear(y0, y1, height - M.bottom, M.top);
  const placed: { x: number; y: number; w: number }[] = [];
  const labels = points.map((p) => {
    if (!p.label) return null;
    const x = sx(p.x) + 9, y = sy(p.y) + 4, w = p.label.length * 6.6;
    const right = x + w > width - 4;
    const lx = right ? sx(p.x) - 9 - w : x;
    if (placed.some((q) => Math.abs(q.y - y) < 13 && lx < q.x + q.w && lx + w > q.x)) return null;
    placed.push({ x: lx, y, w });
    return { x: right ? sx(p.x) - 9 : x, y, anchor: right ? "end" : "start", text: p.label };
  });
  const h = hover != null ? points[hover] : null;
  return (
    <div className="chart" ref={wrap}>
      <svg width={width} height={height} role="img" aria-label={ariaLabel}>
        {yt.map((t) => (
          <g key={`y${t}`}>
            <line className="grid" x1={M.left} x2={width - M.right} y1={sy(t)} y2={sy(t)} />
            <text className="tick" x={M.left - 6} y={sy(t) + 4} textAnchor="end">{fmtY(t)}</text>
          </g>
        ))}
        {xt.map((t) => (
          <text key={`x${t}`} className="tick" x={sx(t)} y={height - M.bottom + 16} textAnchor="middle">{fmtX(t)}</text>
        ))}
        <line className="axis" x1={M.left} x2={width - M.right} y1={height - M.bottom} y2={height - M.bottom} />
        <text className="tick" x={(M.left + width - M.right) / 2} y={height - 4} textAnchor="middle">{xLabel}</text>
        <text className="tick" transform={`translate(12 ${(M.top + height - M.bottom) / 2}) rotate(-90)`} textAnchor="middle">{yLabel}</text>
        {guides && (
          <>
            <line className="ref" x1={sx(guides.x)} x2={sx(guides.x)} y1={M.top} y2={height - M.bottom} />
            <line className="ref" x1={M.left} x2={width - M.right} y1={sy(guides.y)} y2={sy(guides.y)} />
          </>
        )}
        {corner && <text className="tick corner" x={M.left + 6} y={height - M.bottom - 8}>{corner}</text>}
        {points.map((p, i) => (
          <g key={p.key} onPointerEnter={() => setHover(i)} onPointerLeave={() => setHover(null)}>
            <circle cx={sx(p.x)} cy={sy(p.y)} r={14} fill="transparent" />
            <circle className="marker" cx={sx(p.x)} cy={sy(p.y)} r={hover === i ? 7 : 5.5} fill={p.color} />
          </g>
        ))}
        {labels.map((l, i) => l && (
          <text key={points[i].key} className="point-label" x={l.x} y={l.y} textAnchor={l.anchor as "start" | "end"}>{l.text}</text>
        ))}
      </svg>
      {h && <Tooltip x={sx(h.x)} width={width} top={Math.max(0, sy(h.y) - 20)} title={h.name} rows={h.tip} />}
    </div>
  );
}
