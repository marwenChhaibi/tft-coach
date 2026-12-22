import { Page, Tabs } from "../components/ui";
import { useGo, useTab } from "../state/routes";
import { ItemLookup, MetaData } from "./Meta";
import { GlobalView } from "./Stats";
import { ByRank } from "./StatsByRank";

const TABS: { value: "ranks" | "champions" | "components" | "holders"; label: string }[] = [
  { value: "ranks", label: "Strongest by rank" },
  { value: "champions", label: "Champion builds" },
  { value: "components", label: "Components" },
  { value: "holders", label: "Who holds an item" },
];

/** Units, items and traits for everybody, then what to build on whom. */
export function MetaUnitsPage() {
  const { tab, choose, params } = useTab(TABS);
  const go = useGo();
  return (
    <Page title="Units & items" sub="What is strong now, and which items go on whom.">
      <Tabs label="Section" value={tab} onChange={choose} options={TABS} />
      {tab === "ranks" && <ByRank kind={params.get("kind")} rank={params.get("rank")} go={go} />}
      {(tab === "champions" || tab === "components") && <GlobalView show={tab} />}
      {tab === "holders" && <MetaData>{(m) => <ItemLookup items={m.items} />}</MetaData>}
    </Page>
  );
}
