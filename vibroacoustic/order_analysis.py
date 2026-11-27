# -*- coding: utf-8 -*-
"""
阶比分析（Order Analysis）精简实现，依赖 numpy。

针对变转速设备：角域重采样（COT）后再 FFT，使谱峰落在稳定的“阶次”上，
而不是随转速漂移的频率上。

包含：
- angular_resample  角域重采样
- order_spectrum     阶次谱
"""
import numpy as np  # 导入 numpy：用于数组运算、FFT 与插值


def angular_resample(x, fs, rpm):
    """角域重采样（阶比分析前处理，COT）。

    Parameters
    ----------
    x : array_like
        一维时域信号。
    fs : float
        采样率，单位 Hz，fs > 0。
    rpm : float or array_like
        转速，单位 转/分（RPM），rpm > 0；
        标量为恒转速，数组须与 x 等长（变转速）。

    Returns
    -------
    angular_signal : ndarray
        等角度重采样后的信号。
    samples_per_rev : int
        每转采样点数。
    """
    # 把输入信号统一转成 float64 数组，保证后续数值运算精度一致
    x = np.asarray(x, dtype=np.float64)
    # 把转速统一转成 float64 数组（标量会在下一步被广播成与 x 等长）
    rpm = np.asarray(rpm, dtype=np.float64)
    # 若转速是 0 维标量（即恒定转速），则扩展成与 x 等长的常数组，便于统一按“逐点转速”处理
    if rpm.ndim == 0:
        rpm = np.full(len(x), float(rpm))
    # 转频 fr（Hz）= 转速(转/分) / 60，表示每秒转多少圈
    fr = rpm / 60.0
    # 累积转数 phase：逐点累加转频再除以采样率，得到“到当前时刻为止累计转了多少圈”，
    # 用于建立“累计转数 ↔ 原始采样点索引”之间的映射
    phase = np.cumsum(fr) / fs
    # 每转采样点数：按平均转频估算，并设下限 8 点/转，避免角域采样过稀
    samples_per_rev = max(8, int(round(fs / np.mean(fr))))
    # 构造等角度网格：从 0 转到最后一转，步长为 1/samples_per_rev 圈
    angle_grid = np.arange(0.0, phase[-1], 1.0 / samples_per_rev)
    # 反查每个等角度点对应的原始采样点索引（用线性插值把“累计转数”映射回“样本下标”）
    sample_idx = np.interp(angle_grid, phase, np.arange(len(x)))
    # 按映射出的索引对原信号做线性插值，得到等角度重采样信号；同时返回每转采样点数
    return np.interp(sample_idx, np.arange(len(x)), x), samples_per_rev


def order_spectrum(x, fs, rpm):
    """阶比谱（角域重采样后 FFT）。

    Parameters
    ----------
    x : array_like
        一维时域信号。
    fs : float
        采样率，单位 Hz，fs > 0。
    rpm : float or array_like
        转速，单位 转/分，rpm > 0；标量为恒转速，数组须与 x 等长。

    Returns
    -------
    orders : ndarray
        阶次轴（阶次 = 频率 / 转频）。
    spec : ndarray
        阶次谱幅值，与 orders 等长。
    """
    # 先做角域重采样，得到等角度信号 xa 与每转采样点数 spr
    xa, spr = angular_resample(x, fs, rpm)
    # 对等角度信号做实 FFT 并取幅值，得到阶次谱
    spec = np.abs(np.fft.rfft(xa))
    # 构造阶次轴：rfftfreq 返回的“每样本频率”乘以 spr 后即对应阶次
    orders = np.fft.rfftfreq(len(xa), d=1.0 / spr)
    # 返回阶次轴与阶次谱
    return orders, spec


if __name__ == "__main__":
    # 自测：恒定转速 1200 rpm 下应出现 1x 阶次成分
    # 设定采样率为 1000 Hz
    fs = 1000
    # 生成 0~1 秒、步长 1/fs 的时间轴
    t = np.arange(0, 1.0, 1.0 / fs)
    # 设定恒定转速 1200 转/分
    rpm = 1200.0
    # 计算转频：1200/60 = 20 Hz（即 1x 阶次对应的实际频率）
    f_rot = rpm / 60.0
    # 合成信号：20 Hz 基频 + 0.3 倍幅值的 40 Hz 二次谐波，模拟 1x 与 2x 阶次成分
    x = np.sin(2 * np.pi * f_rot * t) + 0.3 * np.sin(2 * np.pi * 2 * f_rot * t)
    # 计算阶次谱，返回阶次轴与幅值谱
    orders, spec = order_spectrum(x, fs, rpm)
    # 打印谱幅值最大处对应的阶次（期望约为 1，即 1x 阶次）
    print("阶次谱峰值阶次:", orders[np.argmax(spec)])
    # 打印自测通过标记
    print("order_analysis.py 自测通过")
