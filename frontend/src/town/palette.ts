export const VARIANT_COLORS = ["#2f6fdb", "#e8811c", "#8b5cf6", "#0f9f6e", "#db2777"];
export const UNASSIGNED = "#9aa3ad";

export function variantColor(variant: string | null | undefined, order: readonly string[]): string {
  if (!variant) return UNASSIGNED;
  const index = order.indexOf(variant);
  return VARIANT_COLORS[(index < 0 ? order.length : index) % VARIANT_COLORS.length];
}

const SKIN = ["#f3cfb1", "#e2ae88", "#c98d62", "#a66b45", "#7b4b2e"];
const HAIR = ["#1d1714", "#3a281d", "#5b3b25", "#80522f", "#2c2c2c", "#6e6e6e"];
const SHIRT = ["#d14f4f", "#3d9a69", "#4c7fc0", "#c48a2b", "#9a5fb4", "#2a9a9a", "#c25f8e", "#6c7a39"];
const PANTS = ["#3b4252", "#4a3b2f", "#2f4a5a", "#55463a"];
const ROOF = ["#b4513a", "#8b3a2d", "#a7663a", "#5d6d8b", "#6e8e4d", "#994e6d"];

export interface Look {
  skin: string;
  hair: string;
  shirt: string;
  pants: string;
  roof: string;
}

export function random(seed: number): () => number {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) >>> 0;
    let t = state;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function lookFor(seed: number): Look {
  const next = random(seed);
  const pick = (list: string[]) => list[Math.floor(next() * list.length)];
  return { skin: pick(SKIN), hair: pick(HAIR), shirt: pick(SHIRT), pants: pick(PANTS), roof: pick(ROOF) };
}

export function tileNoise(x: number, y: number): number {
  return Math.floor(random(x * 7919 + y * 104729 + 17)() * 100);
}

export type IconKind = "added" | "left" | "reading" | "error" | "excluded";

export interface PixelIconSpec {
  rows: string[];
  colors: Record<string, string>;
}

export const ICONS: Record<IconKind, PixelIconSpec> = {
  added: {
    rows: [".BBBBB.", "BBBBBWB", "BBBBWBB", "BWBWBBB", "BBWBBBB", "BBBBBBB", ".BBBBB."],
    colors: { B: "#1f9d55", W: "#ffffff" },
  },
  left: {
    rows: [".BBBBB.", "BWBBBWB", "BBWBWBB", "BBBWBBB", "BBWBWBB", "BWBBBWB", ".BBBBB."],
    colors: { B: "#7b8794", W: "#ffffff" },
  },
  reading: {
    rows: [".KKKKK.", "KWWWWWK", "KWWWWWK", "KWKWKWK", "KWWWWWK", ".KKKKK.", "..K...."],
    colors: { K: "#4b5563", W: "#ffffff" },
  },
  error: {
    rows: [".BBBBB.", "BBBWBBB", "BBBWBBB", "BBBWBBB", "BBBBBBB", "BBBWBBB", ".BBBBB."],
    colors: { B: "#c0392b", W: "#ffffff" },
  },
  excluded: {
    rows: [".BBBBB.", "BBWWWBB", "BBBBWBB", "BBBWBBB", "BBBBBBB", "BBBWBBB", ".BBBBB."],
    colors: { B: "#9aa3ad", W: "#ffffff" },
  },
};

export function iconPixels(kind: IconKind): { x: number; y: number; color: string }[] {
  const spec = ICONS[kind];
  const pixels: { x: number; y: number; color: string }[] = [];
  spec.rows.forEach((row, y) => {
    [...row].forEach((cell, x) => {
      const color = spec.colors[cell];
      if (color) pixels.push({ x, y, color });
    });
  });
  return pixels;
}
