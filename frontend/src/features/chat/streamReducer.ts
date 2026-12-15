import type { ChatStreamEvent, ChatTurnRead, CrisisResource, RefPhoto } from "@/lib/types";

export interface LocalTurn {
  key: string;
  turnId: number | null;
  role: "user" | "persona" | "system";
  content: string;
  refEventIds: number[];
  /** 답장과 관련 있다고 서버가 확인한 사진 (없으면 사진을 그리지 않음) */
  refPhotos: RefPhoto[];
  streaming: boolean;
  filtered: boolean;
  crisis: { message?: string; resources: CrisisResource[] } | null;
  feedback: string | null;
  /** 사용자가 '중단'을 눌러 생성을 멈춘 응답 (서버에는 저장되지 않음) */
  stopped: boolean;
  createdAt: string;
  /** 지금 이 화면에서 생성된 응답 — 입력 중 표시와 말풍선 순차 노출 대상 (불러온 과거 대화는 즉시 표시) */
  live: boolean;
}

export interface ChatState {
  turns: LocalTurn[];
  notices: { kind: string; message: string }[];
  error: string | null;
  sending: boolean;
}

export const initialChatState: ChatState = { turns: [], notices: [], error: null, sending: false };

export type ChatAction =
  | { type: "load"; turns: ChatTurnRead[] }
  | { type: "send"; content: string; key: string }
  | { type: "stream"; ev: ChatStreamEvent }
  | { type: "fail"; message: string }
  | { type: "finish" }
  | { type: "stop" }
  | { type: "feedback"; turnId: number; value: string }
  | { type: "dismissNotice"; index: number };

export function fromServer(t: ChatTurnRead): LocalTurn {
  return {
    key: `t${t.id}`,
    turnId: t.id,
    role: t.role,
    content: t.content,
    refEventIds: t.ref_event_ids ?? [],
    refPhotos: t.ref_photos ?? [],
    streaming: false,
    filtered: !!t.safety_flag?.startsWith("output_filtered"),
    crisis: null,
    feedback: t.feedback,
    stopped: false,
    createdAt: t.created_at,
    live: false,
  };
}

function updateLastPersona(turns: LocalTurn[], fn: (t: LocalTurn) => LocalTurn): LocalTurn[] {
  const idx = turns.length - 1;
  if (idx < 0 || turns[idx].role !== "persona" || !turns[idx].streaming) {
    const fresh: LocalTurn = {
      key: `p${Date.now()}-${turns.length}`,
      turnId: null,
      role: "persona",
      content: "",
      refEventIds: [],
      refPhotos: [],
      streaming: true,
      filtered: false,
      crisis: null,
      feedback: null,
      stopped: false,
      createdAt: new Date().toISOString(),
      live: true,
    };
    return [...turns, fn(fresh)];
  }
  return [...turns.slice(0, idx), fn(turns[idx])];
}

export function chatReducer(state: ChatState, action: ChatAction): ChatState {
  switch (action.type) {
    case "load": {
      // 응답이 끝난 뒤 서버 이력으로 갈아끼울 때, 방금 생성된 응답은 key·live 를 유지해
      // 말풍선 순차 노출이 끊기지 않게 한다
      const local = new Map(state.turns.filter((t) => t.turnId !== null).map((t) => [t.turnId, t]));
      return {
        ...state,
        turns: action.turns.map((st) => {
          const fresh = fromServer(st);
          const prev = local.get(st.id);
          return prev ? { ...fresh, key: prev.key, live: prev.live } : fresh;
        }),
      };
    }
    case "send":
      return {
        ...state,
        error: null,
        sending: true,
        turns: [
          ...state.turns,
          {
            key: action.key,
            turnId: null,
            role: "user",
            content: action.content,
            refEventIds: [],
            refPhotos: [],
            streaming: false,
            filtered: false,
            crisis: null,
            feedback: null,
            stopped: false,
            createdAt: new Date().toISOString(),
            live: false,
          },
        ],
      };
    case "stream": {
      const ev = action.ev;
      switch (ev.event) {
        case "token":
          return { ...state, turns: updateLastPersona(state.turns, (t) => ({ ...t, content: t.content + ev.data.text })) };
        case "replace":
          // 출력 안전 필터 발동 — 말풍선 전체를 교체
          return {
            ...state,
            turns: updateLastPersona(state.turns, (t) => ({ ...t, content: ev.data.text, filtered: true })),
          };
        case "refs":
          return { ...state, turns: updateLastPersona(state.turns, (t) => ({ ...t, refEventIds: ev.data.event_ids, refPhotos: ev.data.photos ?? [] })) };
        case "safety": {
          // 위기 감지: 페르소나 응답 대신 위기 안내 카드
          const lastIsStreamingPersona =
            state.turns.length > 0 &&
            state.turns[state.turns.length - 1].role === "persona" &&
            state.turns[state.turns.length - 1].streaming;
          const base = lastIsStreamingPersona ? state.turns.slice(0, -1) : state.turns;
          return {
            ...state,
            turns: [
              ...base,
              {
                key: `s${Date.now()}-${base.length}`,
                turnId: null,
                role: "system",
                content: ev.data.message ?? "",
                refEventIds: [],
                refPhotos: [],
                streaming: false,
                filtered: false,
                crisis: { message: ev.data.message, resources: ev.data.resources ?? [] },
                feedback: null,
                stopped: false,
                createdAt: new Date().toISOString(),
                live: false,
              },
            ],
          };
        }
        case "notice":
          return { ...state, notices: [...state.notices, { kind: ev.data.kind, message: ev.data.message }] };
        case "done": {
          const turns = state.turns.map((t, i) =>
            i === state.turns.length - 1 && t.role === "persona" && t.streaming
              ? { ...t, streaming: false, turnId: ev.data.turn_id }
              : t,
          );
          return { ...state, turns, sending: false };
        }
        case "error":
          return {
            ...state,
            sending: false,
            error: ev.data.message ?? "지금은 대답을 이어가기 어려워요. 잠시 후 다시 시도해 주세요.",
            turns: state.turns.map((t) => (t.streaming ? { ...t, streaming: false } : t)),
          };
      }
      return state;
    }
    case "fail":
      return {
        ...state,
        sending: false,
        error: action.message,
        turns: state.turns.map((t) => (t.streaming ? { ...t, streaming: false } : t)),
      };
    case "stop": {
      // 첫 글자 전에 멈췄으면 빈 말풍선은 지우고, 아니면 지금까지의 문장을 '멈춤'으로 남긴다
      const turns = state.turns
        .filter((t) => !(t.streaming && t.role === "persona" && !t.content))
        .map((t) => (t.streaming ? { ...t, streaming: false, stopped: true } : t));
      return { ...state, sending: false, turns };
    }
    case "finish":
      return { ...state, sending: false, turns: state.turns.map((t) => (t.streaming ? { ...t, streaming: false } : t)) };
    case "feedback":
      return {
        ...state,
        turns: state.turns.map((t) => (t.turnId === action.turnId ? { ...t, feedback: action.value } : t)),
      };
    case "dismissNotice":
      return { ...state, notices: state.notices.filter((_, i) => i !== action.index) };
  }
}

export function toStreamEvent(event: string, data: string): ChatStreamEvent | null {
  try {
    return { event, data: JSON.parse(data) } as ChatStreamEvent;
  } catch {
    return null;
  }
}
