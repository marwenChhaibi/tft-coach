import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import App from "../App";
import { resetMode } from "../api/client";
import { lobbyStatus, normalizeGameLobby, normalizeLobby } from "../api/lobby";
import { gameLobby, lobby, route } from "../mocks/build";
import { LobbyView } from "../pages/Lobby";

const renderAt = (url: string) => render(
  <MemoryRouter initialEntries={[url]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}><App /></MemoryRouter>,
);
const wrap = (ui: React.ReactElement) => render(<MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>{ui}</MemoryRouter>);

beforeEach(() => resetMode("mock"));

const comp = (key: string, extra: Record<string, unknown> = {}) => ({
  comp: key, name: key, carry: key, carry_name: key, carry_icon: null, traits: [],
  lobby_games: 4, lobby_play_rate: 0.1, lobby_avg_place: 4.5, challenger_avg_place: 4.2, ...extra,
});

describe("lobby data", () => {
  it("the mock is routed for the lobby and a game's lobby", () => {
    expect(route("/api/lobby?set=19")).toEqual(lobby("19"));
    const g = route("/api/games/EUW1_8083363321/lobby") as Record<string, any>;
    expect(g.players).toHaveLength(8);
  });

  it("marks open and crowded comps listed by key, and reads percents as shares", () => {
    const l = normalizeLobby({
      games: 20,
      comps: [comp("a", { lobby_play_rate: 12 }), comp("b"), comp("c")],
      open: ["a"], crowded: ["b"],
      contest: [{ contested: 3, games: 2, avg_place: 6, baseline_avg_place: 5 }, { contested: 0, games: 9, avg_place: 4, baseline_avg_place: 4.4 }],
      rule: "  ",
    });
    expect(l.open.map((c) => c.key)).toEqual(["a"]);
    expect(l.comps.find((c) => c.key === "b")?.status).toBe("crowded");
    expect(l.comps.find((c) => c.key === "c")?.status).toBeNull();
    expect(l.comps[0].lobby_play_rate).toBeCloseTo(0.12);
    expect(l.contest.map((r) => r.contested)).toEqual([0, 2]);
    expect(l.rule).toBeNull();
    expect(lobbyStatus(l, "a")?.status).toBe("open");
    expect(lobbyStatus(l, "c")).toBeNull();
    expect(lobbyStatus(undefined, "a")).toBeNull();
  });

  it("merges a timeline given as winner/you lists and sorts players", () => {
    const g = normalizeGameLobby({
      players: [{ placement: 2, is_you: true, units: [] }, { placement: 1, units: [], contested_you: true }],
      timeline: { winner: [{ round: "3-2", level: 6 }], you: [{ round: "3-2", level: 5 }] },
    });
    expect(g.players.map((p) => p.placement)).toEqual([1, 2]);
    expect(g.timeline).toEqual([{ round: "3-2", winner: expect.objectContaining({ level: 6 }), you: expect.objectContaining({ level: 5 }) }]);
  });
});

describe("lobby screen", () => {
  it("shows the cards, the contest chart with its rule, and a labelled scatter with a table", () => {
    const l = normalizeLobby(lobby("19"));
    wrap(<LobbyView lobby={l} />);
    expect(screen.getByText("Open in your lobbies")).toBeInTheDocument();
    expect(screen.getByText("Crowded in your lobbies")).toBeInTheDocument();
    if (l.rule) expect(screen.getByText(l.rule)).toBeInTheDocument();
    expect(screen.getByText("Who beats you")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: /Lobby play rate against challenger/ })).toBeInTheDocument();
    const card = screen.getByText("Strong and open").closest(".card") as HTMLElement;
    fireEvent.click(within(card).getByRole("button", { name: /table/i }));
    expect(within(card).getByRole("table")).toBeInTheDocument();
    expect(within(card).getAllByRole("row").length).toBe(l.comps.length + 1);
  });

  it("is in the nav and loads from the mock", async () => {
    renderAt("/lobby");
    expect(await screen.findByText("Open in your lobbies", {}, { timeout: 5000 })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Lobby" })).toBeInTheDocument();
  });

  it("the game page lists the 8 players and who contested him", async () => {
    renderAt("/games/EUW1_8083363321");
    expect(await screen.findByText("You", { selector: "strong" }, { timeout: 5000 })).toBeInTheDocument();
    const raw = gameLobby("EUW1_8083363321")!;
    const contested = raw.players.filter((p: { contested_you?: boolean }) => p.contested_you).length;
    expect(screen.queryAllByText("contested you")).toHaveLength(contested);
  });

  it("meta comp cards carry an open or crowded chip", async () => {
    renderAt("/meta");
    const chips = await screen.findAllByText(/(Open|Crowded) at your rank/, {}, { timeout: 5000 });
    expect(chips.length).toBeGreaterThan(0);
  });
});
