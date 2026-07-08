import { useMemo, useState, useEffect } from "react";
import {
  UserCircle,
  Building2,
  CalendarDays,
  CheckCircle2,
  Circle,
  ClipboardList,
  ShieldCheck,
  AlertCircle,
  RefreshCw,
  Copy,
  Hash,
} from "lucide-react";
import { useSessionStore, useAuthStore } from "@/stores";
import { useSession, useChecklist, useCompleteChecklistItem } from "@/hooks/queries";
import { useRealtimeEvents } from "@/hooks/useRealtimeEvents";
import { StatusBadge, Spinner, EmptyState } from "@/components/shared/StatusBadge";
import { ConnectionStatus } from "@/components/shared/ConnectionStatus";
import type { ChecklistItem } from "@/types";

/* ------------------------------------------------------------------ */
/*  Circular Progress Ring                                             */
/* ------------------------------------------------------------------ */

function CircularProgress({
  percentage,
  completed,
  total,
}: {
  percentage: number;
  completed: number;
  total: number;
}) {
  const radius = 54;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference - (percentage / 100) * circumference;

  return (
    <div className="flex flex-col items-center gap-2">
      <div className="relative w-32 h-32">
        <svg className="w-32 h-32 -rotate-90" viewBox="0 0 120 120">
          {/* Background ring */}
          <circle
            cx="60"
            cy="60"
            r={radius}
            fill="none"
            stroke="#e5e7eb"
            strokeWidth="10"
          />
          {/* Progress ring */}
          <circle
            cx="60"
            cy="60"
            r={radius}
            fill="none"
            stroke="#6366f1"
            strokeWidth="10"
            strokeLinecap="round"
            strokeDasharray={circumference}
            strokeDashoffset={offset}
            className="transition-all duration-700 ease-out"
          />
        </svg>
        {/* Centre text */}
        <div className="absolute inset-0 flex flex-col items-center justify-center">
          <span className="text-2xl font-bold text-gray-900">
            {Math.round(percentage)}%
          </span>
          <span className="text-xs text-gray-500">
            {completed}/{total}
          </span>
        </div>
      </div>
      <p className="text-sm font-medium text-gray-600">Checklist Progress</p>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Session Info Card                                                  */
/* ------------------------------------------------------------------ */

function SessionInfoCard() {
  const session = useSessionStore((s) => s.currentSession)!;
  const [copied, setCopied] = useState(false);

  const copyId = () => {
    navigator.clipboard.writeText(session.id);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  const startedFormatted = session.started_at
    ? new Date(session.started_at).toLocaleDateString("en-US", {
        weekday: "short",
        month: "short",
        day: "numeric",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      })
    : "Not started yet";

  return (
    <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-6">
      <h3 className="text-sm font-semibold text-gray-900 mb-4 flex items-center gap-2">
        <UserCircle className="w-4 h-4 text-indigo-600" />
        Session Info
      </h3>

      <dl className="grid grid-cols-2 gap-x-6 gap-y-4 text-sm">
        <div className="col-span-2">
          <dt className="text-gray-500 flex items-center gap-1">
            <Hash className="w-3.5 h-3.5" /> Session ID
          </dt>
          <dd className="font-medium text-gray-900 mt-0.5 flex items-center gap-2">
            <code className="text-xs font-mono bg-gray-100 px-2 py-0.5 rounded">
              {session.id}
            </code>
            <button
              onClick={copyId}
              className="text-gray-400 hover:text-indigo-600 transition-colors"
              title="Copy session ID"
            >
              {copied ? (
                <CheckCircle2 className="w-3.5 h-3.5 text-green-600" />
              ) : (
                <Copy className="w-3.5 h-3.5" />
              )}
            </button>
          </dd>
        </div>
        <div>
          <dt className="text-gray-500">Employee</dt>
          <dd className="font-medium text-gray-900 mt-0.5">
            {session.employee_id}
          </dd>
        </div>
        <div>
          <dt className="text-gray-500">Email</dt>
          <dd className="font-medium text-gray-900 mt-0.5 truncate">
            {session.email}
          </dd>
        </div>
        <div>
          <dt className="text-gray-500 flex items-center gap-1">
            <ShieldCheck className="w-3.5 h-3.5" /> Role
          </dt>
          <dd className="font-medium text-gray-900 mt-0.5 capitalize">
            {session.role.replace(/-/g, " ")}
          </dd>
        </div>
        <div>
          <dt className="text-gray-500 flex items-center gap-1">
            <Building2 className="w-3.5 h-3.5" /> Business Unit
          </dt>
          <dd className="font-medium text-gray-900 mt-0.5">
            {session.business_unit}
          </dd>
        </div>
        <div>
          <dt className="text-gray-500">Status</dt>
          <dd className="mt-0.5">
            <StatusBadge status={session.status} />
          </dd>
        </div>
        <div>
          <dt className="text-gray-500 flex items-center gap-1">
            <CalendarDays className="w-3.5 h-3.5" /> Started At
          </dt>
          <dd className="font-medium text-gray-900 mt-0.5">
            {startedFormatted}
          </dd>
        </div>
        {session.team && (
          <div className="col-span-2">
            <dt className="text-gray-500">Team</dt>
            <dd className="font-medium text-gray-900 mt-0.5">
              {session.team}
            </dd>
          </div>
        )}
      </dl>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Checklist Table                                                    */
/* ------------------------------------------------------------------ */

function statusIcon(status: string) {
  switch (status.toLowerCase()) {
    case "completed":
    case "complete":
      return <CheckCircle2 className="w-4 h-4 text-green-600" />;
    case "failed":
      return <AlertCircle className="w-4 h-4 text-red-500" />;
    default:
      return <Circle className="w-4 h-4 text-gray-400" />;
  }
}

function ChecklistTable({
  items,
  sessionId,
}: {
  items: ChecklistItem[];
  sessionId: string;
}) {
  const { email } = useAuthStore();
  const completeMutation = useCompleteChecklistItem(sessionId);

  // Group items by category
  const grouped = useMemo(() => {
    const map = new Map<string, ChecklistItem[]>();
    for (const item of items) {
      const cat = item.category || "General";
      if (!map.has(cat)) map.set(cat, []);
      map.get(cat)!.push(item);
    }
    return map;
  }, [items]);

  const isComplete = (status: string) =>
    status.toLowerCase() === "completed" || status.toLowerCase() === "complete";

  return (
    <div className="bg-white rounded-xl border border-gray-200 shadow-sm overflow-hidden">
      <div className="px-6 py-4 border-b border-gray-100">
        <h3 className="text-sm font-semibold text-gray-900 flex items-center gap-2">
          <ClipboardList className="w-4 h-4 text-indigo-600" />
          Checklist Items
        </h3>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="bg-gray-50 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
              <th className="px-6 py-3">Item</th>
              <th className="px-6 py-3">Status</th>
              <th className="px-6 py-3 text-center">Required</th>
              <th className="px-6 py-3">Verified By</th>
              <th className="px-6 py-3">Notes</th>
              <th className="px-6 py-3 text-right">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {[...grouped.entries()].map(([category, categoryItems]) => (
              <>
                {/* Category header row */}
                <tr key={`cat-${category}`} className="bg-gray-50/60">
                  <td
                    colSpan={6}
                    className="px-6 py-2 text-xs font-semibold text-gray-500 uppercase tracking-wider"
                  >
                    {category}
                  </td>
                </tr>

                {categoryItems.map((item) => (
                  <tr
                    key={item.id}
                    className={`hover:bg-gray-50 transition-colors ${
                      isComplete(item.status) ? "opacity-70" : ""
                    }`}
                  >
                    {/* Item name */}
                    <td className="px-6 py-3 font-medium text-gray-900">
                      {item.item_name}
                    </td>

                    {/* Status */}
                    <td className="px-6 py-3">
                      <span className="inline-flex items-center gap-1.5">
                        {statusIcon(item.status)}
                        <StatusBadge status={item.status} />
                      </span>
                    </td>

                    {/* Required */}
                    <td className="px-6 py-3 text-center">
                      {item.is_required ? (
                        <span className="inline-flex items-center justify-center w-5 h-5 rounded-full bg-red-100 text-red-600 text-xs font-bold">
                          !
                        </span>
                      ) : (
                        <span className="text-gray-400 text-xs">--</span>
                      )}
                    </td>

                    {/* Verified By */}
                    <td className="px-6 py-3 text-gray-600 truncate max-w-[10rem]">
                      {item.verified_by || (
                        <span className="text-gray-300">--</span>
                      )}
                    </td>

                    {/* Notes */}
                    <td className="px-6 py-3 text-gray-500 truncate max-w-[12rem]">
                      {item.notes || (
                        <span className="text-gray-300">--</span>
                      )}
                    </td>

                    {/* Action */}
                    <td className="px-6 py-3 text-right">
                      {!isComplete(item.status) ? (
                        <button
                          onClick={() =>
                            completeMutation.mutate({
                              itemId: item.id,
                              verifiedBy: email || "ui-user",
                            })
                          }
                          disabled={
                            completeMutation.isPending &&
                            completeMutation.variables?.itemId === item.id
                          }
                          className="inline-flex items-center gap-1 rounded-md bg-indigo-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-indigo-500 disabled:opacity-50 transition-colors shadow-sm"
                        >
                          {completeMutation.isPending &&
                          completeMutation.variables?.itemId === item.id ? (
                            <Spinner className="w-3 h-3 text-white" />
                          ) : (
                            <CheckCircle2 className="w-3 h-3" />
                          )}
                          Mark Complete
                        </button>
                      ) : (
                        <span className="text-xs text-green-600 font-medium">
                          Done
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </>
            ))}
          </tbody>
        </table>
      </div>

      {/* Mutation error */}
      {completeMutation.isError && (
        <div className="px-6 py-2 bg-red-50 border-t border-red-200">
          <p className="text-xs text-red-600">
            {(completeMutation.error as Error).message}
          </p>
        </div>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Main Export                                                         */
/* ------------------------------------------------------------------ */

export default function ProgressDashboard() {
  const session = useSessionStore((s) => s.currentSession);
  const setSession = useSessionStore((s) => s.setSession);
  const sessionId = session?.id;

  const sessionQuery = useSession(sessionId);
  const checklistQuery = useChecklist(sessionId);

  // Sync live session status back to the store
  useEffect(() => {
    if (sessionQuery.data && session) {
      if (sessionQuery.data.status !== session.status) {
        setSession(sessionQuery.data);
      }
    }
  }, [sessionQuery.data, session, setSession]);

  // Subscribe to real-time events for this session
  const { connectionStatus } = useRealtimeEvents({
    topics: sessionId ? [`session:${sessionId}`] : [],
    enabled: !!sessionId,
  });

  // If no session exists, show empty state
  if (!session) {
    return (
      <EmptyState
        icon={<ClipboardList className="w-10 h-10" />}
        title="No active session"
        description="Start an onboarding session first to view progress."
      />
    );
  }

  const isLoading = sessionQuery.isLoading || checklistQuery.isLoading;
  const progress = checklistQuery.data;

  return (
    <div className="max-w-5xl mx-auto space-y-6 py-6">
      {/* Page header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-lg font-bold text-gray-900">
            Onboarding Progress
          </h1>
          <p className="text-sm text-gray-500 mt-0.5">
            Track your onboarding checklist and session details
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => {
              sessionQuery.refetch();
              checklistQuery.refetch();
            }}
            disabled={sessionQuery.isFetching || checklistQuery.isFetching}
            className="inline-flex items-center gap-1.5 rounded-lg border border-gray-300 bg-white px-3 py-1.5 text-xs font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-50 transition-colors shadow-sm"
            title="Refresh data"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${sessionQuery.isFetching || checklistQuery.isFetching ? "animate-spin" : ""}`} />
            Refresh
          </button>
          <ConnectionStatus status={connectionStatus} />
        </div>
      </div>

      {isLoading ? (
        <div className="flex items-center justify-center py-20">
          <Spinner className="text-indigo-600 w-8 h-8" />
        </div>
      ) : (
        <>
          {/* Top row: Session Info + Progress Ring */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
            <div className="md:col-span-2">
              <SessionInfoCard />
            </div>
            <div className="flex items-center justify-center bg-white rounded-xl border border-gray-200 shadow-sm p-6">
              {progress ? (
                <CircularProgress
                  percentage={progress.percentage}
                  completed={progress.completed}
                  total={progress.total}
                />
              ) : (
                <div className="text-center text-sm text-gray-400">
                  No checklist data
                </div>
              )}
            </div>
          </div>

          {/* Checklist table */}
          {progress && progress.items.length > 0 ? (
            <ChecklistTable items={progress.items} sessionId={session.id} />
          ) : (
            <EmptyState
              icon={<ClipboardList className="w-8 h-8" />}
              title="No checklist items yet"
              description="Checklist items will appear once onboarding progresses."
            />
          )}
        </>
      )}
    </div>
  );
}
