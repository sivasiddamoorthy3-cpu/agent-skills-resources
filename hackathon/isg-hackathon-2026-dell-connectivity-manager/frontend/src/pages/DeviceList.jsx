import { useState, useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { Monitor, Search, Filter, Activity, ChevronLeft, ChevronRight } from 'lucide-react'
import { api } from '../services/api'
import StatusBadge from '../components/StatusBadge'

const PAGE_SIZE = 10

function TelemetryBadge({ status }) {
  const colors = {
    GREEN: 'bg-emerald-50 text-emerald-700 border-emerald-200',
    ORANGE: 'bg-amber-50 text-amber-700 border-amber-200',
    RED: 'bg-red-50 text-red-700 border-red-200',
  }
  return (
    <span className={`inline-flex px-2 py-0.5 rounded-full text-xs font-medium border ${colors[status] || 'bg-gray-50 text-gray-600 border-gray-200'}`}>
      {status || 'RED'}
    </span>
  )
}

export default function DeviceList() {
  const [devices, setDevices] = useState([])
  const [loading, setLoading] = useState(true)
  const [connFilter, setConnFilter] = useState('')
  const [telFilter, setTelFilter] = useState('')
  const [search, setSearch] = useState('')
  const [page, setPage] = useState(1)
  const navigate = useNavigate()

  useEffect(() => {
    api.getDevices(connFilter || undefined).then(data => {
      setDevices(data.devices)
      setLoading(false)
    }).catch(() => setLoading(false))
  }, [connFilter])

  useEffect(() => { setPage(1) }, [search, connFilter, telFilter])

  const searchLower = search.toLowerCase()
  const filtered = devices.filter(d => {
    if (telFilter && d.telemetryStatus !== telFilter) return false
    if (!search) return true
    return (
      d.deviceId.toLowerCase().includes(searchLower) ||
      (d.product || '').toLowerCase().includes(searchLower) ||
      (d.model || '').toLowerCase().includes(searchLower) ||
      (d.dcmVersion || '').toLowerCase().includes(searchLower) ||
      (d.status || '').toLowerCase().includes(searchLower) ||
      (d.telemetryStatus || '').toLowerCase().includes(searchLower) ||
      d.hostname.toLowerCase().includes(searchLower) ||
      d.location.toLowerCase().includes(searchLower)
    )
  })

  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE))
  const paginated = filtered.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE)

  if (loading) {
    return (
      <div className="flex items-center justify-center py-20">
        <Activity className="w-8 h-8 text-[#0076CE] animate-spin" />
      </div>
    )
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold text-gray-900">Devices</h2>
          <p className="text-gray-500 mt-1">{filtered.length} device(s) found</p>
        </div>
      </div>

      <div className="flex gap-3 flex-wrap">
        <div className="relative flex-1 min-w-[250px]">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-500" />
          <input
            type="text"
            placeholder="Search by ID, product, model, version, status..."
            value={search}
            onChange={e => setSearch(e.target.value)}
            className="w-full pl-10 pr-4 py-2.5 bg-white border border-gray-200 rounded-lg text-sm text-gray-900 placeholder-gray-400 focus:outline-none focus:border-[#0076CE]"
          />
        </div>
        <div className="relative">
          <Filter className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
          <select
            value={connFilter}
            onChange={e => setConnFilter(e.target.value)}
            className="pl-10 pr-8 py-2.5 bg-white border border-gray-200 rounded-lg text-sm text-gray-900 appearance-none focus:outline-none focus:border-[#0076CE]"
          >
            <option value="">Connectivity: All</option>
            <option value="ONLINE">Online</option>
            <option value="OFFLINE">Offline</option>
          </select>
        </div>
        <select
          value={telFilter}
          onChange={e => setTelFilter(e.target.value)}
          className="px-4 py-2.5 bg-white border border-gray-200 rounded-lg text-sm text-gray-900 appearance-none focus:outline-none focus:border-[#0076CE]"
        >
          <option value="">Telemetry: All</option>
          <option value="GREEN">Green</option>
          <option value="ORANGE">Orange</option>
          <option value="RED">Red</option>
        </select>
      </div>

      <div className="bg-white rounded-xl border border-gray-200 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead>
              <tr className="border-b border-gray-200">
                <th className="text-left px-5 py-3 text-xs font-semibold text-gray-500 uppercase">Device ID</th>
                <th className="text-left px-5 py-3 text-xs font-semibold text-gray-500 uppercase">Product</th>
                <th className="text-left px-5 py-3 text-xs font-semibold text-gray-500 uppercase">Model</th>
                <th className="text-left px-5 py-3 text-xs font-semibold text-gray-500 uppercase">DCM Version</th>
                <th className="text-left px-5 py-3 text-xs font-semibold text-gray-500 uppercase">Connectivity</th>
                <th className="text-left px-5 py-3 text-xs font-semibold text-gray-500 uppercase">Telemetry</th>
                <th className="text-left px-5 py-3 text-xs font-semibold text-gray-500 uppercase">Uptime (hrs)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {paginated.map(device => (
                <tr
                  key={device.deviceId}
                  onClick={() => navigate(`/devices/${device.deviceId}`)}
                  className="hover:bg-gray-50 cursor-pointer transition-colors"
                >
                  <td className="px-5 py-3">
                    <div className="flex items-center gap-2">
                      <Monitor className="w-4 h-4 text-gray-400" />
                      <span className="text-sm font-medium text-[#0076CE] hover:underline">{device.deviceId}</span>
                    </div>
                  </td>
                  <td className="px-5 py-3 text-sm text-gray-700">{device.product || '—'}</td>
                  <td className="px-5 py-3 text-sm text-gray-700">{device.model || '—'}</td>
                  <td className="px-5 py-3 text-sm text-gray-500 font-mono">{device.dcmVersion || '—'}</td>
                  <td className="px-5 py-3"><StatusBadge status={device.status} /></td>
                  <td className="px-5 py-3"><TelemetryBadge status={device.telemetryStatus} /></td>
                  <td className="px-5 py-3 text-sm text-gray-500">{device.uptimeHours ?? 0}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {filtered.length === 0 && (
          <div className="text-center py-10 text-gray-400">No devices match your search.</div>
        )}
        {totalPages > 1 && (
          <div className="flex items-center justify-between px-5 py-3 border-t border-gray-200">
            <span className="text-xs text-gray-500">
              Showing {(page - 1) * PAGE_SIZE + 1}–{Math.min(page * PAGE_SIZE, filtered.length)} of {filtered.length}
            </span>
            <div className="flex items-center gap-1">
              <button
                onClick={() => setPage(p => Math.max(1, p - 1))}
                disabled={page === 1}
                className="p-1.5 rounded-lg text-gray-400 hover:bg-gray-100 disabled:opacity-30 disabled:cursor-not-allowed transition-colors"
              >
                <ChevronLeft className="w-4 h-4" />
              </button>
              {Array.from({ length: totalPages }, (_, i) => i + 1).map(p => (
                <button
                  key={p}
                  onClick={() => setPage(p)}
                  className={`w-8 h-8 rounded-lg text-xs font-medium transition-colors ${p === page ? 'bg-[#0076CE] text-white' : 'text-gray-500 hover:bg-gray-100'}`}
                >
                  {p}
                </button>
              ))}
              <button
                onClick={() => setPage(p => Math.min(totalPages, p + 1))}
                disabled={page === totalPages}
                className="p-1.5 rounded-lg text-gray-400 hover:bg-gray-100 disabled:opacity-30 disabled:cursor-not-allowed transition-colors"
              >
                <ChevronRight className="w-4 h-4" />
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
