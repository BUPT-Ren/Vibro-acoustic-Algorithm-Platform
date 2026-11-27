# -*- coding: utf-8 -*-
"""对比 Origin 原生 FFT 与 Python power_spectrum 在同一段 16384 点上的结果。"""
import csv
import os

import numpy as np

work = os.path.join(os.environ["TEMP"], "origin_work")

with open(os.path.join(work, "python_psd_16k.csv"), encoding="utf-8-sig") as handle:
    py_rows = list(csv.reader(handle))
fp = np.array([float(r[0]) for r in py_rows[1:]])
pp = np.array([float(r[1]) for r in py_rows[1:]])

with open(os.path.join(work, "origin_fft_16k.csv"), encoding="utf-8") as handle:
    og_rows = list(csv.reader(handle))
fo = np.array([float(r[0]) for r in og_rows[2:]])
po = np.array([float(r[7]) for r in og_rows[2:]])

count = min(len(fp), len(fo))
fp, pp, fo, po = fp[:count], pp[:count], fo[:count], po[:count]

positive = fp > 0
py_peak = int(np.argmax(pp[positive]))
og_peak = int(np.argmax(po[positive]))
print("Python 点数 %d | Origin 点数 %d" % (len(fp), len(fo)))
print("峰值频率: Python %.1f Hz | Origin %.1f Hz" % (fp[positive][py_peak], fo[positive][og_peak]))


def band_shares(freq, power):
    total = np.trapz(power, freq)
    result = []
    for low, high in [(0, 1e3), (1e3, 10e3), (10e3, 100e3), (100e3, 500e3)]:
        selected = (freq >= low) & (freq <= high)
        result.append(100.0 * np.trapz(power[selected], freq[selected]) / total if total > 0 else 0.0)
    return result


python_bands = band_shares(fp, pp)
origin_bands = band_shares(fo, po)
print("频带占比 Python: " + ", ".join("%.2f%%" % v for v in python_bands))
print("频带占比 Origin: " + ", ".join("%.2f%%" % v for v in origin_bands))

valid = (fp > 0) & (pp > 0) & (po > 0)
log_py = np.log10(pp[valid])
log_og = np.log10(po[valid])
print("对数 PSD 相关系数: %.4f" % np.corrcoef(log_py, log_og)[0, 1])
print("Origin/Python 中位比值: %.3f" % np.median(po[valid] / pp[valid]))
