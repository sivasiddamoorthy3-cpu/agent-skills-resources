import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { ChatMessage, Session } from "@/types";

interface SessionStore {
  currentSession: Session | null;
  sessionHistory: Session[];
  messages: ChatMessage[];
  setSession: (session: Session | null) => void;
  addMessage: (msg: ChatMessage) => void;
  clearMessages: () => void;
  switchSession: (session: Session) => void;
  removeFromHistory: (id: string) => void;
  updateHistorySession: (session: Session) => void;
}

export const useSessionStore = create<SessionStore>()(
  persist(
    (set, get) => ({
      currentSession: null,
      sessionHistory: [],
      messages: [],

      setSession: (session) => {
        const { currentSession, sessionHistory } = get();

        // If we had an active session and we're switching away, archive it to history
        if (currentSession && session?.id !== currentSession.id) {
          const exists = sessionHistory.some((s) => s.id === currentSession.id);
          if (!exists) {
            set({
              currentSession: session,
              sessionHistory: [currentSession, ...sessionHistory],
            });
            return;
          }
        }
        set({ currentSession: session });
      },

      addMessage: (msg) => set((s) => ({ messages: [...s.messages, msg] })),
      clearMessages: () => set({ messages: [] }),

      switchSession: (session) => {
        const { currentSession, sessionHistory } = get();
        // Save current to history if not already there
        let newHistory = [...sessionHistory];
        if (currentSession) {
          const idx = newHistory.findIndex((s) => s.id === currentSession.id);
          if (idx >= 0) {
            newHistory[idx] = currentSession;
          } else {
            newHistory = [currentSession, ...newHistory];
          }
        }
        // Remove target from history since it becomes current
        newHistory = newHistory.filter((s) => s.id !== session.id);
        set({
          currentSession: session,
          sessionHistory: newHistory,
          messages: [],
        });
      },

      removeFromHistory: (id) =>
        set((s) => ({
          sessionHistory: s.sessionHistory.filter((h) => h.id !== id),
        })),

      updateHistorySession: (session) =>
        set((s) => ({
          sessionHistory: s.sessionHistory.map((h) =>
            h.id === session.id ? session : h
          ),
        })),
    }),
    {
      name: "launchpad-session",
    }
  )
);

type UserRole = "new_hire" | "manager" | "admin";

interface AuthStore {
  email: string;
  role: UserRole;
  setEmail: (email: string) => void;
  setRole: (role: UserRole) => void;
}

export const useAuthStore = create<AuthStore>()(
  persist(
    (set) => ({
      email: "",
      role: "new_hire",
      setEmail: (email) => set({ email }),
      setRole: (role) => set({ role }),
    }),
    {
      name: "launchpad-auth",
    }
  )
);

// Real-Time Connection State (Feature 003)

interface RealtimeState {
  connectionStatus: 'connected' | 'reconnecting' | 'disconnected' | 'polling_fallback';
  lastSeq: number;
  missedEventCount: number;
  setConnectionStatus: (status: 'connected' | 'reconnecting' | 'disconnected' | 'polling_fallback') => void;
  setLastSeq: (seq: number) => void;
  setMissedEventCount: (count: number) => void;
}

export const useRealtimeStore = create<RealtimeState>((set) => ({
  connectionStatus: 'disconnected',
  lastSeq: 0,
  missedEventCount: 0,
  setConnectionStatus: (status) => set({ connectionStatus: status }),
  setLastSeq: (seq) => set({ lastSeq: seq }),
  setMissedEventCount: (count) => set({ missedEventCount: count }),
}));
