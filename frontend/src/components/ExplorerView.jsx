import React, { useMemo, useState } from 'react';
import { Search, Download, ChevronLeft, ChevronRight, ArrowUpDown } from 'lucide-react';
import { exportRowsToCsv, formatCurrency, formatNumber } from '../utils';
import { AtRiskBadge, TierBadge } from './Badges';

const PAGE_SIZE = 25;

export default function ExplorerView({ portfolio, onSelectCustomer }) {
  const [query, setQuery] = useState('');
  const [tier, setTier] = useState('ALL');
  const [atRiskOnly, setAtRiskOnly] = useState(false);
  const [sortBy, setSortBy] = useState('pred_clv_360');
  const [sortDir, setSortDir] = useState('desc');
  const [page, setPage] = useState(1);

  const customers = portfolio?.customers || [];

  const filtered = useMemo(() => {
    const q = query.trim();
    const list = customers.filter((c) => {
      if (q && !String(c.customer_id).includes(q)) return false;
      if (tier !== 'ALL' && c.value_tier !== tier) return false;
      if (atRiskOnly && !c.at_risk_high_value) return false;
      return true;
    });

    return [...list].sort((a, b) => {
      const valA = a[sortBy] ?? 0;
      const valB = b[sortBy] ?? 0;
      return sortDir === 'desc' ? valB - valA : valA - valB;
    });
  }, [customers, query, tier, atRiskOnly, sortBy, sortDir]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);
  const slice = filtered.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE);

  function toggleSort(col) {
    if (sortBy === col) {
      setSortDir((d) => (d === 'desc' ? 'asc' : 'desc'));
    } else {
      setSortBy(col);
      setSortDir('desc');
    }
    setPage(1);
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-white">Customer Forecast Explorer</h2>
          <p className="text-sm text-slate-400">
            Search and sort individual customer forecasts. Click any row to inspect P10–P50–P90 quantile bounds.
          </p>
        </div>
        <button
          onClick={() => exportRowsToCsv(filtered, 'filtered_customer_clv.csv')}
          disabled={filtered.length === 0}
          className="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 disabled:opacity-40 text-xs font-semibold text-white transition flex items-center gap-2 self-start"
        >
          <Download className="w-3.5 h-3.5" />
          Export Filtered ({formatNumber(filtered.length)})
        </button>
      </div>

      {/* Filters */}
      <div className="bg-[#111827]/90 border border-slate-800 rounded-2xl p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-3">
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-slate-500 absolute left-3 top-2.5" />
            <input
              type="text"
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                setPage(1);
              }}
              placeholder="Search Customer ID..."
              className="pl-8 pr-3 py-1.5 bg-slate-950 border border-slate-800 rounded-lg text-xs text-white focus:outline-none focus:border-indigo-500 w-48"
            />
          </div>

          <select
            value={tier}
            onChange={(e) => {
              setTier(e.target.value);
              setPage(1);
            }}
            className="bg-slate-950 border border-slate-800 rounded-lg text-xs text-slate-300 px-3 py-1.5 focus:outline-none focus:border-indigo-500"
          >
            <option value="ALL">All Value Tiers</option>
            <option value="Platinum">Platinum</option>
            <option value="Gold">Gold</option>
            <option value="Silver">Silver</option>
            <option value="Bronze">Bronze</option>
          </select>

          <label className="flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
            <input
              type="checkbox"
              checked={atRiskOnly}
              onChange={(e) => {
                setAtRiskOnly(e.target.checked);
                setPage(1);
              }}
              className="rounded bg-slate-950 border-slate-700 text-indigo-500 focus:ring-0"
            />
            <span>At-Risk High-Value Only</span>
          </label>
        </div>

        <span className="text-xs text-slate-500 tabular-nums">
          {formatNumber(filtered.length)} matching customers
        </span>
      </div>

      {/* Table */}
      <div className="bg-[#111827]/90 border border-slate-800 rounded-2xl overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-950 text-slate-400 border-b border-slate-800">
              <tr>
                <th className="py-3 px-4 font-semibold">
                  <button onClick={() => toggleSort('customer_id')} className="inline-flex items-center gap-1 hover:text-white">
                    Customer ID <ArrowUpDown className="w-3 h-3" />
                  </button>
                </th>
                <th className="py-3 px-4 font-semibold">Value Tier</th>
                <th className="py-3 px-4 font-semibold text-right">
                  <button onClick={() => toggleSort('pred_clv_180')} className="inline-flex items-center gap-1 hover:text-white">
                    180d CLV <ArrowUpDown className="w-3 h-3" />
                  </button>
                </th>
                <th className="py-3 px-4 font-semibold text-right">
                  <button onClick={() => toggleSort('pred_clv_360')} className="inline-flex items-center gap-1 hover:text-white">
                    360d CLV <ArrowUpDown className="w-3 h-3" />
                  </button>
                </th>
                <th className="py-3 px-4 font-semibold text-right">360d P10 Floor</th>
                <th className="py-3 px-4 font-semibold text-right">360d P90 Ceiling</th>
                <th className="py-3 px-4 font-semibold">Retention Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {slice.map((c) => (
                <tr
                  key={c.customer_id}
                  onClick={() => onSelectCustomer(c)}
                  className="hover:bg-slate-800/50 cursor-pointer transition"
                >
                  <td className="py-3 px-4 font-mono font-semibold text-white">{c.customer_id}</td>
                  <td className="py-3 px-4">
                    <TierBadge tier={c.value_tier} />
                  </td>
                  <td className="py-3 px-4 text-right text-slate-300 tabular-nums">
                    {formatCurrency(c.pred_clv_180, 2)}
                  </td>
                  <td className="py-3 px-4 text-right font-semibold text-indigo-300 tabular-nums">
                    {formatCurrency(c.pred_clv_360, 2)}
                  </td>
                  <td className="py-3 px-4 text-right text-slate-400 tabular-nums">
                    {formatCurrency(c.pred_clv_360_p10, 2)}
                  </td>
                  <td className="py-3 px-4 text-right text-slate-400 tabular-nums">
                    {formatCurrency(c.pred_clv_360_p90, 2)}
                  </td>
                  <td className="py-3 px-4">
                    <AtRiskBadge atRisk={c.at_risk_high_value} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {/* Pagination */}
        <div className="px-4 py-3 border-t border-slate-800 flex items-center justify-between text-xs text-slate-400">
          <span className="tabular-nums">
            Page {safePage} of {totalPages}
          </span>
          <div className="flex items-center gap-2">
            <button
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              disabled={safePage <= 1}
              className="p-1.5 rounded-lg border border-slate-800 hover:bg-slate-800 disabled:opacity-40"
            >
              <ChevronLeft className="w-4 h-4" />
            </button>
            <button
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              disabled={safePage >= totalPages}
              className="p-1.5 rounded-lg border border-slate-800 hover:bg-slate-800 disabled:opacity-40"
            >
              <ChevronRight className="w-4 h-4" />
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
