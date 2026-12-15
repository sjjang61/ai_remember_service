import { create } from "zustand";
import { persist } from "zustand/middleware";

interface AuthState {
  accessToken: string | null;
  refreshToken: string | null;
  setTokens: (access: string, refresh: string) => void;
  logout: () => void;
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set) => ({
      accessToken: null,
      refreshToken: null,
      setTokens: (accessToken, refreshToken) => set({ accessToken, refreshToken }),
      logout: () => set({ accessToken: null, refreshToken: null }),
    }),
    { name: "dasi-uri-auth" },
  ),
);

interface UIState {
  fontScale: number;
  helpOpen: boolean;
  setFontScale: (v: number) => void;
  setHelpOpen: (v: boolean) => void;
}

export const useUIStore = create<UIState>()(
  persist(
    (set) => ({
      fontScale: 100,
      helpOpen: false,
      setFontScale: (fontScale) => set({ fontScale }),
      setHelpOpen: (helpOpen) => set({ helpOpen }),
    }),
    { name: "dasi-uri-ui", partialize: (s) => ({ fontScale: s.fontScale }) },
  ),
);
