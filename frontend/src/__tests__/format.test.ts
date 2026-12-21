import { debriefLines, fmtCost, fmtPct, fmtPlace, habitRule, prettyId, tierName, toDate } from "../format";

describe("format fallbacks", () => {
  it("reads ms, seconds and ISO timestamps alike", () => {
    const ms = Date.UTC(2026, 11, 14, 20, 0);
    expect(toDate(ms)?.getTime()).toBe(ms);
    expect(toDate(ms / 1000)?.getTime()).toBe(ms);
    expect(toDate(new Date(ms).toISOString())?.getTime()).toBe(ms);
    expect(toDate(null)).toBeNull();
  });
  it("prints places, rates and missing values", () => {
    expect(fmtPlace(3.456)).toBe("3.46");
    expect(fmtPlace(null)).toBe("—");
    expect(fmtPct(0.5)).toBe("50%");
  });
  it("turns Riot ids into names", () => {
    expect(prettyId("TFT19_MissFortune")).toBe("Miss Fortune");
    expect(prettyId(null)).toBe("—");
  });
  it("accepts a trait tier as number or string", () => {
    expect(tierName(3)).toBe("gold");
    expect(tierName("prismatic")).toBe("prismatic");
    expect(tierName(null)).toBe("");
  });
  it("accepts a finding cost as number or text", () => {
    expect(fmtCost("~0.8 places")).toBe("~0.8 places");
    expect(fmtCost(0.8)).toMatch(/0\.8/);
    expect(fmtCost(null)).toBeNull();
  });
  it("splits a debrief from bullets or from HTML, never keeping tags", () => {
    expect(debriefLines("- one\n- two")).toEqual(["one", "two"]);
    const html = debriefLines("<ul><li>Level <b>8</b> at 4-1</li><li>Roll at 4-2</li></ul>");
    expect(html).toEqual(["Level 8 at 4-1", "Roll at 4-2"]);
    expect(debriefLines(null)).toEqual([]);
  });
  it("has a rule for every plan habit, with the pace when known", () => {
    for (const k of ["streak", "levels", "ahead", "bank", "empty", "held", "passed"]) expect(habitRule(k).length).toBeGreaterThan(10);
    expect(habitRule("levels", { "3-2": 6, "4-1": 8 })).toContain("8 at 4-1");
  });
});
