# -*- coding: utf-8 -*-
"""把放散7 的算法结果导出成 Origin 可直接导入的 CSV。

生成到 results/放散7_Origin数据/：
    PSD_叠加.csv       频率 + 8 个文件的 Welch PSD（用于 PSD 叠加图）
    频带能量对比.csv   8 个文件的 4 个频带能量占比（用于柱状图）
    特征表.csv         完整特征表（复制自 results/放散7_特征对比.csv）
"""
import csv
import os
import shutil

import numpy as np

from vibroacoustic import basic_dsp as bd
from vibroacoustic import denoise as dn
from vibroacoustic import pipeline as pl

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "results", "放散7_Origin数据")

FILES = [
    ("底噪1", "数据/放散7/底噪/VK2026731155713.csv"),
    ("底噪2", "数据/放散7/底噪/VK2026731155731.csv"),
    ("稳压", "数据/放散7/稳压-3KPA.csv"),
    ("放-2.7", "数据/放散7/放-2.7KPA.csv"),
    ("放2-2.7", "数据/放散7/放2-2.7KPA.csv"),
    ("放3-3", "数据/放散7/放3-3KPA.csv"),
    ("放2-3", "数据/放散7/放2-3KPA.csv"),
    ("放-3", "数据/放散7/放-3KPA.csv"),
]

BANDS = [(0, 1e3), (1e3, 10e3), (10e3, 100e3), (100e3, 500e3)]
BAND_NAMES = ["0-1kHz", "1-10kHz", "10-100kHz", "100-500kHz"]


def main():
    os.makedirs(OUT, exist_ok=True)

    psd = {}
    freq = None
    band_rows = []
    for short, rel in FILES:
        p = os.path.join(ROOT, rel)
        fs = pl.read_meta(p)["fs"]
        x = dn.detrend_demean(pl.load_signal(p))
        f, pxx = bd.welch_psd(x, fs, nperseg=16384)
        if freq is None:
            freq = f
        psd[short] = pxx
        total = np.trapz(pxx, f)
        fracs = [100 * np.trapz(pxx[(f >= lo) & (f <= hi)], f[(f >= lo) & (f <= hi)]) / total
                 for lo, hi in BANDS]
        band_rows.append([short] + ["%.2f" % v for v in fracs])

    with open(os.path.join(OUT, "PSD_叠加.csv"), "w", newline="", encoding="utf-8-sig") as fp:
        w = csv.writer(fp)
        w.writerow(["freq_hz"] + [s for s, _ in FILES])
        for i in range(len(freq)):
            w.writerow([freq[i]] + [psd[s][i] for s, _ in FILES])

    with open(os.path.join(OUT, "频带能量对比.csv"), "w", newline="", encoding="utf-8-sig") as fp:
        w = csv.writer(fp)
        w.writerow(["文件"] + BAND_NAMES)
        w.writerows(band_rows)

    feat = os.path.join(ROOT, "results", "放散7_特征对比.csv")
    if os.path.exists(feat):
        shutil.copy(feat, os.path.join(OUT, "特征表.csv"))

    print("已导出到:", OUT)
    for f in sorted(os.listdir(OUT)):
        print("  ", f)


if __name__ == "__main__":
    main()
