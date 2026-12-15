import type { SpaceRead } from "./types";

/** 사용자가 정한 호칭을 우선 사용 (CLAUDE.md 12 UX 톤). */
export function displayName(space: Pick<SpaceRead, "deceased_name" | "deceased_nickname">): string {
  return space.deceased_nickname || space.deceased_name;
}

export function formatDate(iso: string | null | undefined, opts: Intl.DateTimeFormatOptions = {}): string {
  if (!iso) return "";
  const d = new Date(iso.length === 10 ? `${iso}T00:00:00` : iso);
  return d.toLocaleDateString("ko-KR", { year: "numeric", month: "long", day: "numeric", ...opts });
}

export function formatRange(start: string, end: string): string {
  const s = formatDate(start);
  const e = formatDate(end);
  return s === e ? s : `${s} ~ ${e}`;
}

export function formatBytes(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1024 ** 2) return `${(n / 1024).toFixed(1)} KB`;
  if (n < 1024 ** 3) return `${(n / 1024 ** 2).toFixed(1)} MB`;
  return `${(n / 1024 ** 3).toFixed(2)} GB`;
}

export const EVENT_TYPE_LABEL: Record<string, string> = {
  daily: "일상",
  outing: "나들이",
  trip: "여행",
  anniversary: "기념일",
};

export function aiNotice(name: string): string {
  return `이 대화는 ${name}님의 기록을 바탕으로 AI가 재구성한 것입니다`;
}

const SEASONS = ["겨울", "겨울", "봄", "봄", "봄", "여름", "여름", "여름", "가을", "가을", "가을", "겨울"] as const;

/** "2018년 여름" — 12월은 그해 겨울로 본다. */
export function seasonLabel(iso: string): string {
  const d = new Date(iso);
  return `${d.getFullYear()}년 ${SEASONS[d.getMonth()]}`;
}

/** "2020년 5월" */
export function yearMonthLabel(iso: string): string {
  const d = new Date(iso);
  return `${d.getFullYear()}년 ${d.getMonth() + 1}월`;
}

/** "오후 9:41" */
export function formatTime(iso: string): string {
  return new Date(iso).toLocaleTimeString("ko-KR", { hour: "numeric", minute: "2-digit" });
}

export interface Anniversary {
  /** "12월 10일 (수)" */
  label: string;
  daysLeft: number;
  isToday: boolean;
}

/** 다가오는 기일 (오늘이면 오늘). 2월 29일은 평년에 2월 28일로 본다. */
export function nextAnniversary(deathDate: string | null | undefined, today: Date = new Date()): Anniversary | null {
  if (!deathDate) return null;
  const [, m, d] = deathDate.split("-").map(Number);
  if (!m || !d) return null;
  const base = new Date(today.getFullYear(), today.getMonth(), today.getDate());
  const at = (y: number) => {
    const leapFix = m === 2 && d === 29 && new Date(y, 1, 29).getMonth() !== 1;
    return new Date(y, m - 1, leapFix ? 28 : d);
  };
  let next = at(base.getFullYear());
  if (next < base) next = at(base.getFullYear() + 1);
  const daysLeft = Math.round((next.getTime() - base.getTime()) / 86_400_000);
  const weekday = next.toLocaleDateString("ko-KR", { weekday: "short" });
  return { label: `${next.getMonth() + 1}월 ${next.getDate()}일 (${weekday})`, daysLeft, isToday: daysLeft === 0 };
}

/** 받침에 맞는 조사 — josa("엄마", "을/를") → "엄마를", josa("아버지", "이/가") → "아버지가" */
export function josa(word: string, pair: "을/를" | "이/가" | "은/는" | "과/와"): string {
  const [withFinal, withoutFinal] = pair.split("/");
  const last = word.charCodeAt(word.length - 1);
  if (last < 0xac00 || last > 0xd7a3) return `${word}${withoutFinal}`;
  return `${word}${(last - 0xac00) % 28 ? withFinal : withoutFinal}`;
}
