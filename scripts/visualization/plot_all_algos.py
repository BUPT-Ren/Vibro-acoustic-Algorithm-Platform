# -*- coding: utf-8 -*-
"""放散7 已标注 8 文件：为每个文件生成全部算法的可视化图。

用法：
    python -m scripts.visualization.plot_all_algos

每个文件输出 6 张图到 results/放散7_全接口验证/，并按类别分到
    01_总览 / 02_时频分解 / 03_分解模态 / 04_去噪对比 /
    05_阶比相关峰值 / 06_基础参考实现 子目录。

说明：可视化代码放在脚本层，不进入 vibroacoustic 包（保持包是纯算法库）。
EMD/VMD/SSA/SST/CWT 等全量数据会过慢或爆内存，图中均用真实数据的切片。
"""
import os

import numpy as np

from vibroacoustic import basic_dsp as bd
from vibroacoustic import decompose as dec
from vibroacoustic import denoise as dn
from vibroacoustic import fft as ft
from vibroacoustic import interp as itp
from vibroacoustic import order_analysis as oa
from vibroacoustic import peak_detect as pk
from vibroacoustic.pipeline import analyze, load_signal, read_meta

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "results", "放散7_全接口验证")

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

CAT_SUMMARY = "01_总览"
CAT_TIMEFREQ = "02_时频分解"
CAT_MODES = "03_分解模态"
CAT_DENOISE = "04_去噪对比"
CAT_ORDER_CORR = "05_阶比相关峰值"
CAT_BASIC = "06_基础参考实现"


def _save(fig, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    import matplotlib.pyplot as plt
    plt.close(fig)


def _plot_timefreq(x, fs, base, outdir):
    import matplotlib.pyplot as plt
    fig, axs = plt.subplots(2, 2, figsize=(14, 10))

    xs = x[:16384]
    f, t, S = bd.stft(xs, fs, nperseg=512, noverlap=384)
    db = 20.0 * np.log10(np.abs(S) + 1e-12)
    axs[0, 0].imshow(db, aspect="auto", origin="lower", cmap="viridis",
                     extent=[t[0], t[-1], f[0], f[-1]])
    axs[0, 0].set_ylim(0, 50e3)
    axs[0, 0].set_title("STFT spectrogram (0-50 kHz)")
    axs[0, 0].set_xlabel("t / s")
    axs[0, 0].set_ylabel("f / Hz")

    try:
        coef, _ = dec.cwt_scalogram(x[:4096], fs, max_scale=64)
        axs[0, 1].imshow(np.abs(coef), aspect="auto", origin="lower", cmap="viridis",
                         extent=[0, 4096 / fs, 0, coef.shape[0]])
        axs[0, 1].set_title("CWT scalogram (scale index)")
        axs[0, 1].set_xlabel("t / s")
        axs[0, 1].set_ylabel("scale")
    except Exception as e:  # noqa: BLE001
        axs[0, 1].text(0.5, 0.5, "CWT failed: %s" % e, transform=axs[0, 1].transAxes,
                       ha="center", va="center")

    try:
        Tx, fq, tt = dec.sst(x[:4096], fs, max_scale=64, n_freqs=64)
        axs[1, 0].imshow(Tx, aspect="auto", origin="lower", cmap="viridis",
                         extent=[tt[0], tt[-1], fq[0], fq[-1]])
        axs[1, 0].set_ylim(0, 50e3)
        axs[1, 0].set_title("SST (synchrosqueezed)")
        axs[1, 0].set_xlabel("t / s")
        axs[1, 0].set_ylabel("f / Hz")
    except Exception as e:  # noqa: BLE001
        axs[1, 0].text(0.5, 0.5, "SST failed: %s" % e, transform=axs[1, 0].transAxes,
                       ha="center", va="center")

    modes, _ = dec.ewt(xs, fs, N=4)
    spacing = 1.2 * max(float(np.ptp(m)) for m in modes)
    tt = np.arange(modes.shape[1]) / fs
    for i, m in enumerate(modes):
        axs[1, 1].plot(tt, m + i * spacing, lw=0.5, label="mode%d" % (i + 1))
    axs[1, 1].set_title("EWT modes (N=4)")
    axs[1, 1].set_xlabel("t / s")
    axs[1, 1].legend(fontsize=7)

    _save(fig, os.path.join(outdir, base + "_timefreq.png"))


def _plot_modes(x, fs, base, outdir):
    import matplotlib.pyplot as plt
    fig, axs = plt.subplots(1, 3, figsize=(18, 8))

    # EMD
    try:
        imfs = np.atleast_2d(dec.emd_decompose(x[:2000], select=None))
        tt = np.arange(imfs.shape[1]) / fs
        spacing = 1.2 * max(float(np.ptp(imf)) for imf in imfs[:6])
        for i, imf in enumerate(imfs[:6]):
            axs[0].plot(tt, imf + i * spacing, lw=0.5, label="IMF%d" % (i + 1))
        axs[0].set_title("EMD IMFs")
        axs[0].legend(fontsize=7)
    except Exception as e:  # noqa: BLE001
        axs[0].text(0.5, 0.5, "EMD failed: %s" % e, transform=axs[0].transAxes,
                    ha="center", va="center")
    axs[0].set_xlabel("t / s")

    # VMD
    try:
        from vmdpy import VMD
        u, _, _ = VMD(x[:1500], 2000, 0.0, 4, 0, 1, 1e-7)
        u = np.asarray(u)
        tt = np.arange(u.shape[1]) / fs
        spacing = 1.2 * max(float(np.ptp(ui)) for ui in u)
        for i, ui in enumerate(u):
            axs[1].plot(tt, ui + i * spacing, lw=0.5, label="mode%d" % (i + 1))
        axs[1].set_title("VMD modes (K=4)")
        axs[1].legend(fontsize=7)
    except Exception as e:  # noqa: BLE001
        axs[1].text(0.5, 0.5, "VMD failed: %s" % e, transform=axs[1].transAxes,
                    ha="center", va="center")
    axs[1].set_xlabel("t / s")

    # SSA
    xs = x[:4096]
    comps, rec = dn.ssa(xs, window_len=2048, n_components=6)
    tt = np.arange(len(rec)) / fs
    axs[2].plot(tt, xs, lw=0.4, alpha=0.45, color="gray", label="orig")
    axs[2].plot(tt, rec, lw=1.0, color="tab:red", label="recon(%d)" % comps.shape[0])
    axs[2].set_title("SSA reconstruction")
    axs[2].set_xlabel("t / s")
    axs[2].legend(fontsize=8)

    _save(fig, os.path.join(outdir, base + "_modes.png"))


def _plot_denoise(x, fs, base, outdir):
    import matplotlib.pyplot as plt
    fig, axs = plt.subplots(1, 2, figsize=(14, 6))

    xs = x[:2000]
    tt = np.arange(len(xs)) / fs
    sigs = {
        "orig": xs,
        "SVD": dn.denoise_svd(xs, keep_components=8),
        "wavelet": dn.wavelet_denoise(xs),
        "SSA": dn.ssa(xs, window_len=1000, n_components=6)[1],
        "Hampel": dn.hampel_filter(xs),
        "bandpass": dn.bandpass(xs, fs, 10e3, 100e3),
    }
    for name, s in sigs.items():
        axs[0].plot(tt, s, lw=0.6, label=name)
    axs[0].set_title("denoise comparison (time)")
    axs[0].set_xlabel("t / s")
    axs[0].legend(fontsize=7)

    for name in ["orig", "SVD", "wavelet", "SSA", "Hampel", "bandpass"]:
        s = sigs[name]
        f, p = bd.welch_psd(s, fs, nperseg=256)
        axs[1].semilogy(f, p, lw=0.7, label=name)
    axs[1].set_title("denoise comparison (PSD)")
    axs[1].set_xlabel("f / Hz")
    axs[1].legend(fontsize=7)

    _save(fig, os.path.join(outdir, base + "_denoise.png"))


def _plot_order_corr(x, fs, base, outdir):
    import matplotlib.pyplot as plt
    fig, axs = plt.subplots(2, 2, figsize=(14, 10))

    xs = x[:65536]
    orders, spec = oa.order_spectrum(xs, fs, 1200.0)
    axs[0, 0].semilogy(orders, spec, lw=0.5)
    axs[0, 0].set_title("order spectrum (rpm=1200 assumed)")
    axs[0, 0].set_xlabel("order")
    axs[0, 0].grid(True, alpha=0.3)

    ac = bd.autocorr(xs)
    lags = np.arange(len(ac)) / fs
    axs[0, 1].plot(lags[:2000], ac[:2000], lw=0.5)
    axs[0, 1].set_title("autocorrelation (first 2000 lags)")
    axs[0, 1].set_xlabel("lag / s")
    axs[0, 1].grid(True, alpha=0.3)

    cc = bd.cross_corr(xs[:32768], xs[32768:])
    lags = (np.arange(len(cc)) - (len(cc) - 1) / 2) / fs
    axs[1, 0].plot(lags, cc, lw=0.5)
    axs[1, 0].set_title("cross-correlation (two halves)")
    axs[1, 0].set_xlabel("lag / s")
    axs[1, 0].grid(True, alpha=0.3)

    f, p = bd.welch_psd(xs, fs, nperseg=4096)
    db = 10.0 * np.log10(p / p.max() + 1e-30)
    peaks = pk.find_peaks(db, height=-20.0, distance=50)
    axs[1, 1].semilogy(f, p, lw=0.5)
    axs[1, 1].plot(f[peaks], p[peaks], "o", ms=3, color="tab:red")
    axs[1, 1].set_title("Welch PSD + find_peaks")
    axs[1, 1].set_xlabel("f / Hz")
    axs[1, 1].grid(True, which="both", alpha=0.3)

    _save(fig, os.path.join(outdir, base + "_order_corr.png"))


def _plot_basic(x, fs, base, outdir):
    import matplotlib.pyplot as plt
    fig, axs = plt.subplots(2, 2, figsize=(14, 10))

    n = 256
    axs[0, 0].plot(ft.hann(n), label="hann")
    axs[0, 0].plot(ft.hamming(n), label="hamming")
    axs[0, 0].plot(ft.blackman(n), label="blackman")
    axs[0, 0].set_title("window functions")
    axs[0, 0].legend(fontsize=8)

    xs = x[:16384]
    f1, p1 = ft.power_spectrum(xs, fs)
    f2, p2 = bd.welch_psd(xs, fs, nperseg=2048)
    axs[0, 1].semilogy(f1, p1, lw=0.6, label="power_spectrum")
    axs[0, 1].semilogy(f2, p2, lw=0.6, label="welch_psd")
    axs[0, 1].set_title("power_spectrum vs welch_psd")
    axs[0, 1].set_xlabel("f / Hz")
    axs[0, 1].legend(fontsize=8)

    step = 10
    idx = np.arange(1000, 1500, step)
    xp = (idx - 1000) / fs
    fp = x[idx]
    xq = np.linspace(xp[0], xp[-1], 2000)
    y_lin = itp.linear_interp(xp, fp, xq)
    y_cub = itp.natural_cubic_spline(xp, fp, xq)
    axs[1, 0].plot(xp, fp, "o", ms=3, label="samples")
    axs[1, 0].plot(xq, y_lin, lw=0.6, label="linear")
    axs[1, 0].plot(xq, y_cub, lw=0.6, label="cubic")
    axs[1, 0].set_title("linear vs natural cubic spline")
    axs[1, 0].legend(fontsize=8)

    xs = x[:500]
    tt = np.arange(len(xs)) / fs
    y_fir = bd.fir_filter([0.2, 0.2, 0.2, 0.2, 0.2], xs)
    y_iir = bd.lfilter([1.0, -0.8], [1.0], xs)
    axs[1, 1].plot(tt, xs, lw=0.4, alpha=0.4, label="orig")
    axs[1, 1].plot(tt, y_fir, lw=0.6, label="fir_filter")
    axs[1, 1].plot(tt, y_iir, lw=0.6, label="lfilter")
    axs[1, 1].set_title("lfilter vs fir_filter")
    axs[1, 1].set_xlabel("t / s")
    axs[1, 1].legend(fontsize=8)

    _save(fig, os.path.join(outdir, base + "_basic.png"))


def plot_all(path, outdir, seg_sec=None, decimate_fs=None, max_rows=None,
             cep_max_ms=50.0):
    """生成摘要图 + 全部算法可视化图（按类别写入子目录）。

    Parameters
    ----------
    path : str
        CSV 文件路径。
    outdir : str
        输出根目录；图按类别写入其下的 01_总览~06_基础参考实现 子目录。
    seg_sec : float or None, optional
        只取前 seg_sec 秒（seg_sec > 0）；None 表示不截取（仅摘要图使用）。
    decimate_fs : float or None, optional
        目标采样率，单位 Hz，> 0（仅摘要图使用）。
    max_rows : int or None, optional
        最多读取的数据行数；None 表示读全部（仅摘要图使用）。
    cep_max_ms : float, optional
        包络倒谱图的最大 quefrency，单位 ms，cep_max_ms > 0。

    Returns
    -------
    None
    """
    os.makedirs(outdir, exist_ok=True)
    analyze(path, os.path.join(outdir, CAT_SUMMARY), seg_sec, decimate_fs,
            max_rows, cep_max_ms)

    meta = read_meta(path)
    fs = meta["fs"]
    base = os.path.splitext(os.path.basename(path))[0]
    x = load_signal(path, max_rows=1 << 18)
    x = dn.detrend_demean(x)

    _plot_timefreq(x, fs, base, os.path.join(outdir, CAT_TIMEFREQ))
    _plot_modes(x, fs, base, os.path.join(outdir, CAT_MODES))
    _plot_denoise(x, fs, base, os.path.join(outdir, CAT_DENOISE))
    _plot_order_corr(x, fs, base, os.path.join(outdir, CAT_ORDER_CORR))
    _plot_basic(x, fs, base, os.path.join(outdir, CAT_BASIC))


def main():
    os.makedirs(OUT, exist_ok=True)
    ok, bad = 0, 0
    for label, rel in FILES:
        path = os.path.join(ROOT, rel)
        print("[%s] %s ..." % (label, os.path.basename(path)))
        try:
            plot_all(path, OUT)
            ok += 1
        except Exception as e:  # noqa: BLE001
            bad += 1
            print("  FAILED: %s: %s" % (type(e).__name__, e))
    print("done: ok=%d failed=%d | output=%s" % (ok, bad, OUT))


if __name__ == "__main__":
    main()
