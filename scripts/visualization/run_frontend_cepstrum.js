"use strict";

const fs = require("fs");
const path = require("path");

const PLAYWRIGHT_MODULE = process.env.PLAYWRIGHT_MODULE ||
  "C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1203-760-0_26.1203.760.0_x64__3k8sg7r9htsxt/dependencies/node/node_modules/playwright";
const EDGE_EXECUTABLE = process.env.EDGE_PATH ||
  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const { chromium } = require(PLAYWRIGHT_MODULE);

const category = process.argv[2];
const prefix = process.argv[3];
const expectedGood = Number(process.argv[4]);
const expectedLeak = Number(process.argv[5]);

if (!category || !prefix || !Number.isFinite(expectedGood) || !Number.isFinite(expectedLeak)) {
  throw new Error("用法: node run_frontend_cepstrum.js <分类名> <文件名前缀> <正常数> <泄漏数>");
}

const OUTPUT_DIR = path.resolve(
  __dirname,
  "../../results/前端_倒谱对比",
);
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

async function main() {
  const browser = await chromium.launch({
    executablePath: EDGE_EXECUTABLE,
    headless: true,
  });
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

  await setSelect(page, "#batchSource", "liaocheng-east-valve");
  const groups = [
    ["正常", category + "/好阀门", expectedGood],
    ["泄漏", category + "/坏阀门", expectedLeak],
  ];
  for (const [status, token, expected] of groups) {
    await setInput(page, "#batchSearch", token);
    await page.waitForTimeout(250);
    const count = await page.locator("#batchDataset .batch-picker-row").count();
    if (count !== expected) {
      throw new Error(`${category} ${status} 应为 ${expected} 个文件，实际 ${count} 个`);
    }
    await page.evaluate(() => document.querySelector("#batchSelectAllBtn").click());
    await setSelect(page, "#batchAddLabel", status);
    await page.evaluate(() => document.querySelector("#batchAddBtn").click());
    await page.waitForTimeout(150);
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
  console.log(`[${prefix}] 已提交 ${expectedGood + expectedLeak} 个文件`);

  const heartbeat = setInterval(async () => {
    try {
      const runtime = await page.locator("#batchRuntimeValue").innerText();
      const status = await page.locator("#batchStatus").innerText();
      console.log(`[${prefix}] ${runtime} ${status}`);
    } catch (_) {
      // 页面切换或关闭时忽略心跳错误。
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
    await page.waitForTimeout(350);
    const payload = await page.evaluate(async (jobId) => {
      const result = await fetch("/api/batch/jobs/" + jobId + "/result");
      return result.json();
    }, started.job_id);
    if (!payload.ok) {
      throw new Error(payload.error || "前端批量任务失败");
    }
    clearInterval(heartbeat);

    for (const [label, suffix] of [
      ["实倒谱", "实倒谱"],
      ["包络倒谱", "包络倒谱"],
    ]) {
      const card = page.locator("#batchCharts .batch-chart-card")
        .filter({ hasText: label }).first();
      const dataUrl = await card.locator("canvas").first()
        .evaluate((canvas) => canvas.toDataURL("image/png"));
      fs.writeFileSync(
        path.join(OUTPUT_DIR, `${prefix}_${suffix}_前端.png`),
        Buffer.from(dataUrl.split(",")[1], "base64"),
      );
    }

    const chart = page.locator("#batchCharts .batch-chart-card")
      .filter({ hasText: "包络倒谱" }).first();
    await chart.locator("h3").scrollIntoViewIfNeeded();
    await page.screenshot({
      path: path.join(OUTPUT_DIR, `${prefix}_页面.png`),
    });
    fs.writeFileSync(
      path.join(OUTPUT_DIR, `${prefix}_response.json`),
      JSON.stringify(payload, null, 2),
      "utf8",
    );
    console.log(JSON.stringify({
      category,
      rows: payload.rows.length,
      runtime: await page.locator("#batchRuntimeValue").innerText(),
      status: await page.locator("#batchStatus").innerText(),
    }, null, 2));
  } finally {
    clearInterval(heartbeat);
    await browser.close();
  }
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
