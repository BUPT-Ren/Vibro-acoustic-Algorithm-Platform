# 全频振动传感器（声振一体化）故障信号增强与智能识别算法调研

> 适用对象：全频振动传感器，实现声音与振动一体化测量。
> 核心痛点：对采集信号做 FFT 后，早期/微弱故障特征在频谱上能量占比低、被宽带噪声与强谐波淹没，肉眼难以观测。
> 本文目标：给出“谱增强 → 特征提取 → 机器学习/深度学习识别”的完整算法路线与落地建议。

---

## 1. 问题定义

全频振动传感器同时采集结构振动（加速度/速度/位移）与空气声（麦克风声压）。典型信号链：

```
传感器 -> 抗混叠滤波 -> ADC -> 去直流/趋势项 -> 分帧加窗 -> FFT -> 频谱/功率谱
```

早期故障（轴承点蚀、齿轮断齿、松动、碰摩、气蚀、电机转子断条等）具有以下特点：

- 故障冲击能量远小于背景振动与噪声；
- 故障特征频率通常落在宽频带内，易被 1X/谐波、边带族、随机噪声掩盖；
- 非平稳工况（变转速、变负载）下 FFT 会“平均掉”瞬态特征；
- 声信号信噪比更低、混响/环境噪声更强，但能捕捉振动难以传导的高频信息。

因此，**仅靠 FFT 幅值谱目视判断**不足，需要分层处理：先提升信噪比，再提取稳定特征，最后用 ML/DL 自动识别。

---

## 2. FFT 为什么“看不清”：频谱层面的局限

| 问题 | 原因 | 后果 |
| --- | --- | --- |
| 频率分辨率不足 | 帧长不够/未补零 | 故障频率与邻近谐波混叠 |
| 频谱泄漏 | 非整周期截断 | 能量泄漏、旁瓣淹没弱峰 |
| 栅栏效应 | 离散谱线抽样 | 峰值位置/幅值偏差 |
| 平均抹平 | 非平稳信号做长时平均 | 瞬态冲击被平滑掉 |
| 噪声地板高 | 宽带噪声能量大 | 弱周期峰无法突出 |
| 调制隐藏 | 故障信息在边带/包络中 | 载频处看似正常 |

解决思路不是抛弃 FFT，而是**在其前、中、后叠加信号处理方法**，把“藏在噪声里的周期/冲击信息”变换到更容易观察的域。

---

## 3. 推荐处理总框架

```
原始声/振信号
   │
   ├─ 3.1 预处理（去直流/趋势、异常点、带通、去噪）
   │
   ├─ 3.2 时频与分解（STFT/小波/SST/EMD/VMD）
   │
   ├─ 3.3 故障特征增强（包络谱、倒谱、谱峭度、双谱、阶比分析）
   │
   ├─ 3.4 特征工程（统计/频谱/包络/倒谱/熵/健康指标）
   │
   └─ 3.5 识别（传统 ML：SVM/RF/XGBoost；DL：1D-CNN/TCN/Transformer/AE 等）
```

---

## 4. 预处理：先把噪声压下去

### 4.1 基础操作
- **去直流与线性趋势**：`detrend`，消除传感器零点漂移。
- **异常点/冲击毛刺剔除**：中值滤波、Hampel 滤波。
- **抗混叠与带通滤波**：根据故障频带设计 Butterworth/切比雪夫滤波器。
- **重采样**：统一采样率，便于模型与频带对齐。

### 4.2 去噪算法（弱特征增强的关键）
- **小波去噪（Wavelet Denoising）**：软/硬阈值，保留冲击尖峰，抑制高斯噪声。
- **奇异值分解/奇异谱（SVD/SSA）**：将一维信号构造成 Hankel 矩阵，截断小奇异值去噪。
- **谱减法（Spectral Subtraction）**：声信号常用，估计噪声谱后相减。
- **Wiener 滤波 / 自适应 LMS**：在噪声统计可估计时效果好。
- **同步平均（TSA, Time Synchronous Averaging）**：有键相/转速参考时，按周期平均去除非同步噪声。

> 建议：先做**共振带带通 + 包络解调**，这是轴承/齿轮类冲击故障最直接有效的路线。

---

## 5. 经典谱增强与解调技术

### 5.1 包络解调 / 共振解调（Hilbert 包络谱）
对共振带带通滤波后的信号取 Hilbert 包络，再 FFT。故障冲击的重复频率（如 BPFO、BPFI、啮合频率）会在包络谱中清晰出现，是“肉眼看不清时”的第一选择。

```
x_band = bandpass(x, fc_low, fc_high)
env = abs(hilbert(x_band))
env_spec = |FFT(env - mean(env))|
```

### 5.2 倒谱（Cepstrum）
倒谱 = 对对数功率谱再做 IFFT。能把频谱上的**等间隔边带族**压缩成单根谱线，适合齿轮断齿/调制边带检测。

- 功率倒谱：`c = |IFFT(log|X(f)|^2)|`
- 倒谱预白化：先去谐波再做倒谱，对早期故障更敏感。

### 5.3 谱峭度与快速峭度图（Fast Kurtogram）
- 谱峭度：度量冲击性（非高斯性）随频率的分布，自动找到冲击能量最集中的频带。
- **Kurtogram**：给出“最优频带中心 + 带宽”，作为包络解调的前置带通设计，无需人工选带。
- 衍生：Protrugram、Infogram（结合谱峭度+谱负熵，兼顾周期性与冲击性）。

### 5.4 高阶谱 / 双谱（Bispectrum）
- 双谱对高斯噪声不敏感，能提取非线性、二次相位耦合信息。
- 适合气蚀、碰摩、非线性振动；缺点是计算量大、需要长数据。

### 5.5 阶比分析（Order Analysis）/ 包络阶比
变转速工况下，等时间采样 FFT 会发生频率模糊。做法：
- 同步采集转速/键相，将等时间采样**重采样为等角度采样**；
- 再 FFT 得到阶比谱，频率归一化为“阶次”，与转速无关；
- 包络阶比谱 = 包络解调 + 角域重采样，适合变转速轴承故障。

---

## 6. 时频分析与自适应分解

当故障特征是**非平稳/瞬态**时，单一 FFT 不够，需要时频表示。

| 方法 | 优点 | 局限 |
| --- | --- | --- |
| STFT | 简单、直观 | 时间/频率分辨率受窗长制约 |
| 连续小波变换 CWT | 多分辨率，冲击定位好 | 选小波基影响结果 |
| 同步压缩变换 SST | 时频脊线更清晰 | 参数敏感、计算量大 |
| 经验模态分解 EMD/EEMD/CEEMDAN | 自适应分解为 IMF | 模态混叠、端点效应 |
| 变分模态分解 VMD | 频带分离干净、抗模态混叠 | 需预设模态数 K、惩罚系数 α |
| 局部均值分解 LMD | 自适应，适合调制信号 | 实现细节多 |

应用方式：
1. 用 VMD/EMD 分解后，选**峭度最大的分量**做包络谱，故障特征常被单独分出来；
2. 把时频图（STFT/CWT/SST）作为图片输入 CNN（见第 8 节）。

---

## 7. 特征工程：把信号变成 ML 可用的向量

### 7.1 时域特征
均值、均方根 RMS、峰值、峰峰值、峭度、偏度、波形因子、峰值因子、脉冲因子、裕度因子、裕度。

### 7.2 频域特征
重心频率、均方频率、频率方差、谱峭度、特定频带能量比、谐波能量。

### 7.3 解调/倒谱特征
包络谱主峰频率、边带间隔、倒谱峰值位置与幅值。

### 7.4 熵与复杂度
样本熵、近似熵、模糊熵、排列熵、谱熵、Lempel-Ziv 复杂度。

### 7.5 健康指标（HI, Health Indicator）
- 单变量退化指标：RMS、峭度、谱峭度、包络谱峭度；
- 多变量融合：PCA/自编码器重构误差、马氏距离；
- 用 HI 序列做 RUL（剩余寿命）预测。

### 7.6 降维与可视化
- PCA / KPCA / t-SNE / UMAP：把高维特征投影到 2D，观察“正常/故障”是否可分；
- 特征选择：互信息、RFE、随机森林重要性、L1 正则。

---

## 8. 机器学习方案（特征 + 分类器）

适合**数据量不大、可解释性要求高、需要快速落地**的场景。

- **监督分类（正常/故障多分类）**
  - SVM（RBF 核，特征标准化后效果好）
  - 随机森林 / 梯度提升（XGBoost / LightGBM / CatBoost）
  - KNN（小样本基线）
  - 逻辑回归（线性基线）
- **异常检测（只有正常数据或故障样本稀少）**
  - One-Class SVM
  - Isolation Forest
  - LOF / KNN 距离
  - 马氏距离 / 高斯混合模型
- **流程**：特征提取 → 标准化 → 降维/特征选择 → 交叉验证 → 混淆矩阵/ROC。

> 优点：样本需求小、训练快、可解释、便于部署到 MCU/边缘。缺点是特征质量依赖专家经验。

---

## 9. 深度学习方案

当样本量大、故障类型多、工况复杂时，DL 能自动学习特征，更适合“肉眼看不出的弱特征”。

### 9.1 一维信号端到端
- **1D-CNN**：自动提取局部冲击/周期模式，轻量、可端侧部署。
- **ResNet-1D / DenseNet-1D**：更深网络缓解梯度消失。
- **TCN（时间卷积网络）**：大感受野、适合长时间序列。
- **LSTM / BiLSTM / GRU**：捕捉时间依赖，适合退化趋势。
- **CNN-LSTM 混合**：CNN 提局部特征 + LSTM 建时序模型。
- **Attention / Transformer**：捕获长程依赖，`PatchTST`/时序 Transformer 可尝试，但需较多数据。

### 9.2 时频图 + 2D-CNN
把信号转成 STFT/CWT/Mel 频谱图，用 2D-CNN（ResNet/MobileNet/EfficientNet）分类。
- 可复用 ImageNet 预训练权重（迁移学习），小样本下提升明显；
- 声学场景常用 log-Mel spectrogram，振动故障常用 CWT/STFT 图。

### 9.3 无监督 / 半监督异常检测（故障样本稀缺时首选）
- **Autoencoder（AE）/ VAE**：只用正常数据训练，重构误差作为健康指标。
- **深度 SVDD / Deep One-Class**。
- **记忆增强自编码器（MemAE）**、**USAD**。
- 变体：对 STFT 图用 AE，或对特征向量用 AE。

### 9.4 数据增强（解决故障样本少）
- 时域：随机裁剪、加噪、幅值缩放、时间平移、重采样；
- 频域：加窄带噪声、随机掩码、SpecAugment；
- 物理增强：模拟不同转速/负载、不同故障尺寸的**机理仿真数据**；
- **GAN（DCGAN/WGAN/TimeGAN）**：生成逼真故障样本；
- **Diffusion 模型**：生成高质量时频图样本。

### 9.5 迁移学习 / 域适应
- 源域（仿真/实验台）→ 目标域（现场设备）特征分布不同；
- 方法：微调（fine-tune）、对抗域适应（DANN）、MMD 对齐、自监督预训练（SimCLR/BYOL）。

### 9.6 多模态声振融合
声与振互补：振动信噪比高，声信号高频信息丰富。
- **特征级融合**：分别提特征后拼接，再分类；
- **决策级融合**：两个模型输出投票/加权；
- **模型级融合**：双分支 CNN（振动分支 + 声分支）共享表示后融合；
- **注意力融合**：跨模态注意力，自动学习哪个模态更可信。

---

## 10. 针对“全频 + 声振一体化”的推荐技术路线

### 阶段一：先把基础链路跑通（1–2 周）
1. 原始数据去直流、去趋势、分帧加窗、FFT；
2. 实现**包络谱**与**倒谱**，与 FFT 对照；
3. 对轴承/齿轮类故障，加**共振带带通（谱峭度选带）+ Hilbert 包络谱**。

### 阶段二：增强弱特征（2–3 周）
1. 小波去噪、SVD 去噪、谱减法；
2. VMD/EMD 分解，选峭度最大分量做包络谱；
3. 变转速场景引入阶比分析；声信号引入 log-Mel 谱。

### 阶段三：特征 + 传统 ML 基线（1–2 周）
1. 构造 7.1–7.5 特征库；
2. PCA/UMAP 可视化可分性；
3. SVM/RF/XGBoost 多分类 + 混淆矩阵，作为性能基线。

### 阶段四：深度学习（2–4 周）
1. 数据量中→大：1D-CNN / TCN / Transformer 端到端；
2. 数据量小：时频图 + ImageNet 预训练 2D-CNN；AE 做无监督异常检测；
3. 故障样本不足：物理仿真 + 数据增强 + GAN；
4. 声振双模态融合分支。

### 阶段五：工程化与评估
- 滑动窗实时推理、抗混叠与重采样、推理延迟/功耗；
- 部署：ONNX/TensorRT（GPU）、TFLite/STM32 Cube.AI（MCU 端）；
- 指标：准确率/召回率/F1、ROC-AUC、混淆矩阵、HI 单调性与趋势。

---

## 11. 关键算法速查表（按故障类型）

| 故障类型 | 首选方法 |
| --- | --- |
| 滚动轴承点蚀/剥落 | 谱峭度选带 + 包络谱、VMD、包络阶比（变转速） |
| 齿轮断齿/磨损 | 倒谱、同步平均 TSA、边带分析 |
| 松动/碰摩 | 双谱、时频图、CWT |
| 电机转子断条 | 电流/振动边带分析（2s·f 边带）、包络谱 |
| 气蚀 | 高频能量、谱峭度、AE 声发射 |
| 微弱冲击 + 高噪声 | 小波去噪 + 包络谱、随机共振（SR） |
| 非平稳变工况 | 阶比分析、时频图 + CNN |

---

## 12. 常用开源/工具生态

- Python：`numpy` `scipy` `pandas` `scikit-learn` `matplotlib`
- 信号处理：`scipy.signal`、`pywt`（小波）、`emd`/`PyEMD`、`vmdpy`（VMD）、`librosa`（声学）、`nolds`（熵）
- 机器学习：`scikit-learn`、`xgboost`、`lightgbm`、`imbalanced-learn`
- 深度学习：`pytorch` / `tensorflow`、`pytorch-forecasting`、`tsai`
- 时频图：`matplotlib`、`ssqueezepy`（同步压缩小波）
- 部署：`onnxruntime`、`tensorflow lite`、`STM32Cube.AI`

---

## 13. 参考文献（可进一步精读）

- Randall, R. B., & Antoni, J. (2011). Rolling element bearing diagnostics—A tutorial. *Mechanical Systems and Signal Processing*.
- Antoni, J. (2006). The spectral kurtosis: a useful tool for characterising non-stationary signals. *MSSP*.
- Antoni, J. (2007). Fast computation of the kurtogram for the detection of transient faults. *MSSP*.
- Dragomiretskiy, K., & Zosso, D. (2014). Variational Mode Decomposition. *IEEE TSP*.
- Huang, N. E., et al. (1998). The empirical mode decomposition and the Hilbert spectrum. *Proc. R. Soc. A*.
- Smith, W. A., & Randall, R. B. (2015). Rolling element bearing diagnostics using the kurtogram. *MSSP*.
- Zhao, R., et al. (2019). Deep learning and its applications to machine health monitoring. *Mechanical Systems and Signal Processing*.
- Lei, Y., et al. (2020). Applications of machine learning to machine fault diagnosis: A review. *MSSP*.
- Li, X., et al. (2020). Understanding and improving deep learning-based rolling bearing fault diagnosis. *MSSP*.
- Wen, L., et al. (2018). A transfer convolutional neural network for fault diagnosis of new working conditions. *IEEE TII*.

---

## 14. 下一步建议

1. 先确认是否有带标签的故障数据（哪些故障类型、转速/负载工况、采样率、声/振是否同步）。
2. 若无标签：先做 AE/One-Class SVM 异常检测 + 包络谱人工核对。
3. 若标签充足：直接跑 1D-CNN/Transformer 基线，并与“特征 + XGBoost”对比。
4. 把“FFT → 包络谱/倒谱/谱峭度 → 时频图”做成标准可视化面板，便于 mentor 一眼对比原始谱与增强谱。

> 数据决定路线：**先回答“有什么数据、什么故障、什么工况”**，再锁定算法比堆算法更高效。
