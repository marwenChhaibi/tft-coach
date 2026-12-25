import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router-dom";
import App from "../App";
import { resetMode } from "../api/client";
import { globalStats } from "../mocks/global";
import { route } from "../mocks/build";
import { fmtGain, styleText } from "../pages/Stats";
import { fmtShare } from "../pages/StatsByRank";

const Where = () => <output data-testid="where">{useLocation().search}</output>;
const renderAt = (url: string) => render(
  <MemoryRouter initialEntries={[url]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}><App /><Where /></MemoryRouter>,
);
const where = () => screen.getByTestId("where").textContent;

beforeEach(() => resetMode("mock"));

describe("stats page", () => {
  it("is in the menu and routed; every id has a name", () => {
    const d = globalStats();
    expect(route("/api/global")).toEqual(d);
    for (const l of d.levels) for (const b of l.boards) for (const u of b.units) expect(d.units[u]).toBeTruthy();
  });

  it("shows the strongest boards of a level, what comes next and the comp they become", async () => {
    renderAt("/stats");
    expect(await screen.findByText(/held at level 4/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Openers & boards" })).toBeInTheDocument();
    const cards = screen.getAllByRole("article");
    expect(cards).toHaveLength(12);
    expect(within(cards[0]).getByText("75%")).toBeInTheDocument();
    expect(within(cards[0]).getByText(/9,000 rounds/)).toBeInTheDocument(); // held boards are counted in rounds, not games
    expect(within(cards[0]).getByText("Next, at level 5")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Show more" }));
    expect(screen.getAllByRole("article")).toHaveLength(14);
    fireEvent.click(screen.getByRole("tab", { name: "Level 9" }));
    expect(await screen.findByText(/ended on at level 9/)).toBeInTheDocument();
    expect(where()).toContain("level=9");
    fireEvent.click(within(screen.getAllByRole("article")[0]).getByRole("button", { name: "Jinx comp" }));
    await waitFor(() => expect(where()).toContain("comp=1"));
    expect(screen.getByText("Might work as well")).toBeInTheDocument();
  });

  it("filters boards by champion", async () => {
    renderAt("/stats?level=4");
    fireEvent.change(await screen.findByLabelText("With"), { target: { value: "Jinx" } });
    for (const c of screen.getAllByRole("article")) expect(within(c).getAllByTitle("Jinx").length).toBeGreaterThan(0);
  });

  it("component table: picking one shows its items and who holds them", async () => {
    renderAt("/stats?tab=components");
    fireEvent.click((await screen.findAllByRole("button", { name: "Chain Vest" }))[0]);
    const table = await screen.findByRole("table", { name: "Items made with Chain Vest" });
    expect(within(table).getAllByRole("row").length).toBeGreaterThan(5);
  });

  it("champions: components always needed, the ones that help, and a full card", async () => {
    renderAt("/stats?tab=champions");
    const table = await screen.findByRole("table", { name: "Champions and their components" });
    fireEvent.click(within(table).getByRole("button", { name: /Jinx/ }));
    const comps = await screen.findByRole("table", { name: "Components on Jinx" });
    expect(within(comps).getAllByRole("row")).toHaveLength(9);
    expect(within(comps).getByText("90%")).toBeInTheDocument();
  });

  it("comps: the less played ones that are still strong", async () => {
    renderAt("/stats?tab=comps");
    const rows = async () => within(await screen.findByRole("table", { name: "Comps" })).getAllByRole("row").length - 1;
    expect(await rows()).toBe(4);
    fireEvent.click(screen.getByRole("tab", { name: "Less played, still strong" }));
    expect(await rows()).toBe(1);
  });

  it("comps by rank: opens on yours, keeps the choice in the address, leaves small samples unranked", async () => {
    renderAt("/stats?tab=comps&comp=1");
    const first = async () => within(await screen.findByRole("table", { name: "Comps" })).getAllByRole("row")[1].textContent;
    expect(await screen.findByLabelText("Rank")).toHaveValue("PLATINUM");
    expect(await first()).toContain("4.10"); // comp 4 is the best in Platinum, the worst in Gold
    const table = screen.getByRole("table", { name: "Results by rank" });
    expect(within(table).getByText("Platinum (yours)")).toBeInTheDocument();
    expect(within(table).getAllByRole("row")).toHaveLength(4);
    fireEvent.change(screen.getByLabelText("Rank"), { target: { value: "GOLD" } });
    await waitFor(() => expect(where()).toContain("rank=GOLD"));
    expect(await first()).toContain("4.00");
    fireEvent.change(screen.getByLabelText("Rank"), { target: { value: "MASTER" } });
    const comps = screen.getByRole("table", { name: "Comps" });
    expect(within(within(comps).getAllByRole("row")[4]).getByText("Too few boards")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Rank"), { target: { value: "all" } });
    expect(await screen.findByText("Every comp, best first")).toBeInTheDocument();
    expect(screen.getByText("Ranks counted: Diamond and up.")).toBeInTheDocument();
    expect(screen.getByRole("option", { name: "Diamond and up" })).toBeInTheDocument();
    expect(screen.queryByText(/all ranks/i)).toBeNull();
  });

  it("wording", () => {
    expect([fmtGain(0.254), fmtGain(-0.1), fmtGain(0.001)]).toEqual(["+0.25", "−0.10", "0.00"]);
    expect([styleText("lvl 6"), styleText("Fast 8"), styleText(null)]).toEqual(["Roll at level 6", "Fast 8", "—"]);
  });

  it("units at your rank: opens on yours, another rank changes the order, small samples stay last", async () => {
    renderAt("/stats?tab=ranks");
    const rows = () => within(screen.getByRole("table", { name: "Units by rank" })).getAllByRole("row").slice(1).map((r) => r.textContent ?? "");
    expect(await screen.findByLabelText("Rank")).toHaveValue("PLATINUM");
    expect(rows()[0]).toContain("Jinx");
    expect(rows()[0]).toContain("3.90");
    fireEvent.change(screen.getByLabelText("Rank"), { target: { value: "GOLD" } });
    await waitFor(() => expect(rows()[0]).not.toContain("Jinx"));
    expect(where()).toContain("rank=GOLD");
    fireEvent.change(screen.getByLabelText("Rank"), { target: { value: "MASTER" } });
    await waitFor(() => expect(rows()[0]).toContain("Jinx"));
    expect(rows()[1]).toContain("Too few boards");
    fireEvent.change(screen.getByLabelText("Cost"), { target: { value: "1" } });
    expect(rows().some((r) => r.includes("Garen"))).toBe(true);
    expect(rows().some((r) => r.includes("Jinx"))).toBe(false);
  });

  it("items and traits at your rank: kinds of items apart, steps named only as far as known", async () => {
    renderAt("/stats?tab=ranks&kind=items");
    const items = await screen.findByRole("table", { name: "Items by rank" });
    expect(within(items).getByText("Infinity Edge")).toBeInTheDocument();
    expect(within(items).queryByText("KDA Emblem")).toBeNull();
    fireEvent.change(screen.getByLabelText("Show", { selector: "select" }), { target: { value: "emblem" } });
    expect(within(items).getByText("KDA Emblem")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("tab", { name: "Traits" }));
    const traits = await screen.findByRole("table", { name: "Traits by rank" });
    expect(where()).toContain("kind=traits");
    expect(within(traits).getByText("KDA 4")).toBeInTheDocument();
    expect(screen.getByText(/270,000 boards in Platinum/)).toBeInTheDocument(); // traits have their own count
    expect([fmtShare(0.0003), fmtShare(0.0864)]).toEqual(["<0.1%", "8.6%"]);
    expect(within(traits).getByText("Sniper, step 2 of 2")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Search traits"), { target: { value: "sniper" } });
    expect(within(traits).getAllByRole("row")).toHaveLength(3);
  });
});
