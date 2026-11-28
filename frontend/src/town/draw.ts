import { COLS, PLAZA, ROWS, STALL, TILE, inside, type Point } from "./geometry";
import { lookFor, tileNoise, variantColor } from "./palette";
import type { Resident, Scene, Sprite } from "./scene";

interface Pen {
  ctx: CanvasRenderingContext2D;
  scale: number;
}

function rect(pen: Pen, x: number, y: number, w: number, h: number, color: string): void {
  const x0 = Math.round(x * pen.scale);
  const y0 = Math.round(y * pen.scale);
  const x1 = Math.round((x + w) * pen.scale);
  const y1 = Math.round((y + h) * pen.scale);
  pen.ctx.fillStyle = color;
  pen.ctx.fillRect(x0, y0, Math.max(1, x1 - x0), Math.max(1, y1 - y0));
}

function grass(pen: Pen, tx: number, ty: number): void {
  const noise = tileNoise(tx, ty);
  const x = tx * TILE;
  const y = ty * TILE;
  rect(pen, x, y, TILE, TILE, noise % 2 ? "#8cc36b" : "#86bd65");
  if (noise > 55) {
    rect(pen, x + (noise % 11) + 2, y + (noise % 7) + 4, 1, 2, "#6fa652");
    rect(pen, x + (noise % 5) + 8, y + (noise % 9) + 3, 1, 2, "#6fa652");
  }
}

function stone(pen: Pen, tx: number, ty: number): void {
  const x = tx * TILE;
  const y = ty * TILE;
  rect(pen, x, y, TILE, TILE, (tx + ty) % 2 ? "#e2d3b4" : "#dccbaa");
  rect(pen, x, y + TILE - 1, TILE, 1, "#c9b58f");
  rect(pen, x + TILE - 1, y, 1, TILE, "#c9b58f");
}

function tree(pen: Pen, tx: number, ty: number): void {
  const x = tx * TILE;
  const y = ty * TILE;
  rect(pen, x + 3, y + 13, 10, 2, "rgba(0,0,0,0.15)");
  rect(pen, x + 7, y + 9, 2, 5, "#6b4a2b");
  rect(pen, x + 4, y + 3, 8, 7, "#3f8f47");
  rect(pen, x + 3, y + 5, 10, 4, "#3f8f47");
  rect(pen, x + 6, y + 1, 4, 3, "#4fa357");
  rect(pen, x + 5, y + 4, 2, 2, "#5cb563");
}

function house(pen: Pen, tx: number, ty: number, roof: string): void {
  const x = tx * TILE;
  const y = ty * TILE;
  rect(pen, x + 2, y + 14, 12, 2, "rgba(0,0,0,0.16)");
  rect(pen, x + 3, y + 7, 10, 8, "#f3e6cf");
  rect(pen, x + 3, y + 14, 10, 1, "#d9c6a3");
  rect(pen, x + 6, y + 1, 4, 1, roof);
  rect(pen, x + 4, y + 2, 8, 1, roof);
  rect(pen, x + 2, y + 3, 12, 1, roof);
  rect(pen, x + 1, y + 4, 14, 3, roof);
  rect(pen, x + 1, y + 6, 14, 1, "rgba(0,0,0,0.22)");
  rect(pen, x + 7, y + 10, 2, 5, "#7a4b2a");
  rect(pen, x + 4, y + 9, 2, 2, "#9ad6f5");
  rect(pen, x + 10, y + 9, 2, 2, "#9ad6f5");
}

function stall(pen: Pen): void {
  const x = STALL.x0 * TILE;
  const y = STALL.y0 * TILE;
  const w = (STALL.x1 - STALL.x0 + 1) * TILE;
  rect(pen, x + 1, y + 29, w - 2, 3, "rgba(0,0,0,0.18)");
  rect(pen, x + 3, y + 10, 2, 18, "#7a4b2a");
  rect(pen, x + w - 5, y + 10, 2, 18, "#7a4b2a");
  rect(pen, x + 2, y + 18, w - 4, 1, "#c98b5e");
  rect(pen, x + 2, y + 19, w - 4, 9, "#a86b3c");
  rect(pen, x + 2, y + 23, w - 4, 1, "#8c5530");
  for (const cx of [8, 13, 18]) {
    rect(pen, x + cx, y + 15, 3, 3, "#b4513a");
    rect(pen, x + cx, y + 15, 3, 1, "#d27a5c");
  }
  rect(pen, x + 22, y + 13, 5, 5, "#6b7280");
  rect(pen, x + 23, y + 12, 3, 1, "#4b5563");
  rect(pen, x + 27, y + 14, 1, 2, "#6b7280");
  for (let i = 0; i < w / 4; i += 1) {
    rect(pen, x + i * 4, y + 3, 4, 7, i % 2 ? "#f6e7c8" : "#c8553d");
    rect(pen, x + i * 4 + 1, y + 10, 2, 1, i % 2 ? "#f6e7c8" : "#c8553d");
  }
  rect(pen, x, y + 2, w, 1, "#8c3b2e");
}

export function drawGround(
  canvas: HTMLCanvasElement,
  residents: Iterable<Resident>,
  allHomes: ReadonlySet<string>,
  stallName: string,
  dpr: number,
): void {
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  const pen: Pen = { ctx, scale: canvas.width / (COLS * TILE) };
  for (let ty = 0; ty < ROWS; ty += 1) {
    for (let tx = 0; tx < COLS; tx += 1) {
      if (inside(PLAZA, tx, ty)) stone(pen, tx, ty);
      else grass(pen, tx, ty);
    }
  }
  for (let ty = 0; ty < ROWS; ty += 1) {
    for (let tx = 0; tx < COLS; tx += 1) {
      if (!inside(PLAZA, tx, ty) && !allHomes.has(`${tx},${ty}`) && tileNoise(tx, ty) < 45) {
        tree(pen, tx, ty);
      }
    }
  }
  for (const resident of residents) {
    house(pen, resident.home[0], resident.home[1], lookFor(resident.seed).roof);
  }
  stall(pen);
  if (stallName) {
    const size = Math.max(9, Math.round(5.5 * pen.scale));
    ctx.font = `700 ${size}px ui-monospace, "SF Mono", Menlo, monospace`;
    const width = ctx.measureText(stallName).width + 6 * dpr * 2;
    const cx = ((STALL.x0 + STALL.x1 + 1) / 2) * TILE * pen.scale;
    const top = (STALL.y0 * TILE - 7) * pen.scale;
    ctx.fillStyle = "#6b4226";
    ctx.fillRect(Math.round(cx - width / 2), Math.round(top), Math.round(width), Math.round(size + 6 * dpr));
    ctx.fillStyle = "#fff4dc";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(stallName, cx, top + (size + 6 * dpr) / 2);
  }
}

function person(pen: Pen, sprite: Sprite, at: Point, now: number, moving: boolean, order: readonly string[]): void {
  const look = lookFor(sprite.seed);
  const cx = at.x * TILE;
  const foot = at.y * TILE + 5;
  const x = cx - 4;
  const y = foot - 12;
  const step = moving ? Math.floor(now / 140) % 2 : 0;
  rect(pen, x + 1, foot - 1, 6, 2, "rgba(0,0,0,0.2)");
  rect(pen, x + 2, y + 9, 2, step === 0 ? 3 : 2, look.pants);
  rect(pen, x + 4, y + 9, 2, step === 1 ? 3 : 2, look.pants);
  rect(pen, x + 1, y + 5, 6, 4, look.shirt);
  rect(pen, x, y + 6, 1, 2, look.skin);
  rect(pen, x + 7, y + 6, 1, 2, look.skin);
  rect(pen, x + 2, y + 1, 4, 4, look.skin);
  rect(pen, x + 2, y, 4, 1, look.hair);
  rect(pen, x + 1, y + 1, 6, 1, look.hair);
  rect(pen, x + 1, y + 2, 1, 2, look.hair);
  rect(pen, x + 6, y + 2, 1, 2, look.hair);
  if (sprite.phase === "returning" && sprite.outcome === "add_to_cart") {
    rect(pen, x + 7, y + 7, 2, 3, "#e8b04a");
    rect(pen, x + 7, y + 6, 2, 1, "#a8742a");
  }
  if (sprite.variant) {
    rect(pen, x + 7, y - 6, 1, 7, "#5b4636");
    rect(pen, x + 8, y - 6, 4, 3, variantColor(sprite.variant, order));
  }
}

const ICONS: Record<string, string> = {
  add_to_cart: "🛒",
  leave: "👋",
  error: "⚠️",
  excluded: "❔",
  thinking: "💭",
};

function icon(ctx: CanvasRenderingContext2D, glyph: string, x: number, y: number, size: number): void {
  ctx.font = `${size}px "Apple Color Emoji", "Segoe UI Emoji", "Noto Color Emoji", sans-serif`;
  ctx.textAlign = "center";
  ctx.textBaseline = "bottom";
  ctx.fillText(glyph, x, y);
}

function wrap(ctx: CanvasRenderingContext2D, text: string, width: number, lines: number): string[] {
  const words = text.split(/\s+/).filter(Boolean);
  const out: string[] = [];
  let line = "";
  for (const word of words) {
    const next = line ? `${line} ${word}` : word;
    if (ctx.measureText(next).width <= width || !line) {
      line = next;
      continue;
    }
    out.push(line);
    line = word;
    if (out.length === lines) break;
  }
  if (out.length < lines && line) out.push(line);
  if (out.length === lines && words.join(" ") !== out.join(" ")) {
    let last = out[lines - 1];
    while (last && ctx.measureText(`${last}…`).width > width) last = last.slice(0, -1);
    out[lines - 1] = `${last.trimEnd()}…`;
  }
  return out;
}

export interface Box {
  left: number;
  top: number;
  width: number;
  height: number;
}

function overlaps(a: Box, b: Box, gap: number): boolean {
  return (
    a.left < b.left + b.width + gap &&
    b.left < a.left + a.width + gap &&
    a.top < b.top + b.height + gap &&
    b.top < a.top + a.height + gap
  );
}

export function placeBox(
  width: number,
  height: number,
  anchorX: number,
  anchorY: number,
  canvasWidth: number,
  canvasHeight: number,
  taken: readonly Box[],
  margin: number,
): Box {
  const preferred: Box = {
    left: Math.min(Math.max(margin, anchorX - width / 2), canvasWidth - width - margin),
    top: Math.max(margin, anchorY - height - margin * 2),
    width,
    height,
  };
  const free = (box: Box) => !taken.some((other) => overlaps(other, box, margin));
  if (free(preferred)) return preferred;
  const fits = (box: Box) => box.top >= margin && box.top + box.height <= canvasHeight - margin;
  const candidates = taken
    .flatMap((other) => [other.top - height - margin, other.top + other.height + margin])
    .map((top) => ({ ...preferred, top }))
    .filter((box) => fits(box) && free(box))
    .sort((a, b) => Math.abs(a.top - preferred.top) - Math.abs(b.top - preferred.top));
  return candidates[0] ?? preferred;
}

function bubble(
  ctx: CanvasRenderingContext2D,
  text: string,
  anchorX: number,
  anchorY: number,
  dpr: number,
  taken: Box[],
): void {
  const fontSize = 12 * dpr;
  ctx.font = `${fontSize}px system-ui, -apple-system, "Segoe UI", sans-serif`;
  const pad = 6 * dpr;
  const lineHeight = 15 * dpr;
  const lines = wrap(ctx, text, 170 * dpr, 3);
  const width = Math.max(...lines.map((l) => ctx.measureText(l).width)) + pad * 2;
  const height = lines.length * lineHeight + pad * 2 - (lineHeight - fontSize);
  const box = placeBox(width, height, anchorX, anchorY, ctx.canvas.width, ctx.canvas.height, taken, 4 * dpr);
  taken.push(box);
  const { left, top } = box;
  const tipX = Math.min(Math.max(anchorX, left + 10 * dpr), left + width - 10 * dpr);
  const below = top > anchorY;
  const edge = below ? top : top + height;
  const tip = below ? top - 7 * dpr : top + height + 7 * dpr;
  ctx.strokeStyle = "#1f2937";
  ctx.lineWidth = 1.5 * dpr;
  if (Math.abs(anchorY - tip) > 3 * dpr) {
    ctx.beginPath();
    ctx.moveTo(tipX, tip);
    ctx.lineTo(anchorX, anchorY);
    ctx.stroke();
  }
  ctx.fillStyle = "rgba(255,255,255,0.97)";
  ctx.beginPath();
  ctx.roundRect(left, top, width, height, 6 * dpr);
  ctx.fill();
  ctx.stroke();
  ctx.beginPath();
  ctx.moveTo(tipX - 5 * dpr, edge);
  ctx.lineTo(tipX, tip);
  ctx.lineTo(tipX + 5 * dpr, edge);
  ctx.closePath();
  ctx.fill();
  ctx.beginPath();
  ctx.moveTo(tipX - 5 * dpr, edge);
  ctx.lineTo(tipX, tip);
  ctx.lineTo(tipX + 5 * dpr, edge);
  ctx.stroke();
  ctx.fillStyle = "#111827";
  ctx.textAlign = "left";
  ctx.textBaseline = "top";
  lines.forEach((line, i) => ctx.fillText(line, left + pad, top + pad + i * lineHeight));
}

function bannerRibbon(ctx: CanvasRenderingContext2D, text: string, scale: number, dpr: number): void {
  const size = 11 * dpr;
  ctx.font = `600 ${size}px system-ui, -apple-system, "Segoe UI", sans-serif`;
  const width = ctx.measureText(text).width + 16 * dpr;
  const cx = ((PLAZA.x0 + PLAZA.x1 + 1) / 2) * TILE * scale;
  const top = (PLAZA.y0 * TILE - 26) * scale;
  ctx.fillStyle = "#fde68a";
  ctx.strokeStyle = "#b45309";
  ctx.lineWidth = 1.5 * dpr;
  ctx.beginPath();
  ctx.roundRect(cx - width / 2, top, width, size + 10 * dpr, 4 * dpr);
  ctx.fill();
  ctx.stroke();
  ctx.fillStyle = "#78350f";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(text, cx, top + (size + 10 * dpr) / 2);
}

export interface Paint {
  order: readonly string[];
  selected: string | null;
  ground: HTMLCanvasElement;
  dpr: number;
}

export function drawFrame(canvas: HTMLCanvasElement, scene: Scene, now: number, paint: Paint): void {
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  const pen: Pen = { ctx, scale: canvas.width / (COLS * TILE) };
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(paint.ground, 0, 0);
  scene.update(now);
  const placed = [...scene.sprites.values()]
    .map((sprite) => ({ sprite, at: scene.position(sprite, now) }))
    .sort((a, b) => a.at.y - b.at.y);
  for (const { sprite, at } of placed) {
    person(pen, sprite, at, now, sprite.phase === "arriving" || sprite.phase === "returning", paint.order);
    if (sprite.id === paint.selected) {
      const cx = at.x * TILE;
      const top = at.y * TILE - 15;
      rect(pen, cx - 2, top - 3, 5, 1, "#111827");
      rect(pen, cx - 1, top - 2, 3, 1, "#111827");
      rect(pen, cx, top - 1, 1, 1, "#111827");
    }
  }
  const iconSize = Math.max(10, Math.round(7 * pen.scale));
  for (const { sprite, at } of placed) {
    if (sprite.phase !== "waiting") continue;
    const glyph = sprite.outcome ? ICONS[sprite.outcome] : ICONS.thinking;
    icon(ctx, glyph, at.x * TILE * pen.scale, (at.y * TILE - 14) * pen.scale, iconSize);
  }
  const taken: Box[] = [];
  for (const sprite of scene.speaking(now)) {
    const at = scene.position(sprite, now);
    bubble(ctx, `“${sprite.thought}”`, at.x * TILE * pen.scale, (at.y * TILE - 20) * pen.scale, paint.dpr, taken);
  }
  if (scene.banner) bannerRibbon(ctx, scene.banner, pen.scale, paint.dpr);
}
