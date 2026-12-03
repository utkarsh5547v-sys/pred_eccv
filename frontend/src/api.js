async function requestJson(url, options = {}) {
  const res = await fetch(url, options);
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (body?.detail) detail = body.detail;
    } catch {
      // ignore non-json error body
    }
    throw new Error(detail);
  }
  return res.json();
}

export const api = {
  getHealth: () => requestJson('/health'),
  getModelInfo: () => requestJson('/model-info'),
  getPortfolio: () => requestJson('/api/portfolio'),
  listJobs: () => requestJson('/api/jobs'),
  getJobCustomers: (jobId) => requestJson(`/api/jobs/${jobId}/customers`),
  explainJobCustomer: (jobId, customerId, horizon = 360) =>
    requestJson(`/api/jobs/${jobId}/customers/${customerId}/explain?horizon=${horizon}`),
  getBenchmarks: () => requestJson('/api/benchmarks'),
  simulate: (payload) =>
    requestJson('/api/simulate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  explainSimulate: (payload, horizon = 360) =>
    requestJson(`/api/simulate/explain?horizon=${horizon}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  runBudgetWhatIf: (payload) =>
    requestJson('/api/budget-whatif', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  uploadTransactions: async (file) => {
    const formData = new FormData();
    formData.append('file', file);
    return requestJson('/jobs', { method: 'POST', body: formData });
  },
  fetchSampleFile: async () => {
    const res = await fetch('/api/sample-csv');
    if (!res.ok) throw new Error('Could not load sample transactions CSV.');
    const blob = await res.blob();
    return new File([blob], 'sample_transactions.csv', { type: 'text/csv' });
  },
};
