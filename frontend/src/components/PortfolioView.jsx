import React, { useMemo, useState } from 'react';
import {
  Users,
  TrendingUp,
  DollarSign,
  AlertTriangle,
  Calendar,
  ArrowUpRight,
} from 'lucide-react';
import { TIERS, TIER_META, formatCurrency, formatNumber } from '../utils';
import { AtRiskBadge, TierBadge } from './Badges';

function KpiCard({ title, value, subtitle, icon: Icon, accentClass = 'text-white' }) {
  return (
    <div className="bg-[#111827]/90 border border-slate-800 rounded-2xl p-5 flex flex-col justify-between">
      <div className="flex items-center justify-between text-xs font-medium uppercase tracking-wider text-slate-400">
        <span>{title}</span>
        <Icon className="w-4 h-4 text-slate-500" />
      </div>
      <div className={`mt-2 text-2xl font-bold tabular-nums ${accentClass}`}>{value}</div>
      <div className="mt-1 text-xs text-slate-500">{subtitle}</div>
    </div>
  );
}

function TierDonut({ tierCounts, total }) {
  const [hovered, setHovered] = useState(null);
  const size = 180;
  const stroke = 26;
  const r = (size - stroke) / 2;
  const c = 2 * Math.PI * r;

  const segments = useMemo(() => {
    let offset = 0;
    return TIERS.map((tier) => {
      const count = tierCounts[tier] || 0;
      const pct = total > 0 ? count / total : 0;
      const len = pct * c;
      const seg = { tier, count, pct, len, offset, color: TIER_META[tier].color };
      offset += len;
      return seg;
    });
  }, [tierCounts, total, c]);

  const active = segments.find((s) => s.tier === hovered);

  return (
    <div className="flex flex-col sm:flex-row items-center gap-6">
      <div className="relative flex-shrink-0">
        <svg width={size} height={size} className="-rotate-90">
          <circle
            cx={size / 2}
            cy={size / 2}
            r={r}
            fill="none"
            stroke="#1e293b"
            strokeWidth={stroke}
          />
          {segments.map((seg) =>
            seg.len > 0 ? (
              <circle
                key={seg.tier}
                cx={size / 2}
                cy={size / 2}
                r={r}
                fill="none"
                stroke={seg.color}
                strokeWidth={hovered === seg.tier ? stroke + 4 : stroke}
                strokeDasharray={`${seg.len} ${c - seg.len}`}
                strokeDashoffset={-seg.offset}
                className="transition-all duration-200 cursor-pointer"
                onMouseEnter={() => setHovered(seg.tier)}
                onMouseLeave={() => setHovered(null)}
              />
            ) : null
          )}
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center text-center pointer-events-none">
          <span className="text-xs text-slate-400">
            {active ? active.tier : 'Customers'}
          </span>
          <span className="text-lg font-bold text-white tabular-nums">
            {active ? formatNumber(active.count) : formatNumber(total)}
          </span>
          {active && (
            <span className="text-[11px] text-slate-400 tabular-nums">
              {(active.pct * 100).toFixed(1)}%
            </span>
          )}
        </div>
      </div>

      <div className="flex-1 w-full space-y-2.5">
        {segments.map((seg) => (
          <div
            key={seg.tier}
            onMouseEnter={() => setHovered(seg.tier)}
            onMouseLeave={() => setHovered(null)}
            className="flex items-center justify-between text-xs px-3 py-2 rounded-lg bg-slate-900/60 border border-slate-800/80 hover:border-slate-700 cursor-pointer transition"
          >
            <div className="flex items-center gap-2.5">
              <span
                className="w-2.5 h-2.5 rounded-full"
                style={{ backgroundColor: seg.color }}
              />
              <span className="font-medium text-slate-200">{seg.tier}</span>
            </div>
            <div className="flex items-center gap-3 tabular-nums">
              <span className="text-slate-400">{(seg.pct * 100).toFixed(1)}%</span>
              <span className="font-semibold text-white w-14 text-right">
                {formatNumber(seg.count)}
              </span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

function HorizonScatter({ customers }) {
  const [hovered, setHovered] = useState(null);
  const sample = useMemo(() => {
    if (!customers.length) return [];
    const step = Math.max(1, Math.floor(customers.length / 260));
    return customers.filter((_, idx) => idx % step === 0).slice(0, 260);
  }, [customers]);

  const maxX = useMemo(
    () => Math.max(100, ...sample.map((c) => c.pred_clv_180)) * 1.05,
    [sample]
  );
  const maxY = useMemo(
    () => Math.max(100, ...sample.map((c) => c.pred_clv_360)) * 1.05,
    [sample]
  );

  const W = 540;
  const H = 240;
  const padL = 56;
  const padB = 34;
  const padT = 16;
  const padR = 16;
  const innerW = W - padL - padR;
  const innerH = H - padT - padB;

  const toX = (v) => padL + (Math.max(0, v) / maxX) * innerW;
  const toY = (v) => padT + innerH - (Math.max(0, v) / maxY) * innerH;

  return (
    <div className="relative">
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-56 overflow-visible">
        {[0, 0.25, 0.5, 0.75, 1].map((t) => {
          const yVal = maxY * t;
          const y = toY(yVal);
          return (
            <g key={t}>
              <line x1={padL} x2={W - padR} y1={y} y2={y} stroke="#1e293b" strokeDasharray="3 3" />
              <text x={padL - 8} y={y + 3} textAnchor="end" className="fill-slate-500 text-[10px]">
                {formatCurrency(yVal)}
              </text>
            </g>
          );
        })}

        {[0, 0.5, 1].map((t) => {
          const xVal = maxX * t;
          const x = toX(xVal);
          return (
            <text
              key={t}
              x={x}
              y={H - 12}
              textAnchor="middle"
              className="fill-slate-500 text-[10px]"
            >
              {formatCurrency(xVal)}
            </text>
          );
        })}

        <text x={padL + innerW / 2} y={H} textAnchor="middle" className="fill-slate-400 text-[10px]">
          180-Day Predicted CLV
        </text>

        {sample.map((c) => {
          const color = TIER_META[c.value_tier]?.color || '#818cf8';
          return (
            <circle
              key={c.customer_id}
              cx={toX(c.pred_clv_180)}
              cy={toY(c.pred_clv_360)}
              r={hovered?.customer_id === c.customer_id ? 6 : 3.5}
              fill={color}
              fillOpacity={0.78}
              stroke={c.at_risk_high_value ? '#ef4444' : '#090d16'}
              strokeWidth={c.at_risk_high_value ? 1.4 : 0.6}
              className="cursor-pointer transition-all"
              onMouseEnter={() => setHovered(c)}
              onMouseLeave={() => setHovered(null)}
            />
          );
        })}
      </svg>

      {hovered && (
        <div className="mt-2 flex flex-wrap items-center justify-between gap-2 px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-xs">
          <div className="flex items-center gap-2">
            <span className="font-mono font-semibold text-white">ID {hovered.customer_id}</span>
            <TierBadge tier={hovered.value_tier} />
            {hovered.at_risk_high_value && <AtRiskBadge atRisk />}
          </div>
          <div className="flex items-center gap-4 tabular-nums text-slate-300">
            <span>180d: {formatCurrency(hovered.pred_clv_180, 2)}</span>
            <span className="text-indigo-300 font-semibold">
              360d: {formatCurrency(hovered.pred_clv_360, 2)}
            </span>
          </div>
        </div>
      )}
    </div>
  );
}

export default function PortfolioView({ portfolio, onSelectCustomer, onNavigate }) {
  const customers = portfolio?.customers || [];

  const revenueByTier = useMemo(() => {
    const sums = { Platinum: 0, Gold: 0, Silver: 0, Bronze: 0 };
    for (const c of customers) {
      sums[c.value_tier] = (sums[c.value_tier] || 0) + c.pred_clv_360;
    }
    const maxVal = Math.max(1, ...Object.values(sums));
    const totalClv = portfolio?.total_predicted_clv_360 ?? 0;
    return TIERS.map((tier) => ({
      tier,
      revenue: sums[tier],
      share: totalClv > 0 ? (sums[tier] / totalClv) * 100 : 0,
      widthPct: (sums[tier] / maxVal) * 100,
    }));
  }, [customers, portfolio]);

  if (!portfolio) {
    return (
      <div className="bg-[#111827]/80 border border-slate-800 rounded-2xl p-10 text-center text-slate-400">
        Loading portfolio data...
      </div>
    );
  }

  const avgClv = portfolio.n_customers > 0 ? portfolio.total_predicted_clv_360 / portfolio.n_customers : 0;
  const riskShare = portfolio.n_customers > 0 ? (portfolio.at_risk_high_value_count / portfolio.n_customers) * 100 : 0;
  const topCustomers = customers.slice(0, 8);
  const maxTopP90 = Math.max(1, ...topCustomers.map((c) => Math.max(c.pred_clv_360, c.pred_clv_360_p90)));

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-white">Executive Portfolio Overview</h2>
          <p className="text-sm text-slate-400">
            Predicted 180-day and 360-day lifetime value segmentation and churn exposure.
          </p>
        </div>
        <button
          onClick={() => onNavigate('upload')}
          className="self-start sm:self-auto px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-xs font-semibold text-white transition flex items-center gap-1.5"
        >
          Score New CSV
          <ArrowUpRight className="w-3.5 h-3.5" />
        </button>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-5 gap-4">
        <KpiCard
          title="Customers Scored"
          value={formatNumber(portfolio.n_customers)}
          subtitle={`Cutoff: ${portfolio.scoring_cutoff}`}
          icon={Users}
        />
        <KpiCard
          title="Portfolio 360d CLV"
          value={formatCurrency(portfolio.total_predicted_clv_360)}
          subtitle={`180d: ${formatCurrency(portfolio.total_predicted_clv_180)}`}
          icon={TrendingUp}
          accentClass="text-indigo-400"
        />
        <KpiCard
          title="Avg 360d CLV"
          value={formatCurrency(avgClv, 2)}
          subtitle="Mean two-stage forecast"
          icon={DollarSign}
        />
        <KpiCard
          title="At-Risk High-Value"
          value={`${formatNumber(portfolio.at_risk_high_value_count)} (${riskShare.toFixed(1)}%)`}
          subtitle="Gold & Platinum gap anomaly"
          icon={AlertTriangle}
          accentClass="text-red-400"
        />
        <KpiCard
          title="360d Revenue at Risk"
          value={formatCurrency(portfolio.at_risk_clv_360)}
          subtitle="Priority win-back exposure"
          icon={Calendar}
          accentClass="text-amber-400"
        />
      </div>

      {/* Tier Distribution & Revenue Contribution */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-[#111827]/90 border border-slate-800 rounded-2xl p-6">
          <h3 className="text-sm font-semibold text-white mb-4">Customer Count by Value Tier</h3>
          <TierDonut tierCounts={portfolio.tier_counts} total={portfolio.n_customers} />
        </div>

        <div className="bg-[#111827]/90 border border-slate-800 rounded-2xl p-6">
          <h3 className="text-sm font-semibold text-white mb-4">360-Day Revenue Contribution by Tier</h3>
          <div className="space-y-4">
            {revenueByTier.map((row) => (
              <div key={row.tier} className="space-y-1.5">
                <div className="flex items-center justify-between text-xs">
                  <div className="flex items-center gap-2">
                    <TierBadge tier={row.tier} />
                    <span className="text-slate-400 tabular-nums">{row.share.toFixed(1)}% of total</span>
                  </div>
                  <span className="font-semibold text-white tabular-nums">
                    {formatCurrency(row.revenue)}
                  </span>
                </div>
                <div className="h-2.5 rounded-full bg-slate-900 overflow-hidden">
                  <div
                    className={`h-full rounded-full ${TIER_META[row.tier].bar}`}
                    style={{ width: `${row.widthPct}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Scatter & Top Customers */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-[#111827]/90 border border-slate-800 rounded-2xl p-6">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-sm font-semibold text-white">180-Day vs 360-Day Horizon Forecast</h3>
            <span className="text-[11px] text-slate-500">Red outline = At-Risk</span>
          </div>
          <HorizonScatter customers={customers} />
        </div>

        <div className="bg-[#111827]/90 border border-slate-800 rounded-2xl p-6">
          <div className="flex items-center justify-between mb-4">
            <h3 className="text-sm font-semibold text-white">Top Customers & P10–P90 Bands</h3>
            <button
              onClick={() => onNavigate('explorer')}
              className="text-xs text-indigo-400 hover:text-indigo-300 font-medium"
            >
              View all →
            </button>
          </div>
          <div className="space-y-3">
            {topCustomers.map((c) => {
              const p10Pct = Math.max(0, (c.pred_clv_360_p10 / maxTopP90) * 100);
              const p90Pct = Math.min(100, (c.pred_clv_360_p90 / maxTopP90) * 100);
              const pointPct = Math.min(100, (c.pred_clv_360 / maxTopP90) * 100);

              return (
                <button
                  key={c.customer_id}
                  onClick={() => onSelectCustomer(c)}
                  className="w-full text-left group p-2.5 rounded-xl bg-slate-900/50 hover:bg-slate-800/70 border border-slate-800/80 transition"
                >
                  <div className="flex items-center justify-between text-xs mb-1.5">
                    <div className="flex items-center gap-2">
                      <span className="font-mono font-semibold text-slate-200 group-hover:text-white">
                        #{c.customer_id}
                      </span>
                      <TierBadge tier={c.value_tier} />
                      {c.at_risk_high_value && <AtRiskBadge atRisk />}
                    </div>
                    <span className="font-semibold text-white tabular-nums">
                      {formatCurrency(c.pred_clv_360, 0)}
                    </span>
                  </div>
                  <div className="relative h-2 rounded-full bg-slate-950">
                    <div
                      className="absolute top-0 bottom-0 rounded-full bg-indigo-500/30 border border-indigo-400/50"
                      style={{
                        left: `${p10Pct}%`,
                        width: `${Math.max(2, p90Pct - p10Pct)}%`,
                      }}
                    />
                    <div
                      className="absolute top-1/2 -translate-y-1/2 w-2.5 h-2.5 rounded-full bg-indigo-400 border border-white"
                      style={{ left: `calc(${pointPct}% - 5px)` }}
                    />
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      </div>
    </div>
  );
}
