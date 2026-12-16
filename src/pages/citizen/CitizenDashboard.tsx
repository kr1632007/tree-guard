import {
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Clock,
  ExternalLink,
  FileCheck2,
  FileDown,
  FolderKanban,
  Search,
  Sprout,
  X,
  XCircle,
} from 'lucide-react';
import {FormEvent, useCallback, useEffect, useMemo, useState} from 'react';
import {Link} from 'react-router-dom';
import {StatusText} from '../../components/StatusText';
import {useRealtimeRefresh} from '../../contexts/AuthContext';
import {api, downloadPrivateFile, extractApiError} from '../../services/api';

interface AppSummary {
  id: number;
  application_code: string;
  status: string;
  current_stage: string;
  stage_sequence?: string[];
  submitted_at: string;
  total_trees: number;
  land_detail?: {
    taluk: string;
    village: string;
    survey_number: string;
    land_classification: string;
    ownership_details?: string;
  };
  trees: {species: string; count: number}[];
  approval?: {
    decision: string;
    permitted_tree_count: number;
    required_saplings: number;
    reason: string;
    conditions?: string;
    plantation_deadline?: string;
  };
  workflow_history?: {
    id: number;
    stage: string;
    action: string;
    actor_role: string;
    remarks: string;
    created_at?: string;
  }[];
  documents?: {id: number; doc_type: string; original_filename: string; url: string}[];
  tree_photos?: {id: number; original_filename: string; url: string}[];
}

interface AnalyticsData {
  kpis: {
    total_applications: number;
    approved_applications: number;
    pending_applications: number;
    rejected_applications: number;
    inspection_pending: number;
    saplings_required?: number;
    saplings_planted?: number;
  };
}

const PAGE_SIZE = 8;

export function CitizenDashboard() {
  const [apps, setApps] = useState<AppSummary[]>([]);
  const [kpis, setKpis] = useState<AnalyticsData['kpis'] | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [sortBy, setSortBy] = useState<'NEWEST' | 'OLDEST' | 'TREES_DESC'>('NEWEST');
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<AppSummary | null>(null);
  const [clarifyRemarks, setClarifyRemarks] = useState('');
  const [clarifyDoc, setClarifyDoc] = useState<File | null>(null);
  const [clarifyBusy, setClarifyBusy] = useState(false);
  const [submittingDraftId, setSubmittingDraftId] = useState<number | null>(null);
  const [actionMsg, setActionMsg] = useState('');

  const loadAll = useCallback(async () => {
    setError('');
    try {
      const [appRes, anRes] = await Promise.all([
        api.get<AppSummary[]>('/api/applications'),
        api.get<AnalyticsData>('/api/analytics/dashboard'),
      ]);
      setApps(appRes.data);
      setKpis(anRes.data.kpis);
    } catch (err) {
      setError(extractApiError(err, 'Unable to load citizen applications.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  useRealtimeRefresh(['application', 'inspection', 'removal', 'plantation'], () => {
    void loadAll();
  });

  const handleOpenDetail = async (item: AppSummary) => {
    setError('');
    setActionMsg('');
    try {
      const res = await api.get<AppSummary>(`/api/applications/${item.id}`);
      setSelected(res.data);
    } catch (err) {
      setSelected(item);
      setError(extractApiError(err, 'Could not load complete application dossier.'));
    }
  };

  const handleSubmitDraft = async (item: AppSummary) => {
    setSubmittingDraftId(item.id);
    setError('');
    setActionMsg('');
    try {
      const res = await api.post(`/api/applications/${item.id}/submit`, {declaration_accepted: true});
      setActionMsg(
        `Draft submitted as ${res.data.application_code} (${res.data.current_stage.replace(/_/g, ' ')}).`
      );
      await loadAll();
    } catch (err) {
      setError(extractApiError(err, 'Unable to submit draft application.'));
    } finally {
      setSubmittingDraftId(null);
    }
  };

  const handleClarifySubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!selected) return;
    setClarifyBusy(true);
    setError('');
    try {
      if (clarifyDoc) {
        const fd = new FormData();
        fd.append('doc_type', 'CLARIFICATION_EVIDENCE');
        fd.append('file', clarifyDoc);
        await api.post(`/api/applications/${selected.id}/documents`, fd);
      }
      await api.post(`/api/applications/${selected.id}/clarify`, {remarks: clarifyRemarks});
      setActionMsg(`Clarification response submitted for ${selected.application_code}. Official review has resumed.`);
      setClarifyRemarks('');
      setClarifyDoc(null);
      setSelected(null);
      await loadAll();
    } catch (err) {
      setError(extractApiError(err, 'Failed to submit clarification response.'));
    } finally {
      setClarifyBusy(false);
    }
  };

  const filtered = useMemo(() => {
    const list = apps.filter((a) => {
      if (statusFilter !== 'ALL' && a.status !== statusFilter) return false;
      if (search.trim()) {
        const q = search.toLowerCase();
        const hay = `${a.application_code} ${a.land_detail?.village || ''} ${a.land_detail?.taluk || ''} ${a.land_detail?.survey_number || ''}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
    if (sortBy === 'OLDEST') {
      return [...list].sort((a, b) => a.submitted_at.localeCompare(b.submitted_at));
    }
    if (sortBy === 'TREES_DESC') {
      return [...list].sort((a, b) => b.total_trees - a.total_trees);
    }
    return [...list].sort((a, b) => b.submitted_at.localeCompare(a.submitted_at));
  }, [apps, search, statusFilter, sortBy]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);
  const paginated = filtered.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE);

  const cards = [
    {label: 'Submitted Files', value: kpis?.total_applications ?? 0, icon: FolderKanban, tone: 'text-[#112217]'},
    {label: 'Permits Granted', value: kpis?.approved_applications ?? 0, icon: CheckCircle2, tone: 'text-emerald-700'},
    {label: 'In Scrutiny', value: kpis?.pending_applications ?? 0, icon: Clock, tone: 'text-sky-700'},
    {label: 'Field Inspection', value: kpis?.inspection_pending ?? 0, icon: FileCheck2, tone: 'text-amber-700'},
    {label: 'Rejected', value: kpis?.rejected_applications ?? 0, icon: XCircle, tone: 'text-red-700'},
  ];

  const actionRequiredApps = apps.filter((a) => a.status === 'CLARIFICATION_REQUIRED');

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-bold text-[#112217]">Citizen Application Desk</h1>
          <p className="text-sm text-[#465B4C]">
            Submit tree-cutting applications, respond to officer clarifications, and manage post-approval plantation
            compliance.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Link to="/citizen/plantations" className="tg-btn-secondary text-xs">
            <Sprout className="h-3.5 w-3.5 text-[#14532D]" /> Sapling Obligations
          </Link>
          <Link to="/citizen/apply" className="tg-btn-primary text-xs">
            + New Application
          </Link>
        </div>
      </div>

      {actionRequiredApps.length > 0 && (
        <div className="rounded-xl border border-amber-300 bg-amber-50 p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="text-xs text-amber-950">
            <p className="font-bold">Action Needed: {actionRequiredApps.length} Application(s) Awaiting Your Clarification</p>
            <p className="text-amber-900">
              Select the highlighted application below to view officer remarks and attach supporting evidence.
            </p>
          </div>
          <button
            type="button"
            onClick={() => handleOpenDetail(actionRequiredApps[0])}
            className="rounded-lg bg-amber-700 px-3.5 py-2 text-xs font-semibold text-white hover:bg-amber-800 shrink-0"
          >
            Respond to {actionRequiredApps[0].application_code}
          </button>
        </div>
      )}

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs font-medium text-red-800">
          {error}
        </div>
      )}
      {actionMsg && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-medium text-emerald-900">
          {actionMsg}
        </div>
      )}

      {/* 5 Overview Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4">
        {cards.map((c) => {
          const Icon = c.icon;
          return (
            <div key={c.label} className="tg-surface-card p-4">
              <div className="flex items-center justify-between">
                <p className="text-xs font-medium text-[#465B4C]">{c.label}</p>
                <Icon className="h-4 w-4 text-[#8DA692]" aria-hidden="true" />
              </div>
              <p className={`mt-2 font-mono text-2xl font-bold tabular-nums ${c.tone}`}>
                {loading ? '—' : c.value}
              </p>
            </div>
          );
        })}
      </div>

      {/* Filters & Sorting */}
      <div className="tg-surface-card flex flex-wrap items-center gap-3 p-3.5">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#465B4C]" />
          <input
            type="text"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            placeholder="Search by Application ID, taluk, village, or survey number..."
            className="tg-input pl-9 text-xs"
          />
        </div>
        <select
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value);
            setPage(1);
          }}
          aria-label="Filter by status"
          className="tg-input w-auto text-xs"
        >
          <option value="ALL">All Statuses</option>
          <option value="DRAFT">Draft</option>
          <option value="UNDER_REVIEW">Under Review</option>
          <option value="CLARIFICATION_REQUIRED">Clarification Required</option>
          <option value="APPROVED">Approved</option>
          <option value="REJECTED">Rejected</option>
        </select>
        <select
          value={sortBy}
          onChange={(e) => setSortBy(e.target.value as typeof sortBy)}
          aria-label="Sort applications"
          className="tg-input w-auto text-xs"
        >
          <option value="NEWEST">Newest First</option>
          <option value="OLDEST">Oldest First</option>
          <option value="TREES_DESC">Most Trees</option>
        </select>
      </div>

      {/* Applications Table */}
      <div className="tg-surface-card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs sm:text-sm">
            <thead className="border-b border-[#D9E2D9] bg-[#F5F7F4] text-xs font-semibold text-[#465B4C]">
              <tr>
                <th className="px-4 py-3">Application ID</th>
                <th className="px-4 py-3">Location &amp; Survey</th>
                <th className="px-4 py-3">Species</th>
                <th className="px-4 py-3 text-right">Trees</th>
                <th className="px-4 py-3">Current Stage</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#EEF3EE]">
              {loading ? (
                <tr>
                  <td colSpan={7} className="px-4 py-10 text-center text-[#465B4C]">
                    Loading applications...
                  </td>
                </tr>
              ) : paginated.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-4 py-12 text-center space-y-2">
                    <p className="text-sm font-semibold text-[#112217]">No applications found</p>
                    <p className="text-xs text-[#465B4C]">
                      Submit your first tree-cutting permission application to start digital verification.
                    </p>
                    <div className="pt-1">
                      <Link to="/citizen/apply" className="tg-btn-primary text-xs">
                        Start New Application
                      </Link>
                    </div>
                  </td>
                </tr>
              ) : (
                paginated.map((a) => (
                  <tr key={a.id} className="hover:bg-[#F5F7F4]/70 transition-colors">
                    <td className="px-4 py-3 font-mono font-semibold text-[#14532D] whitespace-nowrap">
                      {a.application_code}
                    </td>
                    <td className="px-4 py-3">
                      <p className="font-medium text-[#112217]">
                        {a.land_detail?.village}, {a.land_detail?.taluk}
                      </p>
                      <p className="font-mono text-[11px] text-[#465B4C]">Sy. {a.land_detail?.survey_number}</p>
                    </td>
                    <td className="px-4 py-3 max-w-[200px] truncate">
                      {a.trees.map((t) => t.species).join(', ')}
                    </td>
                    <td className="px-4 py-3 text-right font-mono font-semibold tabular-nums">{a.total_trees}</td>
                    <td className="px-4 py-3 text-xs text-[#374B3C]">{a.current_stage.replace(/_/g, ' ')}</td>
                    <td className="px-4 py-3">
                      <StatusText status={a.status} />
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex flex-wrap items-center justify-end gap-1.5">
                        <button
                          type="button"
                          onClick={() => handleOpenDetail(a)}
                          className="rounded-md border border-[#C9D6C9] bg-white px-2.5 py-1 text-xs font-semibold text-[#14532D] hover:bg-[#F5F7F4]"
                        >
                          Dossier
                        </button>
                        {a.status === 'DRAFT' && (
                          <>
                            <Link
                              to={`/citizen/apply?draft=${a.id}`}
                              className="rounded-md border border-[#14532D] bg-white px-2.5 py-1 text-xs font-semibold text-[#14532D] hover:bg-[#F5F7F4]"
                            >
                              Edit
                            </Link>
                            <button
                              type="button"
                              disabled={submittingDraftId === a.id}
                              onClick={() => handleSubmitDraft(a)}
                              className="rounded-md bg-[#14532D] px-2.5 py-1 text-xs font-semibold text-white hover:bg-[#0F3F22] disabled:opacity-60"
                            >
                              {submittingDraftId === a.id ? 'Submitting...' : 'Submit'}
                            </button>
                          </>
                        )}
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {filtered.length > PAGE_SIZE && (
          <div className="flex items-center justify-between border-t border-[#D9E2D9] px-4 py-3 text-xs text-[#465B4C]">
            <span className="tabular-nums">
              Showing {(safePage - 1) * PAGE_SIZE + 1}–{Math.min(safePage * PAGE_SIZE, filtered.length)} of{' '}
              {filtered.length}
            </span>
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                disabled={safePage <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="rounded border border-[#D9E2D9] p-1 disabled:opacity-40"
                aria-label="Previous page"
              >
                <ChevronLeft className="h-4 w-4" />
              </button>
              <span className="px-2 font-mono tabular-nums">
                {safePage} / {totalPages}
              </span>
              <button
                type="button"
                disabled={safePage >= totalPages}
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                className="rounded border border-[#D9E2D9] p-1 disabled:opacity-40"
                aria-label="Next page"
              >
                <ChevronRight className="h-4 w-4" />
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Selected Dossier Modal / Panel */}
      {selected && (
        <div className="tg-surface-card p-6 space-y-5 text-sm">
          <div className="flex items-start justify-between gap-4 border-b border-[#D9E2D9] pb-4">
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2.5">
                <h2 className="font-mono font-bold text-[#14532D] text-lg">{selected.application_code}</h2>
                <StatusText status={selected.status} />
              </div>
              <p className="text-xs text-[#465B4C]">
                {selected.land_detail?.village}, {selected.land_detail?.taluk} · Survey{' '}
                {selected.land_detail?.survey_number} ({selected.land_detail?.land_classification}) · Stage:{' '}
                {selected.current_stage.replace(/_/g, ' ')}
              </p>
            </div>
            <div className="flex items-center gap-2">
              {selected.status !== 'DRAFT' && (
                <Link
                  to={`/track?code=${encodeURIComponent(selected.application_code)}`}
                  className="inline-flex items-center gap-1 text-xs font-semibold text-[#14532D] hover:underline"
                >
                  Public Receipt <ExternalLink className="h-3.5 w-3.5" />
                </Link>
              )}
              <button
                type="button"
                onClick={() => setSelected(null)}
                className="rounded-md border border-[#D9E2D9] p-1 text-[#465B4C] hover:bg-[#F5F7F4]"
                aria-label="Close application dossier"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          </div>

          {selected.approval && (
            <div className="rounded-lg border border-emerald-200 bg-emerald-50/70 p-4 text-xs space-y-1.5">
              <p className="font-bold text-emerald-950 tabular-nums">
                Decision: {selected.approval.decision} · Permitted Trees: {selected.approval.permitted_tree_count} ·
                Required Saplings: {selected.approval.required_saplings}
              </p>
              <p className="text-emerald-900">{selected.approval.reason}</p>
              {selected.approval.conditions && (
                <p className="text-emerald-800">Conditions: {selected.approval.conditions}</p>
              )}
            </div>
          )}

          {(selected.documents?.length || selected.tree_photos?.length) ? (
            <div className="flex flex-wrap gap-2 text-xs">
              {selected.documents?.map((d) => (
                <button
                  key={`doc-${d.id}`}
                  type="button"
                  onClick={() => downloadPrivateFile(d.url, d.original_filename)}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[#D9E2D9] bg-[#F5F7F4] px-3 py-1.5 font-medium text-[#14532D] hover:bg-[#E7EFE7]"
                >
                  <FileDown className="h-3.5 w-3.5" />
                  {d.doc_type}: {d.original_filename}
                </button>
              ))}
              {selected.tree_photos?.map((p) => (
                <button
                  key={`ph-${p.id}`}
                  type="button"
                  onClick={() => downloadPrivateFile(p.url, p.original_filename)}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[#D9E2D9] bg-[#F5F7F4] px-3 py-1.5 font-medium text-[#14532D] hover:bg-[#E7EFE7]"
                >
                  <FileDown className="h-3.5 w-3.5" />
                  Photo: {p.original_filename}
                </button>
              ))}
            </div>
          ) : null}

          {selected.workflow_history && selected.workflow_history.length > 0 && (
            <div className="space-y-2">
              <p className="text-xs font-bold text-[#112217]">Official Action Timeline</p>
              <div className="divide-y divide-[#EEF3EE] rounded-lg border border-[#D9E2D9] bg-[#F5F7F4]/60 text-xs">
                {selected.workflow_history.map((h) => (
                  <div key={h.id} className="px-3.5 py-2.5 flex flex-wrap justify-between gap-2">
                    <div>
                      <span className="font-semibold text-[#14532D]">{h.actor_role.replace(/_/g, ' ')}</span> ·{' '}
                      <span className="font-medium">{h.action.replace(/_/g, ' ')}</span>
                      <p className="text-[#465B4C] mt-0.5">{h.remarks}</p>
                    </div>
                    {h.created_at && (
                      <span className="font-mono text-[11px] text-[#465B4C] tabular-nums">
                        {new Date(h.created_at).toLocaleString()}
                      </span>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          {selected.status === 'CLARIFICATION_REQUIRED' && (
            <form onSubmit={handleClarifySubmit} className="rounded-lg border border-amber-300 bg-amber-50 p-4 space-y-3">
              <p className="text-xs font-bold text-amber-950">
                Clarification Requested — Submit Explanation &amp; Supporting Document
              </p>
              <textarea
                rows={2}
                required
                minLength={3}
                value={clarifyRemarks}
                onChange={(e) => setClarifyRemarks(e.target.value)}
                placeholder="Provide survey clarification, boundary details, or patta explanation..."
                className="tg-input text-xs"
              />
              <div>
                <label className="block text-xs font-semibold text-amber-950 mb-1">
                  Attach Supporting Evidence (optional PDF / Image)
                </label>
                <input
                  type="file"
                  accept=".pdf,image/*"
                  onChange={(e) => setClarifyDoc(e.target.files?.[0] || null)}
                  className="text-xs"
                />
              </div>
              <button type="submit" disabled={clarifyBusy} className="tg-btn-primary text-xs">
                {clarifyBusy ? 'Submitting...' : 'Submit Clarification & Resume Review'}
              </button>
            </form>
          )}
        </div>
      )}
    </div>
  );
}
