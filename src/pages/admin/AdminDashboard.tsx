import {Activity, ArrowRight, FileCheck2, FileSpreadsheet, ShieldCheck, Trees, Users} from 'lucide-react';
import {useCallback, useEffect, useState} from 'react';
import {Link} from 'react-router-dom';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {useRealtimeRefresh} from '../../contexts/AuthContext';
import {api, extractApiError} from '../../services/api';

interface AdminAnalytics {
  mode: string;
  kpis: {
    total_applications: number;
    approved_applications: number;
    pending_applications: number;
    rejected_applications: number;
    trees_approved_for_removal: number;
    verified_removals: number;
    saplings_required: number;
    saplings_planted: number;
    verified_living_saplings: number;
    verified_survival_rate_pct: number | null;
    satellite_alerts: number;
  };
  charts: {
    monthly_applications: {month: string; applications: number}[];
    by_taluk: {taluk: string; count: number}[];
    by_species: {species: string; trees: number}[];
    by_land_classification: {classification: string; count: number}[];
    pending_by_stage: {stage: string; count: number}[];
  };
}

const CHART_COLORS = ['#14532D', '#047857', '#15803D', '#34D399', '#D97706', '#64748B'];

function ChartEmptyState({message}: {message: string}) {
  return (
    <div className="flex h-64 items-center justify-center rounded-lg border border-dashed border-[#D9E2D9] bg-[#F5F7F4]/60 px-6 text-center text-xs text-[#465B4C]">
      {message}
    </div>
  );
}

export function AdminDashboard() {
  const [data, setData] = useState<AdminAnalytics | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const loadAnalytics = useCallback(async () => {
    setError('');
    try {
      const res = await api.get<AdminAnalytics>('/api/analytics/dashboard?mode=LIVE');
      setData(res.data);
    } catch (err) {
      setError(extractApiError(err, 'Unable to load district analytics.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAnalytics();
  }, [loadAnalytics]);

  useRealtimeRefresh(['application', 'inspection', 'removal', 'plantation', 'satellite', 'admin'], () => {
    loadAnalytics();
  });

  const k = data?.kpis;
  const primaryCards = [
    {label: 'Total Applications', value: k?.total_applications ?? 0},
    {label: 'Approved Permits', value: k?.approved_applications ?? 0},
    {label: 'Pending Review', value: k?.pending_applications ?? 0},
    {label: 'Rejected', value: k?.rejected_applications ?? 0},
    {label: 'Trees Permitted', value: k?.trees_approved_for_removal ?? 0},
  ];
  const complianceCards = [
    {label: 'Verified Removals', value: k?.verified_removals ?? 0},
    {label: 'Saplings Required', value: k?.saplings_required ?? 0},
    {label: 'Saplings Planted', value: k?.saplings_planted ?? 0},
    {label: 'Verified Living Saplings', value: k?.verified_living_saplings ?? 0},
    {label: 'Satellite Alerts', value: k?.satellite_alerts ?? 0},
  ];

  const talukData = data?.charts.by_taluk || [];
  const speciesData = data?.charts.by_species || [];
  const landData = data?.charts.by_land_classification || [];
  const stageData = data?.charts.pending_by_stage || [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="font-mono text-xs font-semibold uppercase tracking-wider text-[#047857]">
            Sub-Division System Control
          </p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-[#112217]">
            District Administration &amp; Analytics Console
          </h1>
          <p className="mt-1 text-sm text-[#465B4C]">
            Live revenue subdivision metrics, workflow distribution, and compensatory compliance across Padmanabhapuram.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Link to="/admin/users" className="tg-btn-secondary text-xs">
            <Users className="h-3.5 w-3.5 text-[#14532D]" />
            Manage Officials
          </Link>
          <Link to="/admin/applications" className="tg-btn-secondary text-xs">
            <FileCheck2 className="h-3.5 w-3.5 text-[#14532D]" />
            Assign Officers
          </Link>
          <Link to="/admin/integrations" className="tg-btn-primary text-xs">
            <Activity className="h-3.5 w-3.5" />
            Integration Health
          </Link>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          {error}
        </div>
      )}

      {/* Primary KPI Grid */}
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-5">
        {primaryCards.map((c) => (
          <div key={c.label} className="tg-surface-card p-4">
            <p className="text-xs font-medium text-[#465B4C]">{c.label}</p>
            <p className="mt-2 font-mono text-2xl font-bold text-[#14532D] tabular-nums">
              {loading ? '—' : c.value.toLocaleString()}
            </p>
          </div>
        ))}
      </div>

      {/* Compliance & Monitoring KPI Grid */}
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-5">
        {complianceCards.map((c) => (
          <div key={c.label} className="tg-surface-card bg-[#F5F7F4]/60 p-4">
            <p className="text-xs font-medium text-[#465B4C]">{c.label}</p>
            <p className="mt-2 font-mono text-2xl font-bold text-[#112217] tabular-nums">
              {loading ? '—' : c.value.toLocaleString()}
            </p>
          </div>
        ))}
      </div>

      {/* Quick Console Navigation Cards */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <Link to="/admin/workflows" className="tg-surface-interactive flex items-center justify-between p-4">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-[#14532D]/10 text-[#14532D]">
              <ShieldCheck className="h-5 w-5" />
            </div>
            <div>
              <p className="text-sm font-semibold text-[#112217]">Workflow Rules &amp; Parameters</p>
              <p className="text-xs text-[#465B4C]">Approval stages, authority routing &amp; ratios</p>
            </div>
          </div>
          <ArrowRight className="h-4 w-4 text-[#465B4C]" />
        </Link>

        <Link to="/admin/gis" className="tg-surface-interactive flex items-center justify-between p-4">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-[#14532D]/10 text-[#14532D]">
              <Trees className="h-5 w-5" />
            </div>
            <div>
              <p className="text-sm font-semibold text-[#112217]">GIS Cadastral Layers</p>
              <p className="text-xs text-[#465B4C]">FMB polygons &amp; forest fringe boundaries</p>
            </div>
          </div>
          <ArrowRight className="h-4 w-4 text-[#465B4C]" />
        </Link>

        <Link to="/reports" className="tg-surface-interactive flex items-center justify-between p-4">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-[#14532D]/10 text-[#14532D]">
              <FileSpreadsheet className="h-5 w-5" />
            </div>
            <div>
              <p className="text-sm font-semibold text-[#112217]">District Statutory Reports</p>
              <p className="text-xs text-[#465B4C]">Download authenticated CSV &amp; PDF exports</p>
            </div>
          </div>
          <ArrowRight className="h-4 w-4 text-[#465B4C]" />
        </Link>
      </div>

      {/* Live Recharts Analytics */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="tg-surface-card p-5">
          <h2 className="mb-4 text-sm font-semibold text-[#112217]">Applications by Taluk</h2>
          {talukData.length === 0 ? (
            <ChartEmptyState message="No taluk application records have been submitted yet." />
          ) : (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={talukData}>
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

        <div className="tg-surface-card p-5">
          <h2 className="mb-4 text-sm font-semibold text-[#112217]">Tree Species Requested (Total Trees)</h2>
          {speciesData.length === 0 ? (
            <ChartEmptyState message="No tree species breakdown available until applications are filed." />
          ) : (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={speciesData} layout="vertical">
                  <CartesianGrid strokeDasharray="3 3" stroke="#E5ECE5" />
                  <XAxis type="number" allowDecimals={false} tick={{fontSize: 11, fill: '#465B4C'}} />
                  <YAxis type="category" dataKey="species" width={130} tick={{fontSize: 11, fill: '#465B4C'}} />
                  <Tooltip />
                  <Bar dataKey="trees" fill="#047857" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="tg-surface-card p-5">
          <h2 className="mb-4 text-sm font-semibold text-[#112217]">Land Classification Distribution</h2>
          {landData.length === 0 ? (
            <ChartEmptyState message="Land classification statistics will populate as applications are filed." />
          ) : (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={landData}
                    dataKey="count"
                    nameKey="classification"
                    cx="50%"
                    cy="50%"
                    outerRadius={85}
                    label
                  >
                    {landData.map((_, idx) => (
                      <Cell key={idx} fill={CHART_COLORS[idx % CHART_COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="tg-surface-card p-5">
          <h2 className="mb-4 text-sm font-semibold text-[#112217]">Active Workflow Stage Queue</h2>
          {stageData.length === 0 ? (
            <ChartEmptyState message="No applications are currently pending in an officer review queue." />
          ) : (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={stageData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E5ECE5" />
                  <XAxis dataKey="stage" tick={{fontSize: 10, fill: '#465B4C'}} />
                  <YAxis allowDecimals={false} tick={{fontSize: 11, fill: '#465B4C'}} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#15803D" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
