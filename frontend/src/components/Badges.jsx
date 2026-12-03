import React from 'react';
import { AlertTriangle, CheckCircle2 } from 'lucide-react';
import { TIER_META } from '../utils';

export function TierBadge({ tier }) {
  const style = TIER_META[tier] || TIER_META.Silver;
  return (
    <span
      className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold border ${style.bg} ${style.text} ${style.border}`}
    >
      {tier}
    </span>
  );
}

export function AtRiskBadge({ atRisk }) {
  if (atRisk) {
    return (
      <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-red-500/15 text-red-300 border border-red-500/35">
        <AlertTriangle className="w-3 h-3" />
        At-Risk
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium bg-emerald-500/10 text-emerald-300 border border-emerald-500/25">
      <CheckCircle2 className="w-3 h-3" />
      Healthy
    </span>
  );
}
