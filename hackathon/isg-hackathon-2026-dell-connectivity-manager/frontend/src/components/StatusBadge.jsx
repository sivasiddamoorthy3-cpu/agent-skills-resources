const statusColors = {
  ONLINE: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  OFFLINE: 'bg-red-50 text-red-700 border-red-200',
}

const statusDots = {
  ONLINE: 'bg-emerald-500',
  OFFLINE: 'bg-red-500',
}

export default function StatusBadge({ status }) {
  return (
    <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium border ${statusColors[status] || statusColors.OFFLINE}`}>
      <span className={`w-1.5 h-1.5 rounded-full ${statusDots[status] || statusDots.OFFLINE} animate-pulse`} />
      {status}
    </span>
  )
}
