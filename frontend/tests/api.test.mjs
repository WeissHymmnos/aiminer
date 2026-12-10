import assert from 'node:assert/strict';
import { afterEach, beforeEach, mock, test } from 'node:test';
import { buildAuthHeaders, getBearerlessToken } from '../src/lib/authHeaders.js';
import { loadTypeScript } from './loadTypeScript.mjs';

const {
  api, ApiError, buildRestartPayload, deskRequest, getStoredToken,
  getRunFailure, getRunStatusView,
  setStoredToken, TOKEN_CHANGED_EVENT, TOKEN_STORAGE_KEY,
} = await loadTypeScript('../src/lib/api.ts', {
  VITE_API_AUTH_TOKEN: 'build-token',
  VITE_API_BASE_URL: ' https://example.test/desk/ ',
});

beforeEach(() => {
  const storage = new Map();
  globalThis.window = Object.assign(new EventTarget(), {
    localStorage: {
      getItem: (key) => storage.get(key) ?? null,
      setItem: (key, value) => storage.set(key, String(value)),
      removeItem: (key) => storage.delete(key),
    },
  });
});

afterEach(() => {
  mock.restoreAll();
  delete globalThis.window;
});

test('clearing a token persists an explicit override of the build default', async () => {
  assert.equal(getStoredToken(), 'build-token');
  const changes = [];
  window.addEventListener(TOKEN_CHANGED_EVENT, (event) => changes.push(event.detail.token));
  setStoredToken('');
  assert.equal(getStoredToken(), '');
  assert.equal(window.localStorage.getItem(TOKEN_STORAGE_KEY), '');
  assert.deepEqual(changes, ['']);
  mock.method(globalThis, 'fetch', async (_url, init) => {
    assert.equal(init.headers.has('Authorization'), false);
    assert.equal(init.headers.has('X-API-Key'), false);
    return Response.json({ items: [] });
  });
  await api.listRuns();
});

test('HTTP and WebSocket token normalization agree for pasted bearer values', () => {
  assert.equal(getBearerlessToken('  Bearer secret  '), 'secret');
  assert.deepEqual(buildAuthHeaders('  Bearer secret  '), {
    Authorization: 'Bearer secret',
    'X-API-Key': 'secret',
  });
  assert.deepEqual(buildAuthHeaders('   '), {});
});

test('request joins configured base paths and retains custom headers and abort signals', async () => {
  setStoredToken('secret');
  const controller = new AbortController();
  mock.method(globalThis, 'fetch', async (url, init) => {
    assert.equal(url, 'https://example.test/desk/api/v1/jobs/a');
    assert.equal(init.signal, controller.signal);
    assert.equal(init.headers.get('Authorization'), 'Bearer secret');
    assert.equal(init.headers.get('Accept'), 'application/json');
    assert.equal(init.headers.has('Content-Type'), false);
    return Response.json({ status: 'done' });
  });
  assert.deepEqual(await deskRequest('/api/v1/jobs/a', {
    signal: controller.signal,
    headers: { Accept: 'application/json' },
  }), { status: 'done' });
});

test('malformed JSON error bodies preserve HTTP status and retryability', async () => {
  mock.method(globalThis, 'fetch', async () => new Response('upstream unavailable', {
    status: 503,
    headers: { 'Content-Type': 'application/json' },
  }));
  await assert.rejects(api.listRuns(), (error) => {
    assert.ok(error instanceof ApiError);
    assert.equal(error.status, 503);
    assert.equal(error.detail, 'upstream unavailable');
    assert.equal(error.retryable, true);
    return true;
  });
});

test('validation errors retain structured FastAPI details', async () => {
  const detail = [{ loc: ['body', 'expression'], msg: 'Required' }];
  mock.method(globalThis, 'fetch', async () => Response.json({ detail }, { status: 422 }));
  await assert.rejects(api.listRuns(), (error) => {
    assert.ok(error instanceof ApiError);
    assert.equal(error.detail, JSON.stringify(detail));
    assert.equal(error.retryable, false);
    return true;
  });
});

test('starting runs can be stopped and stopping runs cannot be deleted', () => {
  assert.equal(getRunStatusView({ status: 'starting', is_active: true }).canStop, true);
  for (const status of ['stopping', 'stopped']) {
    const view = getRunStatusView({ status, is_active: true });
    assert.equal(view.isStopping, true);
    assert.equal(view.showDelete, false);
  }
  const finished = getRunStatusView({ status: 'stopped', is_active: false });
  assert.equal(finished.showDelete, true);
  assert.equal(finished.isTerminal, true);
});

test('pagination follows server offsets without losing the run filter', async () => {
  const requested = [];
  mock.method(globalThis, 'fetch', async (url) => {
    const parsed = new URL(url);
    requested.push(parsed);
    const offset = Number(parsed.searchParams.get('offset'));
    return Response.json({ items: [offset], next_offset: offset + 1, total: 2 });
  });
  assert.deepEqual(await api.listAllFactors('run/a & b'), [0, 1]);
  assert.deepEqual(requested.map((url) => url.searchParams.get('run_id')), ['run/a & b', 'run/a & b']);
});

test('getRunFailure surfaces the reason only for failed runs', () => {
  assert.equal(
    getRunFailure({ status: 'failed', failure_reason: 'all 1 sub-agent(s) failed: 401' }),
    'all 1 sub-agent(s) failed: 401',
  );
  assert.equal(getRunFailure({ status: 'failed', failure_reason: '   ' }), null);
  assert.equal(getRunFailure({ status: 'failed' }), null);
  assert.equal(
    getRunFailure({ status: 'completed', failure_reason: 'stale text' }),
    null,
  );
  assert.equal(
    getRunFailure({ status: 'stopped', failure_reason: 'cancelled by operator' }),
    null,
  );
  assert.equal(getRunFailure(null), null);
});

test('buildRestartPayload reuses config but never the idempotency key', () => {
  const payload = buildRestartPayload({
    iterations: 30,
    mode: 'ricequant',
    data_backend: 'local',
    engine: 'pandas',
    roles: ['专家A', '专家B'],
    client_run_key: 'run_abc',
    created_at: '2026-12-10T00:00:00',
    status: 'failed',
    unknown_future_field: 'x',
    llm_provider: '',
    llm_model: null,
    parallel: false,
  });

  assert.equal(payload.client_run_key, undefined);
  assert.equal(payload.status, undefined);
  assert.equal(payload.created_at, undefined);
  assert.equal(payload.unknown_future_field, undefined);
  assert.equal(payload.llm_provider, undefined);
  assert.equal(payload.llm_model, undefined);
  assert.equal(payload.iterations, 30);
  assert.equal(payload.parallel, false);
  assert.deepEqual(payload.roles, ['专家A', '专家B']);
});

test('buildRestartPayload normalizes a bad iterations value', () => {
  for (const raw of [0, -5, 2.7, 'abc', undefined]) {
    const payload = buildRestartPayload({ iterations: raw });
    assert.equal(payload.iterations, raw === 2.7 ? 2 : 1);
  }
  assert.equal(buildRestartPayload(null).iterations, 1);
});

test('buildRestartPayload keeps the parallel executor choice', () => {
  const payload = buildRestartPayload({
    iterations: 5,
    parallel: true,
    swarm_executor: 'thread',
    roles: ['r'],
  });
  assert.equal(payload.swarm_executor, 'thread');
  assert.equal(payload.parallel, true);
  assert.equal(
    buildRestartPayload({ swarm_executor: '' }).swarm_executor,
    undefined,
  );
});

test('getRunStatusView distinguishes an operator stop from a natural end', () => {
  const stoppedByOperator = getRunStatusView({
    status: 'stopped',
    is_active: false,
    stop_requested: true,
  });
  assert.equal(stoppedByOperator.isTerminal, true);
  assert.equal(stoppedByOperator.operatorStopped, true);

  const finished = getRunStatusView({ status: 'stopped', is_active: false });
  assert.equal(finished.operatorStopped, false);

  const running = getRunStatusView({
    status: 'running',
    is_active: true,
    stop_requested: true,
  });
  assert.equal(running.operatorStopped, true);
  assert.equal(running.canStop, true);

  assert.equal(getRunStatusView(null).operatorStopped, false);
});
