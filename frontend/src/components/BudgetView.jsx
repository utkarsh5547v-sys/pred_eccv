import React, { useEffect, useState } from 'react';
import { Calculator, TrendingUp, Target, ShieldAlert } from 'lucide-react';
import { api } from '../api';
import { formatCurrency, formatNumber } from '../utils';

const BUDGET_PRESETS = [
  { label: 'Lean ($5k)', budget: 5000, cost: 25, uplift: 0.15 },
  { label: 'Growth ($20k)', budget: 20000, cost: 25, uplift: 0.15 },
  { label: 'VIP Rescue ($40k)', budget: 40000, cost: 50, uplift: 0.2 },
];

export default function BudgetView({ activeSource }) {
  const [budget, setBudget] = useState(20000);
  const [costPerCustomer, setCostPerCustomer] = useState(25);
  const [upliftPct, setUpliftPct] = useState(15);
  const [horizon, setHorizon] = useState(360);
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    const timer = setTimeout(async () => {
      if (budget <= 0 || costPerCustomer <= 0 || upliftPct <= 0) return;
      setLoading(true);
      setError(null);
      try {
        const res = await api.runBudgetWhatIf({
          source: activeSource,
          budget,
          cost_per_customer: costPerCustomer,
          uplift_rate: upliftPct / 100,
          horizon,
        });
        setResult(res);
      } catch (err) {
        setError(err.message);
      } finally {
        setLoading(false);
      }
    }, 150);
    return () => clearTimeout(timer);
  }, [activeSource, budget, costPerCustomer, upliftPct, horizon]);

  const strategies = result?.strategies || [];
  const maxIncRev = Math.max(
    1,
    ...strategies.map((s) => s.expected_incremental_revenue)
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-white">Retention Budget What-If & ROI</h2>
          <p className="text-sm text-slate-400">
            Compare uniform blanket campaigns against Top-N CLV and At-Risk High-Value targeting under your budget and uplift assumptions.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {BUDGET_PRESETS.map((p) => (
            <button
              key={p.label}
              onClick={() => {
                setBudget(p.budget);
                setCostPerCustomer(p.cost);
                setUpliftPct(Math.round(p.uplift * 100));
              }}
              className="px-3 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs font-medium text-slate-200 transition"
            >
              {p.label}
            </button>
          ))}
        </div>
      </div>

      {/* Controls */}
      <div className="bg-[#111827]/90 border border-slate-800 rounded-2xl p-6 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
        <div className="space-y-2">
          <div className="flex justify-between text-xs">
            <span className="text-slate-300">Campaign Budget</span>
            <span className="font-mono font-semibold text-indigo-300">
              {formatCurrency(budget, 0)}
            </span>
          </div>
          <input
            type="range"
            min={1000}
            max={100000}
            step={1000}
            value={budget}
            onChange={(e) => setBudget(Number(e.target.value))}
            className="w-full accent-indigo-500 cursor-pointer"
          />
          <div className="text-[11px] text-slate-500">
            Max affordable: {formatNumber(result?.max_customers_affordable ?? 0)} customers
          </div>
        </div>

        <div className="space-y-2">
          <div className="flex justify-between text-xs">
            <span className="text-slate-300">Offer Cost / Customer</span>
            <span className="font-mono font-semibold text-indigo-300">
              {formatCurrency(costPerCustomer, 0)}
            </span>
          </div>
          <input
            type="range"
            min={5}
            max={200}
            step={5}
            value={costPerCustomer}
            onChange={(e) => setCostPerCustomer(Number(e.target.value))}
            className="w-full accent-indigo-500 cursor-pointer"
          />
          <div className="text-[11px] text-slate-500">Discount + outreach cost</div>
        </div>

        <div className="space-y-2">
          <div className="flex justify-between text-xs">
            <span className="text-slate-300">Expected Uplift Rate</span>
            <span className="font-mono font-semibold text-emerald-300">{upliftPct}%</span>
          </div>
          <input
            type="range"
            min={2}
            max={50}
            step={1}
            value={upliftPct}
            onChange={(e) => setUpliftPct(Number(e.target.value))}
            className="w-full accent-emerald-500 cursor-pointer"
          />
          <div className="text-[11px] text-slate-500">Assumed incremental CLV lift</div>
        </div>

        <div className="space-y-2">
          <span className="text-xs text-slate-300 block">Forecast Horizon</span>
          <div className="grid grid-cols-2 gap-2">
            {[180, 360].map((h) => (
              <button
                key={h}
                onClick={() => setHorizon(h)}
                className={`py-2 rounded-xl text-xs font-semibold border transition ${
                  horizon === h
                    ? 'bg-indigo-600 border-indigo-500 text-white'
                    : 'bg-slate-950 border-slate-800 text-slate-400 hover:text-white'
                }`}
              >
                {h}-Day CLV
              </button>
            ))}
          </div>
          <div className="text-[11px] text-slate-500">
            Active dataset: {activeSource === 'baseline' ? 'Baseline' : activeSource}
          </div>
        </div>
      </div>

      {error && (
        <div className="p-4 rounded-xl bg-red-950/50 border border-red-800 text-red-200 text-xs">
          {error}
        </div>
      )}

      {/* Strategy Cards */}
      {result && (
        <>
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
            {strategies.map((s) => {
              const isTop = s.strategy === 'top_n_clv';
              const isRisk = s.strategy === 'at_risk_priority';
              const Icon = isTop ? Target : isRisk ? ShieldAlert : Calculator;
              const accentBorder = isTop
                ? 'border-indigo-500/40'
                : isRisk
                ? 'border-amber-500/40'
                : 'border-slate-800';
              const roiPositive = s.net_profit >= 0;

              return (
                <div
                  key={s.strategy}
                  className={`bg-[#111827]/90 border ${accentBorder} rounded-2xl p-6 space-y-4`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="flex items-center gap-2 text-sm font-semibold text-white">
                        <Icon className="w-4 h-4 text-indigo-400" />
                        {s.label}
                      </div>
                      <p className="text-xs text-slate-400 mt-1">{s.description}</p>
                    </div>
                    {s.strategy !== 'uniform' && (
                      <span className="px-2.5 py-1 rounded-full bg-emerald-500/15 border border-emerald-500/30 text-emerald-300 text-[11px] font-semibold tabular-nums flex-shrink-0">
                        {s.incremental_lift_vs_uniform.toFixed(2)}× vs Uniform
                      </span>
                    )}
                  </div>

                  <div className="grid grid-cols-2 gap-3 text-xs">
                    <div className="p-3 rounded-xl bg-slate-900/70 border border-slate-800">
                      <div className="text-slate-400">Expected Incremental Rev</div>
                      <div className="text-lg font-bold text-white tabular-nums mt-0.5">
                        {formatCurrency(s.expected_incremental_revenue)}
                      </div>
                    </div>
                    <div className="p-3 rounded-xl bg-slate-900/70 border border-slate-800">
                      <div className="text-slate-400">Net ROI</div>
                      <div
                        className={`text-lg font-bold tabular-nums mt-0.5 ${
                          roiPositive ? 'text-emerald-400' : 'text-rose-400'
                        }`}
                      >
                        {s.roi_pct >= 0 ? '+' : ''}
                        {s.roi_pct.toFixed(1)}%
                      </div>
                    </div>
                  </div>

                  <div className="space-y-1.5 text-xs text-slate-300 pt-2 border-t border-slate-800/80 tabular-nums">
                    <div className="flex justify-between">
                      <span className="text-slate-400">Customers Targeted</span>
                      <span className="font-semibold text-white">
                        {formatNumber(s.customers_targeted)} / {formatNumber(result.total_customers)}
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-slate-400">Campaign Spend</span>
                      <span>{formatCurrency(s.total_spend)}</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-slate-400">Portfolio CLV Captured</span>
                      <span className="text-indigo-300 font-semibold">
                        {s.portfolio_capture_pct.toFixed(1)}%
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-slate-400">Net Profit</span>
                      <span className={roiPositive ? 'text-emerald-300 font-semibold' : 'text-rose-300 font-semibold'}>
                        {formatCurrency(s.net_profit)}
                      </span>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>

          {/* Visual Comparison */}
          <div className="bg-[#111827]/90 border border-slate-800 rounded-2xl p-6 space-y-4">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-sm font-semibold text-white">
                <TrendingUp className="w-4 h-4 text-indigo-400" />
                Incremental Revenue Comparison ({horizon}d Horizon)
              </div>
              {loading && <span className="text-xs text-slate-400">Recalculating...</span>}
            </div>
            <div className="space-y-3">
              {strategies.map((s) => {
                const widthPct = (s.expected_incremental_revenue / maxIncRev) * 100;
                const barColor =
                  s.strategy === 'top_n_clv'
                    ? 'bg-indigo-500'
                    : s.strategy === 'at_risk_priority'
                    ? 'bg-amber-500'
                    : 'bg-slate-500';
                return (
                  <div key={s.strategy} className="space-y-1.5 text-xs">
                    <div className="flex justify-between">
                      <span className="text-slate-200 font-medium">{s.label}</span>
                      <span className="font-mono text-white tabular-nums">
                        {formatCurrency(s.expected_incremental_revenue)} incremental ·{' '}
                        {s.roi_pct.toFixed(0)}% ROI
                      </span>
                    </div>
                    <div className="h-3 rounded-full bg-slate-950 overflow-hidden">
                      <div
                        className={`h-full rounded-full ${barColor} transition-all duration-300`}
                        style={{ width: `${Math.max(2, widthPct)}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
