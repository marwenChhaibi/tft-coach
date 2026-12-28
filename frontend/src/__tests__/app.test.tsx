import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router-dom";
import App from "../App";
import { resetMode } from "../api/client";
import { DataTable } from "../components/ui";
import { Quiz } from "../pages/Improve";
import { TempoCard } from "../pages/Tempo";

function Where() {
  const l = useLocation();
  return <output data-testid="where">{l.pathname + l.search}</output>;
}

function renderAt(url: string) {
  return render(
    <MemoryRouter initialEntries={[url]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <App />
      <Where />
    </MemoryRouter>,
  );
}

beforeEach(() => resetMode("mock"));

describe("app on sample data", () => {
  it("lands on Home for the newest set: where you stand, last games, a link to the one page", async () => {
    renderAt("/");
    expect(await screen.findByText("49", {}, { timeout: 5000 })).toBeInTheDocument();
    expect(screen.getByText(/Sample data/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Home" })).toHaveClass("on");
    expect(screen.getByText("Gold II")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Read it/ })).toHaveAttribute("href", expect.stringMatching(/^\/improve/));
    const last = screen.getByRole("heading", { name: "Last games" }).closest(".card") as HTMLElement;
    expect((await within(last).findAllByRole("listitem")).length).toBeLessThanOrEqual(5);
  });

  it("the old advice cards still work among the old pages", async () => {
    renderAt("/improve/old?tab=home");
    expect(await screen.findByRole("heading", { name: "Work on this" }, { timeout: 5000 })).toBeInTheDocument();
    expect(screen.getAllByText(/costs ~0.62 places/)).toHaveLength(1);
    // only the costliest habit is open, the others wait behind a labelled fold
    const fold = screen.getByText(/more things? that cost you places/).closest("details")!;
    expect(fold.open).toBe(false);
    expect(fold).not.toHaveTextContent(/costs ~0.62 places/);
  });

  it("a comp in What works is not repeated in What costs you", async () => {
    renderAt("/mine");
    const works = within(await screen.findByRole("table", { name: "What works" }, { timeout: 5000 })).queryAllByRole("row").map((r) => r.textContent);
    const costs = within(screen.getByRole("table", { name: "What costs you" })).queryAllByRole("row").slice(1).map((r) => r.textContent);
    expect(works.length).toBeGreaterThan(1);
    expect(costs.filter((t) => works.includes(t))).toEqual([]);
  });

  it("the menu has two sides and shows only the pages of the one you are on", async () => {
    renderAt("/?set=18");
    const nav = await screen.findByRole("navigation");
    const labels = () => within(nav).getAllByRole("link").map((a) => a.getAttribute("aria-label") ?? a.textContent);
    expect(labels()).toEqual(["You", "Meta", "Home", "Games", "My comps & units", "Improve"]);
    fireEvent.click(within(nav).getByRole("link", { name: "Meta" }));
    expect(labels()).toEqual(["You", "Meta", "Comps", "Units & items", "Openers & boards", "Your lobbies"]);
    expect(screen.getByTestId("where").textContent).toBe("/meta?set=18");
    expect(within(nav).getByRole("link", { name: "Meta" })).toHaveAttribute("aria-current", "true");
    fireEvent.click(within(nav).getByRole("link", { name: "Units & items" }));
    expect(within(nav).getByRole("link", { name: "Comps" })).not.toHaveClass("on");
    expect(within(nav).getByRole("link", { name: "Units & items" })).toHaveClass("on");
  });

  it("old addresses open their new page and keep the rest of the address", async () => {
    for (const [from, to] of [
      ["/overview?set=18", "/games?set=18&tab=trends"],
      ["/units?set=18", "/mine?set=18&tab=units"],
      ["/items", "/mine?tab=items"],
      ["/comps", "/mine?tab=comps"],
      ["/comps?tab=traits&set=18", "/mine?tab=traits&set=18"],
      ["/challengers", "/improve/old?tab=challengers"],
      ["/prepare", "/improve/old?tab=plan"],
      ["/prepare?tab=quiz", "/improve/old?tab=quiz"],
      ["/improve?tab=habits", "/improve/old?tab=habits"],
      ["/lobby?set=19", "/meta/lobby?set=19"],
      ["/stats", "/meta/boards?tab=levels"],
      ["/stats?level=9", "/meta/boards?level=9&tab=levels"],
      ["/stats?tab=components&component=x", "/meta/units?tab=components&component=x"],
      ["/stats?tab=champions", "/meta/units?tab=champions"],
      ["/stats?tab=ranks&kind=items&rank=GOLD", "/meta/units?tab=ranks&kind=items&rank=GOLD"],
      ["/stats?tab=comps&comp=1", "/meta?tab=everyone&comp=1"],
      ["/meta?tab=openers", "/meta/boards?tab=openers"],
      ["/meta?tab=items", "/meta/units?tab=holders"],
    ]) {
      const { unmount } = renderAt(from);
      await waitFor(() => expect(screen.getByTestId("where").textContent).toBe(to));
      unmount();
    }
  });

  it("the set picker puts the set in the URL and refilters", async () => {
    renderAt("/");
    const picker = (await screen.findByLabelText("Set", { selector: "select" })) as HTMLSelectElement;
    await waitFor(() => expect(picker.value).toBe("19"));
    fireEvent.change(picker, { target: { value: "18" } });
    await waitFor(() => expect(screen.getByTestId("where").textContent).toContain("set=18"));
    expect(await screen.findByText("48")).toBeInTheDocument();
    // nav links keep the chosen set
    expect(screen.getByRole("link", { name: "Games" }).getAttribute("href")).toContain("set=18");
  });

  it("All sets asks the API for set=all (no set would mean the newest set only)", async () => {
    renderAt("/");
    const picker = (await screen.findByLabelText("Set", { selector: "select" })) as HTMLSelectElement;
    await waitFor(() => expect(picker.value).toBe("19"));
    fireEvent.change(picker, { target: { value: "all" } });
    await waitFor(() => expect(screen.getByTestId("where").textContent).toContain("set=all"));
    expect(await screen.findByText("97")).toBeInTheDocument();
  });

  it("opens every screen without crashing", async () => {
    for (const [url, text] of [
      ["/games", /games? shown|of \d+ games/i],
      ["/overview", "Where you finish"],
      ["/units", "All units"],
      ["/items", "All items"],
      ["/meta", "Best average place first"],
      ["/meta?tab=openers", /games$/],
      ["/meta?tab=items", "Pick an item"],
      ["/comps?tab=traits", "Every trait"],
      ["/challengers", "Where you fall behind"],
      ["/prepare", "Three things for the next game"],
      ["/prepare?tab=habits", "Your habits"],
      ["/improve", "Sample line one"],
      ["/improve/old", "Draven / Kai'Sa reroll"],
      ["/improve/old?tab=strategy", "Virtuosos Jhin, level 8 then 9"],
      ["/improve?tab=tempo", "Rules for the next game"],
    ] as const) {
      const { unmount } = renderAt(url);
      expect(await screen.findAllByText(text, {}, { timeout: 5000 })).not.toHaveLength(0);
      unmount();
    }
  });

  it("shows an empty state for augments in a set without them", async () => {
    renderAt("/comps?tab=augments&set=19");
    expect(await screen.findByText(/No augments in this set.s games/, {}, { timeout: 5000 })).toBeInTheDocument();
  });

  it("opens a game page with its timeline", async () => {
    renderAt("/games/MOCK_097");
    expect(await screen.findByText("Round by round", {}, { timeout: 5000 })).toBeInTheDocument();
    expect(screen.getByText("Health after the round")).toBeInTheDocument();
    const card = screen.getByRole("heading", { name: "What you could have done better" }).closest(".card") as HTMLElement;
    expect(within(card).getByText(/it cost 32 gold, you had 50/)).toBeInTheDocument();
    expect(within(card).getByText(/Buy XP to level 8 at 4-2/)).toBeInTheDocument();
  });
});

describe("levels and gold of one game", () => {
  it("a reroll comp shows no level rule, and a clean game says so", () => {
    render(<TempoCard t={{ reroll: true, steps: [], checks: [] }} />);
    expect(screen.getByText(/this is a reroll comp/)).toBeInTheDocument();
    expect(screen.getByText(/No clear levelling or gold mistake/)).toBeInTheDocument();
  });
});

describe("sortable table", () => {
  it("sorts by a column and flips direction", () => {
    render(
      <DataTable rowKey={(r) => r.n} rows={[{ n: "b", v: 2 }, { n: "a", v: 9 }, { n: "c", v: 5 }]}
        columns={[
          { key: "n", label: "Name", sort: (r) => r.n, render: (r) => r.n },
          { key: "v", label: "Value", numeric: true, sort: (r) => r.v, render: (r) => r.v },
        ]} />,
    );
    const firstCol = () => screen.getAllByRole("row").slice(1).map((r) => within(r).getAllByRole("cell")[0].textContent);
    expect(firstCol()).toEqual(["b", "a", "c"]);
    fireEvent.click(screen.getByRole("button", { name: /Value/ }));
    expect(firstCol()).toEqual(["a", "c", "b"]); // numeric starts high-first
    expect(screen.getByRole("columnheader", { name: /Value/ })).toHaveAttribute("aria-sort", "descending");
    fireEvent.click(screen.getByRole("button", { name: /Value/ }));
    expect(firstCol()).toEqual(["b", "c", "a"]);
  });
});

describe("quiz", () => {
  it("reveals the answer and keeps score", () => {
    render(
      <MemoryRouter>
        <Quiz questions={[
          { kind: "knowledge", title: "Q1", prompt: "Pick B", choices: ["A", "B"], answer: 1, why: "Because B." },
          { kind: "knowledge", title: "Q2", prompt: "Pick A", choices: ["A", "B"], answer: 0, why: "Because A." },
        ]} />
      </MemoryRouter>,
    );
    expect(screen.getByRole("status")).toHaveTextContent("0/2");
    fireEvent.click(screen.getAllByRole("button", { name: "B" })[0]);
    expect(screen.getByText("Because B.")).toBeInTheDocument();
    fireEvent.click(screen.getAllByRole("button", { name: /B/ })[1]);
    expect(screen.getByText(/Not quite/)).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("1/2");
    expect(screen.getByRole("status")).toHaveTextContent("All done.");
    fireEvent.click(screen.getByRole("button", { name: "Start again" }));
    expect(screen.getByRole("status")).toHaveTextContent("0/2");
  });
});
