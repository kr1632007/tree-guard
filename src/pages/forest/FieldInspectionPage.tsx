import {Camera, Crosshair, RefreshCw, Upload, X} from 'lucide-react';
import {FormEvent, useCallback, useEffect, useState} from 'react';
import {useRealtimeRefresh} from '../../contexts/AuthContext';
import {useOnlineStatus} from '../../hooks/useOnlineStatus';
import {api, downloadPrivateFile, extractApiError} from '../../services/api';
import {
  getPendingInspections,
  OfflineInspectionRecord,
  queueOfflineInspection,
  syncPendingInspections,
} from '../../utils/offlineDb';

interface AssignedInspection {
  application_id: number;
  application_code: string;
  latitude: number;
  longitude: number;
  village: string;
  taluk: string;
  survey_number: string;
  species: string;
  total_trees: number;
  applicant_name: string;
}

interface CompletedInspection {
  id: number;
  application_id: number;
  application_code: string | null;
  inspector_name: string;
  gps_latitude: number;
  gps_longitude: number;
  species_verified: string;
  recommendation: string;
  remarks: string;
  captured_at: string;
  photos: {id: number; original_filename: string; url: string}[];
}

export function FieldInspectionPage() {
  const isOnline = useOnlineStatus();
  const [tab, setTab] = useState<'ASSIGNED' | 'HISTORY'>('ASSIGNED');
  const [assigned, setAssigned] = useState<AssignedInspection[]>([]);
  const [history, setHistory] = useState<CompletedInspection[]>([]);
  const [pendingOffline, setPendingOffline] = useState<OfflineInspectionRecord[]>([]);
  const [selected, setSelected] = useState<AssignedInspection | null>(null);

  const [lat, setLat] = useState('8.2512');
  const [lng, setLng] = useState('77.3264');
  const [accuracy, setAccuracy] = useState<number | undefined>(undefined);
  const [speciesVerified, setSpeciesVerified] = useState('');
  const [healthObs, setHealthObs] = useState('');
  const [landObs, setLandObs] = useState('');
  const [remarks, setRemarks] = useState('');
  const [recommendation, setRecommendation] = useState<OfflineInspectionRecord['recommendation']>('APPROVE_WITH_CONDITIONS');
  const [photos, setPhotos] = useState<File[]>([]);
  const [forwardAfterSubmit, setForwardAfterSubmit] = useState(true);
  const [statusMsg, setStatusMsg] = useState('');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const loadAll = useCallback(async () => {
    setError('');
    try {
      const off = await getPendingInspections();
      setPendingOffline(off);
      if (isOnline) {
        const [asRes, histRes] = await Promise.all([
          api.get<AssignedInspection[]>('/api/inspections/assigned'),
          api.get<CompletedInspection[]>('/api/inspections'),
        ]);
        setAssigned(asRes.data);
        setHistory(histRes.data);
      }
    } catch (err) {
      setError(extractApiError(err, 'Unable to load assigned field inspections.'));
    }
  }, [isOnline]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  useRealtimeRefresh(['application', 'inspection'], () => {
    void loadAll();
  });

  const handleSync = useCallback(async () => {
    if (!isOnline) return;
    try {
      const res = await syncPendingInspections();
      if (res.synced > 0) {
        setStatusMsg(`Synchronized ${res.synced} offline field inspection(s) to server.`);
        await loadAll();
      }
    } catch (err) {
      setError(extractApiError(err, 'Offline queue synchronization failed.'));
    }
  }, [isOnline, loadAll]);

  useEffect(() => {
    if (isOnline && pendingOffline.length > 0) {
      void handleSync();
    }
  }, [isOnline, pendingOffline.length, handleSync]);

  const captureGps = () => {
    if (!navigator.geolocation) return;
    navigator.geolocation.getCurrentPosition((pos) => {
      setLat(pos.coords.latitude.toFixed(6));
      setLng(pos.coords.longitude.toFixed(6));
      setAccuracy(Math.round(pos.coords.accuracy));
    });
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!selected) return;
    setError('');
    setSubmitting(true);

    const submissionUuid = crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random()}`;
    const capturedAt = new Date().toISOString();

    try {
      if (!isOnline) {
        await queueOfflineInspection({
          client_submission_uuid: submissionUuid,
          application_id: selected.application_id,
          application_code: selected.application_code,
          gps_latitude: Number(lat),
          gps_longitude: Number(lng),
          gps_accuracy_meters: accuracy,
          species_verified: speciesVerified,
          health_observations: healthObs,
          land_observations: landObs,
          remarks,
          recommendation,
          captured_at: capturedAt,
          photo_blobs: photos.map((f) => ({name: f.name, type: f.type, data: f})),
        });
        setStatusMsg(
          `Saved offline in IndexedDB for ${selected.application_code}. Will sync automatically when connectivity returns.`
        );
        setSelected(null);
        setPhotos([]);
        await loadAll();
        return;
      }

      const res = await api.post('/api/inspections', {
        application_id: selected.application_id,
        client_submission_uuid: submissionUuid,
        gps_latitude: Number(lat),
        gps_longitude: Number(lng),
        gps_accuracy_meters: accuracy,
        species_verified: speciesVerified,
        health_observations: healthObs,
        land_observations: landObs,
        remarks,
        recommendation,
        captured_at: capturedAt,
      });
      const insId = res.data.id;
      for (const file of photos) {
        const fd = new FormData();
        fd.append('file', file);
        await api.post(`/api/inspections/${insId}/photos`, fd);
      }
      if (forwardAfterSubmit) {
        await api.post(`/api/applications/${selected.application_id}/workflow`, {
          action: 'FORWARD',
          remarks: `Field Inspection (${recommendation}): ${remarks}`,
        });
      }
      setStatusMsg(`Field inspection submitted for ${selected.application_code}.`);
      setSelected(null);
      setPhotos([]);
      setHealthObs('');
      setLandObs('');
      setRemarks('');
      await loadAll();
    } catch (err) {
      setError(extractApiError(err, 'Failed to submit field inspection report.'));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6 pb-20">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-bold text-[#112217]">
            Field Inspection Workbench
          </h1>
          <p className="text-sm text-[#465B4C]">
            Capture on-site GPS coordinates and camera evidence. Queues automatically in IndexedDB when offline.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {pendingOffline.length > 0 && (
            <button
              type="button"
              onClick={handleSync}
              disabled={!isOnline}
              className="inline-flex items-center gap-2 rounded-lg border border-amber-300 bg-amber-50 px-3.5 py-2 text-xs font-semibold text-amber-900 disabled:opacity-50"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Sync {pendingOffline.length} Pending Offline Report(s)
            </button>
          )}
          <div className="flex rounded-lg border border-[#D9E2D9] bg-white p-0.5 text-xs font-semibold">
            <button
              type="button"
              onClick={() => setTab('ASSIGNED')}
              className={`rounded-md px-3 py-1.5 ${tab === 'ASSIGNED' ? 'bg-[#14532D] text-white' : 'text-[#465B4C]'}`}
            >
              Assigned ({assigned.length})
            </button>
            <button
              type="button"
              onClick={() => setTab('HISTORY')}
              className={`rounded-md px-3 py-1.5 ${tab === 'HISTORY' ? 'bg-[#14532D] text-white' : 'text-[#465B4C]'}`}
            >
              Submitted ({history.length})
            </button>
          </div>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-800">{error}</div>
      )}

      {statusMsg && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs text-emerald-900">
          {statusMsg}
        </div>
      )}

      {tab === 'ASSIGNED' ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {assigned.length === 0 ? (
            <div className="col-span-full tg-surface-card p-8 text-center text-sm text-[#465B4C]">
              No applications currently awaiting Forest Officer field inspection.
            </div>
          ) : (
            assigned.map((item) => (
              <div key={item.application_id} className="tg-surface-interactive p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <span className="font-mono font-bold text-[#14532D]">{item.application_code}</span>
                  <span className="text-xs font-semibold text-[#465B4C] tabular-nums">{item.total_trees} tree(s)</span>
                </div>
                <div className="text-xs text-[#465B4C] space-y-1">
                  <p><strong>Applicant:</strong> {item.applicant_name}</p>
                  <p><strong>Species:</strong> {item.species}</p>
                  <p><strong>Location:</strong> {item.village}, {item.taluk} · Sy. {item.survey_number}</p>
                  <p className="font-mono">GPS: {item.latitude}, {item.longitude}</p>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    setSelected(item);
                    setSpeciesVerified(item.species);
                    setLat(String(item.latitude));
                    setLng(String(item.longitude));
                  }}
                  className="tg-btn-primary w-full min-h-[44px]"
                >
                  Start Field Inspection
                </button>
              </div>
            ))
          )}
        </div>
      ) : (
        <div className="tg-surface-card overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-[#F5F7F4] text-[#465B4C] border-b border-[#D9E2D9]">
              <tr>
                <th className="px-4 py-3 font-semibold">Application</th>
                <th className="px-4 py-3 font-semibold">Inspector</th>
                <th className="px-4 py-3 font-semibold">Species Verified</th>
                <th className="px-4 py-3 font-semibold">Recommendation</th>
                <th className="px-4 py-3 font-semibold">GPS &amp; Photos</th>
                <th className="px-4 py-3 font-semibold">Captured</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#EEF3EE]">
              {history.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-8 text-center text-[#465B4C]">
                    No submitted inspections found.
                  </td>
                </tr>
              ) : (
                history.map((h) => (
                  <tr key={h.id} className="hover:bg-[#F5F7F4]/60">
                    <td className="px-4 py-3 font-mono font-semibold text-[#14532D]">{h.application_code}</td>
                    <td className="px-4 py-3">{h.inspector_name}</td>
                    <td className="px-4 py-3">{h.species_verified}</td>
                    <td className="px-4 py-3 font-semibold">{h.recommendation.replace(/_/g, ' ')}</td>
                    <td className="px-4 py-3">
                      <span className="font-mono block text-[11px]">{h.gps_latitude}, {h.gps_longitude}</span>
                      {h.photos.map((p) => (
                        <button
                          key={p.id}
                          type="button"
                          onClick={() => downloadPrivateFile(p.url, p.original_filename)}
                          className="text-[11px] text-[#14532D] underline mr-2"
                        >
                          {p.original_filename}
                        </button>
                      ))}
                    </td>
                    <td className="px-4 py-3 font-mono tabular-nums">
                      {new Date(h.captured_at).toLocaleString()}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      )}

      {selected && (
        <form onSubmit={handleSubmit} className="tg-surface-card p-6 space-y-4">
          <div className="flex items-center justify-between border-b border-[#D9E2D9] pb-3">
            <h2 className="font-mono text-lg font-bold text-[#14532D]">
              Inspecting {selected.application_code}
            </h2>
            <button
              type="button"
              onClick={() => setSelected(null)}
              className="rounded-md border border-[#D9E2D9] p-1 text-[#465B4C] hover:bg-[#F5F7F4]"
              aria-label="Cancel inspection"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div>
              <label className="block text-xs font-semibold text-[#374B3C] mb-1">Current GPS Latitude</label>
              <input type="text" required value={lat} onChange={(e) => setLat(e.target.value)} className="tg-input font-mono" />
            </div>
            <div>
              <label className="block text-xs font-semibold text-[#374B3C] mb-1">Current GPS Longitude</label>
              <input type="text" required value={lng} onChange={(e) => setLng(e.target.value)} className="tg-input font-mono" />
            </div>
            <div className="flex items-end">
              <button type="button" onClick={captureGps} className="tg-btn-secondary w-full min-h-[42px] text-xs">
                <Crosshair className="h-4 w-4 text-[#14532D]" />
                Capture Device GPS {accuracy ? `(±${accuracy}m)` : ''}
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-sm">
            <div>
              <label className="block text-xs font-semibold text-[#374B3C] mb-1">Verified Tree Species *</label>
              <input type="text" required value={speciesVerified} onChange={(e) => setSpeciesVerified(e.target.value)} className="tg-input" />
            </div>
            <div>
              <label className="block text-xs font-semibold text-[#374B3C] mb-1">Recommendation *</label>
              <select value={recommendation} onChange={(e) => setRecommendation(e.target.value as OfflineInspectionRecord['recommendation'])} className="tg-input">
                <option value="APPROVE">APPROVE</option>
                <option value="APPROVE_WITH_CONDITIONS">APPROVE WITH CONDITIONS</option>
                <option value="REJECT">REJECT</option>
                <option value="CLARIFICATION">REQUEST CLARIFICATION</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-[#374B3C] mb-1">Tree Health &amp; Risk Observations *</label>
              <textarea rows={2} required value={healthObs} onChange={(e) => setHealthObs(e.target.value)} className="tg-input" />
            </div>
            <div>
              <label className="block text-xs font-semibold text-[#374B3C] mb-1">Land &amp; Boundary Observations *</label>
              <textarea rows={2} required value={landObs} onChange={(e) => setLandObs(e.target.value)} className="tg-input" />
            </div>
            <div className="sm:col-span-2">
              <label className="block text-xs font-semibold text-[#374B3C] mb-1">Inspection Remarks *</label>
              <input type="text" required value={remarks} onChange={(e) => setRemarks(e.target.value)} className="tg-input" />
            </div>
          </div>

          <div>
            <label className="inline-flex min-h-[44px] cursor-pointer items-center gap-2 rounded-lg border border-[#D9E2D9] bg-[#F5F7F4] px-4 py-2 text-xs font-semibold text-[#14532D] hover:bg-[#E7EFE7]">
              <Camera className="h-4 w-4" />
              <span>Capture / Attach Field Photos ({photos.length} selected)</span>
              <input type="file" accept="image/*" capture="environment" multiple className="hidden" onChange={(e) => setPhotos(Array.from(e.target.files || []))} />
            </label>
          </div>

          {isOnline && (
            <label className="flex items-center gap-2 text-xs text-[#374B3C]">
              <input type="checkbox" checked={forwardAfterSubmit} onChange={(e) => setForwardAfterSubmit(e.target.checked)} />
              Forward application to Sub-Collector decision stage immediately after inspection
            </label>
          )}

          <button type="submit" disabled={submitting} className="tg-btn-primary min-h-[46px]">
            <Upload className="h-4 w-4" />
            {submitting ? 'Submitting...' : isOnline ? 'Submit Inspection Report' : 'Save Offline to Device Queue'}
          </button>
        </form>
      )}
    </div>
  );
}
