import { Routes, Route } from "react-router-dom";
import { Layout } from "@/components/shared/Layout";
import { ErrorBoundary } from "@/components/shared/ErrorBoundary";
import { useAuthStore } from "@/stores";
import LoginPage from "@/components/auth/LoginPage";
import HomePage from "@/components/dashboard/HomePage";
import ChatInterface from "@/components/chat/ChatInterface";
import ProgressDashboard from "@/components/dashboard/ProgressDashboard";
import { ResourceHub } from "@/components/dashboard/ResourceHub";
import { FAQSection } from "@/components/dashboard/FAQSection";
import { TeamOnboardingStatus } from "@/components/dashboard/TeamOnboardingStatus";
import ApprovalQueue from "@/components/dashboard/ApprovalQueue";
import PolicyMatrixManager from "@/components/dashboard/PolicyMatrixManager";
import { AnalyticsDashboard } from "@/components/dashboard/AnalyticsDashboard";
import { SystemHealthPanel } from "@/components/admin/SystemHealthPanel";
import { EntitlementMatrixAdmin } from "@/components/admin/EntitlementMatrixAdmin";
import { AuditLogViewer } from "@/components/admin/AuditLogViewer";
import { EmergencyRollback } from "@/components/admin/EmergencyRollback";
import { FAQManager } from "@/components/admin/FAQManager";
import { EmailMetricsPanel } from "@/components/admin/EmailMetricsPanel";
import { EmailPreferences } from "@/components/dashboard/EmailPreferences";
import AccessRequestDashboard from "@/components/access/AccessRequestDashboard";
import AccessGuide from "@/components/dashboard/AccessGuide";
import LabVMSetup from "@/components/dashboard/LabVMSetup";
import WSLSetup from "@/components/dashboard/WSLSetup";

export default function App() {
  const email = useAuthStore((s) => s.email);

  // Gate: show login page if user has not signed in yet
  if (!email) {
    return (
      <ErrorBoundary>
        <LoginPage />
      </ErrorBoundary>
    );
  }

  return (
    <ErrorBoundary>
    <Routes>
      <Route element={<Layout />}>
        {/* Home */}
        <Route index element={<HomePage />} />

        {/* New Hire Portal */}
        <Route path="onboarding" element={<ChatInterface />} />
        <Route path="progress" element={<ProgressDashboard />} />
        <Route path="access" element={<AccessRequestDashboard />} />
        <Route path="access-guide" element={<AccessGuide />} />
        <Route path="labvm-setup" element={<LabVMSetup />} />
        <Route path="wsl-setup" element={<WSLSetup />} />
        <Route path="resources" element={<ResourceHub />} />
        <Route path="faq" element={<FAQSection />} />
        <Route path="settings/email" element={<EmailPreferences />} />

        {/* Manager Dashboard */}
        <Route path="manager" element={<TeamOnboardingStatus />} />
        <Route path="manager/approvals" element={<ApprovalQueue />} />
        <Route path="manager/policy" element={<PolicyMatrixManager />} />
        <Route path="manager/analytics" element={<AnalyticsDashboard />} />

        {/* IT Admin Console */}
        <Route path="admin" element={<SystemHealthPanel />} />
        <Route path="admin/entitlements" element={<EntitlementMatrixAdmin />} />
        <Route path="admin/audit" element={<AuditLogViewer />} />
        <Route path="admin/rollback" element={<EmergencyRollback />} />
        <Route path="admin/faq" element={<FAQManager />} />
        <Route path="admin/email" element={<EmailMetricsPanel />} />
      </Route>
    </Routes>
    </ErrorBoundary>
  );
}
