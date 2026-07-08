import { useState } from "react";
import {
  AlertTriangle,
  RotateCcw,
  Search,
  ShieldAlert,
  CheckCircle2,
  XCircle,
  X,
} from "lucide-react";
import { useRollbackPreview, useExecuteRollback } from "@/hooks/queries";
import { useRealtimeEvents } from "@/hooks/useRealtimeEvents";
import { Spinner, EmptyState } from "@/components/shared/StatusBadge";
import type { RollbackPreview } from "@/types";

export function EmergencyRollback() {
  const [sessionInput, setSessionInput] = useState("");
  const [previewSessionId, setPreviewSessionId] = useState<string | undefined>(
    undefined,
  );
  const [confirmDialogOpen, setConfirmDialogOpen] = useState(false);
  const [confirmInput, setConfirmInput] = useState("");

  const {
    data: preview,
    isLoading: previewLoading,
    error: previewError,
  } = useRollbackPreview(previewSessionId);
  const rollbackPreview = preview as RollbackPreview | undefined;

  const executeMutation = useExecuteRollback();

  // Real-time: when a rollback is in progress and we have a session_id,
  // subscribe to get live task_completed events as each compensation step completes.
  // Auto-invalidates session/checklist query keys on task_completed/task_failed events.
  useRealtimeEvents({
    topics: previewSessionId ? [`session:${previewSessionId}`] : [],
    enabled: !!previewSessionId && executeMutation.isPending,
  });

  function handlePreview() {
    const trimmed = sessionInput.trim();
    if (!trimmed) return;
    setPreviewSessionId(trimmed);
    executeMutation.reset();
  }

  function handleKeyDown(e: React.KeyboardEvent) {
    if (e.key === "Enter") handlePreview();
  }

  function openConfirmDialog() {
    setConfirmInput("");
    setConfirmDialogOpen(true);
  }

  function handleExecute() {
    if (!previewSessionId || confirmInput !== previewSessionId) return;
    executeMutation.mutate(previewSessionId, {
      onSuccess: () => {
        setConfirmDialogOpen(false);
        setConfirmInput("");
      },
    });
  }

  const canConfirm = confirmInput === previewSessionId;

  return (
    <div className="p-8 max-w-5xl mx-auto">
      <div className="mb-8">
        <div className="flex items-center gap-3 mb-1">
          <ShieldAlert className="h-6 w-6 text-red-600" />
          <h1 className="text-2xl font-semibold text-gray-900">
            Emergency Rollback
          </h1>
        </div>
        <p className="text-sm text-gray-500 mt-1">
          Preview and execute rollback of provisioning actions for a session.
        </p>
      </div>

      {/* Session ID input */}
      <div className="bg-white rounded-xl border border-gray-200 p-6 mb-6">
        <label className="block text-sm font-medium text-gray-700 mb-2">
          Session ID
        </label>
        <div className="flex gap-3">
          <input
            type="text"
            value={sessionInput}
            onChange={(e) => setSessionInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Enter session ID to preview rollback..."
            className="flex-1 rounded-lg border border-gray-300 px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
          />
          <button
            type="button"
            onClick={handlePreview}
            disabled={!sessionInput.trim() || previewLoading}
            className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-5 py-2.5 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
          >
            {previewLoading ? (
              <Spinner className="h-4 w-4" />
            ) : (
              <Search className="h-4 w-4" />
            )}
            Preview Rollback
          </button>
        </div>
      </div>

      {/* Preview error */}
      {previewError && (
        <div className="bg-red-50 border border-red-200 rounded-xl p-6 mb-6">
          <div className="flex items-center gap-3">
            <XCircle className="h-5 w-5 text-red-500 flex-shrink-0" />
            <div>
              <h3 className="text-sm font-medium text-red-800">
                Failed to load rollback preview
              </h3>
              <p className="text-sm text-red-600 mt-0.5">
                {(previewError as Error).message}
              </p>
            </div>
          </div>
        </div>
      )}

      {/* Loading state */}
      {previewLoading && (
        <div className="flex items-center justify-center py-20">
          <Spinner className="h-8 w-8 text-indigo-600" />
        </div>
      )}

      {/* Rollback execution result */}
      {executeMutation.isSuccess && (
        <div className="bg-green-50 border border-green-200 rounded-xl p-6 mb-6">
          <div className="flex items-center gap-3">
            <CheckCircle2 className="h-5 w-5 text-green-600 flex-shrink-0" />
            <div>
              <h3 className="text-sm font-medium text-green-800">
                Rollback Executed Successfully
              </h3>
              <p className="text-sm text-green-700 mt-0.5">
                Session{" "}
                <span className="font-mono font-medium">
                  {previewSessionId}
                </span>{" "}
                has been rolled back.
              </p>
              {executeMutation.data && (
                <pre className="mt-3 text-xs font-mono bg-green-100 rounded-lg p-3 overflow-x-auto">
                  {JSON.stringify(executeMutation.data, null, 2)}
                </pre>
              )}
            </div>
          </div>
        </div>
      )}

      {executeMutation.isError && (
        <div className="bg-red-50 border border-red-200 rounded-xl p-6 mb-6">
          <div className="flex items-center gap-3">
            <XCircle className="h-5 w-5 text-red-500 flex-shrink-0" />
            <div>
              <h3 className="text-sm font-medium text-red-800">
                Rollback Failed
              </h3>
              <p className="text-sm text-red-600 mt-0.5">
                {(executeMutation.error as Error).message}
              </p>
            </div>
          </div>
        </div>
      )}

      {/* Preview results */}
      {rollbackPreview &&
        !previewLoading &&
        !executeMutation.isSuccess && (
          <>
            {/* Warning banner */}
            <div className="bg-amber-50 border border-amber-300 rounded-xl p-4 mb-6">
              <div className="flex items-start gap-3">
                <AlertTriangle className="h-5 w-5 text-amber-600 flex-shrink-0 mt-0.5" />
                <div>
                  <h3 className="text-sm font-semibold text-amber-800">
                    Warning: Destructive Operation
                  </h3>
                  <p className="text-sm text-amber-700 mt-1">
                    This will undo all provisioning actions for session{" "}
                    <span className="font-mono font-medium">
                      {rollbackPreview.session_id}
                    </span>
                    . This action cannot be reversed. Review the actions below
                    carefully before proceeding.
                  </p>
                </div>
              </div>
            </div>

            {/* Actions count */}
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-sm font-semibold text-gray-700">
                Actions to Rollback
                <span className="ml-2 inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium bg-red-100 text-red-700">
                  {rollbackPreview.total}
                </span>
              </h3>
            </div>

            {/* Actions table */}
            {rollbackPreview.actions_to_rollback.length === 0 ? (
              <EmptyState
                icon={<RotateCcw className="h-10 w-10" />}
                title="No actions to rollback"
                description="There are no provisioning actions to undo for this session."
              />
            ) : (
              <div className="bg-white rounded-xl border border-gray-200 overflow-hidden mb-6">
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="border-b border-gray-200 bg-gray-50">
                        {Object.keys(
                          rollbackPreview.actions_to_rollback[0] ?? {},
                        ).map((key) => (
                          <th
                            key={key}
                            className="px-4 py-3 text-left text-xs font-semibold text-gray-500 uppercase tracking-wider whitespace-nowrap"
                          >
                            {key.replace(/_/g, " ")}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-gray-100">
                      {rollbackPreview.actions_to_rollback.map(
                        (action, idx) => (
                          <tr
                            key={idx}
                            className="hover:bg-gray-50 transition-colors"
                          >
                            {Object.values(action).map((val, vi) => (
                              <td
                                key={vi}
                                className="px-4 py-3 text-gray-700 whitespace-nowrap max-w-[250px] truncate"
                                title={String(val ?? "")}
                              >
                                {val === null || val === undefined ? (
                                  <span className="text-gray-300 italic">
                                    null
                                  </span>
                                ) : typeof val === "object" ? (
                                  <code className="text-xs bg-gray-100 rounded px-1.5 py-0.5">
                                    {JSON.stringify(val)}
                                  </code>
                                ) : (
                                  String(val)
                                )}
                              </td>
                            ))}
                          </tr>
                        ),
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {/* Execute button */}
            {rollbackPreview.actions_to_rollback.length > 0 && (
              <div className="flex justify-end">
                <button
                  type="button"
                  onClick={openConfirmDialog}
                  className="inline-flex items-center gap-2 rounded-lg bg-red-600 px-6 py-2.5 text-sm font-medium text-white hover:bg-red-700 transition-colors"
                >
                  <RotateCcw className="h-4 w-4" />
                  Execute Rollback
                </button>
              </div>
            )}
          </>
        )}

      {/* Confirmation dialog overlay */}
      {confirmDialogOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center">
          <div
            className="absolute inset-0 bg-black/50"
            onClick={() => setConfirmDialogOpen(false)}
          />
          <div className="relative bg-white rounded-xl shadow-2xl border border-gray-200 w-full max-w-md mx-4 p-6">
            <button
              type="button"
              onClick={() => setConfirmDialogOpen(false)}
              className="absolute top-4 right-4 text-gray-400 hover:text-gray-600 transition-colors"
            >
              <X className="h-5 w-5" />
            </button>

            <div className="flex items-center gap-3 mb-4">
              <div className="flex-shrink-0 h-10 w-10 rounded-full bg-red-100 flex items-center justify-center">
                <AlertTriangle className="h-5 w-5 text-red-600" />
              </div>
              <div>
                <h3 className="text-lg font-semibold text-gray-900">
                  Confirm Rollback
                </h3>
                <p className="text-sm text-gray-500">
                  This action is irreversible.
                </p>
              </div>
            </div>

            <p className="text-sm text-gray-700 mb-4">
              You are about to roll back{" "}
              <span className="font-semibold text-red-700">
                {rollbackPreview?.total ?? 0} actions
              </span>{" "}
              for session{" "}
              <span className="font-mono text-sm font-medium">
                {previewSessionId}
              </span>
              .
            </p>

            <div className="mb-5">
              <label className="block text-sm font-medium text-gray-700 mb-1.5">
                Type the session ID to confirm
              </label>
              <input
                type="text"
                value={confirmInput}
                onChange={(e) => setConfirmInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && canConfirm) handleExecute();
                }}
                placeholder={previewSessionId}
                className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-red-500 focus:border-red-500"
              />
            </div>

            <div className="flex items-center gap-3 justify-end">
              <button
                type="button"
                onClick={() => setConfirmDialogOpen(false)}
                className="rounded-lg border border-gray-300 bg-white px-4 py-2 text-sm font-medium text-gray-700 hover:bg-gray-50 transition-colors"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleExecute}
                disabled={!canConfirm || executeMutation.isPending}
                className="inline-flex items-center gap-2 rounded-lg bg-red-600 px-4 py-2 text-sm font-medium text-white hover:bg-red-700 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
              >
                {executeMutation.isPending ? (
                  <Spinner className="h-4 w-4" />
                ) : (
                  <RotateCcw className="h-4 w-4" />
                )}
                Execute Rollback
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
