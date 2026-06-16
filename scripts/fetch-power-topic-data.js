const fs = require("fs");
const path = require("path");

const root = path.resolve(__dirname, "..");
const uiDir = path.join(root, "ui");

const targets = [
  { name: "动力源", code: "600405", sourceCode: "SH600405", secid: "1.600405" },
  { name: "特变电工", code: "600089", sourceCode: "SH600089", secid: "1.600089" },
  { name: "金盘科技", code: "688676", sourceCode: "SH688676", secid: "1.688676" },
  { name: "四方股份", code: "601126", sourceCode: "SH601126", secid: "1.601126" },
  { name: "中恒电气", code: "002364", sourceCode: "SZ002364", secid: "0.002364" },
  { name: "科华数据", code: "002335", sourceCode: "SZ002335", secid: "0.002335" },
];

async function fetchWithRetry(url, tries = 6) {
  let lastError;
  for (let i = 0; i < tries; i += 1) {
    try {
      const response = await fetch(url, {
        headers: {
          Referer: "https://quote.eastmoney.com/",
          "User-Agent": "Mozilla/5.0",
        },
      });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      return await response.json();
    } catch (error) {
      lastError = error;
      await new Promise((resolve) => setTimeout(resolve, 500 + i * 700));
    }
  }
  throw lastError;
}

function pct(value) {
  const num = Number(value);
  return Number.isFinite(num) ? +num.toFixed(2) : null;
}

function yi(value) {
  const num = Number(value);
  return Number.isFinite(num) ? +(num / 1e8).toFixed(2) : null;
}

function marketPrefix(sourceCode) {
  return sourceCode.startsWith("SH") ? "1" : "0";
}

async function fetchQuote(target) {
  const quoteUrl = `https://push2.eastmoney.com/api/qt/ulist.np/get?fltt=2&secids=${target.secid}&fields=f12,f14,f2,f3,f6,f18,f20,f23,f24,f25,f115`;
  const klineUrl = `https://push2his.eastmoney.com/api/qt/stock/kline/get?secid=${target.secid}&klt=101&fqt=1&beg=20250101&end=20260605&fields1=f1,f2,f3,f4,f5,f6&fields2=f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61`;
  const quote = await fetchWithRetry(quoteUrl);
  const q = quote.data?.diff?.[0] || {};
  let klineMeta = null;
  try {
    const kline = await fetchWithRetry(klineUrl, 2);
    const rows = kline.data.klines.map((line) => {
      const p = line.split(",");
      return {
        date: p[0],
        close: Number(p[2]),
        amount: Number(p[6]),
      };
    });
    const last = rows.at(-1);
    const d60 = rows[Math.max(0, rows.length - 61)];
    const first2026 = rows.find((row) => row.date >= "2026-01-01") || rows[0];
    klineMeta = {
      date: last.date,
      price: last.close,
      trend60: (last.close / d60.close - 1) * 100,
      ytd: (last.close / first2026.close - 1) * 100,
      amount: last.amount,
    };
  } catch {
    klineMeta = null;
  }
  return {
    name: target.name,
    code: target.code,
    sourceCode: target.sourceCode,
    secid: target.secid,
    date: klineMeta?.date || "2026-06-05",
    price: pct(klineMeta?.price ?? q.f2),
    marketCapYi: yi(q.f20),
    pe: pct(q.f115),
    pb: pct(q.f23),
    trend60: pct(klineMeta?.trend60 ?? q.f24),
    ytd: pct(klineMeta?.ytd ?? q.f25),
    amountYi: yi(klineMeta?.amount ?? q.f6),
  };
}

async function fetchFinancial(target) {
  const url = `https://datacenter-web.eastmoney.com/api/data/v1/get?reportName=RPT_LICO_FN_CPD&columns=ALL&filter=(SECURITY_CODE=%22${target.code}%22)&pageNumber=1&pageSize=8&sortColumns=REPORTDATE&sortTypes=-1`;
  const json = await fetchWithRetry(url);
  const rows = json.result?.data || [];
  const latest = rows[0];
  const annual = rows.find((row) => row.QDATE?.endsWith("Q4")) || rows.find((row) => row.DATATYPE?.includes("年报"));
  function mapRow(row) {
    if (!row) return null;
    return {
      q: row.QDATE,
      revenueYi: yi(row.TOTAL_OPERATE_INCOME),
      revenueYoY: pct(row.YSTZ),
      netProfitYi: yi(row.PARENT_NETPROFIT),
      netProfitYoY: pct(row.SJLTZ),
      grossMargin: pct(row.XSMLL),
      roe: pct(row.WEIGHTAVG_ROE),
      ocfPerShare: pct(row.MGJYXJJE),
      eps: pct(row.BASIC_EPS),
    };
  }
  return { latest: mapRow(latest), annual: mapRow(annual) };
}

function latestBusinessItems(items) {
  const scoped = (items || []).filter((item) => String(item.MAINOP_TYPE) === "1");
  const latestDate = scoped.map((item) => String(item.REPORT_DATE || "")).sort().at(-1);
  return scoped
    .filter((item) => String(item.REPORT_DATE || "") === latestDate)
    .sort((a, b) => Number(b.MAIN_BUSINESS_INCOME || 0) - Number(a.MAIN_BUSINESS_INCOME || 0))
    .slice(0, 6)
    .map((item) => ({
      name: item.ITEM_NAME,
      revenueYi: yi(item.MAIN_BUSINESS_INCOME),
      revenueRatio: pct(Number(item.MBI_RATIO) * 100),
      grossMargin: pct(Number(item.GROSS_RPOFIT_RATIO) * 100),
    }));
}

async function fetchProfile(target) {
  const emCode = `${target.sourceCode.slice(0, 2)}${target.code}`;
  const surveyUrl = `https://emweb.securities.eastmoney.com/PC_HSF10/CompanySurvey/PageAjax?code=${emCode}`;
  const businessUrl = `https://emweb.securities.eastmoney.com/PC_HSF10/BusinessAnalysis/PageAjax?code=${emCode}`;
  const [survey, business] = await Promise.all([fetchWithRetry(surveyUrl), fetchWithRetry(businessUrl)]);
  const base = survey.jbzl?.[0] || {};
  const scope = business.zyfw?.[0] || {};
  return {
    code: target.code,
    sourceCode: target.sourceCode,
    eastmoneyCode: emCode,
    name: target.name,
    profileReady: Boolean(base.ORG_NAME || base.CHAIRMAN),
    orgName: base.ORG_NAME || null,
    chairman: base.CHAIRMAN || null,
    president: base.PRESIDENT || null,
    legalPerson: base.LEGAL_PERSON || null,
    secretary: base.SECRETARY || null,
    employees: base.EMP_NUM ?? null,
    province: base.PROVINCE || null,
    industryEastmoney: base.EM2016 || null,
    industryCsrc: base.INDUSTRYCSRC1 || null,
    website: base.ORG_WEB || null,
    profile: base.ORG_PROFILE ? String(base.ORG_PROFILE).replace(/\s+/g, " ").trim() : null,
    businessScope: scope.BUSINESS_SCOPE || null,
    businessSegments: latestBusinessItems(business.zygcfx),
  };
}

function upsertByCode(list, item) {
  const index = list.findIndex(
    (existing) =>
      (item.code && existing.code === item.code) ||
      (item.sourceCode && existing.sourceCode === item.sourceCode)
  );
  if (index >= 0) list[index] = { ...list[index], ...item };
  else list.push(item);
}

async function main() {
  const watchlistPath = path.join(uiDir, "xueqiu-watchlist.json");
  const snapshotsPath = path.join(uiDir, "full-deep-dive-snapshots.json");
  const profilesPath = path.join(uiDir, "company-profiles.json");
  const watchlist = JSON.parse(fs.readFileSync(watchlistPath, "utf8"));
  const snapshots = JSON.parse(fs.readFileSync(snapshotsPath, "utf8"));
  const profiles = JSON.parse(fs.readFileSync(profilesPath, "utf8"));

  const quotes = {};
  const financials = {};
  const profileItems = {};

  for (const target of targets) {
    console.log(`fetching ${target.name} ${target.sourceCode}`);
    upsertByCode(watchlist, { name: target.name, code: target.sourceCode });
    upsertByCode(snapshots.stocks, target);
    quotes[target.code] = await fetchQuote(target);
    financials[target.code] = await fetchFinancial(target);
    profileItems[target.code] = await fetchProfile(target);
    snapshots.quotes[target.code] = quotes[target.code];
    snapshots.financials[target.code] = financials[target.code];
    profiles.profiles[target.code] = profileItems[target.code];
  }

  snapshots.generatedAt = new Date().toISOString();
  snapshots.dataDate = "2026-06-04";
  snapshots.total = snapshots.stocks.length;
  snapshots.quoteCount = Object.keys(snapshots.quotes).length;
  snapshots.financialCount = Object.keys(snapshots.financials).length;

  profiles.generatedAt = new Date().toISOString();
  profiles.dataDate = "2026-06-04";
  profiles.total = snapshots.stocks.length;
  profiles.profileReadyCount = Object.values(profiles.profiles).filter((item) => item.profileReady).length;

  fs.writeFileSync(watchlistPath, JSON.stringify(watchlist, null, 2), "utf8");
  fs.writeFileSync(snapshotsPath, JSON.stringify(snapshots, null, 2), "utf8");
  fs.writeFileSync(profilesPath, JSON.stringify(profiles, null, 2), "utf8");

  fs.writeFileSync(
    path.join(root, "data", "power-topic-six-data.json"),
    JSON.stringify({ generatedAt: new Date().toISOString(), targets, quotes, financials, profiles: profileItems }, null, 2),
    "utf8"
  );

  console.log(
    JSON.stringify(
      {
        watchlist: watchlist.length,
        snapshotTotal: snapshots.total,
        quoteCount: snapshots.quoteCount,
        financialCount: snapshots.financialCount,
        profileReadyCount: profiles.profileReadyCount,
        quotes,
      },
      null,
      2
    )
  );
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});
