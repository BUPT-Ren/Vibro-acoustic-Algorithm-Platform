# -*- coding: utf-8 -*-
"""NumPy 版本兼容工具。"""
import numpy as np


def trapz(y, x=None, dx=1.0, axis=-1):
    """兼容 NumPy 1.x 的 trapz 与 NumPy 2.x 的 trapezoid。"""
    trapezoid = getattr(np, "trapezoid", None)
    if trapezoid is not None:
        return trapezoid(y, x=x, dx=dx, axis=axis)
    return np.trapz(y, x=x, dx=dx, axis=axis)
