import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { Alert, Spinner } from "@/components/ui/feedback";
import { Dialog } from "@/components/ui/dialog";
import { Input, Label } from "@/components/ui/input";
import { useLogout, useMe } from "@/features/auth/api";
import { LLMSettingsPanel } from "@/features/settings/LLMSettingsPanel";
import { useDeleteAccount, useSettings, useUpdateSettings, useUsage } from "@/features/settings/api";
import { SpaceManageCard } from "@/features/space/SpaceManageCard";
import { useSpaces } from "@/features/space/api";
import { errorMessage } from "@/lib/api";
import { useUIStore } from "@/lib/authStore";

export function SettingsPage() {
  const { data: me } = useMe();
  const { data: settings, isLoading } = useSettings();
  const { data: usage } = useUsage();
  const { data: spaces } = useSpaces();
  const update = useUpdateSettings();
  const delAccount = useDeleteAccount();
  const logout = useLogout();
  const nav = useNavigate();
  const setFontScale = useUIStore((s) => s.setFontScale);
  const [form, setForm] = useState({ nickname: "", daily_limit_minutes: 30, anniversary_notifications: false, font_scale: 100 });
  const [saved, setSaved] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);

  useEffect(() => {
    if (settings) setForm(settings);
  }, [settings]);

  if (isLoading) return <Spinner />;

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">설정</h1>
      <Card>
        <CardTitle>나의 이용 설정</CardTitle>
        <form
          className="mt-4 grid gap-4 sm:grid-cols-2"
          onSubmit={async (e) => {
            e.preventDefault();
            await update.mutateAsync(form);
            setFontScale(form.font_scale);
            setSaved(true);
          }}
        >
          <div>
            <Label htmlFor="nickname">이름</Label>
            <Input id="nickname" value={form.nickname} onChange={(e) => setForm({ ...form, nickname: e.target.value })} />
          </div>
          <div>
            <Label htmlFor="limit">하루 대화 시간 (분)</Label>
            <Input
              id="limit"
              type="number"
              min={5}
              max={240}
              value={form.daily_limit_minutes}
              onChange={(e) => setForm({ ...form, daily_limit_minutes: Number(e.target.value) })}
            />
            {usage && (
              <p className="mt-1 text-sm text-warm-500">
                오늘 {Math.round(usage.chat_minutes)}분 이용했어요. 정한 시간을 넘기면 쉬어 가도록 알려 드려요.
              </p>
            )}
          </div>
          <div>
            <Label htmlFor="font">글자 크기 ({form.font_scale}%)</Label>
            <input
              id="font"
              type="range"
              min={80}
              max={160}
              step={10}
              className="w-full accent-rose-600"
              value={form.font_scale}
              onChange={(e) => setForm({ ...form, font_scale: Number(e.target.value) })}
            />
          </div>
          <label className="flex items-center gap-3 self-end">
            <input
              type="checkbox"
              className="h-5 w-5 accent-rose-600"
              checked={form.anniversary_notifications}
              onChange={(e) => setForm({ ...form, anniversary_notifications: e.target.checked })}
            />
            생일·기일·추억 기념일 알림 받기
          </label>
          <div className="sm:col-span-2">
            {update.error && <Alert tone="warning">{errorMessage(update.error)}</Alert>}
            {saved && !update.isPending && <Alert tone="info">저장했어요.</Alert>}
            <Button type="submit" className="mt-2" disabled={update.isPending}>
              저장
            </Button>
          </div>
        </form>
      </Card>

      {spaces && spaces.length > 0 && (
        <section aria-labelledby="manage" className="space-y-4">
          <h2 id="manage" className="text-xl font-semibold">
            메모리 공간 관리
          </h2>
          {spaces.map((s) => (
            <SpaceManageCard key={s.id} space={s} />
          ))}
        </section>
      )}

      {me?.is_admin && <LLMSettingsPanel />}

      <Card>
        <CardTitle>계정과 데이터 삭제</CardTitle>
        <p className="mt-1 text-warm-600">
          계정을 삭제하면 직접 만든 메모리 공간의 원본·분석 결과·대화 기록이 모두 파기됩니다 (백업 포함 30일 이내).
        </p>
        <Button variant="danger" className="mt-4" onClick={() => setConfirmDelete(true)}>
          계정 삭제
        </Button>
      </Card>
      <Dialog open={confirmDelete} onClose={() => setConfirmDelete(false)} title="계정을 삭제할까요?">
        <p>삭제한 계정과 자료는 되돌릴 수 없어요.</p>
        {delAccount.error && <Alert tone="warning" className="mt-3">{errorMessage(delAccount.error)}</Alert>}
        <div className="mt-4 flex justify-end gap-2">
          <Button variant="ghost" onClick={() => setConfirmDelete(false)}>
            취소
          </Button>
          <Button
            variant="danger"
            disabled={delAccount.isPending}
            onClick={async () => {
              await delAccount.mutateAsync();
              logout();
              nav("/", { replace: true });
            }}
          >
            삭제
          </Button>
        </div>
      </Dialog>
    </div>
  );
}
