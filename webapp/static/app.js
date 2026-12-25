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
  yScale: "auto",
  lastPlot: null,
  lastPeaks: null,
  batchPayload: null,
  batchItems: [],
  batchDatasets: [],
  batchPicked: new Set(),
  batchVisiblePaths: [],
  lastResult: null,
  lastPsd: null,
  lastPsdRequest: null,
  lastCoherence: null,
  lastCoherenceRequest: null,
  history: [],
  paramPresets: {},
  aiUpdated: { algorithm: 0, psd: 0, batch: 0 },
};

const COLORS = [
  "#4f8cff", "#34d399", "#fbbf24", "#f87171", "#a78bfa",
  "#38bdf8", "#f472b6", "#a3e635", "#fb923c", "#818cf8",
];
const BATCH_LABELS = ["正常", "不泄露", "泄漏", "底噪", "敲击", "未标注"];
const BATCH_ACTIVE_JOB_KEY = "vibroacoustic.activeBatchJob";
const batchTimer = { handle: null, startedAt: 0, meta: "" };
const PREPROCESS_OPTIONS = {
  auto: { title: "自动预处理", meta: "真实数据去趋势，合成数据不处理", mark: "A" },
  none: { title: "保留原信号", meta: "保留直流偏置和缓慢漂移", mark: "R" },
  demean: { title: "仅去除均值", meta: "保留低频变化和缓慢趋势", mark: "μ" },
  detrend: { title: "去均值 + 线性趋势", meta: "适合冲击、振动与频谱分析", mark: "↘" },
};
let enhancedSelectDocumentBound = false;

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

function fmtFreqTick(v) {
  const value = Number(v);
  if (!isFinite(value)) return "—";
  if (Math.abs(value) >= 1e6) return fmtNum(value);
  if (Math.abs(value) >= 1000) {
    const scaled = value / 1000;
    return (Number.isInteger(scaled) ? scaled.toFixed(0) : scaled.toFixed(1)) + "k";
  }
  return fmtNum(value);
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
    populateDatasetSources();
    populateDatasets("");
    enhanceNativeSelect($("#datasetSource"));
    populateAlgos();
    bindEvents();
    initPreprocess();
    await loadHistory();
    renderHistory();
    await loadParamPresets();
    renderParamPresets();
    initBatch();
    initPsd();
    initCoherence();
    initAi();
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

function datasetDisplayPath(dataset) {
  return dataset.display_path || dataset.path || "";
}

function populateDatasetSources() {
  const sel = $("#datasetSource");
  if (!sel) return;
  const previous = sel.value;
  const counts = new Map();
  for (const dataset of state.datasets) {
    const id = dataset.source || "local";
    const item = counts.get(id) || {
      id: id,
      name: dataset.source_name || "项目数据",
      count: 0,
    };
    item.count += 1;
    counts.set(id, item);
  }
  sel.innerHTML = "";
  const all = document.createElement("option");
  all.value = "";
  all.textContent = "全部数据源（" + state.datasets.length + "）";
  sel.appendChild(all);
  for (const source of counts.values()) {
    const opt = document.createElement("option");
    opt.value = source.id;
    opt.textContent = source.name + "（" + source.count + "）";
    sel.appendChild(opt);
  }
  if (previous && Array.from(sel.options).some((opt) => opt.value === previous)) {
    sel.value = previous;
  }
}

function populateDatasets(filter) {
  const sel = $("#datasetSelect");
  sel.innerHTML = "";
  const kw = (filter || "").toLowerCase();
  const source = $("#datasetSource") ? $("#datasetSource").value : "";
  const list = state.datasets.filter((d) => {
    if (source && d.source !== source) return false;
    if (!kw) return true;
    return datasetDisplayPath(d).toLowerCase().includes(kw);
  });
  for (const d of list) {
    const opt = document.createElement("option");
    opt.value = d.path;
    opt.textContent = datasetDisplayPath(d);
    opt.title = datasetDisplayPath(d) + " · " + d.size + " bytes";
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
  const list = $("#algoList");
  list.innerHTML = "";
  for (const g of state.groups) {
    const gl = document.createElement("div");
    gl.className = "combo-group-label";
    gl.textContent = g;
    list.appendChild(gl);
    for (const a of state.algorithms.filter((x) => x.group === g)) {
      const item = document.createElement("button");
      item.type = "button";
      item.className = "combo-item";
      item.dataset.id = a.id;
      item.innerHTML =
        '<span class="ci-title">' + a.title + "</span>" +
        '<span class="ci-desc">' + (a.desc || "") + "</span>";
      item.addEventListener("click", () => selectAlgo(a.id));
      list.appendChild(item);
    }
  }
  if (state.algorithms.length) selectAlgo(state.algorithms[0].id);
}

function populateAlgosFallback() {
  $("#algoTitle").textContent = "后端未连接";
  $("#algoGroup").textContent = "";
  $("#algoList").innerHTML = "";
}

function onAlgoChange() {
  $("#algoDesc").textContent = state.currentAlgo ? state.currentAlgo.desc || "" : "";
  renderParams();
  renderParamPresets();
  updateBrief();
}

function selectAlgo(id) {
  state.currentAlgo = state.algorithms.find((a) => a.id === id) || null;
  if (state.currentAlgo) {
    $("#algoTitle").textContent = state.currentAlgo.title;
    $("#algoGroup").textContent = state.currentAlgo.group;
  }
  document.querySelectorAll(".combo-item").forEach((it) => {
    it.classList.toggle("active", it.dataset.id === id);
  });
  closeAlgoMenu();
  onAlgoChange();
}

function openAlgoMenu() {
  $("#algoMenu").classList.remove("hidden");
  $("#algoTrigger").classList.add("open");
  $("#algoSearch").value = "";
  filterAlgoMenu();
  $("#algoSearch").focus();
}

function closeAlgoMenu() {
  $("#algoMenu").classList.add("hidden");
  $("#algoTrigger").classList.remove("open");
}

function toggleAlgoMenu() {
  if ($("#algoMenu").classList.contains("hidden")) openAlgoMenu();
  else closeAlgoMenu();
}

function filterAlgoMenu() {
  const kw = $("#algoSearch").value.trim().toLowerCase();
  document.querySelectorAll(".combo-item").forEach((it) => {
    it.classList.toggle("hidden", !it.textContent.toLowerCase().includes(kw));
  });
  document.querySelectorAll(".combo-group-label").forEach((gl) => {
    let visible = false;
    let n = gl.nextElementSibling;
    while (n && !n.classList.contains("combo-group-label")) {
      if (!n.classList.contains("hidden")) { visible = true; break; }
      n = n.nextElementSibling;
    }
    gl.classList.toggle("hidden", !visible);
  });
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

function displayHint(a) {
  if (!a) return "";
  const f = a.func;
  if (["dft", "fft_recursive", "fft_iterative", "rfft"].indexOf(f) >= 0) {
    const t = yScaleText(a);
    const isReal = state.currentSignal.type === "csv" || state.currentSignal.type === "upload";
    let noise;
    if (isReal) {
      noise = t.indexOf("对数") >= 0
        ? "真实数据存在宽带噪声底，对数下可看清底噪"
        : "真实数据存在宽带噪声底，线性下主要看主峰，可切对数看底噪";
    } else {
      noise = t.indexOf("对数") >= 0 ? "浮点噪声底会可见" : "浮点噪声底不可见";
    }
    return t + "；只显示 0~Nyquist 单边幅度谱，" + noise + "。";
  }
  if (["power_spectrum", "welch_psd", "envelope_spectrum", "order_spectrum"].indexOf(f) >= 0) {
    return yScaleText(a) + "，以覆盖大的动态范围。";
  }
  if (["hann", "hamming", "blackman"].indexOf(f) >= 0) {
    return "将窗函数施加到信号前 n 点，显示加窗后的波形（两端按窗形衰减）。";
  }
  if (a.result === "signal") {
    return "波形只显示开头可读窗口：合成信号前 500 点、真实数据前 5000 点，摘要会标注。";
  }
  if (a.result === "multiline") {
    return "各成分只显示开头可读窗口，摘要会标注；纵轴线性。";
  }
  if (a.result === "image") {
    return "时频热力图：频率轴高频在上，幅度取对数色阶。";
  }
  if (a.result === "peaks") {
    return "在波形上叠加峰值标记，纵轴线性。";
  }
  if (a.result === "table") return "以表格形式展示。";
  if (a.result === "text") return "以文本输出展示。";
  if (a.result === "pipeline") {
    return "输出统计文本与 3×2 子图；包络谱默认缩放到 0–2 kHz（可用参数调整），大频率范围用 kHz。";
  }
  if (a.result === "curve") return "曲线图，纵轴按数据自动选择线性/对数。";
  return "";
}

function yScaleText(a) {
  const xl = a.xlabel || "";
  const yl = a.ylabel || "";
  const isSpectrum = /Hz|阶次/.test(xl);
  if (!isSpectrum) return "";
  let log;
  if (state.yScale === "log") log = true;
  else if (state.yScale === "linear") log = false;
  else log = !/幅值\s*\|X\|/.test(yl);
  const mode = state.yScale === "auto" ? "默认" : "手动";
  return "纵轴：" + (log ? "对数" : "线性") + "（" + mode + "）";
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
  const isReal = state.currentSignal.type === "csv" || state.currentSignal.type === "upload";
  const expectText = (isReal && b.expect_real) ? b.expect_real : b.expect;
  if (expectText) {
    lines.push('<div class="brief-line"><span class="k">预期结果</span>' + expectText + "</div>");
  }
  if (b.note) {
    lines.push('<div class="brief-line"><span class="k">备注</span>' + b.note + "</div>");
  }
  const dh = displayHint(state.currentAlgo);
  if (dh) {
    lines.push('<div class="brief-line"><span class="k">显示方式</span>' + dh + "</div>");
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
  const preprocess = $("#preprocessMode");
  if (preprocess) s.preprocess = preprocess.value;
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
    drawLine(canvas, [{ x: data.t, y: data.x, name: data.label || "信号" }], null, 160, false, false);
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
    const showDataTools = tab === "dataset" || tab === "upload";
    $("#batchCard").classList.toggle("hidden", !showDataTools);
    $("#psdCard").classList.toggle("hidden", !showDataTools);
    $("#coherenceCard").classList.toggle("hidden", !showDataTools);
    updatePreprocessHint();
    if (showDataTools) {
      $("#psdCard").scrollIntoView({ behavior: "smooth", block: "start" });
    }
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
  $("#datasetSource").addEventListener("change", () => {
    populateDatasets($("#datasetSearch").value);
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

  $("#algoTrigger").addEventListener("click", (e) => {
    e.stopPropagation();
    toggleAlgoMenu();
  });
  $("#algoSearch").addEventListener("click", (e) => e.stopPropagation());
  $("#algoSearch").addEventListener("input", filterAlgoMenu);
  document.addEventListener("click", (e) => {
    if (!e.target.closest("#algoCombo")) closeAlgoMenu();
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeAlgoMenu();
  });
  $("#runBtn").addEventListener("click", () => run(false));
  $("#clearHistoryBtn").addEventListener("click", () => {
    state.history = [];
    saveHistory();
    renderHistory();
  });
  $("#exportPngBtn").addEventListener("click", exportPng);
  $("#exportDataBtn").addEventListener("click", exportData);
  $("#savePresetBtn").addEventListener("click", saveParamPreset);
  $("#loadPresetBtn").addEventListener("click", loadParamPreset);
  document.querySelectorAll("#scaleToggle button").forEach((b) => {
    b.addEventListener("click", () => {
      state.yScale = b.dataset.scale;
      document.querySelectorAll("#scaleToggle button").forEach((x) => {
        x.classList.toggle("active", x === b);
      });
      drawCurrentPlot();
      updateBrief();
    });
  });
}

function initPreprocess() {
  const select = $("#preprocessMode");
  if (!select) return;
  const trigger = $("#preprocessTrigger");
  const menu = $("#preprocessMenu");
  const options = Array.from(menu.querySelectorAll(".preprocess-option"));
  select.addEventListener("change", () => {
    updatePreprocessHint();
    refreshPreview();
  });
  trigger.addEventListener("click", () => {
    if (menu.classList.contains("hidden")) openPreprocessMenu(false);
    else closePreprocessMenu(true);
  });
  trigger.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      closePreprocessMenu(true);
      return;
    }
    if (["Enter", " ", "ArrowDown", "ArrowUp"].indexOf(event.key) >= 0) {
      event.preventDefault();
      openPreprocessMenu(true, event.key === "ArrowUp");
    }
  });
  options.forEach((option, index) => {
    option.addEventListener("click", () => {
      setPreprocessMode(option.dataset.value, true);
      closePreprocessMenu(true);
    });
    option.addEventListener("keydown", (event) => {
      if (event.key === "Escape") {
        event.preventDefault();
        closePreprocessMenu(true);
      } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
        event.preventDefault();
        const delta = event.key === "ArrowDown" ? 1 : -1;
        options[(index + delta + options.length) % options.length].focus();
      } else if (event.key === "Home" || event.key === "End") {
        event.preventDefault();
        options[event.key === "Home" ? 0 : options.length - 1].focus();
      } else if (event.key === "Tab") {
        closePreprocessMenu(false);
      }
    });
  });
  document.addEventListener("click", (event) => {
    if (!event.target.closest("#preprocessSelect")) closePreprocessMenu(false);
  });
  updatePreprocessHint();
}

function syncPreprocessCombo() {
  const select = $("#preprocessMode");
  if (!select) return;
  const value = select.value;
  const info = PREPROCESS_OPTIONS[value] || PREPROCESS_OPTIONS.auto;
  $("#preprocessTitle").textContent = info.title;
  $("#preprocessMeta").textContent = info.meta;
  $("#preprocessMark").textContent = info.mark;
  document.querySelectorAll(".preprocess-option").forEach((option) => {
    const selected = option.dataset.value === value;
    option.classList.toggle("is-selected", selected);
    option.setAttribute("aria-selected", String(selected));
  });
}

function setPreprocessMode(value, refresh) {
  const select = $("#preprocessMode");
  if (!select || !PREPROCESS_OPTIONS[value]) return;
  select.value = value;
  syncPreprocessCombo();
  updatePreprocessHint();
  if (refresh) refreshPreview();
}

function openPreprocessMenu(focusOption, preferLast) {
  const menu = $("#preprocessMenu");
  const trigger = $("#preprocessTrigger");
  const value = $("#preprocessMode").value;
  menu.classList.remove("hidden");
  trigger.classList.add("open");
  trigger.setAttribute("aria-expanded", "true");
  if (focusOption) {
    const options = Array.from(menu.querySelectorAll(".preprocess-option"));
    const selected = options.find((option) => option.dataset.value === value);
    (preferLast ? options[options.length - 1] : (selected || options[0])).focus();
  }
}

function closePreprocessMenu(returnFocus) {
  $("#preprocessMenu").classList.add("hidden");
  $("#preprocessTrigger").classList.remove("open");
  $("#preprocessTrigger").setAttribute("aria-expanded", "false");
  if (returnFocus) $("#preprocessTrigger").focus();
}

function updatePreprocessHint() {
  const select = $("#preprocessMode");
  const hint = $("#preprocessHint");
  if (!select || !hint) return;
  const activeTab = $("#sigTabs button.active");
  const isReal = activeTab && activeTab.dataset.tab !== "synthetic";
  const mode = select.value;
  if (mode === "auto") {
    hint.textContent = isReal
      ? "真实数据：去除均值和线性趋势"
      : "合成信号：保持原始信号";
  } else if (mode === "demean") {
    hint.textContent = "去除均值，保留低频趋势";
  } else if (mode === "detrend") {
    hint.textContent = "去除均值和缓慢漂移";
  } else {
    hint.textContent = "保留原始直流偏置和漂移";
  }
  syncPreprocessCombo();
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

async function run(isReplay) {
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
    if (!isReplay) pushHistory(data);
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
  if (data.n != null) {
    if (data.n0 != null && data.n0 !== data.n) {
      meta.push("长度 " + data.n + "（已截断，原始 " + data.n0 + "）");
    } else {
      meta.push("长度 " + data.n);
    }
  }
  if (data.preprocess_label) meta.push("预处理：" + data.preprocess_label);
  meta.push("耗时 " + data.elapsed_ms + " ms");
  const plot = data.plot || {};
  const lines = [];
  if (meta.length) lines.push("<strong>" + meta.join(" · ") + "</strong>");
  for (const s of plot.summary || []) lines.push(s);
  $("#summaryBox").innerHTML = lines.join("<br>") || "（无摘要）";

  state.lastPlot = plot;
  state.lastPeaks = (plot.kind === "peaks") ? plot.peaks : null;
  state.lastResult = data;
  markAiResult("algorithm");
  const canPng = ["line", "peaks", "image"].indexOf(plot.kind) >= 0
    || (plot.kind === "pipeline" && !!plot.png);
  $("#exportPngBtn").classList.toggle("hidden", !canPng);
  $("#exportDataBtn").classList.remove("hidden");
  drawCurrentPlot();
}

function effectiveYLog(plot) {
  if (state.yScale === "log") return true;
  if (state.yScale === "linear") return false;
  const xl = (plot.series && plot.series[0] && plot.series[0].xlabel) || "";
  const yl = (plot.series && plot.series[0] && plot.series[0].ylabel) || "";
  // 纯 FFT 幅度谱（教学用）默认线性，避免把 1e-12 的数值噪声底放大成“噪声”；
  // 功率谱/包络谱/阶次谱等物理量默认对数。
  const isPureMag = /幅值\s*\|X\|/.test(yl);
  return /Hz|阶次/.test(xl) && !isPureMag;
}

function drawCurrentPlot() {
  const plot = state.lastPlot || {};
  $("#plotWrap").innerHTML = "";
  $("#tableWrap").innerHTML = "";
  $("#textOut").classList.add("hidden");
  $("#textOut").textContent = "";

  const kind = plot.kind;
  const isCurve = kind === "line" || kind === "peaks";
  const yLog = isCurve ? effectiveYLog(plot) : false;
  $("#scaleToggle").classList.toggle("hidden", !isCurve);
  const yNote = $("#yScaleNote");
  if (isCurve) {
    yNote.textContent = yLog ? "纵轴：对数" : "纵轴：线性";
    yNote.classList.remove("hidden");
    const canvas = document.createElement("canvas");
    $("#plotWrap").appendChild(canvas);
    drawLine(canvas, plot.series || [], state.lastPeaks, 320, yLog, true);
    const toolbar = document.createElement("div");
    toolbar.className = "plot-toolbar";
    const hint = document.createElement("span");
    hint.className = "plot-hint";
    hint.textContent = "滚轮缩放横轴 · Shift+滚轮缩放纵轴 · 拖动平移 · 悬停读数";
    const reset = document.createElement("button");
    reset.type = "button";
    reset.className = "mini-btn";
    reset.textContent = "复位视图";
    reset.addEventListener("click", () => {
      const chart = canvas._chart;
      if (!chart) return;
      chart.view = { min: chart.dataMin, max: chart.dataMax };
      chart.yView = null;
      chart.hover = null;
      renderLineChart(canvas);
    });
    toolbar.appendChild(hint);
    toolbar.appendChild(reset);
    $("#plotWrap").appendChild(toolbar);
  } else if (kind === "image") {
    yNote.classList.add("hidden");
    const canvas = document.createElement("canvas");
    $("#plotWrap").appendChild(canvas);
    drawImage(canvas, plot);
  } else if (kind === "table") {
    yNote.classList.add("hidden");
    renderTable(plot);
  } else {
    yNote.classList.add("hidden");
  }

  if (plot.text) {
    $("#textOut").textContent = plot.text;
    $("#textOut").classList.remove("hidden");
  }
  if (kind === "pipeline") {
    if (plot.charts && plot.charts.length) {
      const hint = document.createElement("div");
      hint.className = "plot-hint";
      hint.textContent = "5 张子图均可交互：滚轮缩放横轴 · Shift+滚轮缩放纵轴 · 拖动平移 · 双击复位";
      $("#plotWrap").appendChild(hint);
      const grid = document.createElement("div");
      grid.className = "pipeline-grid";
      $("#plotWrap").appendChild(grid);
      for (const c of plot.charts) {
        const card = document.createElement("div");
        card.className = "pipeline-chart";
        const head = document.createElement("div");
        head.className = "pipeline-chart-head";
        const title = document.createElement("div");
        title.className = "pipeline-chart-title";
        title.textContent = c.title;
        const canvas = document.createElement("canvas");
        const reset = document.createElement("button");
        reset.type = "button";
        reset.className = "mini-btn";
        reset.textContent = "复位";
        reset.addEventListener("click", () => {
          const chart = canvas._chart;
          if (!chart) return;
          chart.view = { min: chart.dataMin, max: chart.dataMax };
          chart.yView = null;
          chart.hover = null;
          renderLineChart(canvas);
        });
        head.appendChild(title);
        head.appendChild(reset);
        card.appendChild(head);
        card.appendChild(canvas);
        grid.appendChild(card);
        drawLine(canvas, c.series || [], null, 240, !!c.yLog, true, !!c.xLog);
      }
    }
    if (plot.png) {
      const details = document.createElement("details");
      details.className = "pipeline-static";
      const summary = document.createElement("summary");
      summary.textContent = "静态总图（可下载）";
      details.appendChild(summary);
      const img = document.createElement("img");
      img.src = plot.png;
      img.className = "pipeline-img";
      details.appendChild(img);
      $("#plotWrap").appendChild(details);
    }
  }
}

function renderTable(plot) {
  renderTableInto("#tableWrap", plot.columns || [], plot.rows || []);
}

function renderTableInto(sel, columns, rows) {
  const table = document.createElement("table");
  const thead = document.createElement("thead");
  const tr = document.createElement("tr");
  for (const c of columns) {
    const th = document.createElement("th");
    th.textContent = c;
    tr.appendChild(th);
  }
  thead.appendChild(tr);
  table.appendChild(thead);
  const tbody = document.createElement("tbody");
  for (const row of rows) {
    const r = document.createElement("tr");
    for (const cell of row) {
      const td = document.createElement("td");
      td.textContent = cell === null || cell === undefined ||
        (typeof cell === "number" && !isFinite(cell))
        ? "—"
        : (typeof cell === "number" ? fmtNum(cell) : String(cell));
      r.appendChild(td);
    }
    tbody.appendChild(r);
  }
  table.appendChild(tbody);
  $(sel).appendChild(table);
}

async function initBatch() {
  try {
    const [batch, ds] = await Promise.all([
      jsonGet("api/batch/files"),
      jsonGet("api/datasets"),
    ]);
    state.batchDatasets = (ds.datasets || []).filter(
      (d) => (d.path || "").toLowerCase().endsWith(".csv")
    );
    state.batchItems = (batch.files || []).map((f) => ({
      path: f.path, name: f.path, label: f.label, checked: true,
    }));
    populateBatchSources();
    renderBatchFiles();
    renderBatchDatasets("");
    document.querySelectorAll("#batchCard select:not(.bf-label-select)")
      .forEach((select) => enhanceNativeSelect(select));
    $("#batchRunBtn").addEventListener("click", runBatch);
    $("#batchExportBtn").addEventListener("click", exportBatchCsv);
    $("#batchSearch").addEventListener("input", () => renderBatchDatasets($("#batchSearch").value));
    $("#batchSource").addEventListener("change", () => {
      renderBatchDatasets($("#batchSearch").value);
    });
    $("#batchAddBtn").addEventListener("click", addBatchFiles);
    $("#batchSelectAllBtn").addEventListener("click", selectAllVisibleBatchFiles);
    $("#batchClearSelBtn").addEventListener("click", clearBatchSelection);
    [
      "#batchPsdMethod", "#batchPsdSegment",
      "#batchPsdAggregate", "#batchPsdWindow", "#batchPsdNperseg",
      "#batchPsdBurgOrder", "#batchBurstStrategy", "#batchBurstTopK",
      "#batchBurstThreshold",
    ].forEach((selector) => {
      $(selector).addEventListener("change", updateBatchPsdControls);
      $(selector).addEventListener("input", updateBatchPsdControls);
    });
    updateBatchPsdControls();
    resumeActiveBatchJob();
  } catch (e) {
    $("#batchStatus").textContent = "批量文件加载失败：" + e.message;
  }
}

function updateBatchPsdControls() {
  const method = $("#batchPsdMethod").value;
  const isWelch = method === "welch";
  const isSpectralWindow = method === "welch" || method === "periodogram";
  const burstMode = $("#batchBurstStrategy").value;
  $("#batchPsdWindow").disabled = !isSpectralWindow;
  $("#batchPsdNperseg").disabled = !isWelch;
  $("#batchPsdBurgOrder").disabled = method !== "burg";
  $("#batchBurstTopK").disabled = burstMode !== "topk";
  $("#batchBurstThreshold").disabled = burstMode !== "threshold";
  ["#batchPsdWindow", "#batchPsdNperseg", "#batchPsdBurgOrder"].forEach((selector) => {
    const select = $(selector);
    if (select && select._enhancedSync) select._enhancedSync();
  });
  const help = {
    welch: "Welch：分段加窗平均，方差较低，适合常规底噪与泄漏对比。每段点数和窗函数生效。",
    periodogram: "周期图：整段一次估计，频率分辨率高但谱线毛刺明显。窗函数生效，每段点数不适用。",
    multitaper: "多窗谱：自动使用 DPSS（NW=3.5，K=5）多窗平均，频谱泄漏较小；窗函数和分段点数不适用。",
    burg: "Burg AR：参数化谱，阶数越高峰越尖，也更易出现虚假峰；窗函数和分段点数不适用。",
  };
  const burst = burstMode === "topk"
    ? "Top-" + ($("#batchBurstTopK").value || "3") + " RMS"
    : (burstMode === "threshold" ? "RMS 阈值" : "不单独对比");
  const aggregate = $("#batchPsdAggregate").selectedOptions[0].textContent;
  $("#batchPsdMethodHelp").textContent = (help[method] || "") +
    " 当前：AIN1 · " +
    $("#batchPsdSegment").value + " s/段 · " + aggregate + " · 爆发段 " + burst + "。";
}

function initPsd() {
  const burst = $("#psdBurst");
  const thr = $("#psdBurstThreshold");
  if (!burst || !thr) return;
  document.querySelectorAll("#psdCard select").forEach(enhanceNativeSelect);
  thr.disabled = true;
  burst.addEventListener("change", () => {
    thr.disabled = !burst.checked;
  });
  $("#psdRunBtn").addEventListener("click", runPsd);
}

function initCoherence() {
  if (!$("#coherenceCard")) return;
  document.querySelectorAll("#coherenceCard select").forEach(enhanceNativeSelect);
  $("#coherenceRunBtn").addEventListener("click", runCoherence);
}

function enhanceNativeSelect(select, config) {
  if (select.dataset.enhanced === "true") return;
  config = config || {};
  select.dataset.enhanced = "true";
  const field = select.parentElement;
  const fieldLabel = field ? field.querySelector("label") : null;
  const labelText = config.label ||
    (fieldLabel ? fieldLabel.textContent.trim() : "请选择");
  const wrapper = document.createElement("div");
  wrapper.className = "enhanced-select";
  if (config.compact) wrapper.classList.add("is-compact");
  select.parentNode.insertBefore(wrapper, select);
  wrapper.appendChild(select);
  select.classList.add("enhanced-select-native");
  select.tabIndex = -1;
  select.setAttribute("aria-hidden", "true");

  const trigger = document.createElement("button");
  trigger.type = "button";
  trigger.className = "enhanced-select-trigger";
  trigger.setAttribute("aria-haspopup", "listbox");
  trigger.setAttribute("aria-expanded", "false");
  trigger.setAttribute("aria-label", labelText);
  trigger.innerHTML =
    '<span class="enhanced-select-value"></span><span class="enhanced-select-caret">⌄</span>';
  const valueNode = trigger.querySelector(".enhanced-select-value");

  const menu = document.createElement("div");
  menu.className = "enhanced-select-menu hidden";
  if (config.compact) menu.classList.add("is-compact-menu");
  menu.setAttribute("role", "listbox");
  menu.setAttribute("aria-label", labelText);
  const options = [];
  Array.from(select.options).forEach((nativeOption) => {
    const option = document.createElement("button");
    option.type = "button";
    option.className = "enhanced-select-option";
    option.setAttribute("role", "option");
    option.dataset.value = nativeOption.value;
    option.innerHTML = "<span></span><span class=\"enhanced-select-check\">✓</span>";
    option.firstElementChild.textContent = nativeOption.textContent;
    option.disabled = nativeOption.disabled;
    menu.appendChild(option);
    options.push(option);
  });
  if (select.title) {
    const note = document.createElement("div");
    note.className = "enhanced-select-note";
    note.textContent = select.title;
    menu.appendChild(note);
  }
  wrapper.appendChild(trigger);
  wrapper.appendChild(menu);

  function sync() {
    const selected = select.options[select.selectedIndex];
    valueNode.textContent = selected ? selected.textContent : "";
    options.forEach((option) => {
      const active = option.dataset.value === select.value;
      option.classList.toggle("is-selected", active);
      option.setAttribute("aria-selected", String(active));
    });
    trigger.disabled = select.disabled;
  }
  select._enhancedSync = sync;
  wrapper._enhancedMenu = menu;
  wrapper._enhancedTrigger = trigger;

  function close(returnFocus) {
    closeEnhancedSelect(wrapper);
    if (returnFocus) trigger.focus();
  }

  function open(preferLast) {
    document.querySelectorAll(".enhanced-select.is-open").forEach((other) => {
      if (other !== wrapper) closeEnhancedSelect(other);
    });
    menu.classList.remove("hidden");
    if (menu.parentElement !== document.body) document.body.appendChild(menu);
    menu.classList.add("is-portaled");
    wrapper.classList.add("is-open");
    trigger.setAttribute("aria-expanded", "true");
    const rect = trigger.getBoundingClientRect();
    const width = Math.min(Math.max(rect.width, 112), window.innerWidth - 16);
    const left = Math.max(8, Math.min(rect.left, window.innerWidth - width - 8));
    menu.style.width = width + "px";
    menu.style.left = left + "px";
    menu.style.top = rect.bottom + 6 + "px";
    const menuHeight = menu.offsetHeight;
    if (rect.bottom + 6 + menuHeight > window.innerHeight - 8) {
      menu.style.top = Math.max(8, rect.top - menuHeight - 6) + "px";
    }
    const selected = options.find((option) => option.dataset.value === select.value);
    const focusTarget = preferLast
      ? options[options.length - 1]
      : (selected || options[0]);
    if (focusTarget) focusTarget.focus();
  }

  function choose(value) {
    select.value = value;
    sync();
    select.dispatchEvent(new Event("change", { bubbles: true }));
    close(true);
  }

  trigger.addEventListener("click", (event) => {
    event.stopPropagation();
    if (wrapper.classList.contains("is-open")) close(true);
    else open(false);
  });
  trigger.addEventListener("keydown", (event) => {
    if (["Enter", " ", "ArrowDown", "ArrowUp"].indexOf(event.key) >= 0) {
      event.preventDefault();
      open(event.key === "ArrowUp");
    } else if (event.key === "Escape") {
      close(true);
    }
  });
  options.forEach((option, index) => {
    option.addEventListener("click", (event) => {
      event.stopPropagation();
      choose(option.dataset.value);
    });
    option.addEventListener("keydown", (event) => {
      if (event.key === "Escape") {
        event.preventDefault();
        close(true);
      } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
        event.preventDefault();
        const delta = event.key === "ArrowDown" ? 1 : -1;
        options[(index + delta + options.length) % options.length].focus();
      } else if (event.key === "Home" || event.key === "End") {
        event.preventDefault();
        options[event.key === "Home" ? 0 : options.length - 1].focus();
      } else if (event.key === "Tab") {
        close(false);
      }
    });
  });
  if (!enhancedSelectDocumentBound) {
    enhancedSelectDocumentBound = true;
    document.addEventListener("click", (event) => {
      if (event.target.closest(".enhanced-select") ||
          event.target.closest(".enhanced-select-menu")) return;
      document.querySelectorAll(".enhanced-select.is-open")
        .forEach((other) => closeEnhancedSelect(other));
    });
    document.addEventListener("scroll", () => {
      document.querySelectorAll(".enhanced-select.is-open")
        .forEach((other) => closeEnhancedSelect(other));
    }, true);
    window.addEventListener("resize", () => {
      document.querySelectorAll(".enhanced-select.is-open")
        .forEach((other) => closeEnhancedSelect(other));
    });
  }
  select.addEventListener("change", sync);
  sync();
}

function closeEnhancedSelect(wrapper) {
  const menu = wrapper._enhancedMenu;
  const trigger = wrapper._enhancedTrigger;
  wrapper.classList.remove("is-open");
  if (trigger) trigger.setAttribute("aria-expanded", "false");
  if (!menu) return;
  menu.classList.add("hidden");
  menu.classList.remove("is-portaled");
  menu.style.removeProperty("top");
  menu.style.removeProperty("left");
  menu.style.removeProperty("width");
  if (menu.parentElement !== wrapper) wrapper.appendChild(menu);
}

async function initAi() {
  if (!$("#aiRunBtn")) return;
  $("#aiRunBtn").addEventListener("click", runAiAnalysis);
  $("#aiToggleBtn").addEventListener("click", toggleAiOutput);
  $("#aiStyle").addEventListener("change", () => {
    if (!$("#aiOutput").textContent.trim()) return;
    $("#aiOutput").classList.add("hidden");
    $("#aiResultToolbar").classList.add("hidden");
    $("#aiToggleBtn").classList.add("hidden");
    $("#aiCopyBtn").classList.add("hidden");
    $("#aiStatus").textContent = "解读风格已切换，请重新点击“分析当前结果”。";
  });
  $("#aiCopyBtn").addEventListener("click", () => {
    const text = $("#aiOutput").textContent || "";
    if (!text) return;
    navigator.clipboard.writeText(text).then(() => {
      $("#aiStatus").textContent = "分析已复制到剪贴板。";
    }).catch(() => {
      $("#aiStatus").textContent = "复制失败，请手动选择文本。";
    });
  });
  refreshAiSourceOptions();
  try {
    const info = await jsonGet("api/ai/status");
    const pill = $("#aiConfigStatus");
    if (info.configured) {
      pill.textContent = "已配置 · " + info.model;
      pill.className = "pill pill-ok";
      $("#aiStatus").textContent = "选择分析对象后，可让 AI 解读当前结果。";
    } else {
      pill.textContent = "未配置";
      pill.className = "pill pill-err";
      $("#aiStatus").textContent =
        "后端未设置 VIBRO_AI_API_KEY，接口已保留但暂时不能调用。";
    }
  } catch (e) {
    $("#aiConfigStatus").textContent = "状态读取失败";
    $("#aiConfigStatus").className = "pill pill-err";
    $("#aiStatus").textContent = e.message;
  }
}

function setAiOutputCollapsed(collapsed) {
  const output = $("#aiOutput");
  const toggle = $("#aiToggleBtn");
  output.classList.toggle("hidden", collapsed);
  toggle.textContent = collapsed ? "展开分析" : "收起分析";
  toggle.setAttribute("aria-expanded", String(!collapsed));
}

function toggleAiOutput() {
  if (!$("#aiOutput").textContent.trim()) return;
  const isVisible = !$("#aiOutput").classList.contains("hidden");
  setAiOutputCollapsed(isVisible);
}

function markAiResult(kind) {
  state.aiUpdated[kind] = Date.now();
  if (!$("#aiSource")) return;
  refreshAiSourceOptions();
  $("#aiOutput").classList.add("hidden");
  $("#aiResultToolbar").classList.add("hidden");
  $("#aiToggleBtn").classList.add("hidden");
  $("#aiCopyBtn").classList.add("hidden");
  $("#aiStatus").textContent = "检测到新的结果，可以进行 AI 解读。";
}

function refreshAiSourceOptions() {
  const ready = {
    algorithm: !!state.lastResult,
    psd: !!state.lastPsd,
    batch: !!state.batchPayload,
  };
  ["algorithm", "psd", "batch"].forEach((kind) => {
    const opt = $("#aiSource").querySelector('option[value="' + kind + '"]');
    if (opt) opt.disabled = !ready[kind];
  });
  const names = { algorithm: "算法结果", psd: "PSD 结果", batch: "批量结果" };
  const available = Object.keys(ready).filter((kind) => ready[kind]);
  const latest = available.sort(
    (a, b) => state.aiUpdated[b] - state.aiUpdated[a]
  )[0];
  const auto = $("#aiSource").querySelector('option[value="auto"]');
  auto.textContent = latest
    ? "自动（最近：" + names[latest] + "）"
    : "自动（暂无结果）";
  const selected = $("#aiSource").value;
  if (selected !== "auto" && !ready[selected]) $("#aiSource").value = "auto";
}

function sampleArray(values, maxPoints) {
  const arr = values || [];
  const limit = maxPoints || 140;
  if (arr.length <= limit) return arr;
  const out = [];
  const step = (arr.length - 1) / (limit - 1);
  for (let i = 0; i < limit; i++) {
    out.push(arr[Math.round(i * step)]);
  }
  return out;
}

function sampleSeriesXY(xValues, yValues, maxPoints) {
  const x = xValues || [];
  const y = yValues || [];
  const n = Math.min(x.length, y.length);
  const limit = maxPoints || 280;
  if (n <= limit) {
    return { x: x.slice(0, n), y: y.slice(0, n), points: n };
  }
  const bucketCount = Math.max(2, Math.floor((limit - 4) / 2));
  const picked = new Set([0, n - 1]);
  let globalMax = null;
  let globalMin = null;
  for (let i = 0; i < n; i++) {
    if (globalMax === null || y[i] > y[globalMax]) globalMax = i;
    if (globalMin === null || y[i] < y[globalMin]) globalMin = i;
  }
  picked.add(globalMax);
  picked.add(globalMin);
  for (let b = 0; b < bucketCount; b++) {
    const lo = Math.floor(b * n / bucketCount);
    const hi = Math.max(lo + 1, Math.floor((b + 1) * n / bucketCount));
    let maxI = lo;
    let minI = lo;
    for (let i = lo + 1; i < hi; i++) {
      if (y[i] > y[maxI]) maxI = i;
      if (y[i] < y[minI]) minI = i;
    }
    picked.add(maxI);
    picked.add(minI);
  }
  const idx = Array.from(picked).sort((a, b) => a - b);
  return {
    x: idx.map((i) => x[i]),
    y: idx.map((i) => y[i]),
    points: idx.length,
  };
}

function compactSeries(series) {
  return (series || []).map((item) => {
    const sampled = sampleSeriesXY(item.x, item.y, 280);
    const xs = item.x || [];
    const ys = item.y || [];
    let maxI = 0;
    for (let i = 1; i < ys.length; i++) {
      if (ys[i] > ys[maxI]) maxI = i;
    }
    return {
      name: item.name,
      xlabel: item.xlabel,
      ylabel: item.ylabel,
      points: xs.length,
      sampled_points: sampled.points,
      sample_note: "按区间最大值/最小值保留峰谷，x/y 顺序对应",
      peak: ys.length ? { x: xs[maxI], y: ys[maxI] } : null,
      x: sampled.x,
      y: sampled.y,
    };
  });
}

function compactPlot(plot) {
  if (!plot) return null;
  const out = {
    kind: plot.kind,
    summary: plot.summary || [],
    text: plot.text || "",
    columns: plot.columns || [],
    rows: (plot.rows || []).slice(0, 80),
    series: compactSeries(plot.series),
    xlabel: plot.xlabel,
    ylabel: plot.ylabel,
  };
  if (plot.extent) out.extent = plot.extent;
  return out;
}

function resolveAiSource() {
  const selected = $("#aiSource").value;
  if (selected !== "auto") return selected;
  const candidates = ["algorithm", "psd", "batch"].filter(
    (kind) => state.aiUpdated[kind] > 0
  );
  if (!candidates.length) throw new Error("还没有可分析的结果，请先运行算法、PSD 或批量对比。");
  candidates.sort((a, b) => state.aiUpdated[b] - state.aiUpdated[a]);
  return candidates[0];
}

function buildAiContext(source) {
  const base = {
    source: source,
    generated_at: new Date().toISOString(),
    signal: currentSignalConfig(),
  };
  if (source === "algorithm") {
    if (!state.lastResult) throw new Error("没有当前算法结果。");
    return {
      ...base,
      type: "algorithm_result",
      function: state.lastResult.function,
      algorithm: state.lastResult.title,
      label: state.lastResult.label,
      fs_hz: state.lastResult.fs,
      points: state.lastResult.n,
      elapsed_ms: state.lastResult.elapsed_ms,
      parameters: collectParams(),
      result: compactPlot(state.lastResult.plot),
    };
  }
  if (source === "psd") {
    if (!state.lastPsd) throw new Error("没有 PSD 分析结果。");
    return {
      ...base,
      type: "psd_result",
      request: state.lastPsdRequest,
      channel: state.lastPsd.channel,
      segment_s: state.lastPsd.segment_s,
      aggregate: state.lastPsd.aggregate,
      burst_mode: state.lastPsd.burst_mode,
      segments_total: state.lastPsd.n_segments,
      segments_used: state.lastPsd.n_used,
      summary: state.lastPsd.summary || [],
      series: compactSeries(state.lastPsd.series),
    };
  }
  if (source === "batch") {
    const data = state.batchPayload;
    if (!data) throw new Error("没有批量对比结果。");
    return {
      ...base,
      type: "batch_comparison",
      channel: data.channel,
      segment_s: data.segment_s,
      aggregate: data.aggregate_label,
      psd_method: data.psd_method_label,
      snr_method: data.snr_method,
      burst_strategy: data.burst_strategy,
      burst_top_k: data.burst_top_k,
      burst_threshold: data.burst_threshold,
      labels: data.labels,
      summary: data.summary,
      file_metrics: data.rows,
      classifier: data.classifier,
      rms_series: (data.plots.rms_series || []).map((item) => {
        const sampled = sampleSeriesXY(item.t, item.rms, 120);
        return {
          path: item.path,
          label: item.label,
          t: sampled.x,
          rms: sampled.y,
          sampled_points: sampled.points,
          sample_note: "重叠滑动 RMS，按区间最大值/最小值保留峰谷，t/rms 顺序对应",
          burst_segments: item.n_burst,
        };
      }),
      plots: {
        psd: compactPlot(data.plots.psd_compare),
        cepstrum: compactPlot(data.plots.cepstrum_compare),
        envelope_cepstrum: compactPlot(data.plots.envelope_cepstrum_compare),
        burst_psd: compactPlot(data.plots.burst_compare),
        envelope: compactPlot(data.plots.envelope_compare),
      },
    };
  }
  throw new Error("未知分析对象。");
}

async function runAiAnalysis() {
  const btn = $("#aiRunBtn");
  let source;
  let context;
  try {
    source = resolveAiSource();
    context = buildAiContext(source);
  } catch (e) {
    $("#aiStatus").textContent = e.message;
    return;
  }
  btn.disabled = true;
  btn.textContent = "分析中…";
  $("#aiStatus").textContent = "正在把当前结果摘要发送给后端配置的 AI…";
  $("#aiOutput").classList.add("hidden");
  $("#aiResultToolbar").classList.add("hidden");
  $("#aiToggleBtn").classList.add("hidden");
  $("#aiCopyBtn").classList.add("hidden");
  try {
    const data = await jsonPost("api/ai/analyze", {
      context: context,
      question: $("#aiQuestion").value,
      style: $("#aiStyle").value,
    });
    if (!data.ok) throw new Error(data.error || "AI 分析失败");
    $("#aiOutput").textContent = data.text;
    setAiOutputCollapsed(false);
    $("#aiResultToolbar").classList.remove("hidden");
    $("#aiToggleBtn").classList.remove("hidden");
    $("#aiCopyBtn").classList.remove("hidden");
    const styleName = $("#aiStyle").selectedOptions[0].textContent;
    $("#aiStatus").textContent = "分析完成 · " + styleName +
      " · " + (data.model || "");
  } catch (e) {
    $("#aiStatus").textContent = "AI 分析失败：" + e.message;
  } finally {
    btn.disabled = false;
    btn.textContent = "分析当前结果";
  }
}

async function runPsd() {
  const signal = currentSignalConfig();
  if (!signal || (signal.type !== "csv" && signal.type !== "upload")) {
    $("#psdStatus").textContent = "请先在左侧选择本地数据或上传文件。";
    return;
  }
  const methods = [$("#psdMethod").value];
  const m2 = $("#psdMethod2").value;
  if (m2 && methods.indexOf(m2) < 0) methods.push(m2);
  const params = {
    channel: $("#psdChannel").value,
    segment_s: parseFloat($("#psdSegment").value),
    methods: methods,
    aggregate: $("#psdAggregate").value,
    nperseg: parseInt($("#psdNperseg").value, 10),
    window: $("#psdWindow").value,
    burg_order: parseInt($("#psdBurgOrder").value, 10),
    burst_mode: $("#psdBurst").checked,
    burst_threshold: $("#psdBurstThreshold").value === ""
      ? null : parseFloat($("#psdBurstThreshold").value),
  };
  const btn = $("#psdRunBtn");
  btn.disabled = true;
  btn.textContent = "计算中…";
  $("#psdStatus").textContent = "按整文件分段计算，可能需要几秒到几十秒…";
  $("#psdSummary").textContent = "";
  $("#psdChartWrap").innerHTML = "";
  try {
    const data = await jsonPost("api/psd", { signal: signal, params: params });
    if (!data.ok) throw new Error(data.error || "未知错误");
    state.lastPsd = data;
    state.lastPsdRequest = { signal: signal, params: params };
    markAiResult("psd");
    renderPsd(data);
    $("#psdStatus").textContent = "完成：" + data.n_segments + " 段，使用 " + data.n_used + " 段";
  } catch (e) {
    $("#psdStatus").textContent = "PSD 计算失败：" + e.message;
  } finally {
    btn.disabled = false;
    btn.textContent = "运行 PSD";
  }
}

function renderPsd(data) {
  $("#psdSummary").innerHTML = (data.summary || []).join("<br>");
  const wrap = $("#psdChartWrap");
  wrap.innerHTML = "";
  const canvas = document.createElement("canvas");
  wrap.appendChild(canvas);
  drawLine(canvas, data.series || [], null, 360, true, true, true);
  const toolbar = document.createElement("div");
  toolbar.className = "plot-toolbar";
  const hint = document.createElement("span");
  hint.className = "plot-hint";
  hint.textContent = "滚轮缩放横轴 · Shift+滚轮缩放纵轴 · 拖动平移 · 双击复位";
  const reset = document.createElement("button");
  reset.type = "button";
  reset.className = "mini-btn";
  reset.textContent = "复位";
  reset.addEventListener("click", () => {
    const chart = canvas._chart;
    if (!chart) return;
    chart.view = { min: chart.dataMin, max: chart.dataMax };
    chart.yView = null;
    chart.hover = null;
    renderLineChart(canvas);
  });
  const exp = document.createElement("button");
  exp.type = "button";
  exp.className = "mini-btn";
  exp.textContent = "导出 PNG";
  exp.addEventListener("click", () => downloadDataUrl(canvas.toDataURL("image/png"), "psd_compare.png"));
  toolbar.appendChild(hint);
  toolbar.appendChild(reset);
  toolbar.appendChild(exp);
  wrap.appendChild(toolbar);
}

async function runCoherence() {
  const signal = currentSignalConfig();
  if (!signal || (signal.type !== "csv" && signal.type !== "upload")) {
    $("#coherenceStatus").textContent = "请先在左侧选择本地数据或上传文件。";
    return;
  }
  const params = {
    segment_s: parseFloat($("#coherenceSegment").value),
    nperseg: parseInt($("#coherenceNperseg").value, 10),
    window: $("#coherenceWindow").value,
    aggregate: $("#coherenceAggregate").value,
    coherence_threshold: parseFloat($("#coherenceThreshold").value),
  };
  const btn = $("#coherenceRunBtn");
  btn.disabled = true;
  btn.textContent = "计算中…";
  $("#coherenceStatus").textContent = "读取 AIN1/AIN2 并分段计算相干性，请稍候…";
  $("#coherenceSummary").textContent = "";
  $("#coherenceChartWrap").innerHTML = "";
  try {
    const data = await jsonPost("api/coherence", { signal: signal, params: params });
    if (!data.ok) throw new Error(data.error || "未知错误");
    state.lastCoherence = data;
    state.lastCoherenceRequest = { signal: signal, params: params };
    renderCoherence(data);
    $("#coherenceStatus").textContent =
      "完成：AIN1 × AIN2 · " + data.n_segments + " 段 · " +
      (data.window || "") + " 窗 · nperseg " + data.nperseg;
  } catch (e) {
    $("#coherenceStatus").textContent = "相干分析失败：" + e.message;
  } finally {
    btn.disabled = false;
    btn.textContent = "运行相干分析";
  }
}

function renderCoherence(data) {
  $("#coherenceSummary").innerHTML = (data.summary || []).join("<br>");
  const wrap = $("#coherenceChartWrap");
  wrap.innerHTML = "";
  const grid = document.createElement("div");
  grid.className = "batch-charts";
  wrap.appendChild(grid);
  const series = data.series || [];
  appendCoherenceChart(
    grid,
    "幅值平方相干 γ²",
    "范围 0–1；越接近 1 表示 AIN1 与 AIN2 在该频率具有稳定线性共同成分。",
    series[0],
    false,
    "coherence_msc.png",
    { lo: 0, hi: 1 }
  );
  appendCoherenceChart(
    grid,
    "互谱相位差",
    "AIN2 相对 AIN1 的相位角；仅在 γ² 较高的频段具有解释意义。",
    series[1],
    false,
    "coherence_phase.png",
    { lo: -180, hi: 180 }
  );
  appendCoherenceChart(
    grid,
    "相干输出功率（AIN2）",
    "Pyy·γ²，表示 AIN2 中可由 AIN1 线性解释的功率部分；纵轴对数。",
    series[2],
    true,
    "coherence_output_psd.png",
    null
  );
}

function appendCoherenceChart(container, title, note, series, yLog, filename, fixedY) {
  const card = document.createElement("div");
  card.className = "batch-chart-card";
  const head = document.createElement("h3");
  head.textContent = title;
  card.appendChild(head);
  const desc = document.createElement("p");
  desc.className = "hint";
  desc.textContent = note;
  card.appendChild(desc);
  if (!series || !series.x || !series.x.length) {
    const empty = document.createElement("p");
    empty.className = "hint";
    empty.textContent = "没有可绘制的数据。";
    card.appendChild(empty);
    container.appendChild(card);
    return;
  }
  const canvas = document.createElement("canvas");
  card.appendChild(canvas);
  drawLine(canvas, [series], null, 330, yLog, true, true, title, fixedY);
  const toolbar = document.createElement("div");
  toolbar.className = "plot-toolbar";
  const hint = document.createElement("span");
  hint.className = "plot-hint";
  hint.textContent = "滚轮缩放横轴 · Shift+滚轮缩放纵轴 · 拖动平移 · 双击复位";
  const reset = document.createElement("button");
  reset.type = "button";
  reset.className = "mini-btn";
  reset.textContent = "复位";
  reset.addEventListener("click", () => {
    const chart = canvas._chart;
    if (!chart) return;
    chart.view = { min: chart.dataMin, max: chart.dataMax };
    chart.yView = null;
    chart.hover = null;
    renderLineChart(canvas);
  });
  const exp = document.createElement("button");
  exp.type = "button";
  exp.className = "mini-btn";
  exp.textContent = "导出 PNG";
  exp.addEventListener("click", () => {
    downloadDataUrl(canvas.toDataURL("image/png"), filename);
  });
  toolbar.appendChild(hint);
  toolbar.appendChild(reset);
  toolbar.appendChild(exp);
  card.appendChild(toolbar);
  container.appendChild(card);
}

function renderBatchFiles() {
  const box = $("#batchFiles");
  box.innerHTML = "";
  for (const item of state.batchItems) {
    const row = document.createElement("div");
    row.className = "batch-file";
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.checked = item.checked;
    cb.addEventListener("change", () => {
      item.checked = cb.checked;
      row.classList.toggle("is-picked", cb.checked);
      updateBatchFileSummary();
    });
    row.classList.toggle("is-picked", item.checked);
    const name = document.createElement("span");
    name.className = "bf-name";
    name.textContent = item.name || item.path;
    name.title = item.path;
    const sel = document.createElement("select");
    sel.className = "bf-label-select";
    for (const lab of BATCH_LABELS) {
      const opt = document.createElement("option");
      opt.value = lab;
      opt.textContent = lab;
      if (lab === item.label) opt.selected = true;
      sel.appendChild(opt);
    }
    if (BATCH_LABELS.indexOf(item.label) < 0) {
      const opt = document.createElement("option");
      opt.value = item.label;
      opt.textContent = item.label;
      opt.selected = true;
      sel.appendChild(opt);
    }
    sel.addEventListener("change", () => { item.label = sel.value; });
    const rm = document.createElement("button");
    rm.type = "button";
    rm.className = "mini-btn bf-remove";
    rm.textContent = "×";
    rm.title = "移除";
    rm.addEventListener("click", () => {
      state.batchItems = state.batchItems.filter((x) => x !== item);
      renderBatchFiles();
      renderBatchDatasets($("#batchSearch").value);
      updateBatchFileSummary();
    });
    row.addEventListener("click", (event) => {
      if (event.target.closest("input, select, button")) return;
      cb.checked = !cb.checked;
      item.checked = cb.checked;
      row.classList.toggle("is-picked", cb.checked);
      updateBatchFileSummary();
    });
    row.appendChild(cb);
    row.appendChild(name);
    row.appendChild(sel);
    row.appendChild(rm);
    box.appendChild(row);
    enhanceNativeSelect(sel, { compact: true, label: "文件标签" });
  }
  updateBatchFileSummary();
}

function updateBatchFileSummary() {
  const total = state.batchItems.length;
  const checked = state.batchItems.filter((item) => item.checked).length;
  const target = $("#batchFileSummary");
  if (!target) return;
  target.innerHTML = "对比列表：<strong>" + total + "</strong> 个文件 · 已勾选参与分析：<strong>" +
    checked + "</strong> 个";
}

function inferBatchLabel(path) {
  if (path.indexOf("不泄露") >= 0) return "不泄露";
  if (path.indexOf("泄漏") >= 0) return "泄漏";
  if (path.indexOf("安静") >= 0) return "底噪";
  if (path.indexOf("敲击") >= 0) return "敲击";
  if (path.indexOf("底噪") >= 0) return "底噪";
  if (path.indexOf("漏") >= 0 || path.indexOf("放") >= 0) return "泄漏";
  if (path.indexOf("稳压") >= 0) return "正常";
  return "未标注";
}

function populateBatchSources() {
  const sel = $("#batchSource");
  if (!sel) return;
  const counts = new Map();
  for (const dataset of state.batchDatasets) {
    const id = dataset.source || "local";
    const item = counts.get(id) || {
      id: id,
      name: dataset.source_name || "项目数据",
      count: 0,
    };
    item.count += 1;
    counts.set(id, item);
  }
  sel.innerHTML = "";
  const all = document.createElement("option");
  all.value = "";
  all.textContent = "全部数据源（" + state.batchDatasets.length + "）";
  sel.appendChild(all);
  for (const source of counts.values()) {
    const opt = document.createElement("option");
    opt.value = source.id;
    opt.textContent = source.name + "（" + source.count + "）";
    sel.appendChild(opt);
  }
}

function renderBatchDatasets(filter) {
  const box = $("#batchDataset");
  box.innerHTML = "";
  const kw = (filter || "").toLowerCase();
  const source = $("#batchSource") ? $("#batchSource").value : "";
  const used = new Set(state.batchItems.map((x) => x.path));
  const list = state.batchDatasets.filter((d) => {
    if (used.has(d.path) || (source && d.source !== source)) return false;
    return !kw || datasetDisplayPath(d).toLowerCase().includes(kw);
  });
  state.batchVisiblePaths = list.map((d) => d.path);
  for (const d of list) {
    const row = document.createElement("div");
    row.className = "batch-picker-row";
    row.dataset.path = d.path;
    row.classList.toggle("is-picked", state.batchPicked.has(d.path));
    row.title = datasetDisplayPath(d);
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.checked = state.batchPicked.has(d.path);
    cb.addEventListener("change", () => {
      if (cb.checked) state.batchPicked.add(d.path);
      else state.batchPicked.delete(d.path);
      row.classList.toggle("is-picked", cb.checked);
      updateBatchPickerSelection();
    });
    row.addEventListener("click", (event) => {
      if (event.target === cb) return;
      cb.checked = !cb.checked;
      cb.dispatchEvent(new Event("change", { bubbles: true }));
    });
    const name = document.createElement("span");
    name.className = "batch-picker-name";
    name.textContent = datasetDisplayPath(d);
    const size = document.createElement("span");
    size.className = "batch-picker-size";
    size.textContent = formatBytes(d.size);
    row.appendChild(cb);
    row.appendChild(name);
    row.appendChild(size);
    box.appendChild(row);
  }
  if (!list.length) {
    const empty = document.createElement("div");
    empty.className = "batch-picker-empty";
    empty.textContent = "没有可添加的文件";
    box.appendChild(empty);
  }
  updateBatchPickerSelection();
}

function formatBytes(bytes) {
  const value = Number(bytes);
  if (!isFinite(value) || value <= 0) return "";
  if (value >= 1024 * 1024 * 1024) return (value / (1024 * 1024 * 1024)).toFixed(1) + " GB";
  if (value >= 1024 * 1024) return (value / (1024 * 1024)).toFixed(1) + " MB";
  if (value >= 1024) return (value / 1024).toFixed(1) + " KB";
  return value + " B";
}

function updateBatchPickerSelection() {
  const count = state.batchPicked.size;
  $("#batchDatasetCount").textContent = count
    ? "已勾选 " + count + " 个文件"
    : "尚未勾选文件";
  $("#batchAddBtn").disabled = count === 0;
  $("#batchAddBtn").textContent = count
    ? "添加选中文件（" + count + "）"
    : "添加选中文件";
}

function selectAllVisibleBatchFiles() {
  for (const path of state.batchVisiblePaths) state.batchPicked.add(path);
  renderBatchDatasets($("#batchSearch").value);
}

function clearBatchSelection() {
  state.batchPicked.clear();
  renderBatchDatasets($("#batchSearch").value);
}

function addBatchFiles() {
  document.querySelectorAll("#batchDataset input:checked").forEach((cb) => {
    const row = cb.closest(".batch-picker-row");
    if (row && row.dataset.path) state.batchPicked.add(row.dataset.path);
  });
  const selected = Array.from(state.batchPicked);
  if (!selected.length) {
    $("#batchStatus").textContent = "请先勾选至少一个文件。";
    return;
  }
  const existing = new Set(state.batchItems.map((item) => item.path));
  const toAdd = selected.filter((path) => !existing.has(path));
  const labelChoice = $("#batchAddLabel").value;
  const datasetByPath = new Map(state.batchDatasets.map((d) => [d.path, d]));
  for (const path of toAdd) {
    const dataset = datasetByPath.get(path);
    const displayPath = dataset ? datasetDisplayPath(dataset) : path;
    state.batchItems.push({
      path: path,
      name: displayPath,
      label: labelChoice === "auto" ? inferBatchLabel(displayPath) : labelChoice,
      checked: true,
    });
  }
  state.batchPicked.clear();
  renderBatchFiles();
  renderBatchDatasets($("#batchSearch").value);
  $("#batchStatus").textContent = "本次添加 " + toAdd.length + " 个文件，当前列表共 " +
    state.batchItems.length + " 个文件。";
}

async function runBatch() {
  const items = state.batchItems
    .filter((x) => x.checked)
    .map((x) => ({ path: x.path, label: x.label }));
  if (!items.length) {
    $("#batchStatus").textContent = "请至少勾选一个文件。";
    return;
  }
  const btn = $("#batchRunBtn");
  btn.disabled = true;
  btn.textContent = "分析中…";
  $("#batchStatus").textContent = "正在分析 " + items.length + " 个文件…";
  startBatchTimer(items.length);
  try {
    const params = {};
    const mr = $("#batchMaxRows").value;
    const df = $("#batchDecimateFs").value;
    if (mr !== "") params.max_rows = parseInt(mr, 10);
    if (df !== "") params.decimate_fs = parseFloat(df);
    params.psd_method = $("#batchPsdMethod").value;
    params.window = $("#batchPsdWindow").value;
    params.nperseg = parseInt($("#batchPsdNperseg").value, 10);
    params.burg_order = parseInt($("#batchPsdBurgOrder").value, 10);
    params.channel = "AIN1";
    params.segment_s = parseFloat($("#batchPsdSegment").value);
    params.aggregate = $("#batchPsdAggregate").value;
    params.burst_strategy = $("#batchBurstStrategy").value;
    params.burst_top_k = parseInt($("#batchBurstTopK").value, 10);
    const burstThreshold = $("#batchBurstThreshold").value;
    params.burst_threshold = burstThreshold === "" ? null : parseFloat(burstThreshold);
    const started = await jsonPost("api/batch/jobs", { files: items, params });
    if (!started.ok || !started.job_id) {
      throw new Error(started.error || "后台任务创建失败");
    }
    rememberActiveBatchJob(started.job_id, items.length);
    await monitorBatchJob(started.job_id, items.length);
  } catch (e) {
    clearActiveBatchJob();
    stopBatchTimer("error", "分析未完成");
    $("#batchStatus").textContent = "批量分析失败：" + e.message;
  } finally {
    btn.disabled = false;
    btn.textContent = "运行批量对比";
  }
}

function formatBatchRuntime(ms) {
  const tenths = Math.max(0, Math.floor(ms / 100));
  const minutes = Math.floor(tenths / 600);
  const seconds = Math.floor((tenths % 600) / 10);
  return String(minutes).padStart(2, "0") + ":" +
    String(seconds).padStart(2, "0") + "." + (tenths % 10);
}

function paintBatchTimer(stateName, meta) {
  const box = $("#batchRuntime");
  const value = $("#batchRuntimeValue");
  const metaNode = $("#batchRuntimeMeta");
  if (box) box.dataset.state = stateName;
  if (value) value.textContent = formatBatchRuntime(
    batchTimer.startedAt ? Date.now() - batchTimer.startedAt : 0
  );
  if (metaNode) metaNode.textContent = meta;
}

function startBatchTimer(fileCount, startedAt) {
  if (batchTimer.handle) window.clearInterval(batchTimer.handle);
  batchTimer.startedAt = startedAt || Date.now();
  batchTimer.meta = "正在分析 " + fileCount + " 个文件";
  paintBatchTimer("running", batchTimer.meta);
  batchTimer.handle = window.setInterval(() => {
    paintBatchTimer("running", batchTimer.meta);
  }, 100);
}

function stopBatchTimer(resultState, meta) {
  if (batchTimer.handle) window.clearInterval(batchTimer.handle);
  batchTimer.handle = null;
  paintBatchTimer(resultState, "用时 " + formatBatchRuntime(
    Date.now() - batchTimer.startedAt
  ) + " · " + meta);
}

function batchBurstSuffix(data) {
  if (!data.burst_enabled) return "";
  if (data.burst_strategy === "topk") {
    return " · Top-" + data.burst_top_k + " 爆发段";
  }
  if (data.burst_threshold != null && data.burst_threshold !== "") {
    return " · RMS ≥ " + fmtNum(data.burst_threshold) + " 爆发段";
  }
  return " · 自动阈值爆发段";
}

function rememberActiveBatchJob(jobId, fileCount) {
  try {
    localStorage.setItem(BATCH_ACTIVE_JOB_KEY, JSON.stringify({
      jobId: jobId,
      fileCount: fileCount,
      startedAt: Date.now(),
    }));
  } catch (e) {
    /* 浏览器禁用 localStorage 时忽略。 */
  }
}

function clearActiveBatchJob() {
  try {
    localStorage.removeItem(BATCH_ACTIVE_JOB_KEY);
  } catch (e) {
    /* 浏览器禁用 localStorage 时忽略。 */
  }
}

function sleep(ms) {
  return new Promise((resolve) => window.setTimeout(resolve, ms));
}

async function monitorBatchJob(jobId, fileCount) {
  while (true) {
    const response = await jsonGet("api/batch/jobs/" + jobId);
    if (!response.ok || !response.job) {
      throw new Error(response.error || "无法读取任务状态");
    }
    const job = response.job;
    const completed = job.completed_files || 0;
    const failed = job.failed_files || 0;
    const finished = completed + failed;
    if (job.status === "failed") {
      throw new Error(job.error_message || "后台任务执行失败");
    }
    if (job.status === "completed" || job.status === "completed_with_errors") {
      const data = await jsonGet("api/batch/jobs/" + jobId + "/result");
      if (!data.ok) throw new Error(data.error || "结果读取失败");
      state.batchPayload = data;
      markAiResult("batch");
      renderBatch(data);
      const partial = job.status === "completed_with_errors" ||
        data.partial === true;
      $("#batchStatus").textContent = (partial ? "部分完成：" : "完成：") +
        data.rows.length + "/" + fileCount + " 个文件 · " +
        data.channel + " · " + fmtNum(data.segment_s) + " s/段 · " +
        data.aggregate_label + batchBurstSuffix(data) +
        (data.cache_hit ? " · 缓存命中" : "");
      stopBatchTimer(
        partial ? "error" : "success",
        data.rows.length + " 个文件" +
          (failed ? "，失败 " + failed + " 个" : "") +
          (data.cache_hit ? " · 缓存命中" : "")
      );
      $("#batchExportBtn").classList.remove("hidden");
      clearActiveBatchJob();
      return data;
    }
    batchTimer.meta = "后台分析中 · 已完成 " + finished + "/" + fileCount +
      (failed ? "，失败 " + failed : "");
    paintBatchTimer("running", batchTimer.meta);
    $("#batchStatus").textContent = "后台分析中：已完成 " + finished +
      "/" + fileCount + " 个文件" +
      (failed ? "，失败 " + failed + " 个" : "");
    await sleep(800);
  }
}

async function resumeActiveBatchJob() {
  let active = null;
  try {
    const raw = localStorage.getItem(BATCH_ACTIVE_JOB_KEY);
    active = raw ? JSON.parse(raw) : null;
  } catch (e) {
    active = null;
  }
  if (!active || !active.jobId) return;
  const btn = $("#batchRunBtn");
  btn.disabled = true;
  btn.textContent = "分析中…";
  startBatchTimer(active.fileCount || 0, active.startedAt || Date.now());
  try {
    await monitorBatchJob(active.jobId, active.fileCount || 0);
  } catch (e) {
    clearActiveBatchJob();
    stopBatchTimer("error", "任务已中断");
    $("#batchStatus").textContent = "后台任务状态读取失败：" + e.message;
  } finally {
    btn.disabled = false;
    btn.textContent = "运行批量对比";
  }
}

function batchLabelColor(label) {
  return {
    "不泄露": COLORS[0],
    "正常": COLORS[0],
    "底噪": COLORS[0],
    "泄漏": COLORS[3],
    "敲击": COLORS[3],
    "未标注": COLORS[2],
  }[label] || COLORS[1];
}

function makeBatchRmsPlot(data) {
  const items = data.plots.rms_series || [];
  const windowMs = data.rms_window_s ? data.rms_window_s * 1000 : 50;
  const groups = new Map();
  for (const item of items) {
    if (!item.t || !item.rms || item.t.length < 2) continue;
    if (!groups.has(item.label)) groups.set(item.label, []);
    groups.get(item.label).push(item);
  }
  const progress = Array.from({ length: 201 }, (_, i) => i * 0.5);
  const percentile = (values, p) => {
    if (!values.length) return NaN;
    const ordered = values.slice().sort((a, b) => a - b);
    const index = (ordered.length - 1) * p;
    const lo = Math.floor(index);
    const hi = Math.ceil(index);
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (index - lo);
  };
  const series = [];
  for (const [label, groupItems] of groups.entries()) {
    const color = batchLabelColor(label);
    const curves = groupItems.map((item) => {
      const t0 = item.t[0];
      const t1 = item.t[item.t.length - 1];
      const span = Math.max(t1 - t0, 1e-12);
      return progress.map((p) => {
        const target = t0 + span * p / 100;
        let index = 0;
        while (index < item.t.length - 2 && item.t[index + 1] < target) index += 1;
        const x0 = item.t[index], x1 = item.t[index + 1];
        const y0 = item.rms[index], y1 = item.rms[index + 1];
        const ratio = x1 === x0 ? 0 : (target - x0) / (x1 - x0);
        return Math.max(y0 + (y1 - y0) * ratio, 1e-30);
      });
    });
    const median = progress.map((_, i) => percentile(curves.map((row) => row[i]), 0.5));
    const q25 = progress.map((_, i) => percentile(curves.map((row) => row[i]), 0.25));
    const q75 = progress.map((_, i) => percentile(curves.map((row) => row[i]), 0.75));
    series.push({
      x: progress,
      y: median,
      name: label + " 中位数（n=" + groupItems.length + "）",
      xlabel: "文件进度（%，0=开始，100=结束）",
      ylabel: "滑动 RMS（" + data.channel + "）",
      color: color,
      width: 2.2,
      showPoints: false,
    });
    for (const [values, suffix] of [[q25, "P25"], [q75, "P75"]]) {
      series.push({
        x: progress,
        y: values,
        name: label + " " + suffix,
        xlabel: "文件进度（%，0=开始，100=结束）",
        ylabel: "滑动 RMS（" + data.channel + "）",
        color: color,
        width: 1,
        alpha: 0.55,
        dash: [4, 3],
        legend: false,
        showPoints: false,
      });
    }
  }
  return {
    series: series,
    note: "每条文件先按自身完整时长归一化到 0–100%。粗实线为组中位数，" +
      "同色虚线为 P25/P75；RMS 使用约 " + windowMs.toFixed(0) +
      " ms 重叠滑动窗计算，PSD 和爆发段仍按设定分段统计。",
    xLog: false,
  };
}

function renderBatch(data) {
  const keys = [
    ["rms", "RMS"], ["snr_db", "SNR dB"], ["kurtosis", "峭度"],
    ["env_peak_freq", "包络主峰 Hz"],
    ["e_0_1k", "0–1k %"], ["e_1_10k", "1–10k %"],
    ["e_10_100k", "10–100k %"], ["e_100_500k", "100–500k %"],
    ["wpt_energy_entropy", "WPT能量熵(均)"],
    ["wpt_energy_entropy_max", "WPT能量熵(最大)"],
    ["lmd_residual_ratio", "LMD残差比(均)"],
    ["lmd_residual_ratio_min", "LMD残差比(最小)"],
    ["lmd_ese_pf2_range", "LMD PF2熵跨度"],
    ["hht_marginal_entropy", "HHT 边际谱熵"],
    ["feature_windows", "全时段窗口数"],
    ["psd_isd_baseline", "PSD-ISD偏离"],
    ["log_psd_l2_baseline", "PSD-L2偏离"],
  ];
  const cols = ["标签", "文件数"].concat(keys.map((k) => k[1]));
  const rows = (data.summary || []).map((item) =>
    [item.label, item.files].concat(keys.map((k) => item[k[0]]))
  );
  const box = $("#batchSummary");
  box.innerHTML = "";
  renderTableInto("#batchSummary", cols, rows);

  const note = document.createElement("div");
  note.className = "algo-desc";
  if (data.classifier) {
    const c = data.classifier;
    let text = "单阈值分类器（" + (c.negative || "负类") + " vs " +
      (c.positive || "正类") + "）：LOO 准确率 " +
      (c.accuracy * 100).toFixed(1) + "%";
    if (c.rule) {
      text += "；规则：" + c.rule.feature + " <= " + fmtNum(c.rule.threshold) +
        " → " + c.rule.left + "，否则 → " + c.rule.right;
    }
    text += "（样本少，仅作流程演示）";
    note.textContent = text;
  }
  box.appendChild(note);

  const charts = $("#batchCharts");
  charts.innerHTML = "";
  const labels = data.labels || [];
  const psdLabel = data.psd_method_label || "Welch";
  $("#batchCompareNote").textContent = labels.length > 1
    ? "同图对比：" + labels.join(" vs ") + " · " + data.channel +
      " · " + fmtNum(data.segment_s) + " s/段 · " +
      data.aggregate_label + "聚合 · " + psdLabel +
      batchBurstSuffix(data)
    : "当前只有一个标签；至少设置两种标签后，两条曲线才会出现在同一坐标系中。";
  $("#batchCompareNote").textContent +=
    "；倒谱标记：实倒谱=原始信号，包络倒谱=Hilbert包络。";
  const segmentCounts = (data.plots.rms_series || []).map(
    (item) => item.segment_count || (item.segment_t || []).length
  );
  if (segmentCounts.length && Math.max.apply(null, segmentCounts) <= 1) {
    $("#batchCompareNote").textContent +=
      "；当前每文件只读出 1 个分段，若要观察 RMS 随时间变化，请增大“每文件最大行数”，或留空读取全部数据。";
  }
  const chartCards = [
    {
      title: "滑动 RMS 分组统计",
      plot: makeBatchRmsPlot(data),
    },
    {
      title: psdLabel + " PSD · " + data.aggregate_label,
      plot: data.plots.psd_compare,
    },
    {
      title: "实倒谱（原始信号） · 组中位数",
      plot: data.plots.cepstrum_compare,
    },
    {
      title: "包络倒谱（Hilbert包络） · 组中位数",
      plot: data.plots.envelope_cepstrum_compare,
    },
  ];
  if (data.burst_enabled && data.plots.burst_compare &&
      data.plots.burst_compare.series && data.plots.burst_compare.series.length) {
    const burstTitle = data.burst_strategy === "topk"
      ? "Top-" + data.burst_top_k + " RMS 爆发段 PSD"
      : (data.burst_threshold != null && data.burst_threshold !== ""
        ? "RMS ≥ " + fmtNum(data.burst_threshold) + " 爆发段 PSD"
        : "自动阈值爆发段 PSD");
    chartCards.push({
      title: burstTitle,
      plot: data.plots.burst_compare,
    });
  }
  chartCards.push({ title: "包络谱对比", plot: data.plots.envelope_compare });
  const circled = ["①", "②", "③", "④", "⑤", "⑥", "⑦"];
  chartCards.forEach((item, index) => {
    item.title = circled[index] + " " + item.title;
  });
  for (const item of chartCards) {
    appendBatchSpectrumChart(charts, item.title, item.plot);
  }

  $("#batchTable").innerHTML = "";
  const columns = data.columns.map((c) => c.label);
  const tableRows = data.rows.map((r) => data.columns.map((c) => r[c.key]));
  renderTableInto("#batchTable", columns, tableRows);
}

function appendBatchSpectrumChart(container, title, plot) {
  const card = document.createElement("div");
  card.className = "batch-chart-card";
  const head = document.createElement("h3");
  head.textContent = title;
  card.appendChild(head);
  if (!plot || !plot.series || !plot.series.length) {
    const empty = document.createElement("p");
    empty.className = "hint";
    empty.textContent = (plot && plot.note) || "没有可用于对比的数据。";
    card.appendChild(empty);
    container.appendChild(card);
    return;
  }
  const note = document.createElement("p");
  note.className = "hint";
  note.textContent = plot.note || "";
  card.appendChild(note);
  const canvas = document.createElement("canvas");
  card.appendChild(canvas);
  const series = plot.series.map((item) => ({
    ...item,
    color: item.color || batchLabelColor(item.name),
  }));
  const xLog = plot.xLog === undefined ? true : !!plot.xLog;
  drawLine(canvas, series, null, 360, true, true, xLog, title);
  const toolbar = document.createElement("div");
  toolbar.className = "plot-toolbar";
  const hint = document.createElement("span");
  hint.className = "plot-hint";
  hint.textContent = "滚轮缩放横轴 · Shift+滚轮缩放纵轴 · 拖动平移 · 双击复位";
  const reset = document.createElement("button");
  reset.type = "button";
  reset.className = "mini-btn";
  reset.textContent = "复位";
  reset.addEventListener("click", () => {
    const chart = canvas._chart;
    if (!chart) return;
    chart.view = { min: chart.dataMin, max: chart.dataMax };
    chart.yView = null;
    chart.hover = null;
    renderLineChart(canvas);
  });
  toolbar.appendChild(hint);
  toolbar.appendChild(reset);
  card.appendChild(toolbar);
  container.appendChild(card);
}

function drawGroupedBars(canvas, groups, series, title) {
  const { ctx, w, h } = fitCanvas(canvas, 260);
  const padL = 44, padR = 10, padT = 26, padB = 40;
  const pw = w - padL - padR, ph = h - padT - padB;
  ctx.fillStyle = PLOT_BG;
  ctx.fillRect(0, 0, w, h);
  let maxV = 1;
  for (const s of series) for (const v of s.values) maxV = Math.max(maxV, v);
  maxV *= 1.15;
  const ticks = niceTicks(0, maxV, 4);
  const ymax = Math.max(maxV, ticks[ticks.length - 1] || maxV);
  ctx.strokeStyle = GRID;
  ctx.fillStyle = AXIS;
  ctx.font = "11px 'Segoe UI', sans-serif";
  for (const t of ticks) {
    const Y = padT + (1 - t / ymax) * ph;
    ctx.beginPath(); ctx.moveTo(padL, Y); ctx.lineTo(padL + pw, Y); ctx.stroke();
    ctx.textAlign = "right";
    ctx.fillText(fmtNum(t), padL - 6, Y + 4);
  }
  const gW = pw / Math.max(1, groups.length);
  const bW = Math.max(4, gW * 0.72 / Math.max(1, series.length));
  series.forEach((s, si) => {
    ctx.fillStyle = COLORS[si % COLORS.length];
    s.values.forEach((v, gi) => {
      const x = padL + gi * gW + gW * 0.14 + si * bW;
      const y = padT + (1 - v / ymax) * ph;
      ctx.fillRect(x, y, Math.max(2, bW - 2), padT + ph - y);
    });
  });
  ctx.fillStyle = AXIS;
  ctx.textAlign = "center";
  groups.forEach((g, gi) => ctx.fillText(g, padL + (gi + 0.5) * gW, h - padB + 16));
  ctx.fillStyle = "#e7edf8";
  ctx.textAlign = "left";
  ctx.font = "12px 'Segoe UI', sans-serif";
  ctx.fillText(title || "", padL, 16);
  const legend = document.createElement("div");
  legend.className = "legend";
  series.forEach((s, i) => {
    const chip = document.createElement("span");
    chip.className = "chip";
    chip.innerHTML = '<span class="swatch" style="background:' + COLORS[i % COLORS.length] + '"></span>' + s.name;
    legend.appendChild(chip);
  });
  canvas.parentElement.appendChild(legend);
}

function drawCategoryBars(canvas, categories, values, labels, title) {
  const { ctx, w, h } = fitCanvas(canvas, 260);
  const padL = 44, padR = 10, padT = 26, padB = 64;
  const pw = w - padL - padR, ph = h - padT - padB;
  ctx.fillStyle = PLOT_BG;
  ctx.fillRect(0, 0, w, h);
  let maxV = 1;
  for (const v of values) maxV = Math.max(maxV, v);
  maxV *= 1.15;
  const ticks = niceTicks(0, maxV, 4);
  const ymax = Math.max(maxV, ticks[ticks.length - 1] || maxV);
  ctx.strokeStyle = GRID;
  ctx.fillStyle = AXIS;
  ctx.font = "11px 'Segoe UI', sans-serif";
  for (const t of ticks) {
    const Y = padT + (1 - t / ymax) * ph;
    ctx.beginPath(); ctx.moveTo(padL, Y); ctx.lineTo(padL + pw, Y); ctx.stroke();
    ctx.textAlign = "right";
    ctx.fillText(fmtNum(t), padL - 6, Y + 4);
  }
  const bw = pw / Math.max(1, categories.length);
  const colorMap = { "正常": COLORS[0], "泄漏": COLORS[1] };
  values.forEach((v, i) => {
    const x = padL + i * bw + bw * 0.15;
    const y = padT + (1 - v / ymax) * ph;
    ctx.fillStyle = colorMap[labels[i]] || COLORS[2];
    ctx.fillRect(x, y, bw * 0.7, padT + ph - y);
    ctx.save();
    ctx.translate(x + bw * 0.35, h - padB + 12);
    ctx.rotate(-Math.PI / 5);
    ctx.fillStyle = AXIS;
    ctx.textAlign = "right";
    ctx.font = "10px 'Segoe UI', sans-serif";
    ctx.fillText(categories[i], 0, 0);
    ctx.restore();
  });
  ctx.fillStyle = "#e7edf8";
  ctx.textAlign = "left";
  ctx.font = "12px 'Segoe UI', sans-serif";
  ctx.fillText(title || "", padL, 16);
  const legend = document.createElement("div");
  legend.className = "legend";
  ["正常", "泄漏"].forEach((lab, i) => {
    const chip = document.createElement("span");
    chip.className = "chip";
    chip.innerHTML = '<span class="swatch" style="background:' + COLORS[i] + '"></span>' + lab;
    legend.appendChild(chip);
  });
  canvas.parentElement.appendChild(legend);
}

function exportBatchCsv() {
  const data = state.batchPayload;
  if (!data) return;
  const cols = data.columns;
  const lines = [cols.map((c) => csvCell(c.label)).join(",")];
  for (const r of data.rows) {
    lines.push(cols.map((c) => csvCell(r[c.key])).join(","));
  }
  const blob = new Blob(["\ufeff" + lines.join("\r\n")], { type: "text/csv;charset=utf-8" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "批量特征对比.csv";
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(a.href);
}

function csvCell(v) {
  const s = v == null ? "" : String(v);
  return /[",\r\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
}

const HISTORY_KEY = "vibroacoustic.history";

function pushHistory(data) {
  if (!state.currentAlgo || !data || !data.plot) return;
  const entry = {
    runId: data.run_id || null,
    time: new Date().toLocaleTimeString("zh-CN", { hour12: false }),
    algoId: state.currentAlgo.id,
    title: state.currentAlgo.title,
    signal: currentSignalConfig(),
    signalLabel: data.label || "",
    params: collectParams(),
    elapsed: data.elapsed_ms,
    n: data.n,
    fs: data.fs,
    kind: data.plot.kind,
    summary: (data.plot.summary || []).slice(0, 2),
  };
  state.history.unshift(entry);
  if (state.history.length > 30) state.history.length = 30;
  saveHistory();
  renderHistory();
}

function historyFromDbRun(run) {
  const summary = run.summary || {};
  let time = run.created_at || "";
  const parsed = new Date(time);
  if (!isNaN(parsed.getTime())) {
    time = parsed.toLocaleTimeString("zh-CN", { hour12: false });
  } else {
    time = time.slice(11, 19);
  }
  return {
    runId: run.id,
    time: time,
    algoId: run.algorithm_id,
    title: summary.title || run.algorithm_id,
    signal: run.signal || {},
    signalLabel: run.signal_label || summary.signalLabel || "",
    params: run.params || {},
    elapsed: summary.elapsed != null ? summary.elapsed : run.duration_ms,
    n: summary.n,
    fs: summary.fs,
    kind: summary.kind,
    summary: (summary.summary || []).slice(0, 2),
  };
}

async function loadHistory() {
  let localHistory = [];
  try {
    const raw = localStorage.getItem(HISTORY_KEY);
    localHistory = raw ? JSON.parse(raw) : [];
  } catch (e) {
    localHistory = [];
  }
  try {
    const data = await jsonGet("api/runs?kind=algorithm&limit=30");
    const persisted = (data.runs || [])
      .filter((run) => run.status === "completed")
      .map(historyFromDbRun);
    const legacy = localHistory.filter((entry) => !entry.runId);
    state.history = persisted.concat(legacy).slice(0, 30);
  } catch (e) {
    state.history = localHistory;
  }
  saveHistory();
}

function saveHistory() {
  try {
    localStorage.setItem(HISTORY_KEY, JSON.stringify(state.history));
  } catch (e) {
    /* localStorage 不可用时忽略 */
  }
}

function renderHistory() {
  const box = $("#historyList");
  if (!box) return;
  if (!state.history.length) {
    box.innerHTML = '<div class="history-empty">还没有运行记录。运行一次算法后会出现在这里，可一键回放。</div>';
    return;
  }
  box.innerHTML = "";
  state.history.forEach((h, i) => {
    const item = document.createElement("div");
    item.className = "history-item";
    const main = document.createElement("div");
    main.className = "hi-main";
    const time = document.createElement("span");
    time.className = "hi-time";
    time.textContent = h.time;
    const title = document.createElement("span");
    title.className = "hi-title";
    title.textContent = h.title;
    const signal = document.createElement("span");
    signal.className = "hi-signal";
    signal.textContent = h.signalLabel || "";
    main.appendChild(time);
    main.appendChild(title);
    main.appendChild(signal);
    if (h.summary && h.summary[0]) {
      const sum = document.createElement("span");
      sum.className = "hi-summary";
      sum.textContent = h.summary[0];
      main.appendChild(sum);
    }
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "mini-btn";
    btn.textContent = "回放";
    btn.addEventListener("click", () => replayHistory(i));
    item.appendChild(main);
    item.appendChild(btn);
    box.appendChild(item);
  });
}

async function replayHistory(i) {
  const h = state.history[i];
  if (!h) return;
  const algo = state.algorithms.find((a) => a.id === h.algoId);
  if (!algo) {
    $("#historyList").innerHTML = '<div class="history-empty">该算法已不存在，无法回放。</div>';
    return;
  }
  state.currentSignal = { ...h.signal };
  if (state.currentSignal.type === "synthetic") {
    selectPreset(state.currentSignal.preset, true);
  } else {
    if (state.currentSignal.type === "csv") {
      const sel = $("#datasetSelect");
      const opt = sel ? Array.from(sel.options).find((o) => o.value === state.currentSignal.path) : null;
      if (opt) sel.value = state.currentSignal.path;
      $("#maxRows").value = h.signal.max_rows != null ? h.signal.max_rows : "";
      $("#decimateFs").value = h.signal.decimate_fs != null ? h.signal.decimate_fs : "";
    } else if (state.currentSignal.type === "upload") {
      $("#uploadMaxRows").value = h.signal.max_rows != null ? h.signal.max_rows : "";
      $("#uploadDecimateFs").value = h.signal.decimate_fs != null ? h.signal.decimate_fs : "";
    }
    if (h.signal.preprocess) $("#preprocessMode").value = h.signal.preprocess;
    updatePreprocessHint();
    updateBrief();
    refreshPreview();
  }
  selectAlgo(h.algoId);
  applyParams(h.params || {});
  await run(true);
}

function applyParams(values) {
  if (!state.currentAlgo) return;
  for (const p of state.currentAlgo.params || []) {
    const el = $("#p_" + p.name);
    if (!el) continue;
    const v = values[p.name];
    if (p.type === "bool") {
      el.checked = !!v;
    } else {
      el.value = (v === null || v === undefined) ? "" : String(v);
    }
  }
}

const PARAM_PRESET_KEY = "vibroacoustic.paramPresets";

async function loadParamPresets() {
  let localPresets = {};
  try {
    const raw = localStorage.getItem(PARAM_PRESET_KEY);
    localPresets = raw ? JSON.parse(raw) : {};
  } catch (e) {
    localPresets = {};
  }
  try {
    const data = await jsonGet("api/param-presets");
    const merged = {};
    for (const preset of data.presets || []) {
      if (!merged[preset.algorithm_id]) merged[preset.algorithm_id] = {};
      merged[preset.algorithm_id][preset.name] = preset.params || {};
    }
    // 将旧浏览器里的方案迁移到后端数据库，之后跨浏览器也能读取。
    for (const algorithmId of Object.keys(localPresets)) {
      const bucket = localPresets[algorithmId] || {};
      for (const name of Object.keys(bucket)) {
        if (merged[algorithmId] && merged[algorithmId][name]) continue;
        try {
          await jsonPost("api/param-presets", {
            algorithm_id: algorithmId,
            name: name,
            params: bucket[name],
          });
          if (!merged[algorithmId]) merged[algorithmId] = {};
          merged[algorithmId][name] = bucket[name];
        } catch (e) {
          /* 某个旧方案迁移失败不影响其余方案。 */
        }
      }
    }
    state.paramPresets = merged;
    saveParamPresets();
  } catch (e) {
    state.paramPresets = localPresets;
  }
}

function saveParamPresets() {
  try {
    localStorage.setItem(PARAM_PRESET_KEY, JSON.stringify(state.paramPresets));
  } catch (e) {
    /* localStorage 不可用时忽略 */
  }
}

function renderParamPresets() {
  const sel = $("#presetSelectAlgo");
  if (!sel) return;
  sel.innerHTML = "";
  if (!state.currentAlgo) return;
  const presets = state.paramPresets[state.currentAlgo.id] || {};
  const names = Object.keys(presets);
  if (!names.length) {
    const opt = document.createElement("option");
    opt.value = "";
    opt.textContent = "（无已保存方案）";
    opt.disabled = true;
    sel.appendChild(opt);
    return;
  }
  for (const name of names) {
    const opt = document.createElement("option");
    opt.value = name;
    opt.textContent = name;
    sel.appendChild(opt);
  }
}

async function saveParamPreset() {
  if (!state.currentAlgo) return;
  const name = $("#presetName").value.trim() || state.currentAlgo.title;
  const params = collectParams();
  try {
    const data = await jsonPost("api/param-presets", {
      algorithm_id: state.currentAlgo.id,
      name: name,
      params: params,
    });
    if (!data.ok) throw new Error(data.error || "保存失败");
  } catch (e) {
    $("#presetName").title = "保存到数据库失败：" + e.message;
    return;
  }
  const bucket = state.paramPresets[state.currentAlgo.id] || {};
  bucket[name] = params;
  state.paramPresets[state.currentAlgo.id] = bucket;
  saveParamPresets();
  renderParamPresets();
  $("#presetSelectAlgo").value = name;
  $("#presetName").title = "已保存到数据库";
}

function loadParamPreset() {
  if (!state.currentAlgo) return;
  const name = $("#presetSelectAlgo").value;
  const bucket = state.paramPresets[state.currentAlgo.id] || {};
  if (!name || !bucket[name]) return;
  applyParams(bucket[name]);
}

function exportPng() {
  const data = state.lastResult;
  if (data && data.plot && data.plot.kind === "pipeline" && data.plot.png) {
    downloadDataUrl(data.plot.png, "pipeline.png");
    return;
  }
  const canvas = $("#plotWrap canvas");
  if (canvas) {
    downloadDataUrl(canvas.toDataURL("image/png"), "result.png");
    return;
  }
  const img = $("#plotWrap img.pipeline-img");
  if (img && img.src) {
    downloadDataUrl(img.src, "pipeline.png");
    return;
  }
  $("#runStatus").textContent = "当前结果没有可导出的图片";
}

function exportData() {
  const data = state.lastResult;
  if (!data || !data.plot) return;
  const plot = data.plot;
  if (plot.kind === "table") {
    const cols = plot.columns || [];
    const lines = [cols.map(csvCell).join(",")];
    for (const row of plot.rows || []) lines.push(row.map(csvCell).join(","));
    downloadText("\ufeff" + lines.join("\r\n"), "result_table.csv", "text/csv;charset=utf-8");
  } else if (plot.kind === "pipeline" && plot.text) {
    downloadText(plot.text, "pipeline.txt", "text/plain;charset=utf-8");
  } else {
    downloadText(JSON.stringify(data, null, 2), "result.json", "application/json;charset=utf-8");
  }
}

function downloadText(text, filename, mime) {
  const blob = new Blob([text], { type: mime });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(a.href);
}

function downloadDataUrl(dataUrl, filename) {
  const a = document.createElement("a");
  a.href = dataUrl;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
}

function fitCanvas(canvas, cssH) {
  const dpr = window.devicePixelRatio || 1;
  const parent = canvas.parentElement;
  const parentWidth = parent ? parent.getBoundingClientRect().width : 0;
  const card = canvas.closest(".batch-chart-card");
  const fallbackWidth = card ? Math.max(240, card.clientWidth - 22) : 600;
  const w = Math.max(240, Math.floor(parentWidth || fallbackWidth));
  canvas.width = Math.round(w * dpr);
  canvas.height = Math.round(cssH * dpr);
  canvas.style.width = "100%";
  canvas.style.maxWidth = "100%";
  canvas.style.height = cssH + "px";
  canvas._renderWidth = w;
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  return { ctx, w, h: cssH };
}

function redrawCanvasForCurrentSize(canvas) {
  if (!canvas.isConnected) return false;
  const parent = canvas.parentElement;
  const width = Math.round(parent ? parent.getBoundingClientRect().width : 0);
  if (width < 120 || Math.abs(width - (canvas._renderWidth || 0)) < 1) return false;
  if (canvas._chart) {
    renderLineChart(canvas);
    return true;
  }
  if (typeof canvas._imageRedraw === "function") {
    canvas._imageRedraw();
    return true;
  }
  return false;
}

function scheduleCanvasReflow(canvas) {
  requestAnimationFrame(() => {
    requestAnimationFrame(() => redrawCanvasForCurrentSize(canvas));
  });
}

function installCanvasAutoResize(canvas) {
  if (!window.ResizeObserver || canvas._resizeObserver || !canvas.parentElement) return;
  let pending = null;
  const observer = new ResizeObserver(() => {
    if (!canvas.isConnected) {
      observer.disconnect();
      return;
    }
    if (pending !== null) cancelAnimationFrame(pending);
    pending = requestAnimationFrame(() => {
      pending = null;
      redrawCanvasForCurrentSize(canvas);
    });
  });
  observer.observe(canvas.parentElement);
  canvas._resizeObserver = observer;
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
    // 频率轴不为负，且上界不超过数据最大频率（Nyquist）
    const loFreq = (min <= step) ? 0 : lo;
    const hiFreq = max;
    const ticksF = [];
    for (let v = loFreq; v <= hiFreq + step * 1e-6; v += step) ticksF.push(v);
    return { lo: loFreq, hi: hiFreq, ticks: ticksF };
  }
  const ticks = [];
  for (let v = lo; v <= hi + step * 1e-6; v += step) ticks.push(v);
  return { lo, hi, ticks };
}

// 根据数据决定纵轴：log=true 时返回对数刻度（ticks 为 10 的指数），否则线性刻度
function yAxisFor(series, yLog) {
  if (yLog) {
    let logMin = Infinity, logMax = -Infinity;
    for (const s of series || []) {
      for (const v of s.y || []) {
        if (isFinite(v) && v > 0) {
          const l = Math.log10(v);
          if (l < logMin) logMin = l;
          if (l > logMax) logMax = l;
        }
      }
    }
    if (isFinite(logMin) && isFinite(logMax)) {
      const lo = Math.floor(logMin - 0.25);
      const hi = Math.ceil(logMax + 0.25);
      const ticks = [];
      for (let k = lo; k <= hi; k++) ticks.push(k);
      return { log: true, lo, hi, ticks };
    }
  }
  let ymin = Infinity, ymax = -Infinity;
  for (const s of series || []) {
    for (const v of s.y || []) {
      if (isFinite(v)) { ymin = Math.min(ymin, v); ymax = Math.max(ymax, v); }
    }
  }
  if (!isFinite(ymin)) { ymin = 0; ymax = 1; }
  if (ymin === ymax) { ymin -= 1; ymax += 1; }
  const a = axisTicks(ymin, ymax, false);
  return { log: false, lo: a.lo, hi: a.hi, ticks: a.ticks };
}

function drawLine(canvas, series, peaks, height, yLog, interactive, xLog, title, fixedY) {
  if (interactive !== false && !canvas._overlay) {
    const parent = canvas.parentElement;
    const wrap = document.createElement("div");
    wrap.className = "chart-stack";
    parent.replaceChild(wrap, canvas);
    wrap.appendChild(canvas);
    const overlay = document.createElement("canvas");
    overlay.className = "chart-overlay";
    wrap.appendChild(overlay);
    canvas._overlay = overlay;
  }
  canvas._chart = {
    series: series || [],
    peaks: peaks || null,
    height: height || 320,
    yLog: !!yLog,
    xLog: !!xLog,
    title: title || "",
    fixedY: fixedY || null,
    interactive: interactive !== false,
    view: null,
    hover: null,
    pointer: null,
    drag: null,
  };
  renderLineChart(canvas);
  if (canvas._chart.interactive) bindLineInteraction(canvas);
  installCanvasAutoResize(canvas);
  scheduleCanvasReflow(canvas);
}

function renderLineChart(canvas) {
  const chart = canvas._chart;
  if (!chart || !chart.series.length) return;
  const { ctx, w, h } = fitCanvas(canvas, chart.height);
  const padL = 56, padR = 38, padT = chart.title ? 38 : 14, padB = 36;
  const pw = w - padL - padR, ph = h - padT - padB;
  ctx.fillStyle = PLOT_BG;
  ctx.fillRect(0, 0, w, h);
  if (chart.title) {
    ctx.fillStyle = "#e7edf8";
    ctx.font = "600 13px 'Segoe UI', 'Microsoft YaHei', sans-serif";
    ctx.textAlign = "left";
    ctx.fillText(chart.title, padL, 21);
  }

  const txOf = (v) => chart.xLog ? (v > 0 ? Math.log10(v) : null) : v;
  let dataMin = Infinity, dataMax = -Infinity;
  for (const s of chart.series) {
    for (const v of s.x || []) {
      const t = txOf(v);
      if (t == null) continue;
      dataMin = Math.min(dataMin, t);
      dataMax = Math.max(dataMax, t);
    }
  }
  if (!isFinite(dataMin)) { dataMin = 0; dataMax = 1; }
  if (dataMax <= dataMin) dataMax = dataMin + 1;
  chart.dataMin = dataMin;
  chart.dataMax = dataMax;

  let yDataMin = Infinity, yDataMax = -Infinity;
  for (const s of chart.series) {
    for (const v of s.y || []) {
      if (!isFinite(v)) continue;
      const val = chart.yLog ? (v > 0 ? Math.log10(v) : null) : v;
      if (val == null) continue;
      yDataMin = Math.min(yDataMin, val);
      yDataMax = Math.max(yDataMax, val);
    }
  }
  if (!isFinite(yDataMin)) { yDataMin = 0; yDataMax = 1; }
  if (yDataMax <= yDataMin) yDataMax = yDataMin + 1;
  chart.yDataMin = yDataMin;
  chart.yDataMax = yDataMax;

  let view = chart.view;
  if (!view) view = { min: dataMin, max: dataMax };
  view.min = Math.max(dataMin, Math.min(view.min, dataMax));
  view.max = Math.max(dataMin, Math.min(view.max, dataMax));
  if (view.max - view.min < (dataMax - dataMin) * 1e-6) {
    view = { min: dataMin, max: dataMax };
  }
  chart.view = view;

  const filtered = chart.series.map((s) => {
    if (!s.x || !s.x.length) return { ...s, x: [], y: [] };
    let i0 = 0;
    while (i0 < s.x.length && txOf(s.x[i0]) < view.min) i0++;
    let i1 = s.x.length - 1;
    while (i1 >= 0 && txOf(s.x[i1]) > view.max) i1--;
    i0 = Math.max(0, i0 - 1);
    i1 = Math.min(s.x.length - 1, i1 + 1);
    if (i1 < i0) { i0 = 0; i1 = s.x.length - 1; }
    return { ...s, x: s.x.slice(i0, i1 + 1), y: s.y.slice(i0, i1 + 1) };
  });

  const xl = (chart.series[0] && chart.series[0].xlabel) || "";
  const yl = (chart.series[0] && chart.series[0].ylabel) || "";
  const isFreq = isFreqLabel(xl);
  let xTicks;
  let xLo = view.min;
  let xHi = view.max;
  if (chart.xLog) {
    xTicks = [];
    for (let k = Math.ceil(view.min - 1e-9); k <= view.max + 1e-9; k++) xTicks.push(k);
    const span = view.max - view.min;
    const mergeBoundary = (candidate) => {
      if (!isFinite(candidate)) return;
      if (xTicks.some((tick) => Math.abs(tick - candidate) < 1e-9)) return;
      const candidatePos = (candidate - view.min) / span * pw;
      xTicks = xTicks.filter(
        (tick) => Math.abs((tick - view.min) / span * pw - candidatePos) >= 34
      );
      xTicks.push(candidate);
    };
    mergeBoundary(view.min);
    mergeBoundary(view.max);
    xTicks.sort((a, b) => a - b);
    if (!xTicks.length) xTicks.push(view.min, view.max);
  } else {
    const tickCount = Math.max(4, Math.min(8, Math.floor(pw / 65)));
    xTicks = isFreq
      ? freqTicks(view.min, view.max)
      : niceTicks(view.min, view.max, tickCount);
    const span = view.max - view.min;
    const mergeBoundary = (candidate) => {
      if (!isFinite(candidate)) return;
      const pos = (candidate - view.min) / span * pw;
      if (xTicks.some((tick) => Math.abs(tick - candidate) < 1e-12)) return;
      xTicks = xTicks.filter(
        (tick) => Math.abs((tick - view.min) / span * pw - pos) >= 34
      );
      xTicks.push(candidate);
    };
    mergeBoundary(view.min);
    mergeBoundary(view.max);
    xTicks.sort((a, b) => a - b);
  }
  const xa = { lo: xLo, hi: xHi, ticks: xTicks };
  const xTickItems = xa.ticks.map((tick) => {
    const value = chart.xLog ? Math.pow(10, tick) : tick;
    return { tick, value, label: isFreq ? fmtFreqTick(value) : fmtNum(value) };
  });
  canvas.dataset.xAxisTicks = xTickItems.map((item) => item.label).join(",");
  canvas.setAttribute("role", "img");
  canvas.setAttribute("aria-label",
    (yl || "曲线") + "；横轴 " + (xl || "数值") +
    "；刻度 " + xTickItems.map((item) => item.label).join("、"));
  let autoYa;
  if (chart.fixedY && !chart.yLog) {
    autoYa = {
      log: false,
      lo: chart.fixedY.lo,
      hi: chart.fixedY.hi,
      ticks: niceTicks(chart.fixedY.lo, chart.fixedY.hi, 5),
    };
  } else {
    autoYa = yAxisFor(filtered, chart.yLog);
  }
  chart.yOuter = { lo: autoYa.lo, hi: autoYa.hi };
  let ya = null;
  if (chart.yView) {
    const outerSpan = autoYa.hi - autoYa.lo;
    let lo = Math.max(autoYa.lo, chart.yView.lo);
    let hi = Math.min(autoYa.hi, chart.yView.hi);
    if (hi - lo < outerSpan * 1e-6 || hi - lo >= outerSpan * 0.999) {
      chart.yView = null;
    } else {
      chart.yView = { lo, hi };
      const ticks = [];
      if (chart.yLog) {
        for (let k = Math.ceil(lo - 1e-9); k <= hi + 1e-9; k++) ticks.push(k);
      } else {
        ticks.push.apply(ticks, niceTicks(lo, hi, 5));
      }
      if (!ticks.length) ticks.push(lo, hi);
      ya = { log: chart.yLog, lo, hi, ticks };
    }
  }
  if (!ya) ya = autoYa;
  const pxT = (t) => padL + (t - xa.lo) / (xa.hi - xa.lo) * pw;
  const px = (v) => {
    const t = txOf(v);
    return pxT(t == null ? xa.lo : t);
  };
  const py = (v) => {
    const lv = ya.log ? (v > 0 ? Math.log10(v) : ya.lo) : v;
    return padT + (1 - (lv - ya.lo) / (ya.hi - ya.lo)) * ph;
  };

  ctx.strokeStyle = GRID;
  ctx.fillStyle = AXIS;
  ctx.font = "11px 'Segoe UI', sans-serif";
  ctx.lineWidth = 1;
  for (const item of xTickItems) {
    const X = chart.xLog ? pxT(item.tick) : px(item.tick);
    ctx.beginPath(); ctx.moveTo(X, padT); ctx.lineTo(X, padT + ph); ctx.stroke();
    const label = item.label;
    const halfWidth = ctx.measureText(label).width / 2;
    let labelX = X;
    if (X - halfWidth < 4) {
      ctx.textAlign = "left";
      labelX = 4;
    } else if (X + halfWidth > w - 4) {
      ctx.textAlign = "right";
      labelX = w - 4;
    } else {
      ctx.textAlign = "center";
    }
    ctx.fillText(label, labelX, h - padB + 16);
  }
  for (const ty of ya.ticks) {
    const Y = py(ya.log ? Math.pow(10, ty) : ty);
    ctx.beginPath(); ctx.moveTo(padL, Y); ctx.lineTo(padL + pw, Y); ctx.stroke();
    ctx.textAlign = "right";
    const label = ya.log
      ? "1e" + (Number.isInteger(ty) ? ty : ty.toFixed(2))
      : fmtNum(ty);
    ctx.fillText(label, padL - 6, Y + 4);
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

  ctx.save();
  ctx.beginPath();
  ctx.rect(padL, padT, pw, ph);
  ctx.clip();
  const legend = document.createElement("div");
  legend.className = "legend";
  filtered.forEach((s, i) => {
    const color = s.color || COLORS[i % COLORS.length];
    ctx.strokeStyle = color;
    ctx.lineWidth = s.width || 1.5;
    ctx.globalAlpha = s.alpha === undefined ? 1 : s.alpha;
    ctx.setLineDash(s.dash || []);
    ctx.beginPath();
    for (let k = 0; k < s.x.length; k++) {
      const X = px(s.x[k]), Y = py(s.y[k]);
      if (k === 0) ctx.moveTo(X, Y); else ctx.lineTo(X, Y);
    }
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.globalAlpha = 1;
    if (s.showPoints || s.x.length <= 2) {
      ctx.fillStyle = color;
      for (let k = 0; k < s.x.length; k++) {
        ctx.beginPath();
        ctx.arc(px(s.x[k]), py(s.y[k]), 2.8, 0, Math.PI * 2);
        ctx.fill();
      }
    }
    if (s.legend !== false) {
      const chip = document.createElement("span");
      chip.className = "chip";
      chip.innerHTML = '<span class="swatch" style="background:' + color + '"></span>' + (s.name || ("序列 " + (i + 1)));
      legend.appendChild(chip);
    }
  });
  const visPeaks = (chart.peaks || []).filter((p) => p.x >= view.min && p.x <= view.max);
  if (visPeaks.length) {
    ctx.fillStyle = "#f87171";
    for (const pk of visPeaks) {
      ctx.beginPath();
      ctx.arc(px(pk.x), py(pk.y), 4, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  ctx.restore();

  chart.layout = {
    padL, padT, pw, ph, w, h, xa, ya, pxT, txOf, py,
    filtered, view, xl, chart,
  };
  const existing = canvas.parentElement.querySelector(".legend");
  if (existing) existing.remove();
  canvas.parentElement.appendChild(legend);
  drawChartOverlay(canvas);
}

function drawChartOverlay(canvas) {
  const overlay = canvas._overlay;
  const chart = canvas._chart;
  if (!overlay || !chart || !chart.layout) return;
  const L = chart.layout;
  const dpr = window.devicePixelRatio || 1;
  overlay.width = canvas.width;
  overlay.height = canvas.height;
  overlay.style.width = canvas.style.width;
  overlay.style.height = canvas.style.height;
  const ctx = overlay.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, L.w, L.h);
  if (chart.hover == null || chart.hover < L.view.min || chart.hover > L.view.max) return;

  const hx = chart.hover;
  const hxPx = L.pxT(hx);
  ctx.save();
  ctx.setLineDash([4, 4]);
  ctx.strokeStyle = "rgba(226,232,240,0.55)";
  ctx.beginPath();
  ctx.moveTo(hxPx, L.padT);
  ctx.lineTo(hxPx, L.padT + L.ph);
  ctx.stroke();
  ctx.setLineDash([]);

  const rows = [];
  L.filtered.forEach((s, i) => {
    let best = -1, bestD = Infinity;
    for (let k = 0; k < s.x.length; k++) {
      const txk = L.txOf(s.x[k]);
      if (txk == null) continue;
      const d = Math.abs(txk - hx);
      if (d < bestD) { bestD = d; best = k; }
    }
    if (best >= 0) {
      const X = L.pxT(L.txOf(s.x[best]));
      const Y = L.py(s.y[best]);
      ctx.fillStyle = COLORS[i % COLORS.length];
      ctx.beginPath();
      ctx.arc(X, Y, 3.5, 0, Math.PI * 2);
      ctx.fill();
      rows.push({ name: s.name || ("序列 " + (i + 1)), value: s.y[best] });
    }
  });

  const xval = chart.xLog ? Math.pow(10, hx) : hx;
  const lines = [(L.xl || "x") + ": " + fmtNum(xval)]
    .concat(rows.slice(0, 8).map((r) => r.name + ": " + fmtNum(r.value)));
  ctx.font = "11px 'Segoe UI', sans-serif";
  const tw = Math.max.apply(null, lines.map((l) => ctx.measureText(l).width)) + 16;
  const th = lines.length * 15 + 8;
  const pointer = chart.pointer || { x: hxPx, y: L.padT + L.ph / 2 };
  let bx = pointer.x + 12;
  let by = pointer.y + 12;
  if (bx + tw > L.w - 4) bx = Math.max(4, pointer.x - tw - 12);
  if (by + th > L.h - 4) by = Math.max(4, L.h - th - 4);
  ctx.fillStyle = "rgba(8,13,24,0.95)";
  ctx.fillRect(bx, by, tw, th);
  ctx.strokeStyle = "#31415f";
  ctx.strokeRect(bx, by, tw, th);
  ctx.fillStyle = "#e7edf8";
  ctx.textAlign = "left";
  lines.forEach((l, i) => ctx.fillText(l, bx + 8, by + 15 + i * 15));
  ctx.restore();
}

function bindLineInteraction(canvas) {
  if (canvas._lineBound) return;
  canvas._lineBound = true;
  canvas.style.cursor = "crosshair";
  let raf = null;
  const schedule = () => {
    if (raf) return;
    raf = requestAnimationFrame(() => {
      raf = null;
      renderLineChart(canvas);
    });
  };
  canvas.addEventListener("wheel", (e) => {
    e.preventDefault();
    const chart = canvas._chart;
    const layout = chart && chart.layout;
    if (!layout) return;
    const rect = canvas.getBoundingClientRect();
    const delta = Math.abs(e.deltaY) >= Math.abs(e.deltaX) ? e.deltaY : e.deltaX;
    if (!delta) return;
    const factor = delta < 0 ? 0.8 : 1.25;
    if (e.shiftKey) {
      const y = e.clientY - rect.top;
      const yfrac = Math.max(0, Math.min(1, (layout.padT + layout.ph - y) / layout.ph));
      const current = chart.yView || layout.ya;
      const span = current.hi - current.lo;
      const anchor = current.lo + yfrac * span;
      const outer = chart.yOuter || layout.ya;
      const full = outer.hi - outer.lo;
      const minSpan = full * 0.001;
      const newSpan = Math.max(minSpan, Math.min(full, span * factor));
      let lo = anchor - yfrac * newSpan;
      let hi = lo + newSpan;
      if (lo < outer.lo) { lo = outer.lo; hi = lo + newSpan; }
      if (hi > outer.hi) { hi = outer.hi; lo = hi - newSpan; }
      chart.yView = (hi - lo >= full * 0.999) ? null : { lo, hi };
      schedule();
      return;
    }
    const x = e.clientX - rect.left;
    const frac = Math.max(0, Math.min(1, (x - layout.padL) / layout.pw));
    const view = chart.view;
    const span = view.max - view.min;
    const anchor = view.min + frac * span;
    const full = chart.dataMax - chart.dataMin;
    const minSpan = full * 0.0005;
    const newSpan = Math.max(minSpan, Math.min(full, span * factor));
    let min = anchor - frac * newSpan;
    let max = min + newSpan;
    if (min < chart.dataMin) { min = chart.dataMin; max = min + newSpan; }
    if (max > chart.dataMax) { max = chart.dataMax; min = max - newSpan; }
    chart.view = { min, max };
    schedule();
  }, { passive: false });
  canvas.addEventListener("pointerdown", (e) => {
    const chart = canvas._chart;
    chart.hover = null;
    drawChartOverlay(canvas);
    chart.drag = { startX: e.clientX, startView: { ...chart.view } };
    try { canvas.setPointerCapture(e.pointerId); } catch (err) { /* ignore */ }
    canvas.style.cursor = "grabbing";
  });
  canvas.addEventListener("pointermove", (e) => {
    const chart = canvas._chart;
    const layout = chart && chart.layout;
    if (!layout) return;
    const rect = canvas.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const y = e.clientY - rect.top;
    chart.pointer = { x, y };
    if (chart.drag) {
      const dx = e.clientX - chart.drag.startX;
      const span = chart.drag.startView.max - chart.drag.startView.min;
      const shift = -dx / layout.pw * span;
      let min = chart.drag.startView.min + shift;
      let max = chart.drag.startView.max + shift;
      if (min < chart.dataMin) { min = chart.dataMin; max = min + span; }
      if (max > chart.dataMax) { max = chart.dataMax; min = max - span; }
      chart.view = { min, max };
      schedule();
      return;
    }
    if (x >= layout.padL && x <= layout.padL + layout.pw &&
        y >= layout.padT && y <= layout.padT + layout.ph) {
      chart.hover = layout.xa.lo + (x - layout.padL) / layout.pw * (layout.xa.hi - layout.xa.lo);
    } else {
      chart.hover = null;
    }
    drawChartOverlay(canvas);
  });
  const endDrag = () => {
    const chart = canvas._chart;
    chart.drag = null;
    canvas.style.cursor = "crosshair";
  };
  canvas.addEventListener("pointerup", endDrag);
  canvas.addEventListener("pointercancel", endDrag);
  canvas.addEventListener("pointerleave", () => {
    const chart = canvas._chart;
    chart.drag = null;
    chart.hover = null;
    canvas.style.cursor = "crosshair";
    drawChartOverlay(canvas);
  });
  canvas.addEventListener("dblclick", () => {
    const chart = canvas._chart;
    chart.view = { min: chart.dataMin, max: chart.dataMax };
    chart.yView = null;
    chart.hover = null;
    schedule();
  });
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
  canvas._imageRedraw = () => drawImage(canvas, plot);
  installCanvasAutoResize(canvas);
  scheduleCanvasReflow(canvas);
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
