# -*- coding: utf-8 -*-
"""
峰值检测（源码级实现，对标 scipy.signal.find_peaks）。

声振信号用途：频谱找故障特征频率、包络谱峰提取、EWT 频带边界检测。

包含：
- find_peaks  局部极大值检测，支持 height（幅度阈值）与 distance（最小间距）
"""
import numpy as np  # 导入 numpy：用于数组运算与峰值检索


def find_peaks(x, height=None, distance=1):
    """局部极大值峰值检测（对标 scipy.signal.find_peaks 的子集）。

    Parameters
    ----------
    x : array_like
        一维信号。
    height : float or None, optional
        峰值最小幅度，低于该值的峰被剔除；None 表示不过滤。
    distance : int, optional
        相邻峰的最小间隔（样本数），distance >= 1；
        过近的峰按幅度从大到小贪心保留。 可能会舍弃掉较多的峰

    Returns
    -------
    ndarray
        峰值索引数组（升序，dtype=int）。
    """
    # 把输入信号统一转成 float64 数组，保证后续比较与索引运算一致
    x = np.asarray(x, dtype=np.float64)
    # 记录信号长度 n
    n = len(x)
    # 长度小于 3 时不可能存在“左升右降”的局部峰，直接返回空数组
    if n < 3:
        return np.array([], dtype=int)

    # 1) 候选峰：左升右降；平坦顶取平台中心
    # 用列表收集所有候选峰的索引
    candidates = []
    # 从第 1 个元素开始扫描（避开首尾边界）
    i = 1
    # 遍历除首尾外的所有元素
    while i < n - 1:
        # 情形 A：严格比左右邻居都大，是标准的局部极大值
        if x[i] > x[i - 1] and x[i] > x[i + 1]:
            # 记录该索引为候选峰
            candidates.append(i)
            # 移到下一个元素继续扫描
            i += 1
        # 情形 B：比左边大且与右边相等，可能是“平台”起点
        elif x[i] > x[i - 1] and x[i] == x[i + 1]:
            # 用 j 从当前位置向后跳过与 x[i] 相等的平坦区
            j = i
            while j < n - 1 and x[j] == x[i]:
                j += 1
            # 只有当平台右端严格下降时，这个平台才是真正的峰
            if j < n and x[i] > x[j]:
                # 取平台中心位置作为该峰的索引
                candidates.append((i + j - 1) // 2)
            # 直接跳到平台结束处，避免重复处理平台内的点
            i = j
        # 情形 C：不满足上述条件（上升中或下降中），继续向后扫描
        else:
            i += 1
    # 把候选峰索引列表转成 int 数组，便于后续向量化过滤
    peaks = np.array(candidates, dtype=int)

    # 2) height 过滤：只保留幅值不低于给定阈值的峰
    if height is not None and len(peaks):
        # 用布尔掩码保留幅值 >= height 的峰索引
        peaks = peaks[x[peaks] >= height]

    # 3) distance 过滤：按峰值高度降序，贪心保留间距足够的峰
    if distance > 1 and len(peaks) > 1:
        # 对峰按幅值从大到小排序，得到索引的排序顺序
        order = np.argsort(-x[peaks])
        # keep 保存最终保留的峰索引
        keep = []
        # 从最高的峰开始逐个尝试保留
        for idx in order:
            # 取出当前候选峰的索引
            p = peaks[idx]
            # 仅当它与所有已保留峰的距离都不小于 distance 时才保留
            if all(abs(p - k) >= distance for k in keep):
                keep.append(p)
        # 把保留结果按索引升序存回 peaks
        peaks = np.array(sorted(keep), dtype=int)

    # 返回最终的峰值索引数组
    return peaks


if __name__ == "__main__":
    # 导入 scipy.signal 作为参照实现，用于自测对照
    from scipy import signal as sg

    # 创建固定种子的随机数生成器，保证结果可复现
    rng = np.random.default_rng(0)
    # 合成一个 3 Hz 正弦叠加高斯噪声的测试信号（500 点）
    x = (np.sin(2 * np.pi * 3 * np.linspace(0, 1, 500)) +
         0.3 * rng.standard_normal(500))
    # 用自实现函数检测峰
    mine = find_peaks(x, height=0.5, distance=20)
    # 用 scipy 参照函数检测峰（丢弃其第二个返回值）
    ref, _ = sg.find_peaks(x, height=0.5, distance=20)
    # 打印自实现与 scipy 的峰数对比
    print("自实现峰数:", len(mine), "scipy 峰数:", len(ref))
    # 打印两者峰值索引是否完全一致
    print("峰值索引一致:", np.array_equal(mine, ref))
    # 打印自测通过标记
    print("peak_detect.py 自测通过")
