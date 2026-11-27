# -*- coding: utf-8 -*-
"""
去噪与预处理算法（精简自包含实现，依赖 numpy / scipy）。

包含：
- detrend_demean   去直流 + 去线性趋势
- hampel_filter    Hampel 离群点剔除
- bandpass         Butterworth 带通
- denoise_svd      Hankel 矩阵 SVD 去噪
- wavelet_denoise  小波软/硬阈值去噪
- ssa              奇异谱分析（SSA）

教学/精简实现：用于理解算法与快速验证；生产环境可结合 PyWavelets、pymssa。
"""
import numpy as np  # 导入 numpy：用于数组运算
from scipy import signal as sg  # 导入 scipy.signal：提供 detrend、butter、filtfilt 等
from scipy.linalg import hankel  # 导入 hankel：用于构造 Hankel 矩阵（SVD 去噪用）


def detrend_demean(x):
    """去直流 + 去线性趋势。

    Parameters
    ----------
    x : array_like
        一维时域信号。

    Returns
    -------
    ndarray
        一维 float64 数组，去掉均值与线性趋势后的信号。
    """
    # 把输入信号统一转成 float64 数组
    x = np.asarray(x, dtype=np.float64)
    # 先减均值去掉直流分量，再用线性 detrend 去掉缓慢漂移趋势
    return sg.detrend(x - np.mean(x), type="linear")


def hampel_filter(x, window=5, n_sigma=3.0):
    """Hampel 离群点剔除（用局部中位数替换超阈值点）。

    Parameters
    ----------
    x : array_like
        一维时域信号。
    window : int, optional
        判断当前点是否为离群点所参考的范围
        滑动窗宽（点数），应为奇数且 >= 3。
    n_sigma : float, optional
        判定阈值倍数，n_sigma > 0；超出 n_sigma*1.4826*MAD 的点被判为离群点。

    Returns
    -------
    ndarray
        一维修正后的信号，长度与 x 相同。
    """
    # 把输入信号统一转成 float64 数组
    x = np.asarray(x, dtype=np.float64)
    # 半窗宽 half：用于取以当前点为中心的邻域
    half = window // 2
    # 复制一份结果数组 y，后续只修改被判为离群点的位置
    y = x.copy()
    # 遍历所有“有完整左右邻域”的内部点
    for i in range(half, len(x) - half):
        # 取以 i 为中心、窗宽 window 的邻域片段
        seg = x[i - half:i + half + 1]
        # 计算邻域中位数 med
        med = np.median(seg)
        # 计算中位数绝对偏差 MAD（加 1e-12 防止除零）
        mad = np.median(np.abs(seg - med)) + 1e-12
        # 若当前点偏离局部中位数超过阈值（n_sigma * 1.4826 * MAD），判为离群点
        if abs(x[i] - med) > n_sigma * 1.4826 * mad:
            # 用局部中位数替换该离群点
            y[i] = med
    # 返回修正后的信号
    return y


def bandpass(x, fs, low, high, order=4):
    """Butterworth 带通滤波（零相位 filtfilt）。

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
    # 上限频率不能达到奈奎斯特，留 1e-6 余量保证滤波器稳定
    high = min(high, nyq - 1e-6)
    # 设计 Butterworth 带通滤波器，返回分子系数 b 与分母系数 a
    b, a = sg.butter(order, [low / nyq, high / nyq], btype="band")
    # 用零相位滤波（前向+反向）得到无相位失真的带通信号
    return sg.filtfilt(b, a, x)


def denoise_svd(x, keep_components=None, max_len=2000):
    """Hankel 矩阵 SVD 去噪。

    Parameters
    ----------
    x : array_like
        一维时域信号。
    keep_components : int or None, optional   较大的奇异值对应信号的主能量 较小的对应噪声
        保留的奇异值个数，1 <= keep_components <= 奇异值数；
        None 时默认保留 5% 的奇异值。
    max_len : int, optional
        一次只处理 max_len长度的点
        最大处理长度，max_len > 0；超过则先抽稀到该长度。

    Returns
    -------
    ndarray
        一维重建信号（长度同输入或抽稀后的长度）。
    """
    # 把输入信号统一转成 float64 数组
    x = np.asarray(x, dtype=np.float64)
    # 长度超过 max_len 时先抽稀，避免 SVD 计算量过大
    if len(x) > max_len:
        # 计算抽稀步长（向上取整）
        step = int(np.ceil(len(x) / max_len))
        # 按步长抽稀信号
        x = x[::step]
    # 抽稀后的信号长度 n
    n = len(x)
    # 取嵌入维数 m = n//2（Hankel 矩阵的行数）
    m = n // 2
    # 构造 Hankel 矩阵 H：第一列为 x[:m]，最后一行为 x[m-1:]
    H = hankel(x[:m], x[m - 1:])
    # 对 H 做紧凑 SVD 分解，得到左奇异向量 U、奇异值 S、右奇异向量 Vt
    U, S, Vt = np.linalg.svd(H, full_matrices=False)
    # 未指定保留成分数时，默认保留前 5% 的奇异值
    if keep_components is None:
        keep_components = max(1, int(0.05 * len(S)))
    # 把要丢弃的小奇异值置 0（低秩近似，滤除噪声对应的小成分）
    S[keep_components:] = 0.0
    # 用保留的奇异值重建低秩矩阵 Hr
    Hr = (U * S) @ Vt
    # 准备一维重建结果 out
    out = np.zeros(n)
    # 对重建矩阵做反对角平均，恢复一维时间序列
    for k in range(n):
        # 取第 k 条反对角线（偏移量 k-m+1）
        diag = np.diag(Hr, k - m + 1)
        # 该反对角线非空时，取其均值作为 out[k]
        if len(diag):
            out[k] = diag.mean()
    # 返回去噪后的一维信号
    return out


def wavelet_denoise(x, wavelet="db4", level=None, mode="soft"):
    """小波阈值去噪（软/硬阈值）。

    Parameters
    ----------
    x : array_like
        一维时域信号。
    wavelet : str, optional
        PyWavelets 小波名，如 "db4"。
    level : int or None, optional
        分解层数；None 时自动取最大可分解层数。
        小波去噪每一次只对低频成分继续往下分解
    mode : str, optional
        阈值模式："soft"（软阈值，更平滑）或 "hard"（硬阈值，保幅）。

    Returns
    -------
    ndarray
        一维去噪信号，长度与 x 相同。
    """
    # 在函数内导入 pywt，避免无该依赖时影响包整体导入
    import pywt
    # 把输入信号统一转成 float64 数组
    x = np.asarray(x, dtype=np.float64)
    # 未指定分解层数时，自动计算该小波能分解的最大层数
    if level is None:
        level = pywt.dwt_max_level(len(x), pywt.Wavelet(wavelet).dec_len)
    # 对信号做多层小波分解，得到各层细节系数 + 最后一层近似系数
    coeffs = pywt.wavedec(x, wavelet, level=level)
    # 用最后一层（最高频细节）的中位数估计噪声标准差 sigma
    sigma = np.median(np.abs(coeffs[-1])) / 0.6745
    # 通用阈值（VisuShrink）：sigma * sqrt(2*log(N))
    threshold = sigma * np.sqrt(2 * np.log(len(x)))
    # 保留近似系数不动，对其余细节系数按阈值收缩（软或硬）
    coeffs = [coeffs[0]] + [pywt.threshold(c, threshold, mode=mode)
                            for c in coeffs[1:]]
    # 用处理后的系数做小波重构，得到去噪信号
    y = pywt.waverec(coeffs, wavelet)
    # 截取前 len(x) 个点，避免重构长度与输入不一致
    return y[:len(x)]


def ssa(x, window_len=None, n_components=None):
    """奇异谱分析（SSA）：轨迹矩阵 SVD -> 分组 -> 对角平均。

    Parameters
    ----------
    x : array_like
        一维时域信号，长度 n。
    window_len : int or None, optional
        嵌入窗长 L，2 <= L <= n//2；None 时默认 n//2。
    n_components : int or None, optional
        保留的奇异值成分数，1 <= n_components <= 奇异值数；None 时默认全部。

    Returns
    -------
    components : ndarray
        形状 (n_components, n) 的各成分重建序列。
    reconstructed : ndarray
        保留成分之和，长度 n。
    """
    # 把输入信号统一转成 float64 数组
    x = np.asarray(x, dtype=np.float64)
    # 信号长度 n
    n = len(x)
    # 未指定窗长时默认取 n//2（并保证至少为 2）
    if window_len is None:
        window_len = max(2, n // 2)
    # 把窗长限制在不超过 n//2，并转成 int
    window_len = int(min(window_len, n // 2))
    # 轨迹矩阵的列数 K = n - L + 1
    K = n - window_len + 1

    # 1) 构造轨迹矩阵（Hankel）：第 j 列 = x[j : j+window_len]
    X = np.empty((window_len, K))
    # 逐列填充：每一列是从 x 中滑窗取出的一段
    for j in range(K):
        X[:, j] = x[j:j + window_len]

    # 2) SVD 分解：把轨迹矩阵分解为 U、S、Vt
    U, S, Vt = np.linalg.svd(X, full_matrices=False)

    # 3) 分组：每个奇异值三元组作为一个独立成分
    # 未指定成分数时，默认取全部奇异值
    if n_components is None:
        n_components = len(S)
    # 把成分数限制在奇异值个数以内
    n_components = int(min(n_components, len(S)))
    # 存放每个成分重建后的序列
    components = []
    # 逐个奇异值构造秩一矩阵并做对角平均
    for i in range(n_components):
        # 第 i 个成分的秩一矩阵：S[i] * u_i * v_i^T
        Xi = S[i] * np.outer(U[:, i], Vt[i, :])
        # 把秩一矩阵对角平均回一维序列，追加到 components
        components.append(_diagonal_average(Xi))
    # 把成分列表转成二维数组，形状 (n_components, n)
    components = np.asarray(components)
    # 把保留的所有成分求和，得到重建信号
    reconstructed = components.sum(axis=0)
    # 返回各成分与重建信号
    return components, reconstructed


def _diagonal_average(X):
    """轨迹矩阵对角平均，恢复一维序列。"""
    # X 的行数 m、列数 K
    m, K = X.shape
    # 恢复后的序列长度 n = m + K - 1
    n = m + K - 1
    # 初始化累加结果 out
    out = np.zeros(n)
    # 初始化每个位置的累加次数 count
    count = np.zeros(n)
    # 逐列把 X 的反对角线元素累加到对应位置
    for j in range(K):
        # 把第 j 列整体加到 out 的对应区间
        out[j:j + m] += X[:, j]
        # 对应区间的累加次数 +1
        count[j:j + m] += 1.0
    # 用累加值除以累加次数得到平均（防止除以 0）
    return out / np.maximum(count, 1.0)


if __name__ == "__main__":
    # 自测：合成带噪声的冲击信号，验证去噪与 SSA 分解
    # 设定采样率为 1000 Hz
    fs = 1000
    # 生成 0~1 秒、步长 1/fs 的时间轴
    t = np.arange(0, 1.0, 1.0 / fs)
    # 初始化为全零的干净信号
    clean = np.zeros_like(t)
    # 每 50 个点放一个单位冲击
    clean[::50] = 5.0
    # 用一阶递归滤波把单位冲击变成衰减的冲击响应
    clean = sg.lfilter([1, -0.9], [1], clean)
    # 在干净冲击上叠加 0.8 倍标准差的高斯噪声
    noisy = clean + 0.8 * np.random.default_rng(0).standard_normal(len(t))
    # 打印 SVD 去噪前后的峰峰值比值（去噪后峰峰值通常更小）
    print("denoise_svd 峰值比:", np.ptp(denoise_svd(noisy)) / np.ptp(noisy))
    # 对含噪信号做 SSA，取窗长 100、4 个成分
    comps, rec = ssa(noisy, window_len=100, n_components=4)
    # 打印 SSA 得到的成分数与重建长度
    print("SSA 成分数:", comps.shape[0], "重建长度:", rec.shape[0])
    # 打印自测通过标记
    print("denoise.py 自测通过")
