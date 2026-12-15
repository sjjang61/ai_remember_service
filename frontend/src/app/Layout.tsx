import { Link, NavLink, Navigate, Outlet, useLocation } from "react-router-dom";
import { HelpButton, type HelpPlacement } from "@/features/safety/HelpButton";
import { useLogout, useMe } from "@/features/auth/api";
import { useAuthStore, useUIStore } from "@/lib/authStore";

function FontSizeControl() {
  const scale = useUIStore((s) => s.fontScale);
  const set = useUIStore((s) => s.setFontScale);
  return (
    <div className="flex items-center gap-1" role="group" aria-label="글자 크기">
      <button
        className="rounded-full px-2 py-1 text-sm text-warm-600 hover:bg-cream-100"
        onClick={() => set(Math.max(80, scale - 10))}
        aria-label="글자 작게"
      >
        가-
      </button>
      <span className="w-10 text-center text-sm text-warm-500" aria-live="polite">
        {scale}%
      </span>
      <button
        className="rounded-full px-2 py-1 text-sm text-warm-600 hover:bg-cream-100"
        onClick={() => set(Math.min(160, scale + 10))}
        aria-label="글자 크게"
      >
        가+
      </button>
    </div>
  );
}

/** 공간 안(하단 탭)에서는 떠 있는 도움 버튼을 탭 위로, 대화 화면에서는 상단 버튼으로 대신한다 */
function helpPlacement(pathname: string): HelpPlacement {
  if (/^\/spaces\/\d+\/chat\/\d+/.test(pathname)) return "inline";
  if (/^\/spaces\/\d+/.test(pathname)) return "raised";
  return "default";
}

export function Layout() {
  const token = useAuthStore((s) => s.accessToken);
  const { pathname } = useLocation();
  const placement = helpPlacement(pathname);
  const { data: me } = useMe();
  const logout = useLogout();
  return (
    <div className="min-h-screen">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:bg-cream-50 focus:p-2">
        본문으로 건너뛰기
      </a>
      <header className="border-b border-white/60 bg-cream-50/70 backdrop-blur">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-3 px-4 py-3">
          <Link to={token ? "/spaces" : "/"} className="text-xl font-semibold text-rose-700 no-underline hover:no-underline">
            다시, 우리
          </Link>
          <nav className="flex flex-wrap items-center gap-3" aria-label="주 메뉴">
            <FontSizeControl />
            {token ? (
              <>
                <NavLink to="/spaces" className="text-warm-700">
                  메모리 공간
                </NavLink>
                <NavLink to="/settings" className="text-warm-700">
                  설정
                </NavLink>
                <span className="hidden text-sm text-warm-500 sm:inline">{me?.nickname}</span>
                <button className="text-warm-600 hover:underline" onClick={logout}>
                  로그아웃
                </button>
              </>
            ) : (
              <>
                <NavLink to="/login" className="text-warm-700">
                  로그인
                </NavLink>
                <NavLink to="/signup" className="text-warm-700">
                  시작하기
                </NavLink>
              </>
            )}
          </nav>
        </div>
      </header>
      <main id="main" className={`mx-auto max-w-5xl px-4 pt-6 ${placement === "inline" ? "pb-2" : "pb-24"}`}>
        <Outlet />
      </main>
      {/* 어떤 화면에서도 즉시 접근 가능한 "도움 받기" */}
      <HelpButton placement={placement} />
    </div>
  );
}

export function RequireAuth() {
  const token = useAuthStore((s) => s.accessToken);
  const loc = useLocation();
  if (!token) return <Navigate to="/login" replace state={{ from: loc.pathname }} />;
  return <Outlet />;
}
