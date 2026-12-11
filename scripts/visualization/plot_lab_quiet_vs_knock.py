"""生成实验室安静/敲击完整 10 秒对比图。"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.signal import welch


ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "数据" / "实验室"
OUT = ROOT / "results" / "实验室_底噪vs敲击_完整10秒.png"
FS = 1_024_000
SEGMENT_SECONDS = 1
NPERSEG = 16_384

plt.style.use("dark_background")
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False


def load_columns(path):
    with path.open("r", encoding="utf-8") as fh:
        header = [next(fh) for _ in range(3)]
    ncols = len(header[2].strip().split(","))
    usecols = [1, 2] if ncols >= 3 else [1]
    frame = pd.read_csv(path, skiprows=3, header=None, usecols=usecols,
                        dtype=np.float32)
    return [frame.iloc[:, i].to_numpy(dtype=np.float64) for i in range(frame.shape[1])]


def analyze_signal(x):
    segments = x[: (len(x) // (FS * SEGMENT_SECONDS)) * FS * SEGMENT_SECONDS]
    segments = segments.reshape(-1, FS * SEGMENT_SECONDS)
    psds = []
    rms = []
    freqs = None
    for segment in segments:
        segment = segment - np.mean(segment)
        f, p = welch(segment, fs=FS, window="hann", nperseg=NPERSEG,
                     noverlap=NPERSEG // 2, detrend="linear",
                     scaling="density")
        freqs = f
        psds.append(p)
        rms.append(float(np.sqrt(np.mean(segment ** 2))))
    return freqs, np.vstack(psds), np.asarray(rms)


def group_mean(items):
    return np.mean(np.vstack(items), axis=0)


def main():
    files = {
        "安静 1": (DATA / "安静" / "1.csv", "quiet", 0),
        "安静 2": (DATA / "安静" / "2.csv", "quiet", 1),
        "敲击 1": (DATA / "敲击" / "1.csv", "knock", 0),
        "敲击 2": (DATA / "敲击" / "2.csv", "knock", 1),
    }
    analyses = {}
    for name, (path, label, index) in files.items():
        columns = load_columns(path)
        f, psd, rms = analyze_signal(columns[0])
        analyses[name] = {
            "label": label,
            "index": index,
            "f": f,
            "psd": psd,
            "rms": rms,
            "ain2_rms": analyze_signal(columns[1])[2] if len(columns) > 1 else None,
        }

    time_axis = np.arange(SEGMENT_SECONDS, 11, SEGMENT_SECONDS, dtype=float) - 0.5
    quiet = [analyses[name] for name in ("安静 1", "安静 2")]
    knock = [analyses[name] for name in ("敲击 1", "敲击 2")]
    quiet_psd = group_mean([item["psd"].mean(axis=0) for item in quiet])
    knock_psd = group_mean([item["psd"].mean(axis=0) for item in knock])
    quiet_burst = group_mean([
        item["psd"][np.argsort(item["rms"])[-3:]].mean(axis=0) for item in quiet
    ])
    knock_burst = group_mean([
        item["psd"][np.argsort(item["rms"])[-3:]].mean(axis=0) for item in knock
    ])

    fig, axes = plt.subplots(2, 2, figsize=(15, 10.5), constrained_layout=True)
    fig.patch.set_facecolor("#0b1020")
    quiet_colors = ("#4f8cff", "#70b7ff")
    knock_colors = ("#f87171", "#fb7185")

    ax = axes[0, 0]
    for item, name, color in zip(quiet, ("安静 1", "安静 2"), quiet_colors):
        ax.plot(time_axis, item["rms"], marker="o", ms=4, lw=1.8,
                color=color, label=name)
    for item, name, color in zip(knock, ("敲击 1", "敲击 2"), knock_colors):
        ax.plot(time_axis, item["rms"], marker="o", ms=4, lw=1.8,
                color=color, label=name)
    ax.set_yscale("log")
    ax.set_xlabel("时间（s）")
    ax.set_ylabel("每 1 s 分段 RMS（AIN1）")
    ax.set_title("分段 RMS：敲击约在第 5 秒突然出现")
    ax.grid(alpha=0.2, which="both")
    ax.axvspan(4.5, 10, color="#f87171", alpha=0.07)
    ax.legend(ncol=2, fontsize=9)

    ax = axes[0, 1]
    positive = analyses["安静 1"]["f"] > 0
    ax.loglog(analyses["安静 1"]["f"][positive], quiet_psd[positive],
              color="#4f8cff", lw=2.0, label="安静（组均值）")
    ax.loglog(analyses["敲击 1"]["f"][positive], knock_psd[positive],
              color="#f87171", lw=1.8, label="敲击（组均值）")
    ax.set_xlabel("频率（Hz）")
    ax.set_ylabel("Welch PSD")
    ax.set_title("全部 1 s 分段的均值 Welch PSD（AIN1）")
    ax.grid(alpha=0.2, which="both")
    ax.legend(fontsize=9)

    ax = axes[1, 0]
    ax.loglog(analyses["安静 1"]["f"][positive], quiet_burst[positive],
              color="#4f8cff", lw=2.0, label="安静 Top-3")
    ax.loglog(analyses["敲击 1"]["f"][positive], knock_burst[positive],
              color="#f87171", lw=1.8, label="敲击 Top-3")
    ax.set_xlabel("频率（Hz）")
    ax.set_ylabel("Welch PSD")
    ax.set_title("各文件 Top-3 RMS 段 Welch PSD（AIN1）")
    ax.grid(alpha=0.2, which="both")
    ax.legend(fontsize=9)

    ax = axes[1, 1]
    for item, name, color in zip(knock, ("敲击 1", "敲击 2"), knock_colors):
        ax.plot(time_axis, item["rms"], marker="o", ms=4, lw=1.8,
                color=color, label=name + " AIN1")
        ax.plot(time_axis, item["ain2_rms"], marker="s", ms=3, lw=1.3,
                linestyle="--", color=color, alpha=0.7, label=name + " AIN2")
    ax.set_yscale("log")
    ax.set_xlabel("时间（s）")
    ax.set_ylabel("分段 RMS")
    ax.set_title("敲击文件：冲击主要出现在 AIN1，AIN2 基本无响应")
    ax.grid(alpha=0.2, which="both")
    ax.legend(ncol=2, fontsize=8)

    fig.suptitle("实验室数据 · 底噪与敲击 · 完整 10 秒（1.024 MHz）",
                 fontsize=18, fontweight="bold")
    fig.savefig(OUT, dpi=180, facecolor=fig.get_facecolor(), bbox_inches="tight")

    print("saved:", OUT)
    for group, items in (("安静", quiet), ("敲击", knock)):
        all_rms = np.concatenate([item["rms"] for item in items])
        print("%s RMS min/max=%.4g/%.4g" %
              (group, float(np.min(all_rms)), float(np.max(all_rms))))


if __name__ == "__main__":
    main()
