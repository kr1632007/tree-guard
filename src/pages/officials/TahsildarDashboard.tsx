import {ClipboardCheck, Search, ShieldCheck, Trees, X} from 'lucide-react';
import {FormEvent, useCallback, useEffect, useMemo, useState} from 'react';
import {StatusText} from '../../components/StatusText';
import {useRealtimeRefresh} from '../../contexts/AuthContext';
import {api, extractApiError} from '../../services/api';

interface AppDetail {
  id: number;
  application_code: string;
  status: string;
  current_stage: string;
  competent_authority_role: string;
  plantation_ratio?: number;
  total_trees: number;
  land_detail?: {taluk: string; village: string; survey_number: string; land_classification: string; ownership_details: string};
  trees: {species: string; count: number}[];
  workflow_history: {id: number; stage: string; action: string; actor_role: string; remarks: string}[];
}

export function TahsildarDashboard() {
  const [apps, setApps] = useState<AppDetail[]>([]);
  const [tab, setTab] = useState<'DELEGATED' | 'ESCALATED' | 'ALL'>('DELEGATED');
  const [search, setSearch] = useState('');
  const [selected, setSelected] = useState<AppDetail | null>(null);
  const [action, setAction] = useState<'FORWARD' | 'RETURN_CLARIFICATION' | 'APPROVE' | 'REJECT'>('FORWARD');
  const [remarks, setRemarks] = useState('');
  const [permittedCount, setPermittedCount] = useState('1');
  const [conditions, setConditions] = useState('Comply with Tamil Nadu Timber rules and compensatory sapling conditions.');
  const [msg, setMsg] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);

  const loadQueue = useCallback(async () => {
    setError('');
    try {
      const res = await api.get<AppDetail[]>('/api/applications');
      setApps(res.data);
    } catch (err) {
      setError(extractApiError(err, 'Unable to load Tahsildar revenue queue.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadQueue();
  }, [loadQueue]);

  useRealtimeRefresh(['application'], () => {
    void loadQueue();
  });

  const queue = useMemo(
    () => apps.filter((a) => a.current_stage === 'TAHSILDAR_REVIEW' && a.status === 'UNDER_REVIEW'),
    [apps]
  );
  const delegatedQueue = useMemo(() => queue.filter((q) => q.competent_authority_role === 'TAHSILDAR'), [queue]);
  const escalatedQueue = useMemo(() => queue.filter((q) => q.competent_authority_role !== 'TAHSILDAR'), [queue]);

  const visibleRows = useMemo(() => {
    const base = tab === 'DELEGATED' ? (delegatedQueue.length > 0 ? delegatedQueue : queue) : tab === 'ESCALATED' ? escalatedQueue : apps;
    if (!search.trim()) return base;
    const q = search.toLowerCase();
    return base.filter((a) =>
      `${a.application_code} ${a.land_detail?.taluk || ''} ${a.land_detail?.village || ''}`.toLowerCase().includes(q)
    );
  }, [tab, delegatedQueue, escalatedQueue, queue, apps, search]);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!selected) return;
    setSubmitting(true);
    setError('');
    try {
      await api.post(`/api/applications/${selected.id}/workflow`, {
        action,
        remarks,
        permitted_tree_count: action === 'APPROVE' ? Number(permittedCount) : undefined,
        conditions: action === 'APPROVE' ? conditions : undefined,
      });
      setMsg(`Tahsildar action '${action}' recorded for ${selected.application_code}.`);
      setSelected(null);
      setRemarks('');
      await loadQueue();
    } catch (err) {
      setError(extractApiError(err, 'Unable to record Tahsildar action.'));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold text-[#112217]">
          Tahsildar Revenue Scrutiny &amp; Delegated Authority Desk
        </h1>
        <p className="text-sm text-[#465B4C]">
          Examine VAO survey reports and revenue land classification. Issue delegated decisions on eligible non-scheduled
          cases or escalate to Forest Inspection.
        </p>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-800">{error}</div>
      )}
      {msg && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs text-emerald-900">
          {msg}
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="tg-surface-card p-4">
          <div className="flex items-center justify-between">
            <p className="text-xs font-medium text-[#465B4C]">Pending Tahsildar Action</p>
            <ClipboardCheck className="h-4 w-4 text-[#8DA692]" />
          </div>
          <p className="mt-1.5 font-mono text-2xl font-bold text-[#14532D] tabular-nums">
            {loading ? '—' : queue.length}
          </p>
        </div>
        <div className="tg-surface-card p-4">
          <div className="flex items-center justify-between">
            <p className="text-xs font-medium text-[#465B4C]">Delegated Decisions Ready</p>
            <ShieldCheck className="h-4 w-4 text-[#8DA692]" />
          </div>
          <p className="mt-1.5 font-mono text-2xl font-bold text-emerald-700 tabular-nums">
            {loading ? '—' : delegatedQueue.length}
          </p>
        </div>
        <div className="tg-surface-card p-4">
          <div className="flex items-center justify-between">
            <p className="text-xs font-medium text-[#465B4C]">Escalated / Sub-Collector Cases</p>
            <Trees className="h-4 w-4 text-[#8DA692]" />
          </div>
          <p className="mt-1.5 font-mono text-2xl font-bold text-[#112217] tabular-nums">
            {loading ? '—' : escalatedQueue.length}
          </p>
        </div>
      </div>

      <div className="tg-surface-card p-3.5 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setTab('DELEGATED')}
            className={`rounded-md px-3 py-1.5 text-xs font-semibold ${
              tab === 'DELEGATED' ? 'bg-[#14532D] text-white' : 'bg-[#F5F7F4] text-[#374B3C]'
            }`}
          >
            Delegated / Active Queue ({queue.length})
          </button>
          <button
            type="button"
            onClick={() => setTab('ESCALATED')}
            className={`rounded-md px-3 py-1.5 text-xs font-semibold ${
              tab === 'ESCALATED' ? 'bg-[#14532D] text-white' : 'bg-[#F5F7F4] text-[#374B3C]'
            }`}
          >
            Escalation Scrutiny ({escalatedQueue.length})
          </button>
          <button
            type="button"
            onClick={() => setTab('ALL')}
            className={`rounded-md px-3 py-1.5 text-xs font-semibold ${
              tab === 'ALL' ? 'bg-[#14532D] text-white' : 'bg-[#F5F7F4] text-[#374B3C]'
            }`}
          >
            All Taluk Files ({apps.length})
          </button>
        </div>
        <div className="relative min-w-[200px]">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#465B4C]" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filter ID or village..."
            className="tg-input pl-8 text-xs"
          />
        </div>
      </div>

      <div className="tg-surface-card overflow-x-auto">
        <table className="w-full text-left text-xs sm:text-sm">
          <thead className="border-b border-[#D9E2D9] bg-[#F5F7F4] text-xs font-semibold text-[#465B4C]">
            <tr>
              <th className="px-4 py-3">Application ID</th>
              <th className="px-4 py-3">Taluk / Village</th>
              <th className="px-4 py-3">Classification</th>
              <th className="px-4 py-3">Authority Route</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3 text-right">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#EEF3EE]">
            {loading ? (
              <tr>
                <td colSpan={6} className="px-4 py-8 text-center text-[#465B4C]">
                  Loading Tahsildar queue...
                </td>
              </tr>
            ) : visibleRows.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-4 py-10 text-center text-[#465B4C]">
                  No applications matching this Taluk queue filter.
                </td>
              </tr>
            ) : (
              visibleRows.map((a) => (
                <tr key={a.id} className="hover:bg-[#F5F7F4]/70 transition-colors">
                  <td className="px-4 py-3 font-mono font-semibold text-[#14532D]">{a.application_code}</td>
                  <td className="px-4 py-3">{a.land_detail?.taluk} · {a.land_detail?.village}</td>
                  <td className="px-4 py-3">{a.land_detail?.land_classification}</td>
                  <td className="px-4 py-3 text-xs font-mono">{a.competent_authority_role}</td>
                  <td className="px-4 py-3"><StatusText status={a.status} /></td>
                  <td className="px-4 py-3 text-right">
                    <button
                      type="button"
                      onClick={() => {
                        setSelected(a);
                        setAction(a.competent_authority_role === 'TAHSILDAR' ? 'APPROVE' : 'FORWARD');
                        setPermittedCount(String(a.total_trees));
                      }}
                      className="rounded-md bg-[#14532D] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#0F3F22]"
                    >
                      Review
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {selected && (
        <form onSubmit={handleSubmit} className="tg-surface-card p-6 space-y-4">
          <div className="flex items-center justify-between border-b border-[#D9E2D9] pb-3">
            <div>
              <h2 className="font-mono text-lg font-bold text-[#14532D]">{selected.application_code}</h2>
              <p className="text-xs text-[#465B4C]">
                {selected.land_detail?.village}, {selected.land_detail?.taluk} · {selected.trees.map((t) => `${t.count}x ${t.species}`).join(', ')}
              </p>
            </div>
            <button
              type="button"
              onClick={() => setSelected(null)}
              className="rounded-md border border-[#D9E2D9] p-1 text-[#465B4C] hover:bg-[#F5F7F4]"
              aria-label="Close detail"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
          <div className="rounded-lg bg-[#F5F7F4] p-3.5 text-xs space-y-1">
            <p className="font-bold text-[#112217]">Previous VAO &amp; Workflow Notes:</p>
            {selected.workflow_history.map((h) => (
              <p key={h.id}><strong>{h.actor_role}:</strong> {h.remarks}</p>
            ))}
          </div>

          {selected.current_stage === 'TAHSILDAR_REVIEW' && selected.status === 'UNDER_REVIEW' && (
            <>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                <div>
                  <label className="block text-xs font-semibold text-[#374B3C] mb-1">Tahsildar Action</label>
                  <select
                    value={action}
                    onChange={(e) => setAction(e.target.value as typeof action)}
                    className="tg-input text-xs"
                  >
                    {selected.competent_authority_role !== 'TAHSILDAR' && (
                      <option value="FORWARD">Forward to Next Stage (Forest / Authority)</option>
                    )}
                    {selected.competent_authority_role === 'TAHSILDAR' && (
                      <>
                        <option value="APPROVE">Approve (Delegated Authority)</option>
                        <option value="REJECT">Reject (Delegated Authority)</option>
                      </>
                    )}
                    <option value="RETURN_CLARIFICATION">Return for Clarification</option>
                  </select>
                </div>
                {action === 'APPROVE' && (
                  <div>
                    <label className="block text-xs font-semibold text-[#374B3C] mb-1">Permitted Trees</label>
                    <input
                      type="number"
                      min={1}
                      max={selected.total_trees}
                      value={permittedCount}
                      onChange={(e) => setPermittedCount(e.target.value)}
                      className="tg-input text-xs font-mono"
                    />
                  </div>
                )}
                <div className={action === 'APPROVE' ? 'sm:col-span-1' : 'sm:col-span-2'}>
                  <label className="block text-xs font-semibold text-[#374B3C] mb-1">Revenue Observations *</label>
                  <input
                    type="text"
                    required
                    minLength={3}
                    value={remarks}
                    onChange={(e) => setRemarks(e.target.value)}
                    className="tg-input text-xs"
                  />
                </div>
              </div>

              {action === 'APPROVE' && (
                <div>
                  <label className="block text-xs font-semibold text-[#374B3C] mb-1">Order Conditions</label>
                  <input
                    type="text"
                    value={conditions}
                    onChange={(e) => setConditions(e.target.value)}
                    className="tg-input text-xs"
                  />
                </div>
              )}

              <button type="submit" disabled={submitting} className="tg-btn-primary">
                {submitting ? 'Recording...' : 'Record Tahsildar Action'}
              </button>
            </>
          )}
        </form>
      )}
    </div>
  );
}
