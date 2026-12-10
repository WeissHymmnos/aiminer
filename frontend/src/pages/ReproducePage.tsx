import { useMutation, useQuery } from '@tanstack/react-query';
import { FormEvent, useState } from 'react';
import { deskRequest, getErrorMessage } from '../lib/api';

type JobBody = {
  id?: string;
  status?: string;
  error?: string | null;
  result?: { status?: string; factors?: unknown[]; factor_count?: number };
};

export function ReproducePage() {
  const [pdfPath, setPdfPath] = useState('');
  const reproduce = useMutation({
    mutationFn: async (path: string) => {
      const body = await deskRequest<JobBody>('/api/v1/reproduce', {
        method: 'POST',
        body: JSON.stringify({ pdf_path: path, sync: false }),
      });
      if (!body.id) {
        throw new Error('reproduce did not return a job id');
      }
      return body;
    },
  });
  const jobId = reproduce.data?.id;
  const jobQuery = useQuery({
    queryKey: ['reproduce-job', jobId],
    queryFn: ({ signal }) =>
      deskRequest<JobBody>(`/api/v1/jobs/${encodeURIComponent(jobId!)}`, {
        signal,
      }),
    enabled: Boolean(jobId),
    refetchInterval: (query) =>
      ['running', 'queued'].includes(query.state.data?.status ?? '')
        ? 1500
        : false,
  });
  const job = jobQuery.data ?? reproduce.data;
  const requestError = reproduce.error ?? jobQuery.error;
  const error = requestError
    ? getErrorMessage(requestError)
    : job?.status === 'error'
      ? job.error || 'reproduce failed'
      : null;
  const busy =
    reproduce.isPending ||
    (!error && ['running', 'queued'].includes(job?.status ?? ''));

  const onSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (!busy && pdfPath.trim()) {
      reproduce.mutate(pdfPath.trim());
    }
  };

  const resultStatus = job?.result?.status;
  const noFactors = resultStatus === 'no_factors';

  return (
    <div className="page-grid">
      <h2>Reproduce</h2>
      <p className="muted">
        PDF path must sit under FINAINCE_PDF_ROOT. Job poll uses the same id.
        Desk token required.
      </p>
      <form onSubmit={onSubmit}>
        <label className="field">
          PDF path
          <input
            value={pdfPath}
            onChange={(e) => setPdfPath(e.target.value)}
            placeholder="/path/to/report.pdf"
          />
        </label>
        <button className="button" type="submit" disabled={busy || !pdfPath.trim()}>
          {busy ? 'Reproducing…' : 'Reproduce'}
        </button>
      </form>
      {error ? <div className="status-block error">{error}</div> : null}
      {job?.status ? (
        <p className="muted">
          job {job.id} · {job.status}
        </p>
      ) : null}
      {noFactors ? (
        <div className="status-block">
          no_factors — extraction found nothing honest to backtest.
        </div>
      ) : null}
      {resultStatus && !noFactors ? (
        <p className="muted">result: {resultStatus}</p>
      ) : null}
    </div>
  );
}
