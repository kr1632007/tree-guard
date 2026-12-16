import {Crosshair, FileDown, Search} from 'lucide-react';
import {FormEvent, useCallback, useEffect, useMemo, useState} from 'react';
import {StatusText} from '../../components/StatusText';
import {useAuth, useRealtimeRefresh} from '../../contexts/AuthContext';
import {api, downloadPrivateFile, extractApiError} from '../../services/api';

interface RemovalRow {
  id: number;
  application_id: number;
  application_code: string;
  village: string;
  approved_count: number;
  approved_species: string;
  approval_conditions: string;
  actual_removed_count: number | null;
  removal_date: string | null;
  compliance_status: string;
  mismatch_flagged: boolean;
  remarks: string | null;
  evidence: {id: number; phase: string; original_filename: string; url?: string}[];
}

export function RemovalMonitoringPanel() {
  const {user} = useAuth();
  const [rows, setRows] = useState<RemovalRow[]>([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [selected, setSelected] = useState<RemovalRow | null>(null);
  const [actualCount, setActualCount] = useState('1');
  const [removalDate, setRemovalDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [lat, setLat] = useState('8.2512');
  const [lng, setLng] = useState('77.3264');
  const [remarks, setRemarks] = useState('');
  const [evidencePhase, setEvidencePhase] = useState<'BEFORE' | 'AFTER'>('AFTER');
  const [evidenceFile, setEvidenceFile] = useState<File | null>(null);
  const [recordingRemoval, setRecordingRemoval] = useState(false);

  const [verifyTarget, setVerifyTarget] = useState<RemovalRow | null>(null);
  const [verifyCompliant, setVerifyCompliant] = useState(true);
  const [verifyRemarks, setVerifyRemarks] = useState('');
  const [verifyingRemoval, setVerifyingRemoval] = useState(false);

  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  const isOfficer = user?.roles.some((r) => ['FOREST_OFFICER', 'ADMIN', 'VAO', 'TAHSILDAR'].includes(r));

  const loadRows = useCallback(async () => {
    setError('');
    try {
      const res = await api.get<RemovalRow[]>('/api/removals?mode=LIVE');
      setRows(res.data);
    } catch (err) {
      setError(extractApiError(err, 'Unable to load tree removal records.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadRows();
  }, [loadRows]);

  useRealtimeRefresh(['removal', 'application'], () => {
    loadRows();
  });

  const filteredRows = useMemo(() => {
    if (!searchQuery.trim()) return rows;
    const q = searchQuery.toLowerCase();
    return rows.filter((r) =>
      `${r.application_code} ${r.approved_species} ${r.village} ${r.compliance_status}`.toLowerCase().includes(q)
    );
  }, [rows, searchQuery]);

  const handleCaptureGps = () => {
    if (!navigator.geolocation) return;
    navigator.geolocation.getCurrentPosition((pos) => {
      setLat(pos.coords.latitude.toFixed(6));
      setLng(pos.coords.longitude.toFixed(6));
    });
  };

  const handleRecord = async (e: FormEvent) => {
    e.preventDefault();
    if (!selected) return;
    setError('');
    setRecordingRemoval(true);
    try {
      if (evidenceFile) {
        const fd = new FormData();
        fd.append('phase', evidencePhase);
        fd.append('file', evidenceFile);
        await api.post(`/api/removals/${selected.application_id}/evidence`, fd);
      }
      const res = await api.post(`/api/removals/${selected.application_id}/record`, {
        actual_removed_count: Number(actualCount),
        removal_date: removalDate ? `${removalDate}T09:00:00Z` : undefined,
        gps_latitude: Number(lat),
        gps_longitude: Number(lng),
        remarks,
      });
      setMessage(`Removal updated: ${res.data.status}${res.data.mismatch_flagged ? ' (COUNT MISMATCH FLAGGED)' : ''}`);
      setSelected(null);
      setEvidenceFile(null);
      setRemarks('');
      await loadRows();
    } catch (err) {
      setError(extractApiError(err, 'Failed to record removal update.'));
    } finally {
      setRecordingRemoval(false);
    }
  };

  const handleVerifySubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!verifyTarget) return;
    setError('');
    setVerifyingRemoval(true);
    try {
      const fd = new FormData();
      fd.append('compliant', String(verifyCompliant));
      fd.append(
        'remarks',
        verifyRemarks.trim() ||
          (verifyCompliant ? 'Verified compliant removal on-site.' : 'Flagged removal discrepancy.')
      );
      const res = await api.post(`/api/removals/${verifyTarget.application_id}/verify`, fd);
      setMessage(`Verification recorded for ${verifyTarget.application_code}: ${res.data.compliance_status}`);
      setVerifyTarget(null);
      setVerifyRemarks('');
      await loadRows();
    } catch (err) {
      setError(extractApiError(err, 'Failed to verify removal record.'));
    } finally {
      setVerifyingRemoval(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="font-mono text-xs font-semibold uppercase tracking-wider text-[#047857]">
            Post-Approval Compliance Verification
          </p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-[#112217]">
            Tree Removal Monitoring &amp; Verification
          </h1>
          <p className="mt-1 text-sm text-[#465B4C]">
            Tracks approved felling permits, before/after photographic evidence, stump verification, and quantity mismatch alerts.
          </p>
        </div>

        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#465B4C]" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search ID, species, status..."
            className="tg-input w-64 pl-9"
          />
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">{error}</div>
      )}

      {message && (
        <div className="rounded-lg border border-[#D9E2D9] bg-[#F5F7F4] px-4 py-3 text-sm font-medium text-[#14532D]">
          {message}
        </div>
      )}

      <div className="tg-surface-card overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-[#D9E2D9] bg-[#F5F7F4] text-xs font-semibold text-[#465B4C]">
            <tr>
              <th className="px-4 py-3">Application ID</th>
              <th className="px-4 py-3">Species &amp; Village</th>
              <th className="px-4 py-3 text-right">Approved</th>
              <th className="px-4 py-3 text-right">Actual</th>
              <th className="px-4 py-3">Evidence</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#D9E2D9]">
            {loading ? (
              <tr>
                <td colSpan={7} className="px-4 py-8 text-center text-[#465B4C]">
                  Loading removal records...
                </td>
              </tr>
            ) : filteredRows.length === 0 ? (
              <tr>
                <td colSpan={7} className="px-4 py-8 text-center text-[#465B4C]">
                  No approved removal records yet. Approved permits automatically appear here for compliance tracking.
                </td>
              </tr>
            ) : (
              filteredRows.map((r) => (
                <tr key={r.id} className="transition-colors hover:bg-[#F5F7F4]/70">
                  <td className="px-4 py-3 font-mono font-semibold text-[#14532D]">{r.application_code}</td>
                  <td className="px-4 py-3">
                    <p className="font-medium text-[#112217]">{r.approved_species}</p>
                    <p className="text-xs text-[#465B4C]">{r.village}</p>
                  </td>
                  <td className="px-4 py-3 text-right font-mono tabular-nums">{r.approved_count}</td>
                  <td className="px-4 py-3 text-right font-mono tabular-nums">
                    {r.actual_removed_count ?? '—'}
                  </td>
                  <td className="px-4 py-3 text-xs">
                    {r.evidence.length === 0 ? (
                      <span className="text-[#465B4C]">0 files</span>
                    ) : (
                      <div className="flex flex-wrap gap-1.5">
                        {r.evidence.map((ev) => (
                          <button
                            key={ev.id}
                            type="button"
                            onClick={() =>
                              downloadPrivateFile(
                                ev.url || `/api/files/removal_evidence/${ev.id}`,
                                ev.original_filename
                              )
                            }
                            className="tg-btn-secondary inline-flex items-center gap-1 px-2 py-0.5 text-[11px] text-[#14532D]"
                          >
                            <FileDown className="h-3 w-3" />
                            {ev.phase}
                          </button>
                        ))}
                      </div>
                    )}
                  </td>
                  <td className="px-4 py-3">
                    <StatusText status={r.compliance_status} />
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <button
                        type="button"
                        onClick={() => {
                          setSelected(r);
                          setActualCount(String(r.actual_removed_count ?? r.approved_count));
                          setRemovalDate(r.removal_date ? r.removal_date.slice(0, 10) : new Date().toISOString().slice(0, 10));
                        }}
                        className="tg-btn-secondary px-2.5 py-1 text-xs text-[#14532D]"
                      >
                        Record / Evidence
                      </button>
                      {isOfficer && (
                        <button
                          type="button"
                          onClick={() => {
                            setVerifyTarget(r);
                            setVerifyCompliant(!r.mismatch_flagged);
                            setVerifyRemarks(r.remarks || '');
                          }}
                          className="tg-btn-primary px-2.5 py-1 text-xs"
                        >
                          Verify
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {selected && (
        <form onSubmit={handleRecord} className="tg-surface-card space-y-4 p-6">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-base font-semibold text-[#112217]">
              Record Removal &amp; Evidence — <span className="font-mono text-[#14532D]">{selected.application_code}</span> (Permitted: {selected.approved_count})
            </h2>
            <button type="button" onClick={handleCaptureGps} className="tg-btn-secondary px-3 py-1.5 text-xs text-[#14532D]">
              <Crosshair className="h-3.5 w-3.5" />
              Capture Device GPS
            </button>
          </div>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-5">
            <div>
              <label className="mb-1 block text-xs text-[#465B4C]">Actual Trees Removed</label>
              <input
                type="number"
                min={0}
                required
                value={actualCount}
                onChange={(e) => setActualCount(e.target.value)}
                className="tg-input font-mono"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs text-[#465B4C]">Removal Date</label>
              <input
                type="date"
                value={removalDate}
                onChange={(e) => setRemovalDate(e.target.value)}
                className="tg-input"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs text-[#465B4C]">GPS Latitude</label>
              <input type="text" required value={lat} onChange={(e) => setLat(e.target.value)} className="tg-input font-mono" />
            </div>
            <div>
              <label className="mb-1 block text-xs text-[#465B4C]">GPS Longitude</label>
              <input type="text" required value={lng} onChange={(e) => setLng(e.target.value)} className="tg-input font-mono" />
            </div>
            <div>
              <label className="mb-1 block text-xs text-[#465B4C]">Photo Phase</label>
              <select
                value={evidencePhase}
                onChange={(e) => setEvidencePhase(e.target.value as 'BEFORE' | 'AFTER')}
                className="tg-input"
              >
                <option value="BEFORE">BEFORE REMOVAL</option>
                <option value="AFTER">AFTER REMOVAL</option>
              </select>
            </div>
          </div>
          <div>
            <label className="mb-1 block text-xs text-[#465B4C]">Upload Evidence Photo (optional)</label>
            <input type="file" accept="image/*" onChange={(e) => setEvidenceFile(e.target.files?.[0] || null)} className="text-xs" />
          </div>
          <div>
            <label className="mb-1 block text-xs text-[#465B4C]">Remarks</label>
            <input type="text" value={remarks} onChange={(e) => setRemarks(e.target.value)} className="tg-input" />
          </div>
          <div className="flex gap-3">
            <button type="submit" disabled={recordingRemoval} className="tg-btn-primary">
              {recordingRemoval ? 'Saving...' : 'Save Removal Record'}
            </button>
            <button type="button" onClick={() => setSelected(null)} className="tg-btn-secondary">
              Cancel
            </button>
          </div>
        </form>
      )}

      {verifyTarget && (
        <form onSubmit={handleVerifySubmit} className="tg-surface-card space-y-4 p-6">
          <h2 className="text-base font-semibold text-[#112217]">
            Officer Compliance Verification —{' '}
            <span className="font-mono text-[#14532D]">{verifyTarget.application_code}</span> (Removed{' '}
            {verifyTarget.actual_removed_count ?? '—'} / {verifyTarget.approved_count})
          </h2>
          <div className="grid grid-cols-1 gap-4 text-sm sm:grid-cols-3">
            <div>
              <label className="mb-1 block text-xs text-[#465B4C]">Compliance Finding</label>
              <select
                value={verifyCompliant ? 'COMPLIANT' : 'NON_COMPLIANT'}
                onChange={(e) => setVerifyCompliant(e.target.value === 'COMPLIANT')}
                className="tg-input"
              >
                <option value="COMPLIANT">VERIFIED COMPLIANT</option>
                <option value="NON_COMPLIANT">NON-COMPLIANT / MISMATCH</option>
              </select>
            </div>
            <div className="sm:col-span-2">
              <label className="mb-1 block text-xs text-[#465B4C]">Verification Remarks *</label>
              <input
                type="text"
                required
                minLength={3}
                value={verifyRemarks}
                onChange={(e) => setVerifyRemarks(e.target.value)}
                placeholder="Stump count and site boundaries verified..."
                className="tg-input"
              />
            </div>
          </div>
          <div className="flex gap-3">
            <button type="submit" disabled={verifyingRemoval} className="tg-btn-primary">
              {verifyingRemoval ? 'Recording...' : 'Confirm Verification'}
            </button>
            <button type="button" onClick={() => setVerifyTarget(null)} className="tg-btn-secondary">
              Cancel
            </button>
          </div>
        </form>
      )}
    </div>
  );
}
