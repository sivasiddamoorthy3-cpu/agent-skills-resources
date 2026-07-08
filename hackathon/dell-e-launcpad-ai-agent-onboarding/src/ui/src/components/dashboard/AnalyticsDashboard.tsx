import { useMemo } from "react";
import {
  BarChart3,
  Clock,
  Users,
  CheckCircle2,
  AlertTriangle,
  RefreshCw,
} from "lucide-react";
import { useSessions } from "@/hooks/queries";
import { Spinner, EmptyState } from "@/components/shared/StatusBadge";
import type { Session } from "@/types";

/* ------------------------------------------------------------------ */
/*  Helpers                                                             */
/* ------------------------------------------------------------------ */

const TERMINAL_STATES = new Set([
  "COMPLETED",
  "FAILED",
  "PARTIALLY_COMPLETED",
  "ARCHIVED",
]);

function durationBetween(
  start: string | null,
  end: string | null
): number | null {
  if (!start) return null;
  const s = new Date(start).getTime();
  const e = end ? new Date(end).getTime() : Date.now();
  const diff = e - s;
  return diff > 0 ? diff : null;
}

function formatDuration(ms: number): string {
  if (ms < 60_000) return `${Math.round(ms / 1000)}s`;
  if (ms < 3_600_000) return `${(ms / 60_000).toFixed(1)}m`;
  return `${(ms / 3_600_000).toFixed(1)}h`;
}

function weekLabel(date: Date): string {
  const start = new Date(date);
  start.setDate(start.getDate() - start.getDay());
  return start.toLocaleDateString("en-US", { month: "short", day: "numeric" });
}

/* ------------------------------------------------------------------ */
/*  Stat Card                                                          */
/* ------------------------------------------------------------------ */

function MetricCard({
  icon,
  label,
  value,
  color,
  bg,
  sub,
}: {
  icon: React.ReactNode;
  label: string;
  value: string | number;
  color: string;
  bg: string;
  sub?: string;
}) {
  return (
    <div className="bg-white rounded-xl border border-gray-200 p-5">
      <div className="flex items-center gap-3 mb-3">
        <div className={`p-2 ${bg} rounded-lg`}>{icon}</div>
      </div>
      <p className="text-2xl font-semibold text-gray-900">{value}</p>
      <p className="text-xs text-gray-500 mt-1">{label}</p>
      {sub && <p className={`text-xs ${color} mt-2`}>{sub}</p>}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Weekly Chart                                                        */
/* ------------------------------------------------------------------ */

interface WeekBucket {
  label: string;
  sessions: number;
  completed: number;
}

function WeeklyChart({ buckets }: { buckets: WeekBucket[] }) {
  const max = Math.max(...buckets.map((b) => b.sessions), 1);

  return (
    <div className="bg-white rounded-xl border border-gray-200 p-6">
      <div className="flex items-center gap-2 mb-4">
        <BarChart3 className="h-5 w-5 text-gray-400" />
        <h2 className="text-lg font-medium text-gray-900">Weekly Sessions</h2>
      </div>
      {buckets.length === 0 ? (
        <p className="text-sm text-gray-400 py-4 text-center">
          No session data to chart yet.
        </p>
      ) : (
        <div className="space-y-3">
          {buckets.map((d) => (
            <div key={d.label} className="flex items-center gap-3">
              <span className="text-xs text-gray-500 w-20 truncate">
                {d.label}
              </span>
              <div className="flex-1 flex items-center gap-2">
                <div className="flex-1 h-6 bg-gray-50 rounded overflow-hidden relative">
                  <div
                    className="h-full bg-indigo-500 rounded"
                    style={{ width: `${(d.sessions / max) * 100}%` }}
                  />
                  <div
                    className="h-full bg-green-400 rounded absolute top-0 left-0"
                    style={{
                      width: `${(d.completed / max) * 100}%`,
                      opacity: 0.6,
                    }}
                  />
                </div>
                <span className="text-xs text-gray-600 w-16 text-right">
                  {d.completed}/{d.sessions}
                </span>
              </div>
            </div>
          ))}
        </div>
      )}
      <div className="flex items-center gap-4 mt-4 text-xs text-gray-500">
        <span className="flex items-center gap-1">
          <span className="w-3 h-3 rounded bg-indigo-500 inline-block" /> Total
        </span>
        <span className="flex items-center gap-1">
          <span className="w-3 h-3 rounded bg-green-400 inline-block opacity-60" />{" "}
          Completed
        </span>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Status Breakdown                                                    */
/* ------------------------------------------------------------------ */

function StatusBreakdown({ sessions }: { sessions: Session[] }) {
  const breakdown = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const s of sessions) {
      counts[s.status] = (counts[s.status] || 0) + 1;
    }
    return Object.entries(counts)
      .sort((a, b) => b[1] - a[1])
      .map(([status, count]) => ({ status, count }));
  }, [sessions]);

  const total = sessions.length || 1;

  const statusColors: Record<string, string> = {
    COMPLETED: "bg-green-500",
    FAILED: "bg-red-500",
    PARTIALLY_COMPLETED: "bg-yellow-500",
    PROVISIONING: "bg-cyan-500",
    INITIATED: "bg-slate-400",
    PROFILING: "bg-blue-500",
    POLICY_LOOKUP: "bg-indigo-500",
    APPROVAL_PENDING: "bg-amber-500",
    VERIFICATION: "bg-teal-500",
    ARCHIVED: "bg-gray-400",
  };

  return (
    <div className="bg-white rounded-xl border border-gray-200 p-6">
      <h2 className="text-lg font-medium text-gray-900 mb-4">
        Session Status Breakdown
      </h2>
      {breakdown.length === 0 ? (
        <p className="text-sm text-gray-400 py-4 text-center">
          No sessions yet.
        </p>
      ) : (
        <div className="space-y-4">
          {breakdown.map(({ status, count }) => (
            <div key={status} className="flex items-center justify-between">
              <span className="text-sm text-gray-700 w-40 truncate">
                {status.replace(/_/g, " ")}
              </span>
              <div className="flex-1 mx-4 h-2 bg-gray-100 rounded-full overflow-hidden">
                <div
                  className={`h-full rounded-full ${statusColors[status] ?? "bg-gray-400"}`}
                  style={{ width: `${(count / total) * 100}%` }}
                />
              </div>
              <span className="text-xs text-gray-500 w-12 text-right">
                {count}
              </span>
              <span className="text-xs text-gray-400 w-12 text-right">
                {Math.round((count / total) * 100)}%
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Main Export                                                         */
/* ------------------------------------------------------------------ */

export function AnalyticsDashboard() {
  const { data: sessionsData, isLoading, refetch, isFetching } = useSessions();
  const sessions = sessionsData?.sessions ?? [];

  const stats = useMemo(() => {
    const total = sessions.length;
    const completed = sessions.filter((s) => s.status === "COMPLETED").length;
    const failed = sessions.filter(
      (s) => s.status === "FAILED" || s.status === "PARTIALLY_COMPLETED"
    ).length;
    const inProgress = sessions.filter(
      (s) => !TERMINAL_STATES.has(s.status)
    ).length;

    // Compute average onboarding duration for completed sessions
    const durations = sessions
      .filter((s) => s.status === "COMPLETED")
      .map((s) => durationBetween(s.started_at, s.completed_at))
      .filter((d): d is number => d !== null);
    const avgDuration =
      durations.length > 0
        ? durations.reduce((a, b) => a + b, 0) / durations.length
        : null;

    const completionRate =
      total > 0 ? Math.round((completed / total) * 100) : 0;

    return { total, completed, failed, inProgress, avgDuration, completionRate };
  }, [sessions]);

  // Build weekly buckets from session data (last 4 weeks)
  const weeklyBuckets = useMemo(() => {
    const now = new Date();
    const buckets: WeekBucket[] = [];

    for (let i = 3; i >= 0; i--) {
      const weekStart = new Date(now);
      weekStart.setDate(weekStart.getDate() - weekStart.getDay() - i * 7);
      weekStart.setHours(0, 0, 0, 0);
      const weekEnd = new Date(weekStart);
      weekEnd.setDate(weekEnd.getDate() + 7);

      const inWeek = sessions.filter((s) => {
        if (!s.started_at) return false;
        const d = new Date(s.started_at);
        return d >= weekStart && d < weekEnd;
      });

      buckets.push({
        label: weekLabel(weekStart),
        sessions: inWeek.length,
        completed: inWeek.filter((s) => s.status === "COMPLETED").length,
      });
    }

    return buckets;
  }, [sessions]);

  if (isLoading) {
    return (
      <div className="flex items-center justify-center py-24">
        <Spinner className="h-8 w-8 text-indigo-600" />
      </div>
    );
  }

  if (sessions.length === 0) {
    return (
      <div className="p-8">
        <h1 className="text-2xl font-semibold text-gray-900 mb-6">
          Analytics Dashboard
        </h1>
        <EmptyState
          icon={<BarChart3 className="w-10 h-10" />}
          title="No analytics data yet"
          description="Analytics will appear once onboarding sessions are created."
        />
      </div>
    );
  }

  return (
    <div className="p-8 max-w-6xl mx-auto">
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-2xl font-semibold text-gray-900">
          Analytics Dashboard
        </h1>
        <button
          onClick={() => refetch()}
          disabled={isFetching}
          className="inline-flex items-center gap-1.5 rounded-lg border border-gray-300 bg-white px-3 py-1.5 text-xs font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-50 transition-colors shadow-sm"
        >
          <RefreshCw
            className={`w-3.5 h-3.5 ${isFetching ? "animate-spin" : ""}`}
          />
          Refresh
        </button>
      </div>

      {/* Metrics row */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
        <MetricCard
          icon={<Users className="h-5 w-5 text-indigo-600" />}
          label="Total Sessions"
          value={stats.total}
          color="text-indigo-600"
          bg="bg-indigo-50"
        />
        <MetricCard
          icon={<CheckCircle2 className="h-5 w-5 text-green-600" />}
          label="Completion Rate"
          value={`${stats.completionRate}%`}
          color="text-green-600"
          bg="bg-green-50"
          sub={`${stats.completed} completed`}
        />
        <MetricCard
          icon={<AlertTriangle className="h-5 w-5 text-red-600" />}
          label="Failed / Partial"
          value={stats.failed}
          color="text-red-600"
          bg="bg-red-50"
        />
        <MetricCard
          icon={<Clock className="h-5 w-5 text-amber-600" />}
          label="Avg. Onboarding Time"
          value={stats.avgDuration ? formatDuration(stats.avgDuration) : "--"}
          color="text-amber-600"
          bg="bg-amber-50"
          sub={stats.inProgress > 0 ? `${stats.inProgress} in progress` : undefined}
        />
      </div>

      {/* Charts row */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <WeeklyChart buckets={weeklyBuckets} />
        <StatusBreakdown sessions={sessions} />
      </div>
    </div>
  );
}
