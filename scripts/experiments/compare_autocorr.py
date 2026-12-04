# -*- coding: utf-8 -*-
"""对比 Origin 原生 corr1 与 Python autocorr 在同一段 16384 点上的结果。"""
import csv
import os

import numpy as np

from vibroacoustic import basic_dsp as bd

work = os.path.join(os.environ["TEMP"], "origin_work")

x = np.loadtxt(os.path.join(work, "origin_raw_16k.csv"), delimiter=",", usecols=1)
x = x - x.mean()
py_ac = bd.autocorr(x)
py_ac = py_ac / py_ac[0]

with open(os.path.join(work, "origin_autocorr_16k.csv"), encoding="utf-8") as handle:
    rows = list(csv.reader(handle))[1:]
og_corr = np.array([float(r[4]) for r in rows if r[4] != ""])

center = len(og_corr) // 2
og_positive = og_corr[center:]

count = min(len(py_ac), len(og_positive))
py_part = py_ac[:count]
og_part = og_positive[:count]

print("Origin 点数 %d | Python 点数 %d" % (len(og_corr), len(py_ac)))
print("Origin 峰值 %.6f (lag=0) | Python 峰值 %.6f" % (og_corr.max(), py_ac.max()))

mask = np.abs(py_part) > 1e-3
print("参与对比点数: %d" % int(mask.sum()))
print("自相关相关系数: %.6f" % np.corrcoef(py_part[mask], og_part[mask])[0, 1])

k = 10
diffs = np.abs(py_part[:k] - og_part[:k])
print("前 %d 个 lag 最大绝对差: %.6f" % (k, diffs.max()))
