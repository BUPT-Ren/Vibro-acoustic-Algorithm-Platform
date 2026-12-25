# -*- coding: utf-8 -*-
"""
经典谱增强与解调算法（精简自包含实现，依赖 numpy / scipy）。

包含：
- hilbert_envelope              Hilbert 包络
- envelope_spectrum             包络谱（可先带通）
- envelope_spectrum_entropy     包络谱熵与峰值集中度
- real_cepstrum                 实倒谱
- select_band_by_envelope_kurtosis  包络峭度选带（轻量 Protrugram）
- fast_kurtogram                简化 Fast Kurtogram（八度带扫描）

针对“FFT 后弱故障特征难观察”的问题：冲击类故障往往在包络谱、倒谱、
谱峭度选带后的共振带中更明显。
"""
import numpy as np  # 导入 numpy：用于数组运算与 FFT
from scipy import signal as sg  # 导入 scipy.signal：提供 hilbert、butter、filtfilt 等
from scipy.stats import kurtosis  # 导入 kurtosis：用于计算包络的峭度（冲击性度量）


def hilbert_envelope(x):
    """Hilbert 包络（解析信号模值）。

    Parameters
    ----------
    x : array_like
        一维时域信号。

    Returns
    -------
    ndarray
        一维包络，长度与 x 相同，取值 >= 0。
    """
    # 先转 float64，再对解析信号取绝对值，得到信号的瞬时幅值包络
    return np.abs(sg.hilbert(np.asarray(x, dtype=np.float64)))


def bandpass(x, fs, low, high, order=4):
    """Butterworth 带通滤波（零相位，供包络谱/选带内部使用）。

    Parameters
    ----------
    x : array_like
        一维时域信号。
    fs : float
        采样率，单位 Hz，fs > 0。
    low : float
        通带下限频率，单位 Hz，0 < low < high。
    high : float
        通带上限频率，单位 Hz，low < high < fs/2（会被夹到 Nyquist 内）。
    order : int, optional
        Butterworth 阶数，order >= 1。

    Returns
    -------
    ndarray
        一维带通滤波结果，长度与 x 相同。
    """
    # 奈奎斯特频率 = 采样率的一半
    nyq = 0.5 * fs
    # 下限频率不能低于 1e-6，避免归一化时出现 0
    low = max(low, 1e-6)
    # 上限频率留 1e-6 余量，避免滤波器在奈奎斯特处不稳定
    high = min(high, nyq - 1e-6)
    # 设计 Butterworth 带通滤波器
    b, a = sg.butter(order, [low / nyq, high / nyq], btype="band")
    # 零相位滤波（前向+反向），避免相位失真
    return sg.filtfilt(b, a, x)


def envelope_spectrum(x, fs, low=None, high=None):
    """包络谱（可选先带通，再 Hilbert 包络 + FFT）。

    Parameters
    ----------
    x : array_like
        一维时域信号。
    fs : float
        采样率，单位 Hz，fs > 0。
    low, high : float or None, optional
        解调前的带通范围，单位 Hz，0 < low < high < fs/2；
        两个参数需同时给定才生效。
        None    由用户传入参数
    Returns
    -------
    freqs : ndarray
        频率轴，单位 Hz，长度 len(x)//2+1。
    spec : ndarray
        包络谱幅值，与 freqs 等长。
    """
    # 同时给定上下限时，先对信号做带通（共振解调的第一步）
    if low is not None and high is not None:
        x = bandpass(x, fs, low, high)
    # 计算带通后信号的 Hilbert 包络
    env = hilbert_envelope(x)
    # 包络去均值，去掉包络中的直流分量，避免频谱 DC 处出现大值
    env = env - np.mean(env)
    # 对去均值后的包络做实数 FFT 并取幅值，得到包络谱
    spec = np.abs(np.fft.rfft(env))
    # 构造包络谱的频率轴
    freqs = np.fft.rfftfreq(len(env), d=1.0 / fs)
    # 返回频率轴与包络谱
    return freqs, spec


def envelope_spectrum_entropy(
    x, fs, low=None, high=None, max_freq=2000.0
):
    """包络谱熵与峰值比，用于量化解调后调制成分的集中程度。

    对 ``envelope_spectrum`` 的结果在 (0, max_freq] 内归一化为概率分布，
    计算归一化 Shannon 熵。冲击/泄漏调制越集中，谱熵越低、峰值比越高。

    Parameters
    ----------
    x : array_like
        一维时域信号。
    fs : float
        采样率，单位 Hz，必须大于 0。
    low, high : float or None, optional
        可选的解调前带通范围。
    max_freq : float, optional
        统计包络谱熵的最高频率，默认 2000 Hz。

    Returns
    -------
    dict
        包含 ``envelope_entropy``、``peak_ratio``、``peak_freq_hz``、
        ``n_bins`` 和 ``max_freq_hz``。
    """
    fs = float(fs)
    if fs <= 0:
        raise ValueError("fs 必须大于 0")
    max_freq = float(max_freq)
    if max_freq <= 0:
        raise ValueError("max_freq 必须大于 0")
    freqs, spec = envelope_spectrum(x, fs, low=low, high=high)
    upper = min(max_freq, 0.5 * fs)
    mask = (freqs > 0) & (freqs <= upper) & np.isfinite(spec)
    if not np.any(mask):
        raise ValueError("包络谱在指定频段内没有有效频点")
    values = np.maximum(np.asarray(spec[mask], dtype=np.float64), 0.0)
    total = float(np.sum(values))
    if total <= 0:
        raise ValueError("包络谱幅值全为零，无法计算谱熵")
    p = values / total
    n_bins = int(len(p))
    if n_bins <= 1:
        entropy = 0.0
    else:
        positive = p[p > 0]
        entropy = float(-np.sum(positive * np.log(positive)) / np.log(n_bins))
    mean_value = float(np.mean(values))
    return {
        "envelope_entropy": entropy,
        "peak_ratio": float(np.max(values) / max(mean_value, 1e-30)),
        "peak_freq_hz": float(freqs[mask][int(np.argmax(values))]),
        "n_bins": n_bins,
        "max_freq_hz": float(upper),
    }


def real_cepstrum(x):
    """实倒谱（对数幅值谱的逆 FFT）。

    Parameters
    ----------
    x : array_like
        一维时域信号。

    Returns
    -------
    ndarray
        一维实倒谱，长度与 x 相同；第 0 个元素为 quefrency=0（通常幅值较大）。
    """
    # 对输入信号做实数 FFT，得到正频率复谱
    X = np.fft.rfft(np.asarray(x, dtype=np.float64))
    # 对幅值谱取对数（加 1e-12 防 log(0)），再做逆实数 FFT，得到实倒谱
    return np.fft.irfft(np.log(np.abs(X) + 1e-12))


def select_band_by_envelope_kurtosis(x, fs, low, high, n_bands=8, bandwidth=None):
    """包络峭度选带（轻量 Protrugram）。
        选出冲击最明显的频带
    Parameters
    ----------
    x : array_like
        一维时域信号。
    fs : float
        采样率，单位 Hz，fs > 0。
    low : float
        扫描下限频率，单位 Hz，0 < low < high。
    high : float
        扫描上限频率，单位 Hz，low < high < fs/2。
    n_bands : int, optional
        候选中心频带个数，n_bands >= 1。
    bandwidth : float or None, optional
        每个候选带的带宽，单位 Hz；None 时默认 (high-low)/4。

    Returns
    -------
    ndarray or None
        包络峭度最大的带通信号（一维）；若无合法频带则返回 None。
    """
    # 把输入信号统一转成 float64 数组
    x = np.asarray(x, dtype=np.float64)
    # 未指定带宽时，默认取扫描范围的 1/4
    if bandwidth is None:
        bandwidth = 0.25 * (high - low)
    # 奈奎斯特频率
    nyq = 0.5 * fs
    # 扫描下限不能低于 1e-6
    low = max(low, 1e-6)
    # 扫描上限留 1e-6 余量
    high = min(high, nyq - 1e-6)
    # 在 [low, high] 内均匀取 n_bands 个候选中心频率
    centers = np.linspace(low, high, n_bands)
    # 初始化最佳带通信号与最佳峭度（负无穷，保证第一个候选总能更新）
    best_x, best_k = None, -np.inf
    # 遍历每个候选中心频率
    for c in centers:
        # 该候选带的下边界（不低于扫描下限）
        lo = max(low, c - bandwidth / 2)
        # 该候选带的上边界（不高于扫描上限与奈奎斯特余量）
        hi = min(high, c + bandwidth / 2, nyq - 1e-6)
        # 频带非法（上界 <= 下界）则跳过
        if hi <= lo:
            continue
        # 对信号做该频带的带通滤波
        b = bandpass(x, fs, lo, hi)
        # 求带通信号的 Hilbert 包络
        env = hilbert_envelope(b)
        # 计算包络峭度 k（冲击性度量）
        k = kurtosis(env)
        # 若峭度更高则更新最佳结果
        if k > best_k:
            best_x, best_k = b, k
    # 返回峭度最大的带通信号
    return best_x


def fast_kurtogram(x, fs, n_levels=4, low=None, high=None):
    """简化 Fast Kurtogram（八度带谱峭度选带）。
        多层对数切分
    Parameters
    ----------
    x : array_like
        一维时域信号。
    fs : float
        采样率，单位 Hz，fs > 0。
    n_levels : int, optional
        分解层数，n_levels >= 1；第 level 层有 2^level 个频带。
    low, high : float or None, optional
        扫描范围，单位 Hz；None 时默认 [max(0.02*fs, 1), fs/2-1]。

    Returns
    -------
    dict
        最佳频带信息：center / bandwidth / low / high / kurtosis，
        以及所有候选带的明细 bands（列表）。
        注意：这是简化 octave-band 版，非 Antoni 精确实现。
    """
    # 把输入信号统一转成 float64 数组
    x = np.asarray(x, dtype=np.float64)
    # 奈奎斯特频率
    nyq = 0.5 * fs
    # 扫描下限：未指定时取 max(0.02*fs, 1)
    lo0 = low if low is not None else max(fs * 0.02, 1.0)
    # 扫描上限：未指定时取 fs/2 - 1
    hi0 = high if high is not None else nyq - 1.0
    # 存放所有候选带的结果
    bands = []
    # 逐层扫描：第 level 层有 2^level 个频带
    for level in range(n_levels):
        # 当前层频带个数
        n_bands = 2 ** level
        # 用几何级数把 [lo0, hi0] 分成 n_bands 段（频带边界）
        edges = np.geomspace(lo0, hi0, n_bands + 1)
        # 遍历当前层的每个频带
        for i in range(n_bands):
            # 取该频带的下、上边界
            lo, hi = edges[i], edges[i + 1]
            # 对该频带做带通滤波
            b = bandpass(x, fs, lo, hi)
            # 求带通信号的 Hilbert 包络
            env = hilbert_envelope(b)
            # 计算包络峭度
            k = kurtosis(env)
            # 记录该频带的中心、带宽、上下界与峭度
            bands.append({"low": float(lo), "high": float(hi),
                          "center": float((lo + hi) / 2),
                          "bandwidth": float(hi - lo), "kurtosis": float(k)})
    # 在所有候选带中选峭度最大的一个
    best = max(bands, key=lambda b: b["kurtosis"])
    # 返回最佳频带信息及全部候选带明细
    return {"center": best["center"], "bandwidth": best["bandwidth"],
            "low": best["low"], "high": best["high"],
            "kurtosis": best["kurtosis"], "bands": bands}


if __name__ == "__main__":
    # 自测：合成带共振的冲击信号
    # 设定采样率为 10000 Hz
    fs = 10000
    # 生成 0~0.5 秒、步长 1/fs 的时间轴
    t = np.arange(0, 0.5, 1.0 / fs)
    # 初始化为全零的冲击序列
    impulses = np.zeros_like(t)
    # 每 500 点放一个单位冲击
    impulses[::500] = 1.0
    # 用二阶递归滤波把单位冲击变成有共振衰减的冲击响应
    carrier = sg.lfilter([1], [1, -0.95, 0.8], impulses)
    # 叠加 0.3 倍标准差的高斯噪声
    noise = 0.3 * np.random.default_rng(1).standard_normal(len(t))
    # 合成最终信号：共振冲击 + 噪声
    x = carrier + noise
    # 计算 500~4000 Hz 带内的包络谱，返回频率轴与包络谱
    f, spec = envelope_spectrum(x, fs, low=500, high=4000)
    # 打印包络谱幅值最大处的频率
    print("包络谱峰值频率:", f[np.argmax(spec)], "Hz")
    # 包络谱熵与峰值比
    ese = envelope_spectrum_entropy(x, fs, low=500, high=4000, max_freq=500)
    print("包络谱熵:", round(ese["envelope_entropy"], 4),
          "峰值比:", round(ese["peak_ratio"], 3))
    # 计算实倒谱
    ce = real_cepstrum(x)
    # 打印倒谱长度
    print("倒谱长度:", ce.shape[0])
    # 计算 3 层快速峭度图
    kg = fast_kurtogram(x, fs, n_levels=3)
    # 打印最佳共振带范围与峭度
    print("最佳共振带:", kg["low"], "-", kg["high"], "Hz, 峭度:", round(kg["kurtosis"], 2))
    # 打印自测通过标记
    print("spectral_enhance.py 自测通过")
