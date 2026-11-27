# 信号处理算法源码（精简自包含）

> 每个文件只保留算法核心实现，依赖仅 numpy / scipy（小波、CWT 额外依赖 pywt）。
> 用途：读源码、复现、快速验证；生产环境可再结合 `reference_impls/` 中的成熟库做工程化。
> 数据安全：这里只有算法代码，不含任何公司数据。

## 文件说明

| 文件 | 包含算法 |
| --- | --- |
| `fft.py` | DFT、Cooley-Tukey 递归/迭代 FFT、rfft、窗函数、功率谱（从零实现） |
| `basic_dsp.py` | STFT、自相关、互相关、Welch PSD、IIR/FIR 差分方程（参考 scipy 开源实现） |
| `denoise.py` | 去趋势、Hampel、带通、SVD 去噪、小波去噪、SSA 奇异谱分析 |
| `spectral_enhance.py` | Hilbert 包络、包络谱、倒谱、包络峭度选带、Fast Kurtogram（简化） |
| `decompose.py` | EMD、VMD、EWT 经验小波变换、SST 同步压缩变换、CWT 尺度图 |
| `order_analysis.py` | 角域重采样、阶次谱 |
| `interp.py` | 线性插值、自然三次样条（角域重采样用） |
| `peak_detect.py` | 局部极大值峰值检测（height / distance） |
| `features/extract.py`（工程版） | 26 维特征（时域 12 + 频域 9 + 包络谱 4 + 样本熵 1），`vibroacoustic` 不再重复 |

## 快速验证

```powershell
& 'C:\Users\pc\anaconda3\python.exe' -X utf8 vibroacoustic/fft.py
& 'C:\Users\pc\anaconda3\python.exe' -X utf8 vibroacoustic/denoise.py
& 'C:\Users\pc\anaconda3\python.exe' -X utf8 vibroacoustic/decompose.py
```

每个文件末尾都有 `if __name__ == "__main__":` 自测，运行即生成合成信号并打印结果。

## 算法出处速查

- FFT：Cooley & Tukey 1965（快速傅里叶变换）
- EMD：Huang et al. 1998；EEMD：Wu & Huang 2009；CEEMDAN：Torres et al. 2011
- VMD：Dragomiretskiy & Zosso 2014
- EWT：Gilles 2013（经验小波变换）
- SST：Daubechies et al. 2011（同步压缩小波变换）
- SSA：Golyandina et al.（奇异谱分析）
- 谱峭度 / Kurtogram：Antoni 2006 / 2007
- 阶比分析：角域重采样（COT）
