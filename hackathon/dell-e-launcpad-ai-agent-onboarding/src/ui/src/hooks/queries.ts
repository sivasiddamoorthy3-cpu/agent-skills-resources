import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type {
  CreateSessionRequest,
  EntitlementCreateRequest,
} from "@/types";

// --- Sessions ---
export function useSession(id: string | undefined) {
  return useQuery({
    queryKey: ["session", id],
    queryFn: () => api.getSession(id!),
    enabled: !!id,
    refetchInterval: 5000,
  });
}

export function useSessions() {
  return useQuery({
    queryKey: ["sessions"],
    queryFn: () => api.listSessions({ limit: 50 }),
    refetchInterval: 10000,
  });
}

export function useCreateSession() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: CreateSessionRequest) => api.createSession(data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["session"] });
      qc.invalidateQueries({ queryKey: ["sessions"] });
    },
  });
}

export function useChat(sessionId: string | undefined) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ message, history }: { message: string; history?: import("@/types").ChatMessage[] }) =>
      api.chat(sessionId!, message, history),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["session", sessionId] }),
  });
}

export function useRunOnboarding(sessionId: string | undefined) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (managerEmail: string) => api.runOnboarding(sessionId!, managerEmail),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["session", sessionId] }),
  });
}

// --- Checklist ---
export function useChecklist(sessionId: string | undefined) {
  return useQuery({
    queryKey: ["checklist", sessionId],
    queryFn: () => api.getChecklist(sessionId!),
    enabled: !!sessionId,
    refetchInterval: 10000,
  });
}

export function useCompleteChecklistItem(sessionId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ itemId, verifiedBy, notes }: { itemId: number; verifiedBy: string; notes?: string }) =>
      api.completeChecklistItem(sessionId, itemId, verifiedBy, notes),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["checklist", sessionId] }),
  });
}

// --- Approvals ---
export function useApprovals(approverEmail: string | undefined) {
  return useQuery({
    queryKey: ["approvals", approverEmail],
    queryFn: () => api.getApprovals(approverEmail!),
    enabled: !!approverEmail,
    refetchInterval: 15000,
  });
}

export function useDecideApproval() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ requestId, decision, note }: { requestId: string; decision: "approved" | "rejected"; note?: string }) =>
      api.decideApproval(requestId, decision, note),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["approvals"] }),
  });
}

// --- Entitlements ---
export function useEntitlements(filters?: { role?: string; business_unit?: string; team?: string }) {
  return useQuery({
    queryKey: ["entitlements", filters],
    queryFn: () => api.getEntitlements(filters),
    staleTime: 5 * 60 * 1000, // entitlements change rarely
  });
}

export function useCreateEntitlement() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: EntitlementCreateRequest) => api.createEntitlement(data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["entitlements"] }),
  });
}

export function useDeleteEntitlement() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => api.deleteEntitlement(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["entitlements"] }),
  });
}

// --- Audit ---
export function useAuditLog(filters?: { session_id?: string; correlation_id?: string }) {
  return useQuery({
    queryKey: ["audit", filters],
    queryFn: () => api.getAuditLog(filters),
  });
}

export function useRollbackPreview(sessionId: string | undefined) {
  return useQuery({
    queryKey: ["rollback-preview", sessionId],
    queryFn: () => api.getRollbackPreview(sessionId!),
    enabled: !!sessionId,
  });
}

export function useExecuteRollback() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (sessionId: string) => api.executeRollback(sessionId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["audit"] });
      qc.invalidateQueries({ queryKey: ["session"] });
    },
  });
}

// --- Health ---
export function useHealth() {
  return useQuery({
    queryKey: ["health"],
    queryFn: () => fetch("/health").then((r) => r.json()),
    refetchInterval: 30000,
  });
}

// --- Config ---
export function useConfig() {
  return useQuery({
    queryKey: ["config"],
    queryFn: () => api.getConfig(),
    staleTime: 5 * 60 * 1000, // 5 minutes
  });
}

// --- Email (Feature 004) ---
export function useEmailMetrics() {
  return useQuery({
    queryKey: ["emailMetrics"],
    queryFn: () => api.getEmailMetrics(),
    refetchInterval: 30000,
  });
}

export function useEmailPreferences(userId: string | undefined) {
  return useQuery({
    queryKey: ["emailPreferences", userId],
    queryFn: () => api.getEmailPreferences(userId!),
    enabled: !!userId,
  });
}

export function useUpdateEmailPreferences() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: Parameters<typeof api.updateEmailPreferences>[0]) =>
      api.updateEmailPreferences(data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["emailPreferences"] }),
  });
}
