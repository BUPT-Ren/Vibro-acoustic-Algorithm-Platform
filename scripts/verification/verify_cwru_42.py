# -*- coding: utf-8 -*-
"""CWRU 97/105/118/130  x  vibroacoustic 全部 42 个接口。

与 verify_fangsan7.py 保持同一套接口清单：
    36 个模块接口 + 6 个 pipeline 接口。

与放散7 验证的区别仅在测试输入：
    - CWRU 数据统一到 12 kHz；
    - 带通/选带参数按 12 kHz 奈奎斯特频率设置；
    - 阶比分析使用文件内实际转速。

输出：
    results/CWRU_42接口验证.csv
    results/CWRU_42接口验证/接口汇总.csv
    results/CWRU_42接口验证/<编号>.png
"""
import contextlib
import csv
import io
import os
import time

import numpy as np
from scipy.io import loadmat

import vibroacoustic as va
from vibroacoustic import denoise, spectral_enhance
from vibroacoustic import pipeline as pl
from vibroacoustic.pipeline import decimate

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DATA_DIR = os.path.join(ROOT, "数据", "CWRU", "12k_DE")
OUT_DIR = os.path.join(ROOT, "results", "CWRU_42接口验证")
CSV_DIR = os.path.join(OUT_DIR, "csv")
CSV_OUT = os.path.join(ROOT, "results", "CWRU_42接口验证.csv")

FS_UNIFIED = 12000.0
FILES = [
    (97, "正常", 48000.0),
    (105, "内圈", 12000.0),
    (118, "滚动体", 12000.0),
    (130, "外圈", 12000.0),
]

S14 = 1 << 14
S20 = 1 << 20


def quiet(fn):
    """执行无参函数并捕获 stdout。"""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        fn()
    return buf.getvalue()


def load_de(file_no, orig_fs):
    """读取 DE 通道，统一到 12 kHz；返回 (x, fs, rpm, key)。"""
    d = loadmat(os.path.join(DATA_DIR, "%d.mat" % file_no))
    keys = [k for k in d if k.endswith("_DE_time")]
    if len(keys) != 1:
        raise ValueError("%d.mat 的 DE 通道不唯一：%s" % (file_no, keys))
    key = keys[0]
    x = np.asarray(d[key], dtype=np.float64).ravel()
    rpm = float(np.asarray(d[key.replace("_DE_time", "RPM")]).ravel()[0])
    fs = float(orig_fs)
    if fs > FS_UNIFIED:
        x, fs = decimate(x, fs, FS_UNIFIED)
    return np.asarray(x, dtype=np.float64), float(fs), rpm, key


def export_pipeline_csv(file_no, label, x, fs):
    """导出 pipeline 要求的 3 行头 CSV（时间, 信号）。"""
    path = os.path.join(CSV_DIR, "%d.csv" % file_no)
    n = len(x)
    t = np.arange(n, dtype=np.float64) / fs
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Sampling", "%.10g" % fs,
                    "Save start time", "CWRU_%d_%s" % (file_no, label)])
        w.writerow(["ax+b", "CH1(CWRU 12k DE)"])
        w.writerow(["Time(s)", "dev1/AIN1"])
        w.writerows(zip(("%.7f" % v for v in t),
                        ("%.9g" % v for v in x)))
    return path


def make_cases(x, fs, rpm):
    """36 个模块接口；参数与 verify_fangsan7.py 一致，仅适配 12 kHz。"""
    x14 = x[:S14]
    x4096 = x[:4096]
    x65536 = x[:65536]
    x2000 = x[:2000]
    x1500 = x[:1500]
    x1m = x[:S20]
    xp = np.arange(1000) / fs
    xfp = x[2000:3000]
    xq = np.linspace(xp[0], xp[-1], 2000)
    # 12 kHz 数据可用的共振带
    band_lo = max(1000.0, 0.08 * fs)
    band_hi = min(5400.0, 0.45 * fs)
    peak_h = float(3.0 * np.std(x14))

    return [
        ("fft.dft", lambda: va.dft(x[:1024])),
        ("fft.fft_recursive", lambda: va.fft_recursive(x14)),
        ("fft.fft_iterative", lambda: va.fft_iterative(x14)),
        ("fft.rfft", lambda: va.rfft(x14)),
        ("fft.hann", lambda: va.hann(S14)),
        ("fft.hamming", lambda: va.hamming(S14)),
        ("fft.blackman", lambda: va.blackman(S14)),
        ("fft.power_spectrum", lambda: va.power_spectrum(x14, fs)),
        ("basic_dsp.stft", lambda: va.stft(x, fs, nperseg=512)),
        ("basic_dsp.autocorr", lambda: va.autocorr(x1m)),
        ("basic_dsp.cross_corr", lambda: va.cross_corr(x1m, x1m[::-1])),
        ("basic_dsp.welch_psd", lambda: va.welch_psd(x, fs, nperseg=16384)),
        ("basic_dsp.lfilter",
         lambda: va.lfilter([0.5, 0.3], [1.0, -0.2], x14)),
        ("basic_dsp.fir_filter", lambda: va.fir_filter([0.2, 0.5, 0.2], x14)),
        ("denoise.detrend_demean", lambda: va.detrend_demean(x)),
        ("denoise.hampel_filter", lambda: va.hampel_filter(x14)),
        ("denoise.bandpass", lambda: denoise.bandpass(x, fs, band_lo, band_hi)),
        ("denoise.denoise_svd", lambda: va.denoise_svd(x, keep_components=8)),
        ("denoise.wavelet_denoise", lambda: va.wavelet_denoise(x14)),
        ("denoise.ssa",
         lambda: va.ssa(x4096, window_len=2048, n_components=6)),
        ("spectral_enhance.hilbert_envelope",
         lambda: va.hilbert_envelope(x)),
        ("spectral_enhance.bandpass",
         lambda: spectral_enhance.bandpass(x, fs, band_lo, band_hi)),
        ("spectral_enhance.envelope_spectrum",
         lambda: va.envelope_spectrum(x, fs)),
        ("spectral_enhance.real_cepstrum", lambda: va.real_cepstrum(x)),
        ("spectral_enhance.select_band_by_envelope_kurtosis",
         lambda: va.select_band_by_envelope_kurtosis(
             x65536, fs, band_lo, band_hi)),
        ("spectral_enhance.fast_kurtogram",
         lambda: va.fast_kurtogram(x65536, fs, n_levels=3)),
        ("decompose.ewt", lambda: va.ewt(x14, fs, N=5)),
        ("decompose.sst",
         lambda: va.sst(x4096, fs, max_scale=32, n_freqs=32)),
        ("decompose.cwt_scalogram",
         lambda: va.cwt_scalogram(x4096, fs, max_scale=32)),
        ("decompose.emd_decompose", lambda: va.emd_decompose(x2000)),
        ("decompose.vmd_component", lambda: va.vmd_component(x1500, fs)),
        ("order_analysis.angular_resample",
         lambda: va.angular_resample(x, fs, rpm)),
        ("order_analysis.order_spectrum",
         lambda: va.order_spectrum(x, fs, rpm)),
        ("interp.linear_interp", lambda: va.linear_interp(xp, xfp, xq)),
        ("interp.natural_cubic_spline",
         lambda: va.natural_cubic_spline(xp, xfp, xq)),
        ("peak_detect.find_peaks",
         lambda: va.find_peaks(x14, height=peak_h, distance=100)),
    ]


def make_pipeline_cases(x, fs, path, outdir):
    """6 个 pipeline 接口。"""
    f, p = va.welch_psd(va.detrend_demean(x), fs, nperseg=16384)
    return [
        ("pipeline.read_meta", lambda: pl.read_meta(path)),
        ("pipeline.load_signal", lambda: pl.load_signal(path, max_rows=100)),
        ("pipeline.decimate",
         lambda: pl.decimate(x[:S14], fs, fs / 2.0)),
        ("pipeline.report_peaks",
         lambda: pl.report_peaks(f, p, "CWRU", min_prom_db=3.0)),
        ("pipeline.band_power_summary",
         lambda: pl.band_power_summary(f, p)),
        ("pipeline.analyze", lambda: pl.analyze(path, outdir)),
    ]


def run_file(file_no, label, orig_fs):
    x, fs, rpm, key = load_de(file_no, orig_fs)
    path = export_pipeline_csv(file_no, label, x, fs)
    rows = []
    cases = make_cases(x, fs, rpm) + make_pipeline_cases(
        x, fs, path, OUT_DIR)
    for name, fn in cases:
        t0 = time.time()
        try:
            quiet(fn)
            status, err = "PASS", ""
        except Exception as e:  # noqa: BLE001
            status, err = "FAIL", "%s: %s" % (type(e).__name__, e)
        rows.append({
            "file_no": file_no,
            "file": "%d.mat" % file_no,
            "label": label,
            "channel": key,
            "fs": fs,
            "n": len(x),
            "rpm": rpm,
            "interface": name,
            "status": status,
            "elapsed_ms": round((time.time() - t0) * 1000.0, 2),
            "error": err,
        })
    return rows


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    os.makedirs(CSV_DIR, exist_ok=True)
    all_rows = []
    interface_stats = {}

    print("file | label | fs(Hz) | n | pass/total | failed_interfaces")
    print("-" * 100)
    for file_no, label, orig_fs in FILES:
        rows = run_file(file_no, label, orig_fs)
        all_rows.extend(rows)
        fails = [r["interface"] for r in rows if r["status"] == "FAIL"]
        n_pass = len(rows) - len(fails)
        print("%d.mat | %s | %.0f | %d | %d/%d | %s" % (
            file_no, label, rows[0]["fs"], rows[0]["n"],
            n_pass, len(rows), ",".join(fails) if fails else "-"))
        for r in rows:
            st = interface_stats.setdefault(
                r["interface"], {"pass": 0, "total": 0, "ms": 0.0})
            st["total"] += 1
            st["ms"] += r["elapsed_ms"]
            if r["status"] == "PASS":
                st["pass"] += 1

    keys = ["file_no", "file", "label", "channel", "fs", "n", "rpm",
            "interface", "status", "elapsed_ms", "error"]
    def dump_detail(path):
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=keys)
            w.writeheader()
            w.writerows(all_rows)

    detail_path = CSV_OUT
    try:
        dump_detail(detail_path)
    except PermissionError:
        detail_path = os.path.splitext(CSV_OUT)[0] + "_new.csv"
        dump_detail(detail_path)
        print("提示: 明细 CSV 被占用，已写入", detail_path)

    sum_path = os.path.join(OUT_DIR, "接口汇总.csv")

    def dump_summary(path):
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["interface", "pass", "total", "avg_ms"])
            for name, st in interface_stats.items():
                w.writerow([name, st["pass"], st["total"],
                            round(st["ms"] / st["total"], 2)])

    try:
        dump_summary(sum_path)
    except PermissionError:
        sum_path = os.path.splitext(sum_path)[0] + "_new.csv"
        dump_summary(sum_path)
        print("提示: 接口汇总被占用，已写入", sum_path)

    total = len(all_rows)
    n_pass = sum(1 for r in all_rows if r["status"] == "PASS")
    print()
    print("接口数: %d | 总检查: %d | PASS: %d | FAIL: %d"
          % (len(interface_stats), total, n_pass, total - n_pass))
    if total - n_pass:
        print("失败明细:")
        for r in all_rows:
            if r["status"] == "FAIL":
                print("  %s -> %s: %s"
                      % (r["file"], r["interface"], r["error"]))
    else:
        print("无失败。")
    print("结果CSV:", detail_path)
    print("接口汇总:", sum_path)
    print("PNG目录:", OUT_DIR)


if __name__ == "__main__":
    main()
