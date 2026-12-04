# vibroacoustic 算法流程图

> 每个公开接口一张流程图，按模块分组。
> 这些是 Mermaid 图，Typora / VS Code / GitHub / Obsidian 等可直接渲染。
>
> 可直接插入 Word/PPT 的渲染版已生成在
> [`results/算法流程图/`](../../results/算法流程图/README.md)，共 42 张图，
> 包含 PNG、SVG 和 42 页 PDF 合集。

## 0. 总体流水线

```mermaid
flowchart TD
  A["读取 CSV 信号"] --> B["去直流 / 去线性趋势"]
  B --> C["Welch 功率谱"]
  B --> D["Hilbert 包络谱"]
  B --> E["包络倒谱"]
  B --> F["Kurtogram 共振带选带"]
  C --> G["峰值检测"]
  D --> G
  E --> G
  F --> G
  G --> H["输出统计与 PNG"]
```

## 1. fft.py — 基础谱分析

### 1.1 dft — 朴素离散傅里叶变换

```mermaid
flowchart TD
  A["输入 x（一维）"] --> B["转 complex128"]
  B --> C["n = len(x)"]
  C --> D["k = 0..n-1，t = 0..n-1"]
  D --> E["构造 W[k,t] = exp(-2j·π·k·t/n)"]
  E --> F["X = W @ x"]
  F --> G["输出复数谱 X"]
```

### 1.2 fft_recursive — 递归 Cooley-Tukey FFT

```mermaid
flowchart TD
  A["输入 x"] --> B["校验长度为 2 的幂"]
  B -->|"不是"| X["抛 ValueError"]
  B -->|"是"| C{"n == 1 ?"}
  C -->|"是"| D["返回 x（递归终止）"]
  C -->|"否"| E["even = x[0::2]"]
  C -->|"否"| F["odd = x[1::2]"]
  E --> G["递归 FFT(even)"]
  F --> H["递归 FFT(odd)"]
  G --> I["旋转因子 factor = exp(-2j·π·k/n)"]
  H --> I
  I --> J["蝶形合并：前一半 even+factor·odd"]
  J --> K["后一半 even-factor·odd"]
  K --> L["输出频谱 X"]
```

### 1.3 fft_iterative — 迭代 FFT

```mermaid
flowchart TD
  A["输入 x"] --> B["校验长度为 2 的幂"]
  B --> C["位反转重排"]
  C --> D["length = 2"]
  D --> E{"length <= n ?"}
  E -->|"否"| O["输出频谱 X"]
  E -->|"是"| F["wlen = exp(-2j·π/length)"]
  F --> G["逐块蝶形：u, v=x[i+half]·w"]
  G --> H["x[i]=u+v，x[i+half]=u-v"]
  H --> I["length = length × 2"]
  I --> E
```

### 1.4 rfft — 实信号半谱

```mermaid
flowchart TD
  A["输入实信号 x"] --> B{"长度为 2 的幂 ?"}
  B -->|"是"| C["fft_iterative(x)"]
  B -->|"否"| D["fft_recursive(x)"]
  D --> X["递归版仍校验 2 的幂，抛 ValueError"]
  C --> E["取前 n//2+1 项"]
  E --> F["输出正频率半谱"]
```

### 1.5 hann / hamming / blackman — 窗函数

```mermaid
flowchart TD
  A["输入窗长 n、sym"] --> B["i = 0..n-1"]
  B --> C["denom = n-1（sym）或 n（周期）"]
  C --> D["按系数套余弦公式生成长度 n 的窗"]
  D --> E["输出窗数组"]
```

### 1.6 power_spectrum — 加窗单边功率谱

```mermaid
flowchart TD
  A["输入 x, fs, window"] --> B["选择窗函数 w"]
  B --> C["xw = x × w"]
  C --> D["X = FFT(xw)"]
  D --> E["取正频率半谱 n//2+1"]
  E --> F["psd = |X|² / (fs · Σw²)"]
  F --> G["非 DC / Nyquist 项乘 2"]
  G --> H["输出 freqs, psd"]
```

## 2. basic_dsp.py — 基础数字信号处理

### 2.1 stft — 短时傅里叶变换

```mermaid
flowchart TD
  A["输入 x, fs, nperseg, noverlap, window"] --> B["校验 hop = nperseg-noverlap > 0"]
  B --> C["按 hop 滑动分帧"]
  C --> D["每帧加窗"]
  D --> E["逐帧 rfft"]
  E --> F["拼成 S（频率 × 帧数）"]
  F --> G["输出 freqs, t, S"]
```

### 2.2 autocorr — 自相关

```mermaid
flowchart TD
  A["输入 x"] --> B["nfft = next_pow2(2n-1)"]
  B --> C["S = FFT(x, nfft)"]
  C --> D["r = IFFT(|S|²)"]
  D --> E["取前 n 点并按 n-k 归一化"]
  E --> F["输出自相关序列"]
```

### 2.3 cross_corr — 互相关

```mermaid
flowchart TD
  A["输入 x, y"] --> B["nfft = next_pow2(nx+ny-1)"]
  B --> C["X = FFT(x)，Y = FFT(y)"]
  C --> D["r = IFFT(X · conj(Y))"]
  D --> E["fftshift 使零延时居中"]
  E --> F["输出互相关序列"]
```

### 2.4 welch_psd — Welch 平均周期图

```mermaid
flowchart TD
  A["输入 x, fs, nperseg, noverlap, window"] --> B["按 hop 分帧"]
  B --> C["每帧加窗后 rfft"]
  C --> D["累加各帧 |X|²"]
  D --> E["除以帧数"]
  E --> F["除以 fs·Σw² 归一化"]
  F --> G["单边谱非 DC / Nyquist 项乘 2"]
  G --> H["输出 freqs, psd"]
```

### 2.5 lfilter — IIR 滤波

```mermaid
flowchart TD
  A["输入 b, a, x"] --> B["按 a[0] 归一化系数"]
  B --> C["补齐到相同阶数"]
  C --> D["初始化状态寄存器 z"]
  D --> E["逐样本递推 y[n]"]
  E --> F["更新 z 并输出 y"]
```

### 2.6 fir_filter — FIR 卷积

```mermaid
flowchart TD
  A["输入 b, x"] --> B["初始化 y"]
  B --> C["遍历 x 与 b 的双重循环"]
  C --> D["y[i] += b[k]·x[i-k]"]
  D --> E["same 对齐输出 y"]
```

## 3. denoise.py — 去噪与预处理

### 3.1 detrend_demean — 去均值去趋势

```mermaid
flowchart TD
  A["输入 x"] --> B["x = x - mean(x)"]
  B --> C["scipy.signal.detrend(type=linear)"]
  C --> D["输出去趋势信号"]
```

### 3.2 hampel_filter — Hampel 去离群点

```mermaid
flowchart TD
  A["输入 x, window, n_sigma"] --> B["逐个中心点取局部窗口"]
  B --> C["计算中位数 med 与 MAD"]
  C --> D{"|x[i]-med| > n_sigma·1.4826·MAD ?"}
  D -->|"是"| E["x[i] 替换为 med"]
  D -->|"否"| F["保留原值"]
  E --> G["输出修正信号"]
  F --> G
```

### 3.3 bandpass — Butterworth 带通

```mermaid
flowchart TD
  A["输入 x, fs, low, high, order"] --> B["频率归一化到 Nyquist"]
  B --> C["设计 Butterworth 带通 b,a"]
  C --> D["filtfilt 零相位滤波"]
  D --> E["输出带通信号"]
```

### 3.4 denoise_svd — Hankel SVD 去噪

```mermaid
flowchart TD
  A["输入 x"] --> B{"len(x) > max_len ?"}
  B -->|"是"| C["按 step 抽稀"]
  B -->|"否"| D["保持原长"]
  C --> E["构造 Hankel 矩阵"]
  D --> E
  E --> F["SVD 分解 U,S,Vt"]
  F --> G["截断保留前 k 个奇异值"]
  G --> H["重建矩阵并对角平均"]
  H --> I["输出去噪信号"]
```

### 3.5 wavelet_denoise — 小波阈值去噪

```mermaid
flowchart TD
  A["输入 x, wavelet, level, mode"] --> B["pywt.wavedec 多层分解"]
  B --> C["由最细层系数估计噪声 σ"]
  C --> D["阈值 T = σ·sqrt(2ln n)"]
  D --> E["对各层细节系数软/硬阈值"]
  E --> F["pywt.waverec 重构"]
  F --> G["裁剪到原长度并输出"]
```

### 3.6 ssa — 奇异谱分析

```mermaid
flowchart TD
  A["输入 x, window_len, n_components"] --> B["构造轨迹 Hankel 矩阵"]
  B --> C["SVD 分解"]
  C --> D["按奇异值分组"]
  D --> E["各成分对角平均重建"]
  E --> F["components 与 reconstructed 输出"]
```

## 4. spectral_enhance.py — 谱增强与解调

### 4.1 hilbert_envelope — Hilbert 包络

```mermaid
flowchart TD
  A["输入 x"] --> B["scipy.hilbert 构造解析信号"]
  B --> C["取解析信号模值"]
  C --> D["输出包络"]
```

### 4.2 envelope_spectrum — 包络谱

```mermaid
flowchart TD
  A["输入 x, fs, low, high"] --> B{"low/high 给定 ?"}
  B -->|"是"| C["带通滤波"]
  B -->|"否"| D["直接用 x"]
  C --> E["Hilbert 包络"]
  D --> E
  E --> F["去均值"]
  F --> G["FFT 取幅值"]
  G --> H["输出 freqs, spec"]
```

### 4.3 real_cepstrum — 实倒谱

```mermaid
flowchart TD
  A["输入 x"] --> B["X = rfft(x)"]
  B --> C["log|X| + eps"]
  C --> D["irfft 得到实倒谱"]
  D --> E["输出倒谱序列"]
```

### 4.4 select_band_by_envelope_kurtosis — 包络峭度选带

```mermaid
flowchart TD
  A["输入 x, fs, low, high, n_bands"] --> B["在 low~high 生成候选中心"]
  B --> C["对每个中心构造带通"]
  C --> D["Hilbert 包络"]
  D --> E["计算包络峭度"]
  E --> F{"是否当前最大 ?"}
  F -->|"是"| G["记录该带通信号"]
  F -->|"否"| H["继续下一个中心"]
  H --> C
  G --> I["输出最优带通信号"]
```

### 4.5 fast_kurtogram — 简化 Fast Kurtogram

```mermaid
flowchart TD
  A["输入 x, fs, n_levels, low, high"] --> B["逐层生成 2^level 个八度带"]
  B --> C["每个带做带通"]
  C --> D["Hilbert 包络"]
  D --> E["计算包络峭度"]
  E --> F["汇总所有候选带"]
  F --> G["取峭度最大的频带"]
  G --> H["输出 dict：center/band/low/high/kurtosis"]
```

## 5. decompose.py — 自适应分解与时频

### 5.1 emd_decompose — EMD/EEMD/CEEMDAN

```mermaid
flowchart TD
  A["输入 x, method, select"] --> B{"method ?"}
  B -->|"emd"| C["PyEMD.EMD 分解"]
  B -->|"eemd"| D["PyEMD.EEMD 分解"]
  B -->|"ceemdan"| E["PyEMD.CEEMDAN 分解"]
  C --> F["得到 IMF 集合"]
  D --> F
  E --> F
  F --> G{"select == max_kurtosis ?"}
  G -->|"是"| H["返回峭度最大的 IMF"]
  G -->|"否"| I["返回全部 IMF"]
```

### 5.2 vmd_component — VMD

```mermaid
flowchart TD
  A["输入 x, fs, K, alpha, tau, ..."] --> B["vmdpy.VMD 分解"]
  B --> C["得到 K 个模态"]
  C --> D["计算各模态峭度"]
  D --> E["返回峭度最大的模态"]
```

### 5.3 cwt_scalogram — 连续小波变换

```mermaid
flowchart TD
  A["输入 x, fs, wavelet, max_scale"] --> B["scales = 1..max_scale-1"]
  B --> C["pywt.cwt 计算系数"]
  C --> D["得到 coef 与对应频率"]
  D --> E["输出 coef, freqs"]
```

### 5.4 ewt — 经验小波变换

```mermaid
flowchart TD
  A["输入 x, fs, N, gamma"] --> B["FFT 得到幅值谱"]
  B --> C["找局部极大值（谱峰）"]
  C --> D["相邻峰中点为频带边界"]
  D --> E["按 gamma 构造 Meyer 型小波"]
  E --> F["各带频谱 × 小波后 IFFT"]
  F --> G["输出 modes, boundaries_hz"]
```

### 5.5 sst — 同步压缩变换

```mermaid
flowchart TD
  A["输入 x, fs, wavelet, max_scale"] --> B["CWT 得到 W(a,b)"]
  B --> C["对相位沿时间展开并求导"]
  C --> D["换算瞬时频率"]
  D --> E["把 |W| 累加到瞬时频率 bin"]
  E --> F["输出 Tx, freqs, t"]
```

## 6. order_analysis.py — 阶比分析

### 6.1 angular_resample — 角域重采样

```mermaid
flowchart TD
  A["输入 x, fs, rpm"] --> B["转频 fr = rpm/60"]
  B --> C["相位 = cumsum(fr)/fs"]
  C --> D["每转采样点数 spr"]
  D --> E["生成等角度网格"]
  E --> F["在角度网格上插值"]
  F --> G["输出角域信号, spr"]
```

### 6.2 order_spectrum — 阶次谱

```mermaid
flowchart TD
  A["输入 x, fs, rpm"] --> B["角域重采样"]
  B --> C["对角域信号 FFT"]
  C --> D["横轴换算为阶次"]
  D --> E["输出 orders, spec"]
```

## 7. interp.py — 插值

### 7.1 linear_interp — 线性插值

```mermaid
flowchart TD
  A["输入 xp, fp, x"] --> B["校验 xp/fp 等长"]
  B --> C["searchsorted 定位区间"]
  C --> D["按斜率线性插值"]
  D --> E["边界外保持端点值"]
  E --> F["输出 y"]
```

### 7.2 natural_cubic_spline — 自然三次样条

```mermaid
flowchart TD
  A["输入 xp, fp, x"] --> B{"点数 < 3 ?"}
  B -->|"是"| C["退化为线性插值"]
  B -->|"否"| D["校验 xp 严格递增"]
  D --> E["构造三对角方程"]
  E --> F["Thomas 算法求二阶导数 M"]
  F --> G["按样条多项式求值"]
  G --> H["输出 y"]
```

## 8. peak_detect.py — 峰值检测

### 8.1 find_peaks — 局部极大值检测

```mermaid
flowchart TD
  A["输入 x, height, distance"] --> B["扫描找左升右降候选峰"]
  B --> C["平台顶取中心"]
  C --> D{"height 给定 ?"}
  D -->|"是"| E["剔除低于 height 的峰"]
  D -->|"否"| F["保留全部候选"]
  E --> G{"distance > 1 ?"}
  F --> G
  G -->|"是"| H["按峰高降序贪心保留间距足够的峰"]
  G -->|"否"| I["直接输出"]
  H --> J["输出升序峰索引"]
```

## 9. pipeline.py — 真实数据流水线

### 9.1 read_meta — 读 CSV 元信息

```mermaid
flowchart TD
  A["输入 CSV 路径"] --> B["读取前 3 行"]
  B --> C["解析采样率、起始时间、通道、列名"]
  C --> D["输出 meta dict"]
```

### 9.2 load_signal — 读信号列

```mermaid
flowchart TD
  A["输入路径, max_rows"] --> B["跳过前 3 行"]
  B --> C["只读第 2 列"]
  C --> D["转 float32 一维数组"]
  D --> E["输出信号"]
```

### 9.3 decimate — 整倍抽取

```mermaid
flowchart TD
  A["输入 x, fs, target_fs"] --> B{"fs <= target_fs ?"}
  B -->|"是"| C["不抽取，原样返回"]
  B -->|"否"| D["q = round(fs/target_fs)"]
  D --> E["scipy.signal.decimate(q, fir, zero_phase)"]
  E --> F["输出新信号, fs/q"]
```

### 9.4 report_peaks — 打印主要谱峰

```mermaid
flowchart TD
  A["输入 freqs, mag, label, 参数"] --> B["转相对 dB 谱"]
  B --> C["prominence + distance 找峰"]
  C --> D["按幅值排序"]
  D --> E["打印前 n_top 个峰"]
```

### 9.5 band_power_summary — 频带能量占比

```mermaid
flowchart TD
  A["输入 f, p"] --> B["总能量 trapz(p,f)"]
  B --> C["逐个频带积分"]
  C --> D["计算占比并打印"]
```

### 9.6 analyze — 完整分析流水线

```mermaid
flowchart TD
  A["读取 CSV"] --> B["截取 / 抽取（可选）"]
  B --> C["去直流与线性趋势"]
  C --> D["Welch PSD"]
  C --> E["Hilbert 包络谱"]
  C --> F["包络平方的实倒谱"]
  C --> G["Fast Kurtogram 选带"]
  D --> H["谱峰报告 + 频带能量"]
  E --> H
  F --> I["包络倒谱图"]
  G --> I
  H --> J["绘制 3×2 子图"]
  I --> J
  J --> K["保存 PNG"]
```
