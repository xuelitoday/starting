import fs from "node:fs";
import vm from "node:vm";

const appRoot = "C:/Users/xue/Documents/New project";
const jsPath = `${appRoot}/ui/stock-agent.js`;
const matrixPath = `${appRoot}/ui/full-coverage-matrix.json`;
const manifestPath = `${appRoot}/ui/reports-manifest.json`;
const reportPath = `${appRoot}/ui/reports/10-ai-compute-semi-v1-upgrade-2026-06-16.md`;

const js = fs.readFileSync(jsPath, "utf8");
const matrix = JSON.parse(fs.readFileSync(matrixPath, "utf8"));

function extractObjectLiteral(src, marker) {
  const start = src.indexOf(marker);
  if (start < 0) throw new Error(`marker not found ${marker}`);
  const braceStart = src.indexOf("{", start);
  let depth = 0;
  let quote = null;
  let esc = false;
  for (let i = braceStart; i < src.length; i += 1) {
    const ch = src[i];
    if (quote) {
      if (esc) esc = false;
      else if (ch === "\\") esc = true;
      else if (ch === quote) quote = null;
      continue;
    }
    if (ch === "\"" || ch === "'" || ch === "`") {
      quote = ch;
      continue;
    }
    if (ch === "{") depth += 1;
    if (ch === "}") {
      depth -= 1;
      if (depth === 0) return { literal: src.slice(braceStart, i + 1), start: braceStart, end: i + 1 };
    }
  }
  throw new Error(`unclosed object ${marker}`);
}

const specs = {
  "688183": ["A-", "P1", "高端PCB二线核心，弹性强但估值已不便宜", "AI服务器/交换机高端PCB需求真实，生益电子的关键在客户认证、良率、AI板占比和毛利率，而不是简单板块映射。", "AI板占比、良率、毛利率、产能利用率、应收和库存"],
  "002384": ["A-", "P1", "PCB+精密制造高弹性，预期透支风险同步升高", "东山精密若AI PCB和精密制造订单兑现，弹性很强；但年内涨幅巨大，必须用现金流和AI收入纯度校验。", "AI PCB收入、现金流、客户结构、库存和应收"],
  "002436": ["B+", "P2", "IC载板/PCB平台，先看载板爬坡和盈利弹性", "兴森科技更像国产封装基板期权，战略方向好，但利润兑现取决于IC载板良率、客户验证和产能利用率。", "IC载板收入、良率、客户认证、折旧和现金流"],
  "300964": ["C+", "P2", "小市值PCB弹性标的，涨幅大于利润证据", "本川智能有高频高速PCB想象空间，但利润体量小、波动大，现阶段更像主题弹性观察。", "高频高速板订单、净利率、现金流、客户认证"],
  "603175": ["B-", "P2", "PCB新股弹性，先验证扭亏和AI客户", "超颖电子在PCB链条有AI升级机会，但最新快照亏损，先看扭亏、毛利率和客户质量。", "扭亏节奏、AI订单、毛利率、产能利用率"],
  "002130": ["B", "P2", "铜互连/材料期权，AI相关性需要订单证实", "沃尔核材的AI逻辑来自高速互连、线缆和材料能力，方向有期权价值，但不是直接算力核心器件。", "高速互连产品、客户认证、AI收入占比、毛利率"],
  "688486": ["B+", "P2", "高速接口芯片小而美，不能按主算力芯片估值", "龙迅股份卡位高速接口/桥接芯片，国产替代和边缘AI设备升级有价值，但体量和AI纯度仍需验证。", "高速接口新品、车载/边缘AI客户、研发效率、毛利率"],
  "301486": ["C+", "P2", "连接器/光通信零部件弹性，亏损压制确定性", "致尚科技有高速互连零部件想象空间，但最新快照亏损，不能因为涨幅强就视作优质AI硬件资产。", "光通信/连接器订单、扭亏、毛利率、现金流"],
  "002792": ["C", "P3", "通信天线/射频旁路标的，AI算力主线相关性偏弱", "通宇通讯更偏通信基础设施和射频链条，和AI算力核心瓶颈关系偏间接，先看盈利修复。", "扭亏、通信订单、卫星/数据中心相关收入"],
  "002796": ["C", "P3", "通信零部件旁路标的，先解决盈利问题", "世嘉科技与AI算力联系偏间接，当前亏损使其不适合作为AI硬件核心标的。", "扭亏、订单、现金流、AI/数据中心收入披露"],
  "688213": ["B+", "P2", "CIS感知入口，受益物理AI但非算力瓶颈", "思特威受益车载、安防、机器视觉和边缘AI感知，但估值应按CIS周期、客户结构和毛利率判断。", "车载CIS收入、机器视觉客户、库存、毛利率"],
  "688110": ["B", "P2", "利基存储设计，周期修复大于AI确定性", "东芯股份有国产存储替代价值，但与AI主线更多是存储配套，必须按价格周期和现金流判断。", "NOR/NAND价格、毛利率、库存、经营现金流"],
  "001309": ["B+", "P1", "存储强周期兑现，禁止把景气高点利润永久化", "德明利盈利弹性强，但核心风险是存储周期下行和库存管理，不能把周期高点线性外推。", "存储价格、库存周转、毛利率、现金流"],
  "300054": ["A-", "P1", "CMP材料平台，国产替代质量较高", "鼎龙股份的硬逻辑在CMP材料平台化和客户认证，AI是晶圆制造/先进封装需求的间接增量。", "CMP材料收入、客户数量、毛利率、研发投入"],
  "688268": ["B+", "P1", "电子特气国产替代核心，涨幅已高度反映预期", "华特气体处在电子特气硬环节，但利润体量和涨幅之间需要纪律校准。", "高端特气收入、大客户认证、毛利率、现金流"],
  "600378": ["B+", "P2", "化工平台里的电子气体资产，半导体纯度需拆分", "昊华科技有电子气体和含氟材料逻辑，但业务多元，不能直接按纯特气龙头估值。", "电子气体收入、半导体客户、化工周期、毛利率"],
  "688146": ["B", "P2", "电子特气强势龙头，但泡沫风险极高", "中船特气的赛道好、壁垒真，但近期涨幅极端，必须作为好赛道高泡沫风险资产处理。", "高端特气订单、产能利用率、净利率、客户认证"],
  "603738": ["B-", "P2", "晶振/频控周期弹性，AI相关性偏间接", "泰晶科技受益频控器件周期和国产替代，但不是AI半导体设备核心瓶颈。", "晶振价格、毛利率、汽车/服务器客户、库存"],
  "688521": ["B", "P2", "半导体IP/Chiplet期权，亏损阶段先看商业化", "芯原股份战略卡位稀缺，受益ASIC和Chiplet趋势，但亏损阶段必须看大客户项目和亏损收敛。", "授权收入、量产业务、大客户项目、亏损收敛"],
  "603893": ["A-", "P1", "边缘AI SoC优质标的，端侧AI放量是核心", "瑞芯微是端侧AI SoC平台公司，逻辑比纯应用概念扎实，但不能按数据中心算力芯片估值。", "AIoT/汽车电子收入、新品迭代、毛利率、库存"],
  "688048": ["B-", "P2", "激光芯片技术期权，涨幅远高于利润证据", "长光华芯有激光芯片国产替代和光电链价值，但利润体量小，短期涨幅过快。", "通信/工业激光芯片订单、客户认证、净利率"],
  "688409": ["A-", "P1", "半导体设备精密零部件，国产替代硬环节", "富创精密受益国产设备扩产和客户认证，设备零部件壁垒来自加工能力、质量体系和客户粘性。", "核心设备客户、订单、毛利率、产能利用率"],
  "688027": ["C", "P3", "量子科技战略性强，但AI半导体主线相关性弱", "国盾量子更偏量子通信/量子科技，和AI算力及半导体设备利润链条较弱，收入体量小且亏损。", "量子订单、收入规模、亏损收敛、项目质量"],
  "301269": ["A-", "P1", "国产EDA核心资产，战略价值高但利润仍需兑现", "华大九天是国产EDA核心标的，战略壁垒高；投资逻辑取决于工具覆盖度、客户粘性和商业化效率。", "EDA授权收入、客户数、续费率、亏损收敛"],
  "688173": ["C+", "P3", "模拟/电源管理芯片，AI相关性偏弱且盈利待修复", "希荻微有模拟和PMIC国产替代价值，但AI直接拉动有限，当前先看盈利质量修复。", "PMIC收入、汽车/工业客户、毛利率、亏损收敛"],
  "300139": ["C", "P3", "芯片+海外资源混合资产，AI半导体纯度不足", "晓程科技业务结构较混合，和AI半导体设备主线的直接关系不强，更适合作为机会成本观察。", "芯片业务收入、海外业务利润、现金流"],
  "002008": ["B+", "P2", "激光设备平台，半导体/PCB设备弹性与传统业务并存", "大族激光受益PCB、半导体和消费电子设备需求，AI间接拉动来自硬件扩产，但传统业务占比仍高。", "半导体/PCB设备订单、毛利率、现金流、分业务收入"],
  MRVL: ["A-", "P1", "海外AI ASIC/高速互连核心公司，补齐美股数据源", "Marvell处在AI定制ASIC、数据中心高速互连和存储控制链条，是海外AI半导体关键标的。", "AI定制芯片收入、数据中心收入、毛利率、云厂商客户"],
};

const rowsByCode = new Map(matrix.rows.map((row) => [String(row.code).toUpperCase(), row]));
const targetCodes = Object.keys(specs);

function q(value) {
  return JSON.stringify(String(value ?? ""));
}

function arr(items) {
  return `[${items.map(q).join(", ")}]`;
}

function hot(row) {
  const trend = Number(String(row.trend60 || "").replace("%", "").replace("+", ""));
  return Number.isFinite(trend) && trend >= 60;
}

function loss(row) {
  return (row.facts || []).some((item) => /净利约-/.test(item));
}

function profileFacts(row) {
  const facts = [];
  if (row.profileReady) {
    facts.push(`公司画像：董事长${row.chairman || "--"}，总经理${row.president || "--"}，员工约${row.employees || "--"}人。`);
  }
  if (row.businessSegments?.[0]) {
    const segment = row.businessSegments[0];
    facts.push(`主业构成：${segment.name}收入约${segment.revenueYi ?? "--"}亿，占比${segment.revenueRatio ?? "--"}%，毛利率${segment.grossMargin ?? "--"}%。`);
  }
  return facts;
}

function cleanRowRisks(row) {
  return (row.risks || []).filter((risk) => !String(risk).includes("V0")).slice(0, 1);
}

function buildReportEntry(code) {
  const row = rowsByCode.get(code);
  const [rating, priority, title, thesis, watch] = specs[code];
  const finance = [
    ["市值 / PE / PB", `${row.marketCap || "--"} / ${row.pe || "--"} / ${row.pb || "--"}`],
    ["60日 / 年初至今", `${row.trend60 || "--"} / ${row.ytd || "--"}`],
    ["数据日期", "2026-06-04矩阵快照；2026-06-15复盘用于趋势校准"],
    ["数据完整度", `${row.quoteReady ? "行情OK" : "缺行情"} / ${row.financeReady ? "财务OK" : "缺财务"} / ${row.profileReady ? "画像OK" : "缺画像"}`],
  ];
  const facts = [
    `行业归类：${row.industryLabel}；层级：${row.layer}。`,
    `行情快照：${row.marketCap || "--"}，PE ${row.pe || "--"}，PB ${row.pb || "--"}，60日${row.trend60 || "--"}，YTD${row.ytd || "--"}。`,
    ...(row.facts || []).filter((item) => !/行业归类|行情快照/.test(item)).slice(0, 3),
    ...profileFacts(row).slice(0, 2),
  ];
  const inferences = [
    thesis,
    row.industry === "ai-compute"
      ? "判断核心不是“属于AI链”，而是它是否解决算力集群中的真实硬瓶颈，并能把订单转成毛利率和现金流。"
      : "判断核心不是“国产替代故事”，而是认证壁垒、客户粘性、产品结构和周期位置能否支撑利润。",
    hot(row) ? "短期趋势偏热，研究动作必须从挖掘切换到验证和风控。" : "当前位置仍需要用财报、订单和同行比较决定是否提高优先级。",
    loss(row) ? "最新财务快照仍有亏损，先验证扭亏和经营现金流。" : "已有利润基础，但仍要观察利润质量和现金流是否同步。",
  ];
  const risks = [
    hot(row) ? "短期涨幅偏高，必须纳入AI泡沫观察和仓位纪律。" : "若订单和利润兑现低于预期，估值会回到普通制造/周期资产框架。",
    loss(row) ? "最新财务快照仍有亏损，估值支撑弱。" : "毛利率、库存、应收或现金流一旦背离，会削弱深挖结论。",
    ...cleanRowRisks(row),
  ];
  const strategy = [
    `观察指标：${watch}。`,
    `动作：${priority === "P1" ? "重点跟踪，等回调或财报确认，不追高。" : priority === "P2" ? "纳入深挖池，但以验证和风控为主。" : "保留在观察池，作为机会成本比较对象。"}`,
    "止错：收入纯度不足、利润和现金流背离、库存/应收恶化，或核心客户订单无法验证。",
  ];

  return `  ${q(code)}: {\n` +
    `    report: ${q(row.industry === "ai-compute" ? "AI算力核心深挖V1" : "半导体芯片设备深挖V1")},\n` +
    `    title: ${q(title)},\n` +
    `    action: ${q(`已深挖V1：${strategy[1].replace("动作：", "")}`)},\n` +
    `    thesis: ${q(thesis)},\n` +
    `    finance: [\n${finance.map(([label, value]) => `      [${q(label)}, ${q(value)}],`).join("\n")}\n    ],\n` +
    `    facts: ${arr(facts)},\n` +
    `    inferences: ${arr(inferences)},\n` +
    `    risks: ${arr([...new Set(risks)])},\n` +
    `    strategy: ${arr(strategy)},\n` +
    `  },`;
}

function buildProfileEntry(code) {
  const [rating, priority, title, thesis] = specs[code];
  const key = /^[A-Z]/.test(code) ? code : q(code);
  return `  ${key}: [${q(rating)}, ${q(`深挖V1：${title}`)}, ${q(priority)}, ${q("已深挖V1")}, ${q(thesis)}],`;
}

function table(rows) {
  const lines = [
    "| 股票 | 代码 | 评级 | 优先级 | 层级 | 当前动作 | 主要风险 |",
    "|---|---|---|---|---|---|---|",
  ];
  rows.forEach((row) => {
    lines.push(`| ${row.name} | ${row.sourceCode || row.code} | ${row.rating} | ${row.priority} | ${row.layer} | ${row.action.replaceAll("|", "/")} | ${row.risks.slice(0, 2).join("；").replaceAll("|", "/")} |`);
  });
  return lines.join("\n");
}

const existingReports = vm.runInNewContext(`(${extractObjectLiteral(js, "const deepDiveReports").literal})`);
const existingProfiles = vm.runInNewContext(`(${extractObjectLiteral(js, "const researchProfiles").literal})`);

let nextJs = js;
let insertedReports = 0;
let insertedProfiles = 0;

if (!nextJs.includes("AI_COMPUTE_SEMI_V1_UPGRADE_20260616")) {
  const missingReportCodes = targetCodes.filter((code) => !existingReports[code]);
  const reportObject = extractObjectLiteral(nextJs, "const deepDiveReports");
  const reportBlock = `\n  // AI_COMPUTE_SEMI_V1_UPGRADE_20260616\n${missingReportCodes.map(buildReportEntry).join("\n")}\n`;
  nextJs = nextJs.slice(0, reportObject.end - 1) + reportBlock + nextJs.slice(reportObject.end - 1);
  insertedReports = missingReportCodes.length;

  const missingProfileCodes = targetCodes.filter((code) => !existingProfiles[code]);
  const profileObject = extractObjectLiteral(nextJs, "const researchProfiles");
  const profileBlock = `\n  // AI_COMPUTE_SEMI_V1_PROFILE_UPGRADE_20260616\n${missingProfileCodes.map(buildProfileEntry).join("\n")}\n`;
  nextJs = nextJs.slice(0, profileObject.end - 1) + profileBlock + nextJs.slice(profileObject.end - 1);
  insertedProfiles = missingProfileCodes.length;

  fs.writeFileSync(jsPath, nextJs, "utf8");
}

let upgraded = 0;
matrix.rows.forEach((row) => {
  const code = String(row.code).toUpperCase();
  if (!specs[code]) return;
  const [rating, priority, title, thesis, watch] = specs[code];
  row.rating = rating;
  row.priority = priority;
  row.stage = `深挖V1：${title}`;
  row.depth = "重点深挖V1";
  row.action = `已深挖V1：${priority === "P1" ? "重点跟踪，等回调或财报确认，不追高" : priority === "P2" ? "纳入深挖池，以验证和风控为主" : "观察池跟踪，作为机会成本比较对象"}`;
  row.thesis = thesis;
  row.inferences = [
    thesis,
    row.industry === "ai-compute"
      ? "已从底稿升级为V1：重点看订单、毛利率、现金流和AI收入纯度。"
      : "已从底稿升级为V1：重点看认证壁垒、客户粘性、周期位置和利润质量。",
    `观察指标：${watch}。`,
  ];
  row.risks = [
    hot(row) ? "短期涨幅偏高，必须纳入AI泡沫观察和仓位纪律。" : "若订单和利润兑现低于预期，估值会回到普通制造/周期资产框架。",
    loss(row) ? "最新财务快照仍有亏损，估值支撑弱。" : "毛利率、库存、应收或现金流一旦背离，会削弱深挖结论。",
    ...cleanRowRisks(row),
  ];
  row.strategy = [
    `观察指标：${watch}。`,
    "动作：以验证和风控为主，不能把进入AI链等同于可重仓。",
    "止错：收入纯度不足、利润和现金流背离、库存/应收恶化，或核心客户订单无法验证。",
  ];
  upgraded += 1;
});
matrix.v1Count = matrix.rows.filter((row) => row.depth === "重点深挖V1").length;
matrix.generatedAt = new Date().toISOString();
fs.writeFileSync(matrixPath, JSON.stringify(matrix, null, 2), "utf8");

const targetRows = matrix.rows.filter((row) => targetCodes.includes(String(row.code).toUpperCase()));
const aiRows = targetRows.filter((row) => row.industry === "ai-compute");
const semiRows = targetRows.filter((row) => row.industry === "semi");
const reportMd = `# AI算力核心 & 半导体芯片设备 V1深挖升级

日期：2026-06-16

覆盖范围：AI算力核心 15 只、半导体芯片设备 26 只。

本次动作：把两个板块中仍处于“深挖底稿/待研”的 28 只补入前端 V1 深挖库；原有 13 只 V1 保留。升级为 V1 不等于上调买入建议，而是把每只股票的产业链位置、证据、风险和止错条件写清楚。

## 总结

- AI算力核心不再有“待研究”状态：光模块、AI PCB、服务器、铜互连/高速接口/通信旁路标的全部给出 V1 结论。
- 半导体芯片设备不再有“待研究”状态：AI芯片、存储、设备、材料、特气、EDA/IP、边缘AI SoC、海外 MRVL 全部纳入 V1。
- 华特气体、中船特气、东山精密、德明利、长光华芯等高涨幅标的，AI泡沫观察必须亮灯。
- 亏损或AI纯度偏弱的标的虽然已深挖，但会被降到观察池或机会成本比较池。

## AI算力核心

${table(aiRows)}

## 半导体芯片设备

${table(semiRows)}

## 方法说明

- 数据基础：前端全覆盖矩阵、公司画像、行情/财务快照，以及 2026-06-15 股价复盘结论。
- 判断框架：事实、推断、假设、风险分开；不把上涨等同于好公司，不把进入AI链等同于可重仓。
- 后续复盘：每日重点池继续跟踪价格、订单、毛利率、现金流、库存/应收和AI泡沫信号。
`;
fs.writeFileSync(reportPath, reportMd, "utf8");

const manifest = JSON.parse(fs.readFileSync(manifestPath, "utf8"));
manifest.reports = (manifest.reports || []).filter((report) => report.slug !== "10-ai-compute-semi-v1-upgrade-2026-06-16");
const stat = fs.statSync(reportPath);
manifest.reports.push({
  slug: "10-ai-compute-semi-v1-upgrade-2026-06-16",
  title: "AI算力核心 & 半导体芯片设备 V1深挖升级",
  fileName: "10-ai-compute-semi-v1-upgrade-2026-06-16.md",
  type: "markdown",
  category: "板块深挖升级",
  tags: ["AI算力核心", "半导体芯片设备", "V1深挖", "AI泡沫观察"],
  summary: "覆盖AI算力核心15只、半导体芯片设备26只，将仍处于待研/底稿状态的标的升级为V1深挖，并保留风险分层。",
  updatedAt: new Date().toISOString(),
  sizeBytes: stat.size,
  sourcePath: reportPath.replaceAll("/", "\\"),
  assetPath: "/assets/reports/10-ai-compute-semi-v1-upgrade-2026-06-16.md",
});
manifest.total = manifest.reports.length;
manifest.generatedAt = new Date().toISOString();
fs.writeFileSync(manifestPath, JSON.stringify(manifest, null, 2), "utf8");

console.log(JSON.stringify({ upgraded, insertedReports, insertedProfiles, matrixV1Count: matrix.v1Count, reportPath }, null, 2));
