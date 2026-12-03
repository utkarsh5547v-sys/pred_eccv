import React, { useRef, useState } from 'react';
import {
  UploadCloud,
  Sparkles,
  FileSpreadsheet,
  AlertCircle,
  CheckCircle2,
  Download,
  Clock,
  AlertTriangle,
} from 'lucide-react';
import { api } from '../api';
import { formatCurrency, formatNumber } from '../utils';

export default function UploadView({ jobs, activeSource, onJobScored, onSelectDataset }) {
  const inputRef = useRef(null);
  const [dragging, setDragging] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [lastSummary, setLastSummary] = useState(null);

  async function processFile(file) {
    if (!file) return;
    setLoading(true);
    setError(null);
    try {
      const summary = await api.uploadTransactions(file);
      setLastSummary(summary);
      await onJobScored(summary.job_id);
    } catch (err) {
      setError(err.message || 'Upload failed.');
    } finally {
      setLoading(false);
    }
  }

  async function runDemo() {
    setLoading(true);
    setError(null);
    try {
      const sampleFile = await api.fetchSampleFile();
      const summary = await api.uploadTransactions(sampleFile);
      setLastSummary(summary);
      await onJobScored(summary.job_id);
    } catch (err) {
      setError(err.message || 'Could not score sample dataset.');
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-white">Score Raw Transactions</h2>
          <p className="text-sm text-slate-400">
            Upload an e-commerce transaction CSV. Cancellations and invalid lines are cleaned automatically before XGBoost scoring.
          </p>
        </div>
        <button
          onClick={runDemo}
          disabled={loading}
          className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 disabled:opacity-50 border border-slate-700 text-xs font-semibold text-amber-300 transition flex items-center gap-2"
        >
          <Sparkles className="w-4 h-4" />
          Run 500-Row Demo CSV
        </button>
      </div>

      {/* Dropzone */}
      <div
        onClick={() => !loading && inputRef.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          if (!loading && e.dataTransfer.files.length) {
            processFile(e.dataTransfer.files[0]);
          }
        }}
        className={`border-2 border-dashed rounded-2xl p-10 text-center transition cursor-pointer ${
          dragging
            ? 'border-indigo-400 bg-indigo-500/10'
            : 'border-slate-700 hover:border-indigo-500 bg-[#111827]/70'
        }`}
      >
        <input
          ref={inputRef}
          type="file"
          accept=".csv"
          className="hidden"
          onChange={(e) => {
            if (e.target.files.length) processFile(e.target.files[0]);
            e.target.value = '';
          }}
        />
        <div className="flex flex-col items-center gap-3">
          <div className="w-12 h-12 rounded-2xl bg-indigo-500/15 text-indigo-400 flex items-center justify-center">
            {loading ? (
              <div className="w-6 h-6 border-2 border-indigo-400 border-t-transparent rounded-full animate-spin" />
            ) : (
              <UploadCloud className="w-6 h-6" />
            )}
          </div>
          <div>
            <p className="text-sm font-semibold text-white">
              {loading ? 'Cleaning & scoring transactions...' : 'Click to upload CSV or drag & drop'}
            </p>
            <p className="text-xs text-slate-400 mt-1 font-mono">
              Required: Invoice, StockCode, Description, Quantity, InvoiceDate, Price, Customer ID, Country
            </p>
          </div>
        </div>
      </div>

      {error && (
        <div className="p-4 rounded-xl bg-red-950/50 border border-red-800/80 text-red-200 text-sm flex items-start gap-2.5">
          <AlertCircle className="w-4 h-4 text-red-400 mt-0.5 flex-shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {lastSummary && (
        <div className="bg-[#111827]/90 border border-emerald-500/30 rounded-2xl p-6 space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div className="flex items-center gap-2 text-emerald-300 text-sm font-semibold">
              <CheckCircle2 className="w-5 h-5" />
              <span>Job {lastSummary.job_id.slice(0, 8)} scored successfully</span>
            </div>
            <a
              href={lastSummary.retention_list_url}
              className="px-3.5 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold flex items-center gap-1.5 self-start"
            >
              <Download className="w-3.5 h-3.5" />
              Download Retention CSV
            </a>
          </div>

          {lastSummary.warnings?.length > 0 && (
            <div className="space-y-2">
              {lastSummary.warnings.map((w, idx) => (
                <div
                  key={idx}
                  className="p-3 rounded-xl bg-amber-500/10 border border-amber-500/30 text-amber-200 text-xs flex items-start gap-2"
                >
                  <AlertTriangle className="w-4 h-4 text-amber-400 flex-shrink-0 mt-0.5" />
                  <span>{w}</span>
                </div>
              ))}
            </div>
          )}

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
            <div className="p-3 rounded-xl bg-slate-900/80 border border-slate-800">
              <div className="text-slate-400">Customers</div>
              <div className="text-lg font-bold text-white tabular-nums mt-0.5">
                {formatNumber(lastSummary.n_customers)}
              </div>
            </div>
            <div className="p-3 rounded-xl bg-slate-900/80 border border-slate-800">
              <div className="text-slate-400">Clean Transactions</div>
              <div className="text-lg font-bold text-white tabular-nums mt-0.5">
                {formatNumber(lastSummary.n_transactions_cleaned)}
              </div>
            </div>
            <div className="p-3 rounded-xl bg-slate-900/80 border border-slate-800">
              <div className="text-slate-400">At-Risk High-Value</div>
              <div className="text-lg font-bold text-red-400 tabular-nums mt-0.5">
                {formatNumber(lastSummary.at_risk_high_value_count)}
              </div>
            </div>
            <div className="p-3 rounded-xl bg-slate-900/80 border border-slate-800">
              <div className="text-slate-400">Total 360d CLV</div>
              <div className="text-lg font-bold text-indigo-400 tabular-nums mt-0.5">
                {formatCurrency(lastSummary.total_predicted_clv_360)}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Past Jobs List */}
      <div className="bg-[#111827]/90 border border-slate-800 rounded-2xl overflow-hidden">
        <div className="p-5 border-b border-slate-800 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Clock className="w-4 h-4 text-slate-400" />
            <h3 className="text-sm font-semibold text-white">Scoring Datasets & Upload History</h3>
          </div>
          <span className="text-xs text-slate-500">Click any dataset to inspect it across all views</span>
        </div>

        <div className="divide-y divide-slate-800/70">
          <div
            onClick={() => onSelectDataset('baseline')}
            className={`p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-2 cursor-pointer transition ${
              activeSource === 'baseline' ? 'bg-indigo-500/10' : 'hover:bg-slate-800/40'
            }`}
          >
            <div className="flex items-center gap-3">
              <FileSpreadsheet className="w-4 h-4 text-indigo-400" />
              <div>
                <div className="text-xs font-semibold text-white flex items-center gap-2">
                  Pre-Computed Baseline Portfolio
                  {activeSource === 'baseline' && (
                    <span className="px-2 py-0.5 rounded-full bg-indigo-500/20 text-indigo-300 text-[10px]">
                      Active
                    </span>
                  )}
                </div>
                <div className="text-[11px] text-slate-400">Full training retention list (4,309 customers)</div>
              </div>
            </div>
            <span className="text-xs text-indigo-400 font-medium">Load Dataset →</span>
          </div>

          {jobs.map((j) => {
            const sourceKey = `job:${j.job_id}`;
            const isActive = activeSource === sourceKey;
            return (
              <div
                key={j.job_id}
                onClick={() => onSelectDataset(sourceKey)}
                className={`p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 cursor-pointer transition ${
                  isActive ? 'bg-indigo-500/10' : 'hover:bg-slate-800/40'
                }`}
              >
                <div>
                  <div className="text-xs font-semibold text-white flex items-center gap-2">
                    <span className="font-mono">Job {j.job_id.slice(0, 8)}</span>
                    {isActive && (
                      <span className="px-2 py-0.5 rounded-full bg-indigo-500/20 text-indigo-300 text-[10px]">
                        Active
                      </span>
                    )}
                  </div>
                  <div className="text-[11px] text-slate-400 mt-0.5">
                    Cutoff {j.scoring_cutoff} · {formatNumber(j.n_customers)} customers ·{' '}
                    {formatCurrency(j.total_predicted_clv_360)} 360d CLV
                  </div>
                </div>
                <div className="flex items-center gap-3">
                  <a
                    href={j.retention_list_url}
                    onClick={(e) => e.stopPropagation()}
                    className="text-xs text-slate-400 hover:text-white px-2.5 py-1 rounded-lg border border-slate-700"
                  >
                    CSV
                  </a>
                  <span className="text-xs text-indigo-400 font-medium">Inspect →</span>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
