import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import App from "../App";
import { resetMode } from "../api/client";
import type { TwoHabits } from "../api/types";
import { TwoHabitsCard } from "../components/TwoHabits";

const ID = "level-on-time", ITEMS = "items-built";
const base = (over: Partial<TwoHabits> = {}): TwoHabits => ({
  games: 0, goal_games: 20, start: 1798241400, last_game: null, not_recorded: [], ranked_games: [], checked_until: null, parts_missing: 0, patch_not_confirmed: 0,
  habits: [
    { id: ID, good: 0, of: 0, target: 0.69, reached: null, rolled_for_a_reason: 0, short_only_by_rolls: false },
    { id: ITEMS, good: 0, of: 0, target: 0.69, reached: null, rolled_for_a_reason: 0, short_only_by_rolls: false },
  ],
  ...over,
});
const last = (over: Partial<NonNullable<TwoHabits["last_game"]>> = {}) => ({
  match_id: "MOCK_1", ended_at: "2030-01-01T10:00:00+01:00", placement: 5, last_round: "5-2", recorded: true, missed: [], not_counted: [], ...over,
});
const show = (d: TwoHabits) => render(<MemoryRouter><TwoHabitsCard d={d} /></MemoryRouter>).container;

describe("two habits block", () => {
  it("before the first game it shows no percentage", () => {
    const c = show(base());
    expect(c).toHaveTextContent("0 of 20 ranked games");
    expect(c).toHaveTextContent(/No ranked game counted yet/);
    expect(c).not.toHaveTextContent(/(^|\D)0%/);
  });

  it("shows both rates against their targets and names the missed moments", () => {
    const d = base({ games: 3, last_game: last({ missed: [
      { habit: ID, round: "3-7", level: 7, reason: null },
      { habit: ID, round: "4-2", level: 8, reason: "6 rolls, main item holder is a 3-cost" },
      { habit: ITEMS, round: "3-2", loose: 3, reason: null }] }) });
    d.habits[0] = { ...d.habits[0], good: 3, of: 4 };
    d.habits[1] = { ...d.habits[1], good: 2, of: 6 };
    const c = show(d);
    expect(c).toHaveTextContent("75%");
    expect(c).toHaveTextContent(/3 of 4 · target 69%/);
    expect(c).toHaveTextContent(/2 of 6 · target 69%/);
    expect(screen.getByText(/Not level 7 at 3-7/)).toBeInTheDocument();
    expect(screen.getByText(/6 rolls, main item holder is a 3-cost/)).toBeInTheDocument();
    expect(screen.getByText(/3 loose components at 3-2/)).toBeInTheDocument();
  });

  it("a last game without a recording says not counted, never zero missed", () => {
    const g = last({ recorded: false, placement: 8, last_round: "3-3", not_counted: [
      { habit: ID, round: null, why: "no recording" }, { habit: ITEMS, round: null, why: "no recording" }] });
    const c = show(base({ last_game: g, not_recorded: [g] }));
    expect(c).toHaveTextContent(/Not counted: no recording/);
    expect(c).not.toHaveTextContent(/Nothing missed/);
    expect(c).toHaveTextContent(/1 game not counted/);
  });

  it("says when the patch of a counted game is not confirmed, and only then", () => {
    expect(show(base({ games: 2, patch_not_confirmed: 1 }))).toHaveTextContent(/Patch not confirmed for 1 of the counted games/);
    expect(show(base({ games: 2 }))).not.toHaveTextContent(/not confirmed/);
  });

  it("a part that could not be read is named next to the rest", () => {
    const c = show(base({ games: 1, last_game: last({ not_counted: [{ habit: ITEMS, round: "4-2", why: "item bench not recorded" }] }) }));
    expect(c).toHaveTextContent(/Not counted: items at 4-2 \(item bench not recorded\)/);
  });

  it("after 20 games it says whether each target is reached", () => {
    const d = base({ games: 20, last_game: last() });
    d.habits[0] = { ...d.habits[0], good: 23, of: 31, reached: false, rolled_for_a_reason: 3, short_only_by_rolls: true };
    d.habits[1] = { ...d.habits[1], good: 26, of: 40, reached: true };
    const c = show(d);
    expect(c).toHaveTextContent("Target reached");
    expect(c).toHaveTextContent(/Under target, only because of 3 rolls at level 7/);
    expect(c).toHaveTextContent(/Nothing missed/);
  });

  it("without a look at Riot it says missing games are not checked, never zero", () => {
    const c = show(base({ games: 1, last_game: last(), ranked_games: [last()] }));
    expect(c).toHaveTextContent(/Missing games not checked/);
    expect(c).not.toHaveTextContent(/(^|\D)0 (games )?(missing|not recorded)/);
  });

  it("lists every ranked game as recorded or not, and how far Riot was asked", () => {
    const g = last({ match_id: "MOCK_2", recorded: false, placement: 8 });
    const c = show(base({ games: 1, last_game: last(), not_recorded: [g], ranked_games: [g, last()], checked_until: "2030-01-02T10:00:00+01:00" }));
    expect(c).toHaveTextContent(/2 ranked games since the start/);
    expect(screen.getAllByRole("listitem", { hidden: true }).map((x) => x.textContent)).toEqual([
      expect.stringMatching(/8th.*not recorded/), expect.stringMatching(/5th.*recorded/)]);
    expect(c).toHaveTextContent(/Missing games checked up to/);
    expect(c).not.toHaveTextContent(/not checked/);
  });

  it("is on Home", async () => {
    resetMode("mock");
    render(<MemoryRouter initialEntries={["/"]}><App /></MemoryRouter>);
    const card = (await screen.findByRole("heading", { name: "Your two habits" }, { timeout: 5000 })).closest(".card") as HTMLElement;
    expect(within(card).getByText(/of 20 ranked games/)).toBeInTheDocument();
  });
});
