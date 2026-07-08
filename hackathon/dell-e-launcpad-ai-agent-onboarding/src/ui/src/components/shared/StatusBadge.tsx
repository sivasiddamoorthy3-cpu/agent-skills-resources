const stateColors: Record<string, { bg: string; text: string }> = {
  INITIATED: { bg: "bg-slate-100", text: "text-slate-700" },
  PROFILING: { bg: "bg-blue-100", text: "text-blue-700" },
  POLICY_LOOKUP: { bg: "bg-indigo-100", text: "text-indigo-700" },
  DRY_RUN_REVIEW: { bg: "bg-purple-100", text: "text-purple-700" },
  APPROVAL_PENDING: { bg: "bg-amber-100", text: "text-amber-700" },
  ESCALATED: { bg: "bg-orange-100", text: "text-orange-700" },
  PROVISIONING: { bg: "bg-cyan-100", text: "text-cyan-700" },
  VERIFICATION: { bg: "bg-teal-100", text: "text-teal-700" },
  COMPLETED: { bg: "bg-green-100", text: "text-green-700" },
  FAILED: { bg: "bg-red-100", text: "text-red-700" },
  PARTIALLY_COMPLETED: { bg: "bg-yellow-100", text: "text-yellow-700" },
  RETRY: { bg: "bg-orange-100", text: "text-orange-700" },
  ARCHIVED: { bg: "bg-gray-100", text: "text-gray-500" },
};

export function StatusBadge({ status }: { status: string }) {
  const colors = stateColors[status] ?? { bg: "bg-gray-100", text: "text-gray-600" };
  return (
    <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium ${colors.bg} ${colors.text}`}>
      {status.replace(/_/g, " ")}
    </span>
  );
}

export function Spinner({ className = "" }: { className?: string }) {
  return (
    <svg className={`animate-spin h-5 w-5 ${className}`} viewBox="0 0 24 24" fill="none">
      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
      <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
    </svg>
  );
}

export function EmptyState({ icon, title, description }: { icon: React.ReactNode; title: string; description: string }) {
  return (
    <div className="flex flex-col items-center justify-center py-12 text-center">
      <div className="text-gray-400 mb-3">{icon}</div>
      <h3 className="text-sm font-medium text-gray-900">{title}</h3>
      <p className="mt-1 text-sm text-gray-500">{description}</p>
    </div>
  );
}
