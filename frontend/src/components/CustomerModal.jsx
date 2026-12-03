import React, { useEffect, useState } from 'react';
import { X } from 'lucide-react';
import { api } from '../api';
import { formatCurrency } from '../utils';
import { AtRiskBadge, TierBadge } from './Badges';
import ShapDriversCard from './ShapDriversCard';

function QuantileBand({ label, point, p10, p50, p90, maxScale }) {
  const safeP10 = Math.max(0, p10);
  const safeP50 = Math.max(0, p50);
  const safeP90 = Math.max(safeP10, p90);
  const safePt = Math.max(0, point);

  const leftPct = (safeP10 / maxScale) * 100;
  const widthPct = Math.max(2, ((safeP90 - safeP10) / maxScale) * 100);
  const ptPct = Math.min(100, (safePt / maxScale) * 100);
  const p50Pct = Math.min(100, (safeP50 / maxScale) * 100);

  return (
    <div className="p-4 rounded-xl bg-slate-900/70 border border-slate-800 space-y-3">
      <div className="flex items-center justify-between">
        <span className="text-xs font-semibold text-slate-300">{label}</span>
        <span className="text-base font-bold text-white tabular-nums">
          {formatCurrency(safePt, 2)}
        </span>
      </div>

      <div className="relative h-3 rounded-full bg-slate-950 border border-slate-800">
        <div
          className="absolute top-0 bottom-0 rounded-full bg-indigo-500/30 border border-indigo-400/50"
          style={{ left: `${leftPct}%`, width: `${widthPct}%` }}
        />
        <div
          title="Median (P50)"
          className="absolute top-0 bottom-0 w-0.5 bg-amber-400"
          style={{ left: `${p50Pct}%` }}
        />
        <div
          title="Point Estimate"
          className="absolute top-1/2 -translate-y-1/2 w-3.5 h-3.5 rounded-full bg-indigo-400 border-2 border-white shadow"
          style={{ left: `calc(${ptPct}% - 7px)` }}
        />
      </div>

      <div className="grid grid-cols-3 gap-2 text-[11px] tabular-nums">
        <div>
          <span className="text-slate-500 block">P10 Floor</span>
          <span className="text-slate-200 font-medium">{formatCurrency(safeP10, 2)}</span>
        </div>
        <div className="text-center">
          <span className="text-amber-400/80 block">P50 Median</span>
          <span className="text-slate-200 font-medium">{formatCurrency(safeP50, 2)}</span>
        </div>
        <div className="text-right">
          <span className="text-slate-500 block">P90 Ceiling</span>
          <span className="text-slate-200 font-medium">{formatCurrency(safeP90, 2)}</span>
        </div>
      </div>
    </div>
  );
}

export default function CustomerModal({ customer, activeSource, onClose }) {
  const [horizon, setHorizon] = useState(360);
  const [explanation, setExplanation] = useState(null);
  const [shapLoading, setShapLoading] = useState(false);
  const [shapError, setShapError] = useState(null);

  const jobId = activeSource?.startsWith('job:') ? activeSource.replace(/^job:/, '') : null;

  useEffect(() => {
    if (!customer || !jobId) {
      setExplanation(null);
      setShapError(null);
      return;
    }
    let cancelled = false;
    setShapLoading(true);
    setShapError(null);
    api
      .explainJobCustomer(jobId, customer.customer_id, horizon)
      .then((res) => {
        if (!cancelled) setExplanation(res);
      })
      .catch((err) => {
        if (!cancelled) setShapError(err.message);
      })
      .finally(() => {
        if (!cancelled) setShapLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [customer, jobId, horizon]);

  if (!customer) return null;

  const maxScale = Math.max(
    100,
    customer.pred_clv_360_p90,
    customer.pred_clv_360,
    customer.pred_clv_180_p90
  ) * 1.1;

  return (
    <div
      className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4 overflow-y-auto"
      onClick={onClose}
    >
      <div
        className="bg-[#111827] border border-slate-700 rounded-2xl max-w-2xl w-full p-6 shadow-2xl space-y-5 my-8 max-h-[90vh] overflow-y-auto"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between">
          <div>
            <div className="text-xs text-slate-400 uppercase tracking-wider">Customer Forecast Profile</div>
            <div className="mt-1 flex items-center gap-2.5">
              <h3 className="text-xl font-bold font-mono text-white">#{customer.customer_id}</h3>
              <TierBadge tier={customer.value_tier} />
              <AtRiskBadge atRisk={customer.at_risk_high_value} />
            </div>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <QuantileBand
            label="180-Day CLV Horizon"
            point={customer.pred_clv_180}
            p10={customer.pred_clv_180_p10}
            p50={customer.pred_clv_180_p50}
            p90={customer.pred_clv_180_p90}
            maxScale={maxScale}
          />
          <QuantileBand
            label="360-Day CLV Horizon"
            point={customer.pred_clv_360}
            p10={customer.pred_clv_360_p10}
            p50={customer.pred_clv_360_p50}
            p90={customer.pred_clv_360_p90}
            maxScale={maxScale}
          />
        </div>

        {jobId ? (
          <div className="space-y-2">
            <div className="flex items-center justify-end gap-1 text-[11px]">
              <span className="text-slate-400 mr-1">Explain Horizon:</span>
              {[180, 360].map((h) => (
                <button
                  key={h}
                  type="button"
                  onClick={() => setHorizon(h)}
                  className={`px-2.5 py-1 rounded-lg border font-medium transition ${
                    horizon === h
                      ? 'bg-indigo-600 border-indigo-500 text-white'
                      : 'bg-slate-900 border-slate-800 text-slate-400 hover:text-white'
                  }`}
                >
                  {h}d
                </button>
              ))}
            </div>
            <ShapDriversCard
              explanation={explanation}
              loading={shapLoading}
              error={shapError}
            />
          </div>
        ) : (
          <div className="p-4 rounded-xl bg-slate-900/60 border border-slate-800 text-xs text-slate-400 leading-relaxed">
            Per-customer SHAP drivers are available for any uploaded CSV (including the 1-click 500-row demo in <span className="text-slate-200 font-medium">Score CSV</span>) and in the <span className="text-slate-200 font-medium">What-If Sim</span>. The pre-computed baseline retention list stores predictions only.
          </div>
        )}

        <p className="text-xs text-slate-400 leading-relaxed">
          The point estimate combines the XGBoost purchase propensity classifier with the conditional
          spend regressor. Shaded intervals represent the non-parametric P10–P90 quantile bounds.
        </p>
      </div>
    </div>
  );
}
