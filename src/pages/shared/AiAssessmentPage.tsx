import {ScanSearch, Upload} from 'lucide-react';
import {FormEvent, useEffect, useState} from 'react';
import {StatusText} from '../../components/StatusText';
import {api, extractApiError} from '../../services/api';

interface AiStatus {
  opencv_preprocessing_active: boolean;
  trained_species_model_loaded: boolean;
  status: string;
  training_instructions: string;
}

interface AiReport {
  predicted_species: string;
  prediction_confidence: number | null;
  model_status: string;
  verification_status: string;
  advisory_notice: string;
  preliminary_risk_category: string;
  quality_metrics: {
    sharpness_laplacian_var: number;
    mean_brightness: number;
    image_quality_sufficient: boolean;
  };
  visual_indicators: {
    excess_green_foliage_ratio: number;
    yellow_brown_stress_ratio: number;
    structural_edge_density: number;
    health_summary: string;
  };
  exif_metadata: {
    is_geotagged: boolean;
    exif_latitude: number | null;
    exif_longitude: number | null;
    exif_timestamp: string | null;
  };
}

export function AiAssessmentPage() {
  const [aiStatus, setAiStatus] = useState<AiStatus | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [report, setReport] = useState<AiReport | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    api
      .get<AiStatus>('/api/ai/status')
      .then((res) => setAiStatus(res.data))
      .catch((err) => setError(extractApiError(err, 'Unable to read AI model status.')));
  }, []);

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  const handleAnalyze = async (e: FormEvent) => {
    e.preventDefault();
    if (!file) return;
    setLoading(true);
    setError('');
    try {
      const fd = new FormData();
      fd.append('file', file);
      const res = await api.post('/api/ai/assess-photo', fd);
      setReport(res.data.assessment);
    } catch (err) {
      setError(extractApiError(err, 'Failed to process image. Ensure it is JPEG, PNG, or WEBP under 15 MB.'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <p className="font-mono text-xs font-semibold uppercase tracking-wider text-[#047857]">
          Computer Vision &amp; Canopy Stress Workbench
        </p>
        <h1 className="mt-1 text-2xl font-bold tracking-tight text-[#112217]">
          AI-Assisted Tree Visual Assessment
        </h1>
        <p className="mt-1 text-sm text-[#465B4C]">
          OpenCV image quality analysis, Excess Green canopy index, and optional MobileNetV3 ONNX species classification.
        </p>
      </div>

      {aiStatus && (
        <div className="tg-surface-card space-y-2 p-4 text-xs text-[#465B4C]">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-semibold text-[#112217]">Pipeline Status</span>
            <StatusText status={aiStatus.trained_species_model_loaded ? 'CONNECTED' : 'MODEL MISSING'} />
          </div>
          <p className="font-mono text-[#14532D]">{aiStatus.status}</p>
          {!aiStatus.trained_species_model_loaded && (
            <p>
              Trained MobileNetV3 ONNX weights are not currently loaded. Species classification returns{' '}
              <strong className="font-mono text-[#112217]">UNKNOWN</strong> rather than guessing species labels.{' '}
              <span className="font-mono">{aiStatus.training_instructions}</span>
            </p>
          )}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <form onSubmit={handleAnalyze} className="tg-surface-card space-y-4 p-6 lg:col-span-5">
          <h2 className="text-base font-semibold text-[#112217]">Upload Tree Photograph</h2>

          <label className="flex cursor-pointer flex-col items-center justify-center rounded-xl border border-dashed border-[#9DB5A1] bg-[#F5F7F4] p-6 text-center transition-colors hover:bg-[#EDF3ED]">
            <Upload className="mb-2 h-6 w-6 text-[#14532D]" />
            <span className="text-sm font-medium text-[#112217]">
              {file ? file.name : 'Select tree photo (JPEG / PNG / WEBP)'}
            </span>
            <span className="mt-1 text-xs text-[#465B4C]">Maximum file size 15 MB</span>
            <input
              type="file"
              accept="image/jpeg,image/png,image/webp"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0] || null;
                setFile(f);
                setReport(null);
                setError('');
                if (previewUrl) URL.revokeObjectURL(previewUrl);
                setPreviewUrl(f ? URL.createObjectURL(f) : null);
              }}
            />
          </label>

          {previewUrl && (
            <img
              src={previewUrl}
              alt="Selected tree preview"
              className="h-52 w-full rounded-lg border border-[#D9E2D9] object-cover"
            />
          )}

          {error && (
            <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800">{error}</div>
          )}

          <button type="submit" disabled={!file || loading} className="tg-btn-primary w-full py-2.5">
            <ScanSearch className="h-4 w-4" />
            {loading ? 'Running OpenCV & Model Analysis...' : 'Run Visual Assessment'}
          </button>
        </form>

        <div className="tg-surface-card p-6 lg:col-span-7">
          {!report ? (
            <div className="flex h-full min-h-[280px] flex-col items-center justify-center text-center text-sm text-[#465B4C]">
              <ScanSearch className="mb-3 h-8 w-8 text-[#14532D]/35" />
              <p className="font-medium text-[#112217]">No photograph assessed yet</p>
              <p className="mt-1 max-w-md text-xs text-[#465B4C]">
                Upload a field photograph to inspect computed canopy foliage index, stress ratio, image sharpness, and EXIF coordinates.
              </p>
            </div>
          ) : (
            <div className="space-y-5 text-sm">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#D9E2D9] pb-4">
                <div>
                  <p className="text-xs text-[#465B4C]">Predicted Species (Advisory)</p>
                  <p className="font-mono text-lg font-bold text-[#14532D]">{report.predicted_species}</p>
                </div>
                <div className="text-right">
                  <p className="text-xs text-[#465B4C]">Model Confidence</p>
                  <p className="font-mono font-semibold tabular-nums text-[#112217]">
                    {report.prediction_confidence !== null
                      ? `${(report.prediction_confidence * 100).toFixed(1)}%`
                      : 'N/A (Model Not Trained)'}
                  </p>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-4 sm:grid-cols-3">
                <div className="rounded-lg bg-[#F5F7F4] p-3">
                  <p className="text-xs text-[#465B4C]">Green Canopy Index (ExG)</p>
                  <p className="mt-1 font-mono font-semibold tabular-nums text-[#112217]">
                    {(report.visual_indicators.excess_green_foliage_ratio * 100).toFixed(1)}%
                  </p>
                </div>
                <div className="rounded-lg bg-[#F5F7F4] p-3">
                  <p className="text-xs text-[#465B4C]">Dry / Chlorosis Ratio</p>
                  <p className="mt-1 font-mono font-semibold tabular-nums text-[#112217]">
                    {(report.visual_indicators.yellow_brown_stress_ratio * 100).toFixed(1)}%
                  </p>
                </div>
                <div className="rounded-lg bg-[#F5F7F4] p-3">
                  <p className="text-xs text-[#465B4C]">Sharpness (Laplacian)</p>
                  <p className="mt-1 font-mono font-semibold tabular-nums text-[#112217]">
                    {report.quality_metrics.sharpness_laplacian_var}
                  </p>
                </div>
                <div className="rounded-lg bg-[#F5F7F4] p-3">
                  <p className="text-xs text-[#465B4C]">Preliminary Risk</p>
                  <p className="mt-1 font-mono text-xs font-semibold text-[#112217]">
                    {report.preliminary_risk_category.replace(/_/g, ' ')}
                  </p>
                </div>
                <div className="rounded-lg bg-[#F5F7F4] p-3">
                  <p className="text-xs text-[#465B4C]">Verification Status</p>
                  <p className="mt-1 text-xs font-semibold text-[#112217]">
                    {report.verification_status.replace(/_/g, ' ')}
                  </p>
                </div>
                <div className="rounded-lg bg-[#F5F7F4] p-3">
                  <p className="text-xs text-[#465B4C]">EXIF Geotag</p>
                  <p className="mt-1 font-mono text-xs text-[#112217]">
                    {report.exif_metadata.is_geotagged
                      ? `${report.exif_metadata.exif_latitude}, ${report.exif_metadata.exif_longitude}`
                      : 'No EXIF GPS'}
                  </p>
                </div>
              </div>

              <div className="space-y-1.5 rounded-lg border border-[#D9E2D9] bg-[#F5F7F4] p-3.5 text-xs text-[#465B4C]">
                <p>
                  <strong className="text-[#112217]">Visual Health Note:</strong> {report.visual_indicators.health_summary}
                </p>
                <p>
                  <strong className="text-[#112217]">Statutory Disclaimer:</strong> {report.advisory_notice}
                </p>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
