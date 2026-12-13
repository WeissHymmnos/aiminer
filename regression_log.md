# AIMiner Regression Log

本文件记录每轮自改进的复现、修改、验证和剩余风险。它不是 changelog，而是工程回归账本：后续 Codex 必须能根据这里判断哪些行为已经验证过、哪些只是推断、哪些仍需真实环境复核。

## 记录规则

| 规则 | 要求 |
| --- | --- |
| 每轮必记 | 只要做了代码、配置、测试、文档修改，都要追加一条记录 |
| 命令完整 | 验证命令必须可复制执行，不能只写“测试通过” |
| 区分事实和推断 | 真实执行结果写为事实；未跑的测试必须写成未验证 |
| 记录剩余风险 | 外部依赖、手工环境、性能、数据迁移、UI 真实交互都要明确 |
| 不覆盖历史 | 新轮次追加到“执行记录”顶部或底部均可，但不得改写旧记录的事实结果 |

## 记录模板

```md
### YYYY-MM-DD HH:MM - <short title>

| 字段 | 内容 |
| --- | --- |
| 目标 | <本轮要修复或验证的问题> |
| 触发来源 | <用户反馈、测试失败、计划项、review 发现> |
| 涉及模块 | `<module-tag>`，`<files>` |
| 复现方式 | <失败测试、手工步骤、或无法复现的原因> |
| 修改摘要 | <关键行为变化，不写低价值文件清单> |
| 验证命令 | `<command>` |
| 验证结果 | <通过/失败/跳过，附简要输出> |
| 剩余风险 | <未覆盖路径、外部依赖、手工验证事项> |
| 下一步 | <下一轮入口；没有则写“无”> |
```

## 当前基线

| 日期 | 基线 | 结果 | 说明 |
| --- | --- | --- | --- |
| 2026-12-13 | `pytest tests/unit -m "unit and not external and not native"`（未装 polars_plugins） | 3660 passed, 1 skipped | 脚本审计轮后的 hermetic 基线 |
| 2026-12-13 | `pytest tests/unit -m "unit and not external and not native"`（已 `maturin develop`） | 3669 passed, 1 skipped | 同一基线，装上可选 Rust 插件后仍绿（差异仅来自 native 用例不进 unit 选择） |
| 2026-12-13 | `pytest tests -m "not external and not native"`（已 `pip uninstall polars_plugins` 复原环境） | 3690 passed, 7 skipped, 9 deselected | 脚本审计轮最终基线；native 9 passed / 7 skipped 与装插件时**完全一致**（skip 均来自缺 `rqdatac`） |
| 2026-12-13 | `pytest tests -m "not external"`（已装插件） | 3696 passed, 7 skipped | 含 9 个 native 用例；7 个 skip 均为缺 `rqdatac`/`pdf_repro_agent` |
| 2026-12-10 | `pytest tests/unit -m "unit and not external and not native"` | 3515 passed, 1 skipped | opencode-go/deepseek 接入 + hermetic 隔离后的 unit 基线（在带 ambient `AIMINER_*` 的 shell 下同样为绿） |
| 2026-12-10 | `pytest tests -m "not external and not native"` | 3534 passed, 7 skipped, 9 deselected | 含 integration 与根目录测试的基线 |
| 2026-12-10 | `ruff check --no-cache src tests scripts` | All checks passed | 80 列 Google style 基线 |
| 2026-12-10 | `python scripts/smoke_run_lifecycle.py` | SMOKE PASS | 真实 uvicorn start→logs→stop→delete 基线 |
| 2026-12-10 | `cd frontend && npm run build && npm test` | build 通过（Monaco chunk 警告）、13 tests passed | 前端基线 |
| 2026-04-21 | `pytest -q tests/unit` | 102 passed | 结构清理和主功能修复后的 unit 基线 |
| 2026-04-21 | `pytest -q tests/test_summary_agent.py tests/integration/test_manual_strategy_runner.py` | 3 passed | SummaryAgent 图表链路和 manual strategy integration 基线 |
| 2026-04-21 | `pytest -q tests/unit/test_api_contract.py` | 24 passed | API contract、run lifecycle、pagination 基线 |
| 2026-04-21 | `cd frontend && npm run build` | passed with Monaco chunk warning | 前端构建可用，chunk size 是已知非阻塞警告 |
| 2026-04-21 | `python -m py_compile main.py manager.py api.py tui.py core/wiki.py agents/summary_agent.py` | passed | 核心 Python 入口语法基线 |
| 2026-04-21 | `docker compose config --services` | `api` | 默认 Compose 不启动有限研究任务 |
| 2026-04-21 | `docker compose --profile research --profile tui config --services` | `api/tui/worker` | profile 服务可见 |
| 2026-04-21 | `bash -n start_web.sh` | passed | Web 启动脚本语法基线 |

## 待真实环境复核

| 项目 | 当前状态 | 需要的验证 | 风险 |
| --- | --- | --- | --- |
| Web Stop Run（进程层） | ✅ 2026-12-10 已验证 | `scripts/smoke_run_lifecycle.py` 在真实 uvicorn + 真实子进程上跑通 `stopping → stopped`、日志 terminal 事件、DELETE 404 | `SIGKILL` 场景仍无法执行 shutdown hook |
| Web Stop Run（UI 层） | 🟡 未验证 | 需一个仍在运行的 run，在浏览器点 Stop 观察 `Stopping…` → `stopped` | 长 run 才能复现；需可用 LLM key |
| WebSocket 日志流 | ✅ 2026-12-10 已验证 | 浏览器 Live Logs 显示 `Socket: open` 并实时追加子 agent 日志 | 代理/端口/token 变化未覆盖 |
| API shutdown hook | ✅ 2026-12-10 部分验证 | smoke 结束时 uvicorn graceful shutdown 会把活跃 run 收敛为 `stopped` | `SIGKILL` 不可覆盖 |
| Manual Factor 图表 | ✅ 2026-12-10 已验证 | 浏览器跑 `Rank(Delta($close, 5))`：曲线图渲染、961 行 daily_returns、历史条目更新 | 空 returns / 异常 response 的 UI 降级未覆盖 |
| Wiki 页面 | ✅ 2026-12-10 已验证 | `/wiki` 索引分页、页面详情、backlinks、Obsidian Graph 全局/局部视图均渲染 | lint/migrate 未在真实浏览器点过 |
| Strategy 历史删除 | ✅ 2026-12-10 已验证 | `tests/unit/test_strategy_delete_scope.py` 覆盖：同表达式同 cache_key 跨 run 不误删、缺失 id 404、穿越路径被拒、`_safe_segment` 拒绝非法标识符 | 真实 UI 点删除未做（与 API 同一路径） |
| Wiki lint/migrate | ✅ 2026-12-10 验证并修复 | lint 在 20,093 页真实 vault 上返回报告；migrate 的 dry-run 曾会误写（已修为 confirm 门控），并有 5 例契约测试 | 真实 vault 的 `log.md` 留有两行历史 MIGRATE 记录（对应写入已回滚） |

## 执行记录

### 2026-12-14 15:40 - 侧栏 Contributors 仍显示 claude：改为重建仓库（新 repo ID）

| 字段 | 内容 |
| --- | --- |
| 目标 | 让 GitHub 仓库首页侧栏 `Contributors` 不再出现 `claude`（此前 git 历史已重写，但侧栏仍显示 3 位贡献者） |
| 触发来源 | 用户两次反馈“还是有，我刷新了”，要求“用任何方式去掉” |
| 根因 | 经浏览器实测确认：**不是浏览器缓存**。GitHub 服务端 `GET /WeissHymmnos/aiminer/_sidebar`（带 `X-Requested-With: XMLHttpRequest`）返回 `contributorCount: 3`，含 `claude` 与 `vincent-cth`；而 `/graphs/contributors-data` 已是干净的 `["WeissHymmnos"]`。两者是**两套独立的统计存储**：Insights 图表由可达提交重算，首页侧栏是一张按 **repository ID** 维护的行，历史重写/强推/缓存穿透（`?cb=`）/可见性切换都不会使其失效。 |
| 修改摘要 | 由于无法失效该行，改用**新的 repository ID**：① `git bundle create ~/aiminer-before-repo-recreate.bundle --all` 备份；② 新建 `WeissHymmnos/aiminer-transfer` 并以 SSH 推送 `master`（`bbbb7fa`）与 `finaince-312`（`72357e9`）——**提交 SHA 完全不变**；③ 校验新仓库 `/_sidebar` → `contributorCount: 0`；④ 旧仓库重命名为 `aiminer-archive-2026-12-13` 并转为 **private**（数据保留、公开不可见）；⑤ `aiminer-transfer` 重命名为 `aiminer`；⑥ 还原设置：description=null、issues/projects=true、wiki/discussions=false、delete_branch_on_merge=false、secret scanning 与 push protection 开启；⑦ 重新邀请 `vincent-cth`、`zyy00001`（write，pending）；⑧ 本地 `origin` URL 不变（同名），`git fetch` 正常。 |
| 验证命令 | `curl -s -H 'X-Requested-With: XMLHttpRequest' https://github.com/WeissHymmnos/aiminer/_sidebar`<br>`git ls-remote --heads origin`<br>`gh run watch <id> --repo WeissHymmnos/aiminer`<br>浏览器读取侧栏渲染文本 |
| 验证结果 | ① 侧栏 JSON：`contributors: (1, ['WeissHymmnos'])`。② 浏览器渲染：`Contributors 1 (1) WeissHymmnos`，页面上 `claude` 仅剩 `CLAUDE.md` 文件名一处。③ CI：新仓库 push run `49235032766 = success`（3.10/3.11/3.12、minimal-install、frontend、credentials-probe）。④ `git ls-remote`：`master=bbbb7fa`、`finaince-312=72357e9`，与本地一致。 |
| 剩余风险 | ① 旧仓库的 Actions 历史、已关闭 PR #1、仓库创建时间与 star/watch 记录留在 `aiminer-archive-2026-12-13`（private）；如需彻底删除该备份，执行 `gh repo delete WeissHymmnos/aiminer-archive-2026-12-13`。② 两位协作者需重新接受邀请。③ 由于 SHA 未变，现有克隆无需重新 clone，`git fetch` 即可。④ 若仓库启用了依赖图/包链接，需在新仓库重新开启。 |
| 下一步 | 待协作者接受邀请后确认权限；如需完全抹掉备份仓库，确认后删除。 |

### 2026-12-14 01:55 - 从 Contributors 移除 claude + README 删除 Codex/OpenCode 段落

| 字段 | 内容 |
| --- | --- |
| 目标 | ① 让 GitHub Collaborators/Contributors 列表不再出现 `claude`；② 按用户要求从 README 删除“本地 Codex CLI 后端”与“OpenCode Go 网关”两节 |
| 触发来源 | 用户明确要求“去除里面的 claude”，随后指出两段 README 内容需要去除 |
| 涉及模块 | git 历史（3 个 commit 的 message）、`README.md` |
| 复现方式 | 无作者/提交者是 claude；`git log --all --format=%B \| grep -ciE "^co-authored-by:.*claude"` → **3**，均为 `Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>`（GitHub 会把 co-author 计入 Contributors） |
| 修改摘要 | ① 先做全量备份 `git bundle create ~/aiminer-pre-claude-removal.bundle --all`；② 用 `git filter-branch --msg-filter`（只删除匹配该 trailer 的行）重写全部本地 refs；③ 校验：新旧 master **tree 完全一致**（`git diff` 为空）、作者身份统计不变、提交数不变（196），仅 3 个 commit 及其后代 SHA 变化；④ 清理 `refs/original`、`reflog expire --expire=now --all`、`gc --prune=now`；⑤ `--force-with-lease`（显式旧 SHA `master:0bd9745`、`finaince-312:99e0924`）强推 `master → dbfb8a2`、`finaince-312 → 72357e9`；⑥ `README.md` 删除 `### 3. 使用本地 Codex CLI…` 与 `### 4. 使用 OpenCode Go 网关…` 两节（-37 行），剩余小节顺延为 3（TUI）/4（鉴权与停止）。 |
| 验证命令 | `git log --all --format=%B \| grep -icE "^co-authored-by:.*claude"`<br>`gh api repos/WeissHymmnos/aiminer/contributors?per_page=100`<br>`gh run list --limit 5`；`gh run watch <id>`<br>`git diff dbfb8a2~1..e4c39cb --stat` |
| 验证结果 | ① 本地任何 ref 中不再有该 trailer（计数 **0**）。② GitHub Contributors API 现在只返回 **`WeissHymmnos (193)`**——`claude` 已消失。注意 `vincent-cth` 也一并从缓存列表消失：他的 11 个 commit 从未进入默认分支（`git log origin/master --author=vincent` = 0，只存在于未推送的本地 `merge/*`、`wip/*` 分支），之前的 listing 是默认分支历史重算前的旧缓存。③ CI：`master` push run **49142408351 = success**、dispatch run **49142957028 = success（含 `backend-native`）**，HEAD `e4c39cb`；force-push 触发的旧提交 run 49142210545（`dbfb8a2`）同样 success。④ `finaince-312` 的 push run 49142203109 = failure，但该分支自带的 `.github/workflows/ci.yml` 仍是 pre-`src/` 版本（`py_compile api.py manager.py core/strategy.py tui.py`），其 2026-08 的四次 run 也全部 failure，属分支既存问题、非本轮引入。 |
| 剩余风险 | ① 历史重写改变 master 全部后代 SHA（`0bd9745 → dbfb8a2 → e4c39cb`），其他克隆需重新 clone 或 `reset --hard origin/master`；备份 bundle 位于 `~/aiminer-pre-claude-removal.bundle`（40MB）。② GitHub 的 Contributors 统计是缓存值，重算可能需要时间；当前已正确。③ `finaince-312` 分支仍是红色（其 workflow 过期），如需绿需 rebase 到 master 或更新该分支的 workflow。④ 其他文档（`instruction.md`、`PRODUCT_MANUAL.md`）仍描述 codex/opencode-go provider——按用户要求本轮只改 README。 |
| 下一步 | 如需清掉 `finaince-312` 的红色 run：把该分支 rebase 到 master（会带入 post-src CI）或删除该分支；如需彻底移除 codex/opencode-go 文档，再清理其余 md。 |

### 2026-12-13 18:55 - 打包流水线（packaging.yml）修复：src 布局 + macOS DMG

| 字段 | 内容 |
| --- | --- |
| 目标 | 让 `Cross-Platform Packaging` workflow 在当前代码上真正跑通（此前最近三次手动 run 均失败且日志过期） |
| 触发来源 | 修复 github ci 时发现 `packaging.yml` 仍按 pre-`src/` 布局编写 |
| 涉及模块 | `.github/workflows/packaging.yml`、`aiminer-backend.spec` |
| 复现方式 | 手动 dispatch（`publish_release=false`，避免建 Release）后 `gh run view --log-failed`：`test-gate` 的 `py_compile api.py manager.py core/strategy.py tui.py` 报 `No such file or directory: 'api.py'`；修复该步后 `build-tauri (macos-15-intel)` 在 `bundle_dmg.sh` 处报 `Searching for mounted interstitial disk image using /dev/disk2s...` |
| 修改摘要 | ① `test-gate`：`py_compile` 旧根路径 → `python -m compileall -q src/`；单测 `PYTHONPATH=.` → `PYTHONPATH=src`，并补齐与 `ci.yml` 一致的 hermetic 环境变量。② `aiminer-backend.spec`：入口 `api.py` → `src/aiminer/api.py`、`pathex=['src']`，hidden imports 由已不存在的 `agents`/`core`/`schemas`/`app_workflow` 改为 `collect_submodules('aiminer')`；`collect_dynamic_libs` 只保留插件扩展本身（仓库里的 Rust crate 目录会被当作 namespace package，否则会把全部 cargo 产物打进包里）。③ macOS 打包：Tauri 的 `dmg` 依赖 `bundle_dmg.sh`+Finder/AppleScript，在 runner 上既会抖动也会挂起（一次重试步骤卡住 40+ 分钟）→ macOS 只 `--bundles app`，随后用 `hdiutil create -srcfolder <aiminer.app> -format UDZO` 确定性生成 DMG；去掉重试/continue-on-error 逻辑。 |
| 验证命令 | `gh workflow run packaging.yml --ref master -f version='' -f publish_release=false`<br>`gh run view <id> --json jobs`<br>`gh api repos/.../actions/runs/<id>/artifacts`<br>`gh run list --workflow ci.yml` |
| 验证结果 | **run 49125257069 = success**（`publish_release` 按 `should_release=false` 跳过，未创建任何 Release）：`resolve-version`、`test-gate`、`build-frontend` success；`build-backend` 三平台（macos-15-intel / macos-latest / windows）全部 success；`build-tauri` 三平台全部 success。产物真实存在：`installers-x86_64-apple-darwin` 3.13GB、`installers-aarch64-apple-darwin` 3.12GB、`installers-x86_64-pc-windows-msvc` 1.41GB，另有三个 sidecar 与 `frontend-dist`；日志可见 `created: .../aiminer-x86_64-apple-darwin.dmg`（1.8G）。此前一次带 AppleScript 重试的 run `49114380919` 因重试步骤挂起被手动取消。同时 `ci` push run 在 `b0a8932`/`710f18e` 均 success。 |
| 剩余风险 | ① `publish-release` 只按 `should_release` 门控，真正发版（tag）未在本轮验证；首次真实发版前建议先 `publish_release=false` 跑通一次（本轮已做）。② macOS DMG 用 `hdiutil` 生成，没有 Tauri 默认的 `/Applications` 快捷方式布局（功能不受影响）。③ Windows 打包耗时最长（NSIS ~2h 级），失败重试成本高。④ `backend-external` 仍无 `RQ_TOKEN`。 |
| 下一步 | 需要发版时用 `gh workflow run packaging.yml -f version=vX.Y.Z -f publish_release=true` 验证 Release 附件；如需更漂亮的 DMG 布局，可在 hdiutil 镜像里加 `/Applications` 符号链接。 |

### 2026-12-13 18:48 - 修复 GitHub CI：推送积压提交并跑通 push + dispatch 两条触发路径

| 字段 | 内容 |
| --- | --- |
| 目标 | 让远端 `ci` workflow 对当前代码转绿（此前 origin/master 停在 `dcb2d0b`，本地领先 29 个提交） |
| 触发来源 | 用户要求“修复github ci” |
| 涉及模块 | `ci`（`.github/workflows/ci.yml` 未改动）；本轮只推送与验证 |
| 复现方式 | `git fetch` 后 `git rev-list --left-right --count origin/master...master` → `behind=0 ahead=29`；`gh run list` 最新一次成功 run 仍是 2026-12-11 的 `dcb2d0b` |
| 修改摘要 | 无代码改动：先在本地逐条复刻 workflow 步骤确认会绿，再 `git push origin master`（fast-forward `dcb2d0b..aea9dec`），随后 `gh workflow run ci.yml` 验证 dispatch 专属的 `backend-native` |
| 验证命令 | `ruff check --no-cache`（全仓）<br>`OPENAI_API_KEY=mock… AIMINER_DISABLE_CHROMA=1 AIMINER_COST_BPS=5.0 PYTHONPATH=src pytest tests/unit -m "unit and not external and not native" -q`<br>`python -m compileall -q src/`<br>全新 venv：`python -m venv /tmp/ci-min && pip install -e . && python scripts/verify_minimal_install.py`<br>`cd frontend && npx tsc -b && npm test && npm run build`<br>`git push origin master`<br>`gh run watch 49098466617 --exit-status`<br>`gh workflow run ci.yml --ref master` + `gh run watch 49098970791 --exit-status` |
| 验证结果 | 本地：ruff 干净；unit **3672 passed, 1 skipped**；compileall 通过；**全新 venv 仅装 core deps 后 minimal-install 审计 SUCCESS（20 模块）**（补装 `tomli` 后用 pyproject 派生黑名单再跑一次仍 SUCCESS，等同 CI 的 3.11 路径）；前端 `tsc -b` 通过、18 tests passed、build 通过。<br>远端 **push run 49098466617 = success**（`aea9dec`）：`backend-unit (3.10/3.11/3.12)`、`backend-minimal-install`、`frontend`、`credentials-probe` 全 success，`backend-native`/`backend-external` 按设计 skipped。<br>远端 **dispatch run 49098970791 = success**（`aea9dec`）：额外跑通 **`backend-native` success（11m45s，含 `cargo check --locked` → `maturin build --release` → native tests）**；`backend-external` 因未配置 `RQ_TOKEN` 正确 skipped（annotation 明确说明）。 |
| 补充（`pull_request` 路径） | 用一次性分支/PR（#1，空提交）验证 `on: pull_request`：run **49140545640 = success**（`backend-unit` 3.10/3.11/3.12、`backend-minimal-install`、`frontend`、`credentials-probe`；native/external 按设计 skipped）。验证后 PR 关闭、分支与远端 tracking 均已删除，`master` 未受影响（`af3dd6c`，工作区干净）。 |
| 补充（HEAD `8c0da69` 复核） | push run **49100254588 = success**（3.10/3.11/3.12 + minimal-install + frontend + credentials-probe 全 success）；dispatch run **49100796045 = success**，含 **`backend-native` success**，`backend-external` 无 `RQ_TOKEN` 正确 skipped。本条目自身新增的文档提交与该 commit 代码完全相同（仅本行日志），故无需为它再跑一次 dispatch。 |
| 剩余风险 | 另有 `packaging.yml`（仅 `v*` tag 或手动 dispatch 触发的跨平台打包，不属于 push/PR 门禁），其最近三次手动 run 均为 April 的 failure 且日志已过期（410），当前无法从历史判断根因；完整验证需一次 30-60 分钟的三平台 Tauri/PyInstaller 构建，且默认 `publish_release=true` 会产生 Release，故本轮未触发。`backend-external` 仍从未真实执行（无 `RQ_TOKEN`）。 |
| 下一步 | 如需打包流水线：用 `gh workflow run packaging.yml -f publish_release=false -f version=dev-ci-check` 触发并据实时日志修复；配置 `RQ_TOKEN` 后 dispatch 验证 external。 |

### 2026-12-13 16:32 - 运维脚本审计 + Rust 插件本地构建验证

| 字段 | 内容 |
| --- | --- |
| 目标 | 覆盖此前只做过浅层检查的 `scripts/*` 运维脚本，并首次在本机真实编译/安装 Rust Polars 插件后跑全量 native 测试 |
| 触发来源 | 用户要求“全面检查错误，优化改进项目”（续）；此前轮次未深入审计 download/reset/hermes/bridge 等脚本 |
| 涉及模块 | `scripts/{hermes_auto_runner,reset_workspace,download_qlib_data,download_rq_index_futures,cpa_muse_bridge,test_muse_robustness,query_pool}.py`、`polars_plugins`（仅构建验证） |
| 复现方式 | reviewer 只读审计 + 主线程逐条复核；Rust 侧 `cargo check --locked` 与 `maturin develop` 实跑 |
| 修改摘要 | ① **P0 复用 PID 误杀**：`hermes_auto_runner.stop` 直接对 `state.json` 里的 pid 发 `killpg`，重启后 PID 复用会杀掉无关进程组 → 新增 `/proc/<pid>/cmdline` 归属校验（`aiminer.manager`/`manager.py`/run_id/hermes）；不匹配则清空状态；无法读取时拒绝发送信号。② **P1 dry-run 真删**：`reset_workspace --purge` 未受 `--confirm` 约束，且 `--purge-after-days 0` 可删除刚生成的批次 → 仅 `--confirm` 时删除、`<1` 拒绝、帮助文案同步。③ **P1 非原子 parquet**：`download_rq_index_futures` 原地 `to_parquet` + 全量刷新先 `unlink` → 改为 tmp+`os.replace`，`replace=True` 语义替代先删；损坏 manifest 先备份 `.corrupt` 再重置。④ **P1 死守卫**：`download_qlib_data` 的 `all + --target-dir` 检查在 `install_region` 内不可达（`all` 已展开）→ 移到 `main()` 并返回 2；curl/wget/tar 增加连接/总超时。⑤ **P2**：`query_pool` 改为仓库相对路径 + `mode=ro`（不再在 CWD 建空库）；`cpa_muse_bridge` 流式响应改用 `async with AsyncClient` 关闭连接；`hermes` 的每日组合刷新 `check` 退出码并打印 stderr 尾部；`test_muse_robustness` 移除提交的凭据字面量并改用 `setdefault`。 |
| 验证命令 | `cargo check --locked`（polars_plugins）<br>`maturin develop` + `pytest -m native`<br>`PYTHONPATH=src pytest tests -m "not external"`<br>`python scripts/query_pool.py`（从 `/tmp` 运行）<br>`ruff check --no-cache` |
| 验证结果 | ① Rust：`cargo check --locked` **Finished dev profile**；`maturin develop` 构建并安装插件，`import polars_plugins.polars_plugins` 成功（`compile_alpha` 可用）。② 装插件后 `pytest -m native` **9 passed, 7 skipped**（7 个 skip 均为缺少 `rqdatac`/`pdf_repro_agent`，与插件无关），全量非 external **3687 passed, 7 skipped**。③ **P0 修复的双向真机验证**：伪造 `state.json`（`started_at` 设为 1 小时前）+ 新起的无关 `sleep` 进程 → 归属判定 `False`、`_active_pid` 清空 pid、`stop()` 返回 0 且 **sleep 仍存活**（未误杀）；再以 `exec -a "python -m aiminer.manager --run-id hermes_auto_ok"` 起一个 session 进程 → 归属判定 `True`、`stop(force=True)` **真实终止**该进程并清空状态（正路径未被破坏）。④ 脚本修复新增 8 例 PID 测试 + 4 例 reset 测试：`test_hermes_runner_pid.py`（8）覆盖 manager 识别、复用 PID 拒绝、无证据时判定未知并拒绝发信号、自定义命令头匹配、/proc 启动时间读取；`test_reset_workspace.py`（+4）覆盖 dry-run 不删、confirm 删除、`older_than_days=0` 拒绝、逗号 scope。⑤ 真实执行：从 `/tmp` 跑 `query_pool.py` 正常读取 1896 行且**未**在 CWD 建库；`download_qlib_data.main(["all","--target-dir",…])` 返回 **2** 且不建目录；`import scripts.cpa_muse_bridge` / `test_muse_robustness` 通过。 |
| 剩余风险 | ① `hermes` 的归属校验依赖 `/proc`（Linux）；非 Linux 上 `_pid_alive` 本就不可用。② `download_*` 的成功路径需要 RQ 凭据/网络，未在本机实跑（仅静态 + 单元级验证）。③ `cpa_muse_bridge` 仍是本机无鉴权中继（默认绑 127.0.0.1），若改 `HOST=0.0.0.0` 会成为局域网配额代理——已在剩余风险记录。④ `test_muse_robustness` 需要本地 bridge 才能实跑。 |
| 下一步 | 需要时在有 RQ 凭据/网络的机器上跑一次 `download_rq_index_futures --run-suite`；评估给 `scripts/` 加 lint 规则禁止原地 `to_parquet`/`write_text`。 |

### 2026-12-13 04:05 - 第二轮缺陷复查（wiki/RAG/agents/futures）+ 12 组修复

| 字段 | 内容 |
| --- | --- |
| 目标 | 覆盖上一轮未审计的模块（wiki/RAG/settings/portfolio/agents/futures/orthogonalization），修掉会污染研究结论或丢数据的缺陷 |
| 触发来源 | 用户要求“全面检查错误，优化改进项目”（续） |
| 涉及模块 | `core/{wiki,rag,embeddings,settings,portfolio,logging_setup,manifest,lifecycle,qlib_child,alphaeval/holdout,alphaeval/polars_engine`、`futures_panel,futures_super,orthogonalization,agent_result,evaluator_factory,manual_runner}.py`、`agents/summary_agent.py`、`pool_io.py`、`scheduler.py`、`core/constants.py`、`main.py` |
| 复现方式 | 3 个 reviewer 子代理只读审计（第三路补 holdout/expr_validator/qlib_child/manifest/lifecycle 等剩余模块）；主线程逐条回源码复核。误报/需产品决策项（安全默认、roll 成本模型）不盲改，记入剩余风险 |
| 修改摘要 | ① **角色标签被改写**：`pool_io` 与 `hybrid_knowledge` 仍按“长度>20”把任意长角色名改写成“遗传交叉”，导致池内/ wiki 标签错标；抽出 `core.constants.normalize_role_label` 作为唯一实现（scheduler/agent_result 原两处也改为委托）。② **最佳因子串号**：`agent_result.factor_result_view` 用 `or` 链取 returns/plot_paths，最佳快照为空时会取到**最后一轮**的序列，去相关/负 IC 反向/图表全部错位；改为按“键是否存在”取值，且策略产物只在同一 iteration 时才附加。③ **NaN 权重**：`portfolio.calculate_inverse_volatility_weights` 对零波动因子产生 inf→NaN 全部权重（并写成非法 JSON）；改为 eps+等权回退，NaN 分散度比率也修正。④ **SQLite 写入 numpy 标量变 BLOB**：`persist_alpha_pool_rows` 的 dict returns 分支绕过序列化，且 `np.float32` 被 sqlite3 按 buffer 协议写成 4 字节 BLOB（IC 不可读）；统一 `_as_float/_as_int/_json_default`。⑤ **备份被清空**：`load_alpha_pool_rows` 读取失败返回 `[]`，随后把 150MB 的 `alpha_pool.json` 覆盖成 `[]`；改为 strict 读取，失败则跳过备份。⑥ **job 文件非原子**：`manual_runner` 的 job/strategy/cache 写盘改 tmp+fsync+`os.replace`。⑦ **OOS IC 永远 0.0000**：`summary_agent` 从 `backtest_metrics` 取 OOS（真正的 OOS 在 `holdout_metrics`，且 `None` 时 `:.4f` 会抛错）；`main.py` 传入 holdout，报告用 `n/a` 渲染缺失值。⑧ **显式 0 被默认值覆盖**：`impact_gamma=0.0`/`portfolio_value=0` 被 `or` 覆盖成 0.1/1e7；改 None 判定。⑨ **market 选择器无效**：`manual_runner` 的 `market` 只进 job_id 从未传给 evaluator；现经 `EvaluationConfig.market` 贯通三种后端。⑩ **配置环境变量**：`USE_GPU`（.env.example 有文档）与 `AIMINER_MARKET_MODE` 从未被读取；显式 `disable_early_stop=False` 被环境变量覆盖；仓库内置数据探测改为相对项目根锚定（任意 CWD 可发现）。⑪ **wiki 数据完整性**：页面/index/migrate 写盘改原子；backlink 的读-改-写加 vault 级文件锁并锁内重读（并行 worker 会互删 backlink/覆盖正文）；`_invalidate_vault_cache` 原本无调用点，写后必失效；不可解码页面改 `errors=replace` 并告警。⑫ **期货面板前视/幸存者偏差**：全样本中位成交量筛选改为 point-in-time 滚动筛选（缓存仍可复用，因掩码只依赖过去）；缓存文件名加入源路径摘要，`--data-path` 换书不再命中旧缓存。⑬ **RAG 存储路径分叉**：默认 `data/chroma_db` 是 CWD 相对，与 readiness 探针的 `SETTINGS.data_path/chroma_db` 不一致；改为从 settings 派生。`USE_LOCAL_EMBEDDING=1/yes/on` 现在被识别；**知识库完整性标记**：分批写库失败会留下 `count()>0` 的半成品，原逻辑永远短路、语料被永久截断；现在完整构建后写 `.knowledge_base.json`（expected/docs_dir），下次启动 `count < expected` 即重建，缺失标记的旧库按当前数量“收养”不触发重嵌。⑭ **杂项**：`orthogonalization` 对 `date` 命名层也做逐日相关（原会退化成混合相关）并显式记录降级；`futures_super` 静默丢弃表达式改为告警 |⑮ **holdout 边界/校验**：`_inside` 用 `<= end` 而分段是 `[start,end)`，默认 OOS=窗口末日时 OOS 段为空（`oos_ic=None`）→ 改严格 `start < ts < end`；单边显式切分日期可产生倒序/重叠段且无报错 → 加 `start<valid<oos<=end` 校验；tz-aware 索引与 naive 切分日期比较会 TypeError → 去 tz；数值索引曾被 `pd.to_datetime` 变成 1970 日期导致分段静默为空 → 改为告警并返回空。⑯ **qlib 子进程丢失 provenance**：`ok = ic is not None` 恒真（`ic` 预初始化为 0.0），且 payload 不带 `is_simulated`，模拟结果会以“成功且真实”跨进程返回；改为 `ok = ic is not None and rows>0`、模拟结果 `ok=False/error=simulated_metrics`，metrics 增加 `is_simulated`。⑰ **日志重复 sink**：`configure_logging(stderr=True)` 以 `(stderr, level)` 为键，换 level 会再加一个 sink（每行打印两次）且检查-添加无锁；改为单一 stderr sink + 锁 + 换 level 时原地替换。⑱ **manifest 可复现性**：`created_at`/`date_window` 缺失时静默用加载时间/空窗口，截断的 manifest 会变成“刚创建、可复现”的假记录 → 加入 required；`bool("false")==True` → 真值解析；`os.replace` 后补父目录 fsync。⑲ **lifecycle 状态一致性**：重复 cull 覆盖原始 `culled_at`/`cull_reason`；reactivate 后仍保留 `culled_at`/`degraded_at`（自相矛盾）→ 保留首次 cull 信息、reactivate 清空标记；`table_name` 以 f-string 拼进 SQL → 校验标识符。⑳ **组合方法误标**：risk_parity 失败回退 inverse-vol 但仍返回 `method="risk_parity"` → 返回实际方法。㉗ **模板路径符号链接逃逸**：`TemplateRenderer.render` 用 `basename` 挡 `../`，但目录内的 symlink 仍可指向目录外 → 增加 `realpath` 包含性校验 + 测试（平台不支持 symlink 时跳过）。同时复核 `data_contract` 的 `extra="ignore"`：验证器逐列校验、从不按行实例化 contract 模型，该配置对 DataFrame 校验无运行时影响，故不改为 `forbid`（避免拒绝合法附加列）。仓库卫生：`git gc --prune=now` 回收悬空对象，`.git` 40MB、`git fsck` 干净。㉖ **准入日志误导**：准入用 `holdout.val_ic`，但 `[Accepted]` 只打印 `perf_metric`（train IC），实测出现 `Accepted (IC: -0.0014)` 这种看似“负 IC 被放行”的日志 → 改为同时打印决策指标与 train IC（`val_ic=…, IC=…`），并加用例锁定。㉕ **编码/标识符加固（本轮终检）**：`tui.py` 三处文本 `open()` 未指定 encoding（非 UTF-8 locale 下写中文 traceback 会 `UnicodeEncodeError`，把已处理的错误变成未处理）→ 显式 `encoding="utf-8"`/`errors="replace"`；`routers/common._count_rows` 把 `table`/`column` 直接拼进 SQL（当前仅传字面量）→ 加标识符校验 + 测试。复核：`except: pass`/裸 `except`/`datetime.utcnow()` 均为 0，其余 f-string SQL 的表名/列名全部来自常量或已校验。㉔ **alpha_pool schema 三处漂移**：`pool_io` 与 `persistence.init_portfolio_db` 各维护一份 DDL + 手写 ALTER 列表（只补 `dsr`/`n_trials`），旧库缺列时 INSERT 抛 `OperationalError` 整批回滚；改为 `pool_io._ALPHA_POOL_COLUMNS` 单一来源 + `PRAGMA table_info` 差集迁移（29 列全覆盖），`init_portfolio_db` 直接复用；真实库只读核对：1896 行 / 29 列 / 缺失 0 / 多余 0。第三种副本（`routers/common` 的 `_ALPHA_POOL_TABLE_SQL` + 仅 7 列的 ALTER 表）也改为委托同一迁移，读路径同样获得 29 列补齐与索引。**去重时发现并修掉一个自引入回归**：索引创建原先夹在 `init_portfolio_db` 的 DDL 与 ALTER 之间被一并删除，导致全新库缺少 `idx_alpha_timestamp`/`idx_alpha_run_id`（实测新库只剩自增主键索引）；现把两条索引放到迁移之后（旧表可能尚无 `run_id`/`timestamp`），并加用例断言索引存在且 `EXPLAIN QUERY PLAN` 命中 `idx_alpha_run_id`。㉒ **算子签名跨引擎不一致**（第三路审计）：`GroupNeutral($close,'sector')` 与 `Percentile($close,80)` 通过校验但在 polars 侧 `TypeError`（`Rank`/`CSZScore` 反向亦然）→ 两侧补齐被忽略的可选参数（并同步 dry-run mock），新增 `test_operator_parity.py` 用 AST 对比两侧签名、并把 4 条可选参数表达式加入跨引擎数值一致性矩阵（两引擎逐值一致）。㉓ **schema 静默丢弃**：策略参数清洗会无声丢弃嵌套/非数值项（如 `thresholds={'top_n': {'value': 20}}` → `{}`，策略回退默认值且无痕迹）→ 记录被丢弃的键（`logger.debug`）。㉑ **配置/日志诚实性**：embeddings 的 `OPENAI_BASE_URL` 在 import 时冻结（`.env` 后加载则失效）→ 调用时解析；wiki bootstrap 三页全失败仍打印成功 → 按实际创建数记录。| 验证命令 | `PYTHONPATH=src pytest tests -m "not external and not native" -q`<br>`PYTHONPATH=src pytest -m native -q`<br>`ruff check --no-cache`<br>`python scripts/verify_ci_matrix.py`<br>`cd frontend && npm run build && npm test` |
| 验证结果 | 真实端到端复核（两条路径，结果目录均为临时目录）：<br>① 单 agent：`AIMINER_RESULTS_DIR=/tmp/aiminer-e2e-r3 AIMINER_DISABLE_CHROMA=1 python -m aiminer.main --iterations 1 --data-backend local --market-profile futures --local-data-path data/cache/cn_futures_dominant_1d.parquet --engine polars` → EXIT 0，REAL 指标（IC 0.0052 / RankIC 0.004 / Sharpe -0.185 / turnover 0.2668），`is_simulated=False`，报告与 results.json 落盘（summary LLM 因厂商 key 401 失败但按设计降级写入分析段，未影响主流程）。<br>② manager swarm：同配置加 `--roles 量价反转研究员` → EXIT 0，因子被接受入池（IC 0.0139），2 条策略落库；库内 `typeof(ic)=real`、`typeof(perf_metric)=real`、`typeof(dsr)=real`（验证 numpy→BLOB 修复），`dsr=0.4157` 与按 per-period 公式独立重算**完全一致**（旧年化路径为 0.0），`returns_json` 1941 条，`alpha_pool.json` 113 KB/1941 条（验证备份不清空）。<br>③ 期货组合：`python -m aiminer.futures_strategy --universe contracts --screen-candidates 20 --max-factors 4 --start-date 2020-01-01 --end-date 2024-12-31 --engine polars` → EXIT 0，540 个合约 / 1212 根日线，按 delayed IC 选出 4 个因子；选样窗 404 个交易日后才开始计分（808 根，2021-08-31 起），确认筛选窗不再计入报告 Sharpe；PIT 流动性筛选在真实合约目录上正常产出面板。<br>④ 真实 holdout 复核（本地期货数据，无 LLM）：`RiceQuantEval` 窗口 2020-01-01..2023-01-01（默认切分日 2021-01-01 / 2023-01-01，其中 OOS 恰等于窗口末日）→ 修复后自动切分为 2021-10-19 / 2022-05-26，`train/valid/test` 的 `n_days` = **432 / 146 / 149**（修复前 test 段只剩 ≤1 天），`oos_ic=-0.0075` 为 149 天均值。<br>⑤ 真实 wiki 全库（副本，避免污染仓库）：`_scan_vault` 解析 **20101 页 / 0.5s**，`lint()` 0.05s 完成、原子写出 **3.6MB** 报告（154 errors / 20093 warnings），其后 `_scan_vault` 命中缓存；`migrate_legacy_pages(dry_run=True)` 返回 `dry_run=True` 且抽检页 mtime 全部未变（写保护验证）。<br>**3678 passed, 7 skipped, 9 deselected**（本轮新增 22 例：角色标签、快照串号、NaN 权重、numpy/BLOB、备份不被清空、OOS 报告、零值覆盖、market 贯通、settings 优先级、wiki 原子写/缓存失效/并发 backlink、PIT 筛选、缓存键、RAG 路径、embedding env、date 层相关）。native **9 passed, 7 skipped**；ruff 全仓干净；CI matrix `[SUCCESS]` |
| 剩余风险 | ① ~~`rag.py` 以 `count()>0` 判断“已初始化”~~（已改为标记 + 完整性校验，单测覆盖收养/重建/失败不标记）；② 期货 roll 仍未计双边成本（属成本模型决策）；③ `futures_super` 的报告 Sharpe 仍含筛选窗内样本；④ `expr_validator` 仍接受未知裸名（`Rank(close)`）且不校验算子 arity（`GroupNeutral(x,'sector')` 在 polars 侧会 TypeError）；`data_contract` 为 `extra="ignore"`；`schemas/metrics` 的 dict 清洗会静默丢弃嵌套值；⑤ `embeddings.model_tag` 未纳入 `api_base`，换网关可能复用同维度目录；⑥ wiki lint 报告文件仍非原子写（诊断产物）；⑦ `TemplateRenderer.render` 若被接入 HTTP 存在路径拼接风险（当前不可达） |
| 下一步 | 用真实 Chroma 跑一次“中途失败→重启”验证知识库完整性；决定 roll 成本口径后补测试；TUI 真实终端回归（上一轮遗留） |

### 2026-12-13 03:03 - 全面缺陷复查（3 路只读审计）+ 19 项修复

| 字段 | 内容 |
| --- | --- |
| 目标 | 对后端核心、API/并发、前端/TUI/脚本做一轮“找真错误”的复查，并修掉可复现的正确性/可靠性缺陷 |
| 触发来源 | 用户要求“全面检查错误，优化改进项目” |
| 涉及模块 | `core/alphaeval/*`、`persistence.py`、`selector.py`、`manager.py`、`routers/{common,backtest,strategy,swarm,websocket}.py`、`tui.py`、`frontend/src/*`、`scripts/*`、`.github/workflows/ci.yml` |
| 复现方式 | 3 个 reviewer 子代理只读审计；每条结论都由主线程回到源码逐条复核，误报直接丢弃（例：`selector` 负 IC 方向未作用于 `strategy_daily_returns` 属误报——`signal_multiplier` 已让策略侧一并反向） |
| 修改摘要 | ① **DSR 单位错误**：`persistence` 把年化 Sharpe 直接喂给按 `sqrt(T-1)` 缩放的 PSR，z 被放大 √252、DSR 恒 ≈1；改为先除 √252，trial sharpes 同口径。② **鲁棒性噪声重跑覆盖真图**：噪声 clone 现在写 `.robustness/` 子目录。③ **超时/破池不再伪装成功**：`manager` 在全局超时或进程池破裂且未恢复任何结果时写 `failure_reason`，单个 future 异常进 `agent_errors`。④ **信号杀死不再记成 operator stop**：`_wait_run_process` 负退出码 → `failed` + `worker killed by signal N`。⑤ **Windows 无法启动 API**：`fcntl` 改可选导入 + `_flock` 降级。⑥ **分页退化**：`/api/results` 与 `/api/strategies` 改为 SQL `COUNT(*)` + `LIMIT/OFFSET`。⑦ **crossover 超时**：`CROSSOVER_TIMEOUT_SECONDS` 原本是死变量，现已用 `wait_for(to_thread(...))` 生效并返回 504。⑧ **WebSocket 泄漏/阻塞**：`try/finally` 保证 discard，`active_run_ids()` 移出事件循环。⑨ **日志监听线程单点死亡**：单条日志异常不再杀线程（否则丢终态事件）。⑩ **启动孤儿 worker**：manifest 写入/注册失败时终止子进程并落 `failed`。⑪ **请求边界**：`iterations<=200`、`roles<=32`、`market_profiles<=32`。⑫ **swarm_runs.total_agents 恒为 0**：先算 fan-out 再注册。⑬ **polars WMA/Count 与 pandas 数值不一致**：WMA 改线性加权 rolling mean、Count 恢复 rolling 语义，并把两者加入跨引擎一致性矩阵。⑭ **`AlphaEval` 潜在缺陷**：NaN turnover 被当作真值导致首日 PnL NaN；单因子 diversity 除以 log(1)。⑮ **本地数据布局推断全量读两遍**：改为只读表头/schema。⑯ **market_impact 合成 ADV 静默**：补警告与比例。⑰ **重复实现**：`persistence.write_alpha_pool_json_backup` 委托 `pool_io`，避免列漂移。⑱ **前端**：token 改 blur/Enter 提交（避免逐字符 reset 全查询 + 重连 socket）、Admin reset 后 invalidate、停止按钮按行 pending、去掉作者机器绝对路径默认值、未知状态可删除、Review 双提交防抖、日志 key 加 role/agent。⑲ **未知 `$field` 改为显式报错**：原先 `$pe_ratio` 等会被静默替换成 `$close`，产出“价量因子冒充估值/流动性因子”；dry-run 本就拒绝这些字段，现两条路径一致。⑳ **脚本/CI**：`check_status.sh` 支持 `-m aiminer.manager` + `--require-running`、`start_web.sh` 前端就绪超时不再假成功、`wait -n` 改 PID 轮询（真机验证发现无参 `wait -n` 会等 `xdg-open` 立刻返回，导致脚本走 EXIT trap 把后端一起杀掉；上一版 `wait -n "${PIDS[@]}"` 在 bash<5.1 直接失败同样会误杀）、CI 跑 `npm test`、`verify_ci_matrix.py` lint 范围与 CI 对齐；TUI 列表加 LIMIT、连接改成真正关闭、崩溃日志写到 results 目录 |
| 验证命令 | `PYTHONPATH=src pytest tests -m "not external and not native" -q`<br>`PYTHONPATH=src pytest -m native -q`<br>`ruff check --no-cache`<br>`python scripts/verify_ci_matrix.py`<br>`cd frontend && npm run build && npm test`<br>`bash -n start_web.sh scripts/check_status.sh` |
| 验证结果 | 真实浏览器回归（`./start_web.sh --prod`，内置 dist）：`/runs` 列表渲染且 `Local Data Path` 默认为空（不再带作者机器绝对路径）；token 逐字符输入时 `localStorage['aiminer.apiToken']` 保持 `null`、blur 后才写入（确认不再逐字符 reset 全查询/重连 socket）；`/ops` Preview Plan 出 dry-run 计划（900.1MB DB / 1.9GB reports 明细，无写入）；`/review`（队列空）、`/pool`（`Page 1 · 1896 factors`）、`/runs/:id`（stopped、Restart/Delete、desk trace 只请求一次、日志与分页面板）渲染正常；`curl /api/results?limit=2&offset=1894` → `total=1896, offset=1894, next_offset=1896, items=2`，`limit=50` 两页均 <10ms（改前每次全表解析）；收尾后端口关闭、无残留 uvicorn/manager 进程。<br>⑥ 环境门禁复核：`scripts/verify_minimal_install.py` → **20 个核心模块在仅有 core deps 时全部导入**；`python -m compileall -q src` 通过；**清空全部 `AIMINER_*`/厂商 key 后** unit 套件仍 **3657 passed, 1 skipped**（hermetic 隔离有效）；`cd frontend && npm run build && npm test` → build 通过 + 18 passed；本机未安装 docker，`docker compose config` 门禁需在有 docker 的环境执行（环境限制，非代码缺口）。<br>⑧ **真实 HTTP 全路由冒烟**（`./start_web.sh --prod` + `AIMINER_DISABLE_AUTH=true`，端口 8011）：`/api/health` 200；`/api/results` 分页 `limit=3/total=1896` 与尾部 `offset=1894→items=2` 均 200；`/api/results?run_id=…`（`_count_rows` 同源过滤）200、total=1；`/api/factors/{id}` 200；`/api/strategies?limit=2` 200/total=3560；`/api/swarm/status` 与 `/api/swarm/runs`、run 详情、`/logs` 全 200；`POST /api/wiki/lint` **200**（20102 页 / 154 errors / report 落盘，验证原子报告与缓存）；`GET /api/wiki/page/{slug}` 200（text/markdown）；`/api/wiki/index` 200/total=20102。STOP 后端口关闭、无残留进程。<br>⑦ schema 改动后的真机复核：`smoke_run_lifecycle.py` → **SMOKE PASS**；全新临时 results 目录跑 1 role×1 iteration（local+polars）→ EXIT 0、因子入池、1 条策略；新库 **29 列 / 缺失 0 / 两条索引齐全**，`EXPLAIN QUERY PLAN` 命中 `idx_alpha_timestamp`，`ic/perf_metric/dsr` 均为 `real`、`n_trials` 为 `integer`，`alpha_pool.json` 1 条。<br>**3617 passed, 7 skipped, 9 deselected**；native **9 passed, 7 skipped**；ruff 全仓干净；CI matrix `[SUCCESS]`；前端 build 通过（仅既有 Monaco chunk 警告）、`npm test` **18 passed**；两个 shell 脚本语法通过；真实进程 smoke `PYTHONPATH=src python scripts/smoke_run_lifecycle.py --local-data-path data/cache/cn_futures_dominant_1d.parquet` → **SMOKE PASS**（start→running→logs→stop→stopped→delete→404）。新增回归测试：`test_multiple_testing.py::TestDsrUnits`、`test_api_contract.py`（信号杀死、无 fcntl、SQL 分页、crossover 504、SwarmConfig 边界）、`test_agent_workflow_regressions.py`（鲁棒性图表隔离）、`test_cross_engine_consistency.py`（WMA/Count）、`test_task_state.py`（total_agents）、`test_local_data.py`（布局只读表头）、`test_modeltester_defects.py`（NaN 成本 / log(1)）、`test_rq_eval_metrics.py`（未知字段报错）、`test_api_routers.py`（/ws 连接后 socket 释放）、`test_api_contract.py`（日志监听线程坏记录存活、注册失败终止 worker） |
| 剩余风险 | ① 真实浏览器已覆盖列表/详情/ops/review/pool 与 token 交互；**TUI 交互（手动回测、策略运行、停止）仍未在真实终端点过**；② `wait_for(to_thread(...))` 只能让请求超时返回，线程内工作仍会跑完（manual backtest/crossover 的协作式取消未做）；③ 未认证默认仍是 fail-open（本轮未改安全默认；仅记录）；④ ~~`rq_eval` 未知 `$field` 回落 `$close`~~（本轮已改为显式报错；手工表达式需与 dry-run 白名单一致）；⑤ `swarm_runs` 表仍无读者，`detect_stale_runs` 仍未被调用；⑥ 既有 `results/` 里被噪声覆盖的旧图表无法恢复，需要重跑生成 |
| 下一步 | 真实终端回归 TUI（手动回测/策略运行/停止）；给 manual backtest 加协作式 deadline；为 `swarm_runs` 接上 `detect_stale_runs` 或删除该表 |

### 2026-12-11 15:35 - CI 全绿（push + 手动 dispatch，含 native）

| 字段 | 内容 |
| --- | --- |
| 目标 | 确认远端 CI 在两条触发路径上都真实通过，而不是只在本地推断 |
| 触发来源 | 用户要求"把 github ci 跑通" |
| 涉及模块 | `ci`（本轮只加测试与依赖声明，工作流仅调整 external 的门控） |
| 复现方式 | `gh run view <id> --json jobs -q '.jobs[] \| "\(.name): \(.conclusion)"'` |
| 修改摘要 | 提交 `cc1f448`（数值一致性测试去凭据 + 插件检测）后，push 与 `gh workflow run ci.yml` 各触发一次 |
| 验证命令 | `gh run list --limit 2 --json databaseId,event,status,conclusion`<br>`gh run view 48760409958 --json jobs`（push）<br>`gh run view 48761476347 --json jobs`（dispatch） |
| 验证结果 | push run **48760409958 = success**：`backend-unit (3.10/3.11/3.12)`、`backend-minimal-install`、`frontend`、`credentials-probe` 全绿，`backend-native`/`backend-external` 按设计 skipped。dispatch run **48761476347 = success**：额外跑通 **`backend-native: success`**（`cargo check --locked` → `maturin build` → 17 个 native 测试），`backend-external` 因未配置 `RQ_TOKEN` 正确 **skipped**（不再红） |
| 剩余风险 | `backend-external` 仍从未在真实环境中执行过（需 RiceQuant 凭据）；CI unit job 装整份 `requirements.txt` 偏慢 |
| 下一步 | 可选：配置 `RQ_TOKEN` 后 dispatch 验证 external；精简 unit job 依赖集 |

### 2026-12-11 15:20 - native job 转绿：数值一致性测试不再依赖 RiceQuant 凭据

| 字段 | 内容 |
| --- | --- |
| 目标 | 让 `backend-native`（dispatch 手动触发）真实跑通 |
| 触发来源 | dispatch run 48745893331：`backend-native` failure，日志尾部 `5 failed, 12 passed` —— 全部是 `ValueError: RiceQuant Auth Failed: No valid credentials found or accepted.` |
| 涉及模块 | `tests/test_numerical_consistency.py`，`ci`（工作流未改） |
| 复现方式 | `gh api .../jobs/149849283616/logs` → `FAILED tests/test_numerical_consistency.py::TestNumericalConsistency::{test_basic_ops,test_cross_sectional_ops,test_custom_ops,test_nested_ops,test_rolling_ops}`，`rq_eval.py:118`。本地复现：`pip install rqdatac` 后 `pytest -m native` 同样 5 个失败 |
| 修改摘要 | ① 该测试把 `raw_data` 直接注入，从不拉取行情，却仍在 `RiceQuantEval.__init__` 里触发 `init_rq_auth()` → 两处构造都加 `skip_auth=True`；② `test_custom_ops` 依赖 Rust 插件（`Ts_Rank`/`Ts_ArgMax`），缺插件时会走另一条路径报出 0.44 的"数值不一致"——改为显式检测 **扩展模块**（`polars_plugins.polars_plugins`）而非包名后 skip，因为仓库里同名的 Rust crate 目录会被当作 namespace package 导入，裸 import 检查永远为真 |
| 验证命令 | 干净 venv（含 `rqdatac`）：<br>无插件 `pytest -m native -q` → 期望 skip<br>装 wheel 后 `pytest -m native -q` → 期望全绿<br>本地 conda 环境：`pytest -m "not external and not native"`、`pytest -m native`、`ruff` |
| 验证结果 | 无插件：**16 passed, 2 skipped**（`test_custom_ops` 正确 skip，不再是假失败）；装 wheel 后：**17 passed, 1 skipped**；本地全量 **3599 passed, 7 skipped**；本地 `-m native` **9 passed, 7 skipped**；ruff 干净 |
| 剩余风险 | ① `backend-native` 仍需 `cargo` 全量编译（首次约 10 分钟，`polars` 依赖重），只在 dispatch 时跑；② 若日后把 `polars_plugins` crate 移出仓库根，`find_spec` 的 namespace 陷阱不复存在，但当前写法对新位置同样有效 |
| 下一步 | 推送后 dispatch 验证 native 绿 |

### 2026-12-11 14:30 - dispatch 不再因缺 secret 变红 + 仓库开启密钥扫描

| 字段 | 内容 |
| --- | --- |
| 目标 | 让 `workflow_dispatch` 手动触发也能绿；并让 GitHub 侧具备密钥泄露防护 |
| 触发来源 | 默认 push/PR 矩阵已绿（48729512135 / 48731688521），但 `backend-external` 的 `if: github.event_name == 'workflow_dispatch'` 在**没有配置任何 secret** 的仓库上被手动触发时必然红；同时 `gh api repos/...` 显示 `secret_scanning` 与 push protection 均为 disabled |
| 涉及模块 | `.github/workflows/ci.yml`，`tests/unit/test_ci_integrity.py`，仓库安全设置 |
| 复现方式 | `gh secret list` → 空；`gh api repos/WeissHymmnos/aiminer --jq .security_and_analysis` → `secret_scanning: disabled`；CI 配置中 `backend-external` 仅按 event 名判断 |
| 修改摘要 | ① 新增 `credentials-probe` job：把 `secrets.RQ_TOKEN` 探成 `has_rq` 输出（job 级 `if` 读不到 `secrets`，只能这样绕过）；② `backend-external` 改为 `needs: credentials-probe` + `if: ... && needs.credentials-probe.outputs.has_rq == 'true'`，缺 secret 时**跳过而非失败**，并打印 `::notice::`；③ 新增守卫测试 `test_credential_gated_jobs_do_not_run_without_secrets`；④ 仓库开启 secret scanning + push protection（免费，公开仓库可用） |
| 验证命令 | `python -c "import yaml; ..."` 解析工作流确认 jobs/if/needs<br>`pytest tests/unit/test_ci_integrity.py -q`<br>**负向验证**：把 `if` 改回只判 event 后重跑该测试，必须失败<br>`scripts/verify_ci_matrix.py`；`ruff`<br>`gh api -X PATCH ... --input` 开启扫描后用 `gh api --jq .security_and_analysis` 复核 |
| 验证结果 | YAML 解析正常（6 个 job，`external if` 含 `needs.credentials-probe.outputs.has_rq == 'true'`）；`test_ci_integrity.py` **7 passed**；负向验证：移除 needs 守卫后该测试立即 FAILED，还原后通过；`verify_ci_matrix.py` SUCCESS；ruff 干净；`security_and_analysis` → `secret_scanning: enabled`、`push_protection: enabled` |
| 剩余风险 | ① 本机被清理的范围仅限 `~/Documents` 下 `.env*`（`finaince/.env.llm` 已脱敏），其他位置的旧副本可能仍存在；② push protection 只在推送时拦截，历史上已泄露的凭据仍需**吊销轮换**；③ `backend-native` 仍需 Rust 工具链，只在 dispatch 时跑 |
| 下一步 | 推送后手动 dispatch 一次，验证 external 被跳过、native 走通 |

### 2026-12-11 14:15 - GitHub Actions 转绿（run 48729512135）

| 字段 | 内容 |
| --- | --- |
| 目标 | 确认修复后在远端真实跑通 CI，而不是只在本地推断 |
| 触发来源 | 用户要求"把 github ci 跑通" |
| 涉及模块 | `ci`（`.github/workflows/ci.yml` 未改动，靠依赖声明与守卫用例修复） |
| 复现方式 | `gh run view 48721908903` → `backend-unit (3.11)`/`(3.12)` failure；修复后 `gh run view 48729512135` |
| 修改摘要 | 本轮无新增工作流改动；提交 `41cb710`（声明 pytest-asyncio + 两条守卫用例）后推送触发 |
| 验证命令 | `gh run list --limit 2`<br>`gh run view 48729512135 --json jobs -q '.jobs[] \| "\(.name): \(.status) \(.conclusion)"'`<br>`gh run view 48729512135 --json conclusion` |
| 验证结果 | run **48729512135 = success**：`backend-unit (3.10)/(3.11)/(3.12)` 全部 success、`backend-minimal-install` success、`frontend` success；`backend-external`/`backend-native` 按设计仅在 `workflow_dispatch` 运行（本次 skipped） |
| 剩余风险 | ① `backend-external` 需要 `RQ_TOKEN` 等 secret、`backend-native` 需 Rust 工具链，未被日常 push 覆盖；② CI 的 unit job 仍装整份 `requirements.txt`（约 4 分钟，含 torch/chromadb），可进一步精简 |
| 下一步 | 可选：用 `workflow_dispatch` 手动验证 native 任务；精简 unit job 安装集 |

### 2026-12-11 14:05 - CI 红灯根因：干净环境缺 pytest-asyncio，collection 直接中止

| 字段 | 内容 |
| --- | --- |
| 目标 | 让 GitHub Actions 的 `backend-unit`（3.10/3.11/3.12 矩阵）跑通 |
| 触发来源 | 强推后的 run 48721908903：`backend-unit (3.11)` 与 `(3.12)` 失败，注解指向 `test_package_layout.py`；3.10 因兄弟任务失败被取消 |
| 涉及模块 | `packaging-deps`，`ci`，`requirements.txt`，`pyproject.toml`，`pytest.ini`，`tests/unit/test_ci_integrity.py` |
| 复现方式 | 日志：`ERROR tests/unit/test_package_layout.py - Failed: 'asyncio' not found in \`markers\` configuration option`，同轮还有 `PytestConfigWarning: Unknown config option: asyncio_default_fixture_loop_scope`。本地复现：`python -m venv /tmp/ci-venv && pip install -e ".[test]"` 后跑 `tests/unit` → **21 个 collection error**，首个即 `No module named 'fastapi'`，随后是 `'asyncio' not found in markers` |
| 修改摘要 | ① `requirements.txt`（CI 实际安装的文件）与 pyproject 的 `test` extra 都加上 `pytest-asyncio>=0.23`——`pytest.ini` 用 `--strict-markers` 且配置了 `asyncio_default_fixture_loop_scope`，插件既注册 `asyncio` 标记又是该选项的实现者；② `test_ci_integrity.py` 增加两条守卫：两条安装路径都必须声明该插件、`pytest --markers` 必须出现 `@pytest.mark.asyncio` |
| 验证命令 | 干净 venv：`python -m venv /tmp/ci-venv && pip install -e ".[test]"` + 迭代补齐 `fastapi/httpx/psutil/langchain*/langgraph/chromadb/cvxpy/...` 后跑 `pytest tests/unit -m "unit and not external and not native" -q`<br>负向验证：`pytest --markers -p no:asyncio \| grep -c asyncio`（应为 0，即守卫会失败）<br>`ruff`；本地 conda 环境全量 `pytest -m "not external and not native"` |
| 验证结果 | 干净 venv：**3579 passed, 2 skipped**（此前同一环境 21 个 collection error）；`Unknown config option` 警告消失；负向验证：禁用插件后 `--markers` 输出中 `asyncio` 命中数为 0，守卫会明确报错；本地 `6 passed`（`test_ci_integrity.py`）；ruff 干净 |
| 剩余风险 | ① 本地用 3.10 验证，CI 还有 3.11/3.12，依赖解析可能不同（已通过 requirements.txt 显式声明降低风险）；② CI 的 `backend-unit` 仍安装整个 `requirements.txt`（含 torch/chromadb，约 4 分钟），是更慢也更易抖的路径，后续可换成精简安装集 |
| 下一步 | 推送后观察 CI；如某个 Python 版本仍失败，按日志继续收敛 |

### 2026-12-11 13:35 - 历史重写：从全部 git 提交中抹除泄露的网关密钥

| 字段 | 内容 |
| --- | --- |
| 目标 | 把硬编码密钥从**提交历史**里彻底抹掉（不只是工作树），并让远端推送的内容也干净 |
| 触发来源 | 上一轮只是把密钥从当前文件移除，`386b0cba3` 及其后续提交里仍能读到；用户明确要求"去掉密钥，再提交" |
| 涉及模块 | 仓库历史（172 个对象引用范围），`docs/notes/llm-switch-oxalpha-cpa-gemini-20260821.md`，`scripts/cpa_muse_bridge.py`，`regression_log.md` |
| 复现方式 | `git log --all --oneline -S "<密钥>"` → 4 个提交命中（386b0cba3、0b250d4、37a2d58 等）；`git cat-file` 扫描任一旧 blob 即可读到完整密钥 |
| 修改摘要 | ① `git clone --mirror` 做完整备份；② 用 `git-filter-repo --replace-text`（两次，第一次替换完整密钥、第二次替换「前 7 位 + 省略号」的前缀形态）重写全部 ref；③ `git reflog expire --expire=now --all` + `git gc --prune=now`；④ 因旧 pack 里仍残留一个不可达 blob 副本，改用 `git clone --mirror --no-local` 生成干净对象库并替换 `.git`（保留 11 个分支 + 2 个 tag）；⑤ 恢复 `origin` 配置 |
| 验证命令 | `git grep -l -e "<密钥前 7 位>" -e "<密钥中段>" $(git rev-list --all)`（应为空）<br>`git clone --no-local . /tmp/x && cd /tmp/x && git log --all -S "<密钥>" \| wc -l`（应为 0）<br>`git fsck --no-progress`；`git rev-list --count master`（154，与重写前一致）<br>`git status --short`；`pytest -m "not external and not native"`；`ruff` |
| 验证结果 | 所有可达提交中**零命中**（前缀与完整密钥都没有）；`--no-local` 克隆里对象不存在、`git log -S` 为 0；`git fsck` 干净；提交数 154 不变、11 个分支 + 2 个 tag 全部保留、本轮 14 个提交均在（新哈希）；工作树 0 变更；`.git` 40MB |
| 剩余风险 | ① **密钥曾公开存在于历史中，仍必须去控制台吊销轮换**（重写历史不等于密钥失效）；② 历史重写改变了 `386b0cba3` 之后所有 commit 的哈希，远端需要 `--force-with-lease` 强推，任何其他人的既有克隆都会分叉；③ 备份镜像在 `/home/wh/aiminer-backup-prekeyfix-*.git`，确认无误后可删除 |
| 下一步 | 强推 `master`；轮换密钥；视需要通知协作方重新克隆 |

### 2026-12-11 03:45 - 清理 pre-src 布局遗留的根目录字节码 + 防回归

| 字段 | 内容 |
| --- | --- |
| 目标 | 清掉仓库根目录 `agents/`、`core/`、`schemas/`、`workflow/` 四个遗留目录，并把它们纳入 ignore |
| 触发来源 | 收尾审计 `git status --ignored` 时发现：这四个目录只含 `__pycache__/*.pyc`（如 `core/frontmatter.pyc`、`workflow/graph.pyc`），对应模块早已迁到 `src/aiminer/`，属重构遗留 |
| 涉及模块 | 仓库卫生，`.gitignore` |
| 复现方式 | `for d in agents core schemas workflow; do find $d -type f; done` → 全部是 `.pyc`；`git check-ignore agents core schemas workflow` 无匹配（只因 `**/__pycache__/` 规则才没被 git 显示），删目录后若有同名源码会被误提交 |
| 修改摘要 | ① `rm -rf agents core schemas workflow`（仅删除编译缓存，无源码）；② `.gitignore` 增加 `/agents/`、`/core/`、`/schemas/`、`/workflow/` 并注释说明是 pre-`src/` 布局遗留，防止今后在这些路径误建文件被提交 |
| 验证命令 | `find` 确认目录内容仅 `.pyc` → 删除 → `ls -d` 确认消失<br>验证 ignore：`mkdir -p agents core schemas workflow && touch agents/x.pyc && git status --short`（应为空）<br>`pytest tests/unit/test_package_layout.py tests/unit/test_ci_integrity.py -q`；全量 `pytest -m "not external and not native"`；`ruff` |
| 验证结果 | 目录删除后无源码受影响；重建这些目录并放文件时 `git status` 保持干净（ignore 生效）；`test_package_layout.py + test_ci_integrity.py` 31 passed；全量 `3596 passed, 7 skipped`；ruff 干净；工作树仅剩 `.gitignore` 一处改动 |
| 剩余风险 | 若将来确实要在仓库根建同名目录（非 `src/` 布局），需要同步调整这些 ignore 规则 |
| 下一步 | 无 |

### 2026-12-11 03:35 - 仓库瘦身：.git 11GB → 40MB（对象打包垃圾回收）

| 字段 | 内容 |
| --- | --- |
| 目标 | 收掉队列里唯一剩下的**非破坏性**维护项：回收 `.git` 里 10.88 GiB 的包文件 |
| 触发来源 | 早前审计发现 `.git` 达 11GB，其中 `size-pack 10.88 GiB`，而跟踪文件只有 ~100MB 量级；当时判断需要重写历史，属破坏性操作而搁置 |
| 涉及模块 | 仓库维护（无源码改动） |
| 复现方式 | `du -sh .git` → 11G；`git count-objects -vH` → `size-pack: 10.88 GiB`；`git rev-list --count HEAD` 仅 152 个提交，明显与体积不匹配（大量不可达对象来自历史重写留下的悬空包） |
| 修改摘要 | 执行 `git gc --prune=now`（修剪不可达对象并重新打包），未改动任何跟踪内容与历史提交 |
| 验证命令 | `git gc --prune=now --quiet` → `du -sh .git` / `git count-objects -vH`<br>`git fsck --no-dangling --no-progress`<br>`git cat-file -e <commit>` 逐个校验 12 个本轮提交 + 基线 `bc8ed97a6`<br>`git clone --no-local . /tmp/...` 克隆冒烟 + 内容抽查<br>`git status --short`、`pytest tests/unit`、`ruff` |
| 验证结果 | `.git` **11 GB → 40 MB**（`size-pack` 10.88 GiB → **39.63 MiB**，松散对象 247 → 0）；`git fsck` 干净（exit 0）；历史深度仍 152 个提交，本轮 12 个提交与基线 `bc8ed97a6` 全部可达；本地克隆体积 **158 MB** 且 `src/aiminer/core/logging_setup.py` 等内容完整；工作树 0 变更；`pytest tests/unit` **3580 passed, 1 skipped**；ruff 干净 |
| 剩余风险 | ① 被回收的是**不可达**对象，若曾期望从悬空提交里找回内容则已不可恢复（这些对象在 gc 前也已不属于任何引用）；② **泄露的网关密钥仍在可达历史**（386b0cba3）中，必须轮换或用 filter-repo 重写历史（需授权） |
| 下一步 | ① 轮换密钥（用户操作）；② 如确需清除历史中的密钥，用 `git filter-repo` + 备份 + 强制推送协调（破坏性，待确认） |

### 2026-12-11 03:20 - 安全：移除提交历史里的硬编码网关密钥 + 密钥扫描门禁

| 字段 | 内容 |
| --- | --- |
| 目标 | 修掉仓库中硬编码的真实 API 密钥，并加自动化门禁防止再犯 |
| 触发来源 | 提交前的密钥扫描发现 `scripts/cpa_muse_bridge.py` 把 `MUSE_UPSTREAM_API_KEY` 的**默认值**写成了一把真实密钥（`sk-...`），来自更早的提交 386b0cba3，不是本轮引入 |
| 涉及模块 | `security`，`scripts/cpa_muse_bridge.py`，`tests/unit/test_no_hardcoded_secrets.py` |
| 复现方式 | `git grep -nE "oc_sk_[A-Za-z0-9]{20,}\|sk-[A-Za-z0-9]{32,}" HEAD` → 命中 `scripts/cpa_muse_bridge.py:29`（密钥字面量已随历史清理移除） |
| 修改摘要 | ① 删除硬编码默认值，改为 `MUSE_UPSTREAM_API_KEY` 或 `OPENCODE_API_KEY`（必须显式配置）；② 新增 `_require_upstream_key()`：未配置时返回 503 而不是向上游发空 Bearer；`_build_upstream_headers()` 在无密钥时拒绝构造请求；③ 新增 `tests/unit/test_no_hardcoded_secrets.py`：扫描全部跟踪文本文件中的 `oc_sk_/sk-/sk-proj-/ghp_/AIza/xox*` 形态，允许占位符，跳过二进制与 lock |
| 验证命令 | `grep` 搜索原密钥前缀（应为 0 命中）<br>`python -m pytest tests/unit/test_no_hardcoded_secrets.py -q`<br>**负向验证**：把一把假密钥写进临时文件并 `git add` 后重跑 → 必须失败<br>全量 `pytest -m "not external and not native"`；`ruff` |
| 验证结果 | 密钥已从工作树移除（`grep` 计数 0）；扫描测试通过；负向验证成功：`git add` 一个含 `oc_sk_...` 的文件后测试立即失败并精确指出 `scripts/_secret_probe.py:2`，移除后恢复通过；全量 `3596 passed, 7 skipped`；ruff 干净 |
| 剩余风险 | **该密钥仍存在于 git 历史（386b0cba3）中**，任何拿到仓库的人都能读到，必须去 OpenCode/网关控制台**吊销并轮换**；历史重写（filter-repo/BFG）属破坏性操作，需你确认后再做 |
| 下一步 | ① **立刻轮换这把密钥**；② 若需要，我可以准备 `git filter-repo` 的历史清理步骤（含备份与推送协调）；③ 可把该扫描并入 CI 的 backend-unit job |

### 2026-12-11 03:05 - 队列清空：成本口径开关、TUI 停止标记、UI 删除链路、CI native 前置检查

| 字段 | 内容 |
| --- | --- |
| 目标 | 把剩余队列一次性清空：P0 成本口径（做成非破坏性开关）、TUI 复用 `stop_requested`、`/strategy` 历史删除的 UI 点击验收、CI native job 前置 `cargo check` |
| 触发来源 | 用户指令「把剩余的都做了，然后优化前端并验证，之后提交」 |
| 涉及模块 | `strategy-core`，`evaluator-rq`，`tui`，`docker-ci-packaging`，`frontend-backtest` |
| 复现方式 | ① 因子侧与策略侧成本口径差 2 倍且无开关；② TUI 停止只显示 `Swarm stopped.`；③ `/strategy` 的 ✕ 删除按钮从未在 UI 点击过（此前页面 9001 节点导致快照超时）；④ CI native job 只有整包构建，没有快速编译检查 |
| 修改摘要 | ① `RiceQuantEval` 新增 `cost_basis` 参数与 `AIMINER_COST_BASIS`（`round_trip` 默认 / `per_side` ×2，非法值告警回退），`_resolve_cost_basis()` 返回 `(basis, multiplier)`，impact model 用 `cost_bps * multiplier` 建；`README`/`.env.example` 说明；② TUI 在 `stop_requested` 时打印 "Swarm stopped by operator (results up to the stop point are kept)"；③ CI `backend-native` job 增加 `cargo check --locked` 快速门禁；④ 前端删除链路改为在 CDP 自动化里点 ✕ 并在 `confirm()` 弹窗上确认 |
| 验证命令 | `PYTHONPATH=src pytest tests/unit/test_strategy_golden_sample.py -q`（新增 cost-basis 用例）<br>`cargo check --locked`（polars_plugins）<br>TUI headless `run_test()`<br>`/strategy`：用 API 造 1 条 disposable 记录（`strategy_cb98ebaf4908`）→ 浏览器点 ✕ → 校验 DB 行数与审计日志<br>全量 `pytest -m "not external and not native"`；`ruff`；`npm run build && npm test` |
| 验证结果 | cost-basis：`per_side` 下 `impact_model.cost_bps=20`（10bps×2），同一翻转拖累 `0.0010`，恰为 `round_trip` 的 2 倍（新增断言）；TUI headless 启动正常；`cargo check --locked` 通过；**UI 删除链路**：DB 行数 `3561 → 3560`（回到基线）、测试行 `strategy_cb98ebaf4908` 消失、审计日志出现 **1 条** `strategy.delete`、其余 3560 条历史未受影响、`/api/strategy/history` 顶部恢复为原有记录；全量 `3595 passed, 7 skipped`；ruff 干净 |
| 剩余风险 | ① `AIMINER_COST_BASIS` 只作用于因子侧（策略侧永远按每边），若将来修改 `StrategyBacktester` 需同步更新文档与 golden sample；② UI 删除依赖浏览器 `confirm()`，在无头自动化里需要显式处理弹窗（本次用 CDP `handle_dialog` 验证） |
| 下一步 | 无（队列已清空）；后续可选：CodeMirror 替代 Monaco、`results/` 归档执行、git 历史瘦身 |

### 2026-12-11 02:40 - 剩余项收尾 + 前端性能优化（Monaco 延迟加载 / 长列表窗口化）

| 字段 | 内容 |
| --- | --- |
| 目标 | 收掉队列剩余项（wiki lint 复用缓存、CI native 前置检查），并按要求优化前端后验证 |
| 触发来源 | 用户指令「把剩余的都做了，然后优化前端并验证，之后提交」 |
| 涉及模块 | `wiki-rag`，`frontend`，`frontend-run-control` |
| 复现方式 | ① `/api/wiki/lint` 每次 1.3~1.6s（每次重建 LLMWiki 并重扫 20k 页）；② `/strategy` 首屏 **9,001 个 DOM 节点**、2 个 Monaco 实例、加载 4.6MB JS（含 3.6MB Monaco），a11y 快照会超时 |
| 修改摘要 | **后端**：① `LLMWiki._scan_vault()` 在实例内记忆化解析结果，`lint()` 改用之；② `routers/wiki.py` 新增 `_wiki_for_requests()` 按 `SETTINGS.wiki_dir + 库签名` 复用实例（真实走了签名即失效，不再每次 `_invalidate_vault_cache()`——这正是首版仍慢 1.3s 的原因）；③ migrate 真实写盘后主动丢弃实例。<br>**前端**：④ 新增 `CodeEditorLazy`：Monaco 走 `React.lazy` 分包，并用 `IntersectionObserver`（自动找可滚动祖先作 root、200px 预加载边距）在**滚入视口或点击时**才加载；⑤ `/strategy` 历史列表窗口化（首屏 40 条 + "Show N more" 按钮）；⑥ `.list-row` 加 `content-visibility: auto` + `contain-intrinsic-size` |
| 验证命令 | `PYTHONPATH=src pytest tests/unit/test_wiki_cache.py tests/unit/test_wiki_migrate_safety.py -q`；全量 `pytest -m "not external and not native" -q`；`ruff`<br>端点计时：`curl -w %{time_total} POST /api/wiki/lint` ×3、`GET /api/wiki/index` ×2<br>浏览器（CDP 隔离上下文=冷缓存）：`/wiki`、`/strategy` 读取 `navigation`/`resource`/DOM 指标；点击占位符验证 Monaco 按需挂载 |
| 验证结果 | **lint**：`1.53s → 0.125s`（12x，进程内），HTTP `1.33s → 0.098s`；`/api/wiki/index` `0.89s → 0.056s`。**前端（冷缓存隔离上下文）**：`/wiki` 仅 5 个 JS 请求、**607KB**，Monaco 分包只有 **1KB（未能加载 3.6MB）**、`monaco` 实例 0、`loadEventEnd 47ms`；`/strategy` DOM **9,001 → 834**（−91%）、Monaco 实例 **2 → 1**（第二个编辑器滚入视口才加载）、`loadEventEnd 54ms`、历史行 75（40 历史 + 35 种子）；点击"Loading editor… (click to load now)"后 Monaco 挂载、`view-lines` 显示策略 JSON，占位符消失。新增 `test_wiki_cache.py` 7 例（含实例复用、实例级扫描缓存）；全量 `3594 passed, 7 skipped`；ruff 干净；前端 `npm test` 18 passed、build 通过 |
| 剩余风险 | ① Monaco 分包仍 3.6MB（编辑器页面必付，已无法再靠拆包降低）；② `content-visibility` 在老浏览器无效（降级为正常渲染）；③ 列表窗口化后搜索引擎式"全量可见"需点"Show more"逐批展开 |
| 下一步 | ① 若需彻底减重，可考虑 CodeMirror 6 替代 Monaco（体积约 1/10）；② 历史列表可接入虚拟滚动（只渲染可见行） |

### 2026-12-11 02:05 - Wiki API 性能优化：页面/图谱解析缓存（20x）

| 字段 | 内容 |
| --- | --- |
| 目标 | 消掉 `/api/wiki/index`、`/api/wiki/graph`、`/api/wiki/page/{slug}` 每次请求都重新解析整库 Markdown 的开销 |
| 触发来源 | 性能审视：`_load_wiki_pages()` 对 20,097 个页面逐个 `read_text` + 解析 frontmatter，被三个只读端点复用；实测单次 1.0s，/wiki 首页一次就要 2~3 次 |
| 涉及模块 | `runtime-api`，`wiki-rag`，`routers/common.py` |
| 复现方式 | `PYTHONPATH=src python -c "timeit _load_wiki_pages()"` → **1069 ms**（20,097 页）；`_build_wiki_graph()` → 1130 ms（51,885 条边）；`curl /api/wiki/index` 首次 **1.25 s** |
| 修改摘要 | ① 新增 `_wiki_vault_signature()`：一次 `os.scandir` 收集 `(name, size, mtime_ns)` 并哈希，成本 ~45ms；② `_load_wiki_pages()` 命中签名时直接返回缓存页字典；③ `_build_wiki_graph()` 缓存构建结果，签名变化时一并失效；④ 全部读写走 `_WIKI_CACHE_LOCK`（API 多线程） |
| 验证命令 | 直接计时 `_load_wiki_pages()` / `_build_wiki_graph()` 冷热对比<br>`pytest -q tests/unit/test_wiki_cache.py`<br>`curl -w %{time_total} /api/wiki/index` ×3、`/api/wiki/graph` ×2<br>浏览器 `performance.getEntriesByType('resource')` 观察 `/wiki` 页面的 API 耗时<br>`pytest -m "not external and not native" -q` |
| 验证结果 | `_load_wiki_pages`：**1069 ms → 45~48 ms**（约 22x）；`_build_wiki_graph` 冷 1130 ms → **热 48 ms**；真实端点：`/api/wiki/index` **1.25 s → 0.078 s**（16x），`/api/wiki/graph` 0.21 s → 0.12 s；浏览器 `/wiki` 页面 `loadEventEnd ≈ 1.0 s`，其中 `graph 386ms / index 405ms / page 10ms`（首次冷启动后同页面再切页仅几十毫秒）；新增缓存测试 5 例（命中复用、改内容失效、加页面失效、图谱随编辑更新、缺库返回空）；全量 `3592 passed, 7 skipped`；ruff 干净 |
| 剩余风险 | ① 缓存返回的是**共享可变字典**，调用方禁止原地修改（当前 4 个调用点均为只读）；② 签名基于 size+mtime_ns，理论上"同大小且时间戳被重置"的编辑不会失效（极端场景）；③ 每次请求仍有 ~45ms 的 `scandir` 开销，若需要可加短 TTL（如 1s）进一步压缩，但会牺牲实时性 |
| 下一步 | ① 如需更快，可对签名加 1~2 秒 TTL 或改用目录事件监听；② 把同样的解析结果复用到 `/api/wiki/lint`（目前 lint 自己再扫一遍 20k 文件） |

### 2026-12-11 01:50 - Rust 原生插件层首次验证：现代工具链编译失败修复

| 字段 | 内容 |
| --- | --- |
| 目标 | 验证此前从未在本轮审计覆盖的 Rust 层（`polars_plugins`），并让 `-m native` 测试真正可跑 |
| 触发来源 | 全流程里 `pytest -m native` 一直只有 skip（未编译插件）；`cargo test` 也从未跑过 |
| 涉及模块 | `rust-polars`，`polars_plugins/Cargo.toml`，`polars_plugins/Cargo.lock` |
| 复现方式 | `cd polars_plugins && cargo test` → `error[E0512]: cannot transmute between types of different sizes` 于 `ethnum-1.5.2/src/error.rs`（rustc 1.99.1）；即现代工具链下**插件根本编译不出来** |
| 修改摘要 | ① `cargo update -p ethnum` 把 `ethnum` 1.5.2 → **1.5.3**（已修复该 transmute 问题），锁文件同步；② 在 `Cargo.toml` 显式声明 `ethnum = "1.5.3"` 并注释说明原因，避免后续 `cargo update` 回退；③ 用 conda env 的 python 重新 `maturin build --release`（此前误用系统 python 3.13 生成 cp313 wheel，conda 是 3.10） |
| 验证命令 | `cd polars_plugins && cargo test --quiet`；`cargo check --quiet`<br>`maturin build --release -i /home/wh/miniconda3/envs/aiminer/bin/python --out dist_plugins`<br>`pip install --force-reinstall --no-deps dist_plugins/polars_plugins-0.1.0-cp310-*.whl`<br>`python -c "import polars_plugins; print(polars_plugins.compile_alpha('Add(\$close, \$open)'))"`（分别在 `/tmp` 与仓库根目录执行，验证无源码目录遮蔽）<br>`PYTHONPATH=src pytest -m native -q -rs`；`pytest tests/unit/test_cross_engine_consistency.py -q` |
| 验证结果 | `cargo test` 通过（crate 无 Rust 单测，0 passed/0 failed）；`cargo check` exit=0；wheel 构建成功（cp310，8.1MB）；安装后 `compile_alpha("Add($close, $open)")` → `Add(pl.col('close'), pl.col('open'))`，且在 `/tmp` 与仓库根目录 import 都指向 site-packages（无 namespace 遮蔽，`__file__` 正常）；**`pytest -m native` 首次真实运行：`9 passed, 7 skipped`**（7 个 skip 全部因 `rqdatac`/`pdf_repro_agent` 外部依赖，与插件无关）；polars 双引擎一致性 `28 passed`；验证后已 `pip uninstall polars-plugins` 还原用户环境（此前并未安装） |
| 剩余风险 | ① 插件仍属可选：未安装时 `native` 测试 skip、polars 引擎走 Python 编译回退（28 个一致性测试在有/无插件两种状态都通过，等价性未受影响）；② `polars 0.48` 依赖树较旧，未来升级 polars 时需重新评估 `pyo3-polars`/`pyo3` 版本兼容；③ 本次仅用 rustc 1.99 验证，未覆盖更老工具链 |
| 下一步 | ① CI 的 `backend-native` job 可加一步 `cargo check`（比整包 maturin build 快，能在 PR 阶段拦住类似工具链断裂）；② 若希望默认带上插件，可把 `maturin develop --release` 写进 `CONTRIBUTING.md` 的 dev setup |

### 2026-12-11 01:35 - 最小安装门禁自维护（黑名单从 pyproject 派生，补上 psutil 漏检）

| 字段 | 内容 |
| --- | --- |
| 目标 | 让"最小安装审计"的拦截名单不再手工维护，并修掉上一版名单的真实漏检（`psutil` 在 `web` extra 里但未拦截，若有核心模块模块级 import 它，门禁会误判为通过） |
| 触发来源 | 复核自己写的门禁时发现 `BLOCKED_ROOTS` 是手写集合，与 pyproject extras 存在漂移（缺 `psutil`） |
| 涉及模块 | `packaging`，`scripts/verify_minimal_install.py`，`tests/unit/test_package_layout.py`，`pyproject.toml` |
| 复现方式 | 旧名单共 21 项但与 extras 不完全对应；构造性验证：在 `scheduler.py` 里临时加 `import psutil` → 旧门禁会漏判（psutil 未被拦截） |
| 修改摘要 | ① 新增 `load_blocked_roots()`：读取 `[project.optional-dependencies]`（排除 `all`/`test`），用 `IMPORT_ALIASES`（`python-dotenv→dotenv`、`sentence-transformers→sentence_transformers`、`textual-plotext→textual_plotext`、`pyqlib→qlib`、`langchain-*→langchain_*`）归一化，并额外拦截 `torch`；无法读取 pyproject 时回退到静态名单（wheel 安装场景）；② 静态测试改为复用脚本的 `_normalize_dependency()` 与 `load_blocked_roots()`，避免在测试里重复实现归一化（首版手写归一化就漏掉了 `pyqlib @ git+…`）；③ `test` extra 增加 `tomli; python_version < "3.11"`（py3.10 CI 解析 pyproject 需要） |
| 验证命令 | `PYTHONPATH=src python scripts/verify_minimal_install.py`<br>**负向验证**：临时在 `scheduler.py` 加 `import psutil` → 再跑脚本 → 恢复<br>`PYTHONPATH=src pytest tests/unit/test_package_layout.py -q`<br>`PYTHONPATH=src pytest tests -m "not external and not native" -q`；`ruff`；`scripts/verify_ci_matrix.py` |
| 验证结果 | 派生名单 21 项（含 `psutil`）；**负向验证成功**：插入 `import psutil` 后脚本 `[FAILURE] 3/20 module(s) failed: aiminer.crossover / aiminer.scheduler / aiminer.manager: blocked optional dependency: psutil`（退出码 1），恢复后 `[SUCCESS] 20 core modules imported cleanly`；`test_package_layout.py` 27 passed；全量 `3587 passed, 7 skipped`；ruff 干净；CI 矩阵 SUCCESS |
| 剩余风险 | ① `load_blocked_roots()` 只覆盖 extras 声明，不覆盖"某包被卸载"的情形；② `IMPORT_ALIASES` 仍需在新 extras 引入"发行名≠导入名"时补充（未命中时会用发行名做导入名，通常直接导致误报失败，属安全失败方向） |
| 下一步 | 可在 CI 的 minimal-install job 里额外跑 `python -c "import aiminer.manager"` 作为最朴素的兜底断言 |

### 2026-12-11 01:20 - 核心模块清单去重（单一来源）

| 字段 | 内容 |
| --- | --- |
| 目标 | 消除"手工维护两份核心模块清单"的隐患：运行时审计（模块名）与静态检查（文件路径）原来各写一份，新增核心模块时容易只改一处 |
| 触发来源 | 上一轮记录的下一步「`CORE_MODULES` 清单与静态测试清单合并为单一来源」 |
| 涉及模块 | `packaging`，`tests/unit/test_package_layout.py` |
| 复现方式 | 上一轮 `test_package_layout.py` 内硬编码 16 个 `src/...` 路径，而 `scripts/verify_minimal_install.py` 硬编码 20 个模块名，两列表内容与顺序均不同（脚本多 `data_contract`/`futures_exec`/`evaluator_factory`/`noise_proc`/`settings` 等） |
| 修改摘要 | 静态测试改为 `from scripts.verify_minimal_install import CORE_MODULES`，并用 `f"src/{name.replace('.', '/')}.py"` 派生文件路径；清单只在脚本里维护一份 |
| 验证命令 | `PYTHONPATH=src pytest tests/unit/test_package_layout.py -q`<br>负向：临时把 `scipy` 从 core deps 删除后再跑该测试<br>`ruff check --no-cache tests/unit/test_package_layout.py` |
| 验证结果 | 26 passed；负向验证仍生效（删除 `scipy` 后立刻报 `undeclared core imports: persistence.py / manager.py → {'scipy'}`），恢复后通过；ruff 干净 |
| 剩余风险 | 静态检查现在只覆盖脚本清单里的文件（此前 16 个里含 `multiple_testing.py`，现由 `alphaeval/__init__` 间接覆盖）；若某核心文件既不在清单、又没被清单内模块导入，则不会被静态检查覆盖 |
| 下一步 | 若需要更全覆盖，可让静态检查自动收集 `src/aiminer/core/**` 下"不被任何可选包阻塞"的模块，而不是白名单 |

### 2026-12-11 01:10 - 最小安装审计脚本化 + CI 门禁（含负向验证）

| 字段 | 内容 |
| --- | --- |
| 目标 | 把上一轮的一次性 import 审计变成可复用的脚本与 CI job，防止依赖分类错误再次回归 |
| 触发来源 | 上一轮计划项「CI 缺最小安装门禁」；上轮的审计是用内联脚本手工跑的，无法阻止未来回归 |
| 涉及模块 | `packaging`，`scripts/verify_minimal_install.py`，`.github/workflows/ci.yml`，`tests/unit/test_package_layout.py`，`verification_matrix.md` |
| 复现方式 | 回归形态：把一个模块级导入的包（如 `scipy`）从 core deps 里移走 —— 此前没有任何自动化检查会失败 |
| 修改摘要 | ① 新增 `scripts/verify_minimal_install.py`：用 `sys.meta_path` 拦截 21 个可选包根，逐个 import 20 个核心模块，支持 `--list`/`--json`，失败时打印具体模块+异常并给出修复提示；② CI 新增 `backend-minimal-install` job：`pip install -e .`（**只装 core 依赖**）后运行该脚本；③ 新增 2 个单测：脚本本身必须通过、以及"人为把 numpy 加入黑名单后脚本必须返回 1"的负向用例；④ `verification_matrix.md` 增加 `packaging-deps` 行 |
| 验证命令 | `PYTHONPATH=src python scripts/verify_minimal_install.py`（含/不含 PYTHONPATH 两种）<br>负向：临时从 `pyproject.toml` 移除 `scipy` → 再跑静态测试<br>`PYTHONPATH=src pytest tests/unit/test_package_layout.py -q`<br>`PYTHONPATH=src pytest tests/unit/test_ci_integrity.py -q`<br>`pip install -e . --dry-run`<br>`PYTHONPATH=src pytest tests -m "not external and not native" -q` |
| 验证结果 | 审计脚本：`[SUCCESS] 20 core modules imported cleanly`（`PYTHONPATH=src` 与直接 `python scripts/...` 两种方式均通过）；**负向验证**：临时删除 core deps 中的 `scipy` 后，静态测试立刻失败并列出 `manager.py / persistence.py / core/alphaeval/multiple_testing.py` 三处违规，恢复后重新通过；`test_package_layout.py` 26 passed（含 2 个新用例）、`test_ci_integrity.py` 4 passed；`pip install -e . --dry-run` 元数据可解析（Would install aiminer-0.1.0）；全量 `3586 passed, 7 skipped`；ruff 干净；CI 矩阵 SUCCESS |
| 剩余风险 | ① 新 job 需要在真实 GitHub runner 上跑一次才算完整验证（本地只能验证脚本与元数据解析）；② `CORE_MODULES` 与静态测试的模块清单是手写枚举，新增核心模块需同步；③ 黑名单里的包名需随 extras 变化维护 |
| 下一步 | ① 观察首次 CI 运行结果；② 把 `CORE_MODULES` 清单与 `tests/unit/test_package_layout.py` 的清单合并为单一来源（例如从 `src/aiminer/__init__.py` 的导出或一个 `core_modules.txt` 读取） |

### 2026-12-11 00:55 - 最小安装可用性修复（scipy 漏声明 / matplotlib 阻塞导入 / qlib 未保护）

| 字段 | 内容 |
| --- | --- |
| 目标 | 用"屏蔽所有可选依赖"的方式验证"只装 core 依赖能否 import 核心模块"，修掉暴露出来的依赖分类错误——这类问题会让新机器上 `pip install -e .` 成功但一 import 就崩 |
| 触发来源 | 上一轮依赖审计只比对了"声明 vs requirements"，没有验证"声明是否覆盖**模块级**导入"；本轮用 `sys.meta_path` 拦截可选包做真实 import 验证 |
| 涉及模块 | `packaging`，`core/alphaeval/noise_proc.py`，`core/manual_runner.py`，`pyproject.toml` |
| 复现方式 | 屏蔽 `langchain/*、chromadb、qlib、rqdatac、textual、cvxpy、fastapi、uvicorn、torch` 后逐个 import 20 个核心模块：修复前 **10 个失败**（`scipy` 缺声明导致 alphaeval/persistence/manager 全线失败；`matplotlib` 让 `manual_runner` 失败） |
| 修改摘要 | ① `scipy` 从 `portfolio` extra **移入 core 依赖**——`persistence.py`/`manager.py`/`core/alphaeval/{multiple_testing,combo}.py` 都在模块级 `import scipy`；② `manual_runner` 不再在模块级 `import matplotlib` + `matplotlib.use("Agg")`，改为 `_pyplot()` 惰性获取（内部 `use("Agg", force=True)` 后再 import pyplot），并把 `matplotlib` 加入 `tui` extra（TUI 通过 manual_runner 画图）；③ `core/alphaeval/noise_proc.py` 的 qlib `Processor` 导入加 try/except + 占位基类，保证无 qlib 也能 import；④ 新增两个回归测试：静态检查"核心模块的模块级导入必须被 core 依赖覆盖"、子进程屏蔽 matplotlib 后 import `manual_runner` |
| 验证命令 | 屏蔽可选依赖的 import 审计脚本（见本轮）<br>图表渲染：`manual_runner.save_equity_curve/save_turnover_curve`（`_chart_dir` 重定向到 /tmp）<br>`PYTHONPATH=src pytest tests/unit/test_package_layout.py -q`<br>`PYTHONPATH=src pytest tests -m "not external and not native" -q`；`ruff`；`scripts/verify_ci_matrix.py` |
| 验证结果 | import 审计：**20/20 核心模块在仅有 core 依赖时可导入**（修复前 10/20）；图表仍正常：equity PNG 31.6KB、turnover PNG 生成、`matplotlib.get_backend() == Agg`、空序列返回 None；`test_package_layout.py` 24 passed（含 2 个新回归测试）；全量 `3584 passed, 7 skipped`；ruff 干净；CI 矩阵 SUCCESS |
| 剩余风险 | ① `scipy` 进 core 会让最小安装多约 40MB；② `sub_agent`/agents 仍需 `swarm` extra（langchain/langgraph），这是设计使然；③ 静态测试的"核心模块清单"是手写枚举，新增核心模块时需同步更新 |
| 下一步 | ① 在 CI 增加 `pip install -e .` + 上述 import 审计的无 extras job（比全量安装快得多）；② 评估把 `matplotlib` 也做成 core（当前 TUI/web 两个 extra 都需要它，重复声明） |

### 2026-12-11 00:40 - `start_web.sh` 端口回收缺陷：Ctrl+C 后 uvicorn 变孤儿

| 字段 | 内容 |
| --- | --- |
| 目标 | 修掉"用 `./start_web.sh --prod` 启动、退出脚本后 uvicorn 仍在后台占端口"的进程泄漏；顺带把该脚本的生产模式真正跑一遍 |
| 触发来源 | 本轮按文档验收 `./start_web.sh --prod` 时发现：脚本打印"已退出"，但 8123/8124 端口仍返回 200，`ps` 里残留 uvicorn |
| 涉及模块 | `deploy`，`start_web.sh` |
| 复现方式 | `BACKEND_PORT=8123 ./start_web.sh --prod` → 脚本就绪 → 向脚本发 SIGTERM → 脚本打印 `[ok] 已退出`，但 `curl http://127.0.0.1:8123/api/health` 仍 `200`，`ps` 有残留 `uvicorn aiminer.api` |
| 根因 | 脚本用 `conda run --live-stream -n aiminer python -m uvicorn …` 启动后端，`$BACKEND_PID` 是 **conda run 包装进程**；`conda run` 不会把 SIGTERM 转发给真正的 python 子进程，于是 uvicorn（以及它将来派生的 swarm 子进程）变成孤儿 |
| 修改摘要 | ① 新增 `resolve_python()`：直接解析 `$(conda info --base)/envs/<env>/bin/python`，找不到再退回 `python3/python`，彻底不用 `conda run`；② `$BACKEND_PID` 因此就是 **uvicorn 本身**；③ `cleanup()` 先 `pkill -TERM -P <pid>` 结束其子进程再 `kill -TERM`，宽限期后同样 `pkill -KILL -P` + `kill -9` 升级；④ 启动日志打印实际解释器路径 |
| 验证命令 | `bash -n start_web.sh`<br>`BACKEND_PORT=8123 ./start_web.sh --prod` → 比对脚本打印的 `后端 PID` 与 `ps` 中 uvicorn 的 PID → `kill -TERM <脚本PID>` → 再次 `curl /api/health` 与 `ps -eo cmd \| grep uvicorn`<br>`BACKEND_PORT=8123` 二次启动验证端口冲突自动顺延<br>`CONDA_ENV=does-not-exist` 验证降级提示 |
| 验证结果 | `bash -n` 通过；生产模式启动 3s 就绪，`/api/health` `/api/swarm/status` 200，`/` 返回的 `assets/index-D3oqBtlB.js` 与 `frontend/dist` 实际文件一致（dist 由后端正确托管）；脚本打印 `后端 PID=607434`，`ps` 确认 607434 就是 uvicorn（PPID=脚本），无 conda-run 包装；向脚本发 SIGTERM 后日志出现 `收到退出信号… 已退出`，**端口立即 000、残留 uvicorn 计数 0**；端口冲突二次启动自动改用 8124；`CONDA_ENV=does-not-exist` 时给出 `未找到 conda 环境 … 使用 /usr/bin/python3` 并因缺依赖快速失败（不再静默挂住） |
| 剩余风险 | 解释器解析失败时仍会尝试系统 python 并最终以"后端进程已退出 + 日志 tail"报错，不会自动搜索其他 conda env；`SHUTDOWN_GRACE_SECONDS` 默认 10s，超长 shutdown hook 仍可能被 SIGKILL |
| 下一步 | ① 若需要更强的清理，可让脚本用 `setsid` 起后端并以进程组为单位 `kill -TERM -<pgid>`；② 在 README 里补一句"退出脚本会一并结束后端与 swarm 子进程" |

### 2026-12-11 00:25 - 依赖声明审计 + 文档与现状对齐

| 字段 | 内容 |
| --- | --- |
| 目标 | ① 确认"干净环境能否装上/跑起来"这类隐性风险（代码 import 了未声明的包）；② 把本轮改动导致的文档失真处全部对齐（停止语义、migrate 的 confirm、`swarm_executor`、`AIMINER_LOG_LEVEL`、hermetic 隔离） |
| 触发来源 | `instruction.md`/`PRODUCT_MANUAL.md` 最后更新于 10-14，早于本轮的 stop/migrate/executor/logging 改动；依赖审计为本轮新做 |
| 涉及模块 | `packaging`，`docs`，`instruction.md`，`PRODUCT_MANUAL.md` |
| 复现方式 | ① 用 AST 扫描 `src/aiminer/**/*.py` 的顶层 import，与 `pyproject.toml` 声明的依赖做差集；② `grep` 文档中是否提及新行为 |
| 修改摘要 | ① 依赖审计结论：`requirements.txt` 与 pyproject（core + extras）**完全一致**（无单向漂移），未声明的 import 只有 5 个且均为合法可选：`finaince`（`pool_io._notify_catalog` 内 `try/except ImportError` 软依赖）、`polars_plugins`（可选 Rust 插件）、`qlib`（`qlib` extra）、`textual_plotext`（= `textual-plotext` 别名）、`torch`（随 `sentence-transformers`，且都在 try 内）；② `instruction.md` 更新三处：停止状态机补 `stop_requested` 落盘/后台杀进程树/队列状态粘性/`completed→stopped` 改写，`/api/wiki/migrate` 补 `confirm` 门控，`scheduler` 一节补 API 字段 `swarm_executor`；测试章节新增 hermetic 隔离与 `AIMINER_LOG_LEVEL` 约定；③ `PRODUCT_MANUAL.md` 的 Swarm Runs 页描述补执行器选择、Restart 与 `stopped by operator` 标注 |
| 验证命令 | Python AST 依赖差集脚本（见本轮执行）；`git diff --check instruction.md PRODUCT_MANUAL.md`；`PYTHONPATH=src pytest tests -m "not external and not native" -q` |
| 验证结果 | 依赖差集：`req-only: []`、`pyproject-only: []`，未声明 import 全部为可选/软依赖；文档 `git diff --check` 干净；全量测试保持 `3581 passed, 7 skipped` |
| 剩余风险 | 文档为人工对齐，未做"命令可执行性"全量重跑（README 中的命令此前已验证）；`docs/notes/`、`docs/updates/` 历史笔记未审计（属归档性质） |
| 下一步 | ① 若 CI 允许，可在 workflow 里加一步"干净 venv 安装 `.[test,web]` 后跑 unit"以固化依赖声明正确性；② `docs/notes/` 可标注为历史归档 |

### 2026-12-11 00:15 - 前端区分“操作员停止”与“自然结束”

| 字段 | 内容 |
| --- | --- |
| 目标 | 让 `stop_requested` 在 UI 上可见：run 列表与详情页明确标出"被操作员停止"，避免与正常跑完的 `stopped` 混淆 |
| 触发来源 | 上一轮计划项「前端把 `stop_requested` 作为独立标记展示」；此前列表只显示 `stopped`，与自然结束无法区分 |
| 涉及模块 | `frontend-run-control`，`types.ts`，`lib/api.ts`，`SwarmRunsPage.tsx`，`SwarmRunDetailPage.tsx` |
| 复现方式 | 真实 Stop 后 manifest `stop_requested=true`，但列表/详情仅显示 `stopped`，无任何操作痕迹 |
| 修改摘要 | ① `SwarmRunSummary` 增加 `stop_requested`；② `getRunStatusView()` 增加派生字段 `operatorStopped`（不改变原有 `label`/`canStop` 语义，全部返回分支补齐）；③ 列表行显示 `stopped by operator` 取代重复的 `stopped`；④ 详情页新增说明条 "Stopped by operator — results up to the stop point are kept, but the run did not finish its configured iterations."；⑤ 新增前端测试 1 例（操作员停止 vs 自然结束 vs 运行中） |
| 验证命令 | `cd frontend && npm run build && npm test`<br>真实链路：起 run（失效 key 快速失败）+ 立即 Stop → 打开 `/runs` 与 `/runs/<id>` 用 `document.body.innerText` / 列表行文本断言 |
| 验证结果 | 前端 18 tests passed、build 通过；**真实链路**：Stop 后 API 返回 `{status: stopped, is_active: false, stop_requested: true}`；详情页 `innerText` 含 `Stopped by operator`；列表行文本从 `stopped · stopped by operator`（初版重复）精简为 **`run_595cf1366aff | stopped by operator`**；验证 run 已删除（`delete=200`），`results/swarm_runs` 仅剩 2 个历史 run |
| 剩余风险 | 历史 run（本次修复之前产生的）没有 `stop_requested` 字段，仍只显示 `stopped`，无法追溯是否人为停止 |
| 下一步 | ① 若需要追溯，可在 manifest 里补 `stop_requested_at` 的历史回填（不可靠，建议不做）；② `operatorStopped` 也可复用到 TUI 的运行列表 |

### 2026-12-11 00:05 - Monaco 瘦身 15MB → 5.2MB（浏览器功能回归通过）

| 字段 | 内容 |
| --- | --- |
| 目标 | 把 `CodeEditor-*.js` 3.8MB / `ts.worker` 6.7MB / `css.worker` 1MB / `html.worker` 680KB 的巨量负载去掉——工作站只编辑 python / json / markdown |
| 触发来源 | 长期存在的 Vite `chunk > 500 kB` 警告；`improvement_plan.md` 的 P2「Monaco 瘦身」（此前因无法做视觉回归而搁置，本轮 pire-browser 恢复后具备条件） |
| 涉及模块 | `frontend`，`src/lib/monaco.ts` |
| 复现方式 | 旧实现 `import * as monaco from 'monaco-editor'` 会引入全部 language service（TS/CSS/HTML）及其 worker；尝试只删 worker 注册 **无效**（contribution 仍静态拉入），实测体积不变 |
| 修改摘要 | 改为 `monaco-editor/esm/vs/editor/editor.api.js` + 按需 contribution：`basic-languages/python`、`basic-languages/markdown`、`language/json`；`MonacoEnvironment.getWorker` 只保留 `json` 与基础 `editor` worker |
| 验证命令 | `cd frontend && npm run build`（体积对比）<br>浏览器：`/manual` 与 `/strategy` 打开编辑器，检查 `.monaco-editor` 可见、`.view-lines` 内容、token span 着色、textarea 可聚焦、`console` 无报错<br>`npm test` |
| 验证结果 | **体积**：`dist` **15MB → 5.2MB**（−9.8MB）；worker 仅剩 `json.worker 376K` + `editor.worker 248K`，`ts.worker(6.7M)`/`css.worker(1M)`/`html.worker(680K)` 全部消失；`CodeEditor` chunk 3823KB → 3723KB（monaco 核心本身必然保留）。**功能**：`/manual` 编辑器 `is visible '.monaco-editor' = true`、`view-lines` 显示 `Rank(Delta($close, 5))`、10 个 token span 全部带 `mtk*` 着色类（monarch 语法高亮正常）、textarea 可聚焦、`console` 无任何消息/报错；`/strategy` 两个编辑器（表达式 + 策略 JSON）均渲染，JSON 编辑器显示策略 JSON 内容；前端 17 tests passed |
| 剩余风险 | ① TypeScript/CSS/HTML 语言服务已移除：若未来要在编辑器里编辑 `.ts`/`.css`/`.html`，需要重新加回对应 contribution 与 worker；② JSON 的 schema 校验依赖 `json.worker`，已保留但未做深度校验回归（只验证了渲染） |
| 下一步 | 若确实需要 TS 编辑能力，可按「按需加载」方式在进入相关页面时动态 import 对应 contribution，而不是回到 umbrella 入口 |

### 2026-12-10 23:55 - Wiki 深链按钮真实验收 + 生成物 index.md 取消跟踪 + Executor/Parallel 联动

| 字段 | 内容 |
| --- | --- |
| 目标 | ① 验收 Wiki 页的 `Lint` / `Migrate (dry run)` 按钮（此前只有 API 级测试）；② 停掉生成物污染工作区的源头；③ Executor 下拉框与 Parallel 勾选框做联动 |
| 触发来源 | `improvement_plan.md` 的「Wiki/Manual 深链按钮验收」；`git status` 长期出现 `data/wiki_vault/index.md` 变更 |
| 涉及模块 | `frontend-wiki-admin`，`wiki-rag`，仓库卫生 |
| 复现方式 | ① 浏览器点 `Lint` / `Migrate` 观察输出与磁盘影响；② 每次真实 run 后 `data/wiki_vault/index.md` 都被重编译（本次 diff 达 +20110/-104 行），是纯生成物却仍被 git 跟踪 |
| 修改摘要 | ① `Executor` select 增加 `disabled={!form.parallel}` 与 title 提示，避免"选了 thread 但没勾 parallel"的无效配置；② `git rm --cached data/wiki_vault/index.md`（保留磁盘文件）：index 由 `_recompile_index()` 在入库/迁移时自动重建，API `/api/wiki/index` 直接扫描磁盘页面，不依赖该文件；③ 无代码改动涉及 Lint/Migrate 逻辑（本轮为验收） |
| 验证命令 | 浏览器：`/wiki` → `Lint` → 观察 `Lint Report`；勾选 `Migrate Dry Run` → `Migrate` → 观察 `Migration Dry Run`；同时用 `md5sum`/`find -newermt`/`git status`/`log.md` 交叉验证磁盘未被写入<br>`curl /api/wiki/index`；`cd frontend && npm run build && npm test` |
| 验证结果 | **Lint**：返回 `{"scanned_at":"2026-12-10T15:41:57","page_count":20097,...}` 并写入 `data/wiki_vault/.lint/lint_2026-12-10.md`；**Migrate Dry Run**：面板显示 `Migration Dry Run {"upgraded": ["README"], ...}`，同时 `md5sum` 前后一致（`80675f20…`）、1 分钟内无 `.md` 被改动、`git status` 无变化、`log.md` 无新增 MIGRATE 行 —— **dry-run 确实只读**；前端 17 tests passed、build 通过；`/api/wiki/index` 200 且返回 20097 页（取消跟踪 index.md 未影响功能） |
| 剩余风险 | ① 未点"取消勾选 dry-run 的真实 Migrate"（会改写用户 vault，需授权）；② `market_regime_base.md`/`strategy_families_base.md` 仍是跟踪文件且会被 backlink 审计追加内容，仍会周期性变脏；③ `/strategy` 的历史删除按钮仍未在 UI 点击过（API 层已测） |
| 下一步 | ① 若希望 seed 页也不变脏，可把它们移到不参与回填的目录或改为代码内常量；② 需要时用授权后的真实 Migrate 验证写路径 |

### 2026-12-10 23:45 - 前端 Executor 下拉框（打通 UI → API → manager 全链路）

| 字段 | 内容 |
| --- | --- |
| 目标 | 让 Web 表单也能选 `process`/`thread` 执行器，补上 API 已支持但 UI 缺失的最后一环 |
| 触发来源 | 上一轮计划新增项「前端缺少 executor 下拉框」 |
| 涉及模块 | `frontend-run-control`，`frontend`，`api.ts` |
| 复现方式 | `/runs` 表单此前只有 Parallel 勾选框，没有执行器选择；只能手写 API 请求或改服务端环境变量 |
| 修改摘要 | ① `SwarmRunsPage` 表单新增 `Executor` select（`server default` / `process` / `thread`），随 payload 以 `swarm_executor` 提交（空值传 `null` 走服务端默认）；② `SWARM_CONFIG_KEYS` 加入 `swarm_executor`，保证 Restart 复用时保留执行器选择；③ 新增前端测试 1 例（`buildRestartPayload` 保留 `swarm_executor`、空串归一为 undefined） |
| 验证命令 | `cd frontend && npm run build && npm test`<br>浏览器：`/runs` 选 `Executor=thread` + `Iterations=2` + 本地数据 + `LLM Provider=openai`（失效 key，快速失败）→ Start Run<br>`grep "PARALLEL mode" results/swarm_runs/<id>.jsonl` |
| 验证结果 | 前端 17 tests passed、build 通过；浏览器表单渲染出 `Executorserver defaultprocessthread`；从 UI 起 run 后日志出现 **`Running sub-agents in PARALLEL mode (ThreadPool)`**，manifest `config.swarm_executor=thread`，证明 UI → API → manager 全链路生效；该验证 run 已 Stop（`stop=200`）并删除（`delete=200`），`results/swarm_runs` 恢复为 2 个历史 run |
| 剩余风险 | `Executor` 仅在 `Parallel Execution` 勾选时有意义，UI 未做联动提示（选了 thread 但没勾 parallel 会被忽略） |
| 下一步 | ① UI 上把 Executor 与 Parallel 做联动（未勾选时禁用并提示）；② `stop_requested` 在列表/详情作为独立标记展示 |

### 2026-12-10 23:40 - `swarm_executor` 暴露到 API + thread 拓扑 Stop 真实复测

| 字段 | 内容 |
| --- | --- |
| 目标 | ① 把 manager 已支持、但 API/Web 无法选择的 `thread` 执行器暴露成 `SwarmConfig.swarm_executor`；② 用真实 run 复测 thread 拓扑下的 Stop 是否同样收敛 |
| 触发来源 | 上一轮遗留风险“`--swarm-executor thread` 未在真实链路复测（API 不暴露 executor 选择）”；`_configured_swarm_executor()` 早已支持 `process|thread` 与 `AIMINER_SWARM_EXECUTOR`，但 `SwarmConfig` 里没有对应字段 |
| 涉及模块 | `runtime-api`，`swarm-manager`，`routers/common.py` |
| 复现方式 | `POST /api/swarm/runs` 传 `swarm_executor="thread"` 旧版本会被忽略（422 `extra_forbidden` 或静默无效），只能靠服务端环境变量 |
| 修改摘要 | ① `SwarmConfig` 新增 `swarm_executor: Optional[str]`（`process|thread`，支持 `threads`/`multi-process` 等别名，空白归一为 None 表示沿用 `AIMINER_SWARM_EXECUTOR`，非法值 422）；② `_swarm_process_target` 把该字段透传给 `PortfolioManager(swarm_executor=...)`；③ 新增契约测试 6 组断言 |
| 验证命令 | `PYTHONPATH=src pytest tests/unit/test_api_contract.py -q`<br>`PYTHONPATH=src pytest tests -m "not external and not native" -q`<br>`ruff check --no-cache src tests scripts`<br>真实链路：`POST /api/swarm/runs`（2 角色 + `swarm_executor=thread` + `iterations=40`）→ Stop → 检查日志/manifest/残留进程 |
| 验证结果 | API 契约 33 passed；全量 `3581 passed, 7 skipped`；ruff 干净。**真实 thread 拓扑**：日志出现 `Running sub-agents in PARALLEL mode (ThreadPool)`；Stop `0.0034s` 返回；事件序列 `started → stopping → stopped`（无 completed）；manifest `status=stopped / stop_requested=true / ended_at=15:36:28`，`config.swarm_executor=thread`；无残留进程 |
| 剩余风险 | thread 拓扑下 API 直接杀掉 manager 进程（线程随进程终止），因此 manager 来不及打印 `cancelled: operator requested stop`——状态由 API 侧收敛，属预期差异，已在计划中注明；Web 表单尚未提供 executor 下拉框（API 已可用） |
| 下一步 | ① 前端 swarm 表单加 `Executor` 选择（process/thread）；② 若希望 thread 拓扑也打印取消日志，需要改成“置标记 + 进程内轮询”而不是杀进程 |

### 2026-12-10 23:35 - 取消语义收尾：manager 取消文案 + 日志流不再出现 completed

| 字段 | 内容 |
| --- | --- |
| 目标 | 让被 Stop 的 run 在**日志与追踪**层面也不再自称"completed"：① manager 感知 stop 标记后输出取消日志并跳过评估/持久化；② 日志流里 worker 上报的 `completed` 不再出现（改记为 `stopped`） |
| 触发来源 | 上一轮验证时发现：manifest 已正确收敛为 `stopped`，但子进程仍打印 `Swarm execution completed. 0 orthogonal factors found`，且 JSONL 里先出现 `event: completed` 再出现 `stopped`，UI 日志流自相矛盾 |
| 涉及模块 | `swarm-manager`，`runtime-api`，`manager.py`，`routers/common.py` |
| 复现方式 | 真实并行 run（2 角色 / `iterations=40`）→ Stop → 查看 `results/swarm_runs/<id>.jsonl`：`status: running → stopping → completed → stopped` |
| 修改摘要 | ① `PortfolioManager._operator_stop_requested()` 读取 `<results>/swarm_runs/<run_id>.json` 的 `stop_requested`（跨进程唯一可用通道），命中时输出 `Swarm run … cancelled: operator requested stop; skipping evaluation, crossover and persistence`、调用 `cancel_run`、直接返回（不评估/不交叉/不落库）；② 最终统计日志在停止场景降级为 warning 并注明 "finished after an operator stop"；③ `_coerce_status_for_stop()` 抽成独立函数，供 manifest 写入与 **JSONL 日志流** 共用，日志流中的 `completed` 直接记为 `stopped`（监听器改为先判定状态再 append） |
| 验证命令 | `PYTHONPATH=src pytest tests/unit/test_swarm_stop_semantics.py -q`<br>`PYTHONPATH=src pytest tests -m "not external and not native" -q`<br>`ruff check --no-cache src tests scripts`<br>真实链路：`POST /api/swarm/runs`（2 角色并行）→ Stop → 检查 JSONL/manifest |
| 验证结果 | 单测 8 passed（新增 `test_manager_skips_evaluation_when_stop_was_requested`：停止时不评估、`cancel_run("operator requested stop")`、`complete_run` 未被调用）；全量 `3580 passed, 7 skipped`；ruff 干净；真实链路 Stop 请求 `0.0037s` 返回，JSONL 事件序列只剩 `started → stopping → stopped → stopped`（**无 completed**），日志出现 `cancelled: operator requested stop; skipping evaluation, crossover and persistence`，manifest `status=stopped / stop_requested=true / ended_at` 齐全 |
| 剩余风险 | `_operator_stop_requested()` 依赖 manifest 文件路径（CLI 直跑无 manifest → 恒为 False，不影响原有 Ctrl-C 路径）；`corner case`：Stop 与 run 自然结束同一瞬间，仍以 `stopped` 记录（可接受，符合运维意图） |
| 下一步 | ① 前端 run 列表/详情把 `stop_requested` 作为独立标记展示；② `--swarm-executor thread` 拓扑的 Stop 未在真实链路复测（API 目前不暴露 executor 选择） |

### 2026-12-10 23:30 - 真实 Stop 无效根因修复（队列状态回写覆盖 + 阻塞式杀进程树）

| 字段 | 内容 |
| --- | --- |
| 目标 | 修掉用户在浏览器点 Stop 后 run 仍继续跑、最终还显示 `completed` 的老问题（此前 smoke 只覆盖单角色串行，掩盖了它） |
| 触发来源 | 恢复 pire-browser 后做真实 UI 验收：10 角色并行 run 点 Stop，UI 显示 `stopping`，但 2 分钟后 manifest 仍是 `running`，进程树仍活着，最终落成 `completed` |
| 涉及模块 | `runtime-api`，`swarm`，`routers/common.py`，`routers/swarm.py` |
| 复现方式 | ① `POST /api/swarm/runs`（10 角色、`parallel=true`、`iterations=40`）→ 点 Stop → 观察 manifest 长期 `running`、子进程存活；② 直接 `curl POST .../stop` 时请求阻塞 >15s（`http=000`），但审计里有 `swarm.stop` |
| 根因 | ① `_listen_run_queue()` 对子进程队列里的**任何** `type=status` 记录无条件写回 manifest：子进程启动时那条 `{"status": "running"}` 常在 Stop 之后才被消费，于是把 `stopping` 覆盖回 `running`；② `stop_swarm()` 里 `_stop_process_tree()` 是**同步**执行（每个子进程 `terminate` 后 `wait(3)`），10 个 agent 时 HTTP 请求被拖到十几秒甚至超时，浏览器侧表现为"点了没反应"；③ manifest 里没有 `stop_requested` 标记，`_wait_run_process()` 看到 `exitcode==0`（manager 在被杀后走了 pool-broken 恢复路径正常返回）就写 `completed` |
| 修改摘要 | ① 新增 `_apply_status_record()`：`stopping`/终态对晚到的 `running`/`starting` 具有粘性；`stop_requested=True` 时忽略 `running`/`starting`，并把子进程上报的 `completed` 改写为 `stopped`（保留带 `failure_reason` 的 `failed`）；② `stop_swarm()` 把 `stop_requested`/`stop_requested_at` 落盘，并把 `_stop_process_tree()` 放进后台线程，HTTP 立即返回；③ `_wait_run_process()` 在 `status=="stopping"` **或** `stop_requested` 时统一收敛为 `stopped`；④ `_normalized_run_status()` 让 `stop_requested + 不活跃` 归一为 `stopped` |
| 验证命令 | `PYTHONPATH=src pytest tests/unit/test_swarm_stop_semantics.py -q`<br>`PYTHONPATH=src pytest tests -m "not external and not native" -q`<br>`ruff check --no-cache src tests`<br>真实链路：3 角色并行 + `iterations=40` → `curl -X POST .../stop` → 轮询 API<br>浏览器（Firefox/pire-browser）：打开 run detail 核对终态 |
| 验证结果 | 单测 7 passed（新增 7 例：晚到 `running` 不复活、终态不被覆盖、正常前向转换仍生效、`stop_requested` 归一、`completed→stopped` 改写、带原因 `failed` 保留、`stop` 端点 3.4ms 返回且意图落盘）；全量 `3577 passed, 7 skipped`；ruff 干净。**真实链路**：Stop 请求 `http=200, time=0.0034s`（修复前 >15s 超时），manifest 依次 `running → stopping → stopped`，`stop_requested=True`、`ended_at=2026-12-10T15:26:13`，manager 进程与 3 个子进程全部退出（children=0），API 归一为 `stopped / is_active=false`；浏览器详情页显示 `stopped` 徽标 + `Restart`/`Delete Run`，Live Logs 完整呈现 `status started → stopping → summary → completed(worker) → stopped(final)` |
| 剩余风险 | ① 杀进程树仍是 SIGTERM→3s→SIGKILL 的温和策略，若子进程阻塞在不可中断的系统调用上，收敛时间取决于 SIGKILL 生效；② 本次只验证 `parallel=true`（multi-process）与串行两种拓扑，`--swarm-executor thread` 未在真实链路复测；③ 子进程被杀后 manager 仍会走一遍 pool-broken 恢复并打印 `Swarm execution completed. 0 orthogonal factors`，日志噪声较大（现在状态正确，只是文案误导） |
| 下一步 | ① 把 manager 那份 `Swarm execution completed` 文案在 `stop_requested` 情况下改为 "cancelled by operator"；② 用 `--swarm-executor thread` 复测一次真实 Stop |

### 2026-12-10 23:15 - polars 评估引擎真实链路验证 + 仓库体积审计

| 字段 | 内容 |
| --- | --- |
| 目标 | ① 关掉"真实 run 只覆盖 pandas 引擎"这条风险；② 审计仓库体积/跟踪面，确认没有二进制产物被纳入版本控制 |
| 触发来源 | `improvement_plan.md` 中"真实 run 只覆盖单 agent + 本地 futures panel，未覆盖 polars 引擎"的剩余风险；本轮顺带做仓库卫生检查 |
| 涉及模块 | `evaluator-polars`，`local-data`，仓库跟踪面 |
| 复现方式 | ① 之前所有真实 run 都用 `--engine pandas`；② `du -sh .git` = 11G，`git count-objects -vH` 显示 `size-pack 10.88 GiB` |
| 修改摘要 | 无代码改动（验证轮）。polars 验证：`AIMINER_RESULTS_DIR/DATA_DIR/LOGS_DIR` 指向 `/tmp/aiminer-polars` 隔离后跑 `python -m aiminer.main --iterations 1 --mode ricequant --data-backend local --engine polars --market-profile futures`；仓库审计：`git ls-files` 337 个文件、`frontend/dist` 0、`results` 仅 3 个 `.gitkeep`、`src-tauri/resources` 仅 2 个占位文件、`.sisyphus`/`.crew` 均已 ignore |
| 验证命令 | `... --engine polars ...`（隔离目录）<br>`du -sh .git`；`git count-objects -vH`<br>`git ls-files \| wc -l`；`git ls-files frontend/dist \| wc -l`；`git ls-files results`；`git check-ignore -v .sisyphus .crew` |
| 验证结果 | polars 链路 `exit=0`：日志出现 3 次 `Computing factors using Polars Engine... → completed`，产出 **REAL** 指标（IC 0.0076 / RankIC 0.0155 / Sharpe 0.67 / turnover 0.2546 / maxDD -0.147），`simulated=True` 出现 **0** 次；链路继续完成 `strategy_agent → strategy_eval → strategy_critic`，生成曲线图与 `results.json`，产物全部落在 `/tmp`，仓库 `results/` 未被写入。仓库审计：跟踪面干净（无 dist/results 二进制），`.git` 11GB 全部来自历史 blob（两个 56MB arXiv 元数据 JSON、多个 `chroma.sqlite3` 版本、PDF 与早期 market_data） |
| 剩余风险 | `.git` 11GB 只能通过 `git gc` 小幅回收，真正瘦身需重写历史（destructive，需你确认）；`data/rag_docs/academic/` 下两个 56MB JSON 仍是跟踪文件（RAG 只加载 `.md/.rst/.txt`，不参与检索，但占历史体积） |
| 下一步 | ① 若需要瘦身：`git gc --prune=now` 先做无风险回收；重写历史/迁移 LFS 需单独计划与备份；② 两个 56MB JSON 可考虑移出 git 或改存 LFS |

### 2026-12-10 22:35 - Run Detail Restart（真实前端代码 + 真实 API 验证）+ 时间戳/警告收敛

| 字段 | 内容 |
| --- | --- |
| 目标 | ① 补上 Run Detail 的 `Restart`（复用上次 config 一键重跑）；② 清掉仍在用的 `datetime.utcnow()` 与每次 pytest 都出现的 pytest-asyncio 弃用告警；③ 统一报告时间戳为 UTC |
| 触发来源 | `improvement_plan.md` 的「Run Detail 删除/重跑入口」剩余 Restart 部分；`python -W error::DeprecationWarning` 排查时命中的 `PytestDeprecationWarning` 与 `datetime.utcnow()` |
| 涉及模块 | `frontend-run-control`，`observability`，`scripts`，`main`，`pytest.ini` |
| 复现方式 | ① 详情页只有 Stop/Delete，没有重跑；② 每次 `pytest` 首行都打印 `asyncio_default_fixture_loop_scope is unset`；③ `grep datetime.utcnow src scripts` 命中 `scripts/download_rq_index_futures.py`；④ `main.py` 用本地时间 `datetime.now()` 写 timestamp，其它模块用 UTC |
| 修改摘要 | ① 前端新增 `buildRestartPayload()`（只保留 `SWARM_CONFIG_KEYS`，强制丢弃 `client_run_key`/`status`/未知字段，`iterations` 归一为 ≥1 的整数）+ 详情页 `Restart` 按钮（终态可用，成功后跳新 run）；② `pytest.ini` 加 `asyncio_default_fixture_loop_scope = function`，固定当前行为并消除弃用告警；③ `download_rq_index_futures.py` 改用 `aiminer.core.runtime.utc_now()`；④ `main.py` 的 `timestamp` 与 factor 命名改用 `utc_iso()/utc_now()`，并清掉不再使用的 `datetime` 导入 |
| 验证命令 | `cd frontend && npm run build && npm test`<br>`node /tmp/restart_e2e.mjs <seed_run_id>`（用真实 `buildRestartPayload` + 真实 API）<br>`PYTHONPATH=src pytest tests -m "not external and not native" -q`<br>`ruff check --no-cache src tests scripts`<br>`python scripts/verify_ci_matrix.py`<br>`python scripts/reset_workspace.py --scope all`（dry-run 复核清理工具） |
| 验证结果 | 前端 16 tests passed（新增 2 例 payload 测试）、build 通过；**Restart 端到端**：用详情页同源的 `buildRestartPayload` 读取失败 run 的 manifest，产出 payload `keys=data_backend,engine,iterations,llm_model,llm_provider,local_data_layout,local_data_path,market_end,market_mode,market_profile,market_profiles,market_start,mode,parallel,roles`，`client_run_key`/`status` 均未泄漏 → `POST /api/swarm/runs` 返回 **200 且 run_id 与旧 run 不同**，新 run 配置与旧一致（iterations=1/ricequant/local/roles/llm_provider），`client_run_key=None`；pytest 输出中 `asyncio_default_fixture_loop_scope` 告警计数 **1 → 0**；全量 `3572 passed, 7 skipped`；ruff 干净；CI 矩阵 SUCCESS；`reset_workspace --scope all` dry-run 正常列出可回收目标（未移动任何文件） |
| 剩余风险 | ① Restart 的**浏览器点击**未验证（本轮 pire-browser 桥接因 node 版本路径变更不可用：`…/pi-node/node-v22.23.3…/node ENOENT`，属环境问题），UI 交互仅由构建 + payload 单测 + 真实 API 链路覆盖；② 报告 `timestamp` 从本地时间改为 UTC，历史 results 文件仍是本地时间，跨文件比较需注意；③ Monaco 3.8MB chunk 未瘦身（见下条计划） |
| 下一步 | ① 修好 pire-browser 后补一次 Restart 的真实点击；② Monaco 瘦身需要切到 `monaco-editor/esm/vs/editor/editor.api` + 按需 contribution，属需视觉回归的改动，已在计划登记 |

### 2026-12-10 22:05 - 策略回测 golden sample 基线 + 成本口径差异显式化

| 字段 | 内容 |
| --- | --- |
| 目标 | 为策略核心建立"可手算复核"的固定基线（跨语言/Rust 化基准），同时把 `StrategyBacktester` 与 `RiceQuantEval` 之间**成本口径不一致**这件事从"隐性"变"显性" |
| 触发来源 | `improvement_plan.md` 的 P1「策略回测 golden sample」；推导过程中发现同一笔换手在两个模块的成本相差 2 倍 |
| 涉及模块 | `strategy-core`，`evaluator-rq`，`core/strategy.py`，`core/alphaeval/market_impact.py` |
| 复现方式 | 同一路径（day1 建 1.0 gross 仓位、day2 全翻）在两侧各扣一次成本：`StrategyBacktester` = 3.0 × 10bps = **0.0030**，`FixedCostImpactModel` = 1.5 × 10bps = **0.0015**；根因是前者用双向换手 `Σ|Δw|`，后者用单向 `Σ|Δw|/2` |
| 修改摘要 | ① 新增 `tests/unit/test_strategy_golden_sample.py`（7 例）：截面 top/bottom 翻转的持仓与日收益（0.010/0.020/0.010/-0.030）、双向换手均值 0.75、成本 `3.0×10bps`、`RiceQuantEval` 单向 `0.5/1.0×10bps`、两口径 2× 关系的显式断言、`min_holding_days=2` 延迟离场、NaN 信号保持持仓、`max_positions=1` 截断后按预算归一；② 在 `StrategyConfig.commission_bps/slippage_bps`、`StrategyBacktester.run`、`FixedCostImpactModel` 三处补 docstring 明确"按哪个换手口径计费"，并注明统一口径属产品决策 |
| 验证命令 | `PYTHONPATH=src pytest tests/unit/test_strategy_golden_sample.py -q`<br>`PYTHONPATH=src pytest tests -m "not external and not native" -q`<br>`ruff check --no-cache src tests scripts` |
| 验证结果 | golden sample 7 passed；全量 `3572 passed, 7 skipped`；ruff 干净；所有期望值均可由信号/标签手算复核（注释里给出推导） |
| 剩余风险 | 两个模块成本口径差异**未改动**（改会改变所有历史 metric），只做显式化 + 基线锁定；默认参数下同一笔换手策略侧成本是因子侧的 2~4 倍（10bps 双向 vs 5bps 单向） |
| 下一步 | 需业务决策：是否把 `StrategyConfig` 的 `commission_bps/slippage_bps` 定义为"双向总费率"（÷2 对齐 rq_eval），或把 `AIMINER_COST_BPS` 改成"每边费率"（×2 对齐策略侧）。确定后再统一并重算基线 |

### 2026-12-10 21:45 - 破坏性端点审计（admin/reset 契约测试）+ AIMINER_LOG_LEVEL + 历史角色核对

| 字段 | 内容 |
| --- | --- |
| 目标 | ① 给最危险的 `/api/admin/reset` 补契约测试（此前零测试覆盖）；② 让本轮新增的降级日志可被按需打开；③ 核对历史 `alpha_pool` 中是否已有被“角色长度改写”污染的记录 |
| 触发来源 | `improvement_plan.md` 的 P1「破坏性端点参数一致性审计」「日志级别可配置」「历史池记录角色回填核对」 |
| 涉及模块 | `runtime-api`，`admin`，`observability`，`core/logging_setup.py`，`main.py`，`manager.py`，`routers/common.py`，`data`（只读核对） |
| 复现方式 | `grep -rn "admin/reset" tests/` → 0 命中；`AIMINER_LOG_LEVEL` 无任何代码读取；`select role,count(*) from alpha_pool group by role` 显示 47 条“遗传交叉” |
| 修改摘要 | ① 新增 `tests/unit/test_admin_reset_safety.py`（6 例）：preview 不移动文件、`confirm=true` 但服务端未配置 `AIMINER_RESET_TOKEN` → 503、token 错误/缺失 → 403、正确 token → 移入 `results/.trash` 且原路径消失、未知 scope → 400；② 新增 `core/logging_setup.py`（`resolve_log_level()` 校验 + `configure_logging()` 幂等挂载文件/终端 sink），`main.setup_logging`、`manager.main()`、API worker 日志 sink 全部接入，文件 sink 固定 DEBUG 记录、控制台按 `AIMINER_LOG_LEVEL`（默认 INFO）；③ 新增 `tests/unit/test_logging_setup.py`（8 例，含“DEBUG 降级确实写进文件”）；④ 只读核对历史池：47 条 `遗传交叉` 全部来自 `agent_crossover`/`agent_crossover_pool`，无错标 |
| 验证命令 | `PYTHONPATH=src pytest tests/unit/test_admin_reset_safety.py tests/unit/test_logging_setup.py -q`<br>`PYTHONPATH=src pytest tests -m "not external and not native" -q`<br>`ruff check --no-cache src tests scripts`<br>`sqlite3 results/alpha_miner.db "select agent_id,count(*) from alpha_pool where role='遗传交叉' group by 1"` |
| 验证结果 | admin reset 6 passed；logging 8 passed；全量 `3565 passed, 7 skipped`；ruff 干净；历史池核对：`agent_crossover=44`、`agent_crossover_pool=3`，其余角色无异常；真实进程验证：`AIMINER_LOG_LEVEL=DEBUG` 跑 1 轮完整研究 run 生成 `aiminer_2026-12-10.log`（8.5KB，含 7 条 DEBUG），并人为让 `_get_git_info('/tmp/不存在目录')` 失败，日志出现 `_get_git_info: ignoring non-fatal failure: [Errno 2] ...` 而探针本身仍返回 `commit='unknown'` 完成降级 |
| 剩余风险 | `AIMINER_LOG_LEVEL` 只影响新挂载的 sink，loguru 默认 stderr sink 固定 INFO；`/api/backtest/{job_id}` 与 `/api/strategy/{id}` 删除仍是“单 id 即删”，没有二次确认（REST 语义，且不跨 run） |
| 下一步 | ① 若需要误删防护，可给两个删除端点加 `?confirm=true` 或回收站语义；② strategy golden sample 仍未建立 |

### 2026-12-10 21:30 - 静默降级审计（26 处）+ strategy 删除作用域回归测试

| 字段 | 内容 |
| --- | --- |
| 目标 | ① 消除 `except Exception: pass` 造成的“故障零可观测”；② 用 hermetic 测试覆盖此前只做过手工判断的 strategy 历史删除作用域 |
| 触发来源 | `improvement_plan.md` 队列中的“静默降级审计（仍 26 处）”与“Strategy 历史删除未验证” |
| 涉及模块 | `observability`，`manifest`，`routers`，`tui`，`evaluator-polars`，`strategy-core`，`manual-runner` |
| 复现方式 | `grep -A1 "except Exception:" src/aiminer \| grep pass` → 26 处静默；strategy 删除此前只有手工结论，无测试 |
| 修改摘要 | ① 用 AST 定位全部 26 处 `except Exception: pass`，改为 `except Exception as exc: logger.debug(f"<函数名>: ignoring non-fatal failure: {exc}")`，涉及 `routers/admin.py`(5)、`core/manifest.py`(5)、`tui.py`(4)、`core/alphaeval/polars_engine.py`(4)、`routers/common.py`(3)、`core/manual_runner.py`(2)、`manager.py`(1)、`core/agent_checkpoint.py`(1)、`agents/summary_agent.py`(1)，并为缺失的 5 个模块补 `loguru` 导入；② 新增 `tests/unit/test_strategy_delete_scope.py`：同一表达式 + 同一 cache_key 但不同 run 的两条记录，删除其中一条后另一条必须存活；缺失 id 返回 404；URL 编码穿越路径被拒；`_safe_segment()` 直接拒绝非标识符 |
| 验证命令 | `python -m compileall -q src/aiminer`<br>`PYTHONPATH=src pytest tests/unit/test_strategy_delete_scope.py -q`<br>`PYTHONPATH=src pytest tests -m "not external and not native" -q`<br>`ruff check --no-cache src tests scripts`<br>`python scripts/verify_ci_matrix.py`<br>TUI headless：`async with TUIApp().run_test()` |
| 验证结果 | 静默 handler 计数 26 → 0；strategy 删除测试 `4 passed`；全量 `3551 passed, 7 skipped`；ruff 干净；CI 矩阵校验 SUCCESS；TUI headless 仍可启动（`tui boots: True`），模块导入无误 |
| 剩余风险 | 这些降级路径现在默认只在 DEBUG 级别可见（pytest 与生产 INFO 日志不会显示），需要时可调 `LOGURU_LEVEL=DEBUG` 复查；AST 改写未触及 `except (A, B): pass` 形态（本轮已无此类） |
| 下一步 | 把生产日志级别按模块暴露配置（例如 `AIMINER_LOG_LEVEL`），让关键降级在 INFO 可见 |

### 2026-12-10 21:10 - Run Detail 失败原因/删除入口 + 角色标签被长度改写的错标修复

| 字段 | 内容 |
| --- | --- |
| 目标 | 把上一轮真实环境验收发现的三个体验/数据质量缺口补齐：① 失败 run 的 `failure_reason` 在详情页不可见；② 详情页没有删除入口，失败 run 需回列表清理；③ 角色名超过 20 字符会被改写成“遗传交叉”，导致结果归属错误 |
| 触发来源 | 2026-12-10 20:00/20:05 浏览器验收记录中的遗留项；实测失败 run 详情页只显示 `failed` 徽标，日志里角色名显示为 `遗传交叉` 而提交的是 `ui-failure-banner-check` |
| 涉及模块 | `frontend-run-control`，`frontend`，`swarm-manager`，`scheduler.py`，`core/agent_result.py` |
| 复现方式 | ① `POST /api/swarm/runs` 用失效 key 起 run → manifest `failure_reason` 有值，但 `/runs/<id>` 页面无任何失败文案；② 详情页只有 Stop 按钮；③ 提交 22 字符角色名，日志与池记录显示 `遗传交叉`（`len(text) > 20 or text.startswith("You are")` 的启发式） |
| 修改摘要 | ① `types.ts` 暴露 `failure_reason`；`lib/api.ts` 新增 `getRunFailure()`（仅 `failed`/`error` 状态返回，`stopped/completed` 即使有残留文本也不显示）；② `SwarmRunDetailPage` 增加失败横幅 `<strong>Run failed:</strong> {reason}`、`Delete Run` 按钮（终态可用，成功后回到 `/runs`）与 `.button-row` 样式；③ `scheduler._normalize_role()` 与 `agent_result._normalize_role_for_result()` 改为“保留提交标签，仅超 80 字符截断加 …”，交叉因子仍由 `run_crossover_agent` 显式打 `遗传交叉` 标签 |
| 验证命令 | `cd frontend && npm run build && npm test`<br>`PYTHONPATH=src pytest tests/unit/test_backend_safety.py -q`<br>`PYTHONPATH=src pytest tests -m "not external and not native" -q`<br>`ruff check --no-cache src tests scripts`<br>真实环境：`uvicorn aiminer.api:app --port 8099` + 失效 key 起 run + 浏览器打开详情页并点 `Delete Run` |
| 验证结果 | 前端 14 tests passed（新增 `getRunFailure` 用例），build 通过；backend_safety 26 passed（新增 3 例角色标签测试）；全量 `3547 passed, 7 skipped`；ruff 干净；浏览器实测详情页显示 `failed` + `Delete Run` + `Run failed: all 1 sub-agent(s) failed before evaluation: …401 INVALID_API_KEY`，点击 `Delete Run` 后跳回 `/runs`、API 返回 404、manifest 文件已删除；改用 22 字中文角色重跑，`failure_reason` 正确显示该角色名而不再是 `遗传交叉` |
| 剩余风险 | 角色标签截断上限 80 字符属于显示层约定；历史已入库的池记录若曾被错标为 `遗传交叉` 不会被回填修正 |
| 下一步 | ① 历史 `alpha_pool` 中 `role == "遗传交叉"` 的条目抽样核对来源，必要时回填；② 详情页增加 “Restart” 复用上次 config 的入口（计划队列 P1） |

### 2026-12-10 20:50 - Wiki migrate 误写真实 vault 修复（dry-run 必须只读）

| 字段 | 内容 |
| --- | --- |
| 目标 | 修掉“`POST /api/wiki/migrate` 只要请求体写成 JSON，就会被当成真实迁移写盘”的高危缺陷；让破坏性操作在缺少显式确认时永远只读 |
| 触发来源 | 浏览器验收 Wiki 页时按“dry-run”语义调用 `POST /api/wiki/migrate` 并传 JSON body，`data/wiki_vault/README.md` 被写入了 frontmatter；随后单元测试用错误 patch 目标又触发一次真实迁移，改动了 `index.md`、`strategy_families_base.md` |
| 涉及模块 | `wiki-rag`，`runtime-api`，`routers/wiki.py`，`core/wiki.py`，`frontend-wiki-admin` |
| 复现方式 | `curl -X POST /api/wiki/migrate -d '{"dry_run": true}'`（JSON body）→ 返回 `dry_run: false` 且文件被改写。根因：endpoint 的 `dry_run` 是 **query 参数**，body 被忽略后回落到默认 `dry_run=False` |
| 修改摘要 | ① 新增 `WikiMigrateRequest(dry_run=True, confirm=False)`，`extra="forbid"`；只有 `dry_run is False` 且 `confirm is True` 才真正写盘，query 兼容路径也要求 `dry_run=false&confirm=true`；② 响应固定回写真实生效的 `dry_run` 并在只读时给出 `hint`；③ 前端 `api.wikiMigrate` 改为发送 `{dry_run, confirm: !dry_run}` JSON body；④ 恢复被误改的三个 vault 文件（`git checkout`）；⑤ 新增 `tests/unit/test_wiki_migrate_safety.py`（5 例）覆盖：body dry-run 不写、body 缺 confirm 不写、未知字段 422、query 缺 confirm 不写、显式 confirm 才写 |
| 验证命令 | `PYTHONPATH=src pytest tests/unit/test_wiki_migrate_safety.py -q`<br>`PYTHONPATH=src pytest tests -m "not external and not native" -q`<br>`ruff check --no-cache src tests scripts`<br>`cd frontend && npm run build && npm test`<br>`git status --short data/wiki_vault` |
| 验证结果 | 新增 5 例全通过；全量 `3544 passed, 7 skipped`；ruff 干净；前端 build 通过、13 tests passed；全量测试后 `data/wiki_vault` 无 git 变更（不再被测试写入） |
| 剩余风险 | `data/wiki_vault/log.md`（未跟踪的运行时状态）留下了 12:34/12:51 两条 `MIGRATE` 记录，对应写入已通过 git 恢复，日志未回滚；如需干净账本可手工删除这两行 |
| 下一步 | 同类破坏性端点（`/api/admin/reset` 已具备 `confirm`）统一审计一遍“参数位置 + 默认值”约定，避免 query/body 混用再次造成误写 |

### 2026-12-10 20:15 - 集成测试污染生产 DB 修复 + Wiki/Manual 页面浏览器验收

| 字段 | 内容 |
| --- | --- |
| 目标 | 修掉“跑一次 integration 测试就往 `results/alpha_miner.db` 写入一条 strategy 记录”的隔离缺陷；补齐 Wiki 与 Manual Backtest 页面的真实浏览器验收 |
| 触发来源 | 浏览器验收 `/strategy` 时在 `strategy_backtests` 列表里发现 `label="test"`、`ran_at=2026-12-10T20:01:02`、`run_id=null` 的脏记录，时间正好落在本轮跑全量测试的时刻 |
| 涉及模块 | `test-harness`，`manual-runner`，`frontend-backtest`，`frontend-wiki-admin` |
| 复现方式 | `PYTHONPATH=src pytest tests -m "not external and not native"` 之后查询 `select count(*) from strategy_backtests` 会 +1；根因是 `tests/integration/test_manual_strategy_runner.py` 未隔离 cwd，`manual_runner._settings()` 把 `results/` 解析到仓库根目录 |
| 修改摘要 | ① 测试 `setUp()` 切到 `TemporaryDirectory` 并在 `addCleanup` 恢复 cwd；② 断言 payload 的 `strategy_id` 落在临时工作区的 `results/alpha_miner.db`（而不是仓库 DB）；③ 清理已污染的那 1 条记录与其 `results/strategies/` 文件（改动前已备份 `results/alpha_miner.db`） |
| 验证命令 | `PYTHONPATH=src pytest tests/integration/test_manual_strategy_runner.py -q`<br>`PYTHONPATH=src pytest tests -m "not external and not native" -q` 前后各查一次 `select count(*) from strategy_backtests`<br>`PYTHONPATH=src pytest -m native -q`；`PYTHONPATH=src pytest -m external -q` |
| 验证结果 | 集成测试 `1 passed`；全量测试前后 `strategy_backtests` 计数均为 `3557`（不再污染）；`-m native`：`9 passed, 7 skipped`（未编译 Rust 插件时按预期跳过）；`-m external`：`7 skipped, 0 failed`（无 RQ 凭证，按预期跳过）；另验证“会话级 env 沙箱”方案会破坏 14 个 chdir 型用例，故不采用（回退后全量仍 3539 passed） |
| 剩余风险 | 其它测试若走 `build_settings()` 的默认相对路径仍可能写入仓库目录；本轮只验证了 strategy/manual 路径 |
| 下一步 | 已尝试在 `tests/conftest.py` 里用 autouse fixture 强制 `AIMINER_RESULTS_DIR/DATA_DIR/LOG_DIR` 指向会话沙箱，但它与仓库既有的 `monkeypatch.chdir(tmp_path)` 隔离模式冲突（14 个用例失败），已回退；后续应改为给 `manual_runner`/`persistence` 增加显式 `db_path` 参数，让测试注入临时路径 |

### 2026-12-10 20:05 - 真实浏览器验收 + 全量失败 run 不再伪装 completed

| 字段 | 内容 |
| --- | --- |
| 目标 | 用真实浏览器验收 Web 工作台的 run 生命周期与日志流；同时修掉验收过程中发现的“全部子 agent 失败但 run 仍报 completed”缺陷 |
| 触发来源 | `improvement_plan.md` 队列中的“前端 Stop/Wiki/chart 手工验收”；浏览器验收时用已失效的 nilcloud key 起 run，发现 1 次 401 全失败 run 被标记为 completed |
| 涉及模块 | `swarm-manager`，`runtime-api`，`frontend-run-control`，`core/exceptions.py`，`manager.py` |
| 复现方式 | `uvicorn aiminer.api:app --port 8099` + 浏览器 `POST /api/swarm/runs`（`llm_provider=openai`，密钥已失效）→ 所有子 agent 抛 401，manifest 仍写 `status=completed`、`failure_reason=null`、`factor_count=0` |
| 修改摘要 | ① 新增 `core/exceptions.SwarmRunFailed`；② `PortfolioManager` 记录 `agent_errors`，在 `evaluate_and_combine` 之后由 `_detect_total_failure()` 判定“所有返回结果都是错误”，置 `failure_reason` 并在持久化前抛 `SwarmRunFailed`，使 API/CLI 以 `failed` 收尾（部分 agent 失败仍然放行）；③ 超时/取消导致结果为空的分支保持原语义，不误判为失败 |
| 验证命令 | `PYTHONPATH=src pytest tests/unit/test_manager_strategy_eval.py -q`<br>`PYTHONPATH=src pytest tests -m "not external and not native" -q`<br>`ruff check --no-cache src tests scripts`<br>真实环境：`uvicorn aiminer.api:app --port 8099` + `curl POST /api/swarm/runs`（失效 key）+ 浏览器 `http://127.0.0.1:8099/runs/<id>` |
| 验证结果 | 单测 `18 passed`（含新增 `test_run_swarm_raises_when_all_agents_fail`、`test_run_swarm_tolerates_partial_agent_failures`）；全量 `3539 passed`；ruff 干净；真实 API：run 状态 `running → failed`，`failure_reason="all 1 sub-agent(s) failed before evaluation: … 401 INVALID_API_KEY"`；浏览器 Run Detail 页显示 `failed` 徽标，Live Logs 通过 WebSocket 实时输出至 terminal `status failed` 事件 |
| 剩余风险 | ① 判定口径是“所有返回结果都带 error”，若 agent 返回空结果（无 error）仍算 completed；② 前端 Run Detail 页没有删除入口，只能在列表页删除（`showDelete` 仅列表页使用） |
| 下一步 | ① Run Detail 页补 Delete/重跑入口；② 把 `failure_reason` 展示到详情页头部（目前只在 manifest 与日志里） |

### 2026-12-10 20:00 - Web 工作台真实浏览器验收记录

| 字段 | 内容 |
| --- | --- |
| 目标 | 关闭 `improvement_plan.md` 中“Web Stop/Wiki/chart 手工验收”的 P0 空白 |
| 触发来源 | 计划的待真实环境复核清单 |
| 涉及模块 | `frontend-run-control`，`frontend-wiki-admin`，`runtime-api` |
| 复现方式 | `uvicorn aiminer.api:app --port 8099`（后端托管 `frontend/dist`），Firefox（pire-browser）访问 `http://127.0.0.1:8099` |
| 修改摘要 | 验收过程中把 swarm 启动表单里机器相关的默认值（`openai`/`gpt-6-astra`/nilcloud base URL/绝对 parquet 路径）改为留空 + placeholder，使 UI 默认沿用服务端 `.env`；后端 `SwarmConfig.llm_provider/llm_model` 默认改为 `None` |
| 验证命令 | 浏览器：打开 `/runs` → 填 `Iterations=1`、`Local Data Path` → 点 `Start Run` → 观察跳转 `/runs/<id>` 与 Live Logs；再打开 `/runs/<failed id>` |
| 验证结果 | ① `/runs` 列表与表单渲染正常，LLM Provider/Model/Base URL 为空并显示 placeholder（不再硬编码网关）；② 点击 `Start Run` 后前端跳转 `/runs/run_326f958a9beb`，`Stop Run` 按钮出现；③ Live Logs 显示 `Socket: open` 并实时追加 `[Sub-Agent] Initializing Role…` 等行；④ run 22 秒内自然 `completed`，按钮消失（终态无 Stop，行为正确）；⑤ 失败 run 详情页显示 `failed` 徽标与 terminal 日志事件；⑥ 验收产生的 4 个测试 run 已从 `results/swarm_runs/` 清理；⑦ `/wiki` 页面完整渲染：200 条索引分页、页面详情（metadata/hypothesis/IC/rank IC/review/backlinks）与 Obsidian Graph 的 Global/Local 视图；⑧ `/manual` 页面在真实浏览器里跑通一次因子回测（`Rank(Delta($close, 5))`，local futures panel，929 天）：指标 IC -0.0321 / RankIC -0.0363 / Sharpe -1.35，`Manual Backtest Curve` 图表渲染出 -59.16%（min -62.88%）与 961 行 daily_returns，历史列表新增 `browser-smoke` 条目；验收产物已删除（`results/manual`、`results/charts`） |
| 剩余风险 | ① 未逐页验收 Wiki/Mannual/Strategy/Ops 页面（本轮只覆盖 runs 与 run detail）；② 未在真实浏览器里对“运行中点击 Stop”做一次点击，因为 1 轮 run 在 22 秒内完成、40 轮 run 因 key 失效立即失败；Stop 链路仍由 `scripts/smoke_run_lifecycle.py` 在真实进程层覆盖 |
| 下一步 | 修复可用密钥后，用长 run（`--iterations 30`）在浏览器里点一次 Stop，确认 `Stopping…` → `stopped` 的 UI 文案 |



| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 LLM 生成动态窗口参数时进入 `evaluation_failed=True`，并减少 dry-run 标量输入导致的无效重试 |
| 触发来源 | 300 轮本地期货 swarm 运行到动量专家第 29 轮时，因 `Operator 'Ref' window must be a positive constant integer` 评估失败 |
| 涉及模块 | `factor-agent`，`dry-run`，`agents/factor_agent.py`，`core/alphaeval/rq_eval.py`，`tests/unit/test_factor_agent_json.py` |
| 复现方式 | 构造 `Mean($close, Sub($volume, 1))`、`Ref($close, Mean($volume, 20))`、`Corr(..., Mean(...))`、`Ts_Percentile(..., dynamic_window, dynamic_percentile)` 等动态窗口表达式 |
| 修改摘要 | FactorAgent 修复器将动态滚动窗口替换为安全常量默认值：`Ref/Delta=1`，常规滚动/相关窗口=20，`Ts_Percentile` 动态 percentile=50；RiceQuant dry-run 的 `Log` 先广播标量，避免 `'int' object has no attribute 'replace'` |
| 验证命令 | `python -m py_compile agents/factor_agent.py core/alphaeval/rq_eval.py` |
| 验证结果 | 通过 |
| 验证命令 | `pytest -q tests/unit/test_factor_agent_json.py` |
| 验证结果 | 通过，27 passed |
| 验证命令 | `pytest -q tests/unit/test_manager_strategy_eval.py tests/unit/test_strategy_agent_normalization.py tests/unit/test_factor_agent_json.py` |
| 验证结果 | 通过，89 passed |
| 验证命令 | `git diff --check` |
| 验证结果 | 通过，无输出 |
| 剩余风险 | 动态窗口会被降级成默认窗口，语义可能不完全等同于 LLM 原意；但能避免本地长跑被无效表达式污染为失败评估 |
| 下一步 | 重新启动 300 轮本地期货 swarm，继续监控 `evaluation_failed=True`、`simulated=True`、内存和内核日志 |

### 2026-12-10 18:55 - opencode-go/deepseek 接入、hermetic 测试隔离、换手成本口径统一、TUI 打包修复

| 字段 | 内容 |
| --- | --- |
| 目标 | 按用户要求把 LLM 网关切到 pi 的 `opencode-go` + `deepseek-v4.1-flash`；同时清掉本机可复现的 114 个 unit 失败、补齐真实环境 smoke，并修掉本轮发现的高风险缺陷 |
| 触发来源 | 用户指令“API 使用 pi 里面的 opencodego 里面的 deepseek” + 用户 shell 环境变量污染导致的 unit 失败 + `improvement_plan.md` 优先级队列 P0（run lifecycle 真实环境复核） |
| 涉及模块 | `llm-gateway`、`settings`、`tui`、`package-layout`、`evaluator-rq`、`strategy-core`、`local-data`、`embedding`、`data-contract`、`docs`、`scripts` |
| 复现方式 | 1) `pytest tests/unit -m "unit and not external and not native"` 在用户 shell 下 114 failed；2) `build_settings()` 里 `AIMINER_LLM_PROVIDER=openai` 覆盖 `.env`；3) `python -m aiminer.tui` 在非仓库根目录启动报 `StylesheetError: unable to read CSS file`；4) `python -m aiminer.main --llm-provider opencode-go` 报 invalid choice；5) 未提交改动把首日建仓成本计入 turnover，但 3 个已提交测试仍断言首日为 0 |
| 修改摘要 | ① `core/llm.py`：新增 opencode 网关必需的 `x-opencode-session` 请求头（可用 `OPENCODE_SESSION_ID` 固定）、`reasoning_effort` 真正下发（此前被静默丢弃）并仅对支持的 provider 生效；② `core/settings.py`：`OPENCODE_API_KEY` 纳入 provider key 解析，新增 `_provider_base_url_env()` 使 `OPENAI_BASE_URL` 不再污染非 openai provider；③ `.env`/`.env.example`：切到 `opencode-go` + `deepseek-v4.1-flash` + `AIMINER_LLM_REASONING_EFFORT=high`，并记录 `OPENCODE_API_KEY`/`OPENCODE_GO_BASE_URL`；④ `tests/conftest.py`：autouse `hermetic_environment` fixture 清除 ambient `AIMINER_*`、provider key 与 base URL（可用 `AIMINER_TEST_ALLOW_AMBIENT_ENV=1` 关闭），修掉 80 个参数矩阵失败；⑤ `pyproject.toml`/`requirements*.txt`：声明 `pyarrow`（polars 引擎 `to_pandas()` 与 pandas parquet 必需），修掉 27 个 cross-engine 与 1 个 local-data 失败；⑥ turnover 口径：代码三处（rq_eval、FixedCost/Participation impact model、strategy、futures_exec）统一为“从空仓开始计交易量”，同步更新 3 个测试断言；⑦ `tui.tcss` 移入包内并新增 `[tool.setuptools.package-data]`，`resolve_tui_css_path()` 支持 `AIMINER_TUI_CSS`、包内、仓库根三级回退，缺失时不再崩溃；`aiminer-tui` 增加 `--help`；⑧ `main.py` 的 `--llm-provider`/`--embedding-provider`/`--llm-reasoning-effort` 改为引用 `SUPPORTED_*` 常量（此前 `opencode-go` 无法通过 CLI 选择）；⑨ 环境依赖型测试改为 `importorskip`/跳过（textual、ruff）；⑩ `core/embeddings.py` 新增 `resolve_embedding_device()`：`use_gpu=True` 但无 CUDA 时降级到 CPU 并告警；⑪ `core/data_contract.py` 日期 gap 检测改为 `errors="coerce"` + `dropna`，时区感知索引不再炸；⑫ 新增 `scripts/smoke_run_lifecycle.py`（默认不发送 llm 字段，验证服务端从 settings/.env 解析；`--pin-llm-fields` 覆盖显式下发路径）；⑬ `SwarmConfig.llm_provider/llm_model` 默认值从硬编码 `kimi`/`kimi-k2-turbo-preview` 改为 `None`，并新增 `llm_model`/`llm_base_url` 空白归一化校验，避免 API/Web 静默覆盖运维配置；⑭ 前端 swarm 启动表单去掉机器相关默认值（`openai`/`gpt-6-astra`/nilcloud base URL/绝对 parquet 路径），改为留空表示沿用服务端配置并加 placeholder；⑮ `routers/common.py` 的 `swarm` 日志时间戳与 `_now_iso()` 从 `datetime.utcnow()` 切到 `utc_now()`；⑯ README 新增 OpenCode Go 网关用法与 hermetic 测试说明 |
| 验证命令 | `python -m pip install pytest pytest-asyncio cvxpy scipy pyarrow textual textual-plotext ruff`（补齐本机缺失依赖）<br>`PYTHONPATH=src pytest tests/unit -m "unit and not external and not native" -q`<br>`PYTHONPATH=src pytest tests -m "not external and not native" -q`<br>`ruff check --no-cache src tests scripts`<br>`PYTHONPATH=src python scripts/verify_ci_matrix.py`<br>`cd frontend && npm run build && npm test`<br>`PYTHONPATH=src python scripts/smoke_run_lifecycle.py --local-data-path data/cache/cn_futures_dominant_1d.parquet`<br>`PYTHONPATH=src python -m aiminer.main --iterations 1 --mode ricequant --data-backend local --engine pandas --market-profile futures --local-data-path ...`（`AIMINER_RESULTS_DIR`/`AIMINER_DATA_DIR`/`AIMINER_LOG_DIR` 指向 `/tmp` 隔离）<br>`python -m py_compile src/aiminer/{main,manager,api,tui}.py src/aiminer/core/{llm,settings}.py scripts/smoke_run_lifecycle.py`<br>`git diff --check` |
| 验证结果 | ① hermetic unit：`3515 passed, 1 skipped`（修复前 114 failed）；② 全量非 external：`3534 passed, 7 skipped, 9 deselected`；③ ruff：`All checks passed`；④ `verify_ci_matrix.py`：`[SUCCESS] All matrix and CI integrity checks passed`；⑤ 前端 `npm run build` 通过（Monaco chunk 警告为已知非阻塞），`npm test` 13 passed；⑥ 真实 uvicorn smoke：`SMOKE PASS: start -> logs -> stop -> delete lifecycle verified`（llm=opencode-go/deepseek-v4.1-flash，stop 后 `ending status=stopped`、日志出现 terminal `stopped` 事件、DELETE 后 404）；⑦ 真实单轮研究 run 完整跑通：生成假设 → 因子表达式 → REAL 回测（`is_simulated` 未置位，IC 0.0004 / RankIC 0.0037 / Sharpe -0.62 / turnover 0.1552）→ StrategyCritic 评审与改进建议，产物写入 `/tmp/aiminer-e2e`，仓库 `results/` 未被污染；⑧ 生命周期冒烟在两种模式下均通过：默认（服务端解析 `opencode-go/deepseek-v4.1-flash`）与 `--pin-llm-fields`（显式下发）；⑨ 现网进程检查：smoke 结束后无残留 `aiminer`/`uvicorn` 进程；⑩ `git diff --check` 仅剩 1 处历史 EOF 空行，已修 |
| 剩余风险 | ① `mean_turnover` 现在包含首日建仓（更保守、与成本一致），跨版本对比历史 turnover 数字会偏高约 1/N；② reasoning_effort 目前只下发 openai/opencode-go/opencode/openrouter，其它 provider 仍忽略（会打 debug 日志）；③ 真实 run 只覆盖单 agent + 本地 futures panel，未覆盖 qlib/RiceQuant 外部后端与并行 swarm 长跑；④ `opencode-go` 网关依赖 `x-opencode-session`，第三方若换用纯 OpenAI 兼容网关需确认不拒绝该头；⑤ 26 处 `except Exception: pass` 仍是静默降级（建议后续改为 debug 日志）；⑥ `results/` 目录已达 4.1GB，属历史产物治理问题，未在本轮处理 |
| 下一步 | ① 用 `scripts/smoke_run_lifecycle.py` 接入 CI 的 workflow_dispatch（manual）job；② 把 `except Exception: pass` 逐步替换为可观测降级；③ 为 `results/` 增加归档/清理脚本与 dry-run；④ 前端 Monaco chunk 拆分（`output.manualChunks`） |

### 2026-04-29 11:05 - 禁用 Chroma 词法降级

| 字段 | 内容 |
| --- | --- |
| 目标 | 在当前环境 Chroma Rust binding 会原生崩溃时，提供完全绕开 Chroma 的稳定长跑路径 |
| 触发来源 | process 与 thread 两种并行后端均出现 `chromadb_rust_bindings.abi3.so` / `tokio-runtime` segfault |
| 涉及模块 | `rag`，`wiki`，`core/rag.py`，`core/wiki.py` |
| 复现方式 | 使用 `--parallel --swarm-executor thread` 运行，启动阶段 Chroma 初始化/检索触发内核 segfault，进程 code 1 退出 |
| 修改摘要 | 新增 `AIMINER_DISABLE_CHROMA=1` 路径；RAG 使用本地 markdown/rst/txt chunk 的词法检索和内存经验缓存；Wiki 继续写 markdown，检索改用 vault 文件词法搜索并跳过 Chroma shadow index |
| 验证命令 | `python -m py_compile core/rag.py core/wiki.py manager.py agents/summary_agent.py core/alphaeval/rq_eval.py`；`pytest -q tests/test_rag.py tests/unit/test_wiki_resilience.py tests/unit/test_rag_readiness.py tests/unit/test_manager_strategy_eval.py`；`AIMINER_DISABLE_CHROMA=1 python - <<'PY'\nfrom core.rag import RAGModule\nfrom core.wiki import LLMWiki\nr = RAGModule(docs_dir='data/rag_docs', embedding_provider='glm')\nw = LLMWiki(embedding_provider='glm')\nprint(type(r.retrieve('momentum', 1)).__name__)\nprint(w.retrieve('momentum', 1)[:20])\nPY`；`pytest -q tests/unit`；`git diff --check` |
| 验证结果 | 通过；相关测试 22 passed，禁用 Chroma smoke 输出 `str` 和 Wiki 内容，完整 unit 2754 passed，diff check 无输出 |
| 剩余风险 | 词法检索质量弱于向量检索；但能规避当前 Chroma 原生崩溃，适合作为本次 300 轮稳定运行配置 |
| 下一步 | 以 `AIMINER_DISABLE_CHROMA=1 --swarm-executor thread` 重启完整 300 轮 |

### 2026-04-29 10:55 - Matplotlib headless 后端

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 thread executor 下 matplotlib 使用 Tk 后端导致 `main thread is not in main loop` |
| 触发来源 | thread 并行长跑中出现 `tkinter Image.__del__` 和 `Variable.__del__` ignored exception |
| 涉及模块 | `plotting`，`manager.py`，`agents/summary_agent.py`，`core/alphaeval/rq_eval.py` |
| 复现方式 | `--swarm-executor thread` 运行到回测图表/策略图表生成阶段，Tk 对象在非主线程析构 |
| 修改摘要 | 在入口设置 `MPLBACKEND=Agg`；SummaryAgent 和 RiceQuantEval 在导入 pyplot 前强制 `matplotlib.use("Agg", force=True)` |
| 验证命令 | `python -m py_compile manager.py agents/summary_agent.py core/alphaeval/rq_eval.py`；`pytest -q tests/unit/test_manager_strategy_eval.py tests/test_summary_agent.py tests/integration/test_manual_strategy_runner.py`；`python - <<'PY'\nimport matplotlib\nimport manager\nprint(matplotlib.get_backend())\nPY`；`pytest -q tests/unit`；`git diff --check` |
| 验证结果 | 通过；相关测试 18 passed，后端输出 `Agg`，完整 unit 2754 passed，diff check 无输出 |
| 剩余风险 | 只覆盖项目内 matplotlib 入口；若第三方库内部自行切换 GUI 后端，需要继续观察运行日志 |
| 下一步 | 重新启动 thread 并行 300 轮，并确认不再出现 Tk ignored exception |

### 2026-04-29 10:45 - Swarm thread 并行后端

| 字段 | 内容 |
| --- | --- |
| 目标 | 在 Chroma Rust binding 多进程不稳定时，仍保留 swarm 并行能力并避免 `ProcessPool` worker 原生崩溃 |
| 触发来源 | 加全局 Chroma 锁后仍出现 `tokio-runtime` 线程 segfault，说明 Chroma 后台线程跨进程共享持久库仍不安全 |
| 涉及模块 | `manager`，`manager.py`，`tests/unit/test_manager_strategy_eval.py` |
| 复现方式 | 使用原 4 角色 `--parallel` 命令，内核日志继续出现 `chromadb_rust_bindings.abi3.so` segfault，主流程恢复为 0 结果 |
| 修改摘要 | 新增 `--swarm-executor {process,thread}` / `AIMINER_SWARM_EXECUTOR`；thread 模式使用 `ThreadPoolExecutor` 并行运行 agent，避免多进程 Chroma；保留 process 模式和破损恢复 |
| 验证命令 | `python -m py_compile manager.py tests/unit/test_manager_strategy_eval.py core/chroma_lock.py core/rag.py core/wiki.py`；`pytest -q tests/unit/test_manager_strategy_eval.py`；`pytest -q tests/unit`；`git diff --check` |
| 验证结果 | 通过；manager 相关 15 passed，完整 unit 2754 passed，diff check 无输出 |
| 剩余风险 | thread 模式下 CPU 密集段并行度弱于 process 模式，但 LLM/API 等 I/O 阶段仍并行；真实 300 轮需要继续观察 qlib/thread 安全性 |
| 下一步 | 用 `--parallel --swarm-executor thread --disable-early-stop --swarm-global-timeout-seconds 0` 重跑完整 300 轮 |

### 2026-04-29 10:35 - ChromaDB 跨进程互斥

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免并行 worker 同时访问 Chroma/RAG/Wiki 持久库时触发 `chromadb_rust_bindings.abi3.so` segfault |
| 触发来源 | 重启 300 轮 swarm 后，内核日志出现 `tokio-runtime-w ... segfault ... chromadb_rust_bindings.abi3.so`，主流程捕获为 `BrokenProcessPool` |
| 涉及模块 | `rag`，`wiki`，`core/chroma_lock.py`，`core/rag.py`，`core/wiki.py` |
| 复现方式 | 4 个并行子进程几乎同时初始化 RAG/Wiki ChromaDB，2 个 tokio runtime worker 在线程级崩溃 |
| 修改摘要 | 新增全局 advisory file lock；RAG/Wiki 的 Chroma init/query/upsert/add/get 全部串行化，保留 LLM 和回测并行 |
| 验证命令 | `python -m py_compile core/chroma_lock.py core/rag.py core/wiki.py manager.py`；`pytest -q tests/test_rag.py tests/unit/test_wiki_resilience.py tests/unit/test_rag_readiness.py tests/unit/test_manager_strategy_eval.py`；`pytest -q tests/unit`；`git diff --check` |
| 验证结果 | 通过；相关测试 21 passed，完整 unit 2753 passed，diff check 无输出 |
| 剩余风险 | Chroma 调用被串行化会降低 RAG/Wiki 检索吞吐；真实 300 轮仍需观察是否有单进程 Chroma 原生崩溃 |
| 下一步 | 重新启动完整 300 轮本地期货 swarm，并监控内核日志、worker RSS 和 checkpoint 恢复路径 |

### 2026-04-29 10:27 - 并行进程池破损恢复

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 `ProcessPoolExecutor` 中 worker 被异常终止后，主流程只打印普通异常并以异常码退出 |
| 触发来源 | 300 轮本地期货 swarm 运行中出现 `A process in the process pool was terminated abruptly while the future was running or pending.`，随后主进程退出 |
| 涉及模块 | `manager`，`manager.py`，`tests/unit/test_manager_strategy_eval.py` |
| 复现方式 | 单测模拟 `future.result()` 抛出 `BrokenProcessPool`，并预写 agent checkpoint |
| 修改摘要 | 增加进程池破损识别；破损时取消剩余 future、终止进程池、用 checkpoint 恢复已完成 agent 结果；checkpoint 恢复日志区分 timeout 和 worker failure |
| 验证命令 | `python -m py_compile manager.py tests/unit/test_manager_strategy_eval.py`；`pytest -q tests/unit/test_manager_strategy_eval.py`；`pytest -q tests/unit`；`git diff --check` |
| 验证结果 | 通过；manager 相关 14 passed，完整 unit 2753 passed，diff check 无输出 |
| 剩余风险 | 如果 worker 被系统级信号杀掉，代码能有序恢复和释放池，但真实 300 轮是否还有资源峰值仍需继续跑实测 |
| 下一步 | 重启 300 轮 swarm，继续观察 worker RSS、swap 和是否再次出现进程池破损 |

### 2026-04-29 10:05 - StrategyAgent mixed/hybrid 模式归一化

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 LLM 生成 `strategy_mode="mixed"` 或 hybrid 类别时被 `StrategyConfig` 枚举校验跳过 |
| 触发来源 | 300 轮本地期货 swarm 运行中出现 `[StrategyAgent] Skipping LLM candidate 'futures_hybrid_factor'` |
| 涉及模块 | `strategy-agent`，`agents/strategy_agent.py`，`tests/unit/test_strategy_agent_normalization.py` |
| 复现方式 | 日志中 `strategy_mode` 为 `mixed`，但 `StrategyConfig.strategy_mode` 只允许 `cross_sectional` 或 `time_series` |
| 修改摘要 | 将 `mixed/hybrid/hybrid_factor/futures_hybrid_factor/combined` 等模式作为市场默认策略模式别名；期货归一为 `time_series`，股票归一为 `cross_sectional` |
| 验证命令 | `python -m py_compile agents/strategy_agent.py tests/unit/test_strategy_agent_normalization.py`；`pytest -q tests/unit/test_strategy_agent_normalization.py`；`pytest -q tests/unit`；`git diff --check` |
| 验证结果 | 通过；策略归一化 47 passed，完整 unit 2752 passed，diff check 无输出 |
| 剩余风险 | LLM 仍可能发明新的策略模式别名，需要运行中继续按校验日志捕获并补充 |
| 下一步 | 重启 300 轮 swarm，继续观察是否还有新的候选参数组合被跳过 |

### 2026-04-29 09:23 - FactorAgent LLM JSON 解析失败重试

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 LLM 偶发输出坏 JSON 时，`factor_agent` 节点直接返回 `error` 并中断子代理 |
| 触发来源 | 300 轮无早停长跑中，波动率专家在实现 `Volume-Price Divergence Reversal Factor` 时出现 `Unparseable LLM JSON response` |
| 涉及模块 | `agents/factor_agent.py`，`tests/unit/test_factor_agent_json.py` |
| 复现方式 | 构造形式化成功、第一次 implementation JSON 缺少冒号、第二次 implementation 成功的 LLM 响应序列 |
| 修改摘要 | 形式化 JSON 解析/校验失败最多重试 2 次；实现阶段 JSON 解析/校验失败进入原有 self-correction retry；形式化连续失败时返回受控 invalid factor 而不是节点 `error` |
| 验证命令 | `python -m py_compile agents/factor_agent.py tests/unit/test_factor_agent_json.py` |
| 验证结果 | 通过 |
| 验证命令 | `pytest -q tests/unit/test_factor_agent_json.py` |
| 验证结果 | 通过，22 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2751 passed |
| 剩余风险 | LLM 仍可能连续多次返回不可解析 JSON；这种情况会作为 invalid factor 进入评估失败路径，长跑继续按实际日志判断是否需要更强 JSON repair |
| 下一步 | 重启 300 轮无早停长跑，继续监控 `FactorAgent` node error、`evaluation_failed`、simulated fallback 和内存 |

### 2026-04-29 09:08 - Strategy mode threshold/MA cross 归一化

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 LLM 将入场规则或均线规则写入 `strategy_mode` 时，策略候选全部校验失败并回落模板 |
| 触发来源 | 300 轮无早停长跑中，动量专家候选因 `strategy_mode='signal_threshold'/'quantile_threshold'/'ma_cross'` 不是合法枚举而被跳过 |
| 涉及模块 | `agents/strategy_agent.py`，`tests/unit/test_strategy_agent_normalization.py` |
| 复现方式 | 构造 `signal_threshold`、`quantile_threshold`、`ma_cross` 三类 futures 候选，旧逻辑不能归一到 `time_series` |
| 修改摘要 | 将 threshold/quantile threshold/MA cross/crossover 类策略模式别名加入上下文依赖归一化；futures 默认归一到 `time_series`，股票默认归一到 `cross_sectional` |
| 验证命令 | `pytest -q tests/unit/test_strategy_agent_normalization.py` |
| 验证结果 | 通过，46 passed |
| 验证命令 | `python -m py_compile agents/strategy_agent.py` |
| 验证结果 | 通过 |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2749 passed |
| 验证命令 | `git diff --check` |
| 验证结果 | 通过，无输出 |
| 剩余风险 | LLM 仍可能发明新的 strategy_mode 标签；长跑继续按实际日志补别名 |
| 下一步 | 重启 300 轮无早停长跑，继续监控 strategy candidate skip、simulated fallback、evaluation_failed 和内存 |

### 2026-04-29 08:48 - Strategy mode breakout 归一化

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 LLM 输出 `strategy_mode="breakout"` 时策略候选被 `StrategyConfig` 校验跳过 |
| 触发来源 | 300 轮无早停长跑中 `volume_confirmed_breakout` 候选因 `strategy_mode='breakout'` 不是合法枚举而被跳过 |
| 涉及模块 | `agents/strategy_agent.py`，`tests/unit/test_strategy_agent_normalization.py` |
| 复现方式 | 构造 `strategy_mode="breakout"` 的 futures/stock 候选，旧逻辑不能归一到 `time_series`/`cross_sectional` |
| 修改摘要 | 将 `breakout/breakout_strategy/breakout_signal/breakout_momentum/volume_breakout/volume_confirmed_breakout` 加入上下文依赖别名；futures 默认归一到 `time_series`，股票默认归一到 `cross_sectional` |
| 验证命令 | `pytest -q tests/unit/test_strategy_agent_normalization.py` |
| 验证结果 | 通过，45 passed |
| 验证命令 | `python -m py_compile agents/strategy_agent.py` |
| 验证结果 | 通过 |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2748 passed |
| 验证命令 | `git diff --check` |
| 验证结果 | 通过，无输出 |
| 剩余风险 | LLM 仍可能发明新的 strategy_mode 标签；后续长跑继续按实际日志补别名 |
| 下一步 | 重启 300 轮无早停长跑，继续监控 strategy candidate skip、simulated fallback、evaluation_failed 和内存 |

### 2026-04-29 08:39 - 多参数二元因子算子归一化

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 LLM 生成 `Add/Sub/Mul/Div/Max/Min` 等二元算子的 3+ 参数形式时通过静态校验、却在 RiceQuant dry-run 中失败 |
| 触发来源 | 300 轮无早停长跑中统计套利因子最终 `evaluation_failed=True`，错误为 `RiceQuantEval.dry_run.<locals>.<lambda>() takes 2 positional arguments but 3 were given` |
| 涉及模块 | `agents/factor_agent.py`，`core/alphaeval/rq_eval.py`，`tests/unit/test_factor_agent_json.py` |
| 复现方式 | 新增 `Div($close, $open, $volume)` 静态校验回归；新增多参数算术表达式自动折叠测试；新增 `Count($close, 20)` dry-run 回归 |
| 修改摘要 | FactorAgent 将常见多参数二元算子左折叠为嵌套二元调用，并对未修复二元算子严格要求 2 个位置参数；`Count` 的真实评估和 dry-run 支持 `Count(df, n)` |
| 验证命令 | `pytest -q tests/unit/test_factor_agent_json.py` |
| 验证结果 | 通过，20 passed |
| 验证命令 | `python -m py_compile agents/factor_agent.py core/alphaeval/rq_eval.py` |
| 验证结果 | 通过 |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2747 passed |
| 验证命令 | `git diff --check` |
| 验证结果 | 通过，无输出 |
| 剩余风险 | 比较算子 3+ 参数仍选择拒绝而不是猜测链式语义；如果 LLM 反复输出该类比较表达式，需再增加有明确语义的归一化 |
| 下一步 | 重启 300 轮无早停长跑，继续监控 `evaluation_failed=True`、simulated fallback 和内存 |

### 2026-04-29 08:14 - Strategy mode simple/composite 归一化

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 LLM 输出 `strategy_mode="simple"` 或 `strategy_mode="composite"` 时策略候选全部被跳过 |
| 触发来源 | 300 轮无早停长跑中出现 3 个 LLM strategy candidate 因 `strategy_mode` 为 `simple/composite` 未映射到合法枚举而被跳过，随后回退模板 |
| 涉及模块 | `agents/strategy_agent.py`，`tests/unit/test_strategy_agent_normalization.py` |
| 复现方式 | 构造模板名含 `_ts_`/`_cs_` 且 `strategy_mode` 为 `simple/composite` 的候选，旧逻辑不能从模板名推断 time_series/cross_sectional |
| 修改摘要 | `_strategy_mode_hint` 支持 `_ts_/_cs_` 和 `*_ts/*_cs` 模板名提示；`simple/composite/generated/generic` 模式按模板提示或市场默认归一 |
| 验证命令 | `pytest -q tests/unit/test_strategy_agent_normalization.py` |
| 验证结果 | 通过，44 passed |
| 验证命令 | `python -m py_compile agents/strategy_agent.py` |
| 验证结果 | 通过 |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2744 passed |
| 验证命令 | `git diff --check` |
| 验证结果 | 通过，无输出 |
| 剩余风险 | LLM 仍可能发明新的 strategy_mode 标签；后续长跑继续按确定日志补映射 |
| 下一步 | 重启 300 轮无早停长跑，继续监控 skip/fallback/simulated/evaluation_failed 和内存 |

### 2026-04-29 08:00 - 结构化 selection_rule 归一化

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 LLM 将 `selection_rule` 返回为 dict 时 StrategyAgent 直接回退模板策略 |
| 触发来源 | 300 轮无早停长跑中出现 `[StrategyAgent] Falling back to templates`，原因是 `selection_rule` 收到 `{method: rolling_rank, long_threshold: ..., short_threshold: ...}` 这类结构化对象 |
| 涉及模块 | `schemas/messages.py`，`agents/strategy_agent.py`，`tests/unit/test_strategy_output_schema.py`，`tests/unit/test_strategy_agent_normalization.py` |
| 复现方式 | 构造结构化 `selection_rule`，旧 schema 期望 string 并在进入 StrategyAgent 归一化前失败 |
| 修改摘要 | schema 允许 `selection_rule` 为字符串或 dict；StrategyAgent 将结构化规则中的 method、阈值和 top/bottom 数量拆解并合并到标准字段；新增 rolling rank 相关别名映射 |
| 验证命令 | `pytest -q tests/unit/test_strategy_agent_normalization.py tests/unit/test_strategy_output_schema.py` |
| 验证结果 | 通过，50 passed |
| 验证命令 | `python -m py_compile agents/strategy_agent.py schemas/messages.py` |
| 验证结果 | 通过 |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2743 passed |
| 验证命令 | `git diff --check` |
| 验证结果 | 通过，无输出 |
| 剩余风险 | LLM 仍可能输出未知结构化键；后续长跑如出现新的确定形态继续补映射 |
| 下一步 | 重新启动 300 轮无早停长跑并监控是否仍有模板回退、skip、模拟指标或真实评估失败 |

### 2026-04-29 07:50 - cross-sectional rank percentile 规则归一化

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 LLM 输出 `selection_rule="cross-sectional rank percentile"` 时策略候选被枚举校验跳过 |
| 触发来源 | 300 轮无早停长跑中出现 `[StrategyAgent] Skipping LLM candidate 'price_volume_divergence_cross_sectional'`，错误为 `selection_rule` 不在允许枚举 |
| 涉及模块 | `agents/strategy_agent.py`，`tests/unit/test_strategy_agent_normalization.py` |
| 复现方式 | 构造 `selection_rule="cross-sectional rank percentile"` 的截面候选，旧逻辑不能映射到合法 `threshold` |
| 修改摘要 | 将 `cross_sectional_rank_percentile/quantile`、`cross_sectional_ranking_percentile/quantile`、`cs_rank_percentile/quantile` 等别名归一为 `threshold` |
| 验证命令 | `pytest -q tests/unit/test_strategy_agent_normalization.py` |
| 验证结果 | 通过，42 passed |
| 验证命令 | `python -m py_compile agents/strategy_agent.py` |
| 验证结果 | 通过 |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2741 passed |
| 验证命令 | `git diff --check` |
| 验证结果 | 通过，无输出 |
| 剩余风险 | 仍可能有新的自然语言 selection_rule 别名未覆盖；继续以真实长跑日志为准补确定性映射 |
| 下一步 | 重新启动 300 轮无早停长跑并监控是否还有 StrategyConfig skip |

### 2026-04-29 07:42 - 中文截面选股规则归一化

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免长跑中 LLM 输出中文自然语言 `selection_rule` 时，策略候选被 `StrategyConfig` 枚举校验跳过 |
| 触发来源 | 300 轮无早停长跑中出现 `[StrategyAgent] Skipping LLM candidate '波动率扩张截面多空'`，错误为 `selection_rule` 不是 `top_n/bottom_n/top_bottom_n/threshold` |
| 涉及模块 | `agents/strategy_agent.py`，`tests/unit/test_strategy_agent_normalization.py` |
| 复现方式 | 构造 `selection_rule="选择因子值最高的20%品种做多，因子值最低的20%品种做空"`，旧逻辑不能映射到 `top_bottom_n` |
| 修改摘要 | 在策略选择规则归一化中增加中文 top/bottom 启发式：`最高/较高/做多/多头` 映射 top 侧，`最低/较低/做空/空头` 映射 bottom 侧；两侧同时出现时截面策略归一为 `top_bottom_n`，时序策略仍归一为 `threshold` |
| 验证命令 | `pytest -q tests/unit/test_strategy_agent_normalization.py` |
| 验证结果 | 通过，41 passed |
| 验证命令 | `python -m py_compile agents/strategy_agent.py` |
| 验证结果 | 通过 |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2740 passed |
| 验证命令 | `git diff --check` |
| 验证结果 | 通过，无输出 |
| 剩余风险 | 中文自然语言仍可能出现未覆盖的行业口径或排序描述；后续长跑若再出现 StrategyConfig skip，继续按真实日志补确定性别名 |
| 下一步 | 重新启动 300 轮无早停长跑并继续监控策略候选跳过、模拟回退、评估失败和内存 |

### 2026-04-29 07:33 - rolling 算子缺省窗口自动修复

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免长跑中 LLM 输出 `Mean(x)` 这类缺少窗口的 rolling 表达式，导致因子重试耗尽并进入 `evaluation_failed=True` |
| 触发来源 | 300 轮无早停长跑中基本面套利专家因子在 2 次重试后失败：`Operator 'Mean' requires at least 2 arguments, but got 1.` |
| 涉及模块 | `agents/factor_agent.py`，`tests/unit/test_factor_agent_json.py` |
| 复现方式 | 构造 `Rank(Mean($close))`、`Rank(Add(Delta($volume), Ref($close)))`、`Rank(Med($volume))`、`Rank(Corr($close, $volume))` 等缺省参数表达式，旧逻辑无法补齐窗口或别名 |
| 修改摘要 | 在 FactorAgent 通用 arity repair 中补齐常见 rolling 默认窗口：`Mean/Std/Median/EMA/WMA/Sum/Ts_*` 默认 20，`Ref/Delta` 默认 1，`Corr/Cov` 缺窗口默认 20；同时将 `Med` 归一为 `Median`，将一元 `Add/Mul` 退化为其唯一参数 |
| 验证命令 | `pytest -q tests/unit/test_factor_agent_json.py` |
| 验证结果 | 通过，17 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2739 passed |
| 剩余风险 | 默认窗口是工程降级策略，语义可能偏离 LLM 原意；后续长跑若出现其它缺省/别名算子，继续按真实失败日志补确定性修复 |
| 下一步 | 重新启动 300 轮无早停长跑并继续监控 `evaluation_failed=True`、`simulated=True` 和内存 |

### 2026-04-29 07:02 - 策略 multi_asset/signal 别名归一化

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免长跑中 LLM 候选输出 `strategy_mode=multi_asset`、`selection_rule=signal` 时被 schema 跳过 |
| 触发来源 | 300 轮无早停长跑中出现 `[StrategyAgent] Skipping LLM candidate 'sharpe_acceleration_zscore_multi'`，错误为 `multi_asset/signal` 不在枚举 |
| 涉及模块 | `agents/strategy_agent.py`，`tests/unit/test_strategy_agent_normalization.py` |
| 复现方式 | 构造真实候选 `template_name=sharpe_acceleration_zscore_multi, strategy_mode=multi_asset, selection_rule=signal`，旧逻辑无法归一化 |
| 修改摘要 | 将通用 `multi_asset/multi_instrument/portfolio/cross_asset` 模式按 hint 或市场默认归一化；将 `signal/signals/signal_based/factor_signal` selection rule 归一化为 `threshold` |
| 验证命令 | `python -m py_compile agents/strategy_agent.py` |
| 验证结果 | 通过 |
| 验证命令 | `pytest -q tests/unit/test_strategy_agent_normalization.py` |
| 验证结果 | 通过，40 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2735 passed |
| 剩余风险 | LLM 仍可能创造新的策略族名或 selection rule；长跑继续按实际跳过日志补确定性别名 |
| 下一步 | 重启 300 轮无早停长跑并继续监控 StrategyAgent 跳过日志 |

### 2026-04-29 06:58 - 因子横截面算子参数与 rolling window 校验

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 `CSZScore(..., n)` 和动态 rolling window 表达式绕过 FactorAgent 校验后在后端计算阶段失败 |
| 触发来源 | 300 轮无早停长跑中，基本面套利专家出现 `CSZScore() takes 1 positional argument but 2 were given`，导致 `evaluation_failed=True` |
| 涉及模块 | `agents/factor_agent.py`，`tests/unit/test_factor_agent_json.py` |
| 复现方式 | 使用真实失败表达式本地校验；旧逻辑会让 `CSZScore(x, 3)` 和 `Mean(x, Sub(...))` 进入后端，后端才报错 |
| 修改摘要 | AST 修复阶段将 `CSZScore/GroupNeutral/Percentile(x, n)` 裁剪为单参数；校验阶段强制一元横截面/数学算子参数数正确，并要求 `Mean/Std/Sum/Ref/Delta/Ts_*`、`Corr/Cov/Ts_Percentile` 的窗口参数为常量整数 |
| 验证命令 | `python -m py_compile agents/factor_agent.py` |
| 验证结果 | 通过 |
| 验证命令 | `pytest -q tests/unit/test_factor_agent_json.py` |
| 验证结果 | 通过，13 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2734 passed |
| 剩余风险 | 动态窗口错误现在会反馈给 LLM 重试；若 LLM 连续给出无法修复的结构，仍会被标记为无效轮次，但不会再进入后端才失败 |
| 下一步 | 重启 300 轮无早停长跑并继续观察是否还有最终 `evaluation_failed=True` |

### 2026-04-29 06:53 - 因子 If 指示函数缺参修复

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免长跑中 LLM 将条件指示函数写成 `If(cond)` 或 `If(cond, value)` 时，最终进入 `evaluation_failed=True` |
| 触发来源 | 300 轮无早停长跑中，统计套利专家出现 `Operator 'If' requires 3 arguments, but got 1`，后端评估被跳过 |
| 涉及模块 | `agents/factor_agent.py`，`tests/unit/test_factor_agent_json.py` |
| 复现方式 | 构造 `Sum(If(Greater($close, Ref($close, 1))), 20)` 与 `Sum(If(Greater($close, Ref($close, 1)), $volume), 20)`，旧逻辑只能让 LLM 重试 |
| 修改摘要 | AST 修复阶段将 `If(cond)` 归一为 `If(cond, 1, 0)`，将 `If(cond, value)` 归一为 `If(cond, value, 0)`；合法三参数 If 不变，修复后仍经过白名单、签名检查和 dry-run |
| 验证命令 | `python -m py_compile agents/factor_agent.py` |
| 验证结果 | 通过 |
| 验证命令 | `pytest -q tests/unit/test_factor_agent_json.py` |
| 验证结果 | 通过，10 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2731 passed |
| 剩余风险 | 如果 LLM 生成的 `If` 条件本身不是布尔比较，修复只保证语法可执行，不保证该因子有研究价值；真实长跑继续监控 |
| 下一步 | 重启 300 轮无早停长跑并继续观察是否还有最终 `evaluation_failed=True` |

### 2026-04-29 06:44 - 因子尾部多余括号本地修复

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免长跑中 LLM 生成尾部多余右括号时，因子连续重试后仍进入 `evaluation_failed=True` |
| 触发来源 | 300 轮无早停长跑中，动量专家出现 `Unbalanced parentheses: extra closing ')'`，后端评估被跳过 |
| 涉及模块 | `agents/factor_agent.py`，`tests/unit/test_factor_agent_json.py` |
| 复现方式 | 构造 `Rank($close))`，旧逻辑只修缺失右括号，不会裁剪尾部多余右括号 |
| 修改摘要 | 新增保守括号修复：缺右括号仍只在无额外右括号时补齐；尾部连续多余右括号仅在裁掉后表达式重新平衡时修复；中间位置多余右括号保持失败 |
| 验证命令 | `python -m py_compile agents/factor_agent.py` |
| 验证结果 | 通过 |
| 验证命令 | `pytest -q tests/unit/test_factor_agent_json.py` |
| 验证结果 | 通过，8 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2729 passed |
| 剩余风险 | 如果 LLM 在表达式中间插入多余括号，仍会失败并计为无效轮次；这是有意保守，避免误改表达式语义 |
| 下一步 | 重启 300 轮无早停长跑并继续观察是否还有最终 `evaluation_failed=True` |

### 2026-04-29 06:26 - 策略模式 continuous/single leg 归一化

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免长跑中 LLM 生成 `strategy_mode=continuous/single_short/single_long` 时策略候选被严格 schema 跳过 |
| 触发来源 | 300 轮无早停长跑中出现 `[StrategyAgent] Skipping LLM candidate 'ts_continuous_signal'`，错误为 `strategy_mode input_value='continuous'` |
| 涉及模块 | `agents/strategy_agent.py`，`tests/unit/test_strategy_agent_normalization.py` |
| 复现方式 | 构造 `template_name=ts_continuous_signal, strategy_mode=continuous` 与 `strategy_mode=single_short` 的候选，旧逻辑无法归一化到合法 `time_series/cross_sectional` |
| 修改摘要 | `ts_/cs_` 模板名前缀可作为模式 hint；`continuous`、`continuous_signal`、`single_long`、`single_short` 等策略模式按市场默认归一化；`continuous_signal` selection rule 归一化为 `threshold` |
| 验证命令 | `python -m py_compile agents/strategy_agent.py` |
| 验证结果 | 通过 |
| 验证命令 | `pytest -q tests/unit/test_strategy_agent_normalization.py` |
| 验证结果 | 通过，39 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2728 passed |
| 剩余风险 | LLM 仍可能产生新的自由文本枚举；长跑中继续按实际跳过日志补确定性别名 |
| 下一步 | 重启 300 轮无早停长跑并继续监控内存与策略候选校验 |

### 2026-04-29 05:56 - 因子一元 Sub 与 Rank 参数本地修复

| 字段 | 内容 |
| --- | --- |
| 目标 | 降低长跑中 LLM 生成 `Sub(x)` 或 ricequant `Rank(x, n)` 导致无效因子、空指标轮次的概率 |
| 触发来源 | 300 轮无早停长跑中，波动率专家再次出现 `evaluation_failed=True`，错误为 `Operator 'Sub' requires at least 2 arguments, but got 1` |
| 涉及模块 | `agents/factor_agent.py`，`tests/unit/test_factor_agent_json.py` |
| 复现方式 | 构造 `Rank(Sub($close))` 与 `Rank(Mean($close, 20), 20)`，旧逻辑只能反馈给 LLM 重试，连续重试失败会跳过后端评估 |
| 修改摘要 | 新增 AST 级本地 arity 修复：`Sub/Minus/Subtract(x)` 转 `Neg(x)`；ricequant 后端下 `Rank/CSRank(x, n)` 去掉误传窗口；修复后仍经过白名单、签名检查和 dry-run |
| 验证命令 | `python -m py_compile agents/factor_agent.py` |
| 验证结果 | 通过 |
| 验证命令 | `pytest -q tests/unit/test_factor_agent_json.py` |
| 验证结果 | 通过，7 passed |
| 验证命令 | `pytest -q tests/unit/test_agent_workflow_regressions.py tests/unit/test_factor_agent_json.py tests/unit/test_settings.py tests/test_early_stopping.py` |
| 验证结果 | 通过，39 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2727 passed |
| 验证命令 | `git diff --check -- agents/factor_agent.py tests/unit/test_factor_agent_json.py` |
| 验证结果 | 通过，无 whitespace error |
| 剩余风险 | 其它缺参算子如 `Div(x)` 不做猜测性修复，仍会进入安全失败路径；长跑继续观察是否需要补更多确定性归一化 |
| 下一步 | 清理内存后重启 300 轮无早停长跑 |

### 2026-04-29 05:14 - 策略 threshold 模式归一化

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 LLM 输出 `strategy_mode=threshold` 且模板名无时间序列提示时策略候选被全部跳过 |
| 触发来源 | 关闭早停长跑中，`volume_volatility_order_v1/v2/v3` 因 `strategy_mode=threshold` 未归一化触发模板兜底 |
| 涉及模块 | `agents/strategy_agent.py`，`tests/unit/test_strategy_agent_normalization.py` |
| 复现方式 | 构造 `template_name=volume_volatility_order_v1`、`strategy_mode=threshold`、`selection_rule=threshold` 的期货候选，旧逻辑将 `threshold` 原样传入 `StrategyConfig.strategy_mode` |
| 修改摘要 | 将裸 `threshold/threshold_strategy/threshold_based` 视为按市场默认的阈值策略：期货归一为 `time_series`，股票归一为 `cross_sectional`，仍允许模板 hint 覆盖 |
| 验证命令 | `python -m py_compile agents/strategy_agent.py` |
| 验证结果 | 通过 |
| 验证命令 | `pytest -q tests/unit/test_strategy_agent_normalization.py` |
| 验证结果 | 通过，38 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2724 passed |
| 验证命令 | `git diff --check -- agents/strategy_agent.py tests/unit/test_strategy_agent_normalization.py regression_log.md` |
| 验证结果 | 通过，无 whitespace error |
| 剩余风险 | 其它 LLM 自造的 `strategy_mode` 别名仍需长跑继续捕获 |
| 下一步 | 验证通过后清理 worker 并重启 300 轮无早停长跑 |

### 2026-04-29 05:06 - 策略 quantile_threshold 选择规则归一化

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 LLM 输出 `selection_rule=quantile_threshold` 时策略候选被跳过 |
| 触发来源 | 关闭早停长跑中，统计套利专家 `cross_sectional_quantile` 候选因 `quantile_threshold` 未归一化失败 |
| 涉及模块 | `agents/strategy_agent.py`，`tests/unit/test_strategy_agent_normalization.py` |
| 复现方式 | 构造 `strategy_mode=cross_sectional`、`selection_rule=quantile_threshold`、带 0.8/0.2 阈值的策略候选，旧逻辑将别名原样传入 `StrategyConfig.selection_rule` |
| 修改摘要 | 将 `quantile_threshold/percentile_threshold/cs_quantile_threshold/cross_sectional_percentile_threshold` 等别名归一为 `threshold` |
| 验证命令 | `python -m py_compile agents/strategy_agent.py` |
| 验证结果 | 通过 |
| 验证命令 | `pytest -q tests/unit/test_strategy_agent_normalization.py` |
| 验证结果 | 通过，37 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2723 passed |
| 验证命令 | `git diff --check -- agents/strategy_agent.py tests/unit/test_strategy_agent_normalization.py regression_log.md` |
| 验证结果 | 通过，无 whitespace error |
| 剩余风险 | 其它 selection_rule 命名仍需长跑继续捕获 |
| 下一步 | 验证通过后清理 worker 并重启 300 轮无早停长跑 |

### 2026-04-29 05:00 - 策略 single_leg/dual_leg 模式归一化

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 LLM 输出 `strategy_mode=single_leg/dual_leg` 时全部策略候选被跳过并回退模板 |
| 触发来源 | 关闭早停长跑中，基本面套利专家 3 个策略候选因 `single_leg`、`dual_leg` 不属于 `StrategyConfig.strategy_mode` 失败 |
| 涉及模块 | `agents/strategy_agent.py`，`tests/unit/test_strategy_agent_normalization.py` |
| 复现方式 | 构造 `Long_on_high_alignment_momentum`/`Long_short_alignment_momentum` 候选，旧逻辑将 `single_leg/dual_leg` 原样传入严格 schema |
| 修改摘要 | 将 `single_leg/one_leg/dual_leg/two_leg` 等策略形态别名按模板提示或市场默认归一到 `time_series/cross_sectional` |
| 验证命令 | `python -m py_compile agents/strategy_agent.py` |
| 验证结果 | 通过 |
| 验证命令 | `pytest -q tests/unit/test_strategy_agent_normalization.py` |
| 验证结果 | 通过，36 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2722 passed |
| 验证命令 | `git diff --check -- agents/strategy_agent.py tests/unit/test_strategy_agent_normalization.py regression_log.md` |
| 验证结果 | 通过，无 whitespace error |
| 剩余风险 | 其它非枚举 strategy_mode 文案仍需长跑继续捕获 |
| 下一步 | 验证通过后清理 worker 并重启 300 轮无早停长跑 |

### 2026-04-29 04:55 - 因子表达式缺失右括号本地修复

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 LLM 生成仅缺少末尾右括号的 Qlib 表达式在 2 次重试后仍失败并浪费迭代 |
| 触发来源 | 关闭早停长跑中，波动率专家因子表达式连续报 `Unbalanced parentheses: 2 unclosed '('`，最终被标记 evaluation_failed |
| 涉及模块 | `agents/factor_agent.py`，`tests/unit/test_factor_agent_json.py` |
| 复现方式 | 构造 `Rank(Mul($close, Ref($close, 1))`，旧逻辑只报未闭合括号并依赖 LLM 重试 |
| 修改摘要 | 增加本地 `_repair_unclosed_parentheses`，仅在没有多余右括号且只缺末尾右括号时补齐；补齐后仍走原有 AST/operator/dry-run 验证 |
| 验证命令 | `python -m py_compile agents/factor_agent.py` |
| 验证结果 | 通过 |
| 验证命令 | `pytest -q tests/unit/test_factor_agent_json.py tests/unit/test_agent_workflow_regressions.py` |
| 验证结果 | 通过，16 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2721 passed |
| 验证命令 | `git diff --check -- agents/factor_agent.py tests/unit/test_factor_agent_json.py regression_log.md` |
| 验证结果 | 通过，无 whitespace error |
| 剩余风险 | 非括号类语法错误仍需 LLM 自修或被失败迭代兜底 |
| 下一步 | 验证通过后清理 worker 并重启 300 轮无早停长跑 |

### 2026-04-29 04:45 - 策略比例型 counts 解析归一化

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 LLM 在 `counts` 中输出 `quantile_long=0.2`、`quantile_short=0.2` 时整批策略解析失败并退回模板 |
| 触发来源 | 关闭早停长跑中，动量专家 `StrategyProposalBatchOutput` 因 counts 浮点比例不满足 `Dict[str, int]` 直接 validation error |
| 涉及模块 | `schemas/messages.py`，`agents/strategy_agent.py`，`tests/unit/test_strategy_output_schema.py`，`tests/unit/test_strategy_agent_normalization.py` |
| 复现方式 | 构造包含 `counts={"quantile_long": 0.2, "quantile_short": 0.2}` 的策略候选，旧 schema 在 batch parse 阶段失败，无法进入候选归一化 |
| 修改摘要 | `StrategyCandidateOutput.counts` 接受整数或浮点；策略归一化将比例型 quantile count alias 转成 `long_threshold/short_threshold`，并在缺少 top/bottom 绝对数量时切换为 `threshold` 选择规则 |
| 验证命令 | `python -m py_compile schemas/messages.py agents/strategy_agent.py` |
| 验证结果 | 通过 |
| 验证命令 | `pytest -q tests/unit/test_strategy_output_schema.py tests/unit/test_strategy_agent_normalization.py` |
| 验证结果 | 通过，41 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2719 passed |
| 验证命令 | `git diff --check -- schemas/messages.py agents/strategy_agent.py tests/unit/test_strategy_output_schema.py tests/unit/test_strategy_agent_normalization.py regression_log.md` |
| 验证结果 | 通过，无 whitespace error |
| 剩余风险 | 其它比例别名或自然语言 selection/count 组合仍需长跑继续捕获 |
| 下一步 | 验证通过后清理 worker 并重启 300 轮无早停长跑 |

### 2026-04-29 04:41 - 策略描述型 long/short 方向归一化

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 LLM 输出 `long_on_positive_signal_short_on_negative` 等描述型 direction 时全部候选被跳过 |
| 触发来源 | 关闭早停长跑中，动量专家策略候选因 3 个描述型 long/short direction 未归一化失败并退回模板 |
| 涉及模块 | `agents/strategy_agent.py`，`tests/unit/test_strategy_agent_normalization.py` |
| 复现方式 | 构造 `direction=long_on_positive_signal_short_on_negative/long_top_decile_short_bottom_decile/long_on_high_signal_short_on_low` 的候选，旧逻辑会把原字符串传入 `StrategyConfig.direction` |
| 修改摘要 | 当 direction token 同时包含 `long` 和 `short` 时归一为 `long_short`，覆盖描述型双边交易文案 |
| 验证命令 | `python -m py_compile agents/strategy_agent.py` |
| 验证结果 | 通过 |
| 验证命令 | `pytest -q tests/unit/test_strategy_agent_normalization.py` |
| 验证结果 | 通过，34 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2717 passed |
| 验证命令 | `git diff --check -- agents/strategy_agent.py tests/unit/test_strategy_agent_normalization.py regression_log.md` |
| 验证结果 | 通过，无 whitespace error |
| 剩余风险 | 其它自然语言 direction 仍需长跑继续捕获 |
| 下一步 | 验证通过后清理 worker 并重启 300 轮无早停长跑 |

### 2026-04-29 04:32 - 策略 rank_threshold 选择规则归一化

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 LLM 输出 `selection_rule=rank_threshold` 时策略候选被跳过 |
| 触发来源 | 关闭早停长跑中，波动率专家候选 `futures_cross_sectional_rank` 因 `rank_threshold` 未归一化失败 |
| 涉及模块 | `agents/strategy_agent.py`，`tests/unit/test_strategy_agent_normalization.py` |
| 复现方式 | 构造 `strategy_mode=cross_sectional`、`selection_rule=rank_threshold`、带 rank 阈值的策略候选，旧逻辑将 `rank_threshold` 原样传入 `StrategyConfig.selection_rule` |
| 修改摘要 | 将 `rank_threshold/rank_signal_threshold/cs_rank_threshold/cross_sectional_rank_threshold` 等别名归一为 `threshold` |
| 验证命令 | `python -m py_compile agents/strategy_agent.py` |
| 验证结果 | 通过 |
| 验证命令 | `pytest -q tests/unit/test_strategy_agent_normalization.py` |
| 验证结果 | 通过，33 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2716 passed |
| 验证命令 | `git diff --check -- agents/strategy_agent.py tests/unit/test_strategy_agent_normalization.py regression_log.md` |
| 验证结果 | 通过，无 whitespace error |
| 剩余风险 | 其它 selection_rule 命名仍需长跑继续捕获 |
| 下一步 | 完成验证后重启 300 轮无早停长跑 |

### 2026-04-29 04:28 - 策略 contrarian 方向归一化

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 LLM 输出 `direction=contrarian` 时策略候选全部失败并回退模板 |
| 触发来源 | 关闭早停长跑中，波动率专家 3 个 `MeanReversion_VolumePrice_*` 候选均因 `contrarian` 未归一化失败 |
| 涉及模块 | `agents/strategy_agent.py`，`tests/unit/test_strategy_agent_normalization.py` |
| 复现方式 | 构造 `strategy_mode=time_series`、`direction=contrarian`、`selection_rule=threshold` 候选，旧逻辑将 `contrarian` 原样传入 `StrategyConfig.direction` |
| 修改摘要 | 将 `contrarian/mean_reversion/reversal/counter_trend` 等反向策略方向别名归一为 `long_short` |
| 验证命令 | `python -m py_compile agents/strategy_agent.py` |
| 验证结果 | 通过 |
| 验证命令 | `pytest -q tests/unit/test_strategy_agent_normalization.py` |
| 验证结果 | 通过，32 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2715 passed |
| 验证命令 | `git diff --check -- agents/strategy_agent.py tests/unit/test_strategy_agent_normalization.py regression_log.md` |
| 验证结果 | 通过，无 whitespace error |
| 剩余风险 | 其它方向语义词仍可能需要通过长跑日志继续补齐 |
| 下一步 | 完成验证后重启 300 轮无早停长跑 |

### 2026-04-29 04:21 - 策略 biweek 调仓频率归一化

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 LLM 输出 `rebalance_freq=biweek` 时策略候选被跳过 |
| 触发来源 | 关闭早停长跑中，基本面套利策略候选 `future_cross_sectional_quantile_neutral` 因 `biweek` 不属于 `daily/weekly/monthly` 失败 |
| 涉及模块 | `agents/strategy_agent.py`，`tests/unit/test_strategy_agent_normalization.py` |
| 复现方式 | 构造 `rebalance_freq=biweek` 的策略候选，旧逻辑未将其归一化为 `weekly` |
| 修改摘要 | 将 `biweek/bi_week/fortnight/fortnightly/2_weeks/two_weeks` 等两周频率别名归一到当前支持的 `weekly` 档 |
| 验证命令 | `python -m py_compile agents/strategy_agent.py` |
| 验证结果 | 通过 |
| 验证命令 | `pytest -q tests/unit/test_strategy_agent_normalization.py` |
| 验证结果 | 通过，31 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2714 passed |
| 验证命令 | `git diff --check -- agents/strategy_agent.py tests/unit/test_strategy_agent_normalization.py regression_log.md` |
| 验证结果 | 通过，无 whitespace error |
| 剩余风险 | 其它非标准频率别名仍需长跑中继续捕获 |
| 下一步 | 完成验证后重启 300 轮无早停长跑 |

### 2026-04-29 04:10 - 无效因子语法跳过后端评估

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 FactorAgent 语法修复失败后仍把坏表达式送入本地 RiceQuant 评估链路 |
| 触发来源 | 关闭早停长跑中，统计套利专家输出括号不闭合表达式，后端报 `(` was never closed 并产生失败评估记录 |
| 涉及模块 | `agents/factor_agent.py`，`agents/eval_agent.py`，`app_workflow/state.py`，`app_workflow/graph.py`，`tests/unit/test_agent_workflow_regressions.py` |
| 复现方式 | 构造 `is_valid_syntax=False` 且 `syntax_error=parentheses are not balanced` 的状态；旧逻辑仍调用 `_execute_alphaeval_backtest` |
| 修改摘要 | FactorAgent 记录最终语法错误；EvalAgent 对无效语法直接返回真实失败零指标并跳过 evaluator；迭代递增时清理语法和评估失败标记 |
| 验证命令 | `python -m py_compile agents/factor_agent.py agents/eval_agent.py app_workflow/graph.py app_workflow/state.py` |
| 验证结果 | 通过 |
| 验证命令 | `pytest -q tests/unit/test_agent_workflow_regressions.py` |
| 验证结果 | 通过，12 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2713 passed |
| 验证命令 | `git diff --check -- agents/factor_agent.py agents/eval_agent.py app_workflow/state.py app_workflow/graph.py tests/unit/test_agent_workflow_regressions.py regression_log.md` |
| 验证结果 | 通过，无 whitespace error |
| 剩余风险 | 语法失败仍会计入无产出迭代；长跑会继续观察是否还存在其它 LLM 输出 schema/算子别名问题 |
| 下一步 | 完成验证后重启 300 轮无早停长跑 |

### 2026-04-29 03:59 - 策略字符串数字方向归一化

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 LLM 输出 `direction="-1"` 时单个策略候选被跳过 |
| 触发来源 | 关闭早停长跑第 2 次重启中，统计套利专家候选 `trend_short_low_factor` 因字符串 `-1` 未归一化失败 |
| 涉及模块 | `agents/strategy_agent.py`，`tests/unit/test_strategy_agent_normalization.py` |
| 复现方式 | 构造 `strategy_mode=time_series_momentum`、`direction="-1"`、`selection_rule=threshold` 候选，旧逻辑将 `-1` 原样传入 `StrategyConfig.direction` |
| 修改摘要 | 在方向归一化中显式识别字符串 `+1/1.0/-1/-1.0` 为双边 `long_short`，保留既有数字 `0` 到 `long_flat/long_only` 行为 |
| 验证命令 | `python -m py_compile agents/strategy_agent.py` |
| 验证结果 | 通过 |
| 验证命令 | `pytest -q tests/unit/test_strategy_agent_normalization.py` |
| 验证结果 | 通过，30 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2711 passed |
| 验证命令 | `git diff --check -- agents/strategy_agent.py tests/unit/test_strategy_agent_normalization.py regression_log.md` |
| 验证结果 | 通过，无 whitespace error |
| 剩余风险 | 其它字符串编码方向仍可能需要通过长跑日志继续补齐 |
| 下一步 | 跑单测和 unit 后重启 300 轮无早停长跑 |

### 2026-04-29 03:55 - 策略 time_series 前缀与 absolute_threshold 归一化

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 LLM 输出 `strategy_mode=time_series_mean_reversion/time_series_momentum` 与 `selection_rule=absolute_threshold` 时整批策略候选 fallback |
| 触发来源 | 关闭早停长跑第 1 轮，统计套利专家 3 个候选因上述组合无法通过 `StrategyConfig` 校验 |
| 涉及模块 | `agents/strategy_agent.py`，`tests/unit/test_strategy_agent_normalization.py` |
| 复现方式 | 构造 `Volume_Price_Correlation_*_TS` 候选，旧逻辑不识别 `time_series_*` 模式前缀，也不识别 `absolute_threshold` selection rule |
| 修改摘要 | 将 `time_series* / timeseries* / ts_*` 归一化为 `time_series`；将 `cross_sectional* / cross_section* / cs_*` 归一化为 `cross_sectional`；将 `absolute_threshold*` 归一化为 `threshold` |
| 验证命令 | `python -m py_compile agents/strategy_agent.py` |
| 验证结果 | 通过 |
| 验证命令 | `pytest -q tests/unit/test_strategy_agent_normalization.py` |
| 验证结果 | 通过，29 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2710 passed |
| 验证命令 | `git diff --check -- agents/strategy_agent.py tests/unit/test_strategy_agent_normalization.py regression_log.md` |
| 验证结果 | 通过，无 whitespace error |
| 剩余风险 | 其它 LLM 自由文本策略模式仍可能需要继续通过长跑日志扩充别名 |
| 下一步 | 跑单测和 unit 后重启 300 轮无早停长跑 |

### 2026-04-29 01:00 - Swarm 支持显式关闭早停

| 字段 | 内容 |
| --- | --- |
| 目标 | 支持用户要求“早停也要接着跑”，让研究流程可跑满 `--iterations` |
| 触发来源 | 用户要求用本地期货后端持续运行 300 轮，且即使早停条件满足也继续 |
| 涉及模块 | `manager.py`，`sub_agent.py`，`core/settings.py`，`app_workflow/graph.py`，`app_workflow/state.py`，`tests/test_early_stopping.py`，`tests/unit/test_settings.py` |
| 复现方式 | 旧逻辑在 `current_ic >= 0.05` 或 `patience_counter >= 4` 时直接返回 `end`，没有 CLI/配置可关闭 |
| 修改摘要 | 新增 `--disable-early-stop` 与 `AIMINER_DISABLE_EARLY_STOP=1`；该开关传入子 agent state 后跳过高 IC 和 patience 早停，但仍遵守 `max_iterations` |
| 验证命令 | `python -m py_compile manager.py sub_agent.py core/settings.py app_workflow/graph.py app_workflow/state.py` |
| 验证结果 | 通过 |
| 验证命令 | `pytest -q tests/test_early_stopping.py tests/unit/test_settings.py` |
| 验证结果 | 通过，20 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2709 passed |
| 验证命令 | `git diff --check -- manager.py sub_agent.py core/settings.py app_workflow/graph.py app_workflow/state.py tests/test_early_stopping.py tests/unit/test_settings.py regression_log.md` |
| 验证结果 | 通过，无 whitespace error |
| 剩余风险 | 300 轮无早停耗时显著高于 2000 秒，需要本次运行把全局 timeout 调大，否则会被超时机制截断 |
| 下一步 | 跑语法和目标单测后，用 `--disable-early-stop` 启动用户命令并持续监控 |

### 2026-04-29 00:21 - 策略 mode 使用 template_name 兜底推断

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 LLM 将 `strategy_mode=threshold` 等执行规则词误填为模式时整批策略候选 fallback |
| 触发来源 | 用户命令重跑中，基本面套利专家三个 `time_series_*` 候选因 `strategy_mode=threshold` 非法全部失败 |
| 涉及模块 | `agents/strategy_agent.py`，`tests/unit/test_strategy_agent_normalization.py` |
| 复现方式 | 构造 `template_name=time_series_fixed_threshold`、`strategy_mode=threshold` 的候选，旧逻辑无法从模板名恢复为 `time_series` |
| 修改摘要 | 对未识别的 `strategy_mode`，若 `template_name` 明确包含 `time_series` 或 `cross_sectional`，用该提示兜底推断模式 |
| 验证命令 | `pytest -q tests/unit/test_strategy_agent_normalization.py` |
| 验证结果 | 通过，28 passed |
| 验证命令 | `python -m py_compile agents/strategy_agent.py` |
| 验证结果 | 通过 |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2708 passed |
| 剩余风险 | 只有模板名明确含 time_series/cross_sectional 时才兜底，其他自由文本仍会按未知值暴露 |
| 下一步 | 跑单测后重启用户命令 |

### 2026-04-29 00:16 - 策略 both_legs 方向别名归一化

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 LLM 输出 `direction=both_legs` 时单个策略候选被跳过 |
| 触发来源 | 用户命令重跑中，波动率专家候选 `VolRatio_TZ_LongShort` 因 `both_legs` 非法被跳过 |
| 涉及模块 | `agents/strategy_agent.py`，`tests/unit/test_strategy_agent_normalization.py` |
| 复现方式 | 构造 `strategy_mode=time_series`、`direction=both_legs`、`selection_rule=threshold` 的候选，旧逻辑保留原字符串并触发 `StrategyConfig.direction` 校验失败 |
| 修改摘要 | 将 `both_legs/both_leg/both_sides` 归一化为 `long_short` |
| 验证命令 | `pytest -q tests/unit/test_strategy_agent_normalization.py` |
| 验证结果 | 通过，27 passed |
| 验证命令 | `python -m py_compile agents/strategy_agent.py` |
| 验证结果 | 通过 |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2707 passed |
| 剩余风险 | LLM 仍可能输出新的双边交易短语，需要继续通过真实长跑日志扩充别名表 |
| 下一步 | 跑单测后重启用户命令 |

### 2026-04-29 00:01 - 策略 top_long 方向别名归一化

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 LLM 输出 `direction=top_long_bottom_short/top_long_only` 时策略候选整批 fallback |
| 触发来源 | 用户命令重跑第 1 轮，动量专家 3 个策略候选因上述 direction 非法被跳过 |
| 涉及模块 | `agents/strategy_agent.py`，`tests/unit/test_strategy_agent_normalization.py` |
| 复现方式 | 构造 `top_long_bottom_short` 和 `top_long_only` 候选，旧逻辑未命中方向别名并触发 `StrategyConfig.direction` 校验失败 |
| 修改摘要 | 将 `top_long_bottom_short/top_long_short_bottom/long_top_bottom_short` 归一化为 `long_short`；将 `top_long_only/long_top_only/top_only_long` 归一化为单边做多 |
| 验证命令 | `pytest -q tests/unit/test_strategy_agent_normalization.py` |
| 验证结果 | 通过，26 passed |
| 验证命令 | `python -m py_compile agents/strategy_agent.py` |
| 验证结果 | 通过 |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2706 passed |
| 剩余风险 | LLM 仍可能输出新的 top/bottom 自然语言方向短语，需要继续通过真实长跑日志扩充别名表 |
| 下一步 | 跑单测后重启用户命令，确认不再整批 fallback |

### 2026-04-28 23:57 - PortfolioAgent DeepSeek response_format 降级

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 DeepSeek 不支持结构化 `response_format` 时组合方法选择阶段记录 ERROR |
| 触发来源 | 用户命令完整跑完后，`PortfolioAgent` 选择组合方法报 `This response_format type is unavailable now`，随后虽 fallback 到 risk_parity 但日志为 ERROR |
| 涉及模块 | `agents/portfolio_agent.py`，`tests/unit/test_portfolio_agent.py` |
| 复现方式 | 构造 DeepSeek provider 或结构化 LLM invoke 抛出 response_format 错误，旧逻辑只捕获外层异常并记录 ERROR |
| 修改摘要 | DeepSeek 直接使用普通 JSON 回复解析；其他 provider 结构化调用失败时自动重试普通 JSON；最终兜底日志降为 warning |
| 验证命令 | `pytest -q tests/unit/test_portfolio_agent.py` |
| 验证结果 | 通过，4 passed |
| 验证命令 | `python -m py_compile agents/portfolio_agent.py` |
| 验证结果 | 通过 |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2705 passed |
| 剩余风险 | 普通 JSON 回复若被模型严重污染仍会回退 risk_parity，但不会阻断主流程 |
| 下一步 | 跑单测后重启用户命令，确认最终组合阶段不再出现 ERROR |

### 2026-04-28 23:31 - 策略 rank_based 模式别名归一化

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 LLM 输出 `strategy_mode=rank_based` 时截面 rank 策略候选被跳过 |
| 触发来源 | 用户命令真实运行中，`futures_cross_sectional_rank` 候选因 `rank_based` 非法被跳过 |
| 涉及模块 | `agents/strategy_agent.py`，`tests/unit/test_strategy_agent_normalization.py` |
| 复现方式 | 构造 `strategy_mode=rank_based`、`selection_rule=cross_sectional_rank` 的候选，旧逻辑保持原字符串并触发 Pydantic literal 校验失败 |
| 修改摘要 | 将 `rank_based/rank_based_strategy/rank_strategy` 归一化为 `cross_sectional` |
| 验证命令 | `pytest -q tests/unit/test_strategy_agent_normalization.py` |
| 验证结果 | 通过，25 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2703 passed |
| 剩余风险 | LLM 仍可能输出新的 rank 家族短语，需要继续通过真实长跑日志扩充别名表 |
| 下一步 | 跑单测和用户命令，继续观察参数漂移 |

### 2026-04-28 23:23 - 策略 single_asset 模式别名归一化

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 LLM 输出 `strategy_mode=single_asset` 时整批策略候选被跳过并回退模板 |
| 触发来源 | 用户命令真实运行中，三个 `momentum_acceleration_ts*` 候选因 `single_asset` 非法而全部失败 |
| 涉及模块 | `agents/strategy_agent.py`，`tests/unit/test_strategy_agent_normalization.py` |
| 复现方式 | 构造 `strategy_mode=single_asset`、`direction=bidirectional` 的时序策略候选，旧逻辑保持原字符串并触发 Pydantic literal 校验失败 |
| 修改摘要 | 将 `single_asset/single_asset_strategy/single_asset_time_series/single_instrument/single_contract` 归一化为 `time_series` |
| 验证命令 | `pytest -q tests/unit/test_strategy_agent_normalization.py` |
| 验证结果 | 通过，24 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2702 passed |
| 剩余风险 | LLM 仍可能输出新的执行域短语，需要继续通过真实长跑日志扩充别名表 |
| 下一步 | 跑单测和用户命令，继续观察参数漂移 |

### 2026-04-28 23:16 - 策略双向方向别名归一化

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 LLM 输出 `direction=bidirectional` 时策略候选被跳过 |
| 触发来源 | 用户命令真实运行中，`StrategyAgent` 日志显示 `direction=bidirectional` 不符合 `StrategyConfig.direction` 枚举 |
| 涉及模块 | `agents/strategy_agent.py`，`tests/unit/test_strategy_agent_normalization.py` |
| 复现方式 | 构造 `direction=bidirectional` 的 CTA 策略候选，旧逻辑保持原字符串并触发 Pydantic literal 校验失败 |
| 修改摘要 | 将 `bidirectional/bi_directional/both_directions/two_way/two_way_directional/long_short_both` 归一化为 `long_short` |
| 验证命令 | `pytest -q tests/unit/test_strategy_agent_normalization.py` |
| 验证结果 | 通过，23 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2701 passed |
| 剩余风险 | LLM 仍可能输出新的方向短语，需要继续通过真实长跑日志扩充别名表 |
| 下一步 | 跑单测和用户命令，继续观察参数漂移 |

### 2026-04-28 23:07 - 策略 CTA/Alpha 模式别名归一化

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 LLM 输出 `strategy_mode=CTA/Alpha` 时策略候选被跳过并退回模板 |
| 触发来源 | 用户命令真实运行中，`StrategyAgent` 日志显示 `CTA` 和 `Alpha` 不符合 `StrategyConfig.strategy_mode` 枚举 |
| 涉及模块 | `agents/strategy_agent.py`，`tests/unit/test_strategy_agent_normalization.py` |
| 复现方式 | 构造 `CTA` 和 `Alpha` 候选，旧逻辑保持原字符串并触发 Pydantic literal 校验失败 |
| 修改摘要 | 将 `CTA/cta_strategy/managed_futures` 归一化为 `time_series`，将 `Alpha/alpha_strategy/cross_sectional_alpha/alpha_long_short` 归一化为 `cross_sectional` |
| 验证命令 | `pytest -q tests/unit/test_strategy_agent_normalization.py` |
| 验证结果 | 通过，22 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2700 passed |
| 剩余风险 | LLM 仍可能输出新的策略家族名，需要继续用真实长跑日志扩充别名表 |
| 下一步 | 跑单测和用户命令，继续观察参数漂移 |

### 2026-04-28 22:51 - 策略时间序列分位选择别名归一化

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 LLM 输出 `time_series_percentile/time_series_top_decile` 等选择规则时策略候选被跳过 |
| 触发来源 | 用户命令真实运行中，`StrategyAgent` 日志显示 `selection_rule=time_series_percentile` 和 `time_series_top_decile` 非法 |
| 涉及模块 | `agents/strategy_agent.py`，`tests/unit/test_strategy_agent_normalization.py` |
| 复现方式 | 构造 selection_rule 为时间序列分位/decile 的候选，旧逻辑在非 time_series mode 下保留原字符串 |
| 修改摘要 | 将 time-series/absolute percentile、quantile、top/bottom decile 别名统一归一化为 `threshold` |
| 验证命令 | `pytest -q tests/unit/test_strategy_agent_normalization.py` |
| 验证结果 | 通过，21 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2699 passed |
| 剩余风险 | 分位阈值仍映射到默认 0.75/0.25 或 0.6/0.45，若需精确 decile 需扩展阈值推断 |
| 下一步 | 跑单测和用户命令，继续观察策略候选漂移 |

### 2026-04-28 22:48 - 策略数值字典丢弃文本条件

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 LLM 在 `thresholds` 等数值字典中混入文本条件导致整批策略候选校验失败 |
| 触发来源 | 用户命令真实运行中，`thresholds.additional_long_confirmation='close > sma20'` 导致 `StrategyProposalBatchOutput` 校验失败 |
| 涉及模块 | `schemas/messages.py`，`tests/unit/test_strategy_output_schema.py` |
| 复现方式 | 构造 `thresholds` 含数值字符串和文本表达式的策略候选，旧 schema 会保留文本并在 `Dict[str,float]` 解析时报错 |
| 修改摘要 | 所有策略数值字典预清洗时只保留有限数值和数值字符串，丢弃文本条件、嵌套结构和空值 |
| 验证命令 | `pytest -q tests/unit/test_strategy_output_schema.py` |
| 验证结果 | 通过，5 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2698 passed |
| 剩余风险 | 文本型确认条件会被丢弃；如果未来要支持它，应新增显式 schema 字段而不是塞进 `thresholds` |
| 下一步 | 跑单测和用户命令，继续观察实跑参数漂移 |

### 2026-04-28 22:42 - Wiki Chroma 503 重试与降级

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 Wiki/Chroma 临时 503 导致知识库写入和检索路径持续报错 |
| 触发来源 | 用户命令真实运行中，`core.hybrid_knowledge` 写 Wiki 报 `Error code: 503 in upsert`，随后 Wiki/RAG 查询也出现 503 |
| 涉及模块 | `core/wiki.py`，`tests/unit/test_wiki_resilience.py` |
| 复现方式 | 用测试 collection 模拟 upsert/query 首次或持续返回 503，旧逻辑无重试且 upsert 异常会冒泡到 HybridKnowledge |
| 修改摘要 | 为 Wiki Chroma count/query/upsert 增加短重试；upsert 最终失败时保留 Markdown 源文件并降级，不阻断主流程 |
| 验证命令 | `pytest -q tests/unit/test_wiki_resilience.py` |
| 验证结果 | 通过，2 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2697 passed |
| 剩余风险 | 外部 embedding/Chroma 服务长时间不可用时，语义索引仍可能滞后于 Markdown 源文件 |
| 下一步 | 跑单测和用户命令，继续观察 503 是否被平滑降级 |

### 2026-04-28 22:35 - 策略正负方向别名归一化

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 LLM 策略输出裸 `direction=positive/negative` 时所有候选被跳过 |
| 触发来源 | 用户命令真实运行中，`StrategyAgent` 日志显示 `positive/negative` 不符合 `StrategyConfig.direction` |
| 涉及模块 | `agents/strategy_agent.py`，`tests/unit/test_strategy_agent_normalization.py` |
| 复现方式 | 构造 time-series 候选，`direction=positive` 或 `direction=negative`，旧逻辑保留原字符串导致校验失败 |
| 修改摘要 | 将 `positive` 按高信号做多归一化；将 `negative` 按反向/做空侧归一化，避免回退模板吞掉 LLM 候选 |
| 验证命令 | `pytest -q tests/unit/test_strategy_agent_normalization.py` |
| 验证结果 | 通过，20 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2695 passed |
| 剩余风险 | `positive` 的 long-only 与 long-short 语义仍依赖 selection rule 是否明确提到空头 |
| 下一步 | 跑单测和用户命令，继续捕获实跑参数漂移 |

### 2026-04-28 22:27 - 评估失败样本跳过 Wiki 更新

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免真实回测失败样本继续写入 Wiki/向量库并触发外部 upsert 参数错误 |
| 触发来源 | 用户命令真实运行中，因子语法修复失败后 `evaluation_failed=True`，随后 `HybridKnowledge` 写 Wiki 报 400 参数错误 |
| 涉及模块 | `app_workflow/graph.py`，`core/hybrid_knowledge.py`，`tests/unit/test_agent_workflow_regressions.py` |
| 复现方式 | 构造 `evaluation_failed=True` 或 `backtest_metrics._evaluation_failed=True` 的状态，旧逻辑仍会调用 `update_wiki_after_eval` |
| 修改摘要 | 在工作流 Wiki 节点和 `HybridKnowledge` 双层跳过评估失败样本；保留 checkpoint 尝试，避免失败样本进入知识库 |
| 验证命令 | `pytest -q tests/unit/test_agent_workflow_regressions.py` |
| 验证结果 | 通过，10 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2695 passed |
| 剩余风险 | 长跑仍依赖外部 LLM/embedding 服务稳定性，需重新执行用户命令观察 |
| 下一步 | 运行单测和用户命令，继续观察新运行错误 |

### 2026-04-28 22:18 - 策略中性方向别名归一化

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 LLM 策略输出 `direction=neutral` 时候选被跳过 |
| 触发来源 | 用户命令真实运行中，`StrategyAgent` 日志显示 `futures_factor_momentum_neutral` 因 `neutral` 非法被 skipped |
| 涉及模块 | `agents/strategy_agent.py`，`tests/unit/test_strategy_agent_normalization.py` |
| 复现方式 | 构造 `direction=neutral` 的横截面候选，旧逻辑保留原字符串导致 `StrategyConfig` 校验失败 |
| 修改摘要 | 将 `neutral/market_neutral/factor_neutral/dollar_neutral/beta_neutral` 和中文“中性”归一化为 `long_short` |
| 验证命令 | `pytest -q tests/unit/test_strategy_agent_normalization.py` |
| 验证结果 | 通过，20 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2693 passed |
| 剩余风险 | 若未来需要严格区分 market-neutral 和 dollar-neutral，需要扩展策略配置字段 |
| 下一步 | 运行单测和用户命令，继续观察新参数漂移 |

### 2026-04-28 22:15 - 策略高分做多方向别名归一化

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 LLM 策略输出 `direction=long_high` 时候选被跳过 |
| 触发来源 | 用户命令真实运行中，`StrategyAgent` 日志显示 `trend_volume_composite_long_only` 因 `long_high` 非法被 skipped |
| 涉及模块 | `agents/strategy_agent.py`，`tests/unit/test_strategy_agent_normalization.py` |
| 复现方式 | 构造 `direction=long_high` 的横截面 long-only 候选，旧逻辑保留原字符串导致 `StrategyConfig` 校验失败 |
| 修改摘要 | 将 `long_high/high_long/long_top/top_long/long_positive/positive_long` 映射到横截面 `long_only`、时序 `long_flat` |
| 验证命令 | `pytest -q tests/unit/test_strategy_agent_normalization.py` |
| 验证结果 | 通过，19 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2692 passed |
| 剩余风险 | 语义更复杂的“低分做多/高分做空”仍需独立别名映射 |
| 下一步 | 运行单测和用户命令，继续观察新参数漂移 |

### 2026-04-28 22:03 - 策略候选嵌套阈值字段清洗

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免单个候选在 `thresholds` 中输出嵌套字段导致整个 `StrategyProposalBatchOutput` 解析失败 |
| 触发来源 | 用户命令真实运行中，`thresholds.ma_periods={short:20,long:50}` 被 `Dict[str,float]` 拒绝并触发模板兜底 |
| 涉及模块 | `schemas/messages.py`，`tests/unit/test_strategy_output_schema.py` |
| 复现方式 | 构造 `thresholds`/`counts`/`holding_constraints`/`cost_model` 中包含嵌套 dict/list 的候选，旧 schema 在 batch 解析阶段失败 |
| 修改摘要 | optional dict 字段在 schema 前置校验中丢弃 `dict/list/tuple/set` 非标量值，保留可转换的标量交给后续严格清洗 |
| 验证命令 | `pytest -q tests/unit/test_strategy_output_schema.py` |
| 验证结果 | 通过，4 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2691 passed |
| 剩余风险 | 嵌套字段会被忽略而不是展开；如果未来需要支持结构化参数，需要扩展 `StrategyConfig` schema |
| 下一步 | 运行单测和用户命令，继续观察新参数漂移 |

### 2026-04-28 21:57 - 策略横截面 rank 选择规则归一化

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 LLM 策略输出 `selection_rule=cross_sectional_rank` 时候选被跳过 |
| 触发来源 | 用户命令真实运行中，`StrategyAgent` 日志显示候选 `cross_sectional_rank` 因 selection_rule 非法被 skipped |
| 涉及模块 | `agents/strategy_agent.py`，`tests/unit/test_strategy_agent_normalization.py` |
| 复现方式 | 构造 `selection_rule=cross_sectional_rank` 的横截面 long-short 候选，旧逻辑未命中 `rank/ranking` 别名 |
| 修改摘要 | 将 `cross_sectional_rank/cross_sectional_ranking/cs_rank/cs_ranking/rank_cross_sectional` 等别名映射到横截面 `top_bottom_n`，时序仍按 threshold 处理 |
| 验证命令 | `pytest -q tests/unit/test_strategy_agent_normalization.py` |
| 验证结果 | 通过，18 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2690 passed |
| 剩余风险 | 若 LLM 用完整自然语言描述 rank 规则，仍可能需要补自然语言关键词 |
| 下一步 | 运行单测和用户命令，继续观察新参数漂移 |

### 2026-04-28 21:50 - 策略因子方向别名归一化

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 LLM 策略输出 `direction=factor_long` 时所有候选被跳过并回退模板 |
| 触发来源 | 用户命令真实运行中，`StrategyAgent` 日志显示 3 个候选因 `factor_long` 非法被 skipped |
| 涉及模块 | `agents/strategy_agent.py`，`tests/unit/test_strategy_agent_normalization.py` |
| 复现方式 | 构造 `direction=factor_long/factor_short/factor_long_short` 的候选，旧逻辑保留原字符串导致 `StrategyConfig` 校验失败 |
| 修改摘要 | 将 `factor_long` 映射到横截面 `long_only`、时序 `long_flat`，将 `factor_short` 和 `factor_long_short` 映射到现有可表达的 `long_short` |
| 验证命令 | `pytest -q tests/unit/test_strategy_agent_normalization.py` |
| 验证结果 | 通过，17 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2689 passed |
| 剩余风险 | 反向-only 目前没有独立 schema 枚举，只能用 `long_short` 表达反向可交易语义 |
| 下一步 | 运行单测和用户命令，继续观察新参数漂移 |

### 2026-04-28 21:45 - 策略交易日调仓频率归一化

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 LLM 策略输出 `rebalance_freq=20_trading_days` 时被严格枚举校验跳过 |
| 触发来源 | 用户命令真实运行中，`StrategyAgent` 日志显示两个候选因 `20_trading_days` 非法被 skipped |
| 涉及模块 | `agents/strategy_agent.py`，`tests/unit/test_strategy_agent_normalization.py` |
| 复现方式 | 构造 `rebalance_freq=1_trading_day/5_trading_days/20_trading_days` 的候选，旧逻辑保留原字符串导致 `StrategyConfig` 校验失败 |
| 修改摘要 | 增加交易日/业务日/bar 周期别名归一化：1-3 日映射 daily，4-10 日映射 weekly，10 日以上映射 monthly |
| 验证命令 | `pytest -q tests/unit/test_strategy_agent_normalization.py` |
| 验证结果 | 通过，16 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2688 passed |
| 剩余风险 | 极端自定义周期只能压缩到当前 schema 支持的 daily/weekly/monthly 三档 |
| 下一步 | 运行单测和用户命令，继续观察新参数漂移 |

### 2026-04-28 21:42 - 策略 top/bottom 指标别名归一化

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 LLM 策略输出 `selection_rule=top_volume` 等按指标取 top/bottom 的规则名时被跳过 |
| 触发来源 | 用户命令真实运行中，`StrategyAgent` 日志显示 `cs_volume_price_corr_rank_momentum` 因 `top_volume` 非法被 skipped |
| 涉及模块 | `agents/strategy_agent.py`，`tests/unit/test_strategy_agent_normalization.py` |
| 复现方式 | 构造 `selection_rule=top_volume` 的 cross-sectional long-only 候选，旧逻辑未命中 top/percent 规则并保留原字符串 |
| 修改摘要 | 在 selection_rule 归一化中增加 `top_* -> top_n`、`bottom_* -> bottom_n` 兜底，同时保留 time_series 下转 threshold 的既有语义 |
| 验证命令 | `pytest -q tests/unit/test_strategy_agent_normalization.py` |
| 验证结果 | 通过，15 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2687 passed |
| 剩余风险 | 若 LLM 使用非 top/bottom 前缀的自然语言字段，仍可能需要新增映射 |
| 下一步 | 重新运行用户命令，继续观察策略候选跳过情况 |

### 2026-04-28 21:32 - 策略 top/bottom percent 别名归一化

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 LLM 策略输出 `selection_rule=top_bottom_percent` 时被跳过 |
| 触发来源 | 用户命令真实运行中，`StrategyAgent` 日志显示 `CV_stability_rank_CS` 因 `top_bottom_percent` 非法被 skipped |
| 涉及模块 | `agents/strategy_agent.py`，`tests/unit/test_strategy_agent_normalization.py` |
| 复现方式 | 构造 cross-sectional long/short 候选，`selection_rule=top_bottom_percent` 且 counts 为空；旧逻辑未归一化导致 `StrategyConfig` validation error |
| 修改摘要 | 泛化 selection_rule 归一化：包含 top+bottom 的 percent/quantile/pct/bucket 类别映射为 `top_bottom_n`，top-only/bottom-only 映射为对应桶规则 |
| 验证命令 | `pytest -q tests/unit/test_strategy_agent_normalization.py` |
| 验证结果 | 通过，14 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2686 passed |
| 剩余风险 | LLM 仍可能创造新的自然语言规则描述；目前覆盖已在真实运行中出现的 top/bottom percent 变体 |
| 下一步 | 重新运行用户命令，确认策略阶段不再跳过该候选 |

### 2026-04-28 21:25 - 策略 selection_rule percentile 别名归一化

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 LLM 策略输出 `selection_rule=cross_sectional_percentile` 时被 `StrategyConfig` 拒绝并跳过候选 |
| 触发来源 | 用户命令真实运行中，`StrategyAgent` 日志显示 `futures_cross_sectional_vol_price_rank` 因 selection_rule 非法被 skipped |
| 涉及模块 | `agents/strategy_agent.py`，`tests/unit/test_strategy_agent_normalization.py` |
| 复现方式 | 构造 `strategy_mode=cross_sectional`、`direction=long_short`、`selection_rule=cross_sectional_percentile` 的策略候选，旧逻辑保留原字符串导致校验失败 |
| 修改摘要 | 将 `cross_sectional_percentile/cross_sectional_quantile/cs_percentile/cs_quantile/rank_percentile/rank_quantile` 等别名归一化为合法 `threshold` 策略，并补充默认阈值回归测试 |
| 验证命令 | `pytest -q tests/unit/test_strategy_agent_normalization.py` |
| 验证结果 | 通过，13 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2685 passed |
| 剩余风险 | percentile 选股也可能应表达为 top/bottom 桶；当前按已有 cross-sectional threshold 模板落地，保证候选不丢失 |
| 下一步 | 重新运行用户命令，确认策略候选不再因 percentile selection_rule 被跳过 |

### 2026-04-28 21:18 - 策略 direction 数值枚举预处理

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免 LLM 策略输出 `direction=0/1` 时，在进入候选归一化前被 Pydantic schema 拒绝并触发模板 fallback |
| 触发来源 | 用户命令真实运行中，`StrategyAgent` 日志显示 `StrategyProposalBatchOutput` 因 `direction` 为 int 失败，导致 LLM 候选未被评估 |
| 涉及模块 | `schemas/messages.py`，`agents/strategy_agent.py`，`tests/unit/test_strategy_output_schema.py`，`tests/unit/test_strategy_agent_normalization.py` |
| 复现方式 | 构造 JSON 中 `direction=0/1`、其他枚举字段为数字的策略候选；旧 schema 直接报 `string_type` 校验错误 |
| 修改摘要 | Strategy candidate schema 对标量文本字段做安全字符串化；策略归一化支持 `1 -> long_short`、`0 -> time_series long_flat / cross_sectional long_only`；修复 token 化把 `0` 误当空值的问题 |
| 验证命令 | `pytest -q tests/unit/test_strategy_output_schema.py tests/unit/test_strategy_agent_normalization.py` |
| 验证结果 | 通过，15 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2684 passed |
| 剩余风险 | 数字方向的语义来自 LLM 输出习惯推断；如果后续出现不同编码规则，需要结合原始 candidate 再扩展映射 |
| 下一步 | 重新运行用户命令，确认策略阶段不再因数值 direction fallback |

### 2026-04-28 21:12 - 策略模式 multi_long_short 别名归一化

| 字段 | 内容 |
| --- | --- |
| 目标 | 避免长跑策略阶段把 LLM 生成的 `strategy_mode=multi_long_short` 当非法枚举跳过候选策略 |
| 触发来源 | 用户命令真实运行中，`StrategyAgent` 日志显示 `multi_long_short` 不符合 `cross_sectional|time_series`，导致 `futures_volume_efficiency_*` 候选被跳过 |
| 涉及模块 | `agents/strategy_agent.py`，`tests/unit/test_strategy_agent_normalization.py` |
| 复现方式 | 构造 `strategy_mode="multi_long_short"`、`selection_rule="top_bottom"` 的 futures 策略候选，旧逻辑无法通过 `StrategyConfig` 校验 |
| 修改摘要 | 将多品种/组合多空类 mode 别名归一化为 `cross_sectional`，并补充回归测试覆盖默认 top/bottom 数量填充 |
| 验证命令 | `pytest -q tests/unit/test_strategy_agent_normalization.py` |
| 验证结果 | 通过，11 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2682 passed |
| 剩余风险 | LLM 仍可能生成新的未见枚举别名；后续运行若出现新的跳过警告，应继续纳入归一化表 |
| 下一步 | 重新运行用户命令，确认策略候选不再因 `multi_long_short` 被跳过 |

### 2026-04-28 20:45 - Parallel swarm 超时 checkpoint 恢复

| 字段 | 内容 |
| --- | --- |
| 目标 | 修复并行 300 轮长跑触发 `--swarm-global-timeout-seconds` 或末轮 LLM 连接失败后，Manager 丢弃已完成迭代结果的问题 |
| 触发来源 | 用户命令真实运行到 2000 秒全局超时，日志显示取消 4 个 pending agent，最终 `0 orthogonal factors found; 0 strategies evaluated`；重跑又发现已有有效 checkpoint 的 agent 因末轮 `Connection error` 被 Manager 拒绝 |
| 涉及模块 | `core/agent_result.py`，`core/agent_checkpoint.py`，`sub_agent.py`，`app_workflow/graph.py`，`manager.py`，`tests/unit/test_manager_strategy_eval.py`，`tests/unit/test_agent_workflow_regressions.py` |
| 复现方式 | 单测模拟 `ProcessPoolExecutor.as_completed` 抛出 `TimeoutError`，并预写当前 run 的 agent checkpoint；单测构造 best snapshot 后末轮 `Connection error` 的 final state |
| 修改摘要 | 抽出 agent result 组装逻辑；worker 每次 `wiki_update` 后把当前 best factor snapshot 写入 SQLite `agent_checkpoints`；Manager 并行超时或 final result 带 error 时用 checkpoint 恢复/替换；已有 best snapshot 的后续错误降级为 `terminal_error`，不再阻断该 best factor 入池 |
| 验证命令 | `pytest -q tests/unit/test_manager_strategy_eval.py::test_run_swarm_global_timeout_cancels_pending_agents tests/unit/test_manager_strategy_eval.py::test_run_swarm_timeout_recovers_agent_checkpoints tests/unit/test_agent_workflow_regressions.py::test_sub_agent_result_uses_best_snapshot_and_plot_paths` |
| 验证结果 | 通过，3 passed |
| 验证命令 | `pytest -q tests/unit/test_manager_strategy_eval.py tests/unit/test_agent_workflow_regressions.py tests/unit/test_rq_eval_metrics.py` |
| 验证结果 | 通过，23 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2681 passed |
| 剩余风险 | 原命令的 2000 秒仍不足以完整跑完每个 role 的 300 轮；该修复保证超时不丢中间最佳结果，但若目标是完整 300 轮，需要禁用或显著提高全局超时 |
| 下一步 | 重新运行用户命令，观察 checkpoint 恢复、最终报告和 SQLite 持久化 |

### 2026-04-28 19:37 - EvalAgent 禁止真实评估失败回退 simulated

| 字段 | 内容 |
| --- | --- |
| 目标 | 修复 local/ricequant 长跑中表达式运行时错误后回退 simulated metrics，污染后续筛选和 Wiki 的问题 |
| 触发来源 | 真实重跑时 `Sqrt(Div(20,19))` 标量表达式触发 Pandas engine `'float' object has no attribute 'clip'`，随后 EvalAgent 使用 simulated metrics |
| 涉及模块 | `agents/eval_agent.py`，`core/alphaeval/rq_eval.py`，`tests/unit/test_agent_workflow_regressions.py`，`tests/unit/test_rq_eval_metrics.py` |
| 复现方式 | 单测复现评估器异常和 `Sqrt(Div(20,19))` 标量广播表达式 |
| 修改摘要 | Pandas factor engine 将标量算子输入广播为参考因子矩阵；EvalAgent 真实评估异常时返回 `evaluation_failed` 零指标，不再生成 simulated metrics，也不写 RAG/最优快照 |
| 验证命令 | `pytest -q tests/unit/test_agent_workflow_regressions.py::test_eval_backtest_failure_returns_failed_metrics_not_simulated tests/unit/test_rq_eval_metrics.py::test_pandas_factor_engine_broadcasts_scalar_math_operands` |
| 验证结果 | 通过，2 passed |
| 验证命令 | `pytest -q tests/unit/test_agent_workflow_regressions.py tests/unit/test_rq_eval_metrics.py tests/unit/test_manager_strategy_eval.py` |
| 验证结果 | 通过，20 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2678 passed |
| 剩余风险 | 需要重启真实长跑确认不再出现 simulated fallback；其他未见过的 LLM 算子组合仍可能触发真实失败指标 |
| 下一步 | 重启用户命令 |

### 2026-04-28 19:30 - Manager crossover 独立迭代上限

| 字段 | 内容 |
| --- | --- |
| 目标 | 修复 4 角色并行 swarm 完成后，Genetic Crossover 误继承 `--iterations 300` 导致继续长时间运行的问题 |
| 触发来源 | 用户要求执行 local futures/ricequant 长跑；实测主 swarm 已完成并产出 4 个有效因子，但后续 crossover 在 2000 秒后仍继续第 10 轮 |
| 涉及模块 | `manager.py`，`tests/unit/test_manager_strategy_eval.py` |
| 复现方式 | 运行 `python manager.py --iterations 300 --mode ricequant --data-backend local ... --parallel --swarm-global-timeout-seconds 2000`，观察主 Agent 完成后 crossover 继续按 300 轮运行 |
| 修改摘要 | 新增 `--crossover-iterations` / `AIMINER_CROSSOVER_ITERATIONS`，默认 1；crossover Agent 显式使用独立上限，主 Agent 仍使用 `--iterations` |
| 验证命令 | `pytest -q tests/unit/test_manager_strategy_eval.py::test_run_swarm_crossover_uses_dedicated_iteration_cap` |
| 验证结果 | 通过，1 passed |
| 验证命令 | `pytest -q tests/unit/test_manager_strategy_eval.py tests/unit/test_strategy_agent_normalization.py tests/unit/test_strategy_output_schema.py tests/unit/test_strategy_critic.py` |
| 验证结果 | 通过，35 passed |
| 验证命令 | `pytest -q tests/unit/test_parameter_matrix.py tests/unit/test_settings.py` |
| 验证结果 | 通过，2541 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，2676 passed |
| 剩余风险 | 需要重启真实长跑确认最终报告、SQLite 持久化和组合构建能在 crossover 结束后正常完成 |
| 下一步 | 重启用户命令观察到完整结束 |

### 2026-04-28 18:43 - StrategyAgent absolute_momentum 阈值别名归一化

| 字段 | 内容 |
| --- | --- |
| 目标 | 修复真实长跑中 `strategy_mode=absolute_momentum` 与 `selection_rule=by_thresholds` 导致所有 LLM 策略候选失败并 fallback 的问题 |
| 触发来源 | 4 角色 local futures swarm 在统计套利专家策略阶段输出 3 个 time-series momentum divergence 候选，均因该别名组合无法通过 `StrategyConfig` 校验 |
| 涉及模块 | `agents/strategy_agent.py`，`tests/unit/test_strategy_agent_normalization.py` |
| 复现方式 | 单测构造 `time_series_momentum_divergence_long_short/long_only` 候选，使用 `absolute_momentum` 和 `by_thresholds` |
| 修改摘要 | 将 absolute momentum/absolute thresholds 类策略模式映射为 futures time-series；将 `by_threshold(s)`、`thresholds`、`signal_thresholds` 等选择规则归一为 `threshold` |
| 验证命令 | `pytest -q tests/unit/test_strategy_agent_normalization.py tests/unit/test_strategy_output_schema.py tests/unit/test_strategy_critic.py` |
| 验证结果 | 24 passed |
| 验证命令 | `python -m py_compile agents/strategy_agent.py agents/strategy_critic.py` |
| 验证结果 | 通过 |
| 剩余风险 | LLM 自由枚举仍可能继续产生新的同义词；长跑继续观察并补齐 |
| 下一步 | 重启同一组 local futures swarm，确认该类候选不再整批 fallback |

### 2026-04-28 18:32 - StrategyAgent RQ 频率和分位选择别名归一化

| 字段 | 内容 |
| --- | --- |
| 目标 | 修复长跑中 LLM 候选输出 `strategy_mode=absolute`、`selection_rule=top_quantile`、`rebalance_freq=W-MON/D/M`、负持仓约束时被策略校验跳过的问题 |
| 触发来源 | 4 角色 local futures swarm 真实日志中出现 `top_quantile` 选择规则校验失败，上一轮日志也出现 `absolute` 与 RQ/Pandas 频率别名导致整批 fallback |
| 涉及模块 | `agents/strategy_agent.py`，`tests/unit/test_strategy_agent_normalization.py` |
| 复现方式 | 单测构造 absolute/time-series + top_quantile + W-MON，以及 ranking/cross-sectional + top_quantile + M，并带入负 `max_weight_per_position`/成本参数 |
| 修改摘要 | StrategyAgent 校验前将 absolute/absolute_threshold 归一为可执行模式；top/bottom quantile/percentile 映射到对应选择规则；`D/W-MON/M` 归一为 daily/weekly/monthly；非法持仓和成本约束清洗后使用默认值 |
| 验证命令 | `pytest -q tests/unit/test_strategy_agent_normalization.py tests/unit/test_strategy_output_schema.py tests/unit/test_strategy_critic.py` |
| 验证结果 | 23 passed |
| 验证命令 | `python -m py_compile agents/strategy_agent.py agents/strategy_critic.py schemas/messages.py` |
| 验证结果 | 通过 |
| 剩余风险 | LLM 仍可能产生新的自由文本策略族名；长跑会继续用真实输出暴露并补齐 |
| 下一步 | 重启同一组 4 角色 300 轮 local futures swarm，继续观察是否还有策略候选整批 fallback 或硬异常 |

### 2026-04-28 18:15 - StrategyAgent 策略族名模式推断

| 字段 | 内容 |
| --- | --- |
| 目标 | 修复真实 swarm 中 LLM 将 `price_volume_divergence`、`momentum_divergence`、`momentum` 等策略族名填入 `strategy_mode`，导致策略候选整批 fallback 的问题 |
| 触发来源 | 4 角色 local futures swarm 中基本面套利专家 3 个策略候选全部因 `strategy_mode` 不属于内部枚举而失败 |
| 涉及模块 | `agents/strategy_agent.py`，`tests/unit/test_strategy_agent_normalization.py` |
| 复现方式 | 构造真实日志中的 `template_name=futures_cross_sectional_long_short` + `strategy_mode=price_volume_divergence`，以及 `template_name=futures_time_series_historical_percentile` + `strategy_mode=momentum_divergence` |
| 修改摘要 | StrategyAgent 将常见策略族名视作可恢复别名，并优先从 `template_name` 推断 `cross_sectional` 或 `time_series`；`selection_rule=rank/ranking` 归一化为 cross-sectional 的 `top_bottom_n` 或 time-series 的 `threshold` |
| 验证命令 | `pytest -q tests/unit/test_strategy_agent_normalization.py tests/unit/test_strategy_critic.py tests/unit/test_strategy_output_schema.py tests/unit/test_agent_workflow_regressions.py tests/unit/test_factor_agent_json.py` |
| 验证结果 | 30 passed |
| 验证命令 | `python -m py_compile agents/strategy_agent.py agents/strategy_critic.py agents/eval_agent.py agents/factor_agent.py schemas/messages.py` |
| 验证结果 | 通过 |
| 验证命令 | `git diff --check -- agents/strategy_agent.py tests/unit/test_strategy_agent_normalization.py agents/eval_agent.py tests/unit/test_agent_workflow_regressions.py regression_log.md` |
| 验证结果 | 通过，无 whitespace error |
| 剩余风险 | 仍可能出现新的任意策略族名；当前仅对真实日志和高频可推断别名做保守映射 |
| 下一步 | 重新执行 4 角色 300 轮 local futures swarm，确认该类策略候选不再整批 fallback |

### 2026-04-28 17:58 - EvalAgent review 空响应兜底

| 字段 | 内容 |
| --- | --- |
| 目标 | 修复真实回测已完成后，EvalAgent 因 LLM review 返回空字符串导致 `ReflexiveReviewOutput` JSON 解析失败、子 agent 在 eval 节点报错的问题 |
| 触发来源 | 4 角色 local futures swarm 中动量专家第 3 轮真实回测完成后，review 阶段报 `Invalid JSON: EOF while parsing a value` |
| 涉及模块 | `agents/eval_agent.py`，`tests/unit/test_agent_workflow_regressions.py` |
| 复现方式 | 将 EvalAgent 的 review LLM 替换为空响应，同时让 `_execute_alphaeval_backtest` 返回真实指标 |
| 修改摘要 | EvalAgent review 解析失败或空响应时不再让节点失败，改用确定性指标评审兜底；真实 metrics、best snapshot、RAG/Wiki 后续链路继续保留 |
| 验证命令 | `pytest -q tests/unit/test_agent_workflow_regressions.py tests/unit/test_factor_agent_json.py tests/unit/test_strategy_agent_normalization.py tests/unit/test_strategy_output_schema.py tests/unit/test_strategy_critic.py` |
| 验证结果 | 29 passed |
| 验证命令 | `python -m py_compile agents/eval_agent.py agents/factor_agent.py agents/strategy_agent.py agents/strategy_critic.py schemas/messages.py` |
| 验证结果 | 通过 |
| 验证命令 | `git diff --check -- agents/eval_agent.py tests/unit/test_agent_workflow_regressions.py agents/strategy_agent.py tests/unit/test_strategy_agent_normalization.py regression_log.md` |
| 验证结果 | 通过，无 whitespace error |
| 剩余风险 | 兜底 review 只基于 IC、Rank IC、Sharpe、Drawdown 做保守判断，不替代 LLM 的细粒度研究建议 |
| 下一步 | 重新执行 4 角色 300 轮 local futures swarm，确认 review 空响应不再中断子 agent |

### 2026-04-28 17:51 - StrategyAgent compact longshort 别名归一化

| 字段 | 内容 |
| --- | --- |
| 目标 | 修复真实 swarm 中 LLM 输出 `strategy_mode=longshort`、`direction=long_and_short` 时策略候选整批校验失败并 fallback 到模板的问题 |
| 触发来源 | 4 角色 local futures swarm 运行中，基本面套利专家 3 个策略候选全部因 `strategy_mode='longshort'` 未归一化失败 |
| 涉及模块 | `agents/strategy_agent.py`，`tests/unit/test_strategy_agent_normalization.py` |
| 复现方式 | 用真实日志中的 `strategy_mode=longshort`、`direction=long_and_short` 构造 futures 策略候选 |
| 修改摘要 | 将 compact `longshort` 和 `long_and_short` 别名纳入策略模式/方向归一化；futures 下映射为 `time_series` + `long_short`，避免可恢复候选进入模板 fallback |
| 验证命令 | `pytest -q tests/unit/test_strategy_agent_normalization.py tests/unit/test_strategy_critic.py tests/unit/test_strategy_output_schema.py` |
| 验证结果 | 21 passed |
| 验证命令 | `python -m py_compile agents/strategy_agent.py agents/strategy_critic.py schemas/messages.py` |
| 验证结果 | 通过 |
| 剩余风险 | 需要重新跑同一 swarm 命令确认真实长跑不再出现该别名导致的整批 fallback；其他未知 LLM 枚举别名仍可能被跳过 |
| 下一步 | 重新执行 4 角色 300 轮 local futures swarm 并继续监控 StrategyAgent 日志 |

### 2026-04-28 17:40 - FactorAgent 非法反斜杠 JSON 容错

| 字段 | 内容 |
| --- | --- |
| 目标 | 修复真实 swarm 中 FactorAgent 因 LLM 返回 LaTeX 单反斜杠导致 `Invalid \escape`，使子 agent 在 factor_agent 节点报错的问题 |
| 触发来源 | 本地 futures swarm 运行到第 2 轮时出现 `Unparseable LLM JSON response: Invalid \escape`；同时策略层又暴露 `long_high_short_low/top_n_and_bottom_n/statistical_arbitrage` 别名 |
| 涉及模块 | `agents/factor_agent.py`，`agents/strategy_agent.py`，`tests/unit/test_factor_agent_json.py`，`tests/unit/test_strategy_agent_normalization.py` |
| 复现方式 | 构造包含 `\max`、`\rho`、`\alpha` 等 JSON 非法转义的 LLM payload；构造 `direction=long_high_short_low`、`selection_rule=top_n_and_bottom_n` 的策略候选 |
| 修改摘要 | FactorAgent 解析 LLM JSON 时增加 string-aware 反斜杠修复，保留合法 `\"/\\/\/\uXXXX` 转义，修复 LaTeX 单反斜杠；策略候选归一化增加多空方向、top/bottom 组合和统计套利模式别名 |
| 验证命令 | `pytest -q tests/unit/test_factor_agent_json.py tests/unit/test_strategy_agent_normalization.py tests/unit/test_strategy_output_schema.py tests/unit/test_strategy_critic.py tests/unit/test_agent_workflow_regressions.py` |
| 验证结果 | 27 passed |
| 验证命令 | `pytest -q tests/unit/test_parameter_matrix.py tests/unit/test_settings.py` |
| 验证结果 | 2541 passed |
| 验证命令 | `python -m py_compile agents/factor_agent.py agents/strategy_agent.py agents/strategy_critic.py schemas/messages.py` |
| 验证结果 | 通过 |
| 剩余风险 | 仍需重新完整跑 swarm；解析器只修复 JSON 字符串内非法反斜杠，若 LLM 返回截断 JSON 或缺必填字段仍会报错 |
| 下一步 | 重新执行 4 角色 300 轮 local futures swarm 并继续监控 FactorAgent/StrategyAgent |

### 2026-04-28 17:31 - 策略候选枚举别名归一化

| 字段 | 内容 |
| --- | --- |
| 目标 | 修复真实 swarm 中 StrategyAgent 对 LLM 候选字段值过严，导致 `both/quantile/zscore/biweekly`、中文策略模式描述等可恢复别名全部被丢弃的问题 |
| 触发来源 | 重新跑本地 futures swarm 时，真实有效因子进入策略阶段后出现 `All LLM candidates failed StrategyConfig validation`，只能 fallback 到模板 |
| 涉及模块 | `agents/strategy_agent.py`，`agents/strategy_critic.py`，`tests/unit/test_strategy_agent_normalization.py`，`tests/unit/test_strategy_critic.py` |
| 复现方式 | 用真实日志中的别名构造候选：`direction=both`、`selection_rule=quantile/zscore/signal_threshold/all`、`rebalance_freq=biweekly`、`strategy_mode=趋势跟踪/signal/ranking`，以及 `bottom_n=0` |
| 修改摘要 | 在进入严格 `StrategyConfig` 前增加候选归一化：常见英文/中文枚举别名映射为内部枚举；time_series 的 top/quantile/zscore/all 统一为 threshold；ranking 统一为 cross_sectional；无效非正 count 清理；阈值策略缺少阈值时补模板默认阈值；StrategyCritic 同步使用归一化后的候选记录 |
| 验证命令 | `pytest -q tests/unit/test_strategy_agent_normalization.py tests/unit/test_strategy_output_schema.py tests/unit/test_strategy_critic.py tests/unit/test_agent_workflow_regressions.py` |
| 验证结果 | 23 passed |
| 验证命令 | `pytest -q tests/unit/test_parameter_matrix.py tests/unit/test_settings.py` |
| 验证结果 | 2541 passed |
| 验证命令 | `python -m py_compile agents/strategy_agent.py agents/strategy_critic.py schemas/messages.py core/settings.py manager.py` |
| 验证结果 | 通过 |
| 剩余风险 | 仍需重新完整跑 swarm，确认真实 LLM 候选不再全部 fallback；不可识别枚举仍会被跳过，避免把任意文本误映射成交易配置 |
| 下一步 | 重新执行 4 角色 300 轮 local futures swarm 并重点观察 StrategyAgent/StrategyCritic 日志 |

### 2026-04-28 17:22 - 策略 LLM 输出空字典容错

| 字段 | 内容 |
| --- | --- |
| 目标 | 修复策略生成/评审阶段 LLM 返回 `counts=null`、`thresholds=null` 或字典内部值为 `null` 时触发 fallback/critic halt 的问题 |
| 触发来源 | 本地 futures 长跑真实回测阶段日志显示 StrategyAgent/StrategyCritic 因 Pydantic 校验失败降级，主回测指标虽真实但策略链路未完整执行 |
| 涉及模块 | `schemas/messages.py`，`tests/unit/test_strategy_output_schema.py` |
| 复现方式 | 用 `StrategyProposalBatchOutput.model_validate_json` 和 `RefinementProposalOutput.model_validate_json` 校验包含 `null` 策略字典字段的 LLM payload |
| 修改摘要 | 对策略候选的 `thresholds/counts/holding_constraints/cost_model` 做前置规范化：字段为 `null` 时转为空字典，字典内 `null` 值移除；新增 schema 回归测试覆盖 StrategyAgent 和 StrategyCritic 两类结构化输出 |
| 验证命令 | `pytest -q tests/unit/test_strategy_output_schema.py tests/unit/test_strategy_critic.py tests/unit/test_agent_workflow_regressions.py` |
| 验证结果 | 19 passed |
| 验证命令 | `python -m py_compile schemas/messages.py agents/strategy_agent.py agents/strategy_critic.py` |
| 验证结果 | 通过 |
| 验证命令 | `pytest -q tests/unit/test_parameter_matrix.py tests/unit/test_settings.py` |
| 验证结果 | 2541 passed |
| 剩余风险 | 仍需重新跑完整 swarm，确认真实 LLM 输出下不再降级；本修复只处理可恢复的空字典/空值，不掩盖缺失必填策略字段 |
| 下一步 | 重新执行 4 角色 300 轮 local futures swarm，并继续监控真实日志 |

### 2026-04-28 17:12 - 参数组合矩阵校验前移

| 字段 | 内容 |
| --- | --- |
| 目标 | 检测 CLI/settings 枚举参数全组合，避免 settings 放行但 evaluator 后续失败 |
| 触发来源 | 用户要求“检测全部参数组合是否会出现任何问题” |
| 涉及模块 | `core/settings.py`，`tests/unit/test_parameter_matrix.py`，`tests/unit/test_settings.py` |
| 复现方式 | 枚举 `mode/data_backend/engine/market_mode/market_profile/market_profiles/local_data_layout` 后发现 settings 放行 324 个基础组合，其中 144 个到 evaluator 才失败 |
| 修改摘要 | 将组合约束前移到 settings：`qlib` 后端必须配 `qlib` 模式且不支持 futures/mixed；`ricequant/local` 后端必须配 `ricequant` 模式；RiceQuant 仅支持 cn_stock 且不支持 mixed；新增参数矩阵测试覆盖枚举组合和 provider/embedding/reasoning 组合 |
| 验证命令 | `pytest -q tests/unit/test_parameter_matrix.py tests/unit/test_settings.py` |
| 验证结果 | 2541 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 2660 passed |
| 验证命令 | `git diff --check -- core/settings.py tests/unit/test_settings.py tests/unit/test_parameter_matrix.py regression_log.md core/alphaeval/rq_eval.py` |
| 验证结果 | 通过，无 whitespace error |
| 剩余风险 | “全部组合”仅覆盖有限枚举和代表性自由文本值；真实 LLM API key、真实 qlib/RiceQuant 数据初始化、任意日期/roles/模型名无法穷举 |
| 下一步 | 若需要运行级别穷举，应增加 `--dry-run-config` CLI，只做初始化和 evaluator factory，不触发 LLM 长调用 |

### 2026-04-28 17:07 - 本地 futures 默认使用完整主力数据

| 字段 | 内容 |
| --- | --- |
| 目标 | 修复 `--data-backend local` 默认命中仓库短样本，导致 2015-2020 评估 IC 全 0 和分层图报空的问题 |
| 触发来源 | 用户追问本地 futures 长跑结果如何修复 |
| 涉及模块 | `core/settings.py`，`core/alphaeval/rq_eval.py` |
| 复现方式 | 原自动路径解析到 `data/local_futures/dominant/1d`，仅 70 行、3 个品种、2015-01-05 到 2015-04-16；完整数据位于 `../llm/data/local_futures/dominant/1d` |
| 修改摘要 | futures local 自动发现优先使用相邻 `../llm` 完整主力连续数据；分层收益按实际横截面动态调整组数，避免 4 个品种固定切 5 组时丢图 |
| 验证命令 | `python - <<'PY'\nfrom core.settings import build_settings\nfrom core.local_data import load_local_ohlcv\ns = build_settings({'max_iterations':300,'mode':'ricequant','data_backend':'local','llm_provider':'deepseek','llm_model':'deepseek-v4-flash','embedding_provider':'glm','market_start':'2015-01-01','market_end':'2020-12-01','roles':['动量专家','波动率专家','统计套利专家','基本面套利专家']})\nprint(s.market_profile)\nprint(s.local_data_path)\ndf = load_local_ohlcv(s.local_data_path, market_profile=s.market_profile, start_date=s.market_start, end_date=s.market_end)\nprint('rows', len(df), 'instruments', df.index.get_level_values('instrument').nunique())\nprint('range', df.index.get_level_values('datetime').min(), df.index.get_level_values('datetime').max())\nPY` |
| 验证结果 | 通过；解析为 `futures` / `../llm/data/local_futures/dominant/1d`，加载 5626 行、4 个品种、2015-01-05 到 2020-12-01 |
| 验证命令 | `python - <<'PY'\nfrom core.alphaeval.local_eval import LocalDataEval\nexpr='Rank(Div(Sub($close, Ref($close,20)), Ref($close,20)))'\ne=LocalDataEval([expr], test_start_date='2015-01-01', test_end_date='2020-12-01', local_data_path='../llm/data/local_futures/dominant/1d', market_profile='futures', engine='pandas')\ne.run()\nprint('ic', e.ic, 'rankic', getattr(e, 'rankic', None), 'sharpe', getattr(e, 'sharpe', None))\nprint('plots', e.plot_paths)\nPY` |
| 验证结果 | 通过；IC=0.0045、RankIC=0.0048、Sharpe≈0.24，生成 equity 和 layers 图 |
| 验证命令 | `pytest -q tests/unit/test_settings.py tests/unit/test_agent_workflow_regressions.py tests/unit/test_rq_eval_metrics.py tests/test_operators.py tests/test_dry_run.py` |
| 验证结果 | 21 passed |
| 验证命令 | `git diff --check -- core/settings.py core/alphaeval/rq_eval.py` |
| 验证结果 | 通过，无 whitespace error |
| 剩余风险 | 尚未重新完整跑 4 角色 300 上限长任务；完整数据横截面仍只有 4 个主力品种，IC 稳定性有限 |
| 下一步 | 用原命令重新跑 swarm，确认不再使用短样本；如需要更大横截面，显式传 `--local-data-path ../llm/data/local_futures/contracts/1d` 做合约池实验 |

### 2026-04-28 14:54 - RAG 单测去除真实 embedding 依赖

| 字段 | 内容 |
| --- | --- |
| 目标 | 对齐当前项目进度时复核 RAG/API/Manager/local data/settings 相关未提交改动，并修复 hermetic 单测依赖外部环境的问题 |
| 触发来源 | 本轮进度对齐验证发现 `tests/test_rag.py` 在默认 LLM provider 为 `deepseek` 时回退到 HuggingFace 本地模型，网络受限下失败；完整 unit 进一步发现 `tests/unit/test_settings.py` 会被本机 `.env` 中的 `DEEPSEEK_API_KEY` 污染 |
| 涉及模块 | `wiki-rag`，`settings-runtime-path`，`tests/test_rag.py`，`tests/unit/test_settings.py` |
| 复现方式 | `pytest -q tests/unit/test_api_contract.py tests/unit/test_manager_strategy_eval.py tests/unit/test_local_data.py tests/unit/test_rq_index_futures_download.py tests/unit/test_rag_readiness.py tests/test_rag.py` 初次结果为 51 passed / 2 failed，失败用例为 `TestRAG.test_chunking`、`TestRAG.test_empty_retrieval` |
| 修改摘要 | `tests/test_rag.py` 显式使用 fake Chroma embedding function 和临时目录，避免测试初始化真实 API/HuggingFace embedding 模型或写入 tracked `data/test_db`；`tests/unit/test_settings.py` 在 Codex 显式 provider 用例中屏蔽 dotenv 加载，避免本机 `.env` 影响空环境断言 |
| 验证命令 | `pytest -q tests/test_rag.py tests/unit/test_rag_readiness.py` |
| 验证结果 | 通过，5 passed |
| 验证命令 | `pytest -q tests/unit/test_api_contract.py tests/unit/test_manager_strategy_eval.py tests/unit/test_local_data.py tests/unit/test_rq_index_futures_download.py tests/unit/test_rag_readiness.py tests/test_rag.py` |
| 验证结果 | 通过，53 passed |
| 验证命令 | `python -m py_compile tests/test_rag.py core/rag.py api.py manager.py core/local_data.py scripts/download_rq_index_futures.py` |
| 验证结果 | 通过 |
| 验证命令 | `git diff --check -- tests/test_rag.py core/rag.py api.py manager.py core/local_data.py scripts/download_rq_index_futures.py` |
| 验证结果 | 通过，无 whitespace error |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 通过，127 passed |
| 验证命令 | `git diff --check -- .` |
| 验证结果 | 通过，无 whitespace error |
| 剩余风险 | 未跑前端构建、真实 Web/TUI run lifecycle、真实 RiceQuant/LLM/RAG embedding smoke；当前确认 hermetic unit 绿，但外部依赖和交互路径仍待复核 |
| 下一步 | 完整收敛前继续跑前端 build 和手工 Web/TUI smoke，并清理/归档 `local-dist/` 等大体积产物 |

### 2026-04-22 - 接入本地 Codex LLM provider

| 字段 | 内容 |
| --- | --- |
| 目标 | 新增 `llm_provider=codex`，通过本地 `codex exec` 替代现有文本生成 LLM API |
| 触发来源 | 用户要求接入本地 Codex 调用能力作为 LLM API 替代选项 |
| 涉及模块 | `core/llm.py`，`core/codex_llm.py`，`core/settings.py`，`api.py`，`main.py`，`README.md`，`instruction.md` |
| 复现方式 | 新增 fake Codex CLI 单测，验证 LangChain wrapper、provider 显式选择、API 请求校验和 embedding 拒绝逻辑 |
| 修改摘要 | 新增 `CodexChatModel`；`get_llm(provider="codex")` 返回本地 Codex wrapper；settings/API 接受 Codex 作为 LLM provider 但拒绝作为 embedding provider；CLI choices 和文档同步 |
| 验证命令 | `python -m py_compile core/codex_llm.py core/llm.py core/settings.py api.py main.py tui.py` |
| 验证结果 | 通过 |
| 验证命令 | `pytest -q tests/unit/test_codex_llm.py tests/unit/test_settings.py tests/unit/test_api_contract.py` |
| 验证结果 | 39 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 112 passed |
| 验证命令 | `git diff --check -- core/codex_llm.py core/llm.py core/settings.py api.py main.py README.md instruction.md tests/unit/test_settings.py tests/unit/test_api_contract.py tests/unit/test_codex_llm.py` |
| 验证结果 | 通过，无 whitespace error |
| 剩余风险 | 未真实调用线上 Codex 模型，只用 fake CLI 验证命令边界；Swarm 并发启动多个 Codex CLI 的资源占用仍需真实环境观察 |
| 下一步 | 如真实运行出现资源争用，再增加 `AIMINER_CODEX_MAX_CONCURRENT` 或改为串行锁 |

### 2026-04-22 - TUI Swarm API 自动探测与超时诊断

| 字段 | 内容 |
| --- | --- |
| 目标 | 修复 TUI 固定请求 `127.0.0.1:8000` 导致 `Failed to start Swarm` 难以诊断的问题 |
| 触发来源 | 用户反馈 TUI 显示 `fail to start swarm: Swarm API POST http://127.0.0.1...` |
| 涉及模块 | `tui.py` |
| 复现方式 | 本机 `127.0.0.1:8000` 连接后超时，且存在多个旧 `uvicorn api:app` 进程占用 8000-8003；默认 TUI POST 到 8000 会超时 |
| 修改摘要 | TUI 未显式设置 `AIMINER_API_BASE_URL` 时自动探测 `127.0.0.1:8000-8020` 的健康 API；探测到其他端口时显示切换提示；探测不到时立即给出启动/设置端口的错误提示，不再盲目等待 POST 超时 |
| 验证命令 | `python -m py_compile tui.py` |
| 验证结果 | 通过 |
| 验证命令 | `python - <<'PY'\nimport os\nos.environ.pop('AIMINER_API_BASE_URL', None)\nfrom tui import TUIApp\napp = TUIApp()\ntry:\n    app._swarm_api_request_sync('GET','/api/swarm/status',None,None)\nexcept Exception as e:\n    print(type(e).__name__, str(e))\nPY` |
| 验证结果 | 返回 `RuntimeError No responsive AIMiner API found...`，错误信息可操作 |
| 验证命令 | `git diff --check -- tui.py` |
| 验证结果 | 通过，无 whitespace error |
| 剩余风险 | 当前机器上仍有旧 uvicorn 进程占用 8000-8003；未自动 kill，需用户确认后清理或重启后端 |
| 下一步 | 清理旧 API 进程并重新运行 `./start_web.sh`，或用 `AIMINER_API_BASE_URL=http://127.0.0.1:<port> python tui.py` 显式指定健康后端 |

### 2026-04-22 - Codex provider 增加思考强度选项

| 字段 | 内容 |
| --- | --- |
| 目标 | 为本地 Codex LLM provider 增加 `low/medium/high/xhigh` 思考强度配置，并贯穿 CLI、API、Web、TUI 和 Agent 调用链 |
| 触发来源 | 用户询问调用级别后要求“加入思考强度选项” |
| 涉及模块 | `core/codex_llm.py`，`core/settings.py`，`core/llm.py`，`api.py`，`main.py`，`manager.py`，`sub_agent.py`，`app_workflow/graph.py`，`frontend/src/pages/SwarmRunsPage.tsx`，`tui.py` |
| 复现方式 | 新增/扩展 fake Codex CLI 单测，验证 `model_reasoning_effort` 参数、环境变量默认值、settings/API 校验和非法值拒绝 |
| 修改摘要 | 新增 `llm_reasoning_effort` 配置；Codex wrapper 调用 `codex exec -c model_reasoning_effort="..."`；Web/TUI 增加 Reasoning Effort 字段；CLI 增加 `--llm-reasoning-effort`；文档同步 |
| 验证命令 | `python -m py_compile core/codex_llm.py core/llm.py core/settings.py api.py main.py manager.py sub_agent.py app_workflow/graph.py app_workflow/state.py agents/idea_agent.py agents/factor_agent.py agents/eval_agent.py agents/strategy_agent.py agents/strategy_critic.py agents/summary_agent.py agents/portfolio_agent.py core/hybrid_knowledge.py core/wiki_bootstrapper.py tui.py` |
| 验证结果 | 通过 |
| 验证命令 | `pytest -q tests/unit/test_codex_llm.py tests/unit/test_settings.py tests/unit/test_api_contract.py` |
| 验证结果 | 45 passed |
| 验证命令 | `pytest -q tests/unit` |
| 验证结果 | 118 passed |
| 验证命令 | `cd frontend && npm run build` |
| 验证结果 | 通过，保留既有 Monaco 大 chunk warning |
| 验证命令 | `git diff --check -- core/codex_llm.py core/llm.py core/settings.py api.py main.py manager.py sub_agent.py app_workflow/graph.py app_workflow/state.py agents core/hybrid_knowledge.py core/wiki_bootstrapper.py tui.py frontend/src/pages/SwarmRunsPage.tsx README.md instruction.md tests/unit/test_codex_llm.py tests/unit/test_settings.py tests/unit/test_api_contract.py` |
| 验证结果 | 通过，无 whitespace error |
| 剩余风险 | 仍未真实启动多路 Codex Swarm 压测；`PortfolioAgent.with_structured_output` 对自定义 Codex wrapper 的兼容性后续需要单独实测 |
| 下一步 | 真实运行 `llm_provider=codex,llm_reasoning_effort=xhigh` 的单 agent smoke，确认 Codex CLI 输出结构化 JSON 的稳定性 |

### 2026-04-21 - 建立自改进文档闭环

| 字段 | 内容 |
| --- | --- |
| 目标 | 落实 `improvement_plan.md`、`verification_matrix.md`、`regression_log.md` 三个自改进支撑文件 |
| 触发来源 | 用户要求先落实三个文件，用于后续 Codex 自测和自改进 |
| 涉及模块 | `docs`，`improvement_plan.md`，`verification_matrix.md`，`regression_log.md` |
| 复现方式 | 文档治理任务，不涉及运行时 bug 复现 |
| 修改摘要 | 在改进计划中新增自改进执行协议、验证层级、停止条件、优先级队列和文档联动规则；新增验证矩阵；新增回归日志模板、基线和待复核项 |
| 验证命令 | `git diff --check -- improvement_plan.md verification_matrix.md regression_log.md` |
| 验证结果 | 通过，无 whitespace error |
| 剩余风险 | 三个文件只建立流程，不代表真实环境 stop run、WebSocket、Wiki migrate 已完成复核 |
| 下一步 | 执行 diff check 后，把结果回填本条记录 |
