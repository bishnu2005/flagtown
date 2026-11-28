import type { RunEvent } from "../types";
import { center, pathLength, pointAt, stallSpots, walkPath, type Point } from "./geometry";

export type Phase = "arriving" | "waiting" | "returning" | "gone";
export type Outcome = "add_to_cart" | "leave" | "error" | "excluded";

export interface Resident {
  home: [number, number];
  seed: number;
}

export type Directory = (citizenId: string) => Resident | undefined;

export interface Sprite {
  id: string;
  seed: number;
  home: [number, number];
  spot: Point;
  variant: string | null;
  outcome: Outcome | null;
  thought: string | null;
  phase: Phase;
  path: Point[];
  length: number;
  departedAt: number;
  arrivedAt: number | null;
  outcomeAt: number | null;
  leftAt: number | null;
  leaveAt: number | null;
}

export const WALK_TILES_PER_SECOND = 7;
export const DWELL_SECONDS = 3.2;
export const MIN_DWELL_MS = 700;

function isTile(value: unknown): value is [number, number] {
  return Array.isArray(value) && value.length === 2 && value.every((n) => typeof n === "number");
}

export class Scene {
  readonly sprites = new Map<string, Sprite>();
  readonly residents = new Map<string, Resident>();
  residentsVersion = 0;
  banner: string | null = null;
  speed = 1;
  private readonly spots = stallSpots();
  private readonly load = new Map<string, number>();
  private readonly directory: Directory;

  constructor(directory: Directory) {
    this.directory = directory;
  }

  reset(speed: number): void {
    this.sprites.clear();
    this.load.clear();
    this.residents.clear();
    this.residentsVersion += 1;
    this.banner = null;
    this.speed = speed;
  }

  setResidents(ids: Iterable<string>): void {
    for (const id of ids) {
      const resident = this.directory(id);
      if (resident) this.residents.set(id, resident);
    }
    this.residentsVersion += 1;
  }

  walkRate(): number {
    return (WALK_TILES_PER_SECOND * this.speed) / 1000;
  }

  dwell(): number {
    return Math.max(MIN_DWELL_MS, (DWELL_SECONDS * 1000) / this.speed);
  }

  private key(spot: Point): string {
    return `${spot.x},${spot.y}`;
  }

  private takeSpot(): Point {
    let best = this.spots[0];
    let bestLoad = Number.POSITIVE_INFINITY;
    for (const spot of this.spots) {
      const used = this.load.get(this.key(spot)) ?? 0;
      if (used < bestLoad) {
        best = spot;
        bestLoad = used;
      }
      if (used === 0) break;
    }
    this.load.set(this.key(best), bestLoad + 1);
    return best;
  }

  private releaseSpot(spot: Point): void {
    const key = this.key(spot);
    const used = this.load.get(key) ?? 0;
    if (used <= 1) this.load.delete(key);
    else this.load.set(key, used - 1);
  }

  private ensure(id: string, now: number, resident?: Resident): Sprite | undefined {
    const existing = this.sprites.get(id);
    if (existing) return existing;
    const known = resident ?? this.residents.get(id) ?? this.directory(id);
    if (!known) return undefined;
    if (!this.residents.has(id)) {
      this.residents.set(id, known);
      this.residentsVersion += 1;
    }
    const spot = this.takeSpot();
    const path = walkPath(known.home, spot);
    const sprite: Sprite = {
      id,
      seed: known.seed,
      home: known.home,
      spot,
      variant: null,
      outcome: null,
      thought: null,
      phase: "arriving",
      path,
      length: pathLength(path),
      departedAt: now,
      arrivedAt: null,
      outcomeAt: null,
      leftAt: null,
      leaveAt: null,
    };
    this.sprites.set(id, sprite);
    return sprite;
  }

  apply(event: RunEvent, now: number): void {
    const data = event.data;
    if (event.type === "world.flags_changed") {
      const banner = (data.festival_banner ?? {}) as { enabled?: boolean; text?: string | null };
      this.banner = banner.enabled ? (banner.text ?? null) : null;
      return;
    }
    const id = event.citizen_id;
    if (!id) return;
    if (event.type === "citizen.spawned") {
      const home = data.home_tile;
      const seed = data.avatar_seed;
      this.ensure(id, now, isTile(home) && typeof seed === "number" ? { home, seed } : undefined);
      return;
    }
    const sprite = this.ensure(id, now);
    if (!sprite) return;
    switch (event.type) {
      case "citizen.assigned":
        sprite.variant = typeof data.variant === "string" ? data.variant : null;
        this.banner = typeof data.banner_text === "string" ? data.banner_text : null;
        break;
      case "citizen.decided":
        sprite.outcome = data.decision === "add_to_cart" ? "add_to_cart" : "leave";
        sprite.thought = typeof data.final_thought === "string" ? data.final_thought : null;
        sprite.outcomeAt = now;
        break;
      case "citizen.error":
        if (data.stage !== "track") {
          sprite.outcome = "error";
          sprite.thought = null;
          sprite.outcomeAt = now;
        }
        break;
      case "citizen.excluded":
        sprite.outcome = "excluded";
        sprite.outcomeAt = now;
        break;
      case "citizen.left":
        sprite.leftAt = now;
        if (sprite.outcomeAt === null) sprite.outcomeAt = now;
        break;
      default:
        break;
    }
  }

  update(now: number): void {
    const rate = this.walkRate();
    for (const [id, sprite] of this.sprites) {
      if (sprite.phase === "arriving") {
        const arrival = sprite.departedAt + sprite.length / rate;
        if (now >= arrival) {
          sprite.phase = "waiting";
          sprite.arrivedAt = arrival;
        }
      }
      if (
        sprite.phase === "waiting" &&
        sprite.arrivedAt !== null &&
        sprite.outcomeAt !== null &&
        sprite.leftAt !== null
      ) {
        sprite.leaveAt = Math.max(sprite.arrivedAt, sprite.outcomeAt) + this.dwell();
        if (now >= sprite.leaveAt) {
          sprite.phase = "returning";
          sprite.path = [...sprite.path].reverse();
          sprite.departedAt = sprite.leaveAt;
          this.releaseSpot(sprite.spot);
        }
      }
      if (sprite.phase === "returning" && now >= sprite.departedAt + sprite.length / rate) {
        sprite.phase = "gone";
        this.sprites.delete(id);
      }
    }
  }

  position(sprite: Sprite, now: number): Point {
    if (sprite.phase === "waiting") return center(sprite.spot.x, sprite.spot.y);
    const walked = Math.max(0, (now - sprite.departedAt) * this.walkRate());
    return pointAt(sprite.path, Math.min(walked, sprite.length));
  }

  speaking(now: number, limit = 2): Sprite[] {
    return [...this.sprites.values()]
      .filter(
        (s) =>
          s.phase === "waiting" &&
          s.thought !== null &&
          (s.outcome === "add_to_cart" || s.outcome === "leave") &&
          (s.leaveAt === null || now < s.leaveAt),
      )
      .sort((a, b) => (b.outcomeAt ?? 0) - (a.outcomeAt ?? 0))
      .slice(0, limit);
  }

  pick(point: Point, now: number): string | null {
    let found: string | null = null;
    let nearest = Number.POSITIVE_INFINITY;
    for (const sprite of this.sprites.values()) {
      const at = this.position(sprite, now);
      const dx = Math.abs(point.x - at.x);
      const dy = at.y + 0.3 - point.y;
      if (dx <= 0.45 && dy >= -0.1 && dy <= 1.1) {
        const distance = dx + Math.abs(dy - 0.5);
        if (distance < nearest) {
          nearest = distance;
          found = sprite.id;
        }
      }
    }
    return found;
  }
}
