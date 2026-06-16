const state = {
  alerts: [],
  hosts: [],
  integrations: null,
  stats: null,
  selectedAlertId: null,
  status: "",
  severity: "",
  query: "",
  hostQuery: "",
  activeView: "alerts",
  timer: null,
};

const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => Array.from(document.querySelectorAll(selector));

function esc(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function fmtDate(value) {
  if (!value) return "--";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
}

function badge(value) {
  const text = value || "unknown";
  return `<span class="badge ${esc(text)}">${esc(text)}</span>`;
}

async function requestJson(url, options = {}) {
  const response = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  if (!response.ok) {
    throw new Error(`${response.status} ${response.statusText}`);
  }
  return response.json();
}

async function refreshAll() {
  setHealth("loading");
  const [health, stats, alerts, hosts, integrations] = await Promise.all([
    requestJson("/health"),
    requestJson("/api/stats"),
    requestJson("/api/alerts?limit=200"),
    requestJson("/api/hosts?limit=200"),
    requestJson("/api/integrations"),
  ]);
  state.stats = stats;
  state.alerts = alerts.items || [];
  state.hosts = hosts.items || [];
  state.integrations = integrations;
  setHealth(health.status === "ok" ? "ok" : "error");
  render();
}

function setHealth(status) {
  const dot = $("#healthDot");
  const text = $("#healthText");
  dot.className = "status-dot";
  if (status === "ok") {
    dot.classList.add("ok");
    text.textContent = "在线";
  } else if (status === "error") {
    dot.classList.add("error");
    text.textContent = "异常";
  } else {
    text.textContent = "连接中";
  }
}

function render() {
  renderStats();
  renderAlerts();
  renderDetail();
  renderHosts();
  renderIntegrations();
}

function renderStats() {
  const stats = state.stats || {};
  $("#metricFiring").textContent = stats.firing_alerts ?? 0;
  $("#metricCritical").textContent = `Critical ${stats.critical_alerts ?? 0}`;
  $("#metricAcked").textContent = stats.acknowledged_alerts ?? 0;
  $("#metricResolved").textContent = `Resolved ${stats.resolved_alerts ?? 0}`;
  $("#metricHosts").textContent = stats.hosts ?? 0;
  $("#metricOccurrences").textContent = `触发 ${stats.occurrences ?? 0} 次`;
  $("#metricSources").textContent = (stats.by_source || []).length;
  $("#metricProducts").textContent = `产品 ${(stats.by_product || []).length} 类`;
  $("#lastSeen").textContent = `最近告警 ${fmtDate(stats.last_seen)}`;
}

function filteredAlerts() {
  const query = state.query.trim().toLowerCase();
  return state.alerts.filter((alert) => {
    if (state.status && alert.status !== state.status) return false;
    if (state.severity && alert.severity !== state.severity) return false;
    if (!query) return true;
    const haystack = [
      alert.title,
      alert.description,
      alert.resource_id,
      alert.resource_name,
      alert.metric,
      alert.source,
      alert.product,
      alert.region,
    ]
      .join(" ")
      .toLowerCase();
    return haystack.includes(query);
  });
}

function renderAlerts() {
  const alerts = filteredAlerts();
  $("#alertCount").textContent = `${alerts.length} 条`;
  const body = $("#alertsBody");
  if (!alerts.length) {
    body.innerHTML = `<tr><td class="empty-row" colspan="6">暂无告警</td></tr>`;
    return;
  }
  body.innerHTML = alerts
    .map((alert) => {
      const resource = alert.resource_name || alert.resource_id || "--";
      const selected = alert.id === state.selectedAlertId ? "selected" : "";
      return `
        <tr class="${selected}" data-alert-id="${esc(alert.id)}">
          <td>${badge(alert.severity)}<div class="gap-6">${badge(alert.status)}</div></td>
          <td>
            <div class="row-title">
              <strong>${esc(alert.title)}</strong>
              <span>${esc(alert.metric || alert.description || alert.fingerprint)}</span>
            </div>
          </td>
          <td><div class="resource-name">${esc(resource)}</div><div class="muted-text">${esc(alert.region || "--")}</div></td>
          <td><div>${esc(alert.source)}</div><div class="muted-text">${esc(alert.product || "--")}</div></td>
          <td>${esc(alert.occurrences || 1)}</td>
          <td>${esc(fmtDate(alert.last_seen || alert.received_at))}</td>
        </tr>
      `;
    })
    .join("");
  $$("[data-alert-id]").forEach((row) => {
    row.addEventListener("click", () => {
      state.selectedAlertId = row.dataset.alertId;
      renderAlerts();
      renderDetail();
    });
  });
}

function selectedAlert() {
  if (!state.selectedAlertId && state.alerts.length) {
    state.selectedAlertId = state.alerts[0].id;
  }
  return state.alerts.find((alert) => alert.id === state.selectedAlertId);
}

function renderDetail() {
  const alert = selectedAlert();
  const empty = $("#detailEmpty");
  const content = $("#detailContent");
  const ackButton = $("#ackButton");
  const resolveButton = $("#resolveButton");
  if (!alert) {
    empty.classList.remove("hidden");
    content.classList.add("hidden");
    ackButton.disabled = true;
    resolveButton.disabled = true;
    $("#detailId").textContent = "未选择";
    return;
  }

  empty.classList.add("hidden");
  content.classList.remove("hidden");
  ackButton.disabled = Boolean(alert.acknowledged_at);
  resolveButton.disabled = alert.status === "resolved";
  $("#detailId").textContent = alert.id;
  $("#detailSeverity").className = `badge ${alert.severity}`;
  $("#detailSeverity").textContent = alert.severity;
  $("#detailStatus").className = `badge ${alert.status}`;
  $("#detailStatus").textContent = alert.status;
  $("#detailTitle").textContent = alert.title;
  $("#detailDesc").textContent = alert.description || "无描述";
  $("#detailResource").textContent = alert.resource_name || alert.resource_id || "--";
  $("#detailProduct").textContent = alert.product || "--";
  $("#detailRegion").textContent = alert.region || "--";
  $("#detailMetric").textContent = alert.metric || "--";
  $("#detailSeen").textContent = fmtDate(alert.last_seen || alert.received_at);
  $("#detailAck").textContent = alert.acknowledged_by
    ? `${alert.acknowledged_by} · ${fmtDate(alert.acknowledged_at)}`
    : "--";
  $("#detailLabels").textContent = JSON.stringify(alert.labels || {}, null, 2);
  $("#detailAnnotations").textContent = JSON.stringify(alert.annotations || {}, null, 2);
}

function filteredHosts() {
  const query = state.hostQuery.trim().toLowerCase();
  if (!query) return state.hosts;
  return state.hosts.filter((host) => {
    const haystack = [
      host.display_name,
      host.resource_id,
      host.resource_name,
      host.product,
      host.region,
      host.source,
      host.last_title,
    ]
      .join(" ")
      .toLowerCase();
    return haystack.includes(query);
  });
}

function renderHosts() {
  const hosts = filteredHosts();
  $("#hostCount").textContent = `${hosts.length} 个`;
  const body = $("#hostsBody");
  if (!hosts.length) {
    body.innerHTML = `<tr><td class="empty-row" colspan="7">暂无主机/资源</td></tr>`;
    return;
  }
  body.innerHTML = hosts
    .map((host) => `
      <tr>
        <td>${badge(host.state)}</td>
        <td>
          <div class="row-title">
            <strong>${esc(host.display_name)}</strong>
            <span>${esc(host.resource_id || host.host_key)}</span>
          </div>
        </td>
        <td>${esc(host.product || "--")}</td>
        <td>${esc(host.region || "--")}</td>
        <td>${esc(host.active_alerts || 0)}</td>
        <td>${esc(host.occurrences || 0)}</td>
        <td><div>${esc(host.last_title || "--")}</div><div class="muted-text">${esc(fmtDate(host.last_seen))}</div></td>
      </tr>
    `)
    .join("");
}

function renderIntegrations() {
  const integrations = state.integrations;
  if (!integrations) return;
  $("#integrationBase").textContent = integrations.token_required ? "Token 已启用" : "Token 未启用";
  $("#endpointList").innerHTML = (integrations.paths || [])
    .map((item) => `
      <article class="endpoint">
        <strong>${esc(item.name)}</strong>
        <code>${esc(item.url)}${integrations.token_required ? "?token=change-me" : ""}</code>
        <div class="endpoint-meta">${esc((item.accepts || []).join(" / "))}</div>
      </article>
    `)
    .join("");

  $("#receiverCount").textContent = `${(integrations.receivers || []).length} 个接收器`;
  $("#receiverList").innerHTML = (integrations.receivers || [])
    .map((item) => `
      <article class="receiver">
        <strong>${esc(item.name || "unnamed")}</strong>
        <div>${badge(item.configured ? "healthy" : "warning")}</div>
        <div class="receiver-meta">${esc(item.type)} ${item.url_env ? `· ${esc(item.url_env)}` : ""}</div>
      </article>
    `)
    .join("");

  $("#ruleList").innerHTML = (integrations.rules || [])
    .map((name) => `<span class="rule-chip">${esc(name)}</span>`)
    .join("");
}

async function ackSelected() {
  const alert = selectedAlert();
  if (!alert) return;
  await requestJson(`/api/alerts/${encodeURIComponent(alert.id)}/ack`, {
    method: "POST",
    body: JSON.stringify({ by: "console", note: "dashboard ack" }),
  });
  await refreshAll();
}

async function resolveSelected() {
  const alert = selectedAlert();
  if (!alert) return;
  await requestJson(`/api/alerts/${encodeURIComponent(alert.id)}/resolve`, {
    method: "POST",
    body: JSON.stringify({ note: "dashboard resolve" }),
  });
  await refreshAll();
}

function bindEvents() {
  $$(".tab-button").forEach((button) => {
    button.addEventListener("click", () => {
      state.activeView = button.dataset.view;
      $$(".tab-button").forEach((item) => item.classList.toggle("active", item === button));
      $$(".view-section").forEach((section) => {
        section.classList.toggle("active", section.id === `${state.activeView}View`);
      });
    });
  });

  $$("#statusFilter button").forEach((button) => {
    button.addEventListener("click", () => {
      state.status = button.dataset.status;
      $$("#statusFilter button").forEach((item) => item.classList.toggle("active", item === button));
      renderAlerts();
      renderDetail();
    });
  });

  $("#severityFilter").addEventListener("change", (event) => {
    state.severity = event.target.value;
    renderAlerts();
    renderDetail();
  });
  $("#alertSearch").addEventListener("input", (event) => {
    state.query = event.target.value;
    renderAlerts();
  });
  $("#hostSearch").addEventListener("input", (event) => {
    state.hostQuery = event.target.value;
    renderHosts();
  });
  $("#refreshButton").addEventListener("click", () => refreshAll().catch(handleError));
  $("#ackButton").addEventListener("click", () => ackSelected().catch(handleError));
  $("#resolveButton").addEventListener("click", () => resolveSelected().catch(handleError));
  $("#autoRefresh").addEventListener("change", setupTimer);
}

function setupTimer() {
  if (state.timer) {
    clearInterval(state.timer);
    state.timer = null;
  }
  if ($("#autoRefresh").checked) {
    state.timer = setInterval(() => refreshAll().catch(handleError), 10000);
  }
}

function handleError(error) {
  setHealth("error");
  console.error(error);
}

bindEvents();
setupTimer();
refreshAll().catch(handleError);
