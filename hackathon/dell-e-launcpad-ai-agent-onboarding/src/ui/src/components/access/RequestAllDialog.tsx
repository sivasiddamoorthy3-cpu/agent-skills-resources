import { useState } from "react";
import { X, CheckSquare, Square } from "lucide-react";
import type { SNService } from "@/types";

interface RequestAllDialogProps {
  services: SNService[];
  loading: boolean;
  onConfirm: (serviceIds: number[]) => void;
  onCancel: () => void;
}

export default function RequestAllDialog({ services, loading, onConfirm, onCancel }: RequestAllDialogProps) {
  const [selected, setSelected] = useState<Set<number>>(() => {
    const set = new Set<number>();
    services.forEach((s) => {
      if (!s.has_pending_request) set.add(s.id);
    });
    return set;
  });

  const toggle = (id: number) => {
    const next = new Set(selected);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    setSelected(next);
  };

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
      <div className="bg-white rounded-2xl shadow-xl p-6 w-full max-w-md animate-in fade-in zoom-in duration-200">
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-lg font-semibold text-gray-900">Request All Access</h2>
          <button onClick={onCancel} className="text-gray-400 hover:text-gray-600 transition-colors">
            <X className="w-5 h-5" />
          </button>
        </div>

        <p className="text-sm text-gray-500 mb-4">
          Select which services to request access for:
        </p>

        <div className="space-y-2 mb-6">
          {services.map((s) => {
            const disabled = s.has_pending_request;
            const checked = selected.has(s.id);

            return (
              <button
                key={s.id}
                onClick={() => !disabled && toggle(s.id)}
                disabled={disabled}
                className={`w-full flex items-center gap-3 p-3 rounded-lg border text-left transition ${
                  disabled
                    ? "border-gray-100 bg-gray-50 opacity-60 cursor-not-allowed"
                    : checked
                    ? "border-indigo-200 bg-indigo-50"
                    : "border-gray-200 hover:border-gray-300"
                }`}
              >
                {checked && !disabled ? (
                  <CheckSquare className="w-5 h-5 text-indigo-600 flex-shrink-0" />
                ) : (
                  <Square className="w-5 h-5 text-gray-300 flex-shrink-0" />
                )}
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-medium text-gray-900">{s.name}</p>
                  <p className="text-xs text-gray-500 truncate">{s.environment_url}</p>
                </div>
                {disabled && (
                  <span className="ml-auto text-xs text-yellow-600 bg-yellow-50 px-2 py-0.5 rounded-full">
                    Pending
                  </span>
                )}
              </button>
            );
          })}
        </div>

        <div className="flex gap-3">
          <button
            onClick={onCancel}
            className="flex-1 px-4 py-2.5 border border-gray-300 rounded-lg text-sm font-medium text-gray-700 hover:bg-gray-50 transition"
          >
            Cancel
          </button>
          <button
            onClick={() => onConfirm(Array.from(selected))}
            disabled={loading || selected.size === 0}
            className="flex-1 px-4 py-2.5 bg-indigo-600 text-white rounded-lg text-sm font-medium hover:bg-indigo-700 transition disabled:opacity-50 shadow-sm"
          >
            {loading ? "Submitting..." : `Request All (${selected.size})`}
          </button>
        </div>
      </div>
    </div>
  );
}
