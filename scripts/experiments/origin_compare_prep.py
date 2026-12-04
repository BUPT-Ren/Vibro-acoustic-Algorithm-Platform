# -*- coding: utf-8 -*-
"""准备 Origin/Python PSD 对比数据：同一段 16384 点原始信号。

1) 导出原始前 16384 点到 origin_raw_16k.csv（供 Origin 导入）
2) 用 Python power_spectrum 在同样 16384 点上计算 PSD，保存 python_psd_16k.csv
"""
import csv
import os

import numpy as np
import pandas as pd

from vibroacoustic import fft as ft
from vibroacoustic import pipeline as pl

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
raw = os.path.join(ROOT, "数据", "放散7", "稳压-3KPA.csv")
outdir = os.path.join(os.environ["TEMP"], "origin_work")
os.makedirs(outdir, exist_ok=True)

n = 16384
df = pd.read_csv(raw, skiprows=3, header=None, usecols=[0, 1], nrows=n, engine="c", dtype="float64")
df.to_csv(os.path.join(outdir, "origin_raw_16k.csv"), index=False, header=False)

fs = pl.read_meta(raw)["fs"]
x = df.iloc[:, 1].to_numpy(dtype=np.float64)
x = x - x.mean()
f, p = ft.power_spectrum(x, fs, window="hann")

with open(os.path.join(outdir, "python_psd_16k.csv"), "w", newline="", encoding="utf-8-sig") as fp:
    w = csv.writer(fp)
    w.writerow(["f_hz", "psd"])
    for i in range(len(f)):
        w.writerow([f[i], p[i]])

print("slice:", df.shape, "| python psd:", len(f), "points")
