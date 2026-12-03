import React, { useEffect, useState } from 'react';
import { Sliders, RotateCcw } from 'lucide-react';
import { api } from '../api';
import { formatCurrency } from '../utils';
import { AtRiskBadge, TierBadge } from './Badges';
import ShapDriversCard from './ShapDriversCard';

const PRESETS = {
  vip: {
    label: 'VIP Regular',
    frequency: 12,
    avg_order_value: 340,
    avg_qty_per_order: 45,
    avg_distinct_products_per_order: 16,
    tenure_days: 320,
    recency_days: 14,
    mean_gap_days: 26,
    std_gap_days: 8,
    gap_anomaly: 0,
    rev_last_30d: 680,
    rev_last_60d: 1020,
    rev_last_90d: 1360,
    rev_last_180d: 2380,
  },
  dormant: {
    label: 'At-Risk High-Value',
    frequency: 8,
    avg_order_value: 420,
    avg_qty_per_order: 35,
    avg_distinct_products_per_order: 14,
    tenure_days: 340,
    recency_days: 135,
    mean_gap_days: 29,
    std_gap_days: 11,
    gap_anomaly: 1,
    rev_last_30d: 0,
    rev_last_60d: 0,
    rev_last_90d: 0,
    rev_last_180d: 420,
  },
  single: {
    label: 'Single-Order Buyer',
    frequency: 1,
    avg_order_value: 95,
    avg_qty_per_order: 6,
    avg_distinct_products_per_order: 4,
    tenure_days: 90,
    recency_days: 90,
    mean_gap_days: 0,
    std_gap_days: 0,
    gap_anomaly: 0,
    rev_last_30d: 0,
    rev_last_60d: 0,
    rev_last_90d: 95,
    rev_last_180d: 95,
  },
};

function SliderField({ label, value, min, max, step = 1, unit = '', onChange }) {
  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between text-xs">
        <span className="text-slate-300">{label}</span>
        <span className="font-mono font-semibold text-indigo-300 tabular-nums">
          {unit === '$' ? formatCurrency(value, 0) : `${value}${unit}`}
        </span>
      </div>
      <input
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        className="w-full accent-indigo-500 cursor-pointer"
      />
    </div>
  );
}

export default function SimulatorView() {
  const [form, setForm] = useState(PRESETS.vip);
  const [prediction, setPrediction] = useState(null);
  const [explanation, setExplanation] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const monetary = form.frequency * form.avg_order_value;
  const isSingle = form.frequency === 1 ? 1 : 0;

  useEffect(() => {
    const timer = setTimeout(async () => {
      setLoading(true);
      setError(null);
      try {
        const payload = {
          frequency: form.frequency,
          monetary,
          avg_order_value: form.avg_order_value,
          avg_qty_per_order: form.avg_qty_per_order,
          avg_distinct_products_per_order: form.avg_distinct_products_per_order,
          recency_days: Math.min(form.recency_days, form.tenure_days),
          tenure_days: form.tenure_days,
          mean_gap_days: form.frequency === 1 ? 0 : form.mean_gap_days,
          std_gap_days: form.frequency <= 2 ? 0 : form.std_gap_days,
          gap_anomaly: form.frequency === 1 ? 0 : form.gap_anomaly,
          rev_last_30d: form.rev_last_30d,
          rev_last_60d: Math.max(form.rev_last_30d, form.rev_last_60d),
          rev_last_90d: Math.max(form.rev_last_60d, form.rev_last_90d),
          rev_last_180d: Math.max(form.rev_last_90d, form.rev_last_180d),
          is_single_purchase: isSingle,
        };
        const [res, exp] = await Promise.all([
          api.simulate(payload),
          api.explainSimulate(payload, 360),
        ]);
        setPrediction(res);
        setExplanation(exp);
      } catch (err) {
        setError(err.message);
      } finally {
        setLoading(false);
      }
    }, 140);
    return () => clearTimeout(timer);
  }, [form, monetary, isSingle]);

  const update = (key, val) => setForm((prev) => ({ ...prev, [key]: val }));

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-white">Interactive What-If CLV Simulator</h2>
          <p className="text-sm text-slate-400">
            Adjust RFM and behavioral gap signals to run real-time inference against the FastAPI XGBoost models.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {Object.entries(PRESETS).map(([key, preset]) => (
            <button
              key={key}
              onClick={() => setForm(preset)}
              className="px-3 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs font-medium text-slate-200 transition"
            >
              {preset.label}
            </button>
          ))}
          <button
            onClick={() => setForm(PRESETS.vip)}
            className="p-1.5 rounded-xl bg-slate-900 border border-slate-800 text-slate-400 hover:text-white"
            title="Reset"
          >
            <RotateCcw className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* Live Output Banner */}
      <div className="bg-gradient-to-br from-indigo-950/50 via-[#111827] to-[#111827] border border-indigo-500/30 rounded-2xl p-6">
        <div className="flex flex-wrap items-center justify-between gap-4 mb-4">
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-indigo-300">
            <Sliders className="w-4 h-4" />
            Live Model Output
            {loading && <span className="text-slate-400 font-normal">(scoring...)</span>}
          </div>
          {prediction && (
            <div className="flex items-center gap-2">
              <TierBadge tier={prediction.value_tier} />
              <AtRiskBadge atRisk={prediction.at_risk_high_value} />
            </div>
          )}
        </div>

        {error && <div className="text-xs text-red-400">{error}</div>}

        {prediction && (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="p-4 rounded-xl bg-slate-950/60 border border-slate-800">
              <div className="text-xs text-slate-400">Predicted 180d CLV</div>
              <div className="mt-1 text-2xl font-bold text-white tabular-nums">
                {formatCurrency(prediction.pred_clv_180, 2)}
              </div>
              <div className="mt-1 text-[11px] text-slate-500 tabular-nums">
                Band: {formatCurrency(Math.max(0, prediction.pred_clv_180_p10), 0)} –{' '}
                {formatCurrency(prediction.pred_clv_180_p90, 0)}
              </div>
            </div>

            <div className="p-4 rounded-xl bg-slate-950/60 border border-indigo-500/30">
              <div className="text-xs text-indigo-300">Predicted 360d CLV</div>
              <div className="mt-1 text-2xl font-bold text-indigo-300 tabular-nums">
                {formatCurrency(prediction.pred_clv_360, 2)}
              </div>
              <div className="mt-1 text-[11px] text-slate-500 tabular-nums">
                P50 Median: {formatCurrency(Math.max(0, prediction.pred_clv_360_p50), 2)}
              </div>
            </div>

            <div className="p-4 rounded-xl bg-slate-950/60 border border-slate-800">
              <div className="text-xs text-slate-400">360d P10 – P90 Range</div>
              <div className="mt-1 text-lg font-bold text-slate-200 tabular-nums">
                {formatCurrency(Math.max(0, prediction.pred_clv_360_p10), 0)} –{' '}
                {formatCurrency(prediction.pred_clv_360_p90, 0)}
              </div>
              <div className="mt-1 text-[11px] text-slate-500">Quantile regression interval</div>
            </div>

            <div className="p-4 rounded-xl bg-slate-950/60 border border-slate-800">
              <div className="text-xs text-slate-400">Historical Monetary</div>
              <div className="mt-1 text-2xl font-bold text-slate-200 tabular-nums">
                {formatCurrency(monetary, 0)}
              </div>
              <div className="mt-1 text-[11px] text-slate-500">
                {form.frequency} orders × {formatCurrency(form.avg_order_value, 0)}
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Sliders Grid */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        <div className="bg-[#111827]/90 border border-slate-800 rounded-2xl p-5 space-y-4">
          <h3 className="text-sm font-semibold text-white border-b border-slate-800 pb-2">
            Order & Basket Profile
          </h3>
          <SliderField
            label="Past Frequency (Orders)"
            value={form.frequency}
            min={1}
            max={40}
            onChange={(v) => update('frequency', v)}
          />
          <SliderField
            label="Average Order Value"
            value={form.avg_order_value}
            min={15}
            max={1500}
            step={10}
            unit="$"
            onChange={(v) => update('avg_order_value', v)}
          />
          <SliderField
            label="Avg Quantity / Order"
            value={form.avg_qty_per_order}
            min={1}
            max={250}
            onChange={(v) => update('avg_qty_per_order', v)}
          />
          <SliderField
            label="Avg Distinct Products / Order"
            value={form.avg_distinct_products_per_order}
            min={1}
            max={50}
            onChange={(v) => update('avg_distinct_products_per_order', v)}
          />
        </div>

        <div className="bg-[#111827]/90 border border-slate-800 rounded-2xl p-5 space-y-4">
          <h3 className="text-sm font-semibold text-white border-b border-slate-800 pb-2">
            Cadence & Gap Anomaly
          </h3>
          <SliderField
            label="Tenure"
            value={form.tenure_days}
            min={1}
            max={730}
            unit="d"
            onChange={(v) => update('tenure_days', v)}
          />
          <SliderField
            label="Recency (Days since last order)"
            value={Math.min(form.recency_days, form.tenure_days)}
            min={0}
            max={form.tenure_days}
            unit="d"
            onChange={(v) => update('recency_days', v)}
          />
          <SliderField
            label="Mean Inter-Purchase Gap"
            value={form.mean_gap_days}
            min={1}
            max={180}
            unit="d"
            onChange={(v) => update('mean_gap_days', v)}
          />
          <SliderField
            label="Gap Std Deviation"
            value={form.std_gap_days}
            min={0}
            max={90}
            unit="d"
            onChange={(v) => update('std_gap_days', v)}
          />
          <label className="flex items-center justify-between pt-2 border-t border-slate-800 text-xs text-slate-300 cursor-pointer">
            <span>Gap Anomaly Flag (recency &gt; μ + 1.5σ)</span>
            <input
              type="checkbox"
              checked={form.gap_anomaly === 1}
              onChange={(e) => update('gap_anomaly', e.target.checked ? 1 : 0)}
              className="rounded bg-slate-950 border-slate-700 text-red-500 focus:ring-0"
            />
          </label>
        </div>

        <div className="bg-[#111827]/90 border border-slate-800 rounded-2xl p-5 space-y-4">
          <h3 className="text-sm font-semibold text-white border-b border-slate-800 pb-2">
            Rolling Spend Momentum
          </h3>
          <SliderField
            label="Revenue Last 30 Days"
            value={form.rev_last_30d}
            min={0}
            max={5000}
            step={25}
            unit="$"
            onChange={(v) => update('rev_last_30d', v)}
          />
          <SliderField
            label="Revenue Last 60 Days"
            value={form.rev_last_60d}
            min={0}
            max={8000}
            step={50}
            unit="$"
            onChange={(v) => update('rev_last_60d', v)}
          />
          <SliderField
            label="Revenue Last 90 Days"
            value={form.rev_last_90d}
            min={0}
            max={10000}
            step={50}
            unit="$"
            onChange={(v) => update('rev_last_90d', v)}
          />
          <SliderField
            label="Revenue Last 180 Days"
            value={form.rev_last_180d}
            min={0}
            max={15000}
            step={100}
            unit="$"
            onChange={(v) => update('rev_last_180d', v)}
          />
        </div>
      </div>

      {explanation && <ShapDriversCard explanation={explanation} />}
    </div>
  );
}
