import { challengers, comps, game, games, items, profile, route, sets, summary, units } from "../mocks/build";
import { REAL_ID } from "../mocks/real-game";

describe("mock backend follows the contract", () => {
  it("splits the 97 games 49 / 48 by set, newest first (the 8 unlabelled ones are Set 18)", () => {
    const s = sets();
    expect(s.map((x) => [x.set, x.games])).toEqual([[19, 49], [18, 48]]);
    expect(s.reduce((a, x) => a + x.games, 0)).toBe(97);
  });
  it("summary placements add up to games", () => {
    for (const k of ["19", "18", "all", null]) {
      const m = summary(k);
      const sum = Object.values(m.placements).reduce((a, n) => a + n, 0);
      expect(sum).toBe(m.games);
      expect(Object.keys(m.placements).sort()).toEqual(["1", "2", "3", "4", "5", "6", "7", "8"]);
      expect(m.by_day.reduce((a, d) => a + d.games, 0)).toBe(m.games);
    }
    expect(summary("all").games).toBe(97);
    expect(summary(null).games).toBe(49);
    expect(summary("unknown").games).toBe(0);
  });
  it("lists games newest first, honouring limit", () => {
    const g = games("19", 5);
    expect(g).toHaveLength(5);
    const t = g.map((x) => Number(x.ended_ts));
    expect([...t].sort((a, b) => b - a)).toEqual(t);
  });
  it("serves the real analysed game with its rounds and findings", () => {
    const g = game(REAL_ID)!;
    expect(g.rounds.length).toBeGreaterThan(10);
    expect(g.findings.length).toBeGreaterThan(0);
    expect(game("nope")).toBeNull();
  });
  it("unit and comp stats agree with the game count", () => {
    const n = summary("19").games;
    for (const u of units("19")) expect(u.games).toBeLessThanOrEqual(n);
    expect(comps("19").reduce((a, c) => a + c.games, 0)).toBe(n);
  });
  it("challengers has the build() shape", () => {
    const c = challengers("19");
    expect(c.games).toBeGreaterThan(0);
    expect(Object.keys(c.yours).length).toBeGreaterThan(3);
    expect(Array.isArray(c.comps)).toBe(true);
  });
  it("routes contract paths and rejects unknown ones", () => {
    expect(route("/api/health")).toBeTruthy();
    expect(route("/api/units?set=18")).toEqual(units("18"));
    expect(route("/api/nothing")).toBeUndefined();
  });
  it("items count each game once and on_carry never exceeds games", () => {
    const n = summary("19").games;
    const xs = items("19");
    expect(xs.length).toBeGreaterThan(5);
    for (const i of xs) {
      expect(i.games).toBeLessThanOrEqual(n);
      expect(i.on_carry).toBeLessThanOrEqual(i.games);
      expect(i).toHaveProperty("icon");
    }
    expect(route("/api/items?set=19")).toEqual(xs);
  });
  it("board units carry cost and item refs; augments are refs", () => {
    const g = game(REAL_ID)!;
    const u = g.rounds[g.rounds.length - 1].board.find((x) => x.items.length)!;
    expect(u.cost).toBeGreaterThan(0);
    expect(u.items[0]).toMatchObject({ id: expect.any(String), name: expect.any(String), icon: null });
    const g18 = games("18", 1)[0];
    expect(g18.augments[0]).toMatchObject({ id: expect.any(String), name: expect.any(String) });
  });
  it("profile has rank, summary for the set, best before worst, and advice", () => {
    const p = profile("19");
    expect(p.summary.games).toBe(49);
    expect(p.rank?.tier).toBe("GOLD");
    expect(p.best.units.length).toBeGreaterThan(0);
    expect(p.best.units[0].avg_place!).toBeLessThanOrEqual(p.worst.units[0].avg_place!);
    expect(p.advice.length).toBeGreaterThan(0);
    expect(route("/api/profile?set=all")).toEqual(profile("all"));
  });
});
