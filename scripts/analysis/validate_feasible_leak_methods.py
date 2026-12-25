# -*- coding: utf-8 -*-
"""重点复核高可行性泄漏检测方法的时间稳定性和跨工况泛化。

在 8 个已标注工况上，每个工况每类取 4 个文件，切成两个不重叠 0.5 s 窗口。
只保留第一轮表现较好的方法族：WPT、LMD、HHT、PSD 基线距离、相干加权 GCC。
"""
import argparse
import json
import math
import os
import sys
import warnings
from collections import defaultdict

warnings.simplefilter("ignore")

import numpy as np
import pandas as pd
from scipy import signal as sg
from scipy import stats


ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from scripts.analysis.screen_leak_methods import (  # noqa: E402
    CONDITIONS,
    add_condition_baseline_features,
    coherence_tdoa_features,
    evaluate_classifiers,
    evaluate_features,
    hht_features,
    lmd_decompose,
    psd_features,
    read_meta,
    safe_auc,
    select_files,
    wpt_features,
)


RAW_FEATURES = [
    "log_rms", "kurtosis", "crest_factor",
    "spectral_centroid", "spectral_spread", "spectral_entropy", "spectral_flatness",
    "wpt_energy_entropy", "wpt_high_ratio",
    "lmd_residual_ratio", "lmd_ese_pf2", "lmd_ese_weighted",
    "hht_marginal_entropy", "hht_peak_freq_khz",
    "coh_gcc_peak_to_rms", "gcc_phat_peak_to_rms",
    "coh_gcc_abs_delay_us", "gcc_phat_abs_delay_us",
    "msc_mean_all", "msc_mean_0_1k", "msc_high_ratio",
    "phase_delay_se_us",
]
ALL_FEATURES = RAW_FEATURES + [
    "psd_isd_to_cond_noise", "log_psd_l2_to_cond_noise",
    "band_fp_distance_to_cond_noise",
]
META_COLS = {
    "dataset", "condition", "condition_name", "label", "label_name",
    "file", "path", "uid", "size_mb", "window_index", "n_windows",
    "window_s", "extract_s", "fs", "channels", "n_processed",
}


def load_windows(path, window_s, n_windows=2):
    """一次读取前 n_windows*window_s 秒，切成不重叠等长窗口。"""
    fs, ncols = read_meta(path)
    win_n = int(round(fs * window_s))
    total_n = win_n * n_windows
    usecols = [1, 2] if ncols >= 3 else [1]
    df = pd.read_csv(
        path, skiprows=3, header=None, usecols=usecols,
        nrows=total_n, dtype=np.float32,
    )
    x_all = df.iloc[:, 0].to_numpy(dtype=np.float64)
    y_all = df.iloc[:, 1].to_numpy(dtype=np.float64) if df.shape[1] >= 2 else None
    windows = []
    for i in range(n_windows):
        a = i * win_n
        b = a + win_n
        if b > len(x_all):
            break
        x = sg.detrend(x_all[a:b], type="linear")
        y = sg.detrend(y_all[a:b], type="linear") if y_all is not None else None
        windows.append((i + 1, x, y))
    return fs, ncols, windows


def lowrate_features(x, fs):
    """WPT/LMD/HHT 低采样率分支，每个 0.5 s 窗口独立计算。"""
    dec_q = max(1, int(round(fs / 64000.0)))
    xd = sg.decimate(x, dec_q, ftype="fir", zero_phase=True)
    fs_d = fs / float(dec_q)
    xd = sg.detrend(np.asarray(xd, dtype=np.float64), type="linear")
    out = {}
    if len(xd) < 1024:
        return {
            "lmd_residual_ratio": float("nan"),
            "lmd_ese_pf2": float("nan"),
            "lmd_ese_weighted": float("nan"),
            "hht_marginal_entropy": float("nan"),
            "hht_peak_freq_khz": float("nan"),
            "wpt_energy_entropy": float("nan"),
            "wpt_high_ratio": float("nan"),
        }
    pfs, residual = lmd_decompose(xd)
    out["lmd_residual_ratio"] = float(np.var(residual) / max(np.var(xd), 1e-30))
    if pfs:
        from scripts.analysis.screen_leak_methods import envelope_spectrum_entropy
        ents, energies = [], []
        for pf in pfs[:3]:
            ent, _, _ = envelope_spectrum_entropy(pf, fs_d, max_freq=2000.0)
            ents.append(ent)
            energies.append(float(np.var(pf)))
        out["lmd_ese_pf2"] = ents[1] if len(ents) > 1 else float("nan")
        good = [(e, en) for e, en in zip(ents, energies) if np.isfinite(e) and en > 0]
        out["lmd_ese_weighted"] = (
            float(sum(e * en for e, en in good) / sum(en for _, en in good))
            if good else float("nan")
        )
    else:
        out["lmd_ese_pf2"] = float("nan")
        out["lmd_ese_weighted"] = float("nan")
    hht_ent, hht_peak, _ = hht_features(xd, fs_d)
    out["hht_marginal_entropy"] = hht_ent
    out["hht_peak_freq_khz"] = hht_peak / 1000.0 if np.isfinite(hht_peak) else float("nan")
    wpt_ent, wpt_high = wpt_features(xd)
    out["wpt_energy_entropy"] = wpt_ent
    out["wpt_high_ratio"] = wpt_high
    return out


def extract_window(x, y, fs):
    out = {}
    rms = float(np.sqrt(np.mean(x ** 2)))
    out["log_rms"] = float(math.log10(max(rms, 1e-30)))
    out["kurtosis"] = float(stats.kurtosis(x, fisher=False))
    out["crest_factor"] = float(np.max(np.abs(x)) / max(rms, 1e-30))
    psd_out, log_band_vec, psd_grid = psd_features(x, fs)
    out.update(psd_out)
    low = lowrate_features(x, fs)
    out.update(low)
    if y is not None:
        coh = coherence_tdoa_features(x, y, fs)
        for key in (
            "coh_gcc_peak_to_rms", "gcc_phat_peak_to_rms",
            "coh_gcc_abs_delay_us", "gcc_phat_abs_delay_us",
            "msc_mean_all", "msc_mean_0_1k", "msc_high_ratio",
            "phase_delay_se_us",
        ):
            out[key] = coh.get(key, float("nan"))
    else:
        for key in (
            "coh_gcc_peak_to_rms", "gcc_phat_peak_to_rms",
            "coh_gcc_abs_delay_us", "gcc_phat_abs_delay_us",
            "msc_mean_all", "msc_mean_0_1k", "msc_high_ratio",
            "phase_delay_se_us",
        ):
            out[key] = float("nan")
    for key in RAW_FEATURES:
        out.setdefault(key, float("nan"))
    return out, log_band_vec, psd_grid


def add_baseline_per_window(window_rows, psd_map, band_map):
    """每个时间窗分别用同工况底噪文件做 PSD 指纹基线；底噪文件留一文件。"""
    by_key = defaultdict(list)
    for i, row in enumerate(window_rows):
        by_key[(row["condition"], row["window_index"])].append(i)
    for (cond, win), indices in by_key.items():
        noise_idx = [i for i in indices if window_rows[i]["label"] == 0]
        if not noise_idx:
            for i in indices:
                window_rows[i]["psd_isd_to_cond_noise"] = float("nan")
                window_rows[i]["log_psd_l2_to_cond_noise"] = float("nan")
                window_rows[i]["band_fp_distance_to_cond_noise"] = float("nan")
            continue
        for i in indices:
            if window_rows[i]["label"] == 0:
                others = [j for j in noise_idx if window_rows[j]["uid"] != window_rows[i]["uid"]]
            else:
                others = noise_idx
            if not others:
                others = noise_idx
            q = np.median(np.vstack([psd_map[window_rows[j]["uid"]] for j in others]), axis=0)
            p = psd_map[window_rows[i]["uid"]]
            eps = 1e-12
            pc, qc = np.maximum(p, eps), np.maximum(q, eps)
            ratio = pc / qc
            isd = 0.5 * np.mean(
                ratio - np.log(ratio) - 1.0
                + 1.0 / ratio - np.log(1.0 / ratio) - 1.0
            )
            l2 = float(np.sqrt(np.mean((np.log10(pc) - np.log10(qc)) ** 2)))
            b = band_map[window_rows[i]["uid"]]
            bq = np.median(np.vstack([band_map[window_rows[j]["uid"]] for j in others]), axis=0)
            bdist = float(np.sqrt(np.mean((b - bq) ** 2)))
            window_rows[i]["psd_isd_to_cond_noise"] = float(isd)
            window_rows[i]["log_psd_l2_to_cond_noise"] = l2
            window_rows[i]["band_fp_distance_to_cond_noise"] = bdist
    return window_rows


def aggregate_files(window_rows):
    by_file = defaultdict(list)
    for row in window_rows:
        by_file[row["file_key"]].append(row)
    file_rows = []
    for file_key, group in by_file.items():
        base = dict(group[0])
        base.pop("window_index", None)
        base["n_windows"] = len(group)
        for feat in ALL_FEATURES:
            vals = [r.get(feat, np.nan) for r in group]
            vals = [v for v in vals if np.isfinite(v)]
            base[feat] = float(np.median(vals)) if vals else float("nan")
        file_rows.append(base)
    return file_rows


def window_stability(window_df, feature):
    """返回同一文件两个窗口的相关性、相对差和逐窗同工况 AUC。"""
    pivot = window_df.pivot_table(
        index="file_key", columns="window_index", values=feature, aggfunc="first"
    )
    if 1 not in pivot.columns or 2 not in pivot.columns:
        return float("nan"), float("nan"), float("nan"), float("nan")
    a = pivot[1].to_numpy(dtype=np.float64)
    b = pivot[2].to_numpy(dtype=np.float64)
    m = np.isfinite(a) & np.isfinite(b)
    if np.sum(m) < 3:
        return float("nan"), float("nan"), float("nan"), float("nan")
    aa, bb = a[m], b[m]
    if np.std(aa) < 1e-30 or np.std(bb) < 1e-30:
        pearson = float("nan")
    else:
        pearson = float(np.corrcoef(aa, bb)[0, 1])
    rel = float(np.median(np.abs(aa - bb) / (0.5 * (np.abs(aa) + np.abs(bb)) + 1e-12)))
    aucs = []
    for win in (1, 2):
        sub = window_df[window_df.window_index == win]
        vals = []
        for cond, g in sub.groupby("condition"):
            a_cond = safe_auc(g["label"].to_numpy(), g[feature].to_numpy())
            if np.isfinite(a_cond):
                vals.append(a_cond)
        aucs.append(max(np.mean(vals), 1 - np.mean(vals)) if vals else float("nan"))
    return pearson, rel, aucs[0], aucs[1]


def classifier_time_split(window_rows, groups):
    """同一文件 window1 训练、window2 测试，检查时间重复性。"""
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import balanced_accuracy_score, roc_auc_score
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    w1 = {r["file_key"]: r for r in window_rows if r["window_index"] == 1}
    w2 = {r["file_key"]: r for r in window_rows if r["window_index"] == 2}
    keys = sorted(set(w1) & set(w2))
    keys = [k for k in keys if w1[k]["dataset"] == "bengbu"]
    if len(keys) < 4:
        return {
            name: {
                "n_files": len(keys),
                "window1_to_window2_balanced_accuracy": float("nan"),
                "window1_to_window2_auc": float("nan"),
            }
            for name in groups
        }
    results = {}
    for name, cols in groups.items():
        X1 = np.array([[w1[k].get(c, np.nan) for c in cols] for k in keys], dtype=np.float64)
        X2 = np.array([[w2[k].get(c, np.nan) for c in cols] for k in keys], dtype=np.float64)
        y = np.array([w1[k]["label"] for k in keys], dtype=int)
        pipe = make_pipeline(
            SimpleImputer(strategy="median"), StandardScaler(),
            LogisticRegression(
                solver="liblinear", C=0.5, class_weight="balanced",
                max_iter=2000, random_state=0,
            ),
        )
        pipe.fit(X1, y)
        pred = pipe.predict(X2)
        score = pipe.predict_proba(X2)[:, 1]
        results[name] = {
            "n_files": len(keys),
            "window1_to_window2_balanced_accuracy": float(balanced_accuracy_score(y, pred)),
            "window1_to_window2_auc": float(roc_auc_score(y, score)),
        }
    return results


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-per-class", type=int, default=4)
    parser.add_argument("--window-s", type=float, default=0.5)
    parser.add_argument("--n-windows", type=int, default=2)
    parser.add_argument(
        "--output-dir",
        default=os.path.join(ROOT, "results", "离线算法筛选_复核"),
    )
    args = parser.parse_args()
    os.makedirs(args.output_dir, exist_ok=True)

    records = select_files(args.max_per_class)
    print("DATA_FILES", len(records), flush=True)
    window_rows, psd_map, band_map = [], {}, {}
    total_units = len(records) * args.n_windows
    done = 0
    for rec in records:
        try:
            fs, ncols, windows = load_windows(
                rec["path"], args.window_s, args.n_windows
            )
        except Exception as exc:
            print("LOAD_FAIL", rec["uid"], repr(exc), flush=True)
            continue
        for win_idx, x, y in windows:
            done += 1
            try:
                feats, log_band_vec, psd_grid = extract_window(x, y, fs)
            except Exception as exc:
                print("FEATURE_FAIL", rec["uid"], win_idx, repr(exc), flush=True)
                continue
            row = dict(rec)
            row["file_key"] = rec["uid"]
            row["uid"] = rec["uid"] + "|w" + str(win_idx)
            row["window_index"] = win_idx
            row["window_s"] = args.window_s
            row["fs"] = fs
            row["channels"] = ncols - 1
            row.update(feats)
            window_rows.append(row)
            psd_map[row["uid"]] = psd_grid
            band_map[row["uid"]] = log_band_vec
        print(
            "PROGRESS files=%d/%d windows=%d" % (
                records.index(rec) + 1, len(records), done
            ),
            flush=True,
        )

    add_baseline_per_window(window_rows, psd_map, band_map)
    file_rows = aggregate_files(window_rows)

    window_df = pd.DataFrame(window_rows)
    file_df = pd.DataFrame(file_rows)
    window_df.to_csv(
        os.path.join(args.output_dir, "per_window_features.csv"),
        index=False, encoding="utf-8-sig",
    )
    file_df.to_csv(
        os.path.join(args.output_dir, "per_file_aggregated_features.csv"),
        index=False, encoding="utf-8-sig",
    )

    ranking = evaluate_features(file_rows, ALL_FEATURES)
    rank_df = pd.DataFrame(ranking)
    stability_rows = []
    for feat in ALL_FEATURES:
        pearson, rel, auc_w1, auc_w2 = window_stability(window_df, feat)
        stability_rows.append({
            "feature": feat,
            "pearson_w1_w2": pearson,
            "median_rel_diff_w1_w2": rel,
            "auc_within_w1_abs": auc_w1,
            "auc_within_w2_abs": auc_w2,
        })
    stab_df = pd.DataFrame(stability_rows)
    rank_df = rank_df.merge(stab_df, on="feature", how="left")
    rank_df.to_csv(
        os.path.join(args.output_dir, "feature_ranking_validation.csv"),
        index=False, encoding="utf-8-sig",
    )

    groups = {
        "baseline": [
            "log_rms", "kurtosis", "crest_factor", "spectral_centroid",
            "spectral_spread", "spectral_entropy", "spectral_flatness",
        ],
        "wpt": ["wpt_energy_entropy", "wpt_high_ratio"],
        "hht": ["hht_marginal_entropy", "hht_peak_freq_khz"],
        "wpt_hht": [
            "wpt_energy_entropy", "wpt_high_ratio",
            "hht_marginal_entropy", "hht_peak_freq_khz",
        ],
        "lmd": [
            "lmd_residual_ratio", "lmd_ese_pf2", "lmd_ese_weighted",
        ],
        "gcc_peak": ["coh_gcc_peak_to_rms", "gcc_phat_peak_to_rms"],
        "compact_fixed": [
            "wpt_energy_entropy", "lmd_residual_ratio",
            "hht_peak_freq_khz", "coh_gcc_peak_to_rms",
        ],
        "all_high_feasible_raw": [
            "log_rms", "kurtosis", "crest_factor", "spectral_centroid",
            "spectral_spread", "spectral_entropy", "spectral_flatness",
            "wpt_energy_entropy", "wpt_high_ratio", "lmd_residual_ratio",
            "lmd_ese_pf2", "lmd_ese_weighted", "hht_marginal_entropy",
            "hht_peak_freq_khz", "coh_gcc_peak_to_rms", "gcc_phat_peak_to_rms",
            "coh_gcc_abs_delay_us", "gcc_phat_abs_delay_us",
        ],
    }
    classifiers = evaluate_classifiers(file_rows, groups)
    time_split = classifier_time_split(window_rows, groups)
    for key in list(classifiers.keys()):
        group_name = key.split("|")[0]
        if group_name in time_split:
            classifiers[key].update(time_split[group_name])
    cdf = pd.DataFrame([
        {"group": k.split("|")[0], "model": k.split("|")[1], **v}
        for k, v in sorted(classifiers.items())
    ])
    cdf.to_csv(
        os.path.join(args.output_dir, "classifier_validation.csv"),
        index=False, encoding="utf-8-sig",
    )

    # 控制台摘要
    cols = [
        "feature", "cohen_d", "auc_overall_abs", "auc_within_abs",
        "consistent_conditions", "auc_within_w1_abs", "auc_within_w2_abs",
        "pearson_w1_w2", "median_rel_diff_w1_w2",
    ]
    show = [c for c in cols if c in rank_df.columns]
    print("\nFEATURE_VALIDATION", flush=True)
    print(rank_df[show].head(25).to_string(index=False, float_format=lambda x: f"{x:.3f}"), flush=True)
    show_c = [
        "group", "model", "n_features", "loco_balanced_accuracy", "loco_auc",
        "lofo_balanced_accuracy", "window1_to_window2_balanced_accuracy",
        "window1_to_window2_auc", "cross_dataset_balanced_accuracy",
        "cross_dataset_auc",
    ]
    print("\nCLASSIFIER_VALIDATION", flush=True)
    print(cdf[show_c].to_string(index=False, float_format=lambda x: f"{x:.3f}"), flush=True)

    summary = {
        "config": vars(args),
        "n_files": len(file_rows),
        "n_windows": len(window_rows),
        "feature_ranking": rank_df.to_dict(orient="records"),
        "classifiers": classifiers,
    }
    with open(os.path.join(args.output_dir, "summary.json"), "w", encoding="utf-8") as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=2, default=float)
    print("\nOUTPUT_DIR", args.output_dir, flush=True)


if __name__ == "__main__":
    main()
