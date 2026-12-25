# 管道泄漏声振检测文献方法提取与接口覆盖分析

> 更新时间：2026-12-25
> 检索来源：Crossref、OpenAlex、Semantic Scholar、arXiv、MDPI/IOP 开放获取页面
> 对照基线：本文分析时仓库为 44 个入口（含 `basic_dsp.coherence`）；2026-12-25 已落地 WPT、LMD、HHT 和包络谱熵，当前为 49 个入口
> 说明：部分 Elsevier/ASCE 论文摘要未开放，仅能依据题名和公开元数据提取方法，
> 表中标记为“题名级”，具体实现需获取全文确认。

## 1. 结论摘要

现有算法库已经覆盖了大多数通用信号处理原语：FFT/Welch PSD、STFT、CWT/SST、
EMD/VMD/EWT、Hilbert 包络、包络谱、实倒谱、谱峭度/快速峭度图/包络峭度选带、
SSA/小波/SVD/Hampel 去噪、互相关、双通道相干和 26 维统计特征。

文献中真正没有覆盖、且与“底噪 vs 泄漏”最相关的，不是单个基础 DSP 算子，
而是以下几类“专用算法或组合流程”：

1. **LMD 局域均值分解 + 包络谱熵**：直接对应天然气管道小泄漏识别；
2. **互谱相位线性回归时延估计**：把当前相干模块从“看 γ²/相位”升级为可量化的
   时延、拟合优度、置信区间和跨段稳定性；
3. **GCC-PHAT / 加权互相关 / 自适应 LMS / MVDR 时延估计**：双通道泄漏定位方法族；
4. **浅层分类器**：SVM、正则化 Logistic、LDA、核 PCA，目前只有单阈值规则；
5. **包络谱熵、HHT 边际谱、Hilbert 谱熵、小波包能量熵、谱峰数量谱**等新特征；
6. **声学-压力信息融合**：当前双通道仍属于同一模态（声振），没有跨模态融合；
7. **频谱积分异常评分/特征重构**：与现有 PSD 最接近，适合快速落地；
8. **深度学习模型**：CWT 图像 + CAE/CNN、MSFAT、1D CNN-Mamba、SAFNet、ATT-LCNN，
   需要较大样本量，当前阶段不建议优先实现。

## 2. 分析时的 44 个入口覆盖边界

| 方法族 | 已有接口 | 覆盖评价 |
| --- | --- | --- |
| 经典频谱分析 | `fft.*`、`basic_dsp.welch_psd`、`basic_dsp.stft`、`pipeline.band_power_summary` | 完整覆盖 FFT/PSD/STFT/频带能量 |
| 降噪与预处理 | `denoise.detrend_demean`、`denoise.hampel_filter`、`denoise.bandpass`、`denoise.denoise_svd`、`denoise.wavelet_denoise`、`denoise.ssa` | 常用降噪原语基本齐全，缺泄漏专用去噪组合流程 |
| 包络与倒谱 | `spectral_enhance.hilbert_envelope`、`spectral_enhance.envelope_spectrum`、`spectral_enhance.real_cepstrum` | 已有包络和实倒谱，缺包络谱熵、包络倒谱专用入口 |
| 谱峭度 | `spectral_enhance.fast_kurtogram`、`spectral_enhance.select_band_by_envelope_kurtosis` | 覆盖快速峭度图/包络峭度选带，缺谱峰数量谱等派生方法 |
| 自适应分解 | `decompose.emd_decompose`、`decompose.vmd_component`、`decompose.ewt` | 覆盖 EMD/VMD/EWT，缺 LMD、HHT 边际谱和小波包分解 |
| 时频分析 | `decompose.cwt_scalogram`、`decompose.sst`、`basic_dsp.stft` | 覆盖常用时频表示，缺面向分类的时频图融合流程 |
| 相关与相干 | `basic_dsp.autocorr`、`basic_dsp.cross_corr`、`basic_dsp.coherence` | 已有原始互相关和双通道相干，缺 GCC-PHAT、相位回归时延、LMS/MVDR |
| 统计特征 | `features.extract_features` 的 26 维特征（RMS、峭度、谱质心、谱熵、包络峰值等） | 覆盖常见统计特征，缺包络谱熵和专用判别模型 |
| 峰值与频带 | `peak_detect.find_peaks`、`pipeline.report_peaks`、`pipeline.band_power_summary` | 覆盖基础峰值和频带能量，缺自动异常评分/分类输出 |

## 3. 文献方法逐篇提取与覆盖映射

### 3.1 直接检测与特征识别

| 文献 | 方法提炼 | 当前覆盖情况 | 结论 |
| --- | --- | --- | --- |
| Sun et al., 2014, Measurement，*Natural gas pipeline small leakage feature extraction and recognition based on LMD envelope spectrum entropy and SVM*，[DOI: 10.1016/j.measurement.2014.05.012](https://doi.org/10.1016/j.measurement.2014.05.012) | LMD 分解 → PF 分量 → 包络谱 → 包络谱熵 → SVM（题名级） | 已有 EMD/VMD/EWT 和包络谱，但没有 LMD、包络谱熵和 SVM | **三个明确缺口：`LMD`、`envelope_spectrum_entropy`、`SVM`** |
| Yao et al., 2023, Applied Energy，*Natural gas pipeline leak detection based on acoustic signal analysis and feature reconstruction*，[DOI: 10.1016/j.apenergy.2023.121975](https://doi.org/10.1016/j.apenergy.2023.121975) | 声学信号分析 + 特征重构（题名级，摘要未开放） | 已有 26 维特征和 PSD/包络等基础量，但无文献中的具体重构流程 | 需下全文确认；可先做特征归一化、频带重构和特征选择 |
| Wang & Gao, 2023, Measurement，*Pipeline leak detection method based on acoustic-pressure information fusion*，[DOI: 10.1016/j.measurement.2023.112691](https://doi.org/10.1016/j.measurement.2023.112691) | 声学与压力信息融合（题名级） | 当前仅声振信号，无压力通道和跨模态融合 | **明确缺口：声压/压力融合模块** |
| Stajanča et al., 2018, Sensors，*Detection of Leak-Induced Pipeline Vibrations Using Fiber-Optic Distributed Acoustic Sensing*，[DOI: 10.3390/s18092841](https://doi.org/10.3390/s18092841) | DAS 时间平均频谱的频带积分，检测小于 1%、最低约 0.1% 流量的气体泄漏 | 已有 PSD 和 `pipeline.band_power_summary`，但没有“频谱积分异常评分”与基线归一化 | **部分覆盖：可扩展为频谱指纹/积分评分** |
| Han et al., 2019, Noise & Vibration Worldwide，*Study on acoustic source characteristics of gas pipeline leakage*，[DOI: 10.1177/0957456519834536](https://doi.org/10.1177/0957456519834536) | 管道泄漏物理模型、气动声学仿真和声源特性实验 | 算法库不含物理/气动声学模型 | 非通用算法缺口；提醒按压力/流量/管径做工况归一化 |
| Wu et al., 2018, JPSEM，*Novel Signal Denoising Approach for Acoustic Leak Detection*，[DOI: 10.1061/%28ASCE%29PS.1949-1204.0000331](https://doi.org/10.1061/%28ASCE%29PS.1949-1204.0000331) | 针对声学泄漏检测的专用去噪方法（摘要部分开放） | 已有 SSA、小波、Hampel、SVD、带通等通用去噪 | 部分覆盖；应增加针对泄漏的降噪前后对比流程，具体专用方法需看全文 |
| Wang et al., 2024, JPSEM，*Natural-Gas Transmission Pipeline-Leak Detection Model Based on Acoustic Emission and Machine Learning*，[DOI: 10.1061/jpsea2.pseng-1558](https://doi.org/10.1061/jpsea2.pseng-1558) | 声发射特征 + 机器学习分类模型（题名级） | 已有 26 维特征、峰值和阈值分类器，没有通用 SVM/树模型等 | **缺口：浅层机器学习分类流程** |
| Adnan et al., 2015, IOP Conf. Series，*Leak detection in gas pipeline by acoustic and signal processing — A review*，[DOI: 10.1088/1757-899X/100/1/012013](https://doi.org/10.1088/1757-899X/100/1/012013) | 综述声学/信号处理泄漏检测，指出声学 + HHT 是较有前景的方法，同时需要更多实验 | 已有 EMD、Hilbert 包络，但没有完整 HHT 谱/边际谱 | **部分覆盖：HHT 边际谱与 Hilbert 谱熵可补** |
| arXiv 2201.13079, 2022，*Jet noise characterization for advanced pipeline leak detection*，[arXiv:2201.13079](https://arxiv.org/abs/2201.13079) | 内部水听器压力瞬态或外部管壳加速度信号，检测泄漏存在并估计孔径 | 已有压力/振动信号分析原语，但没有孔径/工况回归任务 | 可作为后续多任务扩展：泄漏检测 + 孔径/流量估计 |

### 3.2 相干、互相关与时延估计

| 文献 | 方法提炼 | 当前覆盖情况 | 结论 |
| --- | --- | --- | --- |
| Applied Acoustics 2025，*Cross-spectral phase method for time delay estimation in acoustic leak detection*，[DOI: 10.1016/j.apacoust.2025.110695](https://doi.org/10.1016/j.apacoust.2025.110695) | 自动选取互谱相位中未失真的连续区间 → 相位-频率线性回归求时延；无需预滤波，对乘性噪声导致相位畸变更稳健，并给出时延置信区间 | 已有 γ² 和相位差曲线，没有连续可信相位段选择、相位解缠、线性回归、置信区间 | **明确缺口：`cross_spectral_phase_delay`，优先级最高** |
| Technologies 2020，*Comparison of Time Delay Estimation Methods Used for Fast Pipeline Leak Localization in High-Noise Environment*，[DOI: 10.3390/technologies8020027](https://doi.org/10.3390/technologies8020027) | 管道外壁两个传感器，比较高噪声、短时数据下三种互相关 TDOA 方法，并提出快速定位流程 | 已有原始 `cross_corr`，没有 GCC/GCC-PHAT、包络互相关、互谱加权和 TDOA 峰值置信度 | **缺口：TDOA 估计与质量评价族** |
| MSSP 2023，*Time delay estimation using cascaded LMS filters fused by correlation coefficient for pipeline leak localization*，[DOI: 10.1016/j.ymssp.2023.110500](https://doi.org/10.1016/j.ymssp.2023.110500) | 级联 LMS 自适应滤波，再用相关系数融合估计时延（题名级） | 已有固定系数 IIR/FIR，没有自适应 LMS/RLS | **缺口：自适应滤波 TDOA** |
| JPSEM 2026，*Acoustic Leak Localization Study Based on MVDR Time-Delay Estimation Algorithm in a Cross-Spectral Domain for Water Pipeline Systems*，[DOI: 10.1061/jpsea2.pseng-2055](https://doi.org/10.1061/jpsea2.pseng-2055) | 互谱域 MVDR 时延估计（题名级，水管道） | 当前没有阵列/波束形成或 MVDR | **缺口：MVDR 互谱时延，适合高噪声多源环境** |
| Water Research 2025，*Acoustic leak localization for water distribution network through time-delay-based deep learning approach*，[DOI: 10.1016/j.watres.2024.122600](https://doi.org/10.1016/j.watres.2024.122600) | 基于时延特征的深度学习定位（题名级） | 当前没有深度学习时延模型 | 后续方向，需要大量标注和同步数据 |
| SSRN 2024 预印本，*Cepstral Method for Time Delay Estimation in Acoustic Leak Detection*，[DOI: 10.2139/ssrn.5069845](https://doi.org/10.2139/ssrn.5069845) | 倒谱法估计泄漏声学时延（预印本，题名级） | 已有实倒谱，但没有倒谱时延/回声结构解析 | **部分覆盖：可增加倒谱域时延特征** |

### 3.3 深度学习与阀门泄漏前沿

| 文献 | 方法提炼 | 当前覆盖情况 | 结论 |
| --- | --- | --- | --- |
| Sensors 2022，*A Method for Pipeline Leak Detection Based on Acoustic Imaging and Deep Learning*，[DOI: 10.3390/s22041562](https://doi.org/10.3390/s22041562) | 声发射信号做 CWT 尺度图 → 卷积自编码器提取全局特征 + CNN 提取局部特征 → 特征融合分类 | 已有 CWT，但没有自编码器、CNN 或图像特征融合 | **缺口：时频图深度学习分类** |
| Sensors 2025，*Multi-Scale Frequency-Aware Transformer for Pipeline Leak Detection Using Acoustic Signals*，[DOI: 10.3390/s25206390](https://doi.org/10.3390/s25206390) | MSFAT：时域卷积 + 频域变换嵌入，多头部频率注意力，自适应噪声过滤，多尺度互补池化；报告 97.2% 准确率/F1，SNR 5–30 dB 较稳 | 当前没有 Transformer/频率注意力/端到端降噪 | 高样本量后再考虑；可借用“频域注意力/多尺度池化”思想做特征加权 |
| JPCS 2025，*Natural gas pipeline leak detection method based on 1D CNN-Mamba integrated acoustic signal classification*，[DOI: 10.1088/1742-6596/3011/1/012067](https://doi.org/10.1088/1742-6596/3011/1/012067) | 1D-CNN + Mamba，先分别训练再联合微调，深度可分离卷积降低参数量；12 分类平均准确率 93.24% | 当前没有深度序列模型 | 后续方向，需较多标注样本 |
| Sensors 2026，*Acoustic Emission-Based Offshore Pipeline Valve Leakage Detection... SAFNet*，[DOI: 10.3390/s26144451](https://doi.org/10.3390/s26144451) | SAFNet：时序金字塔编码、渐进轻量星形注意力、双线性星形映射、能量驱动特征细化、多尺度门控融合，用于阀门泄漏定位 | 当前没有该网络和阀门专用流程 | 后续研究；验证现有阀门数据是否值得收集成监督数据集 |
| Informatica 2026，*ATT-LCNN: An Attention-Enhanced Lightweight CNN for Acoustic Signal-Based Municipal Pipeline Leak Detection*，[DOI: 10.31449/inf.v50i12.14020](https://doi.org/10.31449/inf.v50i12.14020) | 注意力增强轻量 CNN 声学分类（题名级） | 当前无 CNN | 后续方向 |
| PVP 2018，*An Application of Singular Spectrum Analysis for Internal Valve Leakage Signals Denoising in a Natural Gas Pipeline*，[DOI: 10.1115/pvp2018-84036](https://doi.org/10.1115/pvp2018-84036) | SSA 对天然气管道阀门内漏信号去噪（题名级） | **已有 `denoise.ssa`** | 已覆盖原语，可直接增加“SSA 去噪前后”对比流程 |
| Shock and Vibration 2026，*Acoustic Emission Signal Detection for Internal Valve Leakage in Liquid-Filled Pipelines Using Kernel Principal Component Analysis*，[DOI: 10.1155/vib/3367991](https://doi.org/10.1155/vib/3367991) | 核主成分分析（KPCA）用于阀门内漏声发射检测（题名级） | 已有 SVD 去噪和简单阈值，没有 KPCA | **缺口：核 PCA 非线性降维/异常评分** |

### 3.4 分解、谱特征与经典方法

| 文献 | 方法提炼 | 当前覆盖情况 | 结论 |
| --- | --- | --- | --- |
| ICPTT 2011，*Simulation of Gas Pipeline Leak Detection Based on Acoustic Emission and Wavelet Packet Analysis*，[DOI: 10.1061/41202(423)116](https://doi.org/10.1061/41202%28423%29116) | 声发射 + 小波包分析（题名级） | 已有 CWT 和小波阈值去噪，没有 wavelet packet 分解/子带能量熵 | **部分缺口：小波包分解/能量熵** |
| IPC 2008，*Pipeline Leak Detection Based on Acoustic Emission Using Empirical Mode Decomposition Method*，[DOI: 10.1115/ipc2008-64066](https://doi.org/10.1115/ipc2008-64066) | 声发射 + EMD 分解（题名级） | **已有 `decompose.emd_decompose`** | 已覆盖，可直接用于泄漏特征实验 |
| IMTC 2009，*FFT-based spectral response for smaller pipeline leak detection*，[DOI: 10.1109/imtc.2009.5168469](https://doi.org/10.1109/imtc.2009.5168469) | 基于 FFT 的频谱响应检测小泄漏（题名级） | **已有 `fft.*`、Welch PSD、频带能量** | 已覆盖基础方法，缺自动评分流程 |
| ASME IPC 2000，*Acoustic Leak Detection for Pipeline Systems Based on Spatial Filtering Technique*，[DOI: 10.1115/ipc2000-244](https://doi.org/10.1115/ipc2000-244) | 空间滤波/阵列滤波检测泄漏（题名级） | 当前只有双通道相干，没有传感器阵列空间滤波/波束形成 | 低优先级；只有通道数增加时才值得做 |
| MSSP 2022，*Investigation of the friction-induced vibration of a novel four-way reversing valve using spectral kurtosis and number of peaks spectrum*，[DOI: 10.1016/j.ymssp.2021.108425](https://doi.org/10.1016/j.ymssp.2021.108425) | 谱峭度 + 谱峰数量谱（NOPS）分析阀门摩擦振动（题名级） | 已有快速峭度图和包络峭度选带，没有 NOPS | **小缺口：谱峰数量谱** |

## 4. 去重后的接口缺口清单

| 优先级 | 缺口方法 | 文献来源 | 最接近的已有接口 | 建议形态 |
| --- | --- | --- | --- | --- |
| P0 | LMD 局域均值分解 | Sun 2014 | `decompose.emd_decompose` | 新增 `decompose.lmd`，输出 PF 分量和重构信号 |
| P0 | 包络谱熵 | Sun 2014 | `spectral_enhance.envelope_spectrum`、`features` | 新增 `features.envelope_spectrum_entropy`，并纳入批量特征/分类 |
| P0 | 互谱相位线性回归时延 + 置信区间 | Applied Acoustics 2025 | `basic_dsp.coherence` | 新增 `basic_dsp.coherence_phase_delay` 或 Web 相干面板子模块 |
| P0 | 浅层分类器（SVM/正则化 Logistic） | Sun 2014、Wang 2024 | 当前仅单阈值规则 | 新增可选 `models` 模块，采用留一文件交叉验证 |
| P1 | GCC-PHAT/相干加权互相关 TDOA | Technologies 2020、Applied Acoustics 2025 | `basic_dsp.cross_corr` | 新增 `basic_dsp.gcc_phat`、TDOA 峰值位置和峰值锐度 |
| P1 | HHT 边际谱/Hilbert 谱熵 | Adnan 2015 综述 | `decompose.emd_decompose` + Hilbert 包络 | 新增 `decompose.hht` 或 `features.hilbert_spectrum_entropy` |
| P1 | 频谱积分异常评分/特征重构 | Stajanča 2018、Yao 2023 | PSD、`pipeline.band_power_summary` | 新增 `features.spectral_integral_score`，按同工况底噪基线评分 |
| P1 | 谱峰数量谱 NOPS | MSSP 2022 | `fast_kurtogram`、`features` | 新增 `spectral_enhance.number_of_peaks_spectrum` |
| P2 | 小波包分解/能量熵 | ICPTT 2011 | `denoise.wavelet_denoise`、`decompose.cwt_scalogram` | 新增 `decompose.wavelet_packet_energy` |
| P2 | 核主成分分析 KPCA | Shock and Vibration 2026 | `denoise.denoise_svd`、简单阈值 | 作为可选浅层异常检测方法 |
| P2 | 自适应 LMS/RLS TDOA | MSSP 2023 | `basic_dsp.lfilter`、`basic_dsp.fir_filter` | 仅在有同步双通道和定位需求时实现 |
| P2 | 互谱 MVDR TDOA | JPSEM 2026 | `basic_dsp.coherence` | 高级时延估计，依赖传感器间距和阵列参数 |
| P2 | 声学-压力信息融合 | Measurement 2023 | 仅声振数据 | 若现场提供压力/流量，增加特征级/决策级融合 |
| P3 | CWT+CAE+CNN、MSFAT、1D CNN-Mamba、SAFNet、ATT-LCNN | Sensors 2022/2025/2026、JPCS 2025、Informatica 2026 | CWT/STFT 和统计特征 | 数据量达到数百个独立样本后再做 |
| P3 | 空间滤波/波束形成 | ASME IPC 2000 | 双通道相干 | 需要更多同步传感器通道时再考虑 |

## 5. 建议实施顺序

1. **先补包络谱熵和 LMD**：与当前包络谱/自适应分解最接近，也更贴合小泄漏识别；
2. **把相干分析扩展为互谱相位回归时延**：加入可信频段筛选、相位解缠、R²/残差、
   时延置信区间和分段稳定性；
3. **增加 GCC-PHAT/相干加权互相关 TDOA**：与现有 `cross_corr`、`coherence` 复用；
4. **增加浅层分类评估**：SVM/正则化 Logistic/LDA，严格按文件划分训练测试集，避免
   同一文件切片泄漏到测试集；
5. **补频谱积分评分和 NOPS**：低成本、容易在 Web 端做成数值指标；
6. **数据充足后再做 HHT/小波包、KPCA、自适应 TDOA 和深度学习**；
7. **若现场有压力/流量信号，优先做声压多模态融合**，其收益可能高于继续更换单一
   声振算法。

## 6. 初轮离线筛选结果

已使用 `scripts/analysis/screen_leak_methods.py` 在蚌埠 7 个工况和山东燃气管网
共 48 个文件上进行初轮离线筛选，结果见
[泄漏候选算法离线筛选实验](leak-detection-offline-screening.md)。
