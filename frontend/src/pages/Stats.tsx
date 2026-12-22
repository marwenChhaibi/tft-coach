import { type ReactNode, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useApi } from "../api/client";
import type { AtRank, Board, ChampionStat, Gain, GlobalComp, GlobalStats, Holder, LevelBoards } from "../api/global";
import { Async, Banner, Card, type Column, DataTable, Empty, ItemIcon, ItemRow, Tabs, UnitAvatar, UnitName } from "../components/ui";
import { fmtDay, fmtPct, fmtPlace, prettyId } from "../format";

type Tab = "levels" | "components" | "champions" | "comps";
const TABS: { value: Tab; label: string }[] = [
  { value: "levels", label: "Best boards by level" },
  { value: "components", label: "Components" },
  { value: "champions", label: "Champions" },
  { value: "comps", label: "Comps" },
];
const PAGE = 12;
/** A component on this share of a champion's boards is simply part of the build: its gain is near 0 by design. */
const ALWAYS = 0.7;
const HELPS = 0.02;

/** Everybody's games: strongest boards per level, what they become, components, champions, other comps. */
export function StatsPage() {
  const [params, setParams] = useSearchParams();
  const tab = (TABS.some((t) => t.value === params.get("tab")) ? params.get("tab") : "levels") as Tab;
  const go = (next: Record<string, string>) => {
    const p = new URLSearchParams(params);
    for (const [k, v] of Object.entries(next)) p.set(k, v);
    setParams(p);
  };
  const state = useApi<GlobalStats>("/api/global");
  return (
    <div className="page">
      <div className="page-head">
        <h1>Stats</h1>
        <p className="sub">What wins for everybody{state.data?.set ? ` in Set ${state.data.set}` : ""}, not only in your games.</p>
      </div>
      <Tabs label="Show" value={tab} onChange={(t) => go({ tab: t })} options={TABS} />
      <Async state={state}>
        {(d) => d.set == null ? <Empty>No numbers yet. They are read from MetaTFT in the background, twice a day.</Empty> : (
          <div className="page">
            <p className="meta-sources muted small">
              From {d.source}, {d.games.toLocaleString("en-GB")} boards, read {fmtDay(d.fetched_at)}. Always the current set.
            </p>
            {d.error && <Banner kind="warning">The last refresh failed, so these are the numbers from {fmtDay(d.fetched_at)}.</Banner>}
            {tab === "levels" && <Levels d={d} level={Number(params.get("level"))} go={go} />}
            {tab === "components" && <Components d={d} picked={params.get("component")} go={go} />}
            {tab === "champions" && <Champions d={d} picked={params.get("champion")} go={go} />}
            {tab === "comps" && <CompsTab d={d} picked={params.get("comp")} rank={params.get("rank")} go={go} />}
          </div>
        )}
      </Async>
    </div>
  );
}

type Go = (next: Record<string, string>) => void;
type View = { d: GlobalStats; go: Go };

const unitOf = (d: GlobalStats, id: string) => d.units[id] ?? { id, name: prettyId(id), icon: null };
const itemOf = (d: GlobalStats, id: string) => d.items[id] ?? { id, name: prettyId(id), icon: null };
const itemsOf = (d: GlobalStats, ids: string[]) => ids.map((i) => itemOf(d, i));
const count = (n: number) => n.toLocaleString("en-GB");
const byName = (d: GlobalStats) => (a: string, b: string) => unitOf(d, a).name.localeCompare(unitOf(d, b).name);
const byCost = (d: GlobalStats) => (a: string, b: string) =>
  ((d.units[a]?.cost ?? 9) - (d.units[b]?.cost ?? 9)) || byName(d)(a, b);

/** "+0.25": places better than the champion's own average. */
export const fmtGain = (x: number) => (Math.abs(x) < 0.005 ? "0.00" : `${x > 0 ? "+" : "−"}${Math.abs(x).toFixed(2)}`);

function GainText({ value }: { value: number }) {
  return <span className={value >= HELPS ? "gain up" : "gain"}>{fmtGain(value)}</span>;
}

function Slots({ d, ids, marked, size = 40 }: { d: GlobalStats; ids: string[]; marked?: string[]; size?: number }) {
  return (
    <div className="slots">
      {[...ids].sort(byCost(d)).map((id) => {
        const u = unitOf(d, id);
        return (
          <figure key={id} className={marked?.includes(id) ? "slot marked" : "slot"} title={u.name}>
            <UnitAvatar name={u.name} icon={u.icon} cost={u.cost} size={size} />
            <figcaption>{u.name}</figcaption>
          </figure>
        );
      })}
    </div>
  );
}

function Units({ d, ids }: { d: GlobalStats; ids: string[] }) {
  return (
    <span className="unit-list">
      {ids.map((id) => <UnitName key={id} id={id} name={unitOf(d, id).name} icon={unitOf(d, id).icon} cost={unitOf(d, id).cost} />)}
    </span>
  );
}

function CompLink({ d, id, go, children }: View & { id: string; children?: ReactNode }) {
  const c = d.comps.find((x) => x.id === id);
  if (!c) return null;
  return <button type="button" className="link" onClick={() => go({ tab: "comps", comp: id })}>{children ?? c.label}</button>;
}

function ChampionSelect({ d, ids, value, onChange, label }: { d: GlobalStats; ids: string[]; value: string; onChange: (v: string) => void; label: string }) {
  return (
    <label className="field">
      <span>{label}</span>
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">Any champion</option>
        {[...new Set(ids)].sort(byName(d)).map((id) => <option key={id} value={id}>{unitOf(d, id).name}</option>)}
      </select>
    </label>
  );
}

// ---- Best boards by level ----

function Levels({ d, level, go }: View & { level: number }) {
  const at = d.levels.find((l) => l.level === level) ?? d.levels[0];
  if (!at) return <Empty>No boards yet.</Empty>;
  return (
    <>
      <Tabs label="Level" value={String(at.level)} onChange={(v) => go({ level: v })}
        options={d.levels.map((l) => ({ value: String(l.level), label: `Level ${l.level}` }))} />
      <LevelView key={at.level} d={d} at={at} go={go} />
    </>
  );
}

function LevelView({ d, at, go }: View & { at: LevelBoards }) {
  const [champion, setChampion] = useState("");
  const [shown, setShown] = useState(PAGE);
  const boards = at.boards.filter((b) => !champion || b.units.includes(champion));
  const held = at.kind === "held";
  return (
    <>
      <p className="meta-note muted">
        {held
          ? `Boards players held at level ${at.level} on the way to their comp, best first by the share of rounds they won with it. The place is where those games ended.`
          : `Boards the game ended on at level ${at.level}, best first by average place. Compare within this level only: players who reach a higher level were already doing well.`}
        {" "}Only boards seen {held ? `in at least ${count(at.min_games)} rounds` : `at least ${count(at.min_games)} times`}.
      </p>
      <div className="filters">
        <ChampionSelect d={d} label="With" value={champion} ids={at.boards.flatMap((b) => b.units)}
          onChange={(v) => { setChampion(v); setShown(PAGE); }} />
        <span className="muted small">{boards.length} boards</span>
      </div>
      <ol className="meta-comps">
        {boards.slice(0, shown).map((b) => (
          <li key={b.units.join()}><BoardCard d={d} b={b} level={at.level} champion={champion} go={go} /></li>
        ))}
      </ol>
      {boards.length > shown && <button type="button" className="more" onClick={() => setShown(shown + PAGE)}>Show more</button>}
    </>
  );
}

function BoardCard({ d, b, level, champion, go }: View & { b: Board; level: number; champion: string }) {
  const nextFinal = b.next.some((n) => n.win == null);
  return (
    <article className="card meta-comp">
      <p className="board-stats">
        {b.win != null ? <><strong>{fmtPct(b.win)}</strong> of rounds won · ends {fmtPlace(b.avg)}</>
          : <><strong>{fmtPlace(b.avg)}</strong> average place</>}
        <span className="muted"> · {count(b.games)} {b.win != null ? "rounds" : "games"}</span>
      </p>
      <Slots d={d} ids={b.units} marked={champion ? [champion] : undefined} />
      {!!b.next.length && (
        <section>
          <h3>Next, at level {level + 1}</h3>
          <ul className="next-list">
            {b.next.map((n) => (
              <li key={n.units.join()}>
                <span className="next-change"><span className="muted">Add</span> <Units d={d} ids={n.add} /></span>
                {!!n.drop.length && <span className="next-change"><span className="muted">Sell</span> <Units d={d} ids={n.drop} /></span>}
                <span className="muted small tabnum">{nextFinal ? `${fmtPlace(n.avg)} average place` : `${fmtPct(n.win)} of rounds won`}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
      {!!b.ends.length && (
        <section>
          <h3>{b.win != null ? "Usually becomes" : "Played as"}</h3>
          <ul className="ends">
            {b.ends.map((e) => (
              <li key={e.comp}><CompLink d={d} id={e.comp} go={go} /> <span className="muted small tabnum">{fmtPct(e.games / b.games)} · {fmtPlace(e.avg)}</span></li>
            ))}
          </ul>
        </section>
      )}
    </article>
  );
}

// ---- Components ----

const GAIN_NOTE = "Places gained: how much better a champion finishes with it than that same champion does on average, with three finished items. Few boards count for less.";

function Holders({ d, rows, go }: View & { rows: Holder[] }) {
  if (!rows.length) return <span className="muted">no clear winner</span>;
  return (
    <span className="unit-list">
      {rows.map((h) => {
        const u = unitOf(d, h.unit);
        return (
          <button key={h.unit} type="button" className="holder" title={`${u.name}: ${fmtGain(h.gain)} places, ${count(h.games)} boards`}
            onClick={() => go({ tab: "champions", champion: h.unit })}>
            <UnitAvatar name={u.name} icon={u.icon} cost={u.cost} size={28} />{u.name} <GainText value={h.gain} />
          </button>
        );
      })}
    </span>
  );
}

function Components({ d, picked, go }: View & { picked: string | null }) {
  const comp = d.components.find((c) => c.id === picked) ?? d.components[0];
  if (!comp) return <Empty>No component numbers yet.</Empty>;
  const me = itemOf(d, comp.id);
  return (
    <>
      <p className="meta-note muted">{GAIN_NOTE}</p>
      <Card title="What two components make" sub="Pick a component to see who wants it. Green: the champions holding that item finish better than usual.">
        <RecipeGrid d={d} picked={comp.id} go={go} />
      </Card>
      <Card title={<span className="unit-name"><ItemIcon name={me.name} icon={me.icon} size={26} /> {me.name}</span>}
        sub={<>Best on: <Holders d={d} rows={comp.champions} go={go} /></>}>
        <DataTable caption={`Items made with ${me.name}`} rows={comp.items} rowKey={(i) => i.id} initialSort={{ key: "gain", dir: "desc" }}
          columns={[
            { key: "id", label: "Makes", render: (i) => <ItemName d={d} id={i.id} />, sort: (i) => itemOf(d, i.id).name },
            { key: "other", label: "Together with", render: (i) => <ItemName d={d} id={i.other} />, wide: true },
            { key: "gain", label: "Places gained", numeric: true, title: GAIN_NOTE, render: (i) => <GainText value={i.gain} />, sort: (i) => i.gain },
            { key: "games", label: "Boards", numeric: true, wide: true, render: (i) => count(i.games), sort: (i) => i.games },
            { key: "holders", label: "Best on", render: (i) => <Holders d={d} rows={i.holders} go={go} /> },
          ]} />
      </Card>
    </>
  );
}

function ItemName({ d, id }: { d: GlobalStats; id: string }) {
  const i = itemOf(d, id);
  return <span className="unit-name"><ItemIcon name={i.name} icon={i.icon} size={24} /><span>{i.name}</span></span>;
}

function RecipeGrid({ d, picked, go }: View & { picked: string }) {
  const ids = d.components.map((c) => c.id).sort((a, b) => itemOf(d, a).name.localeCompare(itemOf(d, b).name));
  const head = (id: string) => (
    <button type="button" aria-pressed={id === picked} aria-label={itemOf(d, id).name} onClick={() => go({ component: id })}>
      <ItemIcon {...itemOf(d, id)} size={28} />
    </button>
  );
  return (
    <div className="table-wrap">
      <table className="recipes">
        <caption className="sr-only">Item made by each pair of components, with places gained</caption>
        <thead><tr><td />{ids.map((id) => <th key={id} scope="col">{head(id)}</th>)}</tr></thead>
        <tbody>
          {ids.map((row) => (
            <tr key={row}>
              <th scope="row">{head(row)}</th>
              {ids.map((col) => {
                const i = d.components.find((c) => c.id === row)?.items.find((x) => x.other === col);
                return (
                  <td key={col} className={[row === picked || col === picked ? "on" : "", i && i.gain >= HELPS ? "good" : ""].join(" ").trim() || undefined}>
                    {i ? <><ItemIcon {...itemOf(d, i.id)} size={28} /><small>{fmtGain(i.gain)}</small></> : <span className="muted" title="Not measured">—</span>}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// ---- Champions ----

const always = (c: ChampionStat) => c.components.filter((x) => x.games / c.games >= ALWAYS);
const helps = (c: ChampionStat) => c.components.filter((x) => x.gain >= HELPS && x.games / c.games < ALWAYS);

function Champions({ d, picked, go }: View & { picked: string | null }) {
  const [q, setQ] = useState("");
  const rows = d.champions.filter((c) => unitOf(d, c.unit).name.toLowerCase().includes(q.trim().toLowerCase()));
  const one = d.champions.find((c) => c.unit === picked);
  const icons = (xs: Gain[]) => xs.length ? <ItemRow items={itemsOf(d, xs.slice(0, 4).map((x) => x.id))} size={24} /> : <span className="muted">—</span>;
  const columns: Column<ChampionStat>[] = [
    { key: "unit", label: "Champion", sort: (c) => unitOf(d, c.unit).name, render: (c) => (
      <button type="button" className="link" onClick={() => go({ champion: c.unit })}>
        <UnitName {...unitOf(d, c.unit)} />
      </button>) },
    { key: "always", label: "Always needs", title: `On at least ${fmtPct(ALWAYS)} of its boards`, render: (c) => icons(always(c)) },
    { key: "helps", label: "Extra strong with", title: "Finishes better than its own average with it", render: (c) => icons(helps(c)) },
    { key: "build", label: "Best three items", render: (c) => c.builds[0] ? <ItemRow items={itemsOf(d, c.builds[0].items)} size={24} /> : <span className="muted">—</span> },
    { key: "avg", label: "Average place", numeric: true, wide: true, sort: (c) => c.avg, render: (c) => fmtPlace(c.avg) },
    { key: "games", label: "Boards", numeric: true, wide: true, sort: (c) => c.games, render: (c) => count(c.games) },
  ];
  return (
    <>
      {one && <ChampionCard d={d} c={one} />}
      <Card title="Best components for each champion" sub="Counted on boards where the champion held three normal items. Pick a champion for the full list."
        actions={<label className="field search"><span className="sr-only">Search champions</span>
          <input type="search" placeholder="Search champions" value={q} onChange={(e) => setQ(e.target.value)} /></label>}>
        <DataTable caption="Champions and their components" columns={columns} rows={rows} rowKey={(c) => c.unit} initialSort={{ key: "games", dir: "desc" }} />
      </Card>
    </>
  );
}

function ChampionCard({ d, c }: { d: GlobalStats; c: ChampionStat }) {
  const u = unitOf(d, c.unit);
  const gains = (label: string): Column<Gain>[] => [
    { key: "id", label, render: (x) => <ItemName d={d} id={x.id} />, sort: (x) => itemOf(d, x.id).name },
    { key: "gain", label: "Places gained", numeric: true, title: GAIN_NOTE, render: (x) => <GainText value={x.gain} />, sort: (x) => x.gain },
    { key: "games", label: "On its boards", numeric: true, render: (x) => fmtPct(x.games / c.games), sort: (x) => x.games },
  ];
  return (
    <Card title={<UnitName {...u} />} sub={`Average place ${fmtPlace(c.avg)} with three items, ${count(c.games)} boards.`}>
      <p className="muted small">{GAIN_NOTE} A component on nearly every board stays near 0: it is the normal build.</p>
      {!!c.builds.length && (
        <DataTable caption={`Best builds on ${u.name}`} rows={c.builds} rowKey={(b) => b.items.join()} columns={[
          { key: "items", label: "Best three items", render: (b) => <><ItemRow items={itemsOf(d, b.items)} size={28} /> <span className="wide-text">{itemsOf(d, b.items).map((i) => i.name).join(", ")}</span></> },
          { key: "avg", label: "Average place", numeric: true, render: (b) => fmtPlace(b.avg) },
          { key: "games", label: "Boards", numeric: true, render: (b) => count(b.games) },
        ]} />
      )}
      <div className="grid-2">
        <DataTable caption={`Components on ${u.name}`} columns={gains("Component")} rows={c.components} rowKey={(x) => x.id} />
        <DataTable caption={`Items on ${u.name}`} columns={gains("Item")} rows={c.items.slice(0, 10)} rowKey={(x) => x.id} />
      </div>
    </Card>
  );
}

// ---- Comps ----

/** MetaTFT's levelling style in words: "lvl 6" = stay at 6 and roll there. */
export const styleText = (s: string | null) => {
  const roll = s?.match(/^lvl (\d+)$/);
  return roll ? `Roll at level ${roll[1]}` : s ?? "—";
};

/** The numbers of a comp for one rank, or for everybody. avg is null when that rank has too few boards. */
const resultAt = (c: GlobalComp, rank: string): AtRank =>
  rank === "all" ? c : c.ranks[rank] ?? { games: 0, share: 0, avg: null, less_played: false };

function CompsTab({ d, picked, rank: asked, go }: View & { picked: string | null; rank: string | null }) {
  const [filter, setFilter] = useState<"all" | "quiet">("all");
  const [champion, setChampion] = useState("");
  const known = asked === "all" || d.ranks.some((r) => r.id === asked);
  const rank = known ? asked! : d.your_rank ?? "all";
  const label = d.ranks.find((r) => r.id === rank)?.label;
  const at = (c: GlobalComp) => resultAt(c, rank);
  const rows = d.comps.filter((c) => (filter === "all" || at(c).less_played) && (!champion || c.units.includes(champion)));
  const one = d.comps.find((c) => c.id === picked);
  const columns: Column<GlobalComp>[] = [
    { key: "label", label: "Comp", sort: (c) => c.label, render: (c) => (
      <CompLink d={d} id={c.id} go={go}><UnitName {...unitOf(d, c.carry)} name={c.label} /></CompLink>) },
    { key: "avg", label: "Average place", numeric: true, sort: (c) => at(c).avg, render: (c) => at(c).avg == null ? <span className="muted">Too few boards</span> : fmtPlace(at(c).avg) },
    { key: "share", label: "Played", numeric: true, title: label ? `Share of the boards in ${label}` : "Share of all boards", sort: (c) => at(c).share, render: (c) => fmtPct(at(c).share, 1) },
    { key: "games", label: "Boards", numeric: true, wide: true, sort: (c) => at(c).games, render: (c) => count(at(c).games) },
    { key: "style", label: "Levelling", wide: true, sort: (c) => c.style, render: (c) => styleText(c.style) },
    { key: "units", label: "Champions", wide: true, render: (c) => (
      <span className="unit-list">{[...c.units].sort(byCost(d)).map((id) => <UnitAvatar key={id} {...unitOf(d, id)} size={26} />)}</span>) },
  ];
  return (
    <>
      {one && <CompCard d={d} c={one} rank={rank} go={go} />}
      <Card title={label ? `Every comp, best first in ${label}` : "Every comp, best first"}
        sub={label && "Compare comps with each other here, not with the all ranks numbers: MetaTFT counts more days by rank, so part of it can be older than the last balance change."}>
        <div className="filters">
          {!!d.ranks.length && (
            <label className="field">
              <span>Rank</span>
              <select value={rank} onChange={(e) => go({ rank: e.target.value })}>
                <option value="all">All ranks</option>
                {d.ranks.map((r) => <option key={r.id} value={r.id}>{r.label}{r.id === d.your_rank ? " (yours)" : ""}</option>)}
              </select>
            </label>
          )}
          <Tabs label="Comps" value={filter} onChange={setFilter} options={[{ value: "all", label: "All" }, { value: "quiet", label: "Less played, still strong" }]} />
          <ChampionSelect d={d} label="With" value={champion} ids={d.comps.flatMap((c) => c.units)} onChange={setChampion} />
        </div>
        <DataTable caption="Comps" columns={columns} rows={rows} rowKey={(c) => c.id} initialSort={{ key: "avg", dir: "asc" }} />
      </Card>
    </>
  );
}

function CompCard({ d, c, rank, go }: View & { c: GlobalComp; rank: string }) {
  const byRank = d.ranks.filter((r) => c.ranks[r.id]);
  const reach = Object.entries(c.reach).sort(([a], [b]) => Number(a) - Number(b));
  const otherAvg = (o: { comp: string; avg: number }) => {
    const other = d.comps.find((x) => x.id === o.comp);
    return other ? resultAt(other, rank).avg : o.avg;
  };
  const others = [...c.others].sort((a, b) => (otherAvg(a) ?? 9) - (otherAvg(b) ?? 9));
  return (
    <Card title={<UnitName {...unitOf(d, c.carry)} name={c.label} />} className="meta-comp"
      sub={`All ranks: average place ${fmtPlace(c.avg)}, ${count(c.games)} boards. ${styleText(c.style)}.`}>
      <Slots d={d} ids={c.units} />
      {!!reach.length && <p className="muted small">Usually reached: {reach.map(([l, r]) => `level ${l} at ${r}`).join(", ")}.</p>}
      {!!byRank.length && (
        <section>
          <h3>By rank</h3>
          <p className="muted small">Counted over more days than the all ranks line above, so the boards do not add up to it.</p>
          <DataTable caption="Results by rank" rows={byRank} rowKey={(r) => r.id} columns={[
            { key: "label", label: "Rank", render: (r) => r.id === d.your_rank ? <strong>{r.label} (yours)</strong> : r.label },
            { key: "avg", label: "Average place", numeric: true, render: (r) => c.ranks[r.id].avg == null ? <span className="muted">Too few boards</span> : fmtPlace(c.ranks[r.id].avg) },
            { key: "share", label: "Played", numeric: true, render: (r) => fmtPct(c.ranks[r.id].share, 1) },
            { key: "games", label: "Boards", numeric: true, render: (r) => count(c.ranks[r.id].games) },
          ]} />
        </section>
      )}
      {!!c.builds.length && (
        <section>
          <h3>Items</h3>
          <ul className="next-list">
            {c.builds.map((b) => <li key={b.unit}><UnitName {...unitOf(d, b.unit)} /> <ItemRow items={itemsOf(d, b.items)} size={24} /></li>)}
          </ul>
        </section>
      )}
      {!!c.openers.length && (
        <section>
          <h3>The usual way there</h3>
          {c.openers.map((o) => (
            <div key={o.level} className="opener-step">
              <p className="small"><strong>Level {o.level}</strong> <span className="muted tabnum">{fmtPct(o.win)} of rounds won</span></p>
              <Slots d={d} ids={o.units} size={34} />
            </div>
          ))}
        </section>
      )}
      {!!c.others.length && (
        <section>
          <h3>Might work as well</h3>
          <p className="muted small">Comps that share champions or main carry components with this one, best average first.</p>
          <ul className="next-list">
            {others.map((o) => (
              <li key={o.comp}>
                <CompLink d={d} id={o.comp} go={go} /> <span className="muted small tabnum">{fmtPlace(otherAvg(o))}</span>
                <span className="next-change"><span className="muted">Keep</span> <Units d={d} ids={o.shared} /></span>
                {o.components >= 4 && <span className="muted small">{o.components} of 6 carry components are the same</span>}
              </li>
            ))}
          </ul>
        </section>
      )}
    </Card>
  );
}
