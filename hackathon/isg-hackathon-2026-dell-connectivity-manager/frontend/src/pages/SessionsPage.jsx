import { useState, useEffect, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { Terminal, Headphones, Activity, RefreshCw, Monitor } from 'lucide-react'
import { api } from '../services/api'

const REFRESH_INTERVAL = 30000

export default function SessionsPage() {
  const [sessions, setSessions] = useState(null)
  const [loading, setLoading] = useState(true)
  const [lastRefresh, setLastRefresh] = useState(null)
  const navigate = useNavigate()

  const fetchSessions = useCallback(async () => {
    try {
      const data = await api.getSessions()
      setSessions(data)
      setLastRefresh(new Date())
    } catch (err) {
      console.error('Sessions fetch error:', err)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    fetchSessions()
    const interval = setInterval(fetchSessions, REFRESH_INTERVAL)
    return () => clearInterval(interval)
  }, [fetchSessions])

  if (loading) {
    return (
      <div className="flex items-center justify-center py-20">
        <Activity className="w-8 h-8 text-[#0076CE] animate-spin" />
      </div>
    )
  }

  const sacSessions = sessions?.sac || []
  const supportSessions = sessions?.support || []
  const total = sacSessions.length + supportSessions.length

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold text-gray-900">Active Sessions</h2>
          <p className="text-gray-500 mt-1">{total} active session(s)</p>
        </div>
        <div className="flex items-center gap-3">
          {lastRefresh && (
            <span className="text-xs text-gray-400">
              Updated {lastRefresh.toLocaleTimeString()}
            </span>
          )}
          <button onClick={fetchSessions} className="flex items-center gap-1.5 px-3 py-1.5 bg-gray-100 hover:bg-gray-200 text-gray-600 border border-gray-200 text-xs rounded-lg transition-colors">
            <RefreshCw className="w-3.5 h-3.5" /> Refresh
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="bg-white rounded-xl border border-gray-200">
          <div className="px-5 py-4 border-b border-gray-200 flex items-center gap-2">
            <Terminal className="w-4 h-4 text-orange-500" />
            <h3 className="font-semibold text-gray-900">SAC Sessions</h3>
            <span className="ml-auto text-xs text-gray-400">{sacSessions.length} active</span>
          </div>
          {sacSessions.length === 0 ? (
            <div className="p-8 text-center text-sm text-gray-400">No active SAC sessions</div>
          ) : (
            <div className="divide-y divide-gray-100">
              {sacSessions.map(s => (
                <div
                  key={s.sessionId}
                  onClick={() => navigate(`/devices/${s.deviceId}`)}
                  className="px-5 py-3 hover:bg-gray-50 cursor-pointer transition-colors"
                >
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <Monitor className="w-3.5 h-3.5 text-gray-400" />
                      <span className="text-sm font-medium text-gray-900">{s.deviceId}</span>
                    </div>
                    <span className="text-xs text-emerald-600">Active</span>
                  </div>
                  <div className="text-xs text-gray-400 mt-1">
                    Session: {s.sessionId} · Operator: {s.operator} · Started: {new Date(s.startedAt).toLocaleTimeString()} · Timeout: {s.timeoutMinutes}min
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="bg-white rounded-xl border border-gray-200">
          <div className="px-5 py-4 border-b border-gray-200 flex items-center gap-2">
            <Headphones className="w-4 h-4 text-[#0076CE]" />
            <h3 className="font-semibold text-gray-900">Support Sessions</h3>
            <span className="ml-auto text-xs text-gray-400">{supportSessions.length} active</span>
          </div>
          {supportSessions.length === 0 ? (
            <div className="p-8 text-center text-sm text-gray-400">No active support sessions</div>
          ) : (
            <div className="divide-y divide-gray-100">
              {supportSessions.map(s => (
                <div
                  key={s.sessionId}
                  onClick={() => navigate(`/devices/${s.deviceId}`)}
                  className="px-5 py-3 hover:bg-gray-50 cursor-pointer transition-colors"
                >
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <Monitor className="w-3.5 h-3.5 text-gray-400" />
                      <span className="text-sm font-medium text-gray-900">{s.deviceId}</span>
                    </div>
                    <span className="text-xs text-emerald-600">Active</span>
                  </div>
                  <div className="text-xs text-gray-400 mt-1">
                    Session: {s.sessionId} · Engineer: {s.engineer} · Started: {new Date(s.startedAt).toLocaleTimeString()}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
