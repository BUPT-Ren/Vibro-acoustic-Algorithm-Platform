# -*- coding: utf-8 -*-
"""离线筛选底噪/泄漏声振算法，不经过 Web 前端。

数据：优先读取蚌埠 7 组同工况底噪/泄漏，以及山东燃气管网底噪/小泄漏。
对每个文件提取多类特征，并按同工况 AUC、整体 AUC、Cohen's d 和
留一工况分类结果评估哪些方法值得继续工程化。
"""
import argparse
import json
import math
import os
import sys
import time
import warnings
from collections import defaultdict

warnings.filterwarnings("ignore", category=DeprecationWarning)
warnings.filterwarnings("ignore", message="Badly conditioned filter coefficients.*")

import numpy as np
import pandas as pd
from PyEMD import EMD
from scipy import signal as sg
from scipy import stats
import pywt
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, balanced_accuracy_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import LinearSVC


ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from vibroacoustic.compat import trapz  # noqa: E402

warnings.simplefilter("ignore")


CONDITIONS = [
    {
        "id": "BB_Z5", "dataset": "bengbu", "name": "蚌埠直管-5m",
        "noise": "数据/蚌埠测试数据/安徽蚌埠直管/加压3000PA  不泄露/直管 5M",
        "leak": "数据/蚌埠测试数据/安徽蚌埠直管/加压 泄漏/5m 漏气",
    },
    {
        "id": "BB_Z1", "dataset": "bengbu", "name": "蚌埠直管-回一弯",
        "noise": "数据/蚌埠测试数据/安徽蚌埠直管/加压3000PA  不泄露/回一个弯",
        "leak": "数据/蚌埠测试数据/安徽蚌埠直管/加压 泄漏/回一个弯漏气",
    },
    {
        "id": "BB_Z2", "dataset": "bengbu", "name": "蚌埠直管-回两弯",
        "noise": "数据/蚌埠测试数据/安徽蚌埠直管/加压3000PA  不泄露/回两个弯",
        "leak": "数据/蚌埠测试数据/安徽蚌埠直管/加压 泄漏/回两个弯漏气",
    },
    {
        "id": "BB_B1", "dataset": "bengbu", "name": "蚌埠弯管-回一弯",
        "noise": "数据/蚌埠测试数据/安徽蚌埠弯管/第一个回弯/不泄露",
        "leak": "数据/蚌埠测试数据/安徽蚌埠弯管/第一个回弯/泄漏",
    },
    {
        "id": "BB_B2", "dataset": "bengbu", "name": "蚌埠弯管-回二弯",
        "noise": "数据/蚌埠测试数据/安徽蚌埠弯管/第二个回弯/不泄露",
        "leak": "数据/蚌埠测试数据/安徽蚌埠弯管/第二个回弯/泄漏",
    },
    {
        "id": "BB_B3", "dataset": "bengbu", "name": "蚌埠弯管-回三弯",
        "noise": "数据/蚌埠测试数据/安徽蚌埠弯管/第三个回弯/不泄露",
        "leak": "数据/蚌埠测试数据/安徽蚌埠弯管/第三个回弯/泄漏",
    },
    {
        "id": "BB_B4", "dataset": "bengbu", "name": "蚌埠弯管-回四弯",
        "noise": "数据/蚌埠测试数据/安徽蚌埠弯管/第四个回弯/不泄露",
        "leak": "数据/蚌埠测试数据/安徽蚌埠弯管/第四个回弯/泄漏",
    },
    {
        "id": "SD_2V", "dataset": "shandong", "name": "山东燃气管网-过2个阀门",
        "noise": "数据/山东燃气管网/过2个阀门/底噪，加气 2000PA",
        "leak": "数据/山东燃气管网/过2个阀门/小泄漏",
    },
]

PSD_GRID = np.geomspace(10.0, 500000.0, 256)
BAND_DEFS = [
    ("0_1k", 0.0, 1e3),
    ("1_10k", 1e3, 10e3),
    ("10_50k", 10e3, 50e3),
    ("50_100k", 50e3, 100e3),
    ("100_250k", 100e3, 250e3),
    ("250_500k", 250e3, 500e3),
]
ENV_BANDS = [
    ("0_10k", 1e3, 10e3),
    ("10_100k", 10e3, 100e3),
    ("100_500k", 100e3, 500e3),
]


def normalized_entropy(values, n_bins=None):
    """归一化 Shannon 熵；分母为总频点数，避免稀疏谱熵被低估。"""
    arr = np.asarray(values, dtype=np.float64).ravel()
    mask = np.isfinite(arr) & (arr > 0)
    total = float(np.sum(arr[mask]))
    if total <= 0:
        return float("nan")
    p = arr[mask] / total
    bins = int(n_bins or arr.size)
    if bins <= 1:
        return 0.0
    return float(-np.sum(p * np.log(p)) / np.log(bins))


def read_meta(path):
    with open(path, "r", encoding="utf-8-sig", errors="replace") as fh:
        line1 = fh.readline().strip()
        fh.readline()
        line3 = fh.readline().strip()
    parts = line1.split(",")
    fs = float(parts[1])
    ncols = len(line3.split(","))
    return fs, ncols


def load_segment(path, duration_s):
    fs, ncols = read_meta(path)
    nrows = int(round(fs * duration_s))
    usecols = [1, 2] if ncols >= 3 else [1]
    df = pd.read_csv(
        path, skiprows=3, header=None, usecols=usecols,
        nrows=nrows, dtype=np.float32,
    )
    x = df.iloc[:, 0].to_numpy(dtype=np.float64)
    y = df.iloc[:, 1].to_numpy(dtype=np.float64) if df.shape[1] >= 2 else None
    x = sg.detrend(x, type="linear")
    if y is not None:
        y = sg.detrend(y, type="linear")
    return x, y, fs, ncols


def select_files(max_per_class):
    records = []
    for cond in CONDITIONS:
        for label, key in ((0, "noise"), (1, "leak")):
            folder = os.path.join(ROOT, cond[key])
            if not os.path.isdir(folder):
                continue
            paths = [
                os.path.join(folder, name)
                for name in os.listdir(folder)
                if name.lower().endswith(".csv")
            ]
            paths.sort(key=os.path.getsize, reverse=True)
            for path in paths[:max_per_class]:
                records.append({
                    "dataset": cond["dataset"],
                    "condition": cond["id"],
                    "condition_name": cond["name"],
                    "label": label,
                    "label_name": "泄漏" if label else "底噪",
                    "file": os.path.basename(path),
                    "path": path,
                    "uid": cond["id"] + ":" + str(label) + ":" + os.path.basename(path),
                    "size_mb": round(os.path.getsize(path) / 1048576.0, 2),
                })
    return records


def envelope_spectrum_entropy(sig, fs, max_freq=2000.0):
    """Hilbert 包络 -> 降采样 -> 包络谱 0–max_freq 的归一化谱熵与峰值比。"""
    env = np.abs(sg.hilbert(np.asarray(sig, dtype=np.float64)))
    target_fs = 8000.0
    q = max(1, int(round(fs / target_fs)))
    if q > 1:
        env = sg.decimate(env, q, ftype="iir", zero_phase=True)
        fs_env = fs / float(q)
    else:
        fs_env = fs
    nper = int(min(len(env), 512))
    if nper < 64:
        return float("nan"), float("nan"), float("nan")
    f, p = sg.welch(
        env, fs=fs_env, window="hann", nperseg=nper,
        noverlap=nper // 2, detrend="linear", scaling="density",
    )
    mask = (f > 0.5) & (f <= min(max_freq, 0.49 * fs_env)) & np.isfinite(p)
    if not np.any(mask):
        return float("nan"), float("nan"), float("nan")
    pm = np.maximum(p[mask], 0.0)
    ent = normalized_entropy(pm, n_bins=len(pm))
    mean_p = float(np.mean(pm))
    peak_i = int(np.argmax(pm))
    peak_ratio = float(pm[peak_i] / max(mean_p, 1e-30))
    return ent, peak_ratio, float(f[mask][peak_i])


def band_envelope_entropy(x, fs, lo, hi):
    hi_eff = min(float(hi), 0.48 * fs)
    if lo >= hi_eff:
        return float("nan"), float("nan")
    sos = sg.butter(4, [float(lo), hi_eff], btype="bandpass", fs=fs, output="sos")
    xb = sg.sosfiltfilt(sos, x)
    ent, peak_ratio, _ = envelope_spectrum_entropy(xb, fs, max_freq=2000.0)
    return ent, peak_ratio


def lmd_decompose(x, max_pfs=3, max_sift=5, tol=0.08):
    """LMD-lite：包络插值局部均值分解，用于低采样率分支的快速筛选。"""
    x = np.asarray(x, dtype=np.float64)
    residual = x - np.mean(x)
    pfs = []
    n = len(residual)
    grid = np.arange(n)
    for _ in range(max_pfs):
        s = residual.copy()
        amp_total = np.ones(n)
        for _ in range(max_sift):
            maxima = sg.find_peaks(s)[0]
            minima = sg.find_peaks(-s)[0]
            if len(maxima) < 2 or len(minima) < 2:
                break
            if maxima[0] > minima[0]:
                if s[0] >= s[minima[0]]:
                    maxima = np.r_[0, maxima]
            else:
                if s[0] <= s[maxima[0]]:
                    minima = np.r_[0, minima]
            if maxima[-1] < minima[-1]:
                maxima = np.r_[maxima, n - 1]
            else:
                minima = np.r_[minima, n - 1]
            upper = np.interp(grid, maxima, s[maxima])
            lower = np.interp(grid, minima, s[minima])
            mean = 0.5 * (upper + lower)
            amp = np.maximum(0.5 * np.abs(upper - lower), 0.0)
            pos = amp[amp > 1e-12]
            if pos.size == 0:
                break
            amp = np.maximum(amp, float(np.median(pos)) * 0.05)
            h = s - mean
            s_new = h / amp
            amp_total *= amp
            s = s_new
            rel = float(np.std(amp) / max(np.mean(amp), 1e-12))
            if rel < tol:
                break
        pf = amp_total * s
        if not np.all(np.isfinite(pf)) or np.std(pf) < 1e-8:
            break
        pfs.append(pf)
        residual = residual - pf
        if np.std(residual) < 1e-8:
            break
    return pfs, residual


def hht_features(x, fs, max_imfs=4, n_bins=128):
    """EMD + Hilbert 变换的边际谱熵/峰值频率。x 为低采样率信号。"""
    try:
        imfs = np.asarray(EMD().emd(np.asarray(x, dtype=np.float64), max_imf=max_imfs))
    except Exception:
        return float("nan"), float("nan"), 0.0
    if imfs.size == 0:
        return float("nan"), float("nan"), 0.0
    if imfs.ndim == 1:
        imfs = imfs.reshape(1, -1)
    n = len(x)
    edges = np.linspace(0.0, 0.5 * fs, n_bins + 1)
    marginal = np.zeros(n_bins, dtype=np.float64)
    for row in imfs:
        if len(row) != n:
            if len(row) < n:
                row = np.pad(row, (0, n - len(row)))
            else:
                row = row[:n]
        z = sg.hilbert(row)
        amp = np.abs(z)
        phase = np.unwrap(np.angle(z))
        if len(phase) < 2:
            continue
        freq = np.diff(phase) * fs / (2.0 * np.pi)
        amp_mid = 0.5 * (amp[:-1] + amp[1:])
        valid = np.isfinite(freq) & (freq > 0) & (freq < 0.5 * fs)
        if not np.any(valid):
            continue
        hist, _ = np.histogram(
            freq[valid], bins=edges, weights=amp_mid[valid] ** 2
        )
        marginal += hist
    total = float(np.sum(marginal))
    if total <= 0:
        return float("nan"), float("nan"), float(imfs.shape[0])
    ent = normalized_entropy(marginal, n_bins=n_bins)
    pk = int(np.argmax(marginal))
    peak_freq = 0.5 * (edges[pk] + edges[pk + 1])
    return ent, float(peak_freq), float(imfs.shape[0])


def wpt_features(x, max_level=5):
    try:
        wp = pywt.WaveletPacket(
            data=np.asarray(x, dtype=np.float64), wavelet="db4",
            mode="symmetric", maxlevel=max_level,
        )
        nodes = wp.get_level(max_level, order="freq")
        energies = np.array([
            float(np.sum(np.asarray(node.data, dtype=np.float64) ** 2))
            for node in nodes
        ])
    except Exception:
        return float("nan"), float("nan")
    total = float(np.sum(energies))
    if total <= 0:
        return float("nan"), float("nan")
    p = energies / total
    ent = normalized_entropy(p, n_bins=len(p))
    high_ratio = float(np.sum(p[len(p) // 2:]))
    return ent, high_ratio


def psd_features(x, fs):
    nper = int(min(len(x), 16384))
    f, p = sg.welch(
        x, fs=fs, window="hann", nperseg=nper, noverlap=nper // 2,
        detrend="linear", scaling="density",
    )
    p = np.maximum(np.asarray(p, dtype=np.float64), 1e-30)
    total = float(trapz(p, f))
    out = {}
    log_band_vec = []
    for name, lo, hi in BAND_DEFS:
        mask = (f >= lo) & (f <= min(hi, 0.5 * fs))
        frac = float(trapz(p[mask], f[mask]) / total) if np.any(mask) and total > 0 else 1e-12
        frac = max(frac, 1e-12)
        out["band_" + name] = frac
        out["log_band_" + name] = float(math.log10(frac))
        log_band_vec.append(out["log_band_" + name])
    # 谱统计
    valid = f > 0
    fv = f[valid]
    pv = p[valid]
    pn = pv / max(float(np.sum(pv)), 1e-30)
    centroid = float(np.sum(fv * pn))
    spread = float(np.sqrt(np.sum(((fv - centroid) ** 2) * pn)))
    ent = normalized_entropy(pn, n_bins=len(pn))
    flatness = float(np.exp(np.mean(np.log(np.maximum(pv, 1e-30)))) /
                     max(float(np.mean(pv)), 1e-30))
    out.update({
        "spectral_centroid": centroid,
        "spectral_spread": spread,
        "spectral_entropy": ent,
        "spectral_flatness": flatness,
    })
    p_norm = p / max(total, 1e-30)
    grid_p = np.interp(PSD_GRID, f, p_norm, left=0.0, right=0.0)
    area = max(float(trapz(grid_p, PSD_GRID)), 1e-30)
    grid_p = grid_p / area
    return out, np.asarray(log_band_vec, dtype=np.float64), grid_p


def phase_regression_features(f, msc, pxy):
    """在连续高相干频段内对互谱相位做加权线性回归，估计时延和置信度。"""
    nan = float("nan")
    best = None
    for threshold in (0.7, 0.5, 0.3):
        mask = (f > 0) & np.isfinite(msc) & (msc >= threshold)
        if not np.any(mask):
            continue
        idx = np.where(mask)[0]
        # 按连续索引切段
        splits = np.where(np.diff(idx) > 1)[0] + 1
        groups = np.split(idx, splits)
        for g in groups:
            if len(g) < 5:
                continue
            fseg = f[g]
            w = np.maximum(msc[g], 1e-6)
            ph = np.unwrap(np.angle(pxy[g]))
            sw = float(np.sum(w))
            fm = float(np.sum(w * fseg) / sw)
            pm = float(np.sum(w * ph) / sw)
            sxx = float(np.sum(w * (fseg - fm) ** 2))
            if sxx <= 1e-12:
                continue
            sxy = float(np.sum(w * (fseg - fm) * (ph - pm)))
            slope = sxy / sxx
            intercept = pm - slope * fm
            resid = ph - (slope * fseg + intercept)
            ss_res = float(np.sum(w * resid ** 2))
            ss_tot = float(np.sum(w * (ph - pm) ** 2))
            r2 = 1.0 - ss_res / ss_tot if ss_tot > 1e-12 else 0.0
            n_eff = (sw * sw) / max(float(np.sum(w * w)), 1e-30)
            dof = max(n_eff - 2.0, 1.0)
            sigma2 = ss_res / dof
            se_slope = math.sqrt(max(sigma2 / sxx, 0.0))
            delay_s = -slope / (2.0 * np.pi)
            se_delay_s = se_slope / (2.0 * np.pi)
            tstat = abs(slope) / max(se_slope, 1e-30)
            resid_deg = math.degrees(math.sqrt(ss_res / max(sw, 1e-30)))
            mean_msc = float(np.sum(w * msc[g]) / sw)
            score = float((fseg[-1] - fseg[0]) * mean_msc * max(r2, 0.01))
            cand = {
                "phase_delay_us": float(delay_s * 1e6),
                "phase_abs_delay_us": float(abs(delay_s) * 1e6),
                "phase_delay_se_us": float(se_delay_s * 1e6),
                "phase_delay_tstat": float(tstat),
                "phase_fit_r2": float(r2),
                "phase_fit_bw_hz": float(fseg[-1] - fseg[0]),
                "phase_fit_bins": float(len(g)),
                "phase_fit_resid_deg": float(resid_deg),
                "phase_fit_msc_mean": mean_msc,
                "phase_fit_band_low": float(fseg[0]),
                "phase_fit_band_high": float(fseg[-1]),
                "phase_fit_score": score,
            }
            if best is None or score > best["phase_fit_score"]:
                best = cand
    if best is None:
        return {
            "phase_delay_us": nan, "phase_abs_delay_us": nan,
            "phase_delay_se_us": nan, "phase_delay_tstat": nan,
            "phase_fit_r2": nan, "phase_fit_bw_hz": 0.0,
            "phase_fit_bins": 0.0, "phase_fit_resid_deg": nan,
            "phase_fit_msc_mean": nan, "phase_fit_band_low": nan,
            "phase_fit_band_high": nan, "phase_fit_score": 0.0,
        }
    return best


def gcc_peak_metrics(gcc, fs, nfft, max_lag):
    shifted = np.fft.fftshift(gcc)
    center = nfft // 2
    lo = max(0, center - max_lag)
    hi = min(nfft, center + max_lag + 1)
    search = np.abs(shifted[lo:hi])
    if search.size == 0:
        return float("nan"), float("nan"), float("nan")
    idx = int(np.argmax(search))
    peak = float(search[idx])
    mask = np.ones(search.size, dtype=bool)
    mask[max(0, idx - 5):min(search.size, idx + 6)] = False
    if np.any(mask):
        other = search[mask]
        rms = float(np.sqrt(np.mean(other ** 2)))
        second = float(np.max(other))
    else:
        rms = float(np.sqrt(np.mean(search ** 2)))
        second = peak
    delay_samples = idx - (center - lo)
    delay_us = delay_samples / fs * 1e6
    return float(delay_us), float(peak / max(rms, 1e-30)), float(peak / max(second, 1e-30))


def coherence_tdoa_features(x, y, fs):
    n = min(len(x), len(y))
    x = np.asarray(x[:n], dtype=np.float64)
    y = np.asarray(y[:n], dtype=np.float64)
    nper = int(min(n, 16384))
    f, pxx = sg.welch(x, fs=fs, window="hann", nperseg=nper, noverlap=nper // 2,
                      detrend="linear", scaling="density")
    _, pyy = sg.welch(y, fs=fs, window="hann", nperseg=nper, noverlap=nper // 2,
                      detrend="linear", scaling="density")
    _, pxy = sg.csd(x, y, fs=fs, window="hann", nperseg=nper, noverlap=nper // 2,
                    detrend="linear", scaling="density")
    denom = np.maximum(pxx * pyy, 1e-30)
    msc = np.clip((np.abs(pxy) ** 2) / denom, 0.0, 1.0)
    out = {}
    valid = f > 0
    out["msc_mean_all"] = float(np.mean(msc[valid])) if np.any(valid) else float("nan")
    for name, lo, hi in [("0_1k", 0, 1e3), ("1_10k", 1e3, 10e3),
                         ("10_100k", 10e3, 100e3), ("100_500k", 100e3, 500e3)]:
        m = (f >= lo) & (f <= min(hi, 0.5 * fs)) & (f > 0)
        out["msc_mean_" + name] = float(np.mean(msc[m])) if np.any(m) else float("nan")
    i_max = int(np.argmax(msc))
    out["msc_max"] = float(msc[i_max])
    out["msc_max_freq_khz"] = float(f[i_max] / 1000.0)
    out["msc_high_ratio"] = float(np.mean(msc[valid] >= 0.5) * 100.0) if np.any(valid) else float("nan")
    out.update(phase_regression_features(f, msc, pxy))

    # GCC-PHAT 与相干加权 GCC
    nfft = 1 << (n - 1).bit_length()
    w = sg.get_window("hann", n)
    X = np.fft.rfft(x * w, nfft)
    Y = np.fft.rfft(y * w, nfft)
    Pxy = X * np.conj(Y)
    mag = np.abs(Pxy)
    G = np.zeros_like(Pxy)
    good = mag > 0
    G[good] = Pxy[good] / mag[good]
    gcc_phat = np.fft.irfft(G, nfft)
    max_lag = int(min(8192, max(1, nfft // 8)))
    delay_us, p2r, p2s = gcc_peak_metrics(gcc_phat, fs, nfft, max_lag)
    out["gcc_phat_delay_us"] = delay_us
    out["gcc_phat_abs_delay_us"] = abs(delay_us)
    out["gcc_phat_peak_to_rms"] = p2r
    out["gcc_phat_peak_to_second"] = p2s

    ffull = np.fft.rfftfreq(nfft, 1.0 / fs)
    gamma_full = np.interp(ffull, f, msc, left=0.0, right=0.0)
    wt = np.clip(
        gamma_full / np.maximum(1.0 - gamma_full + 0.05, 0.05),
        0.0, 20.0,
    )
    gcc_cw = np.fft.irfft(Pxy * wt, nfft)
    delay_us2, p2r2, p2s2 = gcc_peak_metrics(gcc_cw, fs, nfft, max_lag)
    out["coh_gcc_delay_us"] = delay_us2
    out["coh_gcc_abs_delay_us"] = abs(delay_us2)
    out["coh_gcc_peak_to_rms"] = p2r2
    out["coh_gcc_peak_to_second"] = p2s2
    return out


def extract_file_features(record, duration_s):
    t0 = time.perf_counter()
    x, y, fs, ncols = load_segment(record["path"], duration_s)
    if len(x) < 4096:
        raise ValueError("有效样本不足")
    out = {}
    # 时域基线
    rms = float(np.sqrt(np.mean(x ** 2)))
    out["log_rms"] = float(math.log10(max(rms, 1e-30)))
    out["kurtosis"] = float(stats.kurtosis(x, fisher=False))
    out["crest_factor"] = float(np.max(np.abs(x)) / max(rms, 1e-30))

    # PSD/频带/谱指纹
    psd_out, log_band_vec, psd_grid = psd_features(x, fs)
    out.update(psd_out)

    # 全带宽带包络谱熵
    ese_vals = []
    for name, lo, hi in ENV_BANDS:
        ent, peak_ratio = band_envelope_entropy(x, fs, lo, hi)
        out["ese_" + name] = ent
        out["ese_peak_ratio_" + name] = peak_ratio
        if np.isfinite(ent):
            ese_vals.append(ent)
    out["ese_mean"] = float(np.mean(ese_vals)) if ese_vals else float("nan")

    # 低采样率分支：LMD / HHT / WPT（保留 0–~32 kHz）
    dec_q = max(1, int(round(fs / 64000.0)))
    n_take = min(len(x), 16384 * dec_q)
    xd = sg.decimate(x[:n_take], dec_q, ftype="fir", zero_phase=True)
    fs_d = fs / float(dec_q)
    xd = sg.detrend(np.asarray(xd, dtype=np.float64), type="linear")
    if len(xd) < 1024:
        out.update({
            "lmd_ese_pf1": float("nan"), "lmd_ese_weighted": float("nan"),
            "lmd_pf_count": 0.0, "lmd_residual_ratio": float("nan"),
            "hht_marginal_entropy": float("nan"), "hht_peak_freq_khz": float("nan"),
            "hht_imf_count": 0.0, "wpt_energy_entropy": float("nan"),
            "wpt_high_ratio": float("nan"),
        })
    else:
        pfs, residual = lmd_decompose(xd)
        if pfs:
            ents, energies = [], []
            for pf in pfs[:3]:
                ent, _, _ = envelope_spectrum_entropy(pf, fs_d, max_freq=2000.0)
                ents.append(ent)
                energies.append(float(np.var(pf)))
            out["lmd_ese_pf1"] = ents[0]
            out["lmd_ese_pf2"] = ents[1] if len(ents) > 1 else float("nan")
            out["lmd_ese_pf3"] = ents[2] if len(ents) > 2 else float("nan")
            good = [(e, en) for e, en in zip(ents, energies) if np.isfinite(e) and en > 0]
            out["lmd_ese_weighted"] = (
                float(sum(e * en for e, en in good) / sum(en for _, en in good))
                if good else float("nan")
            )
            out["lmd_pf_count"] = float(len(pfs))
            out["lmd_residual_ratio"] = float(np.var(residual) / max(np.var(xd), 1e-30))
        else:
            out.update({
                "lmd_ese_pf1": float("nan"), "lmd_ese_pf2": float("nan"),
                "lmd_ese_pf3": float("nan"), "lmd_ese_weighted": float("nan"),
                "lmd_pf_count": 0.0, "lmd_residual_ratio": float("nan"),
            })

        hht_ent, hht_peak, n_imf = hht_features(xd, fs_d)
        out["hht_marginal_entropy"] = hht_ent
        out["hht_peak_freq_khz"] = hht_peak / 1000.0 if np.isfinite(hht_peak) else float("nan")
        out["hht_imf_count"] = n_imf
        wpt_ent, wpt_high = wpt_features(xd)
        out["wpt_energy_entropy"] = wpt_ent
        out["wpt_high_ratio"] = wpt_high

    # 双通道相干 / 相位回归 / GCC
    if y is not None and len(y) >= 4096:
        out.update(coherence_tdoa_features(x, y, fs))
    else:
        for name in [
            "msc_mean_all", "msc_mean_0_1k", "msc_mean_1_10k", "msc_mean_10_100k",
            "msc_mean_100_500k", "msc_max", "msc_max_freq_khz", "msc_high_ratio",
            "phase_delay_us", "phase_abs_delay_us", "phase_delay_se_us",
            "phase_delay_tstat", "phase_fit_r2", "phase_fit_bw_hz", "phase_fit_bins",
            "phase_fit_resid_deg", "phase_fit_msc_mean", "phase_fit_band_low",
            "phase_fit_band_high", "phase_fit_score", "gcc_phat_delay_us",
            "gcc_phat_abs_delay_us", "gcc_phat_peak_to_rms", "gcc_phat_peak_to_second",
            "coh_gcc_delay_us", "coh_gcc_abs_delay_us", "coh_gcc_peak_to_rms",
            "coh_gcc_peak_to_second",
        ]:
            out[name] = float("nan")
    out["n_processed"] = float(len(x))
    out["fs"] = fs
    out["channels"] = float(ncols - 1)
    out["extract_s"] = round(time.perf_counter() - t0, 2)
    return out, log_band_vec, psd_grid


def add_condition_baseline_features(rows, psd_map, band_map):
    by_cond = defaultdict(list)
    for i, row in enumerate(rows):
        by_cond[row["condition"]].append(i)
    for cond, indices in by_cond.items():
        noise_idx = [i for i in indices if rows[i]["label"] == 0]
        if not noise_idx:
            for i in indices:
                rows[i]["psd_isd_to_cond_noise"] = float("nan")
                rows[i]["log_psd_l2_to_cond_noise"] = float("nan")
                rows[i]["band_fp_distance_to_cond_noise"] = float("nan")
            continue
        psds = [psd_map[rows[i]["uid"]] for i in noise_idx]
        bands = [band_map[rows[i]["uid"]] for i in noise_idx]
        for i in indices:
            if rows[i]["label"] == 0:
                others_p = [psd_map[rows[j]["uid"]] for j in noise_idx if j != i]
                others_b = [band_map[rows[j]["uid"]] for j in noise_idx if j != i]
            else:
                others_p = psds
                others_b = bands
            if not others_p:
                others_p = psds
                others_b = bands
            q = np.median(np.vstack(others_p), axis=0)
            p = psd_map[rows[i]["uid"]]
            eps = 1e-12
            pc = np.maximum(p, eps)
            qc = np.maximum(q, eps)
            ratio = pc / qc
            isd = 0.5 * np.mean(
                ratio - np.log(ratio) - 1.0 +
                (1.0 / ratio) - np.log(1.0 / ratio) - 1.0
            )
            l2 = float(np.sqrt(np.mean((np.log10(pc) - np.log10(qc)) ** 2)))
            b = band_map[rows[i]["uid"]]
            bq = np.median(np.vstack(others_b), axis=0)
            bdist = float(np.sqrt(np.mean((b - bq) ** 2)))
            rows[i]["psd_isd_to_cond_noise"] = float(isd)
            rows[i]["log_psd_l2_to_cond_noise"] = l2
            rows[i]["band_fp_distance_to_cond_noise"] = bdist
    return rows


def safe_auc(y, values):
    y = np.asarray(y, dtype=int)
    v = np.asarray(values, dtype=np.float64)
    mask = np.isfinite(v)
    y = y[mask]
    v = v[mask]
    if len(np.unique(y)) < 2:
        return float("nan")
    if v.size == 0 or float(np.nanmax(v) - np.nanmin(v)) == 0.0:
        return 0.5
    u = stats.mannwhitneyu(v[y == 1], v[y == 0], alternative="two-sided").statistic
    return float(u / (np.sum(y == 1) * np.sum(y == 0)))


def evaluate_features(rows, feature_cols):
    y_all = np.array([r["label"] for r in rows], dtype=int)
    conditions = [r["condition"] for r in rows]
    ranking = []
    for feat in feature_cols:
        vals = np.array([r.get(feat, np.nan) for r in rows], dtype=np.float64)
        finite_mask = np.isfinite(vals)
        coverage = float(np.mean(finite_mask))
        if coverage < 0.5:
            continue
        noise = vals[(y_all == 0) & finite_mask]
        leak = vals[(y_all == 1) & finite_mask]
        if len(noise) < 2 or len(leak) < 2:
            continue
        mean0 = float(np.mean(noise))
        mean1 = float(np.mean(leak))
        var0 = float(np.var(noise, ddof=1)) if len(noise) > 1 else 0.0
        var1 = float(np.var(leak, ddof=1)) if len(leak) > 1 else 0.0
        pooled = math.sqrt(max((var0 + var1) / 2.0, 0.0))
        cohen_d = (mean1 - mean0) / pooled if pooled > 1e-30 else 0.0
        auc_all = safe_auc(y_all, vals)
        auc_abs = max(auc_all, 1.0 - auc_all) if np.isfinite(auc_all) else float("nan")
        within = []
        signs = []
        for cond in sorted(set(conditions)):
            idx = [i for i, c in enumerate(conditions) if c == cond]
            yc = y_all[idx]
            vc = vals[idx]
            a = safe_auc(yc, vc)
            if np.isfinite(a):
                within.append(a)
            n0 = vc[(yc == 0) & np.isfinite(vc)]
            n1 = vc[(yc == 1) & np.isfinite(vc)]
            if len(n0) and len(n1):
                signs.append(np.sign(np.mean(n1) - np.mean(n0)))
        within_mean = float(np.mean(within)) if within else float("nan")
        within_abs = max(within_mean, 1.0 - within_mean) if np.isfinite(within_mean) else float("nan")
        direction = np.sign(mean1 - mean0)
        consistent = int(sum(1 for s in signs if s == direction and s != 0))
        ranking.append({
            "feature": feat,
            "coverage": coverage,
            "mean_noise": mean0,
            "mean_leak": mean1,
            "cohen_d": float(cohen_d),
            "abs_cohen_d": float(abs(cohen_d)),
            "auc_overall": auc_all,
            "auc_overall_abs": float(auc_abs),
            "auc_within_mean": within_mean,
            "auc_within_abs": float(within_abs),
            "consistent_conditions": consistent,
            "conditions_evaluated": len(within),
            "within_abs_deviation": float(abs(within_mean - 0.5)) if np.isfinite(within_mean) else float("nan"),
        })
    ranking.sort(key=lambda r: (
        -(r["auc_within_abs"] if np.isfinite(r["auc_within_abs"]) else 0.0),
        -r["abs_cohen_d"],
    ))
    return ranking


def _fit_predict(model, X_train, y_train, X_test):
    pipe = make_pipeline(
        SimpleImputer(strategy="median"),
        StandardScaler(),
        model,
    )
    pipe.fit(X_train, y_train)
    if hasattr(pipe, "predict_proba"):
        score = pipe.predict_proba(X_test)[:, 1]
    else:
        score = pipe.decision_function(X_test)
    pred = pipe.predict(X_test)
    return pred, score


def evaluate_classifiers(rows, feature_groups):
    y = np.array([r["label"] for r in rows], dtype=int)
    datasets = np.array([r["dataset"] for r in rows])
    conditions = np.array([r["condition"] for r in rows])
    results = {}
    models = {
        "logistic": lambda: LogisticRegression(
            solver="liblinear", C=0.5, class_weight="balanced", max_iter=2000,
            random_state=0,
        ),
        "linear_svm": lambda: LinearSVC(
            C=0.5, class_weight="balanced", max_iter=10000, random_state=0,
        ),
    }
    for group_name, cols in feature_groups.items():
        present = [c for c in cols if sum(np.isfinite(r.get(c, np.nan)) for r in rows) >= 0.5 * len(rows)]
        if not present:
            continue
        X_raw = np.array([[r.get(c, np.nan) for c in present] for r in rows], dtype=np.float64)
        X_raw[~np.isfinite(X_raw)] = np.nan
        for model_name, factory in models.items():
            # 留一工况（蚌埠 7 折）
            bengbu_conds = sorted(set(conditions[datasets == "bengbu"]))
            y_true_all, y_pred_all, score_all = [], [], []
            for held in bengbu_conds:
                test_mask = (datasets == "bengbu") & (conditions == held)
                train_mask = (datasets == "bengbu") & (conditions != held)
                pred, score = _fit_predict(
                    factory(), X_raw[train_mask], y[train_mask], X_raw[test_mask]
                )
                y_true_all.extend(y[test_mask].tolist())
                y_pred_all.extend(pred.tolist())
                score_all.extend(np.asarray(score).ravel().tolist())
            loco_ba = balanced_accuracy_score(y_true_all, y_pred_all)
            loco_acc = accuracy_score(y_true_all, y_pred_all)
            try:
                loco_auc = roc_auc_score(y_true_all, score_all)
            except Exception:
                loco_auc = float("nan")

            # 留一文件（仅作上限参考）
            y_true, y_pred = [], []
            for i in range(len(rows)):
                train_mask = np.ones(len(rows), dtype=bool)
                train_mask[i] = False
                pred, _ = _fit_predict(factory(), X_raw[train_mask], y[train_mask], X_raw[i:i + 1])
                y_true.append(int(y[i]))
                y_pred.append(int(pred[0]))
            lofo_ba = balanced_accuracy_score(y_true, y_pred)

            # 跨数据集：蚌埠训练 -> 山东测试
            cross_ba = cross_auc = float("nan")
            train_mask = datasets == "bengbu"
            test_mask = datasets == "shandong"
            if np.any(test_mask) and len(np.unique(y[train_mask])) == 2:
                pred, score = _fit_predict(
                    factory(), X_raw[train_mask], y[train_mask], X_raw[test_mask]
                )
                cross_ba = balanced_accuracy_score(y[test_mask], pred)
                try:
                    cross_auc = roc_auc_score(y[test_mask], score)
                except Exception:
                    pass
            results[group_name + "|" + model_name] = {
                "n_features": len(present),
                "features": present,
                "loco_balanced_accuracy": float(loco_ba),
                "loco_accuracy": float(loco_acc),
                "loco_auc": float(loco_auc),
                "lofo_balanced_accuracy": float(lofo_ba),
                "cross_dataset_balanced_accuracy": float(cross_ba),
                "cross_dataset_auc": float(cross_auc),
            }
    return results


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--duration", type=float, default=1.0,
                        help="每个文件读取的起始时长（秒）")
    parser.add_argument("--max-per-class", type=int, default=3,
                        help="每个工况每类最多使用文件数")
    parser.add_argument("--output-dir", default=os.path.join(ROOT, "results", "离线算法筛选"))
    args = parser.parse_args()
    os.makedirs(args.output_dir, exist_ok=True)

    records = select_files(args.max_per_class)
    print("DATA_COUNTS", {
        "total": len(records),
        "bengbu_noise": sum(1 for r in records if r["dataset"] == "bengbu" and r["label"] == 0),
        "bengbu_leak": sum(1 for r in records if r["dataset"] == "bengbu" and r["label"] == 1),
        "shandong_noise": sum(1 for r in records if r["dataset"] == "shandong" and r["label"] == 0),
        "shandong_leak": sum(1 for r in records if r["dataset"] == "shandong" and r["label"] == 1),
    }, flush=True)

    rows, psd_map, band_map = [], {}, {}
    for i, rec in enumerate(records, 1):
        try:
            feats, log_bands, psd_grid = extract_file_features(rec, args.duration)
        except Exception as exc:
            print("FAIL", rec["uid"], repr(exc), flush=True)
            continue
        row = dict(rec)
        row.update(feats)
        rows.append(row)
        psd_map[rec["uid"]] = psd_grid
        band_map[rec["uid"]] = log_bands
        print("PROGRESS %02d/%02d %-8s %s %.2fs" % (
            i, len(records), rec["condition"], rec["file"], feats["extract_s"]
        ), flush=True)

    add_condition_baseline_features(rows, psd_map, band_map)
    meta_cols = {
        "dataset", "condition", "condition_name", "label", "label_name",
        "file", "path", "uid", "size_mb", "extract_s", "fs", "channels",
        "n_processed",
    }
    feature_cols = [
        k for k in rows[0].keys()
        if k not in meta_cols and isinstance(rows[0][k], (int, float, np.floating))
    ]
    df = pd.DataFrame(rows)
    feature_csv = os.path.join(args.output_dir, "per_file_features.csv")
    df.to_csv(feature_csv, index=False, encoding="utf-8-sig")

    ranking = evaluate_features(rows, feature_cols)
    rank_df = pd.DataFrame(ranking)
    rank_csv = os.path.join(args.output_dir, "feature_ranking.csv")
    rank_df.to_csv(rank_csv, index=False, encoding="utf-8-sig")

    feature_groups = {
        "baseline": [
            "log_rms", "kurtosis", "crest_factor", "spectral_centroid",
            "spectral_spread", "spectral_entropy", "spectral_flatness",
        ],
        "envelope_lmd": [
            "ese_0_10k", "ese_10_100k", "ese_100_500k", "ese_mean",
            "lmd_ese_pf1", "lmd_ese_pf2", "lmd_ese_pf3", "lmd_ese_weighted",
            "lmd_residual_ratio",
        ],
        "hht_wpt": [
            "hht_marginal_entropy", "hht_peak_freq_khz",
            "wpt_energy_entropy", "wpt_high_ratio",
        ],
        "coherence_phase": [
            "msc_mean_all", "msc_mean_0_1k", "msc_mean_1_10k",
            "msc_mean_10_100k", "msc_mean_100_500k", "msc_high_ratio",
            "phase_delay_us", "phase_abs_delay_us", "phase_delay_se_us",
            "phase_delay_tstat", "phase_fit_r2", "phase_fit_bw_hz",
            "phase_fit_msc_mean", "phase_fit_resid_deg",
        ],
        "gcc_tdoa": [
            "gcc_phat_delay_us", "gcc_phat_abs_delay_us",
            "gcc_phat_peak_to_rms", "gcc_phat_peak_to_second",
            "coh_gcc_delay_us", "coh_gcc_abs_delay_us",
            "coh_gcc_peak_to_rms", "coh_gcc_peak_to_second",
        ],
        "spectral_fingerprint": [
            "psd_isd_to_cond_noise", "log_psd_l2_to_cond_noise",
            "band_fp_distance_to_cond_noise",
        ] + ["log_band_" + name for name, _, _ in BAND_DEFS],
    }
    feature_groups["all_raw"] = sorted({
        c for values in feature_groups.values() for c in values
        if c not in {
            "psd_isd_to_cond_noise", "log_psd_l2_to_cond_noise",
            "band_fp_distance_to_cond_noise",
        }
    })
    classifier_groups = {
        k: v for k, v in feature_groups.items() if k != "spectral_fingerprint"
    }
    classifiers = evaluate_classifiers(rows, classifier_groups)

    # 输出摘要
    print("\nTOP_FEATURES_BY_WITHIN_CONDITION_AUC", flush=True)
    cols = [
        "feature", "coverage", "cohen_d", "auc_overall",
        "auc_within_mean", "consistent_conditions", "conditions_evaluated",
    ]
    print(rank_df[cols].head(25).to_string(index=False, float_format=lambda x: f"{x:.3f}"), flush=True)
    print("\nCLASSIFIER_RESULTS", flush=True)
    cdf = pd.DataFrame([
        {"group": k.split("|")[0], "model": k.split("|")[1], **v}
        for k, v in sorted(classifiers.items())
    ])
    if not cdf.empty:
        show_cols = [
            "group", "model", "n_features", "loco_balanced_accuracy",
            "loco_auc", "lofo_balanced_accuracy",
            "cross_dataset_balanced_accuracy", "cross_dataset_auc",
        ]
        print(cdf[show_cols].to_string(index=False, float_format=lambda x: f"{x:.3f}"), flush=True)
        cdf.to_csv(os.path.join(args.output_dir, "classifier_results.csv"),
                   index=False, encoding="utf-8-sig")

    summary = {
        "config": vars(args),
        "data_counts": {
            "total": len(rows),
            "by_condition": {
                c: {
                    "noise": sum(1 for r in rows if r["condition"] == c and r["label"] == 0),
                    "leak": sum(1 for r in rows if r["condition"] == c and r["label"] == 1),
                }
                for c in sorted(set(r["condition"] for r in rows))
            },
        },
        "top_features": ranking[:30],
        "classifiers": classifiers,
    }
    with open(os.path.join(args.output_dir, "summary.json"), "w", encoding="utf-8") as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=2, default=float)
    print("\nOUTPUT_DIR", args.output_dir, flush=True)


if __name__ == "__main__":
    main()
