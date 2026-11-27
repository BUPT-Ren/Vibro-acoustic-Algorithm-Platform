/* global fetch, location, document, window */
"use strict";

const $ = (sel) => document.querySelector(sel);
const API = "";

const state = {
  groups: [],
  algorithms: [],
  briefs: {},
  presets: [],
  datasets: [],
  currentAlgo: null,
  currentSignal: { type: "synthetic", preset: "sine50" },
};

const COLORS = [
  "#4f8cff", "#34d399", "#fbbf24", "#f87171", "#a78bfa",
  "#38bdf8", "#f472b6", "#a3e635", "#fb923c", "#818cf8",
];

const PLOT_BG = "#0d1526";
const GRID = "#1e2b45";
const AXIS = "#8b98b4";

function fmtNum(v) {
  if (v === null || v === undefined || !isFinite(v)) return "—";
  const a = Math.abs(v);
  if (a >= 1e6) return v.toExponential(3);
  if (a >= 1000) return v.toFixed(0);
  if (a >= 10) return v.toFixed(2);
  if (a >= 0.1) return v.toFixed(3);
  return v.toExponential(2);
}

async function jsonGet(path) {
  const r = await fetch(API + path);
  if (!r.ok) throw new Error("HTTP " + r.status);
  return r.json();
}

async function jsonPost(path, body) {
  const r = await fetch(API + path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await r.json();
  if (!r.ok) throw new Error(data.error || ("HTTP " + r.status));
  return data;
}

function isFileProtocol() {
  return location.protocol === "file:";
}

async function init() {
  if (isFileProtocol()) {
    $("#offlineBanner").classList.remove("hidden");
    $("#connStatus").textContent = "未连接后端";
    $("#connStatus").className = "pill pill-err";
  }
  try {
    const [cat, presets, datasets] = await Promise.all([
      jsonGet("api/catalog"),
      jsonGet("api/presets"),
      jsonGet("api/datasets"),
    ]);
    state.groups = cat.groups || [];
    state.algorithms = cat.algorithms || [];
    state.briefs = cat.briefs || {};
    state.presets = presets.presets || [];
    state.datasets = datasets.datasets || [];
    $("#connStatus").textContent = "已连接";
    $("#connStatus").className = "pill pill-ok";
    if (!isFileProtocol()) $("#offlineBanner").classList.add("hidden");
    populatePresets();
    populateDatasets("");
    populateAlgos();
    bindEvents();
    await refreshPreview();
  } catch (e) {
    $("#connStatus").textContent = "连接失败";
    $("#connStatus").className = "pill pill-err";
    $("#offlineBanner").classList.remove("hidden");
    $("#summaryBox").innerHTML = "<strong>无法连接后端：</strong>" + e.message;
    populatePresetsFallback();
    populateAlgosFallback();
    bindEvents();
  }
}

function populatePresets() {
  const box = $("#presetList");
  box.innerHTML = "";
  for (const p of state.presets) {
    const card = document.createElement("button");
    card.type = "button";
    card.className = "preset-card";
    card.dataset.id = p.id;
    card.innerHTML =
      '<span class="pc-name">' + p.name + '</span>' +
      '<span class="pc-meta">fs ' + fmtNum(p.fs) + " Hz</span>";
    card.addEventListener("click", () => selectPreset(p.id));
    box.appendChild(card);
  }
  const cur = state.currentSignal.preset || (state.presets[0] && state.presets[0].id);
  if (cur) selectPreset(cur, true);
}

function populatePresetsFallback() {
  const box = $("#presetList");
  box.innerHTML = '<div class="muted">后端未连接，无法载入预设波形。</div>';
}

function selectPreset(id, silent) {
  state.currentSignal = { type: "synthetic", preset: id };
  document.querySelectorAll(".preset-card").forEach((c) => {
    c.classList.toggle("active", c.dataset.id === id);
  });
  updateBrief();
  if (!silent) refreshPreview();
}

function populateDatasets(filter) {
  const sel = $("#datasetSelect");
  sel.innerHTML = "";
  const kw = (filter || "").toLowerCase();
  const list = state.datasets.filter((d) => !kw || d.path.toLowerCase().includes(kw));
  for (const d of list) {
    const opt = document.createElement("option");
    opt.value = d.path;
    opt.textContent = d.path;
    opt.title = d.path + " · " + d.size + " bytes";
    sel.appendChild(opt);
  }
  if (!list.length) {
    const opt = document.createElement("option");
    opt.value = "";
    opt.textContent = "（没有匹配的数据文件）";
    opt.disabled = true;
    sel.appendChild(opt);
  }
}

function populateAlgos() {
  const sel = $("#algoSelect");
  sel.innerHTML = "";
  for (const g of state.groups) {
    const grp = document.createElement("optgroup");
    grp.label = g;
    for (const a of state.algorithms.filter((x) => x.group === g)) {
      const opt = document.createElement("option");
      opt.value = a.id;
      opt.textContent = a.title;
      grp.appendChild(opt);
    }
    sel.appendChild(grp);
  }
  const first = state.algorithms[0];
  sel.value = first ? first.id : "";
  onAlgoChange();
}

function populateAlgosFallback() {
  const sel = $("#algoSelect");
  sel.innerHTML = '<option value="">（后端未连接）</option>';
}

function onAlgoChange() {
  const id = $("#algoSelect").value;
  state.currentAlgo = state.algorithms.find((a) => a.id === id) || null;
  $("#algoDesc").textContent = state.currentAlgo ? state.currentAlgo.desc || "" : "";
  renderParams();
  updateBrief();
}

function currentSignalInfo() {
  const s = state.currentSignal;
  if (s.type === "synthetic") {
    const p = state.presets.find((x) => x.id === s.preset);
    return { label: p ? p.name : s.preset, feature: p ? p.feature || "" : "" };
  }
  if (s.type === "csv") {
    const name = (s.path || "").split("/").pop();
    return { label: name || "本地数据", feature: "真实采集数据，具体特征以实际运行结果为准" };
  }
  if (s.type === "upload") {
    return { label: "上传文件", feature: "真实采集数据，具体特征以实际运行结果为准" };
  }
  return { label: "", feature: "" };
}

function updateBrief() {
  const box = $("#algoBrief");
  if (!box) return;
  if (!state.currentAlgo) { box.innerHTML = ""; return; }
  const b = state.briefs[state.currentAlgo.id] || { brief: state.currentAlgo.desc || "", expect: "" };
  const info = currentSignalInfo();
  const lines = [];
  lines.push('<div class="brief-title">' + state.currentAlgo.title + "</div>");
  if (b.brief) {
    lines.push('<div class="brief-line"><span class="k">算法</span>' + b.brief + "</div>");
  }
  if (info.label) {
    const feat = info.feature ? " · " + info.feature : "";
    lines.push('<div class="brief-line"><span class="k">当前波形</span><strong>' + info.label + "</strong>" + feat + "</div>");
  }
  if (b.expect) {
    lines.push('<div class="brief-line"><span class="k">预期结果</span>' + b.expect + "</div>");
  }
  box.innerHTML = lines.join("");
}

function renderParams() {
  const box = $("#paramsBox");
  box.innerHTML = "";
  if (!state.currentAlgo) {
    box.innerHTML = '<div class="muted">请先连接后端。</div>';
    return;
  }
  for (const p of state.currentAlgo.params || []) {
    const wrap = document.createElement("div");
    wrap.className = "param-field";
    if (p.type !== "bool") {
      const label = document.createElement("label");
      label.textContent = p.label;
      wrap.appendChild(label);
    }
    wrap.appendChild(makeParamInput(p));
    box.appendChild(wrap);
  }
  if (!(state.currentAlgo.params || []).length) {
    box.innerHTML = '<div class="muted">该算法无可调参数。</div>';
  }
  const needsSignal = ["window", "csv_path"].indexOf(state.currentAlgo.input) < 0;
  if (needsSignal) {
    const hint = document.createElement("div");
    hint.className = "muted";
    hint.style.gridColumn = "1 / -1";
    hint.textContent = "使用左侧已载入的信号作为输入。";
    box.appendChild(hint);
  }
}

function makeParamInput(p) {
  const id = "p_" + p.name;
  let el;
  if (p.type === "select") {
    el = document.createElement("select");
    for (const o of p.options || []) {
      const opt = document.createElement("option");
      opt.value = String(o);
      opt.textContent = String(o);
      if (String(o) === String(p.default)) opt.selected = true;
      el.appendChild(opt);
    }
  } else if (p.type === "bool") {
    el = document.createElement("input");
    el.type = "checkbox";
    el.id = id;
    el.checked = !!p.default;
    el.style.marginTop = "8px";
  } else if (p.type === "text") {
    el = document.createElement("input");
    el.type = "text";
    el.value = p.default == null ? "" : String(p.default);
  } else {
    el = document.createElement("input");
    el.type = "number";
    el.step = p.type === "int" ? "1" : "any";
    if (p.min !== undefined) el.min = p.min;
    if (p.max !== undefined) el.max = p.max;
    el.value = p.default == null ? "" : String(p.default);
    if (p.nullable) el.placeholder = "留空";
  }
  el.id = id;
  return el;
}

function collectParams() {
  const out = {};
  if (!state.currentAlgo) return out;
  for (const p of state.currentAlgo.params || []) {
    const el = $("#p_" + p.name);
    if (!el) continue;
    let val;
    if (p.type === "bool") {
      val = el.checked;
    } else if (p.type === "text") {
      val = el.value;
    } else if (el.value === "") {
      val = null;
    } else if (p.type === "int") {
      val = parseInt(el.value, 10);
    } else {
      val = parseFloat(el.value);
    }
    out[p.name] = val;
  }
  return out;
}

function currentSignalConfig() {
  const s = { ...state.currentSignal };
  if (s.type === "csv") {
    const maxRows = $("#maxRows").value;
    const decimateFs = $("#decimateFs").value;
    if (maxRows !== "") s.max_rows = parseInt(maxRows, 10);
    if (decimateFs !== "") s.decimate_fs = parseFloat(decimateFs);
  }
  if (s.type === "upload") {
    const maxRows = $("#uploadMaxRows").value;
    const decimateFs = $("#uploadDecimateFs").value;
    if (maxRows !== "") s.max_rows = parseInt(maxRows, 10);
    if (decimateFs !== "") s.decimate_fs = parseFloat(decimateFs);
  }
  return s;
}

async function refreshPreview() {
  if (isFileProtocol()) return;
  const canvas = $("#previewCanvas");
  try {
    const data = await jsonPost("api/preview", { signal: currentSignalConfig() });
    $("#previewMeta").textContent = data.label || "";
    const st = data.stats || {};
    const segNote = (data.preview_n && data.n && data.preview_n < data.n)
      ? "（预览前 " + data.preview_n + " 点）" : "";
    $("#previewStats").textContent =
      "长度 " + (data.n || 0) + " " + segNote + "  ·  fs " + fmtNum(data.fs) + " Hz\n" +
      "min " + fmtNum(st.min) + "  ·  max " + fmtNum(st.max) + "  ·  std " + fmtNum(st.std);
    drawLine(canvas, [{ x: data.t, y: data.x, name: data.label || "信号" }], null, 160);
  } catch (e) {
    $("#previewMeta").textContent = "";
    $("#previewStats").textContent = "预览失败：" + e.message;
  }
}

function bindEvents() {
  const tabs = $("#sigTabs").querySelectorAll("button");
  tabs.forEach((b) => b.addEventListener("click", () => {
    tabs.forEach((x) => x.classList.remove("active"));
    b.classList.add("active");
    const tab = b.dataset.tab;
    $("#tab-synthetic").classList.toggle("hidden", tab !== "synthetic");
    $("#tab-dataset").classList.toggle("hidden", tab !== "dataset");
    $("#tab-upload").classList.toggle("hidden", tab !== "upload");
  }));

  $("#datasetSelect").addEventListener("change", async () => {
    if ($("#datasetSelect").value) {
      state.currentSignal = { type: "csv", path: $("#datasetSelect").value };
      updateBrief();
      await refreshPreview();
    }
  });

  let searchTimer = null;
  $("#datasetSearch").addEventListener("input", () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => populateDatasets($("#datasetSearch").value), 180);
  });

  $("#fileInput").addEventListener("change", () => handleFile($("#fileInput").files[0]));

  const drop = $("#dropZone");
  ["dragover", "dragenter"].forEach((ev) => drop.addEventListener(ev, (e) => {
    e.preventDefault();
    drop.style.borderColor = "var(--accent)";
  }));
  ["dragleave", "drop"].forEach((ev) => drop.addEventListener(ev, (e) => {
    e.preventDefault();
    drop.style.borderColor = "";
  }));
  drop.addEventListener("drop", (e) => {
    const f = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
    if (f) handleFile(f);
  });

  $("#algoSelect").addEventListener("change", onAlgoChange);
  $("#runBtn").addEventListener("click", run);
}

async function handleFile(f) {
  if (!f) return;
  if (isFileProtocol()) {
    $("#uploadHint").textContent = "请先启动后端再上传。";
    return;
  }
  $("#uploadHint").textContent = "正在上传 " + f.name + " …";
  try {
    const r = await fetch(API + "api/upload", {
      method: "POST",
      headers: { "Content-Type": "application/octet-stream" },
      body: f,
    });
    const data = await r.json();
    if (!r.ok) throw new Error(data.error || ("HTTP " + r.status));
    state.currentSignal = { type: "upload", id: data.id };
    $("#uploadHint").textContent = "已上传 " + f.name + "（" + data.size + " bytes）";
    updateBrief();
    await refreshPreview();
  } catch (e) {
    $("#uploadHint").textContent = "上传失败：" + e.message;
  }
}

async function run() {
  if (!state.currentAlgo) return;
  if (isFileProtocol()) {
    $("#summaryBox").innerHTML = "<strong>请先启动后端：</strong>运行 <code>python webapp\\server.py</code> 后访问 http://127.0.0.1:8000";
    return;
  }
  const btn = $("#runBtn");
  const status = $("#runStatus");
  btn.disabled = true;
  btn.textContent = "运行中…";
  status.textContent = "";
  status.className = "";
  $("#textOut").classList.add("hidden");
  $("#textOut").textContent = "";
  try {
    const data = await jsonPost("api/run", {
      function: state.currentAlgo.id,
      signal: currentSignalConfig(),
      params: collectParams(),
    });
    if (!data.ok) throw new Error(data.error || "未知错误");
    status.textContent = "耗时 " + data.elapsed_ms + " ms";
    status.className = "ok";
    renderResult(data);
  } catch (e) {
    status.textContent = "运行失败";
    status.className = "err";
    $("#summaryBox").innerHTML = "<strong>错误：</strong>" + e.message;
    $("#plotWrap").innerHTML = "";
    $("#tableWrap").innerHTML = "";
  } finally {
    btn.disabled = false;
    btn.textContent = "▶ 运行";
  }
}

function renderResult(data) {
  const meta = [];
  if (data.label) meta.push("信号：" + data.label);
  if (data.fs != null) meta.push("fs " + fmtNum(data.fs) + " Hz");
  if (data.n != null) meta.push("长度 " + data.n);
  if (data.n0 != null && data.n0 !== data.n) meta.push("原始 " + data.n0);
  meta.push("耗时 " + data.elapsed_ms + " ms");
  const plot = data.plot || {};
  const lines = [];
  if (meta.length) lines.push("<strong>" + meta.join(" · ") + "</strong>");
  for (const s of plot.summary || []) lines.push(s);
  $("#summaryBox").innerHTML = lines.join("<br>") || "（无摘要）";

  $("#plotWrap").innerHTML = "";
  $("#tableWrap").innerHTML = "";
  $("#textOut").classList.add("hidden");
  $("#textOut").textContent = "";

  const kind = plot.kind;
  if (kind === "line" || kind === "peaks") {
    const canvas = document.createElement("canvas");
    $("#plotWrap").appendChild(canvas);
    drawLine(canvas, plot.series || [], kind === "peaks" ? plot.peaks : null);
  } else if (kind === "image") {
    const canvas = document.createElement("canvas");
    $("#plotWrap").appendChild(canvas);
    drawImage(canvas, plot);
  } else if (kind === "table") {
    renderTable(plot);
  }

  if (plot.text) {
    $("#textOut").textContent = plot.text;
    $("#textOut").classList.remove("hidden");
  }
  if (kind === "pipeline") {
    if (plot.png) {
      const img = document.createElement("img");
      img.src = plot.png;
      img.className = "pipeline-img";
      $("#plotWrap").appendChild(img);
    }
    if (plot.text) {
      $("#textOut").textContent = plot.text;
      $("#textOut").classList.remove("hidden");
    }
  }
}

function renderTable(plot) {
  const table = document.createElement("table");
  const thead = document.createElement("thead");
  const tr = document.createElement("tr");
  for (const c of plot.columns || []) {
    const th = document.createElement("th");
    th.textContent = c;
    tr.appendChild(th);
  }
  thead.appendChild(tr);
  table.appendChild(thead);
  const tbody = document.createElement("tbody");
  for (const row of plot.rows || []) {
    const r = document.createElement("tr");
    for (const cell of row) {
      const td = document.createElement("td");
      td.textContent = typeof cell === "number" ? fmtNum(cell) : String(cell);
      r.appendChild(td);
    }
    tbody.appendChild(r);
  }
  table.appendChild(tbody);
  $("#tableWrap").appendChild(table);
}

function fitCanvas(canvas, cssH) {
  const dpr = window.devicePixelRatio || 1;
  const w = canvas.parentElement.clientWidth || 600;
  canvas.width = Math.round(w * dpr);
  canvas.height = Math.round(cssH * dpr);
  canvas.style.width = w + "px";
  canvas.style.height = cssH + "px";
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  return { ctx, w, h: cssH };
}

function niceTicks(min, max, n) {
  if (!isFinite(min) || !isFinite(max) || min === max) {
    const c = isFinite(min) ? min : 0;
    return [c];
  }
  const span = max - min;
  const step0 = span / Math.max(1, n);
  const mag = Math.pow(10, Math.floor(Math.log10(step0)));
  let step = mag;
  for (const m of [1, 2, 2.5, 5, 10]) {
    if (mag * m >= step0) { step = mag * m; break; }
  }
  const start = Math.ceil(min / step) * step;
  const out = [];
  for (let v = start; v <= max + step * 1e-6; v += step) out.push(v);
  return out;
}

function isFreqLabel(label) {
  return /Hz|频率/.test(label || "");
}

// 频率轴以 50 Hz 为基准单位，范围变大时自动放大到 50 的整数倍（100/200/500/1000...）
function freqTicks(min, max) {
  if (!isFinite(min) || !isFinite(max) || min === max) {
    const c = isFinite(min) ? min : 0;
    return [c];
  }
  const span = max - min;
  const steps = [50, 100, 200, 500, 1000, 2000, 5000, 10000,
                20000, 50000, 100000, 200000, 500000, 1000000];
  let step = steps[0];
  for (const s of steps) { step = s; if (span / step <= 12) break; }
  const start = Math.ceil(min / step) * step;
  const out = [];
  for (let v = start; v <= max + step * 1e-6; v += step) out.push(v);
  return out;
}

// 返回带边距的坐标轴范围与刻度，保证数据完全落在网格线内部，不会“顶格/超出”
function axisTicks(min, max, isFreq) {
  if (!isFinite(min) || !isFinite(max) || min === max) {
    const c = isFinite(min) ? min : 0;
    const pad = Math.abs(c) * 0.05 + 1;
    const lo = c - pad, hi = c + pad;
    const ticks = [];
    for (let v = lo; v <= hi + 1e-6; v += pad) ticks.push(v);
    return { lo, hi, ticks };
  }
  const pad = (max - min) * 0.06;
  const lo0 = min - pad, hi0 = max + pad;
  let step;
  if (isFreq) {
    const steps = [50, 100, 200, 500, 1000, 2000, 5000, 10000,
                  20000, 50000, 100000, 200000, 500000, 1000000];
    step = steps[0];
    for (const s of steps) { step = s; if ((hi0 - lo0) / s <= 12) break; }
  } else {
    const step0 = (hi0 - lo0) / 5;
    const mag = Math.pow(10, Math.floor(Math.log10(step0)));
    step = mag;
    for (const m of [1, 2, 2.5, 5, 10]) {
      if (mag * m >= step0) { step = mag * m; break; }
    }
  }
  const lo = Math.floor(lo0 / step) * step;
  const hi = Math.ceil(hi0 / step) * step;
  if (isFreq) {
    // 频率轴不为负，最小刻度从 0 开始
    const loFreq = Math.max(0, lo);
    const ticksF = [];
    for (let v = loFreq; v <= hi + step * 1e-6; v += step) ticksF.push(v);
    return { lo: loFreq, hi, ticks: ticksF };
  }
  const ticks = [];
  for (let v = lo; v <= hi + step * 1e-6; v += step) ticks.push(v);
  return { lo, hi, ticks };
}

function drawLine(canvas, series, peaks, height) {
  const { ctx, w, h } = fitCanvas(canvas, height || 320);
  const padL = 56, padR = 14, padT = 14, padB = 36;
  const pw = w - padL - padR, ph = h - padT - padB;
  ctx.fillStyle = PLOT_BG;
  ctx.fillRect(0, 0, w, h);
  if (!series || !series.length) return;

  let xmin = Infinity, xmax = -Infinity, ymin = Infinity, ymax = -Infinity;
  for (const s of series) {
    if (!s.x || !s.x.length) continue;
    xmin = Math.min(xmin, s.x[0], s.x[s.x.length - 1]);
    xmax = Math.max(xmax, s.x[0], s.x[s.x.length - 1]);
    for (const v of s.y) {
      if (isFinite(v)) { ymin = Math.min(ymin, v); ymax = Math.max(ymax, v); }
    }
  }
  if (!isFinite(xmin)) { xmin = 0; xmax = 1; }
  if (!isFinite(ymin)) { ymin = 0; ymax = 1; }
  if (ymin === ymax) { ymin -= 1; ymax += 1; }
  const xl = (series[0] && series[0].xlabel) || "";
  const yl = (series[0] && series[0].ylabel) || "";
  const xa = axisTicks(xmin, xmax, isFreqLabel(xl));
  const ya = axisTicks(ymin, ymax, false);
  const px = (v) => padL + (v - xa.lo) / (xa.hi - xa.lo) * pw;
  const py = (v) => padT + (1 - (v - ya.lo) / (ya.hi - ya.lo)) * ph;

  ctx.strokeStyle = GRID;
  ctx.fillStyle = AXIS;
  ctx.font = "11px 'Segoe UI', sans-serif";
  ctx.lineWidth = 1;
  for (const tx of xa.ticks) {
    const X = px(tx);
    ctx.beginPath(); ctx.moveTo(X, padT); ctx.lineTo(X, padT + ph); ctx.stroke();
    ctx.textAlign = "center";
    ctx.fillText(fmtNum(tx), X, h - padB + 16);
  }
  for (const ty of ya.ticks) {
    const Y = py(ty);
    ctx.beginPath(); ctx.moveTo(padL, Y); ctx.lineTo(padL + pw, Y); ctx.stroke();
    ctx.textAlign = "right";
    ctx.fillText(fmtNum(ty), padL - 6, Y + 4);
  }
  ctx.strokeStyle = "#31415f";
  ctx.strokeRect(padL, padT, pw, ph);

  ctx.fillStyle = AXIS;
  ctx.font = "12px 'Segoe UI', sans-serif";
  if (xl) {
    ctx.textAlign = "center";
    ctx.fillText(xl, padL + pw / 2, h - 6);
  }
  if (yl) {
    ctx.save();
    ctx.translate(14, padT + ph / 2);
    ctx.rotate(-Math.PI / 2);
    ctx.textAlign = "center";
    ctx.fillText(yl, 0, 0);
    ctx.restore();
  }

  const legend = document.createElement("div");
  legend.className = "legend";
  series.forEach((s, i) => {
    const color = COLORS[i % COLORS.length];
    ctx.strokeStyle = color;
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    for (let k = 0; k < s.x.length; k++) {
      const X = px(s.x[k]), Y = py(s.y[k]);
      if (k === 0) ctx.moveTo(X, Y); else ctx.lineTo(X, Y);
    }
    ctx.stroke();
    const chip = document.createElement("span");
    chip.className = "chip";
    chip.innerHTML = '<span class="swatch" style="background:' + color + '"></span>' + (s.name || ("序列 " + (i + 1)));
    legend.appendChild(chip);
  });
  if (peaks && peaks.length) {
    ctx.fillStyle = "#f87171";
    for (const pk of peaks) {
      ctx.beginPath();
      ctx.arc(px(pk.x), py(pk.y), 4, 0, Math.PI * 2);
      ctx.fill();
    }
  }
  const existing = canvas.parentElement.querySelector(".legend");
  if (existing) existing.remove();
  canvas.parentElement.appendChild(legend);
}

function colormap(t) {
  t = Math.max(0, Math.min(1, t));
  const stops = [
    [0.0, 8, 11, 24],
    [0.25, 20, 58, 150],
    [0.5, 56, 189, 248],
    [0.75, 251, 191, 36],
    [1.0, 248, 113, 113],
  ];
  let a = stops[0], b = stops[stops.length - 1];
  for (let i = 0; i < stops.length - 1; i++) {
    if (t >= stops[i][0] && t <= stops[i + 1][0]) { a = stops[i]; b = stops[i + 1]; break; }
  }
  const f = (b[0] === a[0]) ? 0 : (t - a[0]) / (b[0] - a[0]);
  return [
    Math.round(a[1] + (b[1] - a[1]) * f),
    Math.round(a[2] + (b[2] - a[2]) * f),
    Math.round(a[3] + (b[3] - a[3]) * f),
  ];
}

function drawImage(canvas, plot) {
  const { ctx, w, h } = fitCanvas(canvas, 340);
  const padL = 56, padR = 14, padT = 14, padB = 36;
  const pw = w - padL - padR, ph = h - padT - padB;
  ctx.fillStyle = PLOT_BG;
  ctx.fillRect(0, 0, w, h);
  const z = plot.z || [];
  const H = z.length, W = H ? z[0].length : 0;
  if (!H || !W) return;
  let lo = Infinity, hi = -Infinity;
  for (let i = 0; i < H; i++) for (let j = 0; j < W; j++) {
    const v = Math.log10(Math.abs(z[i][j]) + 1e-12);
    if (v < lo) lo = v; if (v > hi) hi = v;
  }
  if (lo === hi) hi = lo + 1;
  const tmp = document.createElement("canvas");
  tmp.width = W; tmp.height = H;
  const tctx = tmp.getContext("2d");
  const img = tctx.createImageData(W, H);
  for (let i = 0; i < H; i++) {
    for (let j = 0; j < W; j++) {
      const v = Math.log10(Math.abs(z[i][j]) + 1e-12);
      const c = colormap((v - lo) / (hi - lo));
      const o = (i * W + j) * 4;
      img.data[o] = c[0]; img.data[o + 1] = c[1]; img.data[o + 2] = c[2]; img.data[o + 3] = 255;
    }
  }
  tctx.putImageData(img, 0, 0);
  // 垂直翻转：频率轴从小到大，使高频在上、低频在下（常规谱图方向）
  ctx.drawImage(tmp, padL, padT + ph, pw, -ph);

  const x = plot.x || [], y = plot.y || [];
  const x0 = x.length ? x[0] : 0, x1 = x.length ? x[x.length - 1] : W;
  const y0 = y.length ? y[0] : 0, y1 = y.length ? y[y.length - 1] : H;
  ctx.strokeStyle = GRID;
  ctx.fillStyle = AXIS;
  ctx.font = "11px 'Segoe UI', sans-serif";
  for (const tx of niceTicks(x0, x1, 5)) {
    const X = padL + (tx - x0) / (x1 - x0) * pw;
    ctx.beginPath(); ctx.moveTo(X, padT); ctx.lineTo(X, padT + ph); ctx.stroke();
    ctx.textAlign = "center";
    ctx.fillText(fmtNum(tx), X, h - padB + 16);
  }
  const yTicks = isFreqLabel(plot.ylabel) ? freqTicks(y0, y1) : niceTicks(y0, y1, 5);
  for (const ty of yTicks) {
    const Y = padT + (1 - (ty - y0) / (y1 - y0)) * ph;
    ctx.beginPath(); ctx.moveTo(padL, Y); ctx.lineTo(padL + pw, Y); ctx.stroke();
    ctx.textAlign = "right";
    ctx.fillText(fmtNum(ty), padL - 6, Y + 4);
  }
  ctx.strokeStyle = "#31415f";
  ctx.strokeRect(padL, padT, pw, ph);

  ctx.fillStyle = AXIS;
  ctx.font = "12px 'Segoe UI', sans-serif";
  if (plot.xlabel) {
    ctx.textAlign = "center";
    ctx.fillText(plot.xlabel, padL + pw / 2, h - 6);
  }
  if (plot.ylabel) {
    ctx.save();
    ctx.translate(14, padT + ph / 2);
    ctx.rotate(-Math.PI / 2);
    ctx.textAlign = "center";
    ctx.fillText(plot.ylabel, 0, 0);
    ctx.restore();
  }

  const legend = document.createElement("div");
  legend.className = "legend";
  legend.innerHTML = '<span class="chip">色阶：log10(幅值)</span>';
  const existing = canvas.parentElement.querySelector(".legend");
  if (existing) existing.remove();
  canvas.parentElement.appendChild(legend);
}

document.addEventListener("DOMContentLoaded", init);
