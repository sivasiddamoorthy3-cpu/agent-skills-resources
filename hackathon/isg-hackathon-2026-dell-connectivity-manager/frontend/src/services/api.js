const API_BASE = '/api';

async function fetchJSON(url, options = {}) {
  const res = await fetch(`${API_BASE}${url}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  });
  if (!res.ok) throw new Error(`API error: ${res.status}`);
  return res.json();
}

export const api = {
  getDevices: (status) => {
    const params = status ? `?status=${status}` : '';
    return fetchJSON(`/devices${params}`);
  },
  getDevice: (id) => fetchJSON(`/devices/${id}`),
  getConnectivity: (id) => fetchJSON(`/devices/${id}/connectivity`),
  getTelemetry: (id) => fetchJSON(`/devices/${id}/telemetry`),
  getLogs: (id, level) => {
    const params = level ? `?level=${level}` : '';
    return fetchJSON(`/devices/${id}/logs${params}`);
  },
  startSAC: (id) => fetchJSON(`/devices/${id}/sac`, { method: 'POST' }),
  endSAC: (id) => fetchJSON(`/devices/${id}/sac`, { method: 'DELETE' }),
  getSupport: (id) => fetchJSON(`/devices/${id}/support`),
  startSupport: (id) => fetchJSON(`/devices/${id}/support`, { method: 'POST' }),
  endSupport: (id) => fetchJSON(`/devices/${id}/support`, { method: 'DELETE' }),
  getAutoAlerts: (id) => fetchJSON(`/devices/${id}/auto-alerts`),
  getAIAnalysis: (id) => fetchJSON(`/devices/${id}/ai-analysis`),
  getDashboardStats: () => fetchJSON('/dashboard/stats'),
  getSessions: () => fetchJSON('/sessions'),
  getAlerts: () => fetchJSON('/alerts'),
  createAlert: (data) => fetchJSON('/alerts', {
    method: 'POST',
    body: JSON.stringify(data),
  }),
  getTrends: (range = 'daily') => fetchJSON(`/reports/trends?range=${range}`),
  getReportInsights: (range = 'daily') => fetchJSON('/ai/report-insights', {
    method: 'POST',
    body: JSON.stringify({ range }),
  }),
};
