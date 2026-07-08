import * as LucideIcons from "lucide-react";
import type { SNService, SNAccessRequest } from "@/types";

interface ServiceTileProps {
  service: SNService;
  userRequest?: SNAccessRequest;
  onRequestAccess: (service: SNService) => void;
}

const statusConfig: Record<string, { label: string; color: string; bg: string }> = {
  requested: { label: "Requested", color: "text-yellow-700", bg: "bg-yellow-100" },
  in_progress: { label: "In Progress", color: "text-blue-700", bg: "bg-blue-100" },
  completed: { label: "Access Granted", color: "text-green-700", bg: "bg-green-100" },
  failed: { label: "Failed", color: "text-red-700", bg: "bg-red-100" },
};

function getIcon(iconName: string) {
  const icons = LucideIcons as Record<string, unknown>;
  const pascalName = iconName
    .split("-")
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join("");
  return (icons[pascalName] as React.ComponentType<{ className?: string }>) || LucideIcons.Box;
}

export default function ServiceTile({ service, userRequest, onRequestAccess }: ServiceTileProps) {
  const IconComponent = getIcon(service.icon);
  const status = userRequest ? statusConfig[userRequest.status] : null;

  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-6 hover:shadow-md transition group">
      <div className="flex items-start justify-between mb-4">
        <div className="bg-indigo-50 rounded-lg p-2.5 group-hover:bg-indigo-100 transition-colors">
          <IconComponent className="w-6 h-6 text-indigo-600" />
        </div>
        {status && (
          <span className={`text-xs font-medium px-2.5 py-1 rounded-full ${status.bg} ${status.color}`}>
            {status.label}
          </span>
        )}
      </div>

      <h3 className="text-lg font-semibold text-gray-900 mb-1">{service.name}</h3>
      <p className="text-sm text-gray-500 mb-3 line-clamp-2">{service.description}</p>

      {service.environment_url && (
        <p className="text-xs text-gray-400 mb-4 truncate font-mono">{service.environment_url}</p>
      )}

      {userRequest?.ticket_id && (
        <p className="text-xs text-gray-500 mb-3">
          Ticket: <span className="font-mono font-medium">{userRequest.ticket_id}</span>
          {userRequest.ritm_id && (
            <> / <span className="font-mono font-medium">{userRequest.ritm_id}</span></>
          )}
        </p>
      )}

      {!userRequest || userRequest.status === "completed" || userRequest.status === "failed" ? (
        <button
          onClick={() => onRequestAccess(service)}
          className="w-full bg-indigo-600 text-white py-2.5 rounded-lg text-sm font-medium hover:bg-indigo-700 transition shadow-sm"
        >
          Request Access
        </button>
      ) : (
        <div className={`w-full text-center py-2.5 rounded-lg text-sm font-medium ${status?.bg} ${status?.color}`}>
          {status?.label}
        </div>
      )}
    </div>
  );
}
