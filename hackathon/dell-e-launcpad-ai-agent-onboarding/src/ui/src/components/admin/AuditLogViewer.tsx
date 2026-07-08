import { Fragment, useState, useMemo, useCallback } from "react";
import {
  Search,
  Download,
  ChevronDown,
  ChevronRight,
  Copy,
  Check,
  FileText,
  ChevronLeft,
} from "lucide-react";
import { useAuditLog } from "@/hooks/queries";
import { useRealtimeEvents } from "@/hooks/useRealtimeEvents";
import { api } from "@/lib/api";
import { Spinner, EmptyState } from "@/components/shared/StatusBadge";
import type { AuditLogEntry } from "@/types";

const PAGE_SIZE = 25;

const statusColors: Record<string, { bg: string; text: string }> = {
  success: { bg: "bg-green-100", text: "text-green-700" },
  completed: { bg: "bg-green-100", text: "text-green-700" },
  failed: { bg: "bg-red-100", text: "text-red-700" },
  error: { bg: "bg-red-100", text: "text-red-700" },
  pending: { bg: "bg-yellow-100", text: "text-yellow-700" },
  in_progress: { bg: "bg-blue-100", text: "text-blue-700" },
  rolled_back: { bg: "bg-purple-100", text: "text-purple-700" },
};

function AuditStatusBadge({ status }: { status: string }) {
  const colors = statusColors[status] ?? {
    bg: "bg-gray-100",
    text: "text-gray-600",
  };
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium ${colors.bg} ${colors.text}`}
    >
      {status}
    </span>
  );
}

function TruncatedId({
  value,
  maxLen = 12,
}: {
  value: string;
  maxLen?: number;
}) {
  const [copied, setCopied] = useState(false);
  const display =
    value.length > maxLen ? value.slice(0, maxLen) + "\u2026" : value;

  const copy = useCallback(() => {
    navigator.clipboard.writeText(value).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    });
  }, [value]);

  return (
    <span className="inline-flex items-center gap-1 font-mono text-xs">
      <span title={value}>{display}</span>
      <button
        type="button"
        onClick={copy}
        className="text-gray-400 hover:text-gray-600 transition-colors"
        title="Copy full ID"
      >
        {copied ? (
          <Check className="h-3 w-3 text-green-500" />
        ) : (
          <Copy className="h-3 w-3" />
        )}
      </button>
    </span>
  );
}

function formatDate(raw: string | null): string {
  if (!raw) return "---";
  const d = new Date(raw);
  return d.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

export function AuditLogViewer() {
  const [sessionFilter, setSessionFilter] = useState("");
  const [correlationFilter, setCorrelationFilter] = useState("");
  const [appliedFilters, setAppliedFilters] = useState<{
    session_id?: string;
    correlation_id?: string;
  }>({});
  const [expandedRow, setExpandedRow] = useState<number | null>(null);
  const [page, setPage] = useState(0);

  // Real-time: subscribe to audit events.
  // Auto-invalidates 'audit' query key on audit_entry events,
  // so new log entries appear automatically.
  useRealtimeEvents({ topics: ["system:audit"] });

  const { data, isLoading, error } = useAuditLog(
    Object.keys(appliedFilters).length > 0 ? appliedFilters : undefined,
  );
  const entries = (data ?? []) as AuditLogEntry[];

  const totalPages = Math.max(1, Math.ceil(entries.length / PAGE_SIZE));
  const pagedEntries = useMemo(
    () => entries.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE),
    [entries, page],
  );

  function applyFilters() {
    const f: { session_id?: string; correlation_id?: string } = {};
    if (sessionFilter.trim()) f.session_id = sessionFilter.trim();
    if (correlationFilter.trim()) f.correlation_id = correlationFilter.trim();
    setAppliedFilters(f);
    setPage(0);
    setExpandedRow(null);
  }

  function handleKeyDown(e: React.KeyboardEvent) {
    if (e.key === "Enter") applyFilters();
  }

  const exportSessionId = appliedFilters.session_id || undefined;

  return (
    <div className="p-8 max-w-full mx-auto">
      <div className="mb-6">
        <h1 className="text-2xl font-semibold text-gray-900">Audit Log</h1>
        <p className="text-sm text-gray-500 mt-1">
          Browse, filter, and export system audit entries.
        </p>
      </div>

      {/* Filter bar */}
      <div className="bg-white rounded-xl border border-gray-200 p-4 mb-6">
        <div className="flex flex-wrap items-end gap-4">
          <div className="flex-1 min-w-[200px]">
            <label className="block text-xs font-medium text-gray-500 mb-1">
              Session ID
            </label>
            <input
              type="text"
              value={sessionFilter}
              onChange={(e) => setSessionFilter(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Filter by session ID..."
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
            />
          </div>
          <div className="flex-1 min-w-[200px]">
            <label className="block text-xs font-medium text-gray-500 mb-1">
              Correlation ID
            </label>
            <input
              type="text"
              value={correlationFilter}
              onChange={(e) => setCorrelationFilter(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Filter by correlation ID..."
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
            />
          </div>
          <button
            type="button"
            onClick={applyFilters}
            className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 transition-colors"
          >
            <Search className="h-4 w-4" />
            Apply
          </button>

          {/* Export buttons */}
          <div className="flex items-center gap-2 ml-auto">
            <a
              href={api.exportAudit("json", exportSessionId)}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm font-medium text-gray-700 hover:bg-gray-50 transition-colors"
            >
              <Download className="h-4 w-4" />
              Export JSON
            </a>
            <a
              href={api.exportAudit("csv", exportSessionId)}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm font-medium text-gray-700 hover:bg-gray-50 transition-colors"
            >
              <Download className="h-4 w-4" />
              Export CSV
            </a>
          </div>
        </div>
      </div>

      {/* Table */}
      {isLoading && (
        <div className="flex items-center justify-center py-24">
          <Spinner className="h-8 w-8 text-indigo-600" />
        </div>
      )}

      {error && (
        <div className="bg-red-50 border border-red-200 rounded-xl p-6 text-center">
          <p className="text-sm text-red-700">
            Failed to load audit log: {(error as Error).message}
          </p>
        </div>
      )}

      {!isLoading && !error && entries.length === 0 && (
        <EmptyState
          icon={<FileText className="h-10 w-10" />}
          title="No audit entries found"
          description="Try adjusting your filters or check back later."
        />
      )}

      {!isLoading && !error && entries.length > 0 && (
        <div className="bg-white rounded-xl border border-gray-200 overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-gray-200 bg-gray-50">
                  <th className="w-8 px-3 py-3" />
                  <th className="px-3 py-3 text-left text-xs font-semibold text-gray-500 uppercase tracking-wider">
                    ID
                  </th>
                  <th className="px-3 py-3 text-left text-xs font-semibold text-gray-500 uppercase tracking-wider">
                    Created At
                  </th>
                  <th className="px-3 py-3 text-left text-xs font-semibold text-gray-500 uppercase tracking-wider">
                    Action
                  </th>
                  <th className="px-3 py-3 text-left text-xs font-semibold text-gray-500 uppercase tracking-wider">
                    Actor
                  </th>
                  <th className="px-3 py-3 text-left text-xs font-semibold text-gray-500 uppercase tracking-wider">
                    Type
                  </th>
                  <th className="px-3 py-3 text-left text-xs font-semibold text-gray-500 uppercase tracking-wider">
                    Target Resource
                  </th>
                  <th className="px-3 py-3 text-left text-xs font-semibold text-gray-500 uppercase tracking-wider">
                    System
                  </th>
                  <th className="px-3 py-3 text-left text-xs font-semibold text-gray-500 uppercase tracking-wider">
                    Status
                  </th>
                  <th className="px-3 py-3 text-left text-xs font-semibold text-gray-500 uppercase tracking-wider">
                    Correlation ID
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {pagedEntries.map((entry) => {
                  const isExpanded = expandedRow === entry.id;
                  return (
                    <Fragment key={entry.id}>
                      <tr
                        className="hover:bg-gray-50 cursor-pointer transition-colors"
                        onClick={() =>
                          setExpandedRow(isExpanded ? null : entry.id)
                        }
                      >
                        <td className="px-3 py-3 text-gray-400">
                          {isExpanded ? (
                            <ChevronDown className="h-4 w-4" />
                          ) : (
                            <ChevronRight className="h-4 w-4" />
                          )}
                        </td>
                        <td className="px-3 py-3 font-mono text-xs text-gray-700">
                          {entry.id}
                        </td>
                        <td className="px-3 py-3 text-gray-600 whitespace-nowrap">
                          {formatDate(entry.created_at)}
                        </td>
                        <td className="px-3 py-3 font-medium text-gray-900">
                          {entry.action}
                        </td>
                        <td className="px-3 py-3 text-gray-700">
                          {entry.actor}
                        </td>
                        <td className="px-3 py-3 text-gray-500">
                          {entry.actor_type}
                        </td>
                        <td className="px-3 py-3 text-gray-700 max-w-[200px] truncate">
                          {entry.target_resource}
                        </td>
                        <td className="px-3 py-3 text-gray-500">
                          {entry.target_system}
                        </td>
                        <td className="px-3 py-3">
                          <AuditStatusBadge status={entry.status} />
                        </td>
                        <td className="px-3 py-3">
                          <TruncatedId value={entry.correlation_id} />
                        </td>
                      </tr>
                      {isExpanded && (
                        <tr>
                          <td
                            colSpan={10}
                            className="bg-gray-50 px-6 py-4 border-t border-gray-100"
                          >
                            <p className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-2">
                              Details
                            </p>
                            {entry.details ? (
                              <pre className="text-xs font-mono text-gray-700 bg-white border border-gray-200 rounded-lg p-4 overflow-x-auto max-h-64">
                                {JSON.stringify(entry.details, null, 2)}
                              </pre>
                            ) : (
                              <p className="text-sm text-gray-400 italic">
                                No detail data available.
                              </p>
                            )}
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>

          {/* Pagination */}
          <div className="flex items-center justify-between border-t border-gray-200 px-4 py-3">
            <p className="text-xs text-gray-500">
              Showing {page * PAGE_SIZE + 1}&ndash;
              {Math.min((page + 1) * PAGE_SIZE, entries.length)} of{" "}
              {entries.length} entries
            </p>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={page === 0}
                onClick={() => setPage((p) => p - 1)}
                className="inline-flex items-center gap-1 rounded-lg border border-gray-300 bg-white px-3 py-1.5 text-xs font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
              >
                <ChevronLeft className="h-3 w-3" />
                Prev
              </button>
              <span className="text-xs text-gray-500">
                Page {page + 1} of {totalPages}
              </span>
              <button
                type="button"
                disabled={page + 1 >= totalPages}
                onClick={() => setPage((p) => p + 1)}
                className="inline-flex items-center gap-1 rounded-lg border border-gray-300 bg-white px-3 py-1.5 text-xs font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
              >
                Next
                <ChevronRight className="h-3 w-3" />
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
