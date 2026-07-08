import { useState, useEffect } from 'react'
import { Activity, Bot, ChevronDown, ChevronRight } from 'lucide-react'
import { LineChart, Line, BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer } from 'recharts'
import { api } from '../services/api'

const RANGES = ['daily', 'monthly', 'yearly']

export default function ReportsPage() {
  const [range, setRange] = useState('daily')
  const [trendData, setTrendData] = useState([])
  const [loading, setLoading] = useState(true)
  const [aiInsights, setAiInsights] = useState(null)
  const [aiLoading, setAiLoading] = useState(false)
  const [expandedSections, setExpandedSections] = useState({})

  useEffect(() => {
    setLoading(true)
    setAiInsights(null)
    api.getTrends(range)
      .then(data => setTrendData(data))
      .catch(err => console.error('Trends fetch error:', err))
      .finally(() => setLoading(false))
  }, [range])

  const handleAiAnalysis = async () => {
    setAiLoading(true)
    try {
      const insights = await api.getReportInsights(range)
      setAiInsights(insights)
      setExpandedSections({ connectivityTrend: true, telemetryTrend: true, period: true })
    } catch (err) {
      console.error('AI analysis error:', err)
    } finally {
      setAiLoading(false)
    }
  }

  const toggleSection = (key) => {
    setExpandedSections(prev => ({ ...prev, [key]: !prev[key] }))
  }

  if (loading) {
    return (
      <div className="flex items-center justify-center py-20">
        <Activity className="w-8 h-8 text-[#0076CE] animate-spin" />
      </div>
    )
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold text-gray-900">Reports</h2>
          <p className="text-gray-500 mt-1">Fleet connectivity and telemetry trends</p>
        </div>
        <div className="flex bg-white rounded-lg border border-gray-200 p-0.5">
          {RANGES.map(r => (
            <button
              key={r}
              onClick={() => setRange(r)}
              className={`px-4 py-1.5 text-sm font-medium rounded-md transition-colors ${
                range === r
                  ? 'bg-[#0076CE] text-white'
                  : 'text-gray-500 hover:text-gray-900'
              }`}
            >
              {r.charAt(0).toUpperCase() + r.slice(1)}
            </button>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white rounded-xl border border-gray-200 p-5">
          <h3 className="text-sm font-semibold text-gray-900 mb-4">Connectivity Trend</h3>
          <ResponsiveContainer width="100%" height={300}>
            <LineChart data={trendData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
              <XAxis dataKey="date" stroke="#6b7280" tick={{ fontSize: 11 }} />
              <YAxis stroke="#6b7280" tick={{ fontSize: 11 }} />
              <Tooltip
                contentStyle={{ backgroundColor: '#ffffff', border: '1px solid #e5e7eb', borderRadius: '8px' }}
                labelStyle={{ color: '#6b7280' }}
              />
              <Legend />
              <Line type="monotone" dataKey="onlineCount" name="Online" stroke="#059669" strokeWidth={2} dot={{ r: 3 }} />
              <Line type="monotone" dataKey="offlineCount" name="Offline" stroke="#dc2626" strokeWidth={2} dot={{ r: 3 }} />
            </LineChart>
          </ResponsiveContainer>
        </div>

        <div className="bg-white rounded-xl border border-gray-200 p-5">
          <h3 className="text-sm font-semibold text-gray-900 mb-4">Telemetry Health Trend</h3>
          <ResponsiveContainer width="100%" height={300}>
            <BarChart data={trendData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
              <XAxis dataKey="date" stroke="#6b7280" tick={{ fontSize: 11 }} />
              <YAxis stroke="#6b7280" tick={{ fontSize: 11 }} />
              <Tooltip
                contentStyle={{ backgroundColor: '#ffffff', border: '1px solid #e5e7eb', borderRadius: '8px' }}
                labelStyle={{ color: '#6b7280' }}
              />
              <Legend />
              <Bar dataKey="telemetryGreen" name="Healthy" stackId="telem" fill="#059669" />
              <Bar dataKey="telemetryOrange" name="Intermittent" stackId="telem" fill="#d97706" />
              <Bar dataKey="telemetryRed" name="No Data" stackId="telem" fill="#dc2626" />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div className="bg-white rounded-xl border border-gray-200">
        <div className="px-5 py-4 border-b border-gray-200 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Bot className="w-4 h-4 text-[#0076CE]" />
            <h3 className="font-semibold text-gray-900">AI Analysis</h3>
            {aiInsights?.source && (
              <span className="text-xs text-gray-400 ml-2">
                ({aiInsights.source})
              </span>
            )}
          </div>
          {!aiInsights && (
            <button
              onClick={handleAiAnalysis}
              disabled={aiLoading}
              className="flex items-center gap-2 px-4 py-1.5 bg-[#0076CE] hover:bg-[#005fa3] disabled:bg-gray-300 text-white text-sm font-medium rounded-lg transition-colors"
            >
              {aiLoading ? (
                <>
                  <Activity className="w-4 h-4 animate-spin" />
                  Analyzing...
                </>
              ) : (
                <>
                  <Bot className="w-4 h-4" />
                  AI Analysis
                </>
              )}
            </button>
          )}
        </div>

        {aiLoading && !aiInsights && (
          <div className="p-8 flex flex-col items-center gap-3">
            <Activity className="w-6 h-6 text-[#0076CE] animate-spin" />
            <p className="text-sm text-gray-500">Analyzing fleet data...</p>
          </div>
        )}

        {aiInsights && (
          <div className="divide-y divide-gray-200">
            <InsightSection
              title="Connectivity Insights"
              data={aiInsights.connectivityTrend}
              expanded={expandedSections.connectivityTrend}
              onToggle={() => toggleSection('connectivityTrend')}
            />
            <InsightSection
              title="Telemetry Insights"
              data={aiInsights.telemetryTrend}
              expanded={expandedSections.telemetryTrend}
              onToggle={() => toggleSection('telemetryTrend')}
            />
            <InsightSection
              title={`Period Analysis (${range})`}
              data={aiInsights[range] || aiInsights.daily}
              expanded={expandedSections.period}
              onToggle={() => toggleSection('period')}
            />
          </div>
        )}

        {!aiInsights && !aiLoading && (
          <div className="p-6 text-center text-sm text-gray-400">
            Click "AI Analysis" to generate insights for the current {range} view.
          </div>
        )}
      </div>
    </div>
  )
}

function InsightSection({ title, data, expanded, onToggle }) {
  if (!data) return null
  return (
    <div>
      <button
        onClick={onToggle}
        className="w-full px-5 py-3 flex items-center gap-2 hover:bg-gray-50 transition-colors"
      >
        {expanded ? (
          <ChevronDown className="w-4 h-4 text-gray-400" />
        ) : (
          <ChevronRight className="w-4 h-4 text-gray-400" />
        )}
        <span className="text-sm font-medium text-gray-900">{title}</span>
      </button>
      {expanded && (
        <div className="px-5 pb-4 pl-11">
          <p className="text-sm text-gray-600 mb-2">{data.summary}</p>
          {data.details && data.details.length > 0 && (
            <ul className="space-y-1">
              {data.details.map((detail, i) => (
                <li key={i} className="text-xs text-gray-500 flex items-start gap-2">
                  <span className="text-[#0076CE] mt-0.5">•</span>
                  {detail}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  )
}
