import { useState } from 'react'
import { Brain, FileText, Lightbulb, AlertTriangle, Search, Loader2 } from 'lucide-react'
import { api } from '../services/api'
import SeverityBadge from './SeverityBadge'

export default function AIPanel({ deviceId }) {
  const [activeTab, setActiveTab] = useState('analyze')
  const [loading, setLoading] = useState(false)
  const [result, setResult] = useState(null)
  const [error, setError] = useState(null)

  const tabs = [
    { id: 'analyze', label: 'Analyze', icon: Search },
    { id: 'summarize', label: 'Summarize', icon: FileText },
    { id: 'suggest', label: 'Suggest', icon: Lightbulb },
    { id: 'report', label: 'Report', icon: FileText },
    { id: 'anomalies', label: 'Anomalies', icon: AlertTriangle },
  ]

  const runAction = async (action) => {
    setLoading(true)
    setError(null)
    setResult(null)
    try {
      let data
      switch (action) {
        case 'analyze': data = await api.analyzeLogs(deviceId); break
        case 'summarize': data = await api.summarizeLogs(deviceId); break
        case 'suggest': data = await api.getSuggestions(deviceId); break
        case 'report': data = await api.generateReport(deviceId); break
        case 'anomalies': data = await api.detectAnomalies(deviceId); break
      }
      setResult({ type: action, data })
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="bg-white rounded-xl border border-gray-200">
      <div className="flex items-center gap-2 px-4 py-3 border-b border-gray-200">
        <Brain className="w-5 h-5 text-[#0076CE]" />
        <h3 className="font-semibold text-gray-900">AI Intelligence</h3>
      </div>

      <div className="flex border-b border-gray-200">
        {tabs.map(tab => (
          <button
            key={tab.id}
            onClick={() => { setActiveTab(tab.id); runAction(tab.id) }}
            className={`flex items-center gap-1.5 px-4 py-2.5 text-sm font-medium transition-colors ${
              activeTab === tab.id
                ? 'text-[#0076CE] border-b-2 border-[#0076CE] bg-blue-50'
                : 'text-gray-500 hover:text-gray-900'
            }`}
          >
            <tab.icon className="w-3.5 h-3.5" />
            {tab.label}
          </button>
        ))}
      </div>

      <div className="p-4 min-h-[200px]">
        {loading && (
          <div className="flex items-center justify-center py-8">
            <Loader2 className="w-6 h-6 text-[#0076CE] animate-spin" />
            <span className="ml-2 text-gray-500">AI is analyzing...</span>
          </div>
        )}

        {error && (
          <div className="bg-red-50 border border-red-200 rounded-lg p-3 text-red-700 text-sm">
            {error}
          </div>
        )}

        {!loading && !error && !result && (
          <div className="text-center py-8 text-gray-400">
            <Brain className="w-10 h-10 mx-auto mb-2 opacity-50" />
            <p>Click a tab above to run AI analysis</p>
          </div>
        )}

        {!loading && result && <ResultView result={result} />}
      </div>
    </div>
  )
}

function ResultView({ result }) {
  const { type, data } = result

  if (type === 'analyze') {
    return (
      <div className="space-y-4">
        <div className="flex items-center gap-2">
          <SeverityBadge severity={data.severity} />
          <span className="text-sm text-gray-500">Confidence: {(data.confidence * 100).toFixed(0)}%</span>
        </div>
        <p className="text-sm text-gray-700">{data.summary}</p>
        {data.rootCause && (
          <div className="bg-amber-50 rounded-lg p-3 border border-amber-200">
            <h4 className="text-xs font-semibold text-amber-700 uppercase mb-1">Root Cause</h4>
            <p className="text-sm text-gray-700">{data.rootCause}</p>
          </div>
        )}
        {data.errors?.length > 0 && (
          <div>
            <h4 className="text-xs font-semibold text-red-600 uppercase mb-2">Errors ({data.errors.length})</h4>
            <div className="space-y-1">
              {data.errors.map((e, i) => (
                <div key={i} className="text-xs bg-red-50 border border-red-200 rounded p-2">
                  <span className="text-gray-400">{e.timestamp}</span>
                  <span className="ml-2 text-red-700">{e.message}</span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    )
  }

  if (type === 'summarize') {
    return (
      <div className="space-y-4">
        <p className="text-sm text-gray-700 leading-relaxed">{data.summary}</p>
        {data.keyEvents?.length > 0 && (
          <div>
            <h4 className="text-xs font-semibold text-[#0076CE] uppercase mb-2">Key Events</h4>
            <div className="space-y-1">
              {data.keyEvents.map((e, i) => (
                <div key={i} className="text-xs text-gray-600 bg-gray-50 rounded p-2 font-mono">{e}</div>
              ))}
            </div>
          </div>
        )}
        {data.stats && (
          <div className="grid grid-cols-5 gap-2">
            {Object.entries(data.stats).map(([k, v]) => (
              <div key={k} className="bg-gray-50 rounded p-2 text-center">
                <div className="text-lg font-bold text-gray-900">{v}</div>
                <div className="text-xs text-gray-500 capitalize">{k}</div>
              </div>
            ))}
          </div>
        )}
      </div>
    )
  }

  if (type === 'suggest') {
    return (
      <div className="space-y-3">
        {data.suggestions?.map((s, i) => (
          <div key={i} className="bg-gray-50 rounded-lg p-3 border border-gray-200">
            <div className="flex items-center justify-between mb-2">
              <span className="text-xs font-semibold text-[#0076CE]">Suggestion {i + 1}</span>
              <span className="text-xs text-gray-500">Confidence: {(s.confidence * 100).toFixed(0)}%</span>
            </div>
            <p className="text-sm text-gray-700 mb-1">{s.action}</p>
            <p className="text-xs text-emerald-600">Impact: {s.expectedImpact}</p>
          </div>
        ))}
      </div>
    )
  }

  if (type === 'report') {
    return (
      <div className="bg-gray-50 rounded-lg p-4 border border-gray-200">
        <pre className="text-sm text-gray-700 whitespace-pre-wrap font-mono leading-relaxed">{data.report}</pre>
      </div>
    )
  }

  if (type === 'anomalies') {
    return (
      <div className="space-y-3">
        <div className="text-sm text-gray-500 mb-2">
          {data.totalAlerts} anomal{data.totalAlerts === 1 ? 'y' : 'ies'} detected
        </div>
        {data.alerts?.map((a, i) => (
          <div key={i} className="bg-gray-50 rounded-lg p-3 border border-gray-200">
            <div className="flex items-center gap-2 mb-2">
              <SeverityBadge severity={a.severity} />
              <span className="text-sm font-medium text-gray-900">{a.title}</span>
            </div>
            <p className="text-sm text-gray-600 mb-1">{a.description}</p>
            {a.recommendedAction && (
              <p className="text-xs text-emerald-600">Action: {a.recommendedAction}</p>
            )}
          </div>
        ))}
        {data.totalAlerts === 0 && (
          <div className="text-center py-4 text-emerald-600">
            No anomalies detected. System is healthy.
          </div>
        )}
      </div>
    )
  }

  return <pre className="text-xs text-gray-500">{JSON.stringify(data, null, 2)}</pre>
}
