# 信号处理算法开源实现整理

> 目的：把调研中涉及的信号处理算法（去噪、谱增强与解调、时频分析与自适应分解、特征工程、阶比分析）的实现集中归档。
> 范围说明：本清单只关注信号处理算法，不包含机器学习 / 深度学习模型。
> 数据安全：本目录只存放公开的开源算法代码，不包含任何公司真实传感器数据。真实数据请留在公司内网环境处理。
> 更新时间：2026-11-10

## 1. 精简源码（主交付）：algorithm_source/

这是按“每个算法一个自包含函数”整理的精简源码，依赖仅 numpy / scipy（小波、CWT 额外依赖 pywt）。每个文件末尾有自测，可直接运行。

| 文件 | 包含算法 |
| --- | --- |
| `algorithm_source/fft.py` | DFT、Cooley-Tukey 递归/迭代 FFT、rfft、窗函数、功率谱（从零实现） |
| `algorithm_source/basic_dsp.py` | STFT、自相关、互相关、Welch PSD、IIR/FIR 差分方程 |
| `algorithm_source/denoise.py` | 去趋势、Hampel、带通、SVD 去噪、小波去噪、SSA 奇异谱分析 |
| `algorithm_source/spectral_enhance.py` | Hilbert 包络、包络谱、倒谱、包络峭度选带、Fast Kurtogram（简化） |
| `algorithm_source/decompose.py` | EMD、VMD、EWT 经验小波变换、SST 同步压缩变换、CWT 尺度图 |
| `algorithm_source/order_analysis.py` | 角域重采样、阶次谱 |
| `algorithm_source/interp.py` | 线性插值、自然三次样条 |
| `algorithm_source/peak_detect.py` | 局部极大值峰值检测 |
| `features/extract.py` | 26 维特征（时域 12 + 频域 9 + 包络谱 4 + 样本熵 1，工程版） |
| `algorithm_source/README.md` | 文件说明与算法出处速查 |

快速验证：

```powershell
& 'C:\Users\pc\anaconda3\python.exe' -X utf8 algorithm_source/denoise.py
& 'C:\Users\pc\anaconda3\python.exe' -X utf8 algorithm_source/decompose.py
```

## 2. 完整库备份（可选保留）：reference_impls/

从 GitHub clone 的完整开源库，含文档、测试、示例。只读精简源码的话可整体删除此目录。

| 库 | 算法 |
| --- | --- |
| `pywt` | PyWavelets 小波变换 |
| `PyEMD` | EMD / EEMD / CEEMDAN |
| `vmdpy` | VMD |
| `pyhht` | Hilbert-Huang 变换 |
| `tftb` / `scikit-signal` | 时频工具箱 |
| `antropy` | 熵类特征 |
| `tsfel` / `tsfresh` | 时间序列特征提取 |
| `librosa` | 音频特征（Mel / MFCC / STFT） |
| `pymssa` / `pssa` | 奇异谱分析 SSA / MSSA |
| `ssqueezepy` | 同步压缩变换 SST / WSST |
| `dsatools` | EWT / SSA / VMD / HVD 综合工具集 |
| `MEMD-Python-` | 多变量 EMD |

> 备注：`pytorch-tcn`、`tsai` 是之前为深度学习下载的，已移出信号处理范围。

## 3. 本地已装源码（信号处理基础库）

- numpy（FFT、矩阵运算）→ `C:\Users\pc\anaconda3\Lib\site-packages\numpy`，仓库 [numpy/numpy](https://github.com/numpy/numpy)
- scipy（signal / linalg / stats）→ `C:\Users\pc\anaconda3\Lib\site-packages\scipy`，仓库 [scipy/scipy](https://github.com/scipy/scipy)
- matplotlib（频谱 / 时频可视化）→ `C:\Users\pc\anaconda3\Lib\site-packages\matplotlib`，仓库 [matplotlib/matplotlib](https://github.com/matplotlib/matplotlib)

## 4. 缺口与后续

- Fast Kurtogram 标准版：Antoni 2007 官方实现是 MATLAB；当前 `spectral_enhance.py` 为简化 octave-band 版。
- 阶次分析：无稳定主流 Python 库，当前为自实现（`order_analysis.py`）。
- EWT / SST 为教学简化版，生产环境建议用 `ssqueezepy`、`dsatools` 等成熟库。
- 建议后续对每个算法做“源码精读笔记 + numpy 复现对照”。

## 5. 算法出处速查

- EMD：Huang et al. 1998；EEMD：Wu & Huang 2009；CEEMDAN：Torres et al. 2011
- VMD：Dragomiretskiy & Zosso 2014
- EWT：Gilles 2013（经验小波变换）
- SST：Daubechies et al. 2011（同步压缩小波变换）
- SSA：Golyandina et al.（奇异谱分析）
- 谱峭度 / Kurtogram：Antoni 2006 / 2007
- 阶比分析：角域重采样（COT）


## 6. ML / DL 参考（暂不深入）

当前调研聚焦信号处理；以下为原六类清单中的机器学习 / 深度学习开源参考，保留备查。

### 机器学习（特征 + 分类器）

- scikit-learn（SVM / 随机森林 / 逻辑回归）— https://github.com/scikit-learn/scikit-learn
- XGBoost — https://github.com/dmlc/xgboost
- LightGBM — https://github.com/microsoft/LightGBM
- pyod（异常检测工具集）— https://github.com/yzhao062/pyod
- 轴承 ML 诊断案例 — https://github.com/Megumi-desu/bearing-fault-diagnosis ；https://github.com/Pranjal-077/motor-fault-detection

### 深度学习

- 本仓库：1D-CNN `models/train_cnn.py`；自编码器 `models/autoencoder_anomaly.py`
- 轴承 CNN/LSTM（MCNN-LSTM）— https://github.com/Xiaohan-Chen/bear_fault_diagnosis
- 1D-CNN 轴承诊断 — https://github.com/Abdulhamid97Mousa/1D_CNN_VibrationSignal_BearingFaultDiagnosis
- Siamese 轴承诊断 — https://github.com/monologuesmw/bearing-fault-diagnosis-cnn
- 故障诊断 Transformer — https://github.com/YMLZS/Transformer_BearingFaultDiagnosis
- 少样本 Transformer（IEEE TIM）— https://github.com/hmvu-nv/Few-shot-via-ensembling-Transformer-with-Mahalanobis-distance
- 轻量 Transformer — https://github.com/ZHANG-JiXiang/Lightweight-Transformer-for-fault-diagnosis
- LSTM 自编码器异常检测 — https://github.com/matlab-deep-learning/Industrial-Machinery-Anomaly-Detection
- 振动异常检测 — https://github.com/aurelienmorgan/abnormal_vibrations_watchdog
- GAN 数据增强（振动）— https://github.com/he-zh/vibration_gan
- 时间序列 DL 工具集（TCN / InceptionTime / ROCKET）— https://github.com/timeseriesAI/tsai