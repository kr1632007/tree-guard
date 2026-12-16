import {ArrowRight, CheckCircle2, Cpu, FileSearch, MapPin, Satellite, ShieldCheck, Sprout, Trees} from 'lucide-react';
import {useEffect, useState} from 'react';
import {Link} from 'react-router-dom';
import canopyHeroImg from '../../assets/images/western_ghats_canopy_1797161620245.jpg';
import saplingFieldImg from '../../assets/images/sapling_stewardship_field_1797161620062.jpg';
import {api} from '../../services/api';

interface PublicOverview {
  authority: string;
  total_jurisdictions: number;
  total_taluks: number;
  total_applications: number;
  approved_applications: number;
  pending_applications: number;
  saplings_required: number;
  saplings_planted: number;
}

export function HomePage() {
  const [overview, setOverview] = useState<PublicOverview | null>(null);

  useEffect(() => {
    let active = true;
    api
      .get<PublicOverview>('/api/public/overview')
      .then((res) => {
        if (active && res.data && typeof res.data === 'object' && 'total_applications' in res.data) {
          setOverview(res.data);
        }
      })
      .catch(() => {
        // leave null on network error
      });
    return () => {
      active = false;
    };
  }, []);

  const kpiCards = [
    {
      label: 'Gazetted Jurisdictions',
      value: overview ? (overview.total_jurisdictions ?? 0).toLocaleString() : '—',
      sub: overview ? `${overview.total_taluks ?? 0} Taluks Covered` : 'Loading jurisdiction registry',
    },
    {
      label: 'Registered Applications',
      value: overview ? (overview.total_applications ?? 0).toLocaleString() : '—',
      sub: overview ? `${overview.pending_applications ?? 0} currently under review` : 'Live database records',
    },
    {
      label: 'Permits Issued',
      value: overview ? (overview.approved_applications ?? 0).toLocaleString() : '—',
      sub: 'Competent authority orders',
    },
    {
      label: 'Compensatory Saplings',
      value: overview ? (overview.saplings_planted ?? 0).toLocaleString() : '—',
      sub: overview ? `of ${(overview.saplings_required ?? 0).toLocaleString()} required planted` : 'Survival tracked',
    },
  ];

  const workflowStages = [
    {
      step: '01',
      title: 'Citizen Application & Geotagging',
      desc: 'Submit survey details, tree species counts, land records, and plot GPS coordinates online.',
    },
    {
      step: '02',
      title: 'Revenue Scrutiny (VAO & Tahsildar)',
      desc: 'Village and Taluk Revenue officers verify survey numbers, patta ownership, and land classification.',
    },
    {
      step: '03',
      title: 'Forest Officer Field Inspection',
      desc: 'On-site GPS inspection, species confirmation, AI image advisory, and photographic documentation.',
    },
    {
      step: '04',
      title: 'Sub-Collector Order & Plantation Audit',
      desc: 'Statutory decision order followed by removal tally verification and compensatory sapling survival monitoring.',
    },
  ];

  return (
    <div className="space-y-16 pb-20">
      {/* Asymmetric Editorial Hero */}
      <section className="border-b border-[#D9E2D9] bg-white">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 py-12 lg:py-16 grid grid-cols-1 lg:grid-cols-12 gap-10 items-center">
          <div className="lg:col-span-7 space-y-6">
            <div className="inline-flex items-center gap-2 rounded-md border border-[#14532D]/25 bg-[#F5F7F4] px-3 py-1.5 text-xs font-semibold text-[#14532D]">
              <Trees className="h-4 w-4" />
              Office of the Sub-Collector, Padmanabhapuram — Kanniyakumari District
            </div>

            <h1 className="font-display text-3xl sm:text-5xl font-extrabold tracking-tight text-[#112217] leading-[1.12]">
              Digital Tree-Cutting Permission &amp; Canopy Monitoring Platform
            </h1>

            <p className="text-base sm:text-lg text-[#465B4C] max-w-2xl leading-relaxed">
              Statutory end-to-end governance for private and institutional tree removal permits across Padmanabhapuram
              sub-division—combining multi-tier revenue and forest verification, GIS cadastral mapping, and compensatory
              sapling survival audits.
            </p>

            <div className="flex flex-wrap items-center gap-3 pt-1">
              <Link to="/citizen/apply" className="tg-btn-primary px-5 py-3">
                Apply for Permission <ArrowRight className="h-4 w-4" />
              </Link>
              <Link to="/track" className="tg-btn-secondary px-5 py-3">
                <FileSearch className="h-4 w-4 text-[#14532D]" /> Track Application
              </Link>
              <Link to="/map" className="tg-btn-secondary px-5 py-3">
                <MapPin className="h-4 w-4 text-[#14532D]" /> Explore GIS Map
              </Link>
            </div>
          </div>

          <div className="lg:col-span-5">
            <div className="overflow-hidden rounded-2xl border border-[#D9E2D9] bg-[#112217] shadow-md">
              <img
                src={canopyHeroImg}
                alt="Western Ghats forest canopy in Kanniyakumari District"
                className="w-full h-64 sm:h-80 object-cover"
              />
              <div className="bg-[#112217] px-5 py-4 text-white flex items-center justify-between gap-4">
                <div>
                  <p className="text-xs font-semibold uppercase tracking-wider text-emerald-300">
                    Kanniyakumari Sub-Division
                  </p>
                  <p className="text-sm font-medium text-white/95">
                    Real-time spatial &amp; statutory oversight
                  </p>
                </div>
                <Link
                  to="/reports"
                  className="shrink-0 rounded-md border border-white/25 px-3 py-1.5 text-xs font-semibold text-white hover:bg-white/10"
                >
                  Public Reports
                </Link>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Live Public Metrics Bar */}
      <section className="mx-auto max-w-7xl px-4 sm:px-6 -mt-8">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {kpiCards.map((card) => (
            <div key={card.label} className="tg-surface-card p-5 space-y-1">
              <p className="text-xs font-semibold uppercase tracking-wider text-[#465B4C]">{card.label}</p>
              <p className="text-2xl sm:text-3xl font-extrabold text-[#112217] tabular-nums">{card.value}</p>
              <p className="text-xs text-[#465B4C]">{card.sub}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Statutory 4-Stage Workflow */}
      <section className="mx-auto max-w-7xl px-4 sm:px-6 space-y-8">
        <div className="max-w-2xl space-y-2">
          <h2 className="font-display text-2xl sm:text-3xl font-bold text-[#112217]">
            Transparent Four-Tier Statutory Clearance
          </h2>
          <p className="text-sm text-[#465B4C]">
            Every application is automatically routed by land classification, scheduled timber status, and tree count
            with immutable timestamped audit trails.
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-5">
          {workflowStages.map((s) => (
            <div key={s.step} className="tg-surface-card p-6 space-y-3">
              <span className="inline-block rounded-md bg-[#14532D]/10 px-2.5 py-1 font-mono text-xs font-bold text-[#14532D] tabular-nums">
                STAGE {s.step}
              </span>
              <h3 className="font-display text-base font-bold text-[#112217]">{s.title}</h3>
              <p className="text-xs leading-relaxed text-[#465B4C]">{s.desc}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Capabilities + Compensatory Stewardship */}
      <section className="mx-auto max-w-7xl px-4 sm:px-6 grid grid-cols-1 lg:grid-cols-12 gap-8 items-center">
        <div className="lg:col-span-5 overflow-hidden rounded-2xl border border-[#D9E2D9] bg-white shadow-xs">
          <img
            src={saplingFieldImg}
            alt="Protected native tree saplings along a Kanniyakumari rural road"
            className="w-full h-64 sm:h-72 object-cover"
          />
          <div className="p-5 border-t border-[#D9E2D9] space-y-1">
            <div className="flex items-center gap-2 text-xs font-semibold text-[#14532D]">
              <Sprout className="h-4 w-4" />
              Compensatory Afforestation Mandate
            </div>
            <p className="text-xs text-[#465B4C]">
              Every permitted felling triggers individual sapling geotagging and periodic survival inspections.
            </p>
          </div>
        </div>

        <div className="lg:col-span-7 grid grid-cols-1 sm:grid-cols-2 gap-5">
          <div className="tg-surface-card p-6 space-y-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-[#14532D]/10 text-[#14532D]">
              <Cpu className="h-5 w-5" />
            </div>
            <h3 className="font-display text-base font-bold text-[#112217]">AI Visual &amp; EXIF Triage</h3>
            <p className="text-xs leading-relaxed text-[#465B4C]">
              Computer vision quality checks, foliage stress metrics, and honest unknown fallback—advisory only, with
              final verification strictly held by Forest Officers.
            </p>
          </div>

          <div className="tg-surface-card p-6 space-y-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-[#14532D]/10 text-[#14532D]">
              <Satellite className="h-5 w-5" />
            </div>
            <h3 className="font-display text-base font-bold text-[#112217]">Sentinel-2 Canopy Watch</h3>
            <p className="text-xs leading-relaxed text-[#465B4C]">
              Multi-spectral NDVI delta analysis over monitored zones to detect and verify unpermitted canopy loss.
            </p>
          </div>

          <div className="tg-surface-card p-6 space-y-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-[#14532D]/10 text-[#14532D]">
              <ShieldCheck className="h-5 w-5" />
            </div>
            <h3 className="font-display text-base font-bold text-[#112217]">Jurisdiction Access Control</h3>
            <p className="text-xs leading-relaxed text-[#465B4C]">
              Strict role and taluk/village boundary scoping with full cryptographic audit logging of every action.
            </p>
          </div>

          <div className="tg-surface-card p-6 space-y-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-[#14532D]/10 text-[#14532D]">
              <CheckCircle2 className="h-5 w-5" />
            </div>
            <h3 className="font-display text-base font-bold text-[#112217]">Offline Field Sync</h3>
            <p className="text-xs leading-relaxed text-[#465B4C]">
              Field inspection reports queue locally in IndexedDB in low-connectivity hill tracts and sync reliably.
            </p>
          </div>
        </div>
      </section>
    </div>
  );
}
