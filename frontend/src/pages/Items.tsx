import { useState } from "react";
import { useApi } from "../api/client";
import type { ItemStat } from "../api/types";
import { PlaceDots } from "../charts/RowCharts";
import { Async, Card, DataTable, Empty, IconName, Tabs } from "../components/ui";
import { fmtPct, fmtPlace } from "../format";
import { useSet } from "../state/set";

export function ItemsPage() {
  const { path, label } = useSet();
  const items = useApi<ItemStat[]>(path("/api/items"));
  return (
    <div className="page">
      <div className="page-head">
        <h1>Items</h1>
        <p className="sub">{label}: how you place when an item is on your final board.</p>
      </div>
      <Async state={items}>{(xs) => (xs.length ? <ItemsView items={xs} /> : <Empty>No items recorded in this set yet.</Empty>)}</Async>
    </div>
  );
}

type Kind = "full" | "component" | "all";

function ItemsView({ items }: { items: ItemStat[] }) {
  const hasComponents = items.some((i) => i.component);
  const [kind, setKind] = useState<Kind>(hasComponents ? "full" : "all");
  const [min, setMin] = useState(3);
  const rows = items.filter((i) => kind === "all" || (kind === "component" ? i.component : !i.component));
  const charted = rows.filter((i) => i.games >= min).sort((a, b) => (a.avg_place ?? 9) - (b.avg_place ?? 9));
  const carryShare = (i: ItemStat) => (i.games ? i.on_carry / i.games : null);
  return (
    <>
      <div className="filters card">
        {hasComponents && (
          <Tabs label="Kind" value={kind} onChange={setKind} options={[
            { value: "full", label: "Finished items" }, { value: "component", label: "Components" }, { value: "all", label: "All" },
          ]} />
        )}
        <label className="field">
          <span>Min games</span>
          <select value={min} onChange={(e) => setMin(Number(e.target.value))}>
            {[1, 2, 3, 5, 10].map((n) => <option key={n} value={n}>{n}+</option>)}
          </select>
        </label>
      </div>
      <div className="grid-2 wide-left">
        <Card title="Average place with the item" sub={`${charted.length} items with ${min}+ games, best first`}>
          {charted.length ? (
            <PlaceDots ariaLabel="Average place by item"
              rows={charted.map((i) => ({
                key: i.id, name: i.name, value: i.avg_place,
                label: <IconName kind="item" name={i.name} icon={i.icon} />,
                tip: [
                  { label: "Games", value: String(i.games) },
                  { label: "Avg place", value: fmtPlace(i.avg_place) },
                  { label: "Top 4", value: fmtPct(i.top4_rate) },
                  { label: "On your carry", value: `${i.on_carry} (${fmtPct(carryShare(i))})` },
                ],
              }))} />
          ) : <Empty>No item has {min}+ games with this filter.</Empty>}
        </Card>
        <Card title="All items" sub="Click a column to sort">
          <DataTable dense rowKey={(i) => i.id} rows={rows} caption="Items"
            initialSort={{ key: "games", dir: "desc" }}
            columns={[
              { key: "name", label: "Item", sort: (i) => i.name, render: (i) => <IconName kind="item" name={i.name} icon={i.icon} /> },
              { key: "games", label: "Games", numeric: true, sort: (i) => i.games, render: (i) => i.games },
              { key: "avg", label: "Avg", title: "Average place", numeric: true, sort: (i) => i.avg_place, render: (i) => fmtPlace(i.avg_place) },
              { key: "top4", label: "Top 4", numeric: true, sort: (i) => i.top4_rate, render: (i) => fmtPct(i.top4_rate) },
              { key: "wins", label: "Wins", numeric: true, sort: (i) => i.wins, render: (i) => i.wins },
              { key: "carry", label: "On carry", title: "Games the item sat on your carry", numeric: true, sort: (i) => i.on_carry, render: (i) => i.on_carry },
            ]} />
        </Card>
      </div>
    </>
  );
}
