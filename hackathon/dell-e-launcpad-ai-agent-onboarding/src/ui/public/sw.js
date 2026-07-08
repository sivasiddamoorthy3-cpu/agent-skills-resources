/**
 * Service Worker for Push Notifications (T046).
 *
 * Handles incoming push events and notification clicks.
 * Registered by the PushPermissionPrompt component.
 */

/* eslint-disable no-restricted-globals */

self.addEventListener('push', (event) => {
  if (!event.data) return;

  let data;
  try {
    data = event.data.json();
  } catch {
    data = { title: 'LaunchPad Update', body: event.data.text() };
  }

  const title = data.title || 'LaunchPad Onboarding';
  const options = {
    body: data.body || 'You have a new onboarding update.',
    icon: '/favicon.svg',
    badge: '/favicon.svg',
    tag: data.tag || 'launchpad-notification',
    data: data.data || {},
    requireInteraction: false,
    actions: [
      { action: 'view', title: 'View' },
      { action: 'dismiss', title: 'Dismiss' },
    ],
  };

  event.waitUntil(self.registration.showNotification(title, options));
});

self.addEventListener('notificationclick', (event) => {
  event.notification.close();

  const url = event.notification.data?.url || '/';
  const action = event.action;

  if (action === 'dismiss') return;

  event.waitUntil(
    self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then((clientList) => {
      // Focus existing window if available
      for (const client of clientList) {
        if (client.url.includes(url) && 'focus' in client) {
          return client.focus();
        }
      }
      // Open new window
      if (self.clients.openWindow) {
        return self.clients.openWindow(url);
      }
    })
  );
});

self.addEventListener('pushsubscriptionchange', (event) => {
  // Re-subscribe when the browser rotates the subscription
  event.waitUntil(
    self.registration.pushManager
      .subscribe(event.oldSubscription?.options || { userVisibleOnly: true })
      .then((subscription) => {
        // Notify the server about the new subscription
        return fetch('/api/realtime/push/subscribe', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            endpoint: subscription.endpoint,
            keys: {
              p256dh: btoa(
                String.fromCharCode(...new Uint8Array(subscription.getKey('p256dh')))
              ),
              auth: btoa(
                String.fromCharCode(...new Uint8Array(subscription.getKey('auth')))
              ),
            },
          }),
        });
      })
  );
});
