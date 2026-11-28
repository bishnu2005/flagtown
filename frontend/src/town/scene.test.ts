import { describe, expect, it } from "vitest";
import { eventTimes, recordedEvents, repoText } from "../recordings";
import { PLAZA, STALL, inside } from "./geometry";
import { Scene, type Resident } from "./scene";

const events = recordedEvents();
const times = eventTimes(events);
const people = JSON.parse(repoText("data/personas.v2.json")) as {
  citizen_id: string;
  home_tile: [number, number];
  avatar_seed: number;
}[];
const directory = (id: string): Resident | undefined => {
  const person = people.find((p) => p.citizen_id === id);
  return person ? { home: person.home_tile, seed: person.avatar_seed } : undefined;
};
const thoughts = new Set(events.filter((e) => e.type === "citizen.decided").map((e) => e.data.final_thought));

describe("the town replays the committed run", () => {
  const scene = new Scene(directory);
  scene.reset(1);
  const spawned = events.filter((e) => e.type === "citizen.spawned");
  const outcomeKnown = new Set<string>();
  const misplaced: string[] = [];
  const leftEarly: string[] = [];
  const unknownThoughts: string[] = [];
  let maxSpeakers = 0;
  events.forEach((event, i) => {
    const now = times[i];
    scene.apply(event, now);
    if (["citizen.decided", "citizen.excluded", "citizen.error", "citizen.left"].includes(event.type) && event.citizen_id) {
      outcomeKnown.add(event.citizen_id);
    }
    scene.update(now);
    for (const sprite of scene.sprites.values()) {
      if (sprite.phase === "waiting" && (!inside(PLAZA, sprite.spot.x, sprite.spot.y) || inside(STALL, sprite.spot.x, sprite.spot.y))) {
        misplaced.push(sprite.id);
      }
      if (sprite.phase === "returning" && !outcomeKnown.has(sprite.id)) leftEarly.push(sprite.id);
    }
    const speaking = scene.speaking(now, 2);
    maxSpeakers = Math.max(maxSpeakers, speaking.length);
    for (const sprite of speaking) if (!thoughts.has(sprite.thought)) unknownThoughts.push(sprite.id);
  });

  it("puts everyone at the stall on a plaza tile beside it", () => {
    expect(misplaced).toEqual([]);
  });

  it("sends nobody home before their decision is in", () => {
    expect(leftEarly).toEqual([]);
  });

  it("builds a house for every citizen who visited", () => {
    expect(scene.residents.size).toBe(new Set(spawned.map((e) => e.citizen_id)).size);
    for (const event of spawned) {
      expect(scene.residents.get(event.citizen_id as string)?.home).toEqual(event.data.home_tile);
    }
  });

  it("shows at most two speech bubbles, each a recorded final thought", () => {
    expect(maxSpeakers).toBeGreaterThan(0);
    expect(maxSpeakers).toBeLessThanOrEqual(2);
    expect(unknownThoughts).toEqual([]);
  });

  it("sends everyone home once the run is over", () => {
    scene.update(times[times.length - 1] + 120_000);
    expect(scene.sprites.size).toBe(0);
  });
});

describe("the town scene", () => {
  it("lets you pick a citizen by clicking where they stand", () => {
    const scene = new Scene(directory);
    const spawn = events.find((e) => e.type === "citizen.spawned");
    if (!spawn?.citizen_id) throw new Error("the recording spawns a citizen");
    scene.apply(spawn, 0);
    scene.update(60_000);
    const sprite = scene.sprites.get(spawn.citizen_id);
    if (!sprite) throw new Error("the citizen is in the town");
    const at = scene.position(sprite, 60_000);
    expect(scene.pick({ x: at.x, y: at.y - 0.3 }, 60_000)).toBe(spawn.citizen_id);
    expect(scene.pick({ x: at.x + 3, y: at.y }, 60_000)).toBeNull();
  });

  it("places a citizen who was already on the way when you joined, from the persona file", () => {
    const scene = new Scene(directory);
    const decided = events.find((e) => e.type === "citizen.decided");
    if (!decided?.citizen_id) throw new Error("the recording has a decision");
    scene.apply(decided, 0);
    const sprite = scene.sprites.get(decided.citizen_id);
    expect(sprite?.home).toEqual(directory(decided.citizen_id)?.home);
    expect(sprite?.outcome).toBe(decided.data.decision);
  });

  it("shows the festival banner while it is on and hides it when it goes off", () => {
    const scene = new Scene(directory);
    const assigned = events.find((e) => e.type === "citizen.assigned");
    if (!assigned) throw new Error("the recording has an assignment");
    scene.apply({ ...assigned, data: { ...assigned.data, banner_text: "Festival" } }, 0);
    expect(scene.banner).toBe("Festival");
    scene.apply({ ...assigned, type: "world.flags_changed", citizen_id: null, data: { festival_banner: { enabled: false, text: "Festival" } } }, 1);
    expect(scene.banner).toBeNull();
  });

  it("walks faster and lingers less on a faster replay", () => {
    const slow = new Scene(directory);
    const fast = new Scene(directory);
    slow.reset(1);
    fast.reset(4);
    expect(fast.walkRate()).toBeCloseTo(slow.walkRate() * 4);
    expect(fast.dwell()).toBeLessThan(slow.dwell());
  });
});
