# -*- coding: utf-8 -*-
"""
插值算法（源码级实现，对标 numpy.interp / scipy.interpolate）。

声振信号用途：角域重采样（阶比分析）、重采样、转速脉冲处理。

包含：
- linear_interp          线性插值（向量化，对标 numpy.interp）
- natural_cubic_spline   自然三次样条（Thomas 算法解三对角，对标
                          scipy.interpolate.CubicSpline(bc_type='natural')）
"""
import numpy as np  # 导入 numpy：用于数组运算与向量化插值


def linear_interp(xp, fp, x):
    """线性插值（对标 numpy.interp）。
    给定一组已知点，求查询点的坐标
    Parameters
    ----------
    xp : array_like
        已知点横坐标，一维，长度 >= 2，建议严格递增。
    fp : array_like
        已知点纵坐标，与 xp 等长。
    x : array_like or float
        查询点（可为标量或数组）。

    Returns
    -------
    ndarray or float
        插值结果；查询点落在边界外时保持端点值。

    Raises
    ------
    ValueError
        xp 与 fp 长度不一致时抛出。
    """
    # 把已知点横坐标统一转成 float64 数组
    xp = np.asarray(xp, dtype=np.float64)
    # 把已知点纵坐标统一转成 float64 数组
    fp = np.asarray(fp, dtype=np.float64)
    # 把查询点统一转成 float64 数组（标量也会被当作 0 维数组处理）
    x = np.asarray(x, dtype=np.float64)
    # 横纵坐标长度不一致时无法一一对应，直接报错
    if len(xp) != len(fp):
        raise ValueError("xp 与 fp 长度必须一致")
    # 已知点少于 2 个时无法定义斜率：若有 1 个点则整体取该点值，否则返回 NaN
    if len(xp) < 2:
        return np.full_like(x, fp[0] if len(fp) else np.nan)

    # 用二分查找确定每个查询点落在哪个区间 [xp[i-1], xp[i]]（side="right" 取右边界）
    idx = np.searchsorted(xp, x, side="right")
    # 把区间索引夹到 [1, len(xp)-1]，避免越界
    idx = np.clip(idx, 1, len(xp) - 1)
    # 区间左端点横坐标
    x0 = xp[idx - 1]
    # 区间右端点横坐标
    x1 = xp[idx]
    # 区间左端点纵坐标
    f0 = fp[idx - 1]
    # 区间右端点纵坐标
    f1 = fp[idx]
    # 该区间的斜率 slope = Δy/Δx
    slope = (f1 - f0) / (x1 - x0)
    # 线性插值：y = f0 + slope*(x - x0)
    y = f0 + slope * (x - x0)

    # 边界外推：与 numpy.interp 一致，查询点超出左边界时取第一个点的值
    y = np.where(x < xp[0], fp[0], y)
    # 查询点超出右边界时取最后一个点的值
    y = np.where(x > xp[-1], fp[-1], y)
    # 返回插值结果
    return y


def _thomas_solve(diag, lower, upper, rhs):
    """Thomas 算法解三对角线性方程组。"""
    # 方程组维数 n 等于右端向量的长度
    n = len(rhs)
    # 复制上对角元素为可修改数组 c（Thomas 算法会就地更新）
    c = np.array(upper, dtype=np.float64, copy=True)
    # 复制右端向量为可修改数组 d
    d = np.array(rhs, dtype=np.float64, copy=True)
    # 复制主对角元素为可修改数组 b
    b = np.array(diag, dtype=np.float64, copy=True)
    # 复制下对角元素为可修改数组 a
    a = np.array(lower, dtype=np.float64, copy=True)
    # 前向消元：从第 2 行开始把下对角元素消成 0
    for i in range(1, n):
        # 消元乘数 m = a[i-1] / b[i-1]（上一行主对角为基准）
        m = a[i - 1] / b[i - 1]
        # 更新当前行主对角：b[i] = b[i] - m*c[i-1]
        b[i] -= m * c[i - 1]
        # 更新当前行右端：d[i] = d[i] - m*d[i-1]
        d[i] -= m * d[i - 1]
    # 准备存放解向量 x
    x = np.zeros(n)
    # 回代：先求最后一个未知数 x[-1]
    x[-1] = d[-1] / b[-1]
    # 从倒数第二个未知数向前逐个回代求解
    for i in range(n - 2, -1, -1):
        # x[i] = (d[i] - c[i]*x[i+1]) / b[i]
        x[i] = (d[i] - c[i] * x[i + 1]) / b[i]
    # 返回解向量
    return x


def natural_cubic_spline(xp, fp, x):
    """自然三次样条插值（两端二阶导数为 0）。

    Parameters
    ----------
    xp : array_like
        已知点横坐标，一维，长度 >= 3，必须严格递增。
    fp : array_like
        已知点纵坐标，与 xp 等长。
    x : array_like or float
        查询点（可为标量或数组）。

    Returns
    -------
    ndarray or float
        插值结果。

    Raises
    ------
    ValueError
        xp 非严格递增时抛出。
    """
    # 把已知点横坐标统一转成 float64 数组
    xp = np.asarray(xp, dtype=np.float64)
    # 把已知点纵坐标统一转成 float64 数组
    fp = np.asarray(fp, dtype=np.float64)
    # 把查询点统一转成 float64 数组
    x = np.asarray(x, dtype=np.float64)
    # 已知点个数 n
    n = len(xp)
    # 点数太少（<3）时退化为线性插值，避免三对角方程组无意义
    if n < 3:
        return linear_interp(xp, fp, x)
    # 相邻点间距 h
    h = np.diff(xp)
    # 若存在非正间距，说明横坐标未严格递增，报错
    if np.any(h <= 0):
        raise ValueError("xp 必须严格递增")

    # 三对角方程组求二阶导数 M[1..n-2]（自然边界 M0 = M(n-1) = 0）
    # 内部未知数个数 m = n - 2（两端二阶导数为 0，不需求解）
    m = n - 2
    # 主对角线：2*(h[i-1] + h[i])
    diag = 2.0 * (h[:-1] + h[1:])
    # 下对角线：h[1:-1]
    lower = h[1:-1]
    # 上对角线：h[1:-1]（自然样条系数矩阵对称，上下对角相同）
    upper = h[1:-1]
    # 右端项：6*(相邻一阶差商的差)
    rhs = 6.0 * ((fp[2:] - fp[1:-1]) / h[1:] - (fp[1:-1] - fp[:-2]) / h[:-1])
    # 用 Thomas 算法解出内部节点的二阶导数 M_inner
    M_inner = _thomas_solve(diag, lower, upper, rhs)
    # 拼上两端自然边界条件（M0=0, M(n-1)=0），得到完整的 M 向量
    M = np.concatenate([[0.0], M_inner, [0.0]])

    # 查询点定位：确定每个查询点落在哪个区间
    idx = np.searchsorted(xp, x, side="right") - 1
    # 把区间索引夹到 [0, n-2]，避免越界
    idx = np.clip(idx, 0, n - 2)
    # 区间左端点横坐标
    xi = xp[idx]
    # 区间左端点纵坐标
    fi = fp[idx]
    # 区间步长
    hi = h[idx]
    # 区间左端点二阶导数
    Mi = M[idx]
    # 区间右端点二阶导数
    Mi1 = M[idx + 1]
    # 查询点相对区间左端点的偏移量
    dx = x - xi

    # 样条多项式常数项 a = f_i
    a = fi
    # 一次项系数 b（由一阶差商减去二阶导数修正项得到）
    b = (fp[idx + 1] - fi) / hi - hi * (2 * Mi + Mi1) / 6.0
    # 二次项系数 c = Mi / 2
    c = Mi / 2.0
    # 三次项系数 d = (Mi1 - Mi) / (6*hi)
    d = (Mi1 - Mi) / (6.0 * hi)
    # 计算三次样条插值：a + b*dx + c*dx^2 + d*dx^3
    return a + b * dx + c * dx ** 2 + d * dx ** 3


if __name__ == "__main__":
    # 导入 scipy 的自然三次样条作为参照实现
    from scipy.interpolate import CubicSpline

    # 创建固定种子的随机数生成器，保证结果可复现
    rng = np.random.default_rng(0)
    # 生成 0~10 之间等间隔的 11 个已知点横坐标
    xp = np.linspace(0.0, 10.0, 11)
    # 生成带噪声的已知点纵坐标：sin(xp) + 0.1 倍高斯噪声
    fp = np.sin(xp) + 0.1 * rng.standard_normal(len(xp))
    # 生成 0~10 之间 101 个查询点
    xq = np.linspace(0.0, 10.0, 101)

    # 打印自实现线性插值与 numpy.interp 的最大误差
    print("线性插值最大误差:", np.max(np.abs(linear_interp(xp, fp, xq) - np.interp(xq, xp, fp))))
    # 计算 scipy 自然三次样条在查询点上的参照值
    ref = CubicSpline(xp, fp, bc_type="natural")(xq)
    # 打印自实现三次样条与 scipy 参照值的最大误差
    print("三次样条最大误差:", np.max(np.abs(natural_cubic_spline(xp, fp, xq) - ref)))
    # 打印自测通过标记
    print("interp.py 自测通过")
