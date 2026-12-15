import { describe, expect, it } from "vitest";
import { SSEParser } from "./sse";

describe("SSEParser", () => {
  it("parses complete frames", () => {
    const p = new SSEParser();
    const out = p.feed('event: token\ndata: {"text":"밥은"}\n\nevent: done\ndata: {"turn_id":1}\n\n');
    expect(out).toEqual([
      { event: "token", data: '{"text":"밥은"}' },
      { event: "done", data: '{"turn_id":1}' },
    ]);
  });

  it("reassembles frames split across arbitrary chunk boundaries", () => {
    const raw = 'event: token\ndata: {"text":"먹었니"}\n\nevent: refs\ndata: {"event_ids":[12,31]}\n\n';
    // 모든 가능한 위치에서 둘로 잘라도 같은 결과
    for (let i = 1; i < raw.length; i++) {
      const p = new SSEParser();
      const out = [...p.feed(raw.slice(0, i)), ...p.feed(raw.slice(i))];
      expect(out).toHaveLength(2);
      expect(out[1]).toEqual({ event: "refs", data: '{"event_ids":[12,31]}' });
    }
  });

  it("handles one-char-at-a-time feeding, CRLF, comments and multi-line data", () => {
    const raw = ": keepalive\r\nevent: token\r\ndata: a\r\ndata: b\r\n\r\n";
    const p = new SSEParser();
    const out = raw.split("").flatMap((c) => p.feed(c));
    expect(out).toEqual([{ event: "token", data: "a\nb" }]);
  });

  it("defaults to 'message' event and flushes trailing frame without blank line", () => {
    const p = new SSEParser();
    expect(p.feed("data: x")).toEqual([]);
    expect(p.flush()).toEqual([{ event: "message", data: "x" }]);
  });
});
