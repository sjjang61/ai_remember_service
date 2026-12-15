import { Link } from "react-router-dom";
import { Alert, EmptyState, Spinner } from "@/components/ui/feedback";
import { useSpaceId } from "@/app/SpaceLayout";
import { useMemories } from "@/features/memory/api";
import { MemoryTabs } from "@/features/memory/MemoryTabs";
import { errorMessage } from "@/lib/api";
import { seasonLabel } from "@/lib/format";

/** 사진에서 기억 찾기 — 추억 이벤트 대표 사진 그리드 (최근 순) */
export function PhotosPage() {
  const sid = useSpaceId();
  const { data, isLoading, error } = useMemories(sid);
  const events = (data ?? []).filter((e) => e.cover_thumb_url).reverse();
  return (
    <div>
      <MemoryTabs spaceId={sid} />
      <h1 className="mb-1 text-2xl font-semibold">사진에서 기억 찾기</h1>
      <p className="mb-5 text-warm-600">사진을 누르면 그날의 장소와 대화를 함께 볼 수 있어요.</p>
      {isLoading && <Spinner />}
      {error && <Alert tone="warning">{errorMessage(error)}</Alert>}
      {data && events.length === 0 && (
        <EmptyState title="아직 사진으로 묶인 추억이 없어요">사진을 올리면 날짜와 장소별로 추억을 묶어 드려요.</EmptyState>
      )}
      <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        {events.map((e) => (
          <li key={e.id}>
            <Link
              to={`/spaces/${sid}/memories/${e.id}`}
              className="group block overflow-hidden rounded-3xl bg-cream-50 text-warm-800 no-underline shadow-soft hover:no-underline"
            >
              <img src={e.cover_thumb_url!} alt="" className="aspect-square w-full object-cover transition-transform group-hover:scale-[1.02]" />
              <div className="px-3 py-2">
                <p className="truncate text-sm font-medium">{e.title}</p>
                <p className="text-xs text-warm-500">
                  {seasonLabel(e.start_at)} · {e.photo_count}장
                </p>
              </div>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
