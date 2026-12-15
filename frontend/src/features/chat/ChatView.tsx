import { useCallback, useEffect, useReducer, useRef, useState, type FormEvent, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { BookOpen, ChevronRight, SendHorizontal, Square } from "lucide-react";
import { Avatar } from "@/components/ui/avatar";
import { Alert } from "@/components/ui/feedback";
import { CrisisCard } from "@/features/safety/CrisisCard";
import { errorMessage } from "@/lib/api";
import { cn } from "@/lib/cn";
import { formatTime } from "@/lib/format";
import { streamSSE } from "@/lib/sse";
import type { ChatTurnRead } from "@/lib/types";
import { AiBanner } from "./AiBanner";
import { MemoryPhotoCard, MemoryRefCard } from "./MemoryRefCard";
import { chatReducer, initialChatState, toStreamEvent, type LocalTurn } from "./streamReducer";
import { useFeedback } from "./api";

export interface ChatViewProps {
  spaceId: number;
  sessionId: number;
  name: string;
  avatarUrl?: string | null;
  aiNoticeText?: string;
  initialTurns: ChatTurnRead[];
  readOnly?: boolean;
  usageSlot?: ReactNode;
  /** 말풍선 하나를 '입력'하는 데 걸리는 시간(ms). 테스트에서 줄일 수 있다. */
  typingDelay?: (text: string, index: number) => number;
}

/**
 * 사람이 메시지를 치는 듯한 간격 — 글자 수에 비례하되 0.7~2.6초 사이.
 * 첫 말풍선은 상대 메시지를 읽는 시간을 조금 더 준다.
 */
export function naturalTypingDelay(text: string, index: number): number {
  const typing = Math.min(2600, Math.max(700, 450 + text.length * 45));
  return index === 0 ? typing + 400 : typing;
}

/** 응답 중 '완성된' 말풍선 — 스트리밍 중에는 줄바꿈으로 끝난 줄까지만, 끝나면 전부 */
export function availableBubbles(content: string, streaming: boolean): string[] {
  if (!content) return [];
  if (!streaming) return splitBubbles(content);
  const lines = content.split("\n");
  lines.pop(); // 아직 쓰는 중인 마지막 줄
  return lines.map((l) => l.trim()).filter(Boolean).slice(0, 8);
}

/** 완성된 말풍선을 하나씩 간격을 두고 보여 준다. live 가 아니거나 즉시 표시면 전부 바로. */
function usePacedReveal(texts: string[], instant: boolean, delay: (t: string, i: number) => number) {
  const count = texts.length;
  const [shown, setShown] = useState(instant ? count : 0);
  const nextText = texts[shown] ?? "";
  useEffect(() => {
    if (instant) {
      setShown(count);
      return;
    }
    if (shown >= count) return;
    const t = setTimeout(() => setShown((n) => n + 1), delay(nextText, shown));
    return () => clearTimeout(t);
  }, [shown, count, nextText, instant, delay]);
  return Math.min(shown, count);
}

/** 입력 중 표시 — AI 임을 흐리지 않도록 '그분이 입력 중'이 아닌 중립 문구로 읽힌다 (CLAUDE.md 2.1) */
function TypingBubble() {
  return (
    <div
      role="status"
      aria-label="답장을 준비하는 중"
      className="inline-flex items-center gap-1.5 rounded-3xl rounded-tl-md bg-cream-100 px-4 py-3.5 shadow-sm"
    >
      {[0, 1, 2].map((i) => (
        <span
          key={i}
          aria-hidden
          className="h-2 w-2 animate-bounce rounded-full bg-warm-400"
          style={{ animationDelay: `${i * 160}ms`, animationDuration: "1.1s" }}
        />
      ))}
    </div>
  );
}

/** 끊어 보내기(줄바꿈)를 메신저처럼 말풍선 여러 개로. 너무 길면 한 말풍선으로 둔다. */
export function splitBubbles(content: string): string[] {
  const parts = content
    .split("\n")
    .map((l) => l.trim())
    .filter(Boolean);
  return parts.length > 1 && parts.length <= 8 ? parts : [content];
}

function Time({ iso, className }: { iso: string; className?: string }) {
  return (
    <time dateTime={iso} className={cn("shrink-0 text-xs text-warm-500", className)}>
      {formatTime(iso)}
    </time>
  );
}

function PersonaTurn({
  turn,
  name,
  avatarUrl,
  spaceId,
  onFeedback,
  typingDelay,
  onReveal,
}: {
  turn: LocalTurn;
  name: string;
  avatarUrl?: string | null;
  spaceId: number;
  onFeedback: (turnId: number, v: "like" | "awkward") => void;
  typingDelay: (text: string, index: number) => number;
  onReveal: () => void;
}) {
  const [showRefs, setShowRefs] = useState(false);
  const instant = !turn.live || turn.stopped || turn.filtered;
  const ready = availableBubbles(turn.content, turn.streaming);
  const shown = usePacedReveal(ready, instant, typingDelay);
  const bubbles = instant ? (turn.content ? splitBubbles(turn.content) : []) : ready.slice(0, shown);
  const typing = !instant && (turn.streaming || shown < ready.length);
  const done = !turn.streaming && !typing;
  const photo = turn.refPhotos[0];
  useEffect(() => {
    onReveal();
  }, [bubbles.length, typing, onReveal]);
  return (
    <div className="flex items-start gap-2.5">
      <Avatar src={avatarUrl} name={name} className="mt-0.5 h-11 w-11 text-base" />
      <div className="min-w-0 max-w-[82%] space-y-1.5">
        <p className="sr-only">{name}</p>
        {bubbles.map((b, i) => (
          <div key={i} className="flex items-end gap-2">
            <div className="whitespace-pre-wrap rounded-3xl rounded-tl-md bg-cream-100 px-4 py-2.5 text-warm-800 shadow-sm">{b}</div>
            {done && i === bubbles.length - 1 && !photo && <Time iso={turn.createdAt} />}
          </div>
        ))}
        {typing && <TypingBubble />}
        {turn.stopped && <p className="text-xs text-warm-500">여기서 멈췄어요</p>}
        {done && photo && (
          <div className="flex items-end gap-2">
            <MemoryPhotoCard spaceId={spaceId} eventId={photo.event_id} photoId={photo.photo_id} />
            <Time iso={turn.createdAt} />
          </div>
        )}
        {done && turn.refEventIds.length > 0 && (
          <>
            <button
              type="button"
              aria-expanded={showRefs}
              onClick={() => setShowRefs((v) => !v)}
              className="mx-auto mt-1 flex items-center gap-1.5 rounded-full border border-warm-300 bg-cream-50 px-4 py-1.5 text-sm text-warm-700 hover:bg-cream-100"
            >
              <BookOpen className="h-4 w-4" aria-hidden />
              출처 {showRefs ? "닫기" : "보기"}
              <ChevronRight className={cn("h-4 w-4 transition-transform", showRefs && "rotate-90")} aria-hidden />
            </button>
            {showRefs && (
              <div className="space-y-2" aria-label="이 답장이 참고한 추억">
                {turn.refEventIds.map((id) => (
                  <MemoryRefCard key={id} spaceId={spaceId} eventId={id} />
                ))}
              </div>
            )}
          </>
        )}
        {turn.role === "persona" && turn.turnId && done && (
          <div className="flex gap-1.5 pt-0.5 text-xs" role="group" aria-label="응답 평가">
            {(
              [
                ["like", "그 사람 같아요"],
                ["awkward", "어색해요"],
              ] as const
            ).map(([v, label]) => (
              <button
                key={v}
                type="button"
                aria-pressed={turn.feedback === v}
                onClick={() => onFeedback(turn.turnId!, v)}
                className={cn(
                  "rounded-full border px-2.5 py-0.5",
                  turn.feedback === v ? "border-sage-400 bg-sage-50 text-sage-700" : "border-cream-300 text-warm-500 hover:bg-cream-100",
                )}
              >
                {label}
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

export function ChatView({
  spaceId,
  sessionId,
  name,
  avatarUrl,
  aiNoticeText,
  initialTurns,
  readOnly,
  usageSlot,
  typingDelay = naturalTypingDelay,
}: ChatViewProps) {
  const [state, dispatch] = useReducer(chatReducer, initialChatState);
  const [input, setInput] = useState("");
  const abortRef = useRef<AbortController | null>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const qc = useQueryClient();
  const feedback = useFeedback();

  useEffect(() => {
    dispatch({ type: "load", turns: initialTurns });
  }, [initialTurns]);

  useEffect(() => {
    endRef.current?.scrollIntoView?.({ block: "end" });
  }, [state.turns]);

  useEffect(() => () => abortRef.current?.abort(), []);

  // 최신 Chrome 의 scrollIntoView 는 Promise 를 돌려준다 — effect 정리 함수로 새지 않게 값을 버린다
  const scrollToEnd = useCallback(() => {
    void endRef.current?.scrollIntoView?.({ block: "end" });
  }, []);
  const last = state.turns[state.turns.length - 1];
  // 보낸 직후 첫 글자가 오기 전까지도 입력 중 표시
  const waitingFirstToken = state.sending && last?.role === "user";

  async function send(e: FormEvent) {
    e.preventDefault();
    const content = input.trim();
    if (!content || state.sending) return;
    setInput("");
    dispatch({ type: "send", content, key: `u${Date.now()}` });
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    try {
      await streamSSE(`/chat/sessions/${sessionId}/messages`, {
        body: { content },
        signal: ctrl.signal,
        onMessage: (m) => {
          const ev = toStreamEvent(m.event, m.data);
          if (ev) dispatch({ type: "stream", ev });
        },
      });
      dispatch({ type: "finish" });
    } catch (err) {
      if (!ctrl.signal.aborted) dispatch({ type: "fail", message: errorMessage(err) });
    } finally {
      qc.invalidateQueries({ queryKey: ["me", "usage"] });
      // 중단한 응답은 서버에 저장되지 않으므로, 화면의 '멈춤' 말풍선을 유지하려고 다시 불러오지 않는다
      if (!ctrl.signal.aborted) qc.invalidateQueries({ queryKey: ["chat", sessionId, "turns"] });
    }
  }

  function stop() {
    abortRef.current?.abort();
    dispatch({ type: "stop" });
  }

  function giveFeedback(turnId: number, value: "like" | "awkward") {
    dispatch({ type: "feedback", turnId, value });
    feedback.mutate({ turnId, value });
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <AiBanner name={name} notice={aiNoticeText} />
      {usageSlot}
      <div className="min-h-0 flex-1 space-y-5 overflow-y-auto px-1 py-4" aria-live="polite" aria-label="대화 내용">
        {state.turns.length === 0 && (
          <p className="py-10 text-center font-hand text-2xl text-warm-500">하고 싶었던 이야기를 편하게 건네 보세요.</p>
        )}
        {state.turns.map((t) => {
          if (t.crisis) {
            return <CrisisCard key={t.key} message={t.crisis.message} resources={t.crisis.resources} />;
          }
          if (t.role === "user") {
            return (
              <div key={t.key} className="flex items-end justify-end gap-2">
                <Time iso={t.createdAt} />
                <div className="max-w-[78%] whitespace-pre-wrap rounded-3xl rounded-tr-md bg-sage-600 px-4 py-2.5 text-white shadow-sm">
                  {t.content}
                </div>
              </div>
            );
          }
          return (
            <PersonaTurn
              key={t.key}
              turn={t}
              name={name}
              avatarUrl={avatarUrl}
              spaceId={spaceId}
              onFeedback={giveFeedback}
              typingDelay={typingDelay}
              onReveal={scrollToEnd}
            />
          );
        })}
        {waitingFirstToken && (
          <div className="flex items-start gap-2.5">
            <Avatar src={avatarUrl} name={name} className="mt-0.5 h-11 w-11 text-base" />
            <TypingBubble />
          </div>
        )}
        {state.notices.map((n, i) => (
          <Alert key={i} tone="warning" title={n.kind === "counseling" ? "함께 이야기 나눌 곳이 있어요" : "잠시 쉬어 가요"}>
            <p>{n.message}</p>
            <button className="mt-2 text-sm underline" onClick={() => dispatch({ type: "dismissNotice", index: i })}>
              확인했어요
            </button>
          </Alert>
        ))}
        {state.error && <Alert tone="warning">{state.error}</Alert>}
        <div ref={endRef} />
      </div>
      {readOnly ? (
        <p className="rounded-2xl bg-cream-100 p-4 text-center text-warm-600">이 대화에는 더 이상 메시지를 보낼 수 없어요.</p>
      ) : (
        <div className="space-y-2.5 pb-2 pt-1">
          <form onSubmit={send} className="flex items-end gap-2.5">
            <label htmlFor="chat-input" className="sr-only">
              메시지
            </label>
            <textarea
              id="chat-input"
              value={input}
              maxLength={2000}
              rows={1}
              className="max-h-36 min-h-[3.25rem] flex-1 resize-none rounded-[1.75rem] border border-cream-300 bg-cream-50 px-5 py-3.5 text-warm-800 placeholder:text-warm-400 focus:border-rose-300 focus:outline-none focus:ring-2 focus:ring-rose-100"
              placeholder="더 이야기해보세요..."
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                  e.preventDefault();
                  e.currentTarget.form?.requestSubmit();
                }
              }}
            />
            <button
              type="submit"
              aria-label="보내기"
              disabled={state.sending || !input.trim()}
              className="flex h-[3.25rem] w-[3.25rem] shrink-0 items-center justify-center rounded-full bg-sage-500 text-white shadow-soft hover:bg-sage-600 disabled:opacity-50"
            >
              <SendHorizontal className="h-5 w-5" aria-hidden />
            </button>
          </form>
          {state.sending && (
            <button
              type="button"
              onClick={stop}
              className="flex h-12 w-full items-center justify-center gap-2.5 rounded-full bg-cream-200 font-medium text-warm-800 hover:bg-cream-300"
            >
              <Square className="h-4 w-4 fill-warm-800" aria-hidden />
              중단
            </button>
          )}
        </div>
      )}
    </div>
  );
}
