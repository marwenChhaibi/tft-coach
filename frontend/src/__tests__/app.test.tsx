import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router-dom";
import App from "../App";
import { resetMode } from "../api/client";
import { DataTable } from "../components/ui";
import { Quiz } from "../pages/Prepare";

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
  it("lands on the profile for the newest set", async () => {
    renderAt("/");
    expect(await screen.findByText("49", {}, { timeout: 5000 })).toBeInTheDocument();
    expect(screen.getByText(/Sample data/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Profile" })).toHaveClass("on");
    expect(screen.getByText("Your top advice")).toBeInTheDocument();
    expect(screen.getByText("Gold II")).toBeInTheDocument();
    expect(screen.getAllByText(/costs ~0.62 places/)).toHaveLength(1);
    // a comp in "What works" is not repeated in "What costs you"
    const works = within(screen.getByRole("table", { name: "What works" })).queryAllByRole("row").map((r) => r.textContent);
    const costs = within(screen.getByRole("table", { name: "What costs you" })).queryAllByRole("row").slice(1).map((r) => r.textContent);
    expect(costs.filter((t) => works.includes(t))).toEqual([]);
  });

  it("the set picker puts the set in the URL and refilters", async () => {
    renderAt("/");
    const picker = (await screen.findByLabelText("Set", { selector: "select" })) as HTMLSelectElement;
    await waitFor(() => expect(picker.value).toBe("19"));
    fireEvent.change(picker, { target: { value: "18" } });
    await waitFor(() => expect(screen.getByTestId("where").textContent).toContain("set=18"));
    expect(await screen.findByText("48")).toBeInTheDocument();
    // nav links keep the chosen set
    expect(screen.getByRole("link", { name: "Units" }).getAttribute("href")).toContain("set=18");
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
    renderAt("/games/EUW1_8083363321");
    expect(await screen.findByText("Round by round", {}, { timeout: 5000 })).toBeInTheDocument();
    expect(screen.getByText("Health after the round")).toBeInTheDocument();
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
