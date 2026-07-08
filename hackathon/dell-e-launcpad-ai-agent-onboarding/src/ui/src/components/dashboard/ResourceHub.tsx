import { useState, useEffect } from "react";
import {
  ExternalLink,
  Terminal,
  GitBranch,
  Users,
  BookOpen,
  Shield,
  Monitor,
  Key,
  Ticket,
  FileText,
  MessageSquare,
  Globe,
  HelpCircle,
  Layers,
  Cloud,
  Settings,
  Server,
  ChevronDown,
  ChevronRight,
  CheckCircle2,
} from "lucide-react";
import { useSessionStore } from "@/stores";
import { useSession, useEntitlements, useConfig } from "@/hooks/queries";
import { EmptyState, Spinner } from "@/components/shared/StatusBadge";
import { api } from "@/lib/api";
import type { AccessGuide as AccessGuideData } from "@/types";

/* ------------------------------------------------------------------ */
/*  Resource Section Types                                              */
/* ------------------------------------------------------------------ */

interface ResourceItem {
  label: string;
  value: string;
  type: "link" | "code";
  description?: string;
}

interface ResourceSection {
  title: string;
  icon: React.ElementType;
  items: ResourceItem[];
}

/* ------------------------------------------------------------------ */
/*  Static Knowledge Base & Documentation                               */
/* ------------------------------------------------------------------ */

type ConfigData = {
  github_url: string;
  github_org: string;
  nexus_url: string;
  iam_url: string;
  jira_url: string;
  confluence_url: string;
};

const DEFAULTS: ConfigData = {
  github_url: "https://eos2git.cec.lab.emc.com",
  github_org: "DCM",
  nexus_url: "https://nexus.cec.delllabs.net",
  iam_url: "https://dell.identitynow.com",
  jira_url: "https://jira.cec.lab.emc.com",
  confluence_url: "https://confluence.cec.lab.emc.com",
};

function buildKnowledgeBase(cfg: ConfigData): ResourceSection[] {
  return [
    {
      title: "Must-Read Documentation",
      icon: BookOpen,
      items: [
        {
          label: "DCM Architecture Home",
          value: "https://confluence.cec.lab.emc.com/spaces/OII/pages/703002909/DCM+Architecture+Home",
          type: "link",
          description: "Central architecture documentation for the DCM platform",
        },
        {
          label: "Developer Machine Setup - Step by Step Guide",
          value: "https://confluence.cec.lab.emc.com/spaces/OII/pages/1241911196/Developer+Machine+Setup+-+Step+by+Step+Guide",
          type: "link",
          description: "Complete guide for setting up your development environment",
        },
        {
          label: "Connectivity KOB Namespace Details",
          value: "https://confluence.cec.lab.emc.com/spaces/OII/pages/1875786826/Connectivity+KOB+Namespace+Details",
          type: "link",
          description: "Namespace and connectivity details for KOB environments",
        },
        {
          label: "DCM KOB Migration One-Pager",
          value: "https://confluence.cec.lab.emc.com/spaces/OII/pages/2231430374/DCM+KOB+MIGRATION+One-Pager",
          type: "link",
          description: "Overview of DCM KOB migration strategy and timelines",
        },
        {
          label: "Developer Getting Started",
          value: "https://confluence.cec.lab.emc.com/spaces/DPSE/pages/1704465261/Developer+Getting+Started",
          type: "link",
          description: "Quick start guide for new developers joining the team",
        },
        {
          label: "Confluent Kafka Control Center FAQ",
          value: "https://confluence.dell.com/spaces/RAB/pages/1192971567/Instructions+to+Request+Access+for+Confluent+Kafka+Control+Center+FAQ+s",
          type: "link",
          description: "Instructions and FAQs for Kafka Control Center access",
        },
        {
          label: "WSL / Linux Setup Guide",
          value: "https://confluence.cec.lab.emc.com/spaces/SAASPS/pages/1592488632/WSL+Linux+Setup",
          type: "link",
          description: "Step-by-step guide for setting up WSL on your Dell laptop",
        },
        {
          label: "Community Members Page",
          value: "https://confluence.cec.lab.emc.com/spaces/DPSE/pages/1615489922/Community+Members",
          type: "link",
          description: "DCM community members page — get added to your team's DL",
        },
      ],
    },
    {
      title: "Development Tools",
      icon: Terminal,
      items: [
        {
          label: `GitHub (${cfg.github_org} Organization)`,
          value: `${cfg.github_url}/${cfg.github_org}`,
          type: "link",
          description: "Source code repositories, pull requests, and code reviews",
        },
        {
          label: "Jira - Project Management",
          value: cfg.jira_url,
          type: "link",
          description: "Sprint boards, story tracking, and bug reports",
        },
        {
          label: "Confluence - Documentation",
          value: cfg.confluence_url,
          type: "link",
          description: "Team wikis, design docs, and runbooks",
        },
        {
          label: "Artifactory - Package Registry",
          value: "https://artifactory.dell.com",
          type: "link",
          description: "Internal npm, PyPI, and Docker registries",
        },
      ],
    },
    {
      title: "Collaboration & Communication",
      icon: Users,
      items: [
        {
          label: "Microsoft Teams",
          value: "https://teams.microsoft.com",
          type: "link",
          description: "Team channels, standups, and direct messaging",
        },
        {
          label: "Outlook Web",
          value: "https://outlook.office.com",
          type: "link",
          description: "Email, calendar, and meeting scheduling",
        },
        {
          label: "SharePoint",
          value: "https://dell.sharepoint.com",
          type: "link",
          description: "Shared drives, team files, and documents",
        },
        {
          label: "Zoom",
          value: "https://dell.zoom.us",
          type: "link",
          description: "Video conferencing and webinars",
        },
      ],
    },
    {
      title: "Infrastructure & Access",
      icon: Monitor,
      items: [
        {
          label: "Nexus Portal",
          value: cfg.nexus_url,
          type: "link",
          description: "VM management, provisioning, and monitoring",
        },
        {
          label: "Nexus Infrastructure Management",
          value: `${cfg.nexus_url}/infrastructure/infrastructure-management`,
          type: "link",
          description: "Create VM reservations and manage infrastructure",
        },
        {
          label: "IAM / Identity Now",
          value: cfg.iam_url,
          type: "link",
          description: "Identity management, SSO, and access governance",
        },
        {
          label: "VPN Setup Guide",
          value: "https://vpn.dell.com",
          type: "link",
          description: "Connect to the corporate network remotely",
        },
        {
          label: "ServiceNow (EMC)",
          value: "https://emcesm.service-now.com",
          type: "link",
          description: "Submit access requests for Confluence, GitHub, Jira, and more",
        },
        {
          label: "My IT (Dell ServiceNow)",
          value: "https://dell.service-now.com",
          type: "link",
          description: "BeyondTrust access, IT support tickets, and hardware requests",
        },
      ],
    },
    {
      title: "Dell Essential Sites",
      icon: Globe,
      items: [
        {
          label: "Dell Digital Cloud",
          value: "https://digitalcloud.dell.com",
          type: "link",
          description: "Dell cloud services and resources",
        },
        {
          label: "Identity Now",
          value: "https://dell.identitynow.com",
          type: "link",
          description: "Single sign-on, password reset, and MFA setup",
        },
        {
          label: "TrackIt",
          value: "https://trackit.dell.com",
          type: "link",
          description: "Asset tracking and management",
        },
      ],
    },
    {
      title: "Onboarding Documentation",
      icon: FileText,
      items: [
        {
          label: "New Hire Onboarding Guide",
          value: `${cfg.confluence_url}/display/ENG/New+Hire+Onboarding`,
          type: "link",
          description: "Complete guide to your first 30 days",
        },
        {
          label: "Architecture Overview",
          value: `${cfg.confluence_url}/display/ENG/Architecture+Overview`,
          type: "link",
          description: "System architecture, data flows, and service map",
        },
        {
          label: "API Reference",
          value: "/docs",
          type: "link",
          description: "Swagger/OpenAPI documentation for all services",
        },
        {
          label: "Security & Compliance Training",
          value: "https://learning.dell.com/security-training",
          type: "link",
          description: "Required security awareness and compliance courses",
        },
      ],
    },
    {
      title: "Quick Start Commands",
      icon: Key,
      items: [
        {
          label: "SSH to your development VM",
          value: "ssh ubuntu@<your-vm-ip>",
          type: "code",
          description: "Replace <your-vm-ip> with your assigned VM IP",
        },
        {
          label: "VS Code Remote - SSH",
          value: "code --remote ssh-remote+ubuntu@<your-vm-ip>",
          type: "code",
          description: "Open VS Code connected to your remote VM",
        },
        {
          label: "Clone a repository",
          value: `git clone git@${new URL(cfg.github_url).hostname}:${cfg.github_org}/<repo-name>.git`,
          type: "code",
          description: `Clone any ${cfg.github_org} org repository via SSH`,
        },
        {
          label: "Docker login to Artifactory",
          value: "docker login artifactory.dell.com",
          type: "code",
          description: "Authenticate to pull/push internal Docker images",
        },
      ],
    },
    {
      title: "Helpful Links",
      icon: HelpCircle,
      items: [
        {
          label: "Employee Directory",
          value: "https://people.dell.com",
          type: "link",
          description: "Find colleagues, org charts, and team info",
        },
        {
          label: "Learning & Development",
          value: "https://learning.dell.com",
          type: "link",
          description: "Training courses, certifications, and career development",
        },
        {
          label: "Benefits Portal",
          value: "https://benefits.dell.com",
          type: "link",
          description: "Health insurance, PTO, and other employee benefits",
        },
        {
          label: "IT Knowledge Base",
          value: "https://dell.service-now.com/kb",
          type: "link",
          description: "Self-service articles for common IT issues",
        },
      ],
    },
  ];
}

/* ------------------------------------------------------------------ */
/*  Provisioned Access Section                                          */
/* ------------------------------------------------------------------ */

const RESOURCE_LABELS: Record<string, string> = {
  github_repo: "GitHub Repository",
  iam_group: "IAM Security Group",
  nexus_vm: "Nexus Virtual Machine",
  teams_channel: "Microsoft Teams Channel",
  ssh_key: "SSH Key Pair",
  jira_project: "Jira Project",
  confluence_space: "Confluence Space",
};

const RESOURCE_ICONS: Record<string, React.ElementType> = {
  github_repo: GitBranch,
  iam_group: Shield,
  nexus_vm: Monitor,
  teams_channel: MessageSquare,
  ssh_key: Key,
  jira_project: Ticket,
  confluence_space: FileText,
};

function ProvisionedAccessSection() {
  const session = useSessionStore((s) => s.currentSession);
  const { data: entitlements, isLoading } = useEntitlements(
    session
      ? {
          role: session.role,
          business_unit: session.business_unit,
          ...(session.team ? { team: session.team } : {}),
        }
      : undefined
  );

  if (!session) return null;

  return (
    <div className="bg-white rounded-xl border border-gray-200 p-6">
      <div className="flex items-center gap-3 mb-4">
        <Layers className="h-5 w-5 text-indigo-600" />
        <div>
          <h2 className="text-lg font-medium text-gray-900">
            Your Provisioned Access
          </h2>
          <p className="text-xs text-gray-500">
            Based on your role as{" "}
            <strong className="text-gray-700">
              {session.role.replace(/-/g, " ")}
            </strong>{" "}
            in <strong className="text-gray-700">{session.business_unit}</strong>
          </p>
        </div>
      </div>

      {isLoading ? (
        <div className="flex items-center gap-2 text-sm text-gray-400 py-4">
          <Spinner className="w-4 h-4" /> Loading access grants...
        </div>
      ) : !entitlements || entitlements.length === 0 ? (
        <p className="text-sm text-gray-400 py-2">
          No entitlements configured for your role/business unit yet.
        </p>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {entitlements.map((e) => {
            const Icon = RESOURCE_ICONS[e.resource_type] ?? Globe;
            return (
              <div
                key={e.id}
                className={`flex items-start gap-3 rounded-lg border p-3 ${
                  e.approval_required
                    ? "bg-amber-50 border-amber-200"
                    : "bg-green-50 border-green-200"
                }`}
              >
                <Icon
                  className={`w-5 h-5 mt-0.5 ${
                    e.approval_required ? "text-amber-600" : "text-green-600"
                  }`}
                />
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-medium text-gray-900">
                    {RESOURCE_LABELS[e.resource_type] ?? e.resource_type}
                  </p>
                  <p className="text-xs text-gray-600 font-mono truncate">
                    {e.resource_id}
                  </p>
                  <div className="flex items-center gap-2 mt-1">
                    <span
                      className={`inline-flex items-center rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                        e.approval_required
                          ? "bg-amber-100 text-amber-800"
                          : "bg-green-100 text-green-800"
                      }`}
                    >
                      {e.access_level}
                    </span>
                    {e.approval_required && (
                      <span className="text-[10px] text-amber-600 font-medium">
                        Needs Approval
                      </span>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Setup Guide Section (from Access Guide API)                         */
/* ------------------------------------------------------------------ */

function SetupGuideCard({ title, steps }: { title: string; steps: string[] }) {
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
          <h3 className="font-semibold text-gray-900">{title}</h3>
          <p className="text-sm text-gray-500">{steps.length} steps</p>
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
            {steps.map((step, i) => (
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

/* ------------------------------------------------------------------ */
/*  Main Export                                                         */
/* ------------------------------------------------------------------ */

export function ResourceHub() {
  const session = useSessionStore((s) => s.currentSession);
  const { data: liveSession } = useSession(session?.id);
  const { data: config } = useConfig();
  const [accessGuide, setAccessGuide] = useState<AccessGuideData | null>(null);
  const s = liveSession ?? session;

  useEffect(() => {
    api.getAccessGuide()
      .then(setAccessGuide)
      .catch(() => {});
  }, []);

  const cfg: ConfigData = {
    github_url: config?.github_url ?? DEFAULTS.github_url,
    github_org: config?.github_org ?? DEFAULTS.github_org,
    nexus_url: config?.nexus_url ?? DEFAULTS.nexus_url,
    iam_url: config?.iam_url ?? DEFAULTS.iam_url,
    jira_url: config?.jira_url ?? DEFAULTS.jira_url,
    confluence_url: config?.confluence_url ?? DEFAULTS.confluence_url,
  };

  const knowledgeBase = buildKnowledgeBase(cfg);

  if (!s) {
    return (
      <div className="p-8">
        <EmptyState
          icon={<Terminal className="h-10 w-10" />}
          title="No active session"
          description="Start an onboarding session to see your provisioned resources and knowledge base."
        />
      </div>
    );
  }

  return (
    <div className="p-8 max-w-5xl mx-auto space-y-8">
      <div>
        <h1 className="text-2xl font-semibold text-gray-900">
          Resources &amp; Knowledge Base
        </h1>
        <p className="text-sm text-gray-500 mt-1">
          Everything you need to get started &mdash; tools, documentation, and
          access details for your onboarding.
        </p>
      </div>

      {/* Provisioned access (dynamic, based on entitlements) */}
      <ProvisionedAccessSection />

      {/* Knowledge base sections */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        {knowledgeBase.map((section) => (
          <div
            key={section.title}
            className="bg-white rounded-xl border border-gray-200 p-6"
          >
            <div className="flex items-center gap-3 mb-4">
              <section.icon className="h-5 w-5 text-indigo-600" />
              <h2 className="text-lg font-medium text-gray-900">
                {section.title}
              </h2>
            </div>
            <ul className="space-y-3">
              {section.items.map((item) => (
                <li key={item.label}>
                  <p className="text-xs font-medium text-gray-500 mb-0.5">
                    {item.label}
                  </p>
                  {item.description && (
                    <p className="text-[11px] text-gray-400 mb-1">
                      {item.description}
                    </p>
                  )}
                  {item.type === "link" ? (
                    <a
                      href={item.value}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 text-sm text-indigo-600 hover:text-indigo-800 transition-colors"
                    >
                      {item.value}{" "}
                      <ExternalLink className="h-3 w-3 shrink-0" />
                    </a>
                  ) : (
                    <code className="block text-sm bg-gray-50 rounded px-3 py-1.5 text-gray-800 font-mono border border-gray-100">
                      {item.value}
                    </code>
                  )}
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>

      {/* Laptop Setup Guides (from Access Guide) */}
      {accessGuide && accessGuide.setup_guides.length > 0 && (
        <div>
          <h2 className="text-lg font-semibold text-gray-900 mb-4">Laptop Setup Guides</h2>
          <div className="space-y-4">
            {accessGuide.setup_guides.map((guide) => (
              <SetupGuideCard key={guide.title} title={guide.title} steps={guide.steps} />
            ))}
          </div>
        </div>
      )}

      {/* Essential Sites (from Access Guide) */}
      {accessGuide && accessGuide.essential_sites.length > 0 && (
        <div>
          <h2 className="text-lg font-semibold text-gray-900 mb-4">Dell Essential Sites</h2>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            {accessGuide.essential_sites.map((site) => {
              const siteIcons: Record<string, React.ElementType> = {
                cloud: Cloud, shield: Shield, ticket: Ticket,
                settings: Settings, server: Server,
                "layout-dashboard": Monitor, "book-open": BookOpen,
                "git-branch": GitBranch, globe: Globe,
              };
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
      )}
    </div>
  );
}
