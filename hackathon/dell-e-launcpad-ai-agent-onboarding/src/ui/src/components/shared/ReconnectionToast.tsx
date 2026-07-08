import { useEffect, useState } from 'react';

interface ReconnectionToastProps {
  count: number;
  onDismiss: () => void;
}

export function ReconnectionToast({ count, onDismiss }: ReconnectionToastProps) {
  const [visible, setVisible] = useState(true);

  useEffect(() => {
    const timer = setTimeout(() => {
      setVisible(false);
      setTimeout(onDismiss, 300); // wait for fade-out animation
    }, 5000);
    return () => clearTimeout(timer);
  }, [onDismiss]);

  if (count <= 0) return null;

  return (
    <div
      role="alert"
      aria-live="polite"
      className={`fixed top-4 right-4 z-50 bg-blue-600 text-white px-4 py-3 rounded-lg shadow-lg transition-all duration-300 ${
        visible ? 'opacity-100 translate-y-0' : 'opacity-0 -translate-y-2'
      }`}
    >
      <p className="text-sm font-medium">
        {count} update{count !== 1 ? 's' : ''} while you were offline
      </p>
    </div>
  );
}
