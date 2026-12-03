export const TIERS = ['Platinum', 'Gold', 'Silver', 'Bronze'];

export const TIER_META = {
  Platinum: {
    color: '#818cf8',
    bg: 'bg-indigo-500/15',
    text: 'text-indigo-300',
    border: 'border-indigo-500/40',
    bar: 'bg-indigo-500',
  },
  Gold: {
    color: '#f59e0b',
    bg: 'bg-amber-500/15',
    text: 'text-amber-300',
    border: 'border-amber-500/40',
    bar: 'bg-amber-500',
  },
  Silver: {
    color: '#94a3b8',
    bg: 'bg-slate-400/15',
    text: 'text-slate-300',
    border: 'border-slate-400/40',
    bar: 'bg-slate-400',
  },
  Bronze: {
    color: '#d97706',
    bg: 'bg-orange-500/15',
    text: 'text-orange-300',
    border: 'border-orange-500/40',
    bar: 'bg-orange-500',
  },
};

export function formatCurrency(value, decimals = 0) {
  const num = Number(value ?? 0);
  const safe = Number.isFinite(num) ? Math.max(0, num) : 0;
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(safe);
}

export function formatNumber(value) {
  return new Intl.NumberFormat('en-US').format(Number(value ?? 0));
}

export function exportRowsToCsv(rows, filename) {
  if (!rows || rows.length === 0) return;
  const cols = [
    'customer_id',
    'value_tier',
    'at_risk_high_value',
    'pred_clv_180',
    'pred_clv_180_p10',
    'pred_clv_180_p50',
    'pred_clv_180_p90',
    'pred_clv_360',
    'pred_clv_360_p10',
    'pred_clv_360_p50',
    'pred_clv_360_p90',
  ];
  const lines = [
    cols.join(','),
    ...rows.map((r) => cols.map((c) => r[c] ?? '').join(',')),
  ];
  const blob = new Blob([lines.join('\n')], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.setAttribute('download', filename);
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}
