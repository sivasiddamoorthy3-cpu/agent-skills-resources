import { useState, useEffect } from "react";
import {
  BookOpen,
  GitBranch,
  LayoutDashboard,
  ExternalLink,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Terminal,
  Globe,
  Shield,
  Ticket,
  Server,
  Settings,
  Cloud,
} from "lucide-react";
import { api } from "@/lib/api";
import type {
  AccessGuide as AccessGuideData,
  AccessGuideSection,
  SetupGuideSection as SetupGuideSectionType,
} from "@/types";

const serviceIcons: Record<string, React.ComponentType<{ className?: string }>> = {
  "book-open": BookOpen,
  "git-branch": GitBranch,
  "layout-dashboard": LayoutDashboard,
};

const siteIcons: Record<string, React.ComponentType<{ className?: string }>> = {
  cloud: Cloud,
  shield: Shield,
  ticket: Ticket,
  settings: Settings,
  server: Server,
  "layout-dashboard": LayoutDashboard,
  "book-open": BookOpen,
  "git-branch": GitBranch,
  globe: Globe,
};

function ServiceFlowCard({ section }: { section: AccessGuideSection }) {
  const [expanded, setExpanded] = useState(false);
  const Icon = serviceIcons[section.icon] || Globe;

  return (
    <div className="bg-white rounded-xl border border-gray-200 shadow-sm overflow-hidden">
      <button
        onClick={() => setExpanded(!expanded)}
        className="w-full flex items-center gap-4 p-5 text-left hover:bg-gray-50 transition-colors"
      >
        <div className="bg-indigo-50 rounded-lg p-2.5">
          <Icon className="w-6 h-6 text-indigo-600" />
        </div>
        <div className="flex-1">
          <h3 className="text-lg font-semibold text-gray-900">{section.service}</h3>
          <p className="text-sm text-gray-500">{section.steps.length} steps via ServiceNow</p>
        </div>
        {expanded ? (
          <ChevronDown className="w-5 h-5 text-gray-400" />
        ) : (
          <ChevronRight className="w-5 h-5 text-gray-400" />
        )}
      </button>

      {expanded && (
        <div className="px-5 pb-5 border-t border-gray-100">
          <ol className="mt-4 space-y-3">
            {section.steps.map((step) => (
              <li key={step.order} className="flex items-start gap-3">
                <span className="flex items-center justify-center w-6 h-6 rounded-full bg-indigo-100 text-indigo-700 text-xs font-bold shrink-0 mt-0.5">
                  {step.order}
                </span>
                <span className="text-sm text-gray-700">{step.instruction}</span>
              </li>
            ))}
          </ol>

          {section.post_approval && (
            <div className="mt-4 bg-amber-50 border border-amber-200 rounded-lg p-3">
              <p className="text-xs font-semibold text-amber-800 mb-1">After Approval:</p>
              <p className="text-xs text-amber-700">{section.post_approval}</p>
              {section.post_approval_link && (
                <a
                  href={section.post_approval_link}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1 text-xs text-amber-800 font-medium mt-1 hover:underline"
                >
                  Open Link <ExternalLink className="w-3 h-3" />
                </a>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function SetupSection({ section }: { section: SetupGuideSectionType }) {
  const [expanded, setExpanded] = useState(false);
  return (
    <div className="bg-white rounded-xl border border-gray-200 shadow-sm overflow-hidden">
      <button
        onClick={() => setExpanded(!expanded)}
        className="w-full flex items-center gap-4 p-5 text-left hover:bg-gray-50 transition-colors"
      >
        <div className="bg-green-50 rounded-lg p-2.5">
          <Terminal className="w-6 h-6 text-green-600" />
        </div>
        <div className="flex-1">
          <h3 className="font-semibold text-gray-900">{section.title}</h3>
          <p className="text-sm text-gray-500">{section.steps.length} steps</p>
        </div>
        {expanded ? (
          <ChevronDown className="w-5 h-5 text-gray-400" />
        ) : (
          <ChevronRight className="w-5 h-5 text-gray-400" />
        )}
      </button>

      {expanded && (
        <div className="px-5 pb-5 border-t border-gray-100">
          <ol className="mt-4 space-y-2">
            {section.steps.map((step, i) => (
              <li key={i} className="flex items-start gap-3">
                <CheckCircle2 className="w-4 h-4 text-green-500 shrink-0 mt-0.5" />
                <span className="text-sm text-gray-700">{step}</span>
              </li>
            ))}
          </ol>
        </div>
      )}
    </div>
  );
}

export default function AccessGuide() {
  const [guide, setGuide] = useState<AccessGuideData | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api.getAccessGuide()
      .then(setGuide)
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return (
      <div className="p-8 flex items-center justify-center">
        <div className="text-gray-500">Loading access guide...</div>
      </div>
    );
  }

  if (!guide) {
    return (
      <div className="p-8 text-center text-gray-400">
        Failed to load access guide.
      </div>
    );
  }

  return (
    <div className="p-8 max-w-5xl mx-auto space-y-8">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Access Request Guide</h1>
        <p className="text-sm text-gray-500 mt-1">
          Step-by-step instructions for requesting access to DCM tools via{" "}
          <a
            href={guide.servicenow_url}
            target="_blank"
            rel="noopener noreferrer"
            className="text-indigo-600 hover:underline"
          >
            ServiceNow
          </a>
        </p>
      </div>

      {/* ServiceNow Request Flows */}
      <div>
        <h2 className="text-lg font-semibold text-gray-900 mb-4">ServiceNow Request Flows</h2>
        <div className="space-y-4">
          {guide.request_flows.map((section) => (
            <ServiceFlowCard key={section.service} section={section} />
          ))}
        </div>
      </div>

      {/* Must-Read Documentation */}
      <div>
        <h2 className="text-lg font-semibold text-gray-900 mb-4">Must-Read Documentation</h2>
        <div className="bg-white rounded-xl border border-gray-200 shadow-sm divide-y divide-gray-100">
          {guide.must_read_docs.map((doc) => (
            <a
              key={doc.title}
              href={doc.url}
              target="_blank"
              rel="noopener noreferrer"
              className="flex items-center gap-3 px-5 py-3 hover:bg-indigo-50 transition-colors group"
            >
              <BookOpen className="w-4 h-4 text-indigo-600 shrink-0" />
              <span className="text-sm text-gray-900 group-hover:text-indigo-700 flex-1">{doc.title}</span>
              <ExternalLink className="w-3.5 h-3.5 text-gray-400 group-hover:text-indigo-600 shrink-0" />
            </a>
          ))}
        </div>
      </div>

      {/* Laptop Setup Guides */}
      <div>
        <h2 className="text-lg font-semibold text-gray-900 mb-4">Laptop Setup</h2>
        <div className="space-y-4">
          {guide.setup_guides.map((section) => (
            <SetupSection key={section.title} section={section} />
          ))}
        </div>
      </div>

      {/* Essential Sites */}
      <div>
        <h2 className="text-lg font-semibold text-gray-900 mb-4">Dell Essential Sites</h2>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          {guide.essential_sites.map((site) => {
            const SiteIcon = siteIcons[site.icon] || Globe;
            return (
              <a
                key={site.name}
                href={site.url}
                target="_blank"
                rel="noopener noreferrer"
                className="flex flex-col items-center gap-2 bg-white rounded-xl border border-gray-200 shadow-sm p-4 hover:border-indigo-300 hover:shadow-md transition-all group text-center"
              >
                <SiteIcon className="w-6 h-6 text-indigo-600 group-hover:scale-110 transition-transform" />
                <span className="text-sm font-medium text-gray-900 group-hover:text-indigo-700">{site.name}</span>
              </a>
            );
          })}
        </div>
      </div>
    </div>
  );
}
