# -*- coding: utf-8 -*-
"""对完整采集时长逐窗口计算 LMD 特征，验证间歇性泄漏是否可分。

不截断文件开头：流式读取整个 CSV，每 0.5 s 窗口降采样到约 64 kHz 后计算
LMD 残差占比、PF 包络谱熵和小波包能量熵，再对全文件窗口做分位数聚合。
"""
import argparse
import json
import math
import os
import sys
import time
import warnings

warnings.simplefilter("ignore")

import numpy as np
import pandas as pd
from scipy import signal as sg


ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import vibroacoustic  # noqa: E402
from scripts.analysis.screen_leak_methods import (  # noqa: E402
    evaluate_features,
    read_meta,
    select_files,
)


WINDOW_FEATURES = [
    "lmd_residual_ratio",
    "lmd_ese_pf2",
    "lmd_ese_weighted",
    "wpt_energy_entropy",
    "wpt_high_ratio",
]


def process_file(record, window_s=0.5, target_fs=64000.0):
    fs, ncols = read_meta(record["path"])
    win_n = max(2048, int(round(fs * window_s)))
    q = max(1, int(round(fs / target_fs)))
    fs_d = fs / float(q)
    reader = pd.read_csv(
        record["path"], skiprows=3, header=None, usecols=[1],
        dtype=np.float32, chunksize=win_n,
    )
    rows = []
    row_start = 0
    for win_index, frame in enumerate(reader, 1):
        x = frame.iloc[:, 0].to_numpy(dtype=np.float64)
        n_rows = len(x)
        t_start = row_start / float(fs)
        row_start += n_rows
        x = x[np.isfinite(x)]
        if len(x) < 2048:
            continue
        x = sg.detrend(x, type="linear")
        try:
            if q > 1:
                xd = sg.decimate(x, q, ftype="fir", zero_phase=True)
            else:
                xd = x
        except Exception:
            continue
        if len(xd) < 256:
            continue
        rec = {
            "window_index": win_index,
            "t_start_s": t_start,
            "window_duration_s": n_rows / float(fs),
            "decimated_samples": len(xd),
            "lmd_residual_ratio": float("nan"),
            "lmd_ese_pf2": float("nan"),
            "lmd_ese_weighted": float("nan"),
            "wpt_energy_entropy": float("nan"),
            "wpt_high_ratio": float("nan"),
        }
        try:
            lmd = vibroacoustic.lmd_features(
                xd, fs_d, max_pfs=3, max_sift=5, tol=0.08,
                max_freq=min(2000.0, 0.45 * fs_d),
            )
            rec["lmd_residual_ratio"] = lmd.get("residual_ratio")
            rec["lmd_ese_pf2"] = lmd.get("pf2_envelope_entropy")
            rec["lmd_ese_weighted"] = lmd.get("weighted_envelope_entropy")
        except Exception:
            pass
        try:
            wpt = vibroacoustic.wavelet_packet_energy(
                xd, wavelet="db4", max_level=5
            )
            rec["wpt_energy_entropy"] = wpt.get("energy_entropy")
            rec["wpt_high_ratio"] = wpt.get("high_ratio")
        except Exception:
            pass
        rec["_t"] = t_start
        rows.append(rec)
    return rows, fs, row_start / float(fs) if fs > 0 else 0.0


def file_statistics(record, window_rows, total_duration_s):
    out = dict(record)
    out["total_duration_s"] = float(total_duration_s)
    out["n_windows"] = len(window_rows)
    for feat in WINDOW_FEATURES:
        vals = np.array(
            [r.get(feat, np.nan) for r in window_rows], dtype=np.float64
        )
        vals = vals[np.isfinite(vals)]
        prefix = feat
        if len(vals) == 0:
            for stat in ("median", "mean", "std", "min", "max",
                         "p10", "p25", "p75", "p90", "range_p90_p10"):
                out[prefix + "_" + stat] = float("nan")
            continue
        out[prefix + "_median"] = float(np.median(vals))
        out[prefix + "_mean"] = float(np.mean(vals))
        out[prefix + "_std"] = float(np.std(vals, ddof=0))
        out[prefix + "_min"] = float(np.min(vals))
        out[prefix + "_max"] = float(np.max(vals))
        out[prefix + "_p10"] = float(np.percentile(vals, 10))
        out[prefix + "_p25"] = float(np.percentile(vals, 25))
        out[prefix + "_p75"] = float(np.percentile(vals, 75))
        out[prefix + "_p90"] = float(np.percentile(vals, 90))
        out[prefix + "_range_p90_p10"] = float(
            out[prefix + "_p90"] - out[prefix + "_p10"]
        )
    # 面向间歇性泄漏的窗口对比特征（不依赖外部阈值）
    for feat in ("lmd_residual_ratio", "lmd_ese_pf2", "lmd_ese_weighted"):
        med = out.get(feat + "_median", float("nan"))
        p10 = out.get(feat + "_p10", float("nan"))
        out[feat + "_drop_median_p10"] = (
            float(med - p10) if np.isfinite(med) and np.isfinite(p10) else float("nan")
        )
    for feat in ("wpt_energy_entropy",):
        med = out.get(feat + "_median", float("nan"))
        p90 = out.get(feat + "_p90", float("nan"))
        out[feat + "_rise_p90_median"] = (
            float(p90 - med) if np.isfinite(med) and np.isfinite(p90) else float("nan")
        )
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-per-class", type=int, default=4)
    parser.add_argument("--window-s", type=float, default=0.5)
    parser.add_argument(
        "--output-dir",
        default=os.path.join(ROOT, "results", "LMD全时长复核"),
    )
    args = parser.parse_args()
    os.makedirs(args.output_dir, exist_ok=True)
    records = select_files(args.max_per_class)
    print("FILES", len(records), "WINDOW_S", args.window_s, flush=True)

    all_windows = []
    file_rows = []
    for index, rec in enumerate(records, 1):
        t0 = time.perf_counter()
        try:
            windows, fs, duration = process_file(
                rec, window_s=args.window_s
            )
        except Exception as exc:
            print("FAIL", rec["uid"], repr(exc), flush=True)
            continue
        for row in windows:
            full = dict(rec)
            full.update(row)
            full["file_key"] = rec["uid"]
            full["uid"] = rec["uid"] + "|w" + str(row["window_index"])
            all_windows.append(full)
        stat = file_statistics(rec, windows, duration)
        file_rows.append(stat)
        print(
            "PROGRESS %02d/%02d %-8s %-30s dur=%.2fs windows=%d elapsed=%.2fs" % (
                index, len(records), rec["condition"], rec["file"],
                duration, len(windows), time.perf_counter() - t0,
            ),
            flush=True,
        )

    window_df = pd.DataFrame(all_windows)
    file_df = pd.DataFrame(file_rows)
    window_csv = os.path.join(args.output_dir, "lmd_full_windows.csv")
    file_csv = os.path.join(args.output_dir, "lmd_full_file_stats.csv")
    window_df.to_csv(window_csv, index=False, encoding="utf-8-sig")
    file_df.to_csv(file_csv, index=False, encoding="utf-8-sig")

    exclude = {
        "dataset", "condition", "condition_name", "label", "label_name",
        "file", "path", "uid", "size_mb", "window_index", "t_start_s",
        "window_duration_s", "decimated_samples", "file_key", "n_windows",
        "total_duration_s", "_t",
    }
    stat_cols = [
        c for c in file_df.columns
        if c not in exclude
        and pd.api.types.is_numeric_dtype(file_df[c])
    ]
    ranking = evaluate_features(file_rows, stat_cols)
    rank_df = pd.DataFrame(ranking)
    rank_csv = os.path.join(args.output_dir, "lmd_full_feature_ranking.csv")
    rank_df.to_csv(rank_csv, index=False, encoding="utf-8-sig")

    print("\nTOP_FULL_DURATION_STATS", flush=True)
    cols = [
        "feature", "coverage", "cohen_d", "auc_overall_abs",
        "auc_within_mean", "auc_within_abs", "consistent_conditions",
        "conditions_evaluated",
    ]
    print(rank_df[cols].head(30).to_string(
        index=False, float_format=lambda x: f"{x:.3f}"
    ), flush=True)

    # 关键特征逐工况均值
    key_feats = [
        "lmd_residual_ratio_median",
        "lmd_residual_ratio_p10",
        "lmd_residual_ratio_min",
        "lmd_residual_ratio_drop_median_p10",
        "lmd_residual_ratio_range_p90_p10",
        "lmd_ese_pf2_median",
        "lmd_ese_pf2_p10",
        "lmd_ese_pf2_range_p90_p10",
        "lmd_ese_weighted_median",
        "wpt_energy_entropy_median",
        "wpt_energy_entropy_p90",
        "wpt_energy_entropy_rise_p90_median",
    ]
    print("\nPER_CONDITION_KEY_FEATURES", flush=True)
    for feat in key_feats:
        if feat not in file_df.columns:
            continue
        parts = []
        for cond, group in file_df.groupby("condition"):
            n0 = group[group.label == 0][feat].mean()
            n1 = group[group.label == 1][feat].mean()
            parts.append("%s %.4g/%.4g" % (cond, n0, n1))
        print(feat + " | " + " | ".join(parts), flush=True)

    summary = {
        "config": vars(args),
        "files": len(file_rows),
        "windows": len(all_windows),
        "duration_total_s": float(file_df["total_duration_s"].sum()),
        "top_stats": ranking[:40],
    }
    with open(os.path.join(args.output_dir, "summary.json"), "w", encoding="utf-8") as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=2, default=float)
    print("\nOUTPUT_DIR", args.output_dir, flush=True)


if __name__ == "__main__":
    main()
