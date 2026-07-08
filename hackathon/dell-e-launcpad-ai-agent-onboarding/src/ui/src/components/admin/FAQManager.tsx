import { useState } from "react";
import { Plus, Pencil, Trash2, Save, X, MessageSquare } from "lucide-react";

interface FAQEntry {
  id: string;
  question: string;
  answer: string;
  category: string;
}

const initialFAQs: FAQEntry[] = [
  { id: "1", category: "Getting Started", question: "How long does onboarding take?", answer: "Automated provisioning completes in 15-30 minutes. Approval-gated access may take up to 8 hours." },
  { id: "2", category: "Getting Started", question: "What if I need extra access?", answer: "Request through the chat interface. The AI agent routes approval requests automatically." },
  { id: "3", category: "VM & Development", question: "How do I connect to my VM?", answer: "Use SSH: ssh ubuntu@<vm-ip>. Your VM IP is shown in the Resource Hub." },
  { id: "4", category: "Troubleshooting", question: "My onboarding is stuck. What do I do?", answer: "The system auto-escalates stale approvals. Check the Progress dashboard for escalation level." },
];

export function FAQManager() {
  const [faqs, setFaqs] = useState<FAQEntry[]>(initialFAQs);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [showAdd, setShowAdd] = useState(false);
  const [form, setForm] = useState({ question: "", answer: "", category: "" });

  const categories = [...new Set(faqs.map((f) => f.category))];

  function handleSaveNew() {
    if (!form.question.trim() || !form.answer.trim() || !form.category.trim()) return;
    setFaqs([...faqs, { ...form, id: crypto.randomUUID() }]);
    setForm({ question: "", answer: "", category: "" });
    setShowAdd(false);
  }

  function handleUpdate(id: string) {
    setFaqs(faqs.map((f) => (f.id === id ? { ...f, ...form } : f)));
    setEditingId(null);
    setForm({ question: "", answer: "", category: "" });
  }

  function handleDelete(id: string) {
    setFaqs(faqs.filter((f) => f.id !== id));
  }

  function startEdit(faq: FAQEntry) {
    setEditingId(faq.id);
    setForm({ question: faq.question, answer: faq.answer, category: faq.category });
  }

  return (
    <div className="p-8">
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-2xl font-semibold text-gray-900">FAQ Manager</h1>
        <button
          onClick={() => { setShowAdd(!showAdd); setEditingId(null); setForm({ question: "", answer: "", category: "" }); }}
          className="flex items-center gap-2 px-4 py-2 bg-indigo-600 text-white rounded-lg text-sm hover:bg-indigo-700"
        >
          <Plus className="h-4 w-4" /> Add FAQ
        </button>
      </div>

      {showAdd && (
        <div className="bg-white rounded-xl border border-indigo-200 p-5 mb-6">
          <h3 className="text-sm font-medium text-gray-900 mb-3">New FAQ Entry</h3>
          <div className="grid grid-cols-1 gap-3">
            <input
              placeholder="Category (e.g., Getting Started)"
              value={form.category}
              onChange={(e) => setForm({ ...form, category: e.target.value })}
              className="px-3 py-2 border border-gray-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
            <input
              placeholder="Question"
              value={form.question}
              onChange={(e) => setForm({ ...form, question: e.target.value })}
              className="px-3 py-2 border border-gray-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
            <textarea
              placeholder="Answer"
              value={form.answer}
              onChange={(e) => setForm({ ...form, answer: e.target.value })}
              rows={3}
              className="px-3 py-2 border border-gray-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
            <div className="flex gap-2">
              <button onClick={handleSaveNew} className="flex items-center gap-1.5 px-4 py-2 bg-green-600 text-white rounded-lg text-sm hover:bg-green-700">
                <Save className="h-3.5 w-3.5" /> Save
              </button>
              <button onClick={() => setShowAdd(false)} className="flex items-center gap-1.5 px-4 py-2 bg-gray-100 text-gray-700 rounded-lg text-sm hover:bg-gray-200">
                <X className="h-3.5 w-3.5" /> Cancel
              </button>
            </div>
          </div>
        </div>
      )}

      {categories.length === 0 ? (
        <div className="text-center py-12">
          <MessageSquare className="h-10 w-10 text-gray-300 mx-auto mb-3" />
          <p className="text-sm text-gray-500">No FAQ entries yet. Click "Add FAQ" to create one.</p>
        </div>
      ) : (
        <div className="space-y-6">
          {categories.map((cat) => (
            <div key={cat}>
              <h2 className="text-sm font-semibold text-gray-400 uppercase tracking-wider mb-3">{cat}</h2>
              <div className="space-y-2">
                {faqs
                  .filter((f) => f.category === cat)
                  .map((faq) => (
                    <div key={faq.id} className="bg-white border border-gray-200 rounded-lg p-4">
                      {editingId === faq.id ? (
                        <div className="space-y-2">
                          <input value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })} className="w-full px-3 py-1.5 border border-gray-200 rounded text-sm" />
                          <input value={form.question} onChange={(e) => setForm({ ...form, question: e.target.value })} className="w-full px-3 py-1.5 border border-gray-200 rounded text-sm" />
                          <textarea value={form.answer} onChange={(e) => setForm({ ...form, answer: e.target.value })} rows={2} className="w-full px-3 py-1.5 border border-gray-200 rounded text-sm" />
                          <div className="flex gap-2">
                            <button onClick={() => handleUpdate(faq.id)} className="flex items-center gap-1 px-3 py-1.5 bg-green-600 text-white rounded text-xs hover:bg-green-700">
                              <Save className="h-3 w-3" /> Save
                            </button>
                            <button onClick={() => setEditingId(null)} className="px-3 py-1.5 bg-gray-100 text-gray-600 rounded text-xs hover:bg-gray-200">
                              Cancel
                            </button>
                          </div>
                        </div>
                      ) : (
                        <div className="flex items-start justify-between">
                          <div className="flex-1">
                            <p className="text-sm font-medium text-gray-900">{faq.question}</p>
                            <p className="text-sm text-gray-500 mt-1">{faq.answer}</p>
                          </div>
                          <div className="flex items-center gap-1 ml-4">
                            <button onClick={() => startEdit(faq)} className="p-1.5 text-gray-400 hover:text-indigo-600 rounded hover:bg-indigo-50">
                              <Pencil className="h-3.5 w-3.5" />
                            </button>
                            <button onClick={() => handleDelete(faq.id)} className="p-1.5 text-gray-400 hover:text-red-600 rounded hover:bg-red-50">
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          </div>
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
