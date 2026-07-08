import { useState } from "react";
import { Users, Clock, Search } from "lucide-react";
import { useSessions } from "@/hooks/queries";
import { useRealtimeEvents } from "@/hooks/useRealtimeEvents";
import { StatusBadge, EmptyState, Spinner } from "@/components/shared/StatusBadge";

function elapsed(start: string | null): string {
  if (!start) return "-";
  const ms = Date.now() - new Date(start).getTime();
  const h = Math.floor(ms / 3600000);
  const m = Math.floor((ms % 3600000) / 60000);
  if (h > 24) return `${Math.floor(h / 24)}d ${h % 24}h`;
  return h > 0 ? `${h}h ${m}m` : `${m}m`;
}

const TERMINAL = new Set(["COMPLETED", "ARCHIVED", "FAILED"]);

export function TeamOnboardingStatus() {
  const [search, setSearch] = useState("");

  // Real-time: subscribe to system:health for live updates
  useRealtimeEvents({ topics: ["system:health"] });

  // Fetch real sessions from the backend
  const { data: sessionsData, isLoading } = useSessions();
  const allSessions = sessionsData?.sessions ?? [];

  const sessions = allSessions.filter(
    (s) =>
      s.email.toLowerCase().includes(search.toLowerCase()) ||
      s.role.toLowerCase().includes(search.toLowerCase()) ||
      s.status.toLowerCase().includes(search.toLowerCase()) ||
      s.employee_id.toLowerCase().includes(search.toLowerCase())
  );

  const active = sessions.filter((s) => !TERMINAL.has(s.status)).length;
  const completed = sessions.filter((s) => s.status === "COMPLETED").length;
  const failed = sessions.filter((s) => s.status === "FAILED").length;

  return (
    <div className="p-8">
      <h1 className="text-2xl font-semibold text-gray-900 mb-6">Team Onboarding Status</h1>

      <div className="grid grid-cols-3 gap-4 mb-6">
        <div className="bg-white rounded-xl border border-gray-200 p-4">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-blue-50 rounded-lg"><Users className="h-5 w-5 text-blue-600" /></div>
            <div>
              <p className="text-2xl font-semibold text-gray-900">{active}</p>
              <p className="text-xs text-gray-500">Active Sessions</p>
            </div>
          </div>
        </div>
        <div className="bg-white rounded-xl border border-gray-200 p-4">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-green-50 rounded-lg"><Users className="h-5 w-5 text-green-600" /></div>
            <div>
              <p className="text-2xl font-semibold text-gray-900">{completed}</p>
              <p className="text-xs text-gray-500">Completed</p>
            </div>
          </div>
        </div>
        <div className="bg-white rounded-xl border border-gray-200 p-4">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-red-50 rounded-lg"><Users className="h-5 w-5 text-red-600" /></div>
            <div>
              <p className="text-2xl font-semibold text-gray-900">{failed}</p>
              <p className="text-xs text-gray-500">Failed</p>
            </div>
          </div>
        </div>
      </div>

      <div className="bg-white rounded-xl border border-gray-200">
        <div className="px-4 py-3 border-b border-gray-200">
          <div className="relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-gray-400" />
            <input
              type="text"
              placeholder="Search by email, role, status, or employee ID..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="w-full pl-10 pr-4 py-2 border border-gray-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>
        </div>
        {isLoading ? (
          <div className="flex items-center justify-center gap-2 py-10 text-sm text-gray-500">
            <Spinner className="w-4 h-4" /> Loading sessions...
          </div>
        ) : sessions.length === 0 ? (
          <EmptyState icon={<Users className="h-10 w-10" />} title="No sessions found" description="No onboarding sessions match your search." />
        ) : (
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-gray-100 text-left text-gray-500">
                <th className="px-4 py-3 font-medium">Employee</th>
                <th className="px-4 py-3 font-medium">Role</th>
                <th className="px-4 py-3 font-medium">Business Unit</th>
                <th className="px-4 py-3 font-medium">Status</th>
                <th className="px-4 py-3 font-medium">Elapsed</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-50">
              {sessions.map((s) => (
                <tr key={s.id} className="hover:bg-gray-50">
                  <td className="px-4 py-3">
                    <p className="font-medium text-gray-900">{s.email}</p>
                    <p className="text-xs text-gray-400">{s.employee_id}</p>
                  </td>
                  <td className="px-4 py-3 text-gray-600 capitalize">{s.role.replace(/-/g, " ")}</td>
                  <td className="px-4 py-3 text-gray-600">{s.business_unit}</td>
                  <td className="px-4 py-3"><StatusBadge status={s.status} /></td>
                  <td className="px-4 py-3 text-gray-500 flex items-center gap-1">
                    <Clock className="h-3 w-3" /> {elapsed(s.started_at ?? null)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
