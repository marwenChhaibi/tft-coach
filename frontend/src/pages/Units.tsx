import { useState } from "react";
import { useApi } from "../api/client";
import type { UnitStat } from "../api/types";
import { PlaceDots } from "../charts/RowCharts";
import { Async, Card, DataTable, Empty, Tabs, UnitName } from "../components/ui";
import { fmtPct, fmtPlace } from "../format";
import { useSet } from "../state/set";

export function UnitsPage() {
  const { path, label } = useSet();
  const units = useApi<UnitStat[]>(path("/api/units"));
  return (
    <div className="page">
      <div className="page-head">
        <h1>Units</h1>
        <p className="sub">{label}: how you place when a unit is on your final board.</p>
      </div>
      <Async state={units}>{(u) => (u.length ? <UnitsView units={u} /> : <Empty>No units in this set yet.</Empty>)}</Async>
    </div>
  );
}

type Cost = "all" | "1" | "2" | "3" | "4" | "5";

function UnitsView({ units }: { units: UnitStat[] }) {
  const [cost, setCost] = useState<Cost>("all");
  const [min, setMin] = useState(3);
  const rows = units.filter((u) => cost === "all" || String(u.cost) === cost);
  const charted = rows.filter((u) => u.games >= min).sort((a, b) => (a.avg_place ?? 9) - (b.avg_place ?? 9));
  return (
    <>
      <div className="filters card">
        <Tabs label="Cost" value={cost} onChange={setCost} options={[
          { value: "all", label: "All costs" }, ...(["1", "2", "3", "4", "5"] as const).map((c) => ({ value: c, label: `${c}-cost` })),
        ]} />
        <label className="field">
          <span>Min games</span>
          <select value={min} onChange={(e) => setMin(Number(e.target.value))}>
            {[1, 2, 3, 5, 10].map((n) => <option key={n} value={n}>{n}+</option>)}
          </select>
        </label>
      </div>
      <div className="grid-2 wide-left">
        <Card title="Average place with the unit" sub={`${charted.length} units with ${min}+ games, best first`}>
          {charted.length ? (
            <PlaceDots ariaLabel="Average place by unit"
              rows={charted.map((u) => ({
                key: u.unit, name: u.name, value: u.avg_place,
                label: <UnitName id={u.unit} name={u.name} cost={u.cost} icon={u.icon} />,
                tip: [
                  { label: "Games", value: String(u.games) },
                  { label: "Avg place", value: fmtPlace(u.avg_place) },
                  { label: "Top 4", value: fmtPct(u.top4_rate) },
                  { label: "As carry", value: String(u.as_carry) },
                ],
              }))} />
          ) : <Empty>No unit has {min}+ games with this filter.</Empty>}
        </Card>
        <Card title="All units" sub="Click a column to sort">
          <DataTable dense rowKey={(u) => u.unit} rows={rows} caption="Units"
            initialSort={{ key: "games", dir: "desc" }}
            columns={[
              { key: "name", label: "Unit", sort: (u) => u.name, render: (u) => <UnitName id={u.unit} name={u.name} cost={u.cost} icon={u.icon} /> },
              { key: "cost", label: "Cost", numeric: true, sort: (u) => u.cost, render: (u) => u.cost ?? "—" },
              { key: "games", label: "Games", numeric: true, sort: (u) => u.games, render: (u) => u.games },
              { key: "avg", label: "Avg", title: "Average place", numeric: true, sort: (u) => u.avg_place, render: (u) => fmtPlace(u.avg_place) },
              { key: "top4", label: "Top 4", numeric: true, sort: (u) => u.top4_rate, render: (u) => fmtPct(u.top4_rate) },
              { key: "wins", label: "Wins", numeric: true, sort: (u) => u.wins, render: (u) => u.wins },
              { key: "carry", label: "Carry", title: "Games as your carry", numeric: true, sort: (u) => u.as_carry, render: (u) => u.as_carry },
            ]} />
        </Card>
      </div>
    </>
  );
}
