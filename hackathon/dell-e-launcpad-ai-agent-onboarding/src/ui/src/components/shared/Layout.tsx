import { useState, useCallback, useEffect } from "react";
import { NavLink, Outlet } from "react-router-dom";
import {
  Home,
  MessageSquare,
  LayoutDashboard,
  Shield,
  Users,
  ClipboardCheck,
  Database,
  Activity,
  Settings,
  Rocket,
  BookOpen,
  Server,
  Terminal,
  LogOut,
} from "lucide-react";
import { useSessionStore, useAuthStore } from "@/stores";
import { useRealtimeEvents } from "@/hooks/useRealtimeEvents";
import { ConnectionStatus } from "@/components/shared/ConnectionStatus";
import { ReconnectionToast } from "@/components/shared/ReconnectionToast";

const navGroups = [
  {
    label: "New Hire",
    items: [
      { to: "/", icon: Home, label: "Home" },
      { to: "/onboarding", icon: MessageSquare, label: "Onboarding Chat" },
      { to: "/access", icon: Rocket, label: "Access Launchpad" },
      { to: "/access-guide", icon: BookOpen, label: "Access Guide" },
      { to: "/labvm-setup", icon: Server, label: "LabVM Setup" },
      { to: "/wsl-setup", icon: Terminal, label: "WSL Setup" },
      { to: "/progress", icon: ClipboardCheck, label: "Progress" },
      { to: "/resources", icon: Database, label: "Resources" },
      { to: "/faq", icon: MessageSquare, label: "FAQ" },
    ],
  },
  {
    label: "Manager",
    items: [
      { to: "/manager", icon: Users, label: "Team Status" },
      { to: "/manager/approvals", icon: Shield, label: "Approvals" },
      { to: "/manager/policy", icon: Settings, label: "Policy Matrix" },
      { to: "/manager/analytics", icon: LayoutDashboard, label: "Analytics" },
    ],
  },
  {
    label: "IT Admin",
    items: [
      { to: "/admin", icon: Activity, label: "System Health" },
      { to: "/admin/entitlements", icon: Database, label: "Entitlements" },
      { to: "/admin/audit", icon: ClipboardCheck, label: "Audit Log" },
      { to: "/admin/rollback", icon: Shield, label: "Rollback" },
      { to: "/admin/faq", icon: MessageSquare, label: "FAQ Manager" },
    ],
  },
];

export function Layout() {
  const session = useSessionStore((s) => s.currentSession);
  const email = useAuthStore((s) => s.email);
  const role = useAuthStore((s) => s.role);
  const setEmail = useAuthStore((s) => s.setEmail);

  const handleSignOut = () => setEmail("");

  // Global real-time connection — subscribes when a session exists
  const { connectionStatus, missedEventCount } = useRealtimeEvents({
    topics: session ? [`session:${session.id}`] : [],
    enabled: !!session,
  });

  const [showToast, setShowToast] = useState(false);
  const [toastCount, setToastCount] = useState(0);

  // Show reconnection toast when missed events are detected
  const handleDismissToast = useCallback(() => setShowToast(false), []);

  // Show toast when missed events change
  useEffect(() => {
    if (missedEventCount > 0) {
      setToastCount(missedEventCount);
      setShowToast(true);
    }
  }, [missedEventCount]);

  return (
    <div className="flex h-screen bg-gray-50">
      <aside className="w-64 bg-white border-r border-gray-200 flex flex-col">
        <div className="px-6 py-5 border-b border-gray-200">
          <h1 className="text-lg font-semibold text-gray-900">LaunchPad</h1>
          <p className="text-xs text-gray-500 mt-0.5">AI Onboarding Agent</p>
        </div>
        <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-6">
          {navGroups.map((group) => (
            <div key={group.label}>
              <h3 className="px-3 text-[11px] font-semibold text-gray-400 uppercase tracking-wider">
                {group.label}
              </h3>
              <ul className="mt-2 space-y-0.5">
                {group.items.map((item) => (
                  <li key={item.to}>
                    <NavLink
                      to={item.to}
                      end
                      className={({ isActive }) =>
                        `flex items-center gap-3 px-3 py-2 rounded-lg text-sm transition-colors ${
                          isActive
                            ? "bg-indigo-50 text-indigo-700 font-medium"
                            : "text-gray-600 hover:bg-gray-50 hover:text-gray-900"
                        }`
                      }
                    >
                      <item.icon className="h-4 w-4 flex-shrink-0" />
                      {item.label}
                    </NavLink>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </nav>

        {/* Connection status indicator */}
        <div className="px-6 py-3 border-t border-gray-200">
          <ConnectionStatus status={connectionStatus} />
        </div>

        {/* Current user + sign-out */}
        <div className="px-4 py-3 border-t border-gray-200">
          <div className="flex items-center gap-2">
            <div className="flex-1 min-w-0">
              <p className="text-xs font-medium text-gray-700 truncate">{email}</p>
              <p className="text-[10px] text-gray-400 capitalize">{role.replace("_", " ")}</p>
            </div>
            <button
              onClick={handleSignOut}
              className="p-1.5 text-gray-400 hover:text-red-600 hover:bg-red-50 rounded-lg transition-colors"
              title="Sign out"
            >
              <LogOut className="w-4 h-4" />
            </button>
          </div>
        </div>
      </aside>
      <main className="flex-1 overflow-y-auto">
        <Outlet />
      </main>

      {/* Reconnection toast */}
      {showToast && (
        <ReconnectionToast count={toastCount} onDismiss={handleDismissToast} />
      )}
    </div>
  );
}
