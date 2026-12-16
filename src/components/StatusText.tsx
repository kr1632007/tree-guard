export function StatusText({status}: {status: string}) {
  const normalized = (status || 'UNKNOWN').toUpperCase();

  const styleMap: Record<string, {dot: string; text: string; bg: string; border: string}> = {
    APPROVED: {
      dot: 'bg-emerald-600',
      text: 'text-emerald-900',
      bg: 'bg-emerald-50/90',
      border: 'border-emerald-200',
    },
    VERIFIED_COMPLIANT: {
      dot: 'bg-emerald-600',
      text: 'text-emerald-900',
      bg: 'bg-emerald-50/90',
      border: 'border-emerald-200',
    },
    ACTIVE_MONITORING: {
      dot: 'bg-emerald-600',
      text: 'text-emerald-900',
      bg: 'bg-emerald-50/90',
      border: 'border-emerald-200',
    },
    CONNECTED: {
      dot: 'bg-emerald-600',
      text: 'text-emerald-900',
      bg: 'bg-emerald-50/90',
      border: 'border-emerald-200',
    },
    ALIVE: {
      dot: 'bg-emerald-600',
      text: 'text-emerald-900',
      bg: 'bg-emerald-50/90',
      border: 'border-emerald-200',
    },
    REPLACED: {
      dot: 'bg-teal-600',
      text: 'text-teal-900',
      bg: 'bg-teal-50/90',
      border: 'border-teal-200',
    },
    REJECTED: {
      dot: 'bg-red-600',
      text: 'text-red-900',
      bg: 'bg-red-50/90',
      border: 'border-red-200',
    },
    NON_COMPLIANT_FLAGGED: {
      dot: 'bg-red-600',
      text: 'text-red-900',
      bg: 'bg-red-50/90',
      border: 'border-red-200',
    },
    MISMATCH_FLAGGED: {
      dot: 'bg-red-600',
      text: 'text-red-900',
      bg: 'bg-red-50/90',
      border: 'border-red-200',
    },
    DEAD: {
      dot: 'bg-red-600',
      text: 'text-red-900',
      bg: 'bg-red-50/90',
      border: 'border-red-200',
    },
    UNDER_REVIEW: {
      dot: 'bg-sky-600',
      text: 'text-sky-900',
      bg: 'bg-sky-50/90',
      border: 'border-sky-200',
    },
    SUBMITTED: {
      dot: 'bg-sky-600',
      text: 'text-sky-900',
      bg: 'bg-sky-50/90',
      border: 'border-sky-200',
    },
    CLARIFICATION_REQUIRED: {
      dot: 'bg-amber-600',
      text: 'text-amber-900',
      bg: 'bg-amber-50/90',
      border: 'border-amber-200',
    },
    PARTIAL_PLANTATION: {
      dot: 'bg-amber-600',
      text: 'text-amber-900',
      bg: 'bg-amber-50/90',
      border: 'border-amber-200',
    },
    PENDING_REMOVAL: {
      dot: 'bg-amber-600',
      text: 'text-amber-900',
      bg: 'bg-amber-50/90',
      border: 'border-amber-200',
    },
    PENDING_PLANTATION: {
      dot: 'bg-amber-600',
      text: 'text-amber-900',
      bg: 'bg-amber-50/90',
      border: 'border-amber-200',
    },
    NEEDS_INSPECTION: {
      dot: 'bg-amber-600',
      text: 'text-amber-900',
      bg: 'bg-amber-50/90',
      border: 'border-amber-200',
    },
    DRAFT: {
      dot: 'bg-slate-400',
      text: 'text-slate-700',
      bg: 'bg-slate-50',
      border: 'border-slate-200',
    },
  };

  const token = styleMap[normalized] || {
    dot: 'bg-slate-500',
    text: 'text-slate-800',
    bg: 'bg-slate-50',
    border: 'border-slate-200',
  };

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 text-[11px] font-semibold tracking-tight ${token.bg} ${token.border} ${token.text}`}
    >
      <span className={`h-1.5 w-1.5 shrink-0 rounded-xs ${token.dot}`} />
      <span>{normalized.replace(/_/g, ' ')}</span>
    </span>
  );
}
