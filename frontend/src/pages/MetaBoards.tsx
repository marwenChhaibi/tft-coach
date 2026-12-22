import { Page, Tabs } from "../components/ui";
import { useTab } from "../state/routes";
import { MetaData, Openers } from "./Meta";
import { GlobalView } from "./Stats";

const TABS: { value: "openers" | "levels"; label: string }[] = [
  { value: "openers", label: "Best starters" },
  { value: "levels", label: "Best boards by level" },
];

/** What to put on the board: the first units, then the strongest board at each level. */
export function MetaBoardsPage() {
  const { tab, choose } = useTab(TABS);
  return (
    <Page title="Openers & boards" sub="How to start, and the strongest board at each level.">
      <Tabs label="Show" value={tab} onChange={choose} options={TABS} />
      {tab === "openers" ? <MetaData>{(m) => <Openers starters={m.starters} openers={m.openers} />}</MetaData> : <GlobalView show="levels" />}
    </Page>
  );
}
