import type { OnboardingEvent, WsServerMessage } from '@/types';

type EventCallback = (event: OnboardingEvent) => void;
type StatusCallback = (status: 'connected' | 'reconnecting' | 'disconnected' | 'polling_fallback') => void;
type MissedEventsCallback = (count: number) => void;

const BACKOFF_SCHEDULE = [1000, 2000, 4000, 8000, 16000, 30000];
const HEARTBEAT_INTERVAL = 30000;
const JITTER_MS = 500;

export class RealtimeWebSocket {
  private ws: WebSocket | null = null;
  private token: string;
  private lastSeq = 0;
  connectionId = '';
  private reconnectAttempt = 0;
  private consecutiveFailures = 0;
  private heartbeatTimer: ReturnType<typeof setInterval> | null = null;
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  private subscriptions = new Set<string>();
  private onEvent: EventCallback;
  private onStatus: StatusCallback;
  private onMissedEvents: MissedEventsCallback;
  private closed = false;

  constructor(
    token: string,
    onEvent: EventCallback,
    onStatus: StatusCallback,
    onMissedEvents: MissedEventsCallback,
  ) {
    this.token = token;
    this.onEvent = onEvent;
    this.onStatus = onStatus;
    this.onMissedEvents = onMissedEvents;
  }

  connect(): void {
    if (this.closed) return;

    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const url = `${protocol}//${window.location.host}/ws?token=${encodeURIComponent(this.token)}&last_seq=${this.lastSeq}`;

    this.ws = new WebSocket(url);
    this.onStatus('reconnecting');

    this.ws.onopen = () => {
      this.reconnectAttempt = 0;
      this.consecutiveFailures = 0;
      this.startHeartbeat();
    };

    this.ws.onmessage = (ev) => {
      try {
        const msg: WsServerMessage = JSON.parse(ev.data);
        this.handleMessage(msg);
      } catch {
        // ignore malformed messages
      }
    };

    this.ws.onclose = (ev) => {
      this.stopHeartbeat();
      if (this.closed) return;

      if (ev.code === 4003) {
        // Forbidden — do not reconnect
        this.onStatus('disconnected');
        return;
      }

      this.consecutiveFailures++;
      if (this.consecutiveFailures >= 5) {
        this.onStatus('polling_fallback');
        return;
      }

      this.scheduleReconnect();
    };

    this.ws.onerror = () => {
      // onclose will fire after this
    };
  }

  private handleMessage(msg: WsServerMessage): void {
    switch (msg.type) {
      case 'connected':
        this.connectionId = msg.connection_id;
        this.onStatus('connected');
        if (msg.missed_events > 0) {
          this.onMissedEvents(msg.missed_events);
        }
        // Re-subscribe to all previous topics
        for (const topic of this.subscriptions) {
          this.sendSubscribe(topic);
        }
        break;

      case 'event':
        if (msg.event.seq > this.lastSeq) {
          this.lastSeq = msg.event.seq;
        }
        this.onEvent(msg.event);
        break;

      case 'event_batch':
        for (const event of msg.events) {
          if (event.seq > this.lastSeq) {
            this.lastSeq = event.seq;
          }
          this.onEvent(event);
        }
        break;

      case 'subscribed':
      case 'unsubscribed':
      case 'heartbeat_ack':
        // Acknowledgments — no action needed
        break;

      case 'error':
        console.warn('[RealtimeWS] Server error:', msg.code, msg.message);
        break;
    }
  }

  subscribe(topic: string): void {
    this.subscriptions.add(topic);
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.sendSubscribe(topic);
    }
  }

  unsubscribe(topic: string): void {
    this.subscriptions.delete(topic);
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify({
        type: 'unsubscribe',
        topic,
        request_id: crypto.randomUUID(),
      }));
    }
  }

  private sendSubscribe(topic: string): void {
    this.ws?.send(JSON.stringify({
      type: 'subscribe',
      topic,
      request_id: crypto.randomUUID(),
    }));
  }

  private startHeartbeat(): void {
    this.stopHeartbeat();
    this.heartbeatTimer = setInterval(() => {
      if (this.ws?.readyState === WebSocket.OPEN) {
        this.ws.send(JSON.stringify({
          type: 'heartbeat',
          tab_focused: document.visibilityState === 'visible',
          timestamp: new Date().toISOString(),
        }));
      }
    }, HEARTBEAT_INTERVAL);
  }

  private stopHeartbeat(): void {
    if (this.heartbeatTimer) {
      clearInterval(this.heartbeatTimer);
      this.heartbeatTimer = null;
    }
  }

  private scheduleReconnect(): void {
    this.onStatus('reconnecting');
    const baseDelay = BACKOFF_SCHEDULE[Math.min(this.reconnectAttempt, BACKOFF_SCHEDULE.length - 1)];
    const jitter = Math.random() * JITTER_MS * 2 - JITTER_MS;
    const delay = Math.max(0, baseDelay + jitter);
    this.reconnectAttempt++;

    this.reconnectTimer = setTimeout(() => {
      this.connect();
    }, delay);
  }

  updateToken(token: string): void {
    this.token = token;
  }

  getLastSeq(): number {
    return this.lastSeq;
  }

  close(): void {
    this.closed = true;
    this.stopHeartbeat();
    if (this.reconnectTimer) {
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
    if (this.ws) {
      this.ws.close(1000);
      this.ws = null;
    }
  }
}
