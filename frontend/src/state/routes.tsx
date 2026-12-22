import { Navigate, useNavigate, useSearchParams } from "react-router-dom";

/** Keep these when moving to another page; the rest belongs to the page being left. */
const KEEP = ["set", "mock", "rank"];

/** Where each kind of "everybody's games" number lives. The keys are also the tabs of the old /stats page. */
const STATS: Record<string, [path: string, tab: string]> = {
  levels: ["/meta/boards", "levels"],
  components: ["/meta/units", "components"],
  champions: ["/meta/units", "champions"],
  ranks: ["/meta/units", "ranks"],
  comps: ["/meta", "everyone"],
};

export type Go = (next: Record<string, string>) => void;

/** Set choices in the address. With a `tab` (a key of STATS) it opens the page that tab lives on. */
export function useGo(): Go {
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  return (next) => {
    const { tab, ...rest } = next;
    const p = new URLSearchParams(params);
    if (tab) for (const k of [...p.keys()]) if (!KEEP.includes(k)) p.delete(k);
    for (const [k, v] of Object.entries(rest)) p.set(k, v);
    if (!tab) return setParams(p);
    const [path, name] = STATS[tab];
    p.set("tab", name);
    navigate(`${path}?${p}`);
  };
}

/** The open tab of a page, from the address; the first option is the default. */
export function useTab<T extends string>(options: { value: T; label: string }[]) {
  const [params, setParams] = useSearchParams();
  const tab = (options.find((o) => o.value === params.get("tab")) ?? options[0]).value;
  const choose = (t: T) => {
    const p = new URLSearchParams(params);
    p.set("tab", t);
    p.delete("comp"); // the two comp lists number their comps differently
    setParams(p);
  };
  return { tab, choose, params };
}

/** An old address: open its new page, keeping everything else in the address. `tab` may depend on the old tab. */
export function Moved({ to, tab }: { to: string; tab?: string | ((old: string | null) => string) }) {
  const [params] = useSearchParams();
  const p = new URLSearchParams(params);
  const next = typeof tab === "function" ? tab(p.get("tab")) : tab;
  if (next) p.set("tab", next); else p.delete("tab");
  const q = p.toString();
  return <Navigate replace to={`${to}${q ? `?${q}` : ""}`} />;
}

export function MovedStats() {
  const [params] = useSearchParams();
  const [to, tab] = STATS[params.get("tab") ?? ""] ?? STATS.levels;
  return <Moved to={to} tab={tab} />;
}
