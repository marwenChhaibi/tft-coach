export interface TipRow {
  color?: string;
  label: string;
  value: string;
}

/** Floating tooltip, placed beside x inside a chart's relative wrapper; flips near the right edge. */
export function Tooltip({ x, width, title, rows, top = 8 }: { x: number; width: number; title: string; rows: TipRow[]; top?: number }) {
  const right = x > width * 0.6;
  return (
    <div className="tip" role="status" style={right ? { right: width - x + 12, top } : { left: x + 12, top }}>
      <div className="tip-title">{title}</div>
      {rows.map((r, i) => (
        <div className="tip-row" key={i}>
          {r.color && <span className="swatch" style={{ background: r.color }} />}
          <span className="tip-label">{r.label}</span>
          <span className="tip-value">{r.value}</span>
        </div>
      ))}
    </div>
  );
}
