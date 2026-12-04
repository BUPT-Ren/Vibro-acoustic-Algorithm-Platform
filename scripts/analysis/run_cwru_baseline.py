# -*- coding: utf-8 -*-
"""CWRU 12k 驱动端小样本验证：97 / 105 / 118 / 130。

四个文件同属 0 HP 工况，转速约 1796 rpm，便于先验证算法链路本身。
正常数据原采样率 48 kHz，统一抽取到 12 kHz 后再与故障数据比较。
"""
import csv
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy import signal as sg
from scipy.io import loadmat
from scipy.stats import kurtosis

from vibroacoustic import basic_dsp as bd
from vibroacoustic import denoise as dn
from vibroacoustic import spectral_enhance as se
from vibroacoustic.pipeline import decimate

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DATA_DIR = os.path.join(ROOT, "数据", "CWRU", "12k_DE")
OUT_DIR = os.path.join(ROOT, "results", "CWRU验证")
FS_UNIFIED = 12000.0

# file_no, 类别, 原始采样率
FILES = [
    (97, "Normal", 48000.0),
    (105, "InnerRace", 12000.0),
    (118, "Ball", 12000.0),
    (130, "OuterRace", 12000.0),
]

# CWRU 驱动端 6205-2RS JEM SKF 轴承的特征频率系数（乘转频）
GEOM = {
    "BPFO": 3.5848,
    "BPFI": 5.4152,
    "BSF": 2.3570,
    "FTF": 0.3983,
}

# 每类故障关注的特征频率
FAULT_KEYS = {
    "Normal": ["BPFO", "BPFI", "BSF"],
    "InnerRace": ["BPFI"],
    "Ball": ["BSF", "FTF"],
    "OuterRace": ["BPFO"],
}


def load_de(file_no, orig_fs):
    """读取 DE 通道，并把采样率统一到 12 kHz。"""
    d = loadmat(os.path.join(DATA_DIR, "%d.mat" % file_no))
    de_keys = [k for k in d if k.endswith("_DE_time")]
    if len(de_keys) != 1:
        raise ValueError("%d.mat 的 DE 通道不唯一：%s" % (file_no, de_keys))
    key = de_keys[0]
    x = np.asarray(d[key], dtype=np.float64).ravel()
    rpm_key = key.replace("_DE_time", "RPM")
    rpm = float(np.asarray(d[rpm_key]).ravel()[0])
    fs = float(orig_fs)
    if fs > FS_UNIFIED:
        x, fs = decimate(x, fs, FS_UNIFIED)
    return x, fs, rpm, key


def rel_db(spec):
    """谱转成相对最大值的 dB。"""
    spec = np.asarray(spec, dtype=np.float64)
    return 10.0 * np.log10(spec / spec.max() + 1e-30)


def level_near(freqs, spec_db, f0, tol_hz=2.0):
    """目标频率 ±tol 内的最大相对电平。"""
    m = (freqs >= f0 - tol_hz) & (freqs <= f0 + tol_hz)
    if not np.any(m):
        return np.nan
    return float(np.max(spec_db[m]))


def top_peaks(freqs, spec_db, fmax=500.0, n=6, prominence_db=6.0):
    """包络谱主峰：返回 [(频率, 相对 dB), ...]。"""
    m = freqs <= fmax
    f = freqs[m]
    s = spec_db[m]
    df = f[1] - f[0] if len(f) > 1 else 1.0
    idx, _ = sg.find_peaks(
        s, prominence=prominence_db, distance=max(1, int(round(3.0 / df)))
    )
    if len(idx) == 0:
        return []
    order = idx[np.argsort(-s[idx])][:n]
    return [(float(f[i]), float(s[i])) for i in order]


def plot_overview(records):
    """四行四列：时域 / PSD / 自适应带包络谱 / 固定带包络谱。"""
    fig, axes = plt.subplots(len(records), 4, figsize=(19, 13))
    colors = {"BPFO": "#d62728", "BPFI": "#2ca02c",
              "BSF": "#9467bd", "FTF": "#ff7f0e"}
    for row, rec in enumerate(records):
        x, fs, rpm = rec["x"], rec["fs"], rec["rpm"]
        t = np.arange(len(x)) / fs
        ax = axes[row, 0]
        ax.plot(t[: int(0.2 * fs)], x[: int(0.2 * fs)], lw=0.7,
                color="#1f77b4")
        ax.set_title("%d %s  time (0.2 s)" % (rec["file_no"], rec["label"]))
        ax.set_xlabel("Time (s)")
        ax.set_ylabel("Amplitude")
        ax.grid(alpha=0.25)

        ax = axes[row, 1]
        f, p = rec["f"], rec["p"]
        ax.plot(f, rel_db(p), lw=0.8)
        ax.axvspan(rec["low"], rec["high"], color="#ffbf00", alpha=0.18,
                   label="adaptive band")
        ax.set_xlim(0, fs / 2.0)
        ax.set_ylim(-80, 3)
        ax.set_title("Welch PSD (0-%.1f kHz)" % (fs / 2.0 / 1e3))
        ax.set_xlabel("Frequency (Hz)")
        ax.set_ylabel("dB rel. max")
        ax.legend(loc="upper right", fontsize=8)
        ax.grid(alpha=0.25)

        for col, (fe_key, db_key, title) in enumerate([
            ("fe", "es_db", "Adaptive band %.0f-%.0f Hz | display 5-500 Hz" %
             (rec["low"], rec["high"])),
            ("fe2", "es2_db", "Fixed band 2000-5000 Hz | display 5-500 Hz"),
        ]):
            ax = axes[row, 2 + col]
            fe, level = rec[fe_key], rec[db_key]
            ax.plot(fe, level, lw=0.8,
                    color="#1f77b4" if col == 0 else "#2ca02c")
            for key in FAULT_KEYS[rec["label"]]:
                f_char = GEOM[key] * rpm / 60.0
                for h in range(1, 4):
                    fh = h * f_char
                    if fh <= 500:
                        ax.axvline(fh, color=colors[key], ls="--",
                                   lw=0.8, alpha=0.7,
                                   label=key if (h == 1 and col == 0) else None)
            ax.set_xlim(5, 500)
            ax.set_ylim(-45, 3)
            ax.set_title(title)
            ax.set_xlabel("Frequency (Hz)")
            ax.set_ylabel("dB rel. max")
            if col == 0:
                ax.legend(loc="lower left", fontsize=8)
            ax.grid(alpha=0.25)
    fig.tight_layout()
    path = os.path.join(OUT_DIR, "cwru_4files_overview.png")
    fig.savefig(path, dpi=160)
    plt.close(fig)
    return path


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    records = []
    rows = []

    for file_no, label, orig_fs in FILES:
        x, fs, rpm, key = load_de(file_no, orig_fs)
        xd = dn.detrend_demean(x)

        nperseg = min(len(xd), 16384)
        f, p = bd.welch_psd(xd, fs, nperseg=nperseg)
        # 扫描下限避开转频谐波区：实测 105 在 low=0.01fs 时会选到
        # 120-152 Hz，被轴频调制带偏而漏掉 BPFI。
        kg = se.fast_kurtogram(
            xd, fs, n_levels=5,
            low=1000.0,
            high=0.45 * fs,
        )
        fe, es = se.envelope_spectrum(xd, fs, low=kg["low"], high=kg["high"])
        es_db = rel_db(es)
        fe2, es2 = se.envelope_spectrum(xd, fs, low=2000.0, high=5000.0)
        es2_db = rel_db(es2)

        fr = rpm / 60.0
        levels, levels_fixed = {}, {}
        for key_name in ["BPFO", "BPFI", "BSF", "FTF"]:
            f_char = GEOM[key_name] * fr
            levels[key_name] = level_near(fe, es_db, f_char)
            levels_fixed[key_name] = level_near(fe2, es2_db, f_char)
        levels["BSF2"] = level_near(fe, es_db, 2 * GEOM["BSF"] * fr)
        levels_fixed["BSF2"] = level_near(fe2, es2_db, 2 * GEOM["BSF"] * fr)

        peaks = top_peaks(fe, es_db)
        peaks_fixed = top_peaks(fe2, es2_db)
        env_kurt = float(kurtosis(se.hilbert_envelope(
            se.bandpass(xd, fs, kg["low"], kg["high"])
        )))

        records.append({
            "file_no": file_no, "label": label, "x": xd, "fs": fs,
            "rpm": rpm, "f": f, "p": p, "fe": fe, "es": es,
            "es_db": es_db, "fe2": fe2, "es2": es2, "es2_db": es2_db,
            "low": kg["low"], "high": kg["high"],
            "kg_kurt": kg["kurtosis"], "env_kurt": env_kurt,
            "levels": levels, "levels_fixed": levels_fixed,
            "peaks": peaks, "peaks_fixed": peaks_fixed, "key": key,
        })

        print("\n[%d] %s  fs=%.0f Hz  rpm=%.0f  N=%d  %s"
              % (file_no, label, fs, rpm, len(xd), key))
        print("  谱峭度选带: %.0f - %.0f Hz (中心 %.0f Hz, 带宽 %.0f Hz), 包络峭度 %.2f"
              % (kg["low"], kg["high"], kg["center"],
                 kg["bandwidth"], env_kurt))
        print("  特征频率: BPFO %.1f Hz, BPFI %.1f Hz, BSF %.1f Hz"
              % (GEOM["BPFO"] * fr, GEOM["BPFI"] * fr, GEOM["BSF"] * fr))
        print("  自适应带: BPFO %.1f, BPFI %.1f, BSF %.1f, 2xBSF %.1f dB; 主峰 %s"
              % (levels["BPFO"], levels["BPFI"], levels["BSF"],
                 levels["BSF2"],
                 ", ".join("%.1f Hz(%.1f dB)" % pk for pk in peaks[:5])))
        print("  固定带 2000-5000 Hz: BPFO %.1f, BPFI %.1f, BSF %.1f dB; 主峰 %s"
              % (levels_fixed["BPFO"], levels_fixed["BPFI"],
                 levels_fixed["BSF"],
                 ", ".join("%.1f Hz(%.1f dB)" % pk for pk in peaks_fixed[:5])))

        rows.append([
            file_no, "%d.mat" % file_no, label, fs, rpm, fr,
            kg["low"], kg["high"], kg["center"], kg["bandwidth"],
            env_kurt, levels["BPFO"], levels["BPFI"],
            levels["BSF"], levels["BSF2"], levels["FTF"],
            levels_fixed["BPFO"], levels_fixed["BPFI"],
            levels_fixed["BSF"], levels_fixed["BSF2"],
            "; ".join("%.1f@%.1f" % pk for pk in peaks[:5]),
            "; ".join("%.1f@%.1f" % pk for pk in peaks_fixed[:5]),
        ])

    summary = os.path.join(OUT_DIR, "summary.csv")
    with open(summary, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow([
            "file_no", "filename", "class", "fs_hz", "rpm", "shaft_hz",
            "band_low_hz", "band_high_hz", "band_center_hz", "bandwidth_hz",
            "envelope_kurtosis", "BPFO_dB", "BPFI_dB", "BSF_dB", "BSF2_dB",
            "FTF_dB", "fixed_BPFO_dB", "fixed_BPFI_dB", "fixed_BSF_dB",
            "fixed_BSF2_dB", "top_envelope_peaks", "fixed_top_peaks",
        ])
        w.writerows(rows)

    png = plot_overview(records)
    print("\n汇总: %s" % summary)
    print("总览图: %s" % png)


if __name__ == "__main__":
    main()
