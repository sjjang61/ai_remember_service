import { useState } from "react";
import { useNavigate, useOutletContext, useParams } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { Alert, Badge, Spinner } from "@/components/ui/feedback";
import { Dialog } from "@/components/ui/dialog";
import { Input, Label, Select, Textarea } from "@/components/ui/input";
import { useSpaceId } from "@/app/SpaceLayout";
import { useStartChat } from "@/features/chat/api";
import { useMemoryEvent, usePersons, useSavePersons, useUpdateMemoryEvent } from "@/features/memory/api";
import { errorMessage } from "@/lib/api";
import { EVENT_TYPE_LABEL, displayName, formatRange } from "@/lib/format";
import type { EventType, MemoryEventDetail, PhotoRead, SpaceRead } from "@/lib/types";

function EditDialog({ sid, event, onClose }: { sid: number; event: MemoryEventDetail; onClose: () => void }) {
  const update = useUpdateMemoryEvent(sid, event.id);
  const { data: persons } = usePersons(sid);
  const savePersons = useSavePersons(sid);
  const [title, setTitle] = useState(event.title);
  const [summary, setSummary] = useState(event.summary ?? "");
  const [type, setType] = useState<EventType>(event.event_type);
  const [placeName, setPlaceName] = useState(event.place?.place_name ?? "");
  const [companions, setCompanions] = useState<number[]>(event.companions.map((c) => c.id));
  const [newPerson, setNewPerson] = useState("");

  return (
    <Dialog open onClose={onClose} title="추억 고치기">
      <div className="space-y-3">
        <div>
          <Label htmlFor="ev-title">제목</Label>
          <Input id="ev-title" value={title} onChange={(e) => setTitle(e.target.value)} />
        </div>
        <div>
          <Label htmlFor="ev-summary">한 줄 이야기</Label>
          <Textarea id="ev-summary" value={summary} onChange={(e) => setSummary(e.target.value)} />
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <Label htmlFor="ev-type">종류</Label>
            <Select id="ev-type" value={type} onChange={(e) => setType(e.target.value as EventType)}>
              {Object.entries(EVENT_TYPE_LABEL).map(([v, l]) => (
                <option key={v} value={v}>
                  {l}
                </option>
              ))}
            </Select>
          </div>
          <div>
            <Label htmlFor="ev-place">장소 이름</Label>
            <Input id="ev-place" value={placeName} onChange={(e) => setPlaceName(e.target.value)} />
          </div>
        </div>
        <fieldset>
          <legend className="mb-1 font-medium text-warm-700">함께한 사람</legend>
          <div className="flex flex-wrap gap-2">
            {persons?.map((p) => (
              <label key={p.id} className="flex items-center gap-1.5 rounded-2xl border border-warm-300 px-3 py-1">
                <input
                  type="checkbox"
                  className="accent-rose-600"
                  checked={companions.includes(p.id)}
                  onChange={(e) =>
                    setCompanions((c) => (e.target.checked ? [...c, p.id] : c.filter((x) => x !== p.id)))
                  }
                />
                {p.display_name}
              </label>
            ))}
          </div>
          <div className="mt-2 flex gap-2">
            <Input
              aria-label="새 사람 이름"
              placeholder="새 사람 추가 (예: 이모)"
              value={newPerson}
              onChange={(e) => setNewPerson(e.target.value)}
            />
            <Button
              variant="outline"
              disabled={!newPerson.trim()}
              onClick={async () => {
                const before = new Set((persons ?? []).map((p) => p.id));
                const next = await savePersons.mutateAsync({
                  persons: [
                    ...(persons ?? []).map((p) => ({ id: p.id, display_name: p.display_name, relation: p.relation })),
                    { display_name: newPerson.trim() },
                  ],
                });
                const added = next.find((p) => !before.has(p.id));
                if (added) setCompanions((c) => [...c, added.id]);
                setNewPerson("");
              }}
            >
              추가
            </Button>
          </div>
        </fieldset>
        {update.error && <Alert tone="warning">{errorMessage(update.error)}</Alert>}
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="ghost" onClick={onClose}>
            취소
          </Button>
          <Button
            disabled={update.isPending}
            onClick={async () => {
              await update.mutateAsync({
                title,
                summary: summary || null,
                event_type: type,
                place_name: placeName || null,
                companion_person_ids: companions,
              });
              onClose();
            }}
          >
            저장
          </Button>
        </div>
      </div>
    </Dialog>
  );
}

export function EventDetailPage() {
  const sid = useSpaceId();
  const space = useOutletContext<SpaceRead>();
  const eventId = Number(useParams().eventId);
  const { data, isLoading, error } = useMemoryEvent(sid, eventId);
  const startChat = useStartChat(sid);
  const nav = useNavigate();
  const [editing, setEditing] = useState(false);
  const [viewing, setViewing] = useState<PhotoRead | null>(null);
  const name = displayName(space);
  const canChat = space.my_role !== "viewer" && space.status !== "archived";

  if (isLoading) return <Spinner />;
  if (error || !data) return <Alert tone="warning">{errorMessage(error)}</Alert>;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-2xl font-semibold">{data.title}</h2>
          <p className="text-warm-600">
            {formatRange(data.start_at, data.end_at)}
            {data.place && ` · ${data.place.label}`}
          </p>
          <div className="mt-1 flex gap-2">
            <Badge>{EVENT_TYPE_LABEL[data.event_type] ?? data.event_type}</Badge>
            {data.is_user_edited && <Badge className="bg-cream-200 text-warm-600">직접 고침</Badge>}
          </div>
          {data.summary && <p className="mt-3 text-warm-700">{data.summary}</p>}
        </div>
        <div className="flex gap-2">
          {canChat && (
            <Button
              disabled={startChat.isPending}
              onClick={async () => {
                const s = await startChat.mutateAsync({ mode: "recall", event_id: data.id });
                nav(`/spaces/${sid}/chat/${s.id}`);
              }}
            >
              이 날 이야기하기
            </Button>
          )}
          {space.my_role !== "viewer" && space.status !== "archived" && (
            <Button variant="outline" onClick={() => setEditing(true)}>
              고치기
            </Button>
          )}
        </div>
      </div>
      {startChat.error && <Alert tone="warning">{errorMessage(startChat.error)}</Alert>}

      {data.companions.length > 0 && (
        <p className="text-warm-700">
          함께한 사람: {data.companions.map((c) => c.display_name).join(", ")}
        </p>
      )}

      <section aria-labelledby="photos">
        <h3 id="photos" className="mb-2 text-lg font-semibold">
          사진 {data.photos.length}장
        </h3>
        <ul className="grid grid-cols-3 gap-2 sm:grid-cols-4 md:grid-cols-6">
          {data.photos.map((p, i) => (
            <li key={p.id}>
              <button className="block w-full" onClick={() => setViewing(p)} aria-label={`사진 ${i + 1} 크게 보기`}>
                <img src={p.thumb_url ?? p.url} alt="" loading="lazy" className="aspect-square w-full rounded-2xl object-cover" />
              </button>
            </li>
          ))}
        </ul>
      </section>

      {data.messages.length > 0 && (
        <Card>
          <CardTitle>그날의 대화</CardTitle>
          <ul className="mt-3 space-y-2">
            {data.messages.map((m, i) => (
              <li key={i} className={m.speaker_role === "user" ? "text-right" : ""}>
                <span
                  className={`inline-block max-w-[85%] whitespace-pre-wrap rounded-2xl px-3 py-2 text-left ${m.speaker_role === "user" ? "bg-sage-50" : "bg-cream-100"}`}
                >
                  <span className="block text-xs text-warm-500">
                    {m.speaker_role === "user" ? "나" : name} ·{" "}
                    {new Date(m.sent_at).toLocaleTimeString("ko-KR", { hour: "numeric", minute: "2-digit" })}
                  </span>
                  {m.content_type === "text" ? m.content : <em className="text-warm-500">({m.content_type === "photo" ? "사진" : "이모티콘"})</em>}
                </span>
              </li>
            ))}
          </ul>
        </Card>
      )}

      {editing && <EditDialog sid={sid} event={data} onClose={() => setEditing(false)} />}
      <Dialog open={!!viewing} onClose={() => setViewing(null)} title="사진">
        {viewing && <img src={viewing.url} alt="" className="max-h-[70vh] w-full rounded-2xl object-contain" />}
      </Dialog>
    </div>
  );
}
