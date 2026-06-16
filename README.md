# 阿里云告警处理 Agent

这是一个轻量的告警处理 Agent，用来接入阿里云告警 Webhook，完成告警归一化、去重、静默、规则匹配、通知转发和可选自动处置。

## 设计理念

- 先做值班工作台，再做接口：打开首页就能看到活跃告警、确认状态、恢复状态、触发次数和最近告警。
- 以资源为中心：主机/实例/日志资源从告警流自动聚合，能快速看到哪些资源已经被告警系统覆盖。
- 处理链路可解释：接入路径、通知接收器、匹配规则都在控制台里展示，避免 Webhook 变成黑盒。
- 自动处置默认克制：命令动作默认关闭，优先通过确认、恢复和通知转发建立可审计流程。

## 已支持的接入

- 云监控阈值告警回调：`application/x-www-form-urlencoded`
- 云监控系统事件回调：`application/json`
- 日志服务 SLS 自定义 Webhook：建议 JSON 模板
- SLS EventBridge/CloudEvents 风格事件：`source=acs.sls.alert`
- Prometheus/Alertmanager 风格 JSON：方便接入阿里云 Prometheus 告警链路

## 快速启动

桌面应用：

```powershell
scripts\run-desktop-app.cmd
```

桌面应用会显示告警、主机、接入和 DeepSeek 分析四个工作区；如果本地 Webhook 后端没有运行，会尝试自动拉起。

DeepSeek API Key 在桌面应用的 `DeepSeek 分析` 页签里输入并保存到本地 `.env`，不要把 Key 发到聊天里。

后端服务：

```powershell
copy .env.example .env
pip install -r requirements.txt
uvicorn alert_agent.main:app --host 0.0.0.0 --port 8080
```

如果用 Docker：

```powershell
docker compose up --build
```

健康检查：

```powershell
curl http://127.0.0.1:8080/health
```

控制台：

```text
http://127.0.0.1:8080/
```

本地桌面应用不需要浏览器，启动脚本为：

```text
scripts\run-desktop-app.cmd
```

## 阿里云侧配置

把公网可访问地址配置到阿里云告警回调中：

```text
https://your-domain.example.com/webhooks/aliyun?token=<ALERT_AGENT_TOKEN>
```

也可以使用更明确的路径：

```text
/webhooks/aliyun/cloudmonitor/threshold
/webhooks/aliyun/cloudmonitor/event
/webhooks/aliyun/sls
```

推荐在网关层再加 IP 白名单、HTTPS 和访问日志。阿里云云监控回调有 5 秒超时和 3 次重试，SLS Webhook 也要求返回 200 才算成功，所以 Agent 会在接收并入库后尽快返回。

## 配置规则

规则文件默认是 `config/rules.json`。

核心结构：

```json
{
  "dedup_window_seconds": 300,
  "receivers": [
    {
      "name": "default-webhook",
      "type": "webhook",
      "url_env": "ALERT_NOTIFY_WEBHOOK"
    }
  ],
  "rules": [
    {
      "name": "ecs-critical",
      "match": {
        "product": "acs_ecs",
        "severity_in": ["critical", "warning"],
        "status": "firing"
      },
      "actions": [
        {"type": "tag", "tags": ["ecs", "needs-human"]},
        {"type": "notify", "receiver": "default-webhook"}
      ]
    }
  ]
}
```

支持的匹配条件包括：`source`、`product`、`status`、`status_in`、`severity`、`severity_in`、`region`、`metric`、`metric_contains`、`title_contains`、`resource_id`、`label_equals`。

## API

```text
GET  /health
GET  /
GET  /api/stats
GET  /api/alerts
GET  /api/hosts
GET  /api/integrations
POST /webhooks/aliyun
POST /webhooks/aliyun/cloudmonitor/threshold
POST /webhooks/aliyun/cloudmonitor/event
POST /webhooks/aliyun/sls
GET  /alerts?status=firing&limit=50
GET  /alerts/{alert_id}
POST /alerts/{alert_id}/ack
POST /alerts/{alert_id}/resolve
```

`ack` 示例：

```json
{"by": "oncall", "note": "已进入排查"}
```

## 本地测试样例

云监控阈值告警：

```powershell
curl -X POST "http://127.0.0.1:8080/webhooks/aliyun/cloudmonitor/threshold?token=change-me" `
  -H "Content-Type: application/x-www-form-urlencoded" `
  --data-binary "@samples/cloudmonitor_threshold.form"
```

SLS EventBridge：

```powershell
curl -X POST "http://127.0.0.1:8080/webhooks/aliyun/sls?token=change-me" `
  -H "Content-Type: application/json" `
  --data-binary "@samples/sls_eventbridge.json"
```

## 自动处置

规则动作支持 `command`，但默认不会执行。只有设置：

```text
ALERT_AGENT_ENABLE_COMMANDS=true
```

才会执行规则里的命令，而且命令必须用数组参数声明，不经过 shell：

```json
{"type": "command", "args": ["powershell", "-File", "scripts/restart-service.ps1"], "timeout_seconds": 20}
```

生产环境更推荐把自动处置做成内部 Webhook 或函数计算，由 Agent 用 `notify/webhook` 动作触发。

## DeepSeek 分析

桌面应用通过 DeepSeek 的 OpenAI 兼容 `chat/completions` 接口进行分析。默认配置：

```text
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-v4-flash
```

支持的能力：

- 分析选中告警：影响面、可能原因、排查步骤、处理建议、自动化建议、升级条件
- 生成接入方案：根据当前 Webhook、接收器、规则，生成阿里云云监控/SLS 接入步骤
- 告警对话：围绕选中告警继续追问
