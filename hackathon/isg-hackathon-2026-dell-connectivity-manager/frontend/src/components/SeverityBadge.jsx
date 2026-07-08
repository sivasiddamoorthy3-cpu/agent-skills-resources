const severityColors = {
  critical: 'bg-red-50 text-red-700 border-red-200',
  high: 'bg-orange-50 text-orange-700 border-orange-200',
  warning: 'bg-amber-50 text-amber-700 border-amber-200',
  medium: 'bg-yellow-50 text-yellow-700 border-yellow-200',
  low: 'bg-blue-50 text-blue-700 border-blue-200',
  info: 'bg-gray-50 text-gray-600 border-gray-200',
  healthy: 'bg-emerald-50 text-emerald-700 border-emerald-200',
}

export default function SeverityBadge({ severity }) {
  return (
    <span className={`inline-flex items-center px-2.5 py-1 rounded-full text-xs font-medium border ${severityColors[severity] || severityColors.info}`}>
      {severity?.toUpperCase()}
    </span>
  )
}
