import { useState } from "react";
import { Search, ChevronDown, ChevronRight, HelpCircle } from "lucide-react";

interface FAQItem {
  id: string;
  question: string;
  answer: string;
  category: string;
}

const faqData: FAQItem[] = [
  {
    id: "1",
    category: "Getting Started",
    question: "How long does the onboarding process take?",
    answer:
      "Automated provisioning via the CrewAI agent pipeline typically completes within 15-30 minutes. Some access grants requiring manager approval may take up to 8 hours (with automatic escalation). Manual checklist items like equipment setup may take 1-2 business days.",
  },
  {
    id: "2",
    category: "Getting Started",
    question: "What if I need access to a system not in my default entitlements?",
    answer:
      "You can request additional access through the chat interface. The CrewAI Compliance Agent will check the entitlement matrix and, if the access requires approval, the Notification Agent automatically routes the request to your manager. Privileged access (e.g., production systems) always requires explicit approval.",
  },
  {
    id: "3",
    category: "VM & Development",
    question: "How do I connect to my development VM?",
    answer:
      'Use SSH: `ssh ubuntu@<your-vm-ip>`. Your VM IP is shown in the Resource Hub after provisioning. For VS Code users, install the Remote-SSH extension and connect with `code --remote ssh-remote+ubuntu@<your-vm-ip>`. The VM comes pre-installed with Git, Docker, Python, Java 21, Go, Node.js, and more.',
  },
  {
    id: "4",
    category: "VM & Development",
    question: "My VM setup failed. What should I do?",
    answer:
      "The CrewAI Provisioning Agent automatically retries failed provisioning steps (up to 3 times with exponential backoff). If the issue persists, the session will show a PARTIALLY_COMPLETED or FAILED status. You can retry from the chat interface, or your IT admin can trigger an emergency rollback and re-provision.",
  },
  {
    id: "5",
    category: "Access & Permissions",
    question: "How does the approval process work?",
    answer:
      "Standard access (matching your role in the entitlement matrix) is granted automatically. Privileged access requires manager approval. The system uses a 3-level escalation: Level 1 (0-4h) goes to your direct manager, Level 2 (4-8h) escalates to skip-level + IT lead, Level 3 (8h+) auto-approves standard access and alerts security.",
  },
  {
    id: "6",
    category: "Access & Permissions",
    question: "Can I see what access I'll receive before it's provisioned?",
    answer:
      'Yes! When creating your session, enable "Dry Run" mode. This simulates the entire onboarding workflow without making any real changes, and generates a detailed grant preview report with justifications and a compliance diff report.',
  },
  {
    id: "7",
    category: "Troubleshooting",
    question: "My onboarding is stuck in APPROVAL_PENDING. What do I do?",
    answer:
      "The system automatically escalates stale approvals. If you've been waiting more than 4 hours, the request has likely been escalated to a skip-level manager. You can check the current escalation level in the Progress dashboard. If the issue persists after 8 hours, standard access is auto-approved and security is notified.",
  },
  {
    id: "8",
    category: "Troubleshooting",
    question: "I see duplicate access grants. Is that normal?",
    answer:
      "No, the system uses idempotency keys to prevent duplicates. If you see what appears to be duplicates, check the audit log for details. Each provisioning task has a unique key in the format `{session_id}:{task_type}:{target_resource}` that prevents re-execution.",
  },
];

export function FAQSection() {
  const [search, setSearch] = useState("");
  const [openId, setOpenId] = useState<string | null>(null);

  const filtered = faqData.filter(
    (item) =>
      item.question.toLowerCase().includes(search.toLowerCase()) ||
      item.answer.toLowerCase().includes(search.toLowerCase()) ||
      item.category.toLowerCase().includes(search.toLowerCase())
  );

  const categories = [...new Set(filtered.map((item) => item.category))];

  return (
    <div className="p-8 max-w-3xl mx-auto">
      <h1 className="text-2xl font-semibold text-gray-900 mb-2">Frequently Asked Questions</h1>
      <p className="text-sm text-gray-500 mb-6">Find answers to common onboarding questions.</p>

      <div className="relative mb-6">
        <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-gray-400" />
        <input
          type="text"
          placeholder="Search FAQs..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="w-full pl-10 pr-4 py-2.5 border border-gray-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-transparent"
        />
      </div>

      {categories.length === 0 ? (
        <div className="text-center py-12 text-gray-500">
          <HelpCircle className="h-10 w-10 mx-auto mb-3 text-gray-300" />
          <p className="text-sm">No FAQs match your search.</p>
        </div>
      ) : (
        <div className="space-y-6">
          {categories.map((cat) => (
            <div key={cat}>
              <h2 className="text-sm font-semibold text-gray-400 uppercase tracking-wider mb-3">
                {cat}
              </h2>
              <div className="space-y-2">
                {filtered
                  .filter((item) => item.category === cat)
                  .map((item) => (
                    <div
                      key={item.id}
                      className="bg-white border border-gray-200 rounded-lg overflow-hidden"
                    >
                      <button
                        onClick={() => setOpenId(openId === item.id ? null : item.id)}
                        className="w-full flex items-center justify-between px-4 py-3 text-left hover:bg-gray-50 transition-colors"
                      >
                        <span className="text-sm font-medium text-gray-900">{item.question}</span>
                        {openId === item.id ? (
                          <ChevronDown className="h-4 w-4 text-gray-400 flex-shrink-0" />
                        ) : (
                          <ChevronRight className="h-4 w-4 text-gray-400 flex-shrink-0" />
                        )}
                      </button>
                      {openId === item.id && (
                        <div className="px-4 pb-4 text-sm text-gray-600 leading-relaxed border-t border-gray-100 pt-3">
                          {item.answer}
                        </div>
                      )}
                    </div>
                  ))}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
