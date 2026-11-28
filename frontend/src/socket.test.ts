import { describe, expect, it } from "vitest";
import { socketUrl } from "./socket";

const origin = (scheme: string, host: string) => [scheme, "", host, "town", ""].join("/");

describe("socketUrl", () => {
  it("uses ws on http pages, on the page's own host", () => {
    const url = new URL(socketUrl("run_20261127-1738_dev_txbl", { replay: true, speed: 4 }, origin("http:", "127.0.0.1:8000")));
    expect(url.protocol).toBe("ws:");
    expect(url.host).toBe("127.0.0.1:8000");
    expect(url.pathname).toBe("/ws/runs/run_20261127-1738_dev_txbl");
    expect(url.searchParams.get("replay")).toBe("true");
    expect(url.searchParams.get("speed")).toBe("4");
  });

  it("uses wss on https pages", () => {
    const url = new URL(socketUrl("r1", { replay: false, speed: 1 }, origin("https:", "town.example")));
    expect(url.protocol).toBe("wss:");
    expect(url.searchParams.get("replay")).toBe("false");
  });

  it("escapes the run id", () => {
    const url = new URL(socketUrl("a b", { replay: false, speed: 1 }, origin("http:", "localhost")));
    expect(url.pathname).toBe("/ws/runs/a%20b");
  });
});
