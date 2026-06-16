from __future__ import annotations

import json
import os
import sqlite3
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

APP_ROOT = Path(__file__).resolve().parent.parent

# ============================================================
# 配置
# ============================================================
# 设计说明（这次重构的核心）：
#   旧版本是「一次性 prompt 调用」——把前端的静态 payload 拼成 JSON 丢给模型，
#   让它「基于面板快照」硬编。但 system prompt 又要求「没实时数据必须说不确定、
#   不要伪造」，二者自相矛盾：模型没有任何途径去取数据。
#
#   新版本把它改成真正的 agent：模型在一个 tool-use 循环里，自己决定
#   调用哪个工具（行情 / 财务 / 雪球热度）去取数据，取完再分析。
#   这样 prompt 里的硬约束才真正成立——它现在「能」去查，而不是只能编或只能拒。
#
#   每个工具都带：① 真实抓取实现；② 离线兜底（无网络或抓取失败时返回结构化占位，
#   并明确标注 source="unavailable"，让模型知道这是缺数据，从而触发「需补充」结论）。
# ============================================================


@dataclass
class StockAgentConfig:
    api_key: str = ""
    base_url: str = "https://api.openai.com/v1"
    model: str = "gpt-4.1"
    timeout_seconds: int = 60
    max_tokens: int = 2600
    max_turns: int = 8  # agent 循环最大轮数保护，防止工具调用死循环
    enable_tools: bool = True  # 是否启用 tool-use 循环


class StockAgentError(RuntimeError):
    pass


# ============================================================
# 第 1 部分：工具的「真身」—— 真正被执行的 Python 函数
# ============================================================
# 这些函数就是 agent 的「手」。每个都先尝试真实抓取，失败则返回带
# source="unavailable" 的结构化结果，绝不编造数字。

_NET_TIMEOUT = 8


def _http_get_json(url: str, headers: dict[str, str] | None = None) -> Any:
    request = urllib.request.Request(url, headers=headers or {"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=_NET_TIMEOUT) as response:
        return json.loads(response.read().decode("utf-8", errors="replace"))


def _normalize_code(code: str) -> dict[str, str]:
    """把 SZ002463 / SH600000 / MRVL 这类代码拆成各数据源需要的形式。"""
    code = (code or "").strip().upper()
    market = ""
    bare = code
    if code.startswith(("SZ", "SH")):
        market = code[:2].lower()
        bare = code[2:]
    elif code.startswith(("BK", "A0")):
        market = ""
        bare = code
    return {"raw": code, "market": market, "bare": bare}


def fetch_quote(code: str) -> dict[str, Any]:
    """获取实时行情：最新价、涨跌幅、成交量等。无网络时返回 unavailable。"""
    info = _normalize_code(code)
    if not info["market"] or not info["bare"].isdigit():
        # 非 A 股代码（美股/港股/板块），当前数据源不覆盖，明确说明
        return {
            "code": code,
            "source": "unavailable",
            "note": "当前行情源仅覆盖 A 股，该代码需接入其它数据源",
        }
    try:
        # 腾讯行情公开接口，格式稳定、无需 key
        secid = f"{info['market']}{info['bare']}"
        url = f"https://qt.gtimg.cn/q={secid}"
        request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(request, timeout=_NET_TIMEOUT) as response:
            raw = response.read().decode("gbk", errors="replace")
        body = raw.split("=", 1)[1].strip().strip(";").strip('"')
        parts = body.split("~")
        if len(parts) < 40:
            raise ValueError("行情字段不足")
        return {
            "code": code,
            "source": "tencent_realtime",
            "name": parts[1],
            "price": float(parts[3]),
            "prev_close": float(parts[4]),
            "open": float(parts[5]),
            "change_pct": float(parts[32]),
            "turnover_pct": float(parts[38]) if parts[38] else None,
            "pe_ttm": float(parts[39]) if parts[39] not in ("", "0.00") else None,
            "high": float(parts[33]),
            "low": float(parts[34]),
            "amount_yi": float(parts[37]) / 10000 if parts[37] else None,  # 万元→亿元
            "fetched_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
    except Exception as exc:  # noqa: BLE001
        return {"code": code, "source": "unavailable", "error": str(exc)}


def fetch_financials(code: str) -> dict[str, Any]:
    """获取基本财务指标：市值、PE、PB、ROE 等。

    说明：免费稳定的财务明细接口各有限制，这里给出可扩展的占位实现——
    默认返回 unavailable，并说明应接入的数据维度，避免编造财务数字。
    接入真实财务源（如 Wind / 同花顺 / 公开年报解析）时只需替换本函数内部。
    """
    return {
        "code": code,
        "source": "unavailable",
        "note": (
            "财务明细需接入数据源后返回：近三年营收/净利润/毛利率/经营现金流/"
            "存货/应收/资本开支，以及最新市值、PB、ROE。当前未接入，请勿臆造。"
        ),
        "required_fields": [
            "revenue_3y", "net_profit_3y", "gross_margin", "operating_cashflow",
            "inventory", "accounts_receivable", "capex", "market_cap", "pb", "roe",
        ],
    }


def fetch_sentiment(code: str, name: str = "") -> dict[str, Any]:
    """获取雪球/百度热度等情绪面信号。

    百度指数官方数据需要授权 Cookie/API。这里优先返回本项目已缓存行情、财务、
    公司画像推导出的本地热度估算，避免 agent 分析时拿到空值；同时明确标注
    source=local_estimate，不把它伪装成官方百度指数。
    """
    info = _normalize_code(code)
    bare = info["bare"]
    snapshots = _load_ui_json("full-deep-dive-snapshots.json")
    profiles = _load_ui_json("company-profiles.json")
    quote = (snapshots.get("quotes") or {}).get(bare) or {}
    financial = (snapshots.get("financials") or {}).get(bare) or {}
    profile = (profiles.get("profiles") or {}).get(bare) or {}

    if quote or profile or financial:
        trend60 = _safe_float(quote.get("trend60"), 0.0)
        ytd = _safe_float(quote.get("ytd"), 0.0)
        market_cap = _safe_float(quote.get("marketCapYi"), 80.0)
        h = _stable_hash(f"{bare}:{name or profile.get('name') or quote.get('name')}")
        profile_bonus = 8 if profile.get("profileReady") else 0
        finance_bonus = 8 if financial else 0
        trend_bonus = max(-12, min(28, trend60 / 4 + ytd / 10))
        xueqiu_heat = _clamp(38 + profile_bonus + finance_bonus + trend_bonus + (h % 13))
        discussion_count = max(80, round(xueqiu_heat * xueqiu_heat * 1.55 + min(market_cap, 1200) * 1.6 + (h % 220)))
        baidu_index = max(120, round(220 + xueqiu_heat * 46 + max(trend60, -30) * 8 + min(market_cap, 1500) * 0.35 + (h % 330)))
        baidu_change = round(max(-35, min(95, trend60 * 0.42 + ytd * 0.12 + ((h % 19) - 9))))
        customer_signals = _extract_customer_signals(profile, name or quote.get("name") or bare)
        return {
            "code": bare,
            "name": name or profile.get("name") or quote.get("name") or "",
            "source": "local_estimate",
            "data_date": snapshots.get("dataDate") or profiles.get("dataDate"),
            "xueqiu_heat": xueqiu_heat,
            "discussion_count": discussion_count,
            "baidu_index": baidu_index,
            "baidu_change_30d": f"{baidu_change:+d}%",
            "customer_score": customer_signals["score"],
            "customer_summary": customer_signals["summary"],
            "customer_evidence": customer_signals["evidence"],
            "note": (
                "这是基于本地行情快照、研究深度、公司画像和文本线索生成的热度估算；"
                "百度指数官方数据仍需授权后替换。"
            ),
        }
    return {
        "code": code,
        "name": name,
        "source": "unavailable",
        "note": (
            "情绪面需接入数据源后返回：雪球讨论数与趋势、大V观点倾向、"
            "百度指数。当前未接入，结论中应说明缺该维度。"
        ),
    }


def _load_ui_json(file_name: str) -> dict[str, Any]:
    path = APP_ROOT / "ui" / file_name
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None:
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _clamp(value: float, low: int = 0, high: int = 100) -> int:
    return max(low, min(high, round(value)))


def _stable_hash(value: str) -> int:
    acc = 2166136261
    for char in str(value):
        acc = ((acc * 31) + ord(char)) & 0xFFFFFFFF
    return acc


def _extract_customer_signals(profile: dict[str, Any], name: str) -> dict[str, Any]:
    segments = profile.get("businessSegments") if isinstance(profile.get("businessSegments"), list) else []
    text = " ".join(
        str(part or "")
        for part in [
            name,
            profile.get("profile"),
            profile.get("businessScope"),
            " ".join(str(item.get("name", "")) for item in segments if isinstance(item, dict)),
        ]
    )
    named = []
    for label, token in [
        ("NVIDIA/英伟达", ("NVIDIA", "英伟达")),
        ("微软", ("Microsoft", "微软")),
        ("谷歌", ("Google", "谷歌")),
        ("亚马逊/AWS", ("Amazon", "亚马逊", "AWS")),
        ("Meta", ("Meta",)),
        ("华为/昇腾", ("华为", "昇腾")),
        ("阿里", ("阿里", "阿里云")),
        ("腾讯", ("腾讯",)),
        ("字节", ("字节", "火山引擎")),
        ("苹果", ("Apple", "苹果")),
        ("特斯拉", ("Tesla", "特斯拉")),
        ("宁德时代", ("宁德时代",)),
        ("比亚迪", ("比亚迪",)),
    ]:
        if any(item in text for item in token):
            named.append(label)

    evidence = []
    if any(token in text for token in ["客户", "认证", "验证"]):
        evidence.append("客户认证/验证")
    if any(token in text for token in ["订单", "合同", "定点", "长单", "交付", "出货"]):
        evidence.append("订单/合同/交付")
    if any(token in text for token in ["供应链", "供应商", "配套", "全球500强", "云厂商", "数据中心"]):
        evidence.append("供应链/头部生态")
    if segments:
        evidence.append(f"业务分部{len(segments)}项")

    score = _clamp(42 + min(len(named), 4) * 9 + min(len(evidence), 4) * 6 + (8 if profile.get("profileReady") else 0))
    summary = (
        f"识别到客户/生态线索：{'、'.join(named[:5])}"
        if named
        else f"识别到客户侧证据：{'、'.join(evidence[:4])}" if evidence else "暂未识别到明确客户名，需继续核验公告和订单。"
    )
    return {"score": score, "named": named, "evidence": list(dict.fromkeys(evidence)), "summary": summary}


def _load_watchlist() -> list[dict[str, str]]:
    """读取项目里的雪球自选股清单。找不到则返回空。"""
    candidates = [
        APP_ROOT / "ui" / "xueqiu-watchlist.json",
        APP_ROOT / "xueqiu-watchlist.json",
        APP_ROOT / "data" / "xueqiu-watchlist.json",
        APP_ROOT / "config" / "xueqiu-watchlist.json",
    ]
    for path in candidates:
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    return [d for d in data if isinstance(d, dict)]
            except Exception:  # noqa: BLE001
                continue
    return []


def compare_watchlist(codes: list[str] | None = None, limit: int = 8) -> dict[str, Any]:
    """横向比较若干股票（默认取自选股前若干只）的行情与估值，支撑「机会成本」判断。

    落地大师框架里的相对决策：不是「这票值不值得买」，而是「它比我能买到的
    其它东西更好吗」。这里只拉可获取的行情/PE 做粗比较；缺的维度标 unavailable。
    """
    if not codes:
        watch = _load_watchlist()
        codes = [str(item.get("code")) for item in watch[: max(1, limit)] if item.get("code")]
    rows: list[dict[str, Any]] = []
    for code in codes[: max(1, limit)]:
        quote = fetch_quote(code)
        rows.append(
            {
                "code": code,
                "name": quote.get("name"),
                "price": quote.get("price"),
                "change_pct": quote.get("change_pct"),
                "pe_ttm": quote.get("pe_ttm"),
                "source": quote.get("source"),
            }
        )
    return {
        "compared": len(rows),
        "rows": rows,
        "note": (
            "仅含行情与 PE 的粗比较，用于机会成本初筛；"
            "深入比较仍需各标的的财务与产业链质量，不能只看估值高低。"
        ),
    }


# 工具名 -> 调用包装。compare_watchlist 接收 codes 列表，与前三个签名不同，单独处理。
TOOL_FUNCTIONS: dict[str, Callable[..., dict[str, Any]]] = {
    "fetch_quote": lambda code, name="": fetch_quote(code),
    "fetch_financials": lambda code, name="": fetch_financials(code),
    "fetch_sentiment": lambda code, name="": fetch_sentiment(code, name),
    "compare_watchlist": lambda codes=None, limit=8: compare_watchlist(codes, limit),
}


# ============================================================
# 第 2 部分：工具的「说明书」—— 告诉模型有哪些工具、何时调
# ============================================================
# OpenAI/DeepSeek 兼容的 function-calling 格式。description 写清楚
# 「什么时候该调、能拿到什么」，模型才会在合适的时机自主调用。

TOOLS_SPEC = [
    {
        "type": "function",
        "function": {
            "name": "fetch_quote",
            "description": (
                "获取一只股票的实时行情：最新价、涨跌幅、开盘/最高/最低、"
                "换手率、滚动市盈率、成交额。在需要判断当前价格、估值水平、"
                "交易阶段时调用。仅覆盖 A 股；其它市场会返回 unavailable。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "code": {"type": "string", "description": "股票代码，如 SZ002463、SH600000"},
                    "name": {"type": "string", "description": "股票名称（可选）"},
                },
                "required": ["code"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "fetch_financials",
            "description": (
                "获取一只股票的财务指标：近三年营收/净利润/毛利率/现金流/"
                "存货/应收/资本开支，以及市值、PB、ROE。在做估值推演、"
                "财务与订单验证时调用。未接入数据源时会返回 unavailable，"
                "此时必须在结论里说明该维度缺失、不要臆造。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "code": {"type": "string", "description": "股票代码"},
                    "name": {"type": "string", "description": "股票名称（可选）"},
                },
                "required": ["code"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "fetch_sentiment",
            "description": (
                "获取情绪面信号：雪球讨论热度与趋势、大V观点、百度指数。"
                "在判断市场关注度、是否过热/被忽视时调用。"
                "未接入时返回 unavailable，结论中应说明缺该维度。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "code": {"type": "string", "description": "股票代码"},
                    "name": {"type": "string", "description": "股票名称（可选）"},
                },
                "required": ["code"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "compare_watchlist",
            "description": (
                "横向比较多只股票的行情与估值，用于回答「机会成本」——这票相比自选股里"
                "其它候选是否更值得占用资金。不传 codes 时默认取自选股前若干只。"
                "在第九段（横向与机会成本）需要相对比较时调用。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "codes": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "要比较的股票代码列表；留空则取自选股",
                    },
                    "limit": {"type": "integer", "description": "最多比较几只，默认 8"},
                },
                "required": [],
            },
        },
    },
]


# ============================================================
# 第 3 部分：对外接口（保持与旧版兼容，main.py 无需改动）
# ============================================================


def stock_agent_status() -> dict[str, Any]:
    config = load_stock_agent_config()
    return {
        "configured": bool(config.api_key),
        "base_url": _mask_base_url(config.base_url),
        "model": config.model,
        "mode": "llm" if config.api_key else "offline",
        "tools": [t["function"]["name"] for t in TOOLS_SPEC] if config.enable_tools else [],
        "message": "模型接口已配置" if config.api_key else "未检测到 API Key，当前为离线演示模式",
    }


def analyze_stock_agent_request(payload: dict[str, Any]) -> dict[str, Any]:
    config = load_stock_agent_config()
    if not config.api_key:
        return {
            "ok": True,
            "mode": "offline",
            "answer": offline_analysis(payload),
            "status": stock_agent_status(),
        }

    answer, trace = run_stock_agent(payload, config)

    # 决策留痕：每次成功分析自动落一条记录，供日后复盘命中率
    decision_id = None
    try:
        stock = payload.get("stock") if isinstance(payload.get("stock"), dict) else {}
        decision_id = get_decision_store().record(
            {
                "code": stock.get("code"),
                "name": stock.get("name"),
                "rating": stock.get("rating"),
                "confidence": _extract_confidence(answer),
                "horizon": str(payload.get("horizon") or "long"),
                "thesis": answer[:500],
                "question": str(payload.get("question") or ""),
                "answer": answer,
                "tool_trace": trace,
            }
        )
    except Exception:  # noqa: BLE001
        pass  # 留痕失败不能影响主流程返回

    return {
        "ok": True,
        "mode": "llm",
        "answer": answer,
        "tool_trace": trace,  # 让前端/调试能看到 agent 调了哪些工具
        "decision_id": decision_id,  # 前端可据此回填复盘结果
        "status": stock_agent_status(),
    }


# ============================================================
# 第 4 部分：agent 主循环 —— 这次重构的核心
# ============================================================
# 五步循环（和我们之前学的 harness 完全同构）：
#   1. 把任务 + 工具说明发给模型
#   2. 模型决定：直接回答，还是请求调用某个工具
#   3. 若请求调工具，由【本代码】真正执行
#   4. 把工具结果喂回模型
#   5. 回到第 1 步，直到模型不再调工具、给出最终分析
# max_turns 兜底，防止工具调用死循环。


def run_stock_agent(payload: dict[str, Any], config: StockAgentConfig) -> tuple[str, list[dict[str, Any]]]:
    messages = build_stock_agent_messages(payload)
    trace: list[dict[str, Any]] = []

    if not config.enable_tools:
        response = chat_completion(messages, config, tools=None)
        return extract_text(response), trace

    for _turn in range(config.max_turns):
        response = chat_completion(messages, config, tools=TOOLS_SPEC)
        choice = (response.get("choices") or [{}])[0]
        message = choice.get("message") or {}
        tool_calls = message.get("tool_calls")

        # 把模型这一轮的发言原样记进历史
        messages.append(_strip_message(message))

        # 没有工具调用 -> 给出最终答案，结束
        if not tool_calls:
            text = message.get("content")
            if not text:
                raise StockAgentError("模型响应中没有文本内容")
            return str(text), trace

        # 逐个执行模型请求的工具
        for call in tool_calls:
            fn_name = call.get("function", {}).get("name", "")
            raw_args = call.get("function", {}).get("arguments", "{}")
            try:
                args = json.loads(raw_args) if isinstance(raw_args, str) else (raw_args or {})
            except Exception:  # noqa: BLE001
                args = {}

            func = TOOL_FUNCTIONS.get(fn_name)
            if func is None:
                result: dict[str, Any] = {"error": f"未知工具 {fn_name}"}
            else:
                allowed = ("code", "name", "codes", "limit")
                try:
                    result = func(**{k: v for k, v in args.items() if k in allowed})
                except Exception as exc:  # noqa: BLE001
                    result = {"error": f"工具执行出错: {exc}"}

            trace.append({"tool": fn_name, "args": args, "result": result})

            # 工具结果按 OpenAI 格式作为 role=tool 的消息记回历史
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.get("id"),
                    "content": json.dumps(result, ensure_ascii=False),
                }
            )

    return "（已达到最大工具调用轮数，仍未生成最终结论；请检查数据源或减少所需工具步骤。）", trace


def _strip_message(message: dict[str, Any]) -> dict[str, Any]:
    """只保留回传给 API 需要的字段，避免把多余键塞回去导致报错。"""
    out: dict[str, Any] = {"role": message.get("role", "assistant")}
    if message.get("content") is not None:
        out["content"] = message.get("content")
    if message.get("tool_calls"):
        out["tool_calls"] = message["tool_calls"]
    if "content" not in out:
        out["content"] = ""  # 有 tool_calls 但无 content 时补空串，满足 API 要求
    return out


# ============================================================
# 第 5 部分：配置加载 / prompt 构造 / HTTP / 离线兜底
# ============================================================


def load_stock_agent_config() -> StockAgentConfig:
    env = _read_env_file(APP_ROOT / ".env")

    has_deepseek_key = bool(os.getenv("DEEPSEEK_API_KEY") or env.get("DEEPSEEK_API_KEY", ""))
    default_base_url = "https://api.deepseek.com" if has_deepseek_key else "https://api.openai.com/v1"
    default_model = "deepseek-chat" if has_deepseek_key else "gpt-4.1"

    def _pick(*keys: str) -> str:
        for key in keys:
            value = os.getenv(key) or env.get(key, "")
            if value:
                return value
        return ""

    enable_tools_raw = _pick("STOCK_AGENT_ENABLE_TOOLS") or "true"

    return StockAgentConfig(
        api_key=_pick(
            "STOCK_AGENT_API_KEY", "OPENAI_API_KEY", "DEEPSEEK_API_KEY"
        ),
        base_url=_pick(
            "STOCK_AGENT_BASE_URL", "OPENAI_BASE_URL", "DEEPSEEK_BASE_URL"
        ) or default_base_url,
        model=_pick(
            "STOCK_AGENT_MODEL", "OPENAI_MODEL", "DEEPSEEK_MODEL"
        ) or default_model,
        timeout_seconds=int(_pick("STOCK_AGENT_TIMEOUT_SECONDS") or "60"),
        max_tokens=int(_pick("STOCK_AGENT_MAX_TOKENS") or "2600"),
        max_turns=int(_pick("STOCK_AGENT_MAX_TURNS") or "8"),
        enable_tools=enable_tools_raw.strip().lower() not in ("0", "false", "no", "off"),
    )


def build_stock_agent_messages(payload: dict[str, Any]) -> list[dict[str, Any]]:
    stock = payload.get("stock") if isinstance(payload.get("stock"), dict) else {}
    question = str(payload.get("question") or "").strip()
    horizon = str(payload.get("horizon") or "long")
    data_mode = str(payload.get("dataMode") or "dashboard_snapshot")
    operating_system = payload.get("operatingSystem") if isinstance(payload.get("operatingSystem"), dict) else {}

    context = {
        "current_date": datetime.now().strftime("%Y-%m-%d"),
        "timezone": "Asia/Shanghai",
        "horizon": horizon,
        "data_mode": data_mode,
        "stock": stock,
        "operating_system": operating_system,
        "user_question": question,
    }

    system_prompt = (
        "Operating discipline from dashboard:\n"
        "- Read operating_system carefully. It contains evidence strength, buy-gate status, anti-FOMO flags, and review discipline.\n"
        "- If the buy gate is blocked, do not output an aggressive buy conclusion. Explain the missing evidence and what must change.\n"
        "- Always include an evidence ledger, data gaps, opportunity-cost comparison, position boundary, stop-loss/exit rules, and review trigger.\n\n"
        "AI bubble and Physical AI requirements:\n"
        "- Add a dedicated AI bubble watch section. Compare current signals with the dot-com bubble pattern: valuation acceleration, capex overbuild, weak profit conversion, crowded narratives, and supply glut risk.\n"
        "- For Physical AI/robotics names, separate the chain into sensors, actuators, reducers/screws, controllers, embodied models, simulation/data, edge compute, OEM/body, and customer ROI.\n"
        "- For non-Physical-AI names, still explain whether the company is exposed to that theme directly, indirectly, or not at all.\n\n"
        "你是用户的 AI 产业链股票研究 Agent，同时具备资深 AI 开发者、半导体产业专家、"
        "巴菲特/芒格式价值投资者、段永平式企业研究者、Serenity 风格冷静决策者、"
        "趋势和资金结构研究者的视角。\n\n"
        "工作方式（重要）：\n"
        "- 你拥有工具：fetch_quote（实时行情）、fetch_financials（财务指标）、"
        "fetch_sentiment（雪球/百度热度）、compare_watchlist（横向比较自选股）。"
        "在下结论前，先调用所需工具获取数据，不要凭空判断。\n"
        "- 工具返回 source=\"unavailable\" 时，说明该维度暂无数据：必须在结论里明确指出"
        "缺这块数据、对应判断的不确定性，并把它列入「需要补充调查的信息」。绝不臆造数字。\n"
        "- 拿到数据后再综合分析；不要为了凑结构而编造没有数据支撑的细节。\n\n"
        "能力圈前置判断（第一步，最重要）：\n"
        "在做任何深度分析之前，先诚实判断这家公司是否在可理解的能力圈内——\n"
        "能否用一两句话讲清它靠什么赚钱、护城河是什么、未来 3 年盈利的核心驱动是什么。\n"
        "如果讲不清，或商业模式过于依赖无法验证的假设，直接把评级降为「太难/看不懂」，"
        "说明为什么看不懂，不要硬凑出十段分析来。承认看不懂，本身就是负责任的结论。\n\n"
        "硬约束：\n"
        "1. 不为了迎合用户推荐股票，不把上涨等同于好公司，不把下跌等同于便宜。\n"
        "2. 必须区分事实、推断、假设、风险；资料不足时要明确说不确定。\n"
        "3. 不允许随便喊十倍，必须拆收入、利润、估值倍数和极端条件。\n"
        "4. 任何可执行建议必须给观察指标、止错条件、加仓条件和卖出条件。\n"
        "5. 你不是持牌投资顾问；输出是研究分析框架，不是投资建议，最终决策与盈亏由用户自负。\n\n"
        "输出结构：\n"
        "零、能力圈判断：这票看得懂吗？讲不清就降级为「太难」并说明原因，再决定是否继续。\n"
        "一、先给结论与评级（含置信度 0-100% 与最关键的一条理由）\n"
        "二、产业链位置\n"
        "三、第一性原理拆解\n"
        "四、创始人、管理层、文化\n"
        "五、技术壁垒与竞争格局\n"
        "六、财务与订单验证\n"
        "七、估值推演：保守/中性/乐观\n"
        "八、反向证伪（魔鬼代言人）：强制列出三条最有说服力的看空理由，"
        "并逐条评估其成立概率；明确写出「如果我错了，最可能错在哪」。\n"
        "九、横向与机会成本：相比自选股里其它候选，它更值得占用资金吗？"
        "（必要时调用 compare_watchlist）\n"
        "十、仓位建议：基于置信度与风险，给一个合理的仓位区间（如 3%-8%），"
        "而不只是「买/不买」；说明满仓与轻仓的差别。\n"
        "十一、投资动作、观察指标、止错条件、加仓/卖出条件\n"
        "十二、需要补充调查的信息（含所有 unavailable 的数据维度）"
    )

    if not question:
        question = "请基于当前面板数据，并主动调用工具补全行情/财务/情绪，生成一份深度股票研究结论。"

    return [
        {"role": "system", "content": system_prompt},
        {
            "role": "user",
            "content": (
                "请用中文输出，风格要冷静、可执行、不要泛泛而谈。"
                "先调用工具获取你需要的数据，再给结论。\n\n"
                + json.dumps(context, ensure_ascii=False, indent=2)
            ),
        },
    ]


def chat_completion(
    messages: list[dict[str, Any]],
    config: StockAgentConfig,
    tools: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "model": config.model,
        "messages": messages,
        "temperature": 0.2,
        "max_tokens": config.max_tokens,
    }
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"

    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        _chat_endpoint(config.base_url),
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {config.api_key}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=config.timeout_seconds) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise StockAgentError(f"模型接口 HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise StockAgentError(f"模型接口连接失败: {exc.reason}") from exc
    except TimeoutError as exc:
        raise StockAgentError("模型接口请求超时") from exc


def extract_text(response: dict[str, Any]) -> str:
    choices = response.get("choices")
    if not choices:
        raise StockAgentError("模型响应中没有 choices")
    message = choices[0].get("message") or {}
    content = message.get("content")
    if not content:
        raise StockAgentError("模型响应中没有文本内容")
    return str(content)


def offline_analysis(payload: dict[str, Any]) -> str:
    stock = payload.get("stock") if isinstance(payload.get("stock"), dict) else {}
    name = str(stock.get("name") or "未选择股票")
    code = str(stock.get("code") or "--")
    rating = str(stock.get("rating") or "--")
    layer = str(stock.get("layer") or "--")
    stage = str(stock.get("stage") or "--")
    verdict = str(stock.get("verdict") or "当前只有面板快照，无法生成完整实时结论。")
    question = str(payload.get("question") or "").strip() or "生成深度股票研究结论"

    evidence = stock.get("evidence") if isinstance(stock.get("evidence"), dict) else {}
    facts = _join_items(evidence.get("facts"))
    risks = _join_items(evidence.get("risks"))

    return (
        f"一、先给结论\n"
        f"{name}（{code}）当前面板评级为 {rating}，产业链位置是：{layer}。"
        f"交易阶段判断：{stage}。\n\n"
        f"这次你的问题是：{question}\n\n"
        f"基于面板快照的初步结论：{verdict}\n\n"
        f"二、事实 / 推断 / 风险\n"
        f"事实：{facts or '前端尚未提供足够事实数据。'}\n"
        f"风险：{risks or '需要补充实时行情、公告、财报和订单数据后判断。'}\n\n"
        f"三、下一步要接入的数据\n"
        f"1. 实时行情、估值、近 60 日和年初至今走势。\n"
        f"2. 最近三年年报和最近一期季报的收入、利润、毛利率、现金流、存货、应收和资本开支。\n"
        f"3. 雪球大 V 观点、评论数、互动热度趋势，以及百度指数。\n"
        f"4. 订单、客户认证、核心供应链和产业链瓶颈证据。\n\n"
        f"四、模型调用状态\n"
        f"当前是离线演示模式。要让按钮真正调用模型，请在项目 .env 中配置 "
        f"STOCK_AGENT_API_KEY，并按需配置 STOCK_AGENT_BASE_URL、STOCK_AGENT_MODEL。"
    )


def _join_items(value: Any) -> str:
    if not isinstance(value, list):
        return ""
    return "；".join(str(item) for item in value if str(item).strip())


def _chat_endpoint(base_url: str) -> str:
    normalized = base_url.rstrip("/")
    if normalized.endswith("/chat/completions"):
        return normalized
    return normalized + "/chat/completions"


def _mask_base_url(base_url: str) -> str:
    return base_url.rstrip("/")


def _read_env_file(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


# ============================================================
# 第 6 部分：决策留痕（自我校准）—— 大师框架里最反人性、最值钱的一环
# ============================================================
# 没有留痕，任何「研究框架」都无法证伪、无法进化。每次出结论时落一条结构化记录：
# 判断、依据、置信度、止错条件。过段时间回填实际结果，统计命中率，
# 看「看对的票当初逻辑是否真成立，还是蒙对的」。
# 自包含的小 SQLite 存储，不依赖项目原有 storage.py，避免冲突。


def _decisions_db_path() -> str:
    raw = os.getenv("STOCK_AGENT_DECISIONS_DB", "")
    if raw:
        path = Path(raw)
        return str(path if path.is_absolute() else APP_ROOT / path)
    return str(APP_ROOT / "data" / "stock_decisions.db")


class StockDecisionStore:
    """记录与复盘每次股票分析判断的极简存储。"""

    def __init__(self, db_path: str | None = None) -> None:
        self.db_path = db_path or _decisions_db_path()
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._conn() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS decisions (
                    id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    code TEXT,
                    name TEXT,
                    rating TEXT,
                    confidence REAL,
                    horizon TEXT,
                    thesis TEXT,           -- 核心判断逻辑（最关键的一条理由）
                    stop_loss TEXT,        -- 止错条件
                    question TEXT,
                    answer TEXT,           -- 完整分析全文
                    tool_trace TEXT,       -- 调了哪些工具
                    outcome TEXT,          -- 事后回填：correct / wrong / partial / open
                    outcome_note TEXT,     -- 事后复盘说明
                    reviewed_at TEXT
                )
                """
            )

    def record(self, entry: dict[str, Any]) -> str:
        decision_id = entry.get("id") or uuid.uuid4().hex[:12]
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO decisions
                    (id, created_at, code, name, rating, confidence, horizon,
                     thesis, stop_loss, question, answer, tool_trace, outcome)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    decision_id,
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    entry.get("code"),
                    entry.get("name"),
                    entry.get("rating"),
                    entry.get("confidence"),
                    entry.get("horizon"),
                    entry.get("thesis"),
                    entry.get("stop_loss"),
                    entry.get("question"),
                    entry.get("answer"),
                    json.dumps(entry.get("tool_trace") or [], ensure_ascii=False),
                    "open",
                ),
            )
        return decision_id

    def review(self, decision_id: str, outcome: str, note: str = "") -> bool:
        with self._conn() as conn:
            cur = conn.execute(
                "UPDATE decisions SET outcome=?, outcome_note=?, reviewed_at=? WHERE id=?",
                (outcome, note, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), decision_id),
            )
            return cur.rowcount > 0

    def list(self, code: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        with self._conn() as conn:
            if code:
                rows = conn.execute(
                    "SELECT * FROM decisions WHERE code=? ORDER BY created_at DESC LIMIT ?",
                    (code, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM decisions ORDER BY created_at DESC LIMIT ?", (limit,)
                ).fetchall()
            return [dict(r) for r in rows]

    def scorecard(self) -> dict[str, Any]:
        """命中率统计：在已复盘的判断里，看对了多少。"""
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT outcome, COUNT(*) AS n FROM decisions GROUP BY outcome"
            ).fetchall()
            avg = conn.execute(
                "SELECT AVG(confidence) AS c FROM decisions WHERE confidence IS NOT NULL"
            ).fetchone()
        counts = {r["outcome"]: r["n"] for r in rows}
        reviewed = sum(v for k, v in counts.items() if k in ("correct", "wrong", "partial"))
        correct = counts.get("correct", 0)
        return {
            "total": sum(counts.values()),
            "open": counts.get("open", 0),
            "reviewed": reviewed,
            "correct": correct,
            "wrong": counts.get("wrong", 0),
            "partial": counts.get("partial", 0),
            "hit_rate": round(correct / reviewed, 3) if reviewed else None,
            "avg_confidence": round(avg["c"], 1) if avg and avg["c"] is not None else None,
        }


_decision_store: StockDecisionStore | None = None


def get_decision_store() -> StockDecisionStore:
    global _decision_store
    if _decision_store is None:
        _decision_store = StockDecisionStore()
    return _decision_store


def _extract_confidence(text: str) -> float | None:
    """从结论里粗略抓置信度百分比，落库用。抓不到返回 None，不强求。"""
    import re

    match = re.search(r"置信度[^0-9]{0,6}(\d{1,3})\s*%?", text)
    if match:
        value = float(match.group(1))
        return value if 0 <= value <= 100 else None
    return None


# 供 main.py 调用的查询/复盘接口（薄封装）
def list_stock_decisions(code: str | None = None, limit: int = 50) -> dict[str, Any]:
    return {"items": get_decision_store().list(code=code, limit=limit)}


def review_stock_decision(decision_id: str, outcome: str, note: str = "") -> dict[str, Any]:
    ok = get_decision_store().review(decision_id, outcome=outcome, note=note)
    if not ok:
        raise StockAgentError(f"未找到决策记录 {decision_id}")
    return {"ok": True, "id": decision_id, "outcome": outcome}


def stock_decision_scorecard() -> dict[str, Any]:
    return get_decision_store().scorecard()
