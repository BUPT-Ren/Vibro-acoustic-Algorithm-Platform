# -*- coding: utf-8 -*-
"""vibroacoustic 算法的 Web 服务（零第三方 Web 框架依赖）。

用 Python 标准库 http.server 提供：
- GET  /                 前端页面
- GET  /static/...       静态资源
- GET  /api/health       服务、数据库、工作进程与存储健康状态
- GET  /api/catalog      算法目录
- GET  /api/presets      合成信号预设
- GET  /api/datasets     本地 CSV 数据集列表
- GET  /api/runs         算法/PSD/批量运行记录
- GET  /api/param-presets 参数方案
- POST /api/upload       上传 CSV（原始字节流）
- POST /api/run          执行算法

启动：
    python webapp/server.py            # 默认 http://127.0.0.1:8000
    python webapp/server.py 9000       # 指定端口
    VIBRO_HOST=0.0.0.0 python webapp/server.py  # 监听所有网卡
"""
import argparse
import base64
import contextlib
import hmac
import importlib
import io
import json
import os
import secrets
import signal
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from urllib import error as urlerror
from urllib import request as urlrequest
from urllib.parse import parse_qs, urlparse

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

import numpy as np
import pandas as pd
from scipy import signal as sg
from scipy.signal.windows import dpss

# 把仓库根目录加入 sys.path，保证能 import vibroacoustic
HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import runtime_support  # noqa: E402


def _load_local_env():
    """读取项目根目录 .env；已有环境变量优先。"""
    env_path = os.path.join(REPO_ROOT, ".env")
    if not os.path.isfile(env_path):
        return
    with open(env_path, "r", encoding="utf-8") as fh:
        for raw in fh:
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value


_load_local_env()
runtime_support.configure_logging()


def _env_path(name, default):
    """读取目录或文件环境变量；相对路径按当前工作目录展开为绝对路径。"""
    raw = (os.environ.get(name) or "").strip()
    if not raw:
        return os.path.abspath(default)
    return os.path.abspath(os.path.expandvars(os.path.expanduser(raw)))


DATA_ROOT = _env_path("VIBRO_DATA_ROOT", os.path.join(REPO_ROOT, "数据"))
WEBAPP_ROOT = HERE
UPLOAD_DIR = _env_path("VIBRO_UPLOAD_DIR", os.path.join(WEBAPP_ROOT, "uploads"))
OUTPUT_DIR = _env_path("VIBRO_OUTPUT_DIR", os.path.join(WEBAPP_ROOT, "outputs"))
DATA_SOURCE_CONFIG = _env_path(
    "VIBRO_DATA_SOURCES_FILE",
    os.path.join(WEBAPP_ROOT, "data_sources.local.json"),
)
STATE_DB_PATH = _env_path(
    "VIBRO_STATE_DB",
    os.path.join(WEBAPP_ROOT, "data", "state.db"),
)
for _d in (UPLOAD_DIR, OUTPUT_DIR, os.path.dirname(STATE_DB_PATH)):
    os.makedirs(_d, exist_ok=True)

SERVICE_NAME = "vibroacoustic-web"
SERVICE_STARTED_AT = time.time()
CORS_ORIGIN = (os.environ.get("VIBRO_CORS_ORIGIN") or "*").strip() or "*"
BASIC_AUTH_USER = (os.environ.get("VIBRO_BASIC_AUTH_USER") or "").strip()
BASIC_AUTH_PASSWORD = (os.environ.get("VIBRO_BASIC_AUTH_PASSWORD") or "").strip()
AUTH_SESSIONS = {}
AUTH_SESSION_LOCK = threading.Lock()
AUTH_SESSION_TTL = 86400

LOGIN_PAGE_HTML = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>登录 · 声振算法工作台</title>
<style>
*{box-sizing:border-box}
body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;
background:radial-gradient(circle at 50% 20%,#172747 0,#0b1220 55%,#070c16 100%);
color:#e7edf8;font-family:"Segoe UI","Microsoft YaHei",sans-serif}
.box{width:min(420px,92vw);padding:30px 28px;border:1px solid #2b3a56;border-radius:16px;
background:linear-gradient(160deg,rgba(20,32,55,.96),rgba(10,17,31,.98));
box-shadow:0 24px 70px rgba(0,0,0,.45)}
h1{margin:0 0 6px;font-size:22px;letter-spacing:.02em}
.hint{margin:0 0 22px;color:#8b98b4;font-size:13px}
label{display:block;margin:14px 0 6px;color:#aebbd3;font-size:12px}
input{width:100%;padding:11px 12px;border-radius:9px;border:1px solid #324462;background:#0a1324;
color:#e7edf8;font-size:14px;outline:none}
input:focus{border-color:#4f8cff;box-shadow:0 0 0 3px rgba(79,140,255,.16)}
button{width:100%;margin-top:20px;padding:11px 14px;border:0;border-radius:9px;cursor:pointer;
background:linear-gradient(135deg,#4f8cff,#356fe0);color:white;font-size:14px;font-weight:650}
button:disabled{opacity:.6;cursor:wait}
.msg{min-height:20px;margin-top:12px;color:#fca5a5;font-size:12.5px}
.foot{margin-top:18px;color:#6f7f9f;font-size:11.5px;line-height:1.55}
</style>
</head>
<body>
<main class="box">
  <h1>声振算法工作台</h1>
  <p class="hint">临时演示访问验证，请输入管理员提供的账号和密码。</p>
  <form id="loginForm">
    <label for="username">账号</label>
    <input id="username" name="username" autocomplete="username" required autofocus>
    <label for="password">密码</label>
    <input id="password" name="password" type="password" autocomplete="current-password" required>
    <button id="submitBtn" type="submit">进入工作台</button>
    <div id="message" class="msg"></div>
  </form>
  <div class="foot">登录成功后会写入临时会话 Cookie，刷新页面和调用接口不需要重复输入。
  演示结束后请关闭临时公网隧道。</div>
</main>
<script>
const form = document.getElementById("loginForm");
const message = document.getElementById("message");
const button = document.getElementById("submitBtn");
form.addEventListener("submit", async (event) => {
  event.preventDefault();
  message.textContent = "";
  button.disabled = true;
  button.textContent = "验证中…";
  try {
    const response = await fetch("/api/login", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      credentials: "same-origin",
      body: JSON.stringify({
        username: document.getElementById("username").value.trim(),
        password: document.getElementById("password").value,
      }),
    });
    const data = await response.json();
    if (!response.ok || !data.ok) {
      throw new Error(data.error || "登录失败");
    }
    window.location.replace("/");
  } catch (error) {
    message.textContent = error.message || "登录失败";
    button.disabled = false;
    button.textContent = "进入工作台";
  }
});
</script>
</body>
</html>
"""

import vibroacoustic  # noqa: E402
import vibroacoustic.pipeline  # noqa: E402  # 显式导入，pipeline 不在 __init__ 的平铺列表里
from vibroacoustic.compat import trapz as _trapz  # noqa: E402
from vibroacoustic.features import FEATURE_NAMES, extract_features  # noqa: E402
from catalog import ALGORITHMS, GROUPS, BRIEFS, by_id  # noqa: E402
import state_db  # noqa: E402
import batch_service  # noqa: E402

state_db.configure(STATE_DB_PATH)

CLASSIFIER_FEATURES = [name for name in FEATURE_NAMES if name != "mean"]
try:
    MAX_BATCH_FILES = max(
        1, int(os.environ.get("VIBRO_MAX_BATCH_FILES", "120"))
    )
except ValueError:
    MAX_BATCH_FILES = 120


def _db_call(fn, *args, **kwargs):
    """数据库故障不应阻断算法计算；失败时写结构化日志并返回 None。"""
    try:
        return fn(*args, **kwargs)
    except Exception:
        runtime_support.log_event(
            "ERROR",
            "state_db_error",
            detail=traceback.format_exc(limit=8),
        )
        return None


_BATCH_MANAGER = None
_BATCH_MANAGER_LOCK = threading.Lock()


def _get_batch_manager():
    """惰性创建批处理管理器；多线程 HTTP 服务共享同一进程池。"""
    global _BATCH_MANAGER
    if _BATCH_MANAGER is not None:
        return _BATCH_MANAGER
    with _BATCH_MANAGER_LOCK:
        if _BATCH_MANAGER is None:
            _BATCH_MANAGER = batch_service.BatchManager(
                build_payload_fn=_build_batch_payload_from_results,
                resolve_fn=_resolve_dataset,
                display_fn=_dataset_display_path,
                output_dir=os.path.join(OUTPUT_DIR, "batch_jobs"),
            )
    return _BATCH_MANAGER


def _health_payload(listener=None):
    """汇总服务、数据库、批处理工作进程和关键存储的健康状态。"""
    database = _db_call(state_db.health)
    if database is None:
        database = {"ok": False}
    try:
        workers = _get_batch_manager().health()
    except Exception as exc:
        workers = {"ok": False, "error": str(exc)}
    storage = {
        "uploads": {
            "writable": runtime_support.directory_writable(UPLOAD_DIR)
        },
        "outputs": {
            "writable": runtime_support.directory_writable(OUTPUT_DIR)
        },
    }
    checks = [
        bool(database.get("ok")),
        bool(workers.get("ok")),
        storage["uploads"]["writable"],
        storage["outputs"]["writable"],
    ]
    healthy = all(checks)
    if listener is None:
        host, port = "", 0
    elif isinstance(listener, (tuple, list)) and len(listener) >= 2:
        host, port = str(listener[0]), int(listener[1])
    else:
        host, port = str(listener), 0
    return {
        "ok": healthy,
        "status": "ok" if healthy else "degraded",
        "service": SERVICE_NAME,
        "version": getattr(vibroacoustic, "__version__", "0.1.0"),
        "time": runtime_support.utc_now(),
        "uptime_s": round(time.time() - SERVICE_STARTED_AT, 3),
        "pid": os.getpid(),
        "listener": {"host": host, "port": port},
        "database": database,
        "batch_workers": workers,
        "storage": storage,
        "data_sources": {
            "count": len(DATA_SOURCES),
            "local_root_available": os.path.isdir(DATA_ROOT),
        },
    }


AI_BASE_PROMPT = """你是一名有现场经验的声振信号分析工程师，正在和同事讨论刚跑出的结果。
只能依据用户给出的结构化摘要作答，不得编造未提供的数值或事实。用中文，表达自然、直接。
如果用户提出了具体问题，先回答该问题，不要机械复述整张表。
严格区分“数据直接显示的现象”和“可能的物理解释”，但不要为了区分而强行套用固定章节。
最多引用 8 个关键数值，只提真正影响判断的局限。"""

AI_STYLE_PROMPTS = {
    "concise": """默认简洁模式：一般控制在 300–500 个中文字符。
先用一两句话给出结论，再给最多 3 条关键证据；最后只用一两句话提醒最重要的风险或下一步。
不要使用“现象/物理解释/算法伪差/局限/建议”全套标题，不要逐项罗列输入指标。""",
    "review": """技术评审模式：控制在 600–900 个中文字符。
可以保留 2–3 个短标题，但重点解释为什么这些特征支持当前判断，以及哪一项证据最值得复核。
不要把所有字段都复述一遍。""",
    "troubleshoot": """异常排查模式：控制在 400–700 个中文字符。
优先指出最可疑的物理机制或算法伪差，并给出 3–5 个按优先级排列的验证步骤。
没有证据时必须明确说“不确定”，不要把猜测写成结论。""",
}

AI_STYLE_LIMITS = {"concise": 700, "review": 1400, "troubleshoot": 1100}


def _normalize_ai_style(style):
    return style if style in AI_STYLE_PROMPTS else "concise"


def _ai_config():
    """读取后端 AI 配置；密钥只保存在服务端环境变量中。"""
    api_key = (os.environ.get("VIBRO_AI_API_KEY")
               or os.environ.get("OPENAI_API_KEY") or "").strip()
    base_url = (os.environ.get("VIBRO_AI_BASE_URL")
                or "https://api.openai.com/v1").rstrip("/")
    model = (os.environ.get("VIBRO_AI_MODEL")
             or "gpt-4.1-mini").strip()
    return {"configured": bool(api_key), "base_url": base_url, "model": model,
            "api_key": api_key}


def _call_ai_analysis(context, question, style="concise"):
    """调用 OpenAI 兼容的 Chat Completions 接口。"""
    cfg = _ai_config()
    style = _normalize_ai_style(style)
    if not cfg["configured"]:
        raise ValueError(
            "AI 接口未配置。请在后端设置 VIBRO_AI_API_KEY，"
            "并可选用 VIBRO_AI_BASE_URL、VIBRO_AI_MODEL。"
        )
    context_text = json.dumps(context, ensure_ascii=False, separators=(",", ":"))
    if len(context_text) > 80000:
        raise ValueError("分析上下文过大，请减少文件数量或缩小 RMS 分段数据")
    question = (question or "").strip()[:2000]
    user_text = "以下是前端当前结果的结构化摘要：\n" + context_text
    if question:
        user_text += "\n\n用户特别关注：" + question
    body = json.dumps({
        "model": cfg["model"],
        "messages": [
            {"role": "system", "content":
                AI_BASE_PROMPT + "\n\n" + AI_STYLE_PROMPTS[style]},
            {"role": "user", "content": user_text},
        ],
        "temperature": 0.35,
        "max_tokens": AI_STYLE_LIMITS[style],
    }, ensure_ascii=False).encode("utf-8")
    req = urlrequest.Request(
        cfg["base_url"] + "/chat/completions",
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer " + cfg["api_key"],
        },
        method="POST",
    )
    try:
        with urlrequest.urlopen(req, timeout=60) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urlerror.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        try:
            err_obj = json.loads(detail)
            detail = ((err_obj.get("error") or {}).get("message")
                      or detail)
        except Exception:
            pass
        raise RuntimeError("AI 接口返回 HTTP %d：%s" % (exc.code, detail[:1000]))
    except urlerror.URLError as exc:
        raise RuntimeError("无法连接 AI 接口：%s" % exc.reason)
    try:
        content = payload["choices"][0]["message"]["content"]
    except Exception:
        raise RuntimeError("AI 接口返回格式不符合 Chat Completions 规范")
    if isinstance(content, list):
        content = "\n".join(
            part.get("text", "") for part in content if isinstance(part, dict)
        )
    content = str(content or "").strip()
    if not content:
        raise RuntimeError("AI 接口返回了空结果")
    return content


# --------------------------------------------------------------------------- #
# 合成信号预设
# --------------------------------------------------------------------------- #
def _make_presets():
    def sine50():
        fs = 1024.0
        t = np.arange(2048) / fs
        return (np.sin(2 * np.pi * 50 * t)).astype(np.float64), fs

    def sine_harm():
        fs = 1024.0
        t = np.arange(2048) / fs
        x = (np.sin(2 * np.pi * 50 * t)
             + 0.5 * np.sin(2 * np.pi * 150 * t)
             + 0.25 * np.sin(2 * np.pi * 250 * t)
             + 0.1 * np.random.default_rng(0).standard_normal(len(t)))
        return x.astype(np.float64), fs

    def chirp():
        fs = 1000.0
        t = np.arange(0, 1.0, 1.0 / fs)
        x = np.sin(2 * np.pi * (5 + 195 * t) * t)
        return x.astype(np.float64), fs

    def impulse():
        fs = 10000.0
        t = np.arange(0, 0.5, 1.0 / fs)
        imp = np.zeros_like(t)
        imp[::500] = 1.0
        from scipy import signal as sg
        carrier = sg.lfilter([1], [1, -0.95, 0.8], imp)
        x = carrier + 0.3 * np.random.default_rng(1).standard_normal(len(t))
        return x.astype(np.float64), fs

    def am():
        fs = 10000.0
        t = np.arange(0, 0.5, 1.0 / fs)
        x = (1 + 0.8 * np.sin(2 * np.pi * 50 * t)) * np.sin(2 * np.pi * 1000 * t)
        return x.astype(np.float64), fs

    def noise():
        fs = 1000.0
        x = np.random.default_rng(2).standard_normal(4096)
        return x.astype(np.float64), fs

    def multi_tone():
        fs = 1000.0
        t = np.arange(0, 1.0, 1.0 / fs)
        x = (np.sin(2 * np.pi * 30 * t)
             + 0.5 * np.sin(2 * np.pi * 90 * t)
             + 0.2 * np.random.default_rng(0).standard_normal(len(t)))
        return x.astype(np.float64), fs

    return [
        {"id": "sine50", "name": "50 Hz 正弦", "fs": 1024, "gen": sine50,
         "feature": "50 Hz 单频正弦，无噪声"},
        {"id": "sine_harm", "name": "50 Hz + 谐波 + 噪声", "fs": 1024, "gen": sine_harm,
         "feature": "50 Hz 基波 + 150/250 Hz 谐波 + 轻噪声"},
        {"id": "chirp", "name": "线性调频 chirp", "fs": 1000, "gen": chirp,
         "feature": "5→200 Hz 线性扫频"},
        {"id": "impulse", "name": "周期性共振冲击", "fs": 10000, "gen": impulse,
         "feature": "周期共振冲击 + 高斯噪声"},
        {"id": "am", "name": "调幅信号", "fs": 10000, "gen": am,
         "feature": "1000 Hz 载波被 50 Hz 调幅"},
        {"id": "noise", "name": "白噪声", "fs": 1000, "gen": noise,
         "feature": "宽带白噪声"},
        {"id": "multi_tone", "name": "30+90 Hz 双音", "fs": 1000, "gen": multi_tone,
         "feature": "30 Hz + 90 Hz 双音 + 噪声"},
    ]


PRESETS = _make_presets()
PRESET_BY_ID = {p["id"]: p for p in PRESETS}

# 放散7 的 8 个明确标注文件（与 scripts/analysis/compare_features.py 口径一致）
BATCH_FILES = [
    ("正常", "old_files/放散7/底噪/VK2026731155713.csv"),
    ("正常", "old_files/放散7/底噪/VK2026731155731.csv"),
    ("正常", "old_files/放散7/稳压-3KPA.csv"),
    ("泄漏", "old_files/放散7/放-2.7KPA.csv"),
    ("泄漏", "old_files/放散7/放2-2.7KPA.csv"),
    ("泄漏", "old_files/放散7/放3-3KPA.csv"),
    ("泄漏", "old_files/放散7/放2-3KPA.csv"),
    ("泄漏", "old_files/放散7/放-3KPA.csv"),
]

BATCH_COLUMNS = [
    ("file", "文件"), ("label", "标签"), ("fs", "fs Hz"), ("n", "点数"),
    ("raw_mean", "原始均值"),
    ("rms", "RMS"), ("snr_db", "SNR dB"), ("peak", "峰值"), ("crest_factor", "峰值因子"),
    ("kurtosis", "峭度"), ("sample_entropy", "样本熵"),
    ("e_0_1k", "0–1k %"), ("e_1_10k", "1–10k %"),
    ("e_10_100k", "10–100k %"), ("e_100_500k", "100–500k %"),
    ("spectral_centroid", "谱质心 Hz"), ("dominant_freq", "主频 Hz"),
    ("env_peak_freq", "包络主峰 Hz"), ("env_peak_amp", "包络主峰幅值"),
    ("env_crest", "包络峭度比"),
    ("wpt_energy_entropy", "WPT能量熵(全时段均值)"),
    ("wpt_energy_entropy_max", "WPT能量熵(最大窗口)"),
    ("lmd_residual_ratio", "LMD残差比(全时段均值)"),
    ("lmd_residual_ratio_min", "LMD残差比(最小窗口)"),
    ("lmd_ese_pf2", "LMD PF2包络熵(全时段均值)"),
    ("lmd_ese_pf2_range", "LMD PF2包络熵跨度(P90-P10)"),
    ("hht_marginal_entropy", "HHT边际谱熵"),
    ("hht_peak_freq", "HHT边际谱主峰 Hz"),
    ("feature_windows", "全时段窗口数(0.5s/窗)"),
    ("psd_isd_baseline", "PSD-ISD 偏离基线"),
    ("log_psd_l2_baseline", "PSD对数谱L2偏离基线"),
]


# --------------------------------------------------------------------------- #
# 工具函数
# --------------------------------------------------------------------------- #
def _load_data_sources():
    """读取本地外接数据源配置，只接受显式登记的目录。"""
    sources = [{"id": "local", "name": "项目数据", "path": DATA_ROOT}]
    if not os.path.isfile(DATA_SOURCE_CONFIG):
        return sources
    with open(DATA_SOURCE_CONFIG, "r", encoding="utf-8") as fh:
        payload = json.load(fh)
    configured = payload.get("sources", []) if isinstance(payload, dict) else []
    seen = {"local"}
    for item in configured:
        if not isinstance(item, dict):
            continue
        source_id = str(item.get("id") or "").strip()
        name = str(item.get("name") or source_id).strip()
        path = os.path.expandvars(os.path.expanduser(str(item.get("path") or "").strip()))
        if (not source_id or source_id in seen or not name or not path
                or not all(ch.isalnum() or ch in "_-" for ch in source_id)):
            continue
        seen.add(source_id)
        sources.append({
            "id": source_id,
            "name": name,
            "path": os.path.abspath(path),
        })
    return sources


DATA_SOURCES = _load_data_sources()
DATA_SOURCE_BY_ID = {source["id"]: source for source in DATA_SOURCES}


def _parse_dataset_ref(path):
    """解析数据引用；外部数据源使用 @source_id/相对路径。"""
    raw = str(path or "").replace("\\", "/").strip()
    source_id = "local"
    rel = raw
    if raw.startswith("@"):
        body = raw[1:]
        if "/" not in body:
            raise ValueError("非法的数据源引用: %s" % path)
        source_id, rel = body.split("/", 1)
    rel = rel.lstrip("/")
    if not rel:
        raise ValueError("数据路径为空")
    return source_id, rel


def _dataset_ref(source_id, rel):
    """生成前端使用的稳定数据引用，同时保留项目数据的旧路径格式。"""
    rel = str(rel or "").replace("\\", "/").lstrip("/")
    return rel if source_id == "local" else "@%s/%s" % (source_id, rel)


def _dataset_display_path(path):
    """返回不暴露服务器绝对路径的可读数据名。"""
    source_id, rel = _parse_dataset_ref(path)
    source = DATA_SOURCE_BY_ID.get(source_id)
    if source is None:
        raise ValueError("数据源不存在: %s" % source_id)
    return rel if source_id == "local" else "%s / %s" % (source["name"], rel)


def _resolve_dataset(path):
    """把数据引用解析到已登记目录内的绝对路径，并做越界校验。"""
    source_id, rel = _parse_dataset_ref(path)
    source = DATA_SOURCE_BY_ID.get(source_id)
    if source is None:
        raise ValueError("数据源不存在: %s" % source_id)
    root = os.path.realpath(source["path"])
    abs_path = os.path.realpath(os.path.join(root, rel))
    try:
        inside = os.path.commonpath([root, abs_path]) == root
    except ValueError:
        inside = False
    if not inside or abs_path == root:
        raise ValueError("非法的数据路径: %s" % path)
    if not os.path.isfile(abs_path):
        raise ValueError("文件不存在: %s" % rel)
    if not abs_path.lower().endswith((".csv", ".txt")):
        raise ValueError("仅支持 CSV/TXT 数据文件: %s" % rel)
    return abs_path


def _resolve_upload(uid):
    abs_path = os.path.realpath(os.path.join(UPLOAD_DIR, uid))
    if not abs_path.startswith(os.path.realpath(UPLOAD_DIR) + os.sep):
        raise ValueError("非法的上传 ID")
    if not os.path.isfile(abs_path):
        raise ValueError("上传文件不存在或已过期")
    return abs_path


def _parse_numbers(text):
    return [float(v) for v in str(text).replace("，", ",").split(",") if v.strip() != ""]


def _convert_param(p, value):
    ptype = p["type"]
    if value is None or value == "":
        if p.get("nullable"):
            return None
        return p.get("default")
    if ptype == "int":
        return int(float(value))
    if ptype == "float":
        return float(value)
    if ptype == "bool":
        if isinstance(value, bool):
            return value
        return str(value).lower() in ("true", "1", "yes", "on")
    if ptype == "select":
        if value == "none":
            return None
        if p.get("coerce") == "int":
            return int(value)
        return str(value)
    if ptype == "text":
        return str(value)
    return value


def _next_pow2_le(n):
    if n < 2:
        return 2
    return 1 << (int(n).bit_length() - 1)


def _downsample_idx(n, max_pts):
    if n <= max_pts:
        return np.arange(n)
    return np.unique(np.linspace(0, n - 1, max_pts).astype(np.int64))


def _waveform_cap(signal_type):
    """波形图显示点数的安全上限：合成信号少、真实数据多。"""
    return 500 if signal_type == "synthetic" else 5000


def _series(x, y, name, max_pts=2000, xlabel="", ylabel=""):
    x = np.asarray(x, dtype=np.float64).ravel()
    y = np.asarray(y, dtype=np.float64).ravel()
    n = min(len(x), len(y))
    x, y = x[:n], y[:n]
    idx = _downsample_idx(n, max_pts)
    return {
        "name": name,
        "x": [float(v) for v in x[idx]],
        "y": [float(v) for v in y[idx]],
        "xlabel": xlabel,
        "ylabel": ylabel,
    }


def _float_list(arr):
    arr = np.asarray(arr).ravel()
    return [float(v) for v in arr]


def _label_order(label):
    """批量对比中的标签显示顺序。"""
    return {
        "不泄露": 0, "正常": 0, "底噪": 1, "泄漏": 2, "敲击": 3,
    }.get(label, 4)


def _stats(arr):
    arr = np.asarray(arr, dtype=np.float64).ravel()
    if arr.size == 0:
        return {}
    return {
        "n": int(arr.size),
        "min": float(np.nanmin(arr)),
        "max": float(np.nanmax(arr)),
        "mean": float(np.nanmean(arr)),
        "std": float(np.nanstd(arr)),
        "ptp": float(np.nanmax(arr) - np.nanmin(arr)),
    }


def _band_ratios(f, p):
    """四个关注频带的能量占比（%）。"""
    bands = [(0, 1e3), (1e3, 10e3), (10e3, 100e3), (100e3, 500e3)]
    total = float(_trapz(p, f))
    out = []
    for lo, hi in bands:
        m = (f >= lo) & (f <= hi)
        out.append(float(100.0 * _trapz(p[m], f[m]) / total)
                   if total > 0 and np.any(m) else 0.0)
    return out


def _load_batch_signal(path, params):
    """读取批量信号的第一通道（AIN1），再按目标采样率抽稀。"""
    meta = vibroacoustic.pipeline.read_meta(path)
    fs = float(meta["fs"])
    channel = "AIN1"
    max_rows = params.get("max_rows")
    nrows = int(max_rows) if max_rows not in (None, "") and int(max_rows) > 0 else None
    # 分块读取可以避免 pandas 为整段 CSV 一次申请多列临时数组。
    # 对约 900 MB 的双通道文件，完整读取 10 秒时这一点尤其重要。
    chunks = []
    remaining = nrows
    reader = pd.read_csv(
        path, skiprows=3, header=None, usecols=[1], dtype=np.float32,
        nrows=nrows, chunksize=500000,
    )
    for frame in reader:
        chunks.append(frame.iloc[:, 0].to_numpy(dtype=np.float32, copy=True))
        if remaining is not None:
            remaining -= len(frame)
            if remaining <= 0:
                break
    if not chunks:
        raise ValueError("有效数据点不足 16 个")
    x = np.concatenate(chunks)
    x = x[np.isfinite(x)]
    if len(x) < 16:
        raise ValueError("有效数据点不足 16 个")
    target = params.get("decimate_fs")
    if target and fs > float(target):
        x, fs = vibroacoustic.pipeline.decimate(x, fs, float(target))
        fs = float(fs)
    x = x.astype(np.float64, copy=False)
    return x, fs, channel


def _aggregate_psd(matrix, method):
    """沿分段维度聚合 PSD。"""
    arr = np.asarray(matrix, dtype=np.float64)
    if method == "mean":
        return arr.mean(axis=0)
    if method == "median":
        return np.median(arr, axis=0)
    if method == "p95":
        return np.percentile(arr, 95, axis=0)
    return arr.max(axis=0)


def _estimate_segment_snr(rms):
    """用低能量段估噪声、P95 段估信号，计算分段信噪比。"""
    values = np.asarray(rms, dtype=np.float64)
    values = values[np.isfinite(values) & (values >= 0)]
    if len(values) < 2:
        return None, None, None
    ordered = np.sort(values)
    noise_count = max(1, int(np.ceil(len(ordered) * 0.30)))
    signal_count = max(1, int(np.ceil(len(ordered) * 0.10)))
    noise = float(np.median(ordered[:noise_count]))
    signal = float(np.median(ordered[-signal_count:]))
    if noise <= 0 or signal <= 0:
        return None, noise, signal
    return float(20.0 * np.log10(signal / noise)), noise, signal


def _sliding_rms(x, fs, window_s=0.05, hop_s=0.01, max_points=600):
    """计算重叠滑动窗 RMS；仅用于时间曲线显示。"""
    x = np.asarray(x, dtype=np.float64).ravel()
    if len(x) == 0:
        return np.asarray([], dtype=np.float64), np.asarray([], dtype=np.float64), window_s, hop_s
    window_n = max(16, int(float(window_s) * fs))
    window_n = min(window_n, len(x))
    hop_n = max(1, int(float(hop_s) * fs))
    last_start = max(0, len(x) - window_n)
    starts = np.arange(0, last_start + 1, hop_n, dtype=np.int64)
    if len(starts) > max_points:
        hop_n = max(hop_n, int(np.ceil(last_start / float(max_points - 1))))
        starts = np.arange(0, last_start + 1, hop_n, dtype=np.int64)
    if starts[-1] != last_start:
        starts = np.append(starts, last_start)
    squared = np.concatenate((
        np.asarray([0.0], dtype=np.float64),
        np.cumsum(x * x, dtype=np.float64),
    ))
    sums = squared[starts + window_n] - squared[starts]
    values = np.sqrt(np.maximum(sums / float(window_n), 0.0))
    times = (starts + 0.5 * window_n) / float(fs)
    return times, values, window_n / float(fs), hop_n / float(fs)


def _normalize_cepstrum(cep, fs, min_q_ms=0.2, max_q_ms=50.0):
    """截取倒频率分析区间，并按文件中位数归一化。"""
    cep = np.abs(np.asarray(cep, dtype=np.float64))
    q_ms = np.arange(len(cep), dtype=np.float64) / float(fs) * 1000.0
    mask = (q_ms >= float(min_q_ms)) & (q_ms <= float(max_q_ms))
    q_use = q_ms[mask]
    y_use = cep[mask]
    if len(y_use) < 16:
        raise ValueError("倒谱有效区间过短")
    scale = float(np.median(y_use))
    y_use = y_use / max(scale, 1e-30)
    return q_use, y_use


def _cepstrum_trace(x, fs):
    """计算去趋势信号的直接实倒谱。"""
    return _normalize_cepstrum(vibroacoustic.real_cepstrum(x), fs)


def _envelope_cepstrum_trace(envelope_spectrum, fs):
    """从 Hilbert 包络谱计算包络倒谱。"""
    log_spec = np.log(np.maximum(np.asarray(envelope_spectrum, dtype=np.float64), 1e-30))
    cep = np.fft.irfft(log_spec)
    return _normalize_cepstrum(cep, fs)


def _segmented_psd(x, fs, params):
    """返回统一频率轴、逐段 PSD 矩阵、RMS 与段中心时间。"""
    method = params.get("psd_method") or "welch"
    if method not in PSD_METHOD_LABELS:
        method = "welch"
    seg_s = float(params.get("segment_s") or 1.0)
    seg_s = max(0.25, min(seg_s, 10.0))
    seg_n = max(256, int(seg_s * fs))
    if len(x) < seg_n:
        seg_n = len(x)
    starts = list(range(0, len(x) - seg_n + 1, seg_n))
    if not starts:
        starts = [0]
    freqs = None
    rows = []
    rms = []
    times = []
    for start in starts:
        seg = np.asarray(x[start:start + seg_n], dtype=np.float64)
        if len(seg) < 16:
            continue
        seg = vibroacoustic.detrend_demean(seg)
        _, f, p = _select_batch_psd(seg, fs, params)
        if freqs is None:
            freqs = np.asarray(f, dtype=np.float64)
        if len(f) != len(freqs):
            continue
        rows.append(np.asarray(p, dtype=np.float64))
        rms.append(float(np.sqrt(np.mean(seg ** 2))))
        times.append(float((start + 0.5 * len(seg)) / fs))
    if not rows:
        raise ValueError("没有可分析的有效分段")
    return (method, np.asarray(freqs, dtype=np.float64),
            np.vstack(rows), np.asarray(rms), np.asarray(times))


def _burst_segment_indices(rms, params):
    """按 Top-k 或 RMS 阈值选爆发段，返回索引与可读规则。"""
    values = np.asarray(rms, dtype=np.float64)
    strategy = params.get("burst_strategy") or "none"
    if strategy == "none":
        return None, None, None
    if strategy == "topk":
        k = max(1, min(int(params.get("burst_top_k") or 3), len(values)))
        used = np.argsort(values)[-k:][::-1]
        return np.sort(used), None, "Top-%d RMS" % k
    threshold = params.get("burst_threshold")
    if threshold in (None, ""):
        med = float(np.median(values))
        mad = float(np.median(np.abs(values - med)))
        threshold = med + 5.0 * 1.4826 * mad
    else:
        threshold = float(threshold)
    used = np.where(values >= float(threshold))[0]
    if not len(used):
        used = np.array([int(np.argmax(values))])
    return used, float(threshold), "RMS ≥ %.3g" % float(threshold)


def _median_valid(values):
    vals = [float(v) for v in values if v is not None and np.isfinite(float(v))]
    return float(np.median(vals)) if vals else None


def _batch_high_feasible_features(x, fs):
    """批量分析附加 WPT 能量熵、LMD 残差/包络熵与 HHT 特征。

    对完整采集时长逐 0.5 s 窗口计算，窗口内降采样到约 64 kHz。
    输出均值以及捕获间歇性泄漏的 max/min 和 P90-P10 跨度。
    """
    keys = (
        "wpt_energy_entropy", "wpt_high_ratio",
        "wpt_energy_entropy_max",
        "lmd_residual_ratio", "lmd_residual_ratio_min",
        "lmd_ese_pf2", "lmd_ese_pf2_range",
        "hht_marginal_entropy", "hht_peak_freq",
        "feature_windows",
    )
    out = {key: None for key in keys}
    x = np.asarray(x, dtype=np.float64).ravel()
    fs = float(fs)
    if len(x) < 256 or fs <= 0:
        return out
    q = max(1, int(round(fs / 64000.0)))
    fs_d = fs / float(q)
    win_n_raw = max(256, int(round(fs * 0.5)))
    records = []
    for start in range(0, len(x), win_n_raw):
        segment = x[start:start + win_n_raw]
        if len(segment) < 256:
            break
        segment = sg.detrend(segment, type="linear")
        try:
            win = (sg.decimate(segment, q, ftype="fir", zero_phase=True)
                   if q > 1 else segment)
        except Exception:
            continue
        if len(win) < 128:
            continue
        rec = {}
        try:
            lmd = vibroacoustic.lmd_features(
                win, fs_d, max_pfs=3, max_sift=5, tol=0.08,
                max_freq=min(2000.0, 0.45 * fs_d),
            )
            rec["lmd_residual_ratio"] = lmd.get("residual_ratio")
            rec["lmd_ese_pf2"] = lmd.get("pf2_envelope_entropy")
        except Exception:
            pass
        try:
            hht = vibroacoustic.hht_features(
                win, fs_d, max_imfs=4, n_bins=128
            )
            rec["hht_marginal_entropy"] = hht.get("marginal_entropy")
            rec["hht_peak_freq"] = hht.get("peak_freq_hz")
        except Exception:
            pass
        try:
            wpt = vibroacoustic.wavelet_packet_energy(
                win, wavelet="db4", max_level=5
            )
            rec["wpt_energy_entropy"] = wpt.get("energy_entropy")
            rec["wpt_high_ratio"] = wpt.get("high_ratio")
        except Exception:
            pass
        records.append(rec)
    out["feature_windows"] = len(records)

    def finite_values(key):
        vals = []
        for rec in records:
            value = rec.get(key)
            if value is None:
                continue
            try:
                value = float(value)
            except (TypeError, ValueError):
                continue
            if np.isfinite(value):
                vals.append(value)
        return np.asarray(vals, dtype=np.float64)

    def mean_of(key):
        vals = finite_values(key)
        return float(np.mean(vals)) if vals.size else None

    def median_of(key):
        vals = finite_values(key)
        return float(np.median(vals)) if vals.size else None

    wpt_vals = finite_values("wpt_energy_entropy")
    out["wpt_energy_entropy"] = float(np.mean(wpt_vals)) if wpt_vals.size else None
    out["wpt_energy_entropy_max"] = float(np.max(wpt_vals)) if wpt_vals.size else None
    out["wpt_high_ratio"] = mean_of("wpt_high_ratio")
    lmd_vals = finite_values("lmd_residual_ratio")
    out["lmd_residual_ratio"] = float(np.mean(lmd_vals)) if lmd_vals.size else None
    out["lmd_residual_ratio_min"] = float(np.min(lmd_vals)) if lmd_vals.size else None
    pf2_vals = finite_values("lmd_ese_pf2")
    out["lmd_ese_pf2"] = float(np.mean(pf2_vals)) if pf2_vals.size else None
    out["lmd_ese_pf2_range"] = (
        float(np.percentile(pf2_vals, 90) - np.percentile(pf2_vals, 10))
        if pf2_vals.size else None
    )
    out["hht_marginal_entropy"] = median_of("hht_marginal_entropy")
    out["hht_peak_freq"] = median_of("hht_peak_freq")
    return out


def _batch_metrics(path, label, rel, params):
    """单文件批量分析：分段统计、关键指标、特征和分组谱曲线。"""
    x, fs, channel = _load_batch_signal(path, params)
    method, f, psd_matrix, rms, times = _segmented_psd(x, fs, params)
    aggregate = params.get("aggregate") or "mean"
    if aggregate not in ("mean", "median", "p95", "max"):
        aggregate = "mean"
    p = np.maximum(_aggregate_psd(psd_matrix, aggregate), 1e-30)
    b0, b1, b2, b3 = _band_ratios(f, p)
    snr_db, snr_noise_rms, snr_signal_rms = _estimate_segment_snr(rms)
    xd = vibroacoustic.detrend_demean(x)
    rms_t, rms_smooth, rms_window_s, rms_hop_s = _sliding_rms(xd, fs)
    cep_f, cep = _cepstrum_trace(xd, fs)
    feats = extract_features(xd, fs)
    row = {
        "file": rel, "label": label,
        "fs": float(fs), "n": int(len(x)),
        "raw_mean": float(np.mean(x)),
        "snr_db": snr_db,
        "snr_noise_rms": snr_noise_rms,
        "snr_signal_rms": snr_signal_rms,
        "e_0_1k": b0, "e_1_10k": b1, "e_10_100k": b2, "e_100_500k": b3,
    }
    for k in FEATURE_NAMES:
        row[k] = float(feats[k])
    row.update(_batch_high_feasible_features(xd, fs))
    fe, es = vibroacoustic.envelope_spectrum(xd, fs)
    env_cep_f, env_cep = _envelope_cepstrum_trace(es, fs)
    curves = {
        "psd_f": np.asarray(f, dtype=np.float64),
        "psd": p,
        "env_f": np.asarray(fe, dtype=np.float64),
        "env": np.maximum(np.asarray(es, dtype=np.float64), 1e-30),
        "cep_f": cep_f,
        "cep": cep,
        "env_cep_f": env_cep_f,
        "env_cep": env_cep,
    }
    burst_used, threshold, burst_rule = _burst_segment_indices(rms, params)
    if burst_used is not None:
        burst_p = np.maximum(
            _aggregate_psd(psd_matrix[burst_used], aggregate), 1e-30
        )
        curves["burst_f"] = np.asarray(f, dtype=np.float64)
        curves["burst"] = burst_p
    rms_item = {
        "path": rel,
        "label": label,
        "t": [float(v) for v in rms_t],
        "rms": [float(v) for v in rms_smooth],
        "window_s": rms_window_s,
        "hop_s": rms_hop_s,
        "segment_count": int(len(rms)),
        "segment_t": [float(v) for v in times],
        "segment_rms": [float(v) for v in rms],
        "n_burst": int(len(burst_used)) if burst_used is not None else 0,
        "burst_rule": burst_rule,
    }
    return row, curves, rms_item, {
        "method": method,
        "channel": channel,
        "aggregate": aggregate,
        "rule": burst_rule,
        "threshold": threshold,
        "rms_window_s": rms_window_s,
        "rms_hop_s": rms_hop_s,
    }


def _average_group_spectra(items, kind, psd_label="Welch"):
    """把同标签文件的谱曲线插值到共同频点后取平均。

    包络谱先按每个文件自身的均值归一化，避免文件长度和绝对增益掩盖
    频率结构；PSD 保留绝对幅值，便于观察底噪与泄漏的能量差。
    """
    f_key = kind + "_f"
    y_key = kind
    curves = []
    global_fmax = 0.0
    for item in items:
        f = np.asarray(item["curves"][f_key], dtype=np.float64)
        y = np.asarray(item["curves"][y_key], dtype=np.float64)
        mask = np.isfinite(f) & np.isfinite(y) & (f > 0)
        if not np.any(mask):
            continue
        f = f[mask]
        y = y[mask]
        if kind == "env":
            y = y / (float(np.mean(y)) + 1e-30)
        curves.append((item["label"], f, y))
        global_fmax = max(global_fmax, float(f[-1]))

    if not curves or global_fmax <= 1.0:
        return {"series": [], "note": "没有可用于谱对比的数据。"}

    grid_min = max(1e-6, min(item[1][0] for item in curves))
    grid = np.geomspace(grid_min, global_fmax, 720)
    labels = sorted(set(item[0] for item in curves), key=_label_order)
    series = []
    for label in labels:
        arrays = []
        for lab, f, y in curves:
            if lab != label:
                continue
            arrays.append(np.interp(grid, f, y, left=np.nan, right=np.nan))
        if not arrays:
            continue
        stack = np.vstack(arrays)
        if kind in ("cep", "env_cep"):
            avg = np.full(len(grid), np.nan, dtype=np.float64)
            valid_columns = np.sum(np.isfinite(stack), axis=0) > 0
            if np.any(valid_columns):
                avg[valid_columns] = np.nanmedian(stack[:, valid_columns], axis=0)
        else:
            count = np.sum(np.isfinite(stack), axis=0)
            total = np.sum(np.where(np.isfinite(stack), stack, 0.0), axis=0)
            avg = np.divide(total, count, out=np.full(len(grid), np.nan),
                            where=count > 0)
        valid = np.isfinite(avg)
        if not np.any(valid):
            continue
        series.append({
            "name": label,
            "x": [float(v) for v in grid[valid]],
            "y": [float(v) for v in np.maximum(avg[valid], 1e-30)],
            "xlabel": ("倒频率（ms，对数坐标）" if kind in ("cep", "env_cep")
                       else "频率（Hz，对数坐标）"),
            "ylabel": ((psd_label + " PSD（信号单位²/Hz）")
                       if kind in ("psd", "burst") else
                       ("实倒谱幅值（按文件中位数归一化）" if kind == "cep"
                        else "包络倒谱幅值（按文件中位数归一化）" if kind == "env_cep"
                        else "包络谱（每文件均值归一化）")),
        })
    if kind in ("psd", "burst"):
        note = psd_label + "：同标签文件逐点平均；频率轴为对数，PSD 保留绝对幅值。"
    elif kind == "cep":
        note = "实倒谱（原始信号）：直接对去趋势时域信号计算，不先提取包络。" \
               "每个文件按 0.2–50 ms 区间中位数归一化，再按标签逐点取中位数。"
    elif kind == "env_cep":
        note = "包络倒谱（Hilbert 包络）：先提取包络，再对包络谱做倒谱，" \
               "更侧重冲击重复和调制结构。每个文件按 0.2–50 ms 中位数归一化，" \
               "再按标签逐点取中位数。两种倒谱的绝对高度不能直接比较。"
    else:
        note = "每个文件先按自身包络谱均值归一化，再按标签逐点平均；频率轴为对数。"
    return {"series": series, "note": note}


def _fit_stump(X, y):
    """在给定样本上找最佳单特征单阈值（决策树桩）。"""
    best = None
    for j in range(X.shape[1]):
        vals = np.unique(X[:, j])
        if len(vals) < 2:
            continue
        for t in (vals[:-1] + vals[1:]) / 2.0:
            pred = (X[:, j] > t).astype(int)
            acc = float(np.mean(pred == y))
            if best is None or acc > best[0]:
                best = (acc, j, float(t))
    return best


def _stump_classifier(rows):
    """留一交叉验证的单阈值分类器（不依赖 sklearn）。"""
    class_labels = sorted(set(r["label"] for r in rows), key=_label_order)
    if len(rows) < 4 or len(class_labels) != 2:
        return None
    positive = "泄漏" if "泄漏" in class_labels else (
        "敲击" if "敲击" in class_labels else class_labels[-1]
    )
    negative = class_labels[0] if class_labels[1] == positive else class_labels[1]
    X = np.array([[r[k] for k in CLASSIFIER_FEATURES] for r in rows],
                 dtype=np.float64)
    y = np.array([1 if r["label"] == positive else 0 for r in rows], dtype=int)
    preds = []
    for i in range(len(y)):
        mask = np.ones(len(y), dtype=bool)
        mask[i] = False
        best = _fit_stump(X[mask], y[mask])
        preds.append(0 if best is None else int(X[i, best[1]] > best[2]))
    acc = float(np.mean(np.array(preds) == y))
    best = _fit_stump(X, y)
    if best is None:
        return {"accuracy": acc, "rule": None}
    _, j, t = best
    left_y = y[X[:, j] <= t]
    right_y = y[X[:, j] > t]
    left = positive if len(left_y) and np.mean(left_y) >= 0.5 else negative
    right = positive if len(right_y) and np.mean(right_y) >= 0.5 else negative
    return {
        "accuracy": acc,
        "positive": positive,
        "negative": negative,
        "rule": {"feature": CLASSIFIER_FEATURES[j], "threshold": t,
                 "left": left, "right": right},
    }


def _batch_payload(file_items, params, progress_cb=None):
    params = dict(params)
    params["channel"] = "AIN1"
    rows = []
    curve_items = []
    rms_items = []
    settings = None
    for item_index, item in enumerate(file_items):
        item_started = time.perf_counter()
        rel = item.get("path")
        if not rel:
            continue
        try:
            full = _resolve_dataset(rel)
            display_path = _dataset_display_path(rel)
            label = item.get("label", "未标注")
            row, curves, rms_item, item_settings = _batch_metrics(
                full, label, display_path, params
            )
            rows.append(row)
            curve_items.append({"label": label, "curves": curves})
            rms_items.append(rms_item)
            settings = item_settings
            if progress_cb is not None:
                progress_cb(
                    item_index, item, row, None,
                    (time.perf_counter() - item_started) * 1000.0,
                )
        except Exception as exc:
            if progress_cb is not None:
                progress_cb(
                    item_index, item, None, str(exc),
                    (time.perf_counter() - item_started) * 1000.0,
                )
            raise


    return _build_batch_payload(rows, curve_items, rms_items, settings, params)


def _build_batch_payload_from_results(results, params):
    """把多进程/缓存得到的单文件结果组装为前端批量响应。"""
    results = sorted(results, key=lambda item: item.get("index", 0))
    rows = [item["row"] for item in results]
    curve_items = [{
        "label": item["label"],
        "curves": item["curves"],
    } for item in results]
    rms_items = [item["rms_item"] for item in results]
    settings = results[-1]["settings"] if results else None
    return _build_batch_payload(rows, curve_items, rms_items, settings, params)


def _attach_batch_psd_baseline_scores(rows, curve_items):
    """用同批底噪/正常文件的 PSD 中位数作为基线，给每个文件打偏离分数。

    仅当批处理中存在“底噪/正常/不泄露”标签时计算；底噪文件自身采用
    留一文件基线，避免把自己作为参照。
    """
    for row in rows:
        row["psd_isd_baseline"] = None
        row["log_psd_l2_baseline"] = None
    baseline_labels = {"底噪", "正常", "不泄露"}
    baseline_idx = [
        i for i, row in enumerate(rows)
        if str(row.get("label", "")).strip() in baseline_labels
    ]
    if not baseline_idx:
        return rows
    psd_norm = {}
    fmin = None
    fmax_common = None
    for i, item in enumerate(curve_items[:len(rows)]):
        curves = item.get("curves") or {}
        if "psd_f" not in curves or "psd" not in curves:
            continue
        f = np.asarray(curves["psd_f"], dtype=np.float64)
        p = np.asarray(curves["psd"], dtype=np.float64)
        mask = np.isfinite(f) & np.isfinite(p) & (f > 0) & (p > 0)
        if np.sum(mask) < 2:
            continue
        f = f[mask]
        p = p[mask]
        total = float(_trapz(p, f))
        if total <= 0:
            continue
        psd_norm[i] = (f, p / total)
        fmin = float(f[0]) if fmin is None else min(fmin, float(f[0]))
        fmax_common = (
            float(f[-1]) if fmax_common is None
            else min(fmax_common, float(f[-1]))
        )
    if len(psd_norm) < 2 or fmin is None or fmax_common is None:
        return rows
    if fmax_common <= max(fmin, 1.0):
        return rows
    grid = np.geomspace(max(fmin, 1.0), fmax_common, 256)
    grids = {}
    for i, (f, p_norm) in psd_norm.items():
        g = np.interp(grid, f, p_norm, left=0.0, right=0.0)
        area = float(_trapz(g, grid))
        if area > 0:
            grids[i] = np.maximum(g / area, 1e-12)
    baseline_idx = [i for i in baseline_idx if i in grids]
    if not baseline_idx:
        return rows
    for i, p in grids.items():
        if i in baseline_idx:
            refs = [j for j in baseline_idx if j != i]
        else:
            refs = baseline_idx
        if not refs:
            refs = baseline_idx
        q = np.median(np.vstack([grids[j] for j in refs]), axis=0)
        ratio = p / np.maximum(q, 1e-30)
        isd = 0.5 * float(np.mean(
            ratio - np.log(ratio) - 1.0
            + 1.0 / ratio - np.log(1.0 / ratio) - 1.0
        ))
        l2 = float(np.sqrt(np.mean(
            (np.log10(p) - np.log10(np.maximum(q, 1e-30))) ** 2
        )))
        rows[i]["psd_isd_baseline"] = isd
        rows[i]["log_psd_l2_baseline"] = l2
    return rows


def _build_batch_payload(rows, curve_items, rms_items, settings, params):
    params = dict(params)
    params["channel"] = "AIN1"
    psd_method = params.get("psd_method") or "welch"
    if psd_method not in PSD_METHOD_LABELS:
        psd_method = "welch"
    psd_method_label = PSD_METHOD_LABELS[psd_method]
    labels = sorted(set(r["label"] for r in rows), key=_label_order)
    _attach_batch_psd_baseline_scores(rows, curve_items)
    metric_keys = [k for k, _ in BATCH_COLUMNS
                   if k not in ("file", "label", "fs", "n")]
    summary = []
    for lab in labels:
        subset = [r for r in rows if r["label"] == lab]
        item = {"label": lab, "files": len(subset)}
        for k in metric_keys:
            values = []
            for r in subset:
                value = r.get(k)
                if value is not None:
                    try:
                        value = float(value)
                    except (TypeError, ValueError):
                        continue
                    if np.isfinite(value):
                        values.append(value)
            item[k] = float(np.mean(values)) if values else None
        summary.append(item)

    band_keys = ["e_0_1k", "e_1_10k", "e_10_100k", "e_100_500k"]
    band_series = []
    for lab in labels:
        subset = [r for r in rows if r["label"] == lab]
        band_series.append({
            "name": lab,
            "values": [float(np.mean([r[k] for r in subset])) for k in band_keys],
        })

    try:
        classifier = _stump_classifier(rows)
    except Exception:
        classifier = None
    burst_enabled = settings is not None and settings.get("rule") is not None
    aggregate = settings.get("aggregate", "mean") if settings else "mean"
    aggregate_label = {
        "mean": "均值", "median": "中位数", "p95": "P95", "max": "最大值"
    }.get(aggregate, "均值")

    return {
        "ok": True,
        "rows": rows,
        "columns": [{"key": k, "label": l} for k, l in BATCH_COLUMNS],
        "labels": labels,
        "summary": summary,
        "plots": {
            "band_energy": {
                "groups": ["0–1k", "1–10k", "10–100k", "100–500k"],
                "series": band_series,
            },
            "env_peak": {
                "files": [r["file"] for r in rows],
                "labels": [r["label"] for r in rows],
                "values": [float(r["env_peak_freq"]) for r in rows],
            },
            "psd_compare": _average_group_spectra(
                curve_items, "psd", psd_method_label
            ),
            "cepstrum_compare": _average_group_spectra(
                curve_items, "cep"
            ),
            "envelope_cepstrum_compare": _average_group_spectra(
                curve_items, "env_cep"
            ),
            "burst_compare": (
                _average_group_spectra(curve_items, "burst", psd_method_label)
                if burst_enabled else {
                    "series": [],
                    "note": "未启用爆发段筛选。"
                }
            ),
            "envelope_compare": _average_group_spectra(curve_items, "env"),
            "rms_series": rms_items,
        },
        "psd_method": psd_method,
        "psd_method_label": psd_method_label,
        "channel": settings.get("channel", "AIN1") if settings else "AIN1",
        "segment_s": float(params.get("segment_s") or 1.0),
        "aggregate": aggregate,
        "aggregate_label": aggregate_label,
        "rms_window_s": settings.get("rms_window_s") if settings else None,
        "rms_hop_s": settings.get("rms_hop_s") if settings else None,
        "burst_enabled": burst_enabled,
        "burst_strategy": params.get("burst_strategy") or "none",
        "burst_top_k": int(params.get("burst_top_k") or 3),
        "burst_threshold": params.get("burst_threshold"),
        "snr_method": "20·log10(P95段RMS / 低能量30%段RMS)",
        "classifier": classifier,
    }


def _pipeline_charts(path, params):
    """为一键流水线返回 5 个可交互子图的数据。"""
    meta = vibroacoustic.pipeline.read_meta(path)
    fs = float(meta["fs"])
    x = vibroacoustic.pipeline.load_signal(path, max_rows=params.get("max_rows"))
    seg_sec = params.get("seg_sec")
    if seg_sec:
        n = int(float(seg_sec) * fs)
        if n < len(x):
            x = x[:n]
    target = params.get("decimate_fs")
    if target and fs > float(target):
        x, fs = vibroacoustic.pipeline.decimate(x, fs, float(target))
        fs = float(fs)
    xd = vibroacoustic.detrend_demean(x)
    nyq = 0.5 * fs

    n_plot = min(len(xd), 2000)
    t = np.arange(n_plot) / fs * 1e3
    charts = [{
        "title": "波形（去趋势，前 %.3g ms）" % (n_plot / fs * 1e3),
        "xLog": False,
        "yLog": False,
        "series": [_series(t, xd[:n_plot], "波形", xlabel="时间 (ms)", ylabel="幅值")],
    }]

    nperseg = min(len(xd), 2 ** 14)
    f, p = vibroacoustic.welch_psd(xd, fs, nperseg=nperseg)
    if len(f) > 3:
        idx = np.unique(np.geomspace(1, len(f) - 1, 800).astype(np.int64))
    else:
        idx = np.arange(len(f))
    charts.append({
        "title": "Welch PSD（对数频率）",
        "xLog": True,
        "yLog": True,
        "series": [_series(f[idx], p[idx], "PSD", xlabel="频率 (Hz)", ylabel="功率谱密度")],
    })
    charts.append({
        "title": "Welch PSD（线性频率）",
        "xLog": False,
        "yLog": True,
        "series": [_series(f, p, "PSD", xlabel="频率 (Hz)", ylabel="功率谱密度")],
    })

    fe, es = vibroacoustic.envelope_spectrum(xd, fs)
    env_max = params.get("env_max_hz")
    env_hi = min(nyq, 2000.0) if env_max is None else min(max(float(env_max), 1e-6), nyq)
    m = (fe <= env_hi) & (es > 0)
    charts.append({
        "title": "包络谱（0–%.3g kHz）" % (env_hi / 1e3),
        "xLog": False,
        "yLog": True,
        "series": [_series(fe[m], es[m], "包络谱", xlabel="频率 (Hz)", ylabel="包络谱幅值")],
    })

    cep_max_ms = float(params.get("cep_max_ms") or 50.0)
    cep_min_ms = 0.1
    env = vibroacoustic.hilbert_envelope(xd)
    env = env - np.mean(env)
    cep = vibroacoustic.real_cepstrum(env ** 2)
    start = max(1, int(cep_min_ms / 1000.0 * fs))
    n_cep = min(len(cep) - start, max(1, int(cep_max_ms / 1000.0 * fs) - start))
    qf = np.arange(start, start + n_cep) / fs * 1e3
    charts.append({
        "title": "包络倒谱（%.1f–%.1f ms）" % (cep_min_ms, (qf[-1] if len(qf) else cep_max_ms)),
        "xLog": False,
        "yLog": False,
        "series": [_series(qf, cep[start:start + n_cep], "倒谱", xlabel="倒频率 (ms)", ylabel="幅值")],
    })
    return charts


_DPSS_CACHE = {}


def _dpss_tapers(n, nw=3.5, k=5):
    key = (int(n), float(nw), int(k))
    if key not in _DPSS_CACHE:
        _DPSS_CACHE[key] = dpss(int(n), float(nw), Kmax=int(k), sym=False)
    return _DPSS_CACHE[key]


def _psd_welch_segment(x, fs, nperseg, window):
    nper = int(min(max(nperseg, 256), len(x)))
    return sg.welch(x, fs=fs, window=window, nperseg=nper,
                    noverlap=nper // 2, detrend="linear", scaling="density")


def _psd_periodogram_segment(x, fs, window):
    return sg.periodogram(x, fs=fs, window=window, detrend="linear", scaling="density")


def _psd_multitaper_segment(x, fs, nw, k):
    sub = min(len(x), 65536)
    if sub < 256:
        return _psd_periodogram_segment(x, fs, "hann")
    tapers = _dpss_tapers(sub, nw, k)
    acc = np.zeros(sub // 2 + 1)
    count = 0
    for start in range(0, len(x) - sub + 1, sub):
        seg = x[start:start + sub]
        seg = sg.detrend(seg - np.mean(seg))
        for taper in tapers:
            X = np.fft.rfft(seg * taper)
            acc += np.abs(X) ** 2
        count += 1
    if count == 0:
        seg = sg.detrend(x - np.mean(x))
        for taper in tapers:
            X = np.fft.rfft(seg * taper)
            acc += np.abs(X) ** 2
        count = 1
    psd = acc / (count * len(tapers) * fs)
    psd[1:-1] *= 2.0
    f = np.fft.rfftfreq(sub, 1.0 / fs)
    return f, psd


def _burg_coeffs(x, order):
    x = np.asarray(x, dtype=np.float64)
    n = len(x)
    p = int(min(order, max(1, n // 10)))
    a = np.zeros(p + 1)
    a[0] = 1.0
    f = x.copy()
    b = x.copy()
    sigma2 = float(np.dot(x, x) / n)
    for m in range(1, p + 1):
        ef = f[1:]
        eb = b[:-1]
        den = float(np.dot(ef, ef) + np.dot(eb, eb))
        k = -2.0 * float(np.dot(ef, eb)) / den if den > 0 else 0.0
        a_prev = a.copy()
        for i in range(1, m):
            a[i] = a_prev[i] + k * a_prev[m - i]
        a[m] = k
        sigma2 *= (1.0 - k * k)
        f = ef + k * eb
        b = eb + k * ef
    return a, max(sigma2, 1e-30)


def _psd_burg_segment(x, fs, order, n_freqs=1200):
    x = sg.detrend(x[:min(len(x), 262144)])
    a, sigma2 = _burg_coeffs(x, order)
    f = np.linspace(0.0, 0.5 * fs, int(n_freqs))
    w = 2.0 * np.pi * f / fs
    A = np.ones(len(f), dtype=np.complex128)
    for i in range(1, len(a)):
        A += a[i] * np.exp(-1j * w * i)
    psd = sigma2 / (fs * np.abs(A) ** 2)
    psd[1:-1] *= 2.0
    return f, psd


PSD_METHOD_LABELS = {
    "welch": "Welch",
    "periodogram": "周期图",
    "multitaper": "多窗谱",
    "burg": "Burg AR",
}


def _select_batch_psd(x, fs, params):
    """按批量界面参数计算一条单边 PSD，并返回规范化方法名。"""
    method = params.get("psd_method") or "welch"
    if method not in PSD_METHOD_LABELS:
        method = "welch"
    window = params.get("window") or "hann"
    if window not in ("hann", "hamming", "blackman"):
        window = "hann"
    nperseg = int(params.get("nperseg") or 16384)
    burg_order = int(params.get("burg_order") or 32)
    mt_nw = float(params.get("mt_nw") or 3.5)
    mt_k = int(params.get("mt_k") or 5)
    if method == "welch":
        f, p = _psd_welch_segment(x, fs, nperseg, window)
    elif method == "periodogram":
        f, p = _psd_periodogram_segment(x, fs, window)
    elif method == "multitaper":
        f, p = _psd_multitaper_segment(x, fs, mt_nw, mt_k)
    else:
        f, p = _psd_burg_segment(x, fs, burg_order)
    return method, np.asarray(f, dtype=np.float64), np.maximum(
        np.asarray(p, dtype=np.float64), 1e-30
    )


def _psd_pack(f, p, max_pts=800):
    f = np.asarray(f, dtype=np.float64)
    p = np.asarray(p, dtype=np.float64)
    m = (f > 0) & np.isfinite(p) & (p > 0)
    f = f[m]
    p = p[m]
    if len(f) <= max_pts:
        idx = np.arange(len(f))
    else:
        idx = np.unique(np.geomspace(1, len(f), max_pts).astype(np.int64) - 1)
        idx = np.clip(idx, 0, len(f) - 1)
    return [float(v) for v in f[idx]], [float(v) for v in p[idx]]


def _psd_band_summary(f, p):
    f = np.asarray(f, dtype=np.float64)
    p = np.asarray(p, dtype=np.float64)
    total = float(_trapz(p, f))
    out = []
    for lo, hi in [(0, 1e3), (1e3, 10e3), (10e3, 100e3), (100e3, 500e3)]:
        m = (f >= lo) & (f <= hi)
        frac = float(_trapz(p[m], f[m]) / total * 100.0) if total > 0 and np.any(m) else 0.0
        out.append(frac)
    return out


def _psd_payload(path, params):
    meta = vibroacoustic.pipeline.read_meta(path)
    fs = float(meta["fs"])
    channel = params.get("channel") or "AIN1"
    with open(path, "r", encoding="utf-8") as fh:
        header = [next(fh) for _ in range(3)]
    ncols = len(header[2].strip().split(","))
    if channel == "AIN2" and ncols < 3:
        raise ValueError("该文件只有单通道 AIN1，没有 AIN2")
    usecols = [1, 2] if ncols >= 3 else [1]
    col = 0 if channel == "AIN1" else 1
    methods = [m for m in (params.get("methods") or ["welch"])
               if m in PSD_METHOD_LABELS][:2]
    if not methods:
        methods = ["welch"]
    seg_s = float(params.get("segment_s") or 1.0)
    seg_n = int(seg_s * fs)
    seg_n = max(4096, min(seg_n, int(2.0 * fs)))
    aggregate = params.get("aggregate") or "median"
    if aggregate not in ("mean", "median", "p95", "max"):
        aggregate = "median"
    burst_mode = bool(params.get("burst_mode"))
    burst_thr = params.get("burst_threshold")
    nperseg = int(params.get("nperseg") or 16384)
    window = params.get("window") or "hann"
    burg_order = int(params.get("burg_order") or 32)
    mt_nw = float(params.get("mt_nw") or 3.5)
    mt_k = int(params.get("mt_k") or 5)

    rms_list = []
    method_psds = {m: [] for m in methods}
    method_freqs = {m: None for m in methods}
    reader = pd.read_csv(path, skiprows=3, header=None, usecols=usecols,
                         dtype=np.float32, chunksize=seg_n)
    for chunk in reader:
        x = chunk.iloc[:, col].to_numpy(dtype=np.float64)
        if len(x) < 4096:
            continue
        # 丢弃已有完整段之后的尾部残段，确保不同 PSD 方法按相同长度拼接。
        # 若文件本身不足一段，则保留这一唯一残段供分析。
        if len(x) < seg_n and rms_list:
            continue
        xd = vibroacoustic.detrend_demean(x)
        rms_list.append(float(np.sqrt(np.mean(xd ** 2))))
        for m in methods:
            if m == "welch":
                f, p = _psd_welch_segment(xd, fs, nperseg, window)
            elif m == "periodogram":
                f, p = _psd_periodogram_segment(xd, fs, window)
            elif m == "multitaper":
                f, p = _psd_multitaper_segment(xd, fs, mt_nw, mt_k)
            else:
                f, p = _psd_burg_segment(xd, fs, burg_order)
            method_freqs[m] = f
            method_psds[m].append(p)
        if len(rms_list) >= 120:
            break

    if not rms_list:
        raise ValueError("没有读到有效数据段")
    rms_arr = np.asarray(rms_list)
    threshold = None
    used = np.arange(len(rms_arr))
    if burst_mode:
        if burst_thr is None or float(burst_thr) <= 0:
            med = float(np.median(rms_arr))
            mad = float(np.median(np.abs(rms_arr - med)))
            threshold = med + 5.0 * 1.4826 * mad
        else:
            threshold = float(burst_thr)
        sel = np.where(rms_arr >= threshold)[0]
        if len(sel):
            used = sel

    series = []
    summary = [
        "通道 %s · 段长 %.2f s · %d 段 · 聚合 %s" %
        (channel, seg_s, len(rms_list), {"mean": "均值", "median": "中位数",
                                         "p95": "P95", "max": "最大值"}[aggregate]),
    ]
    if burst_mode:
        summary.append("爆发阈值 %.3g，选中 %d/%d 段" % (threshold, len(used), len(rms_list)))

    for m in methods:
        arr = np.vstack(method_psds[m])[used]
        if aggregate == "mean":
            p = arr.mean(axis=0)
        elif aggregate == "median":
            p = np.median(arr, axis=0)
        elif aggregate == "p95":
            p = np.percentile(arr, 95, axis=0)
        else:
            p = arr.max(axis=0)
        f = method_freqs[m]
        x, y = _psd_pack(f, p)
        series.append({"name": PSD_METHOD_LABELS[m], "x": x, "y": y,
                       "xlabel": "频率 (Hz)", "ylabel": "PSD"})
        bands = _psd_band_summary(f, p)
        summary.append("%s 频带能量: 0–1k %.1f%%, 1–10k %.1f%%, 10–100k %.1f%%, 100–500k %.1f%%"
                       % (PSD_METHOD_LABELS[m], bands[0], bands[1], bands[2], bands[3]))

    return {
        "ok": True,
        "channel": channel,
        "segment_s": seg_s,
        "aggregate": aggregate,
        "burst_mode": burst_mode,
        "burst_threshold": threshold,
        "n_segments": len(rms_list),
        "n_used": len(used),
        "series": series,
        "summary": summary,
    }


COHERENCE_BANDS = [
    ("0–1k", 0.0, 1e3),
    ("1–10k", 1e3, 10e3),
    ("10–100k", 10e3, 100e3),
    ("100–500k", 100e3, 500e3),
]


def _coherence_pack(f, values, max_pts=800, positive_only=False):
    """把相干曲线按对数间隔抽稀，便于在浏览器中绘制。"""
    f = np.asarray(f, dtype=np.float64)
    values = np.asarray(values, dtype=np.float64)
    mask = np.isfinite(f) & np.isfinite(values) & (f > 0)
    if positive_only:
        mask &= values > 0
    f = f[mask]
    values = values[mask]
    if len(f) > max_pts:
        idx = np.unique(
            np.geomspace(1, len(f), max_pts).astype(np.int64) - 1
        )
        idx = np.clip(idx, 0, len(f) - 1)
    else:
        idx = np.arange(len(f), dtype=np.int64)
    return [float(v) for v in f[idx]], [float(v) for v in values[idx]]


def _coherence_high_ranges(f, coherence, threshold, max_ranges=5):
    """返回高于阈值的连续频段，按带宽和峰值排序。"""
    mask = (np.asarray(f) > 0) & (np.asarray(coherence) >= threshold)
    ranges = []
    start = None
    for i, flag in enumerate(mask):
        if flag and start is None:
            start = i
        elif not flag and start is not None:
            ranges.append((start, i - 1))
            start = None
    if start is not None:
        ranges.append((start, len(mask) - 1))
    items = []
    for a, b in ranges:
        seg = np.asarray(coherence[a:b + 1], dtype=np.float64)
        low = float(f[a])
        high = float(f[b])
        items.append({
            "low_hz": low,
            "high_hz": high,
            "bandwidth_hz": max(0.0, high - low),
            "max_coherence": float(np.max(seg)) if len(seg) else 0.0,
        })
    items.sort(
        key=lambda item: (item["bandwidth_hz"], item["max_coherence"]),
        reverse=True,
    )
    return items[:max_ranges]


def _coherence_payload(path, params):
    """读取双通道 CSV，分段估计 AIN1 与 AIN2 的频域相干性。"""
    meta = vibroacoustic.pipeline.read_meta(path)
    fs = float(meta["fs"])
    with open(path, "r", encoding="utf-8") as fh:
        header = [next(fh) for _ in range(3)]
    ncols = len(header[2].strip().split(","))
    if ncols < 3:
        raise ValueError("双通道相干分析需要同时包含 AIN1 和 AIN2 的 CSV 文件")

    seg_s = float(params.get("segment_s") or 1.0)
    seg_n = int(round(seg_s * fs))
    seg_n = max(256, min(seg_n, int(2.0 * fs)))
    aggregate = params.get("aggregate") or "mean"
    if aggregate not in ("mean", "median"):
        aggregate = "mean"
    nperseg = int(params.get("nperseg") or 16384)
    nperseg = max(256, min(nperseg, 65536))
    window = params.get("window") or "hann"
    if window not in ("hann", "hamming", "blackman"):
        window = "hann"
    threshold = float(params.get("coherence_threshold") or 0.5)
    threshold = max(0.0, min(1.0, threshold))

    pxx_list = []
    pyy_list = []
    pxy_list = []
    freqs = None
    reader = pd.read_csv(
        path, skiprows=3, header=None, usecols=[1, 2],
        dtype=np.float32, chunksize=seg_n,
    )
    for chunk in reader:
        x = chunk.iloc[:, 0].to_numpy(dtype=np.float64)
        y = chunk.iloc[:, 1].to_numpy(dtype=np.float64)
        if len(x) < 256:
            continue
        if len(x) < seg_n and pxx_list:
            continue
        result = vibroacoustic.coherence_analysis(
            x, y, fs, nperseg=nperseg, window=window
        )
        if freqs is None:
            freqs = np.asarray(result["f"], dtype=np.float64)
        elif len(result["f"]) != len(freqs):
            continue
        pxx_list.append(np.asarray(result["pxx"], dtype=np.float64))
        pyy_list.append(np.asarray(result["pyy"], dtype=np.float64))
        pxy_list.append(np.asarray(result["csd"], dtype=np.complex128))
        if len(pxx_list) >= 120:
            break

    if not pxx_list:
        raise ValueError("没有读到可用于相干分析的有效数据段")

    pxx_arr = np.vstack(pxx_list)
    pyy_arr = np.vstack(pyy_list)
    pxy_arr = np.vstack(pxy_list)
    if aggregate == "mean":
        pxx = pxx_arr.mean(axis=0)
        pyy = pyy_arr.mean(axis=0)
        pxy = pxy_arr.mean(axis=0)
    else:
        pxx = np.median(pxx_arr, axis=0)
        pyy = np.median(pyy_arr, axis=0)
        pxy = (
            np.median(pxy_arr.real, axis=0)
            + 1j * np.median(pxy_arr.imag, axis=0)
        )

    coherence = np.clip(
        (np.abs(pxy) ** 2) / np.maximum(pxx * pyy, 1e-30),
        0.0, 1.0,
    )
    phase_deg = np.degrees(np.angle(pxy))
    coherent_output = np.maximum(pyy, 0.0) * coherence

    valid = (freqs > 0) & np.isfinite(coherence)
    valid_idx = np.where(valid)[0]
    if valid_idx.size:
        max_i = int(valid_idx[np.argmax(coherence[valid_idx])])
        mean_coh = float(np.mean(coherence[valid_idx]))
        max_coh = float(coherence[max_i])
        max_freq = float(freqs[max_i])
        phase_at_max = float(phase_deg[max_i])
    else:
        mean_coh = max_coh = max_freq = phase_at_max = 0.0

    band_metrics = []
    band_parts = []
    for label, lo, hi in COHERENCE_BANDS:
        mask = (freqs >= lo) & (freqs <= hi) & (freqs > 0)
        value = float(np.mean(coherence[mask])) if np.any(mask) else None
        band_metrics.append({
            "label": label,
            "low_hz": lo,
            "high_hz": hi,
            "coherence": value,
        })
        band_parts.append(
            "%s %s" % (label, "—" if value is None else "%.2f" % value)
        )

    high_ratio = (
        float(np.mean(coherence[valid] >= threshold) * 100.0)
        if np.any(valid) else 0.0
    )
    high_ranges = _coherence_high_ranges(freqs, coherence, threshold)
    if high_ranges:
        range_text = "；".join(
            "%.1f–%.1f Hz (峰值 %.2f)" % (
                item["low_hz"], item["high_hz"], item["max_coherence"]
            )
            for item in high_ranges
        )
    else:
        range_text = "未发现连续高相干频段"

    coh_x, coh_y = _coherence_pack(freqs, coherence)
    phase_x, phase_y = _coherence_pack(freqs, phase_deg)
    cop_x, cop_y = _coherence_pack(
        freqs, coherent_output, positive_only=True
    )
    series = [
        {
            "name": "相干度 γ²（AIN1×AIN2）",
            "x": coh_x, "y": coh_y,
            "xlabel": "频率 (Hz)",
            "ylabel": "幅值平方相干 γ²（0–1）",
            "color": "#4f8cff",
        },
        {
            "name": "相位差（AIN2 相对 AIN1）",
            "x": phase_x, "y": phase_y,
            "xlabel": "频率 (Hz)",
            "ylabel": "相位差 (°)",
            "color": "#fbbf24",
        },
        {
            "name": "相干输出功率（AIN2）",
            "x": cop_x, "y": cop_y,
            "xlabel": "频率 (Hz)",
            "ylabel": "相干输出功率 PSD",
            "color": "#34d399",
        },
    ]
    summary = [
        "双通道：AIN1（参考）× AIN2（响应） · 段长 %.2f s · %d 段 · %s聚合"
        % (seg_s, len(pxx_list),
           "均值" if aggregate == "mean" else "中位数"),
        "相干度：均值 %.3f · 最大 %.3f @ %.1f Hz · 相位 %+.1f°"
        % (mean_coh, max_coh, max_freq, phase_at_max),
        "高相干频点占比 %.1f%%（阈值 γ² ≥ %.2f）" % (high_ratio, threshold),
        "频带平均相干：%s" % " · ".join(band_parts),
        "高相干频段（γ² ≥ %.2f）：%s" % (threshold, range_text),
        "说明：γ² 接近 1 表示两通道在该频率具有稳定线性共同成分，不单独证明泄漏；请与底噪样本对照。",
    ]
    return {
        "ok": True,
        "channel_pair": "AIN1-AIN2",
        "reference_channel": "AIN1",
        "response_channel": "AIN2",
        "fs": fs,
        "nyquist_hz": 0.5 * fs,
        "segment_s": seg_s,
        "aggregate": aggregate,
        "nperseg": nperseg,
        "window": window,
        "coherence_threshold": threshold,
        "n_segments": len(pxx_list),
        "n_used": len(pxx_list),
        "series": series,
        "summary": summary,
        "metrics": {
            "mean_coherence": mean_coh,
            "max_coherence": max_coh,
            "max_coherence_freq_hz": max_freq,
            "phase_at_max_deg": phase_at_max,
            "high_threshold": threshold,
            "high_coherence_ratio": high_ratio,
            "band_coherence": band_metrics,
            "high_bands": high_ranges,
        },
    }


# --------------------------------------------------------------------------- #
# 信号物化
# --------------------------------------------------------------------------- #
def _signal_ref(sig_cfg):
    """返回数据库中使用的稳定信号引用。"""
    stype = sig_cfg.get("type", "synthetic")
    if stype == "synthetic":
        return "synthetic/" + str(sig_cfg.get("preset") or "sine50")
    if stype == "csv":
        return sig_cfg.get("path") or ""
    if stype == "upload":
        return "upload/" + str(sig_cfg.get("id") or "")
    return stype


def _materialize(sig_cfg):
    """根据前端 signal 配置返回 (x, fs, label)。"""
    stype = sig_cfg.get("type", "synthetic")
    if stype == "synthetic":
        pid = sig_cfg.get("preset", "sine50")
        p = PRESET_BY_ID.get(pid, PRESET_BY_ID["sine50"])
        x, fs = p["gen"]()
        return np.asarray(x, dtype=np.float64), float(fs), "合成信号·" + p["name"]
    if stype in ("csv", "upload"):
        if stype == "csv":
            path = _resolve_dataset(sig_cfg.get("path"))
            label = _dataset_display_path(sig_cfg.get("path"))
        else:
            path = _resolve_upload(sig_cfg.get("id"))
            label = "上传文件·" + os.path.basename(path)
        meta = vibroacoustic.pipeline.read_meta(path)
        fs = float(meta["fs"])
        max_rows = sig_cfg.get("max_rows")
        x = vibroacoustic.pipeline.load_signal(path, max_rows=max_rows)
        x = np.asarray(x, dtype=np.float64)
        target = sig_cfg.get("decimate_fs")
        if target:
            x, fs = vibroacoustic.pipeline.decimate(x, fs, float(target))
            fs = float(fs)
        return x, fs, label
    raise ValueError("未知的信号类型: %s" % stype)


# --------------------------------------------------------------------------- #
# 算法执行
# --------------------------------------------------------------------------- #
PREPROCESS_LABELS = {
    "none": "不处理",
    "demean": "去除均值",
    "detrend": "去除均值 + 线性趋势",
}


def _preprocess_signal(x, sig_cfg, entry=None):
    """按请求对算法输入做统一预处理，返回信号和实际采用的方式。"""
    requested = sig_cfg.get("preprocess") or "auto"
    if requested not in ("auto", "none", "demean", "detrend"):
        requested = "auto"
    if requested == "auto":
        if entry is not None and entry.get("func") == "detrend_demean":
            mode = "none"
        else:
            mode = ("detrend"
                    if sig_cfg.get("type") in ("csv", "upload") else "none")
    else:
        mode = requested
    x = np.asarray(x, dtype=np.float64)
    if mode == "demean":
        x = x - np.mean(x)
    elif mode == "detrend":
        x = vibroacoustic.detrend_demean(x)
    return x, mode


def _run_algorithm(entry, sig_cfg):
    module = importlib.import_module("vibroacoustic." + entry["module"])
    fn = getattr(module, entry["func"])
    params = {p["name"]: _convert_param(p, sig_cfg["params"].get(p["name"]))
              for p in entry["params"]}
    input_mode = entry["input"]

    extra = {}
    kwargs = {}

    if input_mode in ("signal", "signal_pow2", "two_signal", "interp", "filter"):
        x, fs, label = _materialize(sig_cfg)
        n0 = len(x)
        if entry.get("max_n") and len(x) > entry["max_n"]:
            x = x[:entry["max_n"]]
        if entry.get("pow2"):
            x = x[:_next_pow2_le(len(x))]
        if len(x) < 2:
            raise ValueError("信号长度不足")
        x, preprocess = _preprocess_signal(x, sig_cfg, entry)
        extra["fs"] = fs
        extra["label"] = label
        extra["signal_type"] = sig_cfg.get("type", "synthetic")
        extra["n0"] = n0
        extra["n"] = len(x)
        extra["x_in"] = x
        extra["preprocess"] = preprocess

        if input_mode == "two_signal":
            lag = int(params.pop("lag_samples"))
            kwargs = {"x": x, "y": np.roll(x, lag)}
            if entry.get("needs_fs"):
                kwargs["fs"] = fs
            for k, v in params.items():
                if v is not None:
                    kwargs[k] = v
        elif input_mode == "interp":
            k = max(2, int(params.pop("upsample")))
            xp = np.arange(len(x), dtype=np.float64)
            xq = np.linspace(0.0, float(len(x) - 1), len(x) * k)
            kwargs = {"xp": xp, "fp": x, "x": xq}
            extra["xq"] = xq
        elif input_mode == "filter":
            b = np.asarray(_parse_numbers(params.get("b", "0.2,0.5,0.2")), dtype=np.float64)
            if entry["func"] == "lfilter":
                a = np.asarray(_parse_numbers(params.get("a", "1.0")), dtype=np.float64)
                kwargs = {"b": b, "a": a, "x": x}
            else:
                kwargs = {"b": b, "x": x}
        else:
            kwargs = {"x": x}
            if entry.get("needs_fs"):
                kwargs["fs"] = fs

    elif input_mode == "window":
        x, fs, label = _materialize(sig_cfg)
        n_eff = max(1, min(int(params.get("n") or 256), len(x)))
        x_use, preprocess = _preprocess_signal(x[:n_eff], sig_cfg, entry)
        buf = io.StringIO()
        t0 = time.perf_counter()
        with contextlib.redirect_stdout(buf):
            w = fn(n=n_eff, sym=bool(params.get("sym", True)))
        y = np.asarray(x_use, dtype=np.float64) * np.asarray(w, dtype=np.float64)
        elapsed = time.perf_counter() - t0
        extra["fs"] = fs
        extra["label"] = label
        extra["signal_type"] = sig_cfg.get("type", "synthetic")
        extra["n0"] = len(x)
        extra["n"] = n_eff
        extra["x_in"] = y
        extra["preprocess"] = preprocess
        extra["stdout"] = buf.getvalue()
        extra["window_n"] = n_eff
        return y, extra, elapsed

    elif input_mode == "csv_path":
        stype = sig_cfg.get("type")
        if stype == "upload":
            path = _resolve_upload(sig_cfg.get("id"))
        else:
            rel = sig_cfg.get("path")
            if not rel:
                raise ValueError("该算法需要 CSV 数据：请先在左侧选择“本地数据”或“上传文件”。")
            path = _resolve_dataset(rel)
        extra["path"] = path
        extra["label"] = os.path.basename(path)
        extra["signal_type"] = stype
        if entry["func"] in ("load_signal", "analyze"):
            meta = vibroacoustic.pipeline.read_meta(path)
            extra["fs"] = float(meta["fs"])
        if entry["func"] == "analyze":
            kwargs = {"path": path, "outdir": OUTPUT_DIR}
            for k in ("seg_sec", "decimate_fs", "max_rows", "env_max_hz"):
                if params.get(k) is not None:
                    kwargs[k] = params[k]
            extra["pipeline_params"] = params
        else:
            kwargs = {"path": path}
            for k, v in params.items():
                if v is not None:
                    kwargs[k] = v

    else:
        raise ValueError("未知输入模式: %s" % input_mode)

    # 把信号类算法的普通参数合并进 kwargs（filter/two_signal/interp 已处理掉特殊参数）
    if input_mode in ("signal", "signal_pow2", "window"):
        for k, v in params.items():
            if v is not None:
                kwargs[k] = v

    # 安全兜底：避免“成分数留空”导致 SVD/EWT 内存爆炸或响应过慢
    if entry["func"] == "ssa" and kwargs.get("n_components") is None:
        kwargs["n_components"] = 5
    if entry["func"] == "ewt" and kwargs.get("N") is None:
        kwargs["N"] = 8

    # report_peaks / band_power_summary 内部基于 Welch PSD，这里补谱轴
    if entry["func"] in ("report_peaks", "band_power_summary"):
        x = kwargs.pop("x")
        fs = kwargs.pop("fs")
        f, p = vibroacoustic.basic_dsp.welch_psd(x, fs, nperseg=min(len(x), 16384))
        if entry["func"] == "report_peaks":
            kwargs["freqs"] = f
            kwargs["mag"] = p
            kwargs["label"] = "Welch PSD"
        else:
            kwargs["f"] = f
            kwargs["p"] = p

    buf = io.StringIO()
    t0 = time.perf_counter()
    with contextlib.redirect_stdout(buf):
        raw = fn(**kwargs)
    elapsed = time.perf_counter() - t0
    extra["stdout"] = buf.getvalue()
    return raw, extra, elapsed


# --------------------------------------------------------------------------- #
# 结果格式化
# --------------------------------------------------------------------------- #
def _fmt_curve(entry, raw, extra):
    name = entry["title"]
    xl, yl = entry["xlabel"], entry["ylabel"]

    def _make(series_list):
        p = {"kind": "line", "series": series_list}
        if entry["func"] == "power_spectrum":
            p["summary"] = ["备注：单段加窗谱本来就是用来看短时窗内频谱的，毛刺多是正常的。"]
        return p

    if isinstance(raw, (tuple, list)) and len(raw) == 2:
        a, b = raw
        a = np.asarray(a); b = np.asarray(b)
        if a.ndim == 1 and b.ndim == 1 and abs(len(a) - len(b)) <= 1:
            return _make([_series(a, b, name, xlabel=xl, ylabel=yl)])
    arr = np.asarray(raw)
    if np.iscomplexobj(arr):
        arr = np.abs(arr)
    arr = arr.ravel()
    if entry["func"] in ("dft", "fft_recursive", "fft_iterative", "rfft"):
        # 实信号频谱只显示 0~Nyquist 正频率半谱，并把横轴换算成 Hz
        if entry["func"] == "rfft":
            half = arr
            n = (len(half) - 1) * 2
        else:
            half = arr[:len(arr) // 2 + 1]
            n = len(arr)
        fs = extra.get("fs")
        if fs:
            x = np.arange(len(half)) * (float(fs) / n)
        else:
            x = np.arange(len(half), dtype=np.float64)
        arr = half
    elif entry["input"] == "interp" and extra.get("xq") is not None \
            and len(extra["xq"]) == len(arr):
        x = np.asarray(extra["xq"], dtype=np.float64)
    elif entry["func"] == "cross_corr":
        x = np.arange(len(arr), dtype=np.float64) - (len(arr) - 1) / 2.0
    else:
        x = np.arange(len(arr), dtype=np.float64)
    return _make([_series(x, arr, name, xlabel=xl, ylabel=yl)])


def _fmt_signal(entry, raw, extra):
    if raw is None:
        return {"kind": "text", "text": "函数返回 None（未产生有效输出，例如没有合法频带）。"}
    fs = extra.get("fs")
    note = ""
    if isinstance(raw, (tuple, list)):
        if entry["func"] == "decimate":
            arr, fs = raw
            extra["fs"] = fs
        elif entry["func"] == "angular_resample":
            arr, second = raw
            note = "每转采样点数: %s" % (second,)
        else:
            arr = raw
    else:
        arr = raw
    arr = np.asarray(arr)
    if arr.ndim == 2:
        return _fmt_multiline(entry, arr, extra)
    arr = arr.ravel()
    out_n = len(arr)
    in_n = extra.get("n")
    extra["n"] = out_n
    xlabel = entry.get("xlabel") or "时间 (s)"
    ylabel = entry.get("ylabel") or "幅值"
    if entry["func"] == "angular_resample":
        x = np.arange(out_n, dtype=np.float64)
    elif entry["func"] == "denoise_svd" and fs and in_n and out_n < in_n:
        # denoise_svd 内部抽稀后点数变少，按比例恢复真实时间跨度
        x = np.arange(out_n) * (float(in_n) / out_n) / float(fs)
    elif fs:
        x = np.arange(out_n) / float(fs)
    else:
        x = np.arange(out_n, dtype=np.float64)
    cap = _waveform_cap(extra.get("signal_type", "csv"))
    if out_n > cap:
        x = x[:cap]
        arr_view = arr[:cap]
        if xlabel.startswith("时间"):
            cap_note = "波形仅显示前 %d 点（约 %.3g s）" % (cap, float(x[-1]))
        else:
            cap_note = "波形仅显示前 %d 点" % cap
    else:
        arr_view = arr
        cap_note = ""
    s = _series(x, arr_view, entry["title"], xlabel=xlabel, ylabel=ylabel)
    summary = [_fmt_stat_line(_stats(arr), "输出信号")]
    if cap_note:
        summary.append(cap_note)
    if note:
        summary.append(note)
    if extra.get("window_n"):
        summary.append("已对信号前 %d 点施加窗函数（两端按窗形衰减）" % extra["window_n"])
    return {"kind": "line", "series": [s], "summary": summary}


def _fmt_multiline(entry, raw, extra):
    fs = extra.get("fs")
    cap = _waveform_cap(extra.get("signal_type", "csv"))
    series = []
    note = ""
    cap_note = ""

    def axis(n):
        if fs:
            t = np.arange(n) / float(fs)
        else:
            t = np.arange(n, dtype=np.float64)
        return t[:cap]

    if isinstance(raw, (tuple, list)) and len(raw) == 2:
        comps, rec = raw
        comps = np.asarray(comps)
        rec = np.asarray(rec)
        if comps.ndim == 2:
            if comps.shape[1] > cap:
                cap_note = "每条成分仅显示前 %d 点" % cap
            if entry["func"] == "ewt" and rec.ndim == 1:
                bounds = np.asarray(rec).ravel()
                if bounds.size:
                    note = "频带边界(Hz): " + ", ".join("%.1f" % v for v in bounds[:16])
            for i in range(min(comps.shape[0], 30)):
                comp_name = ("PF %d" % (i + 1) if entry["func"] == "lmd_decompose"
                             else "成分 %d" % (i + 1))
                series.append(_series(axis(len(comps[i])), comps[i][:cap],
                                      comp_name, xlabel="时间 (s)", ylabel="幅值"))
            if rec.ndim == 1 and entry["func"] != "ewt":
                rec_name = ("残差" if entry["func"] == "lmd_decompose"
                            else "重建信号")
                series.append(_series(axis(len(rec)), rec[:cap],
                                      rec_name, xlabel="时间 (s)", ylabel="幅值"))
        summary = [s for s in (note, cap_note) if s]
        return {"kind": "line", "series": series, "summary": summary}
    arr = np.asarray(raw)
    if arr.ndim == 2:
        if arr.shape[1] > cap:
            cap_note = "每条成分仅显示前 %d 点" % cap
        for i in range(min(arr.shape[0], 30)):
            series.append(_series(axis(arr.shape[1]), arr[i][:cap],
                                  "成分 %d" % (i + 1), xlabel="时间 (s)", ylabel="幅值"))
    return {"kind": "line", "series": series, "summary": [cap_note] if cap_note else []}


def _fmt_image(entry, raw, extra):
    fs = extra.get("fs")
    func = entry["func"]
    if func == "stft":
        freqs, t, S = raw
        z = np.abs(S)
        x, y = t, freqs
        xl, yl = "时间 (s)", "频率 (Hz)"
    elif func == "cwt_scalogram":
        coef, freqs = raw
        z = np.abs(coef)
        x = np.arange(z.shape[1]) / float(fs)
        y = freqs
        xl, yl = "时间 (s)", "频率 (Hz)"
    elif func == "sst":
        Tx, freqs, t = raw
        z = np.abs(Tx)
        x, y = t, freqs
        xl, yl = "时间 (s)", "频率 (Hz)"
    else:
        z = np.asarray(raw)
        x = np.arange(z.shape[1], dtype=np.float64)
        y = np.arange(z.shape[0], dtype=np.float64)
        xl, yl = "列", "行"
    return _image_payload(z, x, y, xl, yl)


def _image_payload(z, x, y, xl, yl, max_w=260, max_h=260):
    z = np.asarray(z, dtype=np.float64)
    y = np.asarray(y, dtype=np.float64).ravel()
    # 统一成频率轴从小到大；若算法返回的是从大到小（如 pywt.cwt），翻转行与轴
    if y.size > 1 and y[0] > y[-1]:
        y = y[::-1]
        z = z[::-1, :]
    h, w = z.shape
    y = y[:h]
    ri = _downsample_idx(h, max_h)
    ci = _downsample_idx(w, max_w)
    z2 = z[np.ix_(ri, ci)]
    x = np.asarray(x, dtype=np.float64).ravel()[:w]
    y2 = y[ri]
    return {
        "kind": "image",
        "x": _float_list(x[ci]),
        "y": _float_list(y2),
        "z": [[float(v) for v in row] for row in z2],
        "xlabel": xl,
        "ylabel": yl,
        "extent": [float(x[ci[0]]), float(x[ci[-1]]), float(y2[0]), float(y2[-1])],
    }


def _fmt_peaks(entry, raw, extra):
    fs = extra.get("fs")
    x = extra.get("x_in")
    if x is None:
        x, fs, _ = _materialize({"type": "synthetic", "preset": "sine50"})
    idx = np.asarray(raw, dtype=int).ravel()
    t = np.arange(len(x)) / float(fs) if fs else np.arange(len(x), dtype=np.float64)
    series = _series(t, x, "信号", xlabel="时间 (s)" if fs else "样本点", ylabel="幅值")
    peaks = [{"x": float(t[i]), "y": float(x[i])} for i in idx if 0 <= i < len(x)]
    return {
        "kind": "peaks",
        "series": [series],
        "peaks": peaks,
        "summary": ["检测到 %d 个峰值" % len(peaks)],
    }


def _fmt_table(entry, raw, extra):
    func = entry["func"]
    if func == "extract_features":
        d = dict(raw)
        rows = [[str(k), float(v)] for k, v in d.items()]
        return {
            "kind": "table",
            "columns": ["特征", "值"],
            "rows": rows,
            "summary": ["共 %d 维特征（时域12 + 频域9 + 包络谱4 + 样本熵1）" % len(rows)],
        }
    if func == "read_meta":
        d = dict(raw)
        rows = [[str(k), str(v)] for k, v in d.items()]
        return {"kind": "table", "columns": ["字段", "值"], "rows": rows, "summary": []}
    if func in (
        "envelope_spectrum_entropy", "wavelet_packet_energy",
        "lmd_features", "hht_features",
    ):
        d = dict(raw)
        label_maps = {
            "envelope_spectrum_entropy": {
                "envelope_entropy": "包络谱熵", "peak_ratio": "峰值比",
                "peak_freq_hz": "峰值频率 Hz", "n_bins": "频点数",
                "max_freq_hz": "统计上限 Hz",
            },
            "wavelet_packet_energy": {
                "energy_entropy": "能量熵", "high_ratio": "高频能量占比",
                "low_ratio": "低频能量占比", "dominant_node": "主导子带",
                "level": "分解层数", "n_nodes": "子带数", "wavelet": "小波基",
            },
            "lmd_features": {
                "pf_count": "PF 数", "residual_ratio": "残差能量占比",
                "pf1_energy_ratio": "PF1 能量占比",
                "pf2_energy_ratio": "PF2 能量占比",
                "pf2_envelope_entropy": "PF2 包络谱熵",
                "weighted_envelope_entropy": "加权包络谱熵",
            },
            "hht_features": {
                "imf_count": "IMF 数", "marginal_entropy": "边际谱熵",
                "peak_freq_hz": "峰值频率 Hz", "peak_ratio": "峰值比",
                "n_bins": "频率 bin 数",
            },
        }
        labels = label_maps[func]
        rows = []
        for k, v in d.items():
            if isinstance(v, (int, float, np.integer, np.floating)):
                rows.append([labels.get(k, str(k)), float(v)])
            else:
                rows.append([labels.get(k, str(k)), str(v)])
        if func == "envelope_spectrum_entropy":
            summary = ["包络谱熵 %.4f · 峰值比 %.3f · 峰值频率 %.1f Hz"
                       % (d.get("envelope_entropy", float("nan")),
                          d.get("peak_ratio", float("nan")),
                          d.get("peak_freq_hz", float("nan")))]
        elif func == "wavelet_packet_energy":
            summary = ["小波包能量熵 %.4f · 高频占比 %.4f · 主导子带 %d"
                       % (d.get("energy_entropy", float("nan")),
                          d.get("high_ratio", float("nan")),
                          int(d.get("dominant_node", 0)))]
        elif func == "lmd_features":
            summary = ["LMD 残差占比 %.4f · PF2 包络熵 %.4f · 加权包络熵 %.4f"
                       % (d.get("residual_ratio", float("nan")),
                          d.get("pf2_envelope_entropy", float("nan")),
                          d.get("weighted_envelope_entropy", float("nan")))]
        else:
            summary = ["HHT 边际谱熵 %.4f · 峰值频率 %.1f Hz · IMF %d"
                       % (d.get("marginal_entropy", float("nan")),
                          d.get("peak_freq_hz", float("nan")),
                          int(d.get("imf_count", 0)))]
        return {
            "kind": "table", "columns": ["特征", "值"],
            "rows": rows, "summary": summary,
        }
    # fast_kurtogram
    d = dict(raw)
    best = {k: v for k, v in d.items() if k != "bands"}
    summary = ["最佳共振带: %.1f - %.1f Hz（中心 %.1f Hz，带宽 %.1f Hz），峭度 %.3f"
               % (best.get("low", 0), best.get("high", 0), best.get("center", 0),
                  best.get("bandwidth", 0), best.get("kurtosis", 0))]
    bands = d.get("bands", [])
    rows = [[float(b["low"]), float(b["high"]), float(b["center"]),
             float(b["bandwidth"]), float(b["kurtosis"])] for b in bands]
    return {
        "kind": "table",
        "columns": ["下界 Hz", "上界 Hz", "中心 Hz", "带宽 Hz", "峭度"],
        "rows": rows,
        "summary": summary,
    }


def _fmt_stat_line(st, name):
    if not st:
        return "%s: 空" % name
    return ("%s: 长度 %d，min %.4g，max %.4g，mean %.4g，std %.4g，峰峰值 %.4g"
            % (name, st["n"], st["min"], st["max"], st["mean"], st["std"], st["ptp"]))


def _format_result(entry, raw, extra, x_in):
    kind = entry["result"]
    if kind == "curve":
        plot = _fmt_curve(entry, raw, extra)
    elif kind == "signal":
        plot = _fmt_signal(entry, raw, extra)
    elif kind == "multiline":
        plot = _fmt_multiline(entry, raw, extra)
    elif kind == "image":
        plot = _fmt_image(entry, raw, extra)
    elif kind == "peaks":
        plot = _fmt_peaks(entry, raw, extra)
    elif kind == "table":
        plot = _fmt_table(entry, raw, extra)
    elif kind == "text":
        plot = {"kind": "text", "text": extra.get("stdout", "")}
    elif kind == "pipeline":
        png = None
        base = os.path.splitext(os.path.basename(extra["path"]))[0]
        png_path = os.path.join(OUTPUT_DIR, base + ".png")
        if os.path.isfile(png_path):
            with open(png_path, "rb") as f:
                png = "data:image/png;base64," + base64.b64encode(f.read()).decode("ascii")
        try:
            charts = _pipeline_charts(extra["path"], extra.get("pipeline_params", {}))
        except Exception:
            charts = None
        plot = {"kind": "pipeline", "text": extra.get("stdout", ""), "png": png,
                "charts": charts}
    else:
        plot = {"kind": "text", "text": "（无输出）"}

    # 结果里的 stdout 统一并入 text
    if kind not in ("text", "pipeline") and extra.get("stdout"):
        plot["text"] = extra.get("stdout")
    return plot


# --------------------------------------------------------------------------- #
# HTTP 处理
# --------------------------------------------------------------------------- #
class Handler(BaseHTTPRequestHandler):
    server_version = "vibroacoustic-web/1.1"

    def parse_request(self):
        ok = BaseHTTPRequestHandler.parse_request(self)
        if ok:
            self._request_started = time.perf_counter()
            self.request_id = runtime_support.make_request_id(
                self.headers.get("X-Request-ID")
            )
        return ok

    def handle_one_request(self):
        try:
            return BaseHTTPRequestHandler.handle_one_request(self)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            runtime_support.log_event(
                "WARNING",
                "client_disconnected",
                request_id=getattr(self, "request_id", ""),
                path=getattr(self, "path", ""),
            )
            self.close_connection = True
        except Exception:
            request_id = getattr(
                self, "request_id", runtime_support.make_request_id()
            )
            runtime_support.log_event(
                "ERROR",
                "unhandled_request_error",
                request_id=request_id,
                method=getattr(self, "command", ""),
                path=getattr(self, "path", ""),
                detail=traceback.format_exc(limit=8),
            )
            try:
                self._send_json({
                    "ok": False,
                    "error": "服务器内部错误",
                    "error_id": request_id,
                }, 500)
            except Exception:
                pass
            self.close_connection = True

    def log_request(self, code="-", size="-"):
        try:
            status = int(code)
        except (TypeError, ValueError):
            status = 0
        started = getattr(self, "_request_started", None)
        runtime_support.log_event(
            "WARNING" if status >= 400 else "INFO",
            "http_request",
            request_id=getattr(self, "request_id", ""),
            client=self.client_address[0] if self.client_address else "",
            method=getattr(self, "command", ""),
            path=getattr(self, "path", ""),
            status=status,
            bytes=size,
            duration_ms=round((time.perf_counter() - started) * 1000.0, 2)
            if started is not None else None,
        )

    def log_error(self, fmt, *args):
        runtime_support.log_event(
            "WARNING",
            "http_protocol_error",
            request_id=getattr(self, "request_id", ""),
            message=fmt % args,
        )

    def log_message(self, fmt, *args):
        runtime_support.log_event(
            "DEBUG",
            "http_message",
            request_id=getattr(self, "request_id", ""),
            message=fmt % args,
        )

    def _send_json(self, obj, status=200, extra_headers=None):
        if status >= 500 and isinstance(obj, dict):
            obj = dict(obj)
            detail = obj.pop("detail", None)
            error_id = obj.get("error_id") or getattr(
                self, "request_id", runtime_support.make_request_id()
            )
            obj["error_id"] = error_id
            runtime_support.log_event(
                "ERROR",
                "http_server_error",
                request_id=error_id,
                method=getattr(self, "command", ""),
                path=getattr(self, "path", ""),
                status=status,
                error=obj.get("error") or "",
                detail=detail,
            )
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        request_id = getattr(
            self, "request_id", runtime_support.make_request_id()
        )
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", CORS_ORIGIN)
        self.send_header("X-Request-ID", request_id)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(data)

    def _send_bytes(self, data, ctype):
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
        self.end_headers()
        self.wfile.write(data)

    def _read_body(self):
        length = int(self.headers.get("Content-Length", 0) or 0)
        return self.rfile.read(length) if length else b""

    def _session_token(self):
        raw = self.headers.get("Cookie", "")
        if not raw:
            return None
        cookie = SimpleCookie()
        try:
            cookie.load(raw)
        except Exception:
            return None
        morsel = cookie.get("vibro_session")
        return morsel.value if morsel is not None else None

    def _has_valid_session(self):
        token = self._session_token()
        if not token:
            return False
        now = time.time()
        with AUTH_SESSION_LOCK:
            expires = AUTH_SESSIONS.get(token)
            if expires is not None and expires > now:
                return True
            AUTH_SESSIONS.pop(token, None)
        return False

    def _is_authorized(self, path):
        """可选认证：网页表单 Cookie 会话 + 兼容 curl 的 HTTP Basic Auth。"""
        if not BASIC_AUTH_USER or not BASIC_AUTH_PASSWORD:
            return True
        if path in ("/api/health", "/login", "/api/login", "/api/logout"):
            return True
        if self._has_valid_session():
            return True
        header = self.headers.get("Authorization", "")
        if not header.startswith("Basic "):
            return False
        try:
            raw = base64.b64decode(header[6:].strip(), validate=True)
            username, password = raw.decode("utf-8").split(":", 1)
        except Exception:
            return False
        return (
            hmac.compare_digest(
                username.encode("utf-8"), BASIC_AUTH_USER.encode("utf-8")
            )
            and hmac.compare_digest(
                password.encode("utf-8"), BASIC_AUTH_PASSWORD.encode("utf-8")
            )
        )

    def _send_auth_required(self):
        """返回 JSON 401，但不发 WWW-Authenticate，避免浏览器反复弹原生登录框。"""
        return self._send_json({
            "ok": False, "error": "需要登录", "login_required": True,
        }, 401)

    def _serve_login_page(self):
        return self._send_bytes(LOGIN_PAGE_HTML.encode("utf-8"), "text/html; charset=utf-8")

    def _send_redirect(self, location):
        self.send_response(302)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

    def _handle_login(self, body):
        try:
            content_type = self.headers.get("Content-Type", "")
            if "application/json" in content_type:
                req = json.loads(body.decode("utf-8")) if body else {}
            else:
                form = parse_qs(body.decode("utf-8"))
                req = {k: (v[0] if v else "") for k, v in form.items()}
        except Exception as exc:
            return self._send_json({
                "ok": False, "error": "登录请求解析失败: %s" % exc,
            }, 400)
        username = str(req.get("username") or "")
        password = str(req.get("password") or "")
        valid = (
            hmac.compare_digest(
                username.encode("utf-8"), BASIC_AUTH_USER.encode("utf-8")
            )
            and hmac.compare_digest(
                password.encode("utf-8"), BASIC_AUTH_PASSWORD.encode("utf-8")
            )
        )
        if not valid:
            return self._send_json({
                "ok": False, "error": "账号或密码错误",
            }, 401)
        token = secrets.token_urlsafe(32)
        now = time.time()
        with AUTH_SESSION_LOCK:
            expired = [k for k, exp in AUTH_SESSIONS.items() if exp <= now]
            for key in expired:
                AUTH_SESSIONS.pop(key, None)
            AUTH_SESSIONS[token] = now + AUTH_SESSION_TTL
        cookie = (
            "vibro_session=%s; Path=/; HttpOnly; SameSite=Lax; Max-Age=%d"
            % (token, AUTH_SESSION_TTL)
        )
        return self._send_json(
            {"ok": True}, 200, extra_headers={"Set-Cookie": cookie}
        )

    def _handle_logout(self):
        token = self._session_token()
        if token:
            with AUTH_SESSION_LOCK:
                AUTH_SESSIONS.pop(token, None)
        cookie = "vibro_session=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0"
        return self._send_json(
            {"ok": True}, 200, extra_headers={"Set-Cookie": cookie}
        )

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        if path == "/login":
            if not BASIC_AUTH_USER or not BASIC_AUTH_PASSWORD:
                return self._send_redirect("/")
            return self._serve_login_page()
        if not self._is_authorized(path):
            if path in ("/", "/index.html"):
                return self._serve_login_page()
            return self._send_auth_required()
        query = parse_qs(parsed.query)
        if path in ("/", "/index.html"):
            return self._serve_file(os.path.join(WEBAPP_ROOT, "static", "index.html"),
                                    "text/html; charset=utf-8")
        if path.startswith("/static/"):
            rel = path[len("/static/"):]
            fpath = os.path.realpath(os.path.join(WEBAPP_ROOT, "static", rel))
            if not fpath.startswith(os.path.realpath(os.path.join(WEBAPP_ROOT, "static")) + os.sep):
                return self._send_json({"error": "非法路径"}, 400)
            ctype = "text/javascript; charset=utf-8" if rel.endswith(".js") \
                else "text/css; charset=utf-8" if rel.endswith(".css") \
                else "application/octet-stream"
            return self._serve_file(fpath, ctype)
        if path == "/api/health":
            payload = _health_payload(self.server.server_address)
            return self._send_json(payload, 200 if payload["ok"] else 503)
        if path == "/api/catalog":
            return self._send_json({"groups": GROUPS, "algorithms": ALGORITHMS, "briefs": BRIEFS})
        if path == "/api/presets":
            return self._send_json({"presets": [{"id": p["id"], "name": p["name"], "fs": p["fs"],
                                                 "feature": p.get("feature", "")}
                                                 for p in PRESETS]})
        if path == "/api/datasets":
            datasets = _list_datasets()
            _db_call(state_db.sync_datasets, datasets)
            return self._send_json({"datasets": datasets})
        if path == "/api/param-presets":
            algorithm_id = (query.get("algorithm_id") or [None])[0]
            return self._send_json({
                "ok": True,
                "presets": _db_call(
                    state_db.list_param_presets, algorithm_id
                ) or [],
            })
        if path == "/api/runs":
            kind = (query.get("kind") or [None])[0]
            try:
                limit = int((query.get("limit") or ["50"])[0])
            except Exception:
                limit = 50
            return self._send_json({
                "ok": True,
                "runs": _db_call(state_db.list_analysis_runs, kind, limit) or [],
            })
        if path == "/api/batch/jobs":
            try:
                limit = int((query.get("limit") or ["30"])[0])
            except Exception:
                limit = 30
            return self._send_json({
                "ok": True,
                "jobs": _db_call(state_db.list_batch_jobs, limit) or [],
            })
        if path.startswith("/api/batch/jobs/") and path.endswith("/result"):
            prefix = "/api/batch/jobs/"
            suffix = "/result"
            try:
                job_id = int(path[len(prefix):-len(suffix)])
            except ValueError:
                return self._send_json({"ok": False, "error": "非法任务 ID"}, 400)
            job, payload = _get_batch_manager().get_result(job_id)
            if job is None:
                return self._send_json({"ok": False, "error": "任务不存在"}, 404)
            if payload is None:
                return self._send_json({
                    "ok": False,
                    "error": "任务尚未完成",
                    "job": job,
                }, 409)
            return self._send_json(payload)
        if path.startswith("/api/batch/jobs/"):
            try:
                job_id = int(path.rsplit("/", 1)[1])
            except ValueError:
                return self._send_json({"ok": False, "error": "非法任务 ID"}, 400)
            job = _db_call(state_db.get_batch_job, job_id)
            if job is None:
                return self._send_json({"ok": False, "error": "任务不存在"}, 404)
            return self._send_json({"ok": True, "job": job})
        if path == "/api/db/status":
            return self._send_json({
                "ok": True,
                "database": _db_call(state_db.status) or {},
            })
        if path == "/api/batch/files":
            return self._send_json({"files": [
                {"path": p, "label": l, "name": os.path.basename(p)}
                for l, p in BATCH_FILES
            ]})
        if path == "/api/ai/status":
            cfg = _ai_config()
            return self._send_json({
                "ok": True,
                "configured": cfg["configured"],
                "base_url": cfg["base_url"],
                "model": cfg["model"],
            })
        return self._send_json({"error": "not found"}, 404)

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/login":
            return self._handle_login(self._read_body())
        if parsed.path == "/api/logout":
            return self._handle_logout()
        if not self._is_authorized(parsed.path):
            return self._send_auth_required()
        body = self._read_body()
        if parsed.path == "/api/upload":
            return self._handle_upload(body)
        if parsed.path == "/api/preview":
            return self._handle_preview(body)
        if parsed.path == "/api/batch":
            return self._handle_batch(body)
        if parsed.path == "/api/batch/jobs":
            return self._handle_batch_job_start(body)
        if parsed.path == "/api/psd":
            return self._handle_psd(body)
        if parsed.path == "/api/coherence":
            return self._handle_coherence(body)
        if parsed.path == "/api/ai/analyze":
            return self._handle_ai_analyze(body)
        if parsed.path == "/api/param-presets":
            return self._handle_param_preset(body)
        if parsed.path == "/api/run":
            return self._handle_run(body)
        return self._send_json({"error": "not found"}, 404)

    def do_DELETE(self):
        parsed = urlparse(self.path)
        if not self._is_authorized(parsed.path):
            return self._send_auth_required()
        if parsed.path.startswith("/api/runs/"):
            try:
                run_id = int(parsed.path.rsplit("/", 1)[1])
            except ValueError:
                return self._send_json({
                    "ok": False, "error": "非法运行 ID",
                }, 400)
            deleted = _db_call(state_db.delete_analysis_run, run_id)
            return self._send_json({"ok": bool(deleted)}, 200 if deleted else 404)
        if parsed.path.startswith("/api/param-presets/"):
            try:
                preset_id = int(parsed.path.rsplit("/", 1)[1])
            except ValueError:
                return self._send_json({
                    "ok": False, "error": "非法方案 ID",
                }, 400)
            deleted = _db_call(state_db.delete_param_preset, preset_id)
            return self._send_json({"ok": bool(deleted)}, 200 if deleted else 404)
        return self._send_json({"ok": False, "error": "not found"}, 404)

    def _serve_file(self, fpath, ctype):
        try:
            with open(fpath, "rb") as f:
                data = f.read()
        except OSError:
            return self._send_json({"error": "file not found"}, 404)
        return self._send_bytes(data, ctype)

    def _handle_upload(self, body):
        if not body:
            return self._send_json({"error": "空文件"}, 400)
        uid = "up_%d_%d.csv" % (int(time.time() * 1000), os.getpid())
        fpath = os.path.join(UPLOAD_DIR, uid)
        with open(fpath, "wb") as f:
            f.write(body)
        return self._send_json({"ok": True, "id": uid, "size": len(body)})

    def _handle_param_preset(self, body):
        try:
            req = json.loads(body.decode("utf-8")) if body else {}
            algorithm_id = str(req.get("algorithm_id") or "").strip()
            name = str(req.get("name") or "").strip()
            params = req.get("params")
            if not algorithm_id or by_id(algorithm_id) is None:
                raise ValueError("未知算法")
            if not name:
                raise ValueError("方案名不能为空")
            if not isinstance(params, dict):
                raise ValueError("参数必须是对象")
            preset = _db_call(
                state_db.save_param_preset,
                algorithm_id,
                name[:120],
                params,
            )
            if preset is None:
                raise RuntimeError("数据库写入失败")
            return self._send_json({"ok": True, "preset": preset})
        except ValueError as exc:
            return self._send_json({"ok": False, "error": str(exc)}, 400)
        except Exception as exc:
            return self._send_json({"ok": False, "error": str(exc)}, 500)

    def _parse_batch_request(self, body):
        req = json.loads(body.decode("utf-8")) if body else {}
        params = req.get("params") or {}
        items = req.get("files")
        if not items:
            items = [{"path": p, "label": l} for l, p in BATCH_FILES]
        if len(items) > MAX_BATCH_FILES:
            raise ValueError("一次最多 %d 个文件" % MAX_BATCH_FILES)
        return items, params, req.get("name") or "批量对比"

    def _handle_batch_job_start(self, body):
        try:
            items, params, name = self._parse_batch_request(body)
            job_id = _get_batch_manager().submit(items, params, name)
            return self._send_json({
                "ok": True,
                "job_id": job_id,
                "status": "queued",
                "poll_url": "/api/batch/jobs/%d" % job_id,
            }, 202)
        except ValueError as exc:
            return self._send_json({"ok": False, "error": str(exc)}, 400)
        except Exception as exc:
            return self._send_json({"ok": False, "error": str(exc)}, 500)

    def _handle_batch(self, body):
        """兼容旧接口：提交后台任务并等待最终结果。"""
        try:
            items, params, name = self._parse_batch_request(body)
            manager = _get_batch_manager()
            job_id = manager.submit(items, params, name)
            job = manager.wait(job_id)
            if job is None:
                raise RuntimeError("批量任务记录不存在")
            if job["status"] == "failed":
                raise RuntimeError(job.get("error_message") or "批量任务失败")
            _job, payload = manager.get_result(job_id)
            if payload is None:
                raise RuntimeError("批量结果尚未生成")
            return self._send_json(payload)
        except ValueError as exc:
            return self._send_json({"ok": False, "error": str(exc)}, 400)
        except Exception as exc:
            return self._send_json({"ok": False, "error": str(exc)}, 500)

    def _handle_psd(self, body):
        run_id = None
        started_at = time.perf_counter()
        sig = {}
        try:
            req = json.loads(body.decode("utf-8")) if body else {}
            sig = req.get("signal") or {}
            params = req.get("params") or {}
            stype = sig.get("type")
            if stype == "upload":
                path = _resolve_upload(sig.get("id"))
                dataset_ref = "upload/" + str(sig.get("id") or "")
            elif stype == "csv" and sig.get("path"):
                path = _resolve_dataset(sig.get("path"))
                dataset_ref = sig.get("path")
            else:
                raise ValueError("PSD 分析需要先在左侧选择本地 CSV 或上传文件")
            run_id = _db_call(
                state_db.create_analysis_run,
                "psd",
                "psd",
                dataset_ref,
                sig,
                params,
            )
            payload = _psd_payload(path, params)
            duration_ms = (time.perf_counter() - started_at) * 1000.0
            signal_label = (
                _dataset_display_path(dataset_ref)
                if dataset_ref and not dataset_ref.startswith("upload/")
                else "上传文件·" + os.path.basename(path)
            )
            payload["run_id"] = run_id
            if run_id is not None:
                _db_call(
                    state_db.finish_analysis_run,
                    run_id,
                    "completed",
                    duration_ms=duration_ms,
                    summary={
                        "series": [item.get("name") for item in payload.get("series", [])],
                        "summary": payload.get("summary", []),
                    },
                    signal_label=signal_label,
                )
            return self._send_json(payload)
        except Exception as e:
            if run_id is not None:
                _db_call(
                    state_db.finish_analysis_run,
                    run_id,
                    "failed",
                    duration_ms=(time.perf_counter() - started_at) * 1000.0,
                    error_message=str(e),
                )
            return self._send_json({"ok": False, "error": str(e)}, 500)

    def _handle_coherence(self, body):
        run_id = None
        started_at = time.perf_counter()
        try:
            req = json.loads(body.decode("utf-8")) if body else {}
            sig = req.get("signal") or {}
            params = req.get("params") or {}
            stype = sig.get("type")
            if stype == "upload":
                path = _resolve_upload(sig.get("id"))
                dataset_ref = "upload/" + str(sig.get("id") or "")
            elif stype == "csv" and sig.get("path"):
                path = _resolve_dataset(sig.get("path"))
                dataset_ref = sig.get("path")
            else:
                raise ValueError("双通道相干分析需要先在左侧选择本地 CSV 或上传文件")
            run_id = _db_call(
                state_db.create_analysis_run,
                "coherence",
                "coherence",
                dataset_ref,
                sig,
                params,
            )
            payload = _coherence_payload(path, params)
            duration_ms = (time.perf_counter() - started_at) * 1000.0
            signal_label = (
                _dataset_display_path(dataset_ref)
                if dataset_ref and not dataset_ref.startswith("upload/")
                else "上传文件·" + os.path.basename(path)
            )
            payload["run_id"] = run_id
            if run_id is not None:
                _db_call(
                    state_db.finish_analysis_run,
                    run_id,
                    "completed",
                    duration_ms=duration_ms,
                    signal_label=signal_label,
                    summary={
                        "series": [item.get("name") for item in payload.get("series", [])],
                        "metrics": payload.get("metrics", {}),
                        "summary": payload.get("summary", []),
                    },
                )
            return self._send_json(payload)
        except ValueError as e:
            if run_id is not None:
                _db_call(
                    state_db.finish_analysis_run,
                    run_id,
                    "failed",
                    duration_ms=(time.perf_counter() - started_at) * 1000.0,
                    error_message=str(e),
                )
            return self._send_json({"ok": False, "error": str(e)}, 400)
        except Exception as e:
            if run_id is not None:
                _db_call(
                    state_db.finish_analysis_run,
                    run_id,
                    "failed",
                    duration_ms=(time.perf_counter() - started_at) * 1000.0,
                    error_message=str(e),
                )
            return self._send_json({"ok": False, "error": str(e)}, 500)

    def _handle_ai_analyze(self, body):
        run_id = None
        started_at = time.perf_counter()
        try:
            req = json.loads(body.decode("utf-8")) if body else {}
            context = req.get("context")
            if not isinstance(context, dict):
                return self._send_json(
                    {"ok": False, "error": "缺少结构化分析上下文"}, 400
                )
            style = _normalize_ai_style(req.get("style"))
            cfg = _ai_config()
            run_id = _db_call(
                state_db.create_analysis_run,
                "ai",
                cfg.get("model"),
                None,
                {"question": req.get("question") or "", "style": style},
                {"context_type": context.get("type")},
            )
            text = _call_ai_analysis(context, req.get("question"), style)
            payload = {
                "ok": True,
                "text": text,
                "model": cfg["model"],
                "style": style,
                "run_id": run_id,
            }
            if run_id is not None:
                _db_call(
                    state_db.finish_analysis_run,
                    run_id,
                    "completed",
                    duration_ms=(time.perf_counter() - started_at) * 1000.0,
                    summary={
                        "model": cfg["model"],
                        "style": style,
                        "question": req.get("question") or "",
                        "text": text,
                    },
                )
            return self._send_json(payload)
        except ValueError as e:
            if run_id is not None:
                _db_call(
                    state_db.finish_analysis_run,
                    run_id,
                    "failed",
                    duration_ms=(time.perf_counter() - started_at) * 1000.0,
                    error_message=str(e),
                )
            return self._send_json({"ok": False, "error": str(e)}, 400)
        except Exception as e:
            if run_id is not None:
                _db_call(
                    state_db.finish_analysis_run,
                    run_id,
                    "failed",
                    duration_ms=(time.perf_counter() - started_at) * 1000.0,
                    error_message=str(e),
                )
            return self._send_json({"ok": False, "error": str(e)}, 502)

    def _handle_preview(self, body):
        try:
            req = json.loads(body.decode("utf-8"))
            sig_cfg = req.get("signal") or {"type": "synthetic", "preset": "sine50"}
            x, fs, label = _materialize(sig_cfg)
            x, preprocess = _preprocess_signal(x, sig_cfg)
            n = len(x)
            if sig_cfg.get("type") == "synthetic":
                # 合成信号只显示开头一小段，避免周期太多糊成一坨
                idx = np.arange(min(n, 400))
            else:
                idx = np.arange(min(n, 5000))
            if fs:
                t = np.arange(n) / float(fs)
            else:
                t = np.arange(n, dtype=np.float64)
            return self._send_json({
                "ok": True,
                "label": label,
                "n": n,
                "fs": fs,
                "preprocess": preprocess,
                "preview_n": int(len(idx)),
                "stats": _stats(x),
                "t": _float_list(t[idx]),
                "x": _float_list(x[idx]),
            })
        except Exception as e:
            return self._send_json({"ok": False, "error": str(e)}, 500)

    def _handle_run(self, body):
        try:
            req = json.loads(body.decode("utf-8"))
        except Exception as e:
            return self._send_json({"ok": False, "error": "请求 JSON 解析失败: %s" % e}, 400)
        aid = req.get("function")
        entry = by_id(aid)
        if entry is None:
            return self._send_json({"ok": False, "error": "未知算法: %s" % aid}, 400)
        sig_cfg = dict(req.get("signal") or {"type": "synthetic", "preset": "sine50"})
        sig_cfg["params"] = req.get("params") or {}
        run_id = None
        signal_record = dict(sig_cfg)
        signal_record.pop("params", None)
        try:
            run_id = _db_call(
                state_db.create_analysis_run,
                "algorithm",
                aid,
                _signal_ref(sig_cfg),
                signal_record,
                sig_cfg["params"],
            )
            raw, extra, elapsed = _run_algorithm(entry, sig_cfg)
            plot = _format_result(entry, raw, extra, extra.get("x_in"))
            resp = {
                "ok": True,
                "function": aid,
                "title": entry["title"],
                "label": extra.get("label", ""),
                "n": extra.get("n"),
                "n0": extra.get("n0"),
                "fs": extra.get("fs"),
                "elapsed_ms": round(elapsed * 1000, 1),
                "preprocess": extra.get(
                    "preprocess",
                    "pipeline" if entry.get("input") == "csv_path" else "none"
                ),
                "preprocess_label": PREPROCESS_LABELS.get(
                    extra.get("preprocess"),
                    "算法内部流水线去趋势"
                    if entry.get("input") == "csv_path" else "不处理"
                ),
                "plot": plot,
            }
            resp["run_id"] = run_id
            if run_id is not None:
                _db_call(
                    state_db.finish_analysis_run,
                    run_id,
                    "completed",
                    duration_ms=resp["elapsed_ms"],
                    signal_label=resp["label"],
                    summary={
                        "title": entry["title"],
                        "signalLabel": resp["label"],
                        "elapsed": resp["elapsed_ms"],
                        "n": resp["n"],
                        "fs": resp["fs"],
                        "kind": plot.get("kind"),
                        "summary": (plot.get("summary") or [])[:2],
                    },
                )
            return self._send_json(resp)
        except Exception as e:
            if run_id is not None:
                _db_call(
                    state_db.finish_analysis_run,
                    run_id,
                    "failed",
                    error_message=str(e),
                )
            msg = str(e)
            if "pywt" in msg.lower() or "pymodule named 'pywt'" in msg:
                msg = "缺少依赖 PyWavelets（小波类算法需要）：pip install PyWavelets"
            elif "vmdpy" in msg.lower():
                msg = "缺少依赖 vmdpy：pip install vmdpy"
            elif "PyEMD" in msg:
                msg = "缺少依赖 EMD-signal（PyEMD）：pip install EMD-signal"
            return self._send_json({
                "ok": False,
                "error": msg,
                "detail": traceback.format_exc(limit=5),
            }, 500)


def _list_datasets():
    out = []
    for source in DATA_SOURCES:
        source_root = source["path"]
        if not os.path.isdir(source_root):
            continue
        for root, dirs, files in os.walk(source_root):
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            for f in files:
                if not f.lower().endswith((".csv", ".txt")):
                    continue
                full = os.path.join(root, f)
                rel = os.path.relpath(full, source_root).replace("\\", "/")
                display = rel if source["id"] == "local" else "%s / %s" % (
                    source["name"], rel
                )
                out.append({
                    "path": _dataset_ref(source["id"], rel),
                    "name": f,
                    "relative_path": rel,
                    "display_path": display,
                    "source": source["id"],
                    "source_name": source["name"],
                    "size": os.path.getsize(full),
                })
    out.sort(key=lambda d: (d["source"] != "local", d["source_name"], d["relative_path"]))
    return out[:5000]


def create_server(host="127.0.0.1", port=8000):
    """创建已配置数据库和批处理工作进程的 HTTP 服务实例。"""
    _db_call(state_db.sync_datasets, _list_datasets())
    _get_batch_manager()
    server = ThreadingHTTPServer((host, int(port)), Handler)
    server.daemon_threads = True
    return server


def _parse_bind_config(argv=None):
    """解析监听地址；命令行端口兼容旧用法，环境变量提供默认值。"""
    host_default = (os.environ.get("VIBRO_HOST") or "127.0.0.1").strip()
    port_default = runtime_support.env_int(
        "VIBRO_PORT", 8000, minimum=1, maximum=65535
    )
    parser = argparse.ArgumentParser(
        description="启动 vibroacoustic Web 服务"
    )
    parser.add_argument(
        "legacy_port", nargs="?", type=int,
        help="兼容旧用法的端口号，例如 python webapp/server.py 9000",
    )
    parser.add_argument(
        "--host", default=None,
        help="监听地址，默认读取 VIBRO_HOST 或 127.0.0.1",
    )
    parser.add_argument(
        "--port", type=int, default=None,
        help="监听端口，默认读取 VIBRO_PORT 或 8000",
    )
    args = parser.parse_args(argv)
    if args.legacy_port is not None and args.port is not None:
        parser.error("位置参数端口与 --port 不能同时使用")
    port = (
        args.port if args.port is not None else
        args.legacy_port if args.legacy_port is not None else
        port_default
    )
    if port < 1 or port > 65535:
        parser.error("端口必须在 1–65535 之间")
    host = (args.host or host_default or "127.0.0.1").strip()
    return host, int(port)


def main(argv=None):
    try:
        host, port = _parse_bind_config(argv)
    except SystemExit:
        raise
    except Exception:
        runtime_support.log_event(
            "ERROR",
            "service_config_error",
            detail=traceback.format_exc(limit=8),
        )
        raise
    try:
        server = create_server(host, port)
    except Exception:
        runtime_support.log_event(
            "ERROR",
            "service_start_failed",
            host=host,
            port=port,
            detail=traceback.format_exc(limit=8),
        )
        raise

    stop_event = threading.Event()

    def _handle_stop(signum, frame):
        runtime_support.log_event(
            "INFO", "service_stop_signal", signal=int(signum)
        )
        stop_event.set()

    for signal_name in ("SIGINT", "SIGTERM"):
        signum = getattr(signal, signal_name, None)
        if signum is None:
            continue
        try:
            signal.signal(signum, _handle_stop)
        except (OSError, ValueError):
            pass

    service_thread = threading.Thread(
        target=server.serve_forever,
        kwargs={"poll_interval": 0.25},
        name="vibroacoustic-http",
        daemon=True,
    )
    service_thread.start()
    runtime_support.log_event(
        "INFO",
        "service_started",
        host=host,
        port=port,
        pid=os.getpid(),
        database=STATE_DB_PATH,
        uploads=UPLOAD_DIR,
        outputs=OUTPUT_DIR,
        batch_workers=_BATCH_MANAGER.max_workers if _BATCH_MANAGER else 0,
    )
    print(
        "vibroacoustic web 已启动： http://%s:%d  （Ctrl+C 停止）" % (host, port),
        flush=True,
    )
    try:
        while service_thread.is_alive() and not stop_event.wait(0.5):
            pass
    except KeyboardInterrupt:
        stop_event.set()
    finally:
        runtime_support.log_event("INFO", "service_stopping")
        server.shutdown()
        service_thread.join(timeout=5)
        server.server_close()
        if _BATCH_MANAGER is not None:
            _BATCH_MANAGER.shutdown()
        runtime_support.log_event("INFO", "service_stopped")


if __name__ == "__main__":
    main()
