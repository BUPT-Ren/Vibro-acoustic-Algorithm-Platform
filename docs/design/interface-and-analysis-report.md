# vibroacoustic 算法库接口说明与分析报告

> 更新时间：2026-12-22
> 范围：Web 算法目录 49 个入口、双通道相干专用接口及 Python 包公开函数
> 验证数据：放散7（正常：稳压-3KPA.csv；泄漏：放-3KPA.csv），采样率 1.024 MHz
>
> 配套图文版：
> [`results/算法流程图/算法流程与实现说明合集.pdf`](../../results/算法流程图/算法流程与实现说明合集.pdf)

## 1. 总览

### 1.1 背景与定位

本库面向声振一体化传感器的故障信号增强与智能识别场景，把调研与精简实现阶段沉淀的信号处理算法整理成一个可 `pip install`、可直接 `import` 的 Python 包 `vibroacoustic`。核心链路为：

读取信号 → 预处理/去噪 → 谱分析与谱增强/解调 → 时频分解 → 特征与识别。

### 1.2 包结构

```text
vibroacoustic/
├── fft.py              基础谱分析（DFT/FFT/窗/功率谱，从零实现）
├── basic_dsp.py        基础数字信号处理（STFT/相关/Welch/双通道相干/滤波）
├── denoise.py          去噪与预处理（去趋势/Hampel/带通/SVD/小波/SSA）
├── spectral_enhance.py 谱增强与解调（包络/倒谱/峭度选带/Kurtogram）
├── decompose.py        自适应分解与时频（EMD/VMD/EWT/SST/CWT）
├── order_analysis.py   阶比分析（角域重采样/阶次谱）
├── interp.py           插值（线性/三次样条）
├── peak_detect.py      峰值检测
└── pipeline.py         真实 CSV 数据流水线（读/处理/出图）
```

### 1.3 依赖

| 依赖 | 是否必需 | 用途 |
| --- | --- | --- |
| numpy | 必需 | 数值计算、FFT |
| scipy | 必需 | signal / linalg / stats |
| PyWavelets（pywt） | 可选 | 小波去噪、CWT、SST |
| PyEMD（EMD-signal） | 可选 | EMD / EEMD / CEEMDAN |
| vmdpy | 可选 | VMD |
| pandas + matplotlib | 可选 | `pipeline` 读 CSV、出图 |

安装：`pip install vibroacoustic`；可选全量：`pip install vibroacoustic[full]`。

## 2. 接口总览

| 模块 | 接口 | 输入 | 输出 | 外部依赖 |
| --- | --- | --- | --- | --- |
| fft | dft | 一维信号 x | 一维复数谱 | numpy |
| fft | fft_recursive | 一维信号 x（长度须为 2 的幂） | 一维复数谱 | numpy |
| fft | fft_iterative | 一维信号 x（长度须为 2 的幂） | 一维复数谱 | numpy |
| fft | rfft | 一维实信号 x（长度须为 2 的幂） | 正频率半谱（n/2+1） | numpy |
| fft | hann / hamming / blackman | n, sym | 一维窗函数 | numpy |
| fft | power_spectrum | x, fs, window | (freqs, psd) | numpy |
| basic_dsp | stft | x, fs, nperseg, noverlap, window | (freqs, t, S) | numpy |
| basic_dsp | autocorr | x | 一维自相关 | numpy |
| basic_dsp | cross_corr | x, y | 一维互相关（居中） | numpy |
| basic_dsp | welch_psd | x, fs, nperseg, noverlap, window | (freqs, psd) | numpy |
| basic_dsp | coherence_analysis | x, y, fs, nperseg, noverlap, window | dict（相干度/相位/相干输出等） | numpy/scipy |
| basic_dsp | magnitude_squared_coherence | x, y, fs, nperseg, noverlap, window | (freqs, coherence) | numpy/scipy |
| basic_dsp | lfilter | b, a, x | 一维滤波结果 | numpy |
| basic_dsp | fir_filter | b, x | 一维卷积结果 | numpy |
| denoise | detrend_demean | x | 一维去均值去趋势信号 | scipy |
| denoise | hampel_filter | x, window, n_sigma | 一维离群点修正信号 | numpy |
| denoise | bandpass | x, fs, low, high, order | 一维带通滤波信号 | scipy |
| denoise | denoise_svd | x, keep_components, max_len | 一维 SVD 重建信号 | scipy |
| denoise | wavelet_denoise | x, wavelet, level, mode | 一维小波去噪信号 | pywt |
| denoise | ssa | x, window_len, n_components | (components, reconstructed) | numpy |
| spectral_enhance | hilbert_envelope | x | 一维包络 | scipy |
| spectral_enhance | bandpass | x, fs, low, high, order | 一维带通滤波信号 | scipy |
| spectral_enhance | envelope_spectrum | x, fs, low, high | (freqs, spec) | numpy/scipy |
| spectral_enhance | real_cepstrum | x | 一维实倒谱 | numpy |
| spectral_enhance | select_band_by_envelope_kurtosis | x, fs, low, high, n_bands, bandwidth | 一维最优带通信号 | scipy |
| spectral_enhance | fast_kurtogram | x, fs, n_levels, low, high | dict（最佳频带+峭度） | scipy |
| decompose | emd_decompose | x, method, select | 一维 IMF（或全部 IMF） | PyEMD |
| decompose | vmd_component | x, fs, K, alpha, tau, DC, init, tol | 一维分量 | vmdpy |
| decompose | cwt_scalogram | x, fs, wavelet, max_scale | (coef, freqs) | pywt |
| decompose | ewt | x, fs, N, gamma | (modes, boundaries_hz) | numpy |
| decompose | sst | x, fs, wavelet, max_scale, n_freqs | (Tx, freqs, t) | pywt |
| order_analysis | angular_resample | x, fs, rpm | (angular_signal, samples_per_rev) | numpy |
| order_analysis | order_spectrum | x, fs, rpm | (orders, spec) | numpy |
| interp | linear_interp | xp, fp, x | 一维插值结果 | numpy |
| interp | natural_cubic_spline | xp, fp, x | 一维插值结果 | numpy |
| peak_detect | find_peaks | x, height, distance | 一维峰值索引 | numpy |
| pipeline | read_meta | path | dict（fs 等元信息） | 无 |
| pipeline | load_signal | path, max_rows | 一维 float32 信号 | pandas |
| pipeline | decimate | x, fs, target_fs | (新信号, 新采样率) | scipy |
| pipeline | report_peaks | freqs, mag, label, ... | 打印（返回 None） | scipy |
| pipeline | band_power_summary | f, p | 打印（返回 None） | numpy |
| pipeline | analyze | path, outdir, ... | 打印并保存 PNG | pandas/matplotlib |

## 3. 逐接口说明与分析

### 3.1 fft.py — 基础谱分析

本模块所有 FFT 从零实现，不调用 `numpy.fft` / `scipy.signal`，用于理解算法内部原理与教学对照。

#### dft(x)

- 输入：`x`：一维时域信号，任意长度（复数亦可）
- 输出：一维复数数组 `X[k] = Σ x[t]·exp(-2πj·k·t/n)`
- 分析：朴素离散傅里叶变换，复杂度 O(n²)，且用稠密矩阵 `outer(k,t)` 计算，内存 O(n²)。仅适合小长度与对照验证，工程直接用 `numpy.fft` 更快。

#### fft_recursive(x)

- 输入：`x`：一维信号，长度必须为 2 的幂
- 输出：一维复数频谱
- 分析：Cooley-Tukey 递归 FFT，按奇偶拆分递归合并，复杂度 O(n log n)。递归深度 log2(n)，受 Python 递归深度限制，超长信号建议用迭代版。

#### fft_iterative(x)

- 输入：`x`：一维信号，长度必须为 2 的幂
- 输出：一维复数频谱
- 分析：位反转重排 + 蝶形合并的迭代 FFT，避免递归开销，与 `numpy.fft.fft` 误差在 1e-13 量级（已自测）。

#### rfft(x)

- 输入：`x`：一维实信号，长度必须为 2 的幂
- 输出：正频率半谱，长度 `n//2+1`
- 分析：实信号 FFT，利用共轭对称只取前半谱，是功率谱/包络谱的基础。

#### hann(n, sym=True) / hamming(n, sym=True) / blackman(n, sym=True)

- 输入：`n`：窗长；`sym`：是否对称窗（默认 True）
- 输出：长度 n 的一维窗函数
- 分析：三种常用窗。汉宁窗旁瓣低、主瓣宽，适合通用谱分析；布莱克曼窗旁瓣更低但主瓣更宽，适合需要高动态范围的场景。

#### power_spectrum(x, fs, window="hann")

- 输入：`x`：实信号（长度须为 2 的幂）；`fs`：采样率；`window`：`"hann"/"hamming"/"blackman"/其他`
- 输出：`(freqs, psd)`，单边功率谱
- 分析：加窗 → FFT → 取幅值平方 → 按窗能量归一化 → 非 DC/Nyquist 项能量翻倍得到单边谱。分辨率 `fs/n`。

### 3.2 basic_dsp.py — 基础数字信号处理

#### stft(x, fs, nperseg=256, noverlap=None, window="hann")

- 输入：`x`：信号；`fs`：采样率；`nperseg`：每帧长度；`noverlap`：重叠点数（默认 nperseg/2）；`window`：`"hann"/None/数组`
- 输出：`(freqs, t, S)`，`S` 形状 `(nperseg//2+1, n_frames)`
- 分析：滑动分帧 + 加窗 + FFT，给出时频幅度谱。频率分辨率由 `nperseg` 决定，时间分辨率由帧移 `nperseg-noverlap` 决定，二者相互制约。

#### autocorr(x)

- 输入：`x`：一维信号
- 输出：长度 n 的一维自相关序列
- 分析：用 Wiener-Khinchin 定理 `r = ifft(|fft(x)|²)` 计算，并做无偏归一化。用于检测信号中的周期性/冲击重复频率。

#### cross_corr(x, y)

- 输入：`x`、`y`：两个一维信号
- 输出：长度 `len(x)+len(y)-1` 的互相关序列（以零延迟为中心对齐）
- 分析：FFT 实现，比直接卷积快，可用于估计两路声/振信号之间的时延。

#### welch_psd(x, fs, nperseg=256, noverlap=None, window="hann")

- 输入：`x`：信号；`fs`：采样率；`nperseg`：每段长度；`noverlap`：重叠点数（默认一半）；`window`：窗
- 输出：`(freqs, psd)` 单边功率谱密度
- 分析：Welch 平均周期图——分帧、加窗、各帧周期图平均，显著降低功率谱估计方差。`nperseg` 越大频率分辨率越高但方差越大，需权衡。这是本项目最常用的谱估计接口。

#### coherence_analysis(x, y, fs, nperseg=256, noverlap=None, window="hann")

- 输入：`x` 参考通道、`y` 响应通道；`fs` 采样率；`nperseg` Welch 子窗长度；`noverlap` 重叠点数；`window` 窗函数
- 输出：字典，包含 `f`、`coherence`（幅值平方相干 γ²，0–1）、`phase_deg`（互谱相位差）、`coherent_output_psd`（Pyy·γ²）、`pxx`、`pyy` 和 `csd`
- 分析：分别计算两通道自功率谱和互功率谱，再按 γ² = |Pxy|²/(Pxx·Pyy) 得到频域相干度。γ² 接近 1 表示两通道在该频率具有稳定线性共同成分，接近 0 表示独立噪声、信噪比低或关系非平稳。相位差是 y 相对 x 的角度，仅在 γ² 高时有解释意义。
- 初测：蚌埠直管与回弯同工况底噪/泄漏在 1 kHz 以下都有很强的共同低频相干，整体 γ² 差异较小；该指标更适合作为双通道质量控制、共同源识别和辅助特征，不能单独作为泄漏判据。

#### magnitude_squared_coherence(x, y, fs, nperseg=256, noverlap=None, window="hann")

- 输入：同 `coherence_analysis`
- 输出：`(freqs, coherence)` 二元组，适合快速调用和算法目录演示
- 分析：`coherence_analysis` 的轻量封装，只返回频率轴与 γ²。Web 工作台另有 `/api/coherence` 专用接口，用于直接读取 AIN1/AIN2 CSV、跨段聚合和输出三张交互图。

#### lfilter(b, a, x)

- 输入：`b`：分子系数；`a`：分母系数；`x`：信号
- 输出：长度 `len(x)` 的一维滤波结果
- 分析：IIR 直接型 II 转置结构差分方程，公式与 `scipy.signal.lfilter` 一致（已自测误差为 0）。适合实时/逐样本滤波。

#### fir_filter(b, x)

- 输入：`b`：FIR 系数；`x`：信号
- 输出：长度 `len(x)` 的一维卷积结果（对齐 `same`）
- 分析：FIR 直接卷积，线性相位、无条件稳定，适合需要严格相位特性的场景。

### 3.3 denoise.py — 去噪与预处理

#### detrend_demean(x)

- 输入：`x`：一维信号
- 输出：一维 float64 数组（去均值 + 去线性趋势）
- 分析：先减均值，再 `scipy.signal.detrend` 去线性趋势，消除直流与缓慢漂移，是后续谱分析的常规第一步。

#### hampel_filter(x, window=5, n_sigma=3.0)

- 输入：`x`：信号；`window`：滑动窗宽；`n_sigma`：阈值倍数
- 输出：一维信号（离群点被替换为局部中位数）
- 分析：Hampel 辨识器——用局部中位数 + 1.4826·MAD 估计尺度，把超出 `n_sigma` 倍尺度的点替换为中位数，稳健剔除脉冲型离群点。

#### bandpass(x, fs, low, high, order=4)

- 输入：`x`：信号；`fs`：采样率；`low`/`high`：通带；`order`：Butterworth 阶数
- 输出：一维带通信号
- 分析：Butterworth 带通 + 零相位 `filtfilt`（前向后向滤波，无相位失真）。`low`/`high` 会被夹在 `(1e-6, nyquist)` 内，避免非法频率。

#### denoise_svd(x, keep_components=None, max_len=2000)

- 输入：`x`：信号；`keep_components`：保留奇异值个数；`max_len`：超过则抽稀
- 输出：一维重建信号
- 分析：构造 Hankel 矩阵 → SVD → 只保留前若干奇异值重建，保留能量大的主成分、抑制噪声。`keep_components=None` 时默认保留 5% 奇异值。长信号会先抽稀到 `max_len`。

#### wavelet_denoise(x, wavelet="db4", level=None, mode="soft")

- 输入：`x`：信号；`wavelet`：小波名；`level`：分解层数；`mode`：`"soft"/"hard"`
- 输出：一维去噪信号（长度同输入）
- 分析：小波分解 → 用最细层系数估计噪声 `σ` → 通用阈值（VisuShrink）收缩细节系数 → 重构。软阈值更平滑、硬阈值保幅更好，适合保留冲击成分、抑制高频噪声。依赖 PyWavelets。

#### ssa(x, window_len=None, n_components=None)

- 输入：`x`：信号；`window_len`：嵌入窗长 L（默认 n/2）；`n_components`：保留成分数（默认全部）
- 输出：`(components, reconstructed)`，`components` 形状 `(n_components, n)`，`reconstructed` 为保留成分之和
- 分析：奇异谱分析——轨迹矩阵 SVD 分解 → 各奇异值三元组对角平均重建成分。用于分离趋势、周期与噪声子空间，是非参数、无基函数假设的分解方法。

### 3.4 spectral_enhance.py — 谱增强与解调

本模块针对“FFT 后弱故障特征难以肉眼观察”的问题，把冲击类故障特征放大到包络谱、倒谱与共振带中。

#### hilbert_envelope(x)

- 输入：`x`：一维信号
- 输出：一维包络（解析信号模值）
- 分析：Hilbert 变换构造解析信号，取其模值得到包络，是包络谱解调的基础。

#### bandpass(x, fs, low, high, order=4)

- 输入/输出：同 3.3 的 `bandpass`
- 分析：与 denoise 中的同名函数一致，放在本模块供包络谱、选带内部调用。

#### envelope_spectrum(x, fs, low=None, high=None)

- 输入：`x`：信号；`fs`：采样率；`low`/`high`：可选，先带通再解调
- 输出：`(freqs, spec)` 包络谱
- 分析：（可选带通 →）Hilbert 包络 → 去均值 → FFT。包络谱能把调制/冲击重复频率显出来，是滚动体、齿轮等冲击类故障的核心分析手段。

#### real_cepstrum(x)

- 输入：`x`：一维信号
- 输出：一维实倒谱，长度同输入
- 分析：对幅值谱取对数再逆 FFT。把频域中的边带族压缩成倒频域单峰，用于检测周期调制与回声/谐波族。

#### select_band_by_envelope_kurtosis(x, fs, low, high, n_bands=8, bandwidth=None)

- 输入：`x`：信号；`fs`：采样率；`low`/`high`：扫描范围；`n_bands`：候选中心数；`bandwidth`：带通带宽（默认范围的 1/4）
- 输出：一维信号（包络峭度最大的带通结果）
- 分析：轻量 Protrugram——在候选频带内扫中心频率，选包络峭度最大的频带作为共振解调输入。用于定位承载故障信息的共振频带。

#### fast_kurtogram(x, fs, n_levels=4, low=None, high=None)

- 输入：`x`：信号；`fs`：采样率；`n_levels`：层数；`low`/`high`：可选扫描范围
- 输出：`dict{center, bandwidth, low, high, kurtosis, bands}`，`bands` 为所有候选带明细
- 分析：谱峭度选带——按 2^level 个对数频带逐带带通，计算包络峭度，取最大者。注意这是简化 octave-band 版，非 Antoni 精确 Fast Kurtogram（精确版是 MATLAB 实现）。共振带峭度越高，通常冲击性故障越明显。

### 3.5 decompose.py — 自适应分解与时频分析

#### emd_decompose(x, method="emd", select="max_kurtosis")

- 输入：`x`：信号；`method`：`"emd"/"eemd"/"ceemdan"`；`select`：`"max_kurtosis"` 或 None
- 输出：`select="max_kurtosis"` 时返回峭度最大的单条 IMF（一维），否则返回全部 IMF（二维）
- 分析：经验模态分解，自适应地把信号拆成本征模态函数，无需预设基函数。EEMD/CEEMDAN 通过加噪声/自适应噪声改善模态混叠。依赖 PyEMD（EMD-signal）。

#### vmd_component(x, fs, K=4, alpha=2000, tau=0.0, DC=0, init=1, tol=1e-7)

- 输入：`x`：信号；`fs`：采样率；`K`：模态数；`alpha`：数据保真平衡参数；`tau`：噪声容限；`DC`/`init`/`tol`：VMD 细节参数
- 输出：峭度最大的单条模态（一维）
- 分析：变分模态分解，把信号分解为 K 个带限模态，相比 EMD 有更好的理论框架和抗噪/抗模态混叠能力。依赖 vmdpy。

#### cwt_scalogram(x, fs, wavelet="morl", max_scale=128)

- 输入：`x`：信号；`fs`：采样率；`wavelet`：小波名；`max_scale`：最大尺度
- 输出：`(coef, freqs)`，`coef` 形状 `(max_scale-1, n)`
- 分析：连续小波变换尺度图，多分辨率观察时频结构，适合非平稳信号。依赖 PyWavelets。

#### ewt(x, fs, N=None, gamma=None)

- 输入：`x`：信号；`fs`：采样率；`N`：可选，保留谱峰个数；`gamma`：可选过渡带宽系数
- 输出：`(modes, boundaries_hz)`，`modes` 形状 `(M, n)`，`boundaries_hz` 长度 `M+1`
- 分析：经验小波变换（Gilles 2013）——FFT 幅值谱找局部极大值，相邻极大值中点作为频带边界，每段构造 Meyer 型经验小波再 IFFT 得到各模态。纯 numpy 实现。

#### sst(x, fs, wavelet="morl", max_scale=128, n_freqs=None)

- 输入：`x`：信号；`fs`：采样率；`wavelet`：小波名；`max_scale`：最大尺度；`n_freqs`：频率 bin 数
- 输出：`(Tx, freqs, t)`，`Tx` 形状 `(n_freqs, n)`
- 分析：同步压缩变换（Daubechies 2011）——CWT 后沿时间轴求相位瞬时频率，把能量“压缩”到瞬时频率上，显著提高时频脊的清晰度。这是教学简化版，生产建议用 `ssqueezepy`。依赖 PyWavelets。

### 3.6 order_analysis.py — 阶比分析

针对变转速设备：角域重采样后再做 FFT，使谱峰落在稳定的“阶次”上，而不是随转速漂移的频率上。

#### angular_resample(x, fs, rpm)

- 输入：`x`：信号；`fs`：采样率；`rpm`：转速（标量=恒转速，或与 x 等长的转速序列）
- 输出：`(angular_signal, samples_per_rev)`
- 分析：由转速积分得到累计转数相位，再在等角度网格上插值重采样，把等时间采样转为等角度采样（COT）。

#### order_spectrum(x, fs, rpm)

- 输入：同 `angular_resample`
- 输出：`(orders, spec)`，横轴为阶次
- 分析：角域重采样后 FFT。阶次 = 频率 / 转频，1x 为转频成分、2x 为二倍频等，适合齿轮/轴承等旋转机械的变转速诊断。

### 3.7 interp.py — 插值

#### linear_interp(xp, fp, x)

- 输入：`xp`/`fp`：已知点；`x`：查询点（可数组）
- 输出：一维插值结果
- 分析：向量化线性插值，边界外保持端点值，对标 `numpy.interp`。

#### natural_cubic_spline(xp, fp, x)

- 输入：`xp`（严格递增）/`fp`：已知点；`x`：查询点
- 输出：一维插值结果
- 分析：自然三次样条（两端二阶导数为 0），用 Thomas 算法解三对角方程求各段二阶导数，对标 `scipy.interpolate.CubicSpline(bc_type='natural')`。

### 3.8 peak_detect.py — 峰值检测

#### find_peaks(x, height=None, distance=1)

- 输入：`x`：一维信号；`height`：峰值最小幅度；`distance`：相邻峰最小间隔
- 输出：一维整数数组（峰值索引，升序）
- 分析：左升右降找候选峰（含平台取中心），再按 `height` 过滤、按 `distance` 按幅值从大到小贪心保留。对标 `scipy.signal.find_peaks`（已自测索引一致）。

### 3.9 pipeline.py — 真实 CSV 数据流水线

真实采集 CSV 前 3 行为元信息：`Sampling,<fs>,Save start time,<时间>`、`ax+b,CH1(...)`、`Time(s),dev1/AIN1`，之后为两列“时间,信号”。

#### read_meta(path)

- 输入：`path`：CSV 路径
- 输出：`dict{fs, start_time, channel, columns}`
- 分析：读取前 3 行元信息，解析采样率、起始时间、通道与列名。

#### load_signal(path, max_rows=None)

- 输入：`path`：CSV 路径；`max_rows`：最多读取数据行数
- 输出：一维 float32 信号（只读第 2 列）
- 分析：用 pandas 跳过前 3 行、只取信号列，适合超大 CSV 的按需读取。

#### decimate(x, fs, target_fs)

- 输入：`x`：信号；`fs`：采样率；`target_fs`：目标采样率
- 输出：`(新信号, 新采样率)`
- 分析：若 `fs > target_fs` 则按整数倍 `scipy.signal.decimate` 抽取，降低数据量。

#### report_peaks(freqs, mag, label, min_prom_db=20.0, distance_hz=100.0, n_top=12)

- 输入：`freqs`/`mag`：谱；`label`：标签；`min_prom_db`/`distance_hz`/`n_top`：峰检测参数
- 输出：打印主要谱峰（返回 None）
- 分析：把谱转 dB 后用 prominence 找峰，打印前 `n_top` 个主要峰。

#### band_power_summary(f, p)

- 输入：`f`/`p`：谱
- 输出：打印 4 个频带能量占比（返回 None）
- 分析：按 0–1k、1k–10k、10k–100k、100k–500k Hz 汇总能量占比，用于判断能量分布是否向高频偏移。

#### analyze(path, outdir, seg_sec=None, decimate_fs=None, max_rows=None, cep_max_ms=50.0, env_max_hz=None)

- 输入：`path`：CSV 路径；`outdir`：输出目录；`seg_sec`：只取前 N 秒；`decimate_fs`：目标采样率；`max_rows`：最多读取行数；`cep_max_ms`：倒谱最大 quefrency；`env_max_hz`：包络谱横轴上限（None 时高频数据自动取 2 kHz）
- 输出：打印统计/谱峰/频带能量，并保存 3×2 子图 PNG
- 分析：完整流水线——读取 → 去直流/趋势 → Welch PSD → Hilbert 包络谱 → 倒谱 → 简化 Kurtogram 选带 → 峰检测 → 出图。是可编程调用 + 命令行入口（`python -m scripts.analysis.run_real_pipeline <csv>`）共用的核心。绘图时包络谱默认缩放到 0–2 kHz，避免有用信息挤在 0–Nyquist 最左侧；大频率范围统一用 kHz，波形最多显示 2000 点。

## 4. 真实数据验证（放散7）

### 4.1 验证结论

42 个公开接口全部在放散7真实数据上跑通（0 失败）。其中 `emd_decompose`、`vmd_component` 需要先安装 PyEMD / vmdpy（已安装：PyEMD 0.2.15、vmdpy 0.2）。

### 4.2 正常 vs 泄漏关键指标

数据：`稳压-3KPA.csv`（正常）、`放-3KPA.csv`（泄漏），采样率 1.024 MHz，各取 20 万点（约 0.2 s）。

| 指标 | 稳压-3KPA（正常） | 放-3KPA（泄漏） |
| --- | --- | --- |
| 0–1 kHz 能量占比 | 81.27% | 63.88% |
| 1–10 kHz 能量占比 | 7.23% | 12.64% |
| 10–100 kHz 能量占比 | 9.36% | 19.14% |
| 100–500 kHz 能量占比 | 2.11% | 4.28% |
| Welch 主峰（≥10 dB prominence） | 1437.5 Hz | 无明显谱峰 |
| 包络谱主峰 | 261.1 Hz | 10.2 Hz |
| Kurtogram 最佳共振带 | 10.24–26.52 kHz | 16.48–20.91 kHz |
| 共振带包络峭度 | 0.558 | 0.534 |

### 4.3 分析

从频带能量看，泄漏状态下 0–1 kHz 低频能量占比从 81.27% 下降到 63.88%，能量明显向 1–100 kHz 中高频转移，这与项目前期 `scripts/analysis/compare_features.py` 得到的“泄漏时高频能量占比升高”结论一致，是一个可解释、易工程化的判别特征。

包络谱上，正常样本在 261.1 Hz 有清晰主峰，并伴有一组高频边带；泄漏样本主峰落到 10.2 Hz 的低频波动上，且整体谱峰相对分散。提示两者的调制/冲击结构不同，可作为分类特征之一。

Kurtogram 选出的共振带都在约 10–27 kHz 区间，但两样本峭度都偏低（约 0.5–0.6），说明这 0.2 s 单段内冲击性并不强。需要特别说明：以上仅为单段、约 0.2 s 数据的粗看，要形成可靠结论仍需按多文件、多工况做统计对比（可复用 `scripts/analysis/compare_features.py` 的流程）。

## 5. 结论与建议

1. 库已可安装、可导入，42 个接口输入输出清晰、在真实数据上全部可运行。
2. 核心链路“预处理 → 谱分析 → 包络/倒谱增强 → 谱峭度选带 → 特征”已贯通，可作为后续真实数据迁移与泛化测试的基线。
3. 已知待办：`fast_kurtogram` 为简化 octave-band 版；EWT/SST 为教学简化版（生产可换 `ssqueezepy`/`dsatools`）；阶比分析的 `rpm` 目前需外部提供（无转速通道时需估计）。
4. 建议下一步：接入公司更多真实数据，按文件级切分做统计对比，并固定一份可重复运行的验证脚本。

## 6. 新增：26 维特征提取与批量诊断（2026-11-30）

新增 `vibroacoustic/features.py`，把一段信号压缩成定长特征向量，供后续分类使用：

| 分组 | 数量 | 特征 |
| --- | --- | --- |
| 时域 | 12 | mean / std / rms / peak / ptp / variance / skewness / kurtosis / crest_factor / shape_factor / impulse_factor / clearance_factor |
| 频域 | 9 | spectral_centroid / spectral_spread / spectral_skewness / spectral_kurtosis / spectral_rolloff / spectral_flatness / dominant_freq / dominant_amp / spectral_entropy |
| 包络谱 | 4 | env_peak_freq / env_peak_amp / env_centroid / env_crest |
| 非线性 | 1 | sample_entropy（样本熵） |

新增公开函数 3 个：`extract_features`、`extract_features_vector`、`sample_entropy`（另有常量 `FEATURE_NAMES`），包内函数接口由 42 个增至 45 个。

Web 前端新增分组“特征与诊断 (features)”，算法“26 维特征提取”输出 26 行特征表。

批量脚本 `scripts/analysis/extract_dataset_features.py`：

- 对放散7 中 8 个明确标注文件（3 正常 / 5 泄漏）批量提取 26 维特征；
- 输出 `results/放散7_26维特征.csv`（label + file + 26 维，共 28 列）；
- 用决策树桩（深度 1）做留一交叉验证，当前 LOO 准确率 1.000，判别规则为
  `env_peak_freq <= 17.92 Hz → 泄漏`、`> 17.92 Hz → 正常`；
- 该结果与前期“正常包络谱主峰约 261 Hz、泄漏约 10 Hz”的结论一致，但仅 8 个文件，
  只能作为流程演示，正式结论需要更多数据。

## 7. 新增：高可行性泄漏候选接口（2026-12-25）

根据文献筛选和蚌埠/山东真实数据验证，新增以下公开接口：

公式推导见 [07_泄漏候选特征](../../notes/算法数学推导/07_泄漏候选特征.md)。

| 模块 | 接口 | 输入/输出 | 用途 |
| --- | --- | --- | --- |
| spectral_enhance | `envelope_spectrum_entropy(x, fs, low=None, high=None, max_freq=2000)` | 信号 → 包络谱熵、峰值比、峰值频率 | 量化解调后调制能量集中程度 |
| decompose | `wavelet_packet_energy(x, wavelet="db4", max_level=5)` | 信号 → 能量熵、高低频占比、主导子带 | 验证中最稳定的单特征，适合做泄漏辅助判别 |
| decompose | `lmd_decompose(x, max_pfs=3, max_sift=5, tol=0.08)` | 信号 → PF 矩阵和残差 | LMD 局域均值分解 |
| decompose | `lmd_features(x, fs, ...)` | 信号 → 残差占比、PF 能量比、PF2/加权包络谱熵 | 高可行性 LMD 特征组合 |
| decompose | `hht_features(x, fs, max_imfs=4, n_bins=128)` | 信号 → 边际谱熵、峰值频率、峰值比、IMF 数 | HHT 稳定辅助特征 |

同步新增 5 个 Web 算法入口（目录由 44 增至 49），并在批量分析结果中增加：

- `wpt_energy_entropy`
- `lmd_residual_ratio`、`lmd_ese_pf2`
- `hht_marginal_entropy`、`hht_peak_freq`
- `psd_isd_baseline`、`log_psd_l2_baseline`（批处理中按“底噪/正常/不泄露”标签自动建立基线）
