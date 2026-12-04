# -*- coding: utf-8 -*-
"""把原始 CSV 转成干净的 time,amp 两列表（仅格式转换，不做分析）。"""
import os

import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
raw = os.path.join(ROOT, "数据", "放散7", "稳压-3KPA.csv")
outdir = os.path.join(os.environ["TEMP"], "origin_work")
os.makedirs(outdir, exist_ok=True)
out = os.path.join(outdir, "raw_3kpa_clean.csv")

df = pd.read_csv(raw, skiprows=3, header=None, usecols=[0, 1], engine="c", dtype="float64")
df.to_csv(out, index=False, header=False)
print("shape:", df.shape, "->", out)
