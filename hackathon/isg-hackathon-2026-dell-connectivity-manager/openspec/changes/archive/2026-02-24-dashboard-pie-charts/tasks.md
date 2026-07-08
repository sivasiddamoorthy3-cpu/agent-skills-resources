# Dashboard Pie Charts – Tasks

## 1. Dashboard Pie Chart Implementation

- [x] 1.1 Replace the connectivity status tile grid in `DashboardPage.jsx` with a Recharts `<PieChart>` donut chart showing Online (emerald #059669) and Offline (red #dc2626) segments, with total device count as center label
- [x] 1.2 Replace the telemetry health tile grid in `DashboardPage.jsx` with a Recharts `<PieChart>` donut chart showing Healthy (#059669), Intermittent (#d97706), and No Data (#dc2626) segments, with total count as center label
- [x] 1.3 Add custom legends below each pie chart showing segment name and count (e.g., "Online: 7", "Offline: 5")
- [x] 1.4 Keep Active Alerts as a small summary card/badge alongside or below the pie charts
- [x] 1.5 Use responsive `grid-cols-1 lg:grid-cols-2` layout for the two pie charts side by side
- [x] 1.6 Update imports: add Recharts components (PieChart, Pie, Cell, ResponsiveContainer, Tooltip), remove unused icon imports (Wifi, WifiOff, CircleDot, Server)
- [x] 1.7 Maintain Dell light theme styling: white card backgrounds, gray-200 borders, gray-900 text for chart titles
