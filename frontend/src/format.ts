export const SMALL_SAMPLE = 10;

export function percent(rate: number | null | undefined): string {
  if (rate === null || rate === undefined || Number.isNaN(rate)) return "—";
  const rounded = Math.round(rate * 1000) / 10;
  return `${Number.isInteger(rounded) ? rounded.toFixed(0) : rounded.toFixed(1)}%`;
}

export function conversionCell(block: {
  exposures: number;
  conversion_rate: number | null;
}): string {
  if (block.exposures < SMALL_SAMPLE) return `too few (${block.exposures})`;
  return percent(block.conversion_rate);
}

export function rupees(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  const rounded = Math.round(value * 100) / 100;
  return `₹${Number.isInteger(rounded) ? rounded.toFixed(0) : rounded.toFixed(2)}`;
}

export function words(key: string): string {
  return key.replace(/[_\s]+/g, " ").trim();
}

export function nice(key: string): string {
  const text = words(key);
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export const humanize = words;

export function place(environment: string): string {
  if (environment.startsWith("project")) return "Every environment (the whole project)";
  if (environment === "development") return "Development, the test environment";
  if (environment === "production") return "Production, the live environment";
  if (environment === "calibration") return "Calibration, for real people";
  return nice(environment);
}

const STATUS_WORDS: Record<string, string> = {
  pending: "Waiting for you",
  approved: "Approved, not run yet",
  executed: "Done",
  rejected: "Turned down",
  failed: "Failed",
};

export function statusWords(status: string, decidedBy?: string | null): string {
  if (status === "rejected" && decidedBy?.startsWith("mayor:")) return "Replaced by a newer copy";
  return STATUS_WORDS[status] ?? nice(status);
}

export function runRef(label: string, runId: string): string {
  const match = /^Run (\d+)$/.exec(label);
  return match ? match[1] : runId;
}

export function shortSha(value: string | null | undefined, length = 8): string {
  return value ? value.slice(0, length) : "—";
}

export function clockTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleString(undefined, {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function span(startIso: string | null | undefined, endIso: string | null | undefined): string {
  if (!startIso || !endIso) return "—";
  const seconds = Math.round((Date.parse(endIso) - Date.parse(startIso)) / 1000);
  if (!Number.isFinite(seconds) || seconds < 0) return "—";
  if (seconds < 60) return `${seconds} s`;
  const minutes = Math.floor(seconds / 60);
  const rest = seconds % 60;
  return rest ? `${minutes} min ${rest} s` : `${minutes} min`;
}

export function plural(count: number, one: string, many = `${one}s`): string {
  return `${count} ${count === 1 ? one : many}`;
}

const PICTOGRAPHS = /[\u{1F000}-\u{1FAFF}\u{2600}-\u{27BF}\u{2B50}\u{FE0F}]/gu;

export function withoutEmoji(text: string): string {
  return text.replace(PICTOGRAPHS, "").replace(/\s{2,}/g, " ").trim();
}

export function isBlind(run: { environment: string; status: string }): boolean {
  return run.environment === "production" && run.status !== "completed";
}

const HINDI_RUN = /[\u0900-\u097F][\u0900-\u097F\s\d\u20B9,.!?'"\u2018\u2019\u201C\u201D\u0964-]*[\u0900-\u097F\u0964]/g;

export function clean(text: string | null | undefined): string {
  if (!text) return "";
  return withoutEmoji(text)
    .replace(HINDI_RUN, "(written in Hindi)")
    .replace(/(\d%?)\s*[–—]\s*(\d)/g, "$1 to $2")
    .replace(/\s+[−–]\s+/g, " vs ")
    .replace(/(\S)[_-]+(?=\S)/g, "$1 ")
    .replace(/(^|\s)[_-]+(?=\S)/g, "$1")
    .replace(/[_]+/g, " ")
    .replace(/[ \t]{2,}/g, " ")
    .trim();
}

export function modelName(model: string | null | undefined): string {
  if (!model) return "—";
  const name = clean(model.split("/").pop() ?? model);
  return name.charAt(0).toUpperCase() + name.slice(1);
}

const DEVANAGARI = /[ऀ-ॿ]/;

export function inHindi(text: string | null | undefined): boolean {
  return Boolean(text && DEVANAGARI.test(text));
}
