import { useState } from "react";
import { useApi } from "../api/client";
import type { ItemGroup, RankItem, RankRow, RankStats, RankTrait, RankUnit } from "../api/global";
import { Async, Card, type Column, DataTable, Empty, IconName, Tabs, UnitName } from "../components/ui";
import { fmtDay, fmtPct, fmtPlace } from "../format";
import type { Go } from "../state/routes";

export const count = (n: number) => n.toLocaleString("en-GB");

type Ranked = { ranks: { id: string; label: string }[]; your_rank: string | null };

/** The rank asked for in the address, else yours, else all ranks. */
export const pickRank = (d: Ranked, asked: string | null) =>
  asked && (asked === "all" || d.ranks.some((r) => r.id === asked)) ? asked : d.your_rank ?? "all";

export function RankPicker({ d, rank, go, all = "All ranks" }: { d: Ranked; rank: string; go: Go; all?: string }) {
  if (!d.ranks.length) return null;
  return (
    <label className="field">
      <span>Rank</span>
      <select value={rank} onChange={(e) => go({ rank: e.target.value })}>
        <option value="all">{all}</option>
        {d.ranks.map((r) => <option key={r.id} value={r.id}>{r.label}{r.id === d.your_rank ? " (yours)" : ""}</option>)}
      </select>
    </label>
  );
}

/** A trait seen on 1 board in 3,000 was played: never "0.0%". */
export const fmtShare = (x: number) => (x < 0.001 ? "<0.1%" : fmtPct(x, 1));

type Kind = "units" | "items" | "traits";
const KINDS: { value: Kind; label: string; one: string }[] = [
  { value: "units", label: "Units", one: "Unit" }, { value: "items", label: "Items", one: "Item" }, { value: "traits", label: "Traits", one: "Trait" },
];
const GROUPS: { value: ItemGroup; label: string }[] = [
  { value: "normal", label: "Normal items" }, { value: "emblem", label: "Emblems" }, { value: "artifact", label: "Artifacts" },
  { value: "radiant", label: "Radiant items" }, { value: "tactician", label: "Tactician items" },
];
const NOTES: Record<Kind, string> = {
  units: "Expensive champions are mostly on boards that were already winning, so compare champions of the same cost.",
  items: "Average place of the boards holding it. Compare items of the same kind: rare ones come to boards already doing well.",
  traits: "High steps are only reached on boards that are going well, so compare a trait with others that need as many champions.",
};

/** "Jazz 3" when the number of champions is certain, else "KDA, step 2 of 7". */
export const traitLabel = (t: RankTrait) =>
  t.units != null ? `${t.name} ${t.units}` : t.steps > 1 ? `${t.name}, step ${t.step} of ${t.steps}` : t.name;

/** Every unit, item and trait at one rank. */
export function ByRank({ kind: asked, rank, go }: { kind: string | null; rank: string | null; go: Go }) {
  const state = useApi<RankStats>("/api/global/ranks");
  const kind = KINDS.find((k) => k.value === asked)?.value ?? "units";
  return (
    <Async state={state}>
      {(d) => d.set == null ? <Empty>No numbers by rank yet. They are read from MetaTFT in the background, twice a day.</Empty>
        : <RankTable key={kind} d={d} kind={kind} rank={pickRank(d, rank)} go={go} />}
    </Async>
  );
}

function RankTable({ d, kind, rank, go }: { d: RankStats; kind: Kind; rank: string; go: Go }) {
  const [q, setQ] = useState("");
  const [cost, setCost] = useState("");
  const [group, setGroup] = useState<ItemGroup>("normal");
  const at = (r: RankRow) => r.at[rank];
  const label = d.ranks.find((r) => r.id === rank)?.label;
  const boards = (d.ranks.find((r) => r.id === rank)?.boards ?? d.boards)[kind];
  const costs = [...new Set(d.units.flatMap((u) => u.cost ?? []))].sort((a, b) => a - b);
  const nameOf = (r: RankRow) => (kind === "traits" ? traitLabel(r as RankTrait) : r.name);
  const rows = (d[kind] as RankRow[]).filter((r) => at(r)
    && nameOf(r).toLowerCase().includes(q.trim().toLowerCase())
    && (kind !== "units" || !cost || String((r as RankUnit).cost) === cost)
    && (kind !== "items" || (r as RankItem).group === group));
  const place = (r: RankRow) => at(r).avg == null ? <span className="muted">Too few boards</span> : fmtPlace(at(r).avg);
  const name = (r: RankRow) => kind === "units" ? <UnitName {...(r as RankUnit)} />
    : <IconName kind={kind === "items" ? "item" : "trait"} name={nameOf(r)} icon={r.icon} style={(r as RankTrait).style ?? undefined} />;
  const columns: Column<RankRow>[] = [
    { key: "name", label: KINDS.find((k) => k.value === kind)!.one, sort: nameOf, render: name },
    { key: "avg", label: "Average place", numeric: true, sort: (r) => at(r).avg, render: place },
    { key: "top4", label: "Top 4", numeric: true, sort: (r) => at(r).top4, render: (r) => fmtPct(at(r).top4) },
    { key: "win", label: "First place", numeric: true, wide: true, sort: (r) => at(r).win, render: (r) => fmtPct(at(r).win) },
    // Several copies of an item can sit on one board, so items get a count and not a share of boards.
    kind === "items"
      ? { key: "games", label: "Times held", numeric: true, wide: true, sort: (r) => at(r).games, render: (r) => count(at(r).games) }
      : { key: "games", label: "Played", numeric: true, title: `Share of the boards ${label ? `in ${label}` : "at all ranks"}`,
          sort: (r) => at(r).per_board, render: (r) => fmtShare(at(r).per_board) },
  ];
  return (
    <>
      <p className="meta-sources muted small">
        From {d.source}, {count(boards)} boards{label ? ` in ${label}` : ""} over {d.days ?? "a few"} days{d.patch ? `, patch ${d.patch}` : ""}, read {fmtDay(d.fetched_at)}.
      </p>
      <Card title={`${KINDS.find((k) => k.value === kind)!.label}, best average first${label ? `, in ${label}` : ""}`} sub={NOTES[kind]}>
        <div className="filters">
          <Tabs label="Kind" value={kind} onChange={(k) => go({ kind: k })} options={KINDS} />
          <RankPicker d={d} rank={rank} go={go} />
          {kind === "units" && !!costs.length && (
            <label className="field"><span>Cost</span>
              <select value={cost} onChange={(e) => setCost(e.target.value)}>
                <option value="">Any</option>
                {costs.map((c) => <option key={c} value={c}>{c}</option>)}
              </select>
            </label>
          )}
          {kind === "items" && (
            <label className="field"><span>Show</span>
              <select value={group} onChange={(e) => setGroup(e.target.value as ItemGroup)}>
                {GROUPS.map((g) => <option key={g.value} value={g.value}>{g.label}</option>)}
              </select>
            </label>
          )}
          <label className="field search"><span className="sr-only">Search {kind}</span>
            <input type="search" placeholder={`Search ${kind}`} value={q} onChange={(e) => setQ(e.target.value)} />
          </label>
        </div>
        <DataTable caption={`${KINDS.find((k) => k.value === kind)!.label} by rank`} columns={columns} rows={rows} rowKey={(r) => r.key}
          initialSort={{ key: "avg", dir: "asc" }} />
      </Card>
    </>
  );
}
