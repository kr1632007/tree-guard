import L from 'leaflet';
import {Crosshair, Search} from 'lucide-react';
import {useCallback, useEffect, useMemo, useState} from 'react';
import {
  GeoJSON,
  LayersControl,
  MapContainer,
  Marker,
  Popup,
  TileLayer,
  useMap,
  useMapEvents,
} from 'react-leaflet';
import MarkerClusterGroupImport from 'react-leaflet-cluster';
import {Link} from 'react-router-dom';
import {useRealtimeRefresh} from '../contexts/AuthContext';
import {api} from '../services/api';
import {StatusText} from './StatusText';

const MarkerClusterGroup = (
  typeof MarkerClusterGroupImport === 'object' &&
  MarkerClusterGroupImport !== null &&
  'default' in MarkerClusterGroupImport
    ? (MarkerClusterGroupImport as {default: typeof MarkerClusterGroupImport}).default
    : MarkerClusterGroupImport
) as typeof MarkerClusterGroupImport;

interface GisFeature {
  type: 'Feature';
  geometry: {type: 'Point'; coordinates: [number, number]};
  properties: {
    marker_kind: 'APPLICATION' | 'PLANTATION' | 'SATELLITE_ALERT';
    id: number;
    application_code?: string;
    mode: string;
    taluk?: string;
    tree_species?: string;
    tree_count?: number;
    required_saplings?: number;
    survey_number?: string;
    applicant_type?: string;
    location_label?: string;
    application_status: string;
    current_stage?: string;
    inspection_status?: string;
    title?: string;
    severity?: string;
  };
}

interface GisLayerItem {
  id: number;
  layer_name: string;
  layer_type: string;
  source_label: string;
  is_sample: boolean;
  geojson_data: GeoJSON.GeoJsonObject;
}

function makeDotIcon(color: string, size = 14) {
  return L.divIcon({
    className: '',
    html: `<div style="width:${size}px;height:${size}px;border-radius:9999px;background:${color};border:2px solid #ffffff;box-shadow:0 1px 4px rgba(0,0,0,0.35);"></div>`,
    iconSize: [size, size],
    iconAnchor: [size / 2, size / 2],
  });
}

function RecenterMap({center}: {center: [number, number]}) {
  const map = useMap();
  useEffect(() => {
    map.setView(center, map.getZoom());
  }, [center, map]);
  return null;
}

function CoordinatePicker({onPick}: {onPick: (lat: number, lng: number) => void}) {
  useMapEvents({
    click(e) {
      onPick(Number(e.latlng.lat.toFixed(6)), Number(e.latlng.lng.toFixed(6)));
    },
  });
  return null;
}

export function GisTreeMap({
  pickerMode = false,
  selectedCoords,
  onSelectCoords,
  heightClass = 'h-[520px]',
}: {
  pickerMode?: boolean;
  selectedCoords?: {lat: number; lng: number} | null;
  onSelectCoords?: (lat: number, lng: number) => void;
  heightClass?: string;
}) {
  const [features, setFeatures] = useState<GisFeature[]>([]);
  const [layers, setLayers] = useState<GisLayerItem[]>([]);
  const [officialCadastralConfigured, setOfficialCadastralConfigured] = useState<boolean>(false);
  const [talukFilter, setTalukFilter] = useState<string>('ALL');
  const [statusFilter, setStatusFilter] = useState<string>('ALL');
  const [kindFilter, setKindFilter] = useState<string>('ALL');
  const [searchQuery, setSearchQuery] = useState('');
  const [center, setCenter] = useState<[number, number]>([8.275, 77.305]);
  const [loading, setLoading] = useState(true);
  const [mapError, setMapError] = useState('');

  const loadFeatures = useCallback(async () => {
    setMapError('');
    const talukParam = talukFilter !== 'ALL' ? `&taluk=${encodeURIComponent(talukFilter)}` : '';
    try {
      const [featRes, layerRes] = await Promise.all([
        api.get(`/api/gis/features?mode=LIVE${talukParam}`),
        api.get('/api/gis/layers'),
      ]);
      setFeatures(featRes.data.features || []);
      setOfficialCadastralConfigured(Boolean(featRes.data.official_cadastral_configured));
      setLayers(layerRes.data || []);
    } catch {
      setMapError('Unable to load GIS spatial features from server.');
    } finally {
      setLoading(false);
    }
  }, [talukFilter]);

  useEffect(() => {
    setLoading(true);
    loadFeatures();
  }, [loadFeatures]);

  useRealtimeRefresh(['application', 'plantation', 'satellite', 'admin'], () => {
    loadFeatures();
  });

  const filteredFeatures = useMemo(() => {
    return features.filter((f) => {
      const p = f.properties;
      if (kindFilter !== 'ALL' && p.marker_kind !== kindFilter) return false;
      if (statusFilter !== 'ALL' && p.application_status !== statusFilter) return false;
      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase();
        const hay = `${p.application_code || ''} ${p.tree_species || ''} ${p.location_label || ''} ${p.survey_number || ''} ${p.title || ''}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [features, kindFilter, statusFilter, searchQuery]);

  const handleLocateMe = () => {
    if (!navigator.geolocation) return;
    navigator.geolocation.getCurrentPosition((pos) => {
      const lat = Number(pos.coords.latitude.toFixed(6));
      const lng = Number(pos.coords.longitude.toFixed(6));
      setCenter([lat, lng]);
      if (pickerMode && onSelectCoords) {
        onSelectCoords(lat, lng);
      }
    });
  };

  return (
    <div className="space-y-3">
      {mapError && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-2.5 text-xs text-red-800">
          {mapError}
        </div>
      )}
      {!pickerMode && (
        <div className="tg-surface-card flex flex-wrap items-center justify-between gap-3 p-3">
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#465B4C]" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search ID, species, survey, village..."
                className="tg-input w-56 py-1.5 pl-9 text-sm"
              />
            </div>

            <select
              value={talukFilter}
              onChange={(e) => setTalukFilter(e.target.value)}
              className="tg-input w-auto py-1.5 text-sm"
            >
              <option value="ALL">All Taluks</option>
              <option value="Kalkulam">Kalkulam</option>
              <option value="Thiruvattar">Thiruvattar</option>
              <option value="Vilavancode">Vilavancode</option>
              <option value="Killiyoor">Killiyoor</option>
              <option value="Agastheeswaram">Agastheeswaram</option>
            </select>

            <select
              value={kindFilter}
              onChange={(e) => setKindFilter(e.target.value)}
              className="tg-input w-auto py-1.5 text-sm"
            >
              <option value="ALL">All GIS Markers</option>
              <option value="APPLICATION">Applications</option>
              <option value="PLANTATION">Plantations</option>
              <option value="SATELLITE_ALERT">Satellite Alerts</option>
            </select>

            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="tg-input w-auto py-1.5 text-sm"
            >
              <option value="ALL">All Statuses</option>
              <option value="APPROVED">Approved</option>
              <option value="UNDER_REVIEW">Under Review</option>
              <option value="REJECTED">Rejected</option>
              <option value="OPEN">Alert Open</option>
            </select>
          </div>

          <div className="flex items-center gap-3 text-xs text-[#465B4C]">
            <span className="font-mono tabular-nums">
              {loading ? 'Loading spatial records...' : `${filteredFeatures.length} GIS marker(s)`}
            </span>
            <button type="button" onClick={handleLocateMe} className="tg-btn-secondary py-1.5 text-xs">
              <Crosshair className="h-3.5 w-3.5 text-[#14532D]" />
              My Location
            </button>
          </div>
        </div>
      )}

      {!pickerMode && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#D9E2D9] bg-[#F5F7F4] px-3.5 py-2 text-xs text-[#465B4C]">
          <span>
            Official Cadastral / FMB Survey Polygons:{' '}
            <strong className={`font-mono ${officialCadastralConfigured ? 'text-[#14532D]' : 'text-[#B45309]'}`}>
              {officialCadastralConfigured ? 'ACTIVE' : 'NOT CONFIGURED'}
            </strong>
            {!officialCadastralConfigured && ' (Displaying active spatial markers and uploaded reference overlays)'}
          </span>
          <span className="font-mono tabular-nums">Active Layers: {layers.length}</span>
        </div>
      )}

      {pickerMode && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#D9E2D9] bg-[#F5F7F4] px-3 py-2 text-xs text-[#465B4C]">
          <span>Click anywhere on the map to set the tree GPS coordinates, or capture device GPS.</span>
          <button type="button" onClick={handleLocateMe} className="tg-btn-primary px-3 py-1.5 text-xs">
            <Crosshair className="h-3.5 w-3.5" />
            Capture Device GPS
          </button>
        </div>
      )}

      <div className={`overflow-hidden rounded-xl border border-[#D9E2D9] bg-white ${heightClass}`}>
        <MapContainer center={center} zoom={11} className="h-full w-full">
          <RecenterMap center={center} />
          {pickerMode && onSelectCoords && <CoordinatePicker onPick={onSelectCoords} />}

          <LayersControl position="topright">
            <LayersControl.BaseLayer checked name="OpenStreetMap Standard">
              <TileLayer
                attribution="&copy; OpenStreetMap contributors"
                url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
              />
            </LayersControl.BaseLayer>
            <LayersControl.BaseLayer name="OpenTopoMap Terrain">
              <TileLayer
                attribution="&copy; OpenTopoMap"
                url="https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png"
              />
            </LayersControl.BaseLayer>

            {layers.map((layer) => (
              <LayersControl.Overlay
                key={layer.id}
                checked={true}
                name={`${layer.layer_name}${layer.is_sample ? ' [Reference]' : ''}`}
              >
                <GeoJSON
                  data={layer.geojson_data}
                  style={{
                    color: layer.is_sample ? '#0284C7' : '#14532D',
                    weight: 1.5,
                    fillOpacity: 0.08,
                    dashArray: layer.is_sample ? '5 5' : undefined,
                  }}
                />
              </LayersControl.Overlay>
            ))}
          </LayersControl>

          {pickerMode && selectedCoords && (
            <Marker position={[selectedCoords.lat, selectedCoords.lng]} icon={makeDotIcon('#14532D', 18)}>
              <Popup>
                <div className="text-xs">
                  <p className="font-semibold text-[#14532D]">Selected Tree Location</p>
                  <p className="font-mono">
                    {selectedCoords.lat}, {selectedCoords.lng}
                  </p>
                </div>
              </Popup>
            </Marker>
          )}

          {!pickerMode && (
            <MarkerClusterGroup chunkedLoading>
              {filteredFeatures.map((feat, idx) => {
                const [lng, lat] = feat.geometry.coordinates;
                const p = feat.properties;
                let color = '#D97706';
                if (p.marker_kind === 'PLANTATION') color = '#22C55E';
                else if (p.marker_kind === 'SATELLITE_ALERT') color = '#B91C1C';
                else if (p.application_status === 'APPROVED') color = '#14532D';
                else if (p.application_status === 'REJECTED') color = '#DC2626';

                return (
                  <Marker key={`${p.marker_kind}-${p.id}-${idx}`} position={[lat, lng]} icon={makeDotIcon(color, 15)}>
                    <Popup>
                      <div className="min-w-[210px] space-y-1 text-xs text-[#112217]">
                        <div className="flex items-center justify-between border-b border-[#D9E2D9] pb-1">
                          <span className="font-mono font-semibold text-[#14532D]">
                            {p.application_code || p.title || `Marker #${p.id}`}
                          </span>
                          <span className="text-[10px] font-medium text-[#465B4C]">{p.marker_kind.replace(/_/g, ' ')}</span>
                        </div>
                        {p.marker_kind === 'APPLICATION' && (
                          <>
                            <p><strong>Species:</strong> {p.tree_species}</p>
                            <p><strong>Tree Count:</strong> <span className="tabular-nums">{p.tree_count}</span></p>
                            <p><strong>Survey No:</strong> <span className="font-mono">{p.survey_number || 'N/A'}</span></p>
                            <p><strong>Applicant:</strong> {p.applicant_type}</p>
                            <p><strong>Location:</strong> {p.location_label}</p>
                            <p><strong>Status:</strong> <StatusText status={p.application_status} /></p>
                            <p><strong>Inspection:</strong> <StatusText status={p.inspection_status || 'PENDING'} /></p>
                            {p.application_code && (
                              <p className="pt-1">
                                <Link
                                  to={`/track?code=${encodeURIComponent(p.application_code)}`}
                                  className="font-semibold text-[#14532D] underline"
                                >
                                  Track Application Timeline
                                </Link>
                              </p>
                            )}
                          </>
                        )}
                        {p.marker_kind === 'PLANTATION' && (
                          <>
                            <p><strong>Plantation Site:</strong> {p.tree_species}</p>
                            <p><strong>Saplings Planted:</strong> {p.tree_count} / {p.required_saplings}</p>
                            <p><strong>Compliance:</strong> <StatusText status={p.application_status} /></p>
                          </>
                        )}
                        {p.marker_kind === 'SATELLITE_ALERT' && (
                          <>
                            <p><strong>Notice:</strong> POTENTIAL VEGETATION CHANGE</p>
                            <p><strong>Severity:</strong> {p.severity}</p>
                            <p><strong>Verification:</strong> <StatusText status={p.application_status} /></p>
                          </>
                        )}
                      </div>
                    </Popup>
                  </Marker>
                );
              })}
            </MarkerClusterGroup>
          )}
        </MapContainer>
      </div>

      {!pickerMode && (
        <div className="flex flex-wrap items-center gap-6 text-xs text-[#465B4C]">
          <span className="inline-flex items-center gap-2"><span className="h-3 w-3 rounded-xs bg-[#14532D]" /> Approved Application</span>
          <span className="inline-flex items-center gap-2"><span className="h-3 w-3 rounded-xs bg-[#D97706]" /> Pending / Under Review</span>
          <span className="inline-flex items-center gap-2"><span className="h-3 w-3 rounded-xs bg-[#DC2626]" /> Rejected</span>
          <span className="inline-flex items-center gap-2"><span className="h-3 w-3 rounded-xs bg-[#22C55E]" /> Compensatory Plantation</span>
          <span className="inline-flex items-center gap-2"><span className="h-3 w-3 rounded-xs bg-[#B91C1C]" /> Potential Vegetation Change Alert</span>
        </div>
      )}
    </div>
  );
}
