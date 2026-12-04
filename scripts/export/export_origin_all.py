# -*- coding: utf-8 -*-
"""把 01-06 各类图背后的数据导出成 CSV，供 Origin 复现。

用法：
    python -m scripts.export.export_origin_all 稳压-3KPA
    python -m scripts.export.export_origin_all        # 导出全部 8 个文件
"""
import csv
import os
import sys

import numpy as np

from vibroacoustic import basic_dsp as bd
from vibroacoustic import decompose as dec
from vibroacoustic import denoise as dn
from vibroacoustic import fft as ft
from vibroacoustic import interp as itp
from vibroacoustic import order_analysis as oa
from vibroacoustic import peak_detect as pk
from vibroacoustic import pipeline as pl
from vibroacoustic import spectral_enhance as se

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
BASE_OUT = os.path.join(ROOT, "results", "放散7_Origin数据", "复现数据")

FILES = {
    "稳压-3KPA": "数据/放散7/稳压-3KPA.csv",
    "放-3KPA": "数据/放散7/放-3KPA.csv",
    "底噪1": "数据/放散7/底噪/VK2026731155713.csv",
    "底噪2": "数据/放散7/底噪/VK2026731155731.csv",
    "放-2.7KPA": "数据/放散7/放-2.7KPA.csv",
    "放2-2.7KPA": "数据/放散7/放2-2.7KPA.csv",
    "放3-3KPA": "数据/放散7/放3-3KPA.csv",
    "放2-3KPA": "数据/放散7/放2-3KPA.csv",
}


def write_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8-sig") as fp:
        w = csv.writer(fp)
        w.writerow(header)
        w.writerows(rows)


def export_one(short, rel):
    p = os.path.join(ROOT, rel)
    outdir = os.path.join(BASE_OUT, short)
    os.makedirs(outdir, exist_ok=True)
    fs = pl.read_meta(p)["fs"]
    x = dn.detrend_demean(pl.load_signal(p))

    # 01 总览
    n_plot = min(len(x), 5000)
    tt = np.arange(len(x)) / fs
    write_csv(os.path.join(outdir, "01_waveform.csv"), ["t_ms", "amp"],
              [[tt[i] * 1e3, x[i]] for i in range(n_plot)])

    nperseg = min(len(x), 2 ** 14)
    f, psd = bd.welch_psd(x, fs, nperseg=nperseg)
    write_csv(os.path.join(outdir, "01_welch.csv"), ["f_hz", "psd"],
              [[f[i], psd[i]] for i in range(len(f))])

    fe, es = se.envelope_spectrum(x, fs)
    m = fe <= 50000
    write_csv(os.path.join(outdir, "01_envelope.csv"), ["f_hz", "spec"],
              [[fe[i], es[i]] for i in np.where(m)[0]])

    env = se.hilbert_envelope(x)
    env = env - env.mean()
    cep = se.real_cepstrum(env ** 2)
    start = max(1, int(1e-4 * fs))
    n_cep = min(len(cep) - start, max(1, int(0.05 * fs) - start))
    q = np.arange(start, start + n_cep) / fs
    write_csv(os.path.join(outdir, "01_cepstrum.csv"), ["q_ms", "cep"],
              [[q[i] * 1e3, cep[start + i]] for i in range(n_cep)])

    # 02 时频分解
    f2, t2, S = bd.stft(x[:16384], fs, nperseg=512, noverlap=384)
    mag = np.abs(S)
    write_csv(os.path.join(outdir, "02_stft.csv"),
              ["f_hz"] + ["t%05d" % j for j in range(len(t2))],
              [[f2[i]] + [mag[i][j] for j in range(len(t2))] for i in range(len(f2))])

    coef, _ = dec.cwt_scalogram(x[:4096], fs, max_scale=64)
    write_csv(os.path.join(outdir, "02_cwt.csv"),
              ["scale"] + ["t%05d" % j for j in range(coef.shape[1])],
              [[i + 1] + [abs(coef[i][j]) for j in range(coef.shape[1])] for i in range(coef.shape[0])])

    Tx, sf, st = dec.sst(x[:4096], fs, max_scale=64, n_freqs=64)
    write_csv(os.path.join(outdir, "02_sst.csv"),
              ["f_hz"] + ["t%05d" % j for j in range(len(st))],
              [[sf[i]] + [Tx[i][j] for j in range(Tx.shape[1])] for i in range(Tx.shape[0])])

    modes, _ = dec.ewt(x[:16384], fs, N=4)
    tt2 = np.arange(modes.shape[1]) / fs
    write_csv(os.path.join(outdir, "02_ewt.csv"),
              ["t_s"] + ["mode%d" % (i + 1) for i in range(modes.shape[0])],
              [[tt2[j]] + [modes[i][j] for i in range(modes.shape[0])] for j in range(modes.shape[1])])

    # 03 分解模态
    imfs = np.atleast_2d(dec.emd_decompose(x[:2000], select=None))[:6]
    tt3 = np.arange(imfs.shape[1]) / fs
    write_csv(os.path.join(outdir, "03_emd.csv"),
              ["t_s"] + ["imf%d" % (i + 1) for i in range(imfs.shape[0])],
              [[tt3[j]] + [imfs[i][j] for i in range(imfs.shape[0])] for j in range(imfs.shape[1])])

    from vmdpy import VMD
    u, _, _ = VMD(x[:1500], 2000, 0.0, 4, 0, 1, 1e-7)
    u = np.asarray(u)
    tt4 = np.arange(u.shape[1]) / fs
    write_csv(os.path.join(outdir, "03_vmd.csv"),
              ["t_s"] + ["mode%d" % (i + 1) for i in range(u.shape[0])],
              [[tt4[j]] + [u[i][j] for i in range(u.shape[0])] for j in range(u.shape[1])])

    xs = x[:4096]
    _, rec = dn.ssa(xs, window_len=2048, n_components=6)
    tt5 = np.arange(len(rec)) / fs
    write_csv(os.path.join(outdir, "03_ssa.csv"), ["t_s", "orig", "recon"],
              [[tt5[j], xs[j], rec[j]] for j in range(len(rec))])

    # 04 去噪对比
    xs = x[:2000]
    tt6 = np.arange(len(xs)) / fs
    names = ["orig", "SVD", "wavelet", "SSA", "Hampel", "bandpass"]
    sig = {
        "orig": xs,
        "SVD": dn.denoise_svd(xs, keep_components=8),
        "wavelet": dn.wavelet_denoise(xs),
        "SSA": dn.ssa(xs, window_len=1000, n_components=6)[1],
        "Hampel": dn.hampel_filter(xs),
        "bandpass": dn.bandpass(xs, fs, 10e3, 100e3),
    }
    write_csv(os.path.join(outdir, "04_denoise_time.csv"), ["t_s"] + names,
              [[tt6[j]] + [sig[n][j] for n in names] for j in range(len(xs))])

    psds = {}
    for n in names:
        ff, pp = bd.welch_psd(sig[n], fs, nperseg=256)
        psds[n] = pp
    write_csv(os.path.join(outdir, "04_denoise_psd.csv"), ["f_hz"] + names,
              [[ff[i]] + [psds[n][i] for n in names] for i in range(len(ff))])

    # 05 阶比相关峰值
    xs = x[:65536]
    orders, spec = oa.order_spectrum(xs, fs, 1200.0)
    write_csv(os.path.join(outdir, "05_order.csv"), ["order", "spec"],
              [[orders[i], spec[i]] for i in range(len(orders))])

    ac = bd.autocorr(xs)
    lags = np.arange(2000) / fs
    write_csv(os.path.join(outdir, "05_autocorr.csv"), ["lag_s", "ac"],
              [[lags[i], ac[i]] for i in range(2000)])

    cc = bd.cross_corr(xs[:32768], xs[32768:])
    lags = (np.arange(len(cc)) - (len(cc) - 1) / 2) / fs
    write_csv(os.path.join(outdir, "05_crosscorr.csv"), ["lag_s", "cc"],
              [[lags[i], cc[i]] for i in range(len(cc))])

    ff, pp = bd.welch_psd(xs, fs, nperseg=4096)
    db = 10 * np.log10(pp / pp.max() + 1e-30)
    peaks = set(pk.find_peaks(db, height=-20.0, distance=50).tolist())
    write_csv(os.path.join(outdir, "05_psd_peaks.csv"), ["f_hz", "psd", "is_peak"],
              [[ff[i], pp[i], 1 if i in peaks else 0] for i in range(len(ff))])

    # 06 基础参考实现
    n = 256
    hn, hm, hb = ft.hann(n), ft.hamming(n), ft.blackman(n)
    write_csv(os.path.join(outdir, "06_windows.csv"), ["n", "hann", "hamming", "blackman"],
              [[i, hn[i], hm[i], hb[i]] for i in range(n)])

    f1, p1 = ft.power_spectrum(x[:16384], fs)
    f2b, p2 = bd.welch_psd(x[:16384], fs, nperseg=2048)
    write_csv(os.path.join(outdir, "06_psd_compare.csv"), ["f1_hz", "p1"],
              [[f1[i], p1[i]] for i in range(len(f1))])
    write_csv(os.path.join(outdir, "06_psd_compare_welch.csv"), ["f2_hz", "p2"],
              [[f2b[i], p2[i]] for i in range(len(f2b))])

    step = 10
    idx = np.arange(1000, 1500, step)
    xp = (idx - 1000) / fs
    fp = x[idx]
    xq = np.linspace(xp[0], xp[-1], 2000)
    y_lin = itp.linear_interp(xp, fp, xq)
    y_cub = itp.natural_cubic_spline(xp, fp, xq)
    write_csv(os.path.join(outdir, "06_interp.csv"), ["xq", "linear", "cubic"],
              [[xq[i], y_lin[i], y_cub[i]] for i in range(len(xq))])
    write_csv(os.path.join(outdir, "06_interp_samples.csv"), ["xp", "fp"],
              [[xp[i], fp[i]] for i in range(len(xp))])

    xs = x[:500]
    tt7 = np.arange(len(xs)) / fs
    y_fir = bd.fir_filter([0.2] * 5, xs)
    y_iir = bd.lfilter([1.0, -0.8], [1.0], xs)
    write_csv(os.path.join(outdir, "06_filter.csv"), ["t_s", "orig", "fir", "iir"],
              [[tt7[i], xs[i], y_fir[i], y_iir[i]] for i in range(len(xs))])

    print("exported:", outdir)


def main():
    names = sys.argv[1:] or list(FILES.keys())
    for name in names:
        export_one(name, FILES[name])


if __name__ == "__main__":
    main()
