# -*- coding: utf-8 -*-
"""真实 CSV 数据信号处理流水线的命令行入口。

处理逻辑见 vibroacoustic.pipeline.analyze。
"""
import argparse
import os

from vibroacoustic.pipeline import analyze

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def main():
    ap = argparse.ArgumentParser(description="真实数据信号处理流水线")
    ap.add_argument("path", help="CSV 文件路径")
    ap.add_argument("--outdir", default=os.path.join(ROOT, "results"))
    ap.add_argument("--seg-sec", type=float, default=None, help="只取前 N 秒")
    ap.add_argument("--decimate-fs", type=float, default=None, help="目标采样率，高于则抽取")
    ap.add_argument("--max-rows", type=int, default=None, help="最多读取行数")
    args = ap.parse_args()
    analyze(args.path, args.outdir, args.seg_sec, args.decimate_fs, args.max_rows)


if __name__ == "__main__":
    main()
