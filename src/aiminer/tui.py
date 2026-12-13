# --- Imports & Configuration ---
import argparse
import asyncio
from contextlib import contextmanager
import json
import multiprocessing
import os
from pathlib import Path
import shlex
import sqlite3
import subprocess
import sys
import tempfile
import traceback
import urllib.error
import urllib.parse
import urllib.request

from loguru import logger
from textual.app import App, ComposeResult
from textual.containers import Container, Horizontal, Vertical, VerticalScroll
from textual.widgets import (
    Button,
    Checkbox,
    DataTable,
    Footer,
    Header,
    Input,
    Label,
    Markdown,
    RichLog,
    Static,
    TabbedContent,
    TabPane,
    TextArea,
)
from textual_plotext import PlotextPlot

# Import core backend directly to make TUI standalone
from aiminer.core import manual_runner
from aiminer.core.settings import build_settings
from aiminer.core.strategy import StrategyConfig, strategy_templates


# --- Helper Functions ---
@contextmanager
def _db_connect(path: str):
    """WAL-enabled read connection — won't block swarm writes.

    A context manager (rather than a bare connection) so the handle is always
    closed: `with conn:` only commits/rolls back, it does not close, and the
    TUI opened a fresh connection on every table load.
    """
    conn = sqlite3.connect(path)
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.row_factory = sqlite3.Row
        yield conn
    finally:
        conn.close()


# --- Main Application Class ---
def resolve_tui_css_path() -> str | None:
    """Locate the Textual stylesheet for the TUI.

    The stylesheet ships inside the package; a repository checkout or an
    explicit ``AIMINER_TUI_CSS`` override may point elsewhere. Returning
    ``None`` lets the TUI start with Textual's default theme instead of
    crashing when the file is missing.
    """
    override = os.getenv("AIMINER_TUI_CSS")
    if override:
        candidate = Path(override).expanduser()
        if candidate.is_file():
            return str(candidate)
        print(
            f"warning: AIMINER_TUI_CSS={override!r} does not exist; "
            "falling back to the bundled stylesheet",
            file=sys.stderr,
        )
    here = Path(__file__).resolve()
    candidates = [
        here.with_name("tui.tcss"),
        here.parents[2] / "tui.tcss" if len(here.parents) > 2 else here,
    ]
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return None


class TUIApp(App):
    CSS_PATH = resolve_tui_css_path()
    BINDINGS = [
        ("q", "quit", "Quit"),
        ("e", "edit_code", "Edit code (Nvim)"),
        ("r", "run_backtest", "Run Backtest"),
        ("j", "vim_down", "Down"),
        ("k", "vim_up", "Up"),
        ("h", "vim_left", "Left"),
        ("l", "vim_right", "Right"),
    ]

    def __init__(self, *args, **kwargs):
        kwargs.pop("manager_ctx", None)
        super().__init__(*args, **kwargs)
        self.settings = build_settings()
        self.db_path = str(self.settings.db_path)
        self.current_expression = "Rank(Delta($close, 5))"
        self.strategy_defaults = strategy_templates()
        self.current_strategy_json = json.dumps(
            self.strategy_defaults["cs_top_bottom"].model_dump(mode="json"),
            ensure_ascii=False,
            indent=2,
        )
        self.swarm_running = False
        self.swarm_stopping = False
        self.swarm_run_id = None
        self.swarm_log_offset = 0
        self.swarm_poll_task = None
        self.swarm_api_token = os.getenv("AIMINER_AUTH_TOKEN", "")
        self.swarm_api_base_url_explicit = bool(
            os.getenv("AIMINER_API_BASE_URL")
        )
        self.swarm_api_base_url = (
            os.getenv("AIMINER_API_BASE_URL")
            or self._detect_swarm_api_base_url()
            or "http://127.0.0.1:8000"
        ).rstrip("/")
        self.swarm_poll_interval = self._to_positive_float(
            os.getenv("AIMINER_TUI_SWARM_POLL_INTERVAL", "0.8"), 0.8
        )
        self.swarm_log_batch = self._to_positive_int(
            os.getenv("AIMINER_TUI_SWARM_LOG_BATCH", "100"), 100
        )
        self.selected_factor_seed = None

    @staticmethod
    def _to_int(value: str, default: int) -> int:
        try:
            return int(value)
        except (TypeError, ValueError):
            return default

    @staticmethod
    def _to_positive_int(value: str, default: int) -> int:
        try:
            parsed = int(value)
            return parsed if parsed > 0 else default
        except (TypeError, ValueError):
            return default

    @staticmethod
    def _to_positive_float(value: str, default: float) -> float:
        try:
            parsed = float(value)
            return parsed if parsed > 0 else default
        except (TypeError, ValueError):
            return default

    @staticmethod
    def _color_for_level(level: str) -> str:
        lvl = (level or "").upper()
        if lvl == "ERROR":
            return "red"
        if lvl == "WARNING":
            return "yellow"
        if lvl == "SUCCESS":
            return "green"
        return "white"

    def _swarm_api_url(self, path: str) -> str:
        path = path.lstrip("/")
        return f"{self.swarm_api_base_url}/{path}"

    def _swarm_api_headers(self) -> dict:
        headers = {"Content-Type": "application/json"}
        if self.swarm_api_token:
            headers["Authorization"] = f"Bearer {self.swarm_api_token}"
            headers["X-API-Key"] = self.swarm_api_token
        return headers

    @staticmethod
    def _api_port_candidates() -> list[int]:
        raw = os.getenv("AIMINER_TUI_API_PORTS", "").strip()
        if raw:
            ports = []
            for item in raw.split(","):
                item = item.strip()
                if not item:
                    continue
                if "-" in item:
                    start, end = item.split("-", 1)
                    ports.extend(range(int(start), int(end) + 1))
                else:
                    ports.append(int(item))
            return list(dict.fromkeys(ports))
        return list(range(8000, 8021))

    def _is_swarm_api_reachable(
        self, base_url: str, timeout: float = 0.25
    ) -> bool:
        url = f"{base_url.rstrip('/')}/api/swarm/status"
        req = urllib.request.Request(
            url, method="GET", headers=self._swarm_api_headers()
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout):
                return True
        except urllib.error.HTTPError as exc:
            # 401/403 means the API is alive but auth is misconfigured.
            return exc.code in {401, 403}
        except Exception:
            return False

    def _detect_swarm_api_base_url(self) -> str | None:
        for port in self._api_port_candidates():
            base_url = f"http://127.0.0.1:{port}"
            if self._is_swarm_api_reachable(base_url):
                return base_url
        return None

    def _ensure_swarm_api_base_url(self) -> bool:
        if self.swarm_api_base_url_explicit:
            return True
        if self._is_swarm_api_reachable(self.swarm_api_base_url):
            return True
        detected = self._detect_swarm_api_base_url()
        if detected:
            self.swarm_api_base_url = detected.rstrip("/")
            return True
        return False

    def _api_unreachable_hint(self) -> str:
        return (
            "No responsive AIMiner API found. Start ./start_web.sh, or set "
            "AIMINER_API_BASE_URL=http://127.0.0.1:<port>. If start_web.sh "
            "auto-switched ports because 8000 was occupied, TUI must use that port."
        )

    async def _swarm_api_request(
        self,
        method: str,
        path: str,
        payload: dict | None = None,
        params: dict | None = None,
    ) -> dict:
        return await asyncio.to_thread(
            self._swarm_api_request_sync, method, path, payload, params
        )

    def _swarm_api_request_sync(
        self, method: str, path: str, payload: dict | None, params: dict | None
    ) -> dict:
        if not self._ensure_swarm_api_base_url():
            raise RuntimeError(self._api_unreachable_hint())
        url = self._swarm_api_url(path)
        if params:
            url = f"{url}?{urllib.parse.urlencode(params)}"
        data = None
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            method=method,
            headers=self._swarm_api_headers(),
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="ignore")
            raise RuntimeError(
                f"Swarm API {method} {url} failed: {exc.code} {detail}"
            ) from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(
                f"Swarm API {method} {url} unreachable: {exc}"
            ) from exc
        except TimeoutError as exc:
            raise RuntimeError(
                f"Swarm API {method} {url} timed out. {self._api_unreachable_hint()}"
            ) from exc
        except Exception as exc:
            raise RuntimeError(
                f"Swarm API {method} {url} error: {exc}"
            ) from exc

        if not raw:
            return {}
        try:
            return json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError as exc:
            raise RuntimeError(
                f"Swarm API {method} {url} returned invalid JSON payload"
            ) from exc

    @staticmethod
    def _format_swarm_log_line(event: dict) -> str:
        event_type = event.get("type")
        if event_type == "log":
            level = event.get("level", "INFO")
            role = event.get("role", "System")
            message = event.get("message", "")
            color = TUIApp._color_for_level(str(level))
            timestamp = event.get("timestamp")
            prefix = f"[{timestamp}] " if timestamp else ""
            return f"{prefix}[[bold {color}]{level}[/bold {color}]] [cyan]{role}[/cyan]: {message}"

        if event_type == "status":
            status = event.get("status") or event.get("event") or "status"
            return f"[[bold blue]STATUS[/bold blue]] run={event.get('run_id')} status={status}"

        if event_type == "summary":
            return f"[[bold blue]SUMMARY[/bold blue]] factors={event.get('factor_count', 0)} strategies={event.get('strategy_count', 0)}"

        return f"[[bold blue]EVENT[/bold blue]] {event}"

    def _append_swarm_log_lines(self, lines: list[str]) -> None:
        if not lines:
            return
        self.query_one("#swarm-logs", RichLog).write("\n".join(lines))

    # --- UI Composition ---
    def compose(self) -> ComposeResult:
        yield Header()
        with TabbedContent(initial="swarm-tab", id="main-tabs"):
            with TabPane("Auto Miner (Swarm)", id="swarm-tab"):
                with Horizontal():
                    with VerticalScroll(classes="box", id="swarm-config"):
                        yield Label("Swarm Configuration", classes="title")

                        yield Label("Iterations:")
                        yield Input(value="30", id="swarm-iter")

                        yield Label("Mode (ricequant/qlib):")
                        yield Input(value="ricequant", id="swarm-mode")

                        yield Label("Data Backend:")
                        yield Input(value="ricequant", id="swarm-backend")

                        yield Label("Engine (pandas/polars):")
                        yield Input(value="polars", id="swarm-engine")

                        yield Label("LLM Provider:")
                        yield Input(value="kimi", id="swarm-provider")

                        yield Label("LLM Model:")
                        yield Input(
                            value="kimi-k2-turbo-preview", id="swarm-model"
                        )

                        yield Label(
                            "LLM Reasoning Effort (low/medium/high/xhigh, Codex only):"
                        )
                        yield Input(value="", id="swarm-reasoning-effort")

                        yield Label("LLM Base URL:")
                        yield Input(value="", id="swarm-base-url")

                        yield Label("Embedding Provider:")
                        yield Input(value="openai", id="swarm-embed")

                        yield Label("Market Mode:")
                        yield Input(value="single", id="swarm-market-mode")

                        yield Label("Market Profile:")
                        yield Input(value="cn_stock", id="swarm-market-profile")

                        yield Label("Market Profiles:")
                        yield Input(
                            value="cn_stock,us_stock,futures",
                            id="swarm-market-profiles",
                        )

                        yield Label("Local Data Path:")
                        yield Input(value="", id="swarm-local-data-path")

                        yield Label("Local Data Layout:")
                        yield Input(value="auto", id="swarm-local-data-layout")

                        yield Label("Market Start:")
                        yield Input(value="2015-01-01", id="swarm-start")

                        yield Label("Market End:")
                        yield Input(value="2020-12-01", id="swarm-end")

                        yield Checkbox(
                            "Parallel Execution",
                            value=True,
                            id="swarm-parallel",
                        )

                        yield Label("Roles (One per line):")
                        default_roles = (
                            "Momentum expert focused on Hurst exponent and fractal dimension\n"
                            "Price-volume expert mining high-frequency volume-price correlation\n"
                            "Industry-neutral expert driven by macro cycle regime switches\n"
                            "Market-regime expert using hidden Markov state identification\n"
                            "ML expert focused on nonlinear factor synthesis and cross-validation\n"
                            "Order-book expert capturing micro trends via order-flow imbalance\n"
                            "Stat-arb expert using cointegration and error-correction models\n"
                            "Risk expert monitoring fat-tail return risk and dynamic hedges\n"
                            "Text-mining expert on earnings surprises and event-driven news\n"
                            "Graph expert mining industry-chain links via networks and knowledge graphs"
                        )
                        yield TextArea(text=default_roles, id="swarm-roles")

                        with Horizontal(id="swarm-buttons"):
                            yield Button(
                                "Start Swarm",
                                id="btn-swarm-start",
                                variant="success",
                            )
                            yield Button(
                                "Stop Swarm",
                                id="btn-swarm-stop",
                                variant="error",
                                disabled=True,
                            )

                    with Vertical(classes="box", id="swarm-logs-container"):
                        yield Label("Swarm Logs", classes="title")
                        yield RichLog(
                            id="swarm-logs", markup=True, highlight=True
                        )

            with TabPane("Alpha Pool", id="pool-tab"):
                with Horizontal():
                    yield DataTable(id="factors-table", classes="box")
                    with VerticalScroll(
                        classes="box", id="pool-details-container"
                    ):
                        yield Label("Factor Details", classes="title")
                        yield Button(
                            "Seed To Strategy Tab",
                            id="btn-seed-strategy",
                            variant="primary",
                            disabled=True,
                        )
                        yield Markdown("", id="factor-details")
                        yield PlotextPlot(id="pool-chart")

            with TabPane("Manual Backtester", id="manual-tab"):
                with Vertical(classes="box", id="manual-top-box"):
                    yield Label(
                        "Current Expression (Press 'e' to edit in nvim):",
                        classes="title",
                    )
                    yield Static(
                        self.current_expression, id="expression-display"
                    )
                    with Horizontal(id="manual-date-row"):
                        yield Label("Start:")
                        yield Input(value="2017-01-01", id="manual-start")
                        yield Label("End:")
                        yield Input(value="2020-10-31", id="manual-end")
                    yield Label("Data Backend:")
                    yield Input(value="ricequant", id="manual-backend")
                    yield Label("Market Mode:")
                    yield Input(value="single", id="manual-market-mode")
                    yield Label("Market Profile:")
                    yield Input(value="cn_stock", id="manual-market-profile")
                    yield Label("Market Profiles:")
                    yield Input(value="cn_stock", id="manual-market-profiles")
                    yield Label("Local Data Path:")
                    yield Input(value="", id="manual-local-data-path")
                    yield Label("Local Data Layout:")
                    yield Input(value="auto", id="manual-local-data-layout")
                    with Horizontal(id="manual-buttons"):
                        yield Button(
                            "Edit Code (e)", id="btn-edit", variant="primary"
                        )
                        yield Button(
                            "Run Backtest (r)", id="btn-run", variant="success"
                        )

                with Horizontal(id="manual-bottom-box"):
                    with VerticalScroll(classes="box", id="metrics-container"):
                        yield Label("Metrics", classes="title")
                        yield Static(
                            "Run a backtest to see metrics here.",
                            id="metrics-display",
                        )

                    yield PlotextPlot(id="manual-chart")

            with TabPane("Strategy Backtester", id="strategy-tab"):
                with Horizontal():
                    with VerticalScroll(
                        classes="box", id="strategy-config-box"
                    ):
                        yield Label("Strategy Templates", classes="title")
                        yield Label("Template Key:")
                        yield Input(
                            value="cs_top_bottom", id="strategy-template"
                        )
                        yield Label("Strategy Mode:")
                        yield Input(value="cross_sectional", id="strategy-mode")
                        yield Label("Direction:")
                        yield Input(value="long_short", id="strategy-direction")
                        yield Label("Selection Rule:")
                        yield Input(value="top_bottom_n", id="strategy-rule")
                        yield Label("Rebalance Frequency:")
                        yield Input(value="daily", id="strategy-rebalance")
                        yield Label("Top N:")
                        yield Input(value="20", id="strategy-top-n")
                        yield Label("Bottom N:")
                        yield Input(value="20", id="strategy-bottom-n")
                        yield Label("Long Threshold:")
                        yield Input(value="0.75", id="strategy-long-threshold")
                        yield Label("Short Threshold:")
                        yield Input(value="0.25", id="strategy-short-threshold")
                        yield Label("Exit Threshold:")
                        yield Input(value="0.50", id="strategy-exit-threshold")
                        yield Label("Max Positions:")
                        yield Input(value="40", id="strategy-max-positions")
                        yield Label("Max Weight / Position:")
                        yield Input(value="0.05", id="strategy-max-weight")
                        yield Label("Min Holding Days:")
                        yield Input(value="2", id="strategy-min-holding")
                        yield Label("Commission Bps:")
                        yield Input(value="5", id="strategy-commission")
                        yield Label("Slippage Bps:")
                        yield Input(value="5", id="strategy-slippage")
                        yield Label("Market:")
                        yield Input(value="000300.XSHG", id="strategy-market")
                        yield Label("Data Backend:")
                        yield Input(value="ricequant", id="strategy-backend")
                        yield Label("Market Mode:")
                        yield Input(value="single", id="strategy-market-mode")
                        yield Label("Market Profile:")
                        yield Input(
                            value="cn_stock", id="strategy-market-profile"
                        )
                        yield Label("Market Profiles:")
                        yield Input(
                            value="cn_stock", id="strategy-market-profiles"
                        )
                        yield Label("Local Data Path:")
                        yield Input(value="", id="strategy-local-data-path")
                        yield Label("Local Data Layout:")
                        yield Input(
                            value="auto", id="strategy-local-data-layout"
                        )
                        yield Label("Start:")
                        yield Input(value="2017-01-01", id="strategy-start")
                        yield Label("End:")
                        yield Input(value="2020-10-31", id="strategy-end")
                        yield Label("Engine:")
                        yield Input(value="polars", id="strategy-engine")
                        with Horizontal(id="strategy-buttons"):
                            yield Button(
                                "Load Template",
                                id="btn-strategy-template",
                                variant="primary",
                            )
                            yield Button(
                                "Sync JSON",
                                id="btn-strategy-sync",
                                variant="default",
                            )
                            yield Button(
                                "Run Strategy",
                                id="btn-strategy-run",
                                variant="success",
                            )

                    with Vertical(classes="box", id="strategy-right-box"):
                        yield Label("Strategy JSON", classes="title")
                        yield Checkbox(
                            "Use Advanced JSON for next run",
                            value=False,
                            id="strategy-use-json",
                        )
                        yield Static(
                            "Default source is the form on the left. Enable this only when the raw JSON should override the form.",
                            id="strategy-source-hint",
                        )
                        yield TextArea(
                            text=self.current_strategy_json, id="strategy-json"
                        )
                        yield Static(
                            "Run a strategy backtest to see metrics here.",
                            id="strategy-metrics-display",
                        )
                        yield PlotextPlot(id="strategy-chart")

            with TabPane("Strategy Results", id="strategy-results-tab"):
                with Horizontal():
                    yield DataTable(id="strategies-table", classes="box")
                    with VerticalScroll(
                        classes="box", id="strategy-details-container"
                    ):
                        yield Label("Strategy Details", classes="title")
                        yield Markdown("", id="strategy-details")
                        yield PlotextPlot(id="strategy-results-chart")

        yield Footer()

    # --- Action & Event Handlers ---
    def action_vim_down(self) -> None:
        focused = self.focused
        if isinstance(focused, DataTable):
            focused.action_cursor_down()
        elif isinstance(focused, RichLog):
            focused.scroll_down()
        elif isinstance(focused, VerticalScroll):
            focused.scroll_down()
        elif isinstance(focused, TextArea):
            focused.action_cursor_down()

    def action_vim_up(self) -> None:
        focused = self.focused
        if isinstance(focused, DataTable):
            focused.action_cursor_up()
        elif isinstance(focused, RichLog):
            focused.scroll_up()
        elif isinstance(focused, VerticalScroll):
            focused.scroll_up()
        elif isinstance(focused, TextArea):
            focused.action_cursor_up()

    def action_vim_left(self) -> None:
        if isinstance(self.focused, (Input, TextArea)):
            return
        self.query_one("Tabs").action_previous_tab()

    def action_vim_right(self) -> None:
        if isinstance(self.focused, (Input, TextArea)):
            return
        self.query_one("Tabs").action_next_tab()

    @staticmethod
    def _compute_cumulative(returns: dict | list) -> list:
        """Convert a returns dict {date: ret} or list of rets to cumulative returns."""
        if isinstance(returns, dict):
            values = [returns[d] for d in sorted(returns.keys())]
        else:
            values = returns
        cum, cr = [], 1.0
        for r in values:
            cr *= 1.0 + float(r)
            cum.append(cr)
        return cum

    def on_mount(self) -> None:
        table = self.query_one("#factors-table", DataTable)
        table.cursor_type = "row"
        table.add_columns("ID", "Hypothesis", "IC", "Effective")
        strategy_table = self.query_one("#strategies-table", DataTable)
        strategy_table.cursor_type = "row"
        strategy_table.add_columns(
            "Label", "Tpl", "Source", "P", "C#", "Score", "Sharpe", "MaxDD"
        )
        self.load_factors()
        self.load_strategies()

    def load_factors(self) -> None:
        if not os.path.exists(self.db_path):
            return

        table = self.query_one("#factors-table", DataTable)
        table.clear()

        with _db_connect(self.db_path) as conn:
            cursor = conn.cursor()
            try:
                cursor.execute(
                    "SELECT id, hypothesis, ic, is_effective FROM alpha_pool "
                    "ORDER BY timestamp DESC LIMIT 500"
                )
                rows = cursor.fetchall()
            except sqlite3.OperationalError:
                try:
                    cursor.execute(
                        "SELECT id, hypothesis, ic, is_effective FROM alpha_pool "
                        "LIMIT 500"
                    )
                    rows = cursor.fetchall()
                except sqlite3.OperationalError:
                    rows = []

            for row in rows:
                d = dict(row)
                fid = d.get("id", "N/A")
                hyp = d.get("hypothesis", "")
                if hyp and len(hyp) > 40:
                    hyp = hyp[:37] + "..."
                ic_val = d.get("ic")
                ic_val = float(ic_val) if ic_val is not None else 0.0
                ic_str = f"{ic_val:.4f}"
                eff = "✓" if d.get("is_effective") else "✗"
                table.add_row(fid, hyp, ic_str, eff, key=fid)

    def load_strategies(self) -> None:
        table = self.query_one("#strategies-table", DataTable)
        table.clear()
        if not os.path.exists(self.db_path):
            return
        with _db_connect(self.db_path) as conn:
            try:
                rows = conn.execute(
                    """
                    SELECT strategy_id, label, template_name, source_factor_id,
                           is_primary, candidate_rank, selection_score, metrics_json
                    FROM strategy_backtests
                    ORDER BY ran_at DESC
                    LIMIT 500
                    """
                ).fetchall()
            except sqlite3.OperationalError:
                try:
                    rows = conn.execute(
                        """
                        SELECT strategy_id, label, NULL AS template_name, NULL AS source_factor_id,
                               NULL AS is_primary, NULL AS candidate_rank, NULL AS selection_score, metrics_json
                        FROM strategy_backtests
                        ORDER BY ran_at DESC
                        LIMIT 500
                        """
                    ).fetchall()
                except sqlite3.OperationalError:
                    rows = []
        for row in rows:
            data = dict(row)
            metrics = json.loads(data.get("metrics_json") or "{}")
            table.add_row(
                data.get("label") or "Unnamed Strategy",
                data.get("template_name") or "-",
                data.get("source_factor_id") or "-",
                "Y" if data.get("is_primary") else "",
                str(data.get("candidate_rank") or "-"),
                f"{float(data.get('selection_score') or 0.0):.4f}",
                f"{float(metrics.get('sharpe') or 0.0):.4f}",
                f"{float(metrics.get('max_drawdown') or 0.0):.4f}",
                key=data.get("strategy_id", "N/A"),
            )

    async def on_data_table_row_selected(
        self, event: DataTable.RowSelected
    ) -> None:
        row_key = event.row_key.value
        if not row_key:
            return

        if event.data_table.id == "factors-table":
            with _db_connect(self.db_path) as conn:
                row = conn.execute(
                    "SELECT * FROM alpha_pool WHERE id=?", (row_key,)
                ).fetchone()
                strategy_row = None
                row_dict = dict(row) if row else {}
                if row_dict.get("best_strategy_id"):
                    try:
                        strategy_row = conn.execute(
                            "SELECT * FROM strategy_backtests WHERE strategy_id=?",
                            (row_dict["best_strategy_id"],),
                        ).fetchone()
                    except sqlite3.OperationalError:
                        strategy_row = None

            if not row:
                return

            d = dict(row)
            metrics = json.loads(d.get("metrics_json") or "{}")
            returns = json.loads(d.get("returns_json") or "{}")
            best_strategy_summary = (
                "\n**Best Strategy:**\n- None persisted for this factor."
            )
            seed_button = self.query_one("#btn-seed-strategy", Button)
            if strategy_row:
                s = dict(strategy_row)
                best_strategy_summary = (
                    "\n**Best Strategy:**\n"
                    f"- **Strategy ID:** {s.get('strategy_id') or 'N/A'}\n"
                    f"- **Template:** {s.get('template_name') or 'N/A'}\n"
                    f"- **Primary:** {'Yes' if s.get('is_primary') else 'No'}\n"
                    f"- **Candidate Rank:** {s.get('candidate_rank') or 'N/A'}\n"
                    f"- **Selection Score:** {float(s.get('selection_score') or 0.0):.4f}\n"
                    f"- **Rationale:** {s.get('rationale') or 'N/A'}"
                )
                self.selected_factor_seed = {"factor": d, "strategy": s}
                seed_button.disabled = False
            else:
                self.selected_factor_seed = None
                seed_button.disabled = True

            ic_val = metrics.get("information_coefficient")
            if ic_val is None:
                ic_val = d.get("ic")
            ic_val = float(ic_val) if ic_val is not None else 0.0

            rank_ic_val = metrics.get("rank_ic")
            if rank_ic_val is None:
                rank_ic_val = d.get("rank_ic")
            rank_ic_val = float(rank_ic_val) if rank_ic_val is not None else 0.0

            ann_ret_val = float(metrics.get("annualized_return") or 0.0)
            max_dd_val = float(metrics.get("max_drawdown") or 0.0)

            details_md = f"""
**Hypothesis:** {d.get("hypothesis")}

**Code:**
```python
{d.get("code")}
```

**Metrics:**
- **IC:** {ic_val:.4f}
- **Rank IC:** {rank_ic_val:.4f}
- **Annualized Return:** {ann_ret_val:.4f}
- **Max Drawdown:** {max_dd_val:.4f}
- **Selection Score:** {float(d.get("selection_score") or 0.0):.4f}
- **Execution Style:** {d.get("execution_style") or "N/A"}
{best_strategy_summary}
        """
            self.query_one("#factor-details", Markdown).update(details_md)

            plt = self.query_one("#pool-chart", PlotextPlot).plt
            plt.clear_figure()
            plt.canvas_color("none")
            plt.axes_color("none")
            plt.ticks_color("white")
            if returns:
                plt.plot(
                    self._compute_cumulative(returns),
                    color="blue",
                    marker="braille",
                )
                plt.title("Cumulative Returns")
            else:
                plt.title("No Returns Data Available")
            self.query_one("#pool-chart", PlotextPlot).refresh()
            return

        if event.data_table.id == "strategies-table":
            with _db_connect(self.db_path) as conn:
                row = conn.execute(
                    "SELECT * FROM strategy_backtests WHERE strategy_id=?",
                    (row_key,),
                ).fetchone()
            if not row:
                return
            d = dict(row)
            metrics = json.loads(d.get("metrics_json") or "{}")
            returns = json.loads(d.get("daily_returns_json") or "{}")
            cfg = json.loads(d.get("strategy_config_json") or "{}")
            trade = json.loads(d.get("trade_stats_json") or "{}")
            details_md = f"""
**Strategy ID:** {d.get("strategy_id") or "N/A"}

**Label:** {d.get("label") or "Unnamed Strategy"}

**Template:** {d.get("template_name") or "N/A"}

**Source Factor:** {d.get("source_factor_id") or "N/A"}

**Primary Candidate:** {"Yes" if d.get("is_primary") else "No"}

**Candidate Rank:** {d.get("candidate_rank") or "N/A"}

**Selection Score:** {float(d.get("selection_score") or 0.0):.4f}

**Rationale:** {d.get("rationale") or "N/A"}

**Expression:**
```python
{json.loads(d.get("expression_json") or "{}").get("expression", "")}
```

**Config:**
```json
{json.dumps(cfg, ensure_ascii=False, indent=2)}
```

**Metrics:**
- **Annualized Return:** {float(metrics.get("annualized_return") or 0.0):.4f}
- **Sharpe:** {float(metrics.get("sharpe") or 0.0):.4f}
- **Max Drawdown:** {float(metrics.get("max_drawdown") or 0.0):.4f}
- **Turnover:** {float(metrics.get("turnover") or 0.0):.4f}
- **Cost Drag:** {float(metrics.get("cost_drag") or 0.0):.4f}
- **Avg Holding Period:** {float(metrics.get("average_holding_period") or 0.0):.2f}

**Trade Stats:**
```json
{json.dumps(trade, ensure_ascii=False, indent=2)}
```
            """
            self.query_one("#strategy-details", Markdown).update(details_md)
            plt = self.query_one("#strategy-results-chart", PlotextPlot).plt
            plt.clear_figure()
            plt.canvas_color("none")
            plt.axes_color("none")
            plt.ticks_color("white")
            if returns:
                plt.plot(
                    self._compute_cumulative(returns),
                    color="magenta",
                    marker="braille",
                )
                plt.title("Strategy Cumulative Returns")
            else:
                plt.title("No Strategy Returns Data")
            self.query_one("#strategy-results-chart", PlotextPlot).refresh()
            return

    async def action_edit_code(self) -> None:
        if self.query_one(TabbedContent).active == "manual-tab":
            await self._open_editor()

    async def action_run_backtest(self) -> None:
        if self.query_one(TabbedContent).active == "manual-tab":
            await self._run_backtester()
        elif self.query_one(TabbedContent).active == "strategy-tab":
            await self._run_strategy_backtester()

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-edit":
            await self._open_editor()
        elif event.button.id == "btn-run":
            await self._run_backtester()
        elif event.button.id == "btn-strategy-template":
            self._load_strategy_template()
        elif event.button.id == "btn-strategy-sync":
            self._sync_strategy_json()
        elif event.button.id == "btn-strategy-run":
            await self._run_strategy_backtester()
        elif event.button.id == "btn-seed-strategy":
            self._seed_selected_factor_to_strategy_tab()
        elif event.button.id == "btn-swarm-start":
            asyncio.create_task(self._start_swarm())
        elif event.button.id == "btn-swarm-stop":
            asyncio.create_task(self._stop_swarm())

    async def _open_editor(self) -> None:
        editor_cmd = shlex.split(os.getenv("EDITOR", "nvim")) or ["nvim"]
        editor_name = editor_cmd[0]
        tmp_path = ""

        def show_editor_error(message: str) -> None:
            self.query_one("#metrics-display", Static).update(
                f"Editor error: {message}"
            )
            try:
                self.notify(message, severity="error")
            except Exception as exc:
                logger.debug(
                    f"show_editor_error: ignoring non-fatal failure: {exc}"
                )

        # Suspend TUI, open the configured editor.
        with tempfile.NamedTemporaryFile(
            mode="w+", suffix=".py", delete=False
        ) as tmp:
            tmp.write(self.current_expression)
            tmp_path = tmp.name

        try:
            with self.suspend():
                result = subprocess.run([*editor_cmd, tmp_path], check=False)
            if result.returncode != 0:
                show_editor_error(
                    f"{editor_name} exited with code {result.returncode}. "
                    "Your expression was not changed."
                )
                return

            # Read back
            with open(tmp_path, "r", encoding="utf-8", errors="replace") as f:
                new_code = f.read().strip()

            if new_code:
                self.current_expression = new_code
                self.query_one("#expression-display", Static).update(
                    self.current_expression
                )
        except FileNotFoundError:
            show_editor_error(
                f"Editor command not found: {editor_name}. Install it or set EDITOR, for example EDITOR='nano'."
            )
        except Exception as exc:
            show_editor_error(f"Could not open editor {editor_name}: {exc}")
        finally:
            if tmp_path and os.path.exists(tmp_path):
                os.remove(tmp_path)

    def _load_strategy_template(self) -> None:
        template_key = (
            self.query_one("#strategy-template", Input).value.strip()
            or "cs_top_bottom"
        )
        cfg = self.strategy_defaults.get(template_key)
        if cfg is None:
            self.query_one("#strategy-metrics-display", Static).update(
                f"Unknown template: {template_key}"
            )
            return
        self.query_one("#strategy-mode", Input).value = cfg.strategy_mode
        self.query_one("#strategy-direction", Input).value = cfg.direction
        self.query_one("#strategy-rule", Input).value = cfg.selection_rule
        self.query_one("#strategy-rebalance", Input).value = cfg.rebalance_freq
        self.query_one("#strategy-top-n", Input).value = str(cfg.top_n or "")
        self.query_one("#strategy-bottom-n", Input).value = str(
            cfg.bottom_n or ""
        )
        self.query_one("#strategy-long-threshold", Input).value = str(
            cfg.long_threshold or ""
        )
        self.query_one("#strategy-short-threshold", Input).value = str(
            cfg.short_threshold or ""
        )
        self.query_one("#strategy-exit-threshold", Input).value = str(
            cfg.exit_threshold or ""
        )
        self.query_one("#strategy-max-positions", Input).value = str(
            cfg.max_positions or ""
        )
        self.query_one("#strategy-max-weight", Input).value = str(
            cfg.max_weight_per_position
        )
        self.query_one("#strategy-min-holding", Input).value = str(
            cfg.min_holding_days
        )
        self.query_one("#strategy-commission", Input).value = str(
            cfg.commission_bps
        )
        self.query_one("#strategy-slippage", Input).value = str(
            cfg.slippage_bps
        )
        self.query_one("#strategy-market", Input).value = cfg.market
        self.query_one("#strategy-start", Input).value = cfg.start_date
        self.query_one("#strategy-end", Input).value = cfg.end_date
        self.query_one("#strategy-engine", Input).value = cfg.engine
        self.current_strategy_json = json.dumps(
            cfg.model_dump(mode="json"), ensure_ascii=False, indent=2
        )
        self.query_one(
            "#strategy-json", TextArea
        ).text = self.current_strategy_json
        self.query_one("#strategy-use-json", Checkbox).value = False
        self.query_one("#strategy-metrics-display", Static).update(
            "Loaded template into form fields. Run Strategy uses the form unless Advanced JSON is enabled."
        )

    def _apply_strategy_config_to_form(
        self, config: dict, template_name: str | None = None
    ) -> None:
        cfg = StrategyConfig.model_validate(config)
        self.query_one("#strategy-template", Input).value = (
            template_name or cfg.label or "seeded"
        )
        self.query_one("#strategy-mode", Input).value = cfg.strategy_mode
        self.query_one("#strategy-direction", Input).value = cfg.direction
        self.query_one("#strategy-rule", Input).value = cfg.selection_rule
        self.query_one("#strategy-rebalance", Input).value = cfg.rebalance_freq
        self.query_one("#strategy-top-n", Input).value = str(cfg.top_n or "")
        self.query_one("#strategy-bottom-n", Input).value = str(
            cfg.bottom_n or ""
        )
        self.query_one("#strategy-long-threshold", Input).value = str(
            cfg.long_threshold or ""
        )
        self.query_one("#strategy-short-threshold", Input).value = str(
            cfg.short_threshold or ""
        )
        self.query_one("#strategy-exit-threshold", Input).value = str(
            cfg.exit_threshold or ""
        )
        self.query_one("#strategy-max-positions", Input).value = str(
            cfg.max_positions or ""
        )
        self.query_one("#strategy-max-weight", Input).value = str(
            cfg.max_weight_per_position
        )
        self.query_one("#strategy-min-holding", Input).value = str(
            cfg.min_holding_days
        )
        self.query_one("#strategy-commission", Input).value = str(
            cfg.commission_bps
        )
        self.query_one("#strategy-slippage", Input).value = str(
            cfg.slippage_bps
        )
        self.query_one("#strategy-market", Input).value = cfg.market
        self.query_one("#strategy-start", Input).value = cfg.start_date
        self.query_one("#strategy-end", Input).value = cfg.end_date
        self.query_one("#strategy-engine", Input).value = cfg.engine
        self.current_strategy_json = json.dumps(
            cfg.model_dump(mode="json"), ensure_ascii=False, indent=2
        )
        self.query_one(
            "#strategy-json", TextArea
        ).text = self.current_strategy_json
        self.query_one("#strategy-use-json", Checkbox).value = False

    def _seed_selected_factor_to_strategy_tab(self) -> None:
        if not self.selected_factor_seed:
            return
        factor = self.selected_factor_seed.get("factor") or {}
        strategy = self.selected_factor_seed.get("strategy") or {}
        expression = factor.get("code") or ""
        if expression:
            self.current_expression = expression
            self.query_one("#expression-display", Static).update(
                self.current_expression
            )
        strategy_config = json.loads(
            strategy.get("strategy_config_json") or "{}"
        )
        if strategy_config:
            self._apply_strategy_config_to_form(
                strategy_config,
                template_name=strategy.get("template_name"),
            )
        backend = strategy.get("data_backend") or factor.get("data_backend")
        if backend:
            self.query_one("#strategy-backend", Input).value = str(backend)
        market_mode = factor.get("market_mode")
        if market_mode:
            self.query_one("#strategy-market-mode", Input).value = str(
                market_mode
            )
        market_profile = strategy.get("market_profile") or factor.get(
            "market_profile"
        )
        if market_profile:
            self.query_one("#strategy-market-profile", Input).value = str(
                market_profile
            )
            self.query_one("#strategy-market-profiles", Input).value = str(
                market_profile
            )
        rationale = (
            strategy.get("rationale")
            or "Seeded strategy config from selected factor."
        )
        self.query_one("#strategy-metrics-display", Static).update(
            "\n".join(
                [
                    f"Seeded from factor: {factor.get('id') or 'N/A'}",
                    f"Strategy: {strategy.get('strategy_id') or 'N/A'}",
                    f"Template: {strategy.get('template_name') or 'N/A'}",
                    f"Rationale: {rationale}",
                ]
            )
        )
        self.query_one("#main-tabs", TabbedContent).active = "strategy-tab"

    def _strategy_config_from_form(self) -> StrategyConfig:
        def _num(value: str, cast=float):
            value = value.strip()
            if not value:
                return None
            return cast(value)

        payload = {
            "label": f"TUI {self.query_one('#strategy-template', Input).value.strip() or 'strategy'}",
            "strategy_mode": self.query_one(
                "#strategy-mode", Input
            ).value.strip(),
            "direction": self.query_one(
                "#strategy-direction", Input
            ).value.strip(),
            "selection_rule": self.query_one(
                "#strategy-rule", Input
            ).value.strip(),
            "rebalance_freq": self.query_one(
                "#strategy-rebalance", Input
            ).value.strip(),
            "top_n": _num(self.query_one("#strategy-top-n", Input).value, int),
            "bottom_n": _num(
                self.query_one("#strategy-bottom-n", Input).value, int
            ),
            "long_threshold": _num(
                self.query_one("#strategy-long-threshold", Input).value, float
            ),
            "short_threshold": _num(
                self.query_one("#strategy-short-threshold", Input).value, float
            ),
            "exit_threshold": _num(
                self.query_one("#strategy-exit-threshold", Input).value, float
            ),
            "max_positions": _num(
                self.query_one("#strategy-max-positions", Input).value, int
            ),
            "max_weight_per_position": float(
                self.query_one("#strategy-max-weight", Input).value or 0.05
            ),
            "min_holding_days": int(
                self.query_one("#strategy-min-holding", Input).value or 1
            ),
            "commission_bps": float(
                self.query_one("#strategy-commission", Input).value or 0.0
            ),
            "slippage_bps": float(
                self.query_one("#strategy-slippage", Input).value or 0.0
            ),
            "market": self.query_one("#strategy-market", Input).value
            or "000300.XSHG",
            "start_date": self.query_one("#strategy-start", Input).value
            or "2017-01-01",
            "end_date": self.query_one("#strategy-end", Input).value
            or "2020-10-31",
            "engine": self.query_one("#strategy-engine", Input).value
            or "polars",
        }
        return StrategyConfig.model_validate(payload)

    @staticmethod
    def _parse_profiles(text: str) -> list[str]:
        return [
            item.strip() for item in (text or "").split(",") if item.strip()
        ]

    def _sync_strategy_json(self) -> None:
        cfg = self._strategy_config_from_form()
        self.current_strategy_json = json.dumps(
            cfg.model_dump(mode="json"), ensure_ascii=False, indent=2
        )
        self.query_one(
            "#strategy-json", TextArea
        ).text = self.current_strategy_json
        self.query_one("#strategy-metrics-display", Static).update(
            "Synced form fields to JSON. Form fields remain the run source unless Advanced JSON is enabled."
        )

    # --- Backtesting Execution ---
    async def _run_backtester(self) -> None:
        btn = self.query_one("#btn-run", Button)
        btn.disabled = True
        btn.label = "Running..."
        self.query_one("#metrics-display", Static).update(
            "Running backtest... Please wait."
        )

        start_date = (
            self.query_one("#manual-start", Input).value or "2017-01-01"
        )
        end_date = self.query_one("#manual-end", Input).value or "2020-10-31"
        data_backend = (
            self.query_one("#manual-backend", Input).value or "ricequant"
        )
        market_mode = (
            self.query_one("#manual-market-mode", Input).value or "single"
        )
        market_profile = (
            self.query_one("#manual-market-profile", Input).value or "cn_stock"
        )
        market_profiles = self._parse_profiles(
            self.query_one("#manual-market-profiles", Input).value
            or market_profile
        )
        local_data_path = (
            self.query_one("#manual-local-data-path", Input).value or None
        )
        local_data_layout = (
            self.query_one("#manual-local-data-layout", Input).value or "auto"
        )

        try:
            # Run in worker thread to prevent blocking UI
            result = await asyncio.to_thread(
                manual_runner.run_manual_backtest,
                self.current_expression,
                start_date=start_date,
                end_date=end_date,
                engine="polars",
                market="000300.XSHG",
                daily_normalize=True,
                run_robustness=True,
                label="Manual UI Run",
                skip_validation=False,
                data_backend=data_backend,
                market_profile=market_profile,
                market_mode=market_mode,
                market_profiles=market_profiles,
                local_data_path=local_data_path,
                local_data_layout=local_data_layout,
            )

            metrics = result.get("metrics", {})
            returns = result.get("daily_returns", {})

            # Update Metrics
            metrics_text = f"""
Information Coefficient: {metrics.get("ic", 0):.4f}
Rank IC: {metrics.get("rank_ic", 0):.4f}
Max Drawdown: {metrics.get("max_drawdown", 0):.4f}
Sharpe Ratio: {metrics.get("sharpe", 0):.4f}
RRE: {(metrics.get("rre") or 0.0):.4f}
"""
            self.query_one("#metrics-display", Static).update(metrics_text)

            # Plot
            chart = self.query_one("#manual-chart", PlotextPlot)
            plt = chart.plt
            plt.clear_figure()
            plt.canvas_color("none")
            plt.axes_color("none")
            plt.ticks_color("white")
            if returns:
                plt.plot(
                    self._compute_cumulative(returns),
                    color="green",
                    marker="braille",
                )
                plt.title("Manual Backtest Cumulative Returns")
            else:
                plt.title("No Returns Data")
            chart.refresh()

        except Exception as e:
            import traceback

            err_str = traceback.format_exc()
            err_log = Path(self.db_path).with_name("backtest_error.log")
            with open(err_log, "w", encoding="utf-8") as f:
                f.write(err_str)
            self.query_one("#metrics-display", Static).update(
                f"Error: {e}\nCheck {err_log}"
            )
        finally:
            btn.disabled = False
            btn.label = "Run Backtest (r)"

    async def _run_strategy_backtester(self) -> None:
        btn = self.query_one("#btn-strategy-run", Button)
        btn.disabled = True
        btn.label = "Running..."
        metrics_widget = self.query_one("#strategy-metrics-display", Static)
        metrics_widget.update("Running strategy backtest... Please wait.")
        try:
            use_advanced_json = self.query_one(
                "#strategy-use-json", Checkbox
            ).value
            if use_advanced_json:
                json_text = self.query_one(
                    "#strategy-json", TextArea
                ).text.strip()
                if not json_text:
                    raise ValueError(
                        "Advanced JSON is enabled, but Strategy JSON is empty."
                    )
                strategy_config = StrategyConfig.model_validate_json(json_text)
                source_label = "advanced JSON"
            else:
                strategy_config = self._strategy_config_from_form()
                self.current_strategy_json = json.dumps(
                    strategy_config.model_dump(mode="json"),
                    ensure_ascii=False,
                    indent=2,
                )
                self.query_one(
                    "#strategy-json", TextArea
                ).text = self.current_strategy_json
                source_label = "form fields"
            metrics_widget.update(
                f"Running strategy backtest using {source_label}... Please wait."
            )
            result = await asyncio.to_thread(
                manual_runner.run_manual_strategy_backtest,
                self.current_expression,
                strategy_config.model_dump(mode="json"),
                data_backend=self.query_one("#strategy-backend", Input).value
                or "ricequant",
                market_profile=self.query_one(
                    "#strategy-market-profile", Input
                ).value
                or "cn_stock",
                market_mode=self.query_one("#strategy-market-mode", Input).value
                or "single",
                market_profiles=self._parse_profiles(
                    self.query_one("#strategy-market-profiles", Input).value
                    or (
                        self.query_one("#strategy-market-profile", Input).value
                        or "cn_stock"
                    )
                ),
                local_data_path=self.query_one(
                    "#strategy-local-data-path", Input
                ).value
                or None,
                local_data_layout=self.query_one(
                    "#strategy-local-data-layout", Input
                ).value
                or "auto",
            )
            metrics = result.get("metrics", {})
            returns = result.get("daily_returns", {})
            trade = result.get("trade_stats", {})
            metrics_widget.update(
                "\n".join(
                    [
                        f"Annualized Return: {float(metrics.get('annualized_return') or 0.0):.4f}",
                        f"Sharpe: {float(metrics.get('sharpe') or 0.0):.4f}",
                        f"Max Drawdown: {float(metrics.get('max_drawdown') or 0.0):.4f}",
                        f"Turnover: {float(metrics.get('turnover') or 0.0):.4f}",
                        f"Cost Drag: {float(metrics.get('cost_drag') or 0.0):.4f}",
                        f"Rebalance Days: {trade.get('rebalance_days', 0)}",
                    ]
                )
            )
            chart = self.query_one("#strategy-chart", PlotextPlot)
            plt = chart.plt
            plt.clear_figure()
            plt.canvas_color("none")
            plt.axes_color("none")
            plt.ticks_color("white")
            if returns:
                plt.plot(
                    self._compute_cumulative(returns),
                    color="magenta",
                    marker="braille",
                )
                plt.title("Strategy Cumulative Returns")
            else:
                plt.title("No Strategy Returns")
            chart.refresh()
            self.load_strategies()
        except Exception as e:
            err_str = traceback.format_exc()
            err_log = Path(self.db_path).with_name(
                "strategy_backtest_error.log"
            )
            with open(err_log, "w", encoding="utf-8") as f:
                f.write(err_str)
            metrics_widget.update(
                f"Error: {e}\nCheck {err_log}"
            )
        finally:
            btn.disabled = False
            btn.label = "Run Strategy"

    # --- Swarm Control ---
    async def _start_swarm(self) -> None:
        if self.swarm_running:
            return

        btn_start = self.query_one("#btn-swarm-start", Button)
        btn_stop = self.query_one("#btn-swarm-stop", Button)
        btn_start.disabled = True
        btn_stop.disabled = False
        btn_stop.label = "Stop Swarm"
        self.swarm_stopping = False

        # Read parameters
        iterations = self._to_int(
            self.query_one("#swarm-iter", Input).value, 30
        )
        mode = self.query_one("#swarm-mode", Input).value
        backend = self.query_one("#swarm-backend", Input).value
        engine = self.query_one("#swarm-engine", Input).value
        provider = self.query_one("#swarm-provider", Input).value
        model = self.query_one("#swarm-model", Input).value
        reasoning_effort = self.query_one(
            "#swarm-reasoning-effort", Input
        ).value
        base_url = self.query_one("#swarm-base-url", Input).value
        embed = self.query_one("#swarm-embed", Input).value
        market_mode = self.query_one("#swarm-market-mode", Input).value
        market_profile = self.query_one("#swarm-market-profile", Input).value
        market_profiles = self.query_one("#swarm-market-profiles", Input).value
        local_data_path = self.query_one("#swarm-local-data-path", Input).value
        local_data_layout = self.query_one(
            "#swarm-local-data-layout", Input
        ).value
        start = self.query_one("#swarm-start", Input).value
        end = self.query_one("#swarm-end", Input).value
        parallel = self.query_one("#swarm-parallel", Checkbox).value

        roles_text = self.query_one("#swarm-roles", TextArea).text
        roles = [r.strip() for r in roles_text.split("\n") if r.strip()]

        log_widget = self.query_one("#swarm-logs", RichLog)
        log_widget.clear()
        log_widget.write("[bold green]Starting Swarm...[/bold green]")

        profiles = self._parse_profiles(market_profiles) or [market_profile]
        payload = {
            "iterations": iterations,
            "mode": mode,
            "data_backend": backend,
            "engine": engine,
            "roles": roles,
            "market_start": start,
            "market_end": end,
            "llm_provider": provider,
            "llm_model": model,
            "llm_reasoning_effort": reasoning_effort or None,
            "llm_base_url": base_url or None,
            "embedding_provider": embed or None,
            "market_mode": market_mode,
            "market_profile": market_profile,
            "market_profiles": profiles,
            "local_data_path": local_data_path or None,
            "local_data_layout": local_data_layout or "auto",
            "parallel": bool(parallel),
        }

        self.swarm_running = True
        before_api_base_url = self.swarm_api_base_url
        self._ensure_swarm_api_base_url()
        if self.swarm_api_base_url != before_api_base_url:
            self._append_swarm_log_lines(
                [
                    f"[bold yellow]Auto-detected Swarm API: {self.swarm_api_base_url}[/bold yellow]"
                ]
            )
        self._append_swarm_log_lines(
            ["[bold blue]Submitting Swarm request to API...[/bold blue]"]
        )
        try:
            resp = await self._swarm_api_request(
                "POST", "/api/swarm/runs", payload=payload
            )
            self.swarm_run_id = resp.get("run_id")
        except Exception as exc:
            self._append_swarm_log_lines(
                [f"[bold red]Failed to start Swarm: {exc}[/bold red]"]
            )
            self._finish_swarm()
            return

        if not self.swarm_run_id:
            self._append_swarm_log_lines(
                ["[bold red]No run_id returned from API.[/bold red]"]
            )
            self._finish_swarm()
            return

        self.swarm_log_offset = 0
        self.swarm_poll_task = asyncio.create_task(
            self._poll_swarm_run(self.swarm_run_id)
        )

    async def _poll_swarm_run(self, run_id: str) -> None:
        self._append_swarm_log_lines(
            [f"[bold green]Swarm run started: {run_id}[/bold green]"]
        )
        last_status = None
        try:
            while self.swarm_running and self.swarm_run_id == run_id:
                logs = await self._swarm_api_request(
                    "GET",
                    f"/api/swarm/runs/{run_id}/logs",
                    params={
                        "offset": self.swarm_log_offset,
                        "limit": self.swarm_log_batch,
                    },
                )
                items = logs.get("items") if isinstance(logs, dict) else []
                if not isinstance(items, list):
                    items = []
                if items:
                    self.swarm_log_offset = int(
                        logs.get(
                            "next_offset", self.swarm_log_offset + len(items)
                        )
                    )
                    self._append_swarm_log_lines(
                        [self._format_swarm_log_line(item) for item in items]
                    )
                status_info = await self._swarm_api_request(
                    "GET", f"/api/swarm/runs/{run_id}"
                )
                status = status_info.get("status")
                if status and status != last_status:
                    self._append_swarm_log_lines(
                        [f"[bold blue]Run status: {status}[/bold blue]"]
                    )
                    last_status = status
                if status in {"completed", "failed", "stopped"}:
                    if status == "completed":
                        self._append_swarm_log_lines(
                            ["[bold green]Swarm completed.[/bold green]"]
                        )
                        self._append_swarm_log_lines(
                            [
                                f"[bold blue]Result summary: factors={status_info.get('result_counts', {}).get('factor_count', 0)} "
                                f"strategies={status_info.get('result_counts', {}).get('strategy_count', 0)}[/bold blue]"
                            ]
                        )
                        self.load_factors()
                    elif status == "failed":
                        reason = (
                            status_info.get("failure_reason")
                            or "Unknown failure"
                        )
                        self._append_swarm_log_lines(
                            [f"[bold red]Swarm failed: {reason}[/bold red]"]
                        )
                    else:
                        if status_info.get("stop_requested"):
                            self._append_swarm_log_lines(
                                [
                                    "[bold yellow]Swarm stopped by operator "
                                    "(results up to the stop point are kept)."
                                    "[/bold yellow]"
                                ]
                            )
                        else:
                            self._append_swarm_log_lines(
                                ["[bold yellow]Swarm stopped.[/bold yellow]"]
                            )
                    break
                await asyncio.sleep(self.swarm_poll_interval)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self._append_swarm_log_lines(
                [f"[bold red]Swarm status/log polling failed: {exc}[/bold red]"]
            )
        finally:
            self._finish_swarm(from_poll_task=True)

    async def _stop_swarm(self) -> None:
        if not self.swarm_running:
            return
        if self.swarm_stopping:
            self._append_swarm_log_lines(
                [
                    "[bold yellow]Stop already requested; continuing to poll until terminal status.[/bold yellow]"
                ]
            )
            return

        if not self.swarm_run_id:
            self._finish_swarm()
            return
        self.swarm_stopping = True
        try:
            btn_stop = self.query_one("#btn-swarm-stop", Button)
            btn_stop.disabled = True
            btn_stop.label = "Stopping..."
        except Exception as exc:
            logger.debug(
                f"_stop_swarm: ignoring non-fatal failure: {exc}"
            )
        self._append_swarm_log_lines(
            [
                "[bold yellow]Stopping Swarm. Keeping polling active until the API reports completed, failed, or stopped.[/bold yellow]"
            ]
        )
        try:
            await self._swarm_api_request(
                "POST", f"/api/swarm/runs/{self.swarm_run_id}/stop"
            )
            self._append_swarm_log_lines(
                [
                    "[bold yellow]Stop request accepted; waiting for terminal status...[/bold yellow]"
                ]
            )
        except Exception as exc:
            self._append_swarm_log_lines(
                [f"[bold red]Stop request failed: {exc}[/bold red]"]
            )
            self.swarm_stopping = False
            try:
                btn_stop = self.query_one("#btn-swarm-stop", Button)
                btn_stop.disabled = False
                btn_stop.label = "Stop Swarm"
            except Exception as exc:
                logger.debug(
                    f"_stop_swarm: ignoring non-fatal failure: {exc}"
                )

    def _finish_swarm(self, from_poll_task: bool = False) -> None:
        if self.swarm_poll_task and not self.swarm_poll_task.done():
            current = asyncio.current_task()
            if current is not self.swarm_poll_task or not from_poll_task:
                self.swarm_poll_task.cancel()
        self.swarm_running = False
        self.swarm_stopping = False
        self.swarm_run_id = None
        self.swarm_log_offset = 0
        try:
            btn_start = self.query_one("#btn-swarm-start", Button)
            btn_stop = self.query_one("#btn-swarm-stop", Button)
            btn_start.disabled = False
            btn_stop.disabled = True
            btn_stop.label = "Stop Swarm"
        except Exception as exc:
            logger.debug(
                f"_finish_swarm: ignoring non-fatal failure: {exc}"
            )

    async def _quit_after_optional_stop(self) -> None:
        if self.swarm_running:
            self._append_swarm_log_lines(
                [
                    "[bold yellow]Quit requested: sending stop request, then exiting without waiting for terminal status.[/bold yellow]"
                ]
            )
            if self.swarm_run_id and not self.swarm_stopping:
                try:
                    await self._swarm_api_request(
                        "POST", f"/api/swarm/runs/{self.swarm_run_id}/stop"
                    )
                    self._append_swarm_log_lines(
                        [
                            "[bold yellow]Stop request sent before quit.[/bold yellow]"
                        ]
                    )
                except Exception as exc:
                    self._append_swarm_log_lines(
                        [
                            f"[bold red]Stop before quit failed: {exc}. Exiting anyway.[/bold red]"
                        ]
                    )
            elif self.swarm_stopping:
                self._append_swarm_log_lines(
                    [
                        "[bold yellow]Stop was already pending. Exiting without another stop request.[/bold yellow]"
                    ]
                )
            self._finish_swarm()
        self.exit()

    def action_quit(self) -> None:
        asyncio.create_task(self._quit_after_optional_stop())


# --- Entry Point ---
def main():
    parser = argparse.ArgumentParser(
        prog="aiminer-tui",
        description=("Textual terminal UI for AI Alpha Miner. Exits with the "
                     "application when the UI is closed."),
    )
    parser.parse_args()
    multiprocessing.set_start_method("spawn", force=True)
    app = TUIApp()
    app.run()


if __name__ == "__main__":
    main()
