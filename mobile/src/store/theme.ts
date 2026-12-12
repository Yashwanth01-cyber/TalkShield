import { create } from "zustand";

import { getPreference, setPreference } from "../storage/platformStorage";

export type ThemeMode = "system" | "light" | "dark";
const THEME_KEY = "talkshield.settings.theme";

interface ThemeState {
  mode: ThemeMode;
  restore: () => Promise<void>;
  setMode: (mode: ThemeMode) => Promise<void>;
}

export const useThemeStore = create<ThemeState>((set) => ({
  mode: "system",
  restore: async () => {
    const saved = await getPreference(THEME_KEY);
    if (saved === "light" || saved === "dark" || saved === "system") set({ mode: saved });
  },
  setMode: async (mode) => {
    await setPreference(THEME_KEY, mode);
    set({ mode });
  },
}));
