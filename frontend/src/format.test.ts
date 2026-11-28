import { describe, expect, it } from "vitest";
import { SMALL_SAMPLE, clean, conversionCell, humanize, inHindi, isBlind, modelName, nice, percent, place, plural, runRef, rupees, span, statusWords, withoutEmoji, words } from "./format";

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
    expect(conversionCell({ exposures: SMALL_SAMPLE - 1, conversion_rate: 1 })).toBe(`too few (${SMALL_SAMPLE - 1})`);
    expect(conversionCell({ exposures: 0, conversion_rate: null })).toBe("too few (0)");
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

describe("plain names", () => {
  it("turns keys into readable names, without underscores", () => {
    expect(nice("a_la_carte")).toBe("A la carte");
    expect(nice("add_to_cart")).toBe("Add to cart");
    expect(words("budget_students")).toBe("budget students");
  });

  it("says where a change happens and what state it's in", () => {
    expect(place("development")).toContain("test environment");
    expect(place("production")).toContain("live environment");
    expect(place("project (all environments, created off)")).toContain("Every environment");
    expect(statusWords("pending")).toBe("Waiting for you");
    expect(statusWords("rejected")).toBe("Turned down");
    expect(statusWords("rejected", "mayor: replaced by prop_x")).toBe("Replaced by a newer copy");
  });

  it("finds the number to type in the CLI for a run", () => {
    expect(runRef("Run 4", "run_x")).toBe("4");
    expect(runRef("Recording: demo run", "run_x")).toBe("run_x");
  });

  it("drops pictographs from text the town draws", () => {
    expect(withoutEmoji("\u{1FA94} Diwali special \u2014 free upgrade")).toBe("Diwali special \u2014 free upgrade");
    expect(withoutEmoji("Today's pick \u2B50")).toBe("Today's pick");
  });
});

describe("the official run stays blind while it runs", () => {
  it("hides a Production run's results until it has completed", () => {
    expect(isBlind({ environment: "production", status: "running" })).toBe(true);
    expect(isBlind({ environment: "production", status: "paused" })).toBe(true);
    expect(isBlind({ environment: "production", status: "stopped" })).toBe(true);
    expect(isBlind({ environment: "production", status: "completed" })).toBe(false);
    expect(isBlind({ environment: "development", status: "running" })).toBe(false);
  });
});

describe("clean: what people read has no underscores, hyphens or emojis", () => {
  it("turns keys and hyphenated words into plain words", () => {
    expect(clean("recharge_page_layout_v2")).toBe("recharge page layout v2");
    expect(clean("Combo-first menu for budget-conscious, time-pressed visitors")).toBe(
      "Combo first menu for budget conscious, time pressed visitors",
    );
    expect(clean("a remind-me-later button")).toBe("a remind me later button");
  });

  it("reads ranges and differences as words", () => {
    expect(clean("26.6%–63.1%")).toBe("26.6% to 63.1%");
    expect(clean("Combo first − A la carte: +36 points")).toBe("Combo first vs A la carte: +36 points");
  });

  it("drops emojis and keeps prices and dashes between words", () => {
    expect(clean("Today's pick ⭐ — ₹30")).toBe("Today's pick — ₹30");
  });

  it("names models plainly", () => {
    expect(modelName(["qwen", "qwen3.8-27b"].join("/"))).toBe("Qwen3.8 27b");
    expect(modelName("gemini-3.5-flash-lite")).toBe("Gemini 3.5 flash lite");
  });

  it("replaces Hindi text with a plain note", () => {
    expect(clean("\u201C\u0938\u092E\u094B\u0938\u093E \u0916\u093E\u0928\u093E \u0939\u0948\u0964 \u20B95 \u092C\u091A\u0947\u0902\u0917\u0947\u0964\u201D")).toBe(
      "\u201C(written in Hindi)\u201D",
    );
  });

  it("spots Hindi text", () => {
    expect(inHindi("समोसा")).toBe(true);
    expect(inHindi("samosa")).toBe(false);
  });
});
