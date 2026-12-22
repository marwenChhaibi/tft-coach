import { useApi } from "../api/client";
import type { Profile } from "../api/types";
import { Async, Page, Tabs } from "../components/ui";
import { useTab } from "../state/routes";
import { useSet } from "../state/set";
import { CompsTab, NamedTab } from "./Comps";
import { ItemsTab } from "./Items";
import { BestAndWorst } from "./Profile";
import { UnitsTab } from "./Units";

const TABS = [
  { value: "best", label: "Best & worst" },
  { value: "comps", label: "Comps" },
  { value: "units", label: "Units" },
  { value: "items", label: "Items" },
  { value: "traits", label: "Traits" },
  { value: "augments", label: "Augments" },
] as const;

/** Your own results by comp, unit, item, trait and augment: the short answer first, a full table per tab. */
export function MinePage() {
  const { tab, choose } = useTab([...TABS]);
  const { label } = useSet();
  return (
    <Page title="My comps & units" sub={`${label}: how you place with each, from your own games only.`}>
      <Tabs label="Group by" value={tab} onChange={choose} options={[...TABS]} />
      {tab === "best" && <BestTab />}
      {tab === "comps" && <CompsTab />}
      {tab === "units" && <UnitsTab />}
      {tab === "items" && <ItemsTab />}
      {(tab === "traits" || tab === "augments") && <NamedTab key={tab} kind={tab} />}
    </Page>
  );
}

function BestTab() {
  const { path, label } = useSet();
  const s = useApi<Profile>(path("/api/profile"));
  return <Async state={s}>{(p) => <BestAndWorst p={p} label={label} />}</Async>;
}
