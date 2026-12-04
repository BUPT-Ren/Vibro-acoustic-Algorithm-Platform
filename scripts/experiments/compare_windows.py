# -*- coding: utf-8 -*-
"""对比 Origin 公式生成的窗函数与 Python fft.hann/hamming/blackman。"""
import csv
import os

import numpy as np

from vibroacoustic import fft as ft

work = os.path.join(os.environ["TEMP"], "origin_work")
with open(os.path.join(work, "origin_windows3.csv"), encoding="utf-8-sig") as handle:
    rows = [r for r in csv.reader(handle) if len(r) >= 4 and r[0] != ""]

origin_hann = np.array([float(r[1]) for r in rows])
origin_hamming = np.array([float(r[2]) for r in rows])
origin_blackman = np.array([float(r[3]) for r in rows])

py_hann = ft.hann(256)
py_hamming = ft.hamming(256)
py_blackman = ft.blackman(256)

print("Origin 点数 %d | Python 点数 %d" % (len(origin_hann), len(py_hann)))
print("Hann     最大绝对差: %.3e" % np.max(np.abs(origin_hann - py_hann)))
print("Hamming  最大绝对差: %.3e" % np.max(np.abs(origin_hamming - py_hamming)))
print("Blackman 最大绝对差: %.3e" % np.max(np.abs(origin_blackman - py_blackman)))
