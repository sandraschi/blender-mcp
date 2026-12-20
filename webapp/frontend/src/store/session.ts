import { useEffect } from "react";
import { create } from "zustand";
import { ApiError, type SessionStatus, sessionApi } from "../api/projects";

interface SessionState {
  status: SessionStatus | null;
  error: string | null;
  busy: boolean;
  refresh: () => Promise<void>;
  start: () => Promise<void>;
  stop: () => Promise<void>;
  set: (s: SessionStatus) => void;
}

const message = (e: unknown) => (e instanceof Error ? e.message : String(e));

export const useBlenderSession = create<SessionState>((set, get) => ({
  status: null,
  error: null,
  busy: false,
  set: (s) => set({ status: s, error: null }),
  refresh: async () => {
    try {
      set({ status: await sessionApi.status(), error: null });
    } catch (e) {
      set({ error: message(e) });
    }
  },
  start: async () => {
    set({ busy: true, error: null });
    try {
      set({ status: await sessionApi.start() });
    } catch (e) {
      set({ error: message(e) });
    } finally {
      set({ busy: false });
    }
    void get().refresh();
  },
  stop: async () => {
    set({ busy: true, error: null });
    try {
      set({ status: await sessionApi.stop() });
    } catch (e) {
      set({ error: e instanceof ApiError ? e.message : message(e) });
    } finally {
      set({ busy: false });
    }
  },
}));

/** Poll the live session: every 4 s while starting, every 10 s otherwise. */
export function useSessionPolling() {
  const refresh = useBlenderSession((s) => s.refresh);
  const starting = useBlenderSession((s) => s.status?.starting ?? false);
  useEffect(() => {
    void refresh();
    const id = setInterval(() => void refresh(), starting ? 4000 : 10000);
    return () => clearInterval(id);
  }, [refresh, starting]);
}
