import React, { useCallback, useEffect, useState } from 'react';
import {
  BarChart3,
  UploadCloud,
  AlertTriangle,
  Users,
  Sliders,
  Calculator,
  Cpu,
  Gem,
  ExternalLink,
} from 'lucide-react';
import { api } from './api';
import PortfolioView from './components/PortfolioView';
import UploadView from './components/UploadView';
import RetentionView from './components/RetentionView';
import ExplorerView from './components/ExplorerView';
import SimulatorView from './components/SimulatorView';
import BudgetView from './components/BudgetView';
import ArchitectureView from './components/ArchitectureView';
import CustomerModal from './components/CustomerModal';

const NAV_ITEMS = [
  { id: 'portfolio', label: 'Portfolio', icon: BarChart3 },
  { id: 'upload', label: 'Score CSV', icon: UploadCloud },
  { id: 'retention', label: 'At-Risk Hub', icon: AlertTriangle },
  { id: 'explorer', label: 'Explorer', icon: Users },
  { id: 'simulator', label: 'What-If Sim', icon: Sliders },
  { id: 'budget', label: 'Budget ROI', icon: Calculator },
  { id: 'architecture', label: 'Benchmarks', icon: Cpu },
];

export default function App() {
  const [tab, setTab] = useState('portfolio');
  const [health, setHealth] = useState(null);
  const [modelInfo, setModelInfo] = useState(null);
  const [benchmarks, setBenchmarks] = useState(null);
  const [portfolio, setPortfolio] = useState(null);
  const [jobs, setJobs] = useState([]);
  const [activeSource, setActiveSource] = useState('baseline');
  const [selectedCustomer, setSelectedCustomer] = useState(null);
  const [loadError, setLoadError] = useState(null);

  const loadDataset = useCallback(async (source) => {
    setLoadError(null);
    try {
      const data =
        source === 'baseline'
          ? await api.getPortfolio()
          : await api.getJobCustomers(source.replace(/^job:/, ''));
      setPortfolio(data);
      setActiveSource(source);
    } catch (err) {
      setLoadError(err.message);
    }
  }, []);

  useEffect(() => {
    async function init() {
      try {
        const [h, m, b, j] = await Promise.all([
          api.getHealth(),
          api.getModelInfo(),
          api.getBenchmarks(),
          api.listJobs(),
        ]);
        setHealth(h);
        setModelInfo(m);
        setBenchmarks(b);
        setJobs(j);
      } catch (err) {
        setLoadError(err.message);
      }
      await loadDataset('baseline');
    }
    init();
  }, [loadDataset]);

  async function handleJobScored(jobId) {
    const updatedJobs = await api.listJobs();
    setJobs(updatedJobs);
    await loadDataset(`job:${jobId}`);
    setTab('portfolio');
  }

  return (
    <div className="min-h-screen bg-[#090d16] text-slate-100 flex flex-col lg:flex-row">
      {/* Sidebar */}
      <aside className="lg:w-64 lg:flex-shrink-0 border-b lg:border-b-0 lg:border-r border-slate-800/80 bg-[#0d1322] flex flex-col">
        <div className="p-5 border-b border-slate-800/80 flex items-center justify-between lg:justify-start gap-3">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-gradient-to-tr from-indigo-600 to-violet-500 flex items-center justify-center shadow-lg shadow-indigo-500/20">
              <Gem className="w-5 h-5 text-white" />
            </div>
            <div>
              <h1 className="text-sm font-bold text-white tracking-tight">CLV Retention</h1>
              <p className="text-[11px] text-slate-400">Hurdle XGBoost Engine</p>
            </div>
          </div>

          <div className="lg:hidden text-xs">
            <span
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border ${
                health?.models_loaded
                  ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-300'
                  : 'bg-amber-500/10 border-amber-500/30 text-amber-300'
              }`}
            >
              <span className="w-1.5 h-1.5 rounded-full bg-current" />
              {health?.models_loaded ? 'Ready' : 'Connecting'}
            </span>
          </div>
        </div>

        {/* Navigation */}
        <nav className="p-3 flex lg:flex-col gap-1 overflow-x-auto">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = tab === item.id;
            return (
              <button
                key={item.id}
                onClick={() => setTab(item.id)}
                className={`flex items-center gap-2.5 px-3.5 py-2.5 rounded-xl text-xs font-medium whitespace-nowrap transition ${
                  active
                    ? 'bg-indigo-600 text-white shadow-md shadow-indigo-600/20'
                    : 'text-slate-400 hover:text-white hover:bg-slate-800/60'
                }`}
              >
                <Icon className="w-4 h-4 flex-shrink-0" />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>

        {/* Active Dataset & Status Footer */}
        <div className="hidden lg:flex flex-col gap-3 mt-auto p-4 border-t border-slate-800/80 text-xs">
          <div className="space-y-1.5">
            <label className="text-[11px] uppercase tracking-wider text-slate-500 font-semibold">
              Active Dataset
            </label>
            <select
              value={activeSource}
              onChange={(e) => loadDataset(e.target.value)}
              className="w-full bg-slate-950 border border-slate-800 rounded-lg px-2.5 py-1.5 text-xs text-slate-200 focus:outline-none focus:border-indigo-500"
            >
              <option value="baseline">Baseline Portfolio (4,309)</option>
              {jobs.map((j) => (
                <option key={j.job_id} value={`job:${j.job_id}`}>
                  Upload {j.job_id.slice(0, 8)} ({j.n_customers})
                </option>
              ))}
            </select>
          </div>

          <div className="flex items-center justify-between pt-2 border-t border-slate-800/80">
            <span
              className={`inline-flex items-center gap-1.5 ${
                health?.models_loaded ? 'text-emerald-400' : 'text-amber-400'
              }`}
            >
              <span className="w-2 h-2 rounded-full bg-current" />
              {health?.models_loaded ? 'Models Loaded' : 'Connecting...'}
            </span>
            <a
              href="/docs"
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 text-slate-400 hover:text-white"
            >
              API Docs
              <ExternalLink className="w-3 h-3" />
            </a>
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <main className="flex-1 min-w-0 p-4 sm:p-6 lg:p-8 max-w-7xl w-full mx-auto">
        {loadError && (
          <div className="mb-6 p-4 rounded-xl bg-red-950/50 border border-red-800 text-red-200 text-xs">
            API Error: {loadError}
          </div>
        )}

        {tab === 'portfolio' && (
          <PortfolioView
            portfolio={portfolio}
            onSelectCustomer={setSelectedCustomer}
            onNavigate={setTab}
          />
        )}
        {tab === 'upload' && (
          <UploadView
            jobs={jobs}
            activeSource={activeSource}
            onJobScored={handleJobScored}
            onSelectDataset={(src) => {
              loadDataset(src);
              setTab('portfolio');
            }}
          />
        )}
        {tab === 'retention' && (
          <RetentionView portfolio={portfolio} onSelectCustomer={setSelectedCustomer} />
        )}
        {tab === 'explorer' && (
          <ExplorerView portfolio={portfolio} onSelectCustomer={setSelectedCustomer} />
        )}
        {tab === 'simulator' && <SimulatorView />}
        {tab === 'budget' && <BudgetView activeSource={activeSource} />}
        {tab === 'architecture' && (
          <ArchitectureView modelInfo={modelInfo} benchmarks={benchmarks} />
        )}
      </main>

      <CustomerModal
        customer={selectedCustomer}
        activeSource={activeSource}
        onClose={() => setSelectedCustomer(null)}
      />
    </div>
  );
}
