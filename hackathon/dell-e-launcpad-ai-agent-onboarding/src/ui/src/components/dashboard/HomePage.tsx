import { useState, useEffect, useMemo } from "react";
import { useNavigate } from "react-router-dom";
import {
  Rocket,
  MessageSquare,
  ClipboardCheck,
  Shield,
  Activity,
  ArrowRight,
  Users,
  CheckCircle2,
  Clock,
  AlertTriangle,
  Search,
  Plus,
  Copy,
  ExternalLink,
  History,
  BookOpen,
  Zap,
  Terminal,
  Server,
} from "lucide-react";
import { useSessionStore } from "@/stores";
import { useSession, useSessions } from "@/hooks/queries";
import { api } from "@/lib/api";
import { StatusBadge, Spinner } from "@/components/shared/StatusBadge";
import type { Session } from "@/types";

/* ------------------------------------------------------------------ */
/*  Stat Card                                                          */
/* ------------------------------------------------------------------ */

function StatCard({
  icon,
  label,
  value,
  color,
}: {
  icon: React.ReactNode;
  label: string;
  value: string | number;
  color: string;
}) {
  return (
    <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-5 flex items-center gap-4">
      <div
        className={`flex items-center justify-center w-11 h-11 rounded-lg ${color}`}
      >
        {icon}
      </div>
      <div>
        <p className="text-2xl font-bold text-gray-900">{value}</p>
        <p className="text-xs text-gray-500 mt-0.5">{label}</p>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Quick Action Card                                                  */
/* ------------------------------------------------------------------ */

function QuickAction({
  icon,
  title,
  description,
  onClick,
  accent,
}: {
  icon: React.ReactNode;
  title: string;
  description: string;
  onClick: () => void;
  accent: string;
}) {
  return (
    <button
      onClick={onClick}
      className="flex items-start gap-4 bg-white rounded-xl border border-gray-200 shadow-sm p-5 text-left hover:border-indigo-300 hover:shadow-md transition-all group"
    >
      <div
        className={`flex items-center justify-center w-10 h-10 rounded-lg shrink-0 ${accent}`}
      >
        {icon}
      </div>
      <div className="flex-1 min-w-0">
        <h3 className="text-sm font-semibold text-gray-900 group-hover:text-indigo-700 transition-colors">
          {title}
        </h3>
        <p className="text-xs text-gray-500 mt-0.5">{description}</p>
      </div>
      <ArrowRight className="w-4 h-4 text-gray-300 group-hover:text-indigo-500 shrink-0 mt-0.5 transition-colors" />
    </button>
  );
}

/* ------------------------------------------------------------------ */
/*  Session Lookup                                                     */
/* ------------------------------------------------------------------ */

function SessionLookup() {
  const switchSession = useSessionStore((s) => s.switchSession);
  const navigate = useNavigate();

  const [lookupId, setLookupId] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const handleLookup = async () => {
    const id = lookupId.trim();
    if (!id) return;
    setLoading(true);
    setError("");
    try {
      const session = await api.getSession(id);
      switchSession(session);
      navigate("/onboarding");
    } catch {
      setError("Session not found. Check the ID and try again.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-5">
      <h3 className="text-sm font-semibold text-gray-900 mb-3 flex items-center gap-2">
        <Search className="w-4 h-4 text-indigo-600" />
        Load Session by ID
      </h3>
      <div className="flex items-center gap-2">
        <input
          type="text"
          value={lookupId}
          onChange={(e) => setLookupId(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") handleLookup();
          }}
          placeholder="Paste session ID (UUID)..."
          className="flex-1 rounded-lg border border-gray-300 px-3 py-2 text-sm shadow-sm placeholder:text-gray-400 focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500 outline-none"
        />
        <button
          onClick={handleLookup}
          disabled={loading || !lookupId.trim()}
          className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500 disabled:opacity-50 transition-colors shadow-sm"
        >
          {loading ? (
            <Spinner className="w-4 h-4 text-white" />
          ) : (
            <Search className="w-4 h-4" />
          )}
          Load
        </button>
      </div>
      {error && <p className="text-xs text-red-600 mt-2">{error}</p>}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Active Session Detail Panel                                        */
/* ------------------------------------------------------------------ */

function ActiveSessionPanel() {
  const storeSession = useSessionStore((s) => s.currentSession);
  const setSession = useSessionStore((s) => s.setSession);
  const clearMessages = useSessionStore((s) => s.clearMessages);
  const navigate = useNavigate();
  const [copied, setCopied] = useState(false);

  const { data: liveSession } = useSession(storeSession?.id);

  useEffect(() => {
    if (liveSession && storeSession) {
      if (liveSession.status !== storeSession.status) {
        setSession(liveSession);
      }
    }
  }, [liveSession, storeSession, setSession]);

  const session = liveSession || storeSession;
  if (!session) return null;

  const copyId = () => {
    navigator.clipboard.writeText(session.id);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  const handleNewSession = () => {
    clearMessages();
    setSession(null);
    navigate("/onboarding");
  };

  const startedFormatted = session.started_at
    ? new Date(session.started_at).toLocaleString("en-US", {
        month: "short",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      })
    : "Not started";

  return (
    <div className="bg-white rounded-xl border border-gray-200 shadow-sm overflow-hidden">
      <div className="px-6 py-4 border-b border-gray-100 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="flex items-center justify-center w-9 h-9 rounded-full bg-indigo-100 text-indigo-600">
            <Activity className="w-5 h-5" />
          </div>
          <div>
            <h3 className="text-sm font-semibold text-gray-900">
              Active Session
            </h3>
            <div className="flex items-center gap-1.5 mt-0.5">
              <code className="text-xs text-gray-500 font-mono">
                {session.id.slice(0, 8)}...{session.id.slice(-4)}
              </code>
              <button
                onClick={copyId}
                className="text-gray-400 hover:text-indigo-600 transition-colors"
                title="Copy full session ID"
              >
                {copied ? (
                  <CheckCircle2 className="w-3 h-3 text-green-600" />
                ) : (
                  <Copy className="w-3 h-3" />
                )}
              </button>
            </div>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <StatusBadge status={session.status} />
          <button
            onClick={() => navigate("/onboarding")}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-500 transition-colors shadow-sm"
          >
            Resume Chat
            <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      <div className="px-6 py-4">
        <dl className="grid grid-cols-2 md:grid-cols-4 gap-x-6 gap-y-3 text-sm">
          <div>
            <dt className="text-gray-500 text-xs">Employee ID</dt>
            <dd className="font-medium text-gray-900 mt-0.5">
              {session.employee_id}
            </dd>
          </div>
          <div>
            <dt className="text-gray-500 text-xs">Email</dt>
            <dd className="font-medium text-gray-900 mt-0.5 truncate">
              {session.email}
            </dd>
          </div>
          <div>
            <dt className="text-gray-500 text-xs">Role</dt>
            <dd className="font-medium text-gray-900 mt-0.5 capitalize">
              {session.role.replace(/-/g, " ")}
            </dd>
          </div>
          <div>
            <dt className="text-gray-500 text-xs">Business Unit</dt>
            <dd className="font-medium text-gray-900 mt-0.5">
              {session.business_unit}
            </dd>
          </div>
          {session.team && (
            <div>
              <dt className="text-gray-500 text-xs">Team</dt>
              <dd className="font-medium text-gray-900 mt-0.5">
                {session.team}
              </dd>
            </div>
          )}
          <div>
            <dt className="text-gray-500 text-xs">Started</dt>
            <dd className="font-medium text-gray-900 mt-0.5">
              {startedFormatted}
            </dd>
          </div>
          <div>
            <dt className="text-gray-500 text-xs">Dry Run</dt>
            <dd className="font-medium text-gray-900 mt-0.5">
              {session.dry_run ? "Yes" : "No"}
            </dd>
          </div>
        </dl>
      </div>

      <div className="px-6 py-3 bg-gray-50 border-t border-gray-100 flex items-center justify-between">
        <button
          onClick={handleNewSession}
          className="inline-flex items-center gap-1.5 rounded-lg border border-gray-300 bg-white px-3 py-1.5 text-xs font-medium text-gray-700 hover:bg-gray-50 transition-colors shadow-sm"
        >
          <Plus className="w-3.5 h-3.5" />
          New Employee Onboarding
        </button>
        <div className="flex items-center gap-2">
          <button
            onClick={() => navigate("/progress")}
            className="inline-flex items-center gap-1.5 text-xs font-medium text-indigo-600 hover:text-indigo-800 transition-colors"
          >
            <ClipboardCheck className="w-3.5 h-3.5" />
            Progress
          </button>
          <button
            onClick={() => navigate("/resources")}
            className="inline-flex items-center gap-1.5 text-xs font-medium text-indigo-600 hover:text-indigo-800 transition-colors"
          >
            <ExternalLink className="w-3.5 h-3.5" />
            Resources
          </button>
        </div>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  All Sessions Table                                                 */
/* ------------------------------------------------------------------ */

function AllSessionsTable({
  sessions,
  isLoading,
}: {
  sessions: Session[];
  isLoading: boolean;
}) {
  const currentSession = useSessionStore((s) => s.currentSession);
  const switchSession = useSessionStore((s) => s.switchSession);
  const navigate = useNavigate();

  const handleSwitch = (session: Session) => {
    switchSession(session);
    navigate("/onboarding");
  };

  if (isLoading) {
    return (
      <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-6 flex items-center justify-center gap-2 text-sm text-gray-500">
        <Spinner className="w-4 h-4" /> Loading sessions...
      </div>
    );
  }

  if (sessions.length === 0) {
    return (
      <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-6 text-center text-sm text-gray-400">
        No onboarding sessions yet. Start your first one above.
      </div>
    );
  }

  return (
    <div className="bg-white rounded-xl border border-gray-200 shadow-sm overflow-hidden">
      <div className="px-6 py-4 border-b border-gray-100 flex items-center gap-2">
        <History className="w-4 h-4 text-indigo-600" />
        <h3 className="text-sm font-semibold text-gray-900">All Sessions</h3>
        <span className="ml-auto text-xs text-gray-400">{sessions.length} session{sessions.length !== 1 ? "s" : ""}</span>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="bg-gray-50 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
              <th className="px-6 py-3">Employee</th>
              <th className="px-6 py-3">Email</th>
              <th className="px-6 py-3">Role</th>
              <th className="px-6 py-3">BU</th>
              <th className="px-6 py-3">Status</th>
              <th className="px-6 py-3">Started</th>
              <th className="px-6 py-3 text-right">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {sessions.map((s) => {
              const isCurrent = currentSession?.id === s.id;
              return (
                <tr
                  key={s.id}
                  className={`hover:bg-gray-50 transition-colors ${isCurrent ? "bg-indigo-50/40" : ""}`}
                >
                  <td className="px-6 py-3 font-medium text-gray-900 whitespace-nowrap">
                    {s.employee_id}
                    {isCurrent && (
                      <span className="ml-2 inline-flex items-center rounded-full bg-indigo-100 px-2 py-0.5 text-[10px] font-semibold text-indigo-700">
                        ACTIVE
                      </span>
                    )}
                  </td>
                  <td className="px-6 py-3 text-gray-600 truncate max-w-[180px]">{s.email}</td>
                  <td className="px-6 py-3 text-gray-600 capitalize whitespace-nowrap">
                    {s.role.replace(/-/g, " ")}
                  </td>
                  <td className="px-6 py-3 text-gray-600 whitespace-nowrap">{s.business_unit}</td>
                  <td className="px-6 py-3 whitespace-nowrap">
                    <StatusBadge status={s.status} />
                  </td>
                  <td className="px-6 py-3 text-gray-500 whitespace-nowrap">
                    {s.started_at
                      ? new Date(s.started_at).toLocaleString("en-US", {
                          month: "short",
                          day: "numeric",
                          hour: "2-digit",
                          minute: "2-digit",
                        })
                      : "-"}
                  </td>
                  <td className="px-6 py-3 text-right">
                    {!isCurrent && (
                      <button
                        onClick={() => handleSwitch(s)}
                        className="inline-flex items-center gap-1 rounded-md bg-indigo-50 px-2.5 py-1 text-xs font-medium text-indigo-700 hover:bg-indigo-100 transition-colors"
                      >
                        Switch
                        <ArrowRight className="w-3 h-3" />
                      </button>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Main Export                                                         */
/* ------------------------------------------------------------------ */

const TERMINAL_STATES = new Set(["COMPLETED", "FAILED", "PARTIALLY_COMPLETED", "ARCHIVED"]);

export default function HomePage() {
  const session = useSessionStore((s) => s.currentSession);
  const setSession = useSessionStore((s) => s.setSession);
  const clearMessages = useSessionStore((s) => s.clearMessages);
  const navigate = useNavigate();

  // Fetch ALL sessions from the backend
  const { data: sessionsData, isLoading: sessionsLoading } = useSessions();
  const allSessions = sessionsData?.sessions ?? [];

  // Compute real stats from the backend data
  const stats = useMemo(() => {
    const total = allSessions.length;
    const completed = allSessions.filter((s) => s.status === "COMPLETED").length;
    const failed = allSessions.filter((s) => s.status === "FAILED" || s.status === "PARTIALLY_COMPLETED").length;
    const inProgress = allSessions.filter(
      (s) => !TERMINAL_STATES.has(s.status)
    ).length;
    return { total, completed, failed, inProgress };
  }, [allSessions]);

  const handleNewSession = () => {
    clearMessages();
    setSession(null);
    navigate("/onboarding");
  };

  return (
    <div className="max-w-5xl mx-auto py-8 px-4 space-y-8">
      {/* Page header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">
            Welcome to LaunchPad
          </h1>
          <p className="text-sm text-gray-500 mt-1">
            AI-powered employee onboarding &mdash; provision access, track
            progress, and manage approvals in one place.
          </p>
        </div>
        <button
          onClick={handleNewSession}
          className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-500 transition-colors shadow-sm"
        >
          <Plus className="w-4 h-4" />
          New Onboarding
        </button>
      </div>

      {/* Active session detail panel */}
      <ActiveSessionPanel />

      {/* Stats row — real data from backend */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <StatCard
          icon={<Users className="w-5 h-5 text-indigo-600" />}
          label="Total Sessions"
          value={stats.total}
          color="bg-indigo-50"
        />
        <StatCard
          icon={<CheckCircle2 className="w-5 h-5 text-green-600" />}
          label="Completed"
          value={stats.completed}
          color="bg-green-50"
        />
        <StatCard
          icon={<Clock className="w-5 h-5 text-amber-600" />}
          label="In Progress"
          value={stats.inProgress}
          color="bg-amber-50"
        />
        <StatCard
          icon={<AlertTriangle className="w-5 h-5 text-red-600" />}
          label="Failed"
          value={stats.failed}
          color="bg-red-50"
        />
      </div>

      {/* All sessions table */}
      <AllSessionsTable sessions={allSessions} isLoading={sessionsLoading} />

      {/* Session lookup */}
      <SessionLookup />

      {/* Quick actions */}
      <div>
        <h2 className="text-sm font-semibold text-gray-900 mb-3">
          Quick Actions
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          <QuickAction
            icon={<Rocket className="w-5 h-5 text-indigo-600" />}
            title={session ? "Continue Onboarding" : "Start New Onboarding"}
            description={
              session
                ? "Return to your active onboarding chat session"
                : "Begin a new employee onboarding session"
            }
            onClick={() => navigate("/onboarding")}
            accent="bg-indigo-50"
          />
          <QuickAction
            icon={<Zap className="w-5 h-5 text-violet-600" />}
            title="Access Launchpad"
            description="Request ServiceNow access for Confluence, GitHub, Jira"
            onClick={() => navigate("/access")}
            accent="bg-violet-50"
          />
          <QuickAction
            icon={<BookOpen className="w-5 h-5 text-teal-600" />}
            title="Access Guide"
            description="Step-by-step instructions for ServiceNow access requests"
            onClick={() => navigate("/access-guide")}
            accent="bg-teal-50"
          />
          <QuickAction
            icon={<ClipboardCheck className="w-5 h-5 text-green-600" />}
            title="View Progress"
            description="Check your onboarding checklist and completion status"
            onClick={() => navigate("/progress")}
            accent="bg-green-50"
          />
          <QuickAction
            icon={<Shield className="w-5 h-5 text-amber-600" />}
            title="Approval Queue"
            description="Review and decide on pending access requests"
            onClick={() => navigate("/manager/approvals")}
            accent="bg-amber-50"
          />
          <QuickAction
            icon={<MessageSquare className="w-5 h-5 text-sky-600" />}
            title="FAQ"
            description="Browse frequently asked questions about onboarding"
            onClick={() => navigate("/faq")}
            accent="bg-sky-50"
          />
          <QuickAction
            icon={<Terminal className="w-5 h-5 text-emerald-600" />}
            title="WSL Setup"
            description="Set up Windows Subsystem for Linux on your Dell laptop"
            onClick={() => navigate("/wsl-setup")}
            accent="bg-emerald-50"
          />
          <QuickAction
            icon={<Server className="w-5 h-5 text-purple-600" />}
            title="LabVM Setup"
            description="Reserve and manage development VMs via Nexus"
            onClick={() => navigate("/labvm-setup")}
            accent="bg-purple-50"
          />
        </div>
      </div>

      {/* Getting started guide (shown only when no sessions at all) */}
      {allSessions.length === 0 && !sessionsLoading && (
        <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-6">
          <h2 className="text-sm font-semibold text-gray-900 mb-3">
            Getting Started
          </h2>
          <ol className="space-y-3 text-sm text-gray-600">
            <li className="flex items-start gap-3">
              <span className="flex items-center justify-center w-6 h-6 rounded-full bg-indigo-100 text-indigo-700 text-xs font-bold shrink-0">
                1
              </span>
              <span>
                <strong className="text-gray-900">Start a session</strong>{" "}
                &mdash; Click &ldquo;New Onboarding&rdquo; and fill in the
                employee details.
              </span>
            </li>
            <li className="flex items-start gap-3">
              <span className="flex items-center justify-center w-6 h-6 rounded-full bg-indigo-100 text-indigo-700 text-xs font-bold shrink-0">
                2
              </span>
              <span>
                <strong className="text-gray-900">Chat with the agent</strong>{" "}
                &mdash; The CrewAI Orchestrator Agent will confirm details and
                determine required access based on role and business unit.
              </span>
            </li>
            <li className="flex items-start gap-3">
              <span className="flex items-center justify-center w-6 h-6 rounded-full bg-indigo-100 text-indigo-700 text-xs font-bold shrink-0">
                3
              </span>
              <span>
                <strong className="text-gray-900">Run onboarding</strong>{" "}
                &mdash; Trigger the CrewAI agent pipeline to provision access
                across GitHub, IAM, VMs, and more. The Compliance Agent
                validates each grant, then the Provisioning Agent executes
                them.
              </span>
            </li>
            <li className="flex items-start gap-3">
              <span className="flex items-center justify-center w-6 h-6 rounded-full bg-indigo-100 text-indigo-700 text-xs font-bold shrink-0">
                4
              </span>
              <span>
                <strong className="text-gray-900">Track progress</strong>{" "}
                &mdash; Monitor your checklist, handle approvals, and verify
                everything is set up.
              </span>
            </li>
          </ol>
        </div>
      )}
    </div>
  );
}
