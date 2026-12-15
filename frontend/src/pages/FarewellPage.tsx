import { useState } from "react";
import { useOutletContext } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { Alert } from "@/components/ui/feedback";
import { Label, Textarea } from "@/components/ui/input";
import { useSpaceId } from "@/app/SpaceLayout";
import { useFarewellLetters, useSaveFarewell } from "@/features/space/api";
import { errorMessage } from "@/lib/api";
import { displayName, formatDate } from "@/lib/format";
import type { SpaceRead } from "@/lib/types";

function printLetter(name: string, content: string, date: string) {
  // 브라우저 인쇄 → "PDF로 저장" 으로 내보내기
  const w = window.open("", "_blank", "noopener=no");
  if (!w) return;
  const esc = (s: string) => s.replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" })[c]!);
  w.document.write(
    `<html lang="ko"><head><meta charset="utf-8"><title>${esc(name)}님께</title>
    <style>body{font-family:serif;max-width:640px;margin:48px auto;line-height:1.9;color:#2F2A25}h1{font-weight:500}</style>
    </head><body><h1>${esc(name)}님께</h1><p style="white-space:pre-wrap">${esc(content)}</p>
    <p style="color:#857C72">${esc(date)}</p></body></html>`,
  );
  w.document.close();
  w.print();
}

export function FarewellPage() {
  const sid = useSpaceId();
  const space = useOutletContext<SpaceRead>();
  const { data: letters } = useFarewellLetters(sid);
  const save = useSaveFarewell(sid);
  const [content, setContent] = useState("");
  const [archive, setArchive] = useState(false);
  const name = displayName(space);
  const archived = space.status === "archived";
  const canWrite = space.my_role !== "viewer" && !archived;

  return (
    <div className="space-y-6">
      {archived && (
        <Alert tone="info" title="추모 보관된 공간이에요">
          추억과 편지는 그대로 볼 수 있고, 새 자료나 대화는 더하지 않아요.
        </Alert>
      )}
      {canWrite && (
        <Card>
          <CardTitle>{name}님께 쓰는 편지</CardTitle>
          <p className="mt-1 text-warm-600">하고 싶었던 말, 고마웠던 일, 앞으로의 다짐을 천천히 적어 보세요.</p>
          <div className="mt-4">
            <Label htmlFor="letter" className="sr-only">
              편지 내용
            </Label>
            <Textarea id="letter" rows={12} value={content} maxLength={20000} onChange={(e) => setContent(e.target.value)} />
          </div>
          {space.my_role === "owner" && (
            <label className="mt-4 flex items-start gap-3 rounded-2xl border border-cream-200 p-3">
              <input type="checkbox" className="mt-1 h-5 w-5 accent-rose-600" checked={archive} onChange={(e) => setArchive(e.target.checked)} />
              <span>
                편지를 남기고 이 공간을 <strong>추모 보관</strong>으로 전환할게요.
                <span className="block text-sm text-warm-500">보관 후에는 읽기 전용이 되며, 대화는 더 이상 이어지지 않아요.</span>
              </span>
            </label>
          )}
          {save.error && (
            <Alert tone="warning" className="mt-3">
              {errorMessage(save.error)}
            </Alert>
          )}
          <Button
            className="mt-4"
            disabled={!content.trim() || save.isPending}
            onClick={async () => {
              await save.mutateAsync({ content, archive_space: archive });
              setContent("");
            }}
          >
            편지 남기기
          </Button>
        </Card>
      )}
      <section aria-labelledby="letters">
        <h2 id="letters" className="mb-2 text-lg font-semibold">
          남긴 편지
        </h2>
        {letters?.length === 0 && <p className="text-warm-500">아직 남긴 편지가 없어요.</p>}
        <ul className="space-y-3">
          {letters?.map((l) => (
            <li key={l.id}>
              <Card>
                <p className="text-sm text-warm-500">{formatDate(l.created_at)}</p>
                <p className="mt-2 whitespace-pre-wrap">{l.content}</p>
                <Button variant="ghost" size="sm" className="mt-2" onClick={() => printLetter(name, l.content, formatDate(l.created_at))}>
                  PDF로 저장 / 인쇄
                </Button>
              </Card>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
