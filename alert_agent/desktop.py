from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
import tkinter as tk
import urllib.error
import urllib.request
from pathlib import Path
from tkinter import messagebox, scrolledtext, ttk
from typing import Any, Callable

from .deepseek_client import (
    DeepSeekConfig,
    DeepSeekError,
    analyze_alert_messages,
    chat_completion,
    extract_text,
    general_chat_messages,
    ingestion_advice_messages,
    load_deepseek_config,
    save_deepseek_config,
)

APP_ROOT = Path(__file__).resolve().parent.parent
BASE_URL = "http://127.0.0.1:8080"


class AlertAgentDesktop(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("阿里云告警 Agent")
        self.geometry("1360x860")
        self.minsize(1120, 720)
        self.configure(bg="#f6f7f5")
        self.protocol("WM_DELETE_WINDOW", self.destroy)

        self.alerts: list[dict[str, Any]] = []
        self.hosts: list[dict[str, Any]] = []
        self.integrations: dict[str, Any] = {}
        self.selected_alert_id: str | None = None
        self.deepseek_config = load_deepseek_config()
        self._backend_process: subprocess.Popen[Any] | None = None
        self._auto_refresh = tk.BooleanVar(value=True)

        self._build_style()
        self._build_layout()
        self._ensure_backend_async()
        self.after(700, self.refresh_all)
        self.after(10000, self._refresh_loop)

    def _build_style(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure(".", font=("Microsoft YaHei UI", 10))
        style.configure("TFrame", background="#f6f7f5")
        style.configure("Panel.TFrame", background="#ffffff", relief="solid", borderwidth=1)
        style.configure("Header.TLabel", background="#f6f7f5", foreground="#1e2420", font=("Microsoft YaHei UI", 18, "bold"))
        style.configure("Subtle.TLabel", background="#f6f7f5", foreground="#657069")
        style.configure("PanelTitle.TLabel", background="#ffffff", foreground="#1e2420", font=("Microsoft YaHei UI", 12, "bold"))
        style.configure("Metric.TLabel", background="#ffffff", foreground="#111827", font=("Segoe UI", 28, "bold"))
        style.configure("Treeview", rowheight=34, fieldbackground="#ffffff", background="#ffffff")
        style.configure("Treeview.Heading", font=("Microsoft YaHei UI", 9, "bold"), background="#f0f3f1")
        style.map("Treeview", background=[("selected", "#dff3ec")], foreground=[("selected", "#1e2420")])
        style.configure("TNotebook", background="#f6f7f5", borderwidth=0)
        style.configure("TNotebook.Tab", padding=(18, 8))

    def _build_layout(self) -> None:
        shell = ttk.Frame(self, padding=16)
        shell.pack(fill=tk.BOTH, expand=True)

        header = ttk.Frame(shell)
        header.pack(fill=tk.X, pady=(0, 14))
        ttk.Label(header, text="阿里云告警 Agent", style="Header.TLabel").pack(side=tk.LEFT)
        self.status_label = ttk.Label(header, text="Agent: 检查中", style="Subtle.TLabel")
        self.status_label.pack(side=tk.LEFT, padx=18)
        ttk.Checkbutton(header, text="自动刷新", variable=self._auto_refresh).pack(side=tk.RIGHT, padx=(8, 0))
        ttk.Button(header, text="刷新", command=self.refresh_all).pack(side=tk.RIGHT)
        ttk.Button(header, text="启动后端", command=self._ensure_backend_async).pack(side=tk.RIGHT, padx=8)

        metrics = ttk.Frame(shell)
        metrics.pack(fill=tk.X, pady=(0, 14))
        self.metric_vars = {
            "firing": tk.StringVar(value="0"),
            "hosts": tk.StringVar(value="0"),
            "acked": tk.StringVar(value="0"),
            "sources": tk.StringVar(value="0"),
        }
        self._metric_tile(metrics, "活跃告警", self.metric_vars["firing"], 0)
        self._metric_tile(metrics, "主机/资源", self.metric_vars["hosts"], 1)
        self._metric_tile(metrics, "已确认", self.metric_vars["acked"], 2)
        self._metric_tile(metrics, "接入源", self.metric_vars["sources"], 3)

        notebook = ttk.Notebook(shell)
        notebook.pack(fill=tk.BOTH, expand=True)

        self.alerts_tab = ttk.Frame(notebook, padding=12)
        self.hosts_tab = ttk.Frame(notebook, padding=12)
        self.integrations_tab = ttk.Frame(notebook, padding=12)
        self.deepseek_tab = ttk.Frame(notebook, padding=12)
        notebook.add(self.alerts_tab, text="告警")
        notebook.add(self.hosts_tab, text="主机")
        notebook.add(self.integrations_tab, text="接入")
        notebook.add(self.deepseek_tab, text="DeepSeek 分析")

        self._build_alerts_tab()
        self._build_hosts_tab()
        self._build_integrations_tab()
        self._build_deepseek_tab()

    def _metric_tile(self, parent: ttk.Frame, label: str, value: tk.StringVar, column: int) -> None:
        tile = ttk.Frame(parent, style="Panel.TFrame", padding=14)
        tile.grid(row=0, column=column, sticky="ew", padx=(0 if column == 0 else 10, 0))
        parent.columnconfigure(column, weight=1)
        ttk.Label(tile, text=label, background="#ffffff", foreground="#657069").pack(anchor=tk.W)
        ttk.Label(tile, textvariable=value, style="Metric.TLabel").pack(anchor=tk.W, pady=(8, 0))

    def _build_alerts_tab(self) -> None:
        self.alerts_tab.columnconfigure(0, weight=2)
        self.alerts_tab.columnconfigure(1, weight=1)
        self.alerts_tab.rowconfigure(1, weight=1)

        filter_bar = ttk.Frame(self.alerts_tab)
        filter_bar.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 10))
        self.alert_status = tk.StringVar(value="")
        self.alert_query = tk.StringVar(value="")
        ttk.Label(filter_bar, text="状态").pack(side=tk.LEFT)
        ttk.Combobox(filter_bar, width=10, textvariable=self.alert_status, values=["", "firing", "resolved"], state="readonly").pack(
            side=tk.LEFT, padx=8
        )
        ttk.Entry(filter_bar, width=34, textvariable=self.alert_query).pack(side=tk.LEFT, padx=8)
        ttk.Button(filter_bar, text="筛选", command=self._render_alerts).pack(side=tk.LEFT)

        self.alert_tree = ttk.Treeview(
            self.alerts_tab,
            columns=("severity", "status", "title", "resource", "source", "count", "last"),
            show="headings",
        )
        for key, title, width in [
            ("severity", "级别", 80),
            ("status", "状态", 80),
            ("title", "告警", 260),
            ("resource", "主机/资源", 180),
            ("source", "来源", 210),
            ("count", "次数", 70),
            ("last", "最近", 120),
        ]:
            self.alert_tree.heading(key, text=title)
            self.alert_tree.column(key, width=width, minwidth=60)
        self.alert_tree.grid(row=1, column=0, sticky="nsew", padx=(0, 12))
        self.alert_tree.bind("<<TreeviewSelect>>", lambda _event: self._select_alert())

        detail = ttk.Frame(self.alerts_tab, style="Panel.TFrame", padding=12)
        detail.grid(row=1, column=1, sticky="nsew")
        ttk.Label(detail, text="告警详情", style="PanelTitle.TLabel").pack(anchor=tk.W)
        self.detail_text = scrolledtext.ScrolledText(detail, height=22, wrap=tk.WORD, borderwidth=0)
        self.detail_text.pack(fill=tk.BOTH, expand=True, pady=10)
        buttons = ttk.Frame(detail)
        buttons.pack(fill=tk.X)
        ttk.Button(buttons, text="确认", command=self.ack_selected).pack(side=tk.LEFT)
        ttk.Button(buttons, text="恢复", command=self.resolve_selected).pack(side=tk.LEFT, padx=8)
        ttk.Button(buttons, text="DeepSeek 分析", command=self.analyze_selected_alert).pack(side=tk.LEFT)

    def _build_hosts_tab(self) -> None:
        self.hosts_tab.rowconfigure(1, weight=1)
        self.hosts_tab.columnconfigure(0, weight=1)
        top = ttk.Frame(self.hosts_tab)
        top.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        self.host_query = tk.StringVar(value="")
        ttk.Label(top, text="主机搜索").pack(side=tk.LEFT)
        ttk.Entry(top, width=36, textvariable=self.host_query).pack(side=tk.LEFT, padx=8)
        ttk.Button(top, text="筛选", command=self._render_hosts).pack(side=tk.LEFT)
        self.host_tree = ttk.Treeview(
            self.hosts_tab,
            columns=("state", "name", "product", "region", "active", "occurrences", "last"),
            show="headings",
        )
        for key, title, width in [
            ("state", "健康", 90),
            ("name", "主机/资源", 300),
            ("product", "产品", 120),
            ("region", "地域", 140),
            ("active", "活跃", 80),
            ("occurrences", "累计", 80),
            ("last", "最近告警", 360),
        ]:
            self.host_tree.heading(key, text=title)
            self.host_tree.column(key, width=width, minwidth=60)
        self.host_tree.grid(row=1, column=0, sticky="nsew")

    def _build_integrations_tab(self) -> None:
        self.integration_text = scrolledtext.ScrolledText(self.integrations_tab, wrap=tk.WORD, borderwidth=0)
        self.integration_text.pack(fill=tk.BOTH, expand=True)

    def _build_deepseek_tab(self) -> None:
        self.deepseek_tab.columnconfigure(0, weight=1)
        self.deepseek_tab.rowconfigure(1, weight=1)

        config_bar = ttk.Frame(self.deepseek_tab)
        config_bar.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        self.deepseek_key = tk.StringVar(value=self.deepseek_config.api_key)
        self.deepseek_base = tk.StringVar(value=self.deepseek_config.base_url)
        self.deepseek_model = tk.StringVar(value=self.deepseek_config.model)
        ttk.Label(config_bar, text="API Key").pack(side=tk.LEFT)
        ttk.Entry(config_bar, width=28, show="*", textvariable=self.deepseek_key).pack(side=tk.LEFT, padx=6)
        ttk.Label(config_bar, text="模型").pack(side=tk.LEFT, padx=(10, 0))
        ttk.Combobox(
            config_bar,
            width=18,
            textvariable=self.deepseek_model,
            values=["deepseek-v4-flash", "deepseek-v4-pro", "deepseek-chat"],
        ).pack(side=tk.LEFT, padx=6)
        ttk.Entry(config_bar, width=30, textvariable=self.deepseek_base).pack(side=tk.LEFT, padx=6)
        ttk.Button(config_bar, text="保存", command=self.save_deepseek_settings).pack(side=tk.LEFT)

        self.ai_output = scrolledtext.ScrolledText(self.deepseek_tab, wrap=tk.WORD, borderwidth=0)
        self.ai_output.grid(row=1, column=0, sticky="nsew")
        bottom = ttk.Frame(self.deepseek_tab)
        bottom.grid(row=2, column=0, sticky="ew", pady=(10, 0))
        bottom.columnconfigure(0, weight=1)
        self.ai_input = tk.StringVar(value="")
        ttk.Entry(bottom, textvariable=self.ai_input).grid(row=0, column=0, sticky="ew", padx=(0, 8))
        ttk.Button(bottom, text="发送", command=self.send_ai_chat).grid(row=0, column=1, padx=(0, 8))
        ttk.Button(bottom, text="分析选中告警", command=self.analyze_selected_alert).grid(row=0, column=2, padx=(0, 8))
        ttk.Button(bottom, text="生成接入方案", command=self.generate_ingestion_advice).grid(row=0, column=3)

    def refresh_all(self) -> None:
        self._run_thread(self._load_data, self._apply_data)

    def _load_data(self) -> dict[str, Any]:
        health = api_get("/health")
        return {
            "health": health,
            "stats": api_get("/api/stats"),
            "alerts": api_get("/api/alerts?limit=300").get("items", []),
            "hosts": api_get("/api/hosts?limit=300").get("items", []),
            "integrations": api_get("/api/integrations"),
        }

    def _apply_data(self, data: dict[str, Any]) -> None:
        self.status_label.configure(text=f"Agent: {data['health'].get('status', 'unknown')} · {BASE_URL}")
        stats = data["stats"]
        self.metric_vars["firing"].set(str(stats.get("firing_alerts", 0)))
        self.metric_vars["hosts"].set(str(stats.get("hosts", 0)))
        self.metric_vars["acked"].set(str(stats.get("acknowledged_alerts", 0)))
        self.metric_vars["sources"].set(str(len(stats.get("by_source", []))))
        self.alerts = data["alerts"]
        self.hosts = data["hosts"]
        self.integrations = data["integrations"]
        if not self.selected_alert_id and self.alerts:
            self.selected_alert_id = self.alerts[0]["id"]
        self._render_alerts()
        self._render_hosts()
        self._render_integrations()

    def _render_alerts(self) -> None:
        for item in self.alert_tree.get_children():
            self.alert_tree.delete(item)
        query = self.alert_query.get().strip().lower()
        status = self.alert_status.get().strip()
        for alert in self.alerts:
            if status and alert.get("status") != status:
                continue
            if query:
                haystack = " ".join(str(alert.get(key, "")) for key in ("title", "resource_id", "resource_name", "metric", "source"))
                if query not in haystack.lower():
                    continue
            resource = alert.get("resource_name") or alert.get("resource_id") or "--"
            item_id = str(alert["id"])
            self.alert_tree.insert(
                "",
                tk.END,
                iid=item_id,
                values=(
                    alert.get("severity"),
                    alert.get("status"),
                    alert.get("title"),
                    resource,
                    alert.get("source"),
                    alert.get("occurrences", 1),
                    alert.get("last_seen"),
                ),
            )
        if self.selected_alert_id in self.alert_tree.get_children():
            self.alert_tree.selection_set(self.selected_alert_id)
        self._render_detail()

    def _render_detail(self) -> None:
        alert = self._selected_alert()
        self.detail_text.delete("1.0", tk.END)
        if not alert:
            self.detail_text.insert(tk.END, "请选择一条告警。")
            return
        detail = {
            "标题": alert.get("title"),
            "级别": alert.get("severity"),
            "状态": alert.get("status"),
            "资源": alert.get("resource_name") or alert.get("resource_id"),
            "产品": alert.get("product"),
            "地域": alert.get("region"),
            "指标": alert.get("metric"),
            "最近": alert.get("last_seen"),
            "次数": alert.get("occurrences"),
            "确认": alert.get("acknowledged_by") or "--",
            "描述": alert.get("description"),
            "Labels": alert.get("labels"),
            "Annotations": alert.get("annotations"),
        }
        self.detail_text.insert(tk.END, json.dumps(detail, ensure_ascii=False, indent=2))

    def _render_hosts(self) -> None:
        for item in self.host_tree.get_children():
            self.host_tree.delete(item)
        query = self.host_query.get().strip().lower()
        for host in self.hosts:
            if query:
                haystack = " ".join(str(host.get(key, "")) for key in ("display_name", "resource_id", "product", "region", "last_title"))
                if query not in haystack.lower():
                    continue
            self.host_tree.insert(
                "",
                tk.END,
                values=(
                    host.get("state"),
                    host.get("display_name"),
                    host.get("product"),
                    host.get("region"),
                    host.get("active_alerts"),
                    host.get("occurrences"),
                    host.get("last_title"),
                ),
            )

    def _render_integrations(self) -> None:
        self.integration_text.delete("1.0", tk.END)
        if not self.integrations:
            self.integration_text.insert(tk.END, "暂无接入信息。")
            return
        self.integration_text.insert(tk.END, "Webhook 接入地址\n\n")
        for item in self.integrations.get("paths", []):
            self.integration_text.insert(tk.END, f"- {item['name']}: {item['url']}?token=change-me\n")
            self.integration_text.insert(tk.END, f"  接收: {', '.join(item.get('accepts', []))}\n")
        self.integration_text.insert(tk.END, "\n通知接收器\n\n")
        for receiver in self.integrations.get("receivers", []):
            state = "已配置" if receiver.get("configured") else "未配置"
            self.integration_text.insert(tk.END, f"- {receiver.get('name')} ({receiver.get('type')}): {state}\n")
        self.integration_text.insert(tk.END, "\n规则\n\n")
        for rule in self.integrations.get("rules", []):
            self.integration_text.insert(tk.END, f"- {rule}\n")

    def _select_alert(self) -> None:
        selected = self.alert_tree.selection()
        if selected:
            self.selected_alert_id = selected[0]
        self._render_detail()

    def _selected_alert(self) -> dict[str, Any] | None:
        if not self.selected_alert_id:
            return None
        return next((alert for alert in self.alerts if alert.get("id") == self.selected_alert_id), None)

    def ack_selected(self) -> None:
        alert = self._selected_alert()
        if not alert:
            return
        self._run_thread(lambda: api_post(f"/api/alerts/{alert['id']}/ack", {"by": "desktop", "note": "desktop ack"}), lambda _r: self.refresh_all())

    def resolve_selected(self) -> None:
        alert = self._selected_alert()
        if not alert:
            return
        self._run_thread(lambda: api_post(f"/api/alerts/{alert['id']}/resolve", {"note": "desktop resolve"}), lambda _r: self.refresh_all())

    def save_deepseek_settings(self) -> None:
        self.deepseek_config = DeepSeekConfig(
            api_key=self.deepseek_key.get().strip(),
            base_url=self.deepseek_base.get().strip() or "https://api.deepseek.com",
            model=self.deepseek_model.get().strip() or "deepseek-v4-flash",
        )
        save_deepseek_config(self.deepseek_config)
        messagebox.showinfo("DeepSeek", "配置已保存到本地 .env")

    def analyze_selected_alert(self) -> None:
        alert = self._selected_alert()
        if not alert:
            messagebox.showwarning("DeepSeek", "请先选择一条告警")
            return
        self._append_ai("\n[系统] 正在分析选中告警...\n")
        self._run_deepseek(lambda: analyze_alert_messages(alert), "告警分析")

    def generate_ingestion_advice(self) -> None:
        question = self.ai_input.get().strip()
        self._append_ai("\n[系统] 正在生成接入方案...\n")
        self._run_deepseek(lambda: ingestion_advice_messages(self.integrations, question), "接入方案")

    def send_ai_chat(self) -> None:
        text = self.ai_input.get().strip()
        if not text:
            return
        self.ai_input.set("")
        self._append_ai(f"\n[你] {text}\n")
        selected = self._selected_alert()
        self._run_deepseek(lambda: general_chat_messages(text, selected), "对话")

    def _run_deepseek(self, message_factory: Callable[[], list[dict[str, str]]], title: str) -> None:
        config = DeepSeekConfig(
            api_key=self.deepseek_key.get().strip(),
            base_url=self.deepseek_base.get().strip() or "https://api.deepseek.com",
            model=self.deepseek_model.get().strip() or "deepseek-v4-flash",
        )

        def work() -> str:
            response = chat_completion(message_factory(), config)
            return extract_text(response)

        self._run_thread(work, lambda text: self._append_ai(f"\n[DeepSeek · {title}]\n{text}\n"), prefix="DeepSeek")

    def _append_ai(self, text: str) -> None:
        self.ai_output.insert(tk.END, text)
        self.ai_output.see(tk.END)

    def _ensure_backend_async(self) -> None:
        self._run_thread(self._ensure_backend, lambda ok: self.status_label.configure(text=ok))

    def _ensure_backend(self) -> str:
        try:
            api_get("/health")
            return f"Agent: ok · {BASE_URL}"
        except Exception:
            pass
        log_dir = APP_ROOT / "data"
        log_dir.mkdir(exist_ok=True)
        stdout = (log_dir / "desktop-agent.out.log").open("a", encoding="utf-8")
        stderr = (log_dir / "desktop-agent.err.log").open("a", encoding="utf-8")
        creationflags = subprocess.CREATE_NO_WINDOW if sys.platform.startswith("win") else 0
        self._backend_process = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "alert_agent.main:app", "--host", "0.0.0.0", "--port", "8080"],
            cwd=APP_ROOT,
            stdout=stdout,
            stderr=stderr,
            creationflags=creationflags,
        )
        for _ in range(30):
            time.sleep(0.3)
            try:
                api_get("/health")
                return f"Agent: ok · {BASE_URL}"
            except Exception:
                continue
        return "Agent: 启动失败，请查看 data/desktop-agent.err.log"

    def _refresh_loop(self) -> None:
        if self._auto_refresh.get():
            self.refresh_all()
        self.after(10000, self._refresh_loop)

    def _run_thread(self, work: Callable[[], Any], on_success: Callable[[Any], None], prefix: str = "任务") -> None:
        def runner() -> None:
            try:
                result = work()
            except Exception as exc:
                self.after(0, lambda: messagebox.showerror(prefix, str(exc)))
                return
            self.after(0, lambda: on_success(result))

        threading.Thread(target=runner, daemon=True).start()


def api_get(path: str) -> dict[str, Any]:
    with urllib.request.urlopen(BASE_URL + path, timeout=6) as response:
        return json.loads(response.read().decode("utf-8"))


def api_post(path: str, payload: dict[str, Any]) -> dict[str, Any]:
    request = urllib.request.Request(
        BASE_URL + path,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=8) as response:
        return json.loads(response.read().decode("utf-8"))


def main() -> None:
    try:
        app = AlertAgentDesktop()
        app.mainloop()
    except Exception as exc:  # pragma: no cover - desktop startup guard
        log_dir = APP_ROOT / "data"
        log_dir.mkdir(exist_ok=True)
        with (log_dir / "desktop-app.err.log").open("a", encoding="utf-8") as handle:
            handle.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {exc!r}\n")
        try:
            messagebox.showerror("阿里云告警 Agent", str(exc))
        except Exception:
            pass
        raise


if __name__ == "__main__":
    main()
