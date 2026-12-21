# -*- coding: utf-8 -*-
"""真实 CSV 数据的信号处理流水线，可编程调用。

流水线：读取 -> 去直流/趋势 -> Welch 功率谱 -> Hilbert 包络谱 -> 倒谱
        -> 谱峭度选带（简化 Kurtogram）-> 峰值检测 -> 输出统计与 PNG 图。

依赖 pandas（读 CSV）；matplotlib 仅在需要画图时使用。
"""
import csv  # 导入 csv：用于逐行读取 CSV 头部元信息
import os  # 导入 os：用于路径拼接与创建目录

import numpy as np  # 导入 numpy：用于数组运算
import pandas as pd  # 导入 pandas：用于高效读取大型 CSV
from scipy import signal as sg  # 导入 scipy.signal：提供 find_peaks、decimate

from . import basic_dsp as bd  # 导入包内 basic_dsp 模块（Welch PSD 等）
from .compat import trapz  # 兼容 NumPy 1.x/2.x 的梯形积分函数
from . import denoise as dn  # 导入包内 denoise 模块（去直流/趋势等）
from . import spectral_enhance as se  # 导入包内 spectral_enhance 模块（包络/倒谱/Kurtogram）


def read_meta(path):
    """读取 CSV 前 3 行元信息。

    Parameters
    ----------
    path : str
        CSV 文件路径。

    Returns
    -------
    dict
        含键：fs（采样率，单位 Hz，float）、start_time（str）、
        channel（str）、columns（list[str]）。
    """
    # 以 UTF-8 文本方式打开 CSV 文件
    with open(path, "r", newline="", encoding="utf-8") as f:
        # 创建 CSV 读取器
        r = csv.reader(f)
        # 读第 1 行：Sampling,<fs>,Save start time,<时间戳>
        line1 = next(r)
        # 读第 2 行：ax+b,CH1(...)
        line2 = next(r)
        # 读第 3 行：列名（Time(s),dev1/AIN1）
        line3 = next(r)
    # 第 1 行第 2 列是采样率，转成 float
    fs = float(line1[1])
    # 第 1 行第 4 列是保存起始时间（缺失则为空串）
    start_time = line1[3] if len(line1) > 3 else ""
    # 第 2 行第 2 列是通道标定信息（缺失则为空串）
    channel = line2[1] if len(line2) > 1 else ""
    # 汇总元信息为字典并返回
    return {"fs": fs, "start_time": start_time, "channel": channel, "columns": line3}


def load_signal(path, max_rows=None):
    """读取 CSV 的信号列（第 2 列）。

    Parameters
    ----------
    path : str
        CSV 文件路径。
    max_rows : int or None, optional
        最多读取的数据行数；None 表示读全部。

    Returns
    -------
    ndarray
        一维 float32 信号。
    """
    # 用 pandas 读取 CSV：跳过前 3 行元信息，只取第 2 列（信号列）
    df = pd.read_csv(
        path,
        skiprows=3,  # 跳过前 3 行头部
        header=None,  # 无表头
        usecols=[1],  # 只读第 2 列（索引 1）
        engine="c",  # 用 C 引擎加快读取
        dtype=np.float32,  # 以 float32 读取以省内存
        nrows=max_rows,  # 限制读取行数
    )
    # 取 DataFrame 第一列并转成一维 float32 数组返回
    return df.iloc[:, 0].to_numpy(dtype=np.float32).ravel()


def decimate(x, fs, target_fs):
    """按整数倍抽取降采样。

    Parameters
    ----------
    x : array_like
        一维信号。
    fs : float
        原采样率，单位 Hz，fs > 0。
    target_fs : float
        想降到多少的采样频率
        目标采样率，单位 Hz，target_fs > 0。

    Returns
    -------
    y : ndarray
        抽取后的信号（float32）。
    new_fs : float
        抽取后的采样率，单位 Hz。
    """
    # 原采样率已不高于目标采样率时无需抽取，直接返回
    if fs <= target_fs:
        return x, fs
    # 计算抽取倍数（四舍五入）
    q = int(round(fs / target_fs))
    # 倍数为 1 时同样无需抽取
    if q <= 1:
        return x, fs
    # 用 FIR 抗混叠滤波 + 抽取，zero_phase 保证无相位失真
    y = sg.decimate(x.astype(np.float64), q, ftype="fir", zero_phase=True)
    # 转回 float32 并返回新采样率
    return y.astype(np.float32), fs / q


def report_peaks(freqs, mag, label, min_prom_db=20.0, distance_hz=100.0, n_top=12):
    """把谱转 dB 后找主要谱峰并打印（无返回值）。

    Parameters
    ----------
    freqs : array_like
        频率轴，一维递增。
    mag : array_like
        谱幅值/功率，与 freqs 等长。
    label : str
        打印用的标签。
    min_prom_db : 峰的突出度，用来判断是否可以看作一个峰float, optional
        峰值最小 prominence（dB），min_prom_db >= 0。
    distance_hz : float, optional
        相邻峰最小频率间隔，单位 Hz，distance_hz > 0。
    n_top : int, optional
        打印前 n_top 个峰，n_top >= 1。

    Returns
    -------
    None
    """
    # 把幅值谱统一转成 float64 数组
    mag = np.asarray(mag, dtype=np.float64)
    # 转为相对最大峰的对数谱（dB），加 1e-30 防止 log(0)
    mag_db = 10.0 * np.log10(mag / mag.max() + 1e-30)
    # 计算频率分辨率（相邻频点的频率间隔）
    bin_hz = freqs[1] - freqs[0] if len(freqs) > 1 else 1.0
    # 把最小频率间隔换算成最小样本数间隔
    distance_bins = max(1, int(round(distance_hz / bin_hz)))
    # 用 scipy.find_peaks 按 prominence 与 distance 找峰
    idx, _ = sg.find_peaks(mag_db, prominence=min_prom_db, distance=distance_bins)
    # 找不到峰时打印提示并返回
    if len(idx) == 0:
        print("[%s] 未检测到明显谱峰（prominence >= %.0f dB）" % (label, min_prom_db))
        return
    # 对找到的峰按幅值从大到小排序
    order = np.argsort(-mag_db[idx])
    # 打印标题
    print("[%s] 主要谱峰（dB 相对最大峰）" % label)
    # 打印前 n_top 个峰的频率与相对幅值
    for i in order[:n_top]:
        print("  %10.1f Hz  %7.1f dB" % (freqs[idx[i]], mag_db[idx[i]]))


def band_power_summary(f, p):
    """按 4 个频带汇总能量占比并打印（无返回值）。

    Parameters
    ----------
    f : array_like
        频率轴，一维递增。
    p : array_like
        功率谱，与 f 等长。

    Returns
    -------
    None
    """
    # 定义 4 个关注的频带（Hz）
    bands = [(0, 1e3), (1e3, 10e3), (10e3, 100e3), (100e3, 500e3)]
    # 计算全频带总能量（对功率谱做梯形积分）
    total = trapz(p, f)
    # 打印标题
    print("[频带能量占比]")
    # 逐频带计算能量占比
    for lo, hi in bands:
        # 取出落在 [lo, hi] 内的频点掩码
        m = (f >= lo) & (f <= hi)
        # 计算该频带能量占比（总能量为 0 时取 0，避免除零）
        frac = trapz(p[m], f[m]) / total if total > 0 else 0.0
        # 打印该频带的能量占比
        print("  %6.0f - %6.0f Hz : %6.2f%%" % (lo, hi, 100 * frac))


def analyze(path, outdir, seg_sec=None, decimate_fs=None, max_rows=None,
            cep_max_ms=50.0, env_max_hz=None):
    """对单个 CSV 文件执行完整信号处理流水线并保存 PNG。

    Parameters
    ----------
    path : str
        CSV 文件路径。
    outdir : str
        输出目录（PNG 写入 outdir/<文件名>.png）。
    seg_sec : float or None, optional
        只取前 seg_sec 秒（seg_sec > 0）；None 表示不截取。
    decimate_fs : float or None, optional
        目标采样率，单位 Hz，> 0；高于当前采样率则整倍抽取。
    max_rows : int or None, optional
        最多读取的数据行数；None 表示读全部。
    cep_max_ms : float, optional
        包络倒谱图的最大 quefrency，单位 ms，cep_max_ms > 0。
    env_max_hz : float or None, optional
        包络谱横轴上限，单位 Hz；None 时高频数据自动取 min(Nyquist, 2000)，
        避免把 0~2 kHz 的包络信息挤在 0~Nyquist 的最左边。

    Returns
    -------
    None
    """
    # 读取 CSV 头部元信息
    meta = read_meta(path)
    # 取出采样率
    fs = meta["fs"]
    # 读取信号列
    x = load_signal(path, max_rows=max_rows)
    # 采样点数 n
    n = len(x)
    # 时长 dur = n / fs
    dur = n / fs

    # 打印分隔线与文件信息
    print("=" * 70)
    print("文件:", os.path.basename(path))
    print("采样率: %.0f Hz | 采样点数: %d | 时长: %.3f s" % (fs, n, dur))
    print("起始时间:", meta["start_time"], "| 通道:", meta["channel"])

    # 需要截取时，只保留前 seg_sec 秒
    if seg_sec is not None:
        seg_n = int(seg_sec * fs)
        if seg_n < n:
            x = x[:seg_n]
            n = len(x)
            print("截取前 %.3f s（%d 点）" % (seg_sec, n))

    # 打印原始信号的统计量
    print("\n[原始统计] min=%.6g max=%.6g mean=%.6g std=%.6g 峰峰值=%.6g"
          % (x.min(), x.max(), x.mean(), x.std(), x.ptp()))

    # 需要降采样且当前采样率更高时执行抽取
    if decimate_fs is not None and fs > decimate_fs:
        x, fs = decimate(x, fs, decimate_fs)
        n = len(x)
        print("抽取后采样率: %.0f Hz，点数 %d" % (fs, n))

    # 去直流 + 去线性趋势
    xd = dn.detrend_demean(x)
    # 打印去趋势后的统计量
    print("[去直流/趋势后] std=%.6g 峰峰值=%.6g" % (xd.std(), xd.ptp()))

    # Welch 功率谱：段长取 min(信号长度, 2^14)
    nperseg = min(len(xd), 2 ** 14)
    f, p = bd.welch_psd(xd, fs, nperseg=nperseg)
    # Hilbert 包络谱
    fe, es = se.envelope_spectrum(xd, fs)
    # 包络倒谱：对 Hilbert 包络的平方做实倒谱，突出周期性调制/冲击，
    # 比直接对原始信号做倒谱更有物理意义。
    env = se.hilbert_envelope(xd)
    env = env - np.mean(env)
    cep = se.real_cepstrum(env ** 2)
    # 最大 quefrency 换算成秒
    cep_max_s = cep_max_ms / 1000.0
    # 最小 quefrency（跳过 quefrency≈0 的谱边缘伪峰）
    cep_min_s = 1e-4
    # 起始样本索引（至少 1）
    start = max(1, int(cep_min_s * fs))
    # 计算要保留的倒谱点数
    n_cep = min(len(cep) - start, max(1, int(cep_max_s * fs) - start))
    # 截取倒谱到目标范围
    cep = cep[start:start + n_cep]
    # 构造 quefrency 轴（秒）
    qf = np.arange(start, start + n_cep) / fs

    # Kurtogram 输入长度限制在 2^20 以内以控制计算量
    kg_n = min(len(xd), 2 ** 20)
    # 计算简化 Kurtogram（限带 0.01fs~0.45fs，避免滤波器不稳定）
    kg = se.fast_kurtogram(xd[:kg_n], fs, n_levels=5, low=0.01 * fs, high=0.45 * fs)

    # 打印 Welch PSD 主峰与频带能量占比
    print("\n[Welch PSD 主峰]")
    report_peaks(f, p, "Welch PSD", min_prom_db=10.0, distance_hz=100.0)
    band_power_summary(f, p)
    # 打印包络谱主峰
    print("[包络谱主峰]")
    report_peaks(fe, es, "envelope", min_prom_db=15.0, distance_hz=100.0)
    # 打印 Kurtogram 最佳共振带
    print("[Kurtogram 最佳共振带] %.1f - %.1f Hz (中心 %.1f Hz, 带宽 %.1f Hz), 峭度 %.3f"
          % (kg["low"], kg["high"], kg["center"], kg["bandwidth"], kg["kurtosis"]))

    # 创建输出目录（若不存在）
    os.makedirs(outdir, exist_ok=True)
    # 取出不含扩展名的文件基名，用于命名 PNG
    base = os.path.splitext(os.path.basename(path))[0]
    # 在需要画图时才导入 matplotlib，并切到无界面后端
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    # 创建 3 行 2 列的子图布局
    fig, axs = plt.subplots(3, 2, figsize=(16, 12))
    # 时间轴（秒）
    tt = np.arange(len(xd)) / fs
    # 波形最多画 2000 个点，避免高采样率时糊成一片
    n_plot = min(len(xd), 2000)
    # 画去趋势后的波形（横轴单位 ms）
    axs[0, 0].plot(tt[:n_plot] * 1e3, xd[:n_plot], lw=0.3)
    axs[0, 0].set_title("waveform (detrended, first %.3g ms)" % (n_plot / fs * 1e3))
    axs[0, 0].set_xlabel("t / ms")
    axs[0, 0].set_ylabel("amplitude")
    axs[0, 0].set_xlim(0, tt[n_plot - 1] * 1e3 if n_plot > 1 else 1.0)
    axs[0, 0].grid(True, alpha=0.3)

    # 频率轴单位：大范围时用 kHz，避免 6 位数字刻度挤在一起
    nyq = 0.5 * fs
    use_khz = nyq >= 10000.0
    fdiv = 1000.0 if use_khz else 1.0
    funit = "kHz" if use_khz else "Hz"
    f_lo = max(1e-6, float(f[1])) if len(f) > 1 else 1e-6

    # Welch PSD（对数频率轴，全频段）
    axs[0, 1].semilogx(f[1:] / fdiv, p[1:])
    axs[0, 1].set_xlim(max(f_lo / fdiv, 1e-6), nyq / fdiv)
    axs[0, 1].set_title("Welch PSD (log freq, 0-%.3g %s)" % (nyq / fdiv, funit))
    axs[0, 1].set_xlabel("f / " + funit)
    axs[0, 1].grid(True, which="both", alpha=0.3)

    # Welch PSD（线性频率轴，全频段）
    mask_low = f <= nyq
    axs[1, 0].semilogy(f[mask_low] / fdiv, p[mask_low])
    axs[1, 0].set_xlim(0, nyq / fdiv)
    axs[1, 0].set_title("Welch PSD (0-%.3g %s)" % (nyq / fdiv, funit))
    axs[1, 0].set_xlabel("f / " + funit)
    axs[1, 0].grid(True, which="both", alpha=0.3)

    # 包络谱：默认缩放到低频段（0~2 kHz），避免有用信息挤在最左边
    if env_max_hz is None:
        env_hi = min(nyq, 2000.0)
    else:
        env_hi = min(max(float(env_max_hz), 1e-6), nyq)
    emask = (fe <= env_hi) & (es > 0)
    axs[1, 1].semilogy(fe[emask] / fdiv, es[emask])
    axs[1, 1].set_xlim(0, env_hi / fdiv)
    axs[1, 1].set_title("envelope spectrum (0-%.3g %s)" % (env_hi / fdiv, funit))
    axs[1, 1].set_xlabel("f / " + funit)
    axs[1, 1].grid(True, which="both", alpha=0.3)

    # 画包络倒谱
    axs[2, 0].plot(qf * 1e3, cep)
    axs[2, 0].set_title("envelope cepstrum (%.1f-%.0f ms)"
                        % (cep_min_s * 1e3, cep_max_ms))
    axs[2, 0].set_xlabel("quefrency / ms")
    axs[2, 0].set_xlim(cep_min_s * 1e3, cep_max_ms)
    axs[2, 0].grid(True, alpha=0.3)

    # 右下角子图关闭坐标轴，用来写摘要文本
    axs[2, 1].axis("off")
    axs[2, 1].text(
        0.02, 0.95,
        "fs=%.0f Hz\nNyquist: %.0f Hz\nn=%d\ndur=%.3f s\n"
        "kurtogram band: %.1f-%.1f Hz"
        % (fs, nyq, n, dur, kg["low"], kg["high"]),
        va="top", fontsize=9,
    )
    # 自动调整布局
    fig.tight_layout()
    # 拼接输出 PNG 路径
    out_png = os.path.join(outdir, base + ".png")
    # 保存图片
    fig.savefig(out_png, dpi=110)
    # 关闭图形释放内存
    plt.close(fig)
    # 打印保存路径
    print("\n图已保存:", out_png)
