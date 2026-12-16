import {AlertCircle, CheckCircle2, Clock, FileSearch, MapPin, Search} from 'lucide-react';
import {FormEvent, useCallback, useEffect, useState} from 'react';
import {useSearchParams} from 'react-router-dom';
import {StatusText} from '../../components/StatusText';
import {api, extractApiError} from '../../services/api';

interface TrackedApplication {
  id: number;
  application_code: string;
  status: string;
  current_stage: string;
  stage_sequence: string[];
  competent_authority_role: string;
  plantation_ratio: number;
  submitted_at: string;
  updated_at: string;
  total_trees: number;
  land_detail: {
    district: string;
    taluk: string;
    village: string;
    survey_number: string;
    subdivision_number?: string | null;
    land_classification: string;
  };
  trees: {id: number; species: string; count: number; condition: string}[];
  workflow_history: {
    id: number;
    stage: string;
    action: string;
    actor_role: string;
    remarks: string;
    created_at: string;
  }[];
  approval?: {
    decision: string;
    authority_role: string;
    permitted_tree_count: number;
    conditions?: string | null;
    reason?: string | null;
    required_saplings: number;
    plantation_deadline?: string | null;
    decided_at: string;
  } | null;
}

export function TrackApplicationPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const initialCode = searchParams.get('code') || '';
  const [code, setCode] = useState(initialCode);
  const [result, setResult] = useState<TrackedApplication | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [searched, setSearched] = useState(false);

  const performLookup = useCallback(async (targetCode: string) => {
    const clean = targetCode.trim().toUpperCase();
    if (!clean) return;
    setLoading(true);
    setError('');
    setResult(null);
    setSearched(true);
    try {
      const res = await api.get<TrackedApplication>(`/api/applications/track/${encodeURIComponent(clean)}`);
      setResult(res.data);
    } catch (err) {
      setError(extractApiError(err, `No submitted application found for tracking ID '${clean}'.`));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (initialCode) {
      void performLookup(initialCode);
    }
  }, [initialCode, performLookup]);

  const handleTrack = async (e: FormEvent) => {
    e.preventDefault();
    const clean = code.trim().toUpperCase();
    if (!clean) return;
    setSearchParams({code: clean});
    await performLookup(clean);
  };

  return (
    <div className="mx-auto max-w-4xl px-4 sm:px-6 py-12 space-y-8">
      <div className="space-y-2">
        <span className="inline-flex items-center gap-1.5 rounded-md border border-[#14532D]/25 bg-white px-2.5 py-1 text-xs font-semibold text-[#14532D]">
          <FileSearch className="h-3.5 w-3.5" /> Public Status Registry
        </span>
        <h1 className="font-display text-2xl sm:text-3xl font-bold text-[#112217]">
          Track Permission Application
        </h1>
        <p className="text-sm text-[#465B4C]">
          Enter your official tracking code (e.g. TG-KKM-2026-...) to inspect real-time workflow stage and statutory
          orders. Personal applicant contact details remain protected.
        </p>
      </div>

      <form onSubmit={handleTrack} className="tg-surface-card p-4 sm:p-5 flex flex-col sm:flex-row gap-3">
        <div className="relative flex-1">
          <Search className="absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#465B4C]" />
          <input
            type="text"
            required
            value={code}
            onChange={(e) => setCode(e.target.value)}
            placeholder="Enter Application ID (e.g. TG-KKM-2026-A1B2C3)"
            className="tg-input pl-10 font-mono uppercase"
          />
        </div>
        <button type="submit" disabled={loading} className="tg-btn-primary px-6 py-2.5 shrink-0">
          {loading ? 'Searching...' : 'Track Status'}
        </button>
      </form>

      {error && (
        <div className="tg-surface-card border-red-200 bg-red-50/70 p-6 flex items-start gap-3">
          <AlertCircle className="h-5 w-5 text-red-700 shrink-0 mt-0.5" />
          <div className="space-y-1">
            <p className="text-sm font-bold text-red-900">Application Not Found</p>
            <p className="text-xs text-red-800">{error}</p>
          </div>
        </div>
      )}

      {!searched && !loading && (
        <div className="tg-surface-card p-8 text-center space-y-2">
          <p className="text-sm font-semibold text-[#112217]">Ready to Verify Any Submitted Application</p>
          <p className="text-xs text-[#465B4C]">
            Draft applications remain private to the applicant account until formally submitted into review.
          </p>
        </div>
      )}

      {result && (
        <div className="space-y-6">
          <div className="tg-surface-card p-6 space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-4 border-b border-[#D9E2D9] pb-4">
              <div>
                <p className="text-[11px] font-semibold uppercase tracking-wider text-[#465B4C]">Application Code</p>
                <p className="font-mono text-xl font-bold text-[#14532D] tabular-nums">{result.application_code}</p>
              </div>
              <div className="flex items-center gap-3">
                <StatusText status={result.status} />
                <span className="rounded-md border border-[#D9E2D9] bg-[#F5F7F4] px-2.5 py-1 text-xs font-semibold text-[#112217]">
                  {result.current_stage.replace(/_/g, ' ')}
                </span>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 text-xs">
              <div className="rounded-lg bg-[#F5F7F4] p-3.5 space-y-1">
                <p className="font-semibold text-[#465B4C] flex items-center gap-1.5">
                  <MapPin className="h-3.5 w-3.5 text-[#14532D]" /> Plot Location
                </p>
                <p className="font-semibold text-[#112217]">
                  {result.land_detail.village}, {result.land_detail.taluk} Taluk
                </p>
                <p className="text-[#465B4C]">
                  Survey {result.land_detail.survey_number} ({result.land_detail.land_classification})
                </p>
              </div>
              <div className="rounded-lg bg-[#F5F7F4] p-3.5 space-y-1">
                <p className="font-semibold text-[#465B4C]">Requested Trees</p>
                <p className="font-bold text-base text-[#112217] tabular-nums">{result.total_trees} Tree(s)</p>
                <p className="text-[#465B4C] truncate">
                  {result.trees.map((t) => `${t.count}x ${t.species}`).join(', ')}
                </p>
              </div>
              <div className="rounded-lg bg-[#F5F7F4] p-3.5 space-y-1">
                <p className="font-semibold text-[#465B4C]">Competent Authority</p>
                <p className="font-semibold text-[#112217]">{result.competent_authority_role.replace(/_/g, ' ')}</p>
                <p className="text-[#465B4C] tabular-nums">
                  Submitted {new Date(result.submitted_at).toLocaleDateString()}
                </p>
              </div>
            </div>

            {result.approval && (
              <div className="rounded-lg border border-emerald-200 bg-emerald-50/70 p-4 space-y-1.5 text-xs">
                <p className="font-bold text-emerald-950 flex items-center gap-1.5">
                  <CheckCircle2 className="h-4 w-4 text-emerald-700" /> Statutory Decision Order ({result.approval.decision})
                </p>
                <p className="text-emerald-900 tabular-nums">
                  Permitted Trees: <strong>{result.approval.permitted_tree_count}</strong> | Required Compensatory
                  Saplings: <strong>{result.approval.required_saplings}</strong>
                </p>
                {result.approval.conditions && (
                  <p className="text-emerald-900">Conditions: {result.approval.conditions}</p>
                )}
              </div>
            )}
          </div>

          <div className="tg-surface-card p-6 space-y-4">
            <h2 className="font-display text-base font-bold text-[#112217] flex items-center gap-2">
              <Clock className="h-4 w-4 text-[#14532D]" /> Official Workflow Timeline
            </h2>
            <ol className="space-y-3 border-l-2 border-[#D9E2D9] pl-4 ml-1.5">
              {result.workflow_history.map((h) => (
                <li key={h.id} className="relative space-y-0.5">
                  <span className="absolute -left-[21px] top-1.5 h-2.5 w-2.5 rounded-xs bg-[#14532D] ring-4 ring-white" />
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <span className="font-bold text-[#112217]">
                      {h.action.replace(/_/g, ' ')} — {h.stage.replace(/_/g, ' ')}
                    </span>
                    <span className="font-mono text-[11px] text-[#465B4C] tabular-nums">
                      {new Date(h.created_at).toLocaleString()}
                    </span>
                  </div>
                  <p className="text-xs text-[#465B4C]">
                    Role: <strong>{h.actor_role.replace(/_/g, ' ')}</strong>
                    {h.remarks ? ` — ${h.remarks}` : ''}
                  </p>
                </li>
              ))}
            </ol>
          </div>
        </div>
      )}
    </div>
  );
}
