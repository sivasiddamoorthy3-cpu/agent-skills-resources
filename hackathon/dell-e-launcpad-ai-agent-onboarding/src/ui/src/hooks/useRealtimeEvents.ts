import { useCallback, useEffect, useRef, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { useAuthStore } from '@/stores';
import { RealtimeWebSocket } from '@/lib/websocket';
import type { OnboardingEvent, ConnectionStatusType } from '@/types';

interface UseRealtimeEventsOptions {
  topics?: string[];
  enabled?: boolean;
}

interface UseRealtimeEventsReturn {
  connectionStatus: ConnectionStatusType;
  lastEvent: OnboardingEvent | null;
  missedEventCount: number;
  subscribe: (topic: string) => void;
  unsubscribe: (topic: string) => void;
}

export function useRealtimeEvents(
  options: UseRealtimeEventsOptions = {},
): UseRealtimeEventsReturn {
  const { topics = [], enabled = true } = options;
  const queryClient = useQueryClient();
  const { email } = useAuthStore();
  const wsRef = useRef<RealtimeWebSocket | null>(null);
  const [connectionStatus, setConnectionStatus] = useState<ConnectionStatusType>('disconnected');
  const [lastEvent, setLastEvent] = useState<OnboardingEvent | null>(null);
  const [missedEventCount, setMissedEventCount] = useState(0);

  const handleEvent = useCallback(
    (event: OnboardingEvent) => {
      setLastEvent(event);
      // Invalidate relevant React Query caches based on event type
      switch (event.event_type) {
        case 'state_change':
          queryClient.invalidateQueries({ queryKey: ['session'] });
          break;
        case 'task_completed':
        case 'task_failed':
          queryClient.invalidateQueries({ queryKey: ['session'] });
          queryClient.invalidateQueries({ queryKey: ['checklist'] });
          break;
        case 'checklist_update':
          queryClient.invalidateQueries({ queryKey: ['checklist'] });
          break;
        case 'approval_request':
        case 'approval_decision':
          queryClient.invalidateQueries({ queryKey: ['approvals'] });
          break;
        case 'health_change':
          queryClient.invalidateQueries({ queryKey: ['health'] });
          break;
        case 'audit_entry':
          queryClient.invalidateQueries({ queryKey: ['audit'] });
          break;
      }
    },
    [queryClient],
  );

  useEffect(() => {
    if (!enabled || !email) return;

    // Use email as a simple token for now (real JWT would come from auth system)
    const token = email;
    const ws = new RealtimeWebSocket(
      token,
      handleEvent,
      setConnectionStatus,
      setMissedEventCount,
    );

    wsRef.current = ws;
    ws.connect();

    // Subscribe to initial topics
    for (const topic of topics) {
      ws.subscribe(topic);
    }

    return () => {
      ws.close();
      wsRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [enabled, email]);

  // Update subscriptions when topics change
  useEffect(() => {
    const ws = wsRef.current;
    if (!ws) return;
    for (const topic of topics) {
      ws.subscribe(topic);
    }
  }, [topics]);

  const subscribe = useCallback((topic: string) => {
    wsRef.current?.subscribe(topic);
  }, []);

  const unsubscribe = useCallback((topic: string) => {
    wsRef.current?.unsubscribe(topic);
  }, []);

  return {
    connectionStatus,
    lastEvent,
    missedEventCount,
    subscribe,
    unsubscribe,
  };
}
