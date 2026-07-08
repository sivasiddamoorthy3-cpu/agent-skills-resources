import { X } from "lucide-react";
import type { SNService } from "@/types";

interface ConfirmationDialogProps {
  service: SNService;
  loading: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}

export default function ConfirmationDialog({ service, loading, onConfirm, onCancel }: ConfirmationDialogProps) {
  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
      <div className="bg-white rounded-2xl shadow-xl p-6 w-full max-w-md animate-in fade-in zoom-in duration-200">
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-lg font-semibold text-gray-900">
            Request {service.name} Access?
          </h2>
          <button onClick={onCancel} className="text-gray-400 hover:text-gray-600 transition-colors">
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="space-y-3 mb-6">
          <div className="flex justify-between text-sm">
            <span className="text-gray-500">Service</span>
            <span className="font-medium text-gray-900">{service.name}</span>
          </div>
          <div className="flex justify-between text-sm">
            <span className="text-gray-500">Catalog Item</span>
            <span className="font-medium text-gray-900">{service.servicenow_catalog_item}</span>
          </div>
          {service.environment_url && (
            <div className="flex justify-between text-sm">
              <span className="text-gray-500">Environment</span>
              <span className="font-medium text-gray-900 truncate ml-4">{service.environment_url}</span>
            </div>
          )}
          <div className="flex justify-between text-sm">
            <span className="text-gray-500">Request Type</span>
            <span className="font-medium text-gray-900">New Account (Dell Internal)</span>
          </div>
          <div className="flex justify-between text-sm">
            <span className="text-gray-500">Manager</span>
            <span className="font-medium text-gray-900">Auto-detected from profile</span>
          </div>
        </div>

        <div className="bg-blue-50 border border-blue-100 rounded-lg p-3 mb-6">
          <p className="text-xs text-blue-700">
            All fields are pre-populated from your profile. This request will be submitted to ServiceNow automatically.
          </p>
        </div>

        <div className="flex gap-3">
          <button
            onClick={onCancel}
            className="flex-1 px-4 py-2.5 border border-gray-300 rounded-lg text-sm font-medium text-gray-700 hover:bg-gray-50 transition"
          >
            Cancel
          </button>
          <button
            onClick={onConfirm}
            disabled={loading}
            className="flex-1 px-4 py-2.5 bg-indigo-600 text-white rounded-lg text-sm font-medium hover:bg-indigo-700 transition disabled:opacity-50 shadow-sm"
          >
            {loading ? "Submitting..." : "Request Access"}
          </button>
        </div>
      </div>
    </div>
  );
}
