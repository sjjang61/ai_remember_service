import type { CrisisResource } from "@/lib/types";

export const DEFAULT_RESOURCES: CrisisResource[] = [
  { name: "자살예방상담전화", phone: "109", hours: "24시간" },
  { name: "정신건강위기상담전화", phone: "1577-0199", hours: "24시간" },
  { name: "응급 상황", phone: "119", hours: "24시간" },
];

export const DEFAULT_CRISIS_MESSAGE =
  "지금 많이 힘드신 것 같아요. 지금 바로 이야기를 들어줄 수 있는 분과 연결되시면 좋겠어요. 당신의 안전이 가장 중요합니다.";

/** 위기 안내 카드 (CLAUDE.md 2.4). 페르소나 응답 대신 표시된다. */
export function CrisisCard({
  message = DEFAULT_CRISIS_MESSAGE,
  resources = DEFAULT_RESOURCES,
}: {
  message?: string;
  resources?: CrisisResource[];
}) {
  const list = resources.length ? resources : DEFAULT_RESOURCES;
  return (
    <section
      role="alert"
      aria-labelledby="crisis-title"
      className="rounded-2xl border-2 border-care-600/40 bg-care-50 p-5 text-warm-800"
    >
      <h2 id="crisis-title" className="text-lg font-semibold text-care-700">
        지금 도움을 받을 수 있어요
      </h2>
      <p className="mt-2">{message}</p>
      <ul className="mt-4 space-y-2">
        {list.map((r) => (
          <li key={r.phone}>
            <a
              href={`tel:${r.phone.replace(/-/g, "")}`}
              className="flex items-center justify-between rounded-2xl bg-cream-50 px-4 py-3 text-warm-800 no-underline shadow-sm hover:bg-cream-100"
            >
              <span>
                <span className="font-medium">{r.name}</span>
                <span className="ml-2 text-sm text-warm-500">{r.hours}</span>
              </span>
              <span className="text-xl font-bold text-care-700">{r.phone}</span>
            </a>
          </li>
        ))}
      </ul>
    </section>
  );
}
