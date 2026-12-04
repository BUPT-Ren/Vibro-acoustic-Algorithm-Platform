# -*- coding: utf-8 -*-
"""导出原始信号前 4096 点（time, amp），仅切片，不做分析。"""
import os

import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
raw = os.path.join(ROOT, "数据", "放散7", "稳压-3KPA.csv")
outdir = os.path.join(os.environ["TEMP"], "origin_work")
os.makedirs(outdir, exist_ok=True)
out = os.path.join(outdir, "raw_3kpa_4096.csv")

df = pd.read_csv(raw, skiprows=3, header=None, usecols=[0, 1], nrows=4096, engine="c", dtype="float64")
df.to_csv(out, index=False, header=False)
print("shape:", df.shape, "->", out)
