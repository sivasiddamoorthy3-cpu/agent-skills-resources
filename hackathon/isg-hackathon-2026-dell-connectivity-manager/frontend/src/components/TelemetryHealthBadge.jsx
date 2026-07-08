const CONFIG = {
  GREEN: { label: 'Healthy', bg: 'bg-emerald-50', text: 'text-emerald-700', dot: 'bg-emerald-500' },
  ORANGE: { label: 'Intermittent', bg: 'bg-amber-50', text: 'text-amber-700', dot: 'bg-amber-500' },
  RED: { label: 'No Data', bg: 'bg-red-50', text: 'text-red-700', dot: 'bg-red-500' },
}

export default function TelemetryHealthBadge({ status }) {
  const cfg = CONFIG[status] || CONFIG.RED
  return (
    <span className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium ${cfg.bg} ${cfg.text}`}>
      <span className={`w-1.5 h-1.5 rounded-full ${cfg.dot}`} />
      {cfg.label}
    </span>
  )
}
