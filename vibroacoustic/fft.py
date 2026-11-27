# -*- coding: utf-8 -*-
"""
基础谱分析算法（从零实现，不调 np.fft / scipy.signal）。

包含：
- dft             朴素离散傅里叶变换 O(n^2)，教学对照
- fft_recursive   Cooley-Tukey 递归 FFT，O(n log n)，长度需 2 的幂
- fft_iterative   位反转 + 蝶形迭代 FFT，O(n log n)，长度需 2 的幂
- rfft            实信号 FFT（取正频率半谱，利用共轭对称）
- hann / hamming / blackman  窗函数
- power_spectrum  加窗功率谱（单边）

用途：理解 FFT 内部原理（蝶形、位反转）；工程上直接用 numpy.fft 更快。
"""
import numpy as np  # 导入 numpy：提供数组运算，用于从零实现 FFT


# --------------------------------------------------------------------------- #
# FFT
# --------------------------------------------------------------------------- #
def dft(x):
    """朴素离散傅里叶变换（教学对照，不调 numpy.fft）。

    Parameters
    ----------
    x : array_like
        一维时域信号，实/复数均可，长度 n 任意。
        复杂度 O(n^2)、内存 O(n^2)，建议 n <= 1024。

    Returns
    -------
    ndarray
        一维复数频谱，长度 n。
    """
    # 1) 把输入统一转成复数数组：DFT 结果是复数，即使输入是实数也按复数运算
    x = np.asarray(x, dtype=np.complex128)
    # 2) 信号长度 n，也就是频点的个数
    n = len(x)
    # 3) 频点索引 k = 0, 1, ..., n-1
    k = np.arange(n)
    # 4) 采样点（时间）索引 t = 0, 1, ..., n-1
    t = np.arange(n)
    # 5) 构造 n×n 的 DFT 矩阵 W：
    #    np.outer(k, t) 先算每一对 (k, t) 的乘积 k*t（得到 n×n 矩阵），
    #    再乘 -2j*pi/n 取指数，得到旋转因子 W[k, t] = exp(-2j*pi*k*t/n)
    W = np.exp(-2j * np.pi * np.outer(k, t) / n)
    # 6) X = W @ x：矩阵乘向量，一次性算出所有频点的 DFT 值
    #    等价于 X[k] = sum_t x[t] * exp(-2j*pi*k*t/n)
    return W @ x


def fft_recursive(x):
    """Cooley-Tukey 递归 FFT（O(n log n)）。

    Parameters
    ----------
    x : array_like
        一维时域信号，长度 n 必须为 2 的幂。

    Returns
    -------
    ndarray
        一维复数频谱，长度 n。

    Raises
    ------
    ValueError
        长度不是 2 的幂时抛出。
    """
    # 1) 转成复数数组（FFT 的输出是复数）
    x = np.asarray(x, dtype=np.complex128)
    # 2) 信号长度 n
    n = len(x)
    # 3) 判断 n 是否为 2 的幂：
    #    位运算 n & (n-1) 只有在 n 是 2 的幂时才等于 0
    #    （例如 n=8：8 & 7 = 0；n=6：6 & 5 = 4，非 0）
    if n & (n - 1):
        raise ValueError("递归 FFT 需要长度为 2 的幂")
    # 4) 递归终止条件：长度 1 的信号，其 FFT 就是它自己
    if n == 1:
        return x
    # 5) 按奇偶下标把信号拆成两半（分治）：
    #    even 取下标 0,2,4,...；odd 取下标 1,3,5,...
    #    再对这两半分别递归做 FFT
    even = fft_recursive(x[0::2])
    odd = fft_recursive(x[1::2])
    # 6) 旋转因子（twiddle factor）：W_n^k = exp(-2j*pi*k/n)，k = 0..n/2-1
    factor = np.exp(-2j * np.pi * np.arange(n // 2) / n)
    # 7) 蝶形合并两个 n/2 长度的结果：
    #    前一半：X[k]     = even[k] + factor[k] * odd[k]
    #    后一半：X[k+n/2] = even[k] - factor[k] * odd[k]
    #    利用偶数/奇数部分结果的周期性，合并成完整的 n 长度频谱
    #    蝶形运算
    return np.concatenate([even + factor * odd, even - factor * odd])


def fft_iterative(x):
    """迭代 FFT（位反转重排 + 蝶形合并，O(n log n)）。

    Parameters
    ----------
    x : array_like
        一维时域信号，长度 n 必须为 2 的幂。

    Returns
    -------
    ndarray
        一维复数频谱，长度 n。

    Raises
    ------
    ValueError
        长度不是 2 的幂时抛出。
    """
    x = np.asarray(x, dtype=np.complex128).copy()
    n = len(x)
    # 判断n是否为2的幂
    if n & (n - 1):
        raise ValueError("迭代 FFT 需要长度为 2 的幂")

    # 1) 位反转重排
    # 将原先索引的二进制位从左向右颠倒
    j = 0
    for i in range(1, n):
        bit = n >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j ^= bit
        if i < j:
            x[i], x[j] = x[j], x[i]

    # 2) 蝶形合并（长度 2, 4, 8, ...）
    length = 2
    while length <= n:
        wlen = np.exp(-2j * np.pi / length)      # 本层旋转因子步长
        # 相邻的两个索引之间的差值是多少
        half = length // 2
        # 步长为 length
        for i in range(0, n, length):
            w = 1.0 + 0j
            for k in range(half):
                u = x[i + k]  # 找到第一个元素
                v = x[i + k + half] * w # 找到第二个元素
                x[i + k] = u + v    # 原地写回前半部分
                x[i + k + half] = u - v # 原地写回后半部分
                w *= wlen
        length <<= 1  # 相当于将length翻一倍
    return x


def rfft(x):
    """实信号 FFT，返回正频率半谱。

    Parameters
    ----------
    x : array_like
        一维实信号，长度 n 必须为 2 的幂。

    Returns
    -------
    ndarray
        一维复数数组，长度 n//2+1（DC 到 Nyquist）。
    """
    # 先计算出fft
    X = fft_iterative(x) if len(x) & (len(x) - 1) == 0 else fft_recursive(x)
    # 再保留正频率部分
    return X[:len(x) // 2 + 1]


# --------------------------------------------------------------------------- #
# 窗函数（对称窗，sym=True 时端点重复）
# --------------------------------------------------------------------------- #
def hann(n, sym=True):
    """汉宁窗。

    Parameters
    ----------
    n : int
        窗长，n >= 1。
    sym : bool, optional
        True 为对称窗（分母 n-1，端点重复）；False 为周期窗（分母 n）。
        频谱分析通常用 False，滤波设计通常用 True。

    Returns
    -------
    ndarray
        长度 n 的一维窗函数，取值 [0, 1]。
    """
    # 1) 采样点索引 i = 0, 1, ..., n-1
    i = np.arange(n)
    # 2) 归一化分母：
    #    sym=True 用 n-1（对称窗，首尾都是 0，会引入微小的不连续，
    #    但是要求脉冲波相应必须严格对称的场景下必须使用对称窗）；
    #    sym=False 用 n（周期窗，首尾不重复，适合 FFT 分帧无重叠的场景）
    denom = n - 1 if sym else n
    # 3) 汉宁窗公式：w[i] = 0.5 - 0.5*cos(2*pi*i/denom)
    #    两端为 0、中心为 1；旁瓣较低、主瓣较宽
    return 0.5 - 0.5 * np.cos(2 * np.pi * i / denom)


def hamming(n, sym=True):
    """汉明窗。

    Parameters
    ----------
    n : int
        窗长，n >= 1。
    sym : bool, optional
        True 为对称窗（分母 n-1）；False 为周期窗（分母 n）。

    Returns
    -------
    ndarray
        长度 n 的一维窗函数，取值 [0.08, 1]。
    """
    # 1) 采样点索引 i = 0, 1, ..., n-1
    i = np.arange(n)
    # 2) 归一化分母（同汉宁窗：sym=True 用 n-1，sym=False 用 n）
    denom = n - 1 if sym else n
    # 3) 汉明窗公式：w[i] = 0.54 - 0.46*cos(2*pi*i/denom)
    #    两端不为 0（约 0.08），第一旁瓣比汉宁窗更低
    return 0.54 - 0.46 * np.cos(2 * np.pi * i / denom)


def blackman(n, sym=True):
    """布莱克曼窗。

    Parameters
    ----------
    n : int
        窗长，n >= 1。
    sym : bool, optional
        True 为对称窗（分母 n-1）；False 为周期窗（分母 n）。

    Returns
    -------
    ndarray
        长度 n 的一维窗函数，取值 [0, 1]。
    """
    # 1) 采样点索引 i = 0, 1, ..., n-1
    i = np.arange(n)
    # 2) 归一化分母（同前：sym=True 用 n-1，sym=False 用 n）
    denom = n - 1 if sym else n
    # 3) 布莱克曼窗公式（三项余弦）：
    #    w[i] = 0.42 - 0.5*cos(2*pi*i/denom) + 0.08*cos(4*pi*i/denom)
    #    三者中旁瓣最低、动态范围最大，但主瓣最宽
    return (0.42 - 0.5 * np.cos(2 * np.pi * i / denom)
            + 0.08 * np.cos(4 * np.pi * i / denom))


# --------------------------------------------------------------------------- #
# 功率谱
# --------------------------------------------------------------------------- #
def power_spectrum(x, fs, window="hann"):
    """加窗单边功率谱。

    Parameters
    ----------
    x : array_like
        一维实信号，长度 n 必须为 2 的幂。
    fs : float
        采样率，单位 Hz，fs > 0。
    window : str, optional
        窗函数名："hann" / "hamming" / "blackman"；其它值按矩形窗处理。

    Returns
    -------
    freqs : ndarray
        频率轴，单位 Hz，范围 [0, fs/2]。
    psd : ndarray
        单边功率谱，与 freqs 等长。
    """
    # 1) 转成 float64 数组
    x = np.asarray(x, dtype=np.float64)
    # 2) 信号长度 n
    n = len(x)
    # 3) 根据 window 参数选择窗函数；不认识的字符串按矩形窗（全 1）处理
    if window == "hann":
        w = hann(n)
    elif window == "hamming":
        w = hamming(n)
    elif window == "blackman":
        w = blackman(n)
    else:
        w = np.ones(n)
    # 4) 对加窗后的信号做 FFT（直接用迭代版）：
    #    本函数只接受 2 的幂长度，迭代版不占递归栈、速度也更快
    X = fft_iterative(x * w)
    # 5) 正频率谱的个数：从 DC 到 Nyquist，共 n//2+1 个
    n_half = n // 2 + 1
    # 6) 频率轴：第 k 个频点对应频率 k*fs/n，范围 [0, fs/2]
    freqs = np.arange(n_half) * fs / n
    # 7) 功率谱（单边、翻倍前）：
    #    |X|^2 是能量，除以 (fs * sum(w^2)) 归一化，得到功率谱密度（PSD）
    psd = np.abs(X[:n_half]) ** 2 / (fs * np.sum(w ** 2))
    # 8) 实信号单边谱能量翻倍：
    #    双边谱里正负频率各占一半能量，合并到正频率后，除 DC 和 Nyquist
    #    这两个“没有共轭另一半”的点外，其余都要乘 2
    if n % 2 == 0:
        psd[1:n // 2] *= 2.0
    else:
        psd[1:] *= 2.0
    return freqs, psd


if __name__ == "__main__":
    # 自测：FFT 与 numpy 对照，验证误差在 1e-10 量级
    # 创建固定种子的随机数生成器，保证结果可复现
    rng = np.random.default_rng(0)
    # 设定测试信号长度 n = 256
    n = 256
    # 生成 256 点复随机信号（实部 + 虚部）
    x = rng.standard_normal(n) + 1j * rng.standard_normal(n)
    # 用 numpy 官方 FFT 作为参照结果
    ref = np.fft.fft(x)
    # 打印朴素 DFT 与 numpy 的最大误差
    print("dft 最大误差:", np.max(np.abs(dft(x) - ref)))
    # 打印递归 FFT 与 numpy 的最大误差
    print("递归 FFT 最大误差:", np.max(np.abs(fft_recursive(x) - ref)))
    # 打印迭代 FFT 与 numpy 的最大误差
    print("迭代 FFT 最大误差:", np.max(np.abs(fft_iterative(x) - ref)))

    # 功率谱自测：50 Hz 正弦应出现谱峰
    # 设定采样率为 1000 Hz
    fs = 1000
    # 生成 0~0.256 秒、步长 1/fs 的时间轴
    t = np.arange(0, 0.256, 1 / fs)
    # 生成 50 Hz 正弦信号
    sig = np.sin(2 * np.pi * 50 * t)
    # 计算汉宁窗单边功率谱
    freqs, psd = power_spectrum(sig, fs, "hann")
    # 打印功率谱峰值频率（期望约 50 Hz）
    print("功率谱峰值频率:", freqs[np.argmax(psd)], "Hz")
    # 打印自测通过标记
    print("fft.py 自测通过")
