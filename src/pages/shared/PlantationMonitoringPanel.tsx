import {Crosshair, Search} from 'lucide-react';
import {FormEvent, useCallback, useEffect, useMemo, useState} from 'react';
import {Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis} from 'recharts';
import {StatusText} from '../../components/StatusText';
import {useAuth, useRealtimeRefresh} from '../../contexts/AuthContext';
import {api, extractApiError} from '../../services/api';

interface SaplingRow {
  id: number;
  sapling_code: string;
  species: string;
  survival_status: string;
  gps_latitude: number | null;
  gps_longitude: number | null;
  last_verified_at: string | null;
}

interface PlantationRow {
  id: number;
  application_id: number;
  application_code: string;
  village: string;
  required_saplings: number;
  planted_count: number;
  species_planted: string | null;
  planting_date: string | null;
  compliance_status: string;
  verified_sapling_count: number;
  verified_survival_rate_pct: number | null;
  status_breakdown: Record<string, number>;
  saplings: SaplingRow[];
}

export function PlantationMonitoringPanel() {
  const {user} = useAuth();
  const [rows, setRows] = useState<PlantationRow[]>([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [selected, setSelected] = useState<PlantationRow | null>(null);
  const [registerTarget, setRegisterTarget] = useState<PlantationRow | null>(null);
  const [plantedCount, setPlantedCount] = useState('10');
  const [speciesPlanted, setSpeciesPlanted] = useState('Azadirachta indica (Neem)');
  const [plantingDate, setPlantingDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [lat, setLat] = useState('8.2520');
  const [lng, setLng] = useState('77.3271');
  const [registering, setRegistering] = useState(false);

  const [saplingHeight, setSaplingHeight] = useState('');
  const [saplingNotes, setSaplingNotes] = useState('');
  const [updatingSaplingId, setUpdatingSaplingId] = useState<number | null>(null);
  const [sendingReminders, setSendingReminders] = useState(false);

  const [reminderMsg, setReminderMsg] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const canRemind = user?.roles.some((r) => ['ADMIN', 'FOREST_OFFICER', 'SUB_COLLECTOR'].includes(r));

  const loadPlantations = useCallback(async () => {
    setError('');
    try {
      const res = await api.get<PlantationRow[]>('/api/plantations?mode=LIVE');
      setRows(res.data);
      setSelected((prev) => (prev ? res.data.find((p) => p.id === prev.id) || null : null));
    } catch (err) {
      setError(extractApiError(err, 'Unable to load plantation compliance records.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadPlantations();
  }, [loadPlantations]);

  useRealtimeRefresh(['plantation', 'application'], () => {
    loadPlantations();
  });

  const filteredRows = useMemo(() => {
    if (!searchQuery.trim()) return rows;
    const q = searchQuery.toLowerCase();
    return rows.filter((p) =>
      `${p.application_code} ${p.village} ${p.species_planted || ''} ${p.compliance_status}`.toLowerCase().includes(q)
    );
  }, [rows, searchQuery]);

  const handleCaptureGps = () => {
    if (!navigator.geolocation) return;
    navigator.geolocation.getCurrentPosition((pos) => {
      setLat(pos.coords.latitude.toFixed(6));
      setLng(pos.coords.longitude.toFixed(6));
    });
  };

  const handleRegister = async (e: FormEvent) => {
    e.preventDefault();
    if (!registerTarget) return;
    setError('');
    setRegistering(true);
    try {
      await api.post('/api/plantations/register', {
        application_id: registerTarget.application_id,
        planted_count: Number(plantedCount),
        species_planted: speciesPlanted,
        planting_date: plantingDate ? `${plantingDate}T09:00:00Z` : undefined,
        gps_latitude: Number(lat),
        gps_longitude: Number(lng),
      });
      setRegisterTarget(null);
      await loadPlantations();
    } catch (err) {
      setError(extractApiError(err, 'Failed to register compensatory saplings.'));
    } finally {
      setRegistering(false);
    }
  };

  const handleUpdateSapling = async (saplingId: number, status: string) => {
    setError('');
    setUpdatingSaplingId(saplingId);
    try {
      await api.post(`/api/plantations/saplings/${saplingId}/update`, {
        status,
        height_cm: saplingHeight.trim() ? Number(saplingHeight) : undefined,
        notes: saplingNotes.trim() || `Updated status to ${status}`,
      });
      await loadPlantations();
    } catch (err) {
      setError(extractApiError(err, 'Unable to update sapling survival status.'));
    } finally {
      setUpdatingSaplingId(null);
    }
  };

  const handleSendReminders = async () => {
    setError('');
    setSendingReminders(true);
    try {
      const res = await api.post('/api/plantations/send-reminders?mode=LIVE');
      setReminderMsg(`Dispatched ${res.data.reminded_count} plantation compliance reminder(s).`);
    } catch (err) {
      setError(extractApiError(err, 'Failed to send plantation reminders.'));
    } finally {
      setSendingReminders(false);
    }
  };

  const chartData = useMemo(() => {
    if (!selected) return [];
    return Object.entries(selected.status_breakdown).map(([name, value]) => ({
      name: name.replace(/_/g, ' '),
      count: value,
    }));
  }, [selected]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="font-mono text-xs font-semibold uppercase tracking-wider text-[#047857]">
            Compensatory Afforestation &amp; Survival Audit
          </p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-[#112217]">
            Compensatory Plantation &amp; Individual Sapling Survival
          </h1>
          <p className="mt-1 text-sm text-[#465B4C]">
            Every planted sapling receives a traceable ID. Survival percentages are calculated strictly from officer-verified records.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#465B4C]" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search application or village..."
              className="tg-input w-56 pl-9"
            />
          </div>
          {canRemind && (
            <button
              type="button"
              disabled={sendingReminders}
              onClick={handleSendReminders}
              className="tg-btn-secondary text-xs text-[#14532D]"
            >
              {sendingReminders ? 'Sending Reminders...' : 'Send Plantation Reminders'}
            </button>
          )}
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">{error}</div>
      )}
      {reminderMsg && (
        <div className="rounded-lg border border-[#D9E2D9] bg-[#F5F7F4] px-4 py-2.5 font-mono text-xs text-[#14532D]">
          {reminderMsg}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="tg-surface-card overflow-x-auto lg:col-span-7">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-[#D9E2D9] bg-[#F5F7F4] text-xs font-semibold text-[#465B4C]">
              <tr>
                <th className="px-4 py-3">Application ID</th>
                <th className="px-4 py-3 text-right">Planted / Req</th>
                <th className="px-4 py-3 text-right">Verified Survival</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#D9E2D9]">
              {loading ? (
                <tr>
                  <td colSpan={5} className="px-4 py-8 text-center text-[#465B4C]">
                    Loading plantation obligations...
                  </td>
                </tr>
              ) : filteredRows.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-4 py-8 text-center text-[#465B4C]">
                    No plantation obligations recorded yet. Approved applications generate compensatory plantation obligations here.
                  </td>
                </tr>
              ) : (
                filteredRows.map((p) => (
                  <tr key={p.id} className="transition-colors hover:bg-[#F5F7F4]/70">
                    <td className="px-4 py-3">
                      <p className="font-mono font-semibold text-[#14532D]">{p.application_code}</p>
                      <p className="text-xs text-[#465B4C]">{p.village}</p>
                    </td>
                    <td className="px-4 py-3 text-right font-mono tabular-nums">
                      {p.planted_count} / {p.required_saplings}
                    </td>
                    <td className="px-4 py-3 text-right font-mono tabular-nums">
                      {p.verified_survival_rate_pct !== null
                        ? `${p.verified_survival_rate_pct}% (${p.verified_sapling_count} verified)`
                        : 'Pending Verification'}
                    </td>
                    <td className="px-4 py-3">
                      <StatusText status={p.compliance_status} />
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap items-center gap-2">
                        <button
                          type="button"
                          onClick={() => setSelected(p)}
                          className="tg-btn-secondary px-2.5 py-1 text-xs text-[#14532D]"
                        >
                          Saplings ({p.saplings.length})
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setRegisterTarget(p);
                            setPlantedCount(String(p.required_saplings));
                            setPlantingDate(p.planting_date ? p.planting_date.slice(0, 10) : new Date().toISOString().slice(0, 10));
                          }}
                          className="tg-btn-primary px-2.5 py-1 text-xs"
                        >
                          Register
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        <div className="tg-surface-card p-5 lg:col-span-5">
          <h2 className="mb-3 text-sm font-semibold text-[#112217]">
            {selected ? `Sapling Survival Breakdown — ${selected.application_code}` : 'Sapling Breakdown'}
          </h2>
          {selected && chartData.length > 0 ? (
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E5ECE5" />
                  <XAxis dataKey="name" tick={{fontSize: 10, fill: '#465B4C'}} />
                  <YAxis allowDecimals={false} tick={{fontSize: 11, fill: '#465B4C'}} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#14532D" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="flex h-56 items-center justify-center rounded-lg border border-dashed border-[#D9E2D9] bg-[#F5F7F4]/60 px-4 text-center text-xs text-[#465B4C]">
              {selected
                ? 'No individual saplings registered for this plantation obligation yet.'
                : 'Select "Saplings" on any plantation row to inspect individual sapling survival records.'}
            </div>
          )}
        </div>
      </div>

      {registerTarget && (
        <form onSubmit={handleRegister} className="tg-surface-card space-y-4 p-6">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-base font-semibold text-[#112217]">
              Register Compensatory Saplings —{' '}
              <span className="font-mono text-[#14532D]">{registerTarget.application_code}</span>
            </h3>
            <button type="button" onClick={handleCaptureGps} className="tg-btn-secondary px-3 py-1.5 text-xs text-[#14532D]">
              <Crosshair className="h-3.5 w-3.5" />
              Capture Device GPS
            </button>
          </div>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-5">
            <div>
              <label className="mb-1 block text-xs text-[#465B4C]">Saplings Planted</label>
              <input
                type="number"
                min={1}
                required
                value={plantedCount}
                onChange={(e) => setPlantedCount(e.target.value)}
                className="tg-input font-mono"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs text-[#465B4C]">Species Planted</label>
              <input
                type="text"
                required
                value={speciesPlanted}
                onChange={(e) => setSpeciesPlanted(e.target.value)}
                className="tg-input"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs text-[#465B4C]">Planting Date</label>
              <input type="date" value={plantingDate} onChange={(e) => setPlantingDate(e.target.value)} className="tg-input" />
            </div>
            <div>
              <label className="mb-1 block text-xs text-[#465B4C]">GPS Latitude</label>
              <input type="text" required value={lat} onChange={(e) => setLat(e.target.value)} className="tg-input font-mono" />
            </div>
            <div>
              <label className="mb-1 block text-xs text-[#465B4C]">GPS Longitude</label>
              <input type="text" required value={lng} onChange={(e) => setLng(e.target.value)} className="tg-input font-mono" />
            </div>
          </div>
          <div className="flex gap-3">
            <button type="submit" disabled={registering} className="tg-btn-primary">
              {registering ? 'Registering...' : 'Register & Generate Sapling IDs'}
            </button>
            <button type="button" onClick={() => setRegisterTarget(null)} className="tg-btn-secondary">
              Cancel
            </button>
          </div>
        </form>
      )}

      {selected && selected.saplings.length > 0 && (
        <div className="tg-surface-card overflow-x-auto">
          <div className="flex flex-wrap items-center gap-3 border-b border-[#D9E2D9] bg-[#F5F7F4] px-4 py-3 text-xs">
            <span className="font-semibold text-[#112217]">Field Measurement Details (applied to next update):</span>
            <input
              type="number"
              min={0}
              placeholder="Height (cm)"
              value={saplingHeight}
              onChange={(e) => setSaplingHeight(e.target.value)}
              className="tg-input w-28 py-1 font-mono"
            />
            <input
              type="text"
              placeholder="Inspection notes (optional)..."
              value={saplingNotes}
              onChange={(e) => setSaplingNotes(e.target.value)}
              className="tg-input min-w-[200px] flex-1 py-1"
            />
          </div>
          <table className="w-full text-left text-xs">
            <thead className="border-b border-[#D9E2D9] bg-[#F5F7F4] font-semibold text-[#465B4C]">
              <tr>
                <th className="px-4 py-2.5">Sapling ID</th>
                <th className="px-4 py-2.5">Species</th>
                <th className="px-4 py-2.5">GPS Coordinates</th>
                <th className="px-4 py-2.5">Survival Status</th>
                <th className="px-4 py-2.5">Update Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#D9E2D9]">
              {selected.saplings.map((s) => (
                <tr key={s.id} className="hover:bg-[#F5F7F4]/70">
                  <td className="px-4 py-2.5 font-mono font-semibold text-[#112217]">{s.sapling_code}</td>
                  <td className="px-4 py-2.5">{s.species}</td>
                  <td className="px-4 py-2.5 font-mono text-[#465B4C]">
                    {s.gps_latitude?.toFixed(5)}, {s.gps_longitude?.toFixed(5)}
                  </td>
                  <td className="px-4 py-2.5">
                    <StatusText status={s.survival_status} />
                  </td>
                  <td className="px-4 py-2.5">
                    <select
                      value={s.survival_status}
                      disabled={updatingSaplingId === s.id}
                      onChange={(e) => handleUpdateSapling(s.id, e.target.value)}
                      className="tg-input w-auto py-1 text-xs"
                    >
                      <option value="ALIVE">ALIVE</option>
                      <option value="DEAD">DEAD</option>
                      <option value="NEEDS_INSPECTION">NEEDS_INSPECTION</option>
                      <option value="REPLACED">REPLACED</option>
                      <option value="UNKNOWN">UNKNOWN</option>
                    </select>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
