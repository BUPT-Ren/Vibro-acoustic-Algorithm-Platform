# 声振一体化传感器产品线 · 算法前期调研与文献综述

> 目的：在公司尚无本地故障数据的情况下，做算法前期调研，梳理各产品线的信号特性、适用算法与行业/论文主流思路，为后续数据采集与算法选型提供依据。
> 方法：结合公开经典文献 + Semantic Scholar / Crossref 检索到的 2021–2026 年论文。

---

## 1. 产品线梳理与信号特性

| 产品 | 典型信号形态 | 核心算法重点 |
| --- | --- | --- |
| 自供电高频振动传感器 | 高频、短时、间断供电/低占空比采样 | 共振解调、谱峭度选带、事件触发采样、边缘轻量模型 |
| 低功耗声震传感器 | 声+振动、低采样率/低分辨率 | 轻量特征、包络谱、异常检测、TinyML |
| 小型高频声震传感器 | 高频声+高频振动 | 高频带谱峭度、包络谱、声振互补融合 |
| 数字型声振传感器 | 内置 ADC/DSP 的数字流 | 片上特征提取、边缘 AI、量化部署 |
| 无源压力(振)传感器 | 无源压电/电荷输出，高阻抗 | 电荷放大、恒流源(IEPE)、抗混叠、调理电路 |
| 低频声振传感器 | 低频振动+可听声 | 阶比分析、趋势/次同步、低频去漂移 |
| 电流型传感器转电压适配器 | 4–20mA 或 IEPE 恒流源信号 | 增益/偏置、抗混叠、阻抗匹配、共模抑制 |
| 非接触式声震传感器 | 声场/阵列/激光/视觉 | 波束形成、声学成像、LDV/视觉测振 |
| 小型低频声震传感器 | MEMS、多模态、小型化 | 多模态融合、MEMS 噪声抑制、低功耗模型 |

共性定位：产品覆盖“低频—高频、结构振动—空气声、接触—非接触、有源—无源/自供能”四条轴，算法平台应统一成一套“谱增强 + 特征提取 + 识别”流水线，再按产品做前端差异。

---

## 2. 核心痛点与算法分层

核心难点与上一份报告一致：**FFT 后早期故障特征能量低、被噪声/谐波/边带淹没**。解决思路分四层：

1. **信号调理与预处理**：电荷/恒流源适配、去直流、去趋势、抗混叠、去噪。
2. **谱增强/解调**：把“藏在噪声里的冲击/周期信息”变换到可观测域（包络谱、倒谱、谱峭度、阶比）。
3. **特征工程**：时域/频域/解调/熵特征 + 健康指标，供传统 ML 使用。
4. **智能识别**：传统 ML 做基线，深度学习做端到端，声振多模态融合提升鲁棒性。

---


## 2.5 数据安全约束下的研究路线

真实故障数据无法带出公司，因此本地阶段**不接触真实数据**，按“数据不出公司、算法先行验证”推进：

1. **公开数据集验证算法**：CWRU/PU/XJTU-SY（振动）、MIMII/ToyADMOS/DCASE（声学）不涉及公司数据，用于验证“预处理→谱增强→特征→识别”整条链路正确性。
2. **物理模型合成数据**：按“周期冲击 + 共振载波 + 转频谐波 + 宽带噪声”可控生成轴承/齿轮/异常声信号，专门测试低 SNR、变转速下“FFT 看不清时算法能否增强出故障峰”。
3. **算法与数据解耦**：代码统一为数据接口（读任意采样文件即可运行），本地用公开/合成数据调试，同一套代码在公司内网直接跑真实数据。
4. **内网部署、数据不出本地**：在公司内网/GPU 服务器训练，只导出模型权重、特征统计量、健康指标或评估结果；必要时只取包络谱/峭度等特征，原始波形始终留在公司。
5. **分阶段推进**：阶段 A（本地）公开+合成数据完成算法选型；阶段 B（内网）用真实数据验证迁移与泛化；阶段 C（边缘）低功耗/量化部署到产品。
## 3. 行业主流算法地图

```
原始声/振信号
   ├─ 调理：电荷放大 / IEPE / 电流-电压 / 抗混叠
   ├─ 预处理：去趋势 / 异常点 / 带通 / 小波 / SVD / 谱减法
   ├─ 时频与分解：STFT / CWT / SST / EMD / EEMD / CEEMDAN / VMD
   ├─ 故障增强：包络谱 / 倒谱 / 谱峭度 / Kurtogram / 双谱 / 阶比 / 循环平稳
   ├─ 特征工程：统计 + 频域 + 包络 + 熵 + 健康指标
   └─ 识别：
       传统 ML：SVM / RF / XGBoost / One-Class SVM / Isolation Forest
       深度学习：1D-CNN / ResNet / TCN / LSTM / Transformer / AE / GAN / 迁移学习
       多模态：声振融合、注意力融合、知识蒸馏、图网络
       非接触：波束形成 / LDV / 视觉 / 事件相机
       自供能/边缘：低功耗采样 / TinyML / 量化 / 事件触发
```

---

## 4. 经典信号处理与故障特征增强（可靠基线）

这些方法不依赖大量数据，最适合“没有本地数据”时先跑通：

- **包络解调/共振解调**：Hilbert 包络谱，轴承/齿轮冲击故障首选。
- **谱峭度与快速峭度图**：自动定位冲击最集中的共振频带，避免人工选带。
- **倒谱**：把等间隔边带压缩成单根谱线，适合齿轮断齿、调制边带。
- **循环平稳分析**：谱相关/循环谱密度，对旋转机械调制类故障非常稳健，但计算量较大。
- **阶比分析/角域重采样**：变转速场景必须用，频率归一化为阶次。
- **自适应分解**：VMD 抗模态混叠优于 EMD；选峭度最大分量做包络谱，常能分离出弱故障。
- **盲解卷积**：最小熵解卷积(MED)、最大相关峭度解卷积(MCKD)、MOMEDA，增强冲击脉冲。
- **稀疏分解/压缩感知**：把信号表示为冲击原子的稀疏组合，适合微弱冲击提取。

代表性经典文献：
- Randall & Antoni, "Rolling element bearing diagnostics—a tutorial," MSSP, 2011.
- Antoni, "The spectral kurtosis," MSSP, 2006; "Fast computation of the kurtogram," MSSP, 2007.
- Antoni, "Cyclostationarity by examples," MSSP, 2009.
- Dragomiretskiy & Zosso, "Variational Mode Decomposition," IEEE TSP, 2014.
- Huang et al., "The empirical mode decomposition and the Hilbert spectrum," Proc. R. Soc. A, 1998.
- McDonald & Zhao, "Maximum correlated kurtosis deconvolution," MSSP, 2012/2017（MCKD/MOMEDA）.
- 近年检索到：MobileNetV2 + Fast Kurtogram（Electronics, 2022）、1.5 维谱峭度迭代法（IEEE Access, 2020）、变工况阶比谱峭度（IFEEA, 2025）。

---

## 5. 机器学习方案（小样本、可解释、快速落地）

- **监督分类**：SVM(RBF)、随机森林、XGBoost/LightGBM；输入为第 3 层提取的特征向量。
- **异常检测**：One-Class SVM、Isolation Forest、LOF、马氏距离；适合只有正常数据/故障样本稀缺。
- **健康指标与退化预测**：RMS/峭度/谱峭度/包络谱峭度，PCA 融合或自编码器重构误差。
- **流程**：特征提取 → 标准化 → 降维(UMAP) → 特征选择 → 交叉验证 → 混淆矩阵/ROC。

> 优点：样本需求小、训练快、可部署到 MCU/边缘、结果可解释；缺点：特征质量依赖专家经验。

---

## 6. 深度学习方案（自动提特征，数据量大时更优）

### 6.1 一维信号端到端
- 1D-CNN、ResNet-1D、DenseNet-1D：局部冲击/周期模式自动提取。
- TCN：大感受野，适合长时序。
- LSTM/BiLSTM/GRU：时序依赖与退化趋势。
- CNN-LSTM 混合：局部特征 + 时序建模。
- Transformer：捕获长程依赖，近年趋势明显（见 6.4）。

### 6.2 时频图 + 2D-CNN
- STFT/CWT/log-Mel 谱图 + ResNet/MobileNet/EfficientNet。
- 可复用 ImageNet 预训练权重，小样本下收益明显。
- 声学场景常用 log-Mel 谱，振动故障常用 CWT/STFT 图。

### 6.3 无监督/半监督（故障样本稀缺首选）
- Autoencoder/VAE：仅正常数据训练，重构误差作为健康指标。
- Deep SVDD、MemAE、USAD。
- 异常声检测：DCASE Task 2 的主流框架是“正常数据训练 + 异常分数 = 重构误差/似然/特征距离”。

### 6.4 近年趋势（2023–2026 检索结果）
- Transformer 家族：TSViT、时间序列 Transformer、Swin Transformer + 时频特征、集成 Transformer。
  - "Rotating Machinery Fault Diagnosis Under Multiple Working Conditions via a Time-Series Transformer Enhanced by CNN," IEEE TIM, 2023.
  - "SPT-AD: Self-Supervised Pyramidal Transformer Network-Based Anomaly Detection of Time Series Vibration Data," Applied Sciences, 2025.
- 知识蒸馏、图卷积、注意力图网络用于声振融合与多任务。
- 自监督/对比学习、域泛化用于跨工况故障诊断。

---

## 7. 声振融合专项（与产品线最相关）

声与振互补：振动信噪比高、低频结构信息稳；声音对高频冲击、气蚀、摩擦、松动更敏感，且支持非接触。

主流融合方式：
- **特征级**：分别提特征后拼接。
- **决策级**：两路模型投票/加权。
- **模型级**：双分支 CNN，声/振各一路，共享表示后融合。
- **注意力融合**：跨模态注意力自动决定各模态权重。
- **图网络/多任务**：模态异质感知 + 图卷积；多任务多模态注意力。

检索到的近年代表论文：
- "Improved SE-ResNet Acoustic–Vibration Fusion for Rolling Bearing Composite Fault Diagnosis," Applied Sciences, 2024.
- "A Multi-Branch Convolution and Dynamic Weighting Method for Bearing Fault Diagnosis Based on Acoustic–Vibration Information Fusion," Actuators, 2025.
- "Vibration and acoustic signal consistent feature fusion network for intelligent bearing fault diagnosis," Engineering Research Express, 2025.
- "Rolling Bearing Acoustic-Vibration Fusion Fault Diagnosis Based on Heterogeneous Modal Perception and Knowledge Distillation," Electronics, 2026.
- "A multimodal domain generalization bearing fault diagnosis method based on acoustic–vibration fusion," Measurement Science and Technology, 2026.
- "Rolling Bearing Fault Diagnosis Method of Acoustic and Vibration Multi-Level Fusion with Attention-1DCNN," PHM-Beijing, 2024.
- "A Multi-Task Multimodal Attention Graph Convolutional Network for Acoustic–Vibration Fusion-Based Rolling Bearing Fault Diagnosis," Applied Sciences, 2026.

> 对公司的启发：多款产品天然同时输出声+振，可以把“声振融合故障诊断”作为差异化技术方向，而不只是各自独立分析。

---

## 8. 异常声检测专项（低功耗/数字型/非接触产品适用）

无故障样本时，异常声检测(Anomalous Sound Detection, ASD)是主流路线：
- 只用正常机器声音训练，输出异常分数；
- 特征：log-Mel 谱、MFCC、STFT；
- 模型：AE/VAE、MobileNet、CNN、Transformer、图卷积；
- 领域：DCASE Challenge Task 2、工业质检、电机/泵/风扇异常。

公开数据集：
- **MIMII**：工业机器故障声（泵、风扇、滑轨、阀门），Purohit et al., 2019。
- **ToyADMOS**：玩具机械运行声，包含机器与音频，Koizumi et al., 2019。
- **DCASE 2020–2024 Task 2**：不同机器类型的无监督异常声检测，含域偏移设置。

检索到的近年代表论文：
- "Unsupervised Anomalous Sound Detection for Machine Condition Monitoring Using Classification-Based Methods," Applied Sciences, 2021.
- "Transformer and Graph Convolution-Based Unsupervised Detection of Machine Anomalous Sound Under Domain Shifts," 2023/2024.
- "Unsupervised Anomalous Sound Detection Using Loss-Weighted Clustered Federated Pre-Training," IEEE MLSP, 2024.

---

## 9. 非接触式声震传感器专项

非接触测振/故障诊断主要路线：
- **激光多普勒测振仪(LDV)**：高精度点测，价格高。
- **麦克风阵列/波束形成**：声源定位与声学成像，适合现场大面积扫描。
- **视觉/高速相机测振**：相位运动放大、光流、亚像素追踪，把视频转成振动信号。
- **事件相机**：低延迟、高动态范围，近年被用于非接触振动测量。
- **雷达/毫米波**：远距离测振，适合不易接触的目标。

检索到的近年代表论文：
- "Vision-based non-contact vibration measurement and fault diagnosis of rolling bearings," MST, 2025.
- "XJTU-DV: Open-source dynamic vision dataset for non-contact vibration measurement and fault diagnosis," CJME, 2026.
- "Non-Contact Machine Vibration Sensing and Fault Diagnosis Method Based on Event Camera," SAFEPROCESS, 2023.
- "Quantitative diagnosis method of beam defects based on laser Doppler non-contact random vibration measurement," Measurement, 2020.

---

## 10. 自供能/能量采集 + 低功耗边缘 AI 专项

自供能传感器对算法的约束：供电间断、采样不连续、计算资源极低。应对思路：
- **事件触发/稀疏采样**：冲击发生时才采，降低占空比。
- **片上特征提取**：在传感器端算 RMS/峭度/包络能量，只上传特征或报警。
- **轻量模型**：MobileNet/TinyML/MCUNet，量化到 INT8，部署到 MCU。
- **能量感知调度**：按剩余能量动态选择“本地轻模型 or 上传原始段”。
- **数据增强与物理仿真**：用能量采集波形自身的特性做故障识别。

检索到的近年代表论文：
- "Self-powered wireless sensor node with hybrid energy harvesting and DL-enhanced vibration sensing for bearing fault diagnosis," Information Fusion, 2025.
- "Wireless Self-Powered Vibration Sensor System for Intelligent Spindle Monitoring," Structural Durability & Health Monitoring, 2023.
- "Toward a Self-Powered Vibration Sensor: The Signal Processing Strategy," Energies, 2021.
- "Energy Harvesting Techniques for Self-Powered Industrial IoT Sensor Nodes," ISIEA, 2025.

---

## 11. 信号调理与硬件链路建议

不同传感器前端差异大，算法必须在调理之后再做，否则“弱特征”会丢在模拟端：

- **压电/电荷型**：电荷放大器 + 低噪声高阻抗前端；注意电缆电容与低频漂移。
- **IEPE/恒流源**：恒流源供电 + 隔直，再增益/滤波；适配器应做抗混叠。
- **4–20mA 电流型**：精密采样电阻转电压，注意共模与隔离，再做带通。
- **MEMS 数字型**：直接读数字流，注意内部滤波、量程与采样率同步。
- **自供能型**：能量采集与信号调理共通道时，需隔离采集与供电噪声。
- **非接触/阵列**：麦克风阵列要标定相位一致性；LDV/视觉要同步帧率与振动带宽。

---

## 12. 没有本地数据时的公开数据集（先跑通算法）

| 数据集 | 内容 | 用途 |
| --- | --- | --- |
| CWRU | 滚动轴承振动，正常+多种故障 | 分类/解调基线 |
| PU (Paderborn) | 轴承多工况、含人工/加速退化 | 迁移/鲁棒性 |
| XJTU-SY | 轴承全寿命加速退化 | RUL/健康指标 |
| PHM 2009/2010 | 齿轮箱 | 齿轮故障 |
| MAFAULDA | 多传感器、多故障 | 多分类/融合 |
| MIMII / ToyADMOS | 工业机器异常声 | 异常声检测 |
| DCASE Task 2 | 多类型机器异常声、域偏移 | 无监督 ASD |
| XJTU-DV | 动态视觉/非接触振动 | 非接触测振 |

建议先用这些公开数据把“FFT → 包络谱/倒谱/谱峭度 → 特征 → ML/DL”整条流水线跑通，再迁移到公司真实数据。

---

## 13. 推荐精读论文（按主题 Top 20）

经典与方法论：
1. Randall & Antoni, 2011, MSSP — 轴承诊断教程（必读）。
2. Antoni, 2006/2007, MSSP — 谱峭度与快速峭度图（必读）。
3. Antoni, 2009, MSSP — 循环平稳分析（进阶）。
4. Dragomiretskiy & Zosso, 2014, IEEE TSP — VMD（必读）。
5. McDonald & Zhao, MSSP — MCKD/MOMEDA 盲解卷积（进阶）。

综述与路线：
6. Lei et al., 2020, MSSP — ML 故障诊断综述与路线图。
7. Zhao et al., 2019, MSSP — 深度学习在机械健康监测中的应用。
8. Hoang & Kang, 2019, Neurocomputing — 轴承故障诊断深度学习综述。

深度学习代表：
9. Janssens et al., 2016, J. Sound Vib. — CNN 旋转机械故障检测。
10. Ince et al., 2016, IEEE TIE — 1D-CNN 实时电机故障检测。
11. Eren et al., 2019, IEEE TII — 紧凑自适应 1D-CNN 轴承诊断。
12. Wen et al., 2018, IEEE TII — 数据驱动故障诊断 CNN。

迁移/域适应：
13. Guo et al., 2017 — 深度卷积迁移学习网络。
14. Han et al., 2019, ISA Trans. — 跨工况深度迁移。
15. Li et al., 2020 — 深度迁移学习故障诊断综述。

声振融合（近三年）：
16. "Improved SE-ResNet Acoustic–Vibration Fusion," Applied Sciences, 2024.
17. "A Multi-Branch Convolution and Dynamic Weighting," Actuators, 2025.
18. "Heterogeneous Modal Perception and Knowledge Distillation," Electronics, 2026.

异常声检测：
19. Purohit et al., 2019 — MIMII 数据集（方法+基准）。
20. "Transformer and Graph Convolution-Based Unsupervised Detection of Machine Anomalous Sound Under Domain Shifts," 2024.

---

## 14. 结论与下一步建议

- **结论一**：公司产品线的核心竞争力在“宽频 + 声振一体化 + 多种前端形态”，算法上应把 **声振融合故障诊断** 和 **低功耗边缘 AI** 作为差异化方向。
- **结论二**：没有本地数据时，先用公开数据集跑通基础流水线，再逐步迁移到真实数据。
- **结论三**：先不追求复杂模型，先用“谱增强 + 特征 + XGBoost/SVM”建立可解释基线，再上 1D-CNN/Transformer/融合网络。

**建议的三个月推进计划**
- 第 1 月：CWRU/MIMII 数据预处理 + FFT/包络谱/倒谱/谱峭度 + 特征 + SVM/XGBoost 基线。
- 第 2 月：1D-CNN/Transformer 端到端；AE/One-Class 异常检测；声振融合双分支网络。
- 第 3 月：迁移学习/域适应；边缘量化与低功耗部署；形成“算法选型对照表 + 演示面板”。

> 后续我可以继续帮你写：公开数据下载与预处理脚本、特征提取库、1D-CNN/Transformer 基线训练脚本，或声振融合网络原型。
