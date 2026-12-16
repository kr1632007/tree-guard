import {CheckCircle2, FileText, MapPin, Shield, Sprout} from 'lucide-react';
import {Link} from 'react-router-dom';

export function AboutPage() {
  const pillars = [
    {
      icon: FileText,
      title: 'Statutory Rule Engine',
      desc: 'Applications are routed automatically based on land classification (Patta, Government, Institutional, Hill Area), scheduled timber species (Teak, Rosewood, Sandalwood), and tree count thresholds.',
    },
    {
      icon: MapPin,
      title: 'Spatial Accountability',
      desc: 'Every application plot, field inspection GPS ping, tree removal tally, and compensatory sapling lot is mapped over Kanniyakumari District taluks and villages.',
    },
    {
      icon: Sprout,
      title: 'Post-Approval Stewardship',
      desc: 'Clearances do not end at the order copy. Officers verify actual felled tree counts against permitted limits and audit compensatory sapling survival rates.',
    },
    {
      icon: Shield,
      title: 'Immutable Audit Trail',
      desc: 'Every login, officer assignment, workflow forward, clarification request, and approval condition is recorded with actor role, timestamp, and remarks.',
    },
  ];

  return (
    <div className="mx-auto max-w-5xl px-4 sm:px-6 py-12 space-y-10">
      <div className="space-y-3">
        <span className="inline-block rounded-md border border-[#14532D]/25 bg-white px-3 py-1 text-xs font-semibold text-[#14532D]">
          Institutional Mandate
        </span>
        <h1 className="font-display text-3xl sm:text-4xl font-extrabold text-[#112217]">
          About TREE GUARD — Padmanabhapuram Sub-Division
        </h1>
        <p className="text-base text-[#465B4C] leading-relaxed">
          Commissioned for the Office of the Sub-Collector, Padmanabhapuram, Revenue Administration, Kanniyakumari
          District, TREE GUARD replaces manual file movement with a unified, real-time digital governance platform
          connecting citizens, Village Administrative Officers, Tahsildars, Forest Officers, and the Sub-Collector.
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        {pillars.map((p) => {
          const Icon = p.icon;
          return (
            <div key={p.title} className="tg-surface-card p-6 space-y-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-[#14532D]/10 text-[#14532D]">
                <Icon className="h-5 w-5" />
              </div>
              <h2 className="font-display text-lg font-bold text-[#112217]">{p.title}</h2>
              <p className="text-sm text-[#465B4C] leading-relaxed">{p.desc}</p>
            </div>
          );
        })}
      </div>

      <div className="tg-surface-card p-6 sm:p-8 space-y-4">
        <h2 className="font-display text-xl font-bold text-[#112217]">Competent Authority Matrix</h2>
        <div className="space-y-2.5 text-sm text-[#374B3C]">
          <p className="flex items-start gap-2.5">
            <CheckCircle2 className="h-4 w-4 text-[#14532D] shrink-0 mt-0.5" />
            <span>
              <strong>Non-Scheduled Patta Trees (1–4 trees):</strong> Delegated clearance by the jurisdictional
              Tahsildar following VAO survey verification.
            </span>
          </p>
          <p className="flex items-start gap-2.5">
            <CheckCircle2 className="h-4 w-4 text-[#14532D] shrink-0 mt-0.5" />
            <span>
              <strong>Scheduled Timber, Bulk Felling (5+ trees), Hill/Government Lands:</strong> Joint scrutiny by VAO,
              Tahsildar, and Forest Officer with final statutory order by the Sub-Collector, Padmanabhapuram.
            </span>
          </p>
        </div>
        <div className="pt-2 flex flex-wrap gap-3">
          <Link to="/track" className="tg-btn-secondary">Track an Application</Link>
          <Link to="/signup" className="tg-btn-primary">Register Citizen Account</Link>
        </div>
      </div>
    </div>
  );
}
