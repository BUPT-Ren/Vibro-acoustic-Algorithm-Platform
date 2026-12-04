# -*- coding: utf-8 -*-
"""生成 vibroacoustic 每个算法的独立流程图。

输出目录：
    results/算法流程图/

每张图同时保存 PNG 和 SVG。PNG 适合插入 Word/PPT，SVG 适合继续编辑。
流程图依据当前 ``vibroacoustic`` 源码生成，展示主要数据流、关键判断、
循环和输出，不替代函数的完整参数 docstring。
"""
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Polygon
from matplotlib.patheffects import Normal, SimplePatchShadow
from PIL import Image, ImageChops


ROOT = Path(__file__).resolve().parents[2]
OUT_ROOT = ROOT / "results" / "算法流程图"

NODE_STYLE = {
    "start": {"face": "#e7f7ee", "edge": "#2f8f5b", "shape": "stadium"},
    "process": {"face": "#eef4ff", "edge": "#5271c4", "shape": "round"},
    "decision": {"face": "#fff5dc", "edge": "#c58a1b", "shape": "diamond"},
    "data": {"face": "#f3ecff", "edge": "#7b5bb6", "shape": "parallelogram"},
    "end": {"face": "#e9f7ef", "edge": "#237a4b", "shape": "stadium"},
    "error": {"face": "#fff0f0", "edge": "#c94a4a", "shape": "round"},
    "note": {"face": "#f6f7f9", "edge": "#8a919c", "shape": "round"},
}


def node(node_id, label, kind="process", rank=0, col=0.0):
    """创建一个流程图节点。"""
    return {
        "id": node_id,
        "label": label,
        "kind": kind,
        "rank": rank,
        "col": col,
    }


def edge(source, target, label="", style="-", rad=0.0, from_side="bottom",
         to_side="top"):
    """创建一条有向边。"""
    return {
        "source": source,
        "target": target,
        "label": label,
        "style": style,
        "rad": rad,
        "from_side": from_side,
        "to_side": to_side,
    }


def linear(module, title, signature, steps):
    """把一串步骤展开为自上而下的线性流程图。"""
    nodes = []
    edges = []
    for i, (kind, label) in enumerate(steps):
        nodes.append(node("n%d" % i, label, kind, i))
        if i:
            edges.append(edge("n%d" % (i - 1), "n%d" % i))
    return {
        "module": module,
        "title": title,
        "signature": signature,
        "nodes": nodes,
        "edges": edges,
    }


def diagram(module, title, signature, nodes, edges):
    return {
        "module": module,
        "title": title,
        "signature": signature,
        "nodes": nodes,
        "edges": edges,
    }


DIAGRAM_GROUPS = [
    (
        "00_总览",
        [
            diagram(
                "pipeline",
                "放散7 完整分析流水线",
                "analyze(path, outdir, seg_sec=None, decimate_fs=None, "
                "max_rows=None, cep_max_ms=50.0)",
                [
                    node("csv", "CSV 原始信号", "start", 0),
                    node("meta", "read_meta + load_signal\n读取采样率、通道与第 2 列", "process", 1),
                    node("cut", "可选：截取时段 / 整倍抽取", "process", 2),
                    node("detrend", "去均值 + 去线性趋势", "process", 3),
                    node("parallel", "并行分析\nWelch PSD｜Hilbert 包络谱\n包络平方实倒谱", "process", 4),
                    node("kg", "Kurtogram 共振带扫描", "process", 5),
                    node("peaks", "谱峰 + 频带能量摘要", "process", 6),
                    node("plot", "绘制 3×2 汇总图", "process", 7),
                    node("png", "输出 PNG + 统计信息", "end", 8),
                ],
                [
                    edge("csv", "meta"),
                    edge("meta", "cut"),
                    edge("cut", "detrend"),
                    edge("detrend", "parallel"),
                    edge("detrend", "kg"),
                    edge("parallel", "peaks"),
                    edge("kg", "peaks"),
                    edge("peaks", "plot"),
                    edge("plot", "png"),
                ],
            )
        ],
    ),
    (
        "01_基础谱分析",
        [
            linear(
                "fft",
                "dft — 朴素离散傅里叶变换",
                "dft(x)",
                [
                    ("start", "输入一维信号 x"),
                    ("process", "x → complex128；n = len(x)"),
                    ("process", "构造 k=0..n-1、t=0..n-1"),
                    ("process", "构造 DFT 矩阵\nW[k,t]=exp(-2jπkt/n)"),
                    ("process", "矩阵乘法 X = W @ x"),
                    ("end", "输出长度 n 的复数频谱"),
                ],
            ),
            diagram(
                "fft",
                "fft_recursive — 递归 Cooley-Tukey FFT",
                "fft_recursive(x)",
                [
                    node("in", "输入一维复数/实信号", "start", 0),
                    node("pow", "n 是 2 的幂？", "decision", 1),
                    node("err", "抛出 ValueError", "error", 2, 1.8),
                    node("base", "n == 1？", "decision", 2, -0.6),
                    node("ret", "返回 x（递归终止）", "end", 3, -1.9),
                    node("split", "偶序列 even=x[0::2]\n奇序列 odd=x[1::2]", "process", 3, 0.7),
                    node("rec", "递归计算 FFT(even)、FFT(odd)", "process", 4),
                    node("tw", "旋转因子\nexp(-2jπk/n)", "process", 5),
                    node("merge", "蝶形合并：\neven±factor·odd", "process", 6),
                    node("out", "输出完整频谱", "end", 7),
                ],
                [
                    edge("in", "pow"),
                    edge("pow", "err", "否"),
                    edge("pow", "base", "是"),
                    edge("base", "ret", "是"),
                    edge("base", "split", "否"),
                    edge("split", "rec"),
                    edge("rec", "tw"),
                    edge("tw", "merge"),
                    edge("merge", "out"),
                ],
            ),
            diagram(
                "fft",
                "fft_iterative — 位反转 + 迭代蝶形 FFT",
                "fft_iterative(x)",
                [
                    node("in", "输入一维信号", "start", 0),
                    node("pow", "n 是 2 的幂？", "decision", 1),
                    node("err", "抛出 ValueError", "error", 2, 1.8),
                    node("bitrev", "二进制位反转重排", "process", 2),
                    node("init", "length = 2", "process", 3),
                    node("loop", "length <= n？", "decision", 4),
                    node("stage", "逐块蝶形：\nu=x[i]，v=x[i+half]·w\nx[i]=u+v，x[i+half]=u-v", "process", 5),
                    node("next", "length = length × 2", "process", 6),
                    node("out", "输出频谱 X", "end", 7, 1.7),
                ],
                [
                    edge("in", "pow"),
                    edge("pow", "err", "否"),
                    edge("pow", "bitrev", "是"),
                    edge("bitrev", "init"),
                    edge("init", "loop"),
                    edge("loop", "stage", "是"),
                    edge("stage", "next"),
                    edge("next", "loop", "下一层", rad=-0.55,
                         from_side="right", to_side="right"),
                    edge("loop", "out", "否", rad=0.0,
                         from_side="right", to_side="right"),
                ],
            ),
            diagram(
                "fft",
                "rfft — 实信号正频率半谱",
                "rfft(x)",
                [
                    node("in", "输入实信号 x", "start", 0),
                    node("pow", "len(x) 是 2 的幂？", "decision", 1),
                    node("iter", "fft_iterative(x)", "process", 2, -1.2),
                    node("rec", "fft_recursive(x)", "process", 2, 1.2),
                    node("err", "递归版仍检查 2 的幂；\n非 2 的幂会抛 ValueError", "error", 3, 1.6),
                    node("half", "取 X[:n//2+1]\nDC 到 Nyquist", "process", 3, -1.2),
                    node("out", "输出正频率半谱", "end", 4),
                ],
                [
                    edge("in", "pow"),
                    edge("pow", "iter", "是"),
                    edge("pow", "rec", "否"),
                    edge("rec", "err"),
                    edge("iter", "half"),
                    edge("half", "out"),
                ],
            ),
            linear(
                "fft",
                "hann — 汉宁窗",
                "hann(n, sym=True)",
                [
                    ("start", "输入窗长 n、sym"),
                    ("process", "i = 0..n-1"),
                    ("process", "denom = n-1（对称）或 n（周期）"),
                    ("process", "w = 0.5 - 0.5·cos(2πi/denom)"),
                    ("end", "输出长度 n 的汉宁窗"),
                ],
            ),
            linear(
                "fft",
                "hamming — 汉明窗",
                "hamming(n, sym=True)",
                [
                    ("start", "输入窗长 n、sym"),
                    ("process", "i = 0..n-1"),
                    ("process", "denom = n-1（对称）或 n（周期）"),
                    ("process", "w = 0.54 - 0.46·cos(2πi/denom)"),
                    ("end", "输出长度 n 的汉明窗"),
                ],
            ),
            linear(
                "fft",
                "blackman — 布莱克曼窗",
                "blackman(n, sym=True)",
                [
                    ("start", "输入窗长 n、sym"),
                    ("process", "i = 0..n-1"),
                    ("process", "denom = n-1（对称）或 n（周期）"),
                    ("process", "w = 0.42 - 0.5·cos(2πi/denom)\n    + 0.08·cos(4πi/denom)"),
                    ("end", "输出长度 n 的布莱克曼窗"),
                ],
            ),
            linear(
                "fft",
                "power_spectrum — 加窗单边功率谱",
                "power_spectrum(x, fs, window='hann')",
                [
                    ("start", "输入 x、fs、window"),
                    ("process", "根据 window 选择 hann / hamming /\nblackman / 矩形窗"),
                    ("process", "xw = x × w"),
                    ("process", "X = fft_iterative(xw)"),
                    ("process", "取 DC 到 Nyquist 的 n//2+1 项"),
                    ("process", "PSD = |X|² / (fs·Σw²)"),
                    ("process", "非 DC / Nyquist 项乘 2"),
                    ("end", "输出 freqs、psd"),
                ],
            ),
        ],
    ),
    (
        "02_基础数字信号处理",
        [
            diagram(
                "basic_dsp",
                "stft — 短时傅里叶变换",
                "stft(x, fs, nperseg=256, noverlap=None, window='hann')",
                [
                    node("in", "输入 x、fs、帧长、重叠、窗", "start", 0),
                    node("default", "默认 noverlap=nperseg//2\nhop=nperseg-noverlap", "process", 1),
                    node("check", "hop>0 且\nlen(x)≥nperseg？", "decision", 2),
                    node("error", "抛出 ValueError", "error", 3, 1.3),
                    node("split", "按 hop 滑动分帧，每帧乘窗", "process", 3, -1.3),
                    node("fft", "逐帧 np.fft.rfft，拼成 S", "process", 4),
                    node("out", "输出 freqs、帧中心 t、复数 S", "end", 5),
                ],
                [
                    edge("in", "default"),
                    edge("default", "check"),
                    edge("check", "error", "否"),
                    edge("check", "split", "是"),
                    edge("split", "fft"),
                    edge("fft", "out"),
                ],
            ),
            linear(
                "basic_dsp",
                "autocorr — 自相关",
                "autocorr(x)",
                [
                    ("start", "输入一维信号 x"),
                    ("process", "nfft = 不小于 2n-1 的 2 的幂"),
                    ("process", "S = FFT(x, nfft)"),
                    ("process", "r = IFFT(|S|²).real"),
                    ("process", "取前 n 点，除以 n-lag"),
                    ("end", "输出 lag=0..n-1 的自相关"),
                ],
            ),
            linear(
                "basic_dsp",
                "cross_corr — 互相关",
                "cross_corr(x, y)",
                [
                    ("start", "输入 x、y"),
                    ("process", "n = len(x)+len(y)-1"),
                    ("process", "补零到不小于 n 的 2 的幂"),
                    ("process", "X = FFT(x)，Y = FFT(y)"),
                    ("process", "IFFT(X·conj(Y)).real"),
                    ("process", "取 full 长度并 fftshift"),
                    ("end", "输出零延时居中的互相关"),
                ],
            ),
            diagram(
                "basic_dsp",
                "welch_psd — Welch 平均周期图",
                "welch_psd(x, fs, nperseg=256, noverlap=None, window='hann')",
                [
                    node("in", "输入 x、fs、分段参数", "start", 0),
                    node("default", "默认 50% 重叠\nhop=nperseg-noverlap", "process", 1),
                    node("check", "hop > 0？", "decision", 2),
                    node("error", "抛出 ValueError", "error", 3, 1.3),
                    node("segment", "逐段加窗并计算 |rfft|²", "process", 3, -1.3),
                    node("average", "周期图累加后除以段数", "process", 4),
                    node("norm", "除以 fs·Σw²\n单边非边界乘 2", "process", 5),
                    node("out", "输出 freqs、psd", "end", 6),
                ],
                [
                    edge("in", "default"),
                    edge("default", "check"),
                    edge("check", "error", "否"),
                    edge("check", "segment", "是"),
                    edge("segment", "average"),
                    edge("average", "norm"),
                    edge("norm", "out"),
                ],
            ),
            linear(
                "basic_dsp",
                "lfilter — IIR 直接型 II 转置滤波",
                "lfilter(b, a, x)",
                [
                    ("start", "输入系数 b、a 与信号 x"),
                    ("process", "先除以 a[0] 归一化"),
                    ("process", "系数补零到相同阶数"),
                    ("process", "初始化状态寄存器 z"),
                    ("process", "逐样本计算 y[n]=b0·x[n]+z[0]"),
                    ("process", "更新状态 z 并保存 y[n]"),
                    ("end", "输出与 x 等长的滤波结果"),
                ],
            ),
            linear(
                "basic_dsp",
                "fir_filter — FIR 直接卷积",
                "fir_filter(b, x)",
                [
                    ("start", "输入 FIR 系数 b 与信号 x"),
                    ("process", "初始化 y[n]=0"),
                    ("process", "遍历输出点 i 与系数 k"),
                    ("process", "j=i-k；仅当 0≤j<n 时累加"),
                    ("process", "y[i] += b[k]·x[j]"),
                    ("end", "输出 same 长度的卷积结果"),
                ],
            ),
        ],
    ),
    (
        "03_去噪与预处理",
        [
            linear(
                "denoise",
                "detrend_demean — 去均值与线性趋势",
                "detrend_demean(x)",
                [
                    ("start", "输入一维信号 x"),
                    ("process", "x = x - mean(x)"),
                    ("process", "scipy.signal.detrend(type='linear')"),
                    ("end", "输出去直流、去趋势信号"),
                ],
            ),
            diagram(
                "denoise",
                "hampel_filter — Hampel 离群点剔除",
                "hampel_filter(x, window=5, n_sigma=3.0)",
                [
                    node("in", "输入 x、window、n_sigma", "start", 0),
                    node("copy", "y = copy(x)；half=window//2", "process", 1),
                    node("loop", "遍历内部点 i", "process", 2),
                    node("stats", "局部中位数 med + MAD", "process", 3),
                    node("test", "|x[i]-med|\n> n_sigma·1.4826·MAD？", "decision", 4),
                    node("replace", "y[i] = med", "process", 5, -1.5),
                    node("keep", "保留 x[i]", "process", 5, 1.5),
                    node("out", "输出修正后的 y", "end", 6),
                ],
                [
                    edge("in", "copy"),
                    edge("copy", "loop"),
                    edge("loop", "stats"),
                    edge("stats", "test"),
                    edge("test", "replace", "是"),
                    edge("test", "keep", "否"),
                    edge("replace", "out"),
                    edge("keep", "out"),
                ],
            ),
            linear(
                "denoise / spectral_enhance",
                "bandpass — Butterworth 零相位带通",
                "bandpass(x, fs, low, high, order=4)",
                [
                    ("start", "输入 x、fs、low、high、order"),
                    ("process", "low=max(low,1e-6)，\nhigh=min(high,fs/2-1e-6)"),
                    ("process", "频率按 Nyquist 归一化"),
                    ("process", "scipy.signal.butter(..., 'band')"),
                    ("process", "scipy.signal.filtfilt 前向+反向"),
                    ("end", "输出零相位带通信号"),
                ],
            ),
            diagram(
                "denoise",
                "denoise_svd — Hankel 矩阵 SVD 去噪",
                "denoise_svd(x, keep_components=None, max_len=2000)",
                [
                    node("in", "输入 x、保留成分数、max_len", "start", 0),
                    node("limit", "len(x) > max_len？", "decision", 1),
                    node("keep_len", "保持原长度", "process", 2, -1.3),
                    node("thin", "按 step=ceil(n/max_len) 抽稀", "process", 2, 1.3),
                    node("hankel", "构造 Hankel 轨迹矩阵", "process", 3),
                    node("svd", "SVD：H = U·diag(S)·V^T", "process", 4),
                    node("keep", "keep 默认=max(1,5%·len(S))", "process", 5),
                    node("zero", "小奇异值置 0，重建低秩矩阵", "process", 6),
                    node("diag", "反对角平均，恢复一维序列", "process", 7),
                    node("out", "输出去噪信号", "end", 8),
                ],
                [
                    edge("in", "limit"),
                    edge("limit", "thin", "是"),
                    edge("limit", "keep_len", "否"),
                    edge("keep_len", "hankel"),
                    edge("thin", "hankel"),
                    edge("hankel", "svd"),
                    edge("svd", "keep"),
                    edge("keep", "zero"),
                    edge("zero", "diag"),
                    edge("diag", "out"),
                ],
            ),
            linear(
                "denoise",
                "wavelet_denoise — 小波阈值去噪",
                "wavelet_denoise(x, wavelet='db4', level=None, mode='soft')",
                [
                    ("start", "输入 x、wavelet、level、mode"),
                    ("process", "level=None 时取最大可分解层数"),
                    ("process", "pywt.wavedec 多层分解"),
                    ("process", "由最细细节系数估计 σ"),
                    ("process", "T = σ·sqrt(2·ln n)"),
                    ("process", "保留近似；细节软/硬阈值"),
                    ("process", "pywt.waverec 重构"),
                    ("end", "裁剪到原长度并输出"),
                ],
            ),
            linear(
                "denoise",
                "ssa — 奇异谱分析",
                "ssa(x, window_len=None, n_components=None)",
                [
                    ("start", "输入 x、窗长、成分数"),
                    ("process", "构造轨迹矩阵 X[L,K]"),
                    ("process", "SVD：X = U·diag(S)·V^T"),
                    ("process", "按奇异值构造秩一成分"),
                    ("process", "每个成分做对角平均"),
                    ("process", "所选成分求和重建"),
                    ("end", "输出 components、reconstructed"),
                ],
            ),
        ],
    ),
    (
        "04_谱增强与解调",
        [
            linear(
                "spectral_enhance",
                "hilbert_envelope — Hilbert 包络",
                "hilbert_envelope(x)",
                [
                    ("start", "输入一维实信号 x"),
                    ("process", "scipy.signal.hilbert 构造解析信号"),
                    ("process", "env = |解析信号|"),
                    ("end", "输出非负瞬时幅值包络"),
                ],
            ),
            diagram(
                "spectral_enhance",
                "envelope_spectrum — 包络谱",
                "envelope_spectrum(x, fs, low=None, high=None)",
                [
                    node("in", "输入 x、fs、low、high", "start", 0),
                    node("has", "low 与 high 均给定？", "decision", 1),
                    node("raw", "直接使用原信号", "process", 2, 1.3),
                    node("bp", "先做 Butterworth 带通", "process", 2, -1.3),
                    node("env", "Hilbert 包络", "process", 3),
                    node("mean", "包络去均值", "process", 4),
                    node("fft", "|rfft(env)|", "process", 5),
                    node("out", "输出 freqs、spec", "end", 6),
                ],
                [
                    edge("in", "has"),
                    edge("has", "bp", "是"),
                    edge("has", "raw", "否"),
                    edge("bp", "env"),
                    edge("raw", "env"),
                    edge("env", "mean"),
                    edge("mean", "fft"),
                    edge("fft", "out"),
                ],
            ),
            linear(
                "spectral_enhance",
                "real_cepstrum — 实倒谱",
                "real_cepstrum(x)",
                [
                    ("start", "输入一维信号 x"),
                    ("process", "X = rfft(x)"),
                    ("process", "log(|X| + 1e-12)"),
                    ("process", "irfft 得到倒谱"),
                    ("end", "输出与 x 等长的实倒谱"),
                ],
            ),
            diagram(
                "spectral_enhance",
                "select_band_by_envelope_kurtosis — 包络峭度选带",
                "select_band_by_envelope_kurtosis(x, fs, low, high, "
                "n_bands=8, bandwidth=None)",
                [
                    node("in", "输入 x、扫描范围与候选数", "start", 0),
                    node("center", "生成 n_bands 个候选中心", "process", 1),
                    node("loop", "对每个候选中心重复", "process", 2),
                    node("bp", "候选带 Butterworth 带通", "process", 3),
                    node("env", "Hilbert 包络", "process", 4),
                    node("k", "计算包络峭度", "process", 5),
                    node("best", "若高于当前最大值，\n更新最佳带通信号与峭度", "process", 6),
                    node("finish", "所有候选处理完成，取最大峭度带", "process", 7),
                    node("out", "返回最佳带通信号", "end", 8),
                ],
                [
                    edge("in", "center"),
                    edge("center", "loop"),
                    edge("loop", "bp", "逐带"),
                    edge("bp", "env"),
                    edge("env", "k"),
                    edge("k", "best"),
                    edge("best", "finish"),
                    edge("finish", "out"),
                ],
            ),
            diagram(
                "spectral_enhance",
                "fast_kurtogram — 简化 Fast Kurtogram",
                "fast_kurtogram(x, fs, n_levels=4, low=None, high=None)",
                [
                    node("in", "输入 x、fs、层数与扫描范围", "start", 0),
                    node("range", "默认范围：0.02fs 到 fs/2-1", "process", 1),
                    node("levels", "遍历 level=0..n_levels-1", "process", 2),
                    node("edges", "用 geomspace 分成 2^level 个频带", "process", 3),
                    node("band", "逐带通滤波 + Hilbert 包络", "process", 4),
                    node("kurt", "计算每个候选带的包络峭度", "process", 5),
                    node("max", "选择峭度最大的频带", "process", 6),
                    node("out", "输出 center/band/low/high/\nkurtosis/bands", "end", 7),
                ],
                [
                    edge("in", "range"),
                    edge("range", "levels"),
                    edge("levels", "edges"),
                    edge("edges", "band"),
                    edge("band", "kurt"),
                    edge("kurt", "max"),
                    edge("max", "out"),
                ],
            ),
        ],
    ),
    (
        "05_分解与时频",
        [
            diagram(
                "decompose",
                "emd_decompose — EMD / EEMD / CEEMDAN",
                "emd_decompose(x, method='emd', select='max_kurtosis')",
                [
                    node("in", "输入 x、method、select", "start", 0),
                    node("choose", "method？", "decision", 1),
                    node("emd", "PyEMD.EMD", "process", 2, -1.8),
                    node("eemd", "PyEMD.EEMD", "process", 2, 0.0),
                    node("ceemdan", "PyEMD.CEEMDAN", "process", 2, 1.8),
                    node("imfs", "得到 IMF 二维数组", "process", 3),
                    node("select", "select == max_kurtosis？", "decision", 4),
                    node("one", "返回峭度最大的单条 IMF", "end", 5, -1.4),
                    node("all", "返回全部 IMF", "end", 5, 1.4),
                ],
                [
                    edge("in", "choose"),
                    edge("choose", "emd", "emd"),
                    edge("choose", "eemd", "eemd"),
                    edge("choose", "ceemdan", "ceemdan"),
                    edge("emd", "imfs"),
                    edge("eemd", "imfs"),
                    edge("ceemdan", "imfs"),
                    edge("imfs", "select"),
                    edge("select", "one", "是"),
                    edge("select", "all", "否"),
                ],
            ),
            diagram(
                "decompose",
                "vmd_component — VMD 最大峭度模态",
                "vmd_component(x, fs, K=4, alpha=2000, tau=0.0, "
                "DC=0, init=1, tol=1e-7)",
                [
                    node("in", "输入 x 与 VMD 参数", "start", 0),
                    node("available", "vmdpy 可用？", "decision", 1),
                    node("error", "抛出 RuntimeError", "error", 2, 1.3),
                    node("vmd", "VMD(x, alpha, tau, K,\nDC, init, tol)", "process", 2, -1.3),
                    node("modes", "得到 K 个模态 u", "process", 3),
                    node("kurtosis", "计算每个模态的峭度", "process", 4),
                    node("out", "返回峭度最大的模态", "end", 5),
                ],
                [
                    edge("in", "available"),
                    edge("available", "error", "否"),
                    edge("available", "vmd", "是"),
                    edge("vmd", "modes"),
                    edge("modes", "kurtosis"),
                    edge("kurtosis", "out"),
                ],
            ),
            linear(
                "decompose",
                "cwt_scalogram — 连续小波尺度图",
                "cwt_scalogram(x, fs, wavelet='morl', max_scale=128)",
                [
                    ("start", "输入 x、fs、wavelet、max_scale"),
                    ("process", "scales = 1..max_scale-1"),
                    ("process", "pywt.cwt(..., sampling_period=1/fs)"),
                    ("process", "得到系数矩阵与尺度频率"),
                    ("end", "输出 coef、freqs"),
                ],
            ),
            diagram(
                "decompose",
                "ewt — 经验小波变换",
                "ewt(x, fs, N=None, gamma=None)",
                [
                    node("in", "输入 x、fs、N、gamma", "start", 0),
                    node("fft", "FFT 幅值谱 + 归一化角频率", "process", 1),
                    node("peaks", "查找谱峰；N 限制最大峰值数", "process", 2),
                    node("has", "存在谱峰？", "decision", 3),
                    node("single", "整段信号作为单模态返回", "end", 4, 1.7),
                    node("bounds", "相邻峰中点作为频带边界", "process", 4, -0.6),
                    node("gamma", "自适应或用户 gamma（≤0.45）", "process", 5),
                    node("filters", "Meyer 尺度函数 + 经验小波", "process", 6),
                    node("modes", "频谱相乘后 irfft", "process", 7),
                    node("out", "输出 modes、boundaries_hz", "end", 8),
                ],
                [
                    edge("in", "fft"),
                    edge("fft", "peaks"),
                    edge("peaks", "has"),
                    edge("has", "single", "否"),
                    edge("has", "bounds", "是"),
                    edge("bounds", "gamma"),
                    edge("gamma", "filters"),
                    edge("filters", "modes"),
                    edge("modes", "out"),
                ],
            ),
            diagram(
                "decompose",
                "sst — 同步压缩变换",
                "sst(x, fs, wavelet='morl', max_scale=128, n_freqs=None)",
                [
                    node("in", "输入 x、fs、小波与尺度", "start", 0),
                    node("cwt", "CWT 得到 W(a,b)", "process", 1),
                    node("phase", "沿时间展开相位并求梯度", "process", 2),
                    node("inst", "换算瞬时频率 f(a,b)", "process", 3),
                    node("bins", "构造 [0, fs/2] 频率 bin", "process", 4),
                    node("scatter", "把 |W| 累加到 f 对应 bin", "process", 5),
                    node("out", "输出 Tx、freqs、t", "end", 6),
                ],
                [
                    edge("in", "cwt"),
                    edge("cwt", "phase"),
                    edge("phase", "inst"),
                    edge("inst", "bins"),
                    edge("bins", "scatter"),
                    edge("scatter", "out"),
                ],
            ),
        ],
    ),
    (
        "06_阶比与插值",
        [
            linear(
                "order_analysis",
                "angular_resample — 角域重采样",
                "angular_resample(x, fs, rpm)",
                [
                    ("start", "输入 x、fs、rpm（标量或数组）"),
                    ("process", "标量 rpm 扩展为等长常数组"),
                    ("process", "fr = rpm/60；累计转数 phase"),
                    ("process", "spr = max(8, round(fs/mean(fr)))"),
                    ("process", "构造每转 spr 点的角度网格"),
                    ("process", "累计转数 → 原始样本索引"),
                    ("process", "对原信号线性插值"),
                    ("end", "输出角域信号、samples_per_rev"),
                ],
            ),
            linear(
                "order_analysis",
                "order_spectrum — 阶次谱",
                "order_spectrum(x, fs, rpm)",
                [
                    ("start", "输入 x、fs、rpm"),
                    ("process", "angular_resample 角域重采样"),
                    ("process", "对等角度信号做 rfft"),
                    ("process", "阶次轴 = rfftfreq × spr"),
                    ("end", "输出 orders、spec"),
                ],
            ),
            diagram(
                "interp",
                "linear_interp — 线性插值",
                "linear_interp(xp, fp, x)",
                [
                    node("in", "输入已知点 xp、fp 与查询点 x", "start", 0),
                    node("len", "len(xp) == len(fp)？", "decision", 1),
                    node("err", "抛 ValueError", "error", 2, 1.7),
                    node("enough", "len(xp) ≥ 2？", "decision", 2),
                    node("short", "单点取 fp[0]；\n空序列取 NaN", "end", 3, 1.7),
                    node("idx", "searchsorted 定位区间", "process", 3, -0.7),
                    node("line", "按斜率计算线性插值", "process", 4),
                    node("clip", "边界外取端点值", "process", 5),
                    node("out", "输出插值结果", "end", 6),
                ],
                [
                    edge("in", "len"),
                    edge("len", "err", "否"),
                    edge("len", "enough", "是"),
                    edge("enough", "short", "否"),
                    edge("enough", "idx", "是"),
                    edge("idx", "line"),
                    edge("line", "clip"),
                    edge("clip", "out"),
                ],
            ),
            diagram(
                "interp",
                "natural_cubic_spline — 自然三次样条",
                "natural_cubic_spline(xp, fp, x)",
                [
                    node("in", "输入 xp、fp、x", "start", 0),
                    node("n", "点数 n < 3？", "decision", 1),
                    node("linear", "退化为 linear_interp", "end", 2, 1.7),
                    node("inc", "xp 严格递增？", "decision", 2, -0.5),
                    node("err", "抛 ValueError", "error", 3, 1.7),
                    node("tri", "构造三对角方程", "process", 3, -0.5),
                    node("thomas", "Thomas 算法求二阶导数 M", "process", 4),
                    node("coef", "计算 a、b、c、d 三次系数", "process", 5),
                    node("out", "输出样条插值结果", "end", 6),
                ],
                [
                    edge("in", "n"),
                    edge("n", "linear", "是"),
                    edge("n", "inc", "否"),
                    edge("inc", "err", "否"),
                    edge("inc", "tri", "是"),
                    edge("tri", "thomas"),
                    edge("thomas", "coef"),
                    edge("coef", "out"),
                ],
            ),
        ],
    ),
    (
        "07_峰值与流水线",
        [
            diagram(
                "peak_detect",
                "find_peaks — 局部极大值检测",
                "find_peaks(x, height=None, distance=1)",
                [
                    node("in", "输入 x、height、distance", "start", 0),
                    node("short", "len(x) < 3？", "decision", 1),
                    node("empty", "返回空索引数组", "end", 2, 1.7),
                    node("scan", "扫描左升右降候选峰", "process", 2, -0.5),
                    node("plateau", "平台顶取中心位置", "process", 3),
                    node("h", "height 过滤", "process", 4),
                    node("d", "distance>1？", "decision", 5),
                    node("no_filter", "跳过间距过滤", "process", 6, -1.3),
                    node("greedy", "按峰高降序贪心保留", "process", 6, 1.3),
                    node("sort", "峰索引升序排列", "process", 7),
                    node("out", "输出峰值索引", "end", 8),
                ],
                [
                    edge("in", "short"),
                    edge("short", "empty", "是"),
                    edge("short", "scan", "否"),
                    edge("scan", "plateau"),
                    edge("plateau", "h"),
                    edge("h", "d"),
                    edge("d", "greedy", "是"),
                    edge("d", "no_filter", "否"),
                    edge("greedy", "sort"),
                    edge("no_filter", "sort"),
                    edge("sort", "out"),
                ],
            ),
            linear(
                "pipeline",
                "read_meta — 读取 CSV 元信息",
                "read_meta(path)",
                [
                    ("start", "输入 CSV 路径"),
                    ("process", "UTF-8 读取前 3 行"),
                    ("process", "第 1 行解析 fs 与起始时间"),
                    ("process", "第 2 行解析通道信息"),
                    ("process", "第 3 行读取列名"),
                    ("end", "输出 meta dict"),
                ],
            ),
            linear(
                "pipeline",
                "load_signal — 读取信号列",
                "load_signal(path, max_rows=None)",
                [
                    ("start", "输入路径与最大读取行数"),
                    ("process", "pandas 跳过前 3 行、无表头"),
                    ("process", "仅读取第 2 列"),
                    ("process", "dtype=float32"),
                    ("process", "转成一维 NumPy 数组"),
                    ("end", "输出信号"),
                ],
            ),
            diagram(
                "pipeline",
                "decimate — 整倍抽取降采样",
                "decimate(x, fs, target_fs)",
                [
                    node("in", "输入 x、fs、target_fs", "start", 0),
                    node("fs", "fs <= target_fs？", "decision", 1),
                    node("raw", "原样返回 x、fs", "end", 2, 1.7),
                    node("q", "q=round(fs/target_fs)", "process", 2, -0.5),
                    node("q1", "q <= 1？", "decision", 3, -0.5),
                    node("raw2", "原样返回", "end", 4, 1.7),
                    node("fir", "FIR 抗混叠 + zero_phase 抽取", "process", 4, -0.5),
                    node("out", "输出 float32 信号、fs/q", "end", 5),
                ],
                [
                    edge("in", "fs"),
                    edge("fs", "raw", "是"),
                    edge("fs", "q", "否"),
                    edge("q", "q1"),
                    edge("q1", "raw2", "是"),
                    edge("q1", "fir", "否"),
                    edge("fir", "out"),
                ],
            ),
            diagram(
                "pipeline",
                "report_peaks — 主要谱峰打印",
                "report_peaks(freqs, mag, label, min_prom_db=20.0, "
                "distance_hz=100.0, n_top=12)",
                [
                    node("in", "输入 freqs、mag 与峰参数", "start", 0),
                    node("db", "转相对最大峰 dB：\n10log10(mag/max(mag)+1e-30)", "process", 1),
                    node("bins", "频率间隔换算为最小样本间隔", "process", 2),
                    node("find", "scipy.find_peaks\n(prominence, distance)", "process", 3),
                    node("found", "找到峰？", "decision", 4),
                    node("none", "打印无峰并返回", "error", 5, 1.3),
                    node("sort", "按 dB 从高到低排序", "process", 5, -1.3),
                    node("out", "打印前 n_top 个峰", "end", 6),
                ],
                [
                    edge("in", "db"),
                    edge("db", "bins"),
                    edge("bins", "find"),
                    edge("find", "found"),
                    edge("found", "none", "否"),
                    edge("found", "sort", "是"),
                    edge("sort", "out"),
                ],
            ),
            linear(
                "pipeline",
                "band_power_summary — 四频带能量占比",
                "band_power_summary(f, p)",
                [
                    ("start", "输入频率轴 f 与功率谱 p"),
                    ("process", "total = trapz(p,f)"),
                    ("process", "频带：0-1k、1k-10k、\n10k-100k、100k-500kHz"),
                    ("process", "逐带 trapz 积分"),
                    ("process", "除以 total；total≤0 时取 0"),
                    ("end", "打印四段能量占比"),
                ],
            ),
            diagram(
                "pipeline",
                "analyze — 单文件完整分析流水线",
                "analyze(path, outdir, seg_sec=None, decimate_fs=None, "
                "max_rows=None, cep_max_ms=50.0)",
                [
                    node("in", "输入 CSV 路径与输出目录", "start", 0),
                    node("read", "read_meta + load_signal", "process", 1),
                    node("cut", "可选截取前 seg_sec 秒", "process", 2),
                    node("dec", "可选 decimate 到目标采样率", "process", 3),
                    node("detr", "detrend_demean", "process", 4),
                    node("parallel", "并行计算\nWelch PSD｜Hilbert 包络谱\n包络平方实倒谱", "process", 5),
                    node("kg", "限带 Kurtogram 5 层扫描", "process", 6),
                    node("report", "谱峰与四频带能量摘要", "process", 7),
                    node("figure", "绘制 3×2 图", "process", 8),
                    node("out", "保存 outdir/<文件名>.png", "end", 9),
                ],
                [
                    edge("in", "read"),
                    edge("read", "cut"),
                    edge("cut", "dec"),
                    edge("dec", "detr"),
                    edge("detr", "parallel"),
                    edge("detr", "kg"),
                    edge("parallel", "report"),
                    edge("kg", "report"),
                    edge("report", "figure"),
                    edge("figure", "out"),
                ],
            ),
        ],
    ),
]


def display_width(text):
    """估算一行文本在等宽视觉上的宽度。"""
    return sum(2 if ord(ch) > 127 else 1 for ch in text)


def wrap_cn(text, max_width=50):
    """按中英文视觉宽度换行，保留手工换行。"""
    output = []
    for paragraph in text.split("\n"):
        if not paragraph:
            output.append("")
            continue
        line = ""
        for ch in paragraph:
            if display_width(line + ch) > max_width:
                output.append(line)
                line = ch
            else:
                line += ch
        output.append(line)
    return "\n".join(output)


def node_bounds(item):
    """返回节点中心与尺寸。"""
    kind = item["kind"]
    rank_count = item.get("_rank_count", 1)
    if rank_count >= 3:
        width = 2.50
    elif rank_count == 2:
        width = 3.15
    else:
        width = 5.6
    height = 0.86
    if kind == "decision":
        width, height = min(4.30, width + 0.30), 1.28
    lines = wrap_cn(item["label"]).count("\n") + 1
    if lines >= 3:
        height = max(height, 1.04)
    if lines >= 4:
        height = 1.20
    return width, height


def draw_node(ax, item, center):
    """绘制一个流程图节点。"""
    style = NODE_STYLE[item["kind"]]
    width, height = node_bounds(item)
    x, y = center
    shape = style["shape"]

    if shape == "diamond":
        points = [
            (x, y + height / 2),
            (x + width / 2, y),
            (x, y - height / 2),
            (x - width / 2, y),
        ]
        patch = Polygon(points, closed=True, facecolor=style["face"],
                        edgecolor=style["edge"], linewidth=1.4, zorder=3)
        ax.add_patch(patch)
        text = wrap_cn(item["label"], 34)
        font_size = 11.0
    elif shape == "parallelogram":
        skew = 0.28
        points = [
            (x - width / 2 + skew, y + height / 2),
            (x + width / 2, y + height / 2),
            (x + width / 2 - skew, y - height / 2),
            (x - width / 2, y - height / 2),
        ]
        patch = Polygon(points, closed=True, facecolor=style["face"],
                        edgecolor=style["edge"], linewidth=1.3, zorder=3)
        ax.add_patch(patch)
        text = wrap_cn(item["label"])
        font_size = 11.2
    else:
        rounding = height / 2 if shape == "stadium" else 0.16
        patch = FancyBboxPatch(
            (x - width / 2, y - height / 2),
            width,
            height,
            boxstyle="round,pad=0.025,rounding_size=%.3f" % rounding,
            facecolor=style["face"],
            edgecolor=style["edge"],
            linewidth=1.35,
            zorder=3,
        )
        ax.add_patch(patch)
        text = wrap_cn(item["label"])
        font_size = 11.2

    patch.set_path_effects([
        SimplePatchShadow(offset=(1.2, -1.2), alpha=0.14),
        Normal(),
    ])

    ax.text(
        x,
        y,
        text,
        ha="center",
        va="center",
        fontsize=font_size,
        color="#1f2933",
        zorder=4,
        linespacing=1.15,
    )


def side_point(center, width, height, side):
    """返回从节点某一边离开/进入的连接点。"""
    x, y = center
    if side == "top":
        return x, y + height / 2 + 0.02
    if side == "bottom":
        return x, y - height / 2 - 0.02
    if side == "left":
        return x - width / 2 - 0.02, y
    if side == "right":
        return x + width / 2 + 0.02, y
    raise ValueError("未知连接边：%s" % side)


def draw_arrow(ax, source, target, item):
    """绘制有向边和可选标签。"""
    sw, sh = node_bounds(source)
    tw, th = node_bounds(target)
    p1 = side_point((source["_layout_col"], source["_layout_y"]), sw, sh,
                    item["from_side"])
    p2 = side_point((target["_layout_col"], target["_layout_y"]), tw, th,
                    item["to_side"])
    arrow = FancyArrowPatch(
        p1,
        p2,
        arrowstyle="-|>",
        mutation_scale=12,
        linewidth=1.25,
        linestyle=item["style"],
        color="#596273",
        connectionstyle="arc3,rad=%.3f" % item["rad"],
        shrinkA=1,
        shrinkB=1,
        zorder=2,
    )
    ax.add_patch(arrow)
    if item["label"]:
        mx = 0.52 * p1[0] + 0.48 * p2[0]
        my = 0.52 * p1[1] + 0.48 * p2[1]
        ax.text(
            mx + 0.08,
            my,
            item["label"],
            ha="left",
            va="center",
            fontsize=9.4,
            color="#6b7280",
            bbox=dict(facecolor="white", edgecolor="none", pad=0.8, alpha=0.86),
            zorder=5,
        )


def build_layout(spec):
    """按每一行的实际节点宽度自动分配位置，并检查同排重叠。"""
    rank_map = {}
    for item in spec["nodes"]:
        rank_map.setdefault(item["rank"], []).append(item)

    for rank, same_rank in rank_map.items():
        same_rank = sorted(
            enumerate(same_rank),
            key=lambda pair: (pair[1]["col"], pair[0]),
        )
        rank_nodes = [item for _, item in same_rank]
        for item in rank_nodes:
            item["_rank_count"] = len(rank_nodes)

        widths = [node_bounds(item)[0] for item in rank_nodes]
        gap = 0.70
        total_width = sum(widths) + gap * max(0, len(widths) - 1)
        x_cursor = -total_width / 2.0
        for item, width in zip(rank_nodes, widths):
            item["_layout_col"] = x_cursor + width / 2.0
            x_cursor += width + gap

    # 同一排节点的包围盒至少保留 0.60 的空白，避免视觉粘连。
    for same_rank in rank_map.values():
        ordered = sorted(same_rank, key=lambda item: item["_layout_col"])
        for left, right in zip(ordered[:-1], ordered[1:]):
            lw, _ = node_bounds(left)
            rw, _ = node_bounds(right)
            clear = (
                right["_layout_col"] - rw / 2.0
                - (left["_layout_col"] + lw / 2.0)
            )
            if clear < 0.60 - 1e-6:
                raise RuntimeError(
                    "流程图 %s 第 %d 行节点间距不足：%.3f"
                    % (spec["title"], left["rank"], clear)
                )


def render_diagram(spec, out_dir):
    """渲染一张流程图并保存 PNG、SVG。"""
    ranks = max(item["rank"] for item in spec["nodes"]) + 1
    rank_step = 1.26
    fig_height = max(7.4, 2.25 + ranks * 1.18)
    fig_width = 11.8 if ranks < 8 else 12.4
    fig, ax = plt.subplots(figsize=(fig_width, fig_height))
    fig.patch.set_facecolor("#ffffff")
    ax.set_facecolor("#ffffff")

    build_layout(spec)
    for item in spec["nodes"]:
        item["_layout_y"] = -item["rank"] * rank_step

    max_half_width = max(
        abs(item["_layout_col"]) + node_bounds(item)[0] / 2.0
        for item in spec["nodes"]
    )
    x_limit = max(4.6, max_half_width + 0.38)
    ax.set_xlim(-x_limit, x_limit)
    ax.set_ylim(-(ranks - 1) * rank_step - 0.72, 0.86)
    ax.axis("off")

    node_map = {item["id"]: item for item in spec["nodes"]}
    for item in spec["nodes"]:
        draw_node(ax, item, (item["_layout_col"], item["_layout_y"]))
    for item in spec["edges"]:
        draw_arrow(ax, node_map[item["source"]], node_map[item["target"]], item)

    title = spec["title"]
    signature = spec["signature"]
    fig.suptitle(
        title,
        x=0.5,
        y=0.985,
        ha="center",
        va="top",
        fontsize=17.5,
        fontweight="normal",
        color="#18212b",
    )
    fig.text(
        0.5,
        0.952,
        signature,
        ha="center",
        va="top",
        fontsize=10.0,
        family="Consolas",
        color="#596273",
    )

    safe_title = (
        title.split(" — ")[0]
        .replace("/", "-")
        .replace("\\", "-")
        .replace(" ", "_")
    )
    if safe_title == "放散7_完整分析流水线":
        safe_title = "00_完整分析流水线"
    png_path = out_dir / (safe_title + ".png")
    svg_path = out_dir / (safe_title + ".svg")
    fig.savefig(
        str(png_path),
        dpi=180,
        bbox_inches="tight",
        pad_inches=0.16,
        facecolor=fig.get_facecolor(),
    )
    fig.savefig(
        str(svg_path),
        bbox_inches="tight",
        pad_inches=0.16,
        facecolor=fig.get_facecolor(),
    )
    plt.close(fig)
    trim_white_png(png_path)
    return png_path, svg_path


def trim_white_png(path, padding=28):
    """裁掉 PNG 外围纯白区域，让插入报告后的图更紧凑。"""
    with Image.open(str(path)) as image:
        rgb = image.convert("RGB")
        background = Image.new("RGB", rgb.size, "white")
        bbox = ImageChops.difference(rgb, background).getbbox()
        if bbox:
            left = max(0, bbox[0] - padding)
            top = max(0, bbox[1] - padding)
            right = min(rgb.size[0], bbox[2] + padding)
            bottom = min(rgb.size[1], bbox[3] + padding)
            rgb.crop((left, top, right, bottom)).save(str(path))


def write_index(all_items):
    """生成按模块分类的流程图索引。"""
    lines = [
        "# vibroacoustic 算法流程图",
        "",
        "本目录由 `generate_algorithm_flowcharts.py` 自动生成。每张图包含 ",
        "PNG 与 SVG 两种格式；PNG 可直接插入 Word/PPT，SVG 可继续编辑。",
        "参数类型和取值范围以源码 docstring 为准。",
        "",
        "完整技术报告：",
        "",
        "- [算法流程与实现说明合集.pdf](算法流程与实现说明合集.pdf)",
        "- [算法流程与实现说明.md](算法流程与实现说明.md)",
        "- [纯流程图合集.pdf](算法流程图合集.pdf)",
        "",
        "`bandpass` 在 `denoise.py` 与 `spectral_enhance.py` 中实现相同，",
        "因此只绘制一张流程图，覆盖两处调用的算法。",
        "",
    ]
    for group_name, records in all_items:
        lines.extend(["## %s" % group_name, ""])
        for module, title, png_path, svg_path, _, _ in records:
            lines.append(
                "- [%s](%s) · [SVG](%s)"
                % (
                    title,
                    png_path.relative_to(OUT_ROOT).as_posix(),
                    svg_path.relative_to(OUT_ROOT).as_posix(),
                )
            )
        lines.append("")
    (OUT_ROOT / "README.md").write_text("\n".join(lines), encoding="utf-8")


def write_manifest(all_items):
    """写入接口覆盖清单 CSV 和报告生成所需的 JSON 元数据。"""
    lines = [
        "序号,模块,流程图,PNG,SVG",
    ]
    metadata = []
    index = 0
    for group_name, records in all_items:
        for module, title, png_path, svg_path, signature, steps in records:
            index += 1
            lines.append(
                "%d,%s,%s,%s,%s"
                % (
                    index,
                    module,
                    title,
                    png_path.relative_to(OUT_ROOT).as_posix(),
                    svg_path.relative_to(OUT_ROOT).as_posix(),
                )
            )
            metadata.append(
                {
                    "group": group_name,
                    "module": module,
                    "title": title,
                    "name": title.split(" — ")[0],
                    "png": png_path.relative_to(OUT_ROOT).as_posix(),
                    "svg": svg_path.relative_to(OUT_ROOT).as_posix(),
                    "signature": signature,
                    "steps": steps,
                }
            )
    (OUT_ROOT / "接口覆盖清单.csv").write_text(
        "\n".join(lines), encoding="utf-8-sig"
    )
    (OUT_ROOT / "流程图元数据.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def write_pdf(all_items):
    """把全部流程图按顺序合并为一个 A4 竖版 PDF。"""
    pdf_path = OUT_ROOT / "算法流程图合集.pdf"
    with PdfPages(str(pdf_path)) as pdf:
        for _, records in all_items:
            for _, title, png_path, _, _, _ in records:
                with Image.open(str(png_path)) as image:
                    fig = plt.figure(figsize=(8.27, 11.69))
                    ax = fig.add_axes([0.035, 0.025, 0.93, 0.95])
                    ax.imshow(image)
                    ax.set_aspect("equal")
                    ax.set_axis_off()
                    pdf.savefig(fig, facecolor="white")
                    plt.close(fig)
    return pdf_path


def main():
    plt.rcParams["font.sans-serif"] = [
        "Microsoft YaHei",
        "SimHei",
        "DengXian",
        "DejaVu Sans",
    ]
    plt.rcParams["axes.unicode_minus"] = False
    OUT_ROOT.mkdir(parents=True, exist_ok=True)

    rendered = []
    for group_name, diagrams in DIAGRAM_GROUPS:
        out_dir = OUT_ROOT / group_name
        out_dir.mkdir(parents=True, exist_ok=True)
        group_records = []
        for spec in diagrams:
            png_path, svg_path = render_diagram(spec, out_dir)
            steps = [
                {
                    "kind": item["kind"],
                    "label": item["label"],
                }
                for item in spec["nodes"]
            ]
            group_records.append(
                (
                    spec["module"],
                    spec["title"],
                    png_path,
                    svg_path,
                    spec["signature"],
                    steps,
                )
            )
            print("已生成：%s" % png_path)
        rendered.append((group_name, group_records))

    write_index(rendered)
    write_manifest(rendered)
    pdf_path = write_pdf(rendered)
    count = sum(len(records) for _, records in rendered)
    print("\n完成：%d 张流程图" % count)
    print("索引：%s" % (OUT_ROOT / "README.md"))
    print("合集：%s" % pdf_path)


if __name__ == "__main__":
    main()
