import { Wifi, WifiOff } from "lucide-react";
import type { ConnectionStatusType } from "@/types";

const statusConfig: Record<ConnectionStatusType, { dot: string; label: string; icon: typeof Wifi }> = {
  connected:        { dot: "bg-green-500", label: "Live",         icon: Wifi },
  reconnecting:     { dot: "bg-yellow-500 animate-pulse", label: "Reconnecting", icon: Wifi },
  disconnected:     { dot: "bg-red-500",   label: "Disconnected", icon: WifiOff },
  polling_fallback: { dot: "bg-blue-500",  label: "Polling",      icon: Wifi },
};

interface ConnectionStatusProps {
  status: ConnectionStatusType;
  className?: string;
}

export function ConnectionStatus({ status, className = "" }: ConnectionStatusProps) {
  const cfg = statusConfig[status] ?? statusConfig.disconnected;
  const Icon = cfg.icon;

  return (
    <span className={`inline-flex items-center gap-1.5 text-xs text-gray-600 ${className}`}>
      <span className={`h-2 w-2 rounded-full ${cfg.dot}`} />
      <Icon className="h-3 w-3" />
      {cfg.label}
    </span>
  );
}
