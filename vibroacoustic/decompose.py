# -*- coding: utf-8 -*-
"""
自适应分解与时频分析算法（精简自包含实现）。

包含：
- emd_decompose   EMD / EEMD / CEEMDAN（依赖 PyEMD）
- vmd_component    VMD（依赖 vmdpy）
- cwt_scalogram    连续小波变换尺度图（依赖 pywt）
- ewt              经验小波变换（纯 numpy 实现，Gilles 2013）
- sst              同步压缩变换（教学简化版，依赖 pywt）

教学/精简实现：EWT、SST 用于理解算法流程；生产环境建议用 ssqueezepy 等成熟库。
"""
import numpy as np  # 导入 numpy：用于数组运算与 FFT
from scipy import signal as sg  # 导入 scipy.signal：自测中用于生成滤波信号
from scipy.stats import kurtosis  # 导入 kurtosis：用于计算 IMF/模态的峭度


def emd_decompose(x, method="emd", select="max_kurtosis"):
    """EMD / EEMD / CEEMDAN 分解（依赖 EMD-signal / PyEMD）。

    Parameters
    ----------
    x : array_like
        一维时域信号。
    method : str, optional
        分解方法："emd" / "eemd" / "ceemdan"。
    select : str or None, optional
        "max_kurtosis"：返回峭度最大的单条 IMF（一维）；
        None：返回全部 IMF（二维，形状 (n_imfs, n)）。

    Returns
    -------
    ndarray
        一维（单条 IMF）或二维（全部 IMF）。
    """
    # 在函数内导入 PyEMD，避免无该依赖时影响包整体导入
    from PyEMD import EMD, EEMD, CEEMDAN
    # 把输入信号统一转成 float64 数组
    x = np.asarray(x, dtype=np.float64)
    # 根据 method 选择对应的分解器并执行分解
    if method == "eemd":
        # 集合经验模态分解（EEMD）
        imfs = EEMD()(x)
    elif method == "ceemdan":
        # 完全自适应噪声集合经验模态分解（CEEMDAN）
        imfs = CEEMDAN()(x)
    else:
        # 默认经典 EMD
        imfs = EMD()(x)
    # 把 IMF 结果统一转成数组（形状 (n_imfs, n)）
    imfs = np.asarray(imfs)
    # 需要返回峭度最大的单条 IMF 时
    if select == "max_kurtosis":
        # 计算每条 IMF 的峭度
        k = [kurtosis(imf) for imf in imfs]
        # 返回峭度最大的那条 IMF
        return imfs[int(np.argmax(k))]
    # 否则返回全部 IMF
    return imfs


def vmd_component(x, fs, K=4, alpha=2000, tau=0.0, DC=0, init=1, tol=1e-7):
    """VMD 分解，返回峭度最大的模态（依赖 vmdpy）。

    Parameters
    ----------
    x : array_like
        一维时域信号。
    fs : float
        采样率，单位 Hz，fs > 0。
    K : int, optional
        模态数，K >= 1。
    alpha : float, optional
        数据保真平衡参数，alpha > 0（越大各模态带宽越窄）。
        控制每一个IMF信号的频谱范围 惩罚因子越大 频谱范围越小
    tau : float, optional
         算法容许的最大噪声限度
        噪声容限，tau >= 0。
    DC : int, optional
        是否保留直流分量，取值 0 或 1。
    init : int, optional
        初始化方式，取值 0 或 1。  用于控制初始状态时各IMF的中心频率
    tol : float, optional  用来判断迭代是否已经收敛
        收敛容差，tol > 0。

    Returns
    -------
    ndarray
        峭度最大的单条模态，长度与 x 相同。
    """
    # 尝试导入 vmdpy；若未安装则抛出带提示的异常
    try:
        from vmdpy import VMD
    except ImportError as e:
        # 把导入错误包装成更友好的运行时错误
        raise RuntimeError("需要安装 vmdpy: pip install vmdpy") from e
    # 执行 VMD，返回模态 u、中心频率与残差（这里只用模态 u）
    u, _, _ = VMD(x, alpha, tau, K, DC, init, tol)
    # 计算每个模态的峭度
    k = [kurtosis(ui) for ui in u]
    # 返回峭度最大的模态
    return u[int(np.argmax(k))]


def cwt_scalogram(x, fs, wavelet="morl", max_scale=128):
    """连续小波变换（CWT）尺度图（依赖 PyWavelets）。

    Parameters
    ----------
    x : array_like
        一维时域信号。
    fs : float
        采样率，单位 Hz，fs > 0。
    wavelet : str, optional
        PyWavelets 小波名，如 "morl"。
    max_scale : int, optional    小波拉伸和压缩可以关注到信号中的不同频率成分
        最大尺度，max_scale > 1（尺度取 1..max_scale-1）。

    Returns
    -------
    coef : ndarray
        CWT 系数，形状 (max_scale-1, n)。
    freqs : ndarray
        各尺度对应频率，单位 Hz，长度 max_scale-1。
    """
    # 在函数内导入 pywt，避免无该依赖时影响包整体导入
    import pywt
    # 把输入信号统一转成 float64 数组
    x = np.asarray(x, dtype=np.float64)
    # 构造尺度序列 1..max_scale-1（尺度越大对应频率越低）
    scales = np.arange(1, max_scale)
    # 计算 CWT：返回系数矩阵 coef 与各尺度对应频率 freqs
    coef, freqs = pywt.cwt(x, scales, wavelet, sampling_period=1.0 / fs)
    # 返回 CWT 系数与频率轴
    return coef, freqs


# --------------------------------------------------------------------------- #
# EWT 经验小波变换（Gilles 2013）
# --------------------------------------------------------------------------- #
def _meyer_beta(x):
    """Meyer 小波的 beta(x) 辅助函数。"""
    # 把输入夹到 [0,1]，保证 beta 函数定义域合法
    x = np.clip(np.asarray(x, dtype=np.float64), 0.0, 1.0)
    # 多项式形式的 Meyer beta 函数：x^4*(35 - 84x + 70x^2 - 20x^3)
    return x ** 4 * (35 - 84 * x + 70 * x ** 2 - 20 * x ** 3)


def _ewt_scaling(w, wn, gamma):
    """经验尺度函数 phi_1(omega)：在 [0, wn] 上构造。"""
    # 初始化与 w 同形状的全零输出
    out = np.zeros_like(w)
    # 过渡带左边界 a = (1-gamma)*wn
    a = (1 - gamma) * wn
    # 过渡带右边界 b = (1+gamma)*wn
    b = (1 + gamma) * wn
    # 若过渡带宽度非正，退化为理想低通：wn 以内全为 1
    if b <= a:
        out[w <= wn] = 1.0
        return out
    # 通带（w <= a）取 1
    idx = w <= a
    out[idx] = 1.0
    # 过渡带（a < w < b）用 cos 平滑过渡到 0
    idx = (w > a) & (w < b)
    out[idx] = np.cos(np.pi / 2 * _meyer_beta((w[idx] - a) / (b - a)))
    # 返回尺度函数
    return out


def _ewt_wavelet(w, wn, wn1, gamma):
    """经验小波 psi_n(omega)：在 [wn, wn1] 上构造。"""
    # 初始化与 w 同形状的全零输出
    out = np.zeros_like(w)
    # 频带下界 lo 与上界 hi
    lo, hi = wn, wn1
    # 平坦区：完全落在通带内部的位置取 1
    idx = (w >= (1 + gamma) * lo) & (w <= (1 - gamma) * hi)
    out[idx] = 1.0
    # 上升沿（lo 附近）：用 sin 平滑从 0 过渡到 1
    a, b = (1 - gamma) * lo, (1 + gamma) * lo
    if b > a:
        idx = (w > a) & (w < b)
        out[idx] = np.sin(np.pi / 2 * _meyer_beta((w[idx] - a) / (b - a)))
    # 下降沿（hi 附近）：用 cos 平滑从 1 过渡到 0
    a, b = (1 - gamma) * hi, (1 + gamma) * hi
    if b > a:
        idx = (w > a) & (w < b)
        out[idx] = np.cos(np.pi / 2 * _meyer_beta((w[idx] - a) / (b - a)))
    # 返回经验小波
    return out


def ewt(x, fs, N=None, gamma=None):
    """经验小波变换（Empirical Wavelet Transform, Gilles 2013）。

    Parameters
    ----------
    x : array_like
        一维时域信号。
    fs : float
        采样率，单位 Hz，fs > 0。
    N : int or None, optional
        保留的谱峰个数（N >= 1）；None 时使用全部局部极大值。
    gamma : float or None, optional   为防止频谱泄露，在频谱极值点附近设计一个过渡带
        过渡带宽系数，0 < gamma < 0.5；None 时按相邻边界自适应（上限 0.45）。

    Returns
    -------
    modes : ndarray
        形状 (M, n) 的各模态。
    boundaries_hz : ndarray
        频带边界，单位 Hz，长度 M+1。
    """
    # 把输入信号统一转成 float64 数组
    x = np.asarray(x, dtype=np.float64)
    # 信号长度 n
    n = len(x)
    # 对信号做实数 FFT，得到正频率复谱
    Xr = np.fft.rfft(x)
    # 正频率的频率轴（Hz）
    freqs_hz = np.fft.rfftfreq(n, d=1.0 / fs)
    # 归一化角频率 w = pi * f / (fs/2)，范围 [0, pi]
    w = np.pi * freqs_hz / (0.5 * fs)
    # 幅值谱
    mag = np.abs(Xr)

    # 1) 找幅值谱的局部极大值作为频带划分依据
    peaks = [i for i in range(1, len(mag) - 1)
             if mag[i] > mag[i - 1] and mag[i] >= mag[i + 1] and mag[i] > 1e-12]
    # 找不到任何谱峰时，把整个信号当作一个模式返回
    if not peaks:
        return x[np.newaxis, :], np.array([0.0, 0.5 * fs])
    # 指定了 N 时，只保留幅值最大的 N 个谱峰
    if N is not None:
        peaks = sorted(peaks, key=lambda i: -mag[i])[:max(1, N)]
    # 谱峰索引按从小到大排序
    peaks = sorted(peaks)
    # 取出谱峰对应的角频率
    peak_w = [w[p] for p in peaks]

    # 2) 频带边界：相邻谱峰角频率的中点（首尾补 0 与 pi）
    boundaries = [0.0]
    # 相邻谱峰之间取中点作为边界
    for i in range(len(peak_w) - 1):
        boundaries.append(0.5 * (peak_w[i] + peak_w[i + 1]))
    # 最后一个边界固定为 pi（奈奎斯特）
    boundaries.append(np.pi)
    # 模式数 M = 边界数 - 1
    M = len(boundaries) - 1

    # 3) 计算过渡带宽度系数 gamma
    if gamma is None:
        # 用相邻边界的相对间距自适应估计 gamma
        ratios = []
        for i in range(1, M):
            ratios.append((boundaries[i + 1] - boundaries[i]) /
                          (boundaries[i + 1] + boundaries[i] + 1e-12))
        # 取最小间距的 0.9 倍作为 gamma，保证过渡带不重叠
        gamma = 0.9 * (min(ratios) if ratios else 0.05)
    # gamma 上限 0.45，避免过渡带过宽
    gamma = min(gamma, 0.45)

    # 4) 构造频域滤波器并提取各模式
    modes = []
    # 第一段用尺度函数 phi_1（低通部分）
    phi1 = _ewt_scaling(w, boundaries[1], gamma)
    # 频域相乘后做逆实数 FFT，得到第一个模式
    modes.append(np.fft.irfft(Xr * phi1, n=n))
    # 其余各段用经验小波 psi_n（带通部分）
    for i in range(1, M):
        psi = _ewt_wavelet(w, boundaries[i], boundaries[i + 1], gamma)
        # 频域相乘后做逆实数 FFT，得到第 i 个模式
        modes.append(np.fft.irfft(Xr * psi, n=n))
    # 把角频率边界换算回 Hz
    boundaries_hz = np.array(boundaries) * (0.5 * fs) / np.pi
    # 返回模式矩阵与频带边界
    return np.asarray(modes), boundaries_hz


# --------------------------------------------------------------------------- #
# SST 同步压缩变换（Daubechies et al. 2011，教学简化版）
# --------------------------------------------------------------------------- #
def sst(x, fs, wavelet="morl", max_scale=128, n_freqs=None):
    """同步压缩变换（SST，教学简化版，依赖 PyWavelets）。

    Parameters
    ----------
    x : array_like
        一维时域信号。
    fs : float
        采样率，单位 Hz，fs > 0。
    wavelet : str, optional
        PyWavelets 小波名，如 "morl"。
    max_scale : int, optional
        最大尺度，max_scale > 1。
    n_freqs : int or None, optional    压缩频率频点数量
        频率 bin 数；None 时默认 max_scale。

    Returns
    -------
    Tx : ndarray
        同步压缩时频表示，形状 (n_freqs, n)。
    freqs : ndarray
        各频率中心，单位 Hz，长度 n_freqs。
    t : ndarray
        时间轴，单位 s，长度 n。

    Notes
    -----
    双重循环为教学实现，大数据建议用 ssqueezepy。
    """
    # 在函数内导入 pywt
    import pywt
    # 把输入信号统一转成 float64 数组
    x = np.asarray(x, dtype=np.float64)
    # 构造尺度序列
    scales = np.arange(1, max_scale)
    # 计算 CWT，得到系数 W 与尺度频率（此处不用返回的 freqs）
    W, _ = pywt.cwt(x, scales, wavelet, sampling_period=1.0 / fs)
    # 相位沿时间轴展开后求导 -> 瞬时频率
    # 对 CWT 系数的相位做相位展开，消除 2*pi 跳变
    phase = np.unwrap(np.angle(W), axis=1)
    # 沿时间轴求相位梯度，得到瞬时角频率（rad/sample）
    omega = np.gradient(phase, axis=1)
    # 换算成瞬时频率（Hz）
    inst_freq = omega / (2 * np.pi) * fs

    # 未指定频率 bin 数时默认等于 max_scale
    if n_freqs is None:
        n_freqs = max_scale
    # 构造频率边界（0 到 Nyquist）
    f_edges = np.linspace(0, 0.5 * fs, n_freqs + 1)
    # 各频率 bin 的中心频率
    f_centers = 0.5 * (f_edges[:-1] + f_edges[1:])
    # 频率 bin 宽度
    df = f_edges[1] - f_edges[0]
    # 初始化同步压缩时频表示
    Tx = np.zeros((n_freqs, W.shape[1]))
    # 双重循环：把每个时频点的能量按瞬时频率“压缩”到对应频率 bin
    for a in range(W.shape[0]):
        for b in range(W.shape[1]):
            # 当前点的瞬时频率
            f = inst_freq[a, b]
            # 仅处理落在 [0, Nyquist] 内的频率
            if 0.0 <= f <= 0.5 * fs:
                # 计算该频率对应的 bin 索引（并限制在有效范围）
                k = min(int(f / df), n_freqs - 1)
                # 把 CWT 幅值累加到该 bin
                Tx[k, b] += np.abs(W[a, b])
    # 构造时间轴
    t = np.arange(len(x)) / fs
    # 返回同步压缩时频表示、频率中心与时间轴
    return Tx, f_centers, t


def _normalized_entropy(values, n_bins=None):
    """归一化 Shannon 熵（用于 WPT / HHT / 包络谱特征）。"""
    arr = np.asarray(values, dtype=np.float64).ravel()
    mask = np.isfinite(arr) & (arr > 0)
    total = float(np.sum(arr[mask]))
    if total <= 0:
        return float("nan")
    p = arr[mask] / total
    bins = int(n_bins or arr.size)
    if bins <= 1:
        return 0.0
    return float(-np.sum(p * np.log(p)) / np.log(bins))


def wavelet_packet_energy(x, wavelet="db4", max_level=5):
    """小波包分解的子带能量熵与高/低频能量占比。

    Parameters
    ----------
    x : array_like
        一维时域信号。
    wavelet : str, optional
        PyWavelets 小波基，默认 ``"db4"``。
    max_level : int, optional
        小波包分解层数，最终得到 2**level 个子带。

    Returns
    -------
    dict
        包含 ``energy_entropy``、``high_ratio``、``low_ratio``、
        ``dominant_node``、``level``、``n_nodes`` 和 ``wavelet``。
    """
    import pywt

    x = np.asarray(x, dtype=np.float64).ravel()
    if len(x) < 32:
        raise ValueError("小波包能量分析至少需要 32 个样本点")
    max_level = int(max_level)
    if max_level < 1:
        raise ValueError("max_level 必须 >= 1")
    level = int(min(max_level, max(1, int(np.floor(np.log2(len(x)))))))
    wp = pywt.WaveletPacket(
        data=x, wavelet=wavelet, mode="symmetric", maxlevel=level
    )
    nodes = wp.get_level(level, order="freq")
    energies = np.array([
        float(np.sum(np.asarray(node.data, dtype=np.float64) ** 2))
        for node in nodes
    ])
    energies = np.nan_to_num(energies, nan=0.0, posinf=0.0, neginf=0.0)
    total = float(np.sum(energies))
    if total <= 0:
        raise ValueError("小波包子带能量全为零")
    p = energies / total
    half = len(p) // 2
    return {
        "energy_entropy": _normalized_entropy(p, n_bins=len(p)),
        "high_ratio": float(np.sum(p[half:])),
        "low_ratio": float(np.sum(p[:half])),
        "dominant_node": int(np.argmax(p)),
        "level": int(level),
        "n_nodes": int(len(p)),
        "wavelet": str(wavelet),
    }


def lmd_decompose(x, max_pfs=3, max_sift=5, tol=0.08):
    """局域均值分解（LMD，包络插值快速实现）。

    通过局部极值包络估计局部均值和局部幅值，迭代分离乘积函数 PF。

    Parameters
    ----------
    x : array_like
        一维时域信号。
    max_pfs : int, optional
        最多提取的 PF 个数。
    max_sift : int, optional
        每个 PF 的最大筛选次数。
    tol : float, optional
        局部幅值相对标准差收敛阈值。

    Returns
    -------
    pfs : ndarray
        形状 ``(n_pf, len(x))`` 的 PF 矩阵；无法分解时行数为 0。
    residual : ndarray
        分解后的残差，与 x 等长。
    """
    x = np.asarray(x, dtype=np.float64).ravel()
    if len(x) < 64:
        raise ValueError("LMD 分解至少需要 64 个样本点")
    residual = x - np.mean(x)
    pfs = []
    n = len(residual)
    grid = np.arange(n, dtype=np.float64)
    for _ in range(int(max_pfs)):
        s = residual.copy()
        amp_total = np.ones(n, dtype=np.float64)
        for _ in range(int(max_sift)):
            maxima = sg.find_peaks(s)[0]
            minima = sg.find_peaks(-s)[0]
            if len(maxima) < 2 or len(minima) < 2:
                break
            if maxima[0] > minima[0]:
                if s[0] >= s[minima[0]]:
                    maxima = np.r_[0, maxima]
            else:
                if s[0] <= s[maxima[0]]:
                    minima = np.r_[0, minima]
            if maxima[-1] < minima[-1]:
                maxima = np.r_[maxima, n - 1]
            else:
                minima = np.r_[minima, n - 1]
            upper = np.interp(grid, maxima, s[maxima])
            lower = np.interp(grid, minima, s[minima])
            local_mean = 0.5 * (upper + lower)
            local_amp = 0.5 * np.abs(upper - lower)
            positive = local_amp[local_amp > 1e-12]
            if positive.size == 0:
                break
            local_amp = np.maximum(
                local_amp, float(np.median(positive)) * 0.05
            )
            s = (s - local_mean) / local_amp
            amp_total *= local_amp
            rel = float(np.std(local_amp) / max(np.mean(local_amp), 1e-12))
            if rel < float(tol):
                break
        pf = amp_total * s
        if not np.all(np.isfinite(pf)) or np.std(pf) < 1e-10:
            break
        pfs.append(pf)
        residual = residual - pf
        if np.std(residual) < 1e-10:
            break
    if pfs:
        return np.vstack(pfs), residual
    return np.empty((0, n), dtype=np.float64), residual


def lmd_features(
    x, fs, max_pfs=3, max_sift=5, tol=0.08, max_freq=2000.0
):
    """LMD 残差能量比、PF 能量比和 PF 包络谱熵。

    Returns
    -------
    dict
        包含 ``pf_count``、``residual_ratio``、``pf1_energy_ratio``、
        ``pf2_energy_ratio``、``pf2_envelope_entropy`` 和
        ``weighted_envelope_entropy``。
    """
    fs = float(fs)
    if fs <= 0:
        raise ValueError("fs 必须大于 0")
    x = np.asarray(x, dtype=np.float64).ravel()
    pfs, residual = lmd_decompose(
        x, max_pfs=max_pfs, max_sift=max_sift, tol=tol
    )
    try:
        from .spectral_enhance import envelope_spectrum_entropy
    except ImportError:
        # 直接运行 python vibroacoustic/decompose.py 自测时的回退导入
        from spectral_enhance import envelope_spectrum_entropy

    total_var = max(float(np.var(x)), 1e-30)
    energies = [float(np.var(pf)) for pf in pfs[:3]]
    entropies = []
    for pf in pfs[:3]:
        try:
            item = envelope_spectrum_entropy(
                pf, fs, max_freq=max_freq
            )
            entropies.append(float(item["envelope_entropy"]))
        except Exception:
            entropies.append(float("nan"))
    good = [
        (e, en) for e, en in zip(entropies, energies)
        if np.isfinite(e) and en > 0
    ]
    weighted = (
        float(sum(e * en for e, en in good) / sum(en for _, en in good))
        if good else float("nan")
    )
    return {
        "pf_count": int(len(pfs)),
        "residual_ratio": float(np.var(residual) / total_var),
        "pf1_energy_ratio": float(energies[0] / total_var) if energies else float("nan"),
        "pf2_energy_ratio": float(energies[1] / total_var) if len(energies) > 1 else float("nan"),
        "pf2_envelope_entropy": entropies[1] if len(entropies) > 1 else float("nan"),
        "weighted_envelope_entropy": weighted,
    }


def hht_features(x, fs, max_imfs=4, n_bins=128):
    """Hilbert-Huang 边际谱熵、峰值频率与峰值集中度。

    对 EMD 得到的 IMF 做 Hilbert 变换，将瞬时频率按幅值平方加权统计为
    边际谱，再计算归一化谱熵、峰值频率和峰值比。
    """
    from PyEMD import EMD

    fs = float(fs)
    if fs <= 0:
        raise ValueError("fs 必须大于 0")
    x = np.asarray(x, dtype=np.float64).ravel()
    if len(x) < 64:
        raise ValueError("HHT 特征至少需要 64 个样本点")
    n_bins = int(min(max(int(n_bins), 16), 512))
    try:
        imfs = np.asarray(EMD().emd(x, max_imf=int(max_imfs)))
    except Exception as exc:
        raise RuntimeError("EMD 分解失败: %s" % exc)
    if imfs.size == 0:
        raise ValueError("EMD 没有产生有效 IMF")
    if imfs.ndim == 1:
        imfs = imfs.reshape(1, -1)
    edges = np.linspace(0.0, 0.5 * fs, n_bins + 1)
    marginal = np.zeros(n_bins, dtype=np.float64)
    for row in imfs:
        if len(row) < len(x):
            row = np.pad(row, (0, len(x) - len(row)))
        elif len(row) > len(x):
            row = row[:len(x)]
        analytic = sg.hilbert(row)
        amp = np.abs(analytic)
        phase = np.unwrap(np.angle(analytic))
        if len(phase) < 2:
            continue
        freq = np.diff(phase) * fs / (2.0 * np.pi)
        amp_mid = 0.5 * (amp[:-1] + amp[1:])
        valid = np.isfinite(freq) & (freq > 0) & (freq < 0.5 * fs)
        if not np.any(valid):
            continue
        hist, _ = np.histogram(
            freq[valid], bins=edges, weights=amp_mid[valid] ** 2
        )
        marginal += hist
    total = float(np.sum(marginal))
    if total <= 0:
        raise ValueError("边际谱能量为零")
    p = marginal / total
    pk = int(np.argmax(marginal))
    peak_freq = 0.5 * (edges[pk] + edges[pk + 1])
    return {
        "imf_count": int(imfs.shape[0]),
        "marginal_entropy": _normalized_entropy(p, n_bins=n_bins),
        "peak_freq_hz": float(peak_freq),
        "peak_ratio": float(np.max(marginal) / max(np.mean(marginal), 1e-30)),
        "n_bins": int(n_bins),
    }


if __name__ == "__main__":
    # 设定采样率为 1000 Hz
    fs = 1000
    # 生成 0~1 秒、步长 1/fs 的时间轴
    t = np.arange(0, 1.0, 1.0 / fs)
    # 合成信号：30 Hz + 0.5 倍幅值的 90 Hz + 0.2 倍标准差噪声
    x = (np.sin(2 * np.pi * 30 * t) +
         0.5 * np.sin(2 * np.pi * 90 * t) +
         0.2 * np.random.default_rng(0).standard_normal(len(t)))
    # 用 EWT 分解信号，保留 3 个谱峰
    modes, bounds = ewt(x, fs, N=3)
    # 打印 EWT 得到的模式数与频带边界
    print("EWT 模式数:", modes.shape[0], "边界(Hz):", np.round(bounds, 1))
    # 计算 SST，得到时频表示 Tx 与频率轴 freqs
    Tx, freqs, _ = sst(x, fs, max_scale=64, n_freqs=64)
    # 打印 SST 形状与频率范围
    print("SST 形状:", Tx.shape, "频率范围:", round(freqs[0], 1), "-", round(freqs[-1], 1), "Hz")
    # 小波包能量熵
    wpt = wavelet_packet_energy(x, wavelet="db4", max_level=4)
    print("WPT 能量熵:", round(wpt["energy_entropy"], 4),
          "高频占比:", round(wpt["high_ratio"], 4))
    # LMD 特征
    lf = lmd_features(x, fs, max_pfs=3, max_sift=4, max_freq=300)
    print("LMD PF 数:", lf["pf_count"],
          "残差占比:", round(lf["residual_ratio"], 4),
          "PF2 包络熵:", round(lf["pf2_envelope_entropy"], 4))
    # HHT 边际谱特征
    hf = hht_features(x, fs, max_imfs=3, n_bins=64)
    print("HHT IMF 数:", hf["imf_count"],
          "边际谱熵:", round(hf["marginal_entropy"], 4),
          "峰值频率:", round(hf["peak_freq_hz"], 1), "Hz")
    # 打印自测通过标记
    print("decompose.py 自测通过")
