import { Clock, CheckCircle, XCircle, Loader } from "lucide-react";
import type { SNAccessRequest } from "@/types";

interface RequestStatusCardProps {
  request: SNAccessRequest;
}

const statusConfig: Record<string, { label: string; color: string; bg: string; icon: React.ComponentType<{ className?: string }> }> = {
  requested: { label: "Requested", color: "text-yellow-700", bg: "bg-yellow-50 border-yellow-200", icon: Clock },
  in_progress: { label: "In Progress", color: "text-blue-700", bg: "bg-blue-50 border-blue-200", icon: Loader },
  completed: { label: "Completed", color: "text-green-700", bg: "bg-green-50 border-green-200", icon: CheckCircle },
  failed: { label: "Failed", color: "text-red-700", bg: "bg-red-50 border-red-200", icon: XCircle },
};

function formatDate(dateStr: string | null) {
  if (!dateStr) return "\u2014";
  return new Date(dateStr).toLocaleString();
}

export default function RequestStatusCard({ request }: RequestStatusCardProps) {
  const config = statusConfig[request.status] || statusConfig.requested;
  const StatusIcon = config.icon;

  return (
    <div className={`rounded-lg border p-4 ${config.bg}`}>
      <div className="flex items-center justify-between mb-2">
        <div className="flex items-center gap-2">
          <StatusIcon className={`w-4 h-4 ${config.color}`} />
          <span className="font-medium text-gray-900">{request.service_name}</span>
        </div>
        <span className={`text-xs font-medium px-2.5 py-1 rounded-full ${config.color} bg-white/60`}>
          {config.label}
        </span>
      </div>

      <div className="grid grid-cols-2 gap-2 text-xs text-gray-600">
        {request.ticket_id && (
          <div>
            <span className="text-gray-400">Ticket: </span>
            <span className="font-mono font-medium">{request.ticket_id}</span>
          </div>
        )}
        {request.ritm_id && (
          <div>
            <span className="text-gray-400">RITM: </span>
            <span className="font-mono font-medium">{request.ritm_id}</span>
          </div>
        )}
        <div>
          <span className="text-gray-400">Submitted: </span>
          <span>{formatDate(request.created_at)}</span>
        </div>
        <div>
          <span className="text-gray-400">Updated: </span>
          <span>{formatDate(request.updated_at)}</span>
        </div>
      </div>
    </div>
  );
}
