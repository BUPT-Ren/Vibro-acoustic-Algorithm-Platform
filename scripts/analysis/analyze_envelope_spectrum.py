# -*- coding: utf-8 -*-
"""研究 Hilbert 包络谱对聊城阀门正常/泄漏的区分能力。"""
import json
import os

import numpy as np
import pandas as pd
from scipy.stats import rankdata

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False


REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
INPUT_DIR = os.path.join(REPO_ROOT, "results", "前端_倒谱对比")
OUTPUT_DIR = os.path.join(REPO_ROOT, "results", "包络谱特征研究")


def _parse_unit(file_path):
    parts = file_path.split("/")
    if "好阀门" in parts:
        status = "正常"
        marker = parts.index("好阀门")
    elif "坏阀门" in parts:
        status = "泄漏"
        marker = parts.index("坏阀门")
    else:
        return None, None
    unit_parts = parts[marker + 1:-1]
    return status, "/".join(unit_parts) if unit_parts else "顶层"


def _auc(normal, leak):
    normal = np.asarray(normal, dtype=float)
    leak = np.asarray(leak, dtype=float)
    normal = normal[np.isfinite(normal)]
    leak = leak[np.isfinite(leak)]
    if not len(normal) or not len(leak):
        return np.nan
    ranks = rankdata(np.r_[normal, leak])
    return float(
        (ranks[len(normal):].sum() - len(leak) * (len(leak) + 1) / 2.0)
        / (len(normal) * len(leak))
    )


def _load_rows():
    rows = []
    for valve in (100, 125, 50, 80, 65):
        path = os.path.join(INPUT_DIR, "%d口径_response.json" % valve)
        with open(path, "r", encoding="utf-8") as fh:
            payload = json.load(fh)
        for row in payload["rows"]:
            status, unit = _parse_unit(row["file"])
            if status is None:
                continue
            rows.append({
                "valve": valve,
                "status": status,
                "unit": unit,
                "file": row["file"],
                "env_peak_freq": row["env_peak_freq"],
                "env_peak_amp": row["env_peak_amp"],
                "log_env_peak_amp": np.log10(max(row["env_peak_amp"], 1e-30)),
                "env_crest": row["env_crest"],
            })
    return pd.DataFrame(rows)


def _summary(frame):
    rows = []
    for valve, group in frame.groupby("valve"):
        normal = group[group["status"] == "正常"]
        leak = group[group["status"] == "泄漏"]
        normal_units = normal.groupby("unit")[[
            "env_peak_freq", "log_env_peak_amp", "env_crest",
        ]].median()
        leak_units = leak.groupby("unit")[[
            "env_peak_freq", "log_env_peak_amp", "env_crest",
        ]].median()
        for feature in ("env_peak_freq", "log_env_peak_amp", "env_crest"):
            rows.append({
                "valve": valve,
                "feature": feature,
                "normal_files": len(normal),
                "leak_files": len(leak),
                "normal_units": len(normal_units),
                "leak_units": len(leak_units),
                "normal_median": float(normal[feature].median()),
                "leak_median": float(leak[feature].median()),
                "file_auc": _auc(normal[feature], leak[feature]),
                "unit_auc": _auc(normal_units[feature], leak_units[feature]),
            })
    return pd.DataFrame(rows)


def _plot_feature(frame, feature, ylabel, filename):
    valves = (100, 125, 50, 80, 65)
    fig, axes = plt.subplots(len(valves), 1, figsize=(12, 14),
                             constrained_layout=True)
    for axis, valve in zip(axes, valves):
        group = frame[frame["valve"] == valve]
        normal = group[group["status"] == "正常"][feature].dropna().values
        leak = group[group["status"] == "泄漏"][feature].dropna().values
        box = axis.boxplot(
            [normal, leak], labels=["正常", "泄漏"],
            patch_artist=True, showfliers=False,
        )
        box["boxes"][0].set_facecolor("#4f8cff")
        box["boxes"][0].set_alpha(0.6)
        box["boxes"][1].set_facecolor("#f87171")
        box["boxes"][1].set_alpha(0.6)
        for index, values in enumerate((normal, leak), 1):
            offsets = np.linspace(-0.08, 0.08, len(values))
            axis.scatter(index + offsets, values, s=18,
                         color="#0a0f1c", alpha=0.65, zorder=3)
        axis.set_title("%d 口径" % valve)
        axis.set_ylabel(ylabel)
        axis.grid(axis="y", alpha=0.22)
        if feature in ("env_peak_freq", "log_env_peak_amp", "env_crest"):
            axis.set_yscale("log")
    fig.suptitle("Hilbert 包络谱特征分布：正常 vs 泄漏")
    fig.savefig(os.path.join(OUTPUT_DIR, filename), dpi=160)
    plt.close(fig)


def _curve_comparison(frame):
    rows = []
    for valve in (100, 125, 50, 80, 65):
        path = os.path.join(INPUT_DIR, "%d口径_response.json" % valve)
        with open(path, "r", encoding="utf-8") as fh:
            payload = json.load(fh)
        series = payload["plots"]["envelope_compare"]["series"]
        normal = next(item for item in series if item["name"] == "正常")
        leak = next(item for item in series if item["name"] == "泄漏")
        xn = np.asarray(normal["x"], dtype=float)
        yn = np.asarray(normal["y"], dtype=float)
        xl = np.asarray(leak["x"], dtype=float)
        yl = np.asarray(leak["y"], dtype=float)
        low = max(xn.min(), xl.min(), 0.1)
        high = min(xn.max(), xl.max(), 2000.0)
        grid = np.geomspace(low, high, 2000)
        yn_i = np.interp(grid, xn, yn)
        yl_i = np.interp(grid, xl, yl)
        corr_mask = (grid >= 10.0) & (grid <= 2000.0)
        ratio_db = 10.0 * np.log10(
            np.maximum(yl_i, 1e-30) / np.maximum(yn_i, 1e-30)
        )
        bands = [(0.1, 10), (10, 100), (100, 1000), (1000, 10000)]
        item = {
            "valve": valve,
            "correlation": float(
                np.corrcoef(yn_i[corr_mask], yl_i[corr_mask])[0, 1]
            ),
        }
        for low_band, high_band in bands:
            mask = (grid >= low_band) & (grid < high_band)
            item["%g-%gHz_dB" % (low_band, high_band)] = (
                float(np.median(ratio_db[mask])) if np.any(mask) else np.nan
            )
        rows.append(item)
    return pd.DataFrame(rows)


def _md_table(lines, frame):
    columns = list(frame.columns)
    lines.append("| " + " | ".join(columns) + " |")
    lines.append("| " + " | ".join(["---"] * len(columns)) + " |")
    for _, row in frame.iterrows():
        values = []
        for column in columns:
            value = row[column]
            values.append("%.4g" % value if isinstance(value, (float, np.floating))
                          else str(value))
        lines.append("| " + " | ".join(values) + " |")
    lines.append("")


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    frame = _load_rows()
    summary = _summary(frame)
    curves = _curve_comparison(frame)
    summary.to_csv(os.path.join(OUTPUT_DIR, "envelope_feature_auc.csv"),
                   index=False, encoding="utf-8-sig")
    curves.to_csv(os.path.join(OUTPUT_DIR, "envelope_curve_comparison.csv"),
                  index=False, encoding="utf-8-sig")
    _plot_feature(frame, "env_peak_freq", "包络主峰频率（Hz）",
                  "env_peak_freq.png")
    _plot_feature(frame, "log_env_peak_amp", "包络主峰幅值（log10）",
                  "env_peak_amp.png")
    _plot_feature(frame, "env_crest", "包络峰因子",
                  "env_crest.png")

    report = [
        "# Hilbert 包络谱区分能力研究",
        "",
        "## 研究目的",
        "",
        "检验 Hilbert 包络谱及其三项特征能否区分聊城东阀的正常与泄漏：",
        "",
        "- 包络主峰频率：重复调制频率是否稳定移动。",
        "- 包络主峰幅值：调制强度是否增强；使用 log10 压缩数量级。",
        "- 包络峰因子：主峰相对包络谱中位水平的突出程度。",
        "",
        "文件级 AUC 使用全部 CSV；阀门单元级 AUC 先按阀门编号取中位数，",
        "再计算正常/泄漏分离度，用于降低同一阀门多文件造成的重复计数。",
        "",
        "> AUC 等于 0.5 表示无法区分；越接近 0 或 1 表示方向性分离越强。",
        "> 本数据正常阀门单元很少，AUC 只作探索，不是泛化精度。",
        "",
        "## 包络谱曲线差异",
        "",
    ]
    _md_table(report, curves.rename(columns={
        "valve": "口径", "correlation": "正常/泄漏相关性",
        "0.1-10Hz_dB": "0.1–10 Hz dB差",
        "10-100Hz_dB": "10–100 Hz dB差",
        "100-1000Hz_dB": "100–1k Hz dB差",
        "1000-10000Hz_dB": "1–10k Hz dB差",
    }))
    report.extend([
        "## 特征 AUC",
        "",
    ])
    feature_names = {
        "env_peak_freq": "主峰频率", "log_env_peak_amp": "主峰幅值log10",
        "env_crest": "包络峰因子",
    }
    shown = summary.copy()
    shown["feature"] = shown["feature"].map(feature_names)
    _md_table(report, shown.rename(columns={
        "valve": "口径", "feature": "特征",
        "normal_files": "正常文件", "leak_files": "泄漏文件",
        "normal_units": "正常阀门单元", "leak_units": "泄漏阀门单元",
        "normal_median": "正常中位数", "leak_median": "泄漏中位数",
        "file_auc": "文件级AUC", "unit_auc": "阀门单元级AUC",
    }))
    report.extend([
        "## 图表",
        "",
        "### 包络主峰频率",
        "",
        "![包络主峰频率](./env_peak_freq.png)",
        "",
        "### 包络主峰幅值",
        "",
        "![包络主峰幅值](./env_peak_amp.png)",
        "",
        "### 包络峰因子",
        "",
        "![包络峰因子](./env_crest.png)",
        "",
        "## 初步结论",
        "",
        "1. 包络谱值得继续研究，但不能只依据一组固定频带。",
        "2. 100 口径的文件级分离较清楚，但正常组只有一个阀门单元，泛化证据不足。",
        "3. 50 口径的包络主峰频率和峰因子显示较强文件级分离，阀门单元级也有一定分离，",
        "   但其中包含不同泄漏强度，需要进一步按编号拆分。",
        "4. 65 口径的包络主峰幅值和峰因子有中等差异，且低频幅值存在整体偏移。",
        "5. 125 和 80 口径的包络谱特征分离较弱，继续单独调参会增加过拟合风险。",
        "",
        "## 下一步建议",
        "",
        "将包络谱按固定频带拆成峰面积或能量占比，关注 0–10、10–100、100–1000 Hz，",
        "并对每个阀门编号做独立留一验证。不要直接用现有文件级 AUC 作为现场准确率。",
    ])
    with open(os.path.join(OUTPUT_DIR, "README.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(report))
    print("输出：%s" % OUTPUT_DIR)


if __name__ == "__main__":
    main()
