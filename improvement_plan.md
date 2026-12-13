# AIMiner Improvement Plan

本计划基于 4 个 `gpt-5.4 xhigh` 子代理对后端/API、Agent/核心计算、前端/TUI、测试/CI/部署/文档的只读 review 汇总而成。安全性问题已明确排除，不纳入本计划。

## 目标

- 修复会影响研究结果真实性的问题。
- 修复会导致运行资源泄漏、历史覆盖、状态不一致的问题。
- 收敛运行目录、测试矩阵、部署默认行为。
- 改善 Web/TUI 的可用性与状态一致性。

## 本轮落地状态

本轮已按分工调用 5 个 `gpt-5.4 xhigh` 子代理并行修复，主线程补齐了遗漏的 Rank IC、SummaryAgent 图表链路和 API 重启回归测试。当前状态如下：

- Agent A：已修复 EvalAgent/workflow/sub_agent 的真实回测保护、最佳因子快照、IC 方向、plot_paths 传递、策略阶段失败隔离。
- Agent B：已修复 strategy/cache/manager/local_data 的 run-scoped 策略持久化、cache key、权重上限、rebalance mask、负 IC 反向交易、策略后去相关、并行全局超时、本地 panel 多文件语义。
- Agent C：已修复 API manifest 原子写入、shutdown 清理、活跃 PID 探测、stop/delete/status/list 状态一致性、请求模型校验、stale starting 恢复、分页 envelope。
- Agent D：已修复 WebSocket token、Run Detail socket 状态、前端 Stop 按钮状态、历史详情 stale data、Wiki dirty guard/GFM/wikilink、TUI subprocess/editor/stop/quit 可用性。
- Agent E：已修复 Compose profile、reset runs scope、pytest marker/CI matrix、packaging test gate、Docker build context、相关文档同步。
- 主线程补丁：`RiceQuantEval` 现在按日期计算横截面 Spearman Rank IC；`SummaryAgent`/`main.py`/`manager.py`/`core/wiki.py`/`tui.py` 已继续收敛 runtime path；新增 API 重启后 active run 删除/计数/filter 回归测试。

已通过验证：

- `pytest -q tests/unit`：102 passed
- `pytest -q tests/test_summary_agent.py tests/integration/test_manual_strategy_runner.py`：3 passed
- `pytest -q tests/unit/test_api_contract.py`：24 passed
- `cd frontend && npm run build`：通过，保留 Monaco 大 chunk 警告
- `python -m py_compile ...`：核心 Python 文件通过
- `git diff --check ...`：通过
- `docker compose config --services`：默认仅 `api`
- `docker compose --profile research --profile tui config --services`：`api/tui/worker`
- `bash -n start_web.sh`：通过

仍需在真实环境验证：

- Web/TUI 真实启动后端后，执行 start/stop/delete run 与日志 WebSocket 实时流。
- Supervisor 若直接 `SIGKILL` uvicorn，FastAPI shutdown hook 仍无法执行；需要由进程管理器提供 graceful timeout。
- Monaco Editor 引入后仍有较大 chunk，当前只是构建警告，后续可做按语言裁剪或更细粒度 code splitting。

## 2026-12-13 全量缺陷复查轮（已完成）

对后端核心、API/并发、前端/TUI/脚本做了 3 路只读审计，逐条回源码复核后修掉以下缺陷（详见 `regression_log.md` 2026-12-13 03:03 条目）：

| 严重度 | 缺陷 | 影响 | 状态 |
| --- | --- | --- | --- |
| P0 | DSR 用年化 Sharpe 但 PSR 按 per-period 缩放 | DSR 恒 ≈1，多重检验校正失效 | ✅ 已修（除 √252 + 新测试） |
| P0 | 并行全局超时/进程池破裂且零结果仍报 `completed` | 空池被当成成功 run | ✅ 已修（`failure_reason` + 测试） |
| P0 | robustness 噪声重跑覆盖真实图表 | 报告/Wiki 展示噪声曲线 | ✅ 已修（`.robustness/` 子目录） |
| P1 | 信号杀死（OOM/segfault/kill -9）记成 operator `stopped` | 崩溃被隐藏 | ✅ 已修（`failed` + signal 原因） |
| P1 | `import fcntl` 无条件导入 | Windows 上 API 直接无法启动 | ✅ 已修（可选导入 + 降级） |
| P1 | polars `WMA` 用 EWM、`Count` 丢窗口 | 同表达式两引擎结果不同 | ✅ 已修 + 纳入跨引擎矩阵 |
| P1 | `/api/results`、`/api/strategies` 全表 fetchall 后切片 | 900MB 库上每次请求全表读取 | ✅ 已修（SQL COUNT + LIMIT/OFFSET） |
| P1 | `CROSSOVER_TIMEOUT_SECONDS` 从未被引用 | 交叉变异可无限占用线程池 | ✅ 已修（504 超时） |
| P1 | 请求 `iterations`/`roles` 无上限 | 单次 POST 可排队巨量 swarm | ✅ 已修（边界 + 测试） |
| P1 | 启动后写 manifest/注册失败会留下不可停止 worker | 孤儿进程继续写库 | ✅ 已修（终止 + 落 failed） |
| P2 | WebSocket 异常关闭泄漏 socket；`active_run_ids()` 阻塞事件循环 | 句柄泄漏 / 广播卡顿 | ✅ 已修 |
| P2 | 日志监听线程被单条坏记录杀死 | 丢失终态事件、子进程阻塞 | ✅ 已修 |
| P2 | `swarm_runs.total_agents` 恒为 0（先注册后 dispatch） | 运行跟踪失真 | ✅ 已修 |
| P2 | `AlphaEval` NaN turnover 被当真值；单因子 diversity 除 log(1) | 首日 PnL NaN / `inf` | ✅ 已修 |
| P2 | 本地数据布局推断全量读两遍 | 大目录峰值内存翻倍 | ✅ 已修（只读表头/schema） |
| P2 | `write_alpha_pool_json_backup` 两份实现 | 列漂移风险 | ✅ 已合并（委托 `pool_io`） |
| P2 | 前端 token 逐字符提交 | 触发 N 次全量 reset + socket 重连 | ✅ 已修（blur/Enter） |
| P2 | 前端硬编码作者机器绝对路径 | 其他机器点 Run 必失败 | ✅ 已修（空值 + 服务端默认） |
| P3 | 脚本/CI：`check_status.sh` 匹配不到 `-m aiminer.manager`、前端就绪超时假成功、CI 不跑 `npm test`、lint 范围与 CI 不一致 | 本地绿/远端红；状态误报 | ✅ 已修 |
| P2 | `start_web.sh` 用无参 `wait -n`（真机 `--prod` 验证发现） | 脚本等 `xdg-open` 立刻返回 → EXIT trap 把刚启动的后端杀掉 | ✅ 已修（PID 轮询） |
| P3 | TUI 列表无 LIMIT、sqlite 连接不关闭、崩溃日志写 CWD | 大池卡死 / 句柄泄漏 / 只读目录写失败 | ✅ 已修 |

**本轮未改（明确记录）**：

- 未认证默认仍是 fail-open（安全默认属产品决策，且会破坏本地零配置体验）。
- `wait_for(to_thread(...))` 只能让请求超时返回，线程内工作不会中止；协作式 deadline 待做。
- ~~`rq_eval` 未知 `$field` 回落 `$close`~~ → 已改为显式报错（与 dry-run 白名单一致）。
- `swarm_runs` 表仍无读者、`detect_stale_runs` 未被调用。
- 既有 `results/` 中被噪声覆盖的历史图表不可恢复，需重跑生成。

## 2026-12-13 第二轮缺陷复查（已完成）

覆盖上一轮未审计模块（wiki / RAG / settings / portfolio / agents / futures / orthogonalization）后修复：

| 严重度 | 缺陷 | 影响 | 状态 |
| --- | --- | --- | --- |
| P0 | wiki backlink 读-改-写无锁 | 并行 worker 互删 backlink，甚至用旧快照覆盖整页 | ✅ 已修（vault 文件锁 + 锁内重读 + 原子替换） |
| P0 | `alpha_pool.ic` 等写入 `np.float32` → SQLite BLOB | IC 不可读，JSON 备份无法编码、整批回滚 | ✅ 已修（统一数值/JSON 归一化） |
| P0 | `alpha_pool.json` 在读取失败时被写成 `[]` | 150MB 历史备份被清空 | ✅ 已修（strict 读取，失败跳过） |
| P0 | 期货面板用**全样本**中位成交量筛选 | 幸存者偏差 + 前视偏差，默认 CLI 路径即受影响 | ✅ 已修（point-in-time 滚动筛选） |
| P1 | 最佳因子快照为空时回落到最后一轮 returns/plot_paths | 去相关/负 IC 反向/图表串到别的因子 | ✅ 已修（按键存在性取值） |
| P1 | 策略产物无条件附加到最佳因子 | 用别的 iteration 的策略配置回测 | ✅ 已修（仅同 iteration） |
| P1 | 零波动因子 → 全部权重 NaN 并入库 | 组合/前端 JSON 非法 | ✅ 已修（等权回退 + isfinite 守卫） |
| P1 | 长角色名被改写成“遗传交叉” | 池/wiki 角色归属错误 | ✅ 已修（唯一 `normalize_role_label`） |
| P1 | `market` 选择器从未传给 evaluator | UI 选的指数被忽略 | ✅ 已修（贯通 EvaluationConfig） |
| P1 | 报告 OOS IC 恒为 0.0000 / None 时抛错 | 研究报告失真 | ✅ 已修（读 holdout + n/a） |
| P1 | `impact_gamma=0`/`portfolio_value=0` 被默认值覆盖 | 无法关闭冲击成本 | ✅ 已修（None 判定） |
| P1 | `USE_GPU`/`AIMINER_MARKET_MODE` 从不读取；显式 False 被环境覆盖 | 配置无效 | ✅ 已修 |
| P1 | wiki 页面/index 非原子写 | 中断后半页 frontmatter 失效 | ✅ 已修（tmp + os.replace） |
| P1 | `_invalidate_vault_cache` 无调用点 | 同实例 `lint()` 读到写前状态 | ✅ 已修 |
| P1 | RAG 存储默认 CWD 相对，与 readiness 探针分叉 | 实际库与探针/备份目录不一致 | ✅ 已修（从 settings 派生） |
| P2 | `manual_runner` job/strategy/cache 非原子写 | SIGKILL 后历史 job 消失 | ✅ 已修 |
| P2 | `date` 命名时间层退化成混池相关 | 相关系数虚高触发误剔除 | ✅ 已修 |
| P2 | `futures_super` 静默丢弃表达式；缓存键忽略源路径 | 1 因子组合被当作预期；换书命中旧缓存 | ✅ 已修 |
| P2 | `USE_LOCAL_EMBEDDING=1/yes/on` 不生效；内置数据探测依赖 CWD | 配置/启动行为不可预期 | ✅ 已修 |
| P1 | holdout `_inside` 允许 OOS=窗口末日（分段是半开区间） | OOS 段为空、`oos_ic=None`，留出集被静默作废 | ✅ 已修 + 测试 |
| P1 | 单边显式切分日期可产生倒序/重叠段且不报错 | 训练段吞掉全窗、验证/测试段为空或重叠 | ✅ 已修（`start<valid<oos<=end` 校验） |
| P1 | qlib 子进程 `ok = ic is not None` 恒真且丢失 `is_simulated` | 模拟结果以“成功且真实”跨进程返回，破坏反污染不变量 | ✅ 已修 + 测试 |
| P2 | 日志 stderr sink 按 level 作键 | 换 level 重复打印每行 | ✅ 已修（单 sink + 锁） |
| P2 | manifest `created_at`/`date_window` 缺失时静默默认 | 截断 manifest 变成“刚创建、可复现”的假记录 | ✅ 已修（required + 真值解析 + 目录 fsync） |
| P2 | lifecycle 重复 cull 覆盖原始时间；reactivate 残留 cull/degraded 标记；表名 f-string | 状态自相矛盾 + 标识符注入面 | ✅ 已修 |
| P2 | 组合 risk_parity 回退后仍标 `method=risk_parity` | 持久化权重方法误标 | ✅ 已修 |
| P2 | embeddings 的 base URL 在 import 时冻结；wiki bootstrap 全失败仍报成功 | 配置失效、误导性成功日志 | ✅ 已修 |
| P2 | holdout 数值索引被转成 1970 日期、tz-aware 索引比较 TypeError | 分段静默为空 / 抛错 | ✅ 已修（告警返回空 + 去 tz） |
| P2 | `GroupNeutral`/`Percentile`/`Rank`/`CSZScore` 可选参数在两引擎间不一致 | 通过校验的表达式只在其中一个引擎 `TypeError` | ✅ 已修 + 签名 parity 测试 + 跨引擎数值用例 |
| P2 | 策略参数清洗静默丢弃嵌套/非数值项 | 策略悄悄回退默认值 | ✅ 已修（记录被丢弃的键） |
| P2 | `alpha_pool` DDL 与列迁移在 `pool_io`/`persistence` 各写一份，且只补 2 列 | 旧库缺列 → 整批因子写入回滚 | ✅ 已修（单一列定义 + 差集迁移） |
| P2 | TUI 文本 `open()` 未指定 encoding；`_count_rows` 直接插值标识符 | 非 UTF-8 locale 下错误处理崩溃；潜在 SQL 标识符注入 | ✅ 已修（显式 UTF-8；标识符校验 + 测试） |
| P2 | `[Accepted]` 日志只打印 train IC，而准入实际用 `val_ic` | 运维误判“负 IC 被放行”，难以追溯准入依据 | ✅ 已修（同时打印 val_ic 与 IC + 测试） |
| P3 | `TemplateRenderer` 只挡 `../`，symlink 可逃逸 | 若接入 HTTP 可读任意 `.md` | ✅ 已修（realpath 包含性校验 + 测试） |
| — | `data_contract` `extra="ignore"` | 审计怀疑静默丢字段 | ✅ 复核为无影响（验证器逐列校验，不按行实例化模型） |

**仍未改（均为产品决策或需外部工具链）**：

- 期货 roll 的双边成本模型（当前 roll 归零但未计成本，属成本口径决策）。
- `embeddings.model_tag` 未含 `api_base`（加入会改变目录名并触发全量重嵌，需先定迁移策略）。

此前列出的其余项均已修复：RAG 完整性标记、`futures_super` 筛选窗内计分、`agent_checkpoint` 的 simulated 门控、wiki lint 报告原子写、`TemplateRenderer` 路径收紧（含 symlink）。

## 2026-12-13 运维脚本审计轮（已完成）

覆盖 `scripts/*`：`hermes_auto_runner`、`reset_workspace`、`download_qlib_data`、`download_rq_index_futures`、`cpa_muse_bridge`、`test_muse_robustness`、`query_pool`。

| 严重度 | 缺陷 | 影响 | 状态 |
| --- | --- | --- | --- |
| P0 | `hermes_auto_runner.stop` 对 `state.json` 的 pid 直接 `killpg`，无 cmdline/run_id 校验 | 重启后 PID 复用 → 杀掉无关进程组 | ✅ 已修（归属校验 + 不可读时拒绝 + 5 测试） |
| P1 | `reset_workspace --purge` 不受 `--confirm` 约束，`--purge-after-days 0` 可删新批次 | 文档所称的 dry-run 实际永久删除 | ✅ 已修（confirm 门控 + `>=1` + 4 测试） |
| P1 | `download_rq_index_futures` 原地 `to_parquet`；全量刷新先 `unlink` | 中断后留下截断 parquet 并被当作有效增量缓存 | ✅ 已修（tmp+replace；`replace=True`） |
| P1 | `download_qlib_data` 的 `all + --target-dir` 守卫不可达 | 两个区域解压进同一目录并返回 0（数据混合仍报成功） | ✅ 已修（`main()` 返回 2） |
| P2 | 下载/解压子进程无超时；损坏 manifest 静默清空历史 | 卡死；增量历史丢失 | ✅ 已修（connect/max time + timeout；`.corrupt` 备份） |
| P2 | `query_pool` 相对路径 + 可写连接 | 在错误 CWD 生成空库并报 `no such table` | ✅ 已修（仓库相对 + `mode=ro`） |
| P2 | `cpa_muse_bridge` 流式客户端未关闭；`hermes` 组合刷新吞掉失败 | fd 泄漏；每日组合失败不可见 | ✅ 已修（`async with`；返回码+stderr 记录） |
| P2 | `test_muse_robustness` 提交了凭据字面量并覆盖环境变量 | 仓库卫生 + 覆盖真实 key | ✅ 已修（`setdefault` + 本地占位） |

**额外验证**：本机 `cargo check --locked` 通过、`maturin develop` 安装插件后 `pytest -m native` 9 passed / 7 skipped（skip 均为缺 `rqdatac`/`pdf_repro_agent`），装插件后的全量非 external 套件 3687 passed。

## 2026-12-13 打包流水线修复（已完成）

| 严重度 | 缺陷 | 影响 | 状态 |
| --- | --- | --- | --- |
| P1 | `packaging.yml` test-gate 引用 pre-`src/` 文件（`api.py`/`core/`/`manager.py`）且 `PYTHONPATH=.` | 打包流水线第一步即失败，从未产出安装包 | ✅ 已修（`compileall src/` + `PYTHONPATH=src` + hermetic env） |
| P1 | `aiminer-backend.spec` 分析 `api.py`、hidden imports 来自已不存在的顶层包 | 即使过了 test-gate，PyInstaller 也会失败/漏模块 | ✅ 已修（`src/aiminer/api.py`、`pathex=src`、`collect_submodules('aiminer')`） |
| P2 | `collect_dynamic_libs('polars_plugins')` 会捡到仓库里全部 cargo 产物 | 安装包膨胀、混入无关 `.so` | ✅ 已修（只保留插件扩展） |
| P1 | macOS DMG 由 `bundle_dmg.sh`+Finder 生成，在 runner 上抖动/挂起 | Intel 作业失败，重试步骤挂死 40+ 分钟 | ✅ 已修（`--bundles app` + `hdiutil create`） |

验证：`packaging` run **49125257069 = success**（三平台 backend + 三平台 Tauri），产物 `installers-*` 3 个（1.41–3.13GB）+ 3 个 sidecar；`publish_release=false` 未创建 Release。

## P0：结果正确性与运行稳定性

### P0-1 本地/QLib 后端不得被 robustness 失败降级为模拟结果

涉及文件：

- `agents/eval_agent.py`
- `core/alphaeval/local_eval.py`
- `core/alphaeval/rq_eval.py`
- `core/alphaeval/modeltester.py`

问题：

- `EvalAgent` 对所有 evaluator 无条件调用 `run_robustness_test()`。
- `LocalDataEval` 继承到的 robustness 路径会强行创建 `RiceQuantEval`。
- 主回测成功后，robustness 失败会让真实结果进入异常分支并返回随机模拟指标。

改进：

- 主回测异常与 robustness 异常分开处理。
- 非 RiceQuant 后端没有可用 robustness 时返回 `rre=None`，不得覆盖真实主回测结果。
- 增加 local/qlib 后端“不应模拟化”的回归测试。

落地状态：

- `agents/eval_agent.py` 已保留主回测 metrics/returns/plot_paths，robustness 失败只记录 `robustness_error`。
- `tests/unit/test_agent_workflow_regressions.py` 已覆盖 robustness 失败不模拟化。

### P0-2 多轮迭代必须返回最佳完整因子，而不是最后一轮

涉及文件：

- `app_workflow/state.py`
- `app_workflow/graph.py`
- `agents/eval_agent.py`
- `sub_agent.py`

问题：

- `best_ic`/`best_code_expression` 只用于早停。
- `AlphaResearcher.run()` 仍返回 `final_state` 的最后一轮字段。
- `increment_iteration` 会清掉上一轮输出，最佳因子可能丢失。

改进：

- 在 workflow state 中维护 `best_factor_snapshot`。
- snapshot 包含 hypothesis/code/metrics/returns/plot_paths/strategy 语义字段。
- `AlphaResearcher.run()` 返回最佳快照。
- 增加多轮返回最佳的回归测试。

落地状态：

- `app_workflow/state.py`、`app_workflow/graph.py` 已加入 `best_factor_snapshot` 和 `best_ic_abs`。
- `sub_agent.py` 已优先返回最佳快照而不是最后状态。
- 回归测试已覆盖多轮最佳因子返回。

### P0-3 Web/API 退出必须清理 Swarm 子进程

涉及文件：

- `api.py`
- `start_web.sh`

问题：

- API 只注册 startup，没有 shutdown 清理。
- Swarm worker 是 `daemon=False`，关闭 Web 后可能继续写 DB/log。
- `start_web.sh` 只 kill 直接记录的后端/前端 PID。

改进：

- FastAPI shutdown 时遍历 active run，调用 `_stop_process_tree()`。
- `start_web.sh` 使用进程组清理，避免只杀 uvicorn 父进程。
- 增加 shutdown 清理行为的最小测试或可观测日志。

落地状态：

- `api.py` 已增加 shutdown hook，退出时把 active run 写为 `stopping -> stopped` 并清理进程树。
- `start_web.sh` 已增加 graceful shutdown 宽限。
- `tests/unit/test_api_contract.py` 已覆盖 shutdown 清理。

### P0-4 策略持久化不能跨 run 覆盖历史结果

涉及文件：

- `core/manual_runner.py`
- `core/strategy.py`
- `manager.py`

问题：

- `strategy_id` 不包含 `run_id/source_factor_id/candidate_rank`。
- `strategy_backtests.strategy_id` 是主键，并使用 `INSERT OR REPLACE`。
- 同表达式/配置在新 run 中复用会覆盖旧 run 的策略行。

改进：

- 区分 cache key 与 run-scoped 持久化 ID。
- Swarm 派生策略使用 run-scoped strategy id 或复合唯一键。
- 手工策略回测仍可保持缓存语义，但不得覆盖 Swarm 历史。
- 增加跨 run 策略不覆盖的回归测试。

落地状态：

- `core/manual_runner.py` 已拆分 `strategy_cache_*` 与 run-scoped `strategy_*`。
- `core/strategy.py` 已增加 `cache_key` 列和索引。
- `manager.py` 已规范化 Swarm 策略结果为 run-scoped `strategy_id`。

### P0-5 Compose 默认不得循环运行有限挖掘任务

涉及文件：

- `docker-compose.yml`
- `Dockerfile`
- `README.md`

问题：

- `docker compose up -d` 默认执行有限运行任务。
- 配合 `restart: unless-stopped` 会反复运行并写产物。

改进：

- Compose 默认启动 API 服务。
- 研究 worker/TUI 放入 profile 或使用 `docker compose run --rm`。
- 有限任务不配置 restart。

Agent E 落地状态：

- `api` 是唯一默认 Compose 服务。
- `worker` 放入 `research` profile，默认 `AIMINER_ITERATIONS=5` 且 `restart: "no"`。
- `tui` 放入 `tui` profile，使用交互式 run 启动且 `restart: "no"`。

## P1：核心计算正确性

### P1-1 并行 Agent 必须有全局超时

涉及文件：

- `manager.py`

改进：

- 不依赖 `future.result(timeout=...)`。
- 使用 `as_completed(..., timeout=...)` 或 `wait(..., timeout=...)` 和全局 deadline。
- 超时后取消未完成任务并记录跳过 agent。

落地状态：

- `manager.py` 已加入 `swarm_global_timeout`，并对 pending agent 做 best-effort cancel/terminate。

### P1-2 RiceQuant Rank IC 不应恒为 0

涉及文件：

- `core/alphaeval/rq_eval.py`
- `agents/eval_agent.py`

改进：

- 在 RiceQuant evaluator 中按日期计算 rank correlation。
- 覆盖全 NaN、小截面、单日样本不足情况。
- 增加 rank IC 非零测试。

落地状态：

- `core/alphaeval/rq_eval.py` 已按日期计算横截面 Spearman Rank IC。
- `tests/unit/test_rq_eval_metrics.py` 已覆盖正/负 Rank IC。

### P1-3 策略阶段失败不得丢弃已通过的因子

涉及文件：

- `app_workflow/graph.py`
- `sub_agent.py`
- `manager.py`

改进：

- 策略阶段异常写入 `strategy_failure_reason`。
- 保留 factor 主链结果，不设置顶层 fatal `error`。

落地状态：

- workflow/sub_agent/manager 已把策略阶段失败降级为因子附加信息，保留通过评估的 factor 结果。

### P1-4 策略权重上限与 rebalance 语义修复

涉及文件：

- `core/strategy.py`
- `tests/`

改进：

- `_normalize_positions` 同时满足 gross exposure 与 `max_weight_per_position`。
- `_rebalance_mask` 使用相邻行 period 比较，而不是移动 period 值。
- 增加 daily/weekly/monthly rebalance 和单票权重上限测试。

落地状态：

- `core/strategy.py` 已修复 clip 后二次归一化导致的单票权重超限。
- weekly/monthly rebalance mask 已按相邻 period 变化触发。

### P1-5 backtest cache key 必须包含全部影响结果的参数

涉及文件：

- `core/manual_runner.py`

改进：

- 手工因子 cache key 增加 `market_mode`、`market_profiles`、`local_data_layout`、`run_robustness`。
- 策略 cache key 增加 `market_profiles`、`local_data_layout`。
- 保持旧 job 可读取，但新 job key 不再冲突。

落地状态：

- `core/manual_runner.py` 已补齐 strategy/factor cache key 的数据后端、市场模式、市场 profiles、本地布局、signal multiplier 等影响结果参数。

### P1-6 run manifest 写入必须原子化

涉及文件：

- `api.py`

改进：

- manifest 写入使用临时文件 + `os.replace()`。
- 对同一 run 的 manifest 写入使用锁。
- 避免 listener/waiter/stop/list/get 并发读改写导致 JSON 损坏或状态丢失。

落地状态：

- `api.py` 已使用 per-run 线程锁、`fcntl` 文件锁和临时文件原子替换。
- 并发写 manifest 的回归测试已通过。

## P2：运行一致性与接口契约

### P2-1 统一 runtime path 到 `AiminerSettings`

涉及文件：

- `agents/summary_agent.py`
- `main.py`
- `manager.py`
- `core/wiki.py`
- `core/settings.py`

改进：

- 所有 `data/`、`results/`、`logs/` 产物路径从 settings 派生。
- `SummaryAgent`、`LLMWiki`、`main.setup_logging/save_results` 接收 settings/path 参数。

落地状态：

- `SummaryAgent`、`main.py`、`manager.py`、`core/wiki.py`、`tui.py` 已使用 `AiminerSettings` 派生报告、图表、日志、DB、Wiki 路径。
- `tests/unit/test_runtime_paths.py` 已覆盖 CLI `save_results` 使用 settings 结果目录。

### P2-2 reset runs scope 必须清理真实 Swarm 产物

涉及文件：

- `scripts/reset_workspace.py`
- `tests/`

改进：

- `runs` scope 指向 `results/swarm_runs`。
- 增加 reset 覆盖真实 swarm run 目录的测试。

Agent E 落地状态：

- `scripts/reset_workspace.py` 的 `runs` scope 已改为 `results/swarm_runs`。
- `tests/unit/test_reset_workspace.py` 覆盖真实目录移动，并确认不会误清理仓库根 `swarm_runs`。

### P2-3 API 请求模型应校验枚举并兼容别名

涉及文件：

- `api.py`
- `core/settings.py`

改进：

- `SwarmConfig` / `BacktestRequest` / `StrategyRunRequest` 使用共享枚举或 `Literal`。
- 提供兼容 alias，例如 `multi -> batch/mixed`。
- 无效值在 API 边界返回 400/422，不先创建 run。

落地状态：

- `api.py` 请求模型已统一枚举/alias 校验，无效 swarm payload 会在 422 阶段失败且不创建 run。

### P2-4 stale starting run 自动恢复

涉及文件：

- `api.py`

改进：

- 对没有 pid 的 `starting` manifest 增加超时恢复逻辑。
- 超时后归一化为 `stopped` 或 `failed`，避免永久卡住。

落地状态：

- `api.py` 已把超时 `starting/pending` run 恢复为 `failed` 并记录 `failure_reason`。

### P2-5 分页 envelope 固定返回 `limit`

涉及文件：

- `api.py`
- `frontend/src/types.ts`

改进：

- 所有分页响应固定返回 `items,total,offset,limit,next_offset`。
- API contract 测试覆盖 run/log/results/strategy/wiki 分页。

落地状态：

- `api.py` 分页 envelope 已固定包含 `limit`。
- `tests/unit/test_api_contract.py` 已覆盖主要分页接口。

### P2-6 WebSocket token 连通性

涉及文件：

- `frontend/src/lib/ws.ts`
- `frontend/src/lib/api.ts`

改进：

- WebSocket URL 从当前 token 派生 `?token=...`。
- token 改变时重连。
- 页面显示 socket 状态。

落地状态：

- `frontend/src/lib/ws.ts` 已从 local token 派生 `?token=`，token 变化会重连。
- Run Detail 已显示 socket 状态。

### P2-7 TUI 关键可用性修复

涉及文件：

- `tui.py`

改进：

- 补 `subprocess` import。
- TUI 策略配置统一单一事实源：默认使用表单，只有显式高级 JSON 模式使用 JSON。
- Stop 后保持轮询直到 terminal 状态。
- quit 时等待 stop 或明确不负责停止后端 run。

落地状态：

- `tui.py` 已补 `subprocess` import。
- 策略配置默认使用表单，只有勾选高级 JSON 才读取 JSON。
- Stop 后保留轮询直到 `completed/failed/stopped`，Quit 会先尝试发送 stop。

## P3：增强与维护性

### P3-1 负 IC 支持反向交易

涉及文件：

- `app_workflow/graph.py`
- `sub_agent.py`
- `manager.py`

改进：

- 发现强度使用 `abs(IC)`。
- 记录方向。
- 自动生成 inverted/short-biased 策略候选。

落地状态：

- Eval/workflow/manager 已记录 IC 方向并按 `abs(IC)` 做强度判断。
- `manager.py` 对负 IC 因子写入 `signal_direction=-1`，并通过 `signal_multiplier` 反向策略信号。

### P3-2 策略后去相关

涉及文件：

- `manager.py`

改进：

- factor-level 与 strategy-level 去相关分开记录。
- 最终组合使用 strategy returns 再做一次相关性裁剪。

落地状态：

- `manager.py` 已在策略评估后使用策略收益再做相关性裁剪。

### P3-3 本地 panel 多文件语义明确

涉及文件：

- `core/local_data.py`

改进：

- panel 目录多文件时全部 concat，或报错要求显式布局。
- 增加多文件 panel 测试。

落地状态：

- `core/local_data.py` 已明确 `layout="panel"` 多 shard concat 语义。
- `auto` 会根据是否存在 instrument 列区分 panel vs instrument files。

### P3-4 报告图表链路补齐

涉及文件：

- `agents/eval_agent.py`
- `sub_agent.py`
- `agents/summary_agent.py`

改进：

- SubAgent 返回 `plot_paths`。
- SummaryAgent 对 dict returns 转 `pd.Series` 后生成 equity curve。

落地状态：

- `sub_agent.py` 已返回 `plot_paths`。
- `SummaryAgent` 已将 dict/list/Series returns 统一转为 `pd.Series` 并生成 equity curve。
- `tests/test_summary_agent.py` 已覆盖 dict returns 图表生成。

### P3-5 Web 历史详情与 Wiki 编辑体验

涉及文件：

- `frontend/src/pages/ManualBacktestPage.tsx`
- `frontend/src/pages/StrategyBacktestPage.tsx`
- `frontend/src/pages/WikiPage.tsx`
- `frontend/src/styles.css`

改进：

- 历史项切换时清空旧 detail，避免显示上一条结果。
- Wiki 编辑加 dirty guard。
- 补响应式布局。
- Wiki 支持 GFM 和 `[[wikilink]]` 导航。

落地状态：

- Manual/Strategy 历史详情切换已避免 stale detail。
- Wiki 已支持 dirty guard、GFM、`[[wikilink]]`。
- 移动端响应式布局已补强。

### P3-6 测试、CI、Docker、发布治理

涉及文件：

- `.github/workflows/ci.yml`
- `.github/workflows/packaging.yml`
- `.dockerignore`
- `pytest.ini`
- `tests/`
- `requirements.txt`
- `environment.yml`
- `README.md`
- `instruction.md`

改进：

- 引入 `unit/integration/external/native` markers。
- 默认 CI 跑全部 hermetic unit。
- RiceQuant/native/external 测试拆成独立 job。
- packaging workflow 依赖测试或内置最小测试闸门。
- `.dockerignore` 排除生成数据目录。
- 统一 Python 版本与依赖锁定策略。

Agent E 落地状态：

- `pytest.ini` 启用严格 marker，并声明 `unit`、`integration`、`external`、`native`。
- `tests/conftest.py` 按 `tests/unit` 和 `tests/integration` 自动补 marker。
- RiceQuant 依赖测试使用 `external` marker 和 `pytest.importorskip`，Polars/Rust 原生路径使用 `native` marker。
- CI 默认执行 `pytest tests/unit -m "unit and not external and not native" -q`。
- external/native CI job 仅手动触发，native job 会先构建 `polars_plugins` wheel。
- packaging workflow 增加 `test-gate`，前端和后端打包 job 均依赖该测试闸门。
- `.dockerignore` 排除 generated data/cache/model 目录，避免 Docker build context 膨胀。

## 并行修复分工

- Agent A：评估/Agent workflow 正确性。
- Agent B：策略、cache、持久化正确性。
- Agent C：API runtime、manifest、进程生命周期。
- Agent D：前端/TUI 可用性。
- Agent E：测试、CI、Docker、文档、reset。

## 验收建议

- `pytest -q tests/unit/test_api_contract.py tests/unit/test_manager_strategy_eval.py`
- `pytest -q` 的 hermetic unit 子集
- `cd frontend && npm run build`
- Web 启动后验证：start/stop/delete run、日志实时流、manual/strategy history、wiki edit。
- Docker 验证：`docker compose up` 默认只启动 API，不循环执行有限任务。

## 自改进执行协议

本节用于约束 Codex 后续“自己测试、自己改进”的工作方式。目标不是无限制重写，而是形成可回放、可验证、可停止的工程闭环。

### 固定循环

每一轮只处理一个明确问题，必须按下面顺序执行：

| 步骤 | 动作 | 输出物 | 不允许的做法 |
| --- | --- | --- | --- |
| 1 | 从本文件选择一个未完成或需复核的问题 | 轮次标题、涉及模块、预期行为 | 同时处理多个无关模块 |
| 2 | 阅读相关代码和既有测试 | 问题定位、影响边界 | 先改代码再定位 |
| 3 | 写最小复现或失败测试 | 新测试、现有测试调整、或明确的手工复现脚本 | 只靠人工观察判断修复成功 |
| 4 | 做最小实现修改 | 小范围 patch | 顺手重构无关代码 |
| 5 | 跑目标测试 | 具体命令和结果 | 只说“应该可以” |
| 6 | 跑必要的回归测试 | 按 `verification_matrix.md` 选择层级 | 跳过共享模块回归 |
| 7 | 更新文档 | `regression_log.md` 记录本轮；必要时更新本文件状态 | 修完不记录 |
| 8 | 标注剩余风险 | 外部依赖、手工验证、未覆盖路径 | 把未验证项描述成已完成 |

### 验证层级

后续每轮自改进必须选择至少一个验证层级。共享代码、API 契约、策略计算、运行生命周期改动必须使用多层级验证。

| 层级 | 名称 | 用途 | 典型命令 |
| --- | --- | --- | --- |
| L0 | 静态检查 | 文档、配置、轻量语法检查 | `git diff --check` |
| L1 | Python 编译检查 | 快速发现语法和导入级问题 | `python -m py_compile api.py manager.py main.py tui.py` |
| L2 | 目标单测 | 复现一个具体问题 | `pytest -q tests/unit/test_api_contract.py -k stop` |
| L3 | 模块单测 | 覆盖一个子系统 | `pytest -q tests/unit/test_strategy_correctness.py` |
| L4 | 全量 hermetic unit | 回归核心行为 | `pytest -q tests/unit` |
| L5 | 集成/前端/打包 | 验证跨边界行为 | `pytest -q tests/integration`、`cd frontend && npm run build` |
| L6 | 手工真实环境 | 验证外部服务和 UI 实时行为 | Web/TUI start、stop、delete、日志流、RiceQuant smoke |

### 停止条件

遇到下面情况必须停止并记录，不应继续自行猜测：

| 停止条件 | 原因 | 正确动作 |
| --- | --- | --- |
| 业务语义不明确 | 例如策略评分、负 IC 方向、组合权重取舍存在多种合理实现 | 写出选项和影响，等待决策 |
| 可能破坏历史数据 | 例如删除、迁移、覆盖 DB/schema/manifest | 先写 dry-run、backup、migration plan |
| 外部依赖不可用 | RiceQuant、LLM provider、Qlib 下载失败 | 标记为外部阻塞，保留 hermetic 测试 |
| 测试失败来源不明 | 改动范围外的失败可能是环境或历史脏状态 | 记录命令、错误、隔离假设 |
| 修改范围失控 | 一个问题牵出多个架构层变更 | 拆分新任务，不在同一轮混改 |

### 2026-12-10 本轮落地状态

本轮按用户指令把 LLM 网关切到 pi 的 `opencode-go` + `deepseek-v4.1-flash`，并顺带修掉本机可复现的 114 个 unit 失败与若干真实缺陷：

- `core/llm.py`：opencode 网关必需的 `x-opencode-session` 头、`reasoning_effort` 真正下发（此前被静默丢弃），provider 级 `default_headers` 抽象。
- `core/settings.py`：`OPENCODE_API_KEY` 纳入 key 解析；新增 `_provider_base_url_env()`，`OPENAI_BASE_URL` 不再污染 `opencode-go`/`deepseek` 等 provider。
- `.env`/`.env.example`：默认 `opencode-go` + `deepseek-v4.1-flash` + `high` reasoning，并写明 `OPENCODE_API_KEY`/`OPENCODE_GO_BASE_URL`。
- `tests/conftest.py`：autouse `hermetic_environment` 隔离 ambient `AIMINER_*`/provider key/base URL（80 个参数矩阵失败由此而来）。
- 依赖：`pyarrow` 进入核心依赖（polars `to_pandas()`、pandas parquet），修掉 27 个 cross-engine + 1 个 local-data 失败。
- turnover 口径统一为“从空仓起算交易量”：`rq_eval`、两个 impact model、`strategy`、`futures_exec` 一致，`effective_cost_bps` 不再被首日成本扭曲。
- TUI：`tui.tcss` 进包 + `package-data`，`resolve_tui_css_path()` 三级回退，`aiminer-tui --help` 可用。
- CLI：`--llm-provider`/`--embedding-provider`/`--llm-reasoning-effort` 引用 `SUPPORTED_*` 常量（此前 `opencode-go` 无法从 CLI 选择）。
- 新增 `scripts/smoke_run_lifecycle.py`：真实 uvicorn 的 start→logs→stop→delete 冒烟，已跑通。
- `SwarmConfig` 不再硬编码 `kimi`；前端 swarm 表单不再硬编码网关与绝对路径，留空即沿用服务端 `.env`。
- 新增 `SwarmRunFailed`：所有子 agent 都失败时 run 收尾为 `failed` 并带 `failure_reason`（此前会伪装成 `completed`）。
- 真实浏览器验收：`/runs` 列表、Start Run、Live Logs WebSocket 实时流、run detail 终态徽标、`/wiki`（索引/详情/backlinks/图谱）、`/manual`（真实因子回测 + 曲线图）、`/ops`（reset dry-run 预览）、`/strategy`（模板/参数/因子种子/历史）均已确认。
- 高危修复：`/api/wiki/migrate` 在收到 JSON body 时会忽略 `dry_run` 并**真实写盘**，已改为 `confirm` 门控 + 5 例契约测试。
- 修复集成测试把 strategy 记录写进生产 `results/alpha_miner.db` 的隔离缺陷（已清理脏数据并验证计数不再变化）。
- Run Detail 增加失败横幅与 `Delete Run`（终态），并真实验证“点删除 → 回列表 → API 404”。
- 修复长角色名被改写成“遗传交叉”的错标缺陷（保留标签 / 80 字符截断，交叉因子仍显式标注）。
- 静默降级清零：26 处 `except Exception: pass` 改为带上下文的 `logger.debug`。
- 新增 `tests/unit/test_strategy_delete_scope.py`，锁死 strategy 删除的作用域语义。
- 策略核心 golden sample 建立（7 例，可手算复核），并显式记录策略侧/因子侧成本口径相差 2 倍这一待决策项。
- Run Detail 增加 Restart（真实 `buildRestartPayload` + 真实 API 验证生成新 run）；前端测试增至 16 例。
- 时间戳统一 UTC、pytest-asyncio 弃用告警消除、脚本 `datetime.utcnow()` 清零。
- polars 评估引擎真实链路验证（REAL 指标、无 simulated、跑到 strategy_critic）；仓库跟踪面审计确认无二进制产物入库。

### 优先级队列

当前后续自改进建议按下面顺序推进。已完成项仍保留在上文，下面队列只记录下一阶段需要复核、补测或增强的事项。

| 优先级 | 项目 | 当前风险 | 建议第一步 | 验证入口 |
| --- | --- | --- | --- | --- |
| ✅ 已完成 (2026-12-10) | Swarm run lifecycle 真实环境复核 | 已用真实 uvicorn + 真实子进程验证 start→logs→stop→delete，并确认 stop 后 manifest `stopped`、日志 terminal 事件、DELETE 后 404、无残留进程 | 完成 | `scripts/smoke_run_lifecycle.py`、`regression_log.md` 2026-12-10 条目 |
| ✅ 已完成 (2026-12-10) | Stop run 链路复核（含真实 UI + 并行拓扑） | 修复三处根因：队列状态回写覆盖 `stopping`、`_stop_process_tree` 同步阻塞请求、缺 `stop_requested` 导致被杀 run 被记为 `completed`；真实 3 角色并行 run 验证 `running→stopping→stopped`（Stop 请求 3.4ms，进程树全退） | 完成 | `tests/unit/test_swarm_stop_semantics.py`、浏览器实机、`regression_log.md` 23:30 |
| ✅ 已完成 (2026-12-10) | manager 取消文案 + 日志流一致性 | `_operator_stop_requested()` 读 manifest 感知跨进程停止；停止时输出 cancelled 日志、跳过评估/持久化、`cancel_run` 记账；JSONL 里 worker 的 `completed` 直接记为 `stopped`（真实链路仅剩 started→stopping→stopped） | 完成 | `tests/unit/test_swarm_stop_semantics.py`（8 例）、真实 Stop 日志抽查 |
| ✅ 已完成 (2026-12-10) | executor 选择暴露到 API | `SwarmConfig.swarm_executor`（`process|thread`，含别名与 422 校验）→ 透传 `PortfolioManager`；真实 thread 拓扑 Stop 验证：`ThreadPool` 模式、Stop 3.4ms、`started→stopping→stopped`、无残留进程 | 完成 | `tests/unit/test_api_contract.py`（33 passed）、真实 thread run |
| ✅ 已完成 (2026-12-10) | 前端 executor 下拉框 | `/runs` 表单新增 `Executor`（server default/process/thread），`SWARM_CONFIG_KEYS` 同步以便 Restart 复用；浏览器实测 UI 起 run 后日志为 `PARALLEL mode (ThreadPool)` | 完成 | `npm test`（17 passed）+ 浏览器实机 |
 API 已支持 `swarm_executor`，但 Web 表单没有该选项，thread 模式仍需手写请求 | swarm 表单加 `Executor` select 并加入 `SWARM_CONFIG_KEYS` | `npm test` + Web 手工 smoke | `--swarm-executor thread|process` 只有 CLI 能选，Web/API 固定 process，导致 thread 拓扑无法在线验证 | 给 `SwarmConfig` 加 `swarm_executor` 字段并透传 | `tests/unit/test_api_contract.py` + 真实 thread 拓扑 Stop | 被 Stop 的 run 在子进程日志里仍打印 `Swarm execution completed. 0 orthogonal factors`，与最终 `stopped` 状态矛盾 | 在 `PortfolioManager` 里感知取消并发 cancelled by operator 日志 | 目标单测 + 真实 Stop 日志抽查 | API/worker 层已验证（`stopping` → `stopped`，ended_at 写入，日志 terminal event）；前端 UI 点击链路仍需一次真实浏览器验收 | 在 Web 页面点一次 Stop，核对网络请求与 UI 文案 | `regression_log.md` 2026-12-10 + `frontend-run-control` |
| ✅ 已完成 (2026-12-10) | LLM 网关切到 opencode-go/deepseek | 已完成接入并真实验证（含 `x-opencode-session` 头、reasoning_effort 下发、base URL 不串台）；未覆盖 openrouter/其它网关 | 完成 | `tests/unit/test_llm_provider_wiring.py`、真实单轮 run |
| ✅ 已完成 (2026-12-10) | hermetic 测试与 ambient 配置隔离 | `tests/conftest.py` 已加 autouse 隔离；需要保持新测试不绕过它 | 新增依赖 ambient env 的测试时，显式 `monkeypatch` 而不是读 `os.environ` | `pytest tests/unit`（在 export 了 `AIMINER_*` 的 shell 下） |
| ✅ 已完成 (2026-12-10) | 前端手工验收 | 真实 Firefox 验收：`/runs` 列表、Start Run、Live Logs WebSocket、run detail 终态（`failed`/`stopped` 徽标）、`Restart`、`Delete Run`、`/wiki`、`/manual` 图表、`/ops` reset 预览、`/strategy` 全部通过；Stop 点击链路在修复后随真实验证一并通过 | 完成 | `regression_log.md` 多条记录 |
| 🟡 部分完成 (2026-12-10) | Wiki/Manual 深链按钮验收 | Wiki `Lint` 与 `Migrate Dry Run` 已在浏览器验收（dry-run 用 md5/`find -newermt`/`git status`/`log.md` 四重验证确认零写入）；`/strategy` 历史删除按钮仍未点击（API 层有 4 例测试） | 需要时点一次历史删除并核对 DB 行数 | Web manual smoke |
| ✅ 已完成 (2026-12-10) | 生成物 index.md 取消跟踪 | `data/wiki_vault/index.md` 每次 run 重编译（本次 +20110 行）却被 git 跟踪；已 `git rm --cached`，功能不受影响（`/api/wiki/index` 直接扫盘） | 完成 | `curl /api/wiki/index` + `git status` |
| ✅ 已完成 (2026-12-10) | Executor 与 Parallel 联动 | 未勾选 Parallel 时 Executor 下拉禁用并带 title 说明 | 完成 | `npm run build && npm test` | 页面级已通过，但 lint/migrate 按钮、策略历史删除按钮未在 UI 点击过（API 层已测） | 各点一次并记录 | Web manual smoke | 已在真实 Firefox 里验收 `/runs` 列表、Start Run、Live Logs WebSocket、run detail 终态徽标；Wiki/Manual/Strategy/Ops 页面与“运行中点击 Stop”的 UI 文案仍未验收 | 修好可用 LLM key 后用 `--iterations 30` 长 run 点 Stop；逐页过 Wiki/Manual/Strategy/Ops | `regression_log.md` 2026-12-10 20:00 条目 |
| ✅ 已完成 (2026-12-10) | 失败 run 不再伪装 completed | 新增 `SwarmRunFailed` + `_detect_total_failure()`；真实 401 场景已验证 run 收尾为 `failed` 且 `failure_reason` 可读 | 完成 | `tests/unit/test_manager_strategy_eval.py`、真实 API 复现 |
| ✅ 已完成 (2026-12-10) | Run Detail 删除/重跑入口 | Delete 与 Restart 均已落地：Restart 用 `buildRestartPayload()` 丢弃 `client_run_key`/未知字段后直接 `POST`，真实 API 验证会生成新 run 且配置一致；浏览器点击因 pire-browser 桥接不可用未做 | 仅剩一次 UI 点击验收 | `frontend/tests/api.test.mjs`、真实 API 复现 |
| ✅ 已完成 (2026-12-11) | Monaco 瘦身 | 改用 `editor.api` + 按需 contribution（python/markdown/json），`dist` **15MB → 5.2MB**（去掉了 ts/css/html worker）；`/manual` 与 `/strategy` 编辑器渲染、着色、聚焦均正常，console 无报错 | 完成 | `npm run build` 体积对比 + 浏览器回归 |
| P3 | TS/CSS/HTML 语言服务已移除 | 若将来需要在编辑器里编辑这些语言，需重新按需加载对应 contribution | 按页面动态 import | 目标页面手工验证 | `CodeEditor-*.js` 仍 3.8MB（`ts.worker` 6.7MB + css/html worker 一并打包），但工作站只用 python/json/markdown | 改为 `monaco-editor/esm/vs/editor/editor.api` + 按需 language contribution，随后做一次编辑器视觉回归 | `npm run build` 体积对比 + 手工编辑验证 |
| ✅ 已完成 (2026-12-10) | 失败原因未在详情页展示 | `getRunFailure()` + 失败横幅，仅 `failed` 状态展示，`stopped` 不误报 | 完成 | `frontend/tests/api.test.mjs` |
| ✅ 已完成 (2026-12-10) | 角色名 >20 字符被改写成“遗传交叉” | 结果归属错误（池/日志/报告都可能错标）；已改为保留标签、仅 80 字符截断 | 完成 | `tests/unit/test_backend_safety.py` |
| P1 | `failure_reason` 未在详情页头部展示 | 目前只在 manifest 与日志里，用户需翻日志 | 详情页头部渲染 `failure_reason`（失败态） | `frontend` build + Web manual smoke |
| ✅ 已完成 (2026-12-10) | 策略回测 golden sample | 新增 `tests/unit/test_strategy_golden_sample.py`（7 例）：截面翻转持仓/日收益/双向换手、成本扣减、`min_holding_days` 延迟离场、NaN 保持持仓、`max_positions` 截断归一、两模块成本口径 2× 关系，全部可手算复核 | 完成 | `tests/unit/test_strategy_golden_sample.py` |
| ✅ 已完成 (2026-12-11) | 成本口径统一（非破坏性开关） | 新增 `AIMINER_COST_BASIS`（`round_trip` 默认 / `per_side` ×2）：`per_side` 下因子侧拖累与策略侧一致，默认行为与历史指标不变；golden sample 新增断言 | 完成 | `tests/unit/test_strategy_golden_sample.py` |
| ✅ 已完成 (2026-12-10) | Wiki migrate dry-run 误写 vault | `POST /api/wiki/migrate` 的 `dry_run` 原为 query 参数，JSON body 会被忽略并触发真实写盘；已改为 `dry_run` 默认 + `confirm` 显式确认，前端同步 | 完成 | `tests/unit/test_wiki_migrate_safety.py` |
| ✅ 已完成 (2026-12-10) | 历史池记录角色回填核对 | 只读核对 1895 条池记录：47 条“遗传交叉”全部来自 `agent_crossover`(44)/`agent_crossover_pool`(3)，历史无误标，无需回填 | 完成 | SQL 统计 + agent_id 核对 |
| P1 | 破坏性端点参数一致性审计 | `/api/admin/reset`、`/api/wiki/migrate`、`/api/backtest` 删除类端点混用 query/body，易出现默认值误触发 | 逐个统一为 body 模型 + `confirm` 门控，并加契约测试 | `tests/unit/test_api_contract.py` |
| ✅ 已完成 (2026-12-10) | 静默降级审计 | 26 处 `except Exception: pass` 全部改为 `logger.debug` 并保留降级行为（含补 5 个模块的 loguru 导入） | 完成 | `grep` 计数 0 + 全量测试 + ruff |
| ✅ 已完成 (2026-12-10) | Strategy 历史删除作用域 | 新增 `tests/unit/test_strategy_delete_scope.py`：跨 run 同表达式不误删、404、路径穿越、`_safe_segment` 校验 | 完成 | `tests/unit/test_strategy_delete_scope.py` |
| P1 | 日志级别可配置 | 新加的降级日志都在 DEBUG，生产中默认不可见 | 支持 `AIMINER_LOG_LEVEL` 并按模块暴露 | 手工 run + 日志检查 |
| P1 | Manual factor chart 前端验收 | 文档和前端已有图表改动，但需要确认空 returns、dict returns、长序列渲染都稳定 | 增加或补充前端层的 chart data contract 测试/手工验收 | `frontend` build + Web manual smoke |
| P1 | Wiki lint/migrate 操作闭环 | API 和前端操作存在，但应验证 dirty guard 与迁移 dry-run 不会误写 | 用测试 vault 执行 lint/migrate dry-run | `tests/unit` + 手工 Wiki 页 |
| ✅ 已完成 (2026-12-10) | polars 引擎真实链路验证 | 隔离目录跑 1 轮 `--engine polars`：3 次 polars 因子计算完成，输出 REAL 指标（IC 0.0076/RankIC 0.0155/Sharpe 0.67），无 simulated，链路跑到 strategy_critic 并产图 | 完成 | `regression_log.md` 2026-12-10 23:15 |
| ✅ 已完成 (2026-12-11) | 前端区分操作员停止 | `getRunStatusView()` 新增 `operatorStopped`；列表显示 `stopped by operator`，详情页显示说明条；真实 Stop 链路浏览器验证通过 | 完成 | `frontend/tests/api.test.mjs`（18 passed）+ 浏览器断言 |
| ✅ 已完成 (2026-12-11) | 依赖声明审计 + 文档对齐 | `requirements.txt` 与 pyproject 无漂移；未声明 import 仅 5 个且均为可选/软依赖；`instruction.md`/`PRODUCT_MANUAL.md` 已对齐停止语义、migrate confirm、`swarm_executor`、`AIMINER_LOG_LEVEL`、hermetic 隔离 | 完成 | AST 差集脚本 + `git diff --check` + 全量测试 |
| ✅ 已完成 (2026-12-11) | `start_web.sh` 退出后 uvicorn 变孤儿 | 根因是 `conda run` 不转发 SIGTERM；改为直接解析解释器路径并 `pkill -P` 清理子进程，实测 SIGTERM 后端口关闭、0 残留；顺带真实验收 `--prod`（dist 托管、端口顺延、缺环境降级提示）| 完成 | `bash -n` + 真实启停/端口冲突/降级三组验证 |
| ✅ 已完成 (2026-12-11) | 最小安装可用性 | 屏蔽可选依赖后逐模块 import：修复前 10/20 失败；`scipy` 移入 core（persistence/manager/alphaeval 模块级使用）、`manual_runner` 的 matplotlib 改惰性导入（图表仍正常渲染）、`noise_proc` 的 qlib 导入加保护；新增 2 个回归测试 | 完成 | import 审计脚本 + 图表渲染验证 + 全量测试 |
| ✅ 已完成 (2026-12-11) | Wiki API 重复解析整库 | `_load_wiki_pages` 每次请求解析 20,097 个 md（1.07s）；新增基于 `scandir` 签名的页面/图谱缓存后 **1.07s → 45ms**，`/api/wiki/index` **1.25s → 0.078s**；5 例缓存/失效测试 | 完成 | `tests/unit/test_wiki_cache.py`、真实端点与浏览器计时 |
| ✅ 已完成 (2026-12-11) | `/api/wiki/lint` 复用缓存 + LLMWiki 实例复用 | 实例级 `_scan_vault` 缓存 + 按库签名复用实例：lint `1.53s → 0.125s`，`/api/wiki/index` `0.89s → 0.056s`；7 例缓存测试 | 完成 | `tests/unit/test_wiki_cache.py` |
| ✅ 已完成 (2026-12-11) | 前端首屏优化 | Monaco 分包 + `IntersectionObserver` 按需加载（`/wiki` 不再加载 3.6MB）；历史列表窗口化 + `content-visibility`：`/strategy` DOM **9,001 → 834**、Monaco 实例 2 → 1、`loadEventEnd 555ms → 54ms` | 完成 | CDP 冷缓存实测 + `npm test` |
| ✅ 已完成 (2026-12-11) | 硬编码密钥清理 | `scripts/cpa_muse_bridge.py` 默认值里有一把真实网关密钥（历史提交引入），已移除并改为必须显式配置 + 503 兜底；新增 `tests/unit/test_no_hardcoded_secrets.py` 扫描跟踪文件（负向验证通过） | 完成（**密钥需轮换**） | `tests/unit/test_no_hardcoded_secrets.py` |
| ✅ 历史已清理 (2026-12-11) / ⚠️ 轮换待办 | 密钥轮换与历史清理 | 历史重写（git-filter-repo + reflog expire + gc + 干净 clone 重建 `.git`）已把密钥从**全部可达提交**中抹除：`git grep` 零命中、`--no-local` 克隆不含该对象、`git fsck` 干净、154 个提交 / 11 分支 / 2 tag 全部保留。**密钥仍需去控制台吊销轮换**（历史清理不等于密钥失效） | 待你执行轮换；远端需 `--force-with-lease` 强推 | `git log --all -S` + `git clone --no-local` 扫描 |
| P3 | 编辑器体积 | Monaco 分包仍 3.6MB，编辑器页面必付 | 评估 CodeMirror 6（约 1/10 体积） | 体积对比 + 手工回归 || P2 | CI 缺“最小安装”门禁 | 目前 CI 装全量 requirements，`pip install -e .` 的可用性无自动化保障 | 增加 job：`pip install -e .` + 跑 core import 审计脚本 | `.github/workflows/ci.yml` |
| P2 | CI 缺“干净环境安装”门禁 | 依赖声明正确性目前靠人工审计，CI 直接 `pip install -r requirements.txt`（全量），无法暴露 extras 漂移 | 增加一个 job：`pip install -e .[test,web]` 后跑 `tests/unit` | `.github/workflows/ci.yml` + 本地 dry review |
| ✅ 已完成 (2026-12-11) | 仓库体积回收 | `git gc --prune=now` 回收不可达对象：`.git` **11 GB → 40 MB**（pack 10.88 GiB → 39.6 MiB），克隆 158MB；`git fsck` 干净、152 个提交与本轮 12 个提交全部可达 | 完成 | `du -sh .git` + `git fsck` + 克隆冒烟 |
| P2 | Rust 化边界设计 | 已有 `polars_plugins` 和 Tauri sidecar，但缺少正式迁移边界 | 写 Rust migration RFC，先锁定 Python/Rust 数据协议 | 单独文档，不直接改运行代码 |
| ✅ 已完成 (2026-12-10) | 时间戳与告警收敛 | `pytest.ini` 固定 `asyncio_default_fixture_loop_scope`（弃用告警 1→0）；脚本 `datetime.utcnow()` 清零；`main.py` 报告时间戳改 UTC | 完成 | 全量 pytest 输出 + ruff |
| P2 | CI 与 packaging 长期稳定性 | 当前 CI 策略已改善，但外部/native job 仍依赖环境 | 定期跑 native/external 手工 job，记录失败原因 | `verification_matrix.md` 的 `ci-packaging` |

### 文档联动规则

三个文件的职责必须保持清晰：

| 文件 | 职责 | 更新时机 |
| --- | --- | --- |
| `improvement_plan.md` | 记录问题、优先级、决策、落地状态、下一阶段队列 | 新增改进项、改变优先级、完成或废弃任务 |
| `verification_matrix.md` | 记录模块到测试命令的映射，以及改动触发哪些验证 | 新增模块、测试命令变化、CI 策略变化 |
| `regression_log.md` | 记录每轮执行、测试结果、失败、剩余风险 | 每一轮自改进结束时必须更新 |

### 每轮记录格式

每轮结束时必须在 `regression_log.md` 追加一条记录，至少包含：

| 字段 | 要求 |
| --- | --- |
| 日期/轮次 | 使用本地日期，必要时写时间 |
| 目标 | 一句话说明本轮修什么 |
| 复现 | 写明失败测试、手工步骤或为何只能做文档/静态验证 |
| 修改 | 只列用户需要理解的关键文件和行为 |
| 验证 | 写完整命令和结果 |
| 剩余风险 | 外部依赖、手工未验、性能风险、迁移风险 |
| 下一步 | 如果还有后续，明确下一轮入口 |
