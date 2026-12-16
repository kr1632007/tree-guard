import {Bell, BellRing, CheckCheck, Send, Trash2} from 'lucide-react';
import {useCallback, useEffect, useState} from 'react';
import {StatusText} from '../../components/StatusText';
import {useAuth} from '../../contexts/AuthContext';
import {api} from '../../services/api';
import {
  enableBrowserPushNotifications,
  isWebPushConfigured,
  listenForegroundPush,
} from '../../services/firebasePush';

interface PushDevice {
  id: number;
  platform: string;
  device_label: string | null;
  token_preview: string;
  last_used_at: string | null;
}

export function NotificationsPanel() {
  const {
    notifications,
    unreadCount,
    wsStatus,
    refreshNotifications,
    markNotificationRead,
    markAllNotificationsRead,
  } = useAuth();
  const [devices, setDevices] = useState<PushDevice[]>([]);
  const [backendPushStatus, setBackendPushStatus] = useState<{status: string; message: string} | null>(null);
  const [pushFeedback, setPushFeedback] = useState('');
  const [enablingPush, setEnablingPush] = useState(false);

  const webPushReady = isWebPushConfigured();

  const loadPushInfo = useCallback(async () => {
    try {
      const [stRes, devRes] = await Promise.all([
        api.get('/api/push/status'),
        api.get<PushDevice[]>('/api/push/devices'),
      ]);
      setBackendPushStatus(stRes.data);
      setDevices(devRes.data);
    } catch {
      // ignore offline probe error
    }
  }, []);

  useEffect(() => {
    loadPushInfo();
    let unsub: (() => void) | null = null;
    listenForegroundPush(() => {
      refreshNotifications().catch(() => {});
    }).then((fn) => {
      unsub = fn;
    });
    return () => {
      if (unsub) unsub();
    };
  }, [loadPushInfo, refreshNotifications]);

  const handleEnablePush = async () => {
    setEnablingPush(true);
    setPushFeedback('');
    try {
      const res = await enableBrowserPushNotifications();
      setPushFeedback(res.message);
      if (res.ok) await loadPushInfo();
    } catch {
      setPushFeedback('Failed to enable browser push notifications.');
    } finally {
      setEnablingPush(false);
    }
  };

  const handleRemoveDevice = async (id: number) => {
    await api.delete(`/api/push/unregister-token/${id}`);
    await loadPushInfo();
  };

  const handleTestPush = async () => {
    const res = await api.post('/api/push/test', {
      title: 'TREE GUARD Push Test',
      message: 'Verification alert from TREE GUARD notification service.',
    });
    setPushFeedback(
      `Push test status: ${res.data.status} — ${res.data.message || `Sent to ${res.data.sent_count} device(s)`}`
    );
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <p className="font-mono text-xs font-semibold uppercase tracking-wider text-[#047857]">
            Real-Time Citizen &amp; Officer Dispatch
          </p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-[#112217]">Notifications</h1>
          <p className="mt-1 text-sm text-[#465B4C]">
            Persistent workflow notifications delivered instantaneously over WebSocket and optional Firebase Cloud Messaging.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <StatusText status={wsStatus === 'connected' ? 'CONNECTED' : 'PENDING_REMOVAL'} />
          {unreadCount > 0 && (
            <button type="button" onClick={() => markAllNotificationsRead()} className="tg-btn-secondary text-xs text-[#14532D]">
              <CheckCheck className="h-3.5 w-3.5" />
              Mark All Read ({unreadCount})
            </button>
          )}
        </div>
      </div>

      {/* Firebase Cloud Messaging Push Opt-in Card */}
      <div className="tg-surface-card space-y-3 p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="space-y-1">
            <p className="inline-flex items-center gap-2 text-sm font-semibold text-[#112217]">
              <BellRing className="h-4 w-4 text-[#14532D]" />
              Browser Push Notifications (Firebase FCM)
            </p>
            <p className="text-xs text-[#465B4C]">
              Frontend Config: <strong className="font-mono text-[#112217]">{webPushReady ? 'CONFIGURED' : 'NOT CONFIGURED'}</strong>
              {' · '}
              Backend FCM: <strong className="font-mono text-[#112217]">{backendPushStatus?.status || 'CHECKING...'}</strong>
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button type="button" onClick={handleEnablePush} disabled={enablingPush} className="tg-btn-primary text-xs">
              {enablingPush ? 'Requesting Permission...' : 'Enable Push Notifications'}
            </button>
            {devices.length > 0 && (
              <button type="button" onClick={handleTestPush} className="tg-btn-secondary text-xs text-[#14532D]">
                <Send className="h-3.5 w-3.5" />
                Test Push
              </button>
            )}
          </div>
        </div>

        {pushFeedback && <p className="font-mono text-xs text-[#465B4C]">{pushFeedback}</p>}

        {devices.length > 0 && (
          <div className="space-y-2 border-t border-[#D9E2D9] pt-3">
            <p className="text-xs font-medium text-[#465B4C]">Registered Push Devices ({devices.length})</p>
            {devices.map((d) => (
              <div key={d.id} className="flex items-center justify-between rounded-lg bg-[#F5F7F4] px-3 py-2 text-xs">
                <div>
                  <span className="font-semibold text-[#112217]">{d.platform}</span>
                  <span className="mx-2 text-[#465B4C]">·</span>
                  <span className="font-mono text-[#465B4C]">{d.token_preview}</span>
                  {d.device_label && <span className="ml-2 text-[#465B4C]">({d.device_label.slice(0, 48)})</span>}
                </div>
                <button
                  type="button"
                  onClick={() => handleRemoveDevice(d.id)}
                  className="inline-flex items-center gap-1 font-medium text-red-700 hover:underline"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                  Remove
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="tg-surface-card divide-y divide-[#D9E2D9] overflow-hidden">
        {notifications.length === 0 ? (
          <div className="p-10 text-center text-sm text-[#465B4C]">
            <Bell className="mx-auto mb-2 h-6 w-6 text-[#14532D]/40" />
            No notifications recorded yet. Real-time updates appear here automatically when applications progress.
          </div>
        ) : (
          notifications.map((n) => (
            <div
              key={n.id}
              className={`flex items-start justify-between gap-4 px-5 py-4 ${n.is_read ? 'bg-white' : 'bg-[#F5F7F4]'}`}
            >
              <div className="space-y-1">
                <p className="text-sm font-semibold text-[#112217]">{n.title}</p>
                <p className="text-sm text-[#465B4C]">{n.message}</p>
                <p className="font-mono text-xs text-[#465B4C]">
                  {n.notification_type} · {n.created_at ? new Date(n.created_at).toLocaleString() : 'Just now'}
                </p>
              </div>
              {!n.is_read && (
                <button
                  type="button"
                  onClick={() => markNotificationRead(n.id)}
                  className="tg-btn-secondary shrink-0 px-2.5 py-1 text-xs text-[#14532D]"
                >
                  Mark Read
                </button>
              )}
            </div>
          ))
        )}
      </div>
    </div>
  );
}
