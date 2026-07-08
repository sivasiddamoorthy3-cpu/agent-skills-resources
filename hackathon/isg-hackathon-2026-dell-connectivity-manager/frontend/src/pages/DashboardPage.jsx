import { useState, useEffect, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { Activity, Bell, RefreshCw, AlertTriangle, CheckCircle2, ChevronDown, ChevronUp } from 'lucide-react'
import { PieChart, Pie, Cell, ResponsiveContainer, Tooltip } from 'recharts'
import { api } from '../services/api'

const REFRESH_INTERVAL = 30000

const CONN_COLORS = { Online: '#059669', Offline: '#dc2626' }
const TELEM_COLORS = { Healthy: '#059669', Intermittent: '#d97706', 'No Data': '#dc2626' }

function CenterLabel({ value, label }) {
  return (
    <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
      <div className="text-center">
        <div className="text-2xl font-bold text-gray-900">{value}</div>
        <div className="text-xs text-gray-500">{label}</div>
      </div>
    </div>
  )
}

function ChartLegend({ data, colors }) {
  return (
    <div className="flex justify-center gap-5 mt-3">
      {data.map(d => (
        <div key={d.name} className="flex items-center gap-1.5">
          <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: colors[d.name] }} />
          <span className="text-xs text-gray-600">{d.name}: <span className="font-semibold text-gray-900">{d.value}</span></span>
        </div>
      ))}
    </div>
  )
}

export default function DashboardPage() {
  const navigate = useNavigate()
  const [stats, setStats] = useState(null)
  const [loading, setLoading] = useState(true)
  const [lastRefresh, setLastRefresh] = useState(null)
  const [alertsExpanded, setAlertsExpanded] = useState(false)

  const fetchData = useCallback(async () => {
    try {
      const statsData = await api.getDashboardStats()
      setStats(statsData)
      setLastRefresh(new Date())
    } catch (err) {
      console.error('Dashboard fetch error:', err)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    fetchData()
    const interval = setInterval(fetchData, REFRESH_INTERVAL)
    return () => clearInterval(interval)
  }, [fetchData])

  if (loading) {
    return (
      <div className="flex items-center justify-center py-20">
        <Activity className="w-8 h-8 text-[#0076CE] animate-spin" />
      </div>
    )
  }

  const statusCounts = stats?.statusBreakdown || {}
  const telemetryBreakdown = stats?.telemetryBreakdown || {}
  const totalDevices = stats?.totalDevices ?? 0

  const connData = [
    { name: 'Online', value: statusCounts.ONLINE ?? 0 },
    { name: 'Offline', value: statusCounts.OFFLINE ?? 0 },
  ]

  const telemTotal = (telemetryBreakdown.green ?? 0) + (telemetryBreakdown.orange ?? 0) + (telemetryBreakdown.red ?? 0)
  const telemData = [
    { name: 'Healthy', value: telemetryBreakdown.green ?? 0 },
    { name: 'Intermittent', value: telemetryBreakdown.orange ?? 0 },
    { name: 'No Data', value: telemetryBreakdown.red ?? 0 },
  ]

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold text-gray-900">Dashboard</h2>
          <p className="text-gray-500 mt-1">Manage and monitor Dell iDRAC-enabled devices across the enterprise</p>
        </div>
        <div className="flex items-center gap-3">
          {lastRefresh && (
            <span className="text-xs text-gray-400">
              Updated {lastRefresh.toLocaleTimeString()}
            </span>
          )}
          <button onClick={fetchData} className="flex items-center gap-1.5 px-3 py-1.5 bg-gray-100 hover:bg-gray-200 text-gray-600 border border-gray-200 text-xs rounded-lg transition-colors">
            <RefreshCw className="w-3.5 h-3.5" /> Refresh
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white rounded-xl border border-gray-200 p-5">
          <h3 className="text-sm font-semibold text-gray-900 mb-2">Device Connectivity</h3>
          <div className="relative">
            <CenterLabel value={totalDevices} label="Total" />
            <ResponsiveContainer width="100%" height={220}>
              <PieChart>
                <Pie
                  data={connData}
                  cx="50%"
                  cy="50%"
                  innerRadius={60}
                  outerRadius={90}
                  dataKey="value"
                  strokeWidth={2}
                  stroke="#fff"
                >
                  {connData.map(entry => (
                    <Cell key={entry.name} fill={CONN_COLORS[entry.name]} />
                  ))}
                </Pie>
                <Tooltip
                  contentStyle={{ backgroundColor: '#ffffff', border: '1px solid #e5e7eb', borderRadius: '8px' }}
                  formatter={(value, name) => [value, name]}
                />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <ChartLegend data={connData} colors={CONN_COLORS} />
        </div>

        <div className="bg-white rounded-xl border border-gray-200 p-5">
          <h3 className="text-sm font-semibold text-gray-900 mb-2">Telemetry Health <span className="text-gray-400 font-normal">(last 1 hr)</span></h3>
          <div className="relative">
            <CenterLabel value={telemTotal} label="Total" />
            <ResponsiveContainer width="100%" height={220}>
              <PieChart>
                <Pie
                  data={telemData}
                  cx="50%"
                  cy="50%"
                  innerRadius={60}
                  outerRadius={90}
                  dataKey="value"
                  strokeWidth={2}
                  stroke="#fff"
                >
                  {telemData.map(entry => (
                    <Cell key={entry.name} fill={TELEM_COLORS[entry.name]} />
                  ))}
                </Pie>
                <Tooltip
                  contentStyle={{ backgroundColor: '#ffffff', border: '1px solid #e5e7eb', borderRadius: '8px' }}
                  formatter={(value, name) => [value, name]}
                />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <ChartLegend data={telemData} colors={TELEM_COLORS} />
        </div>
      </div>

      <div className="bg-white rounded-xl border border-gray-200">
        <button onClick={() => setAlertsExpanded(!alertsExpanded)} className="flex items-center justify-between w-full px-5 py-4 border-b border-gray-200 cursor-pointer hover:bg-gray-50 transition-colors">
          <div className="flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 text-rose-500" />
            <h3 className="font-semibold text-gray-900">Active Alerts</h3>
            {(stats?.activeAlerts ?? 0) > 0 && (
              <span className="text-xs bg-red-100 text-red-700 px-2 py-0.5 rounded-full font-medium">{stats.activeAlerts}</span>
            )}
          </div>
          {(stats?.activeAlertsList?.length ?? 0) > 0
            ? (alertsExpanded ? <ChevronUp className="w-4 h-4 text-gray-400" /> : <ChevronDown className="w-4 h-4 text-gray-400" />)
            : null
          }
        </button>
        {(stats?.activeAlertsList?.length ?? 0) === 0 ? (
          <div className="flex items-center justify-center gap-2 py-4 text-emerald-600">
            <CheckCircle2 className="w-5 h-5" />
            <span className="text-sm font-medium">No active alerts — all systems healthy</span>
          </div>
        ) : alertsExpanded ? (
          <div className="p-5 space-y-2">
            {stats.activeAlertsList.map((alert) => (
              <div key={alert.alertId} className={`rounded-lg p-3 border ${
                alert.severity === 'critical' ? 'bg-red-50 border-red-200' : 'bg-amber-50 border-amber-200'
              }`}>
                <div className="flex items-start justify-between">
                  <div className="flex-1">
                    <div className="flex items-center gap-2 mb-1">
                      <span className={`text-xs font-semibold uppercase px-1.5 py-0.5 rounded ${
                        alert.severity === 'critical' ? 'bg-red-100 text-red-700' : 'bg-amber-100 text-amber-700'
                      }`}>{alert.severity}</span>
                      <button
                        onClick={(e) => { e.stopPropagation(); navigate(`/devices/${alert.deviceId}`); }}
                        className="text-xs font-mono text-[#0076CE] hover:underline cursor-pointer"
                      >
                        {alert.deviceId}
                      </button>
                      <span className="text-sm font-medium text-gray-900">{alert.title}</span>
                    </div>
                    <p className="text-xs text-gray-600 mb-1">{alert.description}</p>
                    {alert.recommendedAction && (
                      <p className="text-xs text-gray-500"><span className="font-medium">Action:</span> {alert.recommendedAction}</p>
                    )}
                  </div>
                  <span className="text-[10px] text-gray-400 whitespace-nowrap ml-2">{new Date(alert.createdAt).toLocaleTimeString()}</span>
                </div>
              </div>
            ))}
          </div>
        ) : null}
      </div>
    </div>
  )
}
