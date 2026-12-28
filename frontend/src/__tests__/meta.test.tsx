import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router-dom";
import App from "../App";
import { resetMode } from "../api/client";
import { normalizeMeta, stageX, tryNext } from "../api/meta";
import type { MetaComp } from "../api/types";
import { meta, route } from "../mocks/build";
import { ItemLookup, LevelTimeline, MetaView, Openers } from "../pages/Meta";

function Where() {
  const l = useLocation();
  return <output data-testid="where">{l.pathname + l.search}</output>;
}
const renderAt = (url: string) => render(
  <MemoryRouter initialEntries={[url]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
    <App /><Where />
  </MemoryRouter>,
);
const wrap = (ui: React.ReactElement) => render(<MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>{ui}</MemoryRouter>);

beforeEach(() => resetMode("mock"));

describe("meta data", () => {
  it("the mock speaks the backend's JSON and is routed", () => {
    const raw = meta("19");
    expect(raw.sources[0]).toHaveProperty("source");
    expect(raw.comps[0].carry).toEqual(expect.any(String));
    expect(Object.keys(raw.comps[0].level_timing)).toEqual(["lvl7", "lvl8", "lvl9", "reached"]);
    expect(raw.items[0]).toHaveProperty("best_holders");
    expect(route("/api/meta?set=19")).toEqual(raw);
    const m = normalizeMeta(raw);
    expect(m.sources[0].name).toContain("MetaTFT");
    expect(m.openers.length).toBeGreaterThan(3);
    for (const o of m.openers) expect(o.units).toHaveLength(3);
    expect(m.starters.length).toBeGreaterThan(3);
    for (const s of m.starters) expect(s.units[0].share).toBe(1);
    expect(m.comps.length).toBeGreaterThan(4);
    for (const c of m.comps) {
      expect(c.carry.cost).toBeGreaterThan(0);
      expect(c.core_units.some((u) => u.id === c.carry.id)).toBe(false);
      expect(c.carry_items[0].items.length).toBe(3);
      expect(Object.keys(c.level_timing)).toEqual(["7", "8", "9"]);
      expect(c.guide.length).toBeGreaterThan(0);
    }
    expect(m.items.every((i) => i.holders.length > 0 && i.holders[0].unit.name)).toBe(true);
  });

  it("maps the backend comp, opener and item fields", () => {
    const m = normalizeMeta({
      sources: [{ source: "MetaTFT challenger recordings", games: 186, fetched_at: "2026-12-21T09:00:00+00:00" }],
      openers: [{ units: [{ id: "a", name: "A", cost: 1 }], games: 8, avg_place: 4, top4_rate: 0.5, win_streak_rate: 0.25,
        common_carousel_or_first_items: [{ item: { id: "i", name: "Bow", icon: null }, games: 3, round: "2-1" }], yours: { games: 2, avg_place: 5 } }],
      comps: [{
        carry: "TFT19_Jinx", carry_name: "Jinx", carry_icon: null, games: 30, avg_place: 3.9, top4_rate: 0.6, play_rate: 0.08,
        core_units: [{ id: "TFT19_Jinx", name: "Jinx", cost: 4, stars: 2 }, { id: "TFT19_Vi", name: "Vi", cost: 2, stars: 2 }],
        carry_items: [{ items: [{ id: "x", name: "X" }], games: 5, avg_place: 3.2 }],
        level_timing: { lvl7: "3-2", lvl8: "4-1", lvl9: null, reached: { lvl7: 1, lvl8: 0.9, lvl9: 0.2 } },
        rolldown_round: "4-1", rolldown_level: 8, yours: { games: 3, avg_place: 4.33 }, guide: ["Level 7 at 3-2"],
      }],
      items: [{ id: "i", name: "Bow", icon: null, games: 40, avg_place: 4.2, top4_rate: 0.5, first_slam_rate: 0.1,
        best_holders: [{ id: "TFT19_Vi", name: "Vi", icon: null, games: 4, avg_place: 3.5 }],
        diamond: { games: 9000, avg_place: 4.4, top4_rate: 57.48 } }],
    });
    expect(m.sources[0]).toMatchObject({ name: "MetaTFT challenger recordings", games: 186 });
    expect(m.openers[0]).toMatchObject({ win_streak_rate: 0.25, first_items: [{ item: { name: "Bow" }, round: "2-1" }], yours: { games: 2, avg_place: 5, top4_rate: null } });
    const c = m.comps[0];
    expect(c).toMatchObject({ key: "TFT19_Jinx", name: "Jinx", carry: { cost: 4, stars: 2 }, play_rate: 0.08, rolldown_level: 8 });
    expect(c.core_units.map((u) => u.name)).toEqual(["Vi"]);
    expect(c.carry_items[0]).toMatchObject({ games: 5, avg_place: 3.2, top4_rate: null });
    expect(c.level_timing).toEqual({ 7: "3-2", 8: "4-1", 9: null });
    expect(c.level_reached).toEqual({ 7: 1, 8: 0.9, 9: 0.2 });
    expect(m.items[0]).toMatchObject({ stats: { games: 40 }, diamond: { games: 9000, top4_rate: expect.closeTo(0.5748, 6) }, first_slam_rate: 0.1,
      holders: [{ unit: { id: "TFT19_Vi", name: "Vi" }, games: 4, avg_place: 3.5 }] });
  });

  it("normalizes the other accepted shapes", () => {
    const m = normalizeMeta({
      sources: ["MetaTFT"],
      openers: [{ units: ["TFT19_A", { id: "TFT19_B", name: "B", cost: 2 }, "TFT19_C"], stats: { games: 10, avg_place: 4.1, top4_rate: 0.5 } }],
      comps: [{
        carry: "TFT19_Jinx", carry_name: "Jinx", carry_icon: "j.png", games: 40, avg_place: 3.9, top4_rate: 0.6,
        trait_list: [{ id: "t", name: "T" }], guide: "Slam a bow",
        level_timing: [{ level: 7, round: "3-5" }, { level: 8, round: "4-2" }, { level: 9, round: null }],
      }],
    });
    expect(m.sources).toEqual([{ name: "MetaTFT" }]);
    expect(m.openers[0]).toMatchObject({ games: 10, avg_place: 4.1, units: [{ id: "TFT19_A", name: "TFT19_A" }, { name: "B" }, {}] });
    const c = m.comps[0];
    expect(c.carry).toMatchObject({ id: "TFT19_Jinx", name: "Jinx", icon: "j.png" });
    expect(c.name).toBe("Jinx");
    expect(c.stats).toEqual({ games: 40, avg_place: 3.9, top4_rate: 0.6 });
    expect(c.traits).toHaveLength(1);
    expect(c.guide).toEqual(["Slam a bow"]);
    expect(c.level_timing).toEqual({ 7: "3-5", 8: "4-2", 9: null });
    expect(c.yours).toBeNull();
    expect(m.items).toEqual([]);
  });

  it("stageX places rounds on the stage axis", () => {
    expect(stageX("2-1")).toBe(2);
    expect(stageX("4-1")).toBe(4);
    expect(stageX("4-2")).toBeCloseTo(4 + 1 / 7);
    expect(stageX(null)).toBeNull();
    expect(stageX("soon")).toBeNull();
  });

  it("tryNext picks the best comp played fewer than 3 times", () => {
    const c = (key: string, avg: number, mine: number): MetaComp => ({
      key, name: key, carry: { id: key, name: key }, core_units: [], carry_items: [], traits: [], level_timing: {}, guide: [],
      stats: { games: 100, avg_place: avg, top4_rate: 0.5 }, yours: mine ? { games: mine, avg_place: 4, top4_rate: 0.5 } : null,
    });
    expect(tryNext([c("a", 4.2, 0), c("b", 3.8, 9), c("c", 4.0, 2)])?.key).toBe("c");
    expect(tryNext([c("b", 3.8, 9)])).toBeNull();
  });
});

describe("meta screen", () => {
  it("a comp is one line until opened, and closes again", () => {
    const m = normalizeMeta(meta("19"));
    wrap(<MetaView meta={m} />);
    expect(screen.queryByText("When to level")).toBeNull();
    const first = [...m.comps].sort((a, b) => a.stats.avg_place! - b.stats.avg_place!)[0];
    const row = screen.getByRole("button", { name: first.name });
    expect(row).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(row);
    expect(row).toHaveAttribute("aria-expanded", "true");
    expect(screen.getAllByText("When to level")).toHaveLength(1);
    fireEvent.click(row);
    expect(screen.queryByText("When to level")).toBeNull();
  });

  it("sorts comps by average place and filters to the ones you play", () => {
    const m = normalizeMeta(meta("19"));
    wrap(<MetaView meta={m} />);
    const heads = () => screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent);
    const sorted = [...m.comps].sort((a, b) => a.stats.avg_place! - b.stats.avg_place!).map((c) => c.name);
    expect(heads()).toEqual(sorted);
    fireEvent.click(screen.getByRole("tab", { name: /^You play/ }));
    const mine = m.comps.filter((c) => (c.yours?.games ?? 0) > 0);
    expect(mine.length).toBeGreaterThan(0);
    expect(heads()).toHaveLength(mine.length);
    expect(screen.queryAllByText("Not played yet")).toHaveLength(0);
    fireEvent.click(screen.getByRole("tab", { name: /^New to you/ }));
    expect(heads()).toHaveLength(m.comps.length - mine.length);
  });

  it("says the level timing in words", () => {
    wrap(<LevelTimeline timing={{ 7: "3-2", 8: "4-1", 9: null }} rolldown="4-1" rolldownLevel={8} reached={{ 7: 1, 8: 0.9, 9: 0.2 }} />);
    expect(screen.getByRole("img")).toHaveAccessibleName("Level 7 at 3-2, level 8 at 4-1, no level 9, roll down at 4-1 on level 8");
    expect(screen.getByText("Level 9 in only 20% of games")).toBeInTheDocument();
    cleanup();
    wrap(<LevelTimeline timing={{ 7: "3-5", 8: "6-1", 9: "6-1" }} rolldown="4-6" />);
    expect(screen.getByTitle("Level 8 at 6-1")).toBeVisible();
    expect(screen.getByTitle("Level 9 at 6-1")).toBeVisible();
    expect(screen.getAllByText("6-1", { selector: ".tl-level small" })).toHaveLength(1);
  });

  it("item lookup shows the best holders of the picked item", () => {
    const m = normalizeMeta(meta("19"));
    wrap(<ItemLookup items={m.items} />);
    const target = m.items[m.items.length - 1];
    fireEvent.change(screen.getByLabelText("Search items"), { target: { value: target.name } });
    fireEvent.click(within(screen.getByRole("list", { name: "Items" })).getByRole("button", { name: target.name }));
    const table = screen.getByRole("table", { name: `Best holders of ${target.name}` });
    const best = [...target.holders].sort((a, b) => a.avg_place! - b.avg_place!)[0];
    expect(within(table).getAllByRole("row")[1].textContent).toContain(best.unit.name);
  });

  it("the old advice links Try next to that comp's card on the Meta screen", async () => {
    renderAt("/improve/old?tab=home");
    const link = await screen.findByRole("link", { name: /See the comp/ }, { timeout: 5000 });
    const want = tryNext(normalizeMeta(meta("19")).comps)!;
    expect(screen.getByRole("heading", { name: want.name })).toBeInTheDocument();
    fireEvent.click(link);
    await waitFor(() => expect(screen.getByTestId("where").textContent).toContain(`comp=${encodeURIComponent(want.key)}`));
    const card = await screen.findByRole("listitem", { name: want.name }, { timeout: 5000 });
    expect(card).toHaveClass("focused");
  });
});

describe("best starters", () => {
  it("shows the best six openers first, the rest on request", () => {
    const openers = Array.from({ length: 8 }, (_, i) => ({ key: `k${i}`, units: [{ id: `u${i}`, name: `Unit ${i}`, cost: 1 }], games: 5, avg_place: 2 + i / 10, top4_rate: 0.6 }));
    const m = normalizeMeta({ starters: [], openers });
    render(<MemoryRouter><Openers starters={m.starters} openers={m.openers} /></MemoryRouter>);
    expect(screen.getAllByRole("listitem")).toHaveLength(6);
    fireEvent.click(screen.getByRole("button", { name: "Show all 8" }));
    expect(screen.getAllByRole("listitem")).toHaveLength(8);
    expect(screen.queryByRole("button", { name: /Show all/ })).toBeNull();
  });

  it("shows starters around one unit, with partner shares, before exact openers", () => {
    const m = normalizeMeta({
      starters: [{ key: "z", units: [{ id: "z", name: "Ziggs", cost: 1, stars: 2, share: 1 }, { id: "e", name: "Elise", cost: 1, share: 0.444 }],
        games: 9, avg_place: 2.89, top4_rate: 0.778 }],
      openers: [{ key: "z+e", units: [{ id: "z", name: "Ziggs", cost: 1 }, { id: "e", name: "Elise", cost: 1 }, { id: "i", name: "Illaoi", cost: 2 }],
        games: 5, avg_place: 4, top4_rate: 0.6 }],
    });
    render(<MemoryRouter><Openers starters={m.starters} openers={m.openers} /></MemoryRouter>);
    const [first, second] = screen.getAllByRole("heading", { level: 2 });
    expect(first).toHaveTextContent("Start around one unit");
    expect(second).toHaveTextContent("Exact openers");
    expect(screen.getByText("#1 · Ziggs")).toBeInTheDocument();
    expect(screen.getByText("44%")).toBeInTheDocument();
  });
});
