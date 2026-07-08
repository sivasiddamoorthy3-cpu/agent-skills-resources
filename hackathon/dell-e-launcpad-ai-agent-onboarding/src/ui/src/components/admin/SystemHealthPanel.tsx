import { Activity, CheckCircle2, XCircle, Clock, Wifi } from "lucide-react";
import { useHealth } from "@/hooks/queries";
import { useRealtimeEvents } from "@/hooks/useRealtimeEvents";
import { ConnectionStatus } from "@/components/shared/ConnectionStatus";
import { Spinner } from "@/components/shared/StatusBadge";
import { useQuery } from "@tanstack/react-query";
import type { HealthStatus } from "@/types";

function componentDot(status: string) {
  if (status === "ok" || status === "healthy" || status === "connected")
    return "bg-green-500";
  if (status === "degraded" || status === "slow")
    return "bg-yellow-500";
  return "bg-red-500";
}

export function SystemHealthPanel() {
  const { data, isLoading, error, dataUpdatedAt } = useHealth();
  const health = data as HealthStatus | undefined;

  // Real-time: subscribe to system health events.
  // Auto-invalidates 'health' query key on health_change events.
  const { connectionStatus } = useRealtimeEvents({ topics: ["system:health"] });

  // Fetch real-time connection metrics from the server
  const { data: realtimeMetrics } = useQuery({
    queryKey: ["realtime-metrics"],
    queryFn: () => fetch("/api/realtime/metrics").then((r) => r.ok ? r.json() : null),
    refetchInterval: 30000,
  });

  if (isLoading) {
    return (
      <div className="flex items-center justify-center py-24">
        <Spinner className="h-8 w-8 text-indigo-600" />
      </div>
    );
  }

  if (error) {
    return (
      <div className="p-8 max-w-4xl mx-auto">
        <div className="bg-red-50 border border-red-200 rounded-xl p-6 text-center">
          <XCircle className="h-10 w-10 text-red-400 mx-auto mb-3" />
          <h3 className="text-sm font-medium text-red-800">
            Failed to fetch system health
          </h3>
          <p className="mt-1 text-sm text-red-600">
            {(error as Error).message}
          </p>
        </div>
      </div>
    );
  }

  if (!health) return null;

  const isOk = health.status === "ok";
  const components = Object.entries(health.components);
  const lastChecked = dataUpdatedAt
    ? new Date(dataUpdatedAt).toLocaleString()
    : "---";

  return (
    <div className="p-8 max-w-5xl mx-auto">
      <div className="flex items-center justify-between mb-8">
        <div>
          <h1 className="text-2xl font-semibold text-gray-900">
            System Health
          </h1>
          <p className="text-sm text-gray-500 mt-1">
            Auto-refreshes every 30 seconds
          </p>
        </div>
        <div className="flex items-center gap-2 text-xs text-gray-400">
          <ConnectionStatus status={connectionStatus} />
          <span className="text-gray-300">|</span>
          <Clock className="h-3.5 w-3.5" />
          <span>Last checked: {lastChecked}</span>
        </div>
      </div>

      {/* Overall status card */}
      <div className="bg-white rounded-xl border border-gray-200 p-8 mb-8 flex items-center gap-6">
        <div className="relative flex-shrink-0">
          <span
            className={`block h-16 w-16 rounded-full ${
              isOk ? "bg-green-500" : "bg-red-500"
            }`}
          />
          <span
            className={`absolute inset-0 h-16 w-16 rounded-full ${
              isOk ? "bg-green-500" : "bg-red-500"
            } animate-ping opacity-20`}
          />
        </div>
        <div>
          <div className="flex items-center gap-3">
            {isOk ? (
              <CheckCircle2 className="h-6 w-6 text-green-600" />
            ) : (
              <XCircle className="h-6 w-6 text-red-600" />
            )}
            <h2 className="text-xl font-semibold text-gray-900">
              {isOk ? "All Systems Operational" : "System Issues Detected"}
            </h2>
          </div>
          <p className="mt-1 text-sm text-gray-500">
            Status:{" "}
            <span
              className={`font-medium ${
                isOk ? "text-green-700" : "text-red-700"
              }`}
            >
              {health.status.toUpperCase()}
            </span>
            <span className="mx-2 text-gray-300">|</span>
            Version:{" "}
            <span className="font-mono text-gray-700">{health.version}</span>
          </p>
        </div>
      </div>

      {/* Component grid */}
      {components.length > 0 && (
        <>
          <h3 className="text-sm font-semibold text-gray-400 uppercase tracking-wider mb-4">
            Components
          </h3>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {components.map(([name, status]) => (
              <div
                key={name}
                className="bg-white rounded-xl border border-gray-200 p-5 flex items-center gap-4"
              >
                <span
                  className={`flex-shrink-0 h-3 w-3 rounded-full ${componentDot(
                    status
                  )}`}
                />
                <div className="min-w-0">
                  <p className="text-sm font-medium text-gray-900 truncate">
                    {name}
                  </p>
                  <p className="text-xs text-gray-500 capitalize">{status}</p>
                </div>
              </div>
            ))}
          </div>
        </>
      )}

      {components.length === 0 && (
        <div className="flex flex-col items-center justify-center py-12 text-center">
          <Activity className="h-10 w-10 text-gray-300 mb-3" />
          <p className="text-sm text-gray-500">
            No individual component statuses reported.
          </p>
        </div>
      )}

      {/* Real-Time Connections metrics */}
      {realtimeMetrics && (
        <>
          <h3 className="text-sm font-semibold text-gray-400 uppercase tracking-wider mb-4 mt-8">
            Real-Time Connections
          </h3>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="bg-white rounded-xl border border-gray-200 p-5 flex items-center gap-4">
              <Wifi className="h-5 w-5 text-indigo-500 flex-shrink-0" />
              <div>
                <p className="text-lg font-semibold text-gray-900">
                  {realtimeMetrics.active_connections ?? 0}
                </p>
                <p className="text-xs text-gray-500">Active Connections</p>
              </div>
            </div>
            <div className="bg-white rounded-xl border border-gray-200 p-5 flex items-center gap-4">
              <Activity className="h-5 w-5 text-green-500 flex-shrink-0" />
              <div>
                <p className="text-lg font-semibold text-gray-900">
                  {realtimeMetrics.total_subscriptions ?? 0}
                </p>
                <p className="text-xs text-gray-500">Active Subscriptions</p>
              </div>
            </div>
            <div className="bg-white rounded-xl border border-gray-200 p-5 flex items-center gap-4">
              <Activity className="h-5 w-5 text-blue-500 flex-shrink-0" />
              <div>
                <p className="text-lg font-semibold text-gray-900">
                  {realtimeMetrics.events_published ?? 0}
                </p>
                <p className="text-xs text-gray-500">Events Published</p>
              </div>
            </div>
            <div className="bg-white rounded-xl border border-gray-200 p-5 flex items-center gap-4">
              <Clock className="h-5 w-5 text-gray-400 flex-shrink-0" />
              <div>
                <p className="text-lg font-semibold text-gray-900">
                  {realtimeMetrics.uptime_seconds != null
                    ? `${Math.round(realtimeMetrics.uptime_seconds / 60)}m`
                    : "--"}
                </p>
                <p className="text-xs text-gray-500">Uptime</p>
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
