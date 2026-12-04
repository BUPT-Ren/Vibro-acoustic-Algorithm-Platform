# -*- coding: utf-8 -*-
"""26 维信号特征提取（时域 12 + 频域 9 + 包络谱 4 + 样本熵 1）。

用于把一段声振信号压缩成定长特征向量，供后续分类/诊断使用。
核心依赖 numpy / scipy，不依赖机器学习库。
"""
import os
import sys

import numpy as np
from scipy.stats import kurtosis, skew

try:
    from .basic_dsp import welch_psd
    from .denoise import detrend_demean
    from .spectral_enhance import envelope_spectrum
except ImportError:  # 允许直接运行 python vibroacoustic/features.py
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from vibroacoustic.basic_dsp import welch_psd
    from vibroacoustic.denoise import detrend_demean
    from vibroacoustic.spectral_enhance import envelope_spectrum


FEATURE_NAMES = [
    # 时域 12
    "mean", "std", "rms", "peak", "ptp", "variance",
    "skewness", "kurtosis", "crest_factor", "shape_factor",
    "impulse_factor", "clearance_factor",
    # 频域 9
    "spectral_centroid", "spectral_spread", "spectral_skewness",
    "spectral_kurtosis", "spectral_rolloff", "spectral_flatness",
    "dominant_freq", "dominant_amp", "spectral_entropy",
    # 包络谱 4
    "env_peak_freq", "env_peak_amp", "env_centroid", "env_crest",
    # 样本熵 1
    "sample_entropy",
]


def _safe(v):
    """把 NaN / inf 转成 0，避免特征表出现脏值。"""
    v = float(v)
    return v if np.isfinite(v) else 0.0


def sample_entropy(x, m=2, r=None, max_len=1024):
    """样本熵（Sample Entropy）。

    Parameters
    ----------
    x : array_like
        一维信号。
    m : int, optional
        模板长度，默认 2。
    r : float or None, optional
        容差；None 时取 0.2 倍标准差。
    max_len : int, optional
        最多使用的点数（控制 O(N^2) 计算量），默认 1024。

    Returns
    -------
    float
        样本熵；信号过短或无法匹配时返回 0。
    """
    x = np.asarray(x, dtype=np.float64).ravel()[:max_len]
    n = len(x)
    if n < m + 2:
        return 0.0
    if r is None:
        r = 0.2 * np.std(x)
    if not np.isfinite(r) or r <= 0:
        return 0.0

    def _count(mm):
        length = n - mm + 1
        templates = np.array([x[i:i + mm] for i in range(length)])
        dist = np.max(np.abs(templates[:, None, :] - templates[None, :, :]), axis=2)
        return int(np.sum(dist < r) - length)  # 去掉对角线自匹配

    b = _count(m)
    a = _count(m + 1)
    if a <= 0 or b <= 0:
        return 0.0
    return float(-np.log(a / b))


def extract_features(x, fs):
    """提取 26 维特征。

    时域特征在原始信号上计算；频域与包络谱特征在去直流/去趋势后的信号上计算。

    Parameters
    ----------
    x : array_like
        一维信号。
    fs : float
        采样率，单位 Hz。

    Returns
    -------
    dict
        键为 ``FEATURE_NAMES`` 中的 26 个特征名。
    """
    x = np.asarray(x, dtype=np.float64).ravel()
    fs = float(fs)
    n = len(x)
    if n < 16:
        raise ValueError("信号长度不足，至少需要 16 个点")

    # ---------------- 时域 12 ----------------
    mean_v = np.mean(x)
    std_v = np.std(x)
    rms_v = np.sqrt(np.mean(x ** 2))
    peak_v = np.max(np.abs(x))
    ptp_v = np.ptp(x)
    var_v = np.var(x)
    skew_v = float(skew(x))
    kurt_v = float(kurtosis(x, fisher=True))
    mean_abs = np.mean(np.abs(x))
    root_mean_sqrt = np.mean(np.sqrt(np.abs(x)))
    crest_v = peak_v / rms_v if rms_v > 0 else 0.0
    shape_v = rms_v / mean_abs if mean_abs > 0 else 0.0
    impulse_v = peak_v / mean_abs if mean_abs > 0 else 0.0
    clearance_v = peak_v / (root_mean_sqrt ** 2) if root_mean_sqrt > 0 else 0.0

    # 频域与包络谱使用去直流/去趋势信号
    xd = detrend_demean(x)

    # ---------------- 频域 9 ----------------
    nperseg = min(len(xd), 2 ** 14)
    f, p = welch_psd(xd, fs, nperseg=nperseg)
    p = np.maximum(np.asarray(p, dtype=np.float64), 0.0)
    total = np.sum(p)
    eps = 1e-30
    if total > 0:
        pn = p / total
        centroid = float(np.sum(f * pn))
        spread = float(np.sqrt(np.sum(((f - centroid) ** 2) * pn)))
        spec_skew = float(np.sum(((f - centroid) ** 3) * pn) / (spread ** 3)) if spread > 0 else 0.0
        spec_kurt = float(np.sum(((f - centroid) ** 4) * pn) / (spread ** 4)) if spread > 0 else 0.0
        cum = np.cumsum(pn)
        rolloff = float(f[int(np.searchsorted(cum, 0.85))]) if len(f) else 0.0
        flatness = float(np.exp(np.mean(np.log(p + eps))) / (np.mean(p) + eps))
        ent = float(-np.sum(pn * np.log(pn + eps)) / np.log(len(pn))) if len(pn) > 1 else 0.0
    else:
        centroid = spread = spec_skew = spec_kurt = rolloff = flatness = ent = 0.0
    dom_idx = int(np.argmax(p)) if len(p) else 0
    dom_freq = float(f[dom_idx]) if len(f) else 0.0
    dom_amp = float(p[dom_idx]) if len(p) else 0.0

    # ---------------- 包络谱 4 ----------------
    fe, es = envelope_spectrum(xd, fs)
    mask = fe >= 5.0
    if not np.any(mask):
        mask = np.ones_like(fe, dtype=bool)
    fe2 = np.asarray(fe[mask], dtype=np.float64)
    es2 = np.maximum(np.asarray(es[mask], dtype=np.float64), 0.0)
    env_total = np.sum(es2)
    env_idx = int(np.argmax(es2)) if len(es2) else 0
    env_peak_freq = float(fe2[env_idx]) if len(fe2) else 0.0
    env_peak_amp = float(es2[env_idx]) if len(es2) else 0.0
    env_centroid = float(np.sum(fe2 * es2) / env_total) if env_total > 0 else 0.0
    env_med = float(np.median(es2)) if len(es2) else 0.0
    env_crest = env_peak_amp / env_med if env_med > 0 else 0.0

    # ---------------- 样本熵 1 ----------------
    seg = xd[:min(len(xd), 1024)]
    sampen = sample_entropy(seg, m=2, r=0.2 * np.std(seg))

    values = {
        "mean": mean_v, "std": std_v, "rms": rms_v, "peak": peak_v,
        "ptp": ptp_v, "variance": var_v, "skewness": skew_v,
        "kurtosis": kurt_v, "crest_factor": crest_v, "shape_factor": shape_v,
        "impulse_factor": impulse_v, "clearance_factor": clearance_v,
        "spectral_centroid": centroid, "spectral_spread": spread,
        "spectral_skewness": spec_skew, "spectral_kurtosis": spec_kurt,
        "spectral_rolloff": rolloff, "spectral_flatness": flatness,
        "dominant_freq": dom_freq, "dominant_amp": dom_amp,
        "spectral_entropy": ent,
        "env_peak_freq": env_peak_freq, "env_peak_amp": env_peak_amp,
        "env_centroid": env_centroid, "env_crest": env_crest,
        "sample_entropy": sampen,
    }
    return {k: _safe(values[k]) for k in FEATURE_NAMES}


def extract_features_vector(x, fs):
    """按 ``FEATURE_NAMES`` 顺序返回一维 numpy 特征向量。"""
    d = extract_features(x, fs)
    return np.array([d[k] for k in FEATURE_NAMES], dtype=np.float64)


__all__ = ["FEATURE_NAMES", "extract_features", "extract_features_vector", "sample_entropy"]


if __name__ == "__main__":
    fs = 1000.0
    t = np.arange(0, 1.0, 1.0 / fs)
    x = (np.sin(2 * np.pi * 50 * t)
         + 0.3 * np.sin(2 * np.pi * 150 * t)
         + 0.05 * np.random.default_rng(0).standard_normal(len(t)))
    feats = extract_features(x, fs)
    for k in FEATURE_NAMES:
        print("%-20s %.6g" % (k, feats[k]))
    print("features.py 自测通过，共 %d 维" % len(feats))
