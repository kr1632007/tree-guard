import {AlertTriangle, CheckSquare, FileDown, FolderKanban, MapPin, Search, X} from 'lucide-react';
import {FormEvent, useCallback, useEffect, useMemo, useState} from 'react';
import {StatusText} from '../../components/StatusText';
import {useRealtimeRefresh} from '../../contexts/AuthContext';
import {api, downloadPrivateFile, extractApiError} from '../../services/api';

interface AppDetail {
  id: number;
  application_code: string;
  status: string;
  current_stage: string;
  total_trees: number;
  submitted_at: string;
  applicant_detail?: {applicant_name: string; mobile: string; applicant_type: string};
  land_detail?: {
    taluk: string;
    village: string;
    survey_number: string;
    subdivision_number?: string;
    land_classification: string;
    ownership_details: string;
  };
  trees: {species: string; count: number; reason_for_removal: string}[];
  documents: {id: number; doc_type: string; original_filename: string; url: string}[];
}

export function VaoDashboard() {
  const [apps, setApps] = useState<AppDetail[]>([]);
  const [tab, setTab] = useState<'QUEUE' | 'ALL'>('QUEUE');
  const [search, setSearch] = useState('');
  const [selected, setSelected] = useState<AppDetail | null>(null);
  const [action, setAction] = useState<'FORWARD' | 'RETURN_CLARIFICATION'>('FORWARD');
  const [remarks, setRemarks] = useState('');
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
      setError(extractApiError(err, 'Unable to load VAO queue.'));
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

  const vaoQueue = useMemo(
    () => apps.filter((a) => a.current_stage === 'VAO_VERIFICATION' && a.status === 'UNDER_REVIEW'),
    [apps]
  );

  const visibleRows = useMemo(() => {
    const base = tab === 'QUEUE' ? vaoQueue : apps;
    if (!search.trim()) return base;
    const q = search.toLowerCase();
    return base.filter((a) =>
      `${a.application_code} ${a.land_detail?.village || ''} ${a.land_detail?.survey_number || ''}`.toLowerCase().includes(q)
    );
  }, [tab, vaoQueue, apps, search]);

  const handleOpenDetail = async (id: number) => {
    setError('');
    try {
      const res = await api.get<AppDetail>(`/api/applications/${id}`);
      setSelected(res.data);
    } catch (err) {
      setError(extractApiError(err, 'Failed to fetch application detail.'));
    }
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!selected) return;
    setSubmitting(true);
    setError('');
    try {
      await api.post(`/api/applications/${selected.id}/workflow`, {action, remarks});
      setMsg(`VAO verification '${action}' recorded for ${selected.application_code}.`);
      setSelected(null);
      setRemarks('');
      await loadQueue();
    } catch (err) {
      setError(extractApiError(err, 'Unable to submit VAO verification.'));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold text-[#112217]">
          Village Administrative Officer (VAO) Desk
        </h1>
        <p className="text-sm text-[#465B4C]">
          Verify applicant identity, patta ownership, survey boundaries, and village adangal classification prior to
          forwarding to Tahsildar.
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
            <p className="text-xs font-medium text-[#465B4C]">Pending Land Verification</p>
            <CheckSquare className="h-4 w-4 text-[#8DA692]" />
          </div>
          <p className="mt-1.5 font-mono text-2xl font-bold text-[#14532D] tabular-nums">
            {loading ? '—' : vaoQueue.length}
          </p>
        </div>
        <div className="tg-surface-card p-4">
          <div className="flex items-center justify-between">
            <p className="text-xs font-medium text-[#465B4C]">Jurisdiction Applications</p>
            <FolderKanban className="h-4 w-4 text-[#8DA692]" />
          </div>
          <p className="mt-1.5 font-mono text-2xl font-bold text-[#112217] tabular-nums">
            {loading ? '—' : apps.length}
          </p>
        </div>
        <div className="tg-surface-card p-4">
          <div className="flex items-center justify-between">
            <p className="text-xs font-medium text-[#465B4C]">Clarification Pending</p>
            <AlertTriangle className="h-4 w-4 text-[#8DA692]" />
          </div>
          <p className="mt-1.5 font-mono text-2xl font-bold text-amber-700 tabular-nums">
            {loading ? '—' : apps.filter((a) => a.status === 'CLARIFICATION_REQUIRED').length}
          </p>
        </div>
      </div>

      <div className="tg-surface-card p-3.5 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setTab('QUEUE')}
            className={`rounded-md px-3 py-1.5 text-xs font-semibold ${
              tab === 'QUEUE' ? 'bg-[#14532D] text-white' : 'bg-[#F5F7F4] text-[#374B3C]'
            }`}
          >
            Pending VAO Queue ({vaoQueue.length})
          </button>
          <button
            type="button"
            onClick={() => setTab('ALL')}
            className={`rounded-md px-3 py-1.5 text-xs font-semibold ${
              tab === 'ALL' ? 'bg-[#14532D] text-white' : 'bg-[#F5F7F4] text-[#374B3C]'
            }`}
          >
            All Jurisdiction Files ({apps.length})
          </button>
        </div>
        <div className="relative min-w-[220px]">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#465B4C]" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filter ID, village, survey..."
            className="tg-input pl-8 text-xs"
          />
        </div>
      </div>

      <div className="tg-surface-card overflow-x-auto">
        <table className="w-full text-left text-xs sm:text-sm">
          <thead className="border-b border-[#D9E2D9] bg-[#F5F7F4] text-xs font-semibold text-[#465B4C]">
            <tr>
              <th className="px-4 py-3">Application ID</th>
              <th className="px-4 py-3">Village &amp; Survey</th>
              <th className="px-4 py-3">Land Class</th>
              <th className="px-4 py-3 text-right">Trees</th>
              <th className="px-4 py-3">Stage</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3 text-right">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#EEF3EE]">
            {loading ? (
              <tr>
                <td colSpan={7} className="px-4 py-8 text-center text-[#465B4C]">
                  Loading VAO verification queue...
                </td>
              </tr>
            ) : visibleRows.length === 0 ? (
              <tr>
                <td colSpan={7} className="px-4 py-10 text-center text-[#465B4C]">
                  No applications matching current filter.
                </td>
              </tr>
            ) : (
              visibleRows.map((a) => (
                <tr key={a.id} className="hover:bg-[#F5F7F4]/70 transition-colors">
                  <td className="px-4 py-3 font-mono font-semibold text-[#14532D]">{a.application_code}</td>
                  <td className="px-4 py-3">
                    {a.land_detail?.village} · <span className="font-mono text-xs">Sy. {a.land_detail?.survey_number}</span>
                  </td>
                  <td className="px-4 py-3">{a.land_detail?.land_classification}</td>
                  <td className="px-4 py-3 text-right font-mono tabular-nums">{a.total_trees}</td>
                  <td className="px-4 py-3 text-xs">{a.current_stage.replace(/_/g, ' ')}</td>
                  <td className="px-4 py-3"><StatusText status={a.status} /></td>
                  <td className="px-4 py-3 text-right">
                    <button
                      type="button"
                      onClick={() => handleOpenDetail(a.id)}
                      className="rounded-md bg-[#14532D] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#0F3F22]"
                    >
                      {a.current_stage === 'VAO_VERIFICATION' ? 'Verify Land' : 'Inspect'}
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
              <p className="text-xs text-[#465B4C] flex items-center gap-1.5">
                <MapPin className="h-3.5 w-3.5" /> {selected.land_detail?.village}, {selected.land_detail?.taluk} — Sy.{' '}
                {selected.land_detail?.survey_number}/{selected.land_detail?.subdivision_number || '—'}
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

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
            <div className="rounded-lg bg-[#F5F7F4] p-3.5 space-y-1">
              <p className="font-bold text-[#112217]">Applicant Record</p>
              <p>{selected.applicant_detail?.applicant_name} ({selected.applicant_detail?.applicant_type})</p>
              <p className="text-[#465B4C]">Mobile: {selected.applicant_detail?.mobile}</p>
            </div>
            <div className="rounded-lg bg-[#F5F7F4] p-3.5 space-y-1">
              <p className="font-bold text-[#112217]">Patta &amp; Ownership Record</p>
              <p>{selected.land_detail?.land_classification}</p>
              <p className="text-[#465B4C]">{selected.land_detail?.ownership_details}</p>
            </div>
          </div>

          {selected.documents?.length > 0 && (
            <div className="flex flex-wrap gap-2">
              {selected.documents.map((doc) => (
                <button
                  key={doc.id}
                  type="button"
                  onClick={() => downloadPrivateFile(doc.url, doc.original_filename)}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[#D9E2D9] bg-[#F5F7F4] px-3 py-1.5 text-xs font-medium text-[#14532D] hover:bg-[#E7EFE7]"
                >
                  <FileDown className="h-3.5 w-3.5" />
                  {doc.doc_type}: {doc.original_filename}
                </button>
              ))}
            </div>
          )}

          {selected.current_stage === 'VAO_VERIFICATION' && selected.status === 'UNDER_REVIEW' && (
            <>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                <div>
                  <label className="block text-xs font-semibold text-[#374B3C] mb-1">VAO Action</label>
                  <select
                    value={action}
                    onChange={(e) => setAction(e.target.value as 'FORWARD' | 'RETURN_CLARIFICATION')}
                    className="tg-input text-xs"
                  >
                    <option value="FORWARD">Verify &amp; Forward to Tahsildar</option>
                    <option value="RETURN_CLARIFICATION">Return for Citizen Clarification</option>
                  </select>
                </div>
                <div className="sm:col-span-2">
                  <label className="block text-xs font-semibold text-[#374B3C] mb-1">VAO Verification Remarks *</label>
                  <input
                    type="text"
                    required
                    minLength={3}
                    value={remarks}
                    onChange={(e) => setRemarks(e.target.value)}
                    placeholder="Patta and survey boundaries verified against village adangal..."
                    className="tg-input text-xs"
                  />
                </div>
              </div>

              <button type="submit" disabled={submitting} className="tg-btn-primary">
                {submitting ? 'Submitting...' : 'Submit VAO Verification'}
              </button>
            </>
          )}
        </form>
      )}
    </div>
  );
}
