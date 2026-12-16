import {Camera, ClipboardCheck, FileCheck2, Satellite, Sprout, Trees, WifiOff} from 'lucide-react';
import {useCallback, useEffect, useState} from 'react';
import {Link} from 'react-router-dom';
import {useRealtimeRefresh} from '../../contexts/AuthContext';
import {api, extractApiError} from '../../services/api';
import {getPendingInspections} from '../../utils/offlineDb';

interface RecentInspection {
  id: number;
  application_code: string | null;
  species_verified: string;
  recommendation: string;
  captured_at: string;
}

export function ForestDashboard() {
  const [assignedCount, setAssignedCount] = useState(0);
  const [completedCount, setCompletedCount] = useState(0);
  const [offlineCount, setOfflineCount] = useState(0);
  const [alertCount, setAlertCount] = useState(0);
  const [recentInspections, setRecentInspections] = useState<RecentInspection[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const loadMetrics = useCallback(async () => {
    setError('');
    try {
      const [asRes, compRes, alRes, off] = await Promise.all([
        api.get('/api/inspections/assigned'),
        api.get<RecentInspection[]>('/api/inspections'),
        api.get('/api/satellite/alerts'),
        getPendingInspections(),
      ]);
      setAssignedCount(asRes.data.length);
      setCompletedCount(compRes.data.length);
      setRecentInspections(compRes.data.slice(0, 6));
      setAlertCount(alRes.data.length);
      setOfflineCount(off.length);
    } catch (err) {
      setError(extractApiError(err, 'Unable to load Forest Officer metrics.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadMetrics();
  }, [loadMetrics]);

  useRealtimeRefresh(['application', 'inspection', 'removal', 'plantation', 'satellite'], () => {
    void loadMetrics();
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-bold text-[#112217]">
            Forest Range Officer Field Command
          </h1>
          <p className="text-sm text-[#465B4C]">
            Conduct GPS-verified tree inspections (with offline IndexedDB sync), audit removals, inspect compensatory
            saplings, and verify Sentinel-2 canopy alerts.
          </p>
        </div>
        <Link to="/forest/inspections" className="tg-btn-primary text-xs shrink-0">
          Open Field Inspection Workbench
        </Link>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-800">{error}</div>
      )}

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="tg-surface-card p-4">
          <div className="flex items-center justify-between">
            <p className="text-xs font-medium text-[#465B4C]">Assigned Inspections</p>
            <ClipboardCheck className="h-4 w-4 text-[#8DA692]" />
          </div>
          <p className="mt-1.5 font-mono text-2xl font-bold text-[#14532D] tabular-nums">
            {loading ? '—' : assignedCount}
          </p>
        </div>
        <div className="tg-surface-card p-4">
          <div className="flex items-center justify-between">
            <p className="text-xs font-medium text-[#465B4C]">Completed Inspections</p>
            <Trees className="h-4 w-4 text-[#8DA692]" />
          </div>
          <p className="mt-1.5 font-mono text-2xl font-bold text-[#112217] tabular-nums">
            {loading ? '—' : completedCount}
          </p>
        </div>
        <div className="tg-surface-card p-4">
          <div className="flex items-center justify-between">
            <p className="text-xs font-medium text-[#465B4C]">Offline Queued Reports</p>
            <WifiOff className="h-4 w-4 text-[#8DA692]" />
          </div>
          <p className="mt-1.5 font-mono text-2xl font-bold text-amber-700 tabular-nums">
            {loading ? '—' : offlineCount}
          </p>
        </div>
        <div className="tg-surface-card p-4">
          <div className="flex items-center justify-between">
            <p className="text-xs font-medium text-[#465B4C]">Satellite Alerts</p>
            <Satellite className="h-4 w-4 text-[#8DA692]" />
          </div>
          <p className="mt-1.5 font-mono text-2xl font-bold text-red-700 tabular-nums">
            {loading ? '—' : alertCount}
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 text-sm">
        <Link to="/forest/inspections" className="tg-surface-interactive p-5 space-y-2">
          <ClipboardCheck className="h-5 w-5 text-[#14532D]" />
          <h2 className="font-display font-bold text-[#14532D]">Field Inspection</h2>
          <p className="text-xs text-[#465B4C]">GPS capture, camera upload &amp; offline queue sync.</p>
        </Link>
        <Link to="/forest/ai" className="tg-surface-interactive p-5 space-y-2">
          <Camera className="h-5 w-5 text-[#14532D]" />
          <h2 className="font-display font-bold text-[#14532D]">AI Visual Advisory</h2>
          <p className="text-xs text-[#465B4C]">Analyze bark/canopy photos for quality &amp; EXIF GPS.</p>
        </Link>
        <Link to="/forest/removals" className="tg-surface-interactive p-5 space-y-2">
          <FileCheck2 className="h-5 w-5 text-[#14532D]" />
          <h2 className="font-display font-bold text-[#14532D]">Removal Verification</h2>
          <p className="text-xs text-[#465B4C]">Audit actual felled tree tallies against permitted orders.</p>
        </Link>
        <Link to="/forest/plantations" className="tg-surface-interactive p-5 space-y-2">
          <Sprout className="h-5 w-5 text-[#14532D]" />
          <h2 className="font-display font-bold text-[#14532D]">Sapling Survival Audit</h2>
          <p className="text-xs text-[#465B4C]">Inspect and update compensatory sapling survival status.</p>
        </Link>
      </div>

      <div className="tg-surface-card overflow-hidden">
        <div className="px-5 py-4 border-b border-[#D9E2D9] flex items-center justify-between">
          <h2 className="font-display text-sm font-bold text-[#112217]">Recent Field Inspections</h2>
          <Link to="/forest/inspections" className="text-xs font-semibold text-[#14532D] hover:underline">
            View Workbench →
          </Link>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-[#F5F7F4] text-[#465B4C] border-b border-[#D9E2D9]">
              <tr>
                <th className="px-4 py-3 font-semibold">Application</th>
                <th className="px-4 py-3 font-semibold">Verified Species</th>
                <th className="px-4 py-3 font-semibold">Recommendation</th>
                <th className="px-4 py-3 font-semibold">Captured</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#EEF3EE]">
              {recentInspections.length === 0 ? (
                <tr>
                  <td colSpan={4} className="px-4 py-8 text-center text-[#465B4C]">
                    No completed field inspections recorded yet.
                  </td>
                </tr>
              ) : (
                recentInspections.map((ins) => (
                  <tr key={ins.id} className="hover:bg-[#F5F7F4]/60">
                    <td className="px-4 py-3 font-mono font-semibold text-[#14532D]">
                      {ins.application_code || `#${ins.id}`}
                    </td>
                    <td className="px-4 py-3 text-[#112217]">{ins.species_verified}</td>
                    <td className="px-4 py-3 font-semibold">{ins.recommendation.replace(/_/g, ' ')}</td>
                    <td className="px-4 py-3 font-mono text-[#465B4C] tabular-nums">
                      {new Date(ins.captured_at).toLocaleString()}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
