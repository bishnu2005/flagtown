import { describe, expect, it } from "vitest";
import { repoText } from "../recordings";
import { COLS, PLAZA, ROWS, STALL, center, inside, pathLength, pointAt, stallSpots, walkPath } from "./geometry";

const people = JSON.parse(repoText("data/personas.v2.json")) as { home_tile: [number, number] }[];
const spots = stallSpots();

describe("stall spots", () => {
  it("are every plaza tile except the stall, each once", () => {
    const plazaTiles = (PLAZA.x1 - PLAZA.x0 + 1) * (PLAZA.y1 - PLAZA.y0 + 1);
    const stallTiles = (STALL.x1 - STALL.x0 + 1) * (STALL.y1 - STALL.y0 + 1);
    expect(spots).toHaveLength(plazaTiles - stallTiles);
    expect(new Set(spots.map((s) => `${s.x},${s.y}`)).size).toBe(spots.length);
    for (const s of spots) {
      expect(inside(PLAZA, s.x, s.y)).toBe(true);
      expect(inside(STALL, s.x, s.y)).toBe(false);
    }
  });
});

describe("walking paths", () => {
  it("lead from every real home to every spot without crossing the stall or leaving the map", () => {
    for (const { home_tile } of people) {
      expect(inside(PLAZA, home_tile[0], home_tile[1])).toBe(false);
      for (const spot of spots) {
        const path = walkPath(home_tile, spot);
        expect(path[0]).toEqual(center(home_tile[0], home_tile[1]));
        expect(path[path.length - 1]).toEqual(center(spot.x, spot.y));
        const length = pathLength(path);
        for (let d = 0; d <= length; d += 0.25) {
          const p = pointAt(path, d);
          expect(p.x >= 0 && p.x <= COLS && p.y >= 0 && p.y <= ROWS).toBe(true);
          expect(inside(STALL, Math.floor(p.x), Math.floor(p.y))).toBe(false);
        }
        for (let i = 1; i < path.length; i += 1) {
          expect(path[i].x === path[i - 1].x || path[i].y === path[i - 1].y).toBe(true);
        }
      }
    }
  });

  it("walk to the right point along the way", () => {
    const path = walkPath(people[0].home_tile, spots[0]);
    const length = pathLength(path);
    expect(pointAt(path, 0)).toEqual(path[0]);
    expect(pointAt(path, length)).toEqual(path[path.length - 1]);
    expect(pointAt(path, length + 5)).toEqual(path[path.length - 1]);
  });
});
