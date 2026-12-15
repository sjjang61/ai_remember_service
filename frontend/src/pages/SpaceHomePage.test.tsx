import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Outlet, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ChatSessionRead, SpaceRead, TodayCardRead } from "@/lib/types";
import { SpaceHomePage } from "./SpaceHomePage";

const SPACE: SpaceRead = {
  id: 1, deceased_name: "김순자", deceased_nickname: "엄마", relation: "어머니", how_deceased_called_user: "우리 딸",
  birth_date: null, death_date: "2023-12-10", profile_image_url: null, status: "active", llm_provider_override: null,
  forbidden_topics: [], face_clustering_opt_in: false, my_role: "owner", created_at: "2026-01-01T00:00:00Z",
  pending_deletion_requests: 0,
};

const CARDS: TodayCardRead[] = [
  { kind: "photo", title: "협재해변 산책", date: "2018-07-02T01:00:00Z", event_id: 4, thread_id: null, thumb_url: "/t.webp", on_this_day: false },
  { kind: "chat", title: "우리 딸 밥은 먹었니", date: "2020-05-03T11:00:00Z", event_id: null, thread_id: 3, thumb_url: null, on_this_day: true },
];

function json(body: unknown) {
  return Promise.resolve(new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } }));
}

function renderHome(space: SpaceRead, cards: TodayCardRead[], sessions: ChatSessionRead[] = []) {
  const fetchMock = vi.fn().mockImplementation((url: string) => {
    if (url.includes("/memories/today")) return json(cards);
    if (url.endsWith("/chat/sessions")) return json(sessions);
    if (url.endsWith("/threads/3"))
      return json({
        id: 3, started_at: "2020-05-03T11:00:00Z", ended_at: "2020-05-03T12:00:00Z",
        messages: [
          { speaker_role: "user", sent_at: "2020-05-03T11:00:00Z", content: "엄마 나 퇴근", content_type: "text" },
          { speaker_role: "deceased", sent_at: "2020-05-03T11:01:00Z", content: "우리 딸 밥은 먹었니", content_type: "text" },
        ],
      });
    return Promise.reject(new Error(`unexpected ${url}`));
  });
  vi.stubGlobal("fetch", fetchMock);
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={["/spaces/1"]}>
        <Routes>
          <Route path="/spaces/:id" element={<Outlet context={space} />}>
            <Route index element={<SpaceHomePage />} />
          </Route>
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return fetchMock;
}

afterEach(() => vi.unstubAllGlobals());

describe("SpaceHomePage", () => {
  it("shows the hero with the next anniversary and today's memory cards", async () => {
    const fetchMock = renderHome(SPACE, CARDS);
    const hero = screen.getByRole("region", { name: "엄마 소개" });
    expect(within(hero).getByText(/사랑하는 엄마/)).toBeInTheDocument();
    expect(within(hero).getByText(/12월 10일/)).toBeInTheDocument();

    expect(await screen.findByText("“협재해변 산책”")).toBeInTheDocument();
    expect(screen.getByText(/사진 · 2018년 여름/)).toBeInTheDocument();
    expect(screen.getByText(/대화 · 2020년 5월/)).toBeInTheDocument();
    expect(screen.getByText("이맘때")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /협재해변 산책/ })).toHaveAttribute("href", "/spaces/1/memories/4");
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/spaces/1/memories/today?limit=3");

    // 대화 카드는 그날의 실제 대화를 연다
    await userEvent.click(screen.getByRole("button", { name: /우리 딸 밥은 먹었니/ }));
    const log = await screen.findByRole("list", { name: "실제 대화 기록" });
    expect(within(log).getByText("엄마 나 퇴근")).toBeInTheDocument();

    expect(screen.getByRole("button", { name: /대화 시작/ })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /사진에서 기억 찾기/ })).toHaveAttribute("href", "/spaces/1/photos");
    expect(screen.getByRole("link", { name: /타임라인 보기/ })).toHaveAttribute("href", "/spaces/1/memories");
  });

  it("hides chat for viewers and guides to upload when there are no cards", async () => {
    renderHome({ ...SPACE, my_role: "viewer" }, []);
    expect(await screen.findByText("아직 기억 카드가 없어요")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /대화 시작/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "자료 올리러 가기" })).not.toBeInTheDocument();
  });

  it("guides editors to upload when empty", async () => {
    renderHome(SPACE, []);
    expect(await screen.findByRole("link", { name: "자료 올리러 가기" })).toHaveAttribute("href", "/spaces/1/upload");
  });

  it("lists recent chats with their summary titles and links to the full list", async () => {
    const base = { space_id: 1, event_id: null, ended_at: null, ai_notice: "", opening_turn: null };
    const now = new Date().toISOString();
    renderHome(SPACE, CARDS, [
      { ...base, id: 9, mode: "free", started_at: now, last_activity_at: now, title: null, turn_count: 0 },
      { ...base, id: 8, mode: "free", started_at: now, last_activity_at: now, title: "첫 출근 이야기", turn_count: 6 },
      { ...base, id: 7, mode: "recall", started_at: "2026-11-02T01:00:00Z", last_activity_at: "2026-11-02T01:00:00Z", title: "협재 바다 산책", turn_count: 4 },
      { ...base, id: 6, mode: "free", started_at: "2026-10-02T01:00:00Z", last_activity_at: "2026-10-02T01:00:00Z", title: null, turn_count: 2 },
      { ...base, id: 5, mode: "free", started_at: "2026-09-02T01:00:00Z", last_activity_at: "2026-09-02T01:00:00Z", title: "김장 이야기", turn_count: 2 },
    ]);
    const list = await screen.findByRole("list", { name: "지난 대화 목록" });
    const links = within(list).getAllByRole("link");
    expect(links).toHaveLength(3); // 빈 대화(9)는 숨기고 최근 3개만
    expect(links[0]).toHaveAttribute("href", "/spaces/1/chat/8");
    expect(links[0]).toHaveTextContent("첫 출근 이야기");
    expect(links[0]).toHaveTextContent(/오늘/);
    expect(links[1]).toHaveTextContent(/협재 바다 산책.*추억 회상/);
    expect(links[2]).toHaveTextContent("10월 2일의 대화"); // 제목이 아직 없으면 날짜로
    expect(screen.getByRole("link", { name: /모두 보기/ })).toHaveAttribute("href", "/spaces/1/chats");
  });

  it("hides the recent chats section when there are no chats yet", async () => {
    renderHome(SPACE, CARDS, []);
    await screen.findByText("“협재해변 산책”");
    expect(screen.queryByRole("heading", { name: "지난 대화" })).not.toBeInTheDocument();
  });
});
