import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, api, withQuery } from "./api";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("withQuery", () => {
  it("drops empty values and encodes the rest", () => {
    expect(withQuery("/api/config", { scenario: "kulhad corner", segment: null, x: undefined, y: "" })).toBe(
      "/api/config?scenario=kulhad+corner",
    );
    expect(withQuery("/api/runs", {})).toBe("/api/runs");
  });
});

describe("the API client", () => {
  it("turns the B13 error envelope into an ApiError with its code", async () => {
    const body = JSON.stringify({ error: { code: "run_not_found", message: "No run r1." } });
    vi.stubGlobal("fetch", vi.fn(async () => new Response(body, { status: 404 })));
    await expect(api.run("r1")).rejects.toMatchObject({ status: 404, code: "run_not_found", message: "No run r1." });
    await expect(api.run("r1")).rejects.toBeInstanceOf(ApiError);
  });

  it("sends JSON bodies and only relative paths", async () => {
    const calls: { path: string; init: RequestInit | undefined }[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (path: string, init?: RequestInit) => {
        calls.push({ path, init });
        return new Response(JSON.stringify({ run_id: "r1", status: "running" }), { status: 201 });
      }),
    );
    await api.startRun({ environment: "development", population_size: 5, mode: "live", scenario: "s" });
    expect(calls[0].path).toBe("/api/runs");
    expect(calls[0].init?.method).toBe("POST");
    expect(JSON.parse(String(calls[0].init?.body))).toEqual({
      environment: "development",
      population_size: 5,
      mode: "live",
      scenario: "s",
    });
  });
});
