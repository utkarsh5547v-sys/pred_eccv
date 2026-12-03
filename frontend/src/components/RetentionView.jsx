import React, { useMemo, useState } from 'react';
import { AlertTriangle, Download, Mail, Crown, Search } from 'lucide-react';
import { exportRowsToCsv, formatCurrency, formatNumber } from '../utils';
import { TierBadge } from './Badges';

export default function RetentionView({ portfolio, onSelectCustomer }) {
  const [tierFilter, setTierFilter] = useState('ALL');
  const [query, setQuery] = useState('');

  const atRiskAll = useMemo(
    () => (portfolio?.customers || []).filter((c) => c.at_risk_high_value),
    [portfolio]
  );

  const filtered = useMemo(() => {
    return atRiskAll.filter((c) => {
      if (tierFilter !== 'ALL' && c.value_tier !== tierFilter) return false;
      if (query && !String(c.customer_id).includes(query.trim())) return false;
      return true;
    });
  }, [atRiskAll, tierFilter, query]);

  const platinumCount = atRiskAll.filter((c) => c.value_tier === 'Platinum').length;
  const goldCount = atRiskAll.filter((c) => c.value_tier === 'Gold').length;
  const totalRiskRev = atRiskAll.reduce((acc, c) => acc + c.pred_clv_360, 0);
  const avgRiskRev = atRiskAll.length > 0 ? totalRiskRev / atRiskAll.length : 0;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-white">At-Risk High-Value Retention Hub</h2>
          <p className="text-sm text-slate-400">
            Gold & Platinum customers whose current recency exceeds their historical purchase cadence.
          </p>
        </div>
        <button
          onClick={() => exportRowsToCsv(filtered, 'at_risk_retention_campaign.csv')}
          disabled={filtered.length === 0}
          className="px-4 py-2 rounded-xl bg-red-600 hover:bg-red-500 disabled:opacity-40 text-xs font-semibold text-white transition flex items-center gap-2 self-start"
        >
          <Download className="w-3.5 h-3.5" />
          Export Campaign CSV ({filtered.length})
        </button>
      </div>

      {/* Summary Metrics */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-[#111827]/90 border border-slate-800 rounded-2xl p-5">
          <div className="text-xs uppercase tracking-wider text-slate-400">At-Risk Accounts</div>
          <div className="mt-2 text-2xl font-bold text-red-400 tabular-nums">
            {formatNumber(atRiskAll.length)}
          </div>
          <div className="mt-1 text-xs text-slate-500">
            {platinumCount} Platinum · {goldCount} Gold
          </div>
        </div>
        <div className="bg-[#111827]/90 border border-slate-800 rounded-2xl p-5">
          <div className="text-xs uppercase tracking-wider text-slate-400">360d Revenue at Risk</div>
          <div className="mt-2 text-2xl font-bold text-amber-400 tabular-nums">
            {formatCurrency(totalRiskRev)}
          </div>
          <div className="mt-1 text-xs text-slate-500">Protected via retention outreach</div>
        </div>
        <div className="bg-[#111827]/90 border border-slate-800 rounded-2xl p-5">
          <div className="text-xs uppercase tracking-wider text-slate-400">Avg At-Risk CLV</div>
          <div className="mt-2 text-2xl font-bold text-white tabular-nums">
            {formatCurrency(avgRiskRev, 2)}
          </div>
          <div className="mt-1 text-xs text-slate-500">Expected 1-year value per account</div>
        </div>
        <div className="bg-[#111827]/90 border border-slate-800 rounded-2xl p-5">
          <div className="text-xs uppercase tracking-wider text-slate-400">Trigger Rule</div>
          <div className="mt-2 text-sm font-mono font-semibold text-indigo-300">
            recency &gt; μ_gap + 1.5σ
          </div>
          <div className="mt-1 text-xs text-slate-500">Top 50% CLV + gap anomaly</div>
        </div>
      </div>

      {/* Playbooks */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="bg-indigo-950/25 border border-indigo-500/30 rounded-2xl p-5">
          <div className="flex items-center gap-2 text-indigo-300 font-semibold text-sm mb-2">
            <Crown className="w-4 h-4" />
            Platinum Playbook: VIP Concierge Win-Back
          </div>
          <p className="text-xs text-slate-300 leading-relaxed">
            Assign direct account manager outreach within 48 hours. Offer early catalog access, waived
            shipping tiers, or custom restock reminders aligned with historical basket SKU diversity.
          </p>
        </div>
        <div className="bg-amber-950/25 border border-amber-500/30 rounded-2xl p-5">
          <div className="flex items-center gap-2 text-amber-300 font-semibold text-sm mb-2">
            <Mail className="w-4 h-4" />
            Gold Playbook: Automated Behavioral Trigger
          </div>
          <p className="text-xs text-slate-300 leading-relaxed">
            Enroll in automated 2-step win-back sequence: personalized replenishment reminder on day 1
            followed by a time-boxed tiered loyalty credit if inactive after 7 days.
          </p>
        </div>
      </div>

      {/* Table */}
      <div className="bg-[#111827]/90 border border-slate-800 rounded-2xl overflow-hidden">
        <div className="p-4 border-b border-slate-800 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-slate-500 absolute left-3 top-2.5" />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Filter Customer ID..."
                className="pl-8 pr-3 py-1.5 bg-slate-950 border border-slate-800 rounded-lg text-xs text-white focus:outline-none focus:border-indigo-500"
              />
            </div>
            <select
              value={tierFilter}
              onChange={(e) => setTierFilter(e.target.value)}
              className="bg-slate-950 border border-slate-800 rounded-lg text-xs text-slate-300 px-3 py-1.5 focus:outline-none focus:border-indigo-500"
            >
              <option value="ALL">All High-Value Tiers</option>
              <option value="Platinum">Platinum Only</option>
              <option value="Gold">Gold Only</option>
            </select>
          </div>
          <span className="text-xs text-slate-500 tabular-nums">
            Showing {Math.min(filtered.length, 100)} of {filtered.length} at-risk customers
          </span>
        </div>

        {filtered.length === 0 ? (
          <div className="p-8 text-center text-xs text-slate-400">
            No at-risk high-value customers match the current filter.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-950/90 text-slate-400 border-b border-slate-800">
                <tr>
                  <th className="py-3 px-4 font-semibold">Customer ID</th>
                  <th className="py-3 px-4 font-semibold">Tier</th>
                  <th className="py-3 px-4 font-semibold text-right">360d Forecast</th>
                  <th className="py-3 px-4 font-semibold text-right">360d P10–P90</th>
                  <th className="py-3 px-4 font-semibold text-right">180d Forecast</th>
                  <th className="py-3 px-4 font-semibold text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {filtered.slice(0, 100).map((c) => (
                  <tr
                    key={c.customer_id}
                    onClick={() => onSelectCustomer(c)}
                    className="hover:bg-slate-800/50 cursor-pointer transition"
                  >
                    <td className="py-3 px-4 font-mono font-semibold text-white">
                      {c.customer_id}
                    </td>
                    <td className="py-3 px-4">
                      <TierBadge tier={c.value_tier} />
                    </td>
                    <td className="py-3 px-4 text-right font-semibold text-amber-300 tabular-nums">
                      {formatCurrency(c.pred_clv_360, 2)}
                    </td>
                    <td className="py-3 px-4 text-right text-slate-400 tabular-nums">
                      {formatCurrency(c.pred_clv_360_p10, 0)} – {formatCurrency(c.pred_clv_360_p90, 0)}
                    </td>
                    <td className="py-3 px-4 text-right text-slate-300 tabular-nums">
                      {formatCurrency(c.pred_clv_180, 2)}
                    </td>
                    <td className="py-3 px-4 text-right">
                      <span className="inline-flex items-center gap-1 text-indigo-400 font-medium">
                        <AlertTriangle className="w-3 h-3 text-red-400" />
                        Inspect
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
