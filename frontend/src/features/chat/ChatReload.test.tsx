import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { StrictMode } from "react";
import { afterEach, expect, it, vi } from "vitest";
import { ChatView } from "./ChatView";
import { useChatTurns } from "./api";

function sse(frames: string[]): Response {
  const enc = new TextEncoder();
  return new Response(
    new ReadableStream<Uint8Array>({
      start(c) {
        for (const f of frames) c.enqueue(enc.encode(f));
        c.close();
      },
    }),
    { status: 200, headers: { "Content-Type": "text/event-stream" } },
  );
}

function Page() {
  const { data } = useChatTurns(7);
  if (!data) return null;
  return <ChatView spaceId={1} sessionId={7} name="엄마" initialTurns={data} typingDelay={() => 30} />;
}

afterEach(() => vi.unstubAllGlobals());

it("reply survives the history reload after streaming", async () => {
  let history: unknown[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn().mockImplementation((_url: string, init?: RequestInit) => {
      if (init?.method === "POST") {
        history = [
          { id: 41, role: "user", content: "안녕", is_ai_generated: false, ref_event_ids: [], safety_flag: null, feedback: null, created_at: "2026-12-01T00:00:00Z" },
          { id: 42, role: "persona", content: "왔니\n밥은 먹었어?", is_ai_generated: true, ref_event_ids: [], safety_flag: null, feedback: null, created_at: "2026-12-01T00:00:01Z" },
        ];
        return Promise.resolve(
          sse(['event: token\ndata: {"text":"왔니\\n밥은 먹었어?"}\n\n', 'event: done\ndata: {"turn_id":42}\n\n']),
        );
      }
      return Promise.resolve(new Response(JSON.stringify(history), { status: 200, headers: { "Content-Type": "application/json" } }));
    }),
  );
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <StrictMode>
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <Page />
        </MemoryRouter>
      </QueryClientProvider>
    </StrictMode>,
  );
  await userEvent.type(await screen.findByLabelText("메시지"), "안녕");
  await userEvent.click(screen.getByRole("button", { name: "보내기" }));
  expect(await screen.findByText("왔니", {}, { timeout: 3000 })).toBeInTheDocument();
  expect(await screen.findByText("밥은 먹었어?", {}, { timeout: 3000 })).toBeInTheDocument();
});
