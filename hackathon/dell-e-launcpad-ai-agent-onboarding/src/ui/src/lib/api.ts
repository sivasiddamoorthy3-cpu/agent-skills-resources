const BASE_URL = "/api";

async function request<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const res = await fetch(`${BASE_URL}${path}`, {
    headers: { "Content-Type": "application/json", ...options.headers },
    ...options,
  });
  if (res.status === 204) return undefined as T;
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || `Request failed: ${res.status}`);
  }
  return res.json();
}

export const api = {
  // Sessions
  createSession: (data: import("@/types").CreateSessionRequest) =>
    request<import("@/types").Session>("/sessions", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  getSession: (id: string) =>
    request<import("@/types").Session>(`/sessions/${id}`),

  listSessions: (params?: { status?: string; limit?: number; offset?: number }) => {
    const qs = new URLSearchParams();
    if (params?.status) qs.set("status_filter", params.status);
    if (params?.limit) qs.set("limit", String(params.limit));
    if (params?.offset) qs.set("offset", String(params.offset));
    const q = qs.toString();
    return request<{ sessions: import("@/types").Session[]; total: number }>(
      `/sessions${q ? `?${q}` : ""}`
    );
  },

  chat: (sessionId: string, message: string, history: import("@/types").ChatMessage[] = []) =>
    request<import("@/types").ChatResponse>(`/sessions/${sessionId}/chat`, {
      method: "POST",
      body: JSON.stringify({ message, conversation_history: history }),
    }),

  runOnboarding: (sessionId: string, managerEmail: string) =>
    request<import("@/types").OnboardingResult>(`/sessions/${sessionId}/run`, {
      method: "POST",
      body: JSON.stringify({ manager_email: managerEmail }),
    }),

  // Checklist
  getChecklist: (sessionId: string) =>
    request<import("@/types").ChecklistProgress>(`/sessions/${sessionId}/checklist`),

  completeChecklistItem: (sessionId: string, itemId: number, verifiedBy: string, notes?: string) =>
    request<Record<string, string>>(`/sessions/${sessionId}/checklist/${itemId}/complete`, {
      method: "POST",
      body: JSON.stringify({ verified_by: verifiedBy, notes }),
    }),

  // Approvals
  getApprovals: (approverEmail: string) =>
    request<import("@/types").Approval[]>(`/approvals?approver_email=${encodeURIComponent(approverEmail)}`),

  decideApproval: (requestId: string, decision: "approved" | "rejected", note?: string) =>
    request<Record<string, string>>(`/approvals/${requestId}/decide`, {
      method: "POST",
      body: JSON.stringify({ decision, note }),
    }),

  // Entitlements
  getEntitlements: (filters?: { role?: string; business_unit?: string; team?: string }) => {
    const params = new URLSearchParams();
    if (filters?.role) params.set("role", filters.role);
    if (filters?.business_unit) params.set("business_unit", filters.business_unit);
    if (filters?.team) params.set("team", filters.team);
    const qs = params.toString();
    return request<import("@/types").Entitlement[]>(`/entitlements${qs ? `?${qs}` : ""}`);
  },

  createEntitlement: (data: import("@/types").EntitlementCreateRequest) =>
    request<import("@/types").Entitlement>("/entitlements", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  deleteEntitlement: (id: number) =>
    request<void>(`/entitlements/${id}`, { method: "DELETE" }),

  // Audit
  getAuditLog: (filters?: { session_id?: string; correlation_id?: string }) => {
    const params = new URLSearchParams();
    if (filters?.session_id) params.set("session_id", filters.session_id);
    if (filters?.correlation_id) params.set("correlation_id", filters.correlation_id);
    const qs = params.toString();
    return request<import("@/types").AuditLogEntry[]>(`/audit${qs ? `?${qs}` : ""}`);
  },

  exportAudit: (fmt: "json" | "csv" = "json", sessionId?: string) => {
    const params = new URLSearchParams({ fmt });
    if (sessionId) params.set("session_id", sessionId);
    return `${BASE_URL}/audit/export?${params.toString()}`;
  },

  getRollbackPreview: (sessionId: string) =>
    request<import("@/types").RollbackPreview>(`/audit/sessions/${sessionId}/rollback/preview`),

  executeRollback: (sessionId: string) =>
    request<Record<string, unknown>>(`/audit/sessions/${sessionId}/rollback`, { method: "POST" }),

  // Config (public URLs from backend .env)
  getConfig: () =>
    request<{
      github_url: string;
      github_org: string;
      nexus_url: string;
      nexus_backoffice_url: string;
      teams_webhook_url: string;
      iam_url: string;
      jira_url: string;
      confluence_url: string;
      app_env: string;
    }>("/config"),

  // Health
  getHealth: () => request<import("@/types").HealthStatus>("/health".replace("/api", "")),

  // Email (Feature 004)
  getEmailMetrics: () =>
    request<{ status: string; data: import("@/types").EmailMetrics }>("/email/metrics"),

  getEmailPreferences: (userId: string) =>
    request<{ status: string; data: import("@/types").EmailPreferencesData }>(
      `/email/preferences?user_id=${encodeURIComponent(userId)}`
    ),

  updateEmailPreferences: (data: {
    user_id: string;
    email_enabled?: boolean;
    email_event_types?: Record<string, boolean>;
    digest_enabled?: boolean;
    digest_interval_minutes?: number;
  }) =>
    request<{ status: string; data: import("@/types").EmailPreferencesData }>("/email/preferences", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  // ServiceNow Service Catalog (Feature 005)
  getServicesCatalog: (requesterId?: string) => {
    const qs = requesterId ? `?requester_id=${encodeURIComponent(requesterId)}` : "";
    return request<import("@/types").SNService[]>(`/services-catalog${qs}`);
  },

  getAccessRequests: (requesterId: string) =>
    request<import("@/types").SNAccessRequest[]>(
      `/access-requests?requester_id=${encodeURIComponent(requesterId)}`
    ),

  submitAccessRequest: (requesterId: string, serviceId: number) =>
    request<import("@/types").SNAccessRequest>("/access-requests", {
      method: "POST",
      body: JSON.stringify({ requester_id: requesterId, service_id: serviceId }),
    }),

  submitBulkAccessRequest: (requesterId: string, serviceIds: number[]) =>
    request<import("@/types").SNBulkRequestResponse>("/access-requests/bulk", {
      method: "POST",
      body: JSON.stringify({ requester_id: requesterId, service_ids: serviceIds }),
    }),

  getAccessGuide: () =>
    request<import("@/types").AccessGuide>("/access-guide"),

  // LabVM Setup (Nexus VM Provisioning)
  getLabVMConfig: () =>
    request<import("@/types").NexusConfig>("/labvm/config"),

  saveLabVMToken: (token: string) =>
    request<import("@/types").NexusTokenSaveResponse>("/labvm/token", {
      method: "POST",
      body: JSON.stringify({ token }),
    }),

  verifyLabVMToken: () =>
    request<import("@/types").NexusTokenVerifyResponse>("/labvm/token/verify", {
      method: "POST",
    }),

  provisionLabVM: (data: import("@/types").LabVMProvisionRequest) =>
    request<import("@/types").LabVMProvisionResponse>("/labvm/provision", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  getProvisionStatus: (sessionId: string) =>
    request<import("@/types").LabVMProvisionStatusResponse>(
      `/labvm/provision/${encodeURIComponent(sessionId)}/status`
    ),

  getLabVMStatus: (reservationId: string) =>
    request<import("@/types").LabVMStatusResponse>(`/labvm/${encodeURIComponent(reservationId)}/status`),

  destroyLabVM: (reservationId: string) =>
    request<{ status: string; reservation_id: string }>(`/labvm/${encodeURIComponent(reservationId)}`, {
      method: "DELETE",
    }),

  getLabVMCatalog: () =>
    request<import("@/types").LabVMCatalogItem[]>("/labvm/catalog"),

  getLabVMReservations: () =>
    request<{ reservations: Record<string, unknown>[] }>("/labvm/reservations"),

  // Nexus Okta SSO Login
  startNexusLogin: (username: string, password: string) =>
    request<import("@/types").NexusLoginStatusResponse>("/labvm/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    }),

  getLoginStatus: (sessionId: string) =>
    request<import("@/types").NexusLoginStatusResponse>(`/labvm/login/${encodeURIComponent(sessionId)}/status`),
};
