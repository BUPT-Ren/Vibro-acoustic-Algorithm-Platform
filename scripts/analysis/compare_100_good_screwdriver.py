# -*- coding: utf-8 -*-
"""比较 100 口径好阀门中带拧螺丝声与普通底噪的 PSD。"""
import os
import sys

import numpy as np
import pandas as pd
from scipy.signal import find_peaks


REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WEBAPP_ROOT = os.path.join(REPO_ROOT, "webapp")
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)
if WEBAPP_ROOT not in sys.path:
    sys.path.insert(0, WEBAPP_ROOT)

import server as webapp_server  # noqa: E402


BASE_DIR = r"E:\聊城东阀测试\100口径阀门 内漏\好阀门"
FILES = [
    ("拧螺丝声", "1 有拧螺丝钳声音.csv", "#f87171"),
    ("普通底噪 2", "2.csv", "#4f8cff"),
    ("普通底噪 3", "3.csv", "#34d399"),
]
OUTPUT_DIR = os.path.join(REPO_ROOT, "results", "100口径好阀门_拧螺丝声音对比")
BANDS = [
    (0, 1000), (1000, 5000), (5000, 10000), (10000, 20000),
    (20000, 50000), (50000, 100000), (100000, 128001),
]


def _markdown_table(lines, frame):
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
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    params = {
        "max_rows": 0,
        "decimate_fs": 256000,
        "segment_s": 0.25,
        "psd_method": "welch",
        "window": "hann",
        "nperseg": 16384,
        "aggregate": "mean",
        "burst_strategy": "none",
    }
    results = []
    for display_name, filename, color in FILES:
        path = os.path.join(BASE_DIR, filename)
        row, curves, rms_item, settings = webapp_server._batch_metrics(
            path, "正常", filename, params
        )
        results.append({
            "name": display_name,
            "filename": filename,
            "color": color,
            "row": row,
            "curves": curves,
            "rms": rms_item,
            "settings": settings,
        })

    f = np.asarray(results[0]["curves"]["psd_f"], dtype=np.float64)
    psds = {
        item["name"]: np.asarray(item["curves"]["psd"], dtype=np.float64)
        for item in results
    }
    reference = 0.5 * (psds["普通底噪 2"] + psds["普通底噪 3"])
    screw = psds["拧螺丝声"]

    feature_rows = []
    for item in results:
        row = item["row"]
        feature_rows.append({
            "文件": item["filename"],
            "时长s": row["n"] / row["fs"],
            "RMS": row["rms"],
            "峰值因子": row["crest_factor"],
            "峭度": row["kurtosis"],
            "谱质心Hz": row["spectral_centroid"],
            "谱平坦度": row["spectral_flatness"],
            "主频Hz": row["dominant_freq"],
            "包络主峰Hz": row["env_peak_freq"],
        })
    feature_table = pd.DataFrame(feature_rows)
    feature_table.to_csv(os.path.join(OUTPUT_DIR, "feature_summary.csv"),
                         index=False, encoding="utf-8-sig")

    band_rows = []
    total_screw = float(np.trapz(screw, f))
    total_ref = float(np.trapz(reference, f))
    for low, high in BANDS:
        mask = (f >= low) & (f < high)
        screw_energy = float(np.trapz(screw[mask], f[mask]))
        ref_energy = float(np.trapz(reference[mask], f[mask]))
        band_rows.append({
            "频带Hz": "%d–%d" % (low, high),
            "拧螺丝占比%": 100.0 * screw_energy / total_screw,
            "普通底噪占比%": 100.0 * ref_energy / total_ref,
            "能量比 拧螺丝/普通": screw_energy / ref_energy if ref_energy > 0 else np.nan,
            "PSD中位数比": float(np.median(screw[mask] / reference[mask])),
        })
    band_table = pd.DataFrame(band_rows)
    band_table.to_csv(os.path.join(OUTPUT_DIR, "band_comparison.csv"),
                      index=False, encoding="utf-8-sig")

    curve_table = pd.DataFrame({
        "频率Hz": f,
        "拧螺丝声": screw,
        "普通底噪2": psds["普通底噪 2"],
        "普通底噪3": psds["普通底噪 3"],
        "普通底噪平均": reference,
        "PSD比值_拧螺丝_普通": screw / reference,
    })
    curve_table.to_csv(os.path.join(OUTPUT_DIR, "psd_curves.csv"),
                       index=False, encoding="utf-8-sig")

    peak_rows = []
    for item in results:
        p = psds[item["name"]]
        logp = np.log10(np.maximum(p, 1e-30))
        peaks, props = find_peaks(logp, distance=3, prominence=0.15)
        order = np.argsort(logp[peaks])[::-1][:10]
        top = peaks[order]
        for index, peak in enumerate(top, 1):
            peak_rows.append({
                "文件": item["filename"],
                "排名": index,
                "频率Hz": f[peak],
                "PSD": p[peak],
            })
    pd.DataFrame(peak_rows).to_csv(
        os.path.join(OUTPUT_DIR, "top_psd_peaks.csv"),
        index=False, encoding="utf-8-sig",
    )

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    fig, axes = plt.subplots(2, 1, figsize=(13, 10), constrained_layout=True)
    for axis, limit in zip(axes, (128000.0, 20000.0)):
        for item in results:
            p = psds[item["name"]]
            mask = (f > 0) & (f <= limit)
            axis.semilogy(f[mask], p[mask], color=item["color"],
                          linewidth=1.25, label=item["name"])
        axis.set_xlim(0, limit)
        axis.set_xlabel("频率（Hz）")
        axis.set_ylabel("Welch PSD（信号单位²/Hz）")
        axis.grid(alpha=0.22)
        axis.legend()
    axes[0].set_title("全频带 0–128 kHz")
    axes[1].set_title("低频局部 0–20 kHz")
    fig.suptitle("100 口径好阀门：拧螺丝声与普通底噪 PSD 对比（全 10 秒）")
    fig.savefig(os.path.join(OUTPUT_DIR, "psd_three_files.png"), dpi=180)
    plt.close(fig)

    fig, axis = plt.subplots(figsize=(13, 5.5), constrained_layout=True)
    mask = (f > 0) & (f <= 128000)
    axis.semilogx(f[mask], screw[mask] / reference[mask],
                  color="#f87171", linewidth=1.2)
    axis.axhline(1.0, color="#8b98b4", linestyle="--", linewidth=1)
    axis.set_xlim(15.625, 128000)
    axis.set_xlabel("频率（Hz，对数坐标）")
    axis.set_ylabel("PSD 比值（拧螺丝声 / 普通底噪平均）")
    axis.set_title("100 口径好阀门：拧螺丝声相对普通底噪的 PSD 比值")
    axis.grid(alpha=0.22)
    fig.savefig(os.path.join(OUTPUT_DIR, "psd_ratio_screw_vs_normal.png"), dpi=180)
    plt.close(fig)

    fig, axis = plt.subplots(figsize=(13, 5.5), constrained_layout=True)
    for item in results:
        axis.plot(item["rms"]["t"], item["rms"]["rms"],
                  color=item["color"], marker="o", markersize=3, label=item["name"])
    axis.set_xlabel("时间（s）")
    axis.set_ylabel("0.25 s 分段 RMS")
    axis.set_title("100 口径好阀门：分段 RMS 随时间变化")
    axis.grid(alpha=0.22)
    axis.legend()
    fig.savefig(os.path.join(OUTPUT_DIR, "segment_rms.png"), dpi=180)
    plt.close(fig)

    report = [
        "# 100 口径好阀门：拧螺丝声与普通底噪 PSD 对比",
        "",
        "## 分析口径",
        "",
        "- 文件：`1 有拧螺丝钳声音.csv`、`2.csv`、`3.csv`",
        "- 使用完整 10 秒文件，不只读取开头 1 秒。",
        "- AIN1；1.024 MHz 降到 256 kHz；0.25 s 分段 Welch。",
        "- Hann 窗，每段 16384 点，40 段平均。",
        "",
        "## 全文件特征",
        "",
    ]
    _markdown_table(report, feature_table)
    report.extend([
        "## 频带对比",
        "",
        "“PSD中位数比”是逐频点计算 `拧螺丝声 / 普通底噪平均` 后取中位数。",
        "",
    ])
    _markdown_table(report, band_table)
    report.extend([
        "## 图表",
        "",
        "- `psd_three_files.png`：三个文件各自的 PSD，上图为全频带，下图为 0–20 kHz。",
        "- `psd_ratio_screw_vs_normal.png`：拧螺丝声相对普通底噪平均的逐频点 PSD 比值。",
        "- `segment_rms.png`：三个文件各 40 个 0.25 s 分段的 RMS。",
        "",
        "## 初步判断",
        "",
        "- 三个文件的 RMS 很接近，拧螺丝声没有形成明显的高能量短时事件。",
        "- 拧螺丝声文件的谱质心和谱平坦度略高，说明中频成分相对增加。",
        "- 是否足以作为独立声学状态，应重点看 1–20 kHz 的 PSD 比值和窄峰是否稳定。",
    ])
    with open(os.path.join(OUTPUT_DIR, "README.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(report))
    print("完成：%s" % OUTPUT_DIR)
    print(feature_table.to_string(index=False))
    print(band_table.to_string(index=False))


if __name__ == "__main__":
    main()
