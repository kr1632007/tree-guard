import {BarChart3, FileDown, FileSpreadsheet, RefreshCw} from 'lucide-react';
import {useCallback, useEffect, useState} from 'react';
import {Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis} from 'recharts';
import {useAuth, useRealtimeRefresh} from '../../contexts/AuthContext';
import {api, extractApiError} from '../../services/api';

interface TalukSummaryRow {
  taluk: string;
  total_applications: number;
  approved_applications: number;
  pending_applications: number;
  rejected_applications: number;
  trees_approved: number;
  saplings_required: number;
  saplings_planted: number;
}

interface SummaryResponse {
  kpis: {
    total_applications: number;
    approved_applications: number;
    pending_applications: number;
    rejected_applications: number;
    trees_approved_for_removal: number;
    saplings_required: number;
    saplings_planted: number;
    verified_survival_rate_pct: number | null;
  };
  taluk_summary?: TalukSummaryRow[];
  by_taluk?: {
    taluk: string;
    count?: number;
    total?: number;
    approved?: number;
    pending?: number;
    rejected?: number;
    trees_approved?: number;
    saplings_required?: number;
    saplings_planted?: number;
  }[];
  charts?: {
    by_taluk?: {taluk: string; count: number}[];
  };
}

export function PublicReportsPage() {
  const {user} = useAuth();
  const [summary, setSummary] = useState<SummaryResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [exporting, setExporting] = useState(false);
  const [reportType, setReportType] = useState('applications');

  const fetchSummary = useCallback(async () => {
    setError('');
    try {
      const res = await api.get<SummaryResponse>('/api/reports/summary');
      setSummary(res.data);
    } catch (err) {
      setError(extractApiError(err, 'Unable to load statistical summary.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void fetchSummary();
  }, [fetchSummary]);

  useRealtimeRefresh(['application', 'removal', 'plantation'], () => {
    void fetchSummary();
  });

  const handlePublicSummaryCsv = () => {
    window.location.href = '/api/reports/summary?format=csv';
  };

  const handleAuthenticatedExport = async (format: 'csv' | 'pdf') => {
    setExporting(true);
    setError('');
    try {
      const res = await api.get(`/api/reports/export`, {
        params: {report_type: reportType, format},
        responseType: 'blob',
      });
      const blobUrl = window.URL.createObjectURL(new Blob([res.data]));
      const link = document.createElement('a');
      link.href = blobUrl;
      link.download = `treeguard_${reportType}.${format}`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(blobUrl);
    } catch (err) {
      setError(extractApiError(err, 'Unable to export detailed report.'));
    } finally {
      setExporting(false);
    }
  };

  const k = summary?.kpis;
  const talukChartData =
    summary?.charts?.by_taluk ??
    (summary?.by_taluk ?? []).map((row) => ({
      taluk: row.taluk,
      count: row.count ?? row.total ?? 0,
    }));
  const talukRows: TalukSummaryRow[] =
    summary?.taluk_summary ??
    (summary?.by_taluk ?? []).map((row) => ({
      taluk: row.taluk,
      total_applications: row.total ?? row.count ?? 0,
      approved_applications: row.approved ?? 0,
      pending_applications: row.pending ?? 0,
      rejected_applications: row.rejected ?? 0,
      trees_approved: row.trees_approved ?? 0,
      saplings_required: row.saplings_required ?? 0,
      saplings_planted: row.saplings_planted ?? 0,
    }));

  return (
    <div className="mx-auto max-w-7xl px-4 sm:px-6 py-10 space-y-8">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl sm:text-3xl font-bold text-[#112217]">
            Statutory Reports &amp; Public Analytics
          </h1>
          <p className="text-sm text-[#465B4C]">
            Real-time aggregate taluk metrics, compensatory afforestation tallies, and statutory register exports.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" onClick={() => fetchSummary()} className="tg-btn-secondary text-xs">
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </button>
          <button type="button" onClick={handlePublicSummaryCsv} className="tg-btn-primary text-xs">
            <FileDown className="h-3.5 w-3.5" /> Public Summary CSV
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-800">{error}</div>
      )}

      {/* Aggregate KPI Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="tg-surface-card p-5">
          <p className="text-xs font-semibold text-[#465B4C]">Total Submitted</p>
          <p className="mt-1 text-2xl font-extrabold text-[#112217] tabular-nums">
            {loading ? '—' : k?.total_applications ?? 0}
          </p>
        </div>
        <div className="tg-surface-card p-5">
          <p className="text-xs font-semibold text-[#465B4C]">Permits Approved</p>
          <p className="mt-1 text-2xl font-extrabold text-[#14532D] tabular-nums">
            {loading ? '—' : k?.approved_applications ?? 0}
          </p>
        </div>
        <div className="tg-surface-card p-5">
          <p className="text-xs font-semibold text-[#465B4C]">Trees Permitted</p>
          <p className="mt-1 text-2xl font-extrabold text-[#112217] tabular-nums">
            {loading ? '—' : k?.trees_approved_for_removal ?? 0}
          </p>
        </div>
        <div className="tg-surface-card p-5">
          <p className="text-xs font-semibold text-[#465B4C]">Saplings Planted / Req.</p>
          <p className="mt-1 text-2xl font-extrabold text-emerald-700 tabular-nums">
            {loading ? '—' : `${k?.saplings_planted ?? 0} / ${k?.saplings_required ?? 0}`}
          </p>
        </div>
      </div>

      {/* Authorized Detailed Register Export */}
      {user && (
        <div className="tg-surface-card p-5 flex flex-col md:flex-row md:items-center justify-between gap-4 bg-white">
          <div className="space-y-1">
            <h2 className="text-sm font-bold text-[#112217] flex items-center gap-2">
              <FileSpreadsheet className="h-4 w-4 text-[#14532D]" /> Authorized Register Export
            </h2>
            <p className="text-xs text-[#465B4C]">
              Export scoped official records in CSV or verifiable PDF order format.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2.5">
            <select
              value={reportType}
              onChange={(e) => setReportType(e.target.value)}
              aria-label="Select report dataset"
              className="tg-input w-auto text-xs"
            >
              <option value="applications">All Scoped Applications</option>
              <option value="approvals">Approved Permits</option>
              <option value="pending">Pending Applications</option>
              <option value="inspections">Field Inspections</option>
              <option value="removals">Tree Removal Verifications</option>
              <option value="plantations">Compensatory Plantations</option>
              <option value="satellite_alerts">Satellite Alerts</option>
            </select>
            <button
              type="button"
              disabled={exporting}
              onClick={() => void handleAuthenticatedExport('csv')}
              className="tg-btn-secondary text-xs"
            >
              <FileDown className="h-3.5 w-3.5" /> Export CSV
            </button>
            <button
              type="button"
              disabled={exporting}
              onClick={() => void handleAuthenticatedExport('pdf')}
              className="tg-btn-primary text-xs"
            >
              <FileDown className="h-3.5 w-3.5" /> Export PDF
            </button>
          </div>
        </div>
      )}

      {/* Chart + Taluk Table */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-5 tg-surface-card p-5 space-y-4">
          <h2 className="font-display text-base font-bold text-[#112217] flex items-center gap-2">
            <BarChart3 className="h-4 w-4 text-[#14532D]" /> Applications by Taluk
          </h2>
          {talukChartData.length === 0 ? (
            <div className="h-64 flex items-center justify-center text-xs text-[#465B4C] border border-dashed border-[#D9E2D9] rounded-lg">
              No submitted applications recorded yet.
            </div>
          ) : (
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={talukChartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E5ECE5" />
                  <XAxis dataKey="taluk" tick={{fontSize: 11, fill: '#465B4C'}} />
                  <YAxis allowDecimals={false} tick={{fontSize: 11, fill: '#465B4C'}} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#14532D" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="lg:col-span-7 tg-surface-card overflow-hidden">
          <div className="px-5 py-4 border-b border-[#D9E2D9]">
            <h2 className="font-display text-base font-bold text-[#112217]">Taluk-Wise Statutory Tally</h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-[#F5F7F4] text-[#465B4C] border-b border-[#D9E2D9]">
                <tr>
                  <th className="px-4 py-3 font-semibold">Taluk</th>
                  <th className="px-4 py-3 font-semibold text-right">Total</th>
                  <th className="px-4 py-3 font-semibold text-right">Approved</th>
                  <th className="px-4 py-3 font-semibold text-right">Pending</th>
                  <th className="px-4 py-3 font-semibold text-right">Trees</th>
                  <th className="px-4 py-3 font-semibold text-right">Saplings</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#EEF3EE]">
                {talukRows.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="px-4 py-10 text-center text-[#465B4C]">
                      No submitted applications recorded in database yet.
                    </td>
                  </tr>
                ) : (
                  talukRows.map((row) => (
                    <tr key={row.taluk} className="hover:bg-[#F5F7F4]/60">
                      <td className="px-4 py-3 font-semibold text-[#112217]">{row.taluk}</td>
                      <td className="px-4 py-3 text-right tabular-nums">{row.total_applications}</td>
                      <td className="px-4 py-3 text-right text-emerald-700 font-semibold tabular-nums">
                        {row.approved_applications}
                      </td>
                      <td className="px-4 py-3 text-right text-amber-700 tabular-nums">{row.pending_applications}</td>
                      <td className="px-4 py-3 text-right tabular-nums">{row.trees_approved}</td>
                      <td className="px-4 py-3 text-right tabular-nums">
                        {row.saplings_planted} / {row.saplings_required}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
