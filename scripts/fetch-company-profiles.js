const fs = require("fs");
const path = require("path");

const root = path.resolve(__dirname, "..");
const matrix = JSON.parse(fs.readFileSync(path.join(root, "ui", "full-coverage-matrix.json"), "utf8"));

function marketCode(row) {
  const source = String(row.sourceCode || row.code || "").toUpperCase();
  if (/^(SH|SZ|BJ)\d{6}$/.test(source)) return source;
  if (!/^\d{6}$/.test(row.code)) return null;
  if (row.code.startsWith("6")) return `SH${row.code}`;
  if (row.code.startsWith("0") || row.code.startsWith("3")) return `SZ${row.code}`;
  if (row.code.startsWith("4") || row.code.startsWith("8")) return `BJ${row.code}`;
  return null;
}

async function fetchJson(url) {
  for (let attempt = 0; attempt < 3; attempt += 1) {
    try {
      const response = await fetch(url, {
        headers: {
          "User-Agent": "Mozilla/5.0",
          Referer: "https://emweb.securities.eastmoney.com/",
        },
      });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      return await response.json();
    } catch (error) {
      if (attempt === 2) throw error;
      await new Promise((resolve) => setTimeout(resolve, 350 + attempt * 450));
    }
  }
  return null;
}

function topBusinessItems(items) {
  const scoped = (items || []).filter((item) => item.MAINOP_TYPE === "1" || item.MAINOP_TYPE === 1);
  const latestDate = scoped
    .map((item) => String(item.REPORT_DATE || ""))
    .sort()
    .at(-1);
  return scoped
    .filter((item) => String(item.REPORT_DATE || "") === latestDate)
    .sort((a, b) => Number(b.MAIN_BUSINESS_INCOME || 0) - Number(a.MAIN_BUSINESS_INCOME || 0))
    .slice(0, 3)
    .map((item) => ({
      name: item.ITEM_NAME,
      revenueYi: Number.isFinite(Number(item.MAIN_BUSINESS_INCOME)) ? +(Number(item.MAIN_BUSINESS_INCOME) / 1e8).toFixed(2) : null,
      revenueRatio: Number.isFinite(Number(item.MBI_RATIO)) ? +(Number(item.MBI_RATIO) * 100).toFixed(2) : null,
      grossMargin: Number.isFinite(Number(item.GROSS_RPOFIT_RATIO)) ? +(Number(item.GROSS_RPOFIT_RATIO) * 100).toFixed(2) : null,
    }));
}

async function fetchProfile(row) {
  const code = marketCode(row);
  if (!code) {
    return {
      code: row.code,
      sourceCode: row.sourceCode,
      name: row.name,
      profileReady: false,
      reason: "非A股或接口不支持",
    };
  }

  const [survey, business] = await Promise.all([
    fetchJson(`https://emweb.securities.eastmoney.com/PC_HSF10/CompanySurvey/PageAjax?code=${code}`),
    fetchJson(`https://emweb.securities.eastmoney.com/PC_HSF10/BusinessAnalysis/PageAjax?code=${code}`),
  ]);

  const base = survey?.jbzl?.[0] || {};
  const scope = business?.zyfw?.[0] || {};
  const segments = topBusinessItems(business?.zygcfx);

  return {
    code: row.code,
    sourceCode: row.sourceCode,
    eastmoneyCode: code,
    name: row.name,
    profileReady: Boolean(base.ORG_NAME || base.CHAIRMAN || scope.BUSINESS_SCOPE || segments.length),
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
    businessSegments: segments,
  };
}

async function main() {
  const rows = matrix.rows;
  const profiles = {};
  const failures = [];
  const concurrency = 6;
  let index = 0;

  async function worker() {
    while (index < rows.length) {
      const row = rows[index];
      index += 1;
      try {
        const profile = await fetchProfile(row);
        profiles[row.code] = profile;
      } catch (error) {
        failures.push({ code: row.code, sourceCode: row.sourceCode, name: row.name, error: error.message });
        profiles[row.code] = {
          code: row.code,
          sourceCode: row.sourceCode,
          name: row.name,
          profileReady: false,
          reason: error.message,
        };
      }
    }
  }

  await Promise.all(Array.from({ length: concurrency }, worker));

  const result = {
    generatedAt: new Date().toISOString(),
    dataDate: "2026-06-04",
    total: rows.length,
    profileReadyCount: Object.values(profiles).filter((item) => item.profileReady).length,
    failures,
    profiles,
  };

  fs.writeFileSync(path.join(root, "ui", "company-profiles.json"), JSON.stringify(result, null, 2), "utf8");
  console.log(
    JSON.stringify(
      {
        total: result.total,
        profileReadyCount: result.profileReadyCount,
        failures: result.failures.length,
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
