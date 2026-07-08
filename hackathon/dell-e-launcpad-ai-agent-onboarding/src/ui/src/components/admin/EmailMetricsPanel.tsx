import {
  Mail,
  Send,
  AlertTriangle,
  Clock,
  Shield,
  Inbox,
  TrendingUp,
  Activity,
  Zap,
  XCircle,
} from "lucide-react";
import { useEmailMetrics } from "@/hooks/queries";
import { Spinner } from "@/components/shared/StatusBadge";
import type { EmailMetrics } from "@/types";

function circuitBreakerColor(status: EmailMetrics["circuit_breaker_status"]) {
  if (status === "closed") return { bg: "bg-green-50", border: "border-green-200", dot: "bg-green-500", text: "text-green-700" };
  if (status === "open") return { bg: "bg-red-50", border: "border-red-200", dot: "bg-red-500", text: "text-red-700" };
  return { bg: "bg-yellow-50", border: "border-yellow-200", dot: "bg-yellow-500", text: "text-yellow-700" };
}

function circuitBreakerLabel(status: EmailMetrics["circuit_breaker_status"]) {
  if (status === "closed") return "Closed (Healthy)";
  if (status === "open") return "Open (Blocked)";
  return "Half-Open (Recovery)";
}

const metricCards: Array<{
  key: keyof EmailMetrics;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  iconColor: string;
  suffix?: string;
}> = [
  { key: "total_sent_24h", label: "Sent", icon: Send, iconColor: "text-green-500" },
  { key: "total_failed_24h", label: "Failed", icon: XCircle, iconColor: "text-red-500" },
  { key: "total_bounced_24h", label: "Bounced", icon: AlertTriangle, iconColor: "text-orange-500" },
  { key: "total_suppressed_24h", label: "Suppressed", icon: Shield, iconColor: "text-gray-400" },
  { key: "total_queued", label: "Queued", icon: Inbox, iconColor: "text-blue-500" },
  { key: "total_digest_pending", label: "Digest Pending", icon: Mail, iconColor: "text-purple-500" },
  { key: "delivery_rate_percent", label: "Delivery Rate", icon: TrendingUp, iconColor: "text-green-500", suffix: "%" },
  { key: "avg_delivery_time_ms", label: "Avg Delivery Time", icon: Clock, iconColor: "text-blue-400", suffix: "ms" },
];

export function EmailMetricsPanel() {
  const { data, isLoading, error, dataUpdatedAt } = useEmailMetrics();
  const metrics = data?.data as EmailMetrics | undefined;

  if (isLoading) {
    return (
      <div className="flex items-center justify-center py-24">
        <Spinner className="h-8 w-8 text-indigo-600" />
      </div>
    );
  }

  if (error) {
    return (
      <div className="p-8 max-w-5xl mx-auto">
        <div className="bg-red-50 border border-red-200 rounded-xl p-6 text-center">
          <XCircle className="h-10 w-10 text-red-400 mx-auto mb-3" />
          <h3 className="text-sm font-medium text-red-800">
            Failed to fetch email metrics
          </h3>
          <p className="mt-1 text-sm text-red-600">
            {(error as Error).message}
          </p>
        </div>
      </div>
    );
  }

  if (!metrics) return null;

  const lastChecked = dataUpdatedAt
    ? new Date(dataUpdatedAt).toLocaleString()
    : "---";

  const cb = circuitBreakerColor(metrics.circuit_breaker_status);

  return (
    <div className="p-8 max-w-5xl mx-auto">
      {/* Header */}
      <div className="flex items-center justify-between mb-8">
        <div>
          <h1 className="text-2xl font-semibold text-gray-900">
            Email Notification Metrics
          </h1>
          <p className="text-sm text-gray-500 mt-1">Last 24 hours</p>
        </div>
        <div className="flex items-center gap-2 text-xs text-gray-400">
          <Clock className="h-3.5 w-3.5" />
          <span>Last updated: {lastChecked}</span>
        </div>
      </div>

      {/* Circuit breaker status card */}
      <div
        className={`${cb.bg} rounded-xl border ${cb.border} p-6 mb-8 flex items-center gap-5`}
      >
        <div className="relative flex-shrink-0">
          <span className={`block h-12 w-12 rounded-full ${cb.dot}`} />
          <span
            className={`absolute inset-0 h-12 w-12 rounded-full ${cb.dot} animate-ping opacity-20`}
          />
        </div>
        <div>
          <div className="flex items-center gap-3">
            <Zap className={`h-5 w-5 ${cb.text}`} />
            <h2 className="text-lg font-semibold text-gray-900">
              Circuit Breaker
            </h2>
          </div>
          <p className={`mt-1 text-sm font-medium ${cb.text}`}>
            {circuitBreakerLabel(metrics.circuit_breaker_status)}
          </p>
        </div>
      </div>

      {/* Metrics grid */}
      <h3 className="text-sm font-semibold text-gray-400 uppercase tracking-wider mb-4">
        Delivery Metrics
      </h3>
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {metricCards.map(({ key, label, icon: Icon, iconColor, suffix }) => {
          const value = metrics[key];
          return (
            <div
              key={key}
              className="bg-white rounded-xl border border-gray-200 p-5 flex items-center gap-4"
            >
              <Icon className={`h-5 w-5 flex-shrink-0 ${iconColor}`} />
              <div>
                <p className="text-lg font-semibold text-gray-900">
                  {typeof value === "number" ? value.toLocaleString() : value}
                  {suffix && (
                    <span className="text-sm font-normal text-gray-500 ml-0.5">
                      {suffix}
                    </span>
                  )}
                </p>
                <p className="text-xs text-gray-500">{label}</p>
              </div>
            </div>
          );
        })}
      </div>

      {/* Empty state fallback */}
      {!metrics.total_sent_24h &&
        !metrics.total_failed_24h &&
        !metrics.total_bounced_24h && (
          <div className="flex flex-col items-center justify-center py-12 text-center mt-4">
            <Activity className="h-10 w-10 text-gray-300 mb-3" />
            <p className="text-sm text-gray-500">
              No email activity recorded in the last 24 hours.
            </p>
          </div>
        )}
    </div>
  );
}
