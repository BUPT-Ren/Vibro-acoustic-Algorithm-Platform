# -*- coding: utf-8 -*-
"""验证 WPT/LMD/HHT/包络谱熵接口和批量 PSD 基线评分。"""
import os
import sys

import numpy as np


ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WEBAPP = os.path.join(ROOT, "webapp")
for _path in (ROOT, WEBAPP):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import vibroacoustic  # noqa: E402
import server  # noqa: E402
import catalog  # noqa: E402


def main():
    fs = 2000.0
    t = np.arange(0.0, 2.0, 1.0 / fs)
    carrier = np.sin(2 * np.pi * 300.0 * t)
    mod = 0.7 + 0.3 * np.sin(2 * np.pi * 50.0 * t)
    x = carrier * mod + 0.02 * np.random.default_rng(7).standard_normal(len(t))
    x = np.asarray(x)

    # 包络谱熵应识别 50 Hz 调制峰
    ese = vibroacoustic.envelope_spectrum_entropy(
        x, fs, low=150, high=600, max_freq=200.0
    )
    assert 0.0 <= ese["envelope_entropy"] <= 1.0
    assert 45.0 <= ese["peak_freq_hz"] <= 55.0
    assert ese["peak_ratio"] > 1.0

    # WPT 能量熵/高低频占比
    wpt = vibroacoustic.wavelet_packet_energy(x, wavelet="db4", max_level=5)
    assert 0.0 <= wpt["energy_entropy"] <= 1.0
    assert abs(wpt["high_ratio"] + wpt["low_ratio"] - 1.0) < 1e-9
    assert wpt["n_nodes"] == 32

    # LMD 分解与特征
    pfs, residual = vibroacoustic.lmd_decompose(
        x[:4096], max_pfs=3, max_sift=4, tol=0.08
    )
    assert pfs.ndim == 2 and pfs.shape[0] >= 1
    assert len(residual) == len(x[:4096])
    lmd = vibroacoustic.lmd_features(
        x[:4096], fs, max_pfs=3, max_sift=4, tol=0.08, max_freq=200
    )
    assert lmd["pf_count"] >= 1
    assert np.isfinite(lmd["residual_ratio"])
    assert np.isfinite(lmd["weighted_envelope_entropy"])

    # HHT 特征
    hht = vibroacoustic.hht_features(x[:4096], fs, max_imfs=4, n_bins=64)
    assert hht["imf_count"] >= 1
    assert 0.0 <= hht["marginal_entropy"] <= 1.0
    assert 40.0 <= hht["peak_freq_hz"] <= 360.0

    # 算法目录数量与入口
    assert len(catalog.ALGORITHMS) == 49
    for aid in (
        "spectral_enhance.envelope_spectrum_entropy",
        "decompose.wavelet_packet_energy",
        "decompose.lmd_decompose",
        "decompose.lmd_features",
        "decompose.hht_features",
    ):
        assert catalog.by_id(aid) is not None
        assert aid in catalog.BRIEFS

    # 批量低采样率特征入口
    batch_feats = server._batch_high_feasible_features(x, fs)
    for key in (
        "wpt_energy_entropy", "wpt_energy_entropy_max",
        "lmd_residual_ratio", "lmd_residual_ratio_min",
        "lmd_ese_pf2", "lmd_ese_pf2_range",
        "hht_marginal_entropy", "hht_peak_freq", "feature_windows",
    ):
        assert batch_feats.get(key) is not None, key
    assert batch_feats["feature_windows"] == 4

    # PSD 基线评分：泄漏 PSD 与底噪基线差异应大于底噪自身留一差异
    f = np.linspace(1.0, 10000.0, 200)
    rows = [
        {"file": "n1.csv", "label": "底噪"},
        {"file": "n2.csv", "label": "底噪"},
        {"file": "l1.csv", "label": "泄漏"},
    ]
    curves = []
    for i in range(3):
        p = 1.0 / np.maximum(f, 1.0) ** 2
        if i == 1:
            p = p * (1.0 + 0.01 * np.sin(f / 1000.0))
        elif i == 2:
            # 改变谱形而不是整体缩放：归一化 PSD 距离衡量的是形状差异
            p = p * np.where(f > 5000.0, 5.0, 1.0)
        curves.append({
            "label": rows[i]["label"],
            "curves": {"psd_f": f, "psd": p},
        })
    server._attach_batch_psd_baseline_scores(rows, curves)
    assert rows[2]["psd_isd_baseline"] > rows[0]["psd_isd_baseline"]
    assert rows[2]["log_psd_l2_baseline"] > rows[0]["log_psd_l2_baseline"]

    print(
        "泄漏特征验证通过：",
        {
            "wpt_entropy": round(wpt["energy_entropy"], 4),
            "lmd_pf_count": lmd["pf_count"],
            "lmd_residual_ratio": round(lmd["residual_ratio"], 4),
            "hht_entropy": round(hht["marginal_entropy"], 4),
            "ese_peak_hz": round(ese["peak_freq_hz"], 1),
            "catalog_count": len(catalog.ALGORITHMS),
        },
    )


if __name__ == "__main__":
    main()
