import { describe, expect, it } from "vitest";
import { placeBox, type Box } from "./draw";

const intersects = (a: Box, b: Box) =>
  a.left < b.left + b.width && b.left < a.left + a.width && a.top < b.top + b.height && b.top < a.top + a.height;

describe("speech bubble placement", () => {
  it("sits above the speaker and inside the canvas", () => {
    const box = placeBox(120, 40, 10, 200, 600, 400, [], 4);
    expect(box.left).toBe(4);
    expect(box.top + box.height).toBeLessThanOrEqual(200);
    const right = placeBox(120, 40, 598, 200, 600, 400, [], 4);
    expect(right.left + right.width).toBeLessThanOrEqual(596);
  });

  it("never covers another bubble, even for speakers standing side by side", () => {
    const taken: Box[] = [];
    for (const x of [300, 310, 320, 305]) taken.push(placeBox(160, 50, x, 220, 600, 400, taken, 4));
    for (let i = 0; i < taken.length; i += 1) {
      for (let j = i + 1; j < taken.length; j += 1) expect(intersects(taken[i], taken[j])).toBe(false);
    }
    for (const box of taken) {
      expect(box.top).toBeGreaterThanOrEqual(0);
      expect(box.top + box.height).toBeLessThanOrEqual(400);
    }
  });
});
