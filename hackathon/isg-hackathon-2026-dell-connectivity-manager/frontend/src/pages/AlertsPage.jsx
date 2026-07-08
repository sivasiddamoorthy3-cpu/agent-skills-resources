import { useState, useEffect } from 'react'
import { AlertTriangle, Bell, Loader2, RefreshCw } from 'lucide-react'
import { api } from '../services/api'
import SeverityBadge from '../components/SeverityBadge'

export default function AlertsPage() {
  const [alerts, setAlerts] = useState([])
  const [loading, setLoading] = useState(true)
  const [scanning, setScanning] = useState(false)

  useEffect(() => {
    loadAlerts()
  }, [])

  const loadAlerts = async () => {
    try {
      const data = await api.getAlerts()
      setAlerts(data.alerts)
    } catch (err) {
      console.error(err)
    } finally {
      setLoading(false)
    }
  }

  const scanAllDevices = async () => {
    setScanning(true)
    try {
      const devicesData = await api.getDevices()
      const allAlerts = []
      for (const device of devicesData.devices) {
        try {
          const result = await api.detectAnomalies(device.deviceId)
          if (result.alerts?.length > 0) {
            for (const alert of result.alerts) {
              await api.createAlert(alert)
              allAlerts.push(alert)
            }
          }
        } catch (err) {
          console.error(`Error scanning ${device.deviceId}:`, err)
        }
      }
      await loadAlerts()
    } catch (err) {
      console.error(err)
    } finally {
      setScanning(false)
    }
  }

  if (loading) {
    return (
      <div className="flex items-center justify-center py-20">
        <Loader2 className="w-8 h-8 text-[#0076CE] animate-spin" />
      </div>
    )
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold text-gray-900">Alerts</h2>
          <p className="text-gray-500 mt-1">{alerts.length} alert(s)</p>
        </div>
        <button
          onClick={scanAllDevices}
          disabled={scanning}
          className="flex items-center gap-2 px-4 py-2 bg-[#0076CE] hover:bg-[#005fa3] disabled:opacity-50 text-white text-sm rounded-lg transition-colors"
        >
          {scanning ? <Loader2 className="w-4 h-4 animate-spin" /> : <RefreshCw className="w-4 h-4" />}
          {scanning ? 'Scanning...' : 'Scan All Devices'}
        </button>
      </div>

      {alerts.length === 0 ? (
        <div className="bg-white rounded-xl border border-gray-200 p-10 text-center">
          <Bell className="w-12 h-12 text-gray-300 mx-auto mb-3" />
          <p className="text-gray-500">No alerts yet. Click "Scan All Devices" to run AI anomaly detection.</p>
        </div>
      ) : (
        <div className="space-y-3">
          {alerts.map((alert, i) => (
            <div key={i} className="bg-white rounded-xl border border-gray-200 p-5">
              <div className="flex items-start justify-between mb-2">
                <div className="flex items-center gap-3">
                  <AlertTriangle className={`w-5 h-5 ${alert.severity === 'critical' ? 'text-red-400' : 'text-amber-400'}`} />
                  <div>
                    <h3 className="text-sm font-semibold text-gray-900">{alert.title}</h3>
                    <p className="text-xs text-gray-400 mt-0.5">Device: {alert.deviceId} · {new Date(alert.createdAt).toLocaleString()}</p>
                  </div>
                </div>
                <SeverityBadge severity={alert.severity} />
              </div>
              <p className="text-sm text-gray-600 ml-8">{alert.description}</p>
              {alert.recommendedAction && (
                <div className="ml-8 mt-2 bg-emerald-50 border border-emerald-200 rounded-lg p-2.5">
                  <p className="text-xs text-emerald-700">
                    <span className="font-semibold">Recommended:</span> {alert.recommendedAction}
                  </p>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
