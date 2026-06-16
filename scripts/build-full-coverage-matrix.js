const fs = require("fs");
const path = require("path");
const vm = require("vm");

const root = path.resolve(__dirname, "..");
const uiDir = path.join(root, "ui");
const source = fs.readFileSync(path.join(uiDir, "stock-agent.js"), "utf8");
const cutoff = source.indexOf('$("#stockSearch").addEventListener');

if (cutoff < 0) {
  throw new Error("Could not find stock-agent event-listener cutoff.");
}

const watchlist = JSON.parse(fs.readFileSync(path.join(uiDir, "xueqiu-watchlist.json"), "utf8"));
const snapshots = JSON.parse(fs.readFileSync(path.join(uiDir, "full-deep-dive-snapshots.json"), "utf8"));
const profilePath = path.join(uiDir, "company-profiles.json");
const profileData = fs.existsSync(profilePath)
  ? JSON.parse(fs.readFileSync(profilePath, "utf8"))
  : { profiles: {}, profileReadyCount: 0 };

const sandbox = {
  console,
  __watchlist: watchlist,
  __snapshots: snapshots,
};
vm.createContext(sandbox);

vm.runInContext(
  `${source.slice(0, cutoff)}

  fullDiveSnapshots = { loaded: true, ...globalThis.__snapshots };
  const existingCodes = new Set(stocks.map((stock) => normalizeStockCode(stock.code)));
  globalThis.__watchlist
    .map(makeImportedStock)
    .filter((stock) => stock.name && stock.code && !existingCodes.has(stock.code))
    .forEach((stock) => {
      existingCodes.add(stock.code);
      stocks.push(stock);
    });

  stocks.forEach(hydrateStockMeta);

  function compactText(value) {
    if (Array.isArray(value)) return value.filter(Boolean).join("；");
    return String(value || "--");
  }

  function matrixRowFor(stock) {
    const code = normalizeStockCode(stock.sourceCode || stock.code);
    const report = deepDiveForStock(stock);
    const quote = snapshotQuoteFor(stock) || null;
    const finance = snapshotFinancialFor(stock) || null;
    const manualQuote = quoteSnapshots[code] || null;
    const hasQuote = Boolean(quote || manualQuote);
    const hasFinance = Boolean(finance?.latest || finance?.annual);
    const depth = deepDiveReports[code] ? "重点深挖V1" : "深挖底稿";

    return {
      name: stock.name,
      code,
      sourceCode: stock.sourceCode || stock.code,
      industry: stock.industry,
      industryLabel: stock.industryLabel,
      layer: stock.layer,
      rating: stock.rating,
      priority: stock.researchPriority,
      stage: stock.stage,
      depth,
      quoteReady: hasQuote,
      financeReady: hasFinance,
      marketCap: stock.marketCap,
      pe: stock.pe,
      pb: stock.pb,
      trend60: stock.trend60,
      ytd: stock.ytd,
      action: report.action,
      thesis: report.thesis,
      facts: report.facts || [],
      inferences: report.inferences || [],
      risks: report.risks || [],
      strategy: report.strategy || [],
    };
  }

  globalThis.__matrixRows = stocks.map(matrixRowFor);
  globalThis.__industryLabels = Object.fromEntries(industries.map((item) => [item.id, item.label]));
  `,
  sandbox
);

const rows = sandbox.__matrixRows;
const industryLabels = sandbox.__industryLabels;
rows.forEach((row) => {
  const profile = profileData.profiles?.[row.code] || null;
  row.profileReady = Boolean(profile?.profileReady);
  row.chairman = profile?.chairman || null;
  row.president = profile?.president || null;
  row.employees = profile?.employees ?? null;
  row.industryEastmoney = profile?.industryEastmoney || null;
  row.businessSegments = profile?.businessSegments || [];
  row.companyProfile = profile?.profile || null;
});
const industryCounts = rows.reduce((acc, row) => {
  acc[row.industryLabel] = (acc[row.industryLabel] || 0) + 1;
  return acc;
}, {});

const matrix = {
  generatedAt: new Date().toISOString(),
  dataDate: snapshots.dataDate || "2026-06-04",
  total: rows.length,
  deepDraftCount: rows.length,
  v1Count: rows.filter((row) => row.depth === "重点深挖V1").length,
  quoteCount: rows.filter((row) => row.quoteReady).length,
  financeCount: rows.filter((row) => row.financeReady).length,
  profileReadyCount: rows.filter((row) => row.profileReady).length,
  industryCounts,
  rows,
};

fs.writeFileSync(path.join(uiDir, "full-coverage-matrix.json"), JSON.stringify(matrix, null, 2), "utf8");

function oneLine(value, max = 180) {
  const text = String(value || "--").replace(/\s+/g, " ").trim();
  return text.length > max ? `${text.slice(0, max)}...` : text;
}

function listLine(items, maxItems = 2) {
  const values = (items || []).filter(Boolean).slice(0, maxItems).map((item) => oneLine(item, 140));
  return values.length ? values.join("；") : "--";
}

const sections = Object.entries(industryLabels)
  .filter(([id]) => id !== "all")
  .map(([, label]) => {
    const scoped = rows.filter((row) => row.industryLabel === label);
    if (!scoped.length) return "";
    return [
      `## ${label}（${scoped.length}只）`,
      "",
      ...scoped.map((row) =>
        [
          `### ${row.name}（${row.sourceCode}）`,
          `- 覆盖层级：${row.depth}；优先级：${row.priority}；评级：${row.rating}；阶段：${row.stage}`,
          `- 行情/财务：${row.quoteReady ? "行情已取" : "缺行情"}；${row.financeReady ? "财务已取" : "缺财务"}；市值：${row.marketCap}；PE/PB：${row.pe}/${row.pb}；60日/年初至今：${row.trend60}/${row.ytd}`,
          `- 公司画像：${row.profileReady ? `董事长${row.chairman || "--"}；总经理${row.president || "--"}；员工${row.employees || "--"}人；东财行业${row.industryEastmoney || "--"}` : "画像待补，需接入海外/ETF/非标准标的数据源"}`,
          `- 当前动作：${row.action}`,
          `- 核心判断：${oneLine(row.thesis, 260)}`,
          `- 事实：${listLine(row.facts, 2)}`,
          `- 推断：${listLine(row.inferences, 2)}`,
          `- 风险/止错：${listLine([...(row.risks || []), ...(row.strategy || [])], 3)}`,
        ].join("\n")
      ),
      "",
    ].join("\n");
  })
  .filter(Boolean);

const markdown = [
  "# AI产业链201只股票全覆盖深挖矩阵",
  "",
  `生成日期：2026-06-04；行情/财务快照日期：${matrix.dataDate}`,
  "",
  "重要约束：这是全量深挖底稿，不等于全部给出买入建议。重点深挖V1代表已做公司级深挖；深挖底稿代表已完成行业定位、数据状态、初步动作、风险和止错框架，后续需要继续补创始人、客户、订单、公告和估值三情景。",
  "",
  `总数：${matrix.total}；全量深挖底稿：${matrix.deepDraftCount}；重点深挖V1：${matrix.v1Count}；行情快照：${matrix.quoteCount}；财务快照：${matrix.financeCount}；公司画像：${matrix.profileReadyCount}`,
  "",
  "## 行业分布",
  "",
  ...Object.entries(industryCounts).map(([label, count]) => `- ${label}：${count}只`),
  "",
  ...sections,
].join("\n");

fs.writeFileSync(path.join(root, "AI产业链201只股票全覆盖深挖矩阵_2026-06-04.md"), markdown, "utf8");

console.log(
  JSON.stringify(
    {
      total: matrix.total,
      deepDraftCount: matrix.deepDraftCount,
      v1Count: matrix.v1Count,
      quoteCount: matrix.quoteCount,
      financeCount: matrix.financeCount,
      profileReadyCount: matrix.profileReadyCount,
    },
    null,
    2
  )
);
