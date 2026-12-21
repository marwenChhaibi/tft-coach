import { barPath, extent, linear, niceDomain, niceTicks, thinLabels } from "../charts/scale";

describe("scale helpers", () => {
  it("maps a domain onto a range, inverted too", () => {
    const y = linear(1, 8, 100, 0);
    expect(y(1)).toBe(100);
    expect(y(8)).toBe(0);
    expect(linear(5, 5, 0, 10)(5)).toBeGreaterThanOrEqual(0); // flat domain does not divide by zero
  });
  it("finds the extent and ignores gaps", () => {
    expect(extent([3, null, 1, undefined, 7])).toEqual([1, 7]);
    expect(extent([null])).toBeNull();
  });
  it("makes round ticks that cover the data", () => {
    const t = niceTicks(0, 47);
    expect(t[0]).toBe(0);
    expect(t[t.length - 1]).toBeGreaterThanOrEqual(47);
    const [d0, d1, ticks] = niceDomain([12, 63], [0]);
    expect(d0).toBe(0);
    expect(d1).toBeGreaterThanOrEqual(63);
    expect(ticks).toContain(0);
  });
  it("keeps the first and last label when thinning", () => {
    const s = thinLabels(30, 6);
    expect(s.has(0)).toBe(true);
    expect(s.has(29)).toBe(true);
    expect(s.size).toBeLessThanOrEqual(7);
    expect(thinLabels(4, 10).size).toBe(4);
  });
  it("rounds only the data end of a bar", () => {
    const d = barPath(10, 20, 100, 40);
    expect(d.startsWith("M10,100")).toBe(true);
    expect(d).toMatch(/Q|A/);
  });
});
