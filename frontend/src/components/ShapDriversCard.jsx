import React, { useMemo, useState } from 'react';
import { Sparkles } from 'lucide-react';
import { formatCurrency } from '../utils';

function formatFeatureValue(feature, value) {
  if (feature === 'gap_anomaly' || feature === 'is_single_purchase') {
    return value >= 0.5 ? 'Yes (1)' : 'No (0)';
  }
  if (
    feature === 'monetary' ||
    feature === 'avg_order_value' ||
    feature.startsWith('rev_last_')
  ) {
    return formatCurrency(value, 0);
  }
  if (feature.endsWith('_days')) {
    return `${Math.round(value)}d`;
  }
  return Number.isInteger(value) ? String(value) : value.toFixed(1);
}

export default function ShapDriversCard({ explanation, loading = false, error = null }) {
  const [stage, setStage] = useState('spend');

  const drivers = useMemo(() => {
    if (!explanation) return [];
    const list =
      stage === 'propensity'
        ? explanation.propensity_drivers
        : explanation.spend_drivers;
    return (list || []).slice(0, 8);
  }, [explanation, stage]);

  const maxAbs = useMemo(() => {
    const vals = drivers.map((d) => Math.abs(d.shap_value));
    return Math.max(0.05, ...vals);
  }, [drivers]);

  if (loading) {
    return (
      <div className="p-4 rounded-xl bg-slate-900/70 border border-slate-800 text-xs text-slate-400">
        Computing TreeSHAP feature contributions...
      </div>
    );
  }

  if (error) {
    return (
      <div className="p-4 rounded-xl bg-slate-900/70 border border-slate-800 text-xs text-slate-400">
        {error}
      </div>
    );
  }

  if (!explanation) return null;

  return (
    <div className="p-4 rounded-xl bg-slate-900/70 border border-slate-800 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-xs font-semibold text-white">
          <Sparkles className="w-4 h-4 text-indigo-400" />
          <span>SHAP Score Drivers ({explanation.horizon}d)</span>
        </div>

        <div className="inline-flex rounded-lg bg-slate-950 border border-slate-800 p-0.5 text-[11px]">
          <button
            type="button"
            onClick={() => setStage('spend')}
            className={`px-2.5 py-1 rounded-md font-medium transition ${
              stage === 'spend'
                ? 'bg-indigo-600 text-white'
                : 'text-slate-400 hover:text-white'
            }`}
          >
            Spend Model
          </button>
          <button
            type="button"
            onClick={() => setStage('propensity')}
            className={`px-2.5 py-1 rounded-md font-medium transition ${
              stage === 'propensity'
                ? 'bg-indigo-600 text-white'
                : 'text-slate-400 hover:text-white'
            }`}
          >
            Propensity Model
          </button>
        </div>
      </div>

      {/* Stage breakdown */}
      <div className="grid grid-cols-2 gap-2 text-xs">
        <div className="px-3 py-2 rounded-lg bg-slate-950/70 border border-slate-800/80">
          <span className="text-slate-400 block text-[11px]">P(Active in {explanation.horizon}d)</span>
          <span className="font-semibold text-indigo-300 tabular-nums">
            {(explanation.purchase_probability * 100).toFixed(1)}%
          </span>
        </div>
        <div className="px-3 py-2 rounded-lg bg-slate-950/70 border border-slate-800/80">
          <span className="text-slate-400 block text-[11px]">Expected Spend if Active</span>
          <span className="font-semibold text-emerald-300 tabular-nums">
            {formatCurrency(explanation.expected_conditional_spend, 2)}
          </span>
        </div>
      </div>

      {/* Top SHAP bars */}
      <div className="space-y-2">
        {drivers.map((d) => {
          const pct = Math.min(100, (Math.abs(d.shap_value) / maxAbs) * 100);
          const isPos = d.shap_value >= 0;
          return (
            <div key={d.feature} className="space-y-1 text-[11px]">
              <div className="flex items-center justify-between gap-2">
                <span className="text-slate-200 truncate">
                  {d.label}{' '}
                  <span className="text-slate-500 font-mono">
                    ({formatFeatureValue(d.feature, d.value)})
                  </span>
                </span>
                <span
                  className={`font-mono font-semibold tabular-nums flex-shrink-0 ${
                    isPos ? 'text-emerald-400' : 'text-rose-400'
                  }`}
                >
                  {isPos ? '+' : ''}
                  {d.shap_value.toFixed(3)}
                </span>
              </div>
              <div className="h-1.5 rounded-full bg-slate-950 overflow-hidden">
                <div
                  className={`h-full rounded-full ${
                    isPos ? 'bg-emerald-500/80' : 'bg-rose-500/80'
                  }`}
                  style={{ width: `${Math.max(3, pct)}%` }}
                />
              </div>
            </div>
          );
        })}
      </div>

      <p className="text-[11px] text-slate-500">
        {stage === 'spend'
          ? 'Contributions to Stage 2 conditional log-spend prediction (positive pushes forecast up).'
          : 'Contributions to Stage 1 purchase probability log-odds (positive increases return likelihood).'}
      </p>
    </div>
  );
}
