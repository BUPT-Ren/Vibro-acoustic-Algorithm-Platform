"use strict";

const fs = require("fs");
const path = require("path");

const PLAYWRIGHT_MODULE = process.env.PLAYWRIGHT_MODULE ||
  "C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1203-760-0_26.1203.760.0_x64__3k8sg7r9htsxt/dependencies/node/node_modules/playwright";
const EDGE_EXECUTABLE = process.env.EDGE_PATH ||
  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const { chromium } = require(PLAYWRIGHT_MODULE);

const MODE = (process.argv[2] || "straight").toLowerCase();
const CONFIGS = {
  straight: {
    label: "蚌埠直管",
    output: "蚌埠直管_PSD对比",
    cases: [
      {
        name: "直管5M",
        normal: "蚌埠测试数据/安徽蚌埠直管/加压3000PA  不泄露/直管 5M",
        leak: "蚌埠测试数据/安徽蚌埠直管/加压 泄漏/5m 漏气",
      },
      {
        name: "回一个弯",
        normal: "蚌埠测试数据/安徽蚌埠直管/加压3000PA  不泄露/回一个弯",
        leak: "蚌埠测试数据/安徽蚌埠直管/加压 泄漏/回一个弯漏气",
      },
      {
        name: "回两个弯",
        normal: "蚌埠测试数据/安徽蚌埠直管/加压3000PA  不泄露/回两个弯",
        leak: "蚌埠测试数据/安徽蚌埠直管/加压 泄漏/回两个弯漏气",
      },
    ],
  },
  bent: {
    label: "蚌埠弯管",
    output: "蚌埠弯管_PSD对比",
    cases: ["第一个回弯", "第二个回弯", "第三个回弯", "第四个回弯"].map(
      (name) => ({
        name,
        normal: `蚌埠测试数据/安徽蚌埠弯管/${name}/不泄露`,
        leak: `蚌埠测试数据/安徽蚌埠弯管/${name}/泄漏`,
      }),
    ),
  },
};
const CONFIG = CONFIGS[MODE];
if (!CONFIG) {
  throw new Error("未知模式：" + MODE + "，可选 straight 或 bent");
}
const OUTPUT_DIR = path.resolve(__dirname, "../../results", CONFIG.output);
const CASES = CONFIG.cases;
fs.mkdirSync(OUTPUT_DIR, { recursive: true });

async function setSelect(page, selector, value) {
  await page.evaluate(({ selector, value }) => {
    const element = document.querySelector(selector);
    if (!element) throw new Error("未找到控件 " + selector);
    element.value = value;
    element.dispatchEvent(new Event("change", { bubbles: true }));
  }, { selector, value });
}

async function setInput(page, selector, value) {
  await page.evaluate(({ selector, value }) => {
    const element = document.querySelector(selector);
    if (!element) throw new Error("未找到控件 " + selector);
    element.value = value;
    element.dispatchEvent(new Event("input", { bubbles: true }));
  }, { selector, value });
}

async function addFilesBySearch(page, searchText, label) {
  await setInput(page, "#batchSearch", searchText);
  await page.waitForTimeout(250);
  const rows = page.locator("#batchDataset .batch-picker-row");
  const count = await rows.count();
  if (!count) throw new Error("未找到数据：" + searchText);
  await page.evaluate(() => document.querySelector("#batchSelectAllBtn").click());
  await setSelect(page, "#batchAddLabel", label);
  await page.evaluate(() => document.querySelector("#batchAddBtn").click());
  await page.waitForTimeout(150);
  return count;
}

async function runCase(browser, item) {
  const context = await browser.newContext({
    viewport: { width: 1600, height: 1200 },
  });
  const page = await context.newPage();
  page.setDefaultTimeout(120000);
  await page.goto("http://127.0.0.1:8000", { waitUntil: "networkidle" });
  await page.evaluate(() => document.querySelector('[data-tab="dataset"]').click());
  await page.evaluate(() => {
    let guard = 0;
    while (document.querySelector("#batchFiles .bf-remove") && guard < 100) {
      document.querySelector("#batchFiles .bf-remove").click();
      guard += 1;
    }
  });

  const normalCount = await addFilesBySearch(page, item.normal, "不泄露");
  const leakCount = await addFilesBySearch(page, item.leak, "泄漏");
  const total = await page.locator("#batchFiles .batch-file").count();
  if (total !== normalCount + leakCount) {
    throw new Error(`${item.name} 添加文件数量不一致: ${total}`);
  }

  await setSelect(page, "#batchPsdMethod", "welch");
  await setSelect(page, "#batchPsdSegment", "0.25");
  await setSelect(page, "#batchPsdAggregate", "mean");
  await setSelect(page, "#batchPsdWindow", "hann");
  await setSelect(page, "#batchPsdNperseg", "16384");
  await setSelect(page, "#batchBurstStrategy", "none");
  await setInput(page, "#batchMaxRows", "");
  await setInput(page, "#batchDecimateFs", "256000");

  const responsePromise = page.waitForResponse(
    (response) => response.url().endsWith("/api/batch/jobs") &&
      response.request().method() === "POST",
    { timeout: 0 },
  );
  await page.evaluate(() => document.querySelector("#batchRunBtn").click());
  console.log(`[${item.name}] 已提交：不泄露 ${normalCount}，泄漏 ${leakCount}`);

  const heartbeat = setInterval(async () => {
    try {
      console.log(`[${item.name}] ` +
        `${await page.locator("#batchRuntimeValue").innerText()} ` +
        `${await page.locator("#batchStatus").innerText()}`);
    } catch (_) {
      // 页面关闭时忽略心脏跳错误。
    }
  }, 30000);

  try {
    const response = await responsePromise;
    const started = await response.json();
    if (!started.ok || !started.job_id) {
      throw new Error(started.error || "后台批量任务创建失败");
    }
    await page.waitForFunction(
      () => !document.querySelector("#batchRunBtn").disabled,
      null,
      { timeout: 0 },
    );
    await page.waitForTimeout(400);
    const payload = await page.evaluate(async (jobId) => {
      const result = await fetch("/api/batch/jobs/" + jobId + "/result");
      return result.json();
    }, started.job_id);
    if (!payload.ok) throw new Error(payload.error || "前端批量任务失败");
    clearInterval(heartbeat);

    await page.locator("#batchCard").scrollIntoViewIfNeeded();
    await page.waitForTimeout(300);
    await page.evaluate(() => window.dispatchEvent(new Event("resize")));
    await page.waitForTimeout(300);

    const psdCard = page.locator("#batchCharts .batch-chart-card")
      .filter({ hasText: "Welch PSD" }).first();
    await psdCard.locator("canvas").first().evaluate((canvas, title) => {
      if (canvas._chart) {
        canvas._chart.title = title;
        renderLineChart(canvas);
      }
    }, `② ${CONFIG.label} ${item.name} · 不泄露 vs 泄漏 · Welch PSD`);
    await page.waitForTimeout(200);

    const imageUrl = await psdCard.locator("canvas").first()
      .evaluate((canvas) => canvas.toDataURL("image/png"));
    fs.writeFileSync(
      path.join(OUTPUT_DIR, `${item.name}_PSD_前端.png`),
      Buffer.from(imageUrl.split(",")[1], "base64"),
    );
    await page.screenshot({
      path: path.join(OUTPUT_DIR, `${item.name}_页面.png`),
    });
    fs.writeFileSync(
      path.join(OUTPUT_DIR, `${item.name}_response.json`),
      JSON.stringify(payload, null, 2),
      "utf8",
    );
    const csvText = await page.locator("#batchTable table").evaluate((table) =>
      Array.from(table.querySelectorAll("tr")).map((row) =>
        Array.from(row.querySelectorAll("th,td")).map((cell) =>
          '"' + cell.innerText.replaceAll('"', '""') + '"'
        ).join(",")
      ).join(String.fromCharCode(13, 10))
    );
    fs.writeFileSync(
      path.join(OUTPUT_DIR, `${item.name}_逐文件指标.csv`),
      "\uFEFF" + csvText,
      "utf8",
    );
    return {
      name: item.name,
      normalCount,
      leakCount,
      rows: payload.rows.length,
      runtime: await page.locator("#batchRuntimeValue").innerText(),
      status: await page.locator("#batchStatus").innerText(),
      summary: payload.summary,
    };
  } finally {
    clearInterval(heartbeat);
    await context.close();
  }
}

async function main() {
  const browser = await chromium.launch({
    executablePath: EDGE_EXECUTABLE,
    headless: true,
  });
  try {
    const results = [];
    for (const item of CASES) {
      results.push(await runCase(browser, item));
    }
    console.log(JSON.stringify(results, null, 2));
  } finally {
    await browser.close();
  }
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
