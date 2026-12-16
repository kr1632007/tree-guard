import {RefreshCw, Send, ShieldAlert} from 'lucide-react';
import {FormEvent, useCallback, useEffect, useState} from 'react';
import {StatusText} from '../../components/StatusText';
import {useRealtimeRefresh} from '../../contexts/AuthContext';
import {api, extractApiError} from '../../services/api';

interface IntegrationRow {
  key: string;
  name: string;
  status:
    | 'CONNECTED'
    | 'NOT CONFIGURED'
    | 'CONNECTION FAILED'
    | 'MODEL MISSING'
    | 'PERMISSION REQUIRED'
    | 'DISABLED'
    | string;
  details_message: string;
  last_checked_at: string | null;
  last_success_at: string | null;
  configuration_instructions: string;
}

interface HealthHistoryRow {
  id: number;
  integration_key: string;
  integration_name: string;
  status: string;
  details_message: string | null;
  checked_at: string | null;
}

interface DeliveryLogsPayload {
  email_logs: {
    id: number;
    recipient_email: string;
    subject: string;
    notification_type: string;
    status: string;
    attempts: number;
    error_message: string | null;
    created_at: string | null;
  }[];
  push_logs: {
    id: number;
    user_id: number;
    notification_type: string;
    title: string;
    status: string;
    error_message: string | null;
    created_at: string | null;
  }[];
}

export function IntegrationHealthPage() {
  const [items, setItems] = useState<IntegrationRow[]>([]);
  const [history, setHistory] = useState<HealthHistoryRow[]>([]);
  const [deliveryLogs, setDeliveryLogs] = useState<DeliveryLogsPayload>({email_logs: [], push_logs: []});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [testingKey, setTestingKey] = useState<string | null>(null);
  const [smtpTarget, setSmtpTarget] = useState('');
  const [smtpFeedback, setSmtpFeedback] = useState('');

  const loadAll = useCallback(async (runProbes = true) => {
    setLoading(true);
    setError('');
    try {
      const [intRes, histRes, logRes] = await Promise.all([
        api.get<{integrations: IntegrationRow[]}>(`/api/admin/integrations?run_checks=${runProbes}`),
        api.get<HealthHistoryRow[]>('/api/admin/integrations/history?limit=40'),
        api.get<DeliveryLogsPayload>('/api/admin/delivery-logs?limit=20'),
      ]);
      setItems(intRes.data.integrations);
      setHistory(histRes.data);
      setDeliveryLogs(logRes.data);
    } catch (err) {
      setError(extractApiError(err, 'Unable to load integration health probes.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll(true);
  }, [loadAll]);

  useRealtimeRefresh(['admin'], () => {
    loadAll(false);
  });

  const handleTestOne = async (key: string) => {
    setTestingKey(key);
    setError('');
    try {
      const res = await api.post<IntegrationRow>(`/api/admin/integrations/${key}/test`);
      setItems((prev) => prev.map((it) => (it.key === key ? res.data : it)));
      const histRes = await api.get<HealthHistoryRow[]>('/api/admin/integrations/history?limit=40');
      setHistory(histRes.data);
    } catch (err) {
      setError(extractApiError(err, `Failed to probe ${key}.`));
    } finally {
      setTestingKey(null);
    }
  };

  const handleTestAll = async () => {
    setTestingKey('ALL');
    setError('');
    try {
      const res = await api.post<{integrations: IntegrationRow[]}>('/api/admin/integrations/test-all');
      setItems(res.data.integrations);
      const histRes = await api.get<HealthHistoryRow[]>('/api/admin/integrations/history?limit=40');
      setHistory(histRes.data);
    } catch (err) {
      setError(extractApiError(err, 'Failed to run all integration probes.'));
    } finally {
      setTestingKey(null);
    }
  };

  const handleSendTestEmail = async (e: FormEvent) => {
    e.preventDefault();
    if (!smtpTarget.trim()) return;
    setSmtpFeedback('Testing SMTP delivery...');
    try {
      const res = await api.post('/api/admin/integrations/smtp_email/send-test', {
        recipient_email: smtpTarget.trim(),
      });
      if (res.data.sent) {
        setSmtpFeedback(`Test email sent cleanly in ${res.data.attempts} attempt(s).`);
      } else {
        setSmtpFeedback(`Delivery status: ${res.data.status} — ${res.data.error || 'Not configured'}`);
      }
      const logRes = await api.get<DeliveryLogsPayload>('/api/admin/delivery-logs?limit=20');
      setDeliveryLogs(logRes.data);
    } catch (err) {
      setSmtpFeedback(extractApiError(err, 'Failed to dispatch SMTP test email.'));
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <p className="font-mono text-xs font-semibold uppercase tracking-wider text-[#047857]">
            System Infrastructure Probes
          </p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-[#112217]">
            External Integration Health &amp; Diagnostics
          </h1>
          <p className="mt-1 text-sm text-[#465B4C]">
            Live server-side probe results for AI, Satellite, Messaging, Storage, and Database services. Credentials remain strictly server-side.
          </p>
        </div>
        <button
          type="button"
          onClick={handleTestAll}
          disabled={testingKey !== null}
          className="tg-btn-primary"
        >
          <RefreshCw className="h-4 w-4" />
          {testingKey === 'ALL' ? 'Running Probes...' : 'Test All Integrations'}
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          {error}
        </div>
      )}

      {loading && items.length === 0 ? (
        <div className="tg-surface-card p-8 text-center text-sm text-[#465B4C]">
          Running live integration health probes...
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
          {items.map((item) => (
            <div key={item.key} className="tg-surface-card flex flex-col justify-between space-y-4 p-5">
              <div className="space-y-2.5">
                <div className="flex items-start justify-between gap-2">
                  <h2 className="text-base font-semibold text-[#112217]">{item.name}</h2>
                  <StatusText status={item.status} />
                </div>
                <p className="text-xs leading-relaxed text-[#465B4C]">{item.details_message}</p>
                <div className="space-y-0.5 border-t border-[#D9E2D9] pt-2 font-mono text-[11px] text-[#465B4C]">
                  <p>Last check: {item.last_checked_at ? new Date(item.last_checked_at).toLocaleString() : 'Never'}</p>
                  <p>Last connected: {item.last_success_at ? new Date(item.last_success_at).toLocaleString() : 'None recorded'}</p>
                </div>
                <p className="rounded-lg bg-[#F5F7F4] p-2.5 text-[11px] text-[#465B4C]">
                  <strong className="text-[#112217]">Setup:</strong> {item.configuration_instructions}
                </p>
              </div>

              <button
                type="button"
                onClick={() => handleTestOne(item.key)}
                disabled={testingKey !== null}
                className="tg-btn-secondary w-full py-2 text-xs text-[#14532D]"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                {testingKey === item.key ? 'Probing...' : 'Test Connection'}
              </button>
            </div>
          ))}
        </div>
      )}

      {/* SMTP Test Email Sender */}
      <form onSubmit={handleSendTestEmail} className="tg-surface-card space-y-3 p-5">
        <div className="flex items-center gap-2">
          <Send className="h-4 w-4 text-[#14532D]" />
          <h2 className="text-sm font-semibold text-[#112217]">Send Live SMTP Verification Email</h2>
        </div>
        <div className="flex flex-col gap-3 sm:flex-row">
          <input
            type="email"
            required
            value={smtpTarget}
            onChange={(e) => setSmtpTarget(e.target.value)}
            placeholder="recipient@example.com"
            className="tg-input flex-1"
          />
          <button type="submit" className="tg-btn-primary">
            Send Test Email
          </button>
        </div>
        {smtpFeedback && <p className="font-mono text-xs text-[#465B4C]">{smtpFeedback}</p>}
      </form>

      {/* Delivery Logs + Health History */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="tg-surface-card overflow-hidden">
          <div className="border-b border-[#D9E2D9] bg-[#F5F7F4] px-5 py-3">
            <h2 className="text-sm font-semibold text-[#112217]">Integration Health Check History</h2>
          </div>
          <div className="max-h-80 divide-y divide-[#D9E2D9] overflow-y-auto text-xs">
            {history.length === 0 ? (
              <div className="p-6 text-center text-[#465B4C]">No probe history logged yet.</div>
            ) : (
              history.map((h) => (
                <div key={h.id} className="flex items-start justify-between gap-3 px-5 py-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-semibold text-[#112217]">{h.integration_name}</span>
                      <StatusText status={h.status} />
                    </div>
                    <p className="mt-1 text-[#465B4C]">{h.details_message}</p>
                  </div>
                  <span className="shrink-0 font-mono text-[11px] text-[#465B4C]">
                    {h.checked_at ? new Date(h.checked_at).toLocaleTimeString() : ''}
                  </span>
                </div>
              ))
            )}
          </div>
        </div>

        <div className="tg-surface-card overflow-hidden">
          <div className="flex items-center gap-2 border-b border-[#D9E2D9] bg-[#F5F7F4] px-5 py-3">
            <ShieldAlert className="h-4 w-4 text-[#14532D]" />
            <h2 className="text-sm font-semibold text-[#112217]">Recent Email &amp; Push Delivery Logs</h2>
          </div>
          <div className="max-h-80 divide-y divide-[#D9E2D9] overflow-y-auto text-xs">
            {deliveryLogs.email_logs.length === 0 && deliveryLogs.push_logs.length === 0 ? (
              <div className="p-6 text-center text-[#465B4C]">No email or push delivery events logged yet.</div>
            ) : (
              <>
                {deliveryLogs.email_logs.map((e) => (
                  <div key={`em-${e.id}`} className="flex items-start justify-between gap-3 px-5 py-3">
                    <div>
                      <p className="font-semibold text-[#112217]">
                        EMAIL · {e.recipient_email} <span className="font-mono text-[#14532D]">({e.status})</span>
                      </p>
                      <p className="text-[#465B4C]">
                        {e.subject} {e.error_message ? `— ${e.error_message}` : ''}
                      </p>
                    </div>
                    <span className="shrink-0 font-mono text-[11px] text-[#465B4C]">
                      {e.created_at ? new Date(e.created_at).toLocaleTimeString() : ''}
                    </span>
                  </div>
                ))}
                {deliveryLogs.push_logs.map((p) => (
                  <div key={`ps-${p.id}`} className="flex items-start justify-between gap-3 px-5 py-3">
                    <div>
                      <p className="font-semibold text-[#112217]">
                        FCM PUSH · User #{p.user_id} <span className="font-mono text-[#14532D]">({p.status})</span>
                      </p>
                      <p className="text-[#465B4C]">
                        {p.title} {p.error_message ? `— ${p.error_message}` : ''}
                      </p>
                    </div>
                    <span className="shrink-0 font-mono text-[11px] text-[#465B4C]">
                      {p.created_at ? new Date(p.created_at).toLocaleTimeString() : ''}
                    </span>
                  </div>
                ))}
              </>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
