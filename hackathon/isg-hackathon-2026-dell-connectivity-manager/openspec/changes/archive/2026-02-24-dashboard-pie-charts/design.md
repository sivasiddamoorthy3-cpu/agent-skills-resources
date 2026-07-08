## Context

The dashboard currently shows two grids of flat tile cards: a 4-column grid for connectivity (Total/Online/Offline/Alerts) and a 3-column grid for telemetry health (Healthy/Intermittent/No Data). The data comes from `/api/dashboard/stats` which returns `statusBreakdown` and `telemetryBreakdown`. Recharts is already installed and used in ReportsPage.

## Goals / Non-Goals

**Goals:**
- Replace connectivity tiles with a donut/pie chart showing Online vs Offline proportions
- Replace telemetry tiles with a donut/pie chart showing Healthy/Intermittent/No Data proportions
- Show total count as center label inside each donut chart
- Keep Active Alerts as a small indicator/card
- Maintain Dell light theme (blue #0076CE, white bg, gray borders)

**Non-Goals:**
- Changing backend API or data structure
- Adding interactivity (click-to-drill-down) to pie charts
- Changing any other pages

## Decisions

### D1: Recharts PieChart with donut style

Use Recharts `<PieChart>` with `<Pie innerRadius={} outerRadius={}>` to create donut charts. Recharts is already a dependency. Center label rendered via a custom `<text>` element inside the SVG.

**Alternative**: Chart.js or custom SVG — rejected because Recharts is already in the project.

### D2: Two-column layout

Place the two pie charts side by side in a `grid-cols-2` layout. Each chart sits inside a white card with `border-gray-200`. Active Alerts shown as a small badge/card below or beside the charts.

### D3: Color scheme

- Connectivity: Online = `#059669` (emerald-600), Offline = `#dc2626` (red-600)
- Telemetry: Healthy = `#059669` (emerald-600), Intermittent = `#d97706` (amber-600), No Data = `#dc2626` (red-600)
- These match the existing Dell light theme accent colors used elsewhere.

## Risks / Trade-offs

- **[Small counts]** → Pie charts with very small slices can be hard to read. Mitigated by showing counts in the legend alongside the chart.
- **[Responsiveness]** → On narrow screens, two pie charts side by side may be cramped. Mitigated by using `lg:grid-cols-2 grid-cols-1` responsive grid.
