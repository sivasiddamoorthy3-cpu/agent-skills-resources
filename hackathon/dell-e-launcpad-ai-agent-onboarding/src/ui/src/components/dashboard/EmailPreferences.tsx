import { useState, useEffect, useCallback, useMemo } from "react";
import { Mail, Bell, Clock, Save, ToggleLeft, ToggleRight } from "lucide-react";
import {
  useEmailPreferences,
  useUpdateEmailPreferences,
} from "@/hooks/queries";
import { Spinner } from "@/components/shared/StatusBadge";
import { useAuthStore } from "@/stores";

/* ------------------------------------------------------------------ */
/*  Types                                                              */
/* ------------------------------------------------------------------ */

interface EmailPreferencesData {
  user_id: string;
  email_enabled: boolean;
  email_declined: boolean;
  email_event_types: Record<string, boolean> | null;
  digest_enabled: boolean;
  digest_interval_minutes: number;
  updated_at: string | null;
}

/* ------------------------------------------------------------------ */
/*  Constants                                                          */
/* ------------------------------------------------------------------ */

const EVENT_TYPE_LABELS: { key: string; label: string; description: string }[] = [
  { key: "approval_request", label: "Approval Requests", description: "Notified when a new approval is needed" },
  { key: "escalation", label: "Escalation Alerts", description: "Alerts when items are escalated" },
  { key: "approval_decision", label: "Approval Decisions", description: "Updates on approval outcomes" },
  { key: "status_update", label: "Status Updates", description: "General status change notifications" },
  { key: "onboarding_summary", label: "Onboarding Summary", description: "Summary of onboarding progress" },
];

const DEFAULT_EVENT_TYPES: Record<string, boolean> = {
  approval_request: true,
  escalation: true,
  approval_decision: true,
  status_update: true,
  onboarding_summary: true,
};

const DIGEST_INTERVALS: { value: number; label: string }[] = [
  { value: 15, label: "Every 15 minutes" },
  { value: 30, label: "Every 30 minutes" },
  { value: 60, label: "Every hour" },
  { value: 120, label: "Every 2 hours" },
  { value: 240, label: "Every 4 hours" },
  { value: 480, label: "Every 8 hours" },
  { value: 1440, label: "Once a day" },
];

/* ------------------------------------------------------------------ */
/*  Toggle switch component                                            */
/* ------------------------------------------------------------------ */

interface ToggleSwitchProps {
  enabled: boolean;
  onChange: (enabled: boolean) => void;
  size?: "sm" | "lg";
}

function ToggleSwitch({ enabled, onChange, size = "sm" }: ToggleSwitchProps) {
  const trackSize = size === "lg" ? "h-8 w-14" : "h-5 w-9";
  const thumbSize = size === "lg" ? "h-6 w-6" : "h-3.5 w-3.5";
  const thumbTranslate = size === "lg"
    ? (enabled ? "translate-x-7" : "translate-x-1")
    : (enabled ? "translate-x-4" : "translate-x-0.5");

  return (
    <button
      type="button"
      role="switch"
      aria-checked={enabled}
      onClick={() => onChange(!enabled)}
      className={`
        relative inline-flex shrink-0 cursor-pointer items-center rounded-full
        transition-colors duration-200 ease-in-out focus:outline-none focus:ring-2
        focus:ring-indigo-500 focus:ring-offset-2
        ${trackSize}
        ${enabled ? "bg-green-500" : "bg-gray-300"}
      `}
    >
      <span
        className={`
          inline-block rounded-full bg-white shadow transform transition-transform
          duration-200 ease-in-out ${thumbSize} ${thumbTranslate}
        `}
      />
    </button>
  );
}

/* ------------------------------------------------------------------ */
/*  Toast feedback                                                     */
/* ------------------------------------------------------------------ */

interface ToastProps {
  message: string;
  type: "success" | "error";
  onDismiss: () => void;
}

function Toast({ message, type, onDismiss }: ToastProps) {
  useEffect(() => {
    const timer = setTimeout(onDismiss, 4000);
    return () => clearTimeout(timer);
  }, [onDismiss]);

  const colors =
    type === "success"
      ? "bg-green-50 border-green-200 text-green-800"
      : "bg-red-50 border-red-200 text-red-800";

  return (
    <div className={`rounded-lg border px-4 py-3 text-sm ${colors} flex items-center justify-between`}>
      <span>{message}</span>
      <button onClick={onDismiss} className="ml-3 font-medium hover:opacity-70">
        &times;
      </button>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Main component                                                     */
/* ------------------------------------------------------------------ */

export function EmailPreferences() {
  const authEmail = useAuthStore((s) => s.email);
  const authRole = useAuthStore((s) => s.role);

  /* User ID input – pre-filled from auth, editable for admins */
  const [userId, setUserId] = useState(authEmail || "");
  useEffect(() => {
    if (authEmail && !userId) setUserId(authEmail);
  }, [authEmail]); // eslint-disable-line react-hooks/exhaustive-deps

  /* Fetch current preferences */
  const { data: rawData, isLoading, isError, error } = useEmailPreferences(userId || undefined);
  const data = rawData?.data;
  const updateMutation = useUpdateEmailPreferences();

  /* Local form state */
  const [emailEnabled, setEmailEnabled] = useState(true);
  const [eventTypes, setEventTypes] = useState<Record<string, boolean>>(DEFAULT_EVENT_TYPES);
  const [digestEnabled, setDigestEnabled] = useState(false);
  const [digestInterval, setDigestInterval] = useState(60);
  const [toast, setToast] = useState<{ message: string; type: "success" | "error" } | null>(null);

  /* Sync server data → local state when fetched */
  useEffect(() => {
    if (!data) return;
    setEmailEnabled(data.email_enabled);
    setEventTypes(data.email_event_types ?? DEFAULT_EVENT_TYPES);
    setDigestEnabled(data.digest_enabled);
    setDigestInterval(data.digest_interval_minutes);
  }, [data]);

  /* Dirty detection */
  const isDirty = useMemo(() => {
    if (!data) return false;
    if (emailEnabled !== data.email_enabled) return true;
    if (digestEnabled !== data.digest_enabled) return true;
    if (digestInterval !== data.digest_interval_minutes) return true;
    const serverEvents = data.email_event_types ?? DEFAULT_EVENT_TYPES;
    for (const { key } of EVENT_TYPE_LABELS) {
      if ((eventTypes[key] ?? true) !== (serverEvents[key] ?? true)) return true;
    }
    return false;
  }, [data, emailEnabled, eventTypes, digestEnabled, digestInterval]);

  /* Handlers */
  const toggleEventType = useCallback((key: string) => {
    setEventTypes((prev) => ({ ...prev, [key]: !prev[key] }));
  }, []);

  const handleSave = useCallback(() => {
    if (!userId.trim()) return;
    const payload: EmailPreferencesData = {
      user_id: userId.trim(),
      email_enabled: emailEnabled,
      email_declined: !emailEnabled,
      email_event_types: eventTypes,
      digest_enabled: digestEnabled,
      digest_interval_minutes: digestInterval,
      updated_at: null,
    };
    updateMutation.mutate({
      user_id: payload.user_id,
      email_enabled: payload.email_enabled,
      email_event_types: payload.email_event_types ?? undefined,
      digest_enabled: payload.digest_enabled,
      digest_interval_minutes: payload.digest_interval_minutes,
    }, {
      onSuccess: () => setToast({ message: "Preferences saved successfully.", type: "success" }),
      onError: (err: Error) =>
        setToast({ message: err.message || "Failed to save preferences.", type: "error" }),
    });
  }, [userId, emailEnabled, eventTypes, digestEnabled, digestInterval, updateMutation]);

  const dismissToast = useCallback(() => setToast(null), []);

  /* -------------------------------------------------------------- */
  /*  Render                                                         */
  /* -------------------------------------------------------------- */

  return (
    <div className="p-8 max-w-3xl mx-auto space-y-6">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-2">
          <Mail className="h-6 w-6 text-indigo-600" />
          Email Notification Preferences
        </h1>
        <p className="mt-1 text-sm text-gray-500">
          Control which email notifications you receive and how they are delivered.
        </p>
      </div>

      {/* Toast */}
      {toast && <Toast message={toast.message} type={toast.type} onDismiss={dismissToast} />}

      {/* User email input */}
      <div className="bg-white rounded-xl border border-gray-200 p-6">
        <label className="text-sm font-medium text-gray-900">User Email</label>
        <p className="text-sm text-gray-500 mb-2">
          {authRole === "admin"
            ? "As an admin you can manage preferences for any user."
            : "Your email address for notifications."}
        </p>
        <input
          type="email"
          value={userId}
          onChange={(e) => setUserId(e.target.value)}
          placeholder="user@example.com"
          readOnly={authRole !== "admin"}
          className={`
            w-full rounded-lg border border-gray-300 px-3 py-2 text-sm text-gray-900
            placeholder:text-gray-400 focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500
            outline-none ${authRole !== "admin" ? "bg-gray-50 cursor-not-allowed" : "bg-white"}
          `}
        />
      </div>

      {/* Loading */}
      {isLoading && userId && (
        <div className="flex justify-center py-10">
          <Spinner className="h-6 w-6 text-indigo-600" />
        </div>
      )}

      {/* Error */}
      {isError && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {(error as Error)?.message ?? "Failed to load email preferences."}
        </div>
      )}

      {/* Only show form sections when we have data or no userId yet (fresh setup) */}
      {!isLoading && (
        <>
          {/* ---- Main Toggle ---- */}
          <div className="bg-white rounded-xl border border-gray-200 p-6">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-3">
                {emailEnabled ? (
                  <ToggleRight className="h-6 w-6 text-green-500" />
                ) : (
                  <ToggleLeft className="h-6 w-6 text-gray-400" />
                )}
                <div>
                  <h2 className="text-sm font-medium text-gray-900">Email Notifications</h2>
                  <p className="text-sm text-gray-500">
                    {emailEnabled
                      ? "You will receive email notifications based on your settings below."
                      : "All email notifications are currently disabled."}
                  </p>
                </div>
              </div>
              <ToggleSwitch enabled={emailEnabled} onChange={setEmailEnabled} size="lg" />
            </div>

            {!emailEnabled && (
              <div className="mt-4 rounded-lg bg-amber-50 border border-amber-200 px-4 py-3 text-sm text-amber-800 flex items-start gap-2">
                <Bell className="h-4 w-4 mt-0.5 shrink-0" />
                <span>
                  All email notifications are stopped. You will not receive any emails
                  until you re-enable this setting.
                </span>
              </div>
            )}
          </div>

          {/* ---- Per-Event-Type Toggles ---- */}
          {emailEnabled && (
            <div className="bg-white rounded-xl border border-gray-200 p-6 space-y-1">
              <h2 className="text-sm font-medium text-gray-900 mb-1">Notification Types</h2>
              <p className="text-sm text-gray-500 mb-4">
                Choose which types of notifications you want to receive.
              </p>

              <div className="divide-y divide-gray-100">
                {EVENT_TYPE_LABELS.map(({ key, label, description }) => (
                  <div key={key} className="flex items-center justify-between py-3">
                    <div>
                      <p className="text-sm font-medium text-gray-900">{label}</p>
                      <p className="text-sm text-gray-500">{description}</p>
                    </div>
                    <ToggleSwitch
                      enabled={eventTypes[key] ?? true}
                      onChange={() => toggleEventType(key)}
                    />
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* ---- Digest Mode ---- */}
          {emailEnabled && (
            <div className="bg-white rounded-xl border border-gray-200 p-6 space-y-4">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-3">
                  <Clock className="h-5 w-5 text-indigo-500" />
                  <div>
                    <h2 className="text-sm font-medium text-gray-900">Digest Mode</h2>
                    <p className="text-sm text-gray-500">
                      When enabled, non-urgent notifications are batched and sent at your chosen interval.
                    </p>
                  </div>
                </div>
                <ToggleSwitch enabled={digestEnabled} onChange={setDigestEnabled} />
              </div>

              {digestEnabled && (
                <div className="ml-8">
                  <label className="text-sm font-medium text-gray-900">Delivery Interval</label>
                  <div className="relative mt-1">
                    <select
                      value={digestInterval}
                      onChange={(e) => setDigestInterval(Number(e.target.value))}
                      className="appearance-none w-full rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900 focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500 outline-none pr-8"
                    >
                      {DIGEST_INTERVALS.map(({ value, label }) => (
                        <option key={value} value={value}>
                          {label}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* ---- Save Button ---- */}
          <div className="flex justify-end">
            <button
              type="button"
              onClick={handleSave}
              disabled={!isDirty || updateMutation.isPending || !userId.trim()}
              className="inline-flex items-center gap-2 px-4 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 disabled:opacity-50 transition-colors text-sm font-medium"
            >
              {updateMutation.isPending ? (
                <Spinner className="h-4 w-4 text-white" />
              ) : (
                <Save className="h-4 w-4" />
              )}
              {updateMutation.isPending ? "Saving..." : "Save Preferences"}
            </button>
          </div>
        </>
      )}
    </div>
  );
}
