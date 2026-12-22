import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router-dom";
import App from "../App";
import { resetMode } from "../api/client";
import { globalStats } from "../mocks/global";
import { route } from "../mocks/build";
import { fmtGain, styleText } from "../pages/Stats";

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
    expect(screen.getByRole("link", { name: "Stats" })).toBeInTheDocument();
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
  });

  it("wording", () => {
    expect([fmtGain(0.254), fmtGain(-0.1), fmtGain(0.001)]).toEqual(["+0.25", "−0.10", "0.00"]);
    expect([styleText("lvl 6"), styleText("Fast 8"), styleText(null)]).toEqual(["Roll at level 6", "Fast 8", "—"]);
  });
});
