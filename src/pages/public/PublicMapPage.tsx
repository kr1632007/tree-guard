import {Link} from 'react-router-dom';
import {GisTreeMap} from '../../components/GisTreeMap';

export function PublicMapPage() {
  return (
    <div className="mx-auto max-w-7xl px-4 sm:px-6 py-8 space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl sm:text-3xl font-bold text-[#112217]">
            GIS Cadastral &amp; Canopy Monitoring Map
          </h1>
          <p className="text-sm text-[#465B4C]">
            Public spatial registry of submitted tree-cutting plots, compensatory plantation lots, and verified satellite
            alerts across Kanniyakumari District.
          </p>
        </div>
        <div className="flex items-center gap-2 shrink-0">
          <Link to="/track" className="tg-btn-secondary text-xs">Track by ID</Link>
          <Link to="/citizen/apply" className="tg-btn-primary text-xs">Apply Online</Link>
        </div>
      </div>
      <div className="rounded-xl overflow-hidden border border-[#D9E2D9] bg-white shadow-xs">
        <GisTreeMap heightClass="h-[620px]" />
      </div>
    </div>
  );
}
