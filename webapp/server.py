# -*- coding: utf-8 -*-
"""vibroacoustic 算法的本地 Web 服务（零第三方 Web 框架依赖）。

用 Python 标准库 http.server 提供：
- GET  /                 前端页面
- GET  /static/...       静态资源
- GET  /api/catalog      算法目录
- GET  /api/presets      合成信号预设
- GET  /api/datasets     本地 CSV 数据集列表
- POST /api/upload       上传 CSV（原始字节流）
- POST /api/run          执行算法

启动：
    python webapp/server.py            # 默认 http://127.0.0.1:8000
    python webapp/server.py 9000       # 指定端口
"""
import base64
import contextlib
import importlib
import io
import json
import os
import sys
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

import numpy as np

# 把仓库根目录加入 sys.path，保证能 import vibroacoustic
HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

DATA_ROOT = os.path.join(REPO_ROOT, "数据")
WEBAPP_ROOT = HERE
UPLOAD_DIR = os.path.join(WEBAPP_ROOT, "uploads")
OUTPUT_DIR = os.path.join(WEBAPP_ROOT, "outputs")
for _d in (UPLOAD_DIR, OUTPUT_DIR):
    os.makedirs(_d, exist_ok=True)

import vibroacoustic  # noqa: E402
import vibroacoustic.pipeline  # noqa: E402  # 显式导入，pipeline 不在 __init__ 的平铺列表里
from catalog import ALGORITHMS, GROUPS, BRIEFS, by_id  # noqa: E402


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


# --------------------------------------------------------------------------- #
# 工具函数
# --------------------------------------------------------------------------- #
def _resolve_dataset(path):
    """把前端传来的相对路径解析到数据目录内的绝对路径，并做越界校验。"""
    rel = (path or "").replace("\\", "/").lstrip("/")
    abs_path = os.path.realpath(os.path.join(DATA_ROOT, rel))
    root = os.path.realpath(DATA_ROOT)
    if not (abs_path == root or abs_path.startswith(root + os.sep)):
        raise ValueError("非法的数据路径: %s" % path)
    if not os.path.isfile(abs_path):
        raise ValueError("文件不存在: %s" % rel)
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


# --------------------------------------------------------------------------- #
# 信号物化
# --------------------------------------------------------------------------- #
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
            label = os.path.relpath(path, DATA_ROOT)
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
        extra["fs"] = fs
        extra["label"] = label
        extra["n0"] = n0
        extra["n"] = len(x)
        extra["x_in"] = x

        if input_mode == "two_signal":
            lag = int(params.pop("lag_samples"))
            kwargs = {"x": x, "y": np.roll(x, lag)}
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
        kwargs = {p["name"]: params[p["name"]] for p in entry["params"]}
        extra["fs"] = None
        extra["label"] = "窗函数"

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
        if entry["func"] in ("load_signal", "analyze"):
            meta = vibroacoustic.pipeline.read_meta(path)
            extra["fs"] = float(meta["fs"])
        if entry["func"] == "analyze":
            kwargs = {"path": path, "outdir": OUTPUT_DIR}
            for k in ("seg_sec", "decimate_fs", "max_rows"):
                if params.get(k) is not None:
                    kwargs[k] = params[k]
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
    if isinstance(raw, (tuple, list)) and len(raw) == 2:
        a, b = raw
        a = np.asarray(a); b = np.asarray(b)
        if a.ndim == 1 and b.ndim == 1 and abs(len(a) - len(b)) <= 1:
            return {"kind": "line", "series": [_series(a, b, name, xlabel=xl, ylabel=yl)]}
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
    return {"kind": "line", "series": [_series(x, arr, name, xlabel=xl, ylabel=yl)]}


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
    s = _series(x, arr, entry["title"], xlabel=xlabel, ylabel=ylabel)
    summary = [_fmt_stat_line(_stats(arr), "输出信号")]
    if note:
        summary.append(note)
    return {"kind": "line", "series": [s], "summary": summary}


def _fmt_multiline(entry, raw, extra):
    fs = extra.get("fs")
    series = []
    note = ""
    if isinstance(raw, (tuple, list)) and len(raw) == 2:
        comps, rec = raw
        comps = np.asarray(comps)
        rec = np.asarray(rec)
        if comps.ndim == 2:
            if entry["func"] == "ewt" and rec.ndim == 1:
                bounds = np.asarray(rec).ravel()
                if bounds.size:
                    note = "频带边界(Hz): " + ", ".join("%.1f" % v for v in bounds[:16])
            for i in range(min(comps.shape[0], 30)):
                if fs:
                    x = np.arange(len(comps[i])) / float(fs)
                else:
                    x = np.arange(len(comps[i]), dtype=np.float64)
                series.append(_series(x, comps[i], "成分 %d" % (i + 1), xlabel="时间 (s)", ylabel="幅值"))
            if rec.ndim == 1 and entry["func"] != "ewt":
                if fs:
                    x = np.arange(len(rec)) / float(fs)
                else:
                    x = np.arange(len(rec), dtype=np.float64)
                series.append(_series(x, rec, "重建信号", xlabel="时间 (s)", ylabel="幅值"))
        return {"kind": "line", "series": series, "summary": [note] if note else []}
    arr = np.asarray(raw)
    if arr.ndim == 2:
        for i in range(min(arr.shape[0], 30)):
            if fs:
                x = np.arange(arr.shape[1]) / float(fs)
            else:
                x = np.arange(arr.shape[1], dtype=np.float64)
            series.append(_series(x, arr[i], "成分 %d" % (i + 1), xlabel="时间 (s)", ylabel="幅值"))
    return {"kind": "line", "series": series, "summary": []}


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
    if func == "read_meta":
        d = dict(raw)
        rows = [[str(k), str(v)] for k, v in d.items()]
        return {"kind": "table", "columns": ["字段", "值"], "rows": rows, "summary": []}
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
        plot = {"kind": "pipeline", "text": extra.get("stdout", ""), "png": png}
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
    server_version = "vibroacoustic-web/1.0"

    def log_message(self, fmt, *args):
        sys.stderr.write("[%s] %s\n" % (self.log_date_time_string(), fmt % args))

    def _send_json(self, obj, status=200):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(data)

    def _send_bytes(self, data, ctype):
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _read_body(self):
        length = int(self.headers.get("Content-Length", 0) or 0)
        return self.rfile.read(length) if length else b""

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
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
        if path == "/api/catalog":
            return self._send_json({"groups": GROUPS, "algorithms": ALGORITHMS, "briefs": BRIEFS})
        if path == "/api/presets":
            return self._send_json({"presets": [{"id": p["id"], "name": p["name"], "fs": p["fs"],
                                                 "feature": p.get("feature", "")}
                                                 for p in PRESETS]})
        if path == "/api/datasets":
            return self._send_json({"datasets": _list_datasets()})
        return self._send_json({"error": "not found"}, 404)

    def do_POST(self):
        parsed = urlparse(self.path)
        body = self._read_body()
        if parsed.path == "/api/upload":
            return self._handle_upload(body)
        if parsed.path == "/api/preview":
            return self._handle_preview(body)
        if parsed.path == "/api/run":
            return self._handle_run(body)
        return self._send_json({"error": "not found"}, 404)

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

    def _handle_preview(self, body):
        try:
            req = json.loads(body.decode("utf-8"))
            sig_cfg = req.get("signal") or {"type": "synthetic", "preset": "sine50"}
            x, fs, label = _materialize(sig_cfg)
            n = len(x)
            if sig_cfg.get("type") == "synthetic":
                # 合成信号只显示开头一小段，避免周期太多糊成一坨
                idx = np.arange(min(n, 400))
            else:
                idx = _downsample_idx(n, 1500)
            if fs:
                t = np.arange(n) / float(fs)
            else:
                t = np.arange(n, dtype=np.float64)
            return self._send_json({
                "ok": True,
                "label": label,
                "n": n,
                "fs": fs,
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
        try:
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
                "plot": plot,
            }
            return self._send_json(resp)
        except Exception as e:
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
    if not os.path.isdir(DATA_ROOT):
        return out
    for root, _dirs, files in os.walk(DATA_ROOT):
        for f in files:
            if f.lower().endswith((".csv", ".txt")):
                full = os.path.join(root, f)
                rel = os.path.relpath(full, DATA_ROOT).replace("\\", "/")
                out.append({"path": rel, "name": f, "size": os.path.getsize(full)})
    out.sort(key=lambda d: d["path"])
    return out[:500]


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print("vibroacoustic web 已启动： http://127.0.0.1:%d  （Ctrl+C 停止）" % port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止。")


if __name__ == "__main__":
    main()
