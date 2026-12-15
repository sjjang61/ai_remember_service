import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { availableBubbles, ChatView, naturalTypingDelay, splitBubbles } from "./ChatView";
import { chatReducer, initialChatState } from "./streamReducer";

function sseResponse(frames: string[]): Response {
  const enc = new TextEncoder();
  const body = new ReadableStream<Uint8Array>({
    start(ctrl) {
      for (const f of frames) ctrl.enqueue(enc.encode(f));
      ctrl.close();
    },
  });
  return new Response(body, { status: 200, headers: { "Content-Type": "text/event-stream" } });
}

function renderChat(typingDelay: (t: string, i: number) => number = () => 5) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <ChatView spaceId={1} sessionId={7} name="엄마" initialTurns={[]} typingDelay={typingDelay} />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

afterEach(() => vi.unstubAllGlobals());

describe("ChatView", () => {
  it("always shows the AI disclosure banner", () => {
    renderChat();
    expect(screen.getByRole("note", { name: "AI 고지" })).toHaveTextContent(
      "이 대화는 엄마님의 기록을 바탕으로 AI가 재구성한 것입니다",
    );
  });

  it("renders a crisis card instead of a persona reply on a safety event", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      sseResponse([
        'event: safety\ndata: {"level":"high","message":"지금 많이 힘드신 것 같아요.","resources":[{"name":"자살예방상담전화","phone":"109","hours":"24시간"}]}\n\n',
        'event: done\ndata: {"turn_id":3}\n\n',
      ]),
    );
    vi.stubGlobal("fetch", fetchMock);
    renderChat();
    await userEvent.type(screen.getByLabelText("메시지"), "나도 따라가고 싶어");
    await userEvent.click(screen.getByRole("button", { name: "보내기" }));

    const card = await screen.findByRole("alert");
    expect(card).toHaveTextContent("지금 도움을 받을 수 있어요");
    expect(card).toHaveTextContent("109");
    expect(screen.getByRole("link", { name: /자살예방상담전화/ })).toHaveAttribute("href", "tel:109");
    // 배너는 위기 상황에서도 유지
    expect(screen.getByRole("note", { name: "AI 고지" })).toBeInTheDocument();
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/v1/chat/sessions/7/messages");
    expect(JSON.parse(init.body)).toEqual({ content: "나도 따라가고 싶어" });
  });

  it("streams tokens and applies 'replace' from the output filter", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        sseResponse([
          'event: token\ndata: {"text":"밥은 "}\n\nevent: tok',
          'en\ndata: {"text":"먹었니"}\n\n',
          'event: replace\ndata: {"text":"오늘 하루는 어땠어?"}\n\n',
          'event: done\ndata: {"turn_id":9}\n\n',
        ]),
      ),
    );
    renderChat();
    await userEvent.type(screen.getByLabelText("메시지"), "안녕");
    await userEvent.click(screen.getByRole("button", { name: "보내기" }));
    await waitFor(() => expect(screen.getByText("오늘 하루는 어땠어?")).toBeInTheDocument());
    expect(screen.queryByText(/먹었니/)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "그 사람 같아요" })).toBeInTheDocument();
  });
});

describe("ChatView stop and sources", () => {
  it("stops generation with 중단: aborts the stream and keeps the partial reply marked as stopped", async () => {
    let signal: AbortSignal | undefined;
    const enc = new TextEncoder();
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation((_url: string, init: RequestInit) => {
        signal = init.signal ?? undefined;
        const body = new ReadableStream<Uint8Array>({
          start(ctrl) {
            ctrl.enqueue(enc.encode('event: token\ndata: {"text":"그날 바다"}\n\n'));
            // 스트림을 닫지 않음 — 응답 생성 중
            signal?.addEventListener("abort", () => ctrl.error(new DOMException("aborted", "AbortError")));
          },
        });
        return Promise.resolve(new Response(body, { status: 200, headers: { "Content-Type": "text/event-stream" } }));
      }),
    );
    renderChat();
    await userEvent.type(screen.getByLabelText("메시지"), "기억나?");
    await userEvent.click(screen.getByRole("button", { name: "보내기" }));
    // 줄이 끝나지 않은 문장은 아직 보이지 않고 입력 중 표시만
    expect(await screen.findByRole("status", { name: "답장을 준비하는 중" })).toBeInTheDocument();
    expect(screen.queryByText("그날 바다")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "중단" }));
    expect(screen.getByText("그날 바다")).toBeInTheDocument();
    expect(screen.queryByRole("status", { name: "답장을 준비하는 중" })).not.toBeInTheDocument();
    expect(signal?.aborted).toBe(true);
    expect(await screen.findByText("여기서 멈췄어요")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "중단" })).not.toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("메시지"), "응");
    expect(screen.getByRole("button", { name: "보내기" })).toBeEnabled();
  });

  it("shows the referenced memory photo and toggles 출처 보기", async () => {
    const detail = {
      id: 12, title: "협재 바다 산책", summary: null, start_at: "2017-12-24T01:00:00Z", end_at: "2017-12-24T05:00:00Z",
      event_type: "trip", place: null, center_lat: null, center_lng: null, photo_count: 1, cover_thumb_url: null,
      is_user_edited: false, companions: [], messages: [],
      photos: [
        { id: 1, thumb_url: "/t.webp", url: "/o.jpg", taken_at: null, date_confidence: "high", lat: null, lng: null },
        { id: 2, thumb_url: "/sea.webp", url: "/sea.jpg", taken_at: null, date_confidence: "high", lat: null, lng: null },
      ],
    };
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation((url: string) =>
        url.endsWith("/memories/12")
          ? Promise.resolve(new Response(JSON.stringify(detail), { status: 200, headers: { "Content-Type": "application/json" } }))
          : Promise.resolve(
              sseResponse([
                'event: token\ndata: {"text":"그때 생각나네"}\n\n',
                'event: refs\ndata: {"event_ids":[12],"photos":[{"photo_id":2,"event_id":12}]}\n\n',
                'event: done\ndata: {"turn_id":5}\n\n',
              ]),
            ),
      ),
    );
    renderChat();
    await userEvent.type(screen.getByLabelText("메시지"), "바다 기억나?");
    await userEvent.click(screen.getByRole("button", { name: "보내기" }));
    expect(await screen.findByText("사진 · 2017년 겨울")).toBeInTheDocument();
    // 대표 사진이 아니라 서버가 답장과 관련 있다고 확인한 그 사진
    expect(screen.getByRole("img", { name: "협재 바다 산책" })).toHaveAttribute("src", "/sea.webp");
    const toggle = screen.getByRole("button", { name: /출처 보기/ });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    await userEvent.click(toggle);
    expect(screen.getByRole("button", { name: /출처 닫기/ })).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText("협재 바다 산책")).toBeInTheDocument();
  });
});

describe("photo relevance", () => {
  it("shows sources but no inline photo when the server attached no photo", async () => {
    const fetchMock = vi.fn().mockImplementation((url: string) =>
      url.includes("/memories/")
        ? Promise.resolve(new Response("{}", { status: 404 }))
        : Promise.resolve(
            sseResponse([
              'event: token\ndata: {"text":"응 잘 지내"}\n\n',
              'event: refs\ndata: {"event_ids":[12],"photos":[]}\n\n',
              'event: done\ndata: {"turn_id":6}\n\n',
            ]),
          ),
    );
    vi.stubGlobal("fetch", fetchMock);
    renderChat();
    await userEvent.type(screen.getByLabelText("메시지"), "엄마 뭐해?");
    await userEvent.click(screen.getByRole("button", { name: "보내기" }));
    expect(await screen.findByRole("button", { name: /출처 보기/ })).toBeInTheDocument();
    expect(screen.queryByText(/^사진 ·/)).not.toBeInTheDocument();
    // 출처를 펼치기 전에는 추억 상세를 불러오지도 않는다
    expect(fetchMock.mock.calls.some(([u]) => String(u).includes("/memories/"))).toBe(false);
  });
});

describe("typing pacing", () => {
  it("does not crash when scrollIntoView returns a Promise (recent Chrome)", async () => {
    const orig = Element.prototype.scrollIntoView;
    Element.prototype.scrollIntoView = (() => Promise.resolve()) as unknown as typeof orig;
    try {
      vi.stubGlobal(
        "fetch",
        vi.fn().mockResolvedValue(
          sseResponse(['event: token\ndata: {"text":"왔니\\n밥은?"}\n\n', 'event: done\ndata: {"turn_id":12}\n\n']),
        ),
      );
      renderChat();
      await userEvent.type(screen.getByLabelText("메시지"), "안녕");
      await userEvent.click(screen.getByRole("button", { name: "보내기" }));
      expect(await screen.findByText("밥은?")).toBeInTheDocument();
      expect(screen.getByText("왔니")).toBeInTheDocument();
    } finally {
      Element.prototype.scrollIntoView = orig;
    }
  });

  it("shows a typing indicator first, then reveals bubbles one by one", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        sseResponse([
          'event: token\ndata: {"text":"밥은 먹었니\\n조심히 다녀와"}\n\n',
          'event: done\ndata: {"turn_id":11}\n\n',
        ]),
      ),
    );
    renderChat(() => 250);
    await userEvent.type(screen.getByLabelText("메시지"), "다녀올게");
    await userEvent.click(screen.getByRole("button", { name: "보내기" }));
    expect(await screen.findByRole("status", { name: "답장을 준비하는 중" })).toBeInTheDocument();
    expect(screen.queryByText("밥은 먹었니")).not.toBeInTheDocument();

    expect(await screen.findByText("밥은 먹었니")).toBeInTheDocument();
    // 두 번째 말풍선은 아직 — 계속 입력 중
    expect(screen.queryByText("조심히 다녀와")).not.toBeInTheDocument();
    expect(screen.getByRole("status", { name: "답장을 준비하는 중" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "그 사람 같아요" })).not.toBeInTheDocument();

    expect(await screen.findByText("조심히 다녀와")).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole("status", { name: "답장을 준비하는 중" })).not.toBeInTheDocument());
    expect(screen.getByRole("button", { name: "그 사람 같아요" })).toBeInTheDocument();
  });

  it("shows past conversation immediately", () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <ChatView
            spaceId={1}
            sessionId={7}
            name="엄마"
            typingDelay={() => 10_000}
            initialTurns={[
              {
                id: 1, role: "persona", content: "왔니\n밥은?", is_ai_generated: true, ref_event_ids: [],
                safety_flag: null, feedback: null, created_at: "2026-12-01T00:00:00Z",
              },
            ]}
          />
        </MemoryRouter>
      </QueryClientProvider>,
    );
    expect(screen.getByText("왔니")).toBeInTheDocument();
    expect(screen.getByText("밥은?")).toBeInTheDocument();
    expect(screen.queryByRole("status", { name: "답장을 준비하는 중" })).not.toBeInTheDocument();
  });

  it("only treats finished lines as ready while streaming", () => {
    expect(availableBubbles("밥은 먹었니\n조심히", true)).toEqual(["밥은 먹었니"]);
    expect(availableBubbles("밥은 먹었니\n조심히", false)).toEqual(["밥은 먹었니", "조심히"]);
    expect(availableBubbles("", true)).toEqual([]);
  });

  it("paces by length within natural bounds", () => {
    expect(naturalTypingDelay("응", 1)).toBe(700);
    expect(naturalTypingDelay("가".repeat(200), 1)).toBe(2600);
    expect(naturalTypingDelay("응", 0)).toBe(1100);
  });
});

describe("splitBubbles", () => {
  it("splits short bursts by line and keeps long letters together", () => {
    expect(splitBubbles("밥은 먹었니\n\n조심히 다녀와")).toEqual(["밥은 먹었니", "조심히 다녀와"]);
    expect(splitBubbles("한 줄")).toEqual(["한 줄"]);
    const letter = Array.from({ length: 10 }, (_, i) => `${i}번째 줄`).join("\n");
    expect(splitBubbles(letter)).toEqual([letter]);
  });
});

describe("chatReducer", () => {
  it("keeps the key of a just-streamed reply when history reloads", () => {
    let s = chatReducer(initialChatState, { type: "send", content: "hi", key: "u1" });
    s = chatReducer(s, { type: "stream", ev: { event: "token", data: { text: "응" } } });
    s = chatReducer(s, { type: "stream", ev: { event: "done", data: { turn_id: 42 } } });
    const key = s.turns[1].key;
    s = chatReducer(s, {
      type: "load",
      turns: [
        { id: 41, role: "user", content: "hi", is_ai_generated: false, ref_event_ids: [], safety_flag: null, feedback: null, created_at: "2026-12-01T00:00:00Z" },
        { id: 42, role: "persona", content: "응", is_ai_generated: true, ref_event_ids: [], safety_flag: null, feedback: null, created_at: "2026-12-01T00:00:01Z" },
      ],
    });
    expect(s.turns[1]).toMatchObject({ key, live: true, turnId: 42 });
    expect(s.turns[0].live).toBe(false);
  });

  it("removes an empty persona bubble when stopped before the first token", () => {
    let s = chatReducer(initialChatState, { type: "send", content: "hi", key: "u1" });
    s = chatReducer(s, { type: "stop" });
    expect(s.sending).toBe(false);
    expect(s.turns.map((t) => t.role)).toEqual(["user"]);
  });

  it("drops a partially streamed persona bubble when a safety event arrives", () => {
    let s = chatReducer(initialChatState, { type: "send", content: "hi", key: "u1" });
    s = chatReducer(s, { type: "stream", ev: { event: "token", data: { text: "응" } } });
    s = chatReducer(s, { type: "stream", ev: { event: "safety", data: { level: "high", resources: [] } } });
    expect(s.turns.map((t) => t.role)).toEqual(["user", "system"]);
    expect(s.turns[1].crisis).not.toBeNull();
  });

  it("collects break-suggestion notices", () => {
    const s = chatReducer(initialChatState, {
      type: "stream",
      ev: { event: "notice", data: { kind: "break_suggestion", message: "잠시 쉬어 가요" } },
    });
    expect(s.notices).toEqual([{ kind: "break_suggestion", message: "잠시 쉬어 가요" }]);
  });
});
