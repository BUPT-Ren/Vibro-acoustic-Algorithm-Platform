# -*- coding: utf-8 -*-
"""放散7 正常 vs 泄漏 对比图。"""
import csv
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

from vibroacoustic import basic_dsp as bd
from vibroacoustic import denoise as dn

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def read_meta(path):
    with open(path, "r", newline="", encoding="utf-8") as f:
        r = csv.reader(f)
        return float(next(r)[1])


def load(path):
    df = pd.read_csv(path, skiprows=3, header=None, usecols=[1],
                     engine="c", dtype=np.float32)
    return df.iloc[:, 0].to_numpy(dtype=np.float32).ravel()


def psd_db(path, nperseg=2 ** 14):
    fs = read_meta(path)
    x = dn.detrend_demean(load(path))
    f, p = bd.welch_psd(x, fs, nperseg=min(len(x), nperseg))
    db = 10 * np.log10(p / p.max() + 1e-30)
    return fs, f, db


def main():
    csv_path = os.path.join(ROOT, "results", "放散7_特征对比.csv")
    rows = list(csv.DictReader(open(csv_path, encoding="utf-8-sig")))
    short = {
        "VK2026731155713.csv": "底噪1", "VK2026731155731.csv": "底噪2",
        "稳压-3KPA.csv": "稳压", "放-2.7KPA.csv": "放-2.7", "放2-2.7KPA.csv": "放2-2.7",
        "放3-3KPA.csv": "放3-3", "放2-3KPA.csv": "放2-3", "放-3KPA.csv": "放-3",
    }
    labels = [short.get(r["file"], r["file"]) for r in rows]
    vals = [float(r["e_10_100k_pct"]) for r in rows]
    colors = ["tab:green" if r["label"].startswith("正常") else "tab:red" for r in rows]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(16, 6))

    bars = ax1.bar(labels, vals, color=colors)
    ax1.set_ylabel("10-100 kHz 能量占比 (%)")
    ax1.set_title("放散7：高频能量占比（绿=无泄漏，红=泄漏）")
    ax1.tick_params(axis="x", rotation=45)
    for b, v in zip(bars, vals):
        ax1.text(b.get_x() + b.get_width() / 2, v + 0.15, "%.1f" % v,
                 ha="center", va="bottom", fontsize=8)

    overlays = [
        ("稳压-3KPA(无泄漏)", "数据/放散7/稳压-3KPA.csv", "tab:green"),
        ("放-3KPA(泄漏)", "数据/放散7/放-3KPA.csv", "tab:red"),
        ("放2-3KPA(可疑)", "数据/放散7/放2-3KPA.csv", "tab:orange"),
    ]
    for name, rel, color in overlays:
        fs, f, db = psd_db(os.path.join(ROOT, rel.replace("/", os.sep)))
        m = f <= 200e3
        ax2.semilogx(f[m], db[m], label=name, color=color, lw=0.9)
    ax2.set_xlabel("频率 (Hz)")
    ax2.set_ylabel("归一化 PSD (dB)")
    ax2.set_title("功率谱对比（0-200 kHz）")
    ax2.legend(loc="upper right", fontsize=8)
    ax2.grid(True, which="both", alpha=0.25)

    fig.tight_layout()
    out = os.path.join(ROOT, "results", "放散7_正常vs泄漏.png")
    fig.savefig(out, dpi=120)
    print("已保存:", out)


if __name__ == "__main__":
    main()
