import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import App from "../App";
import { resetMode } from "../api/client";
import type { AfterGame } from "../api/types";
import { AfterGameBlock } from "../components/AfterGame";

const view = (over: Partial<AfterGame> = {}): AfterGame => ({
  in_game: false, rounds: ["2-1", "3-2", "4-2"], augments: ["First Thing", "Second Thing"],
  encounters: [{ group: "Items", names: ["Item Forge", "Superstar"] }],
  games: [{ match_id: "MOCK_2", ended_at: "2030-01-02T10:00:00+01:00", placement: 3, answer: null },
    { match_id: "MOCK_1", ended_at: "2030-01-01T10:00:00+01:00", placement: 5, answer: null }],
  ...over,
});
const none = { "2-1": null, "3-2": null, "4-2": null };

let sent: { url: string; body: unknown }[];
let current: AfterGame;
let putStatus: number;
beforeEach(() => {
  sent = []; current = view(); putStatus = 200;
  resetMode("live");
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    if (init?.method !== "PUT") return new Response(JSON.stringify(current), { status: 200 });
    const body = JSON.parse(String(init.body));
    sent.push({ url, body });
    return new Response(JSON.stringify({ answer: body }), { status: putStatus });
  }));
});
afterEach(() => { vi.unstubAllGlobals(); vi.useRealTimers(); resetMode(); });
const tap = (name: string | RegExp) => fireEvent.click(screen.getByRole("button", { name }));

describe("after-game tap", () => {
  it("saves the tapped encounter and the chosen augment, and leaves the rest empty", async () => {
    render(<AfterGameBlock />);
    fireEvent.click(await screen.findByRole("button", { name: "Item Forge" }));
    expect(screen.getByRole("button", { name: "Item Forge" })).toHaveAttribute("aria-pressed", "true");
    fireEvent.change(screen.getByLabelText("Augment at 3-2"), { target: { value: "second thing" } });
    tap("Save");
    await screen.findByText(/Item Forge · 3-2 Second Thing/);
    expect(sent).toEqual([{ url: "/api/after-game/MOCK_2", body: { encounter: "Item Forge", augments: { ...none, "3-2": "Second Thing" } } }]);
  });

  it("a second tap takes the encounter back", async () => {
    render(<AfterGameBlock />);
    fireEvent.click(await screen.findByRole("button", { name: "Item Forge" }));
    tap("Item Forge");
    expect(screen.getByRole("button", { name: "Item Forge" })).toHaveAttribute("aria-pressed", "false");
  });

  it("the whole screen can be skipped, and noted later", async () => {
    render(<AfterGameBlock />);
    await screen.findByRole("button", { name: "Skip" });
    tap("Skip");
    await screen.findByText(/Skipped/);
    expect(sent[0].body).toEqual({ encounter: null, augments: none });
    tap(/Change/);
    expect(screen.getByRole("button", { name: "Save" })).toBeInTheDocument();
  });

  it("a name that is not in the list is not sent", async () => {
    render(<AfterGameBlock />);
    fireEvent.change(await screen.findByLabelText("Augment at 2-1"), { target: { value: "firs" } });
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
    expect(screen.getByText(/pick a name from the list/i)).toBeInTheDocument();
  });

  it("shows nothing during a game, also on a page that was already open", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const { container } = render(<AfterGameBlock />);
    await screen.findByRole("button", { name: "Skip" });
    current = view({ in_game: true, games: [] });
    await act(async () => { await vi.advanceTimersByTimeAsync(61_000); });
    await waitFor(() => expect(container).toBeEmptyDOMElement());
  });

  it("shows nothing when no ranked game is finished", async () => {
    current = view({ games: [] });
    const { container } = render(<AfterGameBlock />);
    await waitFor(() => expect(fetch).toHaveBeenCalled());
    expect(container).toBeEmptyDOMElement();
  });

  it("says so when saving failed, and keeps what was tapped", async () => {
    putStatus = 503;
    render(<AfterGameBlock />);
    fireEvent.click(await screen.findByRole("button", { name: "Superstar" }));
    tap("Save");
    expect(await screen.findByRole("alert")).toHaveTextContent(/Not saved/);
    expect(screen.getByRole("button", { name: "Superstar" })).toHaveAttribute("aria-pressed", "true");
  });

  it("an earlier game can be noted from the list", async () => {
    render(<AfterGameBlock />);
    await screen.findByRole("button", { name: "Skip" });
    fireEvent.click(screen.getByText(/2 ranked games/));
    fireEvent.click(screen.getAllByRole("button", { name: /^Note/ })[0]);
    tap("Superstar");
    tap("Save");
    await waitFor(() => expect(sent[0]?.url).toBe("/api/after-game/MOCK_1"));
  });

  it("is on Home, with no rate or grade", async () => {
    resetMode("mock");
    render(<MemoryRouter initialEntries={["/"]}><App /></MemoryRouter>);
    const card = (await screen.findByRole("heading", { name: "After the game" })).closest("section, .card") as HTMLElement;
    expect(card).toHaveTextContent(/only on this PC/);
    expect(card).not.toHaveTextContent(/%|win rate|tier/i);
  });
});
