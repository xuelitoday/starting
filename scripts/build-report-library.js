const fs = require("fs");
const path = require("path");

const root = path.resolve(__dirname, "..");
const uiRoot = path.join(root, "ui");
const reportsDir = path.join(uiRoot, "reports");
const manifestPath = path.join(uiRoot, "reports-manifest.json");
const allowedExts = new Set([".md", ".pdf"]);
const excludedNames = new Set(["README.md"]);

function isReportFile(fileName) {
  if (excludedNames.has(fileName)) return false;
  if (fileName.startsWith("recovered_")) return false;
  return allowedExts.has(path.extname(fileName).toLowerCase());
}

function slugFor(fileName, index) {
  const base = path
    .basename(fileName, path.extname(fileName))
    .normalize("NFKD")
    .replace(/[^\w]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .toLowerCase();
  return `${String(index + 1).padStart(2, "0")}-${base || "report"}`;
}

function titleFromMarkdown(filePath, fallback) {
  const content = fs.readFileSync(filePath, "utf8");
  const title = content.split(/\r?\n/).find((line) => /^#\s+/.test(line.trim()));
  return title ? title.replace(/^#\s+/, "").trim() : fallback;
}

function summaryFromMarkdown(filePath) {
  const content = fs.readFileSync(filePath, "utf8");
  const line = content
    .split(/\r?\n/)
    .map((item) => item.trim())
    .find((item) => item && !item.startsWith("#") && !item.startsWith("|") && !/^[-:|\s]+$/.test(item));
  if (!line) return "等待补充摘要。";
  return line.replace(/\s+/g, " ").slice(0, 140);
}

function categoryFor(fileName) {
  if (/电力|电源|数据中心/.test(fileName)) return "专题复盘";
  if (/全覆盖|矩阵/.test(fileName)) return "全覆盖";
  if (/P0/i.test(fileName)) return "P0深挖";
  if (/P1/i.test(fileName)) return "P1深挖";
  if (/全景|landscape|Serenity/i.test(fileName)) return "投资全景";
  if (/台账/.test(fileName)) return "研究台账";
  if (/分类|启动/.test(fileName)) return "自选池";
  if (/annual|年报|pdf/i.test(fileName)) return "公司资料";
  return "研究报告";
}

function tagsFor(fileName, content) {
  const text = `${fileName}\n${content || ""}`;
  const tags = [];
  [
    ["AI算力", /算力|GPU|ASIC|AI服务器|服务器/i],
    ["半导体", /半导体|先进封装|HBM|Chiplet|硅光|CPO/i],
    ["数据中心", /数据中心|AIDC|IDC|HVDC|UPS|SST|液冷/i],
    ["机器人", /机器人|传感|执行器|丝杠/i],
    ["价值投资", /价值投资|护城河|现金流|ROE|安全边际/i],
    ["趋势", /趋势|主升|回调|热度|资金/i],
    ["全覆盖", /全覆盖|201|206/],
  ].forEach(([tag, pattern]) => {
    if (pattern.test(text)) tags.push(tag);
  });
  return tags.slice(0, 5);
}

fs.mkdirSync(reportsDir, { recursive: true });
fs.readdirSync(reportsDir).forEach((fileName) => {
  const fullPath = path.join(reportsDir, fileName);
  if (fullPath.startsWith(reportsDir) && fs.statSync(fullPath).isFile()) {
    fs.unlinkSync(fullPath);
  }
});

const files = fs
  .readdirSync(root)
  .filter(isReportFile)
  .map((fileName) => {
    const fullPath = path.join(root, fileName);
    return { fileName, fullPath, stat: fs.statSync(fullPath) };
  })
  .sort((a, b) => b.stat.mtimeMs - a.stat.mtimeMs || a.fileName.localeCompare(b.fileName, "zh-CN"));

const reports = files.map((file, index) => {
  const ext = path.extname(file.fileName).toLowerCase();
  const slug = slugFor(file.fileName, index);
  const outputName = `${slug}${ext}`;
  const outputPath = path.join(reportsDir, outputName);
  fs.copyFileSync(file.fullPath, outputPath);

  const isMarkdown = ext === ".md" || ext === ".txt";
  const content = isMarkdown ? fs.readFileSync(file.fullPath, "utf8") : "";
  const fallbackTitle = path.basename(file.fileName, ext).replace(/_/g, " ");

  return {
    slug,
    title: isMarkdown ? titleFromMarkdown(file.fullPath, fallbackTitle) : fallbackTitle,
    fileName: file.fileName,
    type: ext === ".pdf" ? "pdf" : "markdown",
    category: categoryFor(file.fileName),
    tags: tagsFor(file.fileName, content),
    summary: isMarkdown ? summaryFromMarkdown(file.fullPath) : "PDF资料，可在报告库内打开预览。",
    updatedAt: file.stat.mtime.toISOString(),
    sizeBytes: file.stat.size,
    sourcePath: file.fullPath,
    assetPath: `/assets/reports/${outputName}`,
  };
});

const manifest = {
  generatedAt: new Date().toISOString(),
  total: reports.length,
  reports,
};

fs.writeFileSync(manifestPath, JSON.stringify(manifest, null, 2), "utf8");
console.log(`Built report library: ${reports.length} reports`);
