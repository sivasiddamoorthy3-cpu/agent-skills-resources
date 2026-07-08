import { useState } from "react";
import {
  Terminal,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Shield,
  Download,
  Settings,
  Cpu,
  ExternalLink,
  AlertCircle,
} from "lucide-react";

interface SetupPhase {
  title: string;
  icon: React.ComponentType<{ className?: string }>;
  description: string;
  steps: Array<{ text: string; command?: string; note?: string }>;
}

const phases: SetupPhase[] = [
  {
    title: "1. BeyondTrust Elevation",
    icon: Shield,
    description:
      "WSL requires admin rights. Use BeyondTrust PMW to get temporary elevation on your Dell laptop.",
    steps: [
      {
        text: "Install BeyondTrust PMW from Company Portal (search 'BeyondTrust' in Software Center)",
      },
      {
        text: "Go to My IT (dell.service-now.com) and open the BeyondTrust Form",
        note: "Select 'Add Access'",
      },
      {
        text: "Select '24-Hour Power User Workstyle' from the dropdown",
      },
      {
        text: "Add justification: 'For setting up WSL for development purposes'",
      },
      {
        text: "Click 'Order Now' and wait for automatic approval (typically 5-15 minutes)",
      },
      {
        text: "Wait 20 minutes after approval, then reboot your laptop",
      },
    ],
  },
  {
    title: "2. Install WSL",
    icon: Download,
    description: "Install Windows Subsystem for Linux with Ubuntu.",
    steps: [
      {
        text: "Open elevated PowerShell (right-click Start Menu → Terminal (Admin))",
      },
      {
        text: "Install WSL with Ubuntu",
        command: "wsl --install",
        note: "This installs Ubuntu by default. If prompted, reboot and WSL will finish on next login.",
      },
      {
        text: "Set your UNIX username and password when the Ubuntu terminal opens",
        note: "Remember these credentials — you'll need them for sudo commands.",
      },
      {
        text: "Update packages",
        command: "sudo apt update && sudo apt upgrade -y",
      },
    ],
  },
  {
    title: "3. Dev Tools Setup",
    icon: Cpu,
    description: "Install essential development tools inside WSL.",
    steps: [
      {
        text: "Install build essentials, Git, and common utilities",
        command:
          "sudo apt install -y build-essential git curl wget unzip jq",
      },
      {
        text: "Install Docker inside WSL",
        command:
          "sudo apt install -y docker.io && sudo usermod -aG docker $USER",
        note: "Log out and back in (or run 'newgrp docker') for group changes to take effect.",
      },
      {
        text: "Configure Git with your Dell identity",
        command:
          "git config --global user.name 'Your Name'\ngit config --global user.email 'your.email@dell.com'",
      },
      {
        text: "Generate an SSH key for GitHub",
        command: "ssh-keygen -t ed25519 -C 'your.email@dell.com'",
      },
      {
        text: "Copy your public key and add it to GitHub",
        command: "cat ~/.ssh/id_ed25519.pub",
        note: "Paste the output at https://eos2git.cec.lab.emc.com/settings/keys",
      },
    ],
  },
  {
    title: "4. DCM Development Environment",
    icon: Settings,
    description:
      "Set up the DCM-specific tooling and clone the repositories.",
    steps: [
      {
        text: "Follow the Developer Machine Setup guide on Confluence",
        note: "https://confluence.cec.lab.emc.com/spaces/OII/pages/1241911196",
      },
      {
        text: "Clone your team's DCM repository",
        command: "git clone git@eos2git.cec.lab.emc.com:DCM/<your-repo>.git",
      },
      {
        text: "Verify the build compiles",
        command: "cd <your-repo> && make compile-local",
      },
      {
        text: "Connect VS Code to WSL: Ctrl+Shift+P → 'WSL: Connect to WSL'",
        note: "Requires the 'WSL' extension in VS Code (usually pre-installed).",
      },
    ],
  },
];

function PhaseCard({ phase }: { phase: SetupPhase }) {
  const [expanded, setExpanded] = useState(false);
  const Icon = phase.icon;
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
          <h3 className="text-lg font-semibold text-gray-900">
            {phase.title}
          </h3>
          <p className="text-sm text-gray-500">{phase.description}</p>
        </div>
        {expanded ? (
          <ChevronDown className="w-5 h-5 text-gray-400" />
        ) : (
          <ChevronRight className="w-5 h-5 text-gray-400" />
        )}
      </button>

      {expanded && (
        <div className="px-5 pb-5 border-t border-gray-100">
          <ol className="mt-4 space-y-4">
            {phase.steps.map((step, i) => (
              <li key={i} className="flex items-start gap-3">
                <CheckCircle2 className="w-4 h-4 text-green-500 shrink-0 mt-1" />
                <div className="flex-1 min-w-0">
                  <p className="text-sm text-gray-700">{step.text}</p>
                  {step.command && (
                    <pre className="mt-1.5 bg-gray-800 text-green-400 text-xs px-3 py-2 rounded-lg overflow-x-auto whitespace-pre-wrap">
                      {step.command}
                    </pre>
                  )}
                  {step.note && (
                    <p className="mt-1 text-xs text-gray-500 italic">
                      {step.note}
                    </p>
                  )}
                </div>
              </li>
            ))}
          </ol>
        </div>
      )}
    </div>
  );
}

export default function WSLSetup() {
  return (
    <div className="p-8 max-w-5xl mx-auto space-y-8">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3">
          <Terminal className="w-7 h-7 text-indigo-600" />
          WSL Setup Guide
        </h1>
        <p className="text-sm text-gray-500 mt-1">
          Set up Windows Subsystem for Linux on your Dell laptop for local
          development.
        </p>
      </div>

      {/* Prerequisites banner */}
      <div className="bg-amber-50 border border-amber-200 rounded-xl p-4 flex items-start gap-3">
        <AlertCircle className="w-5 h-5 text-amber-600 shrink-0 mt-0.5" />
        <div className="text-sm text-amber-800">
          <p className="font-medium mb-1">Prerequisites</p>
          <ul className="list-disc list-inside space-y-0.5 text-xs">
            <li>Windows 10 version 2004+ or Windows 11</li>
            <li>BeyondTrust PMW installed from Company Portal (for admin elevation)</li>
            <li>Dell VPN connected (for accessing internal sites during setup)</li>
          </ul>
        </div>
      </div>

      {/* Phase cards */}
      <div className="space-y-4">
        {phases.map((phase) => (
          <PhaseCard key={phase.title} phase={phase} />
        ))}
      </div>

      {/* Reference links */}
      <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-6">
        <h2 className="text-lg font-semibold text-gray-900 mb-4">
          Reference Links
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {[
            {
              label: "WSL Linux Setup (Confluence)",
              url: "https://confluence.cec.lab.emc.com/spaces/SAASPS/pages/1592488632/WSL+Linux+Setup",
            },
            {
              label: "Developer Machine Setup Guide",
              url: "https://confluence.cec.lab.emc.com/spaces/OII/pages/1241911196",
            },
            {
              label: "BeyondTrust Form (My IT)",
              url: "https://dell.service-now.com/",
            },
            {
              label: "GitHub SSH Keys",
              url: "https://eos2git.cec.lab.emc.com/settings/keys",
            },
          ].map((link) => (
            <a
              key={link.label}
              href={link.url}
              target="_blank"
              rel="noopener noreferrer"
              className="flex items-center gap-2 text-sm text-indigo-600 hover:text-indigo-800 hover:underline"
            >
              <ExternalLink className="w-3.5 h-3.5 shrink-0" />
              {link.label}
            </a>
          ))}
        </div>
      </div>
    </div>
  );
}
