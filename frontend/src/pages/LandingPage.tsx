import { Link } from "react-router-dom";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { useAuthStore } from "@/lib/authStore";

const PRINCIPLES = [
  {
    title: "AI임을 숨기지 않아요",
    body: "모든 대화 화면에 'AI가 기록을 바탕으로 재구성한 대화'임을 늘 표시합니다. 기록에 없는 이야기는 지어내지 않아요.",
  },
  {
    title: "당신의 안전이 먼저예요",
    body: "힘든 마음이 느껴지면 대화를 멈추고 109(자살예방상담), 1577-0199(정신건강위기상담) 등 도움을 바로 연결해 드려요.",
  },
  {
    title: "건강한 애도를 돕습니다",
    body: "하루 이용 시간을 스스로 정하고, 충분히 이야기한 뒤에는 편지를 남기며 작별할 수 있어요.",
  },
  {
    title: "데이터는 언제든 지울 수 있어요",
    body: "올린 자료와 분석 결과, 대화 기록을 언제든 완전히 삭제할 수 있습니다. 원본은 AI 학습에 쓰이지 않아요.",
  },
];

export function LandingPage() {
  const token = useAuthStore((s) => s.accessToken);
  return (
    <div className="space-y-12">
      <section className="py-8 text-center">
        <h1 className="text-3xl font-semibold leading-snug sm:text-4xl">
          함께 나눈 말과 사진으로
          <br />
          다시, 우리의 이야기를 꺼내 봅니다
        </h1>
        <p className="mx-auto mt-4 max-w-2xl text-lg text-warm-600">
          떠나신 분과 주고받은 대화 기록과 사진을 바탕으로, 함께한 추억을 시간과 장소로 되짚고 그분의 말투로 하고 싶었던
          이야기를 건넬 수 있도록 돕습니다.
        </p>
        <div className="mt-8 flex justify-center gap-3">
          <Link
            to={token ? "/spaces" : "/signup"}
            className="rounded-full bg-rose-600 px-6 py-3 text-lg font-medium text-white no-underline shadow-soft hover:bg-rose-700 hover:no-underline"
          >
            시작하기
          </Link>
          {!token && (
            <Link to="/login" className="rounded-full border border-rose-200 bg-cream-50 px-6 py-3 text-lg text-warm-800 no-underline hover:bg-rose-50 hover:no-underline">
              로그인
            </Link>
          )}
        </div>
      </section>
      <section aria-labelledby="principles">
        <h2 id="principles" className="mb-4 text-xl font-semibold">
          우리가 지키는 약속
        </h2>
        <div className="grid gap-4 sm:grid-cols-2">
          {PRINCIPLES.map((p) => (
            <Card key={p.title}>
              <CardTitle>{p.title}</CardTitle>
              <CardDescription>{p.body}</CardDescription>
            </Card>
          ))}
        </div>
        <p className="mt-6 text-sm text-warm-500">
          이 서비스는 의학적·심리치료적 진단을 제공하지 않으며, 떠나신 분의 이름으로 다른 사람과 대화하거나 외부로
          메시지를 보내지 않습니다.
        </p>
      </section>
    </div>
  );
}
