# -*- coding: utf-8 -*-
"""
对放散7中明确标注的 8 个文件做“无泄漏(正常) vs 泄漏(放散)”特征对比。
输出：控制台表格 + results/放散7_特征对比.csv。
"""
import csv
import os

import numpy as np
import pandas as pd
from scipy.stats import kurtosis

from vibroacoustic import basic_dsp as bd
from vibroacoustic import denoise as dn
from vibroacoustic import spectral_enhance as se

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


FILES = [
    ("正常-底噪", "数据/old_files/放散7/底噪/VK2026731155713.csv"),
    ("正常-底噪", "数据/old_files/放散7/底噪/VK2026731155731.csv"),
    ("正常-稳压", "数据/old_files/放散7/稳压-3KPA.csv"),
    ("泄漏-放散", "数据/old_files/放散7/放-2.7KPA.csv"),
    ("泄漏-放散", "数据/old_files/放散7/放2-2.7KPA.csv"),
    ("泄漏-放散", "数据/old_files/放散7/放3-3KPA.csv"),
    ("泄漏-放散", "数据/old_files/放散7/放2-3KPA.csv"),
    ("泄漏-放散", "数据/old_files/放散7/放-3KPA.csv"),
]


def read_meta(path):
    with open(path, "r", newline="", encoding="utf-8") as f:
        r = csv.reader(f)
        line1 = next(r)
    return float(line1[1])


def load_signal(path):
    df = pd.read_csv(path, skiprows=3, header=None, usecols=[1],
                     engine="c", dtype=np.float32)
    return df.iloc[:, 0].to_numpy(dtype=np.float32).ravel()


def band_ratio(f, p, lo, hi):
    m = (f >= lo) & (f <= hi)
    return float(np.trapz(p[m], f[m]))


def features(label, path):
    fs = read_meta(path)
    x = load_signal(path)
    xd = dn.detrend_demean(x)
    n = len(xd)

    rms = float(np.sqrt(np.mean(xd ** 2)))
    peak = float(np.max(np.abs(xd)))
    crest = peak / rms if rms > 0 else 0.0
    kurt = float(kurtosis(xd, fisher=True))

    nperseg = min(len(xd), 2 ** 14)
    f, p = bd.welch_psd(xd, fs, nperseg=nperseg)
    total = np.trapz(p, f)
    e0 = 100 * band_ratio(f, p, 0, 1e3) / total
    e1 = 100 * band_ratio(f, p, 1e3, 10e3) / total
    e2 = 100 * band_ratio(f, p, 10e3, 100e3) / total
    e3 = 100 * band_ratio(f, p, 100e3, 500e3) / total
    centroid = float(np.trapz(f * p, f) / total)

    fe, es = se.envelope_spectrum(xd, fs)
    m = (fe >= 5.0) & (fe <= 50000.0)
    env_peak = float(fe[m][np.argmax(es[m])])
    env_crest = float(np.max(es[m]) / np.median(es[m])) if np.any(m) else 0.0

    return {
        "label": label, "file": os.path.basename(path), "dur_s": round(n / fs, 3),
        "rms": rms, "peak": peak, "crest": round(crest, 3),
        "kurtosis": round(kurt, 3),
        "e_0_1k_pct": round(e0, 2), "e_1_10k_pct": round(e1, 2),
        "e_10_100k_pct": round(e2, 2), "e_100_500k_pct": round(e3, 2),
        "centroid_hz": round(centroid, 1),
        "env_top_hz": round(env_peak, 1), "env_crest": round(env_crest, 2),
    }


def main():
    rows = []
    for label, path in FILES:
        full = os.path.join(ROOT, path.replace("/", os.sep))
        print("处理:", label, "->", os.path.basename(path))
        rows.append(features(label, full))

    keys = ["label", "file", "dur_s", "rms", "peak", "crest", "kurtosis",
            "e_0_1k_pct", "e_1_10k_pct", "e_10_100k_pct", "e_100_500k_pct",
            "centroid_hz", "env_top_hz", "env_crest"]
    print("\n" + "=" * 110)
    hdr = ("{:<10}{:<22}{:>7}{:>11}{:>11}{:>7}{:>8}{:>10}{:>10}{:>12}{:>13}{:>12}{:>10}{:>9}"
           .format("label", "file", "dur_s", "rms", "peak", "crest", "kurt",
                   "0-1k%", "1-10k%", "10-100k%", "100-500k%", "centroid", "env_top", "env_crst"))
    print(hdr)
    print("-" * 110)
    for r in rows:
        print("{:<10}{:<22}{:>7}{:>11.2e}{:>11.2e}{:>7}{:>8}{:>10}{:>10}{:>12}{:>13}{:>12}{:>10}{:>9}"
              .format(r["label"], r["file"], r["dur_s"], r["rms"], r["peak"],
                      r["crest"], r["kurtosis"], r["e_0_1k_pct"], r["e_1_10k_pct"],
                      r["e_10_100k_pct"], r["e_100_500k_pct"], r["centroid_hz"],
                      r["env_top_hz"], r["env_crest"]))

    out = os.path.join(ROOT, "results", "放散7_特征对比.csv")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        for r in rows:
            w.writerow(r)
    print("\n已写入:", out)


if __name__ == "__main__":
    main()
