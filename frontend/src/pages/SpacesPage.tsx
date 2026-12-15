import { Link } from "react-router-dom";
import { Card } from "@/components/ui/card";
import { Alert, Badge, EmptyState, Spinner } from "@/components/ui/feedback";
import { useSpaces } from "@/features/space/api";
import { errorMessage } from "@/lib/api";
import { displayName, formatDate } from "@/lib/format";

export function SpacesPage() {
  const { data, isLoading, error } = useSpaces();
  return (
    <div>
      <div className="mb-6 flex items-center justify-between">
        <h1 className="text-2xl font-semibold">메모리 공간</h1>
        <Link to="/spaces/new" className="rounded-full bg-rose-600 px-4 py-2 font-medium text-white no-underline shadow-soft hover:bg-rose-700 hover:no-underline">
          새 공간 만들기
        </Link>
      </div>
      {isLoading && <Spinner />}
      {error && <Alert tone="warning">{errorMessage(error)}</Alert>}
      {data && data.length === 0 && (
        <EmptyState title="아직 만든 공간이 없어요">
          그리운 분을 위한 공간을 만들고, 함께 나눈 대화와 사진을 천천히 모아 보세요.
        </EmptyState>
      )}
      <ul className="grid gap-4 sm:grid-cols-2">
        {data?.map((s) => (
          <li key={s.id}>
            <Link to={`/spaces/${s.id}`} className="block text-warm-800 no-underline">
              <Card className="flex items-center gap-4 hover:border-rose-100">
                {s.profile_image_url ? (
                  <img src={s.profile_image_url} alt="" className="h-16 w-16 rounded-full object-cover" />
                ) : (
                  <div className="flex h-16 w-16 items-center justify-center rounded-full bg-cream-200 text-2xl text-warm-500" aria-hidden>
                    {displayName(s).slice(0, 1)}
                  </div>
                )}
                <div className="min-w-0">
                  <p className="text-lg font-semibold">{displayName(s)}</p>
                  <p className="text-warm-600">{s.relation}</p>
                  {(s.birth_date || s.death_date) && (
                    <p className="text-sm text-warm-500">
                      {formatDate(s.birth_date)} ~ {formatDate(s.death_date)}
                    </p>
                  )}
                  <div className="mt-1 flex gap-2">
                    {s.status === "archived" && <Badge>추모 보관</Badge>}
                    {s.my_role !== "owner" && <Badge className="bg-cream-200 text-warm-600">공동 관리</Badge>}
                  </div>
                </div>
              </Card>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
