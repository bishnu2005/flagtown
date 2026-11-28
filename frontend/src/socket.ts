import type { RunEvent } from "./types";

export interface StreamOptions {
  replay: boolean;
  speed: number;
}

export interface Stream {
  close: () => void;
}

export function socketUrl(runId: string, options: StreamOptions, base: string): string {
  const url = new URL(`/ws/runs/${encodeURIComponent(runId)}`, base);
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
  url.searchParams.set("replay", String(options.replay));
  url.searchParams.set("speed", String(options.speed));
  return url.toString();
}

export function openStream(
  runId: string,
  options: StreamOptions,
  onEvent: (event: RunEvent) => void,
  onEnd: () => void,
): Stream {
  const socket = new WebSocket(socketUrl(runId, options, window.location.href));
  let ended = false;
  const finish = () => {
    if (ended) return;
    ended = true;
    onEnd();
  };
  socket.onmessage = (message) => onEvent(JSON.parse(String(message.data)) as RunEvent);
  socket.onclose = finish;
  socket.onerror = finish;
  return {
    close: () => {
      ended = true;
      socket.close();
    },
  };
}
