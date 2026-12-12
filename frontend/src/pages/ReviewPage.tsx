import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { TOKEN_CHANGED_EVENT, deskFetch } from '../lib/api';

type Promo = {
  id: string;
  catalog_id: string;
  direction: string;
  decision: string;
  gates?: { passed?: boolean; failures?: string[] };
};

export function ReviewPage() {
  const [items, setItems] = useState<Promo[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  // Approve/reject are one-shot: without an in-flight guard a double click
  // posts the same decision twice.
  const [busyId, setBusyId] = useState<string | null>(null);
  const load = (clearError = false) => {
    if (clearError) {
      setError(null);
    }
    deskFetch('/api/v1/review')
      .then((r) => {
        if (!r.ok) throw new Error(`review ${r.status}`);
        return r.json();
      })
      .then((body) => setItems(body.items || []))
      .catch((err) => setError(String(err)));
  };

  useEffect(() => {
    const reload = () => load(true);
    reload();
    window.addEventListener(TOKEN_CHANGED_EVENT, reload);
    return () => window.removeEventListener(TOKEN_CHANGED_EVENT, reload);
  }, []);

  const approve = (id: string) => {
    if (busyId) {
      return;
    }
    setBusyId(id);
    deskFetch(`/api/v1/review/${id}/approve`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({}),
    })
      .then(async (r) => {
        const body = await r.json().catch(() => ({}));
        if (!r.ok || body.ok === false) {
          setError(String(body.detail || body.error || `approve ${r.status}`));
          setMessage(null);
          load();
          return;
        }
        setError(null);
        setMessage('approved');
        load();
      })
      .catch((err) => setError(String(err)))
      .finally(() => setBusyId(null));
  };

  const reject = (id: string) => {
    if (busyId) {
      return;
    }
    setBusyId(id);
    deskFetch(`/api/v1/review/${id}/reject`, { method: 'POST' })
      .then(async (r) => {
        const body = await r.json().catch(() => ({}));
        if (!r.ok || body.ok === false) {
          setError(String(body.detail || body.error || `reject ${r.status}`));
          setMessage(null);
          load();
          return;
        }
        setError(null);
        setMessage('rejected');
        load();
      })
      .catch((err) => setError(String(err)))
      .finally(() => setBusyId(null));
  };

  return (
    <div className="page-grid">
      <h2>Review</h2>
      <p className="muted">
        Pending promotions. Approve writes the other store. HTTP cannot override
        thin_panel; a smoke panel stays fail-closed.
      </p>
      {error ? <div className="status-block error">{error}</div> : null}
      {message ? <p className="muted">{message}</p> : null}
      <div className="list">
        {items.map((item) => (
          <div key={item.id} className="list-row">
            <div>
              <Link to={`/catalog/${item.catalog_id}`}>
                {item.id.slice(0, 8)}
              </Link>
              {' · '}
              {item.direction} · {item.decision}
              {item.gates?.failures?.length ? (
                <div className="status-block error">
                  gates: {item.gates.failures.join(',')}
                </div>
              ) : (
                <p className="muted">gates passed</p>
              )}
            </div>
            <div className="desk-actions">
              <button
                className="button"
                type="button"
                disabled={busyId !== null}
                onClick={() => approve(item.id)}
              >
                Approve
              </button>
              <button
                className="button"
                type="button"
                disabled={busyId !== null}
                onClick={() => reject(item.id)}
              >
                Reject
              </button>
            </div>
          </div>
        ))}
      </div>
      {items.length === 0 && !error ? (
        <p className="muted">Queue empty.</p>
      ) : null}
    </div>
  );
}
