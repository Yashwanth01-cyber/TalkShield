import { create } from "zustand";

import { api, onUnauthorized, TOKEN_KEY } from "../services/api";
import { clearAuthToken, getAuthToken, setAuthToken } from "../storage/platformStorage";
import type { User } from "../types/api";

interface AuthState {
  token: string | null;
  user: User | null;
  hydrated: boolean;
  restoring: boolean;
  restore: () => Promise<void>;
  setSession: (token: string, user?: User | null) => Promise<void>;
  clearSession: () => Promise<void>;
  refreshUser: () => Promise<User>;
}

export const useAuthStore = create<AuthState>((set, get) => ({
  token: null,
  user: null,
  hydrated: false,
  restoring: false,
  restore: async () => {
    if (get().restoring) return;
    set({ restoring: true });
    try {
      const token = await getAuthToken(TOKEN_KEY);
      if (!token) {
        set({ token: null, user: null, hydrated: true, restoring: false });
        return;
      }
      set({ token });
      try {
        const user = await api.profile();
        set({ token, user, hydrated: true, restoring: false });
      } catch {
        await clearAuthToken(TOKEN_KEY);
        set({ token: null, user: null, hydrated: true, restoring: false });
      }
    } catch {
      set({ token: null, user: null, hydrated: true, restoring: false });
    }
  },
  setSession: async (token, user = null) => {
    await setAuthToken(TOKEN_KEY, token);
    set({ token, user, hydrated: true });
  },
  clearSession: async () => {
    await clearAuthToken(TOKEN_KEY);
    set({ token: null, user: null, hydrated: true });
  },
  refreshUser: async () => {
    const user = await api.profile();
    set({ user });
    return user;
  },
}));

onUnauthorized(() => {
  void useAuthStore.getState().clearSession();
});
