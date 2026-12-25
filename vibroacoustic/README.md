# vibroacoustic 算法子模块

> 每个文件只保留算法核心实现，依赖仅 numpy / scipy（小波、CWT 额外依赖 pywt）。
> 用途：读源码、复现、快速验证，并通过包接口或 Web 工作台调用。
> 数据安全：这里只有算法代码，不含任何公司数据。

## 文件说明

| 文件 | 包含算法 |
| --- | --- |
| `fft.py` | DFT、Cooley-Tukey 递归/迭代 FFT、rfft、窗函数、功率谱（从零实现） |
| `basic_dsp.py` | STFT、自相关、互相关、Welch PSD、双通道相干分析、IIR/FIR 差分方程（参考 scipy 开源实现） |
| `denoise.py` | 去趋势、Hampel、带通、SVD 去噪、小波去噪、SSA 奇异谱分析 |
| `spectral_enhance.py` | Hilbert 包络、包络谱、倒谱、包络峭度选带、Fast Kurtogram（简化） |
| `decompose.py` | EMD、VMD、EWT 经验小波变换、SST 同步压缩变换、CWT 尺度图 |
| `order_analysis.py` | 角域重采样、阶次谱 |
| `interp.py` | 线性插值、自然三次样条（角域重采样用） |
| `peak_detect.py` | 局部极大值峰值检测（height / distance） |
| `features.py` | 26 维特征（时域 12 + 频域 9 + 包络谱 4 + 样本熵 1）与样本熵 |
| `compat.py` | NumPy 1.x `trapz` 与 NumPy 2.x `trapezoid` 的兼容封装 |

容器环境使用 Python 3.11 和较新的 NumPy，算法代码通过 `compat.py` 保持与本机
Python 3.7 / NumPy 1.x 环境兼容。

## 快速验证

```powershell
python -X utf8 vibroacoustic/fft.py
python -X utf8 vibroacoustic/basic_dsp.py
python -X utf8 vibroacoustic/denoise.py
python -X utf8 vibroacoustic/spectral_enhance.py
python -X utf8 vibroacoustic/decompose.py
python -X utf8 vibroacoustic/order_analysis.py
python -X utf8 vibroacoustic/interp.py
python -X utf8 vibroacoustic/peak_detect.py
python -X utf8 vibroacoustic/features.py
```

每个文件末尾都有 `if __name__ == "__main__":` 自测，运行即生成合成信号并打印结果。
从项目根目录执行上述命令；Python 与依赖需已按根目录 README 安装。

## 算法出处速查

- FFT：Cooley & Tukey 1965（快速傅里叶变换）
- EMD：Huang et al. 1998；EEMD：Wu & Huang 2009；CEEMDAN：Torres et al. 2011
- VMD：Dragomiretskiy & Zosso 2014
- EWT：Gilles 2013（经验小波变换）
- SST：Daubechies et al. 2011（同步压缩小波变换）
- SSA：Golyandina et al.（奇异谱分析）
- 谱峭度 / Kurtogram：Antoni 2006 / 2007
- 阶比分析：角域重采样（COT）
