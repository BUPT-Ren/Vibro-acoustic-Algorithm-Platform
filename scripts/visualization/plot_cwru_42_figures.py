# -*- coding: utf-8 -*-
"""为 CWRU 4 文件生成 42 接口里所有可可视化接口的图。

每个 (文件, 接口) 一张 PNG，存到 results/CWRU_42接口验证/figures/<编号>_<类别>/。
不画图的接口：pipeline.read_meta / load_signal（读数据）、
pipeline.report_peaks / band_power_summary（打印文本）、
pipeline.analyze（已在上一级目录出图）。
"""
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.colors as mcolors
import matplotlib.pyplot as plt
import numpy as np
from scipy import signal as sg

import vibroacoustic as va
from vibroacoustic import denoise, spectral_enhance
from vibroacoustic import pipeline as pl
from scripts.verification.verify_cwru_42 import FILES, load_de

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
FIG_ROOT = os.path.join(ROOT, "results", "CWRU_42接口验证", "figures")

S14 = 1 << 14
S20 = 1 << 20


def _save(path, title, xlabel, ylabel):
    plt.title(title, fontsize=10)
    plt.xlabel(xlabel)
    plt.ylabel(ylabel)
    plt.grid(True, alpha=0.3)
    plt.tight_layout()
    plt.savefig(path, dpi=105)
    plt.close()


def _magspec(z, fs):
    z = np.asarray(z)
    return np.abs(z[: len(z) // 2]), np.fft.fftfreq(len(z), d=1.0 / fs)[: len(z) // 2]


def plot_one(name, outdir, x, fs, rpm):
    """按接口名画一张图。"""
    x14 = x[:S14]
    x4096 = x[:4096]
    x65536 = x[:65536]
    x2000 = x[:2000]
    x1500 = x[:1500]
    x1m = x[:S20]
    band_lo = max(1000.0, 0.08 * fs)
    band_hi = min(5400.0, 0.45 * fs)
    peak_h = float(3.0 * np.std(x14))
    out = os.path.join(outdir, "%s.png" % name)
    n_show = 2000

    if name in ("fft.dft", "fft.fft_recursive", "fft.fft_iterative"):
        z = {"fft.dft": va.dft(x[:1024]),
             "fft.fft_recursive": va.fft_recursive(x14),
             "fft.fft_iterative": va.fft_iterative(x14)}[name]
        m, f = _magspec(z, fs)
        plt.plot(f, 20 * np.log10(m + 1e-30), lw=0.6)
        _save(out, name, "f / Hz", "20log10|X|")
    elif name == "fft.rfft":
        z = va.rfft(x14)
        f = np.fft.rfftfreq(len(x14), d=1.0 / fs)
        plt.plot(f, 20 * np.log10(np.abs(z) + 1e-30), lw=0.6)
        _save(out, name, "f / Hz", "20log10|X|")
    elif name in ("fft.hann", "fft.hamming", "fft.blackman"):
        w = {"fft.hann": va.hann(S14), "fft.hamming": va.hamming(S14),
             "fft.blackman": va.blackman(S14)}[name]
        fig, axes = plt.subplots(2, 1, figsize=(6.4, 4.8))
        axes[0].plot(w, lw=0.8)
        axes[0].set_title("window shape")
        axes[0].set_xlabel("sample")
        axes[0].set_ylabel("weight")
        axes[0].grid(True, alpha=0.3)
        Xw = np.abs(np.fft.rfft(x14 * w))
        Xr = np.abs(np.fft.rfft(x14))
        f = np.fft.rfftfreq(len(x14), d=1.0 / fs)
        axes[1].plot(f, 20 * np.log10(Xw + 1e-30), lw=0.7,
                     label=name.split(".")[1])
        axes[1].plot(f, 20 * np.log10(Xr + 1e-30), lw=0.7, alpha=0.55,
                     label="rectangular")
        axes[1].set_title("spectrum: windowed vs rectangular")
        axes[1].set_xlabel("f / Hz")
        axes[1].set_ylabel("dB")
        axes[1].legend(fontsize=8)
        axes[1].grid(True, alpha=0.3)
        fig.tight_layout()
        fig.savefig(out, dpi=105)
        plt.close(fig)
        return out
    elif name == "fft.power_spectrum":
        f, p = va.power_spectrum(x14, fs)
        plt.plot(f, p, lw=0.6)
        _save(out, name, "f / Hz", "power")
    elif name == "basic_dsp.stft":
        f, t, S = va.stft(x, fs, nperseg=512)
        plt.pcolormesh(t, f, 20 * np.log10(np.abs(S) + 1e-30),
                       shading="auto", cmap="magma")
        plt.colorbar(label="dB")
        _save(out, name, "t / s", "f / Hz")
    elif name == "basic_dsp.autocorr":
        r = va.autocorr(x1m)
        plt.plot(r, lw=0.6)
        _save(out, name, "lag / sample", "R")
    elif name == "basic_dsp.cross_corr":
        r = va.cross_corr(x1m, x1m[::-1])
        plt.plot(r, lw=0.6)
        _save(out, name, "lag / sample", "R")
    elif name == "basic_dsp.welch_psd":
        f, p = va.welch_psd(x, fs, nperseg=16384)
        plt.plot(f, 10 * np.log10(p + 1e-30), lw=0.6)
        _save(out, name, "f / Hz", "dB")
    elif name == "basic_dsp.lfilter":
        y = va.lfilter([0.5, 0.3], [1.0, -0.2], x14)
        plt.plot(x14[:n_show], alpha=0.5, lw=0.6, label="input")
        plt.plot(y[:n_show], lw=0.7, label="output")
        plt.legend()
        _save(out, name, "sample", "amplitude")
    elif name == "basic_dsp.fir_filter":
        y = va.fir_filter([0.2, 0.5, 0.2], x14)
        plt.plot(x14[:n_show], alpha=0.5, lw=0.6, label="input")
        plt.plot(y[:n_show], lw=0.7, label="output")
        plt.legend()
        _save(out, name, "sample", "amplitude")
    elif name == "denoise.detrend_demean":
        y = va.detrend_demean(x)
        plt.plot(x[:n_show], alpha=0.5, lw=0.6, label="input")
        plt.plot(y[:n_show], lw=0.7, label="output")
        plt.legend()
        _save(out, name, "sample", "amplitude")
    elif name == "denoise.hampel_filter":
        y = va.hampel_filter(x14)
        plt.plot(x14[:n_show], alpha=0.5, lw=0.6, label="input")
        plt.plot(y[:n_show], lw=0.7, label="output")
        plt.legend()
        _save(out, name, "sample", "amplitude")
    elif name in ("denoise.bandpass", "spectral_enhance.bandpass"):
        fn = denoise.bandpass if name == "denoise.bandpass" else spectral_enhance.bandpass
        y = fn(x, fs, band_lo, band_hi)
        plt.plot(x[:n_show], alpha=0.5, lw=0.6, label="input")
        plt.plot(y[:n_show], lw=0.7, label="output")
        plt.legend()
        _save(out, name + " (%d-%d Hz)" % (band_lo, band_hi), "sample", "amplitude")
    elif name == "denoise.denoise_svd":
        y = va.denoise_svd(x, keep_components=8)
        n = min(len(x), len(y), n_show)
        plt.plot(x[:n], alpha=0.5, lw=0.6, label="input")
        plt.plot(y[:n], lw=0.7, label="recon")
        plt.legend()
        _save(out, name, "sample", "amplitude")
    elif name == "denoise.wavelet_denoise":
        y = va.wavelet_denoise(x14)
        plt.plot(x14[:n_show], alpha=0.5, lw=0.6, label="input")
        plt.plot(y[:n_show], lw=0.7, label="denoised")
        plt.legend()
        _save(out, name, "sample", "amplitude")
    elif name == "denoise.ssa":
        _, y = va.ssa(x4096, window_len=2048, n_components=6)
        n = min(len(x4096), len(y), n_show)
        plt.plot(x4096[:n], alpha=0.5, lw=0.6, label="input")
        plt.plot(y[:n], lw=0.7, label="recon")
        plt.legend()
        _save(out, name, "sample", "amplitude")
    elif name == "spectral_enhance.hilbert_envelope":
        env = va.hilbert_envelope(x)
        n = n_show
        plt.plot(x[:n], alpha=0.6, lw=0.5, label="signal")
        plt.plot(env[:n], lw=0.8, label="envelope")
        plt.legend()
        _save(out, name, "sample", "amplitude")
    elif name == "spectral_enhance.envelope_spectrum":
        f, e = va.envelope_spectrum(x, fs)
        plt.plot(f, np.abs(e), lw=0.6)
        _save(out, name, "f / Hz", "|env|")
    elif name == "spectral_enhance.real_cepstrum":
        c = va.real_cepstrum(x)
        q = np.arange(len(c)) / fs
        plt.plot(q * 1e3, c, lw=0.6)
        plt.xlim(0, 200)
        _save(out, name, "quefrency / ms", "amplitude")
    elif name == "spectral_enhance.select_band_by_envelope_kurtosis":
        b = va.select_band_by_envelope_kurtosis(x65536, fs, band_lo, band_hi)
        env = va.hilbert_envelope(b)
        n = min(len(b), n_show)
        plt.plot(b[:n], alpha=0.6, lw=0.5, label="bandpassed")
        plt.plot(env[:n], lw=0.8, label="envelope")
        plt.legend()
        _save(out, name, "sample", "amplitude")
    elif name == "spectral_enhance.fast_kurtogram":
        kg = va.fast_kurtogram(x65536, fs, n_levels=5)
        bands = kg["bands"]
        kvals = [b["kurtosis"] for b in bands]
        norm = mcolors.Normalize(vmin=min(kvals), vmax=max(kvals))
        cmap = plt.get_cmap("viridis")
        # 按带宽把候选带归到各层
        level_map = {}
        for b in bands:
            key = round(b["bandwidth"], 3)
            level_map.setdefault(key, []).append(b)
        level_keys = sorted(level_map.keys(), reverse=True)
        nlv = len(level_keys)
        for lv, key in enumerate(level_keys):
            y = nlv - 1 - lv
            for b in sorted(level_map[key], key=lambda z: z["low"]):
                color = cmap(norm(b["kurtosis"]))
                plt.plot([b["low"], b["high"]], [y, y], color=color,
                         lw=8, solid_capstyle="butt")
                if abs(b["low"] - kg["low"]) < 1e-6 and \
                        abs(b["high"] - kg["high"]) < 1e-6:
                    plt.plot([b["low"], b["high"]], [y, y], color="none",
                             markeredgecolor="red", markeredgewidth=1.6)
        plt.xscale("log")
        plt.yticks(range(nlv), ["L%d" % i for i in range(nlv)])
        plt.title("%s  (n_levels=5, best band %.0f-%.0f Hz)"
                  % (name, kg["low"], kg["high"]), fontsize=10)
        plt.xlabel("f / Hz")
        plt.ylabel("level")
        plt.grid(True, alpha=0.25, which="both")
        plt.colorbar(plt.cm.ScalarMappable(norm=norm, cmap=cmap),
                     label="envelope kurtosis")
        plt.tight_layout()
        plt.savefig(out, dpi=105)
        plt.close()
        return out
    elif name == "decompose.ewt":
        modes, bounds = va.ewt(x14, fs, N=5)
        for i, m in enumerate(modes[:6]):
            plt.plot(m[:n_show] + 1.5 * i, lw=0.6)
        _save(out, name, "sample", "modes (offset)")
    elif name == "decompose.sst":
        Tx, freqs, t = va.sst(x4096, fs, max_scale=32, n_freqs=32)
        v = 20 * np.log10(np.abs(Tx) + 1e-30)
        vmax = float(v.max())
        vmin = vmax - 60
        vm = np.ma.masked_where(v < vmin, v)
        plt.pcolormesh(t, freqs, vm, vmin=vmin, vmax=vmax,
                       shading="auto", cmap="inferno")
        plt.colorbar(label="dB")
        _save(out, name, "t / s", "f / Hz")
    elif name == "decompose.cwt_scalogram":
        coef, freqs = va.cwt_scalogram(x4096, fs, max_scale=32)
        t = np.arange(coef.shape[1]) / fs
        v = 20 * np.log10(np.abs(coef) + 1e-30)
        vmax = float(v.max())
        vmin = vmax - 60
        vm = np.ma.masked_where(v < vmin, v)
        plt.pcolormesh(t, freqs, vm, vmin=vmin, vmax=vmax,
                       shading="auto", cmap="inferno")
        plt.colorbar(label="dB")
        _save(out, name, "t / s", "f / Hz")
    elif name == "decompose.emd_decompose":
        imf = va.emd_decompose(x2000)
        imf = np.asarray(imf)
        if imf.ndim == 1:
            plt.plot(imf, lw=0.7)
        else:
            for i, m in enumerate(imf[:8]):
                plt.plot(m + 2 * i, lw=0.6)
        _save(out, name, "sample", "IMF")
    elif name == "decompose.vmd_component":
        u = va.vmd_component(x1500, fs)
        plt.plot(u, lw=0.7)
        _save(out, name, "sample", "mode")
    elif name == "order_analysis.angular_resample":
        xa, spr = va.angular_resample(x, fs, rpm)
        plt.plot(xa[:20000], lw=0.5)
        _save(out, name, "angular sample", "amplitude")
    elif name == "order_analysis.order_spectrum":
        orders, spec = va.order_spectrum(x, fs, rpm)
        plt.plot(orders, np.abs(spec), lw=0.6)
        plt.xlim(0, 20)
        _save(out, name, "order", "|spec|")
    elif name in ("interp.linear_interp", "interp.natural_cubic_spline"):
        xp = np.arange(1000) / fs
        xfp = x[2000:3000]
        xq = np.linspace(xp[0], xp[-1], 2000)
        y = (va.linear_interp if "linear" in name else va.natural_cubic_spline)(
            xp, xfp, xq)
        plt.plot(xp, xfp, "o", ms=2, label="known")
        plt.plot(xq, y, lw=0.7, label="interp")
        plt.legend()
        _save(out, name, "t / s", "amplitude")
    elif name == "peak_detect.find_peaks":
        idx = va.find_peaks(x14, height=peak_h, distance=100)
        plt.plot(x14[:n_show], lw=0.5)
        plt.plot(idx[idx < n_show], x14[idx[idx < n_show]], "r.")
        _save(out, name, "sample", "amplitude")
    elif name == "pipeline.decimate":
        y, fs2 = pl.decimate(x14, fs, fs / 2.0)
        t1 = np.arange(len(x14)) / fs
        t2 = np.arange(len(y)) / fs2
        plt.plot(t1, x14, alpha=0.5, lw=0.6, label="input")
        plt.plot(t2, y, lw=0.7, label="output")
        plt.legend()
        _save(out, name, "t / s", "amplitude")
    else:
        return None
    return out


def main():
    os.makedirs(FIG_ROOT, exist_ok=True)
    names = [
        "fft.dft", "fft.fft_recursive", "fft.fft_iterative", "fft.rfft",
        "fft.hann", "fft.hamming", "fft.blackman", "fft.power_spectrum",
        "basic_dsp.stft", "basic_dsp.autocorr", "basic_dsp.cross_corr",
        "basic_dsp.welch_psd", "basic_dsp.lfilter", "basic_dsp.fir_filter",
        "denoise.detrend_demean", "denoise.hampel_filter", "denoise.bandpass",
        "denoise.denoise_svd", "denoise.wavelet_denoise", "denoise.ssa",
        "spectral_enhance.hilbert_envelope", "spectral_enhance.bandpass",
        "spectral_enhance.envelope_spectrum", "spectral_enhance.real_cepstrum",
        "spectral_enhance.select_band_by_envelope_kurtosis",
        "spectral_enhance.fast_kurtogram",
        "decompose.ewt", "decompose.sst", "decompose.cwt_scalogram",
        "decompose.emd_decompose", "decompose.vmd_component",
        "order_analysis.angular_resample", "order_analysis.order_spectrum",
        "interp.linear_interp", "interp.natural_cubic_spline",
        "peak_detect.find_peaks", "pipeline.decimate",
    ]
    total = 0
    for no, label, ofs in FILES:
        x, fs, rpm, key = load_de(no, ofs)
        sub = os.path.join(FIG_ROOT, "%d_%s" % (no, label))
        os.makedirs(sub, exist_ok=True)
        for name in names:
            try:
                path = plot_one(name, sub, x, fs, rpm)
                if path:
                    total += 1
                    print("OK %s %s" % (no, name))
            except Exception as e:  # noqa: BLE001
                print("FAIL %s %s: %s" % (no, name, type(e).__name__))
    print("共生成 %d 张图，根目录: %s" % (total, FIG_ROOT))


if __name__ == "__main__":
    main()
