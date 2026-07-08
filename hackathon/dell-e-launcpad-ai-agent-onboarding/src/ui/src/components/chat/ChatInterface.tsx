import { useState, useRef, useEffect, type FormEvent } from "react";
import {
  Send,
  Play,
  Rocket,
  ToggleLeft,
  ToggleRight,
  CheckCircle2,
  AlertCircle,
  Info,
  Plus,
  ChevronDown,
  ChevronUp,
  GitBranch,
  Shield as ShieldIcon,
  Monitor,
  Users as UsersIcon,
  Key,
} from "lucide-react";
import { useSessionStore, useAuthStore } from "@/stores";
import { useCreateSession, useChat, useRunOnboarding, useEntitlements } from "@/hooks/queries";
import { useRealtimeEvents } from "@/hooks/useRealtimeEvents";
import { StatusBadge, Spinner } from "@/components/shared/StatusBadge";
import { ConnectionStatus } from "@/components/shared/ConnectionStatus";
import type { CreateSessionRequest, OnboardingEvent } from "@/types";

/* ------------------------------------------------------------------ */
/*  Start Onboarding Form                                              */
/* ------------------------------------------------------------------ */

const ROLES = [
  "backend-engineer",
  "data-engineer",
  "devops",
  "frontend-engineer",
] as const;

const BUSINESS_UNITS = ["Engineering", "Data", "Platform", "DevOps"] as const;

function StartOnboardingForm() {
  const { email: authEmail } = useAuthStore();
  const setSession = useSessionStore((s) => s.setSession);
  const clearMessages = useSessionStore((s) => s.clearMessages);
  const createSession = useCreateSession();

  const [form, setForm] = useState({
    employee_id: "",
    email: authEmail || "",
    role: ROLES[0] as string,
    business_unit: BUSINESS_UNITS[0] as string,
    team: "",
    dry_run: false,
  });

  const set = (field: string, value: string | boolean) =>
    setForm((prev) => ({ ...prev, [field]: value }));

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();

    const payload: CreateSessionRequest = {
      employee_id: form.employee_id,
      email: form.email,
      role: form.role,
      business_unit: form.business_unit,
      created_by: form.email,
      dry_run: form.dry_run,
    };
    if (form.team.trim()) payload.team = form.team.trim();

    createSession.mutate(payload, {
      onSuccess: (session) => {
        clearMessages();
        setSession(session);
      },
    });
  };

  return (
    <div className="flex items-center justify-center min-h-[calc(100vh-8rem)]">
      <form
        onSubmit={handleSubmit}
        className="w-full max-w-lg bg-white rounded-2xl shadow-lg border border-gray-200 p-8 space-y-6"
      >
        {/* Header */}
        <div className="text-center space-y-1">
          <div className="inline-flex items-center justify-center w-12 h-12 rounded-full bg-indigo-100 text-indigo-600 mb-2">
            <Rocket className="w-6 h-6" />
          </div>
          <h2 className="text-xl font-semibold text-gray-900">
            Start Onboarding
          </h2>
          <p className="text-sm text-gray-500">
            Fill in details to begin your onboarding session
          </p>
        </div>

        {/* Employee ID */}
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">
            Employee ID <span className="text-red-500">*</span>
          </label>
          <input
            type="text"
            required
            value={form.employee_id}
            onChange={(e) => set("employee_id", e.target.value)}
            placeholder="EMP-001"
            className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm shadow-sm focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500 outline-none"
          />
        </div>

        {/* Email */}
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">
            Email <span className="text-red-500">*</span>
          </label>
          <input
            type="email"
            required
            value={form.email}
            onChange={(e) => set("email", e.target.value)}
            placeholder="you@company.com"
            className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm shadow-sm focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500 outline-none"
          />
        </div>

        {/* Role */}
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">
            Role <span className="text-red-500">*</span>
          </label>
          <select
            value={form.role}
            onChange={(e) => set("role", e.target.value)}
            className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm shadow-sm focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500 outline-none bg-white"
          >
            {ROLES.map((r) => (
              <option key={r} value={r}>
                {r
                  .split("-")
                  .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
                  .join(" ")}
              </option>
            ))}
          </select>
        </div>

        {/* Business Unit */}
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">
            Business Unit <span className="text-red-500">*</span>
          </label>
          <select
            value={form.business_unit}
            onChange={(e) => set("business_unit", e.target.value)}
            className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm shadow-sm focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500 outline-none bg-white"
          >
            {BUSINESS_UNITS.map((bu) => (
              <option key={bu} value={bu}>
                {bu}
              </option>
            ))}
          </select>
        </div>

        {/* Team (optional) */}
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">
            Team <span className="text-gray-400">(optional)</span>
          </label>
          <input
            type="text"
            value={form.team}
            onChange={(e) => set("team", e.target.value)}
            placeholder="e.g. Core Platform"
            className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm shadow-sm focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500 outline-none"
          />
        </div>

        {/* Dry-run toggle */}
        <div className="flex items-center justify-between">
          <div>
            <span className="text-sm font-medium text-gray-700">Dry Run</span>
            <p className="text-xs text-gray-400">
              Simulate without provisioning
            </p>
          </div>
          <button
            type="button"
            onClick={() => set("dry_run", !form.dry_run)}
            className="text-indigo-600 focus:outline-none"
            aria-label="Toggle dry run"
          >
            {form.dry_run ? (
              <ToggleRight className="w-8 h-8" />
            ) : (
              <ToggleLeft className="w-8 h-8 text-gray-400" />
            )}
          </button>
        </div>

        {/* Error */}
        {createSession.isError && (
          <p className="text-sm text-red-600 bg-red-50 rounded-lg px-3 py-2">
            {(createSession.error as Error).message}
          </p>
        )}

        {/* Submit */}
        <button
          type="submit"
          disabled={createSession.isPending}
          className="w-full flex items-center justify-center gap-2 rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-indigo-500 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
        >
          {createSession.isPending ? (
            <>
              <Spinner className="text-white" /> Creating...
            </>
          ) : (
            <>
              <Play className="w-4 h-4" /> Start Session
            </>
          )}
        </button>
      </form>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Inline Event Notification                                          */
/* ------------------------------------------------------------------ */

function EventNotification({ event }: { event: OnboardingEvent }) {
  const iconMap: Record<string, React.ReactNode> = {
    task_completed: <CheckCircle2 className="w-3.5 h-3.5 text-green-600" />,
    task_failed: <AlertCircle className="w-3.5 h-3.5 text-red-500" />,
    state_change: <Info className="w-3.5 h-3.5 text-blue-500" />,
    checklist_update: <CheckCircle2 className="w-3.5 h-3.5 text-indigo-500" />,
  };

  const labelMap: Record<string, string> = {
    task_completed: 'Task completed',
    task_failed: 'Task failed',
    state_change: 'Status changed',
    checklist_update: 'Checklist updated',
  };

  const icon = iconMap[event.event_type] || <Info className="w-3.5 h-3.5 text-gray-400" />;
  const label = labelMap[event.event_type] || event.event_type;
  const detail = (event.payload?.task_name as string) || (event.payload?.new_state as string) || '';

  return (
    <div className="flex justify-center">
      <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full bg-gray-100 border border-gray-200 text-xs text-gray-600">
        {icon}
        <span className="font-medium">{label}</span>
        {detail && <span className="text-gray-400">&mdash; {detail}</span>}
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Access Requests Panel                                               */
/* ------------------------------------------------------------------ */

const RESOURCE_ICONS: Record<string, React.ReactNode> = {
  github_repo: <GitBranch className="w-4 h-4 text-gray-700" />,
  iam_group: <ShieldIcon className="w-4 h-4 text-amber-600" />,
  nexus_vm: <Monitor className="w-4 h-4 text-sky-600" />,
  teams_channel: <UsersIcon className="w-4 h-4 text-indigo-600" />,
  ssh_key: <Key className="w-4 h-4 text-green-600" />,
  jira_project: <CheckCircle2 className="w-4 h-4 text-blue-600" />,
  confluence_space: <Info className="w-4 h-4 text-orange-500" />,
};

const RESOURCE_LABELS: Record<string, string> = {
  github_repo: "GitHub Repository",
  iam_group: "IAM Group",
  nexus_vm: "Nexus VM",
  teams_channel: "Microsoft Teams Channel",
  ssh_key: "SSH Key",
  jira_project: "Jira Project",
  confluence_space: "Confluence Space",
};

function AccessRequestsPanel({ role, businessUnit, team }: { role: string; businessUnit: string; team: string | null }) {
  const [expanded, setExpanded] = useState(true);
  const { data: entitlements, isLoading } = useEntitlements({
    role,
    business_unit: businessUnit,
    ...(team ? { team } : {}),
  });

  const standardGrants = entitlements?.filter((e) => !e.approval_required) ?? [];
  const privilegedGrants = entitlements?.filter((e) => e.approval_required) ?? [];
  const totalGrants = (entitlements ?? []).length;

  return (
    <div className="border-b border-gray-200 bg-white">
      <button
        onClick={() => setExpanded(!expanded)}
        className="w-full flex items-center justify-between px-4 py-2.5 text-xs font-medium text-gray-700 hover:bg-gray-50 transition-colors"
      >
        <span className="flex items-center gap-2">
          <ShieldIcon className="w-3.5 h-3.5 text-indigo-600" />
          Access to be Provisioned
          {totalGrants > 0 && (
            <span className="inline-flex items-center justify-center min-w-[18px] h-[18px] px-1 rounded-full bg-indigo-100 text-indigo-700 text-[10px] font-bold">
              {totalGrants}
            </span>
          )}
        </span>
        {expanded ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
      </button>

      {expanded && (
        <div className="px-4 pb-3 space-y-3">
          {isLoading ? (
            <div className="flex items-center gap-2 text-xs text-gray-400 py-2">
              <Spinner className="w-3 h-3" /> Loading entitlements...
            </div>
          ) : totalGrants === 0 ? (
            <p className="text-xs text-gray-400 py-1">
              No entitlements configured for this role/BU yet.
            </p>
          ) : (
            <>
              {standardGrants.length > 0 && (
                <div>
                  <p className="text-[10px] uppercase tracking-wider text-gray-400 font-semibold mb-1.5">
                    Auto-provisioned
                  </p>
                  <div className="space-y-1">
                    {standardGrants.map((e) => (
                      <div
                        key={e.id}
                        className="flex items-center gap-2 rounded-md bg-green-50 border border-green-100 px-2.5 py-1.5 text-xs"
                      >
                        {RESOURCE_ICONS[e.resource_type] ?? <CheckCircle2 className="w-4 h-4 text-gray-400" />}
                        <span className="flex-1 font-medium text-gray-800">
                          {RESOURCE_LABELS[e.resource_type] ?? e.resource_type}
                        </span>
                        <code className="text-[10px] text-gray-500 bg-white px-1.5 py-0.5 rounded border">
                          {e.resource_id}
                        </code>
                        <span className="text-[10px] text-green-700 font-medium">{e.access_level}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {privilegedGrants.length > 0 && (
                <div>
                  <p className="text-[10px] uppercase tracking-wider text-gray-400 font-semibold mb-1.5">
                    Requires Manager Approval
                  </p>
                  <div className="space-y-1">
                    {privilegedGrants.map((e) => (
                      <div
                        key={e.id}
                        className="flex items-center gap-2 rounded-md bg-amber-50 border border-amber-100 px-2.5 py-1.5 text-xs"
                      >
                        {RESOURCE_ICONS[e.resource_type] ?? <AlertCircle className="w-4 h-4 text-amber-500" />}
                        <span className="flex-1 font-medium text-gray-800">
                          {RESOURCE_LABELS[e.resource_type] ?? e.resource_type}
                        </span>
                        <code className="text-[10px] text-gray-500 bg-white px-1.5 py-0.5 rounded border">
                          {e.resource_id}
                        </code>
                        <span className="text-[10px] text-amber-700 font-medium">{e.access_level}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Chat Window                                                        */
/* ------------------------------------------------------------------ */

function ChatWindow() {
  const session = useSessionStore((s) => s.currentSession)!;
  const messages = useSessionStore((s) => s.messages);
  const addMessage = useSessionStore((s) => s.addMessage);
  const setSession = useSessionStore((s) => s.setSession);
  const clearMessages = useSessionStore((s) => s.clearMessages);

  const chatMutation = useChat(session.id);
  const runOnboarding = useRunOnboarding(session.id);

  // Subscribe to real-time events for this session
  const { connectionStatus, lastEvent } = useRealtimeEvents({
    topics: [`session:${session.id}`],
    enabled: true,
  });

  // Track recent events to show inline notifications
  const [recentEvents, setRecentEvents] = useState<OnboardingEvent[]>([]);
  useEffect(() => {
    if (!lastEvent) return;
    setRecentEvents((prev) => [...prev.slice(-4), lastEvent]);
  }, [lastEvent]);

  // Auto-greeting: show a welcome message when session is loaded and there are no messages
  const greetingSent = useRef(false);
  useEffect(() => {
    if (messages.length === 0 && session && !greetingSent.current) {
      greetingSent.current = true;
      const role = session.role.replace(/-/g, " ");
      addMessage({
        role: "assistant",
        content: `Hi there! I'm Dell-E, your AI onboarding assistant.\n\nI can see you're onboarding **${session.employee_id}** (${session.email}) as a **${role}** in **${session.business_unit}**${session.team ? `, team ${session.team}` : ""}.\n\nI already have these details — no need to repeat them. Let me know your manager's email and any additional context, and we'll get started!`,
      });
    }
  }, [session, messages.length, addMessage]);

  const [input, setInput] = useState("");
  const [managerEmail, setManagerEmail] = useState("");
  const [showRunDialog, setShowRunDialog] = useState(false);

  const scrollRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  // Auto-scroll on new messages
  useEffect(() => {
    scrollRef.current?.scrollTo({
      top: scrollRef.current.scrollHeight,
      behavior: "smooth",
    });
  }, [messages, chatMutation.isPending]);

  // Focus input on mount
  useEffect(() => {
    inputRef.current?.focus();
  }, []);

  const sendMessage = (e: FormEvent) => {
    e.preventDefault();
    const text = input.trim();
    if (!text || chatMutation.isPending) return;

    addMessage({ role: "user", content: text });
    setInput("");

    chatMutation.mutate(
      { message: text, history: [...messages, { role: "user" as const, content: text }] },
      {
        onSuccess: (data) => {
          addMessage({ role: "assistant", content: data.response });
          // Keep session status in sync
          if (data.session_status && data.session_status !== session.status) {
            setSession({ ...session, status: data.session_status });
          }
        },
      }
    );
  };

  const handleRunOnboarding = () => {
    if (!managerEmail.trim()) return;
    runOnboarding.mutate(managerEmail.trim(), {
      onSuccess: () => {
        setShowRunDialog(false);
        setManagerEmail("");
        addMessage({
          role: "assistant",
          content:
            "Full onboarding has been triggered. I'll provision your access now. Check the Progress Dashboard for real-time updates.",
        });
      },
    });
  };

  const canRunOnboarding =
    session.status === "INITIATED" ||
    session.status === "PROFILING" ||
    session.status === "POLICY_LOOKUP" ||
    session.status === "RETRY";

  return (
    <div className="flex flex-col h-[calc(100vh-8rem)] max-w-3xl mx-auto">
      {/* ---- Header ---- */}
      <div className="flex items-center justify-between px-4 py-3 border-b border-gray-200 bg-white rounded-t-xl shadow-sm">
        <div className="flex items-center gap-3">
          <div className="flex items-center justify-center w-9 h-9 rounded-full bg-gradient-to-br from-indigo-500 to-violet-600 text-white text-xs font-bold tracking-tight shadow-sm">
            DE
          </div>
          <div>
            <h2 className="text-sm font-semibold text-gray-900">
              Dell-E
            </h2>
            <p className="text-xs text-gray-500">
              AI Onboarding Assistant &middot; {session.id.slice(0, 8)}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <ConnectionStatus status={connectionStatus} />
          <StatusBadge status={session.status} />
          {canRunOnboarding && (
            <button
              onClick={() => setShowRunDialog(true)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500 transition-colors shadow-sm"
            >
              <Rocket className="w-3.5 h-3.5" />
              Run Full Onboarding
            </button>
          )}
          <button
            onClick={() => {
              clearMessages();
              setSession(null);
            }}
            className="inline-flex items-center gap-1.5 rounded-lg border border-gray-300 bg-white px-3 py-1.5 text-xs font-medium text-gray-700 hover:bg-gray-50 transition-colors shadow-sm"
            title="Start a new onboarding session for a different employee"
          >
            <Plus className="w-3.5 h-3.5" />
            New Session
          </button>
        </div>
      </div>

      {/* ---- Run Onboarding Dialog ---- */}
      {showRunDialog && (
        <div className="px-4 py-3 bg-emerald-50 border-b border-emerald-200 flex items-end gap-3">
          <div className="flex-1">
            <label className="block text-xs font-medium text-emerald-800 mb-1">
              Manager Email (for approvals)
            </label>
            <input
              type="email"
              value={managerEmail}
              onChange={(e) => setManagerEmail(e.target.value)}
              placeholder="manager@company.com"
              className="w-full rounded-md border border-emerald-300 px-2.5 py-1.5 text-sm focus:border-emerald-500 focus:ring-1 focus:ring-emerald-500 outline-none"
            />
          </div>
          <button
            onClick={handleRunOnboarding}
            disabled={runOnboarding.isPending || !managerEmail.trim()}
            className="rounded-md bg-emerald-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-emerald-500 disabled:opacity-50 transition-colors"
          >
            {runOnboarding.isPending ? (
              <Spinner className="text-white w-4 h-4" />
            ) : (
              "Go"
            )}
          </button>
          <button
            onClick={() => setShowRunDialog(false)}
            className="rounded-md border border-gray-300 bg-white px-3 py-1.5 text-sm text-gray-600 hover:bg-gray-50 transition-colors"
          >
            Cancel
          </button>
          {runOnboarding.isError && (
            <p className="text-xs text-red-600">
              {(runOnboarding.error as Error).message}
            </p>
          )}
        </div>
      )}

      {/* ---- Access Requests Panel ---- */}
      <AccessRequestsPanel
        role={session.role}
        businessUnit={session.business_unit}
        team={session.team}
      />

      {/* ---- Messages ---- */}
      <div
        ref={scrollRef}
        className="flex-1 overflow-y-auto px-4 py-6 space-y-4 bg-gray-50"
      >
        {messages.length === 0 && (
          <div className="flex flex-col items-center justify-center h-full text-center text-gray-400 gap-2">
            <div className="flex items-center justify-center w-14 h-14 rounded-full bg-gradient-to-br from-indigo-500 to-violet-600 text-white text-lg font-bold shadow-md">
              DE
            </div>
            <p className="text-sm font-medium text-gray-500">Dell-E</p>
            <p className="text-xs text-gray-400">
              Say hello to start your onboarding conversation.
            </p>
          </div>
        )}

        {messages.map((msg, idx) => {
          const isUser = msg.role === "user";
          const userName = session.employee_id || session.email.split("@")[0];
          const userInitials = userName
            .replace(/[^a-zA-Z0-9 -]/g, "")
            .split(/[\s-]+/)
            .filter(Boolean)
            .slice(0, 2)
            .map((w) => w[0].toUpperCase())
            .join("");

          return (
            <div
              key={idx}
              className={`flex ${isUser ? "justify-end" : "justify-start"}`}
            >
              <div className={`flex items-start gap-2 max-w-[80%] ${isUser ? "flex-row-reverse" : "flex-row"}`}>
                {/* Avatar */}
                {isUser ? (
                  <div className="flex-shrink-0 flex items-center justify-center w-7 h-7 rounded-full bg-indigo-600 text-white text-[10px] font-bold">
                    {userInitials || "U"}
                  </div>
                ) : (
                  <div className="flex-shrink-0 flex items-center justify-center w-7 h-7 rounded-full bg-gradient-to-br from-indigo-500 to-violet-600 text-white text-[9px] font-bold shadow-sm">
                    DE
                  </div>
                )}

                {/* Name + Bubble */}
                <div className={`flex flex-col ${isUser ? "items-end" : "items-start"}`}>
                  <span className={`text-[10px] font-medium mb-0.5 px-1 ${isUser ? "text-gray-500" : "text-indigo-600"}`}>
                    {isUser ? userName : "Dell-E"}
                  </span>
                  <div
                    className={`rounded-2xl px-4 py-2.5 text-sm leading-relaxed whitespace-pre-wrap ${
                      isUser
                        ? "bg-indigo-600 text-white rounded-br-md"
                        : "bg-white text-gray-800 border border-gray-200 shadow-sm rounded-bl-md"
                    }`}
                  >
                    {msg.content}
                  </div>
                </div>
              </div>
            </div>
          );
        })}

        {/* Inline real-time event notifications */}
        {recentEvents.length > 0 && (
          <div className="space-y-2">
            {recentEvents.map((evt) => (
              <EventNotification key={evt.id} event={evt} />
            ))}
          </div>
        )}

        {/* Typing indicator */}
        {chatMutation.isPending && (
          <div className="flex justify-start">
            <div className="flex items-start gap-2 max-w-[80%]">
              <div className="flex-shrink-0 flex items-center justify-center w-7 h-7 rounded-full bg-gradient-to-br from-indigo-500 to-violet-600 text-white text-[9px] font-bold shadow-sm">
                DE
              </div>
              <div className="flex flex-col items-start">
                <span className="text-[10px] font-medium mb-0.5 px-1 text-indigo-600">Dell-E</span>
                <div className="bg-white border border-gray-200 shadow-sm rounded-2xl rounded-bl-md px-4 py-3">
                  <div className="flex gap-1">
                    <span className="w-2 h-2 bg-gray-400 rounded-full animate-bounce" style={{ animationDelay: "0ms" }} />
                    <span className="w-2 h-2 bg-gray-400 rounded-full animate-bounce" style={{ animationDelay: "150ms" }} />
                    <span className="w-2 h-2 bg-gray-400 rounded-full animate-bounce" style={{ animationDelay: "300ms" }} />
                  </div>
                </div>
              </div>
            </div>
          </div>
        )}
      </div>

      {/* ---- Chat error ---- */}
      {chatMutation.isError && (
        <div className="px-4 py-2 bg-red-50 border-t border-red-200">
          <p className="text-xs text-red-600">
            Failed to send: {(chatMutation.error as Error).message}
          </p>
        </div>
      )}

      {/* ---- Input bar ---- */}
      <form
        onSubmit={sendMessage}
        className="flex items-center gap-2 px-4 py-3 border-t border-gray-200 bg-white rounded-b-xl shadow-sm"
      >
        <input
          ref={inputRef}
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Type a message..."
          disabled={chatMutation.isPending}
          className="flex-1 rounded-lg border border-gray-300 px-3.5 py-2 text-sm shadow-sm placeholder:text-gray-400 focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500 outline-none disabled:bg-gray-50"
        />
        <button
          type="submit"
          disabled={chatMutation.isPending || !input.trim()}
          className="flex items-center justify-center w-9 h-9 rounded-lg bg-indigo-600 text-white hover:bg-indigo-500 disabled:opacity-40 disabled:cursor-not-allowed transition-colors shadow-sm"
          aria-label="Send message"
        >
          <Send className="w-4 h-4" />
        </button>
      </form>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Main Export                                                         */
/* ------------------------------------------------------------------ */

export default function ChatInterface() {
  const session = useSessionStore((s) => s.currentSession);
  return session ? <ChatWindow /> : <StartOnboardingForm />;
}
