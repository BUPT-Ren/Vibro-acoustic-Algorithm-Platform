# -*- coding: utf-8 -*-
"""生成 65 口径正常/泄漏阀门的专用 Welch PSD 对比。"""
import argparse
import json
import os

import numpy as np
import pandas as pd


REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SOURCE_DIR = os.path.join(REPO_ROOT, "results", "聊城东阀测试_批量分析")
DEFAULT_OUTPUT = os.path.join(REPO_ROOT, "results", "聊城东阀测试_65口径_PSD")
VALVE = "65口径阀门"


def _load_curves(path, valve):
    curves = []
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            item = json.loads(line)
            if item.get("valve_size") == valve:
                curves.append(item)
    return curves


def _curve_matrix(curves, status):
    selected = [item for item in curves if item["status"] == status]
    lengths = [len(item["f"]) for item in selected]
    if not selected or len(set(lengths)) != 1:
        raise ValueError("%s PSD 曲线为空或频点长度不一致" % status)
    f = np.asarray(selected[0]["f"], dtype=np.float64)
    matrix = np.vstack([
        np.maximum(np.asarray(item["p"], dtype=np.float64), 1e-30)
        for item in selected
    ])
    return f, matrix


def _band_percentages(f, matrix):
    bands = [
        (0.0, 1000.0), (1000.0, 5000.0), (5000.0, 10000.0),
        (10000.0, 20000.0), (20000.0, 50000.0),
        (50000.0, 100000.0), (100000.0, float(f[-1])),
    ]
    rows = []
    for row in matrix:
        total = float(np.trapz(row, f))
        values = []
        for low, high in bands:
            mask = (f >= low) & (f <= high)
            values.append(
                float(100.0 * np.trapz(row[mask], f[mask]) / total)
                if total > 0 and np.any(mask) else 0.0
            )
        rows.append(values)
    return rows


def _plot_comparison(f, normal, leak, output):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False

    fig, axes = plt.subplots(2, 1, figsize=(13, 9), constrained_layout=True)
    for axis, limit in zip(axes, (128000.0, 20000.0)):
        for matrix, label, color in (
            (normal, "正常（%d）" % len(normal), "#4f8cff"),
            (leak, "泄漏（%d）" % len(leak), "#f87171"),
        ):
            median = np.median(matrix, axis=0)
            p25 = np.percentile(matrix, 25, axis=0)
            p75 = np.percentile(matrix, 75, axis=0)
            mask = (f > 0) & (f <= limit)
            axis.semilogy(f[mask], median[mask], color=color,
                          linewidth=1.5, label=label + " 中位数")
            axis.fill_between(f[mask], p25[mask], p75[mask],
                              color=color, alpha=0.13, label=label + " IQR")
        axis.set_xlim(0, limit)
        axis.set_xlabel("频率（Hz）")
        axis.set_ylabel("Welch PSD")
        axis.grid(alpha=0.22)
        axis.legend(ncol=2)
    axes[0].set_title("65 口径：全频带 0–128 kHz")
    axes[1].set_title("65 口径：低频局部 0–20 kHz")
    fig.suptitle("65 口径正常/泄漏阀门 Welch PSD（AIN1，绝对幅值）")
    fig.savefig(os.path.join(output, "65_psd_absolute.png"), dpi=180)
    plt.close(fig)

    fig, axes = plt.subplots(2, 1, figsize=(13, 9), constrained_layout=True)
    normal_norm = normal / np.maximum(np.trapz(normal, f, axis=1)[:, None], 1e-30)
    leak_norm = leak / np.maximum(np.trapz(leak, f, axis=1)[:, None], 1e-30)
    for axis, limit in zip(axes, (128000.0, 20000.0)):
        for matrix, label, color in (
            (normal_norm, "正常（%d）" % len(normal_norm), "#4f8cff"),
            (leak_norm, "泄漏（%d）" % len(leak_norm), "#f87171"),
        ):
            median = np.median(matrix, axis=0)
            p25 = np.percentile(matrix, 25, axis=0)
            p75 = np.percentile(matrix, 75, axis=0)
            mask = (f > 0) & (f <= limit)
            axis.semilogy(f[mask], median[mask], color=color,
                          linewidth=1.5, label=label + " 中位数")
            axis.fill_between(f[mask], p25[mask], p75[mask],
                              color=color, alpha=0.13, label=label + " IQR")
        axis.set_xlim(0, limit)
        axis.set_xlabel("频率（Hz）")
        axis.set_ylabel("按总功率归一化的 PSD")
        axis.grid(alpha=0.22)
        axis.legend(ncol=2)
    axes[0].set_title("65 口径：归一化频谱形状（全频带）")
    axes[1].set_title("65 口径：归一化频谱形状（低频局部）")
    fig.suptitle("去除单文件总能量尺度后的频谱形状对比")
    fig.savefig(os.path.join(output, "65_psd_normalized.png"), dpi=180)
    plt.close(fig)


def _md_table(lines, frame):
    columns = list(frame.columns)
    lines.append("| " + " | ".join(columns) + " |")
    lines.append("| " + " | ".join(["---"] * len(columns)) + " |")
    for _, row in frame.iterrows():
        values = []
        for column in columns:
            value = row[column]
            if isinstance(value, (float, np.floating)):
                values.append("%.4g" % value)
            else:
                values.append(str(value))
        lines.append("| " + " | ".join(values) + " |")
    lines.append("")


def main():
    parser = argparse.ArgumentParser(description="生成 65 口径 PSD 专项对比")
    parser.add_argument("--metrics", default=os.path.join(SOURCE_DIR, "file_metrics.csv"))
    parser.add_argument("--curves", default=os.path.join(SOURCE_DIR, "psd_curves.jsonl"))
    parser.add_argument("--output", default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    os.makedirs(args.output, exist_ok=True)

    metrics = pd.read_csv(args.metrics)
    metrics = metrics[metrics["valve_size"] == VALVE].copy()
    metrics.sort_values(["status", "relative_path"], inplace=True)
    metrics.to_csv(os.path.join(args.output, "file_metrics_65.csv"),
                   index=False, encoding="utf-8-sig")

    curves = _load_curves(args.curves, VALVE)
    f, normal = _curve_matrix(curves, "正常")
    f_leak, leak = _curve_matrix(curves, "泄漏")
    if len(f) != len(f_leak) or not np.allclose(f, f_leak):
        raise ValueError("正常与泄漏频点不一致")

    band_names = [
        "0–1k", "1–5k", "5–10k", "10–20k",
        "20–50k", "50–100k", "100–Nyq",
    ]
    normal_bands = pd.DataFrame(_band_percentages(f, normal), columns=band_names)
    leak_bands = pd.DataFrame(_band_percentages(f, leak), columns=band_names)
    band_rows = []
    for status, frame in (("正常", normal_bands), ("泄漏", leak_bands)):
        item = {"status": status, "files": len(frame)}
        for band in band_names:
            item[band] = float(frame[band].median())
        band_rows.append(item)
    band_summary = pd.DataFrame(band_rows)
    band_summary.to_csv(os.path.join(args.output, "psd_band_energy_summary.csv"),
                        index=False, encoding="utf-8-sig")

    group = metrics.groupby("status").agg(
        files=("relative_path", "count"),
        rms_median=("rms", "median"),
        centroid_median=("spectral_centroid", "median"),
        flatness_median=("spectral_flatness", "median"),
        dominant_frequency_median=("dominant_freq", "median"),
    ).reset_index()
    group.to_csv(os.path.join(args.output, "feature_summary_65.csv"),
                 index=False, encoding="utf-8-sig")
    _plot_comparison(f, normal, leak, args.output)

    high_rms = metrics[metrics["rms"] > 0.01][
        ["relative_path", "status", "unit", "recording_type", "rms"]
    ].sort_values("rms", ascending=False)
    report = [
        "# 65 口径阀门 PSD 对比",
        "",
        "## 数据口径",
        "",
        "- 正常阀门：%d 个文件；泄漏阀门：%d 个文件。" % (len(normal), len(leak)),
        "- AIN1 第一传感器；256 kHz 统一采样率。",
        "- 每文件读取开头 1,048,576 行；0.25 s 分段、Hann 窗、Welch 平均单边谱。",
        "- 标签来自“好阀门/坏阀门”目录，属于文件级标签。",
        "",
        "## 特征中位数",
        "",
    ]
    _md_table(report, group.rename(columns={
        "status": "状态", "files": "文件数", "rms_median": "RMS",
        "centroid_median": "谱质心Hz", "flatness_median": "谱平坦度",
        "dominant_frequency_median": "主频Hz",
    }))
    report.extend([
        "## 频带能量占比中位数（%）",
        "",
    ])
    _md_table(report, band_summary)
    report.extend([
        "## 高 RMS 文件",
        "",
        "以下文件的绝对值显著高于其余文件。它们可能代表真实强泄漏，也可能包含安装、增益或工况差异，建议逐文件回看原始波形。",
        "",
    ])
    if high_rms.empty:
        report.append("没有 RMS > 0.01 的文件。")
    else:
        _md_table(report, high_rms.rename(columns={
            "relative_path": "文件", "status": "状态", "unit": "阀门编号",
            "recording_type": "记录类型", "rms": "RMS",
        }))
    report.extend([
        "## 图表",
        "",
        "- `65_psd_absolute.png`：正常/泄漏的绝对 PSD 中位数与 IQR；上图为全频带，下图为 0–20 kHz。",
        "- `65_psd_normalized.png`：每个文件先按总功率归一化，再看频谱形状，减少整体增益影响。",
        "",
        "## 判读提醒",
        "",
        "- 绝对 PSD 适合看能量强弱，但容易受到传感器安装和增益影响。",
        "- 归一化 PSD 适合看频率结构。两种图应结合判读。",
        "- 当前使用每个文件开头约 1 秒，尚不能代表整份录制的全过程。",
    ])
    with open(os.path.join(args.output, "README.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(report))
    print("完成：%s" % args.output)
    print("正常 %d 个，泄漏 %d 个" % (len(normal), len(leak)))


if __name__ == "__main__":
    main()
