# -*- coding: utf-8 -*-
"""用 Welch 平均包络谱重画 CWRU 四文件，解决全长 FFT 图过密的问题。"""
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy import signal as sg

from vibroacoustic import denoise as dn
from vibroacoustic import spectral_enhance as se
from scripts.analysis.run_cwru_baseline import (
    FILES, GEOM, FAULT_KEYS, OUT_DIR, load_de,
)


def welch_envelope(x, fs, low, high, nperseg=8192):
    """带通 -> Hilbert 包络 -> Welch，返回平滑后的包络谱。"""
    env = se.hilbert_envelope(se.bandpass(x, fs, low, high))
    env = env - np.mean(env)
    nper = min(nperseg, len(env))
    f, p = sg.welch(env, fs=fs, window="hann", nperseg=nper,
                    noverlap=nper // 2, detrend=False)
    return f, p


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    fig, axes = plt.subplots(len(FILES), 1, figsize=(13, 12), sharex=True)
    colors = {"BPFO": "#d62728", "BPFI": "#2ca02c",
              "BSF": "#9467bd", "FTF": "#ff7f0e"}

    for ax, (file_no, label, orig_fs) in zip(axes, FILES):
        x, fs, rpm, _ = load_de(file_no, orig_fs)
        x = dn.detrend_demean(x)
        kg = se.fast_kurtogram(x, fs, n_levels=5,
                               low=1000.0, high=0.45 * fs)
        f, p = welch_envelope(x, fs, kg["low"], kg["high"])
        db = 10.0 * np.log10(p / p.max() + 1e-30)
        ax.plot(f, db, lw=1.0, color="#1f77b4")
        fr = rpm / 60.0
        for key in FAULT_KEYS[label]:
            for h in range(1, 4):
                fh = h * GEOM[key] * fr
                if fh <= 300:
                    ax.axvline(fh, color=colors[key], ls="--", lw=0.9,
                               alpha=0.75, label=key if h == 1 else None)
        ax.set_xlim(0, 300)
        ax.set_xticks(np.arange(0, 301, 50))
        ax.set_ylim(-50, 3)
        ax.set_ylabel("dB rel. max")
        ax.set_title("%d %s" % (file_no, label))
        ax.text(
            0.99, 0.96,
            "band %.0f-%.0f Hz\nzoom 0-300 Hz" % (kg["low"], kg["high"]),
            transform=ax.transAxes, ha="right", va="top",
            fontsize=11, fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.35",
                      fc="#fff2cc", ec="#b8860b", lw=1.2),
        )
        ax.legend(loc="upper right", fontsize=9)
        ax.grid(alpha=0.25)

    axes[-1].set_xlabel("Frequency (Hz)  |  display range 0-300 Hz")
    fig.tight_layout()
    out = os.path.join(OUT_DIR, "cwru_envelope_welch_zoom.png")
    fig.savefig(out, dpi=170)
    plt.close(fig)
    print(out)


if __name__ == "__main__":
    main()
