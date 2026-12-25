# -*- coding: utf-8 -*-
"""声振一体化信号处理算法库。

将 ``algorithm_source`` 下的精简算法封装为可直接导入的 Python 包。
既支持按子模块调用（如 ``vibroacoustic.denoise.ssa``），
也把常用函数平铺到包顶层（如 ``from vibroacoustic import welch_psd``）。
"""
# 从当前包内导入 8 个算法子模块，使其能通过 vibroacoustic.<模块名> 访问
from . import (
    fft,  # 基础谱分析（DFT/FFT/窗函数/功率谱）
    basic_dsp,  # 基础数字信号处理（STFT/相关/Welch/滤波）
    denoise,  # 去噪与预处理（去趋势/Hampel/带通/SVD/小波/SSA）
    spectral_enhance,  # 谱增强与解调（包络谱/倒谱/峭度选带）
    decompose,  # 自适应分解与时频（EMD/VMD/EWT/SST/CWT）
    order_analysis,  # 阶比分析（角域重采样/阶次谱）
    interp,  # 插值（线性/三次样条）
    peak_detect,  # 峰值检测
    features,  # 26 维特征提取（时域/频域/包络谱/样本熵）
)

# 从 fft 子模块平铺导入常用函数
from .fft import (
    dft,  # 朴素离散傅里叶变换
    fft_recursive,  # 递归 FFT
    fft_iterative,  # 迭代 FFT
    rfft,  # 实信号 FFT（正频率半谱）
    hann,  # 汉宁窗
    hamming,  # 汉明窗
    blackman,  # 布莱克曼窗
    power_spectrum,  # 加窗单边功率谱
)
# 从 basic_dsp 子模块平铺导入常用函数
from .basic_dsp import (
    stft,  # 短时傅里叶变换
    autocorr,  # 自相关
    cross_corr,  # 互相关
    welch_psd,  # Welch 平均周期图功率谱
    coherence_analysis,  # 双通道相干度、相位差和相干输出功率
    magnitude_squared_coherence,  # 双通道幅值平方相干函数
    lfilter,  # IIR 滤波（直接型 II 转置）
    fir_filter,  # FIR 滤波（直接卷积）
)
# 从 denoise 子模块平铺导入常用函数
from .denoise import (
    detrend_demean,  # 去直流 + 去线性趋势
    hampel_filter,  # Hampel 离群点剔除
    denoise_svd,  # SVD 去噪
    wavelet_denoise,  # 小波阈值去噪
    ssa,  # 奇异谱分析
)
# 从 spectral_enhance 子模块平铺导入常用函数
from .spectral_enhance import (
    hilbert_envelope,  # Hilbert 包络
    envelope_spectrum,  # 包络谱
    envelope_spectrum_entropy,  # 包络谱熵与峰值比
    real_cepstrum,  # 实倒谱
    select_band_by_envelope_kurtosis,  # 包络峭度选带
    fast_kurtogram,  # 简化快速峭度图
)
# 从 decompose 子模块平铺导入常用函数
from .decompose import (
    emd_decompose,  # EMD/EEMD/CEEMDAN 分解
    vmd_component,  # VMD 分解（返回峭度最大模态）
    cwt_scalogram,  # 连续小波变换尺度图
    ewt,  # 经验小波变换
    sst,  # 同步压缩变换
    wavelet_packet_energy,  # 小波包能量熵与高频占比
    lmd_decompose,  # LMD 局域均值分解
    lmd_features,  # LMD 残差占比与 PF 包络谱熵
    hht_features,  # HHT 边际谱熵与峰值频率
)
# 从 order_analysis 子模块平铺导入常用函数
from .order_analysis import (
    angular_resample,  # 角域重采样
    order_spectrum,  # 阶次谱
)
# 从 interp 子模块平铺导入常用函数
from .interp import (
    linear_interp,  # 线性插值
    natural_cubic_spline,  # 自然三次样条插值
)
# 从 peak_detect 子模块平铺导入峰值检测函数
from .peak_detect import find_peaks
# 从 features 子模块平铺导入特征提取接口
from .features import (
    extract_features,  # 26 维特征提取（字典）
    extract_features_vector,  # 26 维特征提取（numpy 向量）
    sample_entropy,  # 样本熵
    FEATURE_NAMES,  # 26 个特征名（顺序）
)

# 包版本号
__version__ = "0.1.0"

# 显式声明可被 from vibroacoustic import * 导出的公共名称
__all__ = [
    # 子模块名
    "fft",
    "basic_dsp",
    "denoise",
    "spectral_enhance",
    "decompose",
    "order_analysis",
    "interp",
    "peak_detect",
    "features",
    # fft 模块的公共函数
    "dft",
    "fft_recursive",
    "fft_iterative",
    "rfft",
    "hann",
    "hamming",
    "blackman",
    "power_spectrum",
    # basic_dsp 模块的公共函数
    "stft",
    "autocorr",
    "cross_corr",
    "welch_psd",
    "coherence_analysis",
    "magnitude_squared_coherence",
    "lfilter",
    "fir_filter",
    # denoise 模块的公共函数
    "detrend_demean",
    "hampel_filter",
    "denoise_svd",
    "wavelet_denoise",
    "ssa",
    # spectral_enhance 模块的公共函数
    "hilbert_envelope",
    "envelope_spectrum",
    "envelope_spectrum_entropy",
    "real_cepstrum",
    "select_band_by_envelope_kurtosis",
    "fast_kurtogram",
    # decompose 模块的公共函数
    "emd_decompose",
    "vmd_component",
    "cwt_scalogram",
    "ewt",
    "sst",
    "wavelet_packet_energy",
    "lmd_decompose",
    "lmd_features",
    "hht_features",
    # order_analysis 模块的公共函数
    "angular_resample",
    "order_spectrum",
    # interp 模块的公共函数
    "linear_interp",
    "natural_cubic_spline",
    # peak_detect 模块的公共函数
    "find_peaks",
    # features 模块的公共函数
    "extract_features",
    "extract_features_vector",
    "sample_entropy",
    "FEATURE_NAMES",
]
