/**
 * 공통 SSE 클라이언트 (CLAUDE.md 15.3): fetch + ReadableStream 기반, Authorization 헤더 지원.
 * EventSource는 POST/커스텀 헤더를 지원하지 않으므로 직접 파싱한다.
 */
import { authFetch, toApiError } from "./api";

export interface SSEMessage {
  event: string;
  data: string;
}

/** 청크 경계와 무관하게 SSE 프레임을 조립하는 증분 파서. */
export class SSEParser {
  private buffer = "";
  private pendingCR = false;

  feed(chunk: string): SSEMessage[] {
    // 청크 끝의 '\r'은 다음 청크의 '\n'과 짝일 수 있으므로 보류
    let text = (this.pendingCR ? "\r" : "") + chunk;
    this.pendingCR = text.endsWith("\r");
    if (this.pendingCR) text = text.slice(0, -1);
    this.buffer += text.replace(/\r\n?/g, "\n");
    const out: SSEMessage[] = [];
    let idx: number;
    while ((idx = this.buffer.indexOf("\n\n")) !== -1) {
      const frame = this.buffer.slice(0, idx);
      this.buffer = this.buffer.slice(idx + 2);
      const msg = parseFrame(frame);
      if (msg) out.push(msg);
    }
    return out;
  }

  /** 스트림 종료 시 남은 프레임 처리. */
  flush(): SSEMessage[] {
    const rest = this.buffer + (this.pendingCR ? "\n" : "");
    this.buffer = "";
    this.pendingCR = false;
    const msg = rest.trim() ? parseFrame(rest) : null;
    return msg ? [msg] : [];
  }
}

function parseFrame(frame: string): SSEMessage | null {
  let event = "message";
  const data: string[] = [];
  for (const line of frame.split("\n")) {
    if (!line || line.startsWith(":")) continue;
    const colon = line.indexOf(":");
    const field = colon === -1 ? line : line.slice(0, colon);
    let value = colon === -1 ? "" : line.slice(colon + 1);
    if (value.startsWith(" ")) value = value.slice(1);
    if (field === "event") event = value;
    else if (field === "data") data.push(value);
  }
  if (data.length === 0) return null;
  return { event, data: data.join("\n") };
}

export interface StreamOptions {
  body?: unknown;
  signal?: AbortSignal;
  onMessage: (msg: SSEMessage) => void;
}

export async function streamSSE(path: string, { body, signal, onMessage }: StreamOptions): Promise<void> {
  const res = await authFetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
    body: body !== undefined ? JSON.stringify(body) : undefined,
    signal,
  });
  if (!res.ok) throw await toApiError(res);
  if (!res.body) throw new Error("스트림을 열 수 없어요.");
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  const parser = new SSEParser();
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    parser.feed(decoder.decode(value, { stream: true })).forEach(onMessage);
  }
  parser.feed(decoder.decode());
  parser.flush().forEach(onMessage);
}
