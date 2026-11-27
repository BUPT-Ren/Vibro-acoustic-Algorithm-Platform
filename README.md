# vibroacoustic

声振一体化传感器信号处理算法库。把原来的 `algorithm_source` 精简算法封装为标准 Python 包，支持 `pip install` 与直接 `import`。

## 安装

开发环境建议以可编辑模式安装：

```powershell
pip install -e .
```

只安装核心（仅 numpy / scipy）：

```powershell
pip install .
```

需要小波、EMD、VMD、CSV 流水线等可选能力时：

```powershell
pip install .[wavelet,emd,vmd,pipeline]
```

## 使用

```python
import numpy as np
from vibroacoustic import welch_psd, detrend_demean, envelope_spectrum

fs = 1000.0
t = np.arange(0, 1.0, 1.0 / fs)
x = np.sin(2 * np.pi * 50 * t)

xd = detrend_demean(x)
f, p = welch_psd(xd, fs)
fe, spec = envelope_spectrum(xd, fs)
```

也可以按子模块调用，例如 `vibroacoustic.denoise.ssa(...)`、`vibroacoustic.decompose.ewt(...)`。

真实 CSV 数据流水线（需要 pandas / matplotlib）：

```python
from vibroacoustic.pipeline import analyze

analyze("数据/放散7/稳压-3KPA.csv", "results")
```

## 目录

- `vibroacoustic/`：算法包（各算法子模块 + `pipeline.py`）
- `run_real_pipeline.py`：CSV 流水线命令行入口
- `compare_features.py` / `plot_compare.py`：放散7 正常 vs 泄漏对比分析脚本
