export const COLS = 32;
export const ROWS = 20;
export const TILE = 16;

export interface Rect {
  x0: number;
  y0: number;
  x1: number;
  y1: number;
}

export interface Point {
  x: number;
  y: number;
}

export const PLAZA: Rect = { x0: 13, y0: 7, x1: 18, y1: 12 };
export const STALL: Rect = { x0: 13, y0: 7, x1: 14, y1: 8 };

export function inside(rect: Rect, x: number, y: number): boolean {
  return x >= rect.x0 && x <= rect.x1 && y >= rect.y0 && y <= rect.y1;
}

export function center(tileX: number, tileY: number): Point {
  return { x: tileX + 0.5, y: tileY + 0.5 };
}

export function stallSpots(): Point[] {
  const middle = { x: (STALL.x0 + STALL.x1 + 1) / 2, y: (STALL.y0 + STALL.y1 + 1) / 2 };
  const spots: Point[] = [];
  for (let y = PLAZA.y0; y <= PLAZA.y1; y += 1) {
    for (let x = PLAZA.x0; x <= PLAZA.x1; x += 1) {
      if (!inside(STALL, x, y)) spots.push({ x, y });
    }
  }
  const distance = (p: Point) => Math.hypot(p.x + 0.5 - middle.x, p.y + 0.5 - middle.y);
  return spots.sort((a, b) => distance(a) - distance(b) || a.y - b.y || a.x - b.x);
}

function crossesStall(a: Point, b: Point): boolean {
  const steps = Math.ceil(Math.max(Math.abs(b.x - a.x), Math.abs(b.y - a.y)) * 4);
  for (let i = 0; i <= steps; i += 1) {
    const t = steps === 0 ? 0 : i / steps;
    if (inside(STALL, Math.floor(a.x + (b.x - a.x) * t), Math.floor(a.y + (b.y - a.y) * t))) {
      return true;
    }
  }
  return false;
}

function withoutRepeats(points: Point[]): Point[] {
  return points.filter((p, i) => i === 0 || p.x !== points[i - 1].x || p.y !== points[i - 1].y);
}

export function pathLength(points: Point[]): number {
  let total = 0;
  for (let i = 1; i < points.length; i += 1) {
    total += Math.hypot(points[i].x - points[i - 1].x, points[i].y - points[i - 1].y);
  }
  return total;
}

export function walkPath(home: [number, number], spot: Point): Point[] {
  const from = center(home[0], home[1]);
  const to = center(spot.x, spot.y);
  const options: Point[][] = [
    [from, { x: to.x, y: from.y }, to],
    [from, { x: from.x, y: to.y }, to],
  ];
  for (const x of [STALL.x0 - 0.5, STALL.x1 + 1.5]) {
    options.push([from, { x, y: from.y }, { x, y: to.y }, to]);
  }
  for (const y of [STALL.y0 - 0.5, STALL.y1 + 1.5]) {
    options.push([from, { x: from.x, y }, { x: to.x, y }, to]);
  }
  const clear = options
    .map(withoutRepeats)
    .filter((path) => path.every((p, i) => i === 0 || !crossesStall(path[i - 1], p)));
  clear.sort((a, b) => pathLength(a) - pathLength(b));
  return clear[0] ?? withoutRepeats([from, to]);
}

export function pointAt(points: Point[], distance: number): Point {
  let left = Math.max(0, distance);
  for (let i = 1; i < points.length; i += 1) {
    const a = points[i - 1];
    const b = points[i];
    const length = Math.hypot(b.x - a.x, b.y - a.y);
    if (left <= length) {
      const t = length === 0 ? 0 : left / length;
      return { x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t };
    }
    left -= length;
  }
  return points[points.length - 1];
}
