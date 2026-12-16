import {Plus, Satellite, Upload} from 'lucide-react';
import {FormEvent, useCallback, useEffect, useState} from 'react';
import {StatusText} from '../../components/StatusText';
import {useAuth, useRealtimeRefresh} from '../../contexts/AuthContext';
import {api, extractApiError} from '../../services/api';

interface SatStatus {
  copernicus_cdse_configured: boolean;
  copernicus_cdse_status?: string;
  google_earth_engine_configured: boolean;
  google_earth_engine_status?: string;
  live_raster_upload_supported: boolean;
  status: string;
  setup_instructions: string;
}

interface SatArea {
  id: number;
  name: string;
  taluk: string;
  mode: string;
}

interface SatAlert {
  id: number;
  mode: string;
  title: string;
  severity: string;
  latitude: number;
  longitude: number;
  alert_status: string;
  area_name: string;
  taluk: string;
  verification_notes: string | null;
  change_result: {
    classification_label: string;
    ndvi_delta_mean: number;
    potential_change_area_ha: number;
    caveat_notice: string;
    before_date: string | null;
    before_ndvi_mean: number | null;
    before_is_real: boolean;
    after_date: string | null;
    after_ndvi_mean: number | null;
    after_is_real: boolean;
  } | null;
}

const DEFAULT_POLYGON_TEXT = JSON.stringify(
  [
    [77.30, 8.44],
    [77.31, 8.44],
    [77.31, 8.45],
    [77.30, 8.45],
    [77.30, 8.44],
  ],
  null,
  2
);

export function SatelliteMonitoringPanel() {
  const {user} = useAuth();
  const [statusInfo, setStatusInfo] = useState<SatStatus | null>(null);
  const [areas, setAreas] = useState<SatArea[]>([]);
  const [alerts, setAlerts] = useState<SatAlert[]>([]);
  const [selectedAreaId, setSelectedAreaId] = useState<string>('');

  const [areaName, setAreaName] = useState('');
  const [areaTaluk, setAreaTaluk] = useState('Kalkulam');
  const [areaCoordsText, setAreaCoordsText] = useState(DEFAULT_POLYGON_TEXT);
  const [creatingArea, setCreatingArea] = useState(false);
  const [areaMsg, setAreaMsg] = useState('');

  const [beforeDate, setBeforeDate] = useState('2026-10-01');
  const [afterDate, setAfterDate] = useState('2026-12-01');
  const [bRed, setBRed] = useState<File | null>(null);
  const [bNir, setBNir] = useState<File | null>(null);
  const [aRed, setARed] = useState<File | null>(null);
  const [aNir, setANir] = useState<File | null>(null);
  const [analyzingRasters, setAnalyzingRasters] = useState(false);
  const [rasterResult, setRasterResult] = useState<string>('');

  const [geeResult, setGeeResult] = useState<string>('');
  const [geeLoading, setGeeLoading] = useState(false);
  const [geeBeforeStart, setGeeBeforeStart] = useState('2026-08-01');
  const [geeBeforeEnd, setGeeBeforeEnd] = useState('2026-09-30');
  const [geeAfterStart, setGeeAfterStart] = useState('2026-10-01');
  const [geeAfterEnd, setGeeAfterEnd] = useState('2026-12-01');

  const [verifyingId, setVerifyingId] = useState<number | null>(null);
  const [verifyStatus, setVerifyStatus] = useState('VERIFIED_BENIGN');
  const [verifyNotes, setVerifyNotes] = useState('');
  const [verifyingAlert, setVerifyingAlert] = useState(false);

  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  const canAnalyze = user?.roles.some((r) => ['ADMIN', 'FOREST_OFFICER'].includes(r));

  const loadData = useCallback(async () => {
    setError('');
    try {
      const [stRes, areaRes, alertRes] = await Promise.all([
        api.get<SatStatus>('/api/satellite/status'),
        api.get<SatArea[]>('/api/satellite/areas?mode=LIVE'),
        api.get<SatAlert[]>('/api/satellite/alerts?mode=LIVE'),
      ]);
      setStatusInfo(stRes.data);
      setAreas(areaRes.data);
      setAlerts(alertRes.data);
      setSelectedAreaId((prev) => {
        if (areaRes.data.some((a) => String(a.id) === prev)) return prev;
        return areaRes.data.length > 0 ? String(areaRes.data[0].id) : '';
      });
    } catch (err) {
      setError(extractApiError(err, 'Unable to load satellite monitoring data.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  useRealtimeRefresh(['satellite', 'admin'], () => {
    loadData();
  });

  const handleCreateArea = async (e: FormEvent) => {
    e.preventDefault();
    setError('');
    setAreaMsg('');
    setCreatingArea(true);
    try {
      const coords = JSON.parse(areaCoordsText);
      const res = await api.post('/api/satellite/areas', {
        name: areaName,
        taluk: areaTaluk,
        mode: 'LIVE',
        coordinates: coords,
      });
      setAreaMsg(`Monitoring zone '${res.data.name}' saved.`);
      setAreaName('');
      await loadData();
      setSelectedAreaId(String(res.data.id));
    } catch (err) {
      setError(extractApiError(err, 'Invalid polygon coordinates or unable to create monitoring zone.'));
    } finally {
      setCreatingArea(false);
    }
  };

  const handleAnalyzeRasters = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedAreaId || !bRed || !bNir || !aRed || !aNir) return;
    setError('');
    setAnalyzingRasters(true);
    try {
      const fd = new FormData();
      fd.append('area_id', selectedAreaId);
      fd.append('before_date', `${beforeDate}T00:00:00`);
      fd.append('after_date', `${afterDate}T00:00:00`);
      fd.append('before_red', bRed);
      fd.append('before_nir', bNir);
      fd.append('after_red', aRed);
      fd.append('after_nir', aNir);
      const res = await api.post('/api/satellite/analyze-rasters', fd);
      setRasterResult(
        `${res.data.classification_label}: NDVI delta ${res.data.ndvi_delta_mean}, potential change area ${res.data.potential_change_area_ha} ha.`
      );
      await loadData();
    } catch (err) {
      setError(extractApiError(err, 'Failed to process Sentinel-2 GeoTIFF bands.'));
    } finally {
      setAnalyzingRasters(false);
    }
  };

  const handleRunGeeFetch = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedAreaId) return;
    setGeeLoading(true);
    setGeeResult('');
    setError('');
    try {
      const res = await api.post('/api/satellite/fetch-gee', {
        area_id: Number(selectedAreaId),
        before_start: geeBeforeStart,
        before_end: geeBeforeEnd,
        after_start: geeAfterStart,
        after_end: geeAfterEnd,
      });
      setGeeResult(
        `GEE ${res.data.classification_label}: ${res.data.before_scene_count} before / ${res.data.after_scene_count} after scenes · NDVI delta ${res.data.ndvi_delta_mean} · Area ${res.data.potential_change_area_ha} ha.`
      );
      await loadData();
    } catch (err) {
      setGeeResult(extractApiError(err, 'Google Earth Engine Sentinel-2 query failed.'));
    } finally {
      setGeeLoading(false);
    }
  };

  const handleVerifyAlert = async (e: FormEvent) => {
    e.preventDefault();
    if (!verifyingId) return;
    setError('');
    setVerifyingAlert(true);
    try {
      await api.post(`/api/satellite/alerts/${verifyingId}/verify`, {
        alert_status: verifyStatus,
        verification_notes: verifyNotes,
      });
      setVerifyingId(null);
      setVerifyNotes('');
      await loadData();
    } catch (err) {
      setError(extractApiError(err, 'Failed to save alert ground verification.'));
    } finally {
      setVerifyingAlert(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <p className="font-mono text-xs font-semibold uppercase tracking-wider text-[#047857]">
          Remote Sensing &amp; Ground Truthing
        </p>
        <h1 className="mt-1 text-2xl font-bold tracking-tight text-[#112217]">
          Sentinel-2 Vegetation Change Monitoring
        </h1>
        <p className="mt-1 text-sm text-[#465B4C]">
          NDVI temporal comparison highlights potential canopy change (10m–20m resolution). On-ground Forest Officer verification is mandatory before enforcement.
        </p>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">{error}</div>
      )}
      {areaMsg && (
        <div className="rounded-lg border border-[#D9E2D9] bg-[#F5F7F4] px-4 py-3 text-sm font-medium text-[#14532D]">
          {areaMsg}
        </div>
      )}

      {statusInfo && (
        <div className="tg-surface-card space-y-2 p-5 text-xs text-[#465B4C]">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="inline-flex items-center gap-2 font-semibold text-[#112217]">
              <Satellite className="h-4 w-4 text-[#14532D]" />
              Cloud Satellite Provider Status:{' '}
              <span className="font-mono text-[#14532D]">{statusInfo.status}</span>
            </span>
            <span className="font-mono">
              GEE: {statusInfo.google_earth_engine_status || (statusInfo.google_earth_engine_configured ? 'CONFIGURED' : 'NOT CONFIGURED')}
              {' · '}
              CDSE: {statusInfo.copernicus_cdse_status || (statusInfo.copernicus_cdse_configured ? 'CONFIGURED' : 'NOT CONFIGURED')}
            </span>
          </div>
          <p>{statusInfo.setup_instructions}</p>
        </div>
      )}

      {canAnalyze && (
        <form onSubmit={handleCreateArea} className="tg-surface-card space-y-4 p-6">
          <div className="flex items-center gap-2">
            <Plus className="h-4 w-4 text-[#14532D]" />
            <h2 className="text-base font-semibold text-[#112217]">Create Monitoring Zone</h2>
          </div>
          <div className="grid grid-cols-1 gap-4 text-sm sm:grid-cols-3">
            <div className="sm:col-span-2">
              <label className="mb-1 block text-xs text-[#465B4C]">Monitoring Zone Name *</label>
              <input
                type="text"
                required
                minLength={3}
                value={areaName}
                onChange={(e) => setAreaName(e.target.value)}
                placeholder="e.g. Kalkulam East Canopy Corridor"
                className="tg-input"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs text-[#465B4C]">Taluk *</label>
              <select value={areaTaluk} onChange={(e) => setAreaTaluk(e.target.value)} className="tg-input">
                <option value="Kalkulam">Kalkulam</option>
                <option value="Thiruvattar">Thiruvattar</option>
                <option value="Vilavancode">Vilavancode</option>
                <option value="Killiyoor">Killiyoor</option>
                <option value="Agastheeswaram">Agastheeswaram</option>
              </select>
            </div>
          </div>
          <div>
            <label className="mb-1 block text-xs text-[#465B4C]">
              Polygon Boundary Coordinates (WGS84 [lng, lat] closed ring JSON)
            </label>
            <textarea
              rows={3}
              required
              value={areaCoordsText}
              onChange={(e) => setAreaCoordsText(e.target.value)}
              className="tg-input font-mono text-xs"
            />
          </div>
          <button type="submit" disabled={creatingArea} className="tg-btn-secondary text-xs text-[#14532D]">
            {creatingArea ? 'Saving Zone...' : 'Save Monitoring Zone'}
          </button>
        </form>
      )}

      {canAnalyze && areas.length > 0 && (
        <form onSubmit={handleRunGeeFetch} className="tg-surface-card space-y-4 p-6">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Satellite className="h-4 w-4 text-[#14532D]" />
              <h2 className="text-base font-semibold text-[#112217]">
                Google Earth Engine Sentinel-2 Analysis (COPERNICUS/S2_SR_HARMONIZED)
              </h2>
            </div>
            <StatusText status={statusInfo?.google_earth_engine_configured ? 'CONNECTED' : 'NOT CONFIGURED'} />
          </div>
          <div className="grid grid-cols-1 gap-3 text-xs sm:grid-cols-5">
            <div>
              <label className="mb-1 block text-[#465B4C]">Monitoring Area</label>
              <select
                value={selectedAreaId}
                onChange={(e) => setSelectedAreaId(e.target.value)}
                className="tg-input py-2 text-xs"
              >
                {areas.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name} ({a.taluk})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-[#465B4C]">Before Start</label>
              <input type="date" value={geeBeforeStart} onChange={(e) => setGeeBeforeStart(e.target.value)} className="tg-input py-2 text-xs" />
            </div>
            <div>
              <label className="mb-1 block text-[#465B4C]">Before End</label>
              <input type="date" value={geeBeforeEnd} onChange={(e) => setGeeBeforeEnd(e.target.value)} className="tg-input py-2 text-xs" />
            </div>
            <div>
              <label className="mb-1 block text-[#465B4C]">After Start</label>
              <input type="date" value={geeAfterStart} onChange={(e) => setGeeAfterStart(e.target.value)} className="tg-input py-2 text-xs" />
            </div>
            <div>
              <label className="mb-1 block text-[#465B4C]">After End</label>
              <input type="date" value={geeAfterEnd} onChange={(e) => setGeeAfterEnd(e.target.value)} className="tg-input py-2 text-xs" />
            </div>
          </div>
          {geeResult && (
            <div className="rounded-lg bg-[#F5F7F4] px-3 py-2 text-xs font-medium text-[#14532D]">{geeResult}</div>
          )}
          <button type="submit" disabled={geeLoading} className="tg-btn-secondary text-xs text-[#14532D]">
            {geeLoading ? 'Querying Sentinel-2 via Earth Engine...' : 'Fetch & Analyze via Google Earth Engine'}
          </button>
        </form>
      )}

      {canAnalyze && areas.length > 0 && (
        <form onSubmit={handleAnalyzeRasters} className="tg-surface-card space-y-4 p-6">
          <div className="flex items-center gap-2">
            <Upload className="h-4 w-4 text-[#14532D]" />
            <h2 className="text-base font-semibold text-[#112217]">
              Run Rasterio + NumPy NDVI Change Detection (Sentinel-2 GeoTIFF Bands)
            </h2>
          </div>
          <div className="grid grid-cols-1 gap-4 text-sm sm:grid-cols-3">
            <div>
              <label className="mb-1 block text-xs text-[#465B4C]">Monitoring Area</label>
              <select value={selectedAreaId} onChange={(e) => setSelectedAreaId(e.target.value)} className="tg-input">
                {areas.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name} ({a.taluk})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs text-[#465B4C]">Before Period Date</label>
              <input type="date" value={beforeDate} onChange={(e) => setBeforeDate(e.target.value)} className="tg-input" />
            </div>
            <div>
              <label className="mb-1 block text-xs text-[#465B4C]">After Period Date</label>
              <input type="date" value={afterDate} onChange={(e) => setAfterDate(e.target.value)} className="tg-input" />
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 text-xs sm:grid-cols-4">
            <div>
              <label className="mb-1 block font-medium text-[#112217]">Before Band 04 (Red .tif)</label>
              <input type="file" accept=".tif,.tiff" required onChange={(e) => setBRed(e.target.files?.[0] || null)} />
            </div>
            <div>
              <label className="mb-1 block font-medium text-[#112217]">Before Band 08 (NIR .tif)</label>
              <input type="file" accept=".tif,.tiff" required onChange={(e) => setBNir(e.target.files?.[0] || null)} />
            </div>
            <div>
              <label className="mb-1 block font-medium text-[#112217]">After Band 04 (Red .tif)</label>
              <input type="file" accept=".tif,.tiff" required onChange={(e) => setARed(e.target.files?.[0] || null)} />
            </div>
            <div>
              <label className="mb-1 block font-medium text-[#112217]">After Band 08 (NIR .tif)</label>
              <input type="file" accept=".tif,.tiff" required onChange={(e) => setANir(e.target.files?.[0] || null)} />
            </div>
          </div>

          {rasterResult && (
            <div className="rounded-lg bg-[#F5F7F4] px-3 py-2 text-xs font-medium text-[#14532D]">{rasterResult}</div>
          )}

          <button type="submit" disabled={analyzingRasters} className="tg-btn-primary">
            {analyzingRasters ? 'Processing GeoTIFF Bands...' : 'Compute NDVI & Detect Potential Change'}
          </button>
        </form>
      )}

      {/* Alerts List */}
      <div className="space-y-4">
        {loading ? (
          <div className="tg-surface-card p-8 text-center text-sm text-[#465B4C]">
            Loading satellite vegetation monitoring records...
          </div>
        ) : alerts.length === 0 ? (
          <div className="tg-surface-card p-8 text-center text-sm text-[#465B4C]">
            No satellite vegetation change alerts recorded yet. Create a monitoring zone and upload Sentinel-2 bands or query Google Earth Engine when configured.
          </div>
        ) : (
          alerts.map((al) => (
            <div key={al.id} className="tg-surface-card space-y-3 p-6">
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div>
                  <p className="font-mono text-xs text-[#465B4C]">
                    {al.area_name} · {al.taluk} · {al.latitude.toFixed(4)}, {al.longitude.toFixed(4)}
                  </p>
                  <h3 className="mt-0.5 text-lg font-semibold text-[#112217]">{al.title}</h3>
                </div>
                <StatusText status={al.alert_status} />
              </div>

              {al.change_result && (
                <div className="grid grid-cols-2 gap-4 border-y border-[#D9E2D9] py-3 text-xs sm:grid-cols-4">
                  <div>
                    <p className="text-[#465B4C]">Classification</p>
                    <p className="font-semibold text-[#B45309]">{al.change_result.classification_label}</p>
                  </div>
                  <div>
                    <p className="text-[#465B4C]">Before / After NDVI</p>
                    <p className="font-mono font-semibold tabular-nums">
                      {al.change_result.before_ndvi_mean ?? '—'} → {al.change_result.after_ndvi_mean ?? '—'}
                    </p>
                  </div>
                  <div>
                    <p className="text-[#465B4C]">Mean NDVI Delta</p>
                    <p className="font-mono font-semibold tabular-nums">{al.change_result.ndvi_delta_mean}</p>
                  </div>
                  <div>
                    <p className="text-[#465B4C]">Potential Area</p>
                    <p className="font-mono font-semibold tabular-nums">{al.change_result.potential_change_area_ha} ha</p>
                  </div>
                </div>
              )}

              {al.change_result?.caveat_notice && (
                <p className="text-xs text-[#465B4C]">{al.change_result.caveat_notice}</p>
              )}

              {al.verification_notes && (
                <p className="text-xs font-medium text-[#14532D]">
                  Officer Ground Verification: {al.verification_notes}
                </p>
              )}

              {canAnalyze && (
                <div>
                  <button
                    type="button"
                    onClick={() => setVerifyingId(al.id)}
                    className="tg-btn-secondary px-3 py-1.5 text-xs text-[#14532D]"
                  >
                    Record Ground Verification
                  </button>
                </div>
              )}
            </div>
          ))
        )}
      </div>

      {verifyingId && (
        <form onSubmit={handleVerifyAlert} className="tg-surface-card space-y-4 p-6">
          <h3 className="text-base font-semibold text-[#112217]">Ground Verification for Alert #{verifyingId}</h3>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <select value={verifyStatus} onChange={(e) => setVerifyStatus(e.target.value)} className="tg-input">
              <option value="VERIFIED_BENIGN">VERIFIED_BENIGN (Seasonal / Agricultural / Permitted)</option>
              <option value="VERIFIED_UNAUTHORIZED">VERIFIED_UNAUTHORIZED (Unauthorized Felling Observed)</option>
              <option value="INCONCLUSIVE">INCONCLUSIVE</option>
            </select>
            <input
              type="text"
              required
              value={verifyNotes}
              onChange={(e) => setVerifyNotes(e.target.value)}
              placeholder="Field verification remarks..."
              className="tg-input"
            />
          </div>
          <div className="flex gap-3">
            <button type="submit" disabled={verifyingAlert} className="tg-btn-primary">
              {verifyingAlert ? 'Saving Verification...' : 'Save Verification'}
            </button>
            <button type="button" onClick={() => setVerifyingId(null)} className="tg-btn-secondary">
              Cancel
            </button>
          </div>
        </form>
      )}
    </div>
  );
}
