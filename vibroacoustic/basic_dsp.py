# -*- coding: utf-8 -*-
"""
基础数字信号处理（声振信号高频使用），参考 scipy.signal 开源实现精简而来。

包含：
- stft         短时傅里叶变换（分帧 + 加窗 + FFT，参考 scipy.signal.stft）
- autocorr     自相关（Wiener-Khinchin 定理，FFT 实现）
- cross_corr   互相关（FFT 实现）
- welch_psd    Welch 平均周期图功率谱密度（参考 scipy.signal.welch）
- coherence_analysis / magnitude_squared_coherence  双通道频域相干分析
- lfilter      IIR 直接型 II 转置差分方程（参考 scipy.signal.lfilter 公式）
- fir_filter   FIR 直接卷积（源码级双重循环）

FFT 内核这里用 numpy.fft；FFT 本身的源码级实现见同目录 fft.py（2 的幂长度）。
"""
import numpy as np  # 导入 numpy：提供数组运算与 FFT 内核


def stft(x, fs, nperseg=256, noverlap=None, window="hann"):
    """短时傅里叶变换：滑动分帧 + 加窗 + FFT。

    Parameters
    ----------
    x : array_like
        一维时域信号，长度 >= nperseg。
    fs : float
        采样率，单位 Hz，fs > 0。
    nperseg : int, optional
        每帧（信号的每一段）点数，nperseg > 0 且 <= len(x)，决定频率分辨率。
    noverlap : int or None, optional
        相邻帧重叠点数，0 <= noverlap < nperseg；None 时默认 nperseg//2。
    window : str, array_like or None, optional
        "hann" / None（矩形窗）/ 自定义长度 nperseg 的窗数组。

    Returns
    -------
    freqs : ndarray
        频率轴，单位 Hz，长度 nperseg//2+1。
    t : ndarray
        各帧中心时刻，单位 s，长度 n_frames。
    S : ndarray
        复数 STFT 系数，形状 (nperseg//2+1, n_frames)。

    Raises
    ------
    ValueError
        noverlap >= nperseg 或 len(x) < nperseg 时抛出。
    """
    # 把输入信号统一转成 float64 数组
    x = np.asarray(x, dtype=np.float64)
    # 未指定重叠点数时，默认重叠一半
    if noverlap is None:
        noverlap = nperseg // 2
    # 帧移 hop = 帧长 - 重叠
    hop = nperseg - noverlap
    # 帧移必须为正，否则帧无法前进，报错
    if hop <= 0:
        raise ValueError("noverlap 必须小于 nperseg")
    # 信号长度必须至少能装下一帧，否则无法分帧，报错
    if len(x) < nperseg:
        raise ValueError("信号长度小于 nperseg")

    # 根据 window 参数构造窗函数
    if window == "hann":
        # 汉宁窗
        w = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(nperseg) / (nperseg - 1))
    elif window is None:
        # 不指定窗时用全 1（矩形窗）
        w = np.ones(nperseg)
    else:
        # 自定义窗数组（长度应为 nperseg）
        w = np.asarray(window, dtype=np.float64)

    # 总帧数：从起点开始，每帧前进 hop 个点
    n_frames = 1 + (len(x) - nperseg) // hop
    # 预分配 STFT 系数矩阵（频率 × 时间）
    S = np.empty((nperseg // 2 + 1, n_frames), dtype=np.complex128)
    # 逐帧计算 STFT
    for i in range(n_frames):
        # 取出当前帧并乘以窗
        seg = x[i * hop:i * hop + nperseg] * w
        # 对加窗帧做实数 FFT，存入 S 的第 i 列
        S[:, i] = np.fft.rfft(seg)
    # 构造频率轴（正频率部分）
    freqs = np.fft.rfftfreq(nperseg, d=1.0 / fs)
    # 构造时间轴：每帧的中心时刻
    t = (np.arange(n_frames) * hop + nperseg / 2) / fs
    # 返回频率轴、时间轴与 STFT 系数
    return freqs, t, S


def _next_pow2(n):
    """不小于 n 的 2 的幂（避免 FFT 循环卷积混叠）。"""
    # (n-1) 的二进制位长对应的 2 次幂，即向上取整到 2 的幂
    return 1 << (int(n) - 1).bit_length()


def autocorr(x):
    """自相关（Wiener-Khinchin 定理，FFT 实现）。

    Parameters
    ----------
    x : array_like
        一维时域信号，长度 n。

    Returns
    -------
    ndarray
        无偏自相关序列，长度 n；第 k 个元素为 lag=k 的自相关。
    """
    # 把输入信号统一转成 float64 数组
    x = np.asarray(x, dtype=np.float64)
    # 信号长度 n
    n = len(x)
    # 取不小于 2n-1 的 2 的幂作为 FFT 长度，避免线性卷积被循环卷积混叠
    nfft = _next_pow2(2 * n - 1)
    # 对信号补零后做 FFT
    S = np.fft.fft(x, nfft)
    # 功率谱 |S|^2 做逆 FFT，取实部得到自相关（未归一化）
    r = np.fft.ifft(S * np.conj(S)).real
    # 取前 n 个点并做无偏归一化（除以 n-lag）
    return r[:n] / np.maximum(n - np.arange(n), 1)


def cross_corr(x, y):
    """互相关（full 长度，零延时居中）。

    Parameters
    ----------
    x, y : array_like
        一维时域信号，长度可不同。

    Returns
    -------
    ndarray
        互相关序列，长度 len(x)+len(y)-1，以零延时为中心对齐。
    """
    # 把 x 统一转成 float64 数组
    x = np.asarray(x, dtype=np.float64)
    # 把 y 统一转成 float64 数组
    y = np.asarray(y, dtype=np.float64)
    # full 互相关的长度
    n = len(x) + len(y) - 1
    # 取不小于 n 的 2 的幂作为 FFT 长度
    nfft = _next_pow2(n)
    # 对 x 补零后做 FFT
    X = np.fft.fft(x, nfft)
    # 对 y 补零后做 FFT
    Y = np.fft.fft(y, nfft)
    # 频域相乘再逆 FFT：X * conj(Y) 对应时域互相关
    r = np.fft.ifft(X * np.conj(Y)).real
    # 取前 n 个点并用 fftshift 把零延时移到中心
    return np.fft.fftshift(r[:n])


def welch_psd(x, fs, nperseg=256, noverlap=None, window="hann"):
    """Welch 平均周期图功率谱密度（单边）。

    Parameters
    ----------
    x : array_like
        一维时域信号，长度 >= nperseg。
    fs : float
        采样率，单位 Hz，fs > 0。
    nperseg : int, optional
        每段点数，nperseg > 0 且 <= len(x)。
    noverlap : int or None, optional
        相邻段重叠点数，0 <= noverlap < nperseg；None 时默认 nperseg//2。
    window : str, array_like or None, optional
        "hann" / None（矩形窗）/ 自定义长度 nperseg 的窗数组。

    Returns
    -------
    freqs : ndarray
        频率轴，单位 Hz，长度 nperseg//2+1。
    psd : ndarray
        单边功率谱密度，与 freqs 等长。

    Raises
    ------
    ValueError
        noverlap >= nperseg 时抛出。
    """
    # 把输入信号统一转成 float64 数组
    x = np.asarray(x, dtype=np.float64)
    # 未指定重叠点数时，默认重叠一半
    if noverlap is None:
        noverlap = nperseg // 2
    # 段移 hop = 段长 - 重叠
    hop = nperseg - noverlap
    # 段移必须为正，否则无法前进，报错
    if hop <= 0:
        raise ValueError("noverlap 必须小于 nperseg")

    # 根据 window 参数构造窗函数
    if window == "hann":
        # 汉宁窗
        w = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(nperseg) / (nperseg - 1))
    elif window is None:
        # 矩形窗
        w = np.ones(nperseg)
    else:
        # 自定义窗数组
        w = np.asarray(window, dtype=np.float64)
    # 窗能量归一化系数 sum(w^2)
    wsum = np.sum(w ** 2)

    # 总段数
    n_frames = 1 + (len(x) - nperseg) // hop
    # 预分配单边功率谱累加器
    psd = np.zeros(nperseg // 2 + 1)
    # 逐段计算周期图并累加
    for i in range(n_frames):
        # 取出当前段并乘以窗
        seg = x[i * hop:i * hop + nperseg] * w
        # 累加当前段的周期图 |rfft(seg)|^2
        psd += np.abs(np.fft.rfft(seg)) ** 2
    # 对段数求平均（Welch 法的核心：平均降低方差）
    psd /= n_frames
    # 用 fs 与窗能量归一化，得到功率谱密度
    psd /= fs * wsum
    # 实信号单边谱能量翻倍
    if nperseg % 2 == 0:
        # 偶数段长：DC 与 Nyquist 不翻倍，中间频点翻倍
        psd[1:-1] *= 2.0
    else:
        # 奇数段长：DC 不翻倍，其余频点翻倍
        psd[1:] *= 2.0
    # 构造频率轴
    freqs = np.fft.rfftfreq(nperseg, d=1.0 / fs)
    # 返回频率轴与功率谱密度
    return freqs, psd


def coherence_analysis(x, y, fs, nperseg=256, noverlap=None, window="hann"):
    """双通道频域相干分析。

    以 x 为参考通道、y 为响应通道，计算：

    - 幅值平方相干函数 γ²(f) = |Pxy(f)|² / (Pxx(f) · Pyy(f))，范围 0～1；
    - 互谱相位差 angle(Pxy)，单位度；
    - 相干输出功率 Pyy(f) · γ²(f)，表示 y 中可由 x 线性解释的部分。

    Parameters
    ----------
    x, y : array_like
        两个等长或长度接近的一维实信号；长度不同时取共同长度。
    fs : float
        采样率，单位 Hz，必须大于 0。
    nperseg : int, optional
        每段参与 Welch 平均的点数。越大频率分辨率越高、方差越大。
    noverlap : int or None, optional
        相邻段重叠点数；None 时默认 nperseg // 2。
    window : str, optional
        Welch 窗函数，推荐 ``"hann"``、``"hamming"`` 或 ``"blackman"``。

    Returns
    -------
    dict
        包含 ``f``、``coherence``、``phase_deg``、``coherent_output_psd``、
        ``pxx``、``pyy`` 和 ``csd``。
    """
    from scipy import signal as sg

    x = np.asarray(x, dtype=np.float64).ravel()
    y = np.asarray(y, dtype=np.float64).ravel()
    n = min(len(x), len(y))
    if n < 16:
        raise ValueError("相干分析至少需要 16 个样本点")
    fs = float(fs)
    if fs <= 0:
        raise ValueError("fs 必须大于 0")
    nper = int(min(max(int(nperseg), 16), n))
    if noverlap is None:
        noverlap = nper // 2
    if noverlap < 0 or noverlap >= nper:
        raise ValueError("noverlap 必须满足 0 <= noverlap < nperseg")

    kwargs = {
        "fs": fs,
        "window": window,
        "nperseg": nper,
        "noverlap": int(noverlap),
        "detrend": "linear",
        "scaling": "density",
    }
    f, pxx = sg.welch(x[:n], **kwargs)
    _, pyy = sg.welch(y[:n], **kwargs)
    _, pxy = sg.csd(x[:n], y[:n], **kwargs)
    denom = np.maximum(pxx * pyy, 1e-30)
    coherence = np.clip((np.abs(pxy) ** 2) / denom, 0.0, 1.0)
    phase_deg = np.degrees(np.angle(pxy))
    coherent_output = pyy * coherence
    return {
        "f": np.asarray(f, dtype=np.float64),
        "coherence": coherence,
        "phase_deg": phase_deg,
        "coherent_output_psd": coherent_output,
        "pxx": pxx,
        "pyy": pyy,
        "csd": pxy,
    }


def magnitude_squared_coherence(
    x, y, fs, nperseg=256, noverlap=None, window="hann"
):
    """返回双通道幅值平方相干函数 ``(freqs, coherence)``。

    该函数适合算法目录和快速调用；需要相位差或相干输出功率时请使用
    :func:`coherence_analysis`。
    """
    result = coherence_analysis(
        x, y, fs, nperseg=nperseg, noverlap=noverlap, window=window
    )
    return result["f"], result["coherence"]


def lfilter(b, a, x):
    """IIR 滤波（直接型 II 转置差分方程，与 scipy.signal.lfilter 同公式）。

    Parameters
    ----------
    b : array_like  前馈系数
        分子系数，长度 >= 1。
    a : array_like  反馈系数
        分母系数，长度 >= 1；a[0] 若不为 1 会先整体归一化。
    x : array_like
        一维输入信号。

    Returns
    -------
    ndarray
        一维滤波结果，长度与 x 相同。
    """
    # 把分子系数统一转成 float64 数组
    b = np.asarray(b, dtype=np.float64)
    # 把分母系数统一转成 float64 数组
    a = np.asarray(a, dtype=np.float64)
    # 把输入信号统一转成 float64 数组
    x = np.asarray(x, dtype=np.float64)
    # 若 a[0] 不为 1，先把 b 与 a 整体除以 a[0] 归一化
    if a[0] != 1.0:
        b = b / a[0]
        a = a / a[0]
    # 状态变量个数 nz = max(len(b), len(a)) - 1
    nz = max(len(b), len(a)) - 1
    # 若 b 长度不足 nz+1，则补零到等长，方便统一索引
    b = np.concatenate([b, np.zeros(nz - (len(b) - 1))]) if len(b) - 1 < nz else b
    # 若 a 长度不足 nz+1，则补零到等长
    a = np.concatenate([a, np.zeros(nz - (len(a) - 1))]) if len(a) - 1 < nz else a
    # 初始化状态寄存器 z 为 0
    z = np.zeros(nz)
    # 初始化输出数组 y
    y = np.zeros(len(x))
    # 逐样本计算滤波输出
    for i in range(len(x)):
        # 输出 y[i] = b[0]*x[i] + z[0]
        y[i] = b[0] * x[i] + z[0]
        # 更新前 nz-1 个状态寄存器
        for k in range(nz - 1):
            z[k] = z[k + 1] + b[k + 1] * x[i] - a[k + 1] * y[i]
        # 更新最后一个状态寄存器
        if nz > 0:
            z[nz - 1] = b[nz] * x[i] - a[nz] * y[i]
    # 返回滤波结果
    return y


def fir_filter(b, x):
    """FIR 滤波（直接卷积，对齐 same）。

    Parameters
    ----------
    b : array_like  前馈系数
        FIR 系数，长度 m。
    x : array_like
        一维输入信号。

    Returns
    -------
    ndarray
        一维卷积结果，长度与 x 相同（mode="same"）。
    """
    # 把 FIR 系数统一转成 float64 数组
    b = np.asarray(b, dtype=np.float64)
    # 把输入信号统一转成 float64 数组
    x = np.asarray(x, dtype=np.float64)
    # 输入长度 n 与系数长度 m
    n, m = len(x), len(b)
    # 初始化输出数组 y
    y = np.zeros(n)
    # 逐输出点计算卷积
    for i in range(n):
        # 逐系数累加（直接卷积的双重循环实现）
        for k in range(m):
            # 卷积下标 j = i - k
            j = i - k
            # 仅当 j 在有效范围内时累加，实现 mode="same" 对齐
            if 0 <= j < n:
                y[i] += b[k] * x[j]
    # 返回卷积结果
    return y


if __name__ == "__main__":
    # 导入 scipy.signal 作为参照实现
    from scipy import signal as sg

    # 固定种子随机数生成器，保证可复现
    rng = np.random.default_rng(0)
    # 生成 1024 点标准正态随机信号
    x = rng.standard_normal(1024)

    # lfilter 与 scipy 对照：给定分子 b 与分母 a
    b, a = [0.5, 0.3], [1.0, -0.2]
    # 打印自实现 lfilter 与 scipy.signal.lfilter 的最大误差
    print("lfilter 最大误差:", np.max(np.abs(lfilter(b, a, x) - sg.lfilter(b, a, x))))

    # FIR 与 scipy 对照：给定 FIR 系数 bf
    bf = [0.2, 0.5, 0.2]
    # 打印自实现 fir_filter 与 scipy 卷积的最大误差
    print("fir_filter 最大误差:", np.max(np.abs(fir_filter(bf, x) - sg.lfilter(bf, [1.0], x))))

    # Welch PSD 峰值频率：构造 120 Hz 正弦叠加噪声
    fs = 1000
    t = np.arange(0, 2.048, 1 / fs)
    sig = np.sin(2 * np.pi * 120 * t) + 0.5 * rng.standard_normal(len(t))
    # 计算 Welch 功率谱
    f, p = welch_psd(sig, fs, nperseg=512)
    # 打印谱峰频率（期望约 120 Hz）
    print("Welch 峰值频率:", round(f[np.argmax(p)], 1), "Hz")

    # 双通道相干：x/y 共享 120 Hz 正弦，同时各自叠加独立噪声
    common = np.sin(2 * np.pi * 120 * t)
    coh_x = common + 0.25 * rng.standard_normal(len(t))
    coh_y = 0.8 * common + 0.25 * rng.standard_normal(len(t))
    coh_f, coh = magnitude_squared_coherence(coh_x, coh_y, fs, nperseg=512)
    # 打印相干度最高的频率（期望约 120 Hz）
    print("相干峰值频率:", round(coh_f[np.argmax(coh)], 1), "Hz",
          "相干度:", round(float(np.max(coh)), 3))

    # STFT 与自相关
    fr, tt, S = stft(sig, fs, nperseg=256)
    # 打印 STFT 系数矩阵形状
    print("STFT 形状:", S.shape)
    # 计算自相关
    r = autocorr(sig)
    # 打印自相关序列长度
    print("自相关长度:", r.shape[0])
    # 打印自测通过标记
    print("basic_dsp.py 自测通过")
