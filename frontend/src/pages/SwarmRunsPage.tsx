import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query';
import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { SectionCard } from '../components/SectionCard';
import { api, getErrorMessage, getRunStatusView } from '../lib/api';
import type { SwarmRunSummary } from '../types';

const modeOptions = ['ricequant', 'qlib'];
const backendOptions = ['ricequant', 'qlib', 'local'];
const engineOptions = ['polars', 'pandas'];
const marketModeOptions = ['single', 'multi'];
const localDataLayoutOptions = ['auto', 'qlib', 'contracts', 'dominant'];
const reasoningEffortOptions = ['', 'low', 'medium', 'high', 'xhigh'];
const RUNS_PAGE_SIZE = 20;

const defaultRoles = [
  '专注Hurst指数与分形维度的动量专家',
  '利用高频量价相关性挖掘的量价专家',
  '基于宏观周期切换的行业中性专家',
  '基于隐马尔可夫模型状态识别的市场环境专家',
  '专注非线性因子合成与交叉验证的机器学习专家',
  '利用订单流不平衡捕获微观趋势的盘口专家',
  '基于协整关系与误差修正模型的统计套利专家',
  '监测收益率肥尾风险与动态对冲的风险管理专家',
  '专注财报超预期与公告事件驱动的文本挖掘专家',
  '利用复杂网络与知识图谱挖掘产业链关联的图计算专家',
];

export function SwarmRunsPage() {
  const navigate = useNavigate();
  const [runsPage, setRunsPage] = useState(0);
  const [stoppingRunIds, setStoppingRunIds] = useState<string[]>([]);
  const [form, setForm] = useState({
    iterations: '30',
    mode: 'ricequant',
    data_backend: 'local',
    engine: 'pandas',
    // Empty provider/model/base URL/embedding means "use the server's
    // settings/.env"; hardcoding a gateway here silently overrides it.
    llm_provider: '',
    llm_model: '',
    llm_base_url: '',
    llm_reasoning_effort: '',
    embedding_provider: '',
    market_mode: 'single',
    market_profile: 'futures',
    market_profiles: 'futures',
    local_data_path: '',
    local_data_layout: 'auto',
    market_start: '2018-01-01',
    market_end: '2024-12-31',
    parallel: true,
    swarm_executor: '',
    roles: defaultRoles.join('\n'),
  });
  const queryClient = useQueryClient();
  const runsOffset = runsPage * RUNS_PAGE_SIZE;
  const swarmStatus = useQuery({
    queryKey: ['swarm-status'],
    queryFn: api.swarmStatus,
    refetchInterval: 5000,
  });
  const deskTrace = useQuery({
    queryKey: ['desk-trace'],
    queryFn: () => api.listTrace(20),
    refetchInterval: 15000,
  });
  const runs = useQuery({
    queryKey: ['runs', runsOffset, RUNS_PAGE_SIZE],
    queryFn: () => api.listRuns({ offset: runsOffset, limit: RUNS_PAGE_SIZE }),
    placeholderData: keepPreviousData,
    refetchInterval: swarmStatus.data?.running_count ? 5000 : 15000,
  });
  const startMutation = useMutation({
    mutationFn: api.startRun,
    onSuccess: (data) => {
      void queryClient.invalidateQueries({ queryKey: ['runs'] });
      void queryClient.invalidateQueries({ queryKey: ['swarm-status'] });
      navigate(`/runs/${data.run_id}`);
    },
  });
  const stopMutation = useMutation({
    mutationFn: api.stopRun,
    onMutate: async (runId) => {
      setStoppingRunIds((current) =>
        current.includes(runId) ? current : [...current, runId],
      );
    },
    onError: (_error, runId) => {
      setStoppingRunIds((current) => current.filter((id) => id !== runId));
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['runs'] });
      void queryClient.invalidateQueries({ queryKey: ['swarm-status'] });
    },
  });
  const deleteMutation = useMutation({
    mutationFn: api.deleteRun,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['runs'] });
    },
  });

  const payload = useMemo(
    () => ({
      iterations: Number(form.iterations || 1),
      mode: form.mode,
      data_backend: form.data_backend,
      engine: form.engine,
      llm_provider: form.llm_provider,
      llm_model: form.llm_model,
      llm_base_url: form.llm_base_url || null,
      llm_reasoning_effort: form.llm_reasoning_effort || null,
      embedding_provider: form.embedding_provider || null,
      market_mode: form.market_mode,
      market_profile: form.market_profile,
      market_profiles: form.market_profiles
        .split(',')
        .map((item) => item.trim())
        .filter(Boolean),
      local_data_path: form.local_data_path || null,
      local_data_layout: form.local_data_layout,
      market_start: form.market_start,
      market_end: form.market_end,
      parallel: form.parallel,
      swarm_executor: form.swarm_executor || null,
      roles: form.roles
        .split('\n')
        .map((item) => item.trim())
        .filter(Boolean),
    }),
    [form],
  );

  const runItems = runs.data?.items ?? [];
  const hasNextRunPage =
    (runs.data?.next_offset ?? 0) < (runs.data?.total ?? 0);
  const launcherError =
    startMutation.error ??
    stopMutation.error ??
    deleteMutation.error ??
    swarmStatus.error;

  useEffect(() => {
    if (!runItems.length) {
      return;
    }
    setStoppingRunIds((current) =>
      current.filter((runId) => {
        const run = runItems.find((item) => item.run_id === runId);
        if (!run) {
          return true;
        }
        const rawStatus = String(run.status ?? '').toLowerCase();
        return !(
          ['completed', 'failed', 'stopped'].includes(rawStatus) &&
          !run.is_active
        );
      }),
    );
  }, [runItems]);

  const traceItems = deskTrace.data?.items ?? [];

  return (
    <div className="page-grid two-col">
      <SectionCard title="Research trace">
        <p className="muted">
          Causal chain from /api/v1/trace. Later rows cite the previous id.
        </p>
        {deskTrace.error ? (
          <div className="status-block error">
            {getErrorMessage(deskTrace.error)}
          </div>
        ) : null}
        {traceItems.length === 0 && !deskTrace.error ? (
          <p className="muted">No trace events yet.</p>
        ) : null}
        <div className="list">
          {traceItems.map((item) => (
            <div key={String(item.id)} className="list-row">
              <span>
                {String(item.action ?? '')} ·{' '}
                {String(item.id ?? '').slice(0, 8)}
                {item.cites ? ` cites ${String(item.cites).slice(0, 8)}` : ''}
              </span>
              <span className="muted">
                {String(item.summary ?? item.error ?? '')}
              </span>
            </div>
          ))}
        </div>
      </SectionCard>
      <SectionCard
        title="Run Launcher"
        actions={
          <button
            className="button"
            onClick={() => startMutation.mutate(payload)}
            disabled={startMutation.isPending}
          >
            Start Run
          </button>
        }
      >
        {launcherError ? (
          <div className="status-block error">
            {getErrorMessage(launcherError)}
          </div>
        ) : null}
        <div className="metric-grid">
          <div className="metric">
            <span>Running</span>
            <strong>{swarmStatus.data?.running_count ?? 0}</strong>
          </div>
          <div className="metric">
            <span>Concurrency Limit</span>
            <strong>{swarmStatus.data?.max_concurrent ?? '-'}</strong>
          </div>
        </div>
        <div className="page-grid two-col">
          <label className="field">
            Iterations
            <input
              value={form.iterations}
              onChange={(event) =>
                setForm({ ...form, iterations: event.target.value })
              }
            />
          </label>
          <label className="field">
            Mode
            <select
              value={form.mode}
              onChange={(event) =>
                setForm({ ...form, mode: event.target.value })
              }
            >
              {modeOptions.map((option) => (
                <option key={option} value={option}>
                  {option}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            Data Backend
            <select
              value={form.data_backend}
              onChange={(event) =>
                setForm({ ...form, data_backend: event.target.value })
              }
            >
              {backendOptions.map((option) => (
                <option key={option} value={option}>
                  {option}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            Engine
            <select
              value={form.engine}
              onChange={(event) =>
                setForm({ ...form, engine: event.target.value })
              }
            >
              {engineOptions.map((option) => (
                <option key={option} value={option}>
                  {option}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            LLM Provider
            <input
              value={form.llm_provider}
              placeholder="server default (AIMINER_LLM_PROVIDER)"
              onChange={(event) =>
                setForm({ ...form, llm_provider: event.target.value })
              }
            />
          </label>
          <label className="field">
            LLM Model
            <input
              value={form.llm_model}
              placeholder="server default (AIMINER_LLM_MODEL)"
              onChange={(event) =>
                setForm({ ...form, llm_model: event.target.value })
              }
            />
          </label>
          <label className="field">
            LLM Base URL
            <input
              value={form.llm_base_url}
              placeholder="provider default"
              onChange={(event) =>
                setForm({ ...form, llm_base_url: event.target.value })
              }
            />
          </label>
          <label className="field">
            Reasoning Effort
            <select
              value={form.llm_reasoning_effort}
              onChange={(event) =>
                setForm({ ...form, llm_reasoning_effort: event.target.value })
              }
            >
              {reasoningEffortOptions.map((option) => (
                <option key={option || 'default'} value={option}>
                  {option || 'provider default'}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            Embedding Provider
            <input
              value={form.embedding_provider}
              placeholder="server default"
              onChange={(event) =>
                setForm({ ...form, embedding_provider: event.target.value })
              }
            />
          </label>
          <label className="field">
            Market Mode
            <select
              value={form.market_mode}
              onChange={(event) =>
                setForm({ ...form, market_mode: event.target.value })
              }
            >
              {marketModeOptions.map((option) => (
                <option key={option} value={option}>
                  {option}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            Market Profile
            <input
              value={form.market_profile}
              onChange={(event) =>
                setForm({ ...form, market_profile: event.target.value })
              }
            />
          </label>
          <label className="field">
            Market Profiles
            <input
              value={form.market_profiles}
              onChange={(event) =>
                setForm({ ...form, market_profiles: event.target.value })
              }
            />
          </label>
          <label className="field">
            Local Data Path
            <input
              value={form.local_data_path}
              placeholder="server default (AIMINER_LOCAL_DATA_PATH)"
              onChange={(event) =>
                setForm({ ...form, local_data_path: event.target.value })
              }
            />
          </label>
          <label className="field">
            Local Data Layout
            <select
              value={form.local_data_layout}
              onChange={(event) =>
                setForm({ ...form, local_data_layout: event.target.value })
              }
            >
              {localDataLayoutOptions.map((option) => (
                <option key={option} value={option}>
                  {option}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            Market Start
            <input
              value={form.market_start}
              onChange={(event) =>
                setForm({ ...form, market_start: event.target.value })
              }
            />
          </label>
          <label className="field">
            Market End
            <input
              value={form.market_end}
              onChange={(event) =>
                setForm({ ...form, market_end: event.target.value })
              }
            />
          </label>
        </div>
        <label className="field">
          Roles
          <textarea
            rows={12}
            value={form.roles}
            onChange={(event) =>
              setForm({ ...form, roles: event.target.value })
            }
          />
        </label>
        <label className="field">
          Executor
          <select
            value={form.swarm_executor}
            title={
              form.parallel
                ? 'Worker backend used when Parallel Execution is on'
                : 'Ignored: Parallel Execution is off, runs are serial'
            }
            disabled={!form.parallel}
            onChange={(event) =>
              setForm({ ...form, swarm_executor: event.target.value })
            }
          >
            <option value="">server default</option>
            <option value="process">process</option>
            <option value="thread">thread</option>
          </select>
        </label>
        <label className="field-toggle">
          <span>Parallel Execution</span>
          <input
            type="checkbox"
            checked={form.parallel}
            onChange={(event) =>
              setForm({ ...form, parallel: event.target.checked })
            }
          />
        </label>
        {swarmStatus.isPending && !swarmStatus.data ? (
          <div className="status-inline">Loading swarm status...</div>
        ) : null}
      </SectionCard>

      <SectionCard
        title="Swarm Runs"
        actions={
          <div className="pagination-bar compact">
            <button
              className="button"
              disabled={runsPage === 0}
              onClick={() => setRunsPage((page) => Math.max(0, page - 1))}
            >
              Prev
            </button>
            <span className="pagination-summary">
              Page {runsPage + 1}
              {typeof runs.data?.total === 'number'
                ? ` · ${runs.data.total} runs`
                : ''}
            </span>
            <button
              className="button"
              disabled={!hasNextRunPage}
              onClick={() => setRunsPage((page) => page + 1)}
            >
              Next
            </button>
          </div>
        }
      >
        {runs.isPending && !runs.data ? (
          <div className="status-block loading">Loading runs...</div>
        ) : null}
        {runs.isError ? (
          <div className="status-block error">
            {getErrorMessage(runs.error)}
          </div>
        ) : null}
        <div className="list">
          {runItems.map((run: SwarmRunSummary) => {
            const runStatus = getRunStatusView(run, {
              stopRequested: stoppingRunIds.includes(run.run_id),
            });
            return (
              <div key={run.run_id} className="list-row">
                <Link
                  className="button-reset"
                  style={{
                    flex: 1,
                    minWidth: 0,
                    display: 'flex',
                    gap: 12,
                    alignItems: 'center',
                  }}
                  to={`/runs/${run.run_id}`}
                >
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <strong>{run.run_id}</strong>
                    <p className="muted">
                      {runStatus.operatorStopped
                        ? 'stopped by operator'
                        : runStatus.label}
                    </p>
                  </div>
                  <div className="align-right">
                    <div>{run.result_counts?.factor_count ?? 0} factors</div>
                    <div className="muted">
                      {run.result_counts?.strategy_count ?? 0} strategies
                    </div>
                  </div>
                </Link>
                {!runStatus.showDelete ? (
                  <button
                    type="button"
                    className="button"
                    disabled={
                      !runStatus.canStop ||
                      runStatus.isStopping ||
                      stoppingRunIds.includes(run.run_id)
                    }
                    onClick={() => stopMutation.mutate(run.run_id)}
                  >
                    {runStatus.isStopping ||
                    stoppingRunIds.includes(run.run_id)
                      ? 'Stopping...'
                      : 'Stop'}
                  </button>
                ) : (
                  <button
                    type="button"
                    className="button button-danger"
                    disabled={deleteMutation.isPending}
                    onClick={() => {
                      if (confirm(`Delete run ${run.run_id}?`)) {
                        deleteMutation.mutate(run.run_id);
                      }
                    }}
                  >
                    Delete
                  </button>
                )}
              </div>
            );
          })}
          {!runs.isPending && !runItems.length ? (
            <p className="muted">No runs on this page.</p>
          ) : null}
        </div>
      </SectionCard>
    </div>
  );
}
