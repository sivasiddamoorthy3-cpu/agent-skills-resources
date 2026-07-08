import { useState, useEffect, useCallback, useRef } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { ArrowLeft, Monitor, Wifi, Terminal, Headphones, Activity, Clock, RefreshCw, AlertTriangle, Brain, Loader2, Bot, ChevronDown, ChevronUp, Copy, ExternalLink, Check } from 'lucide-react'
import { LineChart, Line, BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Legend, Cell } from 'recharts'
import { api } from '../services/api'
import StatusBadge from '../components/StatusBadge'
import { Terminal as XTerm } from '@xterm/xterm'
import { FitAddon } from '@xterm/addon-fit'
import '@xterm/xterm/css/xterm.css'

const CONN_VALUE = { ONLINE: 1, OFFLINE: 0 }

function getStateColor(latency) {
  if (latency > 60) return '#dc2626'
  if (latency > 45) return '#d97706'
  return '#059669'
}

export default function DeviceDetail() {
  const { deviceId } = useParams()
  const navigate = useNavigate()
  const [device, setDevice] = useState(null)
  const [connectivity, setConnectivity] = useState(null)
  const [telemetry, setTelemetry] = useState(null)
  const [loading, setLoading] = useState(true)
  const [sacSession, setSacSession] = useState(null)
  const [supportSession, setSupportSession] = useState(null)
  const [deviceAlerts, setDeviceAlerts] = useState([])
  const [aiAnalysis, setAiAnalysis] = useState(null)
  const [aiAnalysisLoading, setAiAnalysisLoading] = useState(false)
  const [lastRefresh, setLastRefresh] = useState(null)
  const [aiTab, setAiTab] = useState('summary')
  const [alertsExpanded, setAlertsExpanded] = useState(false)
  const [sshCopied, setSshCopied] = useState(false)
  const [expiryRemaining, setExpiryRemaining] = useState(null)
  const termRef = useRef(null)
  const xtermRef = useRef(null)
  const wsRef = useRef(null)
  const inputBufRef = useRef('')
  const expiryTimerRef = useRef(null)

  const fetchData = useCallback(async () => {
    try {
      const [dev, conn, tel] = await Promise.all([
        api.getDevice(deviceId),
        api.getConnectivity(deviceId),
        api.getTelemetry(deviceId),
      ])
      setDevice(dev)
      setConnectivity(conn)
      setTelemetry(tel)
      setLastRefresh(new Date())
      try {
        const alertsRes = await api.getAutoAlerts(deviceId)
        setDeviceAlerts(alertsRes.alerts || [])
      } catch (e) { console.error('Auto-alerts error:', e) }
      try {
        const existingSession = await api.getSupport(deviceId)
        setSupportSession(existingSession)
      } catch (_) { /* no active session — ignore 404 */ }
      const isDegraded = dev.status === 'OFFLINE' || dev.telemetryStatus === 'RED' || dev.telemetryStatus === 'ORANGE'
      if (isDegraded && !aiAnalysis) {
        fetchAIAnalysis()
      }
    } catch (err) {
      console.error('DeviceDetail fetch error:', err)
    } finally {
      setLoading(false)
    }
  }, [deviceId])

  const fetchAIAnalysis = useCallback(async () => {
    setAiAnalysisLoading(true)
    try {
      const res = await api.getAIAnalysis(deviceId)
      setAiAnalysis(res)
    } catch (e) { console.error('AI Analysis error:', e) }
    finally { setAiAnalysisLoading(false) }
  }, [deviceId])

  useEffect(() => {
    fetchData()
    const interval = setInterval(fetchData, 30000)
    return () => clearInterval(interval)
  }, [fetchData])

  const cleanupTerminal = useCallback(() => {
    if (wsRef.current) { try { wsRef.current.close() } catch (_) {} wsRef.current = null }
    if (xtermRef.current) { try { xtermRef.current.dispose() } catch (_) {} xtermRef.current = null }
    inputBufRef.current = ''
  }, [])

  useEffect(() => {
    if (!supportSession?.connection?.wsTerminal || !termRef.current) return
    if (xtermRef.current) return
    const term = new XTerm({ cursorBlink: true, fontSize: 13, fontFamily: 'Menlo, Monaco, monospace', theme: { background: '#1a1a2e', foreground: '#e0e0e0', cursor: '#0076CE' }, rows: 14, cols: 80 })
    const fitAddon = new FitAddon()
    term.loadAddon(fitAddon)
    term.open(termRef.current)
    try { fitAddon.fit() } catch (_) {}
    xtermRef.current = term

    const wsProtocol = window.location.protocol === 'https:' ? 'wss' : 'ws'
    const wsUrl = `${wsProtocol}://${window.location.hostname}:8001${supportSession.connection.wsTerminal}`
    const ws = new WebSocket(wsUrl)
    wsRef.current = ws

    ws.onopen = () => { term.focus() }
    ws.onmessage = (e) => { term.write(e.data) }
    ws.onclose = () => { term.write('\r\n[Connection closed]\r\n') }
    ws.onerror = () => { term.write('\r\n[Connection error]\r\n') }

    term.onData((data) => {
      if (ws.readyState !== WebSocket.OPEN) return
      if (data === '\r') {
        term.write('\r\n')
        ws.send(inputBufRef.current)
        inputBufRef.current = ''
      } else if (data === '\x7f') {
        if (inputBufRef.current.length > 0) {
          inputBufRef.current = inputBufRef.current.slice(0, -1)
          term.write('\b \b')
        }
      } else {
        inputBufRef.current += data
        term.write(data)
      }
    })

    return () => { cleanupTerminal() }
  }, [supportSession, cleanupTerminal])

  useEffect(() => {
    return () => { cleanupTerminal() }
  }, [cleanupTerminal])

  useEffect(() => {
    if (expiryTimerRef.current) { clearInterval(expiryTimerRef.current); expiryTimerRef.current = null }
    if (!supportSession?.connection?.expiresAt) { setExpiryRemaining(null); return }
    const tick = () => {
      const now = Date.now()
      const exp = new Date(supportSession.connection.expiresAt).getTime()
      const diff = Math.max(0, Math.floor((exp - now) / 1000))
      setExpiryRemaining(diff)
      if (diff <= 0) {
        clearInterval(expiryTimerRef.current)
        expiryTimerRef.current = null
        cleanupTerminal()
        api.endSupport(deviceId).catch(() => {})
        setSupportSession(null)
      }
    }
    tick()
    expiryTimerRef.current = setInterval(tick, 1000)
    return () => { if (expiryTimerRef.current) { clearInterval(expiryTimerRef.current); expiryTimerRef.current = null } }
  }, [supportSession, cleanupTerminal, deviceId])

  const handleStartSAC = async () => {
    try {
      const session = await api.startSAC(deviceId)
      setSacSession(session)
    } catch (err) { console.error(err) }
  }

  const handleEndSAC = async () => {
    try {
      await api.endSAC(deviceId)
      setSacSession(null)
    } catch (err) { console.error(err) }
  }

  const handleStartSupport = async () => {
    try {
      const session = await api.startSupport(deviceId)
      setSupportSession(session)
    } catch (err) { console.error(err) }
  }

  const handleEndSupport = async () => {
    try {
      cleanupTerminal()
      await api.endSupport(deviceId)
      setSupportSession(null)
    } catch (err) { console.error(err) }
  }

  if (loading) {
    return (
      <div className="flex items-center justify-center py-20">
        <Activity className="w-8 h-8 text-[#0076CE] animate-spin" />
      </div>
    )
  }

  if (!device) {
    return <div className="text-center py-20 text-gray-500">Device not found</div>
  }

  const stateMetric = telemetry?.metrics?.find(m => m.metric === 'telemetry_state')
  const telemetryChartData = stateMetric?.timestamps?.map((ts, i) => {
    const v = stateMetric.values[i] || {}
    const latency = typeof v === 'object' ? (v.latencyMinutes ?? 0) : 0
    const msgCount = typeof v === 'object' ? (v.messageCount ?? 0) : 0
    const state = typeof v === 'object' ? (v.state || 'RED') : (v || 'RED')
    return {
      time: new Date(ts).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      latency,
      messageCount: msgCount,
      state,
    }
  }) || []

  const connHistoryRaw = connectivity?.connectivityHistory?.map(entry => ({
    time: new Date(entry.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
    statusValue: CONN_VALUE[entry.status] ?? 0,
    status: entry.status,
  })) || []

  // Build pair-wise segments: one Line per consecutive pair, colored by destination state
  const connPairs = []
  for (let i = 0; i < connHistoryRaw.length - 1; i++) {
    const dest = connHistoryRaw[i + 1]
    connPairs.push({ idx: i, color: dest.status === 'ONLINE' ? '#059669' : '#dc2626' })
  }
  // Build chart data with per-pair dataKeys
  const connHistoryData = connHistoryRaw.map((pt, i) => {
    const row = { ...pt }
    connPairs.forEach((pair) => {
      if (i === pair.idx || i === pair.idx + 1) {
        row[`p${pair.idx}`] = pt.statusValue
      }
    })
    return row
  })

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <button onClick={() => navigate('/devices')} className="flex items-center gap-1 text-sm text-gray-500 hover:text-gray-900 transition-colors">
          <ArrowLeft className="w-4 h-4" /> Back to Devices
        </button>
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

      <div className="bg-white rounded-xl border border-gray-200 p-5">
        <div className="flex items-start justify-between">
          <div className="flex items-center gap-4">
            <div className="w-12 h-12 rounded-xl bg-blue-50 border border-blue-200 flex items-center justify-center">
              <Monitor className="w-6 h-6 text-[#0076CE]" />
            </div>
            <div>
              <h2 className="text-xl font-bold text-gray-900">{device.product || device.hostname}</h2>
              <p className="text-sm text-gray-500">{device.deviceId} · {device.model} · v{device.dcmVersion}</p>
              <div className="flex items-center gap-3 mt-2">
                <span className="flex items-center gap-1 text-xs text-gray-500">
                  <Clock className="w-3.5 h-3.5" /> {device.uptimeHours ?? 0}h uptime
                </span>
                <span className="flex items-center gap-1 text-xs text-gray-500">
                  <Wifi className="w-3.5 h-3.5" /> {device.status}
                </span>
                {device.tags?.map(tag => (
                  <span key={tag} className="px-2 py-0.5 bg-gray-100 rounded text-xs text-gray-600">{tag}</span>
                ))}
              </div>
            </div>
          </div>
          <StatusBadge status={device.status} />
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white rounded-xl border border-gray-200 p-5">
          <h3 className="font-semibold text-gray-900 mb-4 flex items-center gap-2">
            <Wifi className="w-4 h-4 text-emerald-600" /> Connectivity History
          </h3>
          {connHistoryData.length > 0 ? (
            <ResponsiveContainer width="100%" height={280}>
              <LineChart data={connHistoryData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                <XAxis dataKey="time" stroke="#6b7280" fontSize={11} />
                <YAxis
                  stroke="#6b7280"
                  fontSize={11}
                  domain={[0, 1]}
                  ticks={[0, 1]}
                  tickFormatter={v => ['OFFLINE', 'ONLINE'][v] || ''}
                />
                <Tooltip
                  contentStyle={{ backgroundColor: '#ffffff', border: '1px solid #e5e7eb', borderRadius: '8px', color: '#374151' }}
                  content={({ payload, label }) => {
                    if (!payload || !payload.length) return null
                    const entry = payload.find(p => p.value != null)
                    if (!entry) return null
                    const status = entry.value === 1 ? 'ONLINE' : 'OFFLINE'
                    const color = entry.value === 1 ? '#059669' : '#dc2626'
                    return (
                      <div style={{ backgroundColor: '#fff', border: '1px solid #e5e7eb', borderRadius: 8, padding: '8px 12px' }}>
                        <p style={{ fontSize: 12, color: '#6b7280', margin: 0 }}>{label}</p>
                        <p style={{ fontSize: 13, color, fontWeight: 600, margin: '4px 0 0' }}>{status}</p>
                      </div>
                    )
                  }}
                />
                {connPairs.map((pair) => (
                  <Line
                    key={pair.idx}
                    type="stepAfter"
                    dataKey={`p${pair.idx}`}
                    stroke={pair.color}
                    strokeWidth={2}
                    dot={(props) => {
                      if (props.value == null) return null
                      const ptStatus = connHistoryData[props.index]?.status
                      const dotColor = ptStatus === 'ONLINE' ? '#059669' : '#dc2626'
                      return <circle cx={props.cx} cy={props.cy} r={3} fill={dotColor} />
                    }}
                    connectNulls={false}
                    legendType="none"
                    isAnimationActive={false}
                  />
                ))}
              </LineChart>
            </ResponsiveContainer>
          ) : (
            <div className="text-center py-10 text-gray-400">No connectivity history available</div>
          )}
        </div>

        <div className="bg-white rounded-xl border border-gray-200 p-5">
          <h3 className="font-semibold text-gray-900 mb-4 flex items-center gap-2">
            <Activity className="w-4 h-4 text-[#0076CE]" /> Telemetry State <span className="text-xs text-gray-400 font-normal">(latency vs messages)</span>
          </h3>
          {telemetryChartData.length > 0 ? (
            <ResponsiveContainer width="100%" height={280}>
              <BarChart data={telemetryChartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                <XAxis dataKey="time" stroke="#6b7280" fontSize={11} />
                <YAxis yAxisId="left" stroke="#6b7280" fontSize={11} label={{ value: 'Latency (min)', angle: -90, position: 'insideLeft', style: { fontSize: 10, fill: '#6b7280' } }} />
                <YAxis yAxisId="right" orientation="right" stroke="#6b7280" fontSize={11} label={{ value: 'Messages', angle: 90, position: 'insideRight', style: { fontSize: 10, fill: '#6b7280' } }} />
                <Tooltip
                  contentStyle={{ backgroundColor: '#ffffff', border: '1px solid #e5e7eb', borderRadius: '8px', color: '#374151' }}
                  formatter={(value, name) => {
                    if (name === 'Latency') return [`${value} min`, name]
                    return [value, name]
                  }}
                />
                <Legend />
                <Bar yAxisId="left" dataKey="latency" name="Latency" radius={[3, 3, 0, 0]}>
                  {telemetryChartData.map((entry, idx) => (
                    <Cell key={idx} fill={getStateColor(entry.latency)} />
                  ))}
                </Bar>
                <Line yAxisId="right" type="monotone" dataKey="messageCount" name="Messages" stroke="#0076CE" strokeWidth={2} dot={{ r: 3, fill: '#0076CE' }} />
              </BarChart>
            </ResponsiveContainer>
          ) : (
            <div className="text-center py-10 text-gray-400">No telemetry data available</div>
          )}
          <div className="flex justify-center gap-4 mt-2">
            <span className="flex items-center gap-1 text-xs text-gray-500"><span className="w-3 h-3 rounded" style={{backgroundColor:'#059669'}} /> &lt;15 min</span>
            <span className="flex items-center gap-1 text-xs text-gray-500"><span className="w-3 h-3 rounded" style={{backgroundColor:'#d97706'}} /> &gt;45 min</span>
            <span className="flex items-center gap-1 text-xs text-gray-500"><span className="w-3 h-3 rounded" style={{backgroundColor:'#dc2626'}} /> &gt;60 min</span>
          </div>
        </div>
      </div>

      <div className="bg-white rounded-xl border border-gray-200">
        <div className="flex items-center justify-between px-5 py-4 border-b border-gray-200">
          <h3 className="font-semibold text-gray-900">Management</h3>
        </div>
        <div className="p-5 grid grid-cols-1 md:grid-cols-2 gap-4 items-start">
          <div className="bg-gray-50 rounded-lg p-4 border border-gray-200">
            <div className="flex items-center justify-between mb-2">
              <div className="flex items-center gap-2">
                <Terminal className="w-4 h-4 text-orange-500" />
                <span className="text-sm font-medium text-gray-900">SAC On-Demand</span>
              </div>
              {sacSession ? (
                <span className="text-xs text-emerald-600">Active</span>
              ) : (
                <span className="text-xs text-gray-400">Inactive</span>
              )}
            </div>
            <p className="text-xs text-gray-500 mb-3">Start a Special Administration Console session for emergency access.</p>
            {sacSession ? (
              <div>
                <p className="text-xs text-gray-500 mb-2">Session: {sacSession.sessionId} · Started: {new Date(sacSession.startedAt).toLocaleTimeString()}</p>
                <button onClick={handleEndSAC} className="px-3 py-1.5 bg-red-600 hover:bg-red-700 text-white text-xs rounded-lg transition-colors">
                  End Session
                </button>
              </div>
            ) : (
              <button onClick={handleStartSAC} className="px-3 py-1.5 bg-orange-600 hover:bg-orange-700 text-white text-xs rounded-lg transition-colors">
                Start SAC
              </button>
            )}
          </div>

          <div className="bg-gray-50 rounded-lg p-4 border border-gray-200">
            <div className="flex items-center justify-between mb-2">
              <div className="flex items-center gap-2">
                <Headphones className="w-4 h-4 text-[#0076CE]" />
                <span className="text-sm font-medium text-gray-900">Remote Support</span>
              </div>
              {supportSession ? (
                <span className="text-xs bg-emerald-100 text-emerald-700 px-2 py-0.5 rounded-full font-medium">{supportSession.status}</span>
              ) : (
                <span className="text-xs text-gray-400">Inactive</span>
              )}
            </div>
            <p className="text-xs text-gray-500 mb-3">Initiate a remote troubleshooting session with the device.</p>
            {supportSession ? (
              <div className="space-y-3">
                <p className="text-xs text-gray-500">Session: {supportSession.sessionId} · Started: {new Date(supportSession.startedAt).toLocaleTimeString()}</p>

                {supportSession.connection && (
                  <div className="bg-white rounded-lg border border-gray-200 p-3 space-y-2">
                    <div className="flex items-center gap-2 mb-1">
                      <Terminal className="w-3.5 h-3.5 text-[#0076CE]" />
                      <span className="text-xs font-semibold text-gray-900">SSH Connection Details</span>
                    </div>
                    <div className="grid grid-cols-2 gap-2 text-xs">
                      <div><span className="text-gray-500">Host:</span> <span className="font-mono font-medium text-gray-900">{supportSession.connection.host}</span></div>
                      <div><span className="text-gray-500">Port:</span> <span className="font-mono font-medium text-gray-900">{supportSession.connection.port}</span></div>
                      <div><span className="text-gray-500">Username:</span> <span className="font-mono font-medium text-gray-900">{supportSession.connection.username}</span></div>
                      <div><span className="text-gray-500">Password:</span> <span className="font-mono font-medium text-gray-900">{supportSession.connection.password}</span></div>
                    </div>
                    <div className="bg-gray-900 rounded-lg px-3 py-2 flex items-center justify-between">
                      <code className="text-xs text-emerald-400 font-mono">{supportSession.connection.sshCommand}</code>
                      <button
                        onClick={() => { navigator.clipboard.writeText(supportSession.connection.sshCommand); setSshCopied(true); setTimeout(() => setSshCopied(false), 2000); }}
                        className="ml-2 p-1 rounded hover:bg-gray-700 transition-colors"
                        title="Copy SSH command"
                      >
                        {sshCopied ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5 text-gray-400" />}
                      </button>
                    </div>
                    <div className="flex items-center justify-between">
                      <a
                        href={`ssh://${supportSession.connection.username}@${supportSession.connection.host}:${supportSession.connection.port}`}
                        className="inline-flex items-center gap-1 text-xs text-[#0076CE] hover:underline"
                      >
                        <ExternalLink className="w-3 h-3" /> Open in PuTTY / Terminal
                      </a>
                      <span className={`text-[10px] font-mono font-medium ${expiryRemaining !== null && expiryRemaining <= 60 ? 'text-red-500' : expiryRemaining !== null && expiryRemaining <= 300 ? 'text-amber-500' : 'text-gray-400'}`}>
                        {expiryRemaining !== null
                          ? `⏱ ${Math.floor(expiryRemaining / 60).toString().padStart(2, '0')}:${(expiryRemaining % 60).toString().padStart(2, '0')} remaining`
                          : `Expires: ${new Date(supportSession.connection.expiresAt).toLocaleTimeString()}`}
                      </span>
                    </div>
                  </div>
                )}

                {supportSession.connection?.wsTerminal && (
                  <div className="rounded-lg overflow-hidden border border-gray-700">
                    <div className="bg-gray-800 px-3 py-1.5 flex items-center gap-2">
                      <Terminal className="w-3.5 h-3.5 text-emerald-400" />
                      <span className="text-[11px] text-gray-300 font-medium">iDRAC Remote Terminal</span>
                    </div>
                    <div ref={termRef} style={{ padding: '4px', background: '#1a1a2e' }} />
                  </div>
                )}

                {supportSession.rbac && (
                  <div className="flex items-center gap-2 text-[10px] text-gray-400">
                    <span>RBAC: <span className="text-emerald-600 font-medium">Authorized</span></span>
                    <span>· Role: {supportSession.rbac.role}</span>
                  </div>
                )}

                <button onClick={handleEndSupport} className="px-3 py-1.5 bg-red-600 hover:bg-red-700 text-white text-xs rounded-lg transition-colors">
                  End Session
                </button>
              </div>
            ) : (
              <button onClick={handleStartSupport} className="px-3 py-1.5 bg-blue-600 hover:bg-blue-700 text-white text-xs rounded-lg transition-colors">
                Start Support
              </button>
            )}
          </div>
        </div>
      </div>

      {deviceAlerts.length > 0 && (
        <div className="bg-white rounded-xl border border-gray-200">
          <button onClick={() => setAlertsExpanded(!alertsExpanded)} className="flex items-center justify-between w-full px-5 py-4 border-b border-gray-200 cursor-pointer hover:bg-gray-50 transition-colors">
            <div className="flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 text-amber-500" />
              <h3 className="font-semibold text-gray-900">AI Alerts</h3>
              <span className="text-xs bg-red-100 text-red-700 px-2 py-0.5 rounded-full font-medium">{deviceAlerts.length}</span>
            </div>
            {alertsExpanded ? <ChevronUp className="w-4 h-4 text-gray-400" /> : <ChevronDown className="w-4 h-4 text-gray-400" />}
          </button>
          {alertsExpanded && (
            <div className="p-5 space-y-3">
              {deviceAlerts.map((alert) => (
                <div key={alert.alertId} className={`rounded-lg p-3 border ${
                  alert.severity === 'critical' ? 'bg-red-50 border-red-200' : 'bg-amber-50 border-amber-200'
                }`}>
                  <div className="flex items-start justify-between">
                    <div className="flex-1">
                      <div className="flex items-center gap-2 mb-1">
                        <span className={`text-xs font-semibold uppercase px-1.5 py-0.5 rounded ${
                          alert.severity === 'critical' ? 'bg-red-100 text-red-700' : 'bg-amber-100 text-amber-700'
                        }`}>{alert.severity}</span>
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
          )}
        </div>
      )}

      <div className="bg-white rounded-xl border border-gray-200">
        <div className="flex items-center justify-between px-5 py-4 border-b border-gray-200">
          <div className="flex items-center gap-2">
            <Brain className="w-5 h-5 text-[#0076CE]" />
            <h3 className="font-semibold text-gray-900">AI Analysis</h3>
            <span className="text-xs text-gray-400">Multi-Agent Pipeline</span>
          </div>
          {!aiAnalysisLoading && (
            <button onClick={fetchAIAnalysis} className="flex items-center gap-1.5 px-3 py-1.5 bg-[#0076CE] hover:bg-[#005fa3] text-white text-xs rounded-lg transition-colors">
              <RefreshCw className="w-3 h-3" />
              {aiAnalysis ? 'Re-run' : 'Run Analysis'}
            </button>
          )}
        </div>

        <div className="p-5">
          {aiAnalysisLoading && (
            <div className="flex items-center justify-center py-8">
              <Loader2 className="w-6 h-6 text-[#0076CE] animate-spin" />
              <span className="ml-2 text-gray-500">Running multi-agent analysis...</span>
            </div>
          )}

          {!aiAnalysisLoading && !aiAnalysis && (
            <div className="text-center py-8 text-gray-400">
              <Bot className="w-10 h-10 mx-auto mb-2 opacity-50" />
              <p>Click "Run Analysis" to trigger the multi-agent pipeline</p>
              <p className="text-xs mt-1">K8s · Dynatrace · Database · Kafka → RCA · Analyst · Summary · Suggest</p>
            </div>
          )}

          {!aiAnalysisLoading && aiAnalysis && (
            <div>
              {/* Tab Bar */}
              <div className="flex border-b border-gray-200 mb-4">
                {[
                  { key: 'summary', label: 'Summary' },
                  { key: 'rca', label: 'RCA' },
                  { key: 'analyst', label: 'Analyst' },
                  { key: 'suggest', label: 'Suggest' },
                  { key: 'cluster', label: 'Cluster' },
                ].map(tab => (
                  <button
                    key={tab.key}
                    onClick={() => setAiTab(tab.key)}
                    className={`px-4 py-2 text-xs font-medium border-b-2 transition-colors ${
                      aiTab === tab.key
                        ? 'border-[#0076CE] text-[#0076CE]'
                        : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'
                    }`}
                  >
                    {tab.label}
                    {tab.key === 'suggest' && aiAnalysis.suggest?.totalSuggestions > 0 && (
                      <span className="ml-1.5 text-[10px] bg-gray-100 text-gray-600 px-1.5 py-0.5 rounded-full">{aiAnalysis.suggest.totalSuggestions}</span>
                    )}
                    {tab.key === 'cluster' && (
                      <span className="ml-1.5 text-[10px] bg-gray-100 text-gray-600 px-1.5 py-0.5 rounded-full">{aiAnalysis.clusterAgents.length}</span>
                    )}
                  </button>
                ))}
              </div>

              {/* Summary Tab */}
              {aiTab === 'summary' && (
                <div className={`rounded-lg p-4 border ${
                  aiAnalysis.summary.overallSeverity === 'critical' ? 'bg-red-50 border-red-200' :
                  aiAnalysis.summary.overallSeverity === 'high' ? 'bg-orange-50 border-orange-200' :
                  aiAnalysis.summary.overallSeverity === 'warning' ? 'bg-amber-50 border-amber-200' :
                  'bg-emerald-50 border-emerald-200'
                }`}>
                  <div className="flex items-center gap-2 mb-2">
                    <span className={`text-xs font-semibold uppercase px-2 py-0.5 rounded ${
                      aiAnalysis.summary.overallSeverity === 'critical' ? 'bg-red-100 text-red-700' :
                      aiAnalysis.summary.overallSeverity === 'high' ? 'bg-orange-100 text-orange-700' :
                      aiAnalysis.summary.overallSeverity === 'warning' ? 'bg-amber-100 text-amber-700' :
                      'bg-emerald-100 text-emerald-700'
                    }`}>{aiAnalysis.summary.overallSeverity}</span>
                    <span className="text-sm font-medium text-gray-900">Executive Summary</span>
                  </div>
                  <p className="text-sm text-gray-700 leading-relaxed">{aiAnalysis.summary.executiveSummary}</p>
                  {aiAnalysis.summary.recommendedActions?.length > 0 && (
                    <div className="mt-3 space-y-1">
                      <span className="text-xs font-medium text-gray-500">Recommended Actions:</span>
                      {aiAnalysis.summary.recommendedActions.map((a, i) => (
                        <p key={i} className="text-xs text-gray-600">→ {a}</p>
                      ))}
                    </div>
                  )}
                  <div className="mt-3 grid grid-cols-4 gap-2">
                    <div className="text-center bg-white rounded-lg p-2 border border-gray-200">
                      <div className="text-lg font-bold text-red-600">{aiAnalysis.summary.systemBreakdown.critical}</div>
                      <div className="text-[10px] text-gray-500">Critical</div>
                    </div>
                    <div className="text-center bg-white rounded-lg p-2 border border-gray-200">
                      <div className="text-lg font-bold text-amber-600">{aiAnalysis.summary.systemBreakdown.warning}</div>
                      <div className="text-[10px] text-gray-500">Warning</div>
                    </div>
                    <div className="text-center bg-white rounded-lg p-2 border border-gray-200">
                      <div className="text-lg font-bold text-emerald-600">{aiAnalysis.summary.systemBreakdown.healthy}</div>
                      <div className="text-[10px] text-gray-500">Healthy</div>
                    </div>
                    <div className="text-center bg-white rounded-lg p-2 border border-gray-200">
                      <div className="text-lg font-bold text-gray-700">{aiAnalysis.summary.systemBreakdown.total}</div>
                      <div className="text-[10px] text-gray-500">Total</div>
                    </div>
                  </div>
                </div>
              )}

              {/* RCA Tab */}
              {aiTab === 'rca' && (
                <div className="bg-gray-50 rounded-lg p-4 border border-gray-200">
                  <div className="flex items-center gap-2 mb-3">
                    <span className="text-xs font-semibold text-[#0076CE] uppercase">Root Cause Analysis</span>
                    <span className="text-xs bg-blue-50 text-blue-700 px-2 py-0.5 rounded-full">Confidence: {Math.round(aiAnalysis.rca.confidence * 100)}%</span>
                  </div>
                  <p className="text-sm text-gray-700 mb-3">{aiAnalysis.rca.rootCause}</p>
                  {aiAnalysis.rca.evidenceChain?.length > 0 && (
                    <div className="space-y-1.5">
                      <span className="text-xs font-medium text-gray-500">Evidence Chain:</span>
                      {aiAnalysis.rca.evidenceChain.map((e, i) => (
                        <div key={i} className="flex items-start gap-2 bg-white rounded p-2 border border-gray-200">
                          <span className="text-[10px] bg-gray-100 text-gray-500 px-1.5 py-0.5 rounded font-mono">{i + 1}</span>
                          <p className="text-xs text-gray-600">{e}</p>
                        </div>
                      ))}
                    </div>
                  )}
                  {(aiAnalysis.rca.criticalSystems?.length > 0 || aiAnalysis.rca.warningSystems?.length > 0) && (
                    <div className="mt-3 flex gap-3">
                      {aiAnalysis.rca.criticalSystems?.length > 0 && (
                        <div className="text-xs"><span className="font-medium text-red-600">Critical:</span> {aiAnalysis.rca.criticalSystems.join(', ')}</div>
                      )}
                      {aiAnalysis.rca.warningSystems?.length > 0 && (
                        <div className="text-xs"><span className="font-medium text-amber-600">Warning:</span> {aiAnalysis.rca.warningSystems.join(', ')}</div>
                      )}
                    </div>
                  )}
                </div>
              )}

              {/* Analyst Tab */}
              {aiTab === 'analyst' && (
                <div className="space-y-3">
                  <div className="flex items-center gap-2 mb-1">
                    <span className="text-xs font-semibold text-[#0076CE] uppercase">Cross-Domain Correlations</span>
                    {aiAnalysis.analyst.impactAreas?.length > 0 && (
                      <span className="text-xs text-gray-400">Impact: {aiAnalysis.analyst.impactAreas.join(', ')}</span>
                    )}
                  </div>
                  {aiAnalysis.analyst.insights?.map((ins, i) => (
                    <div key={i} className={`rounded-lg p-3 border ${
                      ins.severity === 'critical' ? 'bg-red-50 border-red-200' :
                      ins.severity === 'warning' ? 'bg-amber-50 border-amber-200' :
                      'bg-gray-50 border-gray-200'
                    }`}>
                      <div className="flex items-center gap-2 mb-1">
                        <span className="text-xs font-medium text-gray-900">{ins.correlation}</span>
                        <span className={`text-[10px] uppercase font-semibold px-1.5 py-0.5 rounded ${
                          ins.severity === 'critical' ? 'bg-red-100 text-red-600' :
                          ins.severity === 'warning' ? 'bg-amber-100 text-amber-600' :
                          'bg-emerald-100 text-emerald-600'
                        }`}>{ins.severity}</span>
                      </div>
                      <p className="text-xs text-gray-600">{ins.detail}</p>
                    </div>
                  ))}
                  {(!aiAnalysis.analyst.insights || aiAnalysis.analyst.insights.length === 0) && (
                    <p className="text-sm text-gray-400 text-center py-4">No cross-domain correlations detected.</p>
                  )}
                </div>
              )}

              {/* Suggest Tab */}
              {aiTab === 'suggest' && (
                <div className="space-y-3">
                  <div className="flex items-center gap-2 mb-1">
                    <span className="text-xs font-semibold text-[#0076CE] uppercase">Remediation Suggestions</span>
                    <span className="text-xs text-gray-400">{aiAnalysis.suggest?.totalSuggestions || 0} suggestion{(aiAnalysis.suggest?.totalSuggestions || 0) !== 1 ? 's' : ''}</span>
                  </div>
                  {aiAnalysis.suggest?.suggestions?.map((sug, i) => (
                    <div key={i} className={`rounded-lg p-3 border ${
                      sug.priority === 'critical' ? 'bg-red-50 border-red-200' :
                      sug.priority === 'high' ? 'bg-orange-50 border-orange-200' :
                      sug.priority === 'medium' ? 'bg-amber-50 border-amber-200' :
                      'bg-gray-50 border-gray-200'
                    }`}>
                      <div className="flex items-center gap-2 mb-1">
                        <span className={`text-[10px] uppercase font-semibold px-1.5 py-0.5 rounded ${
                          sug.priority === 'critical' ? 'bg-red-100 text-red-600' :
                          sug.priority === 'high' ? 'bg-orange-100 text-orange-600' :
                          sug.priority === 'medium' ? 'bg-amber-100 text-amber-600' :
                          'bg-emerald-100 text-emerald-600'
                        }`}>{sug.priority}</span>
                        <span className="text-xs text-gray-500">Confidence: {Math.round(sug.confidence * 100)}%</span>
                        <span className="text-[10px] text-gray-400">via {sug.source}</span>
                      </div>
                      <p className="text-sm text-gray-700 mb-1">{sug.action}</p>
                      <p className="text-xs text-emerald-600">Impact: {sug.expectedImpact}</p>
                    </div>
                  ))}
                  {(!aiAnalysis.suggest?.suggestions || aiAnalysis.suggest.suggestions.length === 0) && (
                    <p className="text-sm text-gray-400 text-center py-4">No suggestions available.</p>
                  )}
                </div>
              )}

              {/* Cluster Tab */}
              {aiTab === 'cluster' && (
                <div>
                  <span className="text-xs font-semibold text-gray-500 uppercase mb-3 block">Cluster Agent Diagnostics</span>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                    {aiAnalysis.clusterAgents.map((agent) => (
                      <div key={agent.agent} className={`rounded-lg p-3 border ${
                        agent.status === 'critical' ? 'bg-red-50 border-red-200' :
                        agent.status === 'warning' ? 'bg-amber-50 border-amber-200' :
                        'bg-emerald-50 border-emerald-200'
                      }`}>
                        <div className="flex items-center justify-between mb-2">
                          <span className="text-sm font-medium text-gray-900">{agent.agent}</span>
                          <span className={`text-[10px] uppercase font-semibold px-1.5 py-0.5 rounded ${
                            agent.status === 'critical' ? 'bg-red-100 text-red-600' :
                            agent.status === 'warning' ? 'bg-amber-100 text-amber-600' :
                            'bg-emerald-100 text-emerald-600'
                          }`}>{agent.status}</span>
                        </div>
                        <div className="space-y-1">
                          {agent.findings.map((f, i) => (
                            <p key={i} className="text-xs text-gray-600">• {f}</p>
                          ))}
                        </div>
                        <div className="mt-2 flex flex-wrap gap-2">
                          {Object.entries(agent.metrics).map(([k, v]) => (
                            <span key={k} className="text-[10px] bg-white border border-gray-200 px-1.5 py-0.5 rounded text-gray-500">
                              {k}: <strong className="text-gray-700">{typeof v === 'number' ? v.toLocaleString() : v}</strong>
                            </span>
                          ))}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              <p className="text-[10px] text-gray-400 text-right mt-4">Analysis completed: {new Date(aiAnalysis.summary.timestamp).toLocaleString()}</p>
            </div>
          )}
        </div>
      </div>

    </div>
  )
}
