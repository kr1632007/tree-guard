import {CheckCircle2, Clock, FileCheck2, FileDown, FolderKanban, Search, X, XCircle} from 'lucide-react';
import {FormEvent, useCallback, useEffect, useMemo, useState} from 'react';
import {StatusText} from '../../components/StatusText';
import {useRealtimeRefresh} from '../../contexts/AuthContext';
import {api, downloadPrivateFile, extractApiError} from '../../services/api';

interface AppDossier {
  id: number;
  application_code: string;
  status: string;
  current_stage: string;
  competent_authority_role: string;
  plantation_ratio?: number;
  latitude: number;
  longitude: number;
  total_trees: number;
  applicant_detail?: {applicant_name: string; applicant_type: string; mobile?: string};
  land_detail?: {taluk: string; village: string; survey_number: string; land_classification: string};
  trees: {species: string; count: number; condition: string; reason_for_removal: string}[];
  workflow_history: {id: number; stage: string; action: string; actor_role: string; remarks: string}[];
  inspections?: {
    id: number;
    species_verified: string;
    health_observations: string;
    remarks: string;
    recommendation: string;
    photos?: {id: number; original_filename: string; url: string}[];
  }[];
  documents?: {id: number; doc_type: string; original_filename: string; url: string}[];
  tree_photos?: {
    id: number;
    original_filename: string;
    url: string;
    ai_assessment?: {predicted_species: string; preliminary_risk_category: string};
  }[];
}

export function AuthorityDashboard() {
  const [apps, setApps] = useState<AppDossier[]>([]);
  const [tab, setTab] = useState<'PENDING' | 'APPROVED' | 'REJECTED' | 'ALL'>('PENDING');
  const [search, setSearch] = useState('');
  const [selected, setSelected] = useState<AppDossier | null>(null);
  const [decision, setDecision] = useState<'APPROVE' | 'REJECT' | 'RETURN_CLARIFICATION'>('APPROVE');
  const [permittedCount, setPermittedCount] = useState('1');
  const [requiredSaplings, setRequiredSaplings] = useState('10');
  const [conditions, setConditions] = useState(
    'Felling permitted between 07:00 and 17:00; complete compensatory plantation within 45 days.'
  );
  const [remarks, setRemarks] = useState('');
  const [msg, setMsg] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);

  const loadApps = useCallback(async () => {
    setError('');
    try {
      const res = await api.get<AppDossier[]>('/api/applications');
      setApps(res.data);
    } catch (err) {
      setError(extractApiError(err, 'Unable to load Sub-Collector applications.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadApps();
  }, [loadApps]);

  useRealtimeRefresh(['application', 'inspection'], () => {
    void loadApps();
  });

  const pendingDecisions = useMemo(
    () => apps.filter((a) => a.current_stage === 'SUB_COLLECTOR_DECISION' && a.status === 'UNDER_REVIEW'),
    [apps]
  );

  const visibleRows = useMemo(() => {
    const base =
      tab === 'PENDING'
        ? pendingDecisions
        : tab === 'APPROVED'
          ? apps.filter((a) => a.status === 'APPROVED')
          : tab === 'REJECTED'
            ? apps.filter((a) => a.status === 'REJECTED')
            : apps;
    if (!search.trim()) return base;
    const q = search.toLowerCase();
    return base.filter((a) =>
      `${a.application_code} ${a.applicant_detail?.applicant_name || ''} ${a.land_detail?.village || ''}`
        .toLowerCase()
        .includes(q)
    );
  }, [tab, pendingDecisions, apps, search]);

  const openDossier = async (id: number) => {
    setError('');
    try {
      const res = await api.get<AppDossier>(`/api/applications/${id}`);
      const d = res.data;
      setSelected(d);
      setPermittedCount(String(d.total_trees));
      setRequiredSaplings(String(d.total_trees * (d.plantation_ratio || 5)));
    } catch (err) {
      setError(extractApiError(err, 'Unable to open application dossier.'));
    }
  };

  const handleDecision = async (e: FormEvent) => {
    e.preventDefault();
    if (!selected) return;
    setSubmitting(true);
    setError('');
    try {
      await api.post(`/api/applications/${selected.id}/workflow`, {
        action: decision,
        remarks,
        permitted_tree_count: decision === 'APPROVE' ? Number(permittedCount) : undefined,
        required_saplings: decision === 'APPROVE' ? Number(requiredSaplings) : undefined,
        conditions: decision === 'APPROVE' ? conditions : undefined,
      });
      setMsg(`Statutory decision '${decision}' recorded for ${selected.application_code}.`);
      setSelected(null);
      setRemarks('');
      await loadApps();
    } catch (err) {
      setError(extractApiError(err, 'Failed to issue authority decision.'));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold text-[#112217]">
          Sub-Collector Decision Workbench
        </h1>
        <p className="text-sm text-[#465B4C]">
          Inspect consolidated VAO, Tahsildar, Forest Officer field reports, GPS evidence, and AI advisories prior to
          signing statutory tree-cutting orders.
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

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="tg-surface-card p-4">
          <div className="flex items-center justify-between">
            <p className="text-xs font-medium text-[#465B4C]">Awaiting Order</p>
            <Clock className="h-4 w-4 text-[#8DA692]" />
          </div>
          <p className="mt-1.5 font-mono text-2xl font-bold text-[#14532D] tabular-nums">
            {loading ? '—' : pendingDecisions.length}
          </p>
        </div>
        <div className="tg-surface-card p-4">
          <div className="flex items-center justify-between">
            <p className="text-xs font-medium text-[#465B4C]">Approved Orders</p>
            <CheckCircle2 className="h-4 w-4 text-[#8DA692]" />
          </div>
          <p className="mt-1.5 font-mono text-2xl font-bold text-emerald-700 tabular-nums">
            {loading ? '—' : apps.filter((a) => a.status === 'APPROVED').length}
          </p>
        </div>
        <div className="tg-surface-card p-4">
          <div className="flex items-center justify-between">
            <p className="text-xs font-medium text-[#465B4C]">Rejected</p>
            <XCircle className="h-4 w-4 text-[#8DA692]" />
          </div>
          <p className="mt-1.5 font-mono text-2xl font-bold text-red-700 tabular-nums">
            {loading ? '—' : apps.filter((a) => a.status === 'REJECTED').length}
          </p>
        </div>
        <div className="tg-surface-card p-4">
          <div className="flex items-center justify-between">
            <p className="text-xs font-medium text-[#465B4C]">Sub-Division Total</p>
            <FolderKanban className="h-4 w-4 text-[#8DA692]" />
          </div>
          <p className="mt-1.5 font-mono text-2xl font-bold text-[#112217] tabular-nums">
            {loading ? '—' : apps.length}
          </p>
        </div>
      </div>

      <div className="tg-surface-card p-3.5 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          {(['PENDING', 'APPROVED', 'REJECTED', 'ALL'] as const).map((t) => (
            <button
              key={t}
              type="button"
              onClick={() => setTab(t)}
              className={`rounded-md px-3 py-1.5 text-xs font-semibold ${
                tab === t ? 'bg-[#14532D] text-white' : 'bg-[#F5F7F4] text-[#374B3C]'
              }`}
            >
              {t === 'PENDING'
                ? `Decision Queue (${pendingDecisions.length})`
                : t === 'APPROVED'
                  ? 'Approved'
                  : t === 'REJECTED'
                    ? 'Rejected'
                    : `All (${apps.length})`}
            </button>
          ))}
        </div>
        <div className="relative min-w-[220px]">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#465B4C]" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search ID, applicant, village..."
            className="tg-input pl-8 text-xs"
          />
        </div>
      </div>

      <div className="tg-surface-card overflow-x-auto">
        <table className="w-full text-left text-xs sm:text-sm">
          <thead className="border-b border-[#D9E2D9] bg-[#F5F7F4] text-xs font-semibold text-[#465B4C]">
            <tr>
              <th className="px-4 py-3">Application ID</th>
              <th className="px-4 py-3">Applicant &amp; Location</th>
              <th className="px-4 py-3">Species &amp; Count</th>
              <th className="px-4 py-3">Stage</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3 text-right">Dossier</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#EEF3EE]">
            {loading ? (
              <tr>
                <td colSpan={6} className="px-4 py-8 text-center text-[#465B4C]">
                  Loading authority queue...
                </td>
              </tr>
            ) : visibleRows.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-4 py-10 text-center text-[#465B4C]">
                  No applications matching current filter.
                </td>
              </tr>
            ) : (
              visibleRows.map((a) => (
                <tr key={a.id} className="hover:bg-[#F5F7F4]/70 transition-colors">
                  <td className="px-4 py-3 font-mono font-semibold text-[#14532D]">{a.application_code}</td>
                  <td className="px-4 py-3">
                    {a.applicant_detail?.applicant_name} · {a.land_detail?.village}, {a.land_detail?.taluk}
                  </td>
                  <td className="px-4 py-3">{a.trees.map((t) => `${t.count}x ${t.species}`).join(', ')}</td>
                  <td className="px-4 py-3 text-xs">{a.current_stage.replace(/_/g, ' ')}</td>
                  <td className="px-4 py-3"><StatusText status={a.status} /></td>
                  <td className="px-4 py-3 text-right">
                    <button
                      type="button"
                      onClick={() => openDossier(a.id)}
                      className="inline-flex items-center gap-1 rounded-md bg-[#14532D] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#0F3F22]"
                    >
                      <FileCheck2 className="h-3.5 w-3.5" />
                      Open Dossier
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {selected && (
        <div className="tg-surface-card p-6 space-y-5">
          <div className="flex items-center justify-between border-b border-[#D9E2D9] pb-3">
            <div>
              <h2 className="font-mono text-xl font-bold text-[#14532D]">{selected.application_code}</h2>
              <p className="text-xs text-[#465B4C]">
                {selected.land_detail?.village}, {selected.land_detail?.taluk} · Survey {selected.land_detail?.survey_number} (
                {selected.land_detail?.land_classification}) · GPS {selected.latitude}, {selected.longitude}
              </p>
            </div>
            <button
              type="button"
              onClick={() => setSelected(null)}
              className="rounded-md border border-[#D9E2D9] p-1 text-[#465B4C] hover:bg-[#F5F7F4]"
              aria-label="Close dossier"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
            <div className="rounded-lg bg-[#F5F7F4] p-4 space-y-1.5">
              <p className="font-bold text-[#112217]">Verification &amp; Recommendation Trail</p>
              {selected.workflow_history.map((h) => (
                <p key={h.id}><strong>{h.actor_role}:</strong> {h.remarks}</p>
              ))}
            </div>
            <div className="rounded-lg bg-[#F5F7F4] p-4 space-y-1.5">
              <p className="font-bold text-[#112217]">Field Inspection &amp; AI Advisory</p>
              {selected.inspections?.length ? (
                selected.inspections.map((ins) => (
                  <div key={ins.id} className="space-y-1">
                    <p>
                      <strong>Forest Officer ({ins.recommendation}):</strong> {ins.species_verified} —{' '}
                      {ins.health_observations} ({ins.remarks})
                    </p>
                    {ins.photos?.map((ph) => (
                      <button
                        key={ph.id}
                        type="button"
                        onClick={() => downloadPrivateFile(ph.url, ph.original_filename)}
                        className="inline-flex items-center gap-1 text-[#14532D] font-semibold underline mr-2"
                      >
                        <FileDown className="h-3 w-3" /> {ph.original_filename}
                      </button>
                    ))}
                  </div>
                ))
              ) : (
                <p>No field inspection recorded.</p>
              )}
              {selected.tree_photos?.map((p) => (
                <div key={p.id} className="flex items-center justify-between gap-2 pt-1">
                  <span className="font-mono truncate">
                    Photo {p.original_filename}: AI Species {p.ai_assessment?.predicted_species || 'UNKNOWN'} ·{' '}
                    {p.ai_assessment?.preliminary_risk_category || 'N/A'}
                  </span>
                  <button
                    type="button"
                    onClick={() => downloadPrivateFile(p.url, p.original_filename)}
                    className="inline-flex items-center gap-1 text-[#14532D] font-semibold hover:underline shrink-0"
                  >
                    <FileDown className="h-3 w-3" /> View
                  </button>
                </div>
              ))}
              {selected.documents?.map((d) => (
                <div key={d.id} className="flex items-center justify-between gap-2 pt-1">
                  <span className="truncate">{d.doc_type}: {d.original_filename}</span>
                  <button
                    type="button"
                    onClick={() => downloadPrivateFile(d.url, d.original_filename)}
                    className="inline-flex items-center gap-1 text-[#14532D] font-semibold hover:underline shrink-0"
                  >
                    <FileDown className="h-3 w-3" /> Download
                  </button>
                </div>
              ))}
            </div>
          </div>

          {selected.current_stage === 'SUB_COLLECTOR_DECISION' && selected.status === 'UNDER_REVIEW' && (
            <form onSubmit={handleDecision} className="space-y-4 border-t border-[#D9E2D9] pt-4">
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 text-sm">
                <div>
                  <label className="block text-xs font-semibold text-[#374B3C] mb-1">Statutory Decision</label>
                  <select value={decision} onChange={(e) => setDecision(e.target.value as typeof decision)} className="tg-input">
                    <option value="APPROVE">APPROVE PERMISSION</option>
                    <option value="REJECT">REJECT APPLICATION</option>
                    <option value="RETURN_CLARIFICATION">RETURN FOR CLARIFICATION</option>
                  </select>
                </div>
                {decision === 'APPROVE' && (
                  <>
                    <div>
                      <label className="block text-xs font-semibold text-[#374B3C] mb-1">Permitted Tree Count</label>
                      <input
                        type="number"
                        min={1}
                        max={selected.total_trees}
                        value={permittedCount}
                        onChange={(e) => {
                          setPermittedCount(e.target.value);
                          const ratio = selected.plantation_ratio || 5;
                          setRequiredSaplings(String(Math.max(1, Number(e.target.value)) * ratio));
                        }}
                        className="tg-input font-mono"
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-semibold text-[#374B3C] mb-1">Compensatory Saplings Required</label>
                      <input
                        type="number"
                        min={1}
                        value={requiredSaplings}
                        onChange={(e) => setRequiredSaplings(e.target.value)}
                        className="tg-input font-mono"
                      />
                    </div>
                  </>
                )}
              </div>
              {decision === 'APPROVE' && (
                <div>
                  <label className="block text-xs font-semibold text-[#374B3C] mb-1">Statutory Conditions</label>
                  <input type="text" value={conditions} onChange={(e) => setConditions(e.target.value)} className="tg-input text-xs" />
                </div>
              )}
              <div>
                <label className="block text-xs font-semibold text-[#374B3C] mb-1">Decision Reasons &amp; Order Remarks *</label>
                <textarea rows={2} required minLength={3} value={remarks} onChange={(e) => setRemarks(e.target.value)} className="tg-input text-xs" />
              </div>
              <button type="submit" disabled={submitting} className="tg-btn-primary px-6 py-2.5">
                {submitting ? 'Signing Order...' : 'Issue Signed Authority Decision'}
              </button>
            </form>
          )}
        </div>
      )}
    </div>
  );
}
