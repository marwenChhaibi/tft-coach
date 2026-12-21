import { debriefLines, fmtCost, fmtPct, fmtPlace, prettyId, styleName, toDate } from "../format";

describe("format follows the settled API units", () => {
  it("reads epoch seconds (ended_ts, fetched_at), epoch ms (plan end) and ISO strings (ended_at)", () => {
    const ms = Date.UTC(2026, 11, 14, 20, 0);
    expect(toDate(ms / 1000)?.getTime()).toBe(ms);
    expect(toDate(ms)?.getTime()).toBe(ms); // plan `end` is epoch ms
    expect(toDate("2026-12-14T21:00:00+01:00")?.getTime()).toBe(ms);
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
  it("names the trait colour from style 1-4", () => {
    expect(styleName(1)).toBe("bronze");
    expect(styleName(3)).toBe("gold");
    expect(styleName(4)).toBe("prismatic");
    expect(styleName(undefined)).toBe("");
  });
  it("prints a finding cost as HP lost", () => {
    expect(fmtCost(55)).toBe("−55 HP");
    expect(fmtCost(null)).toBeNull();
  });
  it("splits a Markdown debrief into bullets with bold parts", () => {
    expect(debriefLines("- one\n- two")).toEqual([[{ text: "one", bold: false }], [{ text: "two", bold: false }]]);
    expect(debriefLines("- **Level 8** at 4-1")).toEqual([[{ text: "Level 8", bold: true }, { text: " at 4-1", bold: false }]]);
    expect(debriefLines(null)).toEqual([]);
  });
});
