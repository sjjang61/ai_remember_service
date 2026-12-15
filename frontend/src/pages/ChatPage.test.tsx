import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Outlet, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ChatSessionRead, SpaceRead } from "@/lib/types";
import { ChatHistoryPage } from "./ChatHistoryPage";
import { ChatPage } from "./ChatPage";

const SPACE: SpaceRead = {
  id: 1, deceased_name: "김순자", deceased_nickname: "엄마", relation: "어머니", how_deceased_called_user: "우리 딸",
  birth_date: null, death_date: null, profile_image_url: null, status: "active", llm_provider_override: null,
  forbidden_topics: [], face_clustering_opt_in: false, my_role: "owner", created_at: "2026-01-01T00:00:00Z",
  pending_deletion_requests: 0,
};
const base = { space_id: 1, event_id: null, ended_at: null, ai_notice: "AI 재구성", opening_turn: null };
const SESSIONS: ChatSessionRead[] = [
  { ...base, id: 9, mode: "free", started_at: "2026-12-01T01:00:00Z", last_activity_at: "2026-12-01T01:00:00Z", title: null, turn_count: 0 },
  { ...base, id: 8, mode: "free", started_at: "2026-11-30T01:00:00Z", last_activity_at: "2026-11-30T01:00:00Z", title: "첫 출근 이야기", turn_count: 6 },
];

function json(body: unknown) {
  return Promise.resolve(new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } }));
}

function renderAt(path: string) {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockImplementation((url: string) => {
      if (url.endsWith("/spaces/1/chat/sessions")) return json(SESSIONS);
      if (url.endsWith("/chat/sessions/8/messages")) return json([]);
      return Promise.reject(new Error(`unexpected ${url}`));
    }),
  );
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/spaces/:id" element={<Outlet context={SPACE} />}>
            <Route path="chats" element={<ChatHistoryPage />} />
            <Route path="chat/:sessionId" element={<ChatPage />} />
          </Route>
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

afterEach(() => vi.unstubAllGlobals());

describe("지난 대화", () => {
  it("lists chats by summary title and hides empty ones", async () => {
    renderAt("/spaces/1/chats");
    const list = await screen.findByRole("list", { name: "지난 대화 목록" });
    const links = within(list).getAllByRole("link");
    expect(links).toHaveLength(1);
    expect(links[0]).toHaveTextContent("첫 출근 이야기");
    expect(links[0]).toHaveAttribute("href", "/spaces/1/chat/8");
    expect(screen.getByRole("link", { name: /새 대화/ })).toHaveAttribute("href", "/spaces/1/chat/new");
  });

  it("shows the title in the chat header and keeps the chat menu", async () => {
    renderAt("/spaces/1/chat/8");
    expect(await screen.findByText("첫 출근 이야기")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "대화 메뉴" }));
    const menu = screen.getByRole("menu");
    expect(within(menu).getByRole("menuitem", { name: "대화 내보내기" })).toBeInTheDocument();
    expect(within(menu).getByRole("menuitem", { name: "대화 마치기" })).toBeInTheDocument();
  });
});
