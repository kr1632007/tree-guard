import {FirebaseApp, getApps, initializeApp} from 'firebase/app';
import {getMessaging, getToken, isSupported, MessagePayload, onMessage} from 'firebase/messaging';
import {api} from './api';

export interface FirebaseWebConfig {
  apiKey: string;
  authDomain: string;
  projectId: string;
  messagingSenderId: string;
  appId: string;
  vapidKey: string;
}

export function getFirebaseWebConfig(): FirebaseWebConfig {
  return {
    apiKey: (import.meta.env.VITE_FIREBASE_API_KEY || '').trim(),
    authDomain: (import.meta.env.VITE_FIREBASE_AUTH_DOMAIN || '').trim(),
    projectId: (import.meta.env.VITE_FIREBASE_PROJECT_ID || '').trim(),
    messagingSenderId: (import.meta.env.VITE_FIREBASE_MESSAGING_SENDER_ID || '').trim(),
    appId: (import.meta.env.VITE_FIREBASE_APP_ID || '').trim(),
    vapidKey: (import.meta.env.VITE_FIREBASE_VAPID_KEY || '').trim(),
  };
}

export function isWebPushConfigured(): boolean {
  const cfg = getFirebaseWebConfig();
  return Boolean(cfg.apiKey && cfg.projectId && cfg.messagingSenderId && cfg.appId && cfg.vapidKey);
}

let cachedApp: FirebaseApp | null = null;

function ensureFirebaseApp(): FirebaseApp {
  if (cachedApp) return cachedApp;
  const existing = getApps();
  if (existing.length > 0) {
    cachedApp = existing[0];
    return cachedApp;
  }
  const cfg = getFirebaseWebConfig();
  cachedApp = initializeApp({
    apiKey: cfg.apiKey,
    authDomain: cfg.authDomain || `${cfg.projectId}.firebaseapp.com`,
    projectId: cfg.projectId,
    messagingSenderId: cfg.messagingSenderId,
    appId: cfg.appId,
  });
  return cachedApp;
}

export async function enableBrowserPushNotifications(deviceLabel?: string): Promise<{
  ok: boolean;
  message: string;
}> {
  if (!isWebPushConfigured()) {
    return {
      ok: false,
      message:
        'Frontend Firebase Web Push configuration (VITE_FIREBASE_* and VITE_FIREBASE_VAPID_KEY) is not configured.',
    };
  }
  if (typeof window === 'undefined' || !('Notification' in window) || !('serviceWorker' in navigator)) {
    return {ok: false, message: 'This browser does not support Web Push Notifications.'};
  }
  const supported = await isSupported();
  if (!supported) {
    return {ok: false, message: 'Firebase Messaging is unsupported in this browser context.'};
  }

  // Only request permission after explicit user click
  const permission = await Notification.requestPermission();
  if (permission !== 'granted') {
    return {
      ok: false,
      message: 'Browser notification permission was denied or dismissed.',
    };
  }

  const cfg = getFirebaseWebConfig();
  const swParams = new URLSearchParams({
    apiKey: cfg.apiKey,
    authDomain: cfg.authDomain || `${cfg.projectId}.firebaseapp.com`,
    projectId: cfg.projectId,
    messagingSenderId: cfg.messagingSenderId,
    appId: cfg.appId,
  });
  const swReg = await navigator.serviceWorker.register(
    `/firebase-messaging-sw.js?${swParams.toString()}`,
    {scope: '/firebase-cloud-messaging-push-scope'}
  );

  const app = ensureFirebaseApp();
  const messaging = getMessaging(app);
  const fcmToken = await getToken(messaging, {
    vapidKey: cfg.vapidKey,
    serviceWorkerRegistration: swReg,
  });

  if (!fcmToken) {
    return {ok: false, message: 'Browser did not return an FCM registration token.'};
  }

  await api.post('/api/push/register-token', {
    token: fcmToken,
    platform: 'WEB',
    device_label: deviceLabel || navigator.userAgent.slice(0, 120),
  });

  return {ok: true, message: 'Push notifications enabled and device registered with TREE GUARD.'};
}

export async function listenForegroundPush(
  handler: (payload: MessagePayload) => void
): Promise<(() => void) | null> {
  if (!isWebPushConfigured()) return null;
  try {
    const supported = await isSupported();
    if (!supported) return null;
    const app = ensureFirebaseApp();
    const messaging = getMessaging(app);
    return onMessage(messaging, handler);
  } catch {
    return null;
  }
}
