"use strict";

const PLAYWRIGHT_MODULE = process.env.PLAYWRIGHT_MODULE ||
  "C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1203-760-0_26.1203.760.0_x64__3k8sg7r9htsxt/dependencies/node/node_modules/playwright";
const EDGE_EXECUTABLE = process.env.EDGE_PATH ||
  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const { chromium } = require(PLAYWRIGHT_MODULE);

async function main() {
  const browser = await chromium.launch({
    executablePath: EDGE_EXECUTABLE,
    headless: true,
  });
  const context = await browser.newContext();
  const page = await context.newPage();
  const errors = [];
  page.on("pageerror", (error) => errors.push(String(error)));
  try {
    await page.goto("http://127.0.0.1:8000", { waitUntil: "networkidle" });
    const created = await page.evaluate(async () => {
      const response = await fetch("/api/param-presets", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          algorithm_id: "basic_dsp.welch_psd",
          name: "数据库界面临时验证",
          params: { nperseg: 16384 },
        }),
      });
      return response.json();
    });
    if (!created.ok) throw new Error("临时参数方案创建失败");
    const createdRun = await page.evaluate(async () => {
      const response = await fetch("/api/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          function: "fft.power_spectrum",
          signal: { type: "synthetic", preset: "sine50" },
          params: {},
        }),
      });
      return response.json();
    });
    if (!createdRun.ok || !createdRun.run_id) {
      throw new Error("临时运行记录创建失败");
    }

    await page.reload({ waitUntil: "networkidle" });
    await page.evaluate(() => selectAlgo("basic_dsp.welch_psd"));
    const presetNames = await page.locator("#presetSelectAlgo option")
      .allInnerTexts();
    const historyText = await page.locator("#historyList").innerText();
    if (!presetNames.includes("数据库界面临时验证")) {
      throw new Error("前端没有从数据库读取到参数方案");
    }
    if (!historyText.includes("功率谱") && !historyText.includes("耗时")) {
      throw new Error("前端没有从数据库读取到运行历史");
    }
    const deleted = await page.evaluate(async (presetId) => {
      const response = await fetch("/api/param-presets/" + presetId, {
        method: "DELETE",
      });
      return response.json();
    }, created.preset.id);
    if (!deleted.ok) throw new Error("临时参数方案删除失败");
    const deletedRun = await page.evaluate(async (runId) => {
      const response = await fetch("/api/runs/" + runId, { method: "DELETE" });
      return response.json();
    }, createdRun.run_id);
    if (!deletedRun.ok) throw new Error("临时运行记录删除失败");
    if (errors.length) throw new Error("页面错误：" + errors.join("; "));
    console.log(JSON.stringify({
      connected: await page.locator("#connStatus").innerText(),
      presetFromDatabase: true,
      historyFromDatabase: true,
      pageErrors: errors.length,
    }, null, 2));
  } finally {
    await browser.close();
  }
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
