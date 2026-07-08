import { useState, useMemo } from "react";
import { Shield, Check, X, Mail, MessageSquare, Clock, RefreshCw } from "lucide-react";
import { useAuthStore } from "@/stores";
import { useApprovals, useDecideApproval } from "@/hooks/queries";
import { useRealtimeEvents } from "@/hooks/useRealtimeEvents";
import { StatusBadge, Spinner, EmptyState } from "@/components/shared/StatusBadge";
import type { Approval } from "@/types";

/* ------------------------------------------------------------------ */
/*  Helpers                                                            */
/* ------------------------------------------------------------------ */

function relativeTime(iso: string): string {
  const now = Date.now();
  const target = new Date(iso).getTime();
  const diffMs = target - now;
  const absDiff = Math.abs(diffMs);

  const minutes = Math.round(absDiff / 60_000);
  const hours = Math.round(absDiff / 3_600_000);
  const days = Math.round(absDiff / 86_400_000);

  const label =
    minutes < 1
      ? "just now"
      : minutes < 60
        ? `${minutes}m`
        : hours < 24
          ? `${hours}h`
          : `${days}d`;

  if (label === "just now") return label;
  return diffMs >= 0 ? `in ${label}` : `${label} ago`;
}

const escalationColor: Record<number, { bg: string; text: string }> = {
  1: { bg: "bg-sky-100", text: "text-sky-700" },
  2: { bg: "bg-amber-100", text: "text-amber-700" },
  3: { bg: "bg-red-100", text: "text-red-700" },
};

function EscalationBadge({ level }: { level: number }) {
  const colors = escalationColor[level] ?? { bg: "bg-gray-100", text: "text-gray-700" };
  return (
    <span
      className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-semibold ${colors.bg} ${colors.text}`}
    >
      Level {level}
    </span>
  );
}

/* ------------------------------------------------------------------ */
/*  Inline action row                                                  */
/* ------------------------------------------------------------------ */

interface ActionCellProps {
  approval: Approval;
  onDecide: (id: string, decision: "approved" | "rejected", note?: string) => void;
  isDeciding: boolean;
}

function ActionCell({ approval, onDecide, isDeciding }: ActionCellProps) {
  const [activeAction, setActiveAction] = useState<"approved" | "rejected" | null>(null);
  const [note, setNote] = useState("");

  if (approval.status !== "pending") {
    return <StatusBadge status={approval.status} />;
  }

  /* Note input mode */
  if (activeAction) {
    return (
      <div className="flex items-center gap-2">
        <div className="relative flex-1">
          <MessageSquare className="pointer-events-none absolute left-2 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-gray-400" />
          <input
            type="text"
            placeholder="Add a note (optional)..."
            value={note}
            onChange={(e) => setNote(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                onDecide(approval.id, activeAction, note || undefined);
              }
            }}
            className="w-full rounded-md border border-gray-300 py-1 pl-7 pr-2 text-xs focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500 outline-none"
            autoFocus
          />
        </div>
        <button
          disabled={isDeciding}
          onClick={() => onDecide(approval.id, activeAction, note || undefined)}
          className={`rounded-md px-2.5 py-1 text-xs font-medium text-white disabled:opacity-50 ${
            activeAction === "approved"
              ? "bg-green-600 hover:bg-green-700"
              : "bg-red-600 hover:bg-red-700"
          }`}
        >
          {isDeciding ? <Spinner className="h-3.5 w-3.5 text-white" /> : "Confirm"}
        </button>
        <button
          onClick={() => {
            setActiveAction(null);
            setNote("");
          }}
          className="rounded-md px-2 py-1 text-xs font-medium text-gray-600 hover:bg-gray-100"
        >
          Cancel
        </button>
      </div>
    );
  }

  /* Default buttons */
  return (
    <div className="flex items-center gap-2">
      <button
        onClick={() => setActiveAction("approved")}
        className="inline-flex items-center gap-1 rounded-md bg-green-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-green-700 transition-colors"
      >
        <Check className="h-3.5 w-3.5" />
        Approve
      </button>
      <button
        onClick={() => setActiveAction("rejected")}
        className="inline-flex items-center gap-1 rounded-md bg-red-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-red-700 transition-colors"
      >
        <X className="h-3.5 w-3.5" />
        Reject
      </button>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Main component                                                     */
/* ------------------------------------------------------------------ */

export default function ApprovalQueue() {
  const { email: storeEmail, setEmail } = useAuthStore();
  const [localEmail, setLocalEmail] = useState(storeEmail);

  /* Keep query email in sync – only fire query when user explicitly applies */
  const [queryEmail, setQueryEmail] = useState(storeEmail);

  const { data: approvals, isLoading, isError, error, refetch, isFetching } = useApprovals(queryEmail || undefined);
  const decide = useDecideApproval();

  // Real-time: subscribe to approval events for this approver.
  // The hook auto-invalidates React Query 'approvals' cache on
  // approval_request / approval_decision events.
  useRealtimeEvents({
    topics: queryEmail ? [`approvals:${queryEmail}`] : [],
    enabled: !!queryEmail,
  });

  /* Apply email change */
  const applyEmail = () => {
    const trimmed = localEmail.trim();
    if (!trimmed) return;
    setEmail(trimmed);
    setQueryEmail(trimmed);
  };

  /* Sort: escalation desc, then created_at asc */
  const sorted = useMemo(() => {
    if (!approvals) return [];
    return [...approvals].sort((a, b) => {
      if (b.escalation_level !== a.escalation_level) return b.escalation_level - a.escalation_level;
      const aTime = a.created_at ? new Date(a.created_at).getTime() : 0;
      const bTime = b.created_at ? new Date(b.created_at).getTime() : 0;
      return aTime - bTime;
    });
  }, [approvals]);

  const handleDecide = (id: string, decision: "approved" | "rejected", note?: string) => {
    decide.mutate({ requestId: id, decision, note });
  };

  /* Sync local email when store email changes externally */
  const storeEmailRef = storeEmail;
  if (storeEmailRef && !queryEmail) {
    setLocalEmail(storeEmailRef);
    setQueryEmail(storeEmailRef);
  }

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold text-gray-900 flex items-center gap-2">
          <Shield className="h-5 w-5 text-indigo-600" />
          Approval Queue
        </h2>
        <div className="flex items-center gap-2">
          {queryEmail && (
            <button
              onClick={() => refetch()}
              disabled={isFetching}
              className="inline-flex items-center gap-1.5 rounded-lg border border-gray-300 bg-white px-3 py-1.5 text-xs font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-50 transition-colors shadow-sm"
              title="Refresh approvals"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isFetching ? "animate-spin" : ""}`} />
              Refresh
            </button>
          )}
          {sorted.length > 0 && (
            <span className="text-xs text-gray-500">
              {sorted.filter((a) => a.status === "pending").length} pending
            </span>
          )}
        </div>
      </div>

      {/* Email input bar */}
      <div className="flex items-center gap-2 rounded-lg border border-gray-200 bg-gray-50 px-3 py-2">
        <Mail className="h-4 w-4 text-gray-400 shrink-0" />
        <input
          type="email"
          placeholder="Approver email..."
          value={localEmail}
          onChange={(e) => setLocalEmail(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") applyEmail();
          }}
          className="flex-1 bg-transparent text-sm text-gray-800 placeholder:text-gray-400 outline-none"
        />
        <button
          onClick={applyEmail}
          disabled={!localEmail.trim()}
          className="rounded-md bg-indigo-600 px-3 py-1 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-40 transition-colors"
        >
          Load
        </button>
      </div>

      {/* States */}
      {isLoading && (
        <div className="flex justify-center py-10">
          <Spinner className="h-6 w-6 text-indigo-600" />
        </div>
      )}

      {isError && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {(error as Error)?.message ?? "Failed to load approvals."}
        </div>
      )}

      {!isLoading && !isError && sorted.length === 0 && queryEmail && (
        <EmptyState
          icon={<Shield className="h-10 w-10" />}
          title="No approval requests"
          description={`No approvals found for ${queryEmail}.`}
        />
      )}

      {!isLoading && !isError && !queryEmail && (
        <EmptyState
          icon={<Shield className="h-10 w-10" />}
          title="Enter your email"
          description="Provide an approver email to load pending requests."
        />
      )}

      {/* Table */}
      {sorted.length > 0 && (
        <div className="overflow-x-auto rounded-lg border border-gray-200">
          <table className="min-w-full divide-y divide-gray-200 text-sm">
            <thead className="bg-gray-50">
              <tr>
                <th className="px-3 py-2 text-left text-xs font-medium uppercase tracking-wider text-gray-500">
                  Resource
                </th>
                <th className="px-3 py-2 text-left text-xs font-medium uppercase tracking-wider text-gray-500">
                  Access
                </th>
                <th className="px-3 py-2 text-left text-xs font-medium uppercase tracking-wider text-gray-500">
                  Escalation
                </th>
                <th className="px-3 py-2 text-left text-xs font-medium uppercase tracking-wider text-gray-500">
                  Status
                </th>
                <th className="px-3 py-2 text-left text-xs font-medium uppercase tracking-wider text-gray-500">
                  Justification
                </th>
                <th className="px-3 py-2 text-left text-xs font-medium uppercase tracking-wider text-gray-500">
                  <span className="flex items-center gap-1">
                    <Clock className="h-3 w-3" />
                    Expires
                  </span>
                </th>
                <th className="px-3 py-2 text-left text-xs font-medium uppercase tracking-wider text-gray-500">
                  Actions
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100 bg-white">
              {sorted.map((a) => (
                <tr
                  key={a.id}
                  className={`${
                    a.status === "pending"
                      ? "hover:bg-indigo-50/40"
                      : "opacity-60"
                  } transition-colors`}
                >
                  {/* Resource */}
                  <td className="whitespace-nowrap px-3 py-2.5">
                    <div className="font-medium text-gray-900">{a.resource_type}</div>
                    <div className="text-xs text-gray-500 font-mono">{a.resource_id}</div>
                  </td>

                  {/* Access level */}
                  <td className="whitespace-nowrap px-3 py-2.5">
                    <span className="inline-flex items-center rounded-md bg-indigo-50 px-2 py-0.5 text-xs font-medium text-indigo-700">
                      {a.access_level}
                    </span>
                  </td>

                  {/* Escalation */}
                  <td className="whitespace-nowrap px-3 py-2.5">
                    <EscalationBadge level={a.escalation_level} />
                  </td>

                  {/* Status */}
                  <td className="whitespace-nowrap px-3 py-2.5">
                    <StatusBadge status={a.status} />
                  </td>

                  {/* Justification */}
                  <td className="max-w-[200px] truncate px-3 py-2.5 text-gray-600" title={a.justification ?? ""}>
                    {a.justification || <span className="italic text-gray-400">--</span>}
                  </td>

                  {/* Expires */}
                  <td className="whitespace-nowrap px-3 py-2.5 text-gray-600">
                    {relativeTime(a.expires_at)}
                  </td>

                  {/* Actions */}
                  <td className="whitespace-nowrap px-3 py-2.5 min-w-[260px]">
                    <ActionCell
                      approval={a}
                      onDecide={handleDecide}
                      isDeciding={decide.isPending}
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
