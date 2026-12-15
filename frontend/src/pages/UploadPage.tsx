import { useRef, useState, type DragEvent } from "react";
import { Link, useOutletContext } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { Alert, Badge, Progress } from "@/components/ui/feedback";
import { useSpaceId } from "@/app/SpaceLayout";
import {
  UploadCancelledError,
  kindForFile,
  useAnalysis,
  useCancelUpload,
  useRetryUpload,
  useUploadFile,
  useUploads,
} from "@/features/upload/api";
import { errorMessage } from "@/lib/api";
import { formatBytes } from "@/lib/format";
import type { SpaceRead, UploadKind, UploadStatus } from "@/lib/types";

/** 분석이 시작되기 전이라 취소할 수 있는 상태 */
const CANCELLABLE: ReadonlySet<UploadStatus> = new Set(["pending", "failed"]);

const STATUS_LABEL: Record<UploadStatus, string> = {
  pending: "대기 중",
  processing: "분석 중",
  needs_mapping: "화자 선택 필요",
  done: "완료",
  failed: "실패",
};

function DropZone({
  label,
  hint,
  accept,
  multiple,
  onFiles,
}: {
  label: string;
  hint: string;
  accept: string;
  multiple?: boolean;
  onFiles: (files: File[]) => void;
}) {
  const ref = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const drop = (e: DragEvent) => {
    e.preventDefault();
    setOver(false);
    onFiles(Array.from(e.dataTransfer.files));
  };
  return (
    <div
      onDragOver={(e) => {
        e.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={drop}
      className={`rounded-2xl border-2 border-dashed p-6 text-center ${over ? "border-rose-400 bg-rose-50" : "border-warm-300 bg-cream-50"}`}
    >
      <p className="font-medium">{label}</p>
      <p className="mt-1 text-sm text-warm-500">{hint}</p>
      <Button variant="outline" className="mt-3" onClick={() => ref.current?.click()}>
        파일 고르기
      </Button>
      <input
        ref={ref}
        type="file"
        accept={accept}
        multiple={multiple}
        className="sr-only"
        aria-label={label}
        onChange={(e) => {
          onFiles(Array.from(e.target.files ?? []));
          e.target.value = "";
        }}
      />
    </div>
  );
}

export function UploadPage() {
  const sid = useSpaceId();
  const space = useOutletContext<SpaceRead>();
  const { data: uploads } = useUploads(sid);
  const { data: analysis } = useAnalysis(sid);
  const upload = useUploadFile(sid);
  const cancel = useCancelUpload(sid);
  const retry = useRetryUpload(sid);
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(0);

  if (space.status === "archived" || space.my_role === "viewer") {
    return <Alert tone="info">이 공간에는 자료를 올릴 수 없어요.</Alert>;
  }

  async function handle(files: File[], forced?: UploadKind) {
    setErrors([]);
    for (const file of files) {
      const kind = forced === "chat" ? "chat" : kindForFile(file);
      if (!kind || (forced === "chat" && kindForFile(file) !== "chat")) {
        setErrors((e) => [...e, `${file.name}: 지원하지 않는 형식이에요.`]);
        continue;
      }
      setBusy((b) => b + 1);
      try {
        await upload.mutateAsync({ file, kind });
      } catch (err) {
        if (err instanceof UploadCancelledError) continue;
        setErrors((e) => [...e, `${file.name}: ${errorMessage(err)}`]);
      } finally {
        setBusy((b) => b - 1);
      }
    }
  }

  return (
    <div className="space-y-6">
      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <CardTitle>대화 기록</CardTitle>
          <CardDescription>카카오톡 · 라인 · 문자(SMS Backup XML) · 일반 텍스트</CardDescription>
          <div className="mt-4">
            <DropZone
              label="대화 파일 올리기"
              hint=".txt, .csv, .xml"
              accept=".txt,.csv,.xml"
              multiple
              onFiles={(f) => handle(f, "chat")}
            />
          </div>
          <details className="mt-4 text-sm text-warm-600">
            <summary className="cursor-pointer font-medium text-warm-700">대화 내보내기 방법</summary>
            <ul className="mt-2 list-disc space-y-1 pl-5">
              <li>카카오톡(모바일): 채팅방 → 우측 상단 메뉴 → 설정 → 대화 내보내기 → 텍스트만 보내기</li>
              <li>카카오톡(PC): 채팅방 → 메뉴 → 대화 내용 → 대화 내보내기</li>
              <li>라인: 대화방 → 메뉴 → 설정 → 대화 내용 내보내기</li>
              <li>문자: 'SMS Backup &amp; Restore' 앱으로 XML 백업</li>
            </ul>
            <p className="mt-2">단체방이라도 그분과 나의 메시지만 사용하고, 다른 분들의 메시지는 제외돼요.</p>
          </details>
        </Card>
        <Card>
          <CardTitle>사진</CardTitle>
          <CardDescription>JPG · PNG · HEIC 여러 장, 또는 ZIP 묶음</CardDescription>
          <div className="mt-4">
            <DropZone
              label="사진 올리기"
              hint="촬영 날짜와 장소 정보로 추억을 묶어 드려요"
              accept=".jpg,.jpeg,.png,.heic,.heif,.webp,.zip"
              multiple
              onFiles={(f) => handle(f)}
            />
          </div>
        </Card>
      </div>
      {busy > 0 && <Alert tone="info">파일 {busy}개를 올리는 중이에요…</Alert>}
      {errors.length > 0 && (
        <Alert tone="warning" title="올리지 못한 파일">
          <ul className="list-disc pl-5">
            {errors.map((e) => (
              <li key={e}>{e}</li>
            ))}
          </ul>
        </Alert>
      )}
      {analysis && analysis.needs_mapping.length > 0 && (
        <Alert tone="info" title="누가 그분인지 알려 주세요">
          대화 파일에서 이름을 찾았어요.{" "}
          <Link to={`/spaces/${sid}/participants?upload_id=${analysis.needs_mapping[0]}`}>
            화자 선택하러 가기
          </Link>
        </Alert>
      )}
      {analysis && (
        <p className="text-warm-600">
          지금까지 메시지 {analysis.message_count.toLocaleString()}개, 사진{" "}
          {analysis.photo_count.toLocaleString()}장, 추억 {analysis.event_count.toLocaleString()}개를
          정리했어요.
          {analysis.persona_ready && (
            <>
              {" "}
              <Link to={`/spaces/${sid}/persona`}>말투 분석 결과 보기</Link>
            </>
          )}
        </p>
      )}
      <section aria-labelledby="upload-list">
        <h2 id="upload-list" className="mb-3 text-lg font-semibold">
          올린 자료
        </h2>
        <ul className="space-y-2">
          {uploads?.map((u) => (
            <li key={u.id} className="rounded-2xl border border-cream-200 bg-cream-50 p-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-medium">{u.original_filename}</span>
                <span className="flex items-center gap-2 text-sm text-warm-500">
                  {formatBytes(u.size_bytes)}
                  <Badge className={u.status === "failed" ? "bg-care-50 text-care-700" : undefined}>
                    {STATUS_LABEL[u.status]}
                  </Badge>
                  {u.status === "failed" && (
                    <Button
                      variant="ghost"
                      size="sm"
                      disabled={retry.isPending && retry.variables === u.id}
                      aria-label={`${u.original_filename} 다시 시도`}
                      onClick={() =>
                        retry.mutate(u.id, {
                          onError: (err) =>
                            setErrors((e) => [...e, `${u.original_filename}: ${errorMessage(err)}`]),
                        })
                      }
                    >
                      다시 시도
                    </Button>
                  )}
                  {CANCELLABLE.has(u.status) && (
                    <Button
                      variant="ghost"
                      size="sm"
                      disabled={cancel.isPending && cancel.variables === u.id}
                      aria-label={`${u.original_filename} 올리기 취소`}
                      onClick={() =>
                        cancel.mutate(u.id, {
                          onError: (err) =>
                            setErrors((e) => [...e, `${u.original_filename}: ${errorMessage(err)}`]),
                        })
                      }
                    >
                      취소
                    </Button>
                  )}
                </span>
              </div>
              {(u.status === "processing" || u.status === "pending") && (
                <div className="mt-2">
                  <Progress value={u.progress} label={`${u.original_filename} 분석 진행률`} />
                </div>
              )}
              {u.status === "needs_mapping" && (
                <Link
                  className="mt-1 inline-block text-sm"
                  to={`/spaces/${sid}/participants?upload_id=${u.id}`}
                >
                  화자 선택하기
                </Link>
              )}
              {u.error_message && <p className="mt-1 text-sm text-care-700">{u.error_message}</p>}
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
