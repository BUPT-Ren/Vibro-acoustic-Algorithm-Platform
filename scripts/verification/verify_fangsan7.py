# -*- coding: utf-8 -*-
"""放散7 已标注数据 x vibroacoustic 全部 42 个接口 的真实数据自检。

用法：
    python -m scripts.verification.verify_fangsan7

范围：
    - 数据/放散7 下 8 个已标注文件（正常 3 个、泄漏 5 个，标注同 compare_features.py）
    - vibroacoustic 包全部 42 个公开接口

切片说明（不是接口问题，而是全量会慢或爆内存，故用真实数据切片验证）：
    - dft / fft_recursive / fft_iterative / rfft / power_spectrum：
      从零实现的纯 Python FFT（dft 为 O(n^2)），用 2^14 点切片
    - lfilter / fir_filter / hampel_filter / find_peaks：纯 Python 循环，用 2^14 点切片
    - autocorr / cross_corr：FFT 卷积，用 2^20 点切片
    - ssa / sst / cwt：SVD 或双循环，用 4096 点切片
    - emd / vmd：迭代收敛慢，用 1500~2000 点切片
    - fast_kurtogram / select_band：多次滤波，用 2^16 点切片
    其余接口（welch、stft、包络谱、倒谱、Hilbert、带通、去趋势、阶比分析、
    analyze 流水线等）均在文件全量数据上运行。

输出：
    - results/放散7_全接口验证.csv        逐项结果（文件 x 接口 x 状态）
    - results/放散7_全接口验证/*.png      每个文件的完整流水线出图
"""
import contextlib
import csv
import io
import os

import numpy as np

import vibroacoustic as va
from vibroacoustic import denoise, spectral_enhance
from vibroacoustic import pipeline as pl
# os.path.abspath把相对路径转换成绝对路径
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
# 把图结果存入这个路径
OUT_DIR = os.path.join(ROOT, "results", "放散7_全接口验证")
# 把csv结果存入这个路径
CSV_OUT = os.path.join(ROOT, "results", "放散7_全接口验证.csv")

FILES = [
    ("正常-底噪", os.path.join("数据", "放散7", "底噪", "VK2026731155713.csv")),
    ("正常-底噪", os.path.join("数据", "放散7", "底噪", "VK2026731155731.csv")),
    ("正常-稳压", os.path.join("数据", "放散7", "稳压-3KPA.csv")),
    ("泄漏-放散", os.path.join("数据", "放散7", "放-2.7KPA.csv")),
    ("泄漏-放散", os.path.join("数据", "放散7", "放2-2.7KPA.csv")),
    ("泄漏-放散", os.path.join("数据", "放散7", "放3-3KPA.csv")),
    ("泄漏-放散", os.path.join("数据", "放散7", "放2-3KPA.csv")),
    ("泄漏-放散", os.path.join("数据", "放散7", "放-3KPA.csv")),
]

# 位掩码
S14 = 1 << 14
S20 = 1 << 20

# 执行一个fn，存储在内存里
def quiet(fn):
    """执行一个无参函数并捕获其打印到 stdout 的文本。

    Parameters
    ----------
    fn : callable
        无参数的函数对象。

    Returns
    -------
    str
        fn 运行期间打印到 stdout 的全部内容。
    """
    # 创建一个内存缓冲区
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        fn()
    return buf.getvalue()

# 执行测试 把所有结果按照列表返回
def make_cases(x, fs):
    """构造算法模块接口的测试用例列表。

    Parameters
    ----------
    x : ndarray
        一维（已去直流/趋势的）真实信号。
    fs : float
        采样率，单位 Hz，fs > 0。

    Returns
    -------
    list
        元素为 (名称 str, 可调用对象 callable) 的用例列表。
    """
    # 为不同用例准备不同长度的测试数据
    # 不同算法对输入长度的有需求，短输入跑快算法，长输入跑需要更多数据的算法
    # 大多数 FFT/滤波/去噪
    x14 = x[:S14]
    # SSA、SST、CWT（需要中等长度）
    x4096 = x[:4096]
    # 谱峭度、快速峭度图（需要统计量稳定）
    x65536 = x[:65536]
    # EMD、VMD（迭代慢，用短数据）
    x2000 = x[:2000]
    x1500 = x[:1500]
    # 自相关/互相关（需要长数据才有统计意义）
    x1m = x[:S20]
    xp = np.arange(1000) / fs  # 1000个时间点
    xfp = x[2000:3000]  # 1000个时间点
    xq = np.linspace(xp[0], xp[-1], 2000)

    return [
        ("fft.dft", lambda: va.dft(x[:1024])),
        # 递归分治思想实现fft
        ("fft.fft_recursive", lambda: va.fft_recursive(x14)),
        # 迭代的方法实现fft
        ("fft.fft_iterative", lambda: va.fft_iterative(x14)),
        # 实数输入的fft
        ("fft.rfft", lambda: va.rfft(x14)),
        ("fft.hann", lambda: va.hann(S14)),
        ("fft.hamming", lambda: va.hamming(S14)),
        ("fft.blackman", lambda: va.blackman(S14)),
        ("fft.power_spectrum", lambda: va.power_spectrum(x14, fs)),
        ("basic_dsp.stft", lambda: va.stft(x, fs, nperseg=512)),
        # 自相关函数
        ("basic_dsp.autocorr", lambda: va.autocorr(x1m)),
        # 计算互相关函数 这里是x1m和他自己的时间反转的互相关函数
        ("basic_dsp.cross_corr", lambda: va.cross_corr(x1m, x1m[::-1])),
        # 计算韦尔奇功率谱
        ("basic_dsp.welch_psd", lambda: va.welch_psd(x, fs, nperseg=16384)),
        # 低通滤波器
        ("basic_dsp.lfilter", lambda: va.lfilter([0.5, 0.3], [1.0, -0.2], x14)),
        # 有限冲激响应
        ("basic_dsp.fir_filter", lambda: va.fir_filter([0.2, 0.5, 0.2], x14)),
        # 去直流 / 去趋势
        ("denoise.detrend_demean", lambda: va.detrend_demean(x)),
        # 在时域上做数据清洗 去掉离群的点
        ("denoise.hampel_filter", lambda: va.hampel_filter(x14)),
        # 带通
        ("denoise.bandpass", lambda: denoise.bandpass(x, fs, 10e3, 100e3)),
        # SVD分解
        ("denoise.denoise_svd", lambda: va.denoise_svd(x, keep_components=8)),
        # 小波降噪
        ("denoise.wavelet_denoise", lambda: va.wavelet_denoise(x14)),
        # 奇异值分析
        ("denoise.ssa", lambda: va.ssa(x4096, window_len=2048, n_components=6)),
        # 求希尔伯特包络
        ("spectral_enhance.hilbert_envelope", lambda: va.hilbert_envelope(x)),
        # 带通滤波器
        ("spectral_enhance.bandpass", lambda: spectral_enhance.bandpass(x, fs, 10e3, 100e3)),
        # 求包络谱
        ("spectral_enhance.envelope_spectrum", lambda: va.envelope_spectrum(x, fs)),
        # 实信号的倒谱
        ("spectral_enhance.real_cepstrum", lambda: va.real_cepstrum(x)),
        # 计算峭度
        ("spectral_enhance.select_band_by_envelope_kurtosis",
         lambda: va.select_band_by_envelope_kurtosis(x65536, fs, 5e3, 200e3)),
        # 计算快速峭度图
        ("spectral_enhance.fast_kurtogram", lambda: va.fast_kurtogram(x65536, fs, n_levels=3)),
        # ewt分解
        ("decompose.ewt", lambda: va.ewt(x14, fs, N=5)),
        # 计算sst
        ("decompose.sst", lambda: va.sst(x4096, fs, max_scale=32, n_freqs=32)),
        # 连续小波变换
        ("decompose.cwt_scalogram", lambda: va.cwt_scalogram(x4096, fs, max_scale=32)),
        # 经验模态分解
        ("decompose.emd_decompose", lambda: va.emd_decompose(x2000)),
        # 变分模态分解
        ("decompose.vmd_component", lambda: va.vmd_component(x1500, fs)),
        # 等角度重采样
        ("order_analysis.angular_resample", lambda: va.angular_resample(x, fs, 1200.0)),
        # 阶次谱
        ("order_analysis.order_spectrum", lambda: va.order_spectrum(x, fs, 1200.0)),
        # 线性插值
        ("interp.linear_interp", lambda: va.linear_interp(xp, xfp, xq)),
        # 自然三次样条插值
        ("interp.natural_cubic_spline", lambda: va.natural_cubic_spline(xp, xfp, xq)),
        # 峰值检测
        ("peak_detect.find_peaks", lambda: va.find_peaks(x14, height=0.001, distance=100)),
    ]

# 跑一套信号处理的完整流程
def make_pipeline_cases(x, fs, path, outdir):
    """构造 pipeline 模块接口的测试用例列表。

    Parameters
    ----------
    x : ndarray
        一维（已去直流/趋势的）真实信号。
    fs : float
        采样率，单位 Hz，fs > 0。
    path : str
        CSV 文件路径。
    outdir : str
        分析结果输出目录。

    Returns
    -------
    list
        元素为 (名称 str, 可调用对象 callable) 的用例列表。
    """
    # 先算一次 Welch 功率谱，供下面的 report_peaks / band_power_summary 使用
    f, p = va.welch_psd(va.detrend_demean(x), fs, nperseg=16384)
    return [
        # 读取 CSV 前 3 行元信息（采样率、起始时间、通道、列名等）
        ("pipeline.read_meta", lambda: pl.read_meta(path)),
        # 读取 CSV 的信号列（第 2 列），这里只读前 100 行做冒烟验证
        ("pipeline.load_signal", lambda: pl.load_signal(path, max_rows=100)),
        # 整倍抽取降采样到 fs/2（取前 2^14 点做验证）
        ("pipeline.decimate", lambda: pl.decimate(x[:S14], fs, fs / 2.0)),
        # 把谱转成 dB 后用 prominence 找主要谱峰并打印
        ("pipeline.report_peaks", lambda: pl.report_peaks(f, p, "test", min_prom_db=3.0)),
        # 按 4 个频带（0-1k / 1k-10k / 10k-100k / 100k-500k Hz）汇总能量占比
        ("pipeline.band_power_summary", lambda: pl.band_power_summary(f, p)),
        # 完整流水线：读 -> 去趋势 -> Welch -> 包络谱 -> 倒谱 -> Kurtogram -> 出图
        ("pipeline.analyze", lambda: pl.analyze(path, outdir)),
    ]

# 跑数据
def run_file(label, rel, outdir):
    """对单个 CSV 文件执行全部接口自检。

    # Parameters
    ----------
    label : str
        文件标注，如 "正常-稳压" / "泄漏-放散"。
    rel : str
        CSV 相对路径。
    outdir : str
        分析结果输出目录。

    Returns
    -------
    tuple
        (label, fname, fs, n, rows)；rows 为 (接口名, 状态, 错误) 列表。
    """
    path = os.path.join(ROOT, rel)
    fname = os.path.basename(path)
    meta = pl.read_meta(path)
    fs = meta["fs"]
    x = pl.load_signal(path)
    n = len(x)
    rows = []
    for name, fn in make_cases(x, fs) + make_pipeline_cases(x, fs, path, outdir):
        try:
            quiet(fn)
            rows.append((name, "PASS", ""))
        except Exception as e:  # noqa: BLE001
            rows.append((name, "FAIL", "%s: %s" % (type(e).__name__, e)))
    return label, fname, fs, n, rows


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    all_rows = []
    fails = []
    total = 0
    n_pass = 0
    print("file | label | fs(Hz) | n | pass/total | failed_interfaces")
    print("-" * 100)
    for label, rel in FILES:
        try:
            label, fname, fs, n, rows = run_file(label, rel, OUT_DIR)
        except Exception as e:  # noqa: BLE001
            print("%s | %s | LOAD_FAIL: %s" % (os.path.basename(rel), label, e))
            continue
        passes = sum(1 for _, s, _ in rows if s == "PASS")
        file_fails = [(name, err) for name, s, err in rows if s == "FAIL"]
        total += len(rows)
        n_pass += passes
        for name, s, err in rows:
            all_rows.append({
                "label": label, "file": fname, "fs": fs, "n": n,
                "interface": name, "status": s, "error": err,
            })
        for name, err in file_fails:
            fails.append((fname, name, err))
        print("%s | %s | %.0f | %d | %d/%d | %s" % (
            fname, label, fs, n, passes, len(rows),
            ",".join(x[0] for x in file_fails) if file_fails else "-"))

    keys = ["label", "file", "fs", "n", "interface", "status", "error"]
    with open(CSV_OUT, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(all_rows)

    print()
    print("总检查 %d | PASS %d | FAIL %d" % (total, n_pass, total - n_pass))
    if fails:
        print("失败明细:")
        for fname, name, err in fails:
            print("  %s -> %s: %s" % (fname, name, err))
    else:
        print("无失败。")
    print("结果CSV:", CSV_OUT)
    print("PNG目录:", OUT_DIR)


if __name__ == "__main__":
    main()
