# -*- coding: utf-8 -*-
"""vibroacoustic 算法目录：把包内公开接口声明成可供前端渲染的元信息。

每个算法条目包含：
- id: 唯一标识（module.func）
- group: 前端分组
- module / func: 实际导入与调用目标
- title / desc: 中文标题与说明
- input: 输入模式，决定 server 如何构造函数入参
    signal        以当前信号 x 作为第一个输入（需要 fs 时同时传 fs）
    signal_pow2   同上，但先把信号截断到 2 的幂长度
    window        不需要信号，只按参数生成窗函数
    csv_path      以选中的 CSV 文件路径作为输入（流水线类）
    two_signal    需要两个信号（x 与延迟副本 y），演示互相关
    interp        以信号为已知点做插值重采样
    filter        以信号为输入，同时给滤波器系数
- result: 结果类型，决定前端如何画图
    curve / signal / multiline / image / peaks / table / text / pipeline
- needs_fs: 是否要把采样率 fs 传给函数
- pow2: 是否要求 2 的幂长度
- max_n: 安全长度上限，超出则截断（防止内存爆炸或过慢）
- xlabel / ylabel: 曲线坐标轴标签
- params: 可调参数列表
"""


def _p(name, label, ptype, default, **kw):
    d = {"name": name, "label": label, "type": ptype, "default": default}
    d.update(kw)
    return d


GROUPS = [
    "谱分析 (fft)",
    "基础DSP (basic_dsp)",
    "去噪与预处理 (denoise)",
    "谱增强与解调 (spectral_enhance)",
    "分解与时频 (decompose)",
    "阶比与插值 (order/interp)",
    "峰值检测 (peak_detect)",
    "特征与诊断 (features)",
    "CSV 流水线 (pipeline)",
]


ALGORITHMS = [
    # ---------------------------------------------------------------- fft
    {
        "id": "fft.dft", "group": "谱分析 (fft)", "module": "fft", "func": "dft",
        "title": "DFT 离散傅里叶变换", "desc": "朴素 O(n²) 实现，仅用于教学对照，长度建议 <= 1024。",
        "input": "signal", "result": "curve", "needs_fs": False, "max_n": 1024,
        "xlabel": "频率 (Hz)", "ylabel": "幅值 |X|", "params": [],
    },
    {
        "id": "fft.fft_recursive", "group": "谱分析 (fft)", "module": "fft", "func": "fft_recursive",
        "title": "递归 FFT (Cooley-Tukey)", "desc": "奇偶分治递归实现，长度自动截断为 2 的幂。",
        "input": "signal_pow2", "result": "curve", "needs_fs": False, "pow2": True, "max_n": 16384,
        "xlabel": "频率 (Hz)", "ylabel": "幅值 |X|", "params": [],
    },
    {
        "id": "fft.fft_iterative", "group": "谱分析 (fft)", "module": "fft", "func": "fft_iterative",
        "title": "迭代 FFT (位反转+蝶形)", "desc": "位反转重排 + 蝶形合并，速度优于递归版。",
        "input": "signal_pow2", "result": "curve", "needs_fs": False, "pow2": True, "max_n": 32768,
        "xlabel": "频率 (Hz)", "ylabel": "幅值 |X|", "params": [],
    },
    {
        "id": "fft.rfft", "group": "谱分析 (fft)", "module": "fft", "func": "rfft",
        "title": "实信号 FFT (正频率半谱)", "desc": "只取 DC~Nyquist 的正频率半谱。",
        "input": "signal_pow2", "result": "curve", "needs_fs": False, "pow2": True, "max_n": 32768,
        "xlabel": "频率 (Hz)", "ylabel": "幅值 |X|", "params": [],
    },
    {
        "id": "fft.hann", "group": "谱分析 (fft)", "module": "fft", "func": "hann",
        "title": "汉宁窗", "desc": "旁瓣较低、主瓣较宽；对信号加窗后两端平滑衰减到 0。",
        "input": "window", "result": "signal", "needs_fs": False,
        "xlabel": "时间 (s)", "ylabel": "幅值", "params": [
            _p("n", "窗长", "int", 256, min=1, max=65536),
            _p("sym", "对称窗", "bool", True),
        ],
    },
    {
        "id": "fft.hamming", "group": "谱分析 (fft)", "module": "fft", "func": "hamming",
        "title": "汉明窗", "desc": "第一旁瓣比汉宁窗更低；加窗后两端保留约 0.08 的幅值。",
        "input": "window", "result": "signal", "needs_fs": False,
        "xlabel": "时间 (s)", "ylabel": "幅值", "params": [
            _p("n", "窗长", "int", 256, min=1, max=65536),
            _p("sym", "对称窗", "bool", True),
        ],
    },
    {
        "id": "fft.blackman", "group": "谱分析 (fft)", "module": "fft", "func": "blackman",
        "title": "布莱克曼窗", "desc": "旁瓣最低、动态范围最大；加窗后两端衰减更陡。",
        "input": "window", "result": "signal", "needs_fs": False,
        "xlabel": "时间 (s)", "ylabel": "幅值", "params": [
            _p("n", "窗长", "int", 256, min=1, max=65536),
            _p("sym", "对称窗", "bool", True),
        ],
    },
    {
        "id": "fft.power_spectrum", "group": "谱分析 (fft)", "module": "fft", "func": "power_spectrum",
        "title": "加窗单边功率谱", "desc": "加窗 → FFT → 取幅值平方 → 窗能量归一化。",
        "input": "signal_pow2", "result": "curve", "needs_fs": True, "pow2": True, "max_n": 32768,
        "xlabel": "频率 (Hz)", "ylabel": "功率谱密度", "params": [
            _p("window", "窗函数", "select", "hann", options=["hann", "hamming", "blackman", "rect"]),
        ],
    },

    # ---------------------------------------------------------- basic_dsp
    {
        "id": "basic_dsp.stft", "group": "基础DSP (basic_dsp)", "module": "basic_dsp", "func": "stft",
        "title": "短时傅里叶变换 STFT", "desc": "分帧 + 加窗 + FFT，得到时频幅度谱。",
        "input": "signal", "result": "image", "needs_fs": True, "max_n": 200000,
        "xlabel": "时间 (s)", "ylabel": "频率 (Hz)", "params": [
            _p("nperseg", "每帧点数", "int", 256, min=16, max=8192),
            _p("noverlap", "重叠点数", "int", None, nullable=True, min=0, max=8192),
            _p("window", "窗函数", "select", "hann", options=["hann", "rect", "none"]),
        ],
    },
    {
        "id": "basic_dsp.autocorr", "group": "基础DSP (basic_dsp)", "module": "basic_dsp", "func": "autocorr",
        "title": "自相关", "desc": "Wiener-Khinchin 定理 FFT 实现，检测周期性/冲击重复频率。",
        "input": "signal", "result": "curve", "needs_fs": False, "max_n": 200000,
        "xlabel": "滞后 (样本)", "ylabel": "自相关", "params": [],
    },
    {
        "id": "basic_dsp.cross_corr", "group": "基础DSP (basic_dsp)", "module": "basic_dsp", "func": "cross_corr",
        "title": "互相关", "desc": "当前信号与其延迟副本的互相关，峰位对应时延。",
        "input": "two_signal", "result": "curve", "needs_fs": False, "max_n": 200000,
        "xlabel": "时延 (样本)", "ylabel": "互相关", "params": [
            _p("lag_samples", "副本延迟点数", "int", 100, min=-100000, max=100000),
        ],
    },
    {
        "id": "basic_dsp.coherence", "group": "基础DSP (basic_dsp)", "module": "basic_dsp",
        "func": "magnitude_squared_coherence",
        "title": "双通道相干度（合成延迟示例）",
        "desc": "当前信号与其延迟副本的幅值平方相干 γ²，范围 0～1；真实 AIN1/AIN2 请用本地数据的双通道相干分析面板。",
        "input": "two_signal", "result": "curve", "needs_fs": True, "max_n": 200000,
        "xlabel": "频率 (Hz)", "ylabel": "幅值平方相干 γ²", "params": [
            _p("lag_samples", "副本延迟点数", "int", 100, min=-100000, max=100000),
            _p("nperseg", "每段点数", "int", 512, min=16, max=8192),
            _p("window", "窗函数", "select", "hann", options=["hann", "hamming", "blackman"]),
        ],
    },
    {
        "id": "basic_dsp.welch_psd", "group": "基础DSP (basic_dsp)", "module": "basic_dsp", "func": "welch_psd",
        "title": "Welch 功率谱密度", "desc": "分帧平均周期图，大幅降低谱估计方差，最常用。",
        "input": "signal", "result": "curve", "needs_fs": True, "max_n": 500000,
        "xlabel": "频率 (Hz)", "ylabel": "功率谱密度", "params": [
            _p("nperseg", "每段点数", "int", 256, min=16, max=16384),
            _p("noverlap", "重叠点数", "int", None, nullable=True, min=0, max=16384),
            _p("window", "窗函数", "select", "hann", options=["hann", "rect", "none"]),
        ],
    },
    {
        "id": "basic_dsp.lfilter", "group": "基础DSP (basic_dsp)", "module": "basic_dsp", "func": "lfilter",
        "title": "IIR 滤波 (lfilter)", "desc": "直接型 II 转置差分方程，输入 b/a 系数（逗号分隔）。",
        "input": "filter", "result": "signal", "needs_fs": False, "max_n": 200000,
        "xlabel": "时间 (s)", "ylabel": "幅值", "params": [
            _p("b", "分子系数 b", "text", "0.2,0.5,0.2"),
            _p("a", "分母系数 a", "text", "1.0"),
        ],
    },
    {
        "id": "basic_dsp.fir_filter", "group": "基础DSP (basic_dsp)", "module": "basic_dsp", "func": "fir_filter",
        "title": "FIR 滤波 (卷积)", "desc": "FIR 直接卷积（same 对齐），线性相位。",
        "input": "filter", "result": "signal", "needs_fs": False, "max_n": 200000,
        "xlabel": "时间 (s)", "ylabel": "幅值", "params": [
            _p("b", "FIR 系数 b", "text", "0.2,0.5,0.2"),
        ],
    },

    # ------------------------------------------------------------- denoise
    {
        "id": "denoise.detrend_demean", "group": "去噪与预处理 (denoise)", "module": "denoise", "func": "detrend_demean",
        "title": "去直流 + 去线性趋势", "desc": "减均值后线性去趋势，消除直流与缓慢漂移。",
        "input": "signal", "result": "signal", "needs_fs": False, "max_n": 1000000,
        "xlabel": "时间 (s)", "ylabel": "幅值", "params": [],
    },
    {
        "id": "denoise.hampel_filter", "group": "去噪与预处理 (denoise)", "module": "denoise", "func": "hampel_filter",
        "title": "Hampel 离群点剔除", "desc": "用局部中位数替换超阈值点，稳健剔除脉冲离群点。",
        "input": "signal", "result": "signal", "needs_fs": False, "max_n": 500000,
        "xlabel": "时间 (s)", "ylabel": "幅值", "params": [
            _p("window", "滑动窗宽(奇数)", "int", 5, min=3, max=101),
            _p("n_sigma", "阈值倍数", "float", 3.0, min=0.1, max=20.0),
        ],
    },
    {
        "id": "denoise.bandpass", "group": "去噪与预处理 (denoise)", "module": "denoise", "func": "bandpass",
        "title": "Butterworth 带通滤波", "desc": "零相位带通（filtfilt），无相位失真。",
        "input": "signal", "result": "signal", "needs_fs": True, "max_n": 200000,
        "xlabel": "时间 (s)", "ylabel": "幅值", "params": [
            _p("low", "下限频率 (Hz)", "float", 100.0, min=1e-6),
            _p("high", "上限频率 (Hz)", "float", 1000.0, min=1e-6),
            _p("order", "阶数", "int", 4, min=1, max=12),
        ],
    },
    {
        "id": "denoise.denoise_svd", "group": "去噪与预处理 (denoise)", "module": "denoise", "func": "denoise_svd",
        "title": "Hankel 矩阵 SVD 去噪", "desc": "保留前若干奇异值重建，抑制噪声成分。",
        "input": "signal", "result": "signal", "needs_fs": False, "max_n": 200000,
        "xlabel": "时间 (s)", "ylabel": "幅值", "params": [
            _p("keep_components", "保留奇异值数", "int", None, nullable=True, min=1, max=500),
            _p("max_len", "最大处理长度", "int", 2000, min=64, max=20000),
        ],
    },
    {
        "id": "denoise.wavelet_denoise", "group": "去噪与预处理 (denoise)", "module": "denoise", "func": "wavelet_denoise",
        "title": "小波阈值去噪", "desc": "小波分解后按 VisuShrink 阈值收缩细节系数（需 PyWavelets）。",
        "input": "signal", "result": "signal", "needs_fs": False, "max_n": 200000,
        "xlabel": "时间 (s)", "ylabel": "幅值", "params": [
            _p("wavelet", "小波名", "select", "db4", options=["db4", "db8", "sym4", "coif1"]),
            _p("level", "分解层数", "int", None, nullable=True, min=1, max=12),
            _p("mode", "阈值模式", "select", "soft", options=["soft", "hard"]),
        ],
    },
    {
        "id": "denoise.ssa", "group": "去噪与预处理 (denoise)", "module": "denoise", "func": "ssa",
        "title": "奇异谱分析 SSA", "desc": "轨迹矩阵 SVD 分解，分离趋势、周期与噪声子空间。",
        "input": "signal", "result": "multiline", "needs_fs": False, "max_n": 4096,
        "xlabel": "时间 (s)", "ylabel": "幅值", "params": [
            _p("window_len", "嵌入窗长 L", "int", None, nullable=True, min=2),
            _p("n_components", "保留成分数", "int", None, nullable=True, min=1, max=200),
        ],
    },

    # ------------------------------------------------------ spectral_enhance
    {
        "id": "spectral_enhance.hilbert_envelope", "group": "谱增强与解调 (spectral_enhance)", "module": "spectral_enhance", "func": "hilbert_envelope",
        "title": "Hilbert 包络", "desc": "解析信号模值，包络解调的基础。",
        "input": "signal", "result": "signal", "needs_fs": False, "max_n": 1000000,
        "xlabel": "时间 (s)", "ylabel": "幅值", "params": [],
    },
    {
        "id": "spectral_enhance.bandpass", "group": "谱增强与解调 (spectral_enhance)", "module": "spectral_enhance", "func": "bandpass",
        "title": "Butterworth 带通滤波", "desc": "与 denoise.bandpass 一致，供包络谱/选带内部调用。",
        "input": "signal", "result": "signal", "needs_fs": True, "max_n": 500000,
        "xlabel": "时间 (s)", "ylabel": "幅值", "params": [
            _p("low", "下限频率 (Hz)", "float", 100.0, min=1e-6),
            _p("high", "上限频率 (Hz)", "float", 1000.0, min=1e-6),
            _p("order", "阶数", "int", 4, min=1, max=12),
        ],
    },
    {
        "id": "spectral_enhance.envelope_spectrum", "group": "谱增强与解调 (spectral_enhance)", "module": "spectral_enhance", "func": "envelope_spectrum",
        "title": "包络谱", "desc": "Hilbert 包络后 FFT，显示调制/冲击重复频率。",
        "input": "signal", "result": "curve", "needs_fs": True, "max_n": 1000000,
        "xlabel": "频率 (Hz)", "ylabel": "包络谱幅值", "params": [
            _p("low", "带通下限 (Hz)", "float", None, nullable=True, min=1e-6),
            _p("high", "带通上限 (Hz)", "float", None, nullable=True, min=1e-6),
        ],
    },
    {
        "id": "spectral_enhance.envelope_spectrum_entropy", "group": "谱增强与解调 (spectral_enhance)", "module": "spectral_enhance", "func": "envelope_spectrum_entropy",
        "title": "包络谱熵与峰值比", "desc": "计算 0–max_freq 包络谱的归一化谱熵、峰值比和峰值频率，衡量调制成分集中度。",
        "input": "signal", "result": "table", "needs_fs": True, "max_n": 262144,
        "xlabel": "频率 (Hz)", "ylabel": "包络谱", "params": [
            _p("low", "带通下限 (Hz)", "float", None, nullable=True, min=1e-6),
            _p("high", "带通上限 (Hz)", "float", None, nullable=True, min=1e-6),
            _p("max_freq", "统计最高频率 (Hz)", "float", 2000.0, min=1.0),
        ],
    },
    {
        "id": "spectral_enhance.real_cepstrum", "group": "谱增强与解调 (spectral_enhance)", "module": "spectral_enhance", "func": "real_cepstrum",
        "title": "实倒谱", "desc": "对数幅值谱的逆 FFT，压缩边带族为倒频域单峰。",
        "input": "signal", "result": "curve", "needs_fs": False, "max_n": 500000,
        "xlabel": "倒频率 (样本)", "ylabel": "倒谱幅值", "params": [],
    },
    {
        "id": "spectral_enhance.select_band_by_envelope_kurtosis", "group": "谱增强与解调 (spectral_enhance)", "module": "spectral_enhance", "func": "select_band_by_envelope_kurtosis",
        "title": "包络峭度选带 (Protrugram)", "desc": "扫描候选频带，取包络峭度最大的带通信号。",
        "input": "signal", "result": "signal", "needs_fs": True, "max_n": 500000,
        "xlabel": "时间 (s)", "ylabel": "幅值", "params": [
            _p("low", "扫描下限 (Hz)", "float", 1000.0, min=1e-6),
            _p("high", "扫描上限 (Hz)", "float", 40000.0, min=1e-6),
            _p("n_bands", "候选中心数", "int", 8, min=1, max=64),
            _p("bandwidth", "带宽 (Hz)", "float", None, nullable=True, min=1e-6),
        ],
    },
    {
        "id": "spectral_enhance.fast_kurtogram", "group": "谱增强与解调 (spectral_enhance)", "module": "spectral_enhance", "func": "fast_kurtogram",
        "title": "简化 Fast Kurtogram", "desc": "八度带谱峭度选带，返回最佳共振带与全部候选带。",
        "input": "signal", "result": "table", "needs_fs": True, "max_n": 131072,
        "xlabel": "频率 (Hz)", "ylabel": "峭度", "params": [
            _p("n_levels", "分解层数", "int", 4, min=1, max=8),
            _p("low", "扫描下限 (Hz)", "float", None, nullable=True, min=1e-6),
            _p("high", "扫描上限 (Hz)", "float", None, nullable=True, min=1e-6),
        ],
    },

    # ----------------------------------------------------------- decompose
    {
        "id": "decompose.emd_decompose", "group": "分解与时频 (decompose)", "module": "decompose", "func": "emd_decompose",
        "title": "EMD 经验模态分解", "desc": "自适应拆解 IMF（支持 EMD/EEMD/CEEMDAN，需 PyEMD）。",
        "input": "signal", "result": "signal", "needs_fs": False, "max_n": 20000,
        "xlabel": "时间 (s)", "ylabel": "幅值", "params": [
            _p("method", "分解方法", "select", "emd", options=["emd", "eemd", "ceemdan"]),
            _p("select", "返回方式", "select", "max_kurtosis", options=["max_kurtosis", "all"]),
        ],
    },
    {
        "id": "decompose.vmd_component", "group": "分解与时频 (decompose)", "module": "decompose", "func": "vmd_component",
        "title": "VMD 变分模态分解", "desc": "分解为 K 个带限模态，返回峭度最大者（需 vmdpy）。",
        "input": "signal", "result": "signal", "needs_fs": True, "max_n": 8192,
        "xlabel": "时间 (s)", "ylabel": "幅值", "params": [
            _p("K", "模态数 K", "int", 4, min=1, max=16),
            _p("alpha", "保真平衡 alpha", "float", 2000.0, min=10.0),
            _p("tau", "噪声容限 tau", "float", 0.0, min=0.0),
            _p("DC", "保留直流", "select", "0", options=["0", "1"], coerce="int"),
            _p("init", "初始化方式", "select", "1", options=["0", "1"], coerce="int"),
            _p("tol", "收敛容差", "float", 1e-7, min=1e-12),
        ],
    },
    {
        "id": "decompose.cwt_scalogram", "group": "分解与时频 (decompose)", "module": "decompose", "func": "cwt_scalogram",
        "title": "CWT 尺度图", "desc": "连续小波变换尺度图，多分辨率观察时频结构（需 PyWavelets）。",
        "input": "signal", "result": "image", "needs_fs": True, "max_n": 20000,
        "xlabel": "时间 (s)", "ylabel": "频率 (Hz)", "params": [
            _p("wavelet", "小波名", "select", "morl", options=["morl", "mexh"]),
            _p("max_scale", "最大尺度", "int", 128, min=2, max=256),
        ],
    },
    {
        "id": "decompose.ewt", "group": "分解与时频 (decompose)", "module": "decompose", "func": "ewt",
        "title": "EWT 经验小波变换", "desc": "Gilles 2013，按谱峰划分频带构造 Meyer 小波。",
        "input": "signal", "result": "multiline", "needs_fs": True, "max_n": 200000,
        "xlabel": "时间 (s)", "ylabel": "幅值", "params": [
            _p("N", "保留谱峰个数", "int", 4, nullable=True, min=1, max=64),
            _p("gamma", "过渡带宽系数", "float", None, nullable=True, min=0.01, max=0.45),
        ],
    },
    {
        "id": "decompose.sst", "group": "分解与时频 (decompose)", "module": "decompose", "func": "sst",
        "title": "SST 同步压缩变换", "desc": "把 CWT 能量压缩到瞬时频率上（需 PyWavelets，教学简化版）。",
        "input": "signal", "result": "image", "needs_fs": True, "max_n": 4096,
        "xlabel": "时间 (s)", "ylabel": "频率 (Hz)", "params": [
            _p("wavelet", "小波名", "select", "morl", options=["morl"]),
            _p("max_scale", "最大尺度", "int", 64, min=2, max=128),
            _p("n_freqs", "频率 bin 数", "int", None, nullable=True, min=2, max=512),
        ],
    },
    {
        "id": "decompose.wavelet_packet_energy", "group": "分解与时频 (decompose)", "module": "decompose", "func": "wavelet_packet_energy",
        "title": "小波包能量熵", "desc": "小波包分解后统计子带能量熵、高低频能量比和主导子带。",
        "input": "signal", "result": "table", "needs_fs": False, "max_n": 131072,
        "xlabel": "子带", "ylabel": "能量", "params": [
            _p("wavelet", "小波基", "select", "db4", options=["db4", "sym4", "coif2"]),
            _p("max_level", "分解层数", "int", 5, min=1, max=8),
        ],
    },
    {
        "id": "decompose.lmd_decompose", "group": "分解与时频 (decompose)", "module": "decompose", "func": "lmd_decompose",
        "title": "LMD 局域均值分解", "desc": "通过局部极值包络估计局部均值/幅值，分离 PF 乘积函数和残差。",
        "input": "signal", "result": "multiline", "needs_fs": False, "max_n": 32768,
        "xlabel": "时间 (s)", "ylabel": "幅值", "params": [
            _p("max_pfs", "最多 PF 数", "int", 3, min=1, max=6),
            _p("max_sift", "最大筛选次数", "int", 5, min=1, max=10),
            _p("tol", "幅值收敛阈值", "float", 0.08, min=0.001, max=1.0),
        ],
    },
    {
        "id": "decompose.lmd_features", "group": "分解与时频 (decompose)", "module": "decompose", "func": "lmd_features",
        "title": "LMD 残差与包络熵", "desc": "提取 LMD 残差能量占比、PF 能量比、PF2 包络谱熵和加权包络谱熵。",
        "input": "signal", "result": "table", "needs_fs": True, "max_n": 65536,
        "xlabel": "特征", "ylabel": "值", "params": [
            _p("max_pfs", "最多 PF 数", "int", 3, min=1, max=6),
            _p("max_sift", "最大筛选次数", "int", 5, min=1, max=10),
            _p("tol", "幅值收敛阈值", "float", 0.08, min=0.001, max=1.0),
            _p("max_freq", "包络谱统计上限 (Hz)", "float", 2000.0, min=1.0),
        ],
    },
    {
        "id": "decompose.hht_features", "group": "分解与时频 (decompose)", "module": "decompose", "func": "hht_features",
        "title": "HHT 边际谱特征", "desc": "EMD + Hilbert 变换统计边际谱熵、峰值频率和峰值集中度（需 PyEMD）。",
        "input": "signal", "result": "table", "needs_fs": True, "max_n": 32768,
        "xlabel": "频率 (Hz)", "ylabel": "边际谱", "params": [
            _p("max_imfs", "最多 IMF 数", "int", 4, min=1, max=8),
            _p("n_bins", "边际谱频率 bin 数", "int", 128, min=16, max=512),
        ],
    },

    # ------------------------------------------------------ order / interp
    {
        "id": "order_analysis.angular_resample", "group": "阶比与插值 (order/interp)", "module": "order_analysis", "func": "angular_resample",
        "title": "角域重采样 (COT)", "desc": "把等时间采样转为等角度采样，恒转速输入。",
        "input": "signal", "result": "signal", "needs_fs": True, "max_n": 500000,
        "xlabel": "角度 (样本)", "ylabel": "幅值", "params": [
            _p("rpm", "转速 (rpm)", "float", 1200.0, min=1.0),
        ],
    },
    {
        "id": "order_analysis.order_spectrum", "group": "阶比与插值 (order/interp)", "module": "order_analysis", "func": "order_spectrum",
        "title": "阶次谱", "desc": "角域重采样后 FFT，横轴为阶次。",
        "input": "signal", "result": "curve", "needs_fs": True, "max_n": 500000,
        "xlabel": "阶次", "ylabel": "阶次谱幅值", "params": [
            _p("rpm", "转速 (rpm)", "float", 1200.0, min=1.0),
        ],
    },
    {
        "id": "interp.linear_interp", "group": "阶比与插值 (order/interp)", "module": "interp", "func": "linear_interp",
        "title": "线性插值", "desc": "对当前信号做线性插值重采样（演示用）。",
        "input": "interp", "result": "curve", "needs_fs": False, "max_n": 100000,
        "xlabel": "查询点", "ylabel": "插值结果", "params": [
            _p("upsample", "重采样倍数", "int", 2, min=2, max=16),
        ],
    },
    {
        "id": "interp.natural_cubic_spline", "group": "阶比与插值 (order/interp)", "module": "interp", "func": "natural_cubic_spline",
        "title": "自然三次样条插值", "desc": "对当前信号做三次样条重采样（演示用）。",
        "input": "interp", "result": "curve", "needs_fs": False, "max_n": 100000,
        "xlabel": "查询点", "ylabel": "插值结果", "params": [
            _p("upsample", "重采样倍数", "int", 2, min=2, max=16),
        ],
    },

    # ---------------------------------------------------------- peak_detect
    {
        "id": "peak_detect.find_peaks", "group": "峰值检测 (peak_detect)", "module": "peak_detect", "func": "find_peaks",
        "title": "局部极大值峰值检测", "desc": "左升右降找峰，支持 height / distance 过滤。",
        "input": "signal", "result": "peaks", "needs_fs": False, "max_n": 200000,
        "xlabel": "样本点", "ylabel": "幅值", "params": [
            _p("height", "最小幅度", "float", None, nullable=True),
            _p("distance", "最小间隔", "int", 1, min=1, max=100000),
        ],
    },

    # ------------------------------------------------------------- features
    {
        "id": "features.extract_features", "group": "特征与诊断 (features)", "module": "features", "func": "extract_features",
        "title": "26 维特征提取", "desc": "时域 12 + 频域 9 + 包络谱 4 + 样本熵 1，用于后续分类诊断。",
        "input": "signal", "result": "table", "needs_fs": True, "max_n": 2000000,
        "xlabel": "", "ylabel": "", "params": [],
    },

    # -------------------------------------------------------------- pipeline
    {
        "id": "pipeline.read_meta", "group": "CSV 流水线 (pipeline)", "module": "pipeline", "func": "read_meta",
        "title": "读取 CSV 元信息", "desc": "解析前 3 行元信息（采样率、时间、通道、列名）。",
        "input": "csv_path", "result": "table", "needs_fs": False,
        "xlabel": "", "ylabel": "", "params": [],
    },
    {
        "id": "pipeline.load_signal", "group": "CSV 流水线 (pipeline)", "module": "pipeline", "func": "load_signal",
        "title": "读取 CSV 信号列", "desc": "跳过前 3 行只读第 2 列，返回 float32 信号。",
        "input": "csv_path", "result": "signal", "needs_fs": False,
        "xlabel": "时间 (s)", "ylabel": "幅值", "params": [
            _p("max_rows", "最多读取行数", "int", None, nullable=True, min=1),
        ],
    },
    {
        "id": "pipeline.decimate", "group": "CSV 流水线 (pipeline)", "module": "pipeline", "func": "decimate",
        "title": "抽取降采样", "desc": "按整数倍 FIR 抗混叠抽取，降低数据量。",
        "input": "signal", "result": "signal", "needs_fs": True, "max_n": 2000000,
        "xlabel": "时间 (s)", "ylabel": "幅值", "params": [
            _p("target_fs", "目标采样率 (Hz)", "float", 256000.0, min=1.0),
        ],
    },
    {
        "id": "pipeline.report_peaks", "group": "CSV 流水线 (pipeline)", "module": "pipeline", "func": "report_peaks",
        "title": "谱峰报告", "desc": "对当前信号的 Welch PSD 找主峰并打印（内部调用）。",
        "input": "signal", "result": "text", "needs_fs": True, "max_n": 500000,
        "xlabel": "", "ylabel": "", "params": [
            _p("min_prom_db", "最小突出度 (dB)", "float", 20.0, min=0.0),
            _p("distance_hz", "最小间隔 (Hz)", "float", 100.0, min=0.0),
            _p("n_top", "打印前 N 个", "int", 12, min=1, max=100),
        ],
    },
    {
        "id": "pipeline.band_power_summary", "group": "CSV 流水线 (pipeline)", "module": "pipeline", "func": "band_power_summary",
        "title": "频带能量占比", "desc": "按 0–1k/1k–10k/10k–100k/100k–500k Hz 汇总能量占比。",
        "input": "signal", "result": "text", "needs_fs": True, "max_n": 500000,
        "xlabel": "", "ylabel": "", "params": [],
    },
    {
        "id": "pipeline.analyze", "group": "CSV 流水线 (pipeline)", "module": "pipeline", "func": "analyze",
        "title": "一键完整流水线", "desc": "读取→去趋势→Welch PSD→包络谱→倒谱→Kurtogram→出图。",
        "input": "csv_path", "result": "pipeline", "needs_fs": False,
        "xlabel": "", "ylabel": "", "params": [
            _p("seg_sec", "只取前 N 秒", "float", None, nullable=True, min=0.001),
            _p("decimate_fs", "目标采样率 (Hz)", "float", None, nullable=True, min=1.0),
            _p("max_rows", "最多读取行数", "int", None, nullable=True, min=1),
            _p("env_max_hz", "包络谱上限 (Hz)", "float", None, nullable=True, min=1.0),
        ],
    },
]


def by_id(aid):
    for a in ALGORITHMS:
        if a["id"] == aid:
            return a
    return None


# --------------------------------------------------------------------------- #
# 每个算法的简要陈述：brief 说明算法，expect 说明预期结果
# --------------------------------------------------------------------------- #
BRIEFS = {
    "fft.dft": {
        "brief": "按定义公式直接计算离散傅里叶变换，复杂度 O(n²)，仅适合短信号做教学对照。",
        "expect": "输出单边幅值谱（只显示 0~Nyquist），整周期采样的正弦会呈现一个干净的单一谱峰。",
        "expect_real": "对真实采集数据，谱峰位置反映实际频率成分；可能出现多峰、展宽和宽带噪声底，属正常现象。",
    },
    "fft.fft_recursive": {
        "brief": "Cooley-Tukey 递归 FFT，按奇偶分治再蝶形合并，复杂度 O(n log n)。",
        "expect": "单边幅值谱峰值位于信号主频处，结果与 numpy.fft 一致。",
        "expect_real": "真实数据的单边幅值谱会显示实际频率成分；受截断长度影响，峰值可能展宽。",
    },
    "fft.fft_iterative": {
        "brief": "位反转重排 + 蝶形合并的迭代 FFT，避免递归开销，速度更快。",
        "expect": "单边幅值谱峰值位于信号主频处，与递归版结果一致。",
        "expect_real": "真实数据的单边幅值谱会显示实际频率成分；受截断长度影响，峰值可能展宽。",
    },
    "fft.rfft": {
        "brief": "实信号 FFT，只保留 DC 到 Nyquist 的正频率半谱，用于功率谱/包络谱。",
        "expect": "得到正频率半谱，主峰位于信号频率成分处。",
        "expect_real": "真实数据的正频率半谱会显示实际频率成分，并伴随宽带噪声底。",
    },
    "fft.hann": {
        "brief": "汉宁窗，旁瓣较低、主瓣较宽；对信号加窗后两端平滑衰减到 0。",
        "expect": "对当前信号前 n 点施加汉宁窗，得到两端衰减、中间保持原幅值的加窗波形。",
    },
    "fft.hamming": {
        "brief": "汉明窗，第一旁瓣比汉宁窗更低；加窗后两端保留约 0.08 的幅值。",
        "expect": "对当前信号前 n 点施加汉明窗，得到两端约 0.08 倍幅值的加窗波形。",
    },
    "fft.blackman": {
        "brief": "布莱克曼窗，旁瓣最低、动态范围最大；加窗后两端衰减更陡。",
        "expect": "对当前信号前 n 点施加布莱克曼窗，得到两端衰减更陡的加窗波形。",
    },
    "fft.power_spectrum": {
        "brief": "加窗单边功率谱：加窗 → FFT → 幅值平方 → 按窗能量归一化。",
        "expect": "在信号主频处出现功率谱峰，峰的位置对应信号主要能量频率。",
        "note": "单段加窗谱本来就是用来看短时窗内频谱的，毛刺多是正常的。",
    },

    "basic_dsp.stft": {
        "brief": "短时傅里叶变换：分帧加窗逐帧 FFT，得到时频幅度谱。",
        "expect": "时频图上能看到各频率成分随时间的变化，例如 chirp 会呈现斜线。",
    },
    "basic_dsp.autocorr": {
        "brief": "自相关，用 Wiener-Khinchin 定理 FFT 实现，衡量信号与自身延迟的相似度。",
        "expect": "周期信号在周期整数倍的滞后处出现峰值，纯噪声只在零滞后有尖峰。",
    },
    "basic_dsp.cross_corr": {
        "brief": "互相关，衡量两个信号在不同时延下的相似程度。",
        "expect": "用信号与其延迟副本做互相关时，峰值应出现在对应的延迟点。",
    },
    "basic_dsp.coherence": {
        "brief": "双通道幅值平方相干 γ²，衡量两个信号在各频率上是否具有稳定线性共同成分。",
        "expect": "当前信号与其延迟副本在主要频率上相干度接近 1，不相关噪声的相干度接近 0。",
        "note": "这里用延迟副本演示算法；真实采集数据请在本地数据页使用“双通道相干分析”，直接读取 AIN1 与 AIN2。",
    },
    "basic_dsp.welch_psd": {
        "brief": "Welch 平均周期图功率谱密度，分帧平均以降低谱估计方差。",
        "expect": "在信号主频处出现平滑清晰的谱峰，噪声基底相对平稳。",
    },
    "basic_dsp.lfilter": {
        "brief": "IIR 滤波，直接型 II 转置差分方程，与 scipy.signal.lfilter 同公式。",
        "expect": "输出为按 b/a 系数滤波后的波形，通带外成分被抑制。",
    },
    "basic_dsp.fir_filter": {
        "brief": "FIR 滤波，直接卷积（same 对齐），线性相位、无条件稳定。",
        "expect": "输出为按 FIR 系数卷积后的波形，保留线性相位特性。",
    },

    "denoise.detrend_demean": {
        "brief": "去直流 + 去线性趋势，消除直流偏置与缓慢漂移。",
        "expect": "输出波形均值约为 0，无明显线性上升或下降趋势。",
    },
    "denoise.hampel_filter": {
        "brief": "Hampel 离群点剔除，用局部中位数替换超出阈值的脉冲点。",
        "expect": "波形中的孤立尖峰被替换为局部中位数，整体更平滑。",
    },
    "denoise.bandpass": {
        "brief": "Butterworth 带通滤波 + 零相位 filtfilt，无相位失真。",
        "expect": "输出仅保留通带内的频率成分，带外成分被明显抑制。",
    },
    "denoise.denoise_svd": {
        "brief": "构造 Hankel 矩阵做 SVD，保留大奇异值重建以抑制噪声。",
        "expect": "输出比输入更平滑，随机噪声被削弱，主成分被保留。",
    },
    "denoise.wavelet_denoise": {
        "brief": "小波阈值去噪：分解后按 VisuShrink 阈值收缩细节系数再重构。",
        "expect": "软阈值输出更平滑，硬阈值保留更多冲击细节。",
    },
    "denoise.ssa": {
        "brief": "奇异谱分析：轨迹矩阵 SVD 分解后对角平均，分离趋势、周期与噪声。",
        "expect": "各成分分别对应趋势、周期与噪声子空间，重建信号为保留成分之和。",
    },

    "spectral_enhance.hilbert_envelope": {
        "brief": "Hilbert 包络，取解析信号的模值，是包络解调的基础。",
        "expect": "输出信号的瞬时幅值包络，在冲击或调制位置出现凸起。",
    },
    "spectral_enhance.bandpass": {
        "brief": "Butterworth 带通滤波（零相位），供包络谱/选带内部调用。",
        "expect": "仅保留通带内成分，与 denoise.bandpass 行为一致。",
    },
    "spectral_enhance.envelope_spectrum": {
        "brief": "包络谱：Hilbert 包络后去均值再做 FFT，凸显调制/冲击重复频率。",
        "expect": "在冲击重复频率或调制频率处出现谱峰。",
    },
    "spectral_enhance.envelope_spectrum_entropy": {
        "brief": "包络谱熵：在 0–max_freq 包络谱上计算归一化 Shannon 熵、峰值比与峰值频率，衡量调制能量是否集中。",
        "expect": "希望熵较低、峰值比较高；谱峰集中在调制/冲击频率，而不是均匀铺开。",
    },
    "spectral_enhance.real_cepstrum": {
        "brief": "实倒谱：对数幅值谱的逆 FFT，用于检测周期调制与谐波族。",
        "expect": "周期性边带被压缩成倒频域的单峰，便于识别调制周期。",
    },
    "spectral_enhance.select_band_by_envelope_kurtosis": {
        "brief": "包络峭度选带（轻量 Protrugram），扫描候选频带取峭度最大者。",
        "expect": "返回峭度最大的带通信号，即最可能承载冲击故障信息的共振带。",
    },
    "spectral_enhance.fast_kurtogram": {
        "brief": "简化 Fast Kurtogram，按八度带逐带计算包络峭度并选最佳频带。",
        "expect": "返回最佳共振频带（低/高/中心/带宽/峭度）以及全部候选带明细。",
    },

    "decompose.emd_decompose": {
        "brief": "经验模态分解 EMD/EEMD/CEEMDAN，自适应地把信号拆成本征模态函数 IMF。",
        "expect": "分解出若干 IMF，峭度最大的 IMF 通常包含冲击成分。",
    },
    "decompose.vmd_component": {
        "brief": "变分模态分解 VMD，把信号分解为 K 个带限模态。",
        "expect": "返回峭度最大的模态分量，代表冲击性最强的成分。",
    },
    "decompose.cwt_scalogram": {
        "brief": "连续小波变换 CWT 尺度图，多分辨率观察时频结构。",
        "expect": "时频图上显示能量随时间和尺度的分布，适合非平稳信号。",
    },
    "decompose.ewt": {
        "brief": "经验小波变换 EWT（Gilles 2013），按频谱峰值划分频带构造 Meyer 小波。",
        "expect": "得到若干按频带划分的模态以及对应的频带边界。",
    },
    "decompose.sst": {
        "brief": "同步压缩变换 SST，把 CWT 能量压缩到瞬时频率上。",
        "expect": "时频脊线比 CWT 更清晰，频率分辨率更高。",
    },
    "decompose.wavelet_packet_energy": {
        "brief": "小波包分解把信号能量分到多个子带，统计归一化能量熵、高/低频能量比和主导子带。",
        "expect": "纯周期或单一成分信号的子带能量集中、熵较低；泄漏/宽带冲击使能量分布发生变化。",
    },
    "decompose.lmd_decompose": {
        "brief": "LMD 局域均值分解，通过局部均值和局部幅值迭代分离乘积函数 PF，并返回残差。",
        "expect": "得到若干 PF 分量和残差，PF 由高频到低频排列，残差代表未能分解的缓慢成分。",
    },
    "decompose.lmd_features": {
        "brief": "LMD 特征：残差能量占比、PF 能量占比、PF2 包络谱熵和 PF 能量加权包络谱熵。",
        "expect": "泄漏或冲击调制会改变 PF 能量分配和包络谱集中程度，可配合 WPT/HHT 作为泄漏候选特征。",
    },
    "decompose.hht_features": {
        "brief": "Hilbert-Huang 边际谱：EMD 得到 IMF，Hilbert 变换得到瞬时频率/幅值，加权统计为边际谱。",
        "expect": "输出 IMF 数、边际谱熵、峰值频率和峰值比；多频信号峰值落在主要成分处。",
    },

    "order_analysis.angular_resample": {
        "brief": "角域重采样（COT），把等时间采样转为等角度采样，用于阶比分析。",
        "expect": "输出等角度重采样后的信号，并给出每转采样点数。",
    },
    "order_analysis.order_spectrum": {
        "brief": "阶次谱：角域重采样后做 FFT，横轴为阶次。",
        "expect": "谱峰落在稳定的阶次（1x、2x…）上，而不是随转速漂移的频率。",
    },
    "interp.linear_interp": {
        "brief": "线性插值，向量化实现，对标 numpy.interp。",
        "expect": "对当前信号做线性插值重采样，得到更密的折线。",
    },
    "interp.natural_cubic_spline": {
        "brief": "自然三次样条插值，Thomas 算法解三对角方程。",
        "expect": "对当前信号做平滑样条插值，曲线比线性插值更光滑。",
    },

    "peak_detect.find_peaks": {
        "brief": "局部极大值峰值检测，支持 height（幅度）与 distance（间距）过滤。",
        "expect": "在信号上标记出满足条件的峰值位置。",
    },

    "features.extract_features": {
        "brief": "提取 26 维特征：时域 12 + 频域 9 + 包络谱 4 + 样本熵 1。",
        "expect": "输出一张 26 维特征表，可保存后用于正常/泄漏或故障类型分类。",
    },

    "pipeline.read_meta": {
        "brief": "读取 CSV 前 3 行元信息（采样率、时间、通道、列名）。",
        "expect": "返回采样率、起始时间、通道标定与列名。",
    },
    "pipeline.load_signal": {
        "brief": "读取 CSV 的第 2 列信号，跳过前 3 行元信息。",
        "expect": "返回去除元信息后的信号波形。",
    },
    "pipeline.decimate": {
        "brief": "按整数倍做 FIR 抗混叠抽取降采样，降低数据量。",
        "expect": "返回降采样后的信号与新的采样率。",
    },
    "pipeline.report_peaks": {
        "brief": "对当前信号的 Welch PSD 找主峰并按 prominence 排序打印。",
        "expect": "输出主要谱峰的频率与相对 dB 值。",
    },
    "pipeline.band_power_summary": {
        "brief": "按 0–1k / 1k–10k / 10k–100k / 100k–500k Hz 汇总能量占比。",
        "expect": "输出各频带的能量占比，用于判断能量是否向高频转移。",
    },
    "pipeline.analyze": {
        "brief": "一键完整流水线：读取 → 去趋势 → Welch PSD → 包络谱 → 倒谱 → Kurtogram → 出图。",
        "expect": "输出统计信息、谱峰与频带能量，并生成 3×2 子图；包络谱默认只显示 0–2 kHz，大频率范围用 kHz。",
    },
}


# 真实采集数据下的预期说明（补充到 BRIEFS，合成信号仍用 expect）
REAL_EXPECT = {
    "fft.hann": "对真实信号前 n 点施加汉宁窗，两端衰减到 0；加窗可抑制频谱泄漏。",
    "fft.hamming": "对真实信号前 n 点施加汉明窗，两端保留约 0.08 倍幅值。",
    "fft.blackman": "对真实信号前 n 点施加布莱克曼窗，两端衰减更陡，适合强动态范围分析。",
    "fft.power_spectrum": "真实数据的单段加窗谱会呈现多峰和宽带噪声底；毛刺多属正常，平滑估计建议用 Welch PSD。",

    "basic_dsp.stft": "真实数据的时频图会显示随时间变化的频率结构；分辨率由帧长和重叠决定。",
    "basic_dsp.autocorr": "真实数据的自相关受噪声影响；周期成分在对应滞后处出峰，噪声集中在零滞后。",
    "basic_dsp.cross_corr": "真实数据的互相关峰值对应两路信号的时延；噪声和非平稳会削弱峰。",
    "basic_dsp.welch_psd": "真实数据的 Welch 谱显示实际频率成分和噪声底；分段平均比单段谱更平稳。",
    "basic_dsp.lfilter": "真实数据经 IIR 滤波后通带内保留、带外衰减；注意滤波器稳定性。",
    "basic_dsp.fir_filter": "真实数据经 FIR 卷积后保留线性相位；阶数越高过渡带越陡、延迟越大。",

    "denoise.detrend_demean": "真实数据去趋势后去掉直流和缓慢漂移；若漂移本身是感兴趣成分需谨慎。",
    "denoise.hampel_filter": "真实数据的孤立脉冲会被局部中位数替换；连续冲击可能被保留。",
    "denoise.bandpass": "真实数据带通后只保留通带成分；上下限选择直接影响结果。",
    "denoise.denoise_svd": "真实数据经 SVD 去噪后主成分保留、随机噪声削弱；保留成分数影响平滑度。",
    "denoise.wavelet_denoise": "真实数据经小波阈值去噪后噪声被削弱；软阈值更平滑，硬阈值保冲击。",
    "denoise.ssa": "真实数据的 SSA 成分对应趋势、周期和噪声；成分数越多细节越多，也可能带入噪声。",

    "spectral_enhance.hilbert_envelope": "真实数据的包络会显示冲击/调制位置；噪声会抬高包络底。",
    "spectral_enhance.bandpass": "真实数据带通后用于包络/选带；通带选择直接影响解调效果。",
    "spectral_enhance.envelope_spectrum": "真实数据的包络谱在冲击重复频率/调制频率处出峰；噪声底和边带需结合实际判读。",
    "spectral_enhance.envelope_spectrum_entropy": "真实数据的包络谱熵越低表示调制能量越集中；需和底噪或同工况基线对比。",
    "spectral_enhance.real_cepstrum": "真实数据的倒谱把周期边带压缩成倒频域峰；噪声和非平稳会使峰变弱。",
    "spectral_enhance.select_band_by_envelope_kurtosis": "真实数据会选出一个共振带；峭度最高不一定等于故障，需结合包络谱确认。",
    "spectral_enhance.fast_kurtogram": "真实数据的候选带峭度差异可能不明显；最佳带需结合包络谱和工况判断。",

    "decompose.emd_decompose": "真实数据的 EMD 可能产生更多 IMF 和模态混叠；峭度最大 IMF 不一定唯一。",
    "decompose.vmd_component": "真实数据的 VMD 结果依赖 K/alpha；模态数过多会过分解，过少会漏成分。",
    "decompose.cwt_scalogram": "真实数据的 CWT 时频图显示随时间变化的能量；尺度和噪声影响分辨率。",
    "decompose.ewt": "真实数据的 EWT 频带由谱峰决定；噪声多时频带划分会更碎。",
    "decompose.sst": "真实数据的 SST 脊线更集中；噪声和非平稳会影响瞬时频率估计。",
    "decompose.wavelet_packet_energy": "真实数据的 WPT 能量熵可区分泄漏和底噪，但阈值需按站点/工况校准。",
    "decompose.lmd_decompose": "真实数据较长时 LMD 计算较慢，建议先降采样或限制分析点数。",
    "decompose.lmd_features": "真实数据的 LMD 残差占比在部分工况下降明显，建议作为组合特征而非唯一判据。",
    "decompose.hht_features": "真实数据的 HHT 边际谱峰值和谱熵较稳定，但对噪声与 IMF 数量敏感。",

    "order_analysis.angular_resample": "真实数据角域重采样需已知转速；转速误差会导致阶次漂移。",
    "order_analysis.order_spectrum": "真实数据的阶次谱峰应落在稳定阶次；转速估计误差会影响阶次定位。",

    "interp.linear_interp": "真实数据线性插值只改变采样密度，不增加新信息；适合平滑信号。",
    "interp.natural_cubic_spline": "真实数据三次样条更平滑，但噪声大时可能产生过冲。",

    "peak_detect.find_peaks": "真实数据峰值多且含噪声；建议设置 height/distance 抑制伪峰。",
    "features.extract_features": "真实数据的 26 维特征反映当前工况；分类前需更多标注样本并做标准化。",

    "pipeline.read_meta": "读取真实 CSV 的采样率、时间和通道信息；不同设备格式可能不同。",
    "pipeline.load_signal": "读取真实 CSV 的信号列；长文件建议限制行数或抽取。",
    "pipeline.decimate": "真实数据抽取后降低计算量；注意抗混叠和新的采样率。",
    "pipeline.report_peaks": "真实数据的谱峰报告列出主峰；prominence/distance 影响检出数量。",
    "pipeline.band_power_summary": "真实数据的频带能量占比反映能量分布；不同工况可直接对比。",
    "pipeline.analyze": "真实数据输出去趋势后的 Welch/包络/倒谱/Kurtogram 结果；包络谱默认 0–2 kHz。",
}

for _aid, _text in REAL_EXPECT.items():
    BRIEFS.setdefault(_aid, {}).setdefault("expect_real", _text)


def get_brief(aid):
    return BRIEFS.get(aid, {})
