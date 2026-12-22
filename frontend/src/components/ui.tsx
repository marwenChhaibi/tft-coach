import { useMemo, useState, type ReactNode } from "react";
import { asRef, fmtPlace, prettyId, styleName } from "../format";
import type { Ref, Trait } from "../api/types";

export function Card({ title, sub, actions, children, className = "" }: {
  title?: ReactNode; sub?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string;
}) {
  return (
    <section className={`card ${className}`}>
      {(title || actions) && (
        <header className="card-head">
          <div>
            {title && <h2>{title}</h2>}
            {sub && <p className="sub">{sub}</p>}
          </div>
          {actions && <div className="card-actions">{actions}</div>}
        </header>
      )}
      {children}
    </section>
  );
}

/** A chart card with a Chart / Table switch: every chart has a table view. */
export function ChartCard<R>({ title, sub, legend, controls, table, children, className }: {
  title: ReactNode; sub?: ReactNode; legend?: ReactNode; /** Shown in both chart and table view (e.g. a stage switch). */ controls?: ReactNode; table: TableProps<R>; children: ReactNode; className?: string;
}) {
  const [asTable, setAsTable] = useState(false);
  return (
    <Card title={title} sub={sub} className={className}
      actions={
        <div className="seg" role="group" aria-label="View">
          <button type="button" aria-pressed={!asTable} onClick={() => setAsTable(false)}>Chart</button>
          <button type="button" aria-pressed={asTable} onClick={() => setAsTable(true)}>Table</button>
        </div>
      }>
      {controls}
      {asTable ? <DataTable {...table} /> : <>{legend}{children}</>}
    </Card>
  );
}

export function StatTile({ label, value, sub, hero }: { label: string; value: ReactNode; sub?: ReactNode; hero?: boolean }) {
  return (
    <div className={hero ? "tile hero" : "tile"}>
      <div className="tile-label">{label}</div>
      <div className="tile-value">{value}</div>
      {sub && <div className="tile-sub">{sub}</div>}
    </div>
  );
}

export interface Column<R> {
  key: string;
  label: string;
  render?: (r: R) => ReactNode;
  sort?: (r: R) => number | string | null;
  numeric?: boolean;
  title?: string;
  /** Hidden on phone widths; the row keeps its key facts. */
  wide?: boolean;
}

export interface TableProps<R> {
  columns: Column<R>[];
  rows: R[];
  rowKey: (r: R) => string;
  initialSort?: { key: string; dir: "asc" | "desc" };
  caption?: string;
  dense?: boolean;
}

const cls = (c: { numeric?: boolean; wide?: boolean }) =>
  [c.numeric && "num", c.wide && "wide"].filter(Boolean).join(" ") || undefined;

export function DataTable<R>({ columns, rows, rowKey, initialSort, caption, dense }: TableProps<R>) {
  const [sort, setSort] = useState(initialSort);
  const sorted = useMemo(() => {
    const col = columns.find((c) => c.key === sort?.key);
    if (!col?.sort || !sort) return rows;
    const get = col.sort;
    const dir = sort.dir === "asc" ? 1 : -1;
    return [...rows].sort((a, b) => {
      const x = get(a), y = get(b);
      if (x == null && y == null) return 0;
      if (x == null) return 1;
      if (y == null) return -1;
      return (x < y ? -1 : x > y ? 1 : 0) * dir;
    });
  }, [rows, columns, sort]);
  const click = (c: Column<R>) => {
    if (!c.sort) return;
    setSort((s) => (s?.key === c.key ? { key: c.key, dir: s.dir === "asc" ? "desc" : "asc" } : { key: c.key, dir: c.numeric ? "desc" : "asc" }));
  };
  return (
    <div className="table-wrap">
      <table className={dense ? "table dense" : "table"}>
        {caption && <caption className="sr-only">{caption}</caption>}
        <thead>
          <tr>
            {columns.map((c) => (
              <th key={c.key} className={cls(c)} title={c.title}
                aria-sort={sort?.key === c.key ? (sort.dir === "asc" ? "ascending" : "descending") : undefined}>
                {c.sort ? (
                  <button type="button" onClick={() => click(c)}>
                    {c.label}
                    <span className="sort-ind" aria-hidden="true">{sort?.key === c.key ? (sort.dir === "asc" ? "▲" : "▼") : ""}</span>
                  </button>
                ) : c.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {sorted.map((r) => (
            <tr key={rowKey(r)}>
              {columns.map((c) => (
                <td key={c.key} className={cls(c)}>
                  {c.render ? c.render(r) : String((r as Record<string, unknown>)[c.key] ?? "—")}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {!rows.length && <Empty>No rows.</Empty>}
    </div>
  );
}

export function PlaceBadge({ place }: { place: number }) {
  const cls = place === 1 ? "place win" : place <= 4 ? "place top" : "place bot";
  return <span className={cls} aria-label={`Placed ${place}`}>{place}</span>;
}

export function AvgPlace({ value }: { value: number | null | undefined }) {
  return <span className="tabnum">{fmtPlace(value)}</span>;
}

export function TraitChips({ traits, max = 6 }: { traits: (Trait | Ref | string)[]; max?: number }) {
  if (!traits.length) return <span className="muted">—</span>;
  return (
    <span className="chips">
      {traits.slice(0, max).map((t) => {
        const name = typeof t === "string" ? t : t.name;
        const style = typeof t === "string" ? undefined : (t as Trait).style;
        const tier = styleName(style);
        return (
          <span key={name} className={`chip ${tier}`} title={tier ? `${name} (${tier})` : name}>
            <TraitIcon name={name} icon={typeof t === "string" ? null : t.icon} style={style} size={16} />
            {name}
          </span>
        );
      })}
      {traits.length > max && <span className="chip more">+{traits.length - max}</span>}
    </span>
  );
}

/** Two letters for a badge: "Infinity Edge" → "IE", "Jinx" → "JI". */
export function initials(name: string): string {
  const all = name.replace(/'s\b/g, "").split(/[\s'.\-_]+/).filter(Boolean);
  const small = /^(of|the|and|a|an)$/i;
  const words = all.length > 1 && all.some((w) => !small.test(w)) ? all.filter((w) => !small.test(w)) : all;
  const s = words.length > 1 ? words.map((w) => w[0]).join("") : (words[0] ?? "?").slice(0, 2);
  return s.slice(0, 2).toUpperCase();
}

/**
 * A game picture with a lettered badge behind it: no icon, or one that fails to load, shows the
 * letters, never a broken image.
 */
export function Pic({ icon, name, className, size, children, label }: {
  icon?: string | null; name: string; className: string; size: number; children?: ReactNode; label?: string;
}) {
  const [failed, setFailed] = useState<string | null>(null);
  const show = icon && failed !== icon;
  return (
    <span className={`pic ${className}`} style={{ width: size, height: size, fontSize: Math.max(8, Math.round(size * 0.36)) }}
      title={label ?? name} role="img" aria-label={label ?? name}>
      {show ? <img src={icon} alt="" loading="lazy" decoding="async" onError={() => setFailed(icon)} />
        : <span className="pic-letters" aria-hidden="true">{initials(name)}</span>}
      {children}
    </span>
  );
}

export function UnitAvatar({ name, icon, cost, stars, size = 36 }: {
  name: string; icon?: string | null; cost?: number | null; stars?: number | null; size?: number;
}) {
  const label = [name, cost ? `${cost}-cost` : "", stars && stars > 1 ? `${stars} stars` : ""].filter(Boolean).join(" · ");
  return (
    <Pic icon={icon} name={name} size={size} className={`avatar cost-${cost ?? 0}`} label={label}>
      {stars != null && stars > 1 && <span className={`stars s${stars}`} aria-hidden="true">{"★".repeat(stars)}</span>}
    </Pic>
  );
}

export function ItemIcon({ name, icon, size = 18 }: { name: string; icon?: string | null; size?: number }) {
  return <Pic icon={icon} name={name} size={size} className="item-pic" />;
}

export function TraitIcon({ name, icon, style, size = 18 }: { name: string; icon?: string | null; style?: number; size?: number }) {
  const tier = styleName(style);
  return <Pic icon={icon} name={name} size={size} className={`trait-pic ${tier || "none"}`} label={tier ? `${name} (${tier})` : name} />;
}

export function AugmentIcon({ name, icon, size = 22 }: { name: string; icon?: string | null; size?: number }) {
  return <Pic icon={icon} name={name} size={size} className="aug-pic" />;
}

/** A row of item icons, names on hover; "no items" when empty. */
export function ItemRow({ items, size = 18 }: { items: (string | Ref)[]; size?: number }) {
  if (!items.length) return <span className="muted small">no items</span>;
  return (
    <span className="item-row">
      {items.map(asRef).map((it, i) => <ItemIcon key={`${it.id}${i}`} name={it.name} icon={it.icon} size={size} />)}
    </span>
  );
}

export function UnitName({ id, name, cost, icon }: { id?: string | null; name?: string | null; cost?: number | null; icon?: string | null }) {
  const n = name || prettyId(id);
  return (
    <span className="unit-name">
      <UnitAvatar name={n} cost={cost} icon={icon} size={26} />
      <span>{n}</span>
    </span>
  );
}

/** Any named thing with its picture beside the name. */
export function IconName({ kind, name, icon, style }: { kind: "item" | "trait" | "augment"; name: string; icon?: string | null; style?: number }) {
  return (
    <span className="unit-name">
      {kind === "item" ? <ItemIcon name={name} icon={icon} size={24} />
        : kind === "trait" ? <TraitIcon name={name} icon={icon} style={style} size={24} />
        : <AugmentIcon name={name} icon={icon} size={24} />}
      <span>{name}</span>
    </span>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="empty">{children}</div>;
}

export function Banner({ kind = "info", children }: { kind?: "info" | "warning"; children: ReactNode }) {
  return (
    <div className={`banner ${kind}`} role="status">
      <span className="banner-icon" aria-hidden="true">{kind === "warning" ? "!" : "i"}</span>
      <div>{children}</div>
    </div>
  );
}

export function Tabs<T extends string>({ value, options, onChange, label }: {
  value: T; options: { value: T; label: string }[]; onChange: (v: T) => void; label: string;
}) {
  return (
    <div className="tabs" role="tablist" aria-label={label}>
      {options.map((o) => (
        <button key={o.value} type="button" role="tab" aria-selected={o.value === value} onClick={() => onChange(o.value)}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function Loading() {
  return <div className="loading" aria-busy="true">Loading…</div>;
}

export function ErrorBox({ error }: { error: Error }) {
  return (
    <Banner kind="warning">
      <strong>Could not load this.</strong> {error.message}
    </Banner>
  );
}

/** Show loading / error / content for one API state; keeps old content dimmed while refetching. */
export function Async<T>({ state, children }: { state: { data?: T; error?: Error; loading: boolean }; children: (d: T) => ReactNode }) {
  if (state.error) return <ErrorBox error={state.error} />;
  if (state.data === undefined) return <Loading />;
  return <div className={state.loading ? "page refetching" : "page"}>{children(state.data)}</div>;
}

/** One screen: its title, one line on the question it answers, then the content. */
export function Page({ title, sub, children }: { title: string; sub: ReactNode; children: ReactNode }) {
  return (
    <div className="page">
      <div className="page-head">
        <h1>{title}</h1>
        <p className="sub">{sub}</p>
      </div>
      {children}
    </div>
  );
}
