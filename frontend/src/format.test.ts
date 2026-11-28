import { describe, expect, it } from "vitest";
import { SMALL_SAMPLE, conversionCell, humanize, percent, plural, rupees, span } from "./format";

describe("percent", () => {
  it("shows whole percents without decimals and others with one", () => {
    expect(percent(0.44)).toBe("44%");
    expect(percent(0.1429)).toBe("14.3%");
    expect(percent(1)).toBe("100%");
    expect(percent(0)).toBe("0%");
  });

  it("shows a dash when there is no number", () => {
    expect(percent(null)).toBe("—");
    expect(percent(undefined)).toBe("—");
    expect(percent(Number.NaN)).toBe("—");
  });
});

describe("conversionCell", () => {
  it("says too few below the Mayor's small-sample cutoff", () => {
    expect(conversionCell({ exposures: SMALL_SAMPLE - 1, conversion_rate: 1 })).toBe(`n=${SMALL_SAMPLE - 1}, too few`);
    expect(conversionCell({ exposures: 0, conversion_rate: null })).toBe("n=0, too few");
  });

  it("shows the rate from the cutoff up", () => {
    expect(conversionCell({ exposures: SMALL_SAMPLE, conversion_rate: 0.5 })).toBe("50%");
    expect(conversionCell({ exposures: 25, conversion_rate: 0.44 })).toBe("44%");
  });
});

describe("text helpers", () => {
  it("formats rupees with up to two decimals", () => {
    expect(rupees(26.82)).toBe("₹26.82");
    expect(rupees(15)).toBe("₹15");
    expect(rupees(26.5)).toBe("₹26.50");
    expect(rupees(null)).toBe("—");
  });

  it("turns keys into words", () => {
    expect(humanize("fits_budget")).toBe("fits budget");
    expect(humanize("low_end_android")).toBe("low end android");
  });

  it("pluralises", () => {
    expect(plural(1, "citizen")).toBe("1 citizen");
    expect(plural(40, "citizen")).toBe("40 citizens");
  });

  it("measures a run's length", () => {
    expect(span("2026-11-27T17:38:48Z", "2026-11-27T17:43:52Z")).toBe("5 min 4 s");
    expect(span("2026-11-27T17:38:48Z", "2026-11-27T17:39:00Z")).toBe("12 s");
    expect(span(null, "2026-11-27T17:39:00Z")).toBe("—");
  });
});
