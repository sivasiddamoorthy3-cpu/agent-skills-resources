import { BrowserRouter, Routes, Route, NavLink } from 'react-router-dom'
import { Monitor, AlertTriangle, Terminal, LayoutDashboard, BarChart3 } from 'lucide-react'
import DeviceList from './pages/DeviceList'
import DeviceDetail from './pages/DeviceDetail'
import AlertsPage from './pages/AlertsPage'
import DashboardPage from './pages/DashboardPage'
import SessionsPage from './pages/SessionsPage'
import ReportsPage from './pages/ReportsPage'

function App() {
  return (
    <BrowserRouter>
      <div className="min-h-screen bg-gray-50">
        <nav className="bg-white border-b border-gray-200 shadow-sm px-6 py-3">
          <div className="max-w-7xl mx-auto flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Monitor className="w-6 h-6 text-[#0076CE]" />
              <h1 className="text-xl font-bold text-gray-900">Dell Connectivity Manager</h1>
            </div>
            <div className="flex gap-1">
              <NavLink to="/" end className={({ isActive }) =>
                `flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-colors ${isActive ? 'bg-[#0076CE] text-white' : 'text-gray-600 hover:bg-gray-100 hover:text-gray-900'}`
              }>
                <LayoutDashboard className="w-4 h-4" />
                Dashboard
              </NavLink>
              <NavLink to="/devices" className={({ isActive }) =>
                `flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-colors ${isActive ? 'bg-[#0076CE] text-white' : 'text-gray-600 hover:bg-gray-100 hover:text-gray-900'}`
              }>
                <Monitor className="w-4 h-4" />
                Devices
              </NavLink>
              <NavLink to="/sessions" className={({ isActive }) =>
                `flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-colors ${isActive ? 'bg-[#0076CE] text-white' : 'text-gray-600 hover:bg-gray-100 hover:text-gray-900'}`
              }>
                <Terminal className="w-4 h-4" />
                Sessions
              </NavLink>
              <NavLink to="/reports" className={({ isActive }) =>
                `flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-colors ${isActive ? 'bg-[#0076CE] text-white' : 'text-gray-600 hover:bg-gray-100 hover:text-gray-900'}`
              }>
                <BarChart3 className="w-4 h-4" />
                Reports
              </NavLink>
              <NavLink to="/alerts" className={({ isActive }) =>
                `flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-colors ${isActive ? 'bg-[#0076CE] text-white' : 'text-gray-600 hover:bg-gray-100 hover:text-gray-900'}`
              }>
                <AlertTriangle className="w-4 h-4" />
                Alerts
              </NavLink>
            </div>
          </div>
        </nav>

        <main className="max-w-7xl mx-auto px-6 py-6">
          <Routes>
            <Route path="/" element={<DashboardPage />} />
            <Route path="/devices" element={<DeviceList />} />
            <Route path="/devices/:deviceId" element={<DeviceDetail />} />
            <Route path="/sessions" element={<SessionsPage />} />
            <Route path="/reports" element={<ReportsPage />} />
            <Route path="/alerts" element={<AlertsPage />} />
          </Routes>
        </main>
      </div>
    </BrowserRouter>
  )
}

export default App
