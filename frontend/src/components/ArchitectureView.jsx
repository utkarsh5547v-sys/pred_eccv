import React from 'react';
import { Cpu, Layers, Award, Check } from 'lucide-react';
import { formatCurrency, formatNumber } from '../utils';

export default function ArchitectureView({ modelInfo, benchmarks }) {
  const valMetrics = benchmarks?.validation_metrics || [];
  const backtestRows = [
    ...(benchmarks?.backtest_ml || []),
    ...(benchmarks?.backtest_baselines || []),
  ];

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-bold text-white">Model Architecture & Evaluation Benchmarks</h2>
        <p className="text-sm text-slate-400">
          Two-stage hurdle XGBoost architecture, quantile regression intervals, and out-of-time backtest metrics.
        </p>
      </div>

      {/* Metadata & Tier Boundaries */}
      {modelInfo && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="bg-[#111827]/90 border border-slate-800 rounded-2xl p-6 space-y-4">
            <div className="flex items-center gap-2 text-sm font-semibold text-white">
              <Cpu className="w-4 h-4 text-indigo-400" />
              Trained Artifact Metadata
            </div>
            <div className="grid grid-cols-2 gap-3 text-xs">
              <div className="p-3 rounded-xl bg-slate-900/70 border border-slate-800">
                <div className="text-slate-400">Final Training Cutoff</div>
                <div className="font-mono font-semibold text-white mt-1">
                  {modelInfo.final_cutoff}
                </div>
              </div>
              <div className="p-3 rounded-xl bg-slate-900/70 border border-slate-800">
                <div className="text-slate-400">Training Customers</div>
                <div className="font-mono font-semibold text-white mt-1">
                  {formatNumber(modelInfo.n_customers_trained_on)}
                </div>
              </div>
              <div className="p-3 rounded-xl bg-slate-900/70 border border-slate-800">
                <div className="text-slate-400">Forecast Horizons</div>
                <div className="font-mono font-semibold text-indigo-300 mt-1">
                  180d & 360d
                </div>
              </div>
              <div className="p-3 rounded-xl bg-slate-900/70 border border-slate-800">
                <div className="text-slate-400">Feature Contract</div>
                <div className="font-mono font-semibold text-white mt-1">
                  {modelInfo.feature_cols?.length} RFM & Gap Features
                </div>
              </div>
            </div>

            <div>
              <div className="text-xs font-semibold text-slate-300 mb-2">
                Fixed 360d Value Tier Quartile Boundaries
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
                <div className="p-2.5 rounded-lg bg-orange-500/10 border border-orange-500/30">
                  <div className="text-orange-300 font-semibold">Bronze</div>
                  <div className="text-slate-300 font-mono mt-0.5">
                    &lt; {formatCurrency(modelInfo.tier_boundaries.b25, 2)}
                  </div>
                </div>
                <div className="p-2.5 rounded-lg bg-slate-400/10 border border-slate-400/30">
                  <div className="text-slate-300 font-semibold">Silver</div>
                  <div className="text-slate-300 font-mono mt-0.5">
                    ≤ {formatCurrency(modelInfo.tier_boundaries.b50, 2)}
                  </div>
                </div>
                <div className="p-2.5 rounded-lg bg-amber-500/10 border border-amber-500/30">
                  <div className="text-amber-300 font-semibold">Gold</div>
                  <div className="text-slate-300 font-mono mt-0.5">
                    ≤ {formatCurrency(modelInfo.tier_boundaries.b75, 2)}
                  </div>
                </div>
                <div className="p-2.5 rounded-lg bg-indigo-500/10 border border-indigo-500/30">
                  <div className="text-indigo-300 font-semibold">Platinum</div>
                  <div className="text-slate-300 font-mono mt-0.5">
                    &gt; {formatCurrency(modelInfo.tier_boundaries.b75, 2)}
                  </div>
                </div>
              </div>
            </div>
          </div>

          <div className="bg-[#111827]/90 border border-slate-800 rounded-2xl p-6 space-y-4">
            <div className="flex items-center gap-2 text-sm font-semibold text-white">
              <Layers className="w-4 h-4 text-amber-400" />
              Two-Stage Hurdle & Quantile Pipeline
            </div>
            <div className="space-y-2.5 text-xs text-slate-300">
              <div className="p-3 rounded-xl bg-slate-900/70 border border-slate-800">
                <div className="font-semibold text-white">1. Stage 1 — Purchase Propensity</div>
                <div className="text-slate-400 mt-0.5">
                  `XGBClassifier` (`binary:logistic`) estimates p̂ = P(Active in horizon | X) to handle zero-inflated churners.
                </div>
              </div>
              <div className="p-3 rounded-xl bg-slate-900/70 border border-slate-800">
                <div className="font-semibold text-white">2. Stage 2 — Conditional Log Spend</div>
                <div className="text-slate-400 mt-0.5">
                  `XGBRegressor` trained only on active buyers predicts E[ln(1 + Spend) | Active, X].
                </div>
              </div>
              <div className="p-3 rounded-xl bg-slate-900/70 border border-slate-800">
                <div className="font-semibold text-white">3. Combined Point & Quantile Bounds</div>
                <div className="text-slate-400 mt-0.5">
                  CLV = p̂ × (exp(ŷ) − 1), paired with `reg:quantileerror` models at τ ∈ &#123;0.10, 0.50, 0.90&#125;.
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Held-Out Validation Metrics */}
      {valMetrics.length > 0 && (
        <div className="bg-[#111827]/90 border border-slate-800 rounded-2xl overflow-hidden">
          <div className="p-5 border-b border-slate-800 flex items-center gap-2">
            <Award className="w-4 h-4 text-emerald-400" />
            <h3 className="text-sm font-semibold text-white">Held-Out Split Validation (Final Cutoff)</h3>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-950 text-slate-400 border-b border-slate-800">
                <tr>
                  <th className="py-3 px-4">Horizon</th>
                  <th className="py-3 px-4">Model</th>
                  <th className="py-3 px-4 text-right">MAE ($)</th>
                  <th className="py-3 px-4 text-right">RMSE ($)</th>
                  <th className="py-3 px-4 text-right">R²</th>
                  <th className="py-3 px-4 text-right">Norm. Gini</th>
                  <th className="py-3 px-4 text-right">Top 20% Capture</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60 tabular-nums">
                {valMetrics.map((m, idx) => (
                  <tr key={idx} className="hover:bg-slate-800/40">
                    <td className="py-3 px-4 font-mono">{m.horizon}d</td>
                    <td className="py-3 px-4 font-semibold text-white">{m.model}</td>
                    <td className="py-3 px-4 text-right">{Number(m.mae).toFixed(2)}</td>
                    <td className="py-3 px-4 text-right">{Number(m.rmse).toFixed(2)}</td>
                    <td className="py-3 px-4 text-right">{Number(m.r2).toFixed(3)}</td>
                    <td className="py-3 px-4 text-right text-indigo-300 font-semibold">
                      {Number(m.normalized_gini).toFixed(3)}
                    </td>
                    <td className="py-3 px-4 text-right text-emerald-300 font-semibold">
                      {(Number(m.top20_capture) * 100).toFixed(1)}%
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Out-of-time Backtest Comparison */}
      {backtestRows.length > 0 && (
        <div className="bg-[#111827]/90 border border-slate-800 rounded-2xl overflow-hidden">
          <div className="p-5 border-b border-slate-800">
            <h3 className="text-sm font-semibold text-white">
              Out-of-Time Backtest Comparison (ML vs Classical Baselines)
            </h3>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-950 text-slate-400 border-b border-slate-800">
                <tr>
                  <th className="py-3 px-4">Cutoff</th>
                  <th className="py-3 px-4">Horizon</th>
                  <th className="py-3 px-4">Model</th>
                  <th className="py-3 px-4 text-right">MAE ($)</th>
                  <th className="py-3 px-4 text-right">Norm. Gini</th>
                  <th className="py-3 px-4 text-right">Top 20% Capture</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60 tabular-nums">
                {backtestRows.map((r, idx) => (
                  <tr key={idx} className="hover:bg-slate-800/40">
                    <td className="py-3 px-4 font-mono text-slate-300">{r.cutoff_date}</td>
                    <td className="py-3 px-4 font-mono">{r.horizon}d</td>
                    <td className="py-3 px-4 font-medium text-white">{r.model}</td>
                    <td className="py-3 px-4 text-right">{Number(r.mae).toFixed(2)}</td>
                    <td className="py-3 px-4 text-right text-indigo-300">
                      {Number(r.normalized_gini).toFixed(3)}
                    </td>
                    <td className="py-3 px-4 text-right text-emerald-300">
                      {(Number(r.top20_capture) * 100).toFixed(1)}%
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Feature Contract */}
      {modelInfo?.feature_cols && (
        <div className="bg-[#111827]/90 border border-slate-800 rounded-2xl p-6">
          <h3 className="text-sm font-semibold text-white mb-3">
            Feature Contract ({modelInfo.feature_cols.length} Features)
          </h3>
          <div className="flex flex-wrap gap-2">
            {modelInfo.feature_cols.map((feat) => (
              <span
                key={feat}
                className="inline-flex items-center gap-1.5 px-3 py-1 rounded-lg bg-slate-900 border border-slate-800 font-mono text-xs text-slate-300"
              >
                <Check className="w-3 h-3 text-emerald-400" />
                {feat}
              </span>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
