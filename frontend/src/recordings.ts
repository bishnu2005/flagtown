import { readFileSync } from "node:fs";
import type { RunEvent } from "./types";

export function repoText(path: string): string {
  return readFileSync(new URL(`../../${path}`, import.meta.url), "utf8");
}

export function recordedEvents(folder = "demo-run"): RunEvent[] {
  return repoText(`samples/${folder}/events.jsonl`)
    .split("\n")
    .filter((line) => line.trim())
    .map((line) => JSON.parse(line) as RunEvent);
}

export function eventTimes(events: RunEvent[]): number[] {
  const start = Date.parse(events[0].ts);
  return events.map((event) => Date.parse(event.ts) - start);
}
