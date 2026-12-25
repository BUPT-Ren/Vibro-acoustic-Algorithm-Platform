# -*- coding: utf-8 -*-
"""验证双通道相干分析的算法库与 Web 后端。"""
import os
import sys
import tempfile

import numpy as np


ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WEBAPP = os.path.join(ROOT, "webapp")
for _path in (ROOT, WEBAPP):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import vibroacoustic  # noqa: E402
import server  # noqa: E402


def _write_csv(path, fs, x, y=None):
    """写入 pipeline.read_meta 可识别的测试 CSV。"""
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write("Sampling,%s,Save start time,test\n" % fs)
        fh.write("ax+b,CH1(1.000000/0.000000),CH2(1.000000/0.000000)\n")
        if y is None:
            fh.write("Time(s),dev1/AIN1\n")
            for i, value in enumerate(x):
                fh.write("%.8f,%.8f\n" % (i / float(fs), float(value)))
        else:
            fh.write("Time(s),dev1/AIN1,dev1/AIN2\n")
            for i in range(len(x)):
                fh.write(
                    "%.8f,%.8f,%.8f\n"
                    % (i / float(fs), float(x[i]), float(y[i]))
                )


def main():
    rng = np.random.default_rng(2026)
    fs = 1000.0
    t = np.arange(0.0, 8.0, 1.0 / fs)
    common = np.sin(2 * np.pi * 120.0 * t)
    x = common + 0.20 * rng.standard_normal(len(t))
    y = 0.75 * common + 0.20 * rng.standard_normal(len(t))
    f, coh = vibroacoustic.magnitude_squared_coherence(
        x, y, fs, nperseg=512, window="hann"
    )
    band = (f >= 100.0) & (f <= 140.0)
    assert float(np.max(coh[band])) > 0.90
    result = vibroacoustic.coherence_analysis(x, y, fs, nperseg=512)
    assert np.all(result["coherence"] >= 0.0)
    assert np.all(result["coherence"] <= 1.0)
    assert np.all(
        np.abs(result["coherent_output_psd"] - result["pyy"] * result["coherence"])
        < 1e-12
    )

    # y 相对 x 滞后 90 度时，互谱相位应接近 -90 度
    delayed = np.sin(2 * np.pi * 120.0 * t - np.pi / 2.0)
    delayed_result = vibroacoustic.coherence_analysis(
        np.sin(2 * np.pi * 120.0 * t), delayed, fs, nperseg=512
    )
    peak_i = int(np.argmin(np.abs(delayed_result["f"] - 120.0)))
    assert abs(abs(delayed_result["phase_deg"][peak_i]) - 90.0) < 5.0

    # 两路独立噪声的相干度应明显偏低
    noise_x = rng.standard_normal(len(t))
    noise_y = rng.standard_normal(len(t))
    _, noise_coh = vibroacoustic.magnitude_squared_coherence(
        noise_x, noise_y, fs, nperseg=512
    )
    assert float(np.mean(noise_coh)) < 0.15

    with tempfile.TemporaryDirectory(prefix="vibro_coherence_") as temp_dir:
        dual_path = os.path.join(temp_dir, "dual.csv")
        single_path = os.path.join(temp_dir, "single.csv")
        _write_csv(dual_path, fs, x, y)
        _write_csv(single_path, fs, x)

        payload = server._coherence_payload(
            dual_path,
            {
                "segment_s": 1.0,
                "nperseg": 256,
                "window": "hann",
                "aggregate": "mean",
                "coherence_threshold": 0.5,
            },
        )
        assert payload["ok"] is True
        assert len(payload["series"]) == 3
        assert len(payload["series"][0]["x"]) > 0
        assert payload["metrics"]["max_coherence"] > 0.90
        assert 100.0 <= payload["metrics"]["max_coherence_freq_hz"] <= 140.0
        assert payload["metrics"]["high_bands"]

        median_payload = server._coherence_payload(
            dual_path,
            {
                "segment_s": 1.0,
                "nperseg": 256,
                "aggregate": "median",
            },
        )
        assert median_payload["ok"] is True
        assert median_payload["aggregate"] == "median"

        try:
            server._coherence_payload(single_path, {})
        except ValueError as exc:
            assert "AIN1" in str(exc) and "AIN2" in str(exc)
        else:
            raise AssertionError("单通道 CSV 应被拒绝")

    print(
        "双通道相干验证通过：",
        {
            "synthetic_peak_hz": round(payload["metrics"]["max_coherence_freq_hz"], 1),
            "synthetic_max_gamma2": round(payload["metrics"]["max_coherence"], 3),
            "noise_mean_gamma2": round(float(np.mean(noise_coh)), 3),
            "segments": payload["n_segments"],
        },
    )


if __name__ == "__main__":
    main()
