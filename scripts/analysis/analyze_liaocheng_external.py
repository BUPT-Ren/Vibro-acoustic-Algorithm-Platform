# -*- coding: utf-8 -*-
"""批量分析聊城东阀外接硬盘数据。

默认每个 CSV 只读取开头 1,048,576 行，固定使用 AIN1、256 kHz 目标采样率
和 0.25 s 分段 Welch PSD。逐文件结果写入 JSONL 检查点，可中断后续跑。
原始数据始终留在外接盘，不复制。
"""
import argparse
import json
import os
import sys
import time
import traceback
from collections import defaultdict

import numpy as np
import pandas as pd


REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WEBAPP_ROOT = os.path.join(REPO_ROOT, "webapp")
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)
if WEBAPP_ROOT not in sys.path:
    sys.path.insert(0, WEBAPP_ROOT)

import server as webapp_server  # noqa: E402


ANALYSIS_VERSION = 1
DEFAULT_ROOT = r"E:\聊城东阀测试"
DEFAULT_OUTPUT = os.path.join(REPO_ROOT, "results", "聊城东阀测试_批量分析")


def _params(max_rows, target_fs):
    return {
        "max_rows": int(max_rows),
        "decimate_fs": float(target_fs),
        "segment_s": 0.25,
        "psd_method": "welch",
        "window": "hann",
        "aggregate": "mean",
        "burst_strategy": "none",
        "channel": "AIN1",
    }


def _parse_labels(relative_path):
    parts = relative_path.replace("\\", "/").split("/")
    valve_size = parts[0] if parts else "未分类"
    if "好阀门" in parts:
        status = "正常"
        marker = parts.index("好阀门")
    elif "坏阀门" in parts:
        status = "泄漏"
        marker = parts.index("坏阀门")
    else:
        status = "未标注"
        marker = -1
    unit_parts = parts[marker + 1:-1] if marker >= 0 else parts[1:-1]
    return {
        "valve_size": valve_size,
        "status": status,
        "unit": "/".join(unit_parts) if unit_parts else "顶层",
        "file_name": parts[-1],
        "recording_type": (
            "VK记录" if parts[-1].upper().startswith("VK") else "编号/名称记录"
        ),
    }


def _discover_files(root):
    files = []
    for current, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for name in sorted(names):
            if name.lower().endswith(".csv"):
                full = os.path.join(current, name)
                rel = os.path.relpath(full, root).replace("\\", "/")
                files.append((full, rel))
    return files


def _config_key(params):
    return json.dumps({"version": ANALYSIS_VERSION, "params": params},
                      ensure_ascii=False, sort_keys=True)


def _load_checkpoint(path, key):
    rows = []
    if not os.path.isfile(path):
        return rows
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            try:
                row = json.loads(line)
            except Exception:
                continue
            if row.get("_config_key") == key:
                rows.append(row)
    return rows


def _append_jsonl(path, item):
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(item, ensure_ascii=False, default=float) + "\n")


def _md_cell(value):
    if value is None or (isinstance(value, float) and not np.isfinite(value)):
        return "—"
    if isinstance(value, float):
        a = abs(value)
        if a >= 1000:
            return "%.3g" % value
        if a >= 10:
            return "%.2f" % value
        if a >= 0.01:
            return "%.3f" % value
        return "%.3e" % value
    return str(value).replace("|", "\\|")


def _write_markdown_table(lines, frame):
    columns = list(frame.columns)
    lines.append("| " + " | ".join(columns) + " |")
    lines.append("| " + " | ".join(["---"] * len(columns)) + " |")
    for _, row in frame.iterrows():
        lines.append("| " + " | ".join(_md_cell(row[c]) for c in columns) + " |")
    lines.append("")


def _build_summary(frame):
    group = frame.groupby(["valve_size", "status"])
    summary = group.agg(
        files=("file", "count"),
        rms_median=("rms", "median"),
        peak_median=("peak", "median"),
        kurtosis_median=("kurtosis", "median"),
        crest_median=("crest_factor", "median"),
        centroid_median=("spectral_centroid", "median"),
        flatness_median=("spectral_flatness", "median"),
        env_crest_median=("env_crest", "median"),
        snr_db_median=("snr_db", "median"),
    ).reset_index()
    p10 = group["rms"].quantile(0.10).rename("rms_p10")
    p90 = group["rms"].quantile(0.90).rename("rms_p90")
    summary = summary.merge(p10.reset_index(), on=["valve_size", "status"], how="left")
    summary = summary.merge(p90.reset_index(), on=["valve_size", "status"], how="left")
    return summary


def _build_recording_summary(frame):
    return frame.groupby(["valve_size", "status", "recording_type"]).agg(
        files=("file", "count"),
        rms_median=("rms", "median"),
        rms_min=("rms", "min"),
        rms_max=("rms", "max"),
        centroid_median=("spectral_centroid", "median"),
        flatness_median=("spectral_flatness", "median"),
    ).reset_index()


def _build_ratios(summary):
    pivot = summary.pivot(index="valve_size", columns="status")
    rows = []
    for valve in pivot.index:
        if ("rms_median", "正常") not in pivot.columns or \
                ("rms_median", "泄漏") not in pivot.columns:
            continue
        normal = pivot.loc[valve, ("rms_median", "正常")]
        leak = pivot.loc[valve, ("rms_median", "泄漏")]
        if pd.notna(normal) and pd.notna(leak) and float(normal) > 0:
            rows.append({
                "valve_size": valve,
                "normal_rms": float(normal),
                "leak_rms": float(leak),
                "leak_over_normal": float(leak) / float(normal),
            })
    return pd.DataFrame(rows)


def _write_plots(frame, curve_items, output_dir):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception as exc:
        return ["未生成图表：%s" % exc]

    plt.rcParams["font.sans-serif"] = [
        "Microsoft YaHei", "SimHei", "DejaVu Sans",
    ]
    plt.rcParams["axes.unicode_minus"] = False
    notes = []
    features = [
        ("rms", "RMS"),
        ("kurtosis", "峭度"),
        ("spectral_centroid", "谱质心（Hz）"),
        ("spectral_flatness", "谱平坦度"),
    ]
    valves = sorted(frame["valve_size"].dropna().unique())
    fig, axes = plt.subplots(2, 2, figsize=(14, 9), constrained_layout=True)
    for axis, (feature, label) in zip(axes.ravel(), features):
        normal_data = [
            frame[(frame["valve_size"] == v) & (frame["status"] == "正常")][feature]
            .replace([np.inf, -np.inf], np.nan).dropna().values
            for v in valves
        ]
        leak_data = [
            frame[(frame["valve_size"] == v) & (frame["status"] == "泄漏")][feature]
            .replace([np.inf, -np.inf], np.nan).dropna().values
            for v in valves
        ]
        positions = np.arange(len(valves))
        bp1 = axis.boxplot(normal_data, positions=positions - 0.18, widths=0.28,
                           patch_artist=True, showfliers=False)
        bp2 = axis.boxplot(leak_data, positions=positions + 0.18, widths=0.28,
                           patch_artist=True, showfliers=False)
        for patch in bp1["boxes"]:
            patch.set_facecolor("#4f8cff")
            patch.set_alpha(0.65)
        for patch in bp2["boxes"]:
            patch.set_facecolor("#f87171")
            patch.set_alpha(0.65)
        axis.set_xticks(positions)
        axis.set_xticklabels(valves, rotation=12)
        axis.set_ylabel(label)
        axis.grid(axis="y", alpha=0.2)
        if feature in ("rms", "spectral_centroid"):
            axis.set_yscale("log")
    fig.suptitle("聊城东阀数据：正常与泄漏特征分布")
    fig.savefig(os.path.join(output_dir, "feature_overview.png"), dpi=160)
    plt.close(fig)
    notes.append("feature_overview.png")

    groups = defaultdict(list)
    for item in curve_items:
        groups[(item["valve_size"], item["status"])].append(
            (np.asarray(item["f"], dtype=np.float64),
             np.asarray(item["p"], dtype=np.float64))
        )
    fig, axes = plt.subplots(len(valves), 1, figsize=(12, 3.1 * len(valves)),
                             constrained_layout=True, squeeze=False)
    for axis, valve in zip(axes[:, 0], valves):
        for status, color in (("正常", "#4f8cff"), ("泄漏", "#f87171")):
            curves = groups.get((valve, status), [])
            if not curves:
                continue
            f = curves[0][0]
            arrays = [p for ff, p in curves if len(ff) == len(f)]
            if not arrays:
                continue
            median_p = np.median(np.vstack(arrays), axis=0)
            mask = (f > 0) & (f <= 128000)
            axis.semilogy(f[mask], np.maximum(median_p[mask], 1e-30),
                          color=color, linewidth=1.2,
                          label="%s（%d）" % (status, len(arrays)))
        axis.set_title(valve)
        axis.set_ylabel("Welch PSD")
        axis.set_xlabel("频率（Hz）")
        axis.grid(alpha=0.2)
        axis.legend(loc="upper right")
    fig.suptitle("聊城东阀数据：各组中位数 PSD（AIN1）")
    fig.savefig(os.path.join(output_dir, "psd_by_valve_status.png"), dpi=160)
    plt.close(fig)
    notes.append("psd_by_valve_status.png")
    return notes


def main():
    parser = argparse.ArgumentParser(description="批量分析聊城东阀外接数据")
    parser.add_argument("--root", default=DEFAULT_ROOT, help="CSV 根目录")
    parser.add_argument("--output", default=DEFAULT_OUTPUT, help="结果目录")
    parser.add_argument("--max-rows", type=int, default=1048576,
                        help="每个文件最多读取的数据行数")
    parser.add_argument("--target-fs", type=float, default=256000,
                        help="统一目标采样率")
    parser.add_argument("--limit", type=int, default=0,
                        help="仅处理前 N 个文件，0 表示全部")
    args = parser.parse_args()

    if not os.path.isdir(args.root):
        raise SystemExit("数据目录不存在: %s" % args.root)
    os.makedirs(args.output, exist_ok=True)
    files = _discover_files(args.root)
    if args.limit > 0:
        files = files[:args.limit]
    params = _params(args.max_rows, args.target_fs)
    key = _config_key(params)
    metrics_jsonl = os.path.join(args.output, "file_metrics.jsonl")
    errors_jsonl = os.path.join(args.output, "errors.jsonl")
    curves_jsonl = os.path.join(args.output, "psd_curves.jsonl")
    existing = _load_checkpoint(metrics_jsonl, key)
    completed = set(row["relative_path"] for row in existing)
    curves = _load_checkpoint(curves_jsonl, key)

    print("数据目录: %s" % args.root)
    print("文件数: %d，已完成: %d" % (len(files), len(completed)))
    print("参数: AIN1, max_rows=%d, target_fs=%.0f, 0.25 s Welch/Hann"
          % (args.max_rows, args.target_fs))
    started = time.time()
    for index, (full_path, relative_path) in enumerate(files, 1):
        if relative_path in completed:
            continue
        labels = _parse_labels(relative_path)
        item_started = time.time()
        try:
            row, curve, _rms, _settings = webapp_server._batch_metrics(
                full_path, labels["status"], relative_path, params
            )
            row.update(labels)
            row["relative_path"] = relative_path
            row["_config_key"] = key
            _append_jsonl(metrics_jsonl, row)
            curves.append({
                "relative_path": relative_path,
                "valve_size": labels["valve_size"],
                "status": labels["status"],
                "f": curve["psd_f"].tolist(),
                "p": curve["psd"].tolist(),
             "_config_key": key,
            })
            _append_jsonl(curves_jsonl, curves[-1])
            elapsed = time.time() - started
            done = len(completed) + index
            rate = elapsed / max(1, done - len(completed))
            eta = rate * (len(files) - done)
            print("[%d/%d] %s  %.1fs  剩余约 %.0fs"
                  % (index, len(files), relative_path,
                     time.time() - item_started, eta), flush=True)
        except Exception as exc:
            error = {
                "relative_path": relative_path,
                "error": str(exc),
                "traceback": traceback.format_exc(limit=3),
                "_config_key": key,
            }
            _append_jsonl(errors_jsonl, error)
            print("[%d/%d] FAILED %s: %s"
                  % (index, len(files), relative_path, exc), flush=True)

    rows = _load_checkpoint(metrics_jsonl, key)
    if not rows:
        raise SystemExit("没有成功分析的文件，请查看 %s" % errors_jsonl)
    frame = pd.DataFrame(rows)
    internal_columns = [c for c in frame.columns if c.startswith("_")]
    frame.drop(columns=internal_columns, inplace=True)
    frame.sort_values(["valve_size", "status", "relative_path"], inplace=True)
    frame.to_csv(os.path.join(args.output, "file_metrics.csv"),
                 index=False, encoding="utf-8-sig")

    summary = _build_summary(frame)
    summary.to_csv(os.path.join(args.output, "group_summary.csv"),
                   index=False, encoding="utf-8-sig")
    recording_summary = _build_recording_summary(frame)
    recording_summary.to_csv(
        os.path.join(args.output, "recording_type_summary.csv"),
        index=False, encoding="utf-8-sig",
    )
    ratios = _build_ratios(summary)
    if not ratios.empty:
        ratios.to_csv(os.path.join(args.output, "rms_ratios.csv"),
                      index=False, encoding="utf-8-sig")

    plot_notes = _write_plots(frame, curves, args.output)

    errors = []
    if os.path.isfile(errors_jsonl):
        with open(errors_jsonl, "r", encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                item = json.loads(line)
                if item.get("_config_key") == key:
                    errors.append(item)

    report = [
        "# 聊城东阀测试批量分析",
        "",
        "## 运行口径",
        "",
        "- 数据目录：`%s`" % args.root,
        "- 文件数：%d；成功：%d；失败：%d" % (len(files), len(frame), len(errors)),
        "- 通道：AIN1（第一个传感器）",
        "- 每个文件读取：前 %d 行（约 %.3f 秒原始数据，按 1.024 MHz 估算）"
        % (args.max_rows, args.max_rows / 1024000.0),
        "- 目标采样率：%.0f Hz" % args.target_fs,
        "- PSD：0.25 s 分段、Hann 窗、Welch 均值单边谱",
        "- 标签来源：路径中的“好阀门/正常”和“坏阀门/泄漏”，属于目录标签，不是现场逐时刻真值。",
        "- 注意：这是每个文件开头窗口的探索性对比，不等同于整份 63 GB 数据的全时长统计。",
        "",
        "## 分组统计",
        "",
    ]
    _write_markdown_table(report, summary[[
        "valve_size", "status", "files", "rms_p10", "rms_median", "rms_p90",
        "kurtosis_median",
        "centroid_median", "flatness_median", "env_crest_median",
    ]].rename(columns={
        "valve_size": "口径", "status": "状态", "files": "文件数",
        "rms_p10": "RMS P10", "rms_median": "RMS中位数", "rms_p90": "RMS P90",
        "kurtosis_median": "峭度中位数",
        "centroid_median": "谱质心中位数Hz",
        "flatness_median": "谱平坦度中位数",
        "env_crest_median": "包络峰因子中位数",
    }))
    if not ratios.empty:
        report.extend([
            "## 泄漏 / 正常 RMS 中位数倍数",
            "",
        ])
        _write_markdown_table(report, ratios.rename(columns={
            "valve_size": "口径", "normal_rms": "正常RMS",
            "leak_rms": "泄漏RMS", "leak_over_normal": "泄漏/正常",
        }))
    report.extend([
        "## 按记录类型拆分",
        "",
        "同一目录中存在不同采集/导出类型时，绝对幅值可能受到增益或记录方式影响；",
        "因此 RMS 不应脱离记录类型直接比较。",
        "",
    ])
    _write_markdown_table(report, recording_summary.rename(columns={
        "valve_size": "口径", "status": "状态", "recording_type": "记录类型",
        "files": "文件数", "rms_median": "RMS中位数",
        "rms_min": "RMS最小", "rms_max": "RMS最大",
        "centroid_median": "谱质心中位数Hz",
        "flatness_median": "谱平坦度中位数",
    }))
    report.extend([
        "## 输出文件",
        "",
        "- `file_metrics.csv`：逐文件 26 维特征、PSD 频带能量与 SNR",
        "- `group_summary.csv`：按口径和状态汇总",
        "- `recording_type_summary.csv`：按记录类型拆分，用于检查测量增益混杂",
        "- `psd_curves.jsonl`：逐文件平均 PSD 曲线",
        "- `feature_overview.png`：RMS、峭度、谱质心、谱平坦度分布",
        "- `psd_by_valve_status.png`：各口径正常/泄漏中位数 PSD",
        "",
        "图表：%s" % ("、".join(plot_notes) if plot_notes else "无"),
        "",
        "## 失败文件",
        "",
    ])
    if errors:
        for item in errors:
            report.append("- `%s`：%s" % (
                item.get("relative_path"), item.get("error")
            ))
    else:
        report.append("无。")
    report.append("")
    with open(os.path.join(args.output, "README.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(report))
    print("完成：%s" % args.output)
    print("成功 %d，失败 %d，用时 %.1f 秒"
          % (len(frame), len(errors), time.time() - started))


if __name__ == "__main__":
    main()
