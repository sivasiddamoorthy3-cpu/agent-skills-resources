import { useState, useEffect } from 'react';
import { Bell, X } from 'lucide-react';

const STORAGE_KEY = 'launchpad_push_prompted';

export function PushPermissionPrompt() {
  const [show, setShow] = useState(false);

  useEffect(() => {
    // Don't show if already prompted or if Notification API is unavailable
    if (typeof Notification === 'undefined') return;
    if (Notification.permission === 'granted' || Notification.permission === 'denied') return;
    if (localStorage.getItem(STORAGE_KEY)) return;

    // Small delay before showing the prompt
    const timer = setTimeout(() => setShow(true), 2000);
    return () => clearTimeout(timer);
  }, []);

  const handleEnable = async () => {
    try {
      const permission = await Notification.requestPermission();
      if (permission === 'granted') {
        // Register with backend for push notifications (service worker registration)
        if ('serviceWorker' in navigator) {
          const registration = await navigator.serviceWorker.ready;
          const subscription = await registration.pushManager?.subscribe({
            userVisibleOnly: true,
            applicationServerKey: undefined, // Would use VAPID key in production
          }).catch(() => null);

          if (subscription) {
            // In production, POST subscription to backend
            console.log('[LaunchPad] Push subscription registered');
          }
        }
      }
    } catch {
      // Permission request failed — user likely dismissed
    }
    localStorage.setItem(STORAGE_KEY, 'true');
    setShow(false);
  };

  const handleDecline = () => {
    localStorage.setItem(STORAGE_KEY, 'true');
    setShow(false);
  };

  if (!show) return null;

  return (
    <div className="fixed bottom-4 right-4 z-50 w-80 bg-white rounded-xl border border-gray-200 shadow-lg overflow-hidden animate-in slide-in-from-bottom-2">
      {/* Header */}
      <div className="flex items-center justify-between px-4 pt-4 pb-2">
        <div className="flex items-center gap-2">
          <div className="flex items-center justify-center w-8 h-8 rounded-full bg-indigo-100 text-indigo-600">
            <Bell className="w-4 h-4" />
          </div>
          <h3 className="text-sm font-semibold text-gray-900">
            Stay Updated
          </h3>
        </div>
        <button
          onClick={handleDecline}
          className="text-gray-400 hover:text-gray-600 transition-colors"
          aria-label="Dismiss"
        >
          <X className="w-4 h-4" />
        </button>
      </div>

      {/* Body */}
      <div className="px-4 pb-2">
        <p className="text-xs text-gray-500 leading-relaxed">
          Get notified when onboarding tasks complete, approvals are needed, or
          your access is provisioned.
        </p>
      </div>

      {/* Actions */}
      <div className="flex items-center gap-2 px-4 pb-4">
        <button
          onClick={handleEnable}
          className="flex-1 rounded-lg bg-indigo-600 px-3 py-2 text-xs font-semibold text-white hover:bg-indigo-500 transition-colors shadow-sm"
        >
          Enable Notifications
        </button>
        <button
          onClick={handleDecline}
          className="flex-1 rounded-lg border border-gray-300 bg-white px-3 py-2 text-xs font-medium text-gray-600 hover:bg-gray-50 transition-colors"
        >
          No thanks
        </button>
      </div>
    </div>
  );
}
